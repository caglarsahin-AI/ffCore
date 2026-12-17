"""320b without a database: several documents of a run at once, per data source.

A data source's `parallel_documents` (1..8, default 3) is how many of its documents a run works on
at the same time. `ahead.Ahead` starts them in their order, at most that many at once, and gives
their outcomes back in that same order: the counters, the position a slice goes on from, the
errors in a row and the timing lines are those of one document at a time. With 1 nothing is
started before the item before it was recorded: today's behaviour.

The copy decision (`text_hash_owner`) depends on what the documents before were decided; a
document waits for its turn there (`ahead.my_turn`) until every document started before it has
ended its first half, however it ended: so the decision is the one of one document at a time, and
a document that failed, ran out of time or was cancelled never blocks the ones after it.
"""

import asyncio
import logging
import threading
import time
import uuid

import pytest
from pydantic import ValidationError

from ffcore.api.sources_schemas import DataSourceCreate, DataSourceUpdate
from ffcore.core.config import Settings
from ffcore.knowledge import ahead, embed_group, jobs
from ffcore.knowledge.convert.types import CONVERTED
from ffcore.knowledge.convert.workers import PersistentPool
from ffcore.knowledge.embed import FakeEmbedder


def run(coro):
    return asyncio.run(coro)


class Probe:
    """Records how many calls run at once, and in which order they started and ended."""

    def __init__(self):
        self.running = 0
        self.most = 0
        self.started: list = []
        self.ended: list = []
        self.by_lane: dict = {}
        self.most_by_lane: dict = {}

    def call(self, seconds=lambda item: 0.01, lane=lambda item: None, fail=()):
        async def go(item):
            self.running += 1
            key = lane(item)
            self.by_lane[key] = self.by_lane.get(key, 0) + 1
            self.most_by_lane[key] = max(self.most_by_lane.get(key, 0), self.by_lane[key])
            self.most = max(self.most, self.running)
            self.started.append(item)
            try:
                await asyncio.sleep(seconds(item))
                if item in fail:
                    raise RuntimeError(f"broken {item}")
                return item * 10
            finally:
                self.running -= 1
                self.by_lane[key] -= 1
                self.ended.append(item)

        return go


async def collect(runner, body=None):
    got = []
    async with runner:
        async for item, outcome in runner:
            got.append((item, outcome))
            if body is not None:
                await body(runner, item)
    return got


# --- the order and the width ----------------------------------------------------------------


def test_320b_one_at_a_time_starts_nothing_before_the_item_before_is_recorded():
    probe, recorded = Probe(), []

    async def body(runner, item):
        # The consumer's own work (record, the group call) still runs before the next item starts.
        await asyncio.sleep(0.01)
        assert probe.started == list(range(item + 1))
        recorded.append(item)

    items = list(range(5))
    got = run(collect(ahead.Ahead(items, probe.call()), body))
    assert [item for item, _ in got] == items == recorded
    assert probe.most == 1


def test_320b_outcomes_come_back_in_the_order_of_the_items_whatever_ends_first():
    probe = Probe()
    # The first item takes longest: the others end before it, they are still given after it.
    seconds = {0: 0.2, 1: 0.01, 2: 0.05, 3: 0.01, 4: 0.01, 5: 0.01}
    runner = ahead.Ahead(list(seconds), probe.call(seconds.get), lane=lambda _: ("s", 3))
    got = run(collect(runner))
    assert [item for item, _ in got] == list(seconds)
    assert [result for _, result in got] == [n * 10 for n in seconds]
    assert probe.ended[0] != 0  # they did run at the same time
    assert probe.most == 3


@pytest.mark.parametrize("width", [1, 2, 3, 8])
def test_320b_never_more_than_the_width_at_once(width):
    probe = Probe()
    runner = ahead.Ahead(list(range(20)), probe.call(), lane=lambda _: ("s", width))
    run(collect(runner))
    assert probe.most == width
    assert runner.width == width


def test_320b_each_source_keeps_its_own_width_and_a_document_without_one_is_alone():
    probe = Probe()
    lanes = {
        n: ("a", 3) if n % 3 == 0 else ("b", 2) if n % 3 == 1 else ahead.ONE for n in range(30)
    }
    call = probe.call(seconds=lambda n: 0.02, lane=lambda n: lanes[n][0])
    runner = ahead.Ahead(list(lanes), call, lane=lanes.get)
    got = run(collect(runner))
    assert [item for item, _ in got] == list(lanes)
    assert probe.most_by_lane["a"] <= 3
    assert probe.most_by_lane["b"] <= 2
    assert probe.most_by_lane[None] == 1
    assert probe.most <= runner.width == 3


