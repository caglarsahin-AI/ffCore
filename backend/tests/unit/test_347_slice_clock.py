"""FOLLOWUP-347 without a database: a slice never meets the worker's job limit because of embedding.

The embedding of a silver document's group was in nobody's time: three large documents in flight
(or one very large one) kept the job at work past INGEST_JOB_TIMEOUT_S and arq ended the whole
rebuild. Now no embedding request starts after jobs.EMBED_STOP_S; a document that is not done then
is carried to the next slice with the vectors it has. The time here is a counter: a request takes
0.43 s a text, as PayCore measured, and nothing really waits. The same rules against Postgres:
tests/integration/test_347_long_embedding.py.
"""

import asyncio
import json
import uuid
from collections import Counter
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from ffcore.knowledge import ahead, embed_group, ingest, jobs
from ffcore.knowledge.embed import Embeddings
from ffcore.knowledge.embed_group import EmbeddingPaused, GroupEmbedClient, Later, SliceClock
from ffcore.sources import engine

A_TEXT_S = 0.43


class Time:
    def __init__(self):
        self.now = 1000.0

    def monotonic(self):
        return self.now

    perf_counter = monotonic


@pytest.fixture
def clock_time(monkeypatch):
    fake = Time()
    for module in (embed_group, ingest, ahead):
        monkeypatch.setattr(module, "time", fake)
    return fake


class Client:
    """The embedding service: `cost` seconds a request (None: by its texts)."""

    model = "fake"

    def __init__(self, time, cost=None, broken=lambda request: False):
        self.time, self.cost, self.broken = time, cost, broken
        self.requests: list[list[str]] = []
        self.starts: list[float] = []

    async def embed(self, texts):
        self.requests.append(list(texts))
        self.starts.append(self.time.now)
        await asyncio.sleep(0)
        self.time.now += A_TEXT_S * len(texts) if self.cost is None else self.cost
        if self.broken(len(self.requests)):
            raise RuntimeError("internal embed failed: 503")
        n = len(texts)
        return Embeddings([[0.0]] * n, [{}] * n, [False] * n)

    @property
    def texts(self):
        return Counter(text for request in self.requests for text in request)


class Rebuild:
    """A silver rebuild of documents with that many chunks, slice by slice."""

    def __init__(self, time, client, chunks, width, settings, convert_s=0.0):
        self.time, self.client, self.settings = time, client, settings
        start = datetime(2026, 12, 18, tzinfo=UTC)
        self.rows = [(uuid.uuid4(), start + timedelta(seconds=n)) for n in range(len(chunks))]
        self.texts = {
            row[0]: [f"{n}-{i}" for i in range(size)]
            for n, (row, size) in enumerate(zip(self.rows, chunks, strict=True))
        }
        self.lanes = {row[0]: ("source", width) for row in self.rows}
        self.convert_s = convert_s
        self.stored: dict = {row[0]: set() for row in self.rows}
        self.converted, self.done = Counter(), []
        self.seconds: list[float] = []
        self.began: list[float] = []
        self.carried: list[int] = []
        self.failed = 0

    async def slice(self, position):
        clock = SliceClock.start()
        group = GroupEmbedClient(self.client, self.settings, clock)
        at = ingest.read_position(position)
        carried = [row for row in self.rows if at and row[0] in at.carried]
        rest = [row for row in self.rows if at is None or row[1] > at.created_at]

        async def one(document_id):
            resumed = document_id in {row[0] for row in carried}
            if not resumed:
                self.converted[document_id] += 1
                self.time.now += self.convert_s
            wanted = self.texts[document_id]

            async def finish():
                try:
                    for start in range(0, len(wanted), 64):
                        part = wanted[start : start + 64]
                        await group.embed([t for t in part if t not in self.stored[document_id]])
                except EmbeddingPaused:
                    self.stored[document_id] |= {t for t in wanted if group.held(t)}
                    raise
                self.done.append(document_id)
                return SimpleNamespace(reused=0, embedded=len(wanted))

            missing = [t for t in wanted if t not in self.stored[document_id]]
            return Later(document_id, missing, finish, fresh=not resumed)

        began = self.time.now
        self.began.append(began)
        try:
            return await ingest._reindex_slice(
                carried + rest,
                one,
                position,
                jobs.SLICE_S,
                group=group,
                lanes=self.lanes,
                clock=clock,
                carried=[row[0] for row in carried],
            )
        finally:
            self.seconds.append(self.time.now - began)

    async def run(self, limit=100):
        position, documents = None, 0
        for _ in range(limit):
            report = await self.slice(position)
            documents += report.documents
            self.failed += report.failed
            position = report.position
            if position is None:
                return documents
            self.carried.append(len(ingest.read_position(position).carried))
        raise AssertionError(f"no end after {limit} slices")


@pytest.fixture
def statuses(monkeypatch):
    seen = []

    async def set_status(document_id, status, error):
        seen.append((document_id, status, (error or "").split(":")[0]))

    monkeypatch.setattr(ingest, "_set_status", set_status)
    return seen


