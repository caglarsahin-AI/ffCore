"""The sync engine: raw, silver and gold for one data source (plan/16 D3, D4; C6, C10, C15).

Layers (each a `sync_runs` row; one active run per source, a partial unique index):
- **raw** (sync worker, queue `sync`): the only layer that talks to the source. The source's
  count is taken before and after the listing; every listed item's bytes are stored as given
  (`payload.<ext>`); attachments pass Kapı 0 from the listing before anything is downloaded
  (`source_attachments`); permissions are mapped (`acl.resolve`). An item whose bytes did not
  change is `unchanged` (an ACL change alone is applied to the document and the vector store).
  A full run then applies the safe delete rule (`prune.decide`); a delta run deletes only on a
  driver with tombstones. The cursor moves to the run's start only when no item failed.
  Changed items are handed to silver: a queued silver run on the ingest queue.
- **silver** (ingest worker): the driver renders the payload (no network), and 04's pipeline
  converts, gates and indexes it (`ingest_from_raw`, C6; gold follows inside). Delta: the items
  whose content hash silver has not ingested yet. Full: every item, from raw again.
- **gold** (ingest worker): 04's `reindex_gold` on the source's documents; unchanged chunk text
  reuses its vector (`reused`), nothing is read from raw or the source.

Every item error is recorded with its code (never content, never credentials) and the others go
on. Deletion order: vector store first (a failure deletes nothing: `prune_failed`), then rows,
runs and retention (`knowledge.removal`), then files. Every item has its own attachment files;
only a row from before 04-6 r1 can still borrow one (`shared_from`) until its item is read again,
and that file moves to the first borrower instead of being removed.

An **emptying run** (FOLLOWUP-273; a raw run with `empty`, on the sync queue) never builds a
driver, so it never contacts or lists the source: it deletes every active item of the source in
the same order (`prune_items`), clears the source's cursors (a later sync starts afresh) and
records `deleted` = `count_before` = the active items before it. It is how a source is removed
when the source system is unreachable or gone, and for a kind with no filter narrowing to zero
(Confluence: empty `space_keys` means every space).
"""

import asyncio
import hashlib
import json
import logging
import shutil
import time
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

from pydantic import ValidationError
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from ffcore.core import db
from ffcore.core.config import Settings
from ffcore.core.secrets import decrypt_json
from ffcore.knowledge import ingest, jobs, ner_store, raw_staging, removal
from ffcore.knowledge.embed_group import (
    EmbeddingPaused,
    GroupEmbedClient,
    SliceClock,
    Window,
    settle,
)
from ffcore.knowledge.jobs import JobQueue
from ffcore.knowledge.normalize import storable
from ffcore.knowledge.vectorstore.base import VectorStore, VectorStoreError
from ffcore.models.identity import ProjectMember, User
from ffcore.models.knowledge import Document, KnowledgeBase
from ffcore.models.sources import (
    AclMapping,
    DataSource,
    SourceAttachment,
    SourceItem,
    SourceSyncState,
    SyncRun,
)
from ffcore.sources import acl, gate0, paths, prune, registry
from ffcore.sources.base import ItemRef, RawPayload, SourceError, SourceSpec

log = logging.getLogger("ffcore.sources")

CANCEL_CHECK_EVERY = 20
PROGRESS_EVERY_S = 5.0  # how often a running run shows its counters (10-6)
PAYLOAD = "payload"
DOC_DIR = "doc"
PAGE = "_page"
SOURCE_LAYER_JOB = "source_layer_job"
SYNC_RAW_JOB = "sync_raw_job"
DOWNLOAD_PART = ".part"
# Recorded per item but not a failure to retry: the cursor still moves (a source member without
# a platform user stays without access until one exists; listing again changes nothing).
INFORMATIONAL = frozenset({"acl_user_unmatched"})


class SyncRunning(SourceError):
    def __init__(self) -> None:
        super().__init__("sync_running", "another run of this source is queued or running")


@dataclass
class Stats:
    listed: int = 0
    added: int = 0
    updated: int = 0
    deleted: int = 0
    skipped: int = 0
    reused: int = 0
    unchanged: int = 0
    errors: list[dict] = field(default_factory=list)

    def error(self, external_id: str | None, code: str, detail: str = "") -> None:
        entry: dict[str, Any] = {"code": code}
        if external_id is not None:
            entry["external_id"] = external_id
        if detail:
            entry["detail"] = detail[:300]
        self.errors.append(entry)

    def columns(self) -> dict:
        return {
            "listed": self.listed,
            "added": self.added,
            "updated": self.updated,
            "deleted": self.deleted,
            "skipped": self.skipped,
            "reused": self.reused,
            "unchanged": self.unchanged,
            "errors": self.errors,
        }


class _Shown:
    """10-6: the counters of a run at work, written for whoever watches it, at most every
    `PROGRESS_EVERY_S`. Only for display: a write that fails is logged and the run goes on; the
    counters that count are written when the slice or the run ends."""

    def __init__(self, run_id: uuid.UUID) -> None:
        self.run_id, self.at = run_id, time.monotonic()

    async def start(self, stats: Stats, total: int | None) -> None:
        """Once per run, when it knows what it will do."""
        await self._write({**stats.columns(), "total": total})

    async def __call__(self, stats: Stats) -> None:
        if time.monotonic() - self.at >= PROGRESS_EVERY_S:
            await self._write(stats.columns())
            self.at = time.monotonic()

    async def _write(self, values: dict) -> None:
        try:
            async with db.session_scope() as session:
                await session.execute(
                    update(SyncRun)
                    .where(SyncRun.id == self.run_id, SyncRun.status == "running")
                    .values(**values)
                    .execution_options(synchronize_session=False)
                )
                await session.commit()
        except Exception as exc:
            log.warning(
                "source_progress_not_written run=%s error=%s", self.run_id, type(exc).__name__
            )


def _item_errors(stats: Stats) -> bool:
    return any("external_id" in e and e["code"] not in INFORMATIONAL for e in stats.errors)


def _now() -> datetime:
    return datetime.now(UTC)


def _sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _detail(exc: BaseException) -> str:
    """An error's code-level description: the SourceError detail, else the exception type (an
    arbitrary exception text may carry content or a URL with credentials)."""
    return exc.detail if isinstance(exc, SourceError) else type(exc).__name__


def make_driver(source: DataSource, settings: Settings, http=None):
    """The source's driver, or a SourceError: a stored row no driver can be built from ends the
    run and the connection test with a code. No exception text: it may carry a credential."""
    try:
        driver_cls = registry.driver_for(source.kind, source.deployment, settings)
        secret = (
            decrypt_json(source.secret_encrypted, settings) if source.secret_encrypted else None
        )
        spec = SourceSpec(
            id=str(source.id),
            kind=source.kind,
            deployment=source.deployment,
            config=dict(source.config),
        )
        return driver_cls(spec, secret, http, settings)
    except SourceError:
        raise
    except ValidationError as exc:
        fields = sorted({str(part) for error in exc.errors() for part in error["loc"][:1]})
        raise SourceError(
            "config_invalid", f"the stored configuration is invalid ({', '.join(fields)})"
        ) from None
    except Exception as exc:
        log.error("source_driver_failed source=%s error=%s", source.id, type(exc).__name__)
        raise SourceError("driver_failed", _detail(exc)) from None


def document_filename(source_key: str, external_id: str, rendered_name: str) -> str:
    """The 04 document name: unique per source in the KB, stable when the title changes (a new
    title is a new version, not a new document); ends with the converter's extension."""
    base = f"{source_key}/{external_id.strip('/')}"
    ext = PurePosixPath(rendered_name).suffix.lower()
    return base if not ext or base.lower().endswith(ext) else base + ext


# --- runs ---------------------------------------------------------------------------------