def test_320b_the_width_is_at_most_eight():
    runner = ahead.Ahead([1], Probe().call(), lane=lambda _: ("s", 50))
    assert runner.width == ahead.MAX_PARALLEL_DOCUMENTS == 8


def test_320b_stop_starts_no_more_and_gives_back_the_ones_begun():
    probe = Probe()

    async def body(runner, item):
        if item == 0:
            runner.stop()

    runner = ahead.Ahead(list(range(10)), probe.call(), lane=lambda _: ("s", 3))
    got = run(collect(runner, body))
    # Item 0 was given back with 1 and 2 already begun: those three, nothing after.
    assert [item for item, _ in got] == [0, 1, 2]
    assert sorted(probe.started) == [0, 1, 2]
    assert runner.consumed == 3 and runner.stopped


def test_320b_an_error_of_the_consumer_lets_the_begun_ones_end_without_giving_them_back():
    probe = Probe()

    async def body(runner, item):
        if item == 0:
            raise RuntimeError("five in a row")

    async def go():
        runner = ahead.Ahead(list(range(10)), probe.call(lambda n: 0.05), lane=lambda _: ("s", 3))
        with pytest.raises(RuntimeError, match="five in a row"):
            await collect(runner, body)
        # The two begun beside it ended (no half-written document), none was started after.
        assert sorted(probe.ended) == [0, 1, 2]
        assert probe.running == 0

    run(go())


def test_320b_a_cancelled_run_cancels_the_begun_ones():
    probe = Probe()

    async def go():
        runner = ahead.Ahead(list(range(10)), probe.call(lambda n: 30), lane=lambda _: ("s", 3))
        task = asyncio.create_task(collect(runner))
        await asyncio.sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert probe.running == 0
        assert sorted(probe.started) == [0, 1, 2]

    run(go())


def test_320b_the_call_errors_are_its_own():
    """`call` gives its outcome (`settle` never raises); an error raised anyway is given back."""
    probe = Probe()
    runner = ahead.Ahead(list(range(4)), probe.call(fail={1}), lane=lambda _: ("s", 2))

    async def go():
        got = []
        async with runner:
            async for item, _outcome in runner:
                got.append(item)
        return got

    with pytest.raises(RuntimeError, match="broken 1"):
        run(go())


# --- the turn of the copy decision ----------------------------------------------------------


def ordered_call(decided: list, seconds: dict, before=lambda n: None):
    async def call(n):
        await asyncio.sleep(seconds.get(n, 0.0))
        before(n)
        await ahead.my_turn()
        decided.append(n)
        return n

    return call


def test_320b_the_copy_decision_is_taken_in_the_order_of_the_documents():
    decided: list[int] = []
    # The later documents convert faster: they still decide after the ones before them.
    seconds = {0: 0.15, 1: 0.1, 2: 0.05, 3: 0.0, 4: 0.0}
    runner = ahead.Ahead(list(seconds), ordered_call(decided, seconds), lane=lambda _: ("s", 3))
    run(collect(runner))
    assert decided == list(seconds)


def test_320b_my_turn_outside_a_run_does_not_wait():
    run(asyncio.wait_for(ahead.my_turn(), 1))


@pytest.mark.parametrize("ending", ["error", "item_timeout", "cancelled"])
def test_320b_a_document_that_ends_badly_opens_the_turn_for_the_next(ending):
    """K-106-0070 (2): the turn never stays locked."""
    decided: list[int] = []

    async def call(n):
        async def first_half():
            if n == 0:
                if ending == "error":
                    raise RuntimeError("conversion broke")
                if ending == "cancelled":
                    raise asyncio.CancelledError
                await asyncio.sleep(5)  # longer than the item's time
            await ahead.my_turn()
            decided.append(n)
            return n

        try:
            return await embed_group.settle(first_half, 0.2 if n == 0 else 5)
        except asyncio.CancelledError:
            return embed_group.Outcome(error=RuntimeError("cancelled"))

    async def go():
        runner = ahead.Ahead([0, 1, 2], call, lane=lambda _: ("s", 3))
        return await asyncio.wait_for(collect(runner), 3)

    got = run(go())
    assert decided == [1, 2]
    first = got[0][1]
    assert first.error is not None
    if ending == "item_timeout":
        assert first.expired


