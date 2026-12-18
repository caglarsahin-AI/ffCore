"""Data sources (16): register, test, sync, follow runs and items, map permissions.

Developers and above register and sync sources (the console's Data sources screen, minimum role
developer); permission mappings and a forced delete are the project admin's (they decide who
reads the documents, as a document ACL change is, 04b-1 r1). Credentials are stored encrypted
and returned as `***`; a field sent back as `***` keeps its stored value. A kind no driver
serves, or an internet deployment while OFFLINE=true, is 422 `source_kind_unavailable` (the
profile difference is the OFFLINE value). A network folder's root must stay inside
FS_SOURCES_BASE (400 `path_outside_base`, C5).

A sync request queues one run; a second request while a run of the same source is queued or
running is 409 `sync_running` (one active run per source, D3).

Removing a source (FOLLOWUP-273): a project admin empties it (`POST .../empty`, an emptying run
that never asks the source and deletes every item it brought), then deletes it (204).
"""

from pathlib import Path
from typing import Annotated
from uuid import UUID

import httpx2
from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import ValidationError
from sqlalchemy import Text, and_, any_, case, func, literal, select
from sqlalchemy.dialects.postgresql import ARRAY

from ffcore.api.common import (
    ERROR_RESPONSES,
    SessionDep,
    conflict,
    invalid,
    not_found,
    path_resource,
)
from ffcore.api.sources_schemas import (
    AclGroupList,
    AclGroupOut,
    AclMappingList,
    AclMappingOut,
    AclMappingsPut,
    ActiveRun,
    DataSourceCreate,
    DataSourceList,
    DataSourceOut,
    DataSourceUpdate,
    SourceAttachmentOut,
    SourceConnectionTest,
    SourceDocumentStatus,
    SourceItemList,
    SourceItemOut,
    SyncRequest,
    SyncRunList,
    SyncRunOut,
)
from ffcore.core.audit import audited
from ffcore.core.auth import Actor, authorize, require_role, require_superadmin
from ffcore.core.config import Settings, get_settings
from ffcore.core.egress import refuse_platform_target
from ffcore.core.errors import ApiError
from ffcore.core.secrets import decrypt_json, encrypt_json
from ffcore.knowledge import ingest_mask, jobs, raw_staging
from ffcore.models.identity import ProjectMember
from ffcore.models.knowledge import Document, KnowledgeBase
from ffcore.models.sources import (
    AclMapping,
    DataSource,
    SourceAttachment,
    SourceItem,
    SyncRun,
)
from ffcore.services.external_config import origin
from ffcore.sources import engine, paths, policy, registry, scheduler
from ffcore.sources.base import SourceError
from ffcore.sources.schedule import Schedule

router = APIRouter(
    prefix="/projects/{project_id}/data-sources",
    tags=["data-sources"],
    responses=ERROR_RESPONSES,
)

Reader = Annotated[Actor, Depends(require_role("developer"))]
Editor = Annotated[Actor, Depends(require_role("developer", write=True))]
Admin = Annotated[Actor, Depends(require_role("admin", write=True))]
# 16-3-2 S1: the reported groups name the source's people and folders; project admins read them
GroupReader = Annotated[Actor, Depends(require_role("admin"))]
FORCE_PRUNE = require_role("admin", write=True)
# 16-1 r1 MAJOR-1 (A): who registers each kind and changes what it reads (sources/policy.py).
REGISTRARS = {
    policy.SUPERADMIN: require_superadmin(write=True),
    policy.PROJECT_ADMIN: require_role("admin", write=True),
}
SettingsDep = Annotated[Settings, Depends(get_settings)]
SourceIdDep = Annotated[str, Depends(path_resource("source_id"))]
MASK = "***"
# Audit payloads: the configuration may name internal hosts and paths; credentials never reach
# the response, so they never reach the audit row either.
AUDIT_MASKED = ("config", "secret", "last_error")


def ingest_queue_dependency(settings: SettingsDep) -> jobs.JobQueue:
    return jobs.get_queue(settings)


def sync_queue_dependency(settings: SettingsDep):
    return scheduler.get_sync_queue(settings)


IngestQueueDep = Annotated[jobs.JobQueue, Depends(ingest_queue_dependency)]
SyncQueueDep = Annotated[object, Depends(sync_queue_dependency)]


