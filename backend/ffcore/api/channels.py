"""Channels (15): the console's Kanallar screen.

Developers and above read the channels; adding, changing, rotating the signing key and deleting
are the project admin's (the signing key lets the intranet speak for any project member, so it
is an admin's decision, K-15-0003). 15-1 creates widget channels only: another kind is 422
`channel_kind_not_available` (and Slack/Teams in airgap stay unavailable whatever the slice,
channels/kinds.py). The signing key is answered once, at creation or rotation, and is masked in
the audit row.
"""

from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import Text, func, select

from ffcore.api.channels_schemas import (
    ChannelCreate,
    ChannelCreated,
    ChannelIdentityList,
    ChannelIdentityOut,
    ChannelKindList,
    ChannelKindOut,
    ChannelList,
    ChannelOut,
    ChannelStats,
    ChannelUpdate,
)
from ffcore.api.common import ERROR_RESPONSES, SessionDep, conflict, invalid, not_found
from ffcore.channels import kinds, service
from ffcore.channels.origins import OriginRefused, normalize_origins
from ffcore.core.audit import audited
from ffcore.core.auth import Actor, require_role
from ffcore.core.config import Settings, get_settings
from ffcore.models.agents import Agent
from ffcore.models.audit import AuditEvent
from ffcore.models.channels import ChannelBinding, ChannelIdentity, ChannelRow
from ffcore.models.identity import User
from ffcore.models.runs import Run

router = APIRouter(
    prefix="/projects/{project_id}/channels", tags=["channels"], responses=ERROR_RESPONSES
)
kinds_router = APIRouter(prefix="/channel-kinds", tags=["channels"], responses=ERROR_RESPONSES)

Reader = Annotated[Actor, Depends(require_role("developer"))]
Admin = Annotated[Actor, Depends(require_role("admin", write=True))]
SettingsDep = Annotated[Settings, Depends(get_settings)]
STATS_HOURS = 24
FAILED = ("failed", "abandoned", "cancelled")


@kinds_router.get("", response_model=ChannelKindList, summary="Channel kinds in this profile")
async def list_kinds(settings: SettingsDep):
    """Public to the console (no project): which kinds work here and which can be added now."""
    return ChannelKindList(
        items=[
            ChannelKindOut(
                kind=k,
                available=kinds.available(k, settings),
                creatable=kinds.creatable(k, settings),
            )
            for k in kinds.KINDS
        ]
    )


async def _channel(session, project_id: UUID, channel_id: UUID) -> ChannelRow:
    row = await session.scalar(
        select(ChannelRow).where(
            ChannelRow.id == channel_id,
            ChannelRow.project_id == project_id,
            ChannelRow.deleted_at.is_(None),
        )
    )
    if row is None:
        raise not_found("channel")
    return row


async def _agent(session, project_id: UUID, key: str) -> Agent:
    agent = await session.scalar(
        select(Agent).where(
            Agent.project_id == project_id, Agent.key == key, Agent.deleted_at.is_(None)
        )
    )
    if agent is None:
        raise not_found("agent")
    if agent.kind == "external":
        raise invalid(
            "external_agent_not_runnable", "An external agent cannot answer in a channel."
        )
    return agent


def _origins(values: list[str], settings: Settings) -> list[str]:
    try:
        return normalize_origins(values, settings)
    except OriginRefused as refused:
        raise invalid(refused.code, refused.message) from None


async def _name_free(session, project_id: UUID, name: str, own: UUID | None = None) -> None:
    query = select(ChannelRow.id).where(
        ChannelRow.project_id == project_id,
        ChannelRow.name == name,
        ChannelRow.deleted_at.is_(None),
    )
    if own is not None:
        query = query.where(ChannelRow.id != own)
    if await session.scalar(query) is not None:
        raise conflict("channel_name_taken", "This channel name is already used.")


