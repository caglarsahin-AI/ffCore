"""16-6 r1 without a database: attachments are converted beside the event loop and within a time
budget, a waiting run lives as long as its message, a reindex gives up on one document only, and
a run's job is tried again when the database is away."""

import asyncio
import time
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from arq import Retry
from arq.constants import expires_extra_ms
from sqlalchemy.exc import OperationalError

from ffcore.core.config import Settings
from ffcore.knowledge import ingest, jobs
from ffcore.knowledge.convert.types import CONVERTED, ConversionResult
from ffcore.models.sources import SourceSyncState
from ffcore.sources import engine, scheduler
from tests.unit import test_16_6_slices
from tests.unit.test_16_6_slices import NAMES, Session, layer, rest

world = test_16_6_slices.world
worker = test_16_6_slices.worker
TEXT = "Bu belge için yeterince uzun ve anlaşılır bir deneme metni yazıldı. " * 5


class RowSession:
    def __init__(self):
        self.rows = []

    async def execute(self, statement):
        return None

    async def flush(self):
        return None

    def add(self, row):
        self.rows.append(row)


def blocking(seconds, done=None):
    """A converter that blocks its thread, like the real one (`asyncio.sleep` would not)."""

    def convert(path, name, settings):
        time.sleep(seconds)
        if done is not None:
            done.append(name)
        return ConversionResult(TEXT, "markdown", status=CONVERTED)

    return convert


def attachments(tmp_path, convert, count=1):
    names = [f"ek{n}.md" for n in range(count)]
    for name in names:
        (tmp_path / name).write_text(TEXT, "utf-8")
    session = RowSession()
    work = ingest._attachment_texts(
        session,
        SimpleNamespace(id=uuid.uuid4()),
        names,
        tmp_path,
        SimpleNamespace(text_normalize_tr=False),
        convert,
    )
    return session, work


# --- MAJOR-1 ---------------------------------------------------------------------------------


