"""327 and 326 without a database: cross-document embedding groups and the step timing log.

327: the chunks of several documents go to `/internal/embed` together, at most EMBED_BATCH_SIZE
texts (64, the request's limit) a request; a document still gets the vectors of its own texts,
and a failed group call fails no document by itself: each document then asks for its own texts,
so only the document whose text breaks the call fails. 326: one line per document with the time
of each step, ids and numbers only, and nothing measured while the setting is off.
"""

import asyncio
import logging
import uuid

import pytest
from pydantic import ValidationError

from ffcore.api.knowledge_schemas import EmbedRequest
from ffcore.core.config import Settings
from ffcore.knowledge import embed, embed_group, jobs, step_timing
from ffcore.knowledge.embed import Embeddings, FakeEmbedder


class Recording:
    """An embedding client that records its requests; a text with `poison` breaks a request."""

    model = "fake"

    def __init__(self, poison: str | None = None):
        self.requests: list[list[str]] = []
        self.poison = poison
        self._fake = FakeEmbedder("fake", 8)

    async def embed(self, texts: list[str]) -> Embeddings:
        self.requests.append(list(texts))
        if self.poison and any(self.poison in t for t in texts):
            raise RuntimeError("internal embed failed: 500")
        return self._fake.encode(texts)


def texts_of(document: int, count: int) -> list[str]:
    return [f"belge {document} parca {n} metni" for n in range(count)]


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def timed(settings):
    return settings.model_copy(update={"ingest_step_timing": True})


# --- 327: the group client ------------------------------------------------------------------


def test_327_a_group_of_several_documents_is_one_request(settings):
    client = Recording()
    group = embed_group.GroupEmbedClient(client, settings)
    ids = [uuid.uuid4() for _ in range(10)]
    for n, document_id in enumerate(ids):
        group.add(document_id, texts_of(n, 3))
    run(group.flush())
    assert [len(r) for r in client.requests] == [30]
    # Each document then gets its texts from the group, without a request of its own.
    for n in range(10):
        got = run(group.embed(texts_of(n, 3)))
        assert got == FakeEmbedder("fake", 8).encode(texts_of(n, 3))
    assert len(client.requests) == 1


def test_327_no_request_holds_more_than_the_limit(settings):
    client = Recording()
    group = embed_group.GroupEmbedClient(client, settings)
    for n in range(50):
        group.add(uuid.uuid4(), texts_of(n, 3))
    run(group.flush())
    assert [len(r) for r in client.requests] == [64, 64, 22]
    assert settings.embed_batch_size == 64 == embed.EMBED_REQUEST_TEXTS
    limits = [
        m.max_length
        for m in EmbedRequest.model_fields["texts"].metadata
        if hasattr(m, "max_length")
    ]
    assert limits == [embed.EMBED_REQUEST_TEXTS]


def test_327_a_size_over_the_request_limit_is_refused_at_start(settings):
    with pytest.raises(ValidationError, match="embed_batch_size"):
        Settings(**{**settings.model_dump(), "embed_batch_size": 65})


def test_327_the_same_text_of_two_documents_is_embedded_once(settings):
    client = Recording()
    group = embed_group.GroupEmbedClient(client, settings)
    group.add(uuid.uuid4(), ["ortak metin", "birinci"])
    group.add(uuid.uuid4(), ["ortak metin", "ikinci"])
    run(group.flush())
    assert client.requests == [["ortak metin", "birinci", "ikinci"]]


def test_327_full_at_the_size_in_texts_or_in_documents(settings):
    group = embed_group.GroupEmbedClient(Recording(), settings)
    group.add(uuid.uuid4(), texts_of(0, 63))
    assert not group.full()
    group.add(uuid.uuid4(), texts_of(1, 1))
    assert group.full()
    empty = embed_group.GroupEmbedClient(Recording(), settings)
    for _ in range(63):
        empty.add(uuid.uuid4(), [])
    assert not empty.full()
    empty.add(uuid.uuid4(), [])
    assert empty.full()