async def _require_registrar(request: Request, actor: Actor, project_id, kind: str) -> None:
    """A network folder is the installation's (one FS_SOURCES_BASE for every project): only the
    superadmin registers it or changes its root/filters (403 fs_source_superadmin_only). The
    other kinds bring the project's own credentials: the project admin. The refusal is the
    audit row's `denied` outcome (authorize records its reason)."""
    rule = policy.registrar(kind)
    scope = None if rule == policy.SUPERADMIN else str(project_id)
    try:
        await authorize(request, actor, scope, REGISTRARS[rule])
    except ApiError as exc:
        if rule != policy.SUPERADMIN or exc.status_code != 403:
            raise
        error = ApiError(
            403,
            "permission_error",
            "fs_source_superadmin_only",
            "A network folder is shared by the whole installation: its source and its root or "
            "filters are set by a superadmin.",
        )
        if getattr(exc, "audit_detail", None) is not None:
            error.audit_detail = exc.audit_detail
        raise error from None


def _source_error(exc: SourceError) -> ApiError:
    if exc.code == "path_outside_base":
        return ApiError(400, "invalid_request_error", exc.code, exc.detail)
    return invalid(exc.code, exc.detail)


def _validate(
    kind: str,
    deployment: str | None,
    config: dict,
    secret: dict | None,
    settings,
    text_filter: str | None = None,
):
    """The driver for (kind, deployment), the validated configuration and credentials.
    A personnel-data folder needs the pii_ner text filter (FOLLOWUP-263, karar 5)."""
    try:
        driver = registry.driver_for(kind, deployment, settings)
    except SourceError as exc:
        raise _source_error(exc) from None
    if kind == "fs":
        try:
            root = paths.check_root(str(config.get("root", "")))
        except SourceError as exc:
            raise _source_error(exc) from None
        if text_filter != "pii_ner" and raw_staging.personnel_data(f"fs:{root}", f"{root}/x"):
            raise invalid(
                "prsim_requires_ner",
                "This folder holds personnel data; it is indexed only with the pii_ner "
                "text filter (names masked).",
            )
    try:
        normalized = driver.config_model.model_validate(config).model_dump(mode="json")
    except ValidationError as exc:
        raise invalid("config_invalid", _first_error(exc)) from None
    if driver.secret_model is None:
        if secret:
            raise invalid("secret_unexpected", f"{kind} sources take no credentials.")
        clean_secret = None
    else:
        if not secret:
            raise invalid("secret_required", f"{kind} sources need credentials.")
        try:
            clean_secret = driver.secret_model.model_validate(secret).model_dump(
                mode="json", exclude_none=True
            )
        except ValidationError as exc:
            raise invalid("secret_invalid", _first_error(exc, values=False)) from None
    for field in getattr(driver, "url_fields", ("base_url",)):
        refuse_platform_target(normalized.get(field), settings, field.replace("_", " "))
    check = getattr(driver, "check", None)  # 16-2: rules across config, secret and deployment
    if check is not None:
        try:
            check(deployment, normalized, clean_secret)
        except SourceError as exc:
            raise _source_error(exc) from None
    if kind == "fs":
        try:
            paths.resolve_root(settings.fs_sources_base, normalized["root"])
        except SourceError as exc:
            raise _source_error(exc) from None
    return driver, normalized, clean_secret


def _address_moved(stored: dict, config: dict) -> bool:
    """`base_url` now names another origin (scheme, host, port). A stored address that does not
    parse has none to compare; a new one that does not parse is refused by `_validate`."""
    if "base_url" not in stored:
        return False
    try:
        new = origin(str(config.get("base_url") or "").strip())
    except (httpx2.InvalidURL, ValueError):
        return False
    try:
        return new != origin(stored["base_url"])
    except (httpx2.InvalidURL, ValueError):
        return True


def _first_error(exc: ValidationError, *, values: bool = True) -> str:
    error = exc.errors()[0]
    where = ".".join(str(p) for p in error.get("loc", ())) or "body"
    message = error.get("msg", "invalid")
    return f"{where}: {message}" if values else f"{where}: invalid value"


async def _source(session, project_id: UUID, source_id: UUID) -> DataSource:
    source = await session.scalar(
        select(DataSource).where(
            DataSource.id == source_id,
            DataSource.project_id == project_id,
            DataSource.deleted_at.is_(None),
        )
    )
    if source is None:
        raise not_found("data_source")
    return source