async def create_run(
    session,
    source: DataSource,
    *,
    layer: str,
    mode: str,
    trigger: str,
    requested_by: str,
    force_prune: bool = False,
    empty: bool = False,
) -> SyncRun:
    """A queued run, or SyncRunning when the source already has one (partial unique index)."""
    if empty and (layer, mode) != ("raw", "full"):
        raise ValueError("an emptying run is a full raw run")
    run = SyncRun(
        id=uuid.uuid4(),
        data_source_id=source.id,
        layer=layer,
        mode=mode,
        trigger=trigger,
        requested_by=requested_by,
        force_prune=force_prune,
        empty=empty,
        status="queued",
    )
    try:
        async with session.begin_nested():
            session.add(run)
            await session.flush()
    except IntegrityError:
        # The savepoint is gone; the refused row must not be flushed again with the caller's
        # next statement (the scheduler goes on with other sources in the same session).
        if run in session:
            session.expunge(run)
        raise SyncRunning() from None
    return run


async def enqueue_run(run: SyncRun, *, sync_queue: JobQueue, ingest_queue: JobQueue) -> str:
    if run.layer == "raw":
        return await sync_queue.enqueue(SYNC_RAW_JOB, str(run.id))
    return await ingest_queue.enqueue(SOURCE_LAYER_JOB, str(run.id))


MAX_ROW_WAIT_TRIES = 5


async def wait_for_run(ctx, run_id: uuid.UUID) -> None:
    """A job may start before the request that queued it committed (04 upload pattern): retry a
    few times, then fail loudly."""
    from arq import Retry

    async with db.session_scope() as session:
        exists = await session.get(SyncRun, run_id)
    if exists is None:
        if ctx.get("job_try", 1) < MAX_ROW_WAIT_TRIES:
            raise Retry(defer=2)
        raise LookupError(f"sync run {run_id} not found after {MAX_ROW_WAIT_TRIES} tries")


async def fail_queued(run_id: uuid.UUID, code: str) -> None:
    async with db.session_scope() as session:
        run = await session.get(SyncRun, run_id)
        if run is not None and run.status in ("queued", "running"):
            run.status, run.error, run.ended_at = "failed", code, _now()
            await session.commit()


async def _begin(run_id: uuid.UUID, layer: str) -> tuple[SyncRun, DataSource]:
    async with db.session_scope() as session:
        run = await session.get(SyncRun, run_id)
        if run is None:
            raise LookupError(f"sync run {run_id} not found")
        if run.layer != layer or run.status != "queued":
            raise SourceError(
                "run_not_queued", f"run {run_id} is {run.status} ({run.layer}), not queued {layer}"
            )
        source = await session.get(DataSource, run.data_source_id)
        run.status, run.started_at = "running", _now()
        await session.commit()
        session.expunge_all()
    return run, source


async def _kb_alive(source: DataSource) -> bool:
    """16-1 r1 MINOR-1: a run never writes into a deleted knowledge base."""
    async with db.session_scope() as session:
        alive = await session.scalar(
            select(KnowledgeBase.id).where(
                KnowledgeBase.id == source.kb_id, KnowledgeBase.deleted_at.is_(None)
            )
        )
    return alive is not None


async def _cancel_requested(run_id: uuid.UUID) -> bool:
    async with db.session_scope() as session:
        return bool(
            await session.scalar(select(SyncRun.cancel_requested).where(SyncRun.id == run_id))
        )


async def _finish(
    run_id: uuid.UUID,
    stats: Stats,
    *,
    status: str,
    error: str | None = None,
    count_before: int | None = None,
    count_after: int | None = None,
    prune_decision: str | None = None,
    session=None,
) -> None:
    own = session is None
    session = session or db.session_scope()
    try:
        run = await session.get(SyncRun, run_id)
        for name, value in stats.columns().items():
            setattr(run, name, value)
        run.status, run.error, run.ended_at = status, error, _now()
        run.count_before, run.count_after, run.prune_decision = (
            count_before,
            count_after,
            prune_decision,
        )
        source = await session.get(DataSource, run.data_source_id)
        source.last_sync_at = run.ended_at
        source.last_error = error or (stats.errors[0]["code"] if stats.errors else None)
        if own:
            await session.commit()
    finally:
        if own:
            await session.close()


async def _cursor(session, source_id: uuid.UUID, layer: str) -> SourceSyncState | None:
    return await session.get(SourceSyncState, (source_id, layer))


async def _advance(session, source_id: uuid.UUID, layer: str, cursor: str | None) -> None:
    state = await _cursor(session, source_id, layer)
    if state is None:
        state = SourceSyncState(data_source_id=source_id, layer=layer)
        session.add(state)
    state.cursor, state.completed_at = cursor, _now()


# --- raw ----------------------------------------------------------------------------------


@dataclass
class _RawContext:
    run: SyncRun
    source: DataSource
    settings: Settings
    driver: Any
    rules: list[acl.AclRule]
    users_by_email: dict[str, str]
    stats: Stats
    seen: set[str] = field(default_factory=set)
    tombstones: list[str] = field(default_factory=list)
    # Listed but refused (a symlink out of the root): present at the source, so never a deletion
    # candidate; not counted as seen either (the source's count leaves it out too).
    refused: set[str] = field(default_factory=set)
    to_delete: int = 0


async def _acl_inputs(source: DataSource) -> tuple[list[acl.AclRule], dict[str, str]]:
    async with db.session_scope() as session:
        rows = (
            await session.scalars(select(AclMapping).where(AclMapping.data_source_id == source.id))
        ).all()
        members = (
            await session.execute(
                select(User.id, func.lower(User.email))
                .join(ProjectMember, ProjectMember.user_id == User.id)
                .where(ProjectMember.project_id == source.project_id)
            )
        ).all()
    rules = [
        acl.AclRule(r.external_group, r.role, str(r.user_id) if r.user_id else None) for r in rows
    ]
    return rules, {email: str(user_id) for user_id, email in members}


async def run_raw(
    run_id: uuid.UUID, *, settings: Settings, store: VectorStore, ingest_queue, http=None
) -> dict:
    """One raw run (sync worker). Returns the run's counters."""
    run, source = await _begin(run_id, "raw")
    if run.empty:
        return await run_empty(run, source, store=store)
    stats = Stats()
    if not await _kb_alive(source):
        stats.error(None, "kb_deleted", "the source's knowledge base was deleted")
        await _finish(run_id, stats, status="failed", error="kb_deleted")
        return {"status": "failed", "error": "kb_deleted"}
    try:
        driver = make_driver(source, settings, http)
    except SourceError as exc:
        await _finish(run_id, stats, status="failed", error=exc.code)
        return {"status": "failed", "error": exc.code}
    rules, users = await _acl_inputs(source)
    ctx = _RawContext(run, source, settings, driver, rules, users, stats)
    try:
        return await _raw(ctx, store=store, ingest_queue=ingest_queue)
    except Exception as exc:
        # Never leave a run `running` (it would block the source until abandoned): fail it.
        log.exception("source_raw_failed source=%s run=%s", source.id, run_id)
        stats.error(None, "raw_failed", _detail(exc))
        await fail_queued(run_id, "raw_failed")
        raise
    finally:
        await driver.aclose()