def test_327_a_text_not_in_the_group_is_asked_for_alone(settings):
    client = Recording()
    group = embed_group.GroupEmbedClient(client, settings)
    group.add(uuid.uuid4(), ["bilinen"])
    run(group.flush())
    got = run(group.embed(["bilinen", "yeni metin"]))
    assert client.requests == [["bilinen"], ["yeni metin"]]
    assert got == FakeEmbedder("fake", 8).encode(["bilinen", "yeni metin"])


def test_327_the_truncated_flag_comes_with_the_vector(settings):
    class Cuts(Recording):
        async def embed(self, texts):
            self.requests.append(list(texts))
            out = self._fake.encode(texts)
            return Embeddings(out.dense, out.sparse, ["uzun" in t for t in texts])

    group = embed_group.GroupEmbedClient(Cuts(), settings)
    group.add(uuid.uuid4(), ["kisa", "uzun metin"])
    run(group.flush())
    assert run(group.embed(["uzun metin", "kisa"])).truncated == [True, False]


def test_327_a_failed_group_call_fails_only_the_document_that_breaks_it(settings, caplog):
    client = Recording(poison="zehir")
    group = embed_group.GroupEmbedClient(client, settings)
    good, bad = uuid.uuid4(), uuid.uuid4()
    group.add(good, ["temiz metin"])
    group.add(bad, ["zehir metin"])
    with caplog.at_level(logging.WARNING):
        run(group.flush())  # never raises: each document asks again for its own texts
    assert "embed_group_failed" in caplog.text and "zehir" not in caplog.text
    assert run(group.embed(["temiz metin"])).dense
    with pytest.raises(RuntimeError):
        run(group.embed(["zehir metin"]))
    assert client.requests == [["temiz metin", "zehir metin"], ["temiz metin"], ["zehir metin"]]


def test_327_clear_starts_a_new_group(settings):
    client = Recording()
    group = embed_group.GroupEmbedClient(client, settings)
    group.add(uuid.uuid4(), ["bir"])
    run(group.flush())
    first = group.id
    group.clear()
    assert group.id != first and not group.full()
    run(group.embed(["bir"]))
    assert client.requests == [["bir"], ["bir"]]


# --- 327: the window keeps the order of the documents ------------------------------------------


def test_327_window_records_in_the_order_of_the_items(settings):
    group = embed_group.GroupEmbedClient(Recording(), settings)
    recorded = []

    async def record(key, outcome):
        recorded.append((key, outcome.result, outcome.error))

    window = embed_group.Window(group, record)

    async def go():
        for key in "abcd":
            if key == "c":
                outcome = await embed_group.settle(lambda: _final("c"), 10)
            else:
                outcome = await embed_group.settle(lambda key=key: _later(group, key), 10)
            await window.put(key, outcome)
        await window.drain()

    run(go())
    # c ended in its first half; a and b were finished before it is recorded.
    assert recorded == [("a", "done a", None), ("b", "done b", None), ("c", "c", None),
                        ("d", "done d", None)]  # fmt: skip


async def _final(value):
    return value


async def _later(group, key):
    async def finish():
        await group.embed([f"text {key}"])
        return f"done {key}"

    return embed_group.Later(uuid.uuid4(), [f"text {key}"], finish)


def test_327_window_drains_when_full(settings):
    client = Recording()
    group = embed_group.GroupEmbedClient(
        client, settings.model_copy(update={"embed_batch_size": 2})
    )
    recorded = []

    async def record(key, outcome):
        recorded.append(key)

    window = embed_group.Window(group, record)

    async def go():
        for key in "abcde":
            await window.put(key, await embed_group.settle(lambda k=key: _later(group, k), 10))
            if key == "c":  # a went alone (the first item), b and c filled the group
                assert recorded == ["a", "b", "c"]
        await window.drain()

    run(go())
    assert recorded == list("abcde")
    assert [len(r) for r in client.requests] == [1, 2, 2]


