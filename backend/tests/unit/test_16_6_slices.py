"""16-6 (BUG-288) without a database: a silver run and a reindex go on in slices, a run that
meets the job limit ends with a code, a long run that goes on is not abandoned. The same rules
against Postgres: tests/integration/test_16_6_long_layer_runs.py."""

import asyncio
import importlib
import json
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import select
from sqlalchemy.dialects import postgresql

from ffcore.core.config import get_settings
from ffcore.knowledge import ingest, jobs
from ffcore.models.knowledge import Document
from ffcore.models.sources import DataSource, SourceSyncState, SyncRun
from ffcore.sources import engine
from ffcore.sources.base import SourceError

NAMES = [f"b{n}" for n in range(5)]


@pytest.fixture
def worker(monkeypatch):
    """The ingest worker's module; it needs a Redis address to import, never a connection."""
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:1/0")
    get_settings.cache_clear()
    yield importlib.import_module("ffcore.knowledge.worker")
    get_settings.cache_clear()


class Session:
    """The rows `run_layer` touches: one run, its source, its layer's state."""

    def __init__(self, world):
        self.world = world

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def get(self, model, key, with_for_update=False):
        return self.world.rows.get(model)

    async def scalar(self, statement):
        return self.world.rows[SyncRun].cancel_requested

    def add(self, row):
        self.world.rows[type(row)] = row

    async def commit(self):
        pass

    def expunge_all(self):
        pass


class Queue:
    def __init__(self):
        self.jobs = []

    async def enqueue(self, *job):
        self.jobs.append(job)


class Driver:
    async def aclose(self):
        pass


@pytest.fixture
def world(monkeypatch):
    # One at a time (320b): these tests state the order of one slice's items one by one.
    source = DataSource(id=uuid.uuid4(), kb_id=uuid.uuid4(), parallel_documents=1)
    run = SyncRun(
        id=uuid.uuid4(),
        data_source_id=source.id,
        layer="silver",
        mode="full",
        status="queued",
        cancel_requested=False,
        errors=[],
        **dict.fromkeys(
            ("listed", "added", "updated", "deleted", "skipped", "reused", "unchanged"), 0
        ),
    )
    w = SimpleNamespace(
        rows={SyncRun: run, DataSource: source},
        run=run,
        queue=Queue(),
        seen=[],
        fail=set(),
        opened=0,
    )

    async def alive(source):
        return True

    async def items(source_id, full, after):
        return [
            SimpleNamespace(id=name, external_id=name)
            for name in NAMES
            if after is None or name > after
        ]

    async def open_items(source_id):
        w.opened += 1

    async def item(row, *args):
        w.seen.append(row.external_id)
        if row.external_id in w.fail:
            raise SourceError("item_malformed", "broken")
        return True

    monkeypatch.setattr(engine, "_open_items", open_items)
    monkeypatch.setattr(engine.db, "session_scope", lambda: Session(w))
    monkeypatch.setattr(engine, "_kb_alive", alive)
    monkeypatch.setattr(engine, "make_driver", lambda *a, **k: Driver())
    monkeypatch.setattr(engine, "_silver_items", items)
    monkeypatch.setattr(engine, "_silver_item", item)
    return w


def layer(w, slice_s=0.0):
    return engine.run_layer(
        w.run.id,
        settings=None,
        store=None,
        embed_client=None,
        ingest_queue=w.queue,
        slice_s=slice_s,
    )


def rest(w):
    """The messages the run put on the queue, until there is none."""
    results = []
    while w.queue.jobs:
        assert w.queue.jobs.pop(0) == (engine.SOURCE_LAYER_JOB, str(w.run.id))
        results.append(asyncio.run(layer(w)))
    return results


def test_16_6_silver_goes_on_in_slices_as_one_run(world):
    w = world
    first = asyncio.run(layer(w))
    started = w.run.started_at
    assert (first["status"], w.run.status, w.run.listed) == ("running", "running", 1)
    results = rest(w)
    assert [r["status"] for r in results] == ["running"] * 3 + ["completed"]
    assert w.seen == NAMES and (w.run.listed, w.run.added) == (5, 5)
    assert w.run.started_at == started
    assert w.rows[SourceSyncState].cursor == started.isoformat()


def test_16_6_an_item_error_stays_and_is_not_tried_twice(world):
    w = world
    w.fail = {"b1"}
    asyncio.run(layer(w))
    rest(w)
    assert w.seen == NAMES and (w.run.status, w.run.added) == ("completed", 4)
    assert [e["external_id"] for e in w.run.errors] == ["b1"]
    assert w.rows[SourceSyncState].cursor is None