@pytest.mark.parametrize("width", [3, 1])
def test_347_large_documents_in_flight_stay_under_the_job_limit(
    clock_time, statuses, settings, width
):
    """Six documents of 3,500 chunks: 1,505 s of embedding each."""
    client = Client(clock_time)
    work = Rebuild(clock_time, client, [3500] * 6, width, settings)
    assert asyncio.run(work.run()) == 6
    assert (work.failed, statuses) == (0, [])
    assert max(work.seconds) <= jobs.EMBED_STOP_S + 64 * A_TEXT_S < jobs.INGEST_JOB_TIMEOUT_S
    # Each document converted once, counted once; each text asked for once.
    assert set(work.converted.values()) == {1} and len(work.converted) == 6
    assert sorted(work.done) == sorted(row[0] for row in work.rows)
    assert set(client.texts.values()) == {1} and len(client.texts) == 6 * 3500
    assert max(work.carried) <= 2 * width - 1


@pytest.mark.parametrize("width", [3, 1])
def test_347_a_document_of_more_than_an_hour_is_finished(clock_time, statuses, settings, width):
    client = Client(clock_time)
    work = Rebuild(clock_time, client, [9000, 10, 10], width, settings)
    assert asyncio.run(work.run()) == 3
    assert work.failed == 0 and len(work.seconds) > 1
    assert max(work.seconds) < jobs.INGEST_JOB_TIMEOUT_S
    assert set(client.texts.values()) == {1} and len(client.texts) == 9020
    assert set(work.converted.values()) == {1}


def test_347_a_request_begun_just_before_the_stop_may_take_its_own_limit(
    clock_time, statuses, settings
):
    """The embedding client gives a request 900 s; it starts at 599 s at the latest."""
    client = Client(clock_time)
    work = Rebuild(clock_time, client, [4000], 1, settings, convert_s=jobs.EMBED_STOP_S - 1)
    client.cost = 900
    asyncio.run(work.slice(None))
    assert len(client.requests) == 1
    assert work.seconds == [jobs.EMBED_STOP_S - 1 + 900] and work.seconds[0] < 3600


def test_347_a_long_conversion_leaves_the_embedding_to_the_next_slice(
    clock_time, statuses, settings
):
    """Silver done is progress: the next slice goes on from it and converts nothing again."""
    client = Client(clock_time, cost=900)
    work = Rebuild(clock_time, client, [10], 1, settings, convert_s=jobs.ITEM_TIMEOUT_S)
    first = asyncio.run(work.slice(None))
    assert client.requests == [] and first.documents == 0
    second = asyncio.run(work.slice(first.position))
    assert (second.documents, second.failed, second.position) == (1, 0, None)
    assert work.converted[work.rows[0][0]] == 1 and max(work.seconds) < 3600


def test_347_texts_asked_alone_stop_at_the_same_time(clock_time, statuses, settings):
    """The group's request failed: the document asks alone, and that stops too."""
    client = Client(clock_time, broken=lambda request: request <= 141)  # the whole group call
    work = Rebuild(clock_time, client, [9000], 1, settings)
    first = asyncio.run(work.slice(None))
    assert work.seconds[0] < jobs.INGEST_JOB_TIMEOUT_S
    assert first.position is not None and (first.documents, first.failed) == (0, 0)


def test_347_a_slice_cannot_stop_before_it_got_anywhere(clock_time, settings):
    client = Client(clock_time)
    clock = SliceClock.start()
    clock_time.now += jobs.EMBED_STOP_S + 1
    group = GroupEmbedClient(client, settings, clock)
    asyncio.run(group.embed(["first"]))  # nothing done in this slice: asked all the same
    with pytest.raises(EmbeddingPaused):
        asyncio.run(group.embed(["second"]))
    assert client.requests == [["first"]]


def dead(time, cost):
    """A service that fails every request after `cost` seconds (900: it hangs)."""
    client = Client(time, cost=cost, broken=lambda request: True)
    real = client.embed

    async def embed(texts):
        try:
            return await real(texts)
        except RuntimeError as exc:
            raise ingest.EmbeddingFailed("RuntimeError") from exc

    client.embed = embed
    return client


@pytest.mark.parametrize("width", [1, 3])
@pytest.mark.parametrize("cost", [900, 600, 60])
@pytest.mark.parametrize("chunks", [[256, 10, 10], [9000, 10, 10], [640] * 8])
def test_347_a_dead_service_never_takes_a_slice_past_the_job_limit(
    clock_time, statuses, settings, chunks, cost, width
):
    """R-347-0001 MAJOR-1: a carried document of several requests. A slice that got nowhere may
    ask once after its embedding time, not once a request of the group or a carried document."""
    client = dead(clock_time, cost)
    work = Rebuild(clock_time, client, chunks, width, settings)
    if len(chunks) >= 5:
        with pytest.raises(ingest.ReindexStopped) as stopped:
            asyncio.run(work.run(limit=40))
        assert stopped.value.code == "embedding_failed"  # 04-8
    else:
        assert asyncio.run(work.run(limit=40)) == work.failed == len(chunks)
    assert {s for _, s, _ in statuses} <= {"failed"}
    assert max(work.seconds) <= jobs.EMBED_STOP_S + 2 * 900 < jobs.INGEST_JOB_TIMEOUT_S
    for began, seconds in zip(work.began, work.seconds, strict=True):
        late = [s for s in client.starts if began + jobs.EMBED_STOP_S <= s < began + seconds]
        assert len(late) <= 1