async def _raw(ctx: _RawContext, *, store: VectorStore, ingest_queue) -> dict:
    run, source, stats = ctx.run, ctx.source, ctx.stats
    try:
        count_before = await ctx.driver.count()
    except Exception as exc:  # the source cannot be counted: nothing is listed
        code = exc.code if isinstance(exc, SourceError) else "count_failed"
        stats.error(None, code, _detail(exc))
        await _finish(run.id, stats, status="failed", error=code)
        return {"status": "failed", "error": code}
    async with db.session_scope() as session:
        state = await _cursor(session, source.id, "raw")
    # A driver keeps either the run's start time (the default) or its own token (16-3:
    # Graph deltaLinks); either moves only when the run had no error.
    token = getattr(ctx.driver, "cursor_kind", "time") == "token"
    since = None
    if run.mode == "delta" and state is not None and state.cursor:
        since = state.cursor if token else datetime.fromisoformat(state.cursor)
    listing_ok, cancelled, listing_error = True, False, None
    shown = _Shown(run.id)
    # Only a listing of the whole source has the source's count as its total.
    await shown.start(stats, count_before if since is None else None)
    try:
        n = 0
        async for item in ctx.driver.list_changes(since):
            n += 1
            if n % CANCEL_CHECK_EVERY == 0 and await _cancel_requested(run.id):
                cancelled = True
                break
            await _raw_item(ctx, item)
            await shown(stats)
    except Exception as exc:  # the listing broke: no deletion, no cursor move
        listing_ok = False
        listing_error = exc.code if isinstance(exc, SourceError) else "listing_failed"
        stats.error(None, listing_error, _detail(exc))
    if cancelled:
        await _finish(run.id, stats, status="cancelled", count_before=count_before)
        return {"status": "cancelled"}
    count_after = None
    if listing_ok:
        try:
            count_after = await ctx.driver.count()
        except Exception as exc:
            stats.error(None, "count_failed", _detail(exc))
    decision = await _prune(ctx, store, listing_ok, count_before, count_after)
    await _reresolve_acl(ctx, store)
    # K-16-0034: a delta's refused tombstones are not lost behind a moved cursor; the run
    # carries the error and the next delta reports them again (a forced full run, or a ratio
    # back under the limit, lets them go).
    held = run.mode == "delta" and decision.decision == "prune_refused"
    if decision.decision == "prune_refused":
        # K-16-0050 A: a refused full run says what it held back too (the console's forced
        # delete dialog reads this entry; the alert carries the same numbers).
        limit = ctx.source.prune_max_ratio or ctx.settings.prune_max_ratio
        ratio = "inf" if decision.ratio in (None, float("inf")) else round(decision.ratio, 4)
        detail = (
            f"{ctx.to_delete} deletions over the limit: ratio {ratio} > {limit}; "
            f"count {count_after}"
        )
        stats.error(None, "prune_refused", f"{detail}; cursor kept" if held else detail)
    async with db.session_scope() as session:
        item_errors = _item_errors(stats)
        if listing_ok and not item_errors and not held and decision.decision != "prune_failed":
            await _advance(
                session,
                source.id,
                "raw",
                ctx.driver.next_cursor() if token else run.started_at.isoformat(),
            )
        status = "completed" if listing_ok else "failed"
        await _finish(
            run.id,
            stats,
            status=status,
            # What broke the listing, not what came after it: the schedule reads it (16-5).
            error=listing_error,
            count_before=count_before,
            count_after=count_after,
            prune_decision=decision.decision,
            session=session,
        )
        await session.flush()  # the raw run leaves the active set before silver enters it
        pending = await _pending_silver(session, source.id)
        silver = None
        if pending:
            silver = await create_run(
                session,
                source,
                layer="silver",
                mode="delta",
                trigger=run.trigger,
                requested_by=run.requested_by,
            )
        await session.commit()
    if decision.decision == "prune_refused":
        await _alert_prune_refused(ctx, decision, count_after)
    if silver is not None:
        try:
            await ingest_queue.enqueue(SOURCE_LAYER_JOB, str(silver.id))
        except Exception:
            log.exception("source_silver_enqueue_failed source=%s run=%s", source.id, silver.id)
            await fail_queued(silver.id, "enqueue_failed")
    log.info(
        "source_raw source=%s run=%s status=%s listed=%d added=%d updated=%d unchanged=%d "
        "deleted=%d skipped=%d errors=%d prune=%s",
        source.id, run.id, status, stats.listed, stats.added, stats.updated, stats.unchanged,
        stats.deleted, stats.skipped, len(stats.errors), decision.decision,
    )  # fmt: skip
    return {
        "status": status,
        "prune_decision": decision.decision,
        "count_before": count_before,
        "count_after": count_after,
        **stats.columns(),
    }


async def _item_row(session, source_id: uuid.UUID, external_id: str) -> SourceItem | None:
    return await session.scalar(
        select(SourceItem).where(
            SourceItem.data_source_id == source_id, SourceItem.external_id == external_id
        )
    )


async def _record_item_error(ctx: _RawContext, item: ItemRef, code: str, detail: str) -> None:
    ctx.stats.error(item.external_id, code, detail)
    async with db.session_scope() as session:
        row = await _item_row(session, ctx.source.id, item.external_id)
        if row is None:
            row = SourceItem(
                id=uuid.uuid4(),
                data_source_id=ctx.source.id,
                external_id=item.external_id,
                title=item.title,
                state="active",
            )
            session.add(row)
        if "space" not in (row.acl_source or {}):
            # The item list masks a personnel-data item by its space (rv022 R-022-9).
            row.acl_source = {**(row.acl_source or {}), "space": item.space}
        row.last_error, row.last_run_id = code, ctx.run.id
        await session.commit()


def _refuse_personnel_data(source, space: str, external_id: str) -> None:
    """Karar 5 / FOLLOWUP-263: personnel data is read and indexed only with `pii_ner`. Checked
    at raw and again at silver (rv022 R-022-8): each run reads the source's filter afresh, so a
    filter that changed between the two never indexes names unmasked."""
    if source.text_filter != "pii_ner" and raw_staging.personnel_data(
        f"{source.kind}:{space}", external_id
    ):
        raise SourceError(
            "prsim_requires_ner", "personnel data is ingested only with the pii_ner filter"
        )


async def _raw_item(ctx: _RawContext, item: ItemRef) -> None:
    ctx.stats.listed += 1
    item = replace(item, title=storable(item.title))  # 04-8: a row that cannot be stored
    if item.deleted:
        ctx.tombstones.append(item.external_id)
        return
    if item.refused is not None:
        ctx.refused.add(item.external_id)
        ctx.stats.skipped += 1
        await _record_item_error(ctx, item, item.refused, "refused while listing")
        return
    ctx.seen.add(item.external_id)
    try:
        await _raw_item_inner(ctx, item)
    except Exception as exc:  # one item never stops the run (brief: hata izole)
        code = exc.code if isinstance(exc, SourceError) else "item_failed"
        if not isinstance(exc, SourceError):
            log.exception("source_item_failed source=%s item=%s", ctx.source.id, item.external_id)
        await _record_item_error(ctx, item, code, _detail(exc))


async def _raw_item_inner(ctx: _RawContext, item: ItemRef) -> None:
    source, settings = ctx.source, ctx.settings
    _refuse_personnel_data(source, item.space, item.external_id)
    name = PurePosixPath(item.external_id).name
    if item.size is not None:
        status, reason = gate0.decide(name, item.size, None, min_date=None)
        if status == "skipped":
            await _gate0_skip(ctx, item, reason)
            return
    raw = await ctx.driver.fetch_raw(item)
    digest = _sha256(raw.content)
    item_dir = paths.raw_item_dir(
        settings.knowledge_storage_dir,
        str(source.project_id),
        str(source.kb_id),
        source.kind,
        item.space,
        item.external_id,
    )
    payload_path = item_dir / f"{PAYLOAD}.{raw.ext}"
    source_acl = await ctx.driver.acl(item, raw)
    by_email = acl.resolve((), source_acl.user_emails, (), ctx.users_by_email)
    if by_email.unmatched_emails:
        ctx.stats.error(item.external_id, "acl_user_unmatched", str(by_email.unmatched_emails))
    email_users = [] if by_email.default_admin else list(by_email.users)
    acl_source = {
        "groups": list(source_acl.groups),
        "email_users": email_users,
        **item_acl(source, source_acl.groups, email_users, ctx.rules),
    }
    async with db.session_scope() as session:
        row = await _item_row(session, source.id, item.external_id)
        unchanged = (
            row is not None
            and row.state == "active"
            and row.content_hash == digest
            and row.raw_path is not None
            and Path(row.raw_path).is_file()
        )
        is_new = row is None
        if is_new:
            row = SourceItem(
                id=uuid.uuid4(),
                data_source_id=source.id,
                external_id=item.external_id,
                acl_source={},
                state="active",
            )
            session.add(row)
            await session.flush()
        if not unchanged:
            await asyncio.to_thread(_write_atomic, payload_path, raw.content)
        previous = list((row.acl_source or {}).get("attachments", []))
        names = await _attachments(ctx, session, row, item, raw, item_dir)
        if is_new:
            ctx.stats.added += 1
        elif unchanged:
            ctx.stats.unchanged += 1  # a permission change alone: _reresolve_acl applies it
        else:
            ctx.stats.updated += 1
        if unchanged and names != previous:
            row.silver_hash = None  # an attachment changed under the same page bytes
        row.title, row.external_url = item.title, item.url
        row.external_updated_at = item.updated_at
        row.content_hash, row.raw_path = digest, str(payload_path)
        row.acl_source = {**acl_source, "attachments": names, "space": item.space}
        row.state, row.gate0_status, row.gate0_reason = "active", "ok", None
        row.last_error, row.last_run_id = None, ctx.run.id
        await session.commit()