async def _out(session, row: ChannelRow) -> ChannelOut:
    agent = await service.default_agent(session, row.id)
    unmatched = await session.scalar(
        select(func.count())
        .select_from(ChannelIdentity)
        .where(ChannelIdentity.channel_id == row.id, ChannelIdentity.user_id.is_(None))
    )
    config = row.config or {}
    return ChannelOut(
        id=row.id,
        project_id=row.project_id,
        kind=row.kind,
        name=row.name,
        status=row.status,
        agent_key=agent.key if agent else None,
        agent_name=agent.name if agent else None,
        allowed_origins=list(config.get("allowed_origins", [])),
        greeting=config.get("greeting"),
        rate_limit_per_min=int(config.get("rate_limit_per_min", kinds.RATE_LIMIT_DEFAULT)),
        unmatched_identities=int(unmatched or 0),
        created_by=row.created_by,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@router.get("", response_model=ChannelList, summary="List the project's channels")
async def list_channels(project_id: UUID, actor: Reader, session: SessionDep):
    rows = await session.scalars(
        select(ChannelRow)
        .where(ChannelRow.project_id == project_id, ChannelRow.deleted_at.is_(None))
        .order_by(ChannelRow.name)
    )
    return ChannelList(items=[await _out(session, r) for r in rows])


@router.post("", response_model=ChannelCreated, status_code=201, summary="Add a channel")
@audited("create_channel", "channel")
async def create_channel(
    project_id: UUID,
    body: ChannelCreate,
    request: Request,
    actor: Admin,
    session: SessionDep,
    settings: SettingsDep,
):
    """The signing key is generated here and answered once (`signing_key`)."""
    if not kinds.creatable(body.kind.value, settings):
        raise invalid(
            "channel_kind_not_available",
            f"{body.kind.value} channels cannot be added in this installation yet.",
        )
    agent = await _agent(session, project_id, body.agent_key)
    origins = _origins(body.allowed_origins, settings)
    await _name_free(session, project_id, body.name)
    key = service.new_signing_key()
    row = ChannelRow(
        project_id=project_id,
        kind=body.kind.value,
        name=body.name,
        config={
            "allowed_origins": origins,
            "greeting": body.greeting,
            "rate_limit_per_min": body.rate_limit_per_min,
        },
        secret_encrypted=service.seal_key(key, settings),
        status="active",
        created_by=actor.actor_id,
    )
    session.add(row)
    await session.flush()
    session.add(ChannelBinding(channel_id=row.id, agent_id=agent.id, created_by=actor.actor_id))
    await session.flush()
    await session.refresh(row)
    out = await _out(session, row)
    return ChannelCreated(**out.model_dump(), signing_key=key)


@router.get("/{channel_id}", response_model=ChannelOut, summary="Get a channel")
async def get_channel(project_id: UUID, channel_id: UUID, actor: Reader, session: SessionDep):
    return await _out(session, await _channel(session, project_id, channel_id))


async def _before(project_id: UUID, channel_id: UUID, session, **_):
    row = await session.scalar(
        select(ChannelRow).where(ChannelRow.id == channel_id, ChannelRow.project_id == project_id)
    )
    return None if row is None else {"name": row.name, "status": row.status, **(row.config or {})}


@router.patch("/{channel_id}", response_model=ChannelOut, summary="Update a channel")
@audited("update_channel", "channel", load_before=_before)
async def update_channel(
    project_id: UUID,
    channel_id: UUID,
    body: ChannelUpdate,
    request: Request,
    actor: Admin,
    session: SessionDep,
    settings: SettingsDep,
):
    row = await _channel(session, project_id, channel_id)
    config = dict(row.config or {})
    if body.name is not None and body.name != row.name:
        await _name_free(session, project_id, body.name, own=row.id)
        row.name = body.name
    if body.allowed_origins is not None:
        config["allowed_origins"] = _origins(body.allowed_origins, settings)
    if "greeting" in body.model_fields_set:
        config["greeting"] = body.greeting
    if body.rate_limit_per_min is not None:
        config["rate_limit_per_min"] = body.rate_limit_per_min
    if body.status is not None:
        row.status = body.status.value
    if body.agent_key is not None:
        agent = await _agent(session, project_id, body.agent_key)
        binding = await session.scalar(
            select(ChannelBinding).where(
                ChannelBinding.channel_id == row.id, ChannelBinding.scope == "default"
            )
        )
        if binding is None:
            session.add(
                ChannelBinding(channel_id=row.id, agent_id=agent.id, created_by=actor.actor_id)
            )
        else:
            binding.agent_id = agent.id
    row.config = config
    row.updated_at = datetime.now(UTC)
    await session.flush()
    await session.refresh(row)
    return await _out(session, row)


@router.post(
    "/{channel_id}/rotate-key", response_model=ChannelCreated, summary="Rotate the signing key"
)
@audited("rotate_channel_key", "channel")
async def rotate_key(
    project_id: UUID,
    channel_id: UUID,
    request: Request,
    actor: Admin,
    session: SessionDep,
    settings: SettingsDep,
):
    """The old key stops at once: tokens it signed are refused from now on."""
    row = await _channel(session, project_id, channel_id)
    key = service.new_signing_key()
    row.secret_encrypted = service.seal_key(key, settings)
    row.updated_at = datetime.now(UTC)
    await session.flush()
    await session.refresh(row)
    out = await _out(session, row)
    return ChannelCreated(**out.model_dump(), signing_key=key)


@router.delete("/{channel_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete")
@audited("delete_channel", "channel")
async def delete_channel(
    project_id: UUID, channel_id: UUID, request: Request, actor: Admin, session: SessionDep
) -> None:
    """Soft delete: open widget sessions of this channel resolve to nobody from now on."""
    row = await _channel(session, project_id, channel_id)
    row.deleted_at = datetime.now(UTC)


@router.get("/{channel_id}/identities", response_model=ChannelIdentityList, summary="Channel users")
async def list_identities(
    project_id: UUID,
    channel_id: UUID,
    actor: Reader,
    session: SessionDep,
    unmatched: Annotated[bool, Query(description="Only those with no platform account.")] = False,
):
    await _channel(session, project_id, channel_id)
    query = (
        select(ChannelIdentity, User.email)
        .outerjoin(User, User.id == ChannelIdentity.user_id)
        .where(ChannelIdentity.channel_id == channel_id)
        .order_by(ChannelIdentity.last_seen_at.desc())
        .limit(500)
    )
    if unmatched:
        query = query.where(ChannelIdentity.user_id.is_(None))
    return ChannelIdentityList(
        items=[
            ChannelIdentityOut(
                id=row.id,
                email_hint=row.email_hint,
                user_id=row.user_id,
                user_email=email,
                verified_at=row.verified_at,
                last_seen_at=row.last_seen_at,
                last_refusal=row.last_refusal,
            )
            for row, email in await session.execute(query)
        ]
    )


@router.get("/{channel_id}/stats", response_model=ChannelStats, summary="Last 24 hours")
async def channel_stats(project_id: UUID, channel_id: UUID, actor: Reader, session: SessionDep):
    """Runs started from this channel (their `start_run` audit rows carry `channel_id`) and how
    many of them failed, in the last 24 hours."""
    await _channel(session, project_id, channel_id)
    since = datetime.now(UTC) - timedelta(hours=STATS_HOURS)
    run_ids = select(AuditEvent.resource_id).where(
        AuditEvent.action == "start_run",
        AuditEvent.project_id == project_id,
        AuditEvent.ts >= since,
        AuditEvent.after["channel_id"].astext == str(channel_id),
    )
    total, failed = (
        await session.execute(
            select(func.count(), func.count().filter(Run.status.in_(FAILED))).where(
                func.cast(Run.id, Text).in_(run_ids)
            )
        )
    ).one()
    return ChannelStats(window_hours=STATS_HOURS, runs=int(total), failed=int(failed))