def test_16_6_only_one_message_works_on_a_run(world):
    w = world

    async def both():
        return await asyncio.gather(layer(w, 600), layer(w, 600), return_exceptions=True)

    results = asyncio.run(both())
    assert [r.code for r in results if isinstance(r, SourceError)] == ["run_not_queued"]
    assert w.seen == NAMES
    with pytest.raises(SourceError):  # a late message of a finished run
        asyncio.run(layer(w))


def test_16_6_cancel_between_slices(world):
    w = world
    asyncio.run(layer(w))
    w.run.cancel_requested = True
    assert rest(w) == [{"status": "cancelled"}]
    assert (w.run.status, w.run.listed) == ("cancelled", 1)


def interrupt(w, monkeypatch, job_limit):
    """The worker cancels the job while `b2` is processed."""
    task = None

    async def item(row, *args):
        if row.external_id == "b2":
            task.cancel()
            await asyncio.sleep(30)
        return True

    async def go():
        nonlocal task
        task = asyncio.create_task(layer(w, 600))
        with pytest.raises(asyncio.CancelledError):
            await task

    with monkeypatch.context() as patched:
        patched.setattr(engine, "_silver_item", item)
        patched.setattr(jobs, "INGEST_JOB_TIMEOUT_S", job_limit)
        asyncio.run(go())


def test_16_6_the_job_limit_ends_the_run_with_a_code(world, monkeypatch):
    w = world
    interrupt(w, monkeypatch, job_limit=0)
    assert (w.run.status, w.run.error, w.run.listed) == ("failed", "run_timeout", 2)
    assert w.run.ended_at is not None


def test_16_6_a_worker_restart_goes_on_with_the_same_run(world, monkeypatch):
    w = world
    interrupt(w, monkeypatch, job_limit=3600)
    assert (w.run.status, w.run.listed) == ("running", 2)
    asyncio.run(layer(w, 600))  # arq runs the job again
    assert w.seen == NAMES[2:] and (w.run.status, w.run.listed) == ("completed", 5)


def test_16_6_an_item_has_a_limit_of_its_own(world, monkeypatch):
    w = world

    async def item(row, *args):
        if row.external_id == "b0":
            await asyncio.sleep(30)
        return True

    monkeypatch.setattr(engine, "_silver_item", item)
    monkeypatch.setattr(jobs, "ITEM_TIMEOUT_S", 0.05)
    asyncio.run(layer(w, 600))
    assert (w.run.status, w.run.listed, w.run.added) == ("completed", 5, 4)
    assert [e["code"] for e in w.run.errors] == ["item_timeout"]


def test_16_6_a_queue_that_refuses_the_rest_ends_the_run(world, monkeypatch):
    w = world

    async def refuse(*job):
        raise RuntimeError("redis down")

    monkeypatch.setattr(w.queue, "enqueue", refuse)
    assert asyncio.run(layer(w)) == {"status": "failed", "error": "enqueue_failed"}
    assert (w.run.status, w.run.error) == ("failed", "enqueue_failed")


def test_16_6_last_activity_is_the_last_slice(world):
    w = world
    asyncio.run(layer(w))
    old = datetime.now(UTC) - timedelta(hours=40)
    w.run.started_at = old
    at, waiting = asyncio.run(engine.last_activity(Session(w), w.run))
    assert at > old + timedelta(hours=39) and waiting
    # The progress of another run says nothing about this one.
    state = w.rows[SourceSyncState]
    state.cursor = json.dumps({**json.loads(state.cursor), "run": str(uuid.uuid4())})
    assert asyncio.run(engine.last_activity(Session(w), w.run)) == (old, False)


def test_16_6_a_slice_and_its_last_item_fit_the_job_limit(worker):
    assert worker.WorkerSettings.job_timeout == jobs.INGEST_JOB_TIMEOUT_S
    assert jobs.SLICE_S + jobs.ITEM_TIMEOUT_S < jobs.INGEST_JOB_TIMEOUT_S


# --- 16-5 r1 (MINOR-5) ---------------------------------------------------------------------