async def _gate0_skip(ctx: _RawContext, item: ItemRef, reason: str | None) -> None:
    ctx.stats.skipped += 1
    async with db.session_scope() as session:
        row = await _item_row(session, ctx.source.id, item.external_id)
        if row is None:
            row = SourceItem(
                id=uuid.uuid4(), data_source_id=ctx.source.id, external_id=item.external_id
            )
            session.add(row)
        row.title, row.external_url, row.external_updated_at = item.title, item.url, item.updated_at
        row.gate0_status, row.gate0_reason = "skipped", reason
        if "space" not in (row.acl_source or {}):
            row.acl_source = {**(row.acl_source or {}), "space": item.space}
        row.last_error, row.last_run_id, row.state = None, ctx.run.id, "active"
        await session.commit()


def _write_atomic(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + DOWNLOAD_PART)
    part.write_bytes(content)
    part.replace(path)


async def _attachments(
    ctx: _RawContext, session, row: SourceItem, item: ItemRef, raw: RawPayload, item_dir
) -> list[str]:
    """Kapı 0 from the listing, then download; returns the names (under doc/) silver converts.
    Every item downloads its own file (04-6 r1): the same name and size is not the same content,
    and another item's file can have other readers. A row that borrowed one before
    (`shared_from`) gets its own here."""
    min_date = ctx.settings.attachment_min_date
    doc_dir = item_dir / DOC_DIR
    names: list[str] = []
    listed: set[str] = set()
    existing = {
        a.name: a
        for a in (
            await session.scalars(
                select(SourceAttachment).where(SourceAttachment.source_item_id == row.id)
            )
        ).all()
    }
    async for att in ctx.driver.list_attachments(item, raw):
        listed.add(att.name)
        ledger = existing.get(att.name)
        if ledger is None:
            ledger = SourceAttachment(id=uuid.uuid4(), source_item_id=row.id, name=att.name)
            session.add(ledger)
            existing[att.name] = ledger
        ledger.size, ledger.mime, ledger.modified_at = att.size, att.mime, att.modified_at
        status, reason = gate0.decide(att.name, att.size, att.modified_at, min_date=min_date)
        if status == "skipped":
            await asyncio.to_thread(_drop_own_file, ledger)
            ledger.gate0_status, ledger.gate0_reason, ledger.raw_path = status, reason, None
            ledger.shared_from = None
            continue
        safe = paths.safe_name(att.name)
        if safe.startswith(PAGE):
            safe = "_" + safe
        target = doc_dir / safe
        if (
            ledger.shared_from is None
            and ledger.raw_path == str(target)
            and target.is_file()
            and (att.size is None or target.stat().st_size == att.size)
        ):
            ledger.gate0_status, ledger.gate0_reason = "ok", None
            names.append(safe)
            continue
        try:
            await _download(ctx.driver, item, att, target)
        except SourceError as exc:
            if exc.code == "attachment_gone":
                ledger.gate0_status, ledger.gate0_reason, ledger.raw_path = "skipped", "gone", None
                ledger.shared_from = None
                continue
            if exc.code == "too_large":
                ledger.gate0_status, ledger.gate0_reason, ledger.raw_path = (
                    "skipped",
                    "too_large",
                    None,
                )
                ledger.shared_from = None
                continue
            ctx.stats.error(item.external_id, exc.code, f"attachment: {exc.detail}")
            continue
        ledger.shared_from, ledger.raw_path = None, str(target)
        ledger.gate0_status, ledger.gate0_reason = "ok", None
        row.silver_hash = None  # a new file, also when the names and the page did not change
        names.append(safe)
    if ctx.run.mode == "full":
        # No longer listed with its record (full run only, like items): released, then removed.
        for ledger in [x for x in existing.values() if x.name not in listed]:
            await _release(session, [ledger])
            await session.delete(ledger)
    return sorted(names)


async def _download(driver, item: ItemRef, att, target: Path) -> None:
    limit = gate0.max_bytes(att.name)
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + DOWNLOAD_PART)
    written = 0
    try:
        async with driver.fetch_attachment(item, att) as chunks:
            with part.open("wb") as handle:
                async for chunk in chunks:
                    written += len(chunk)
                    if written > limit:
                        raise SourceError("too_large", f"over {limit} bytes while downloading")
                    handle.write(chunk)
        part.replace(target)
    finally:
        part.unlink(missing_ok=True)


async def run_empty(run: SyncRun, source: DataSource, *, store: VectorStore) -> dict:
    """FOLLOWUP-273: delete every active item of the source; no driver, no listing."""
    stats = Stats()
    try:
        async with db.session_scope() as session:
            item_ids = list(
                (
                    await session.scalars(
                        select(SourceItem.id).where(
                            SourceItem.data_source_id == source.id, SourceItem.state == "active"
                        )
                    )
                ).all()
            )
        count_before = len(item_ids)
        try:
            stats.deleted = await prune_items(run.id, store, item_ids)
        except VectorStoreError as exc:
            # Vector store first: nothing else was touched; the same run can be asked again.
            stats.error(None, "prune_failed", f"vector store: {exc.code}")
            await _finish(
                run.id,
                stats,
                status="failed",
                error="prune_failed",
                count_before=count_before,
                prune_decision="prune_failed",
            )
            log.warning("source_empty_failed source=%s run=%s", source.id, run.id)
            return {"status": "failed", "error": "prune_failed", **stats.columns()}
        async with db.session_scope() as session:
            await session.execute(
                SourceSyncState.__table__.delete().where(
                    SourceSyncState.data_source_id == source.id
                )
            )
            count_after = await session.scalar(
                select(func.count())
                .select_from(SourceItem)
                .where(SourceItem.data_source_id == source.id, SourceItem.state == "active")
            )
            await _finish(
                run.id,
                stats,
                status="completed",
                count_before=count_before,
                count_after=count_after,
                prune_decision="done",
                session=session,
            )
            await session.commit()
    except Exception:
        log.exception("source_empty_failed source=%s run=%s", source.id, run.id)
        await fail_queued(run.id, "empty_failed")
        raise
    log.warning(
        "source_emptied source=%s run=%s deleted=%d requested_by=%s",
        source.id, run.id, stats.deleted, run.requested_by,
    )  # fmt: skip
    return {
        "status": "completed",
        "prune_decision": "done",
        "count_before": count_before,
        "count_after": count_after,
        **stats.columns(),
    }


def _drop_own_file(ledger: SourceAttachment) -> None:
    if ledger.shared_from is None and ledger.raw_path:
        Path(ledger.raw_path).unlink(missing_ok=True)