def test_347_a_request_ends_with_the_slice(settings):
    """Whatever limit the embedding client has: no request outlasts the slice's whole time."""

    class Hangs:
        model = "fake"

        async def embed(self, texts):
            await asyncio.sleep(30)

    async def go():
        now = embed_group.time.monotonic()
        group = GroupEmbedClient(Hangs(), settings, SliceClock(now + 5, now + 0.05))
        group.add(uuid.uuid4(), ["a"])
        await group.flush()
        with pytest.raises(TimeoutError):
            await group.embed(["a"])

    asyncio.run(asyncio.wait_for(go(), 5))


def test_347_a_dead_service_does_not_go_round_for_ever(clock_time, statuses, settings):
    """Every request takes its 900 s and fails: five documents in a row end the rebuild (04-8),
    over several slices, each under the job limit."""
    client = dead(clock_time, 900)
    work = Rebuild(clock_time, client, [10] * 8, 3, settings)
    with pytest.raises(ingest.ReindexStopped) as stopped:
        asyncio.run(work.run(limit=20))
    assert stopped.value.code == "embedding_failed"
    assert [s for _, s, _ in statuses].count("failed") >= 5
    assert max(work.seconds) < jobs.INGEST_JOB_TIMEOUT_S


def test_347_without_slices_nothing_is_paused(clock_time, settings):
    client = Client(clock_time, cost=900)
    group = GroupEmbedClient(client, settings)
    for n in range(10):
        asyncio.run(group.embed([str(n)]))
    assert len(client.requests) == 10


def test_347_a_document_that_got_no_vector_is_seen_without_its_chunks(clock_time, settings):
    client = Client(clock_time)
    clock = SliceClock.start()
    group = GroupEmbedClient(client, settings, clock)
    first, second, empty = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    group.add(first, [f"a{n}" for n in range(64)])
    group.add(second, ["b"])
    group.add(empty, [])
    clock_time.now += jobs.EMBED_STOP_S - 1
    asyncio.run(group.flush())  # the first request begins in time, the second would not
    assert [group.untouched(d) for d in (first, second, empty)] == [False, True, False]


# --- the position ------------------------------------------------------------------------------

UNTIL, CREATED = "2026-12-18T10:00:00+00:00", "2026-12-18T09:00:00+00:00"


@pytest.mark.parametrize("end,in_a_row", [("", 0), ("|3", 3)])
def test_347_a_position_of_0_2_6_is_read(end, in_a_row):
    ident = uuid.uuid4()
    at = ingest.read_position(f"{UNTIL}|{CREATED}|{ident}{end}")
    assert (at.until.isoformat(), at.created_at.isoformat()) == (UNTIL, CREATED)
    assert (at.document_id, at.in_a_row, at.carried) == (ident, in_a_row, [])


def test_347_a_position_keeps_the_carried_documents():
    ident, carried = uuid.uuid4(), [uuid.uuid4(), uuid.uuid4()]
    plain = ingest.Position(
        datetime.fromisoformat(UNTIL), datetime.fromisoformat(CREATED), ident, 0, []
    )
    assert plain.write() == f"{UNTIL}|{CREATED}|{ident}"  # as before when nothing is carried
    full = ingest.Position(plain.until, plain.created_at, ident, 2, carried)
    assert ingest.read_position(full.write()) == full


def test_347_the_progress_of_0_2_6_is_read():
    old = {
        "run": "r", "after": "b1", "waiting": True, "at": "2026-12-18T10:00:00+00:00",
        "previous": None, "in_a_row": 1,
    }  # fmt: skip
    progress = engine._Progress.read(json.dumps(old))
    assert (progress.after, progress.in_a_row, progress.carried) == ("b1", 1, [])
    assert json.loads(progress.write()) == old
    progress.carried = ["x"]
    assert engine._Progress.read(progress.write()).carried == ["x"]


# --- the wait for the gold group's lock -----------------------------------------------------------


def test_347_a_wait_for_the_group_before_is_not_the_document_s_time():
    """Gold fills one group at a time; three large documents in a row: the third waited out its
    own limit behind the other two."""

    async def go():
        lock = asyncio.Lock()

        async def one():
            async with ahead.unhurried(lock):
                await asyncio.sleep(0.06)

        return await asyncio.gather(*(embed_group.settle(one, 0.1) for _ in range(4)))

    outcomes = asyncio.run(go())
    assert [o.error for o in outcomes] == [None] * 4
    assert max(o.seconds for o in outcomes) < 0.1