def test_16_5_r1_a_later_error_does_not_hide_the_refused_sign_in(world, monkeypatch):
    """The schedule stops on the run's `source_auth_failed`; an error after it must not hide it."""
    w = world

    class Refused(Driver):
        async def count(self):
            return 5

        async def list_changes(self, since):
            raise SourceError("source_auth_failed", "401")
            yield

    async def prune(*args):
        return SimpleNamespace(decision="listing_failed", ratio=None)

    async def reresolve(ctx, store):
        ctx.stats.error("b0", "acl_update_failed", "store_unavailable")

    async def nothing(*args):
        return False

    w.run.layer, w.run.mode, w.run.status = "raw", "delta", "running"
    monkeypatch.setattr(Session, "flush", nothing, raising=False)
    monkeypatch.setattr(engine, "_prune", prune)
    monkeypatch.setattr(engine, "_reresolve_acl", reresolve)
    monkeypatch.setattr(engine, "_pending_silver", nothing)
    ctx = engine._RawContext(w.run, w.rows[DataSource], None, Refused(), [], {}, engine.Stats())
    asyncio.run(engine._raw(ctx, store=None, ingest_queue=w.queue))
    assert (w.run.status, w.run.error) == ("failed", "source_auth_failed")
    assert [e["code"] for e in w.run.errors] == ["source_auth_failed", "acl_update_failed"]


# --- reindex -------------------------------------------------------------------------------


def documents(n):
    start = datetime(2026, 12, 1, tzinfo=UTC)
    return [(uuid.uuid4(), start + timedelta(minutes=m)) for m in range(n)]


def test_16_6_a_reindex_slice_says_where_the_next_one_goes_on():
    rows, done = documents(3), []

    async def one(document_id):
        done.append(document_id)
        return SimpleNamespace(reused=1, embedded=2)

    async def go():
        first = await ingest._reindex_slice(rows, one, None, 0)
        second = await ingest._reindex_slice(rows[1:], one, first.position, 0)
        whole = await ingest._reindex_slice(rows, one, None, None)
        return first, second, whole

    first, second, whole = asyncio.run(go())
    assert (first.documents, first.reused, first.embedded) == (1, 1, 2)
    until = rows[-1][1].isoformat()
    assert first.position == f"{until}|{rows[0][1].isoformat()}|{rows[0][0]}"
    assert second.position == f"{until}|{rows[1][1].isoformat()}|{rows[1][0]}"
    assert (whole.documents, whole.position) == (3, None)
    assert done == [rows[0][0], rows[1][0], *(r[0] for r in rows)]


def test_16_6_the_position_is_a_stable_place_in_the_order():
    ((document_id, at),) = documents(1)
    position = f"{(at + timedelta(days=1)).isoformat()}|{at.isoformat()}|{document_id}"
    sql = str(ingest._after(select(Document.id), position).compile(dialect=postgresql.dialect()))
    assert "(documents.created_at, documents.id) > (" in sql
    assert "documents.created_at <= " in sql
    assert sql.endswith("ORDER BY documents.created_at, documents.id")
    assert "WHERE" not in str(ingest._after(select(Document.id), None))


def test_16_6_reindex_job_queues_the_rest_once(worker, monkeypatch):
    calls, queued = [], {}

    async def gold(kb_id, **kwargs):
        calls.append(kwargs["position"])
        report = ingest.ReindexReport(documents=2, reused=1, embedded=1)
        report.position = "p" if len(calls) < 3 else None
        return report

    class Redis:
        async def enqueue_job(self, function, *args, _job_id, _queue_name):
            if _job_id in queued:
                return None
            queued[_job_id] = (_queue_name, function, args)
            return object()

    monkeypatch.setattr(ingest, "reindex_gold", gold)
    monkeypatch.setattr(ingest, "HttpEmbedClient", lambda settings: None)
    monkeypatch.setattr(worker, "get_vector_store", lambda settings: None)
    monkeypatch.setattr(worker, "get_settings", lambda: SimpleNamespace(arq_queue_ingest="ingest"))

    async def no_status(self, *args, **kwargs):  # 10-5: tested on a database
        return None

    for name in ("start", "write"):
        monkeypatch.setattr(worker.reindex_status.Tracker, name, no_status)
    ctx, kb = {"redis": Redis(), "job_id": "root"}, str(uuid.uuid4())
    first = asyncio.run(worker.reindex_job(ctx, kb, "gold", True))
    again = asyncio.run(worker.reindex_job(ctx, kb, "gold", True))  # arq ran the job again
    assert first == again and first["finished"] is False
    assert list(queued) == ["root:1"]
    queue, function, args = queued["root:1"]
    assert (queue, function) == ("ingest", "reindex_job")
    assert args[:5] == (kb, "gold", True, False, None)
    last = asyncio.run(worker.reindex_job({**ctx, "job_id": "root:1"}, *args))
    assert last == {"documents": 4, "reused": 2, "embedded": 2, "failed": 0, "finished": True}
    assert calls == [None, None, "p"]
