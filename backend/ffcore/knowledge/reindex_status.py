"""What the latest rebuild of a knowledge base does, or how it ended (10-5, FOLLOWUP-293).

One JSON record in `knowledge_bases.last_reindex`: ids, counts, times and an error code, never
content or a name. The API and the CLI write `queued`; the worker writes the rest. Only the
latest request is kept: a job writes to the record that carries its own id, so an older rebuild
that is still at work does not hide a newer one. The record is for people; nothing else reads it.
"""

import asyncio
import logging
import time
import uuid
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError

from ffcore.core import db
from ffcore.knowledge import ingest, jobs
from ffcore.models.knowledge import KnowledgeBase

log = logging.getLogger("ffcore.knowledge.reindex_status")

PROGRESS_S = 5  # the counters are written at most this often


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _record(job_id, layer, full, preset, documents, requested_at: str) -> dict:
    return {
        "job_id": job_id,
        "layer": layer,
        "full": full,
        "preset": preset,
        "status": "queued",
        "documents": documents,
        "done": 0,
        "failed": 0,
        "requested_at": requested_at,
        "started_at": None,
        "updated_at": requested_at,
        "finished_at": None,
        "error": None,
    }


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
        await _store(session, kb_id, _record(job_id, layer, full, preset, documents, _now()))


class Tracker:
    """The worker's side, for one slice of one rebuild. `done` and `failed` are what the slices
    before this one did."""

    def __init__(self, kb_id: uuid.UUID, job_id: str, done: int = 0, failed: int = 0):
        self.kb_id, self.job_id, self.base = kb_id, job_id, (done, failed)
        self.counts = {"done": done, "failed": failed}
        self.began = self.written = time.monotonic()

    async def start(self, layer: str, full: bool, preset: str | None, enqueued: datetime) -> None:
        """The first slice. The record may still be the one of an earlier rebuild, when the API
        has not committed this request yet; a later request is left alone."""
        documents = await ingest.reindex_document_count(self.kb_id, layer, full, preset)
        async with db.session_scope() as session:
            record = await _locked(session, self.kb_id)
            if record is None or (
                record["job_id"] != self.job_id
                and datetime.fromisoformat(record["requested_at"]) < enqueued
            ):
                at = enqueued.isoformat()
                record = _record(self.job_id, layer, full, preset, documents, at)
            if record["job_id"] == self.job_id:
                now = _now()
                changes = {"status": "running", "started_at": now, "updated_at": now}
                counts = {"documents": documents, **self.counts}
                await _store(session, self.kb_id, {**record, **changes, **counts})
                await session.commit()

    def _count(self, report) -> None:
        self.counts = {
            "done": self.base[0] + report.documents,
            "failed": self.base[1] + report.failed,
        }

    async def progress(self, report) -> None:
        self._count(report)
        if time.monotonic() - self.written >= PROGRESS_S:
            await self.write()

    async def write(self, **changes) -> None:
        async with db.session_scope() as session:
            record = await _locked(session, self.kb_id)
            if record is not None and record["job_id"] == self.job_id:
                record = {**record, **self.counts, **changes, "updated_at": _now()}
                await _store(session, self.kb_id, record)
                await session.commit()
        self.written = time.monotonic()

    async def completed(self) -> None:
        await self.write(status="completed", finished_at=_now())

    async def stopped(self, exc: BaseException) -> None:
        """The job ends with an error. A worker that shuts down is no error: arq runs the job
        again. The error itself is raised by the caller, also when this cannot be written."""
        code = getattr(exc, "code", None) or type(exc).__name__
        if isinstance(exc, SQLAlchemyError):
            code = "database_error"  # its own `code` is a page of SQLAlchemy's manual
        if isinstance(exc, asyncio.CancelledError):
            if time.monotonic() - self.began < jobs.INGEST_JOB_TIMEOUT_S - 5:
                return
            code = "run_timeout"
        if (report := getattr(exc, "report", None)) is not None:
            self._count(report)  # the document that stopped the slice was not reported yet
        try:
            await self.write(status="failed", error=str(code), finished_at=_now())
        except Exception:
            log.exception("reindex_status_not_written kb=%s", self.kb_id)
