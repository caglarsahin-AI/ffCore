"""The `sync` queue (C10) and the sync worker's minute tick, importable without a worker.

`tick` fails runs left `running` without a sign of life past the job timeout (`run_abandoned`:
the worker died; the source can sync again, never silently) and starts a raw run for every active
source whose schedule slot passed (`schedule.due`): a delta, or a full run when the source's last
completed full run is FULL_SYNC_EVERY_DAYS old (R-16-0013 MINOR-1: a permission narrowed at the
source and a deletion only a full run sees reach the index without anyone starting one; D4 applies).
A source with an active run keeps it (the partial unique index); the slot is taken by that run.
A source whose last sign-in was refused is not started (16-5, `sign_in_refused`): a schedule every
few minutes would repeat an expired password until the account is locked.
"""

import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, func, or_, select

from ffcore.core import db
from ffcore.core.config import Settings, get_settings
from ffcore.knowledge import jobs
from ffcore.models.sources import DataSource, SyncRun
from ffcore.sources import engine, schedule
from ffcore.sources.base import SourceError

log = logging.getLogger("ffcore.sources.scheduler")

# A first full sync of a large space takes hours (plan/16); the job may run this long.
JOB_TIMEOUT_S = 12 * 3600
ABANDON_AFTER = timedelta(seconds=JOB_TIMEOUT_S + 3600)
# A run that waits between two slices is alive as long as its message in the ingest queue.
WAITING_ABANDON_AFTER = jobs.WAITING_ABANDON_AFTER
SCHEDULE_ACTOR = "system:schedule"
SIGN_IN_REFUSED = "source_auth_failed"


def scheduled_mode(last_full: datetime | None, now: datetime, every_days: int) -> str:
    """`full` when `every_days` > 0 and no full run completed in the last `every_days` days."""
    if every_days <= 0:
        return "delta"
    if last_full is None or now - last_full >= timedelta(days=every_days):
        return "full"
    return "delta"


async def sign_in_refused(session, source_ids) -> set[uuid.UUID]:
    """The sources among `source_ids` whose schedule is stopped (16-5): of the raw runs that tell
    something about the credentials, the last one ended `source_auth_failed`. A completed raw run
    read the source, so it ends the stop; only a person can start it, the schedule does not. Any
    other failure, a cancelled run, silver and gold (they never ask the source) and an emptying run
    (it never signs in) change nothing. Read from `sync_runs` each time, so it outlives the
    worker."""
    rows = await session.execute(
        select(SyncRun.data_source_id, SyncRun.status)
        .where(
            SyncRun.data_source_id.in_(source_ids),
            SyncRun.layer == "raw",
            SyncRun.empty.is_(False),
            or_(
                SyncRun.status == "completed",
                and_(SyncRun.status == "failed", SyncRun.error == SIGN_IN_REFUSED),
            ),
        )
        .distinct(SyncRun.data_source_id)
        .order_by(SyncRun.data_source_id, SyncRun.started_at.desc())
    )
    return {source_id for source_id, status in rows if status == "failed"}


class SyncQueue:
    """The `sync` queue for raw runs; the API and the tick enqueue here."""

    def __init__(self, settings: Settings):
        if settings.redis_url is None:
            raise RuntimeError("REDIS_URL is not set; the sync queue needs Redis")
        self._dsn = settings.redis_url.get_secret_value()
        self._queue_name = settings.arq_queue_sync
        self._pool = None

    async def enqueue(self, function: str, *args) -> str:
        from arq import create_pool
        from arq.connections import RedisSettings

        if self._pool is None:
            self._pool = await create_pool(RedisSettings.from_dsn(self._dsn))
        job = await self._pool.enqueue_job(function, *args, _queue_name=self._queue_name)
        if job is None:
            raise RuntimeError(f"job {function} was not enqueued")
        return job.job_id


_sync_queue: SyncQueue | None = None


def get_sync_queue(settings: Settings) -> SyncQueue:
    global _sync_queue
    if _sync_queue is None:
        _sync_queue = SyncQueue(settings)
    return _sync_queue


async def is_abandoned(session, run: SyncRun, now: datetime) -> bool:
    at, waiting = await engine.last_activity(session, run)
    return at < now - (WAITING_ABANDON_AFTER if waiting else ABANDON_AFTER)


async def tick(
    *, now: datetime | None = None, settings: Settings | None = None, sync_queue=None
) -> dict:
    settings = settings or get_settings()
    now = now or datetime.now(UTC)
    started: list[str] = []
    abandoned = 0
    async with db.session_scope() as session:
        stale = (
            await session.scalars(
                select(SyncRun).where(
                    SyncRun.status == "running", SyncRun.started_at < now - ABANDON_AFTER
                )
            )
        ).all()
        for run in stale:
            if not await is_abandoned(session, run, now):
                continue  # a long silver or gold run that goes on in slices (16-6)
            run.status, run.error, run.ended_at = "failed", "run_abandoned", now
            await engine.abandon_carried(session, run)  # 347
            abandoned += 1
        await session.commit()
        last_started = dict(
            (
                await session.execute(
                    select(SyncRun.data_source_id, func.max(SyncRun.started_at)).group_by(
                        SyncRun.data_source_id
                    )
                )
            ).all()
        )
        last_full = dict(
            (
                await session.execute(
                    select(SyncRun.data_source_id, func.max(SyncRun.ended_at))
                    .where(
                        SyncRun.layer == "raw",
                        SyncRun.mode == "full",
                        SyncRun.status == "completed",
                    )
                    .group_by(SyncRun.data_source_id)
                )
            ).all()
        )
        sources = (
            await session.scalars(
                select(DataSource).where(
                    DataSource.status == "active", DataSource.deleted_at.is_(None)
                )
            )
        ).all()
        due = []
        for source in sources:
            try:
                plan = schedule.Schedule.model_validate(source.schedule or {"kind": "manual"})
            except ValueError:
                log.error("source_schedule_invalid source=%s", source.id)
                continue
            if schedule.due(plan, last_started.get(source.id), now):
                due.append(source)
        refused = await sign_in_refused(session, [s.id for s in due]) if due else set()
        stopped = sorted(str(source_id) for source_id in refused)
        runs = []
        for source in due:
            if source.id in refused:
                continue
            try:
                runs.append(
                    await engine.create_run(
                        session,
                        source,
                        layer="raw",
                        mode=scheduled_mode(
                            last_full.get(source.id), now, settings.full_sync_every_days
                        ),
                        trigger="schedule",
                        requested_by=SCHEDULE_ACTOR,
                    )
                )
            except SourceError:
                continue  # a run is active; the slot is taken by it
        await session.commit()
    queue = sync_queue or get_sync_queue(settings)
    for run in runs:
        try:
            await queue.enqueue(engine.SYNC_RAW_JOB, str(run.id))
            started.append(str(run.id))
        except Exception:
            log.exception("source_schedule_enqueue_failed run=%s", run.id)
            await engine.fail_queued(run.id, "enqueue_failed")
    if stopped:
        # One line a tick while a slot is due; a person's completed raw run ends it.
        log.warning(
            "source_schedule_stopped reason=%s sources=%s", SIGN_IN_REFUSED, ",".join(stopped)
        )
    if abandoned or started:
        log.info("source_tick abandoned=%d started=%d", abandoned, len(started))
    return {"abandoned": abandoned, "started": started, "stopped": stopped}