def _masked(source: DataSource, settings: Settings) -> dict[str, str] | None:
    if source.secret_encrypted is None:
        return None
    return dict.fromkeys(sorted(decrypt_json(source.secret_encrypted, settings)), MASK)


async def _out(session, source: DataSource, settings: Settings) -> DataSourceOut:
    await session.flush()
    await session.refresh(source)
    active = await session.scalar(
        select(SyncRun).where(
            SyncRun.data_source_id == source.id, SyncRun.status.in_(("queued", "running"))
        )
    )
    items = await session.scalar(
        select(func.count())
        .select_from(SourceItem)
        .where(SourceItem.data_source_id == source.id, SourceItem.state == "active")
    )
    return DataSourceOut(
        id=source.id,
        project_id=source.project_id,
        kb_id=source.kb_id,
        key=source.key,
        name=source.name,
        kind=source.kind,
        deployment=source.deployment,
        config=source.config,
        secret=_masked(source, settings),
        schedule=Schedule.model_validate(source.schedule),
        schedule_stopped=await _schedule_stopped(session, source),
        sync_mode=source.sync_mode,
        prune_max_ratio=source.prune_max_ratio,
        effective_prune_max_ratio=source.prune_max_ratio or settings.prune_max_ratio,
        text_filter=source.text_filter,
        effective_text_filter=ingest_mask.applied_filter(source.text_filter, settings),
        text_filter_locked=await _text_filter_locked(session, source, active is not None),
        parallel_documents=source.parallel_documents,
        status=source.status,
        last_sync_at=source.last_sync_at,
        last_error=source.last_error,
        active_run=ActiveRun(
            id=active.id, layer=active.layer, mode=active.mode, status=active.status
        )
        if active
        else None,
        items=items or 0,
        created_by=source.created_by,
        created_at=source.created_at,
        updated_at=source.updated_at,
    )


async def _schedule_stopped(session, source: DataSource) -> str | None:
    """16-5: the tick's own rule, shown. `last_error` is not enough: a silver run clears it."""
    if source.status != "active" or (source.schedule or {}).get("kind", "manual") == "manual":
        return None
    refused = await scheduler.sign_in_refused(session, [source.id])
    return scheduler.SIGN_IN_REFUSED if refused else None


async def _before(project_id: UUID, source_id: UUID, session, settings, **_):
    return await _out(session, await _source(session, project_id, source_id), settings)


@router.get("", response_model=DataSourceList, summary="List data sources")
async def list_sources(project_id: UUID, actor: Reader, session: SessionDep, settings: SettingsDep):
    rows = (
        await session.scalars(
            select(DataSource)
            .where(DataSource.project_id == project_id, DataSource.deleted_at.is_(None))
            .order_by(DataSource.key)
        )
    ).all()
    return DataSourceList(data=[await _out(session, r, settings) for r in rows])


@router.post("", response_model=DataSourceOut, status_code=201, summary="Register a data source")
@audited("create_data_source", "data_source", redact_fields=AUDIT_MASKED)
async def create_source(
    project_id: UUID,
    body: DataSourceCreate,
    request: Request,
    actor: Editor,
    session: SessionDep,
    settings: SettingsDep,
):
    """The knowledge base must be in the project. The key is unique among the project's live
    sources (409 data_source_key_taken). Who may register which kind: sources/policy.py."""
    await _require_registrar(request, actor, project_id, body.kind.value)
    kb = await session.scalar(
        select(KnowledgeBase).where(
            KnowledgeBase.id == body.kb_id,
            KnowledgeBase.project_id == project_id,
            KnowledgeBase.deleted_at.is_(None),
        )
    )
    if kb is None:
        raise not_found("knowledge_base")
    deployment = body.deployment.value if body.deployment else None
    _, config, secret = _validate(
        body.kind.value, deployment, body.config, body.secret, settings, body.text_filter
    )
    taken = await session.scalar(
        select(DataSource.id).where(
            DataSource.project_id == project_id,
            DataSource.key == body.key,
            DataSource.deleted_at.is_(None),
        )
    )
    if taken is not None:
        raise conflict("data_source_key_taken", "This data source key is already used.")
    source = DataSource(
        project_id=project_id,
        kb_id=kb.id,
        key=body.key,
        name=body.name,
        kind=body.kind.value,
        deployment=deployment,
        config=config,
        secret_encrypted=encrypt_json(secret, settings) if secret else None,
        schedule=body.schedule.model_dump(exclude_none=True),
        sync_mode=body.sync_mode.value,
        prune_max_ratio=body.prune_max_ratio,
        text_filter=body.text_filter,
        parallel_documents=body.parallel_documents,
        status="active",
        created_by=actor.actor_id,
    )
    session.add(source)
    return await _out(session, source, settings)