def test_320b_waiting_for_the_turn_is_not_part_of_the_item_time(monkeypatch):
    """A document that waits for a slow one before it does not run out of its own time."""
    monkeypatch.setattr(jobs, "ITEM_TIMEOUT_S", 1.0)
    decided: list[int] = []

    async def call(n):
        async def first_half():
            await asyncio.sleep(0.8 if n == 0 else 0.05)
            await ahead.my_turn()
            # Waited ~0.8 s and ~1.1 s: counted, the later ones would be over their 1 s.
            await asyncio.sleep(0.05 if n == 0 else 0.3)
            decided.append(n)
            return n

        return await embed_group.settle(first_half, jobs.ITEM_TIMEOUT_S)

    runner = ahead.Ahead([0, 1, 2], call, lane=lambda _: ("s", 3))
    got = run(collect(runner))
    assert [outcome.error for _, outcome in got] == [None, None, None]
    assert decided == [0, 1, 2]
    # The time an outcome counts is its own work, not its wait: the second half gets the rest.
    assert all(outcome.seconds < 0.9 for _, outcome in got)


# --- the window's second halves --------------------------------------------------------------


class Recording:
    model = "fake"

    def __init__(self):
        self.requests: list[list[str]] = []
        self._fake = FakeEmbedder("fake", 8)

    async def embed(self, texts):
        self.requests.append(list(texts))
        return self._fake.encode(texts)


def test_320b_the_second_halves_run_side_by_side_and_are_recorded_in_order(settings):
    group = embed_group.GroupEmbedClient(Recording(), settings)
    recorded: list = []
    running = most = 0

    async def record(key, outcome):
        recorded.append((key, outcome.result))

    def later(n, seconds):
        async def finish():
            nonlocal running, most
            running += 1
            most = max(most, running)
            await asyncio.sleep(seconds)
            running -= 1
            return f"gold {n}"

        return embed_group.Later(uuid.uuid4(), [f"metin {n}"], finish)

    async def go():
        window = embed_group.Window(group, record, width=3)
        # A success first: the window then waits for its group (327, 04-8).
        await window.put(0, embed_group.Outcome("silver only"))
        for n, seconds in enumerate([0.1, 0.01, 0.05, 0.01, 0.01], 1):
            await window.put(n, embed_group.Outcome(later(n, seconds)))
        await window.drain()

    run(go())
    assert recorded == [(0, "silver only"), *((n, f"gold {n}") for n in range(1, 6))]
    assert most == 3
    # One group call for the five documents' texts, as with one at a time.
    assert len(group.client.requests) == 1


# --- the converter pool ---------------------------------------------------------------------

TARGET = "tests.unit._convert_targets_parallel:target"