def test_327_an_error_of_the_second_half_is_recorded_for_its_item(settings):
    group = embed_group.GroupEmbedClient(Recording(), settings)
    recorded = []

    async def record(key, outcome):
        recorded.append((key, type(outcome.error).__name__ if outcome.error else outcome.result))

    async def breaks():
        async def finish():
            raise ValueError("a sentence of the document")

        return embed_group.Later(uuid.uuid4(), [], finish)

    window = embed_group.Window(group, record)

    async def go():
        await window.put("a", await embed_group.settle(lambda: _later(group, "a"), 10))
        await window.put("b", await embed_group.settle(breaks, 10))
        await window.put("c", await embed_group.settle(lambda: _later(group, "c"), 10))
        await window.drain()

    run(go())
    assert recorded == [("a", "done a"), ("b", "ValueError"), ("c", "done c")]


def test_327_the_second_half_gets_what_is_left_of_the_item_time(settings, monkeypatch):
    """jobs.ITEM_TIMEOUT_S is the item's own time, both halves together."""
    monkeypatch.setattr(jobs, "ITEM_TIMEOUT_S", 0.5)
    group = embed_group.GroupEmbedClient(Recording(), settings)
    recorded = []

    async def record(key, outcome):
        recorded.append((key, outcome.expired))

    async def slow_first():
        await asyncio.sleep(0.3)

        async def finish():
            await asyncio.sleep(0.3)

        return embed_group.Later(uuid.uuid4(), [], finish)

    window = embed_group.Window(group, record)

    async def go():
        await window.put("a", await embed_group.settle(slow_first, jobs.ITEM_TIMEOUT_S))
        await window.drain()

    run(go())
    assert recorded == [("a", True)]


def test_327_an_error_raised_by_record_stops_the_window(settings):
    group = embed_group.GroupEmbedClient(Recording(), settings)

    class Stop(Exception):
        pass

    async def record(key, outcome):
        if key == "b":
            raise Stop()

    window = embed_group.Window(group, record)

    async def go():
        for key in "abc":
            await window.put(key, await embed_group.settle(lambda k=key: _later(group, k), 10))
        await window.drain()

    with pytest.raises(Stop):
        run(go())


# --- 326: the step timing log --------------------------------------------------------------------


def test_326_the_setting_is_off_by_default():
    assert Settings.model_fields["ingest_step_timing"].default is False


def test_326_off_measures_nothing(settings, caplog):
    assert step_timing.start(settings, uuid.uuid4()) is None
    # The logger by name: its INFO lines are seen only so (R-327-0001 NIT-1).
    with caplog.at_level(logging.INFO, logger="ffcore.knowledge.ingest"):
        with step_timing.active(None), step_timing.step("convert"):
            assert step_timing.current() is None
        step_timing.emit(None)
        step_timing.emit_group(
            settings, "g", texts=1, requests=1, failed=0, embed_ms=1, prepare_ms=1, documents=[]
        )
    assert caplog.records == []


def test_326_one_line_per_document_with_every_step(timed, caplog):
    document_id = uuid.UUID("abcdefab-cdef-abcd-efab-cdefabcdef03")
    steps = step_timing.start(timed, document_id)
    with step_timing.active(steps):
        for name in step_timing.STEPS:
            with step_timing.step(name):
                pass
    with caplog.at_level(logging.INFO, logger="ffcore.knowledge.ingest"):
        step_timing.emit(steps, group="g1")
    (line,) = [r.getMessage() for r in caplog.records]
    assert line.startswith(f"ingest_steps document={document_id} ")
    for name in ("convert", "mask", "chunk", "embed", "db", "vector"):
        assert f" {name}_ms=" in line
    assert line.endswith(" group=g1")


def test_326_a_step_in_a_thread_counts_for_its_document(timed):
    steps = step_timing.start(timed, uuid.uuid4())

    def work():
        with step_timing.step("convert"):
            import time

            time.sleep(0.05)

    async def go():
        with step_timing.active(steps):
            await asyncio.to_thread(work)

    run(go())
    assert steps.ms["convert"] >= 40