@router.get("/{source_id}", response_model=DataSourceOut, summary="Get a data source")
async def get_source(
    project_id: UUID, source_id: UUID, actor: Reader, session: SessionDep, settings: SettingsDep
):
    return await _out(session, await _source(session, project_id, source_id), settings)


@router.patch("/{source_id}", response_model=DataSourceOut, summary="Update a data source")
@audited("update_data_source", "data_source", redact_fields=AUDIT_MASKED, load_before=_before)
async def update_source(
    project_id: UUID,
    source_id: UUID,
    body: DataSourceUpdate,
    request: Request,
    actor: Editor,
    session: SessionDep,
    settings: SettingsDep,
):
    """Kind, deployment and knowledge base are fixed (register a new source to change them).
    Changing what the source reads (config, credentials) needs its kind's registrar. A
    `base_url` on another origin needs the credentials again (422 secret_required)."""
    source = await _source(session, project_id, source_id)
    if policy.config_change_needs_registrar(body.model_dump()):
        await _require_registrar(request, actor, project_id, source.kind)
    text_filter = source.text_filter
    if body.clear_text_filter:
        text_filter = None
    elif body.text_filter is not None:
        text_filter = body.text_filter
    if text_filter != source.text_filter:
        await _text_filter_unlocked(session, source)
    if body.config is not None or body.secret is not None or text_filter != source.text_filter:
        stored = decrypt_json(source.secret_encrypted, settings) if source.secret_encrypted else {}
        secret = stored
        if body.secret is not None:
            secret = {k: (stored.get(k) if v == MASK else v) for k, v in body.secret.items()}
        config = body.config if body.config is not None else dict(source.config)
        # 16-4 r1 MAJOR-1: a stored credential goes only to the origin it was given for.
        kept = not body.secret or MASK in body.secret.values()
        if kept and _address_moved(source.config, config):
            raise invalid(
                "secret_required",
                "The address now points to another server: enter the credentials again. "
                "The stored ones are sent only to the address they were given for.",
            )
        _, config, secret = _validate(
            source.kind, source.deployment, config, secret or None, settings, text_filter
        )
        source.config = config
        source.secret_encrypted = encrypt_json(secret, settings) if secret else None
        source.text_filter = text_filter
    if body.name is not None:
        source.name = body.name
    if body.schedule is not None:
        source.schedule = body.schedule.model_dump(exclude_none=True)
    if body.sync_mode is not None:
        source.sync_mode = body.sync_mode.value
    if body.clear_prune_max_ratio:
        source.prune_max_ratio = None
    elif body.prune_max_ratio is not None:
        source.prune_max_ratio = body.prune_max_ratio
    if body.status is not None:
        source.status = body.status.value
    if body.parallel_documents is not None:
        # 320b: how a run works, not what it wrote: it changes also on a source that has read.
        source.parallel_documents = body.parallel_documents
    return await _out(session, source, settings)


async def _text_filter_locked(session, source: DataSource, active: bool | None = None) -> bool:
    """FOLLOWUP-263: the filter is fixed once the source has read anything; a change would
    leave the earlier documents under the old filter without saying so. A queued or running
    sync locks it too (rv022 R-022-8): the run may write items under the filter it loaded.
    `DataSourceOut.text_filter_locked` is this rule (R-022-12)."""
    if source.last_sync_at is not None:
        return True
    if active is None:
        active = (
            await session.scalar(
                select(SyncRun.id)
                .where(
                    SyncRun.data_source_id == source.id,
                    SyncRun.status.in_(("queued", "running")),
                )
                .limit(1)
            )
            is not None
        )
    if active:
        return True
    read = await session.scalar(
        select(SourceItem.id).where(SourceItem.data_source_id == source.id).limit(1)
    )
    return read is not None


async def _text_filter_unlocked(session, source: DataSource) -> None:
    if await _text_filter_locked(session, source):
        raise conflict(
            "text_filter_locked",
            "The text filter is fixed once the source has read anything or a sync is "
            "queued; register a new source to use another filter.",
        )


