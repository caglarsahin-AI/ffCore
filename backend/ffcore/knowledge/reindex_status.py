"""What the latest rebuild of a knowledge base does, or how it ended (10-5, FOLLOWUP-293).

One JSON record in `knowledge_bases.last_reindex`: ids, counts, times and an error code, never
content or a name. The API and the CLI write `queued`; the worker writes the rest. Only the
latest request is kept: a job writes to the record that carries its own id, so an older rebuild
that is still at work does not hide a newer one.

FOLLOWUP-323: the record is also the lock of its knowledge base. While it is queued or running and
not abandoned, a new request is refused (`reindex_running`); the check and the new record are one
transaction under the row lock. Other knowledge bases rebuild meanwhile. Abandoned is measured as a
data source run's (R-323-0001 MAJOR-1): a rebuild whose slice waits in the ingest queue (`waiting`;
a queued one, and one whose worker shut down, wait too) lives as long as arq keeps its message
(`jobs.WAITING_ABANDON_AFTER`); one at work until arq has stopped its slice for sure. A job whose
record was overtaken stops (`superseded`, a warning), so two rebuilds do not work on one knowledge
base. A cancel ends a waiting rebuild, and an abandoned one, at once; one at work stops after its
current document (`cancel_requested`).
"""

import asyncio
import logging
import time
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError

from ffcore.core import db
from ffcore.knowledge import ingest, jobs
from ffcore.models.knowledge import KnowledgeBase

log = logging.getLogger("ffcore.knowledge.reindex_status")

PROGRESS_S = 5  # the counters are written at most this often
# A slice at work writes between documents. arq stops it after the job timeout at the latest and
# `stopped()` then writes `failed`; without a write this long past that, its worker is gone.
RUNNING_ABANDON_AFTER = timedelta(seconds=jobs.INGEST_JOB_TIMEOUT_S + 600)
# A waiting slice lives as long as arq keeps its message in the queue, as a data source run's.
WAITING_ABANDON_AFTER = jobs.WAITING_ABANDON_AFTER
ACTIVE = ("queued", "running")


class ReindexRunning(ingest.ReindexRefused):
    def __init__(self) -> None:
        super().__init__(
            "reindex_running",
            "A rebuild of this knowledge base is queued or running; wait for it or cancel it.",
        )


class ReindexNotRunning(ingest.ReindexRefused):
    def __init__(self) -> None:
        super().__init__("reindex_not_running", "No rebuild of this knowledge base is open.")