def test_326_the_group_line_names_its_documents_and_no_text(timed, caplog):
    client = Recording()
    group = embed_group.GroupEmbedClient(client, timed)
    # Letters in every part: the log scrubber masks runs of digits that look like a card number,
    # and a random id has them now and then.
    ids = [
        uuid.UUID("abcdefab-cdef-abcd-efab-cdefabcdef01"),
        uuid.UUID("abcdefab-cdef-abcd-efab-cdefabcdef02"),
    ]
    group.add(ids[0], ["gizli metin bir"], prepare_s=0.01)
    group.add(ids[1], ["gizli metin iki"])
    with caplog.at_level(logging.INFO, logger="ffcore.knowledge.ingest"):
        run(group.flush())
    (line,) = [r.getMessage() for r in caplog.records]
    assert line.startswith(f"ingest_embed_group group={group.id} texts=2 requests=1 failed=0 ")
    assert line.endswith(f"documents={ids[0]},{ids[1]}") and "gizli" not in line


def test_327_window_goes_ahead_only_after_a_success(settings):
    """04-8: five infrastructure errors in a row end a run and leave the rest as it was. A window
    that converted the next documents before it learned that the store is down would leave them
    half done (silver without gold, not searchable). So the first item, and each item after an
    error, is finished alone; after a success the window groups again."""
    client = Recording()
    group = embed_group.GroupEmbedClient(
        client, settings.model_copy(update={"embed_batch_size": 2})
    )
    started, recorded = [], []

    async def record(key, outcome):
        recorded.append((key, outcome.error is None))

    def item(key, fails=False):
        async def first():
            started.append((key, list(recorded)))

            async def finish():
                await group.embed([f"text {key}"])
                if fails:
                    raise RuntimeError("store down")
                return key

            return embed_group.Later(uuid.uuid4(), [f"text {key}"], finish)

        return first

    window = embed_group.Window(group, record)

    async def go():
        for key, fails in [("a", False), ("b", False), ("c", True), ("d", False), ("e", False)]:
            await window.put(key, await embed_group.settle(item(key, fails), 10))
        await window.drain()

    run(go())
    # a alone; b and c fill a group of two; c failed, so d alone; e may wait for a group again.
    assert started == [
        ("a", []),
        ("b", [("a", True)]),
        ("c", [("a", True)]),
        ("d", [("a", True), ("b", True), ("c", False)]),
        ("e", [("a", True), ("b", True), ("c", False), ("d", True)]),
    ]
    assert [len(r) for r in client.requests] == [1, 2, 1, 1]


def test_327_window_sends_its_group_when_the_oldest_has_waited_long_enough(settings, monkeypatch):
    """K-106-0076: a group is sent at the latest GROUP_WAIT_S (60 s) after its first item
    waits, so the progress lags and a cut job does again at most that much work."""
    assert embed_group.GROUP_WAIT_S == 60
    monkeypatch.setattr(embed_group, "GROUP_WAIT_S", 0.2)
    client = Recording()
    group = embed_group.GroupEmbedClient(client, settings)
    recorded = []

    async def record(key, outcome):
        recorded.append(key)

    async def slow(key):
        await asyncio.sleep(0.15)
        return await _later(group, key)

    window = embed_group.Window(group, record)

    async def go():
        for key in "abcde":
            await window.put(key, await embed_group.settle(lambda k=key: slow(k), 10))
        await window.drain()

    run(go())
    # a alone (the first item); b waits; when d comes b has waited 0.3 s: b, c and d go; e last.
    assert recorded == list("abcde")
    assert [len(r) for r in client.requests] == [1, 3, 1]


# --- R-327-0001 ------------------------------------------------------------------------------


def test_327_a_waiting_group_is_sent_while_a_slow_item_runs(settings, monkeypatch):
    """MAJOR-1: GROUP_WAIT_S is a timer. The waiting items are finished when it runs out, also
    while the next item is still in its first half (a slow conversion), not after it."""
    monkeypatch.setattr(embed_group, "GROUP_WAIT_S", 0.2)
    group = embed_group.GroupEmbedClient(Recording(), settings)
    recorded, finished, began = [], {}, {}

    async def record(key, outcome):
        recorded.append((key, outcome.error is None))

    def item(key, seconds=0.0):
        async def first():
            if seconds:
                await asyncio.sleep(seconds)

            async def finish():
                finished[key] = asyncio.get_running_loop().time()
                return await group.embed([f"text {key}"])

            began[key] = asyncio.get_running_loop().time()
            return embed_group.Later(uuid.uuid4(), [f"text {key}"], finish)

        return first

    window = embed_group.Window(group, record)

    async def go():
        await window.run("a", item("a"), 10)  # the first item: alone
        await window.run("b", item("b"), 10)  # waits for its group
        await window.run("c", item("c", 1.0), 10)  # a slow first half
        await window.drain()

    run(go())
    assert recorded == [("a", True), ("b", True), ("c", True)]
    assert finished["b"] - began["b"] < 0.6, finished["b"] - began["b"]