async def _release(
    session, ledgers: list[SourceAttachment], doomed: frozenset = frozenset()
) -> None:
    """An attachment file that others borrow moves to the first borrower (by id) instead of
    being removed; the borrowers point at the heir; the heir's item waits for silver again.
    A borrower whose own item is deleted in the same run is never the heir."""
    for ledger in ledgers:
        if ledger.shared_from is not None or not ledger.raw_path:
            continue
        borrowers = (
            await session.scalars(
                select(SourceAttachment)
                .where(SourceAttachment.shared_from == ledger.id)
                .order_by(SourceAttachment.id)
            )
        ).all()
        borrowers = [b for b in borrowers if b.source_item_id not in doomed]
        if not borrowers:
            await asyncio.to_thread(_drop_own_file, ledger)
            continue
        heir, *others = borrowers
        heir_item = await session.get(SourceItem, heir.source_item_id)
        heir_dir = Path(heir_item.raw_path).parent / DOC_DIR
        safe = paths.safe_name(heir.name)
        target = heir_dir / ("_" + safe if safe.startswith(PAGE) else safe)
        await asyncio.to_thread(_move, Path(ledger.raw_path), target)
        heir.shared_from, heir.raw_path, heir.gate0_reason = None, str(target), None
        for other in others:
            other.shared_from, other.raw_path = heir.id, str(target)
        names = list(heir_item.acl_source.get("attachments", []))
        heir_item.acl_source = {
            **heir_item.acl_source,
            "attachments": sorted({*names, target.name}),
        }
        heir_item.silver_hash = None
        ledger.raw_path = None


def _move(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(source), str(target))


# --- prune --------------------------------------------------------------------------------


async def _prune(ctx: _RawContext, store, listing_ok, count_before, count_after):
    source, run = ctx.source, ctx.run
    async with db.session_scope() as session:
        active = dict(
            (
                await session.execute(
                    select(SourceItem.external_id, SourceItem.id).where(
                        SourceItem.data_source_id == source.id, SourceItem.state == "active"
                    )
                )
            ).all()
        )
    if run.mode == "full":
        doomed = sorted(set(active) - ctx.seen - ctx.refused)
    elif ctx.driver.tombstones:
        doomed = sorted(set(ctx.tombstones) & set(active))
    else:
        doomed = []
    ctx.to_delete = len(doomed)
    decision = prune.decide(
        prune.PruneInput(
            mode=run.mode,
            tombstones=ctx.driver.tombstones,
            listing_ok=listing_ok,
            count_before=count_before,
            count_after=count_after,
            seen=len(ctx.seen),
            to_delete=len(doomed),
            max_ratio=source.prune_max_ratio or ctx.settings.prune_max_ratio,
            force=run.force_prune,
        )
    )
    if not decision.allowed:
        if decision.decision not in ("none",):
            log.warning(
                "prune_refused source=%s run=%s decision=%s to_delete=%d before=%s after=%s "
                "seen=%d ratio=%s",
                source.id, run.id, decision.decision, len(doomed), count_before, count_after,
                len(ctx.seen), decision.ratio,
            )  # fmt: skip
        return decision
    try:
        ctx.stats.deleted = await prune_items(run.id, store, [active[e] for e in doomed])
    except VectorStoreError as exc:
        ctx.stats.error(None, "prune_failed", f"vector store: {exc.code}")
        return prune.PruneDecision("prune_failed", decision.ratio)
    if decision.decision == "forced":
        log.warning(
            "prune_forced source=%s run=%s deleted=%d ratio=%s requested_by=%s",
            source.id, run.id, ctx.stats.deleted, decision.ratio, run.requested_by,
        )  # fmt: skip
    return decision


async def prune_items(run_id: uuid.UUID, store, item_ids: list[uuid.UUID]) -> int:
    """Vector store first (raises: nothing else changes), then rows, then files."""
    if not item_ids:
        return 0
    async with db.session_scope() as session:
        items = list(
            (await session.scalars(select(SourceItem).where(SourceItem.id.in_(item_ids)))).all()
        )
        document_ids = [i.document_id for i in items if i.document_id is not None]
        # FOLLOWUP-331: each document is deleted in its own KB's collection.
        kb_of = dict(
            (
                await session.execute(
                    select(Document.id, Document.kb_id).where(Document.id.in_(document_ids))
                )
            ).all()
        )
        await removal.remove_vectors(store, [(kb_of[d], d) for d in document_ids])
        ledgers = list(
            (
                await session.scalars(
                    select(SourceAttachment).where(SourceAttachment.source_item_id.in_(item_ids))
                )
            ).all()
        )
        await _release(session, ledgers, frozenset(item_ids))
        for ledger in ledgers:
            ledger.raw_path = None  # its file moved to an heir or goes with the item's tree
        await removal.remove_rows(session, document_ids)
        raw_dirs = [Path(i.raw_path).parent for i in items if i.raw_path]
        for item in items:
            item.state, item.raw_path, item.last_run_id = "deleted", None, run_id
            item.silver_hash = None
        await session.commit()
    for directory in raw_dirs:
        await asyncio.to_thread(shutil.rmtree, directory, True)
    return len(items)


def item_acl(source: DataSource, groups, email_users, rules) -> dict:
    """An item's ACL from its source groups (mapped now) and its matched member e-mails."""
    resolved = acl.resolve(groups, (), rules, {}, most_specific=source.kind == "fs")
    if resolved.default_admin and email_users:
        roles, users, default_admin = [], list(email_users), False
    else:
        roles = list(resolved.roles)
        users = list(dict.fromkeys([*resolved.users, *email_users]))
        default_admin = resolved.default_admin
    return {
        "roles": roles,
        "users": users,
        "unmapped": list(resolved.unmapped_groups),
        "default_admin": default_admin,
    }


async def _reresolve_acl(ctx: _RawContext, store) -> None:
    """Every raw run maps the stored groups of all the source's items again (no request to the
    source): a mapping change, or a changed permission under unchanged bytes, reaches the
    document and the vector store on the next sync (C15), also for items a delta did not list."""
    async with db.session_scope() as session:
        rows = (
            await session.execute(
                select(SourceItem, Document)
                .join(Document, Document.id == SourceItem.document_id)
                .where(
                    SourceItem.data_source_id == ctx.source.id,
                    SourceItem.state == "active",
                    Document.deleted_at.is_(None),
                )
            )
        ).all()
        changed = 0
        for item, document in rows:
            stored = item.acl_source or {}
            fresh = item_acl(
                ctx.source, stored.get("groups", []), stored.get("email_users", []), ctx.rules
            )
            item.acl_source = {**stored, **fresh}
            roles = sorted(fresh["roles"])
            users = sorted(fresh["users"])
            if (sorted(document.acl_roles), sorted(map(str, document.acl_users))) == (roles, users):
                continue
            try:
                await store.update_acl(
                    document.kb_id, document.id, fresh["roles"], [uuid.UUID(u) for u in users]
                )
            except VectorStoreError as exc:
                ctx.stats.error(item.external_id, "acl_update_failed", exc.code)
                continue
            document.acl_roles = list(fresh["roles"])
            document.acl_users = [uuid.UUID(u) for u in users]
            changed += 1
        await session.commit()
    if changed:
        log.info("source_acl_updated source=%s documents=%d", ctx.source.id, changed)


async def _alert_prune_refused(ctx: _RawContext, decision, count_after) -> None:
    from ffcore.services import alerts

    await alerts.emit(
        ctx.settings,
        "prune_refused",
        {
            "data_source_id": str(ctx.source.id),
            "data_source": ctx.source.key,
            "run_id": str(ctx.run.id),
            "to_delete": ctx.to_delete,
            "ratio": None if decision.ratio in (None, float("inf")) else round(decision.ratio, 4),
            "count_after": count_after,
            "max_ratio": ctx.source.prune_max_ratio or ctx.settings.prune_max_ratio,
        },
        project_id=ctx.source.project_id,
        dedupe_key=f"prune_refused:{ctx.source.id}:{ctx.run.id}",
    )