@router.delete(
    "/{source_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a data source"
)
@audited("delete_data_source", "data_source", redact_fields=AUDIT_MASKED, load_before=_before)
async def delete_source(
    project_id: UUID,
    source_id: UUID,
    request: Request,
    actor: Admin,
    session: SessionDep,
    settings: SettingsDep,
    resource_id: SourceIdDep,
) -> None:
    """Only a source without indexed items is deleted (409 data_source_has_items): empty it first
    (`POST .../empty`); deleting the source never removes documents silently."""
    source = await _source(session, project_id, source_id)
    active = await session.scalar(
        select(func.count())
        .select_from(SourceItem)
        .where(
            SourceItem.data_source_id == source.id,
            SourceItem.state == "active",
            SourceItem.document_id.is_not(None),
        )
    )
    if active:
        raise conflict(
            "data_source_has_items",
            f"{active} documents still come from this source; empty it first (POST .../empty).",
        )
    running = await session.scalar(
        select(SyncRun.id).where(
            SyncRun.data_source_id == source.id, SyncRun.status.in_(("queued", "running"))
        )
    )
    if running is not None:
        raise conflict("sync_running", "A run of this source is queued or running.")
    source.deleted_at = func.now()
    source.status = "paused"


@router.post("/{source_id}/test", response_model=SourceConnectionTest, summary="Test a data source")
async def test_source(
    project_id: UUID, source_id: UUID, actor: Editor, session: SessionDep, settings: SettingsDep
):
    """Reaches the source with the stored configuration and returns its item count; a failure
    is `reachable: false` with the error code (never the credentials)."""
    source = await _source(session, project_id, source_id)
    try:
        driver = engine.make_driver(source, settings)
    except SourceError as exc:
        return SourceConnectionTest(reachable=False, error_code=exc.code, detail=exc.detail)
    try:
        result = await driver.test_connection()
    finally:
        await driver.aclose()
    return SourceConnectionTest(
        reachable=result.reachable,
        count=result.count,
        error_code=result.error_code,
        detail=result.detail,
    )


@router.post(
    "/{source_id}/sync",
    response_model=SyncRunOut,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start a sync run",
)
@audited("sync_data_source", "data_source")
async def sync_source(
    project_id: UUID,
    source_id: UUID,
    body: SyncRequest,
    request: Request,
    actor: Editor,
    session: SessionDep,
    sync_queue: SyncQueueDep,
    ingest_queue: IngestQueueDep,
    resource_id: SourceIdDep,
):
    source = await _source(session, project_id, source_id)
    if source.status != "active":
        raise conflict("data_source_paused", "This source is paused; set status=active first.")
    mode = body.mode.value if body.mode else source.sync_mode
    if body.force_prune:
        if body.layer.value != "raw" or mode != "full":
            raise invalid("force_prune_requires_full", "force_prune applies to a full raw run.")
        await authorize(request, actor, str(project_id), FORCE_PRUNE)
    try:
        run = await engine.create_run(
            session,
            source,
            layer=body.layer.value,
            mode=mode,
            trigger="manual",
            requested_by=actor.actor_id,
            force_prune=body.force_prune,
        )
    except SourceError as exc:
        raise conflict(exc.code, exc.detail) from None
    await session.commit()
    try:
        await engine.enqueue_run(run, sync_queue=sync_queue, ingest_queue=ingest_queue)
    except Exception:
        await engine.fail_queued(run.id, "enqueue_failed")
        raise ApiError(
            503, "api_error", "queue_unavailable", "The sync queue is unavailable; try again."
        ) from None
    await session.refresh(run)
    return _run_out(run)


@router.post(
    "/{source_id}/empty",
    response_model=SyncRunOut,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Empty a data source",
)
@audited("empty_data_source", "data_source")
async def empty_source(
    project_id: UUID,
    source_id: UUID,
    request: Request,
    actor: Admin,
    session: SessionDep,
    sync_queue: SyncQueueDep,
    ingest_queue: IngestQueueDep,
    resource_id: SourceIdDep,
):
    """FOLLOWUP-273: queues an emptying run. It never contacts or lists the source (it works when
    the source system is unreachable or gone): every item the source brought is deleted in the
    safe delete order (vector store first; nothing else when that fails, `prune_failed`), the
    ledger keeps its rows marked deleted, and the run records `deleted`. Then `DELETE` is 204.
    The source must be paused or have a manual schedule (409 `data_source_scheduled`: a schedule
    would read everything again); another queued or running run is 409 `sync_running`."""
    source = await _source(session, project_id, source_id)
    if source.status == "active" and (source.schedule or {}).get("kind", "manual") != "manual":
        raise conflict(
            "data_source_scheduled",
            "This source syncs on a schedule; pause it or set its schedule to manual first.",
        )
    try:
        run = await engine.create_run(
            session,
            source,
            layer="raw",
            mode="full",
            trigger="manual",
            requested_by=actor.actor_id,
            empty=True,
        )
    except SourceError as exc:
        raise conflict(exc.code, exc.detail) from None
    await session.commit()
    try:
        await engine.enqueue_run(run, sync_queue=sync_queue, ingest_queue=ingest_queue)
    except Exception:
        await engine.fail_queued(run.id, "enqueue_failed")
        raise ApiError(
            503, "api_error", "queue_unavailable", "The sync queue is unavailable; try again."
        ) from None
    await session.refresh(run)
    return _run_out(run)