def test_327_an_item_whose_first_half_fails_is_recorded_by_run(settings):
    group = embed_group.GroupEmbedClient(Recording(), settings)
    recorded = []

    async def record(key, outcome):
        recorded.append((key, type(outcome.error).__name__ if outcome.error else outcome.result))

    async def breaks():
        raise ValueError("a sentence of the document")

    window = embed_group.Window(group, record)

    async def go():
        await window.run("a", lambda: _later(group, "a"), 10)
        await window.run("b", lambda: _later(group, "b"), 10)
        await window.run("c", breaks, 10)
        await window.drain()

    run(go())
    assert recorded == [("a", "done a"), ("b", "done b"), ("c", "ValueError")]


class Stop(Exception):
    pass


def test_327_the_items_left_when_the_run_stops_are_given_up_aloud(settings):
    """MAJOR-2: when `record` stops the run (04-8), the items still waiting in the window are not
    left half done in silence: each is handed to `abandon`, in order, then the error goes on."""
    group = embed_group.GroupEmbedClient(Recording(), settings)
    recorded, abandoned = [], []

    async def record(key, outcome):
        recorded.append(key)
        if key == "c":
            raise Stop()

    async def abandon(key, later):
        abandoned.append((key, later.document_id))

    window = embed_group.Window(group, record, abandon)
    ids = {}

    async def go():
        for key in "abcde":
            outcome = await embed_group.settle(lambda k=key: _later(group, k), 10)
            ids[key] = outcome.result.document_id
            await window.put(key, outcome)
        await window.drain()

    with pytest.raises(Stop):
        run(go())
    assert recorded == ["a", "b", "c"]
    assert abandoned == [("d", ids["d"]), ("e", ids["e"])]


def test_327_a_stop_while_an_item_runs_gives_that_item_up_too(settings, monkeypatch):
    """The timer finishes the waiting items while the next one runs; when that stops the run, the
    running item ends its first half as it would have and is given up as well."""
    monkeypatch.setattr(embed_group, "GROUP_WAIT_S", 0.1)
    group = embed_group.GroupEmbedClient(Recording(), settings)
    recorded, abandoned = [], []

    async def record(key, outcome):
        recorded.append(key)
        if key == "b":
            raise Stop()

    async def abandon(key, later):
        abandoned.append(key)

    async def slow():
        await asyncio.sleep(0.5)
        return await _later(group, "c")

    window = embed_group.Window(group, record, abandon)

    async def go():
        await window.run("a", lambda: _later(group, "a"), 10)
        await window.run("b", lambda: _later(group, "b"), 10)
        await window.run("c", slow, 10)

    with pytest.raises(Stop):
        run(go())
    assert (recorded, abandoned) == (["a", "b"], ["c"])


def test_327_a_document_too_big_for_what_is_left_is_not_taken_ahead(settings):
    """MINOR-1: the gold run embeds ahead within the first document's own time; a document whose
    texts do not fit what is left of the group waits for its own group (an empty group takes any
    document: its own texts are its own time)."""
    group = embed_group.GroupEmbedClient(
        Recording(), settings.model_copy(update={"embed_batch_size": 4})
    )
    assert group.fits(texts_of(1, 9))
    group.add(uuid.uuid4(), texts_of(1, 1))
    assert group.fits(texts_of(2, 3))
    assert not group.fits(texts_of(2, 4))
    # A text the group holds already takes no room.
    assert group.fits(texts_of(1, 1) + texts_of(2, 3))