async def _pending_silver(session, source_id: uuid.UUID) -> bool:
    return bool(
        await session.scalar(
            select(func.count())
            .select_from(SourceItem)
            .where(
                SourceItem.data_source_id == source_id,
                SourceItem.state == "active",
                SourceItem.gate0_status == "ok",
                SourceItem.raw_path.is_not(None),
                SourceItem.silver_hash.is_distinct_from(SourceItem.content_hash),
            )
        )
    )


# --- silver and gold (ingest worker) -------------------------------------------------------


class _Cancelled(Exception):
    """Someone cancelled the run between two items."""


@dataclass
class _Progress:
    """Where a silver or gold run stands between its slices (16-6, BUG-288). It is kept as JSON
    in the cursor of the layer's own `source_sync_state` row while the run is active (nothing
    else reads a silver or gold cursor); the end of the run puts a time back."""

    run: str
    after: str | None = None  # silver: the last external_id done; gold: `reindex_gold`'s position
    waiting: bool = False  # between two slices: the next message may take the run
    at: str = ""  # the last time a slice started or stopped
    previous: str | None = None  # the cursor before this run
    in_a_row: int = 0  # silver: infrastructure errors since the last success (04-8)
    # 347: the documents whose embedding goes on in the next slice (gold: every one that did in
    # this run, its position has the exact ones). A run that ends marks the half done among them.
    carried: list[str] = field(default_factory=list)

    @classmethod
    def read(cls, cursor: str | None) -> "_Progress | None":
        return cls(**json.loads(cursor)) if cursor and cursor.startswith("{") else None

    def write(self) -> str:
        values = asdict(self)
        if not self.carried:
            del values["carried"]  # as 0.2.6 wrote it
        return json.dumps(values)


async def _claim_layer(run_id: uuid.UUID) -> tuple[SyncRun, DataSource, _Progress, Stats]:
    """Takes a queued run, or a run waiting between two slices, under the run's row lock: of two
    messages for one run only one works on it, the other is refused `run_not_queued`."""
    async with db.session_scope() as session:
        run = await session.get(SyncRun, run_id, with_for_update=True)
        if run is None:
            raise LookupError(f"sync run {run_id} not found")
        if run.layer not in ("silver", "gold"):
            raise SourceError("run_not_queued", f"run {run_id} is not a silver or gold run")
        state = await _cursor(session, run.data_source_id, run.layer)
        if state is None:
            state = SourceSyncState(data_source_id=run.data_source_id, layer=run.layer)
            session.add(state)
        progress = _Progress.read(state.cursor)
        if run.status == "queued":
            # A run that ended without its worker (`run_abandoned`) leaves its progress behind.
            previous = progress.previous if progress else state.cursor
            if progress is not None:
                await _give_up_carried(session, progress)
            progress = _Progress(run=str(run.id), previous=previous)
            run.status, run.started_at = "running", _now()
        elif not (
            run.status == "running"
            and progress is not None
            and progress.run == str(run.id)
            and progress.waiting
        ):
            raise SourceError("run_not_queued", f"run {run_id} is {run.status} ({run.layer})")
        progress.waiting, progress.at = False, _now().isoformat()
        state.cursor = progress.write()
        stats = Stats(**{name: getattr(run, name) for name in Stats().columns()})
        stats.errors = list(stats.errors or [])
        source = await session.get(DataSource, run.data_source_id)
        await session.commit()
        session.expunge_all()
    return run, source, progress, stats


async def _give_up_carried(session, progress: _Progress) -> list[str]:
    """347: the run does not go on. The documents it carried and did not finish are `failed` with
    `run_stopped`; their items stay open (`silver_hash`), so the next silver delta takes them.
    Returns the items' external ids."""
    marked = await ingest.give_up_carried(session, [uuid.UUID(c) for c in progress.carried])
    progress.carried = []
    if not marked:
        return []
    statement = select(SourceItem.external_id).where(SourceItem.document_id.in_(marked))
    return list((await session.scalars(statement.order_by(SourceItem.external_id))).all())


async def abandon_carried(session, run: SyncRun) -> None:
    """347: for a run given up without its worker (`run_abandoned`). The caller commits."""
    if run.layer == "raw":
        return
    state = await _cursor(session, run.data_source_id, run.layer)
    progress = _Progress.read(state.cursor) if state is not None else None
    if progress is not None and progress.run == str(run.id):
        await _give_up_carried(session, progress)
        state.cursor = progress.write()


async def _pause_layer(run: SyncRun, stats: Stats, progress: _Progress) -> bool:
    """The run waits for its next slice: the counters so far are visible, anyone may take it.
    False when it was cancelled meanwhile: it does not wait for its turn only to end."""
    async with db.session_scope() as session:
        row = await session.get(SyncRun, run.id, with_for_update=True)
        if row.status != "running":
            raise SourceError("run_not_queued", f"run {run.id} is {row.status}")
        if row.cancel_requested:
            return False
        for name, value in stats.columns().items():
            setattr(row, name, value)
        progress.waiting, progress.at = True, _now().isoformat()
        (await _cursor(session, run.data_source_id, run.layer)).cursor = progress.write()
        await session.commit()
    return True


STOPPED_HALF = "the run ended before the document had all its vectors"


async def cancel_waiting(session, run: SyncRun) -> bool:
    """Ends a silver or gold run that waits between two slices; its message is refused later. The
    caller holds the run's row lock and commits. False: a slice is at work (or it is a raw run)."""
    if run.status != "running" or run.layer == "raw":
        return False
    state = await _cursor(session, run.data_source_id, run.layer)
    progress = _Progress.read(state.cursor) if state is not None else None
    if progress is None or progress.run != str(run.id) or not progress.waiting:
        return False
    for external_id in await _give_up_carried(session, progress):
        run.listed += 1
        run.errors = [*(run.errors or []), _stopped_error(external_id)]
    state.cursor = progress.previous
    run.status, run.ended_at = "cancelled", _now()
    return True


def _stopped_error(external_id: str) -> dict:
    stats = Stats()
    stats.error(external_id, ingest.RUN_STOPPED, STOPPED_HALF)
    return stats.errors[0]


async def _end_layer(
    run: SyncRun, stats: Stats, progress: _Progress, status: str, error: str | None = None
) -> dict:
    async with db.session_scope() as session:
        if status == "completed" and not _item_errors(stats):
            await _advance(session, run.data_source_id, run.layer, run.started_at.isoformat())
        else:
            state = await _cursor(session, run.data_source_id, run.layer)
            state.cursor = progress.previous
        if status != "completed":
            for external_id in await _give_up_carried(session, progress):
                stats.listed += 1
                stats.error(external_id, ingest.RUN_STOPPED, STOPPED_HALF)
        await _finish(run.id, stats, status=status, error=error, session=session)
        await session.commit()
    if status == "completed":
        return {"status": status, **stats.columns()}
    return {"status": status} if error is None else {"status": status, "error": error}


async def last_activity(session, run: SyncRun) -> tuple[datetime, bool]:
    """When a running run last showed life, and whether it waits in the queue since then: a silver
    or gold run starts or stops a slice every few minutes, however long it takes as a whole."""
    if run.layer != "raw":
        state = await _cursor(session, run.data_source_id, run.layer)
        progress = _Progress.read(state.cursor) if state is not None else None
        if progress is not None and progress.run == str(run.id):
            return datetime.fromisoformat(progress.at), progress.waiting
    return run.started_at, False


