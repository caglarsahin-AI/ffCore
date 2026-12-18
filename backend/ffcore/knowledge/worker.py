"""Ingest worker: `arq ffcore.knowledge.worker.WorkerSettings` (queue `ingest`, C10).

Converts in its bounded process pool, gates and chunks, and asks the API for embeddings
(`POST /internal/embed`): this process never loads the embedding model (C10). A job for a
document row the API has not committed yet is retried a few times, then fails loudly.
"""

import asyncio
import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy.exc import SQLAlchemyError

from ffcore.core import db
from ffcore.core.config import get_settings, warn_removed_settings
from ffcore.core.logging import configure_logging
from ffcore.knowledge import ahead, ingest, jobs, name_masking, reindex_status
from ffcore.knowledge.embed_group import EmbeddingPaused, GroupEmbedClient, SliceClock
from ffcore.knowledge.jobs import get_vector_store
from ffcore.models.knowledge import Document

MAX_ROW_WAIT_TRIES = 5
MAX_DATABASE_TRIES = 5  # arq's own limit; about ten minutes in all
log = logging.getLogger("ffcore.knowledge.worker")


async def startup(ctx) -> None:
    """Model weights before the first job (review r1 MAJOR-6): the tokenizer is needed by every
    document, so without it the worker does not start; a missing Docling or PaddleOCR weight is
    logged with its name and path, and the files that need it fail with `model_missing`."""
    from ffcore.knowledge.models import hf_path, missing

    settings = get_settings()
    configure_logging(settings)  # 02 r1: the same scrubbed logging as the API process
    await name_masking.start(settings, "ingest-worker")  # 325
    warn_removed_settings()
    ingest.log_convert_settings(settings)
    if settings.database_url is not None:
        # 320b (R-327-0002): a document in flight holds its session while it converts and its
        # gold takes another; with the widest source both halves of each fit, and a few more.
        db.configure(
            settings.database_url.get_secret_value(),
            max_overflow=2 * ahead.MAX_PARALLEL_DOCUMENTS + 4 - db.POOL_SIZE,
        )
    if not settings.fake_embed:
        hf_path(settings.embed_model)
    for gap in missing(settings.embed_model, settings.rerank_model):
        log.error("model_missing name=%s path=%s (run `make models`)", gap.name, gap.path)


NAMES_WAIT_S = 60  # 325: a job waits this long when names would enter unmasked
NAMES_TRIES = 5  # arq's own `max_tries` (WorkerSettings sets none): it never calls a 6th time


async def _guard(settings, ctx, fail) -> None:
    """325 (R-325-0001 MINOR-1): before any work, compare with the other services; when this
    worker would let names in that another masks, the job waits (`Retry`). On arq's last try
    (R-325-0002 MAJOR-1) `fail` writes `ingest_name_masking_mismatch` into the job's record
    and the job fails: arq itself would only log "max retries exceeded"."""
    from arq import Retry

    try:
        await name_masking.guard(settings, "ingest-worker", ctx.get("redis"))
    except name_masking.NamesWouldEnter as exc:
        if ctx.get("job_try", 1) < NAMES_TRIES:
            raise Retry(defer=NAMES_WAIT_S) from exc
        await fail(exc)
        raise


def _document_failed(document_id: str):
    async def fail(exc: name_masking.NamesWouldEnter) -> None:
        async with db.session_scope() as session:
            document = await session.get(Document, uuid.UUID(document_id))
            if document is not None:
                ingest._fail(document, "failed", exc.code, f"{exc.code}: {exc.detail}")
                await session.commit()

    return fail


async def ingest_document_job(
    ctx, document_id: str, root: str | None = None, part: int = 0
) -> dict:
    """One uploaded document. 347: one whose embedding does not fit the job goes on in a new job at
    the end of the queue (`root`: the first job's id, `part`: which one this is), from its silver
    and the vectors it has."""
    from arq import Retry

    settings = get_settings()
    await _guard(settings, ctx, _document_failed(document_id))  # 325
    async with db.session_scope() as session:
        exists = await session.get(Document, uuid.UUID(document_id))
    if exists is None:
        if ctx.get("job_try", 1) < MAX_ROW_WAIT_TRIES:
            raise Retry(defer=2)
        raise LookupError(f"document {document_id} not found after {MAX_ROW_WAIT_TRIES} tries")
    client = GroupEmbedClient(ingest.HttpEmbedClient(settings), settings, SliceClock.start())
    try:
        report = await ingest.ingest_document(
            uuid.UUID(document_id),
            settings=settings,
            store=get_vector_store(settings),
            embed_client=client,
            resume=part > 0,
        )
    except EmbeddingPaused:
        await _go_on(ctx, settings, document_id, root or ctx["job_id"], part + 1)
        return {"status": "embedding", "part": part}
    return {"status": report.status, "reused": report.reused, "embedded": report.embedded}


async def _go_on(ctx, settings, document_id: str, root: str, part: int) -> None:
    """The rest of an upload. A fixed id per part, as a rebuild's slices: a job that arq runs again
    does not queue it twice. A queue that refuses it fails the document, never silently."""
    try:
        await ctx["redis"].enqueue_job(
            "ingest_document_job",
            document_id,
            root,
            part,
            _job_id=f"{root}:{part}",
            _queue_name=settings.arq_queue_ingest,
        )
    except Exception:
        async with db.session_scope() as session:
            await ingest.give_up_carried(session, [uuid.UUID(document_id)])
            await session.commit()
        raise