def test_320b_the_converter_pool_grows_to_the_width_and_converts_side_by_side(tmp_path):
    files = []
    for n in range(3):
        path = tmp_path / f"f{n}.txt"
        path.write_text("0.6")
        files.append(path)
    pool = PersistentPool(timeout=60, name="p320b", target=TARGET, start_timeout=120)
    try:
        assert pool.size == 1
        pool.grow(3)
        pool.grow(2)  # it never shrinks: a process keeps its loaded models
        assert pool.size == 3
        # Started once, so the timing below is the files', not the spawns'.
        threads = [threading.Thread(target=pool.convert, args=(f,)) for f in files]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        pids = set(pool.pids())
        assert len(pids) == 3
        started = time.monotonic()
        results: list = []
        threads = [
            threading.Thread(target=lambda f=f: results.append(pool.convert(f))) for f in files
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        # Three files of 0.6 s each: side by side well under the 1.8 s one at a time takes.
        assert time.monotonic() - started < 1.5
        assert [r.status for r in results] == [CONVERTED] * 3
        assert set(pool.pids()) == pids  # the same processes, models loaded once each
    finally:
        pool.close()
    assert pool.pids() == []


def test_320b_a_converter_killed_for_memory_fails_its_file_loudly_and_only_it(tmp_path):
    """K-106-0069: a process the kernel kills (memory) fails its document with a code; nothing
    is tried again in silence, nothing skipped, and the files beside it are converted."""
    from ffcore.knowledge.convert.types import ERROR

    names = {"a.txt": "0.3", "dies.txt": "die", "b.txt": "0.3"}
    paths = []
    for name, text in names.items():
        path = tmp_path / name
        path.write_text(text)
        paths.append(path)
    pool = PersistentPool(timeout=60, name="p320bk", target=TARGET, start_timeout=120)
    pool.grow(3)
    results: dict = {}
    try:
        threads = [
            threading.Thread(target=lambda p=p: results.__setitem__(p.name, pool.convert(p)))
            for p in paths
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert results["a.txt"].status == results["b.txt"].status == CONVERTED
        died = results["dies.txt"]
        assert (died.status, died.error_code) == (ERROR, "worker_died")
        assert len(pool.pids()) == 2  # the dead one is gone; a new one starts when needed
        assert pool.convert(paths[0]).status == CONVERTED
    finally:
        pool.close()


def test_320b_a_pool_of_one_converts_one_file_at_a_time(tmp_path):
    files = []
    for n in range(2):
        path = tmp_path / f"g{n}.txt"
        path.write_text("0.4")
        files.append(path)
    pool = PersistentPool(timeout=60, name="p320b1", target=TARGET, start_timeout=120)
    try:
        pool.convert(files[0])
        started = time.monotonic()
        threads = [threading.Thread(target=pool.convert, args=(f,)) for f in files]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert time.monotonic() - started >= 0.8
        assert len(pool.pids()) == 1
    finally:
        pool.close()


def test_320b_wanting_more_converters_grows_the_pools_of_this_process():
    from ffcore.knowledge import ingest

    before = ingest.converter_size()
    try:
        ingest.want_converters(4)
        assert ingest.converter_size() == max(before, 4)
        ingest.want_converters(2)
        assert ingest.converter_size() == max(before, 4)
        ingest.want_converters(20)
        assert ingest.converter_size() == 8
    finally:
        ingest._converter_size = before


# --- the setting ----------------------------------------------------------------------------


def test_320b_parallel_documents_defaults_to_three_and_takes_one_to_eight():
    base = {"key": "paylasim", "name": "Paylasim", "kb_id": str(uuid.uuid4()), "kind": "fs"}
    assert DataSourceCreate(**base).parallel_documents == 3
    for value in (1, 3, 8):
        assert DataSourceCreate(**base, parallel_documents=value).parallel_documents == value
        assert DataSourceUpdate(parallel_documents=value).parallel_documents == value
    for value in (0, 9, -1):
        with pytest.raises(ValidationError):
            DataSourceCreate(**base, parallel_documents=value)
        with pytest.raises(ValidationError):
            DataSourceUpdate(parallel_documents=value)
    assert DataSourceUpdate().parallel_documents is None  # not sent: unchanged


def test_320b_the_model_and_the_constants_agree():
    from ffcore.models.sources import DataSource

    column = DataSource.__table__.c.parallel_documents
    assert column.nullable is False
    assert str(column.server_default.arg) == "3"
    assert ahead.DEFAULT_PARALLEL_DOCUMENTS == 3


def test_320b_convert_parallelism_is_gone(monkeypatch):
    """It was never read (K-106-0096): one setting for how many documents at once, per source."""
    assert "convert_parallelism" not in Settings.model_fields


def test_320b_a_convert_parallelism_left_in_the_environment_is_named_at_start(monkeypatch, caplog):
    from ffcore.core import config

    monkeypatch.setenv("CONVERT_PARALLELISM", "16")
    with caplog.at_level(logging.WARNING, logger="ffcore.config"):
        config.warn_removed_settings()
    lines = [
        r.getMessage() for r in caplog.records if "convert_parallelism_unused" in r.getMessage()
    ]
    assert len(lines) == 1
    assert "parallel_documents" in lines[0]
    monkeypatch.delenv("CONVERT_PARALLELISM")
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger="ffcore.config"):
        config.warn_removed_settings()
    assert not caplog.records


def test_320b_the_worker_memory_default_holds_three_converters():
    """K-106-0069: the compose default is the measured formula for the default 3 (docs/kurulum.md):
    1.2 x (0.3 GB + N x 4.5 GB), one converter process with Docling and PaddleOCR per document."""
    from pathlib import Path

    import yaml

    root = Path(__file__).resolve().parents[3]
    compose = yaml.safe_load((root / "deploy" / "docker-compose.yml").read_text(encoding="utf-8"))
    limit = compose["services"]["worker"]["mem_limit"]
    gigabytes = float(limit.removeprefix("${WORKER_MEM_LIMIT:-").removesuffix("g}"))
    need = 1.2 * (0.3 + ahead.DEFAULT_PARALLEL_DOCUMENTS * 4.5)
    assert need <= gigabytes < need + 1
    example = (root / ".env.example").read_text(encoding="utf-8")
    assert f"WORKER_MEM_LIMIT={int(gigabytes)}g" in example