async def run_layer(
    run_id: uuid.UUID,
    *,
    settings: Settings,
    store: VectorStore,
    embed_client,
    convert: Callable = ingest.convert_bounded,
    ingest_queue: JobQueue | None = None,
    slice_s: float | None = None,
) -> dict:
    """One silver or gold run, or its next slice: with an `ingest_queue` the run stops between two
    items after `slice_s` (`jobs.SLICE_S`) and queues itself again, behind what waits there
    (16-6). Without a queue it runs to its end."""
    began = time.monotonic()
    run, source, progress, stats = await _claim_layer(run_id)
    if ingest_queue is None:
        slice_s = None
    elif slice_s is None:
        slice_s = jobs.SLICE_S
    try:
        if not await _kb_alive(source):
            stats.error(None, "kb_deleted", "the source's knowledge base was deleted")
            return await _end_layer(run, stats, progress, "failed", "kb_deleted")
        if await _cancel_requested(run.id):
            raise _Cancelled()
        if run.layer == "gold":
            more = await _gold(run, source, stats, settings, store, embed_client, progress, slice_s)
        else:
            with ner_store.counting() as found:
                try:
                    more = await _silver(
                        run,
                        source,
                        stats,
                        settings,
                        store,
                        embed_client,
                        convert,
                        progress,
                        slice_s,
                    )
                finally:
                    # Of this slice: texts whose names were kept, and texts the model was asked.
                    log.info(
                        "silver_ner source=%s run=%s stored=%d asked=%d",
                        source.id, run.id, found.stored, found.asked,
                    )  # fmt: skip
    except _Cancelled:
        return await _end_layer(run, stats, progress, "cancelled")
    except asyncio.CancelledError:
        # The worker cancels a job at its time limit, and at its own shutdown; arq runs the job
        # again only after a shutdown, and that job then takes the waiting run.
        if time.monotonic() - began >= jobs.INGEST_JOB_TIMEOUT_S - 5:
            log.error("source_layer_timeout source=%s run=%s", source.id, run.id)
            stats.error(None, "run_timeout", "the worker's job limit")
            await _end_layer(run, stats, progress, "failed", "run_timeout")
        elif not await _pause_layer(run, stats, progress):
            await _end_layer(run, stats, progress, "cancelled")
        raise
    except Exception as exc:
        code = exc.code if isinstance(exc, SourceError | VectorStoreError) else "layer_failed"
        log.exception("source_layer_failed source=%s run=%s", source.id, run.id)
        stats.error(None, code, _detail(exc))
        return await _end_layer(run, stats, progress, "failed", code)
    if not more:
        return await _end_layer(run, stats, progress, "completed")
    if not await _pause_layer(run, stats, progress):
        return await _end_layer(run, stats, progress, "cancelled")
    try:
        await ingest_queue.enqueue(SOURCE_LAYER_JOB, str(run.id))
    except Exception:
        log.exception("source_layer_enqueue_failed source=%s run=%s", source.id, run.id)
        return await _end_layer(run, stats, progress, "failed", "enqueue_failed")
    log.info("source_layer_slice source=%s run=%s listed=%d", source.id, run.id, stats.listed)
    return {"status": "running", **stats.columns()}


# What a silver run works on.
SILVER_ITEMS = (
    SourceItem.state == "active",
    SourceItem.gate0_status == "ok",
    SourceItem.raw_path.is_not(None),
)


async def _silver_items(source_id: uuid.UUID, full: bool, after: str | None) -> list[SourceItem]:
    """The items a silver run still has to do, in the one order every slice uses."""
    async with db.session_scope() as session:
        statement = select(SourceItem).where(SourceItem.data_source_id == source_id, *SILVER_ITEMS)
        if after is not None:
            statement = statement.where(SourceItem.external_id > after)
        if not full:
            statement = statement.where(
                SourceItem.silver_hash.is_distinct_from(SourceItem.content_hash)
            )
        items = list((await session.scalars(statement.order_by(SourceItem.external_id))).all())
        session.expunge_all()
    return items


async def _carried_items(source_id: uuid.UUID, carried: list[str]) -> list[SourceItem]:
    """347: the items of the documents the slice before carried, in its order, still to be done."""
    async with db.session_scope() as session:
        statement = select(SourceItem).where(
            SourceItem.data_source_id == source_id,
            *SILVER_ITEMS,
            SourceItem.document_id.in_([uuid.UUID(c) for c in carried]),
            SourceItem.silver_hash.is_distinct_from(SourceItem.content_hash),
        )
        items = list((await session.scalars(statement)).all())
        session.expunge_all()
    return sorted(items, key=lambda item: carried.index(str(item.document_id)))


async def _open_items(source_id: uuid.UUID) -> None:
    """Before a full silver run: every item is open until the run did it, so that the next delta
    takes the rest of a run that was stopped or cancelled (04-8 r1)."""
    async with db.session_scope() as session:
        await session.execute(
            update(SourceItem)
            .where(SourceItem.data_source_id == source_id, *SILVER_ITEMS)
            .values(silver_hash=None)
            .execution_options(synchronize_session=False)
        )
        await session.commit()


async def _silver(
    run, source, stats, settings, store, embed_client, convert, progress, slice_s
) -> bool:
    """Works until `slice_s` is over, at least one item; True when items are left. `progress` and
    `stats` change together, after each item: whatever stops the run finds both right. Several
    infrastructure errors in a row end the run (04-8). 327: an item's gold waits for the group
    call of the items after it (`Window`); the item is counted when its gold is done, in order.
    When the errors in a row stop the run, the items still waiting are errors `run_stopped`, their
    documents `failed`, and the items stay open for the next run. 347: an item whose vectors do
    not fit the slice is carried: not counted, no error; the next slice goes on with its gold."""
    driver = make_driver(source, settings)
    end = None if slice_s is None else time.monotonic() + slice_s
    clock = None if slice_s is None else SliceClock.start()
    shown, again, paused = _Shown(run.id), set(), False

    def passed(item: SourceItem) -> None:
        # A carried item is behind the run's place already.
        if item.external_id not in again:
            progress.after = item.external_id

    def closed(document_id) -> None:
        if str(document_id) in progress.carried:
            progress.carried.remove(str(document_id))

    async def record(item: SourceItem, outcome) -> None:
        nonlocal paused
        exc = outcome.error
        if isinstance(exc, EmbeddingPaused):
            paused = True
            if str(exc.document_id) not in progress.carried:
                progress.carried.append(str(exc.document_id))
            passed(item)
            return
        if item.external_id in again:
            closed(item.document_id)
        if exc is not None:
            code, infrastructure = ingest.failure(exc)
            if isinstance(exc, SourceError):
                code = exc.code
            elif outcome.expired:
                code = "item_timeout"
            if not isinstance(exc, SourceError | ingest.DocumentFailed):
                log.error(
                    "source_silver_failed source=%s item=%s",
                    source.id, item.id, exc_info=(type(exc), exc, exc.__traceback__),
                )  # fmt: skip
            stats.error(item.external_id, code, _detail(exc))
            progress.in_a_row += infrastructure
        else:
            infrastructure, progress.in_a_row = False, 0
            if outcome.result:
                stats.added += 1
            else:
                stats.updated += 1
        stats.listed += 1
        passed(item)
        await shown(stats)
        if infrastructure and progress.in_a_row >= ingest.MAX_INFRASTRUCTURE_ERRORS:
            raise SourceError(code, f"{progress.in_a_row} documents in a row")

    async def abandon(item: SourceItem, later) -> None:
        await ingest.stopped_before_gold(later.document_id)
        closed(later.document_id)
        stats.error(
            item.external_id,
            ingest.RUN_STOPPED,
            f"{ingest.MAX_INFRASTRUCTURE_ERRORS} errors in a row stopped the run before gold",
        )
        stats.listed += 1

    # 320b: up to the source's parallel_documents items at once, counted in their order.
    lane = (source.id, source.parallel_documents)
    window = Window(GroupEmbedClient(embed_client, settings, clock), record, abandon)

    async def started(item: SourceItem):
        options = {"resume": True} if item.external_id in again else {}
        limit = jobs.ITEM_TIMEOUT_S
        return await settle(
            lambda: _silver_item(
                item,
                source,
                driver,
                settings,
                store,
                window.group,
                convert,
                run.started_at,
                **options,
            ),
            limit if clock is None else clock.budget(limit),
        )

    try:
        if run.mode == "full" and progress.after is None:
            await _open_items(source.id)
        items = await _silver_items(source.id, run.mode == "full", progress.after)
        if progress.after is None:
            await shown.start(stats, len(items))
        if progress.carried:
            carried = await _carried_items(source.id, progress.carried)
            again = {item.external_id for item in carried}
            # One that is whole by now (a slice cut after it) is counted without work.
            whole = len(progress.carried) - len(carried)
            stats.listed, stats.updated = stats.listed + whole, stats.updated + whole
            progress.carried = [str(item.document_id) for item in carried]
            items = carried + [item for item in items if item.external_id not in again]
        runner = window.runner(items, started, lane=lambda _: lane)
        ingest.want_converters(runner.width)
        window.width = runner.width
        cancelled = False

        async def after(_item: SourceItem) -> None:
            nonlocal cancelled
            if runner.stopped or not runner.remaining:
                return
            if await _cancel_requested(run.id):
                # The items already begun are finished, then the run stops.
                cancelled = True
                runner.stop()
            elif paused or (end is not None and time.monotonic() >= end):
                runner.stop()

        async with runner:
            await window.take(runner, after)
        await window.drain()
        if cancelled:
            raise _Cancelled()
        return runner.stopped or bool(progress.carried)
    finally:
        await driver.aclose()