def _run_out(run: SyncRun) -> SyncRunOut:
    return SyncRunOut.model_validate(run, from_attributes=True)


@router.get("/{source_id}/runs", response_model=SyncRunList, summary="List sync runs")
async def list_runs(
    project_id: UUID,
    source_id: UUID,
    actor: Reader,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
):
    source = await _source(session, project_id, source_id)
    rows = (
        await session.scalars(
            select(SyncRun)
            .where(SyncRun.data_source_id == source.id)
            .order_by(SyncRun.created_at.desc())
            .limit(limit)
        )
    ).all()
    return SyncRunList(data=[_run_out(r) for r in rows])


async def _run(session, source: DataSource, run_id: UUID) -> SyncRun:
    run = await session.scalar(
        select(SyncRun).where(SyncRun.id == run_id, SyncRun.data_source_id == source.id)
    )
    if run is None:
        raise not_found("sync_run")
    return run


@router.get("/{source_id}/runs/{run_id}", response_model=SyncRunOut, summary="Get a sync run")
async def get_run(
    project_id: UUID, source_id: UUID, run_id: UUID, actor: Reader, session: SessionDep
):
    return _run_out(await _run(session, await _source(session, project_id, source_id), run_id))


@router.post(
    "/{source_id}/runs/{run_id}/cancel", response_model=SyncRunOut, summary="Cancel a sync run"
)
@audited("cancel_sync_run", "sync_run")
async def cancel_run(
    project_id: UUID,
    source_id: UUID,
    run_id: UUID,
    request: Request,
    actor: Editor,
    session: SessionDep,
):
    """A queued run is cancelled at once; a running raw run stops between two items (no delete,
    no cursor move). A silver run finishes its current document, a gold run its current slice; one
    that waits between two slices is cancelled at once."""
    run = await _run(session, await _source(session, project_id, source_id), run_id)
    await session.refresh(run, with_for_update=True)  # no worker takes it meanwhile
    if run.status == "queued":
        run.status, run.ended_at = "cancelled", func.now()
    elif await engine.cancel_waiting(session, run):
        pass
    elif run.status == "running":
        run.cancel_requested = True
    else:
        raise conflict("sync_run_finished", f"This run is already {run.status}.")
    await session.flush()
    await session.refresh(run)
    return _run_out(run)