async def reindex_job(
    ctx,
    kb_id: str,
    layer: str,
    full: bool,
    accept_personnel_data: bool = False,
    preset: str | None = None,
    progress: dict | None = None,
) -> dict:
    """Rebuilds a knowledge base's layer in slices (16-6): after `jobs.SLICE_S` the rest goes to
    the end of the queue as a new job. `progress` is what the slices before this one did."""
    settings = get_settings()
    first = progress is None
    progress = progress or {"id": ctx["job_id"], "slice": 0, "position": None}
    tracker = reindex_status.Tracker(
        uuid.UUID(kb_id), progress["id"], progress.get("documents", 0), progress.get("failed", 0)
    )
    await _guard(settings, ctx, tracker.stopped)  # 325
    try:
        if first:
            enqueued = ctx.get("enqueue_time") or datetime.now(UTC)
            await tracker.start(layer, full, preset, enqueued)
        else:
            await tracker.resume()
        done = await _reindex_part(
            ctx, settings, tracker, progress, kb_id, layer, full, accept_personnel_data, preset
        )
        if done["finished"]:
            await tracker.completed()
        return done
    except reindex_status.ReindexStop as stop:
        # FOLLOWUP-323: between two documents; the documents done are rebuilt, the rest keep
        # their earlier layer. An overtaken job leaves the newer record alone.
        if stop.reason == "cancelled":
            await tracker.cancelled()
            log.info("reindex_cancelled kb=%s job=%s", kb_id, progress["id"])
        else:
            # R-323-0001 MAJOR-1 (ARCH-06): the rest of this rebuild is not done; the record now
            # belongs to the newer job, so the log is the trace.
            log.warning(
                "reindex_superseded kb=%s job=%s by=%s", kb_id, progress["id"], tracker.overtaken_by
            )
        return {"status": stop.reason, **tracker.counts, "finished": False}
    except (Exception, asyncio.CancelledError) as exc:
        await tracker.stopped(exc)
        raise


async def _reindex_part(
    ctx, settings, tracker, progress, kb_id, layer, full, accept_personnel_data, preset
) -> dict:
    slicing = {
        "position": progress["position"],
        "slice_s": jobs.SLICE_S,
        "on_progress": tracker.progress,
    }
    store = get_vector_store(settings)
    client = ingest.HttpEmbedClient(settings)
    if layer == "gold":
        report = await ingest.reindex_gold(
            uuid.UUID(kb_id),
            full=full,
            settings=settings,
            store=store,
            embed_client=client,
            **slicing,
        )
    else:
        report = await ingest.reindex_silver(
            uuid.UUID(kb_id),
            full=full,
            settings=settings,
            store=store,
            embed_client=client,
            accept_personnel_data=accept_personnel_data,
            preset=preset,
            unfinished=list(tracker.unfinished),
            **slicing,
        )
    done = {
        name: progress.get(name, 0) + getattr(report, name)
        for name in ("documents", "reused", "embedded", "failed")
    }
    finished = report.position is None
    if not finished:
        await tracker.waits()  # before the rest is queued: another worker may take it at once
        tracker.check()  # cancelled or overtaken: no further slice
        rest = {
            **done,
            "id": progress["id"],
            "slice": progress["slice"] + 1,
            "position": report.position,
        }
        # A fixed id per slice: when arq runs this job again after it queued the rest, the rest
        # is not queued a second time.
        job = await ctx["redis"].enqueue_job(
            "reindex_job",
            kb_id,
            layer,
            full,
            accept_personnel_data,
            preset,
            rest,
            _job_id=f"{rest['id']}:{rest['slice']}",
            _queue_name=settings.arq_queue_ingest,
        )
        log.info(
            "reindex_slice kb=%s layer=%s documents=%d%s",
            kb_id, layer, done["documents"], "" if job else " already_queued",
        )  # fmt: skip
    return {**done, "finished": finished}


def _redis_settings():
    from arq.connections import RedisSettings

    url = get_settings().redis_url
    if url is None:
        raise RuntimeError("REDIS_URL is not set; the ingest worker needs Redis")
    return RedisSettings.from_dsn(url.get_secret_value())


async def source_layer_job(ctx, run_id: str) -> dict:
    """16 (additive): a data source's silver or gold run; conversion in this worker's pool. A
    long run goes on in slices (16-6): it puts itself back on the queue. When the database is
    away as the job starts, the job is tried again: this message is the only one the run has."""
    from arq import Retry

    from ffcore.sources import engine

    try:
        await engine.wait_for_run(ctx, uuid.UUID(run_id))
        settings = get_settings()

        async def run_failed(exc: name_masking.NamesWouldEnter) -> None:
            await engine.fail_queued(uuid.UUID(run_id), exc.code)

        await _guard(settings, ctx, run_failed)  # 325
        return await engine.run_layer(
            uuid.UUID(run_id),
            settings=settings,
            store=get_vector_store(settings),
            embed_client=ingest.HttpEmbedClient(settings),
            ingest_queue=jobs.get_queue(settings),
        )
    except SQLAlchemyError as exc:
        job_try = ctx.get("job_try", 1)
        if job_try >= MAX_DATABASE_TRIES:
            raise
        log.error("source_layer_database run=%s error=%s", run_id, type(exc).__name__)
        raise Retry(defer=60 * job_try) from exc


class WorkerSettings:
    functions = [ingest_document_job, reindex_job, source_layer_job]
    on_startup = startup
    queue_name = get_settings().arq_queue_ingest
    # One document at a time per worker: conversion already runs in its own process pool.
    max_jobs = 1
    job_timeout = jobs.INGEST_JOB_TIMEOUT_S
    redis_settings = _redis_settings()