class ReindexStop(Exception):
    """The job leaves its rebuild: `cancelled` (asked for) or `superseded` (a newer request took
    the record over). Raised between two documents only."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _record(job_id, layer, full, preset, documents, requested_at: str) -> dict:
    return {
        "job_id": job_id,
        "layer": layer,
        "full": full,
        "preset": preset,
        "status": "queued",
        "waiting": True,
        "documents": documents,
        "done": 0,
        "failed": 0,
        "requested_at": requested_at,
        "started_at": None,
        "updated_at": requested_at,
        "finished_at": None,
        "error": None,
    }


def waiting(record: dict) -> bool:
    """Nobody works on it: queued, or its next slice waits in the queue."""
    return record["status"] == "queued" or bool(record.get("waiting"))


def holds_lock(record: dict | None, now: datetime) -> bool:
    """A queued or running rebuild that is not abandoned."""
    if record is None or record["status"] not in ACTIVE:
        return False
    patience = WAITING_ABANDON_AFTER if waiting(record) else RUNNING_ABANDON_AFTER
    return now - datetime.fromisoformat(record["updated_at"]) < patience


def public(record: dict, admin: bool) -> dict:
    """The record as the API shows it: whether it holds the lock, counts for the admin only."""
    out = {**record, "locked": holds_lock(record, datetime.now(UTC))}
    if not admin:
        # 10-5 r1: they count documents the caller may not read (K-04a-0017).
        out.update(dict.fromkeys(("documents", "done", "failed")))
    return out


def _carried(record: dict) -> list[uuid.UUID]:
    return [uuid.UUID(c) for c in record.get("carried", ())]


async def _give_up(session, record: dict) -> dict:
    """347: the rebuild of this record does not go on. The documents it carried and did not finish
    are `failed` with `run_stopped`, and counted."""
    marked = len(await ingest.give_up_carried(session, _carried(record)))
    counts = {name: record[name] + marked for name in ("done", "failed")}
    return {**record, **counts, "carried": []}


async def claim(session, kb_id: uuid.UUID) -> None:
    """Before a rebuild is queued, in the transaction that then writes its record (`queued`):
    the row lock makes a second request wait for the first and then see its record."""
    if holds_lock(await _locked(session, kb_id), datetime.now(UTC)):
        raise ReindexRunning()


async def cancel(session, kb_id: uuid.UUID) -> dict:
    """The API's cancel, in the caller's transaction. Returns the record as it now is."""
    record = await _locked(session, kb_id)
    if record is None or record["status"] not in ACTIVE:
        raise ReindexNotRunning()
    now = _now()
    if waiting(record) or not holds_lock(record, datetime.now(UTC)):
        # Nobody works on it: its next job finds the record cancelled when it starts.
        record = await _give_up(session, record)
        record = {**record, "status": "cancelled", "finished_at": now, "updated_at": now}
    else:
        record = {**record, "cancel_requested": True}
    await _store(session, kb_id, record)
    return record


async def _locked(session, kb_id: uuid.UUID) -> dict | None:
    return await session.scalar(
        select(KnowledgeBase.last_reindex)
        .where(KnowledgeBase.id == kb_id)
        .with_for_update(key_share=True)
    )


async def _store(session, kb_id: uuid.UUID, record: dict) -> None:
    # `updated_at` of the knowledge base says when someone edited it: it stays.
    await session.execute(
        update(KnowledgeBase)
        .where(KnowledgeBase.id == kb_id)
        .values(last_reindex=record, updated_at=KnowledgeBase.updated_at)
        .execution_options(synchronize_session=False)
    )


async def queued(session, kb_id, job_id, layer, full, preset, documents) -> None:
    """After the job was queued, in the caller's transaction. A worker that was faster has
    written the job's record already: it stays."""
    current = await _locked(session, kb_id)
    if current is None or current["job_id"] != job_id:
        if current is not None:
            await _give_up(session, current)  # an abandoned one: before the new one works
        await _store(session, kb_id, _record(job_id, layer, full, preset, documents, _now()))