@router.get("/{source_id}/items", response_model=SourceItemList, summary="List source items")
async def list_items(
    project_id: UUID,
    source_id: UUID,
    actor: Reader,
    session: SessionDep,
    state: Annotated[str | None, Query(pattern="^(active|deleted)$")] = None,
    errors: Annotated[bool, Query(description="Only items whose last run failed them.")] = False,
    skipped: Annotated[bool, Query(description="Only items Kapı 0 skipped.")] = False,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    source = await _source(session, project_id, source_id)
    conditions = [SourceItem.data_source_id == source.id]
    if state is not None:
        conditions.append(SourceItem.state == state)
    if errors:
        conditions.append(SourceItem.last_error.is_not(None))
    if skipped:
        conditions.append(SourceItem.gate0_status == "skipped")
    total = await session.scalar(select(func.count()).select_from(SourceItem).where(*conditions))
    rows = (
        await session.execute(
            select(SourceItem, Document.status, Document.meta)
            .outerjoin(Document, Document.id == SourceItem.document_id)
            .where(*conditions)
            .order_by(SourceItem.external_id)
            .limit(limit)
            .offset(offset)
        )
    ).all()
    ids = [item.id for item, _, _ in rows]
    ledgers: dict = {}
    if ids:
        for ledger in (
            await session.scalars(
                select(SourceAttachment)
                .where(SourceAttachment.source_item_id.in_(ids))
                .order_by(SourceAttachment.name)
            )
        ).all():
            ledgers.setdefault(ledger.source_item_id, []).append(ledger)
    personnel = {
        item.id
        for item, _, _ in rows
        if raw_staging.personnel_data(
            f"{source.kind}:{(item.acl_source or {}).get('space', 'default')}", item.external_id
        )
    }
    data = [
        SourceItemOut(
            id=item.id,
            external_id=item.external_id,
            external_url=item.external_url,
            title=_masked_title(item, meta) if item.id in personnel else item.title,
            external_updated_at=item.external_updated_at,
            state=item.state,
            gate0_status=item.gate0_status,
            gate0_reason=item.gate0_reason,
            last_error=item.last_error,
            document_id=item.document_id,
            document_status=document_status,
            default_admin=bool((item.acl_source or {}).get("default_admin")),
            updated_at=item.updated_at,
            attachments=_attachments_out(item, ledgers.get(item.id, []), item.id in personnel),
        )
        for item, document_status, meta in rows
    ]
    return SourceItemList(data=data, total=total or 0)


@router.get(
    "/{source_id}/document-status",
    response_model=SourceDocumentStatus,
    summary="Count the source's documents by state",
)
async def document_status(project_id: UUID, source_id: UUID, actor: Reader, session: SessionDep):
    """For whoever reads the item list, which names every item with its document's state."""
    source = await _source(session, project_id, source_id)
    latest = await session.scalar(
        select(SyncRun.errors)
        .where(SyncRun.data_source_id == source.id, SyncRun.layer == "silver")
        .order_by(SyncRun.created_at.desc())
        .limit(1)
    )
    failed: dict[bool, list[str]] = {True: [], False: []}
    for error in latest or []:
        if "external_id" in error:
            failed[error["code"] == "item_timeout"].append(error["external_id"])

    def named(ids: list[str]):
        return SourceItem.external_id == any_(literal(ids, ARRAY(Text)))

    waits = and_(
        *engine.SILVER_ITEMS, SourceItem.silver_hash.is_distinct_from(SourceItem.content_hash)
    )
    # What the latest run says of an item comes before a document it left half done.
    state = case(
        (Document.status.in_(("indexed", "skipped", "failed", "timeout")), Document.status),
        (and_(waits, named(failed[True])), "timeout"),
        (and_(waits, named(failed[False])), "failed"),
        (Document.id.is_not(None), "in_progress"),
        (waits, "in_progress"),
        else_="not_loaded",
    ).label("state")
    states = (
        select(state)
        .select_from(SourceItem)
        .outerjoin(
            Document, and_(Document.id == SourceItem.document_id, Document.deleted_at.is_(None))
        )
        .where(SourceItem.data_source_id == source.id, SourceItem.state == "active")
        .subquery()
    )
    rows = await session.execute(select(states.c.state, func.count()).group_by(states.c.state))
    found = {name: count for name, count in rows}
    names = [name for name in SourceDocumentStatus.model_fields if name != "items"]
    return SourceDocumentStatus(
        items=sum(found.values()), **{name: found.get(name, 0) for name in names}
    )


def _masked_title(item: SourceItem, meta: dict | None) -> str:
    """rv022 R-022-9: a personnel-data item shows the title its document was masked to
    (pii_ner); without one, the external id only. The ledger keeps the raw title."""
    meta = meta or {}
    if str(meta.get("text_filter") or "").startswith("pii_ner@") and meta.get("title"):
        return str(meta["title"])
    return item.external_id


def _attachments_out(
    item: SourceItem, ledgers: list[SourceAttachment], personnel: bool
) -> list[SourceAttachmentOut]:
    """A personnel-data item's attachments show as `Ek <n>` (rv022 R-022-9), numbered as silver
    numbers them (the item's downloaded names in order, ingest `_attachment_texts`); one silver
    does not convert (skipped, shared from another item) follows after them. Raw and the
    ledger keep the real names; the API does not show them."""
    shown: dict = {}
    if personnel:
        silver = list((item.acl_source or {}).get("attachments", []))
        rest = len(silver)
        for ledger in ledgers:
            own = ledger.shared_from is None and ledger.raw_path is not None
            name = Path(ledger.raw_path).name if own else None
            if name in silver:
                shown[ledger.id] = silver.index(name) + 1
            else:
                rest += 1
                shown[ledger.id] = rest
        ledgers = sorted(ledgers, key=lambda x: shown[x.id])
    return [
        SourceAttachmentOut(
            name=f"Ek {shown[ledger.id]}" if personnel else ledger.name,
            size=ledger.size,
            gate0_status=ledger.gate0_status,
            gate0_reason=ledger.gate0_reason,
            shared=ledger.shared_from is not None,
        )
        for ledger in ledgers
    ]


def _mapping_out(row: AclMapping) -> AclMappingOut:
    return AclMappingOut.model_validate(row, from_attributes=True)


@router.get("/{source_id}/acl-mappings", response_model=AclMappingList, summary="List ACL mappings")
async def list_mappings(project_id: UUID, source_id: UUID, actor: Reader, session: SessionDep):
    source = await _source(session, project_id, source_id)
    rows = (
        await session.scalars(
            select(AclMapping)
            .where(AclMapping.data_source_id == source.id)
            .order_by(AclMapping.external_group, AclMapping.role, AclMapping.user_id)
        )
    ).all()
    return AclMappingList(data=[_mapping_out(r) for r in rows])


@router.get(
    "/{source_id}/acl-groups", response_model=AclGroupList, summary="List reported source groups"
)
async def list_groups(project_id: UUID, source_id: UUID, actor: GroupReader, session: SessionDep):
    """The groups the source reported on its live items, with the item count and whether a
    mapping names them (16-3-2 S1): the screen shows every unmapped group, not a page of them.
    Read only; a group that no live item carries any more is not listed."""
    source = await _source(session, project_id, source_id)
    group = func.jsonb_array_elements_text(SourceItem.acl_source["groups"]).column_valued("g")
    rows = (
        await session.execute(
            select(group, func.count())
            .select_from(SourceItem)
            .where(SourceItem.data_source_id == source.id, SourceItem.state == "active")
            .group_by(group)
            .order_by(group)
        )
    ).all()
    mapped = set(
        (
            await session.scalars(
                select(AclMapping.external_group).where(AclMapping.data_source_id == source.id)
            )
        ).all()
    )
    data = [AclGroupOut(external_group=g, items=n, mapped=g in mapped) for g, n in rows]
    return AclGroupList(
        data=data, unmapped=sum(1 for d in data if not d.mapped), wildcard="*" in mapped
    )


@router.put(
    "/{source_id}/acl-mappings", response_model=AclMappingList, summary="Replace ACL mappings"
)
@audited("update_acl_mappings", "data_source")
async def put_mappings(
    project_id: UUID,
    source_id: UUID,
    body: AclMappingsPut,
    request: Request,
    actor: Admin,
    session: SessionDep,
    resource_id: SourceIdDep,
):
    """Replaces the whole list. Each row maps one group to one role or one project member;
    an unmapped group stays admin-only. Takes effect on the next raw run (C15)."""
    source = await _source(session, project_id, source_id)
    seen = set()
    for row in body.mappings:
        if (row.role is None) == (row.user_id is None):
            raise invalid("acl_mapping_target", "Each mapping names exactly one role or user.")
        key = (row.external_group, row.role, row.user_id)
        if key in seen:
            raise invalid("acl_mapping_duplicate", f"{row.external_group} is mapped twice.")
        seen.add(key)
    users = {r.user_id for r in body.mappings if r.user_id is not None}
    if users:
        members = set(
            (
                await session.scalars(
                    select(ProjectMember.user_id).where(
                        ProjectMember.project_id == project_id, ProjectMember.user_id.in_(users)
                    )
                )
            ).all()
        )
        if users - members:
            raise invalid("acl_mapping_user_not_member", "A mapped user is not a project member.")
    await session.execute(
        AclMapping.__table__.delete().where(AclMapping.data_source_id == source.id)
    )
    for row in body.mappings:
        session.add(
            AclMapping(
                data_source_id=source.id,
                external_group=row.external_group,
                role=row.role,
                user_id=row.user_id,
                created_by=actor.actor_id,
            )
        )
    await session.flush()
    rows = (
        await session.scalars(
            select(AclMapping)
            .where(AclMapping.data_source_id == source.id)
            .order_by(AclMapping.external_group, AclMapping.role, AclMapping.user_id)
        )
    ).all()
    return AclMappingList(data=[_mapping_out(r) for r in rows])