def test_16_6_r1_a_shutdown_is_heard_while_an_attachment_is_converted(tmp_path):
    async def go():
        _, work = attachments(tmp_path, blocking(3))
        task = asyncio.create_task(work)
        began = time.monotonic()
        await asyncio.sleep(0.2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        return time.monotonic() - began

    assert asyncio.run(go()) < 2


def test_16_6_r1_an_item_that_blocks_in_an_attachment_does_not_hold_the_rest(
    world, monkeypatch, tmp_path
):
    w = world

    async def item(row, *args):
        w.seen.append(row.external_id)
        if row.external_id == "b0":
            await attachments(tmp_path, blocking(2))[1]
        return True

    monkeypatch.setattr(engine, "_silver_item", item)
    monkeypatch.setattr(jobs, "ITEM_TIMEOUT_S", 0.3)
    asyncio.run(layer(w, 600))
    assert w.seen == NAMES and (w.run.status, w.run.added) == ("completed", 4)
    assert [e["code"] for e in w.run.errors] == ["item_timeout"]


def test_16_6_r1_a_restart_during_an_attachment_leaves_the_run_waiting(
    world, monkeypatch, tmp_path
):
    w = world

    async def item(row, *args):
        if row.external_id == "b2":
            await attachments(tmp_path, blocking(2))[1]
        return True

    async def go():
        task = asyncio.create_task(layer(w, 600))
        await asyncio.sleep(0.3)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    with monkeypatch.context() as patched:
        patched.setattr(engine, "_silver_item", item)
        asyncio.run(go())
    assert (w.run.status, w.run.listed) == ("running", 2)
    asyncio.run(layer(w, 600))  # the next worker
    assert (w.run.status, w.run.listed) == ("completed", 5)


def test_16_6_r1_the_attachments_of_a_document_share_a_time_budget(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(jobs, "ATTACHMENTS_S", 0.5)
    done = []
    session, work = attachments(tmp_path, blocking(0.3, done), count=5)
    texts = asyncio.run(work)
    # The one that was running when the budget ended is finished; the rest is not started.
    assert done == ["ek0.md", "ek1.md"] and [name for name, _ in texts] == done
    assert [r.gate2_reason for r in session.rows[2:]] == ["attachment_budget"] * 3
    assert [r.gate2_status for r in session.rows[2:]] == ["skipped"] * 3
    assert "code=attachment_budget" in caplog.text and "ek2" not in caplog.text


def test_16_6_r1_a_document_with_its_attachments_fits_the_item_limit():
    """The page and the last attachment take their whole time limit, and embedding still fits."""
    default = {name: field.default for name, field in Settings.model_fields.items()}
    one = default["convert_timeout_seconds"] + default["convert_worker_start_timeout_seconds"]
    assert one + jobs.ATTACHMENTS_S + one < jobs.ITEM_TIMEOUT_S - 300


# --- MINOR-1, NOTE 2 ---------------------------------------------------------------------------


def waiting_since(w, hours):
    asyncio.run(layer(w))
    now = datetime.now(UTC)
    w.run.started_at = now - timedelta(hours=100)
    state = w.rows[SourceSyncState]
    progress = engine._Progress.read(state.cursor)
    progress.at = (now - timedelta(hours=hours)).isoformat()
    state.cursor = progress.write()
    return now, state, progress


@pytest.mark.parametrize(("hours", "dead"), [(14, False), (24, False), (26, True)])
def test_16_6_r1_a_waiting_run_lives_as_long_as_its_message(world, hours, dead):
    w = world
    now, *_ = waiting_since(w, hours)
    assert asyncio.run(scheduler.is_abandoned(Session(w), w.run, now)) is dead


def test_16_6_r1_a_run_whose_worker_died_is_given_up_after_13_hours(world):
    w = world
    now, state, progress = waiting_since(w, 14)
    progress.waiting = False  # a slice was at work
    state.cursor = progress.write()
    assert asyncio.run(scheduler.is_abandoned(Session(w), w.run, now)) is True


def test_16_6_r1_the_waiting_limit_covers_the_life_of_a_message():
    message = timedelta(milliseconds=expires_extra_ms)  # arq drops it after this
    assert message < scheduler.WAITING_ABANDON_AFTER <= message + timedelta(hours=2)


def test_16_6_r1_a_waiting_run_is_cancelled_at_once(world):
    w = world
    asyncio.run(layer(w))
    assert asyncio.run(engine.cancel_waiting(Session(w), w.run)) is True
    assert w.run.status == "cancelled" and w.run.ended_at is not None
    assert w.rows[SourceSyncState].cursor is None  # nothing of the run is left behind
    with pytest.raises(engine.SourceError) as refused:
        rest(w)
    assert refused.value.code == "run_not_queued" and w.seen == NAMES[:1]


def test_16_6_r1_a_run_at_work_is_not_cancelled_from_outside(world):
    w = world
    asyncio.run(engine._claim_layer(w.run.id))
    assert asyncio.run(engine.cancel_waiting(Session(w), w.run)) is False
    assert w.run.status == "running"


def test_16_6_r1_a_cancel_stops_between_two_items_of_a_slice(world, monkeypatch):
    w = world

    async def item(row, *args):
        w.seen.append(row.external_id)
        w.run.cancel_requested = row.external_id == "b1"
        return True

    monkeypatch.setattr(engine, "_silver_item", item)
    assert asyncio.run(layer(w, 600)) == {"status": "cancelled"}
    assert w.seen == NAMES[:2] and (w.run.status, w.run.listed) == ("cancelled", 2)


def test_16_6_r1_a_cancel_during_the_last_item_of_a_slice_does_not_wait(world, monkeypatch):
    w = world

    async def item(row, *args):
        w.run.cancel_requested = True
        return True

    monkeypatch.setattr(engine, "_silver_item", item)
    assert asyncio.run(layer(w)) == {"status": "cancelled"}
    assert w.run.status == "cancelled" and w.queue.jobs == []


# --- MINOR-2 -----------------------------------------------------------------------------------


def test_16_6_r1_a_reindex_gives_up_on_one_document_only(monkeypatch):
    rows = test_16_6_slices.documents(3)
    statuses = []

    async def one(document_id):
        if document_id == rows[0][0]:
            await asyncio.to_thread(time.sleep, 1)
        return SimpleNamespace(reused=1, embedded=0)

    async def set_status(document_id, status, error):
        statuses.append((document_id, status, error))

    monkeypatch.setattr(ingest, "_set_status", set_status)
    monkeypatch.setattr(jobs, "ITEM_TIMEOUT_S", 0.2)
    report = asyncio.run(ingest._reindex_slice(rows, one, None, 600, "timeout"))
    assert (report.documents, report.reused, report.position) == (3, 2, None)
    assert report.timeouts == [rows[0][0]]
    ((document_id, status, error),) = statuses
    assert (document_id, status) == (rows[0][0], "timeout") and error.startswith("item_timeout: ")


def test_16_6_r1_a_timeout_of_the_work_itself_is_not_the_item_limit(monkeypatch):
    ((document_id, at),) = test_16_6_slices.documents(1)
    statuses = []

    async def one(document_id):
        raise TimeoutError("the embedding service")

    async def set_status(document_id, status, error):
        statuses.append((document_id, status, error))

    # 04-8: an error of one document is written on it and does not end the rebuild.
    monkeypatch.setattr(ingest, "_set_status", set_status)
    report = asyncio.run(ingest._reindex_slice([(document_id, at)], one, None, 600, "timeout"))
    assert report.timeouts == [] and report.errors == {document_id: "ingest_failed"}
    assert statuses == [(document_id, "failed", "ingest_failed: TimeoutError")]


def test_16_6_r1_a_gold_run_records_the_document_it_gave_up(world, monkeypatch):
    w = world
    document_id = uuid.uuid4()
    w.run.layer = "gold"

    async def gold(kb_id, **kwargs):
        assert kwargs["document_ids"] == [document_id]
        return ingest.ReindexReport(documents=1, timeouts=[document_id])

    async def documents(source_id):
        return {document_id: "b0"}

    monkeypatch.setattr(ingest, "reindex_gold", gold)
    monkeypatch.setattr(engine, "_source_documents", documents)
    asyncio.run(layer(w))
    assert (w.run.status, w.run.listed, w.run.updated) == ("completed", 1, 0)
    assert [(e["external_id"], e["code"]) for e in w.run.errors] == [("b0", "item_timeout")]


# --- NOTE 3 ------------------------------------------------------------------------------------


def test_16_6_r1_a_run_is_tried_again_when_the_database_is_away(worker, monkeypatch):
    async def away(*args, **kwargs):
        raise OperationalError("SELECT 1", {}, ConnectionError("refused"))

    monkeypatch.setattr(engine, "wait_for_run", away)
    job = str(uuid.uuid4())
    for job_try in (1, 4):
        with pytest.raises(Retry) as again:
            asyncio.run(worker.source_layer_job({"job_try": job_try}, job))
        assert again.value.defer_score == job_try * 60_000
    with pytest.raises(OperationalError):  # arq's last try: fail loudly
        asyncio.run(worker.source_layer_job({"job_try": 5}, job))


# --- NOTE 5 ------------------------------------------------------------------------------------


def test_16_6_r1_a_gate1_rejection_leaves_no_gate2_result_of_before(monkeypatch, tmp_path):
    page = tmp_path / "page.md"
    page.write_text("x", "utf-8")
    document = SimpleNamespace(
        id=uuid.uuid4(),
        kb_id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        raw_path=str(page),
        filename="page.md",
        meta={},
        gate0_status="ok",
        gate0_reason=None,
        gate2_status="flagged",
        gate2_reason="no_prose",
    )

    class Rows:
        async def get(self, model, key, with_for_update=False):
            return document if model is ingest.Document else SimpleNamespace(id=key, name="KB")

        async def execute(self, statement):
            return None

        async def flush(self):
            return None

        async def commit(self):
            return None

    class Store:
        def __init__(self, session):
            pass

        async def text_hash_owner(self, *args):
            return None

        async def replace_chunks(self, *args):
            return []

        async def delete_by_document(self, *args):
            return None

        async def delete_document_in_kb(self, *args):  # FOLLOWUP-331: what ingest calls
            return None

    @asynccontextmanager
    async def scope():
        yield Rows()

    monkeypatch.setattr(ingest.db, "session_scope", scope)
    monkeypatch.setattr(ingest, "PgKnowledgeStore", Store)
    monkeypatch.setattr(ingest.gates, "gate1", lambda *a, **k: ("skipped", "empty"))
    monkeypatch.setattr(ingest, "_frontmatter", lambda *a: "")
    monkeypatch.setattr(ingest, "normalizer_config_id", lambda settings: "format-v1")
    settings = SimpleNamespace(
        text_normalize_tr=False,
        allowed_languages=("tr",),
        knowledge_storage_dir=str(tmp_path / "storage"),
    )
    report = asyncio.run(
        ingest.ingest_document(
            document.id,
            settings=settings,
            store=Store(None),
            embed_client=SimpleNamespace(model="m"),
            convert=blocking(0),
            attachments=[],
        )
    )
    assert report.status == "skipped" and document.gate1_reason == "empty"
    assert (document.gate2_status, document.gate2_reason) == (None, None)