async def _silver_item(
    item,
    source,
    driver,
    settings,
    store,
    embed_client,
    convert,
    since: datetime | None = None,
    *,
    resume: bool = False,
) -> bool:
    """One item into silver and gold; True when it is new: it had no document, or its document
    was made in this run (`since`, the run's start; R-327-0001 MINOR-2: a run cut and taken up
    again finds the document it registered before). A document that ended `failed` or
    `timeout` is raised (04-8). The item is done when the document is, or failed by its own fault:
    a schedule does not convert a broken file again every few minutes. Whatever else stops it
    leaves the item open for the next delta, also in a full run over an item that was done.
    `resume` (347): carried from the slice before; its gold goes on from the silver there is."""
    _refuse_personnel_data(
        source, (item.acl_source or {}).get("space", "default"), item.external_id
    )
    payload_path = Path(item.raw_path)
    raw = RawPayload(
        content=await asyncio.to_thread(payload_path.read_bytes),
        ext=payload_path.suffix.lstrip("."),
    )
    ref = ItemRef(
        external_id=item.external_id,
        title=item.title or item.external_id,
        url=item.external_url,
        updated_at=item.external_updated_at,
        space=(item.acl_source or {}).get("space", "default"),
    )
    rendered = driver.render(ref, raw)
    ext = PurePosixPath(rendered.filename).suffix.lower()
    page = payload_path.parent / DOC_DIR / f"{PAGE}{ext}"
    await asyncio.to_thread(_write_atomic, page, rendered.content)
    acl_source = item.acl_source or {}
    names = list(acl_source.get("attachments", []))

    async def done(report: ingest.IngestReport) -> bool:
        if report.failure is None or not report.failure.infrastructure:
            await _mark_silver(item, document_id, done=True)
        report.checked()
        return item.document_id is None or await _made_since(document_id, since)

    async def finish(found: uuid.UUID):
        nonlocal document_id
        document_id = found
        await _mark_silver(item, document_id, done=False)
        if isinstance(embed_client, GroupEmbedClient):
            # 327: a `Later` whose gold is made after the group call (the silver run's window).
            return await ingest.ingest_in_group(
                document_id,
                settings=settings,
                store=store,
                group=embed_client,
                convert=convert,
                attachments=names,
                then=done,
                resume=resume,
            )
        report = await ingest.ingest_document(
            document_id,
            settings=settings,
            store=store,
            embed_client=embed_client,
            convert=convert,
            attachments=names,
        )
        return await done(report)

    document_id: uuid.UUID | None = None

    if item.document_id is not None:
        async with db.session_scope() as session:
            document = await session.get(Document, item.document_id)
        if (
            document is not None
            and document.deleted_at is None
            and document.sha256 == _sha256(rendered.content)
        ):
            # Same page bytes (a full silver run, an attachment change): reconvert this
            # document from raw; registering it again would make a new version (raw_ingest).
            return await finish(document.id)
    metadata = {
        "kb_id": str(source.kb_id),
        "filename": document_filename(source.key, item.external_id, rendered.filename),
        "source": f"{source.kind}:{ref.space}",
        "source_item_id": str(item.id),
        "data_source_id": str(source.id),
        "source_url": item.external_url,
        "title": item.title,
        "breadcrumb": " › ".join(rendered.breadcrumb) if rendered.breadcrumb else None,
        "updated_at_source": item.external_updated_at.isoformat()
        if item.external_updated_at
        else None,
        "attachments": names,
    }
    metadata = {k: v for k, v in metadata.items() if v is not None}
    document_id = await ingest.register_from_raw(
        str(page),
        metadata,
        {"roles": acl_source.get("roles", ["admin"]), "users": acl_source.get("users", [])},
        text_filter=source.text_filter,
        settings=settings,
    )
    return await finish(document_id)


async def _made_since(document_id: uuid.UUID, since: datetime | None) -> bool:
    """The document is a first version made at or after `since`."""
    if since is None:
        return False
    async with db.session_scope() as session:
        document = await session.get(Document, document_id)
    return document.version == 1 and document.created_at >= since


async def _mark_silver(item: SourceItem, document_id: uuid.UUID, *, done: bool) -> None:
    """The item's document, and whether the next silver delta leaves the item alone."""
    async with db.session_scope() as session:
        row = await session.get(SourceItem, item.id)
        row.document_id = document_id
        row.silver_hash = item.content_hash if done else None
        await session.commit()


async def _source_documents(source_id: uuid.UUID) -> dict[uuid.UUID, str]:
    """The documents of a source's active items, with the item's external id."""
    async with db.session_scope() as session:
        rows = await session.execute(
            select(SourceItem.document_id, SourceItem.external_id).where(
                SourceItem.data_source_id == source_id,
                SourceItem.state == "active",
                SourceItem.document_id.is_not(None),
            )
        )
        return {document_id: external_id for document_id, external_id in rows}


def _with_gold(stats: Stats, report: ingest.ReindexReport, documents: dict) -> Stats:
    """The run's counters together with those of the slice at work."""
    errors = {**dict.fromkeys(report.timeouts, "item_timeout"), **report.errors}
    both = replace(
        stats,
        listed=stats.listed + report.documents,
        updated=stats.updated + report.documents - len(errors),
        reused=stats.reused + report.reused,
        errors=list(stats.errors),
    )
    for document_id, code in errors.items():
        both.error(documents[document_id], code)
    return both


async def _gold(run, source, stats, settings, store, embed_client, progress, slice_s) -> bool:
    """One slice of the source's documents; True when documents are left."""
    documents = await _source_documents(source.id)
    stopped, shown = None, _Shown(run.id)
    if progress.after is None:
        await shown.start(
            stats, await ingest.count_gold(source.kb_id, run.mode == "full", list(documents))
        )

    async def on_progress(report: ingest.ReindexReport) -> None:
        progress.carried = sorted({*progress.carried, *(str(c) for c in report.carried)})
        await shown(_with_gold(stats, report, documents))

    try:
        report = await ingest.reindex_gold(
            source.kb_id,
            full=run.mode == "full",
            settings=settings,
            store=store,
            embed_client=embed_client,
            document_ids=list(documents),
            position=progress.after,
            slice_s=slice_s,
            on_progress=on_progress,
        )
    except ingest.ReindexStopped as exc:
        stopped, report = exc, exc.report
    for name, value in _with_gold(stats, report, documents).columns().items():
        setattr(stats, name, value)
    if stopped is not None:
        raise SourceError(stopped.code, str(stopped))
    progress.after = report.position
    return report.position is not None