class Tracker:
    """The worker's side, for one slice of one rebuild. `done` and `failed` are what the slices
    before this one did."""

    def __init__(self, kb_id: uuid.UUID, job_id: str, done: int = 0, failed: int = 0):
        self.kb_id, self.job_id, self.base = kb_id, job_id, (done, failed)
        self.counts = {"done": done, "failed": failed}
        self.began = self.written = time.monotonic()
        self.stop: str | None = None
        self.overtaken_by: str | None = None  # the job whose record took this one's place
        self.carried: list[str] = []  # 347: what this slice carries to the next one
        # 347: what the record says was paused, also by a run of this same slice that was cut.
        self.unfinished: list[uuid.UUID] = []

    async def start(self, layer: str, full: bool, preset: str | None, enqueued: datetime) -> None:
        """The first slice. The record may still be the one of an earlier rebuild, when the API
        has not committed this request yet; a later request is left alone."""
        async with db.session_scope() as session:
            record = await _locked(session, self.kb_id)
            if record is not None and record["job_id"] == self.job_id:
                self.unfinished = _carried(record)
            documents = await ingest.reindex_document_count(
                self.kb_id, layer, full, preset, self.unfinished
            )
            if record is None or (
                record["job_id"] != self.job_id
                and datetime.fromisoformat(record["requested_at"]) < enqueued
            ):
                at = enqueued.isoformat()
                if record is not None:
                    await _give_up(session, record)
                record = _record(self.job_id, layer, full, preset, documents, at)
            if record["job_id"] != self.job_id:
                self.overtaken_by = record["job_id"]
                raise ReindexStop("superseded")  # FOLLOWUP-323: a newer request took over
            if record["status"] == "cancelled" or record.get("cancel_requested"):
                # R-323-0001 MINOR-3: also when arq runs the first slice again after a cancel.
                raise ReindexStop("cancelled")
            now = _now()
            changes = {"status": "running", "waiting": False, "started_at": now, "updated_at": now}
            counts = {"documents": documents, **self.counts}
            await _store(session, self.kb_id, {**record, **changes, **counts})
            await session.commit()

    async def resume(self) -> None:
        """A later slice (16-6), before its work: it is also a sign of life."""
        await self.write(waiting=False)
        self.check()

    def _count(self, report) -> None:
        self.counts = {
            "done": self.base[0] + report.documents,
            "failed": self.base[1] + report.failed,
        }
        self.carried = [str(c) for c in report.carried]

    async def progress(self, report) -> None:
        known = set(self.carried)
        self._count(report)
        # A document carried is written at once: whoever ends the rebuild has to know it.
        if time.monotonic() - self.written >= PROGRESS_S or not known.issuperset(self.carried):
            await self.write()
            self.check()

    def check(self) -> None:
        """Between two documents: leave the rebuild when it was cancelled or overtaken."""
        if self.stop is not None:
            raise ReindexStop(self.stop)

    async def write(self, **changes) -> None:
        async with db.session_scope() as session:
            record = await _locked(session, self.kb_id)
            if record is None or record["job_id"] != self.job_id:
                self.stop = "superseded"
                self.overtaken_by = record and record["job_id"]
            else:
                if record.get("cancel_requested") or record["status"] == "cancelled":
                    self.stop = "cancelled"
                    if record["status"] == "cancelled":
                        changes.pop("status", None)  # cancelled at once: it stays so
                record = {**record, **self.counts, **changes, "updated_at": _now()}
                # More than is carried now: the finished ones among them are never touched.
                record["carried"] = sorted({*record.get("carried", ()), *self.carried})
                self.unfinished = _carried(record)
                if record["status"] == "completed":
                    record["carried"] = []
                elif changes.get("finished_at"):
                    record = await _give_up(session, record)
                await _store(session, self.kb_id, record)
                await session.commit()
        self.written = time.monotonic()

    async def waits(self) -> None:
        """The slice ends and its rest goes to the end of the queue."""
        await self.write(waiting=True)

    async def cancelled(self) -> None:
        await self.write(status="cancelled", waiting=False, finished_at=_now())

    async def completed(self) -> None:
        await self.write(status="completed", waiting=False, finished_at=_now())

    async def stopped(self, exc: BaseException) -> None:
        """The job ends with an error. A worker that shuts down is no error: arq runs the job
        again, so the slice waits in the queue as one whose rest was put back (R-323-0002). The
        error itself is raised by the caller, also when this cannot be written."""
        code = getattr(exc, "code", None) or type(exc).__name__
        if isinstance(exc, SQLAlchemyError):
            code = "database_error"  # its own `code` is a page of SQLAlchemy's manual
        if isinstance(exc, asyncio.CancelledError):
            if time.monotonic() - self.began < jobs.INGEST_JOB_TIMEOUT_S - 5:
                try:
                    await self.waits()
                except Exception:
                    log.exception("reindex_status_not_written kb=%s", self.kb_id)
                return
            code = "run_timeout"
        if (report := getattr(exc, "report", None)) is not None:
            self._count(report)  # the document that stopped the slice was not reported yet
        try:
            await self.write(status="failed", waiting=False, error=str(code), finished_at=_now())
        except Exception:
            log.exception("reindex_status_not_written kb=%s", self.kb_id)
