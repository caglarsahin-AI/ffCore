"""Channels (15): the console's Kanallar screen.

Developers and above read the channels; adding, changing, rotating the signing key and deleting
are the project admin's (the signing key lets the intranet speak for any project member, so it
is an admin's decision, K-15-0003). Widget (15-1), Mattermost (15-2), Slack and Teams (15-3)
channels can be added; Slack and Teams only in llmaas (422 `channel_kind_not_available` in
airgap, channels/kinds.py). The signing key is answered once, at creation or rotation, and is
masked in the audit row. A chat channel also keeps its credentials (Mattermost: bot token; Slack:
bot and app-level tokens; Teams: the bot's client secret), encrypted and never returned; a
replaced one is its own audit row without the value. `POST .../test` checks them (15-2, 15-3).
"""

import re
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import Text, func, select, text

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
    ChannelTestResult,
    ChannelUpdate,
)
from ffcore.api.common import ERROR_RESPONSES, SessionDep, conflict, invalid, not_found
from ffcore.channels import kinds, service, slack, teams
from ffcore.channels.dialect import ChannelApiError
from ffcore.channels.mattermost import RestApi
from ffcore.channels.origins import OriginRefused, normalize_origins
from ffcore.core.audit import AuditEntry, audited, request_context, write_event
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


def _url(value: str, settings: Settings) -> str:
    """A Mattermost server or callback address: an origin, under the widget's origin rules."""
    return _origins([value], settings)[0]


def _mattermost_config(body, settings: Settings, config: dict) -> dict:
    out = dict(config)
    if body.server_url is not None:
        out["server_url"] = _url(body.server_url, settings)
    if body.callback_base_url is not None:
        out["callback_base_url"] = _url(body.callback_base_url, settings)
    return out


WIDGET_ONLY = ("allowed_origins", "greeting")
MATTERMOST_ONLY = ("server_url", "callback_base_url", "bot_token", "trust_email_accounts")
SLACK_FIELDS = ("team_id", "bot_token", "app_token")
TEAMS_FIELDS = ("app_id", "tenant_id", "app_password")
FIELDS = {
    "widget": WIDGET_ONLY,
    "mattermost": MATTERMOST_ONLY,
    "slack": SLACK_FIELDS,
    "teams": TEAMS_FIELDS,
}
_ALL_FIELDS = tuple(dict.fromkeys(f for fields in FIELDS.values() for f in fields))
_SLACK_TEAM = re.compile(r"^[TE][A-Z0-9]{2,40}$")
_TEAMS_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.-]{0,63}$")


def _not_for_kind(body, kind: str) -> None:
    """r2 NOTE-3: another kind's field is refused (creation as update), never dropped."""
    foreign = [f for f in _ALL_FIELDS if f not in FIELDS[kind]]
    given = [name for name in foreign if getattr(body, name, None) not in (None, [])]
    if given:
        raise invalid(
            "channel_field_not_for_kind",
            f"These fields are not for {kind} channels: {', '.join(given)}.",
        )


def _slack_team(value: str) -> str:
    if not _SLACK_TEAM.fullmatch(value):
        raise invalid("channel_slack_team_invalid", "A Slack team id looks like T0123ABCD.")
    return value


def _teams_id(value: str, code: str) -> str:
    if not _TEAMS_ID.fullmatch(value):
        raise invalid(code, "Use the id exactly as the Azure portal shows it.")
    return value


def _require(kind: str, config: dict, secret: dict, needed_config, needed_secret) -> None:
    missing = [k for k in needed_config if not config.get(k)]
    missing += [k for k in needed_secret if not secret.get(k)]
    if missing:
        raise invalid(
            f"channel_{kind}_config_missing", f"A {kind} channel needs: {', '.join(missing)}."
        )


async def _app_free(session, kind: str, key: str, value: str, own: UUID | None = None) -> None:
    """One app per channel (r2 MINOR-1, NOTE-5). Teams: Bot Framework calls one address for
    every Teams channel and the token's audience (the app id) finds the channel. Slack: Slack
    hands an app's events to one of its open sockets, so two channels on one app would split
    the questions. The check runs under a transaction-scoped advisory lock on (kind, app), so two
    creations at once are serialised: the second sees the first and is refused."""
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"channel-app:{kind}:{value}"}
    )
    query = select(ChannelRow.id).where(
        ChannelRow.kind == kind,
        ChannelRow.deleted_at.is_(None),
        ChannelRow.config[key].as_string() == value,
    )
    if own is not None:
        query = query.where(ChannelRow.id != own)
    if await session.scalar(query) is not None:
        raise conflict(f"channel_{kind}_app_taken", f"Another {kind} channel uses this app.")


async def _slack_app(config: dict, bot_token: str, app_token: str, settings: Settings) -> str:
    """Slack says who the app is (auth.test, r2 MINOR-1): its bot id identifies the app, and its
    workspace must be the team id typed in (a wrong one would refuse everyone later)."""
    api = slack.WebApi(bot_token, app_token, settings)
    try:
        bot = await api.me()
    except ChannelApiError as exc:
        raise invalid(
            exc.code, "Slack refused or could not be reached with these tokens."
        ) from None
    finally:
        await api.aclose()
    if bot.team_id != config.get("team_id"):
        raise invalid(
            "channel_slack_team_mismatch",
            "The bot token belongs to another Slack workspace than the team id given.",
        )
    return bot.bot_id or bot.user_id


def _require_mattermost(config: dict, token: str | None) -> None:
    missing = [k for k in ("server_url", "callback_base_url") if not config.get(k)]
    if not token:
        missing.append("bot_token")
    if missing:
        raise invalid(
            "channel_mattermost_config_missing",
            f"A Mattermost channel needs: {', '.join(missing)}.",
        )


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
        server_url=config.get("server_url"),
        callback_base_url=config.get("callback_base_url"),
        locale=config.get("locale") or "en",
        trust_email_accounts=bool(config.get("trust_email_accounts", False)),
        team_id=config.get("team_id"),
        app_id=config.get("app_id"),
        tenant_id=config.get("tenant_id"),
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
    _not_for_kind(body, body.kind.value)
    agent = await _agent(session, project_id, body.agent_key)
    key = service.new_signing_key()
    config: dict = {"rate_limit_per_min": body.rate_limit_per_min, "locale": body.locale.value}
    if body.kind.value == "mattermost":
        config = _mattermost_config(body, settings, config)
        config["trust_email_accounts"] = bool(body.trust_email_accounts)
        _require_mattermost(config, body.bot_token)
        secret = service.seal_secret({"signing_key": key, "bot_token": body.bot_token}, settings)
    elif body.kind.value == "slack":
        if body.team_id:
            config["team_id"] = _slack_team(body.team_id)
        tokens = {"bot_token": body.bot_token, "app_token": body.app_token}
        _require("slack", config, tokens, ("team_id",), ("bot_token", "app_token"))
        config["bot_id"] = await _slack_app(config, body.bot_token, body.app_token, settings)
        await _app_free(session, "slack", "bot_id", config["bot_id"])
        secret = service.seal_secret({"signing_key": key, **tokens}, settings)
    elif body.kind.value == "teams":
        if body.app_id:
            config["app_id"] = _teams_id(body.app_id, "channel_teams_app_invalid")
        if body.tenant_id:
            config["tenant_id"] = _teams_id(body.tenant_id, "channel_teams_tenant_invalid")
        password = {"app_password": body.app_password}
        _require("teams", config, password, ("app_id", "tenant_id"), ("app_password",))
        await _app_free(session, "teams", "app_id", config["app_id"])
        secret = service.seal_secret({"signing_key": key, **password}, settings)
    else:
        config.update(
            allowed_origins=_origins(body.allowed_origins, settings), greeting=body.greeting
        )
        secret = service.seal_key(key, settings)
    await _name_free(session, project_id, body.name)
    row = ChannelRow(
        project_id=project_id,
        kind=body.kind.value,
        name=body.name,
        config=config,
        secret_encrypted=secret,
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
    if body.locale is not None:
        config["locale"] = body.locale.value
    mattermost_fields = (
        body.server_url,
        body.callback_base_url,
        body.bot_token,
        body.trust_email_accounts,
    )
    if row.kind == "mattermost":
        config = _mattermost_config(body, settings, config)
        if body.trust_email_accounts is not None:
            config["trust_email_accounts"] = body.trust_email_accounts
        if body.bot_token is not None:
            secret = service.channel_secret(row, settings)
            row.secret_encrypted = service.seal_secret(
                {**secret, "bot_token": body.bot_token}, settings
            )
            await _token_replaced(session, request, actor, project_id, row.id)
    elif row.kind == "slack" and body.bot_token is not None:
        pass  # Slack's bot token: below, with the app-level token
    elif any(v is not None for v in mattermost_fields):
        raise invalid("channel_field_not_for_kind", "These fields are for Mattermost channels.")
    if row.kind in ("slack", "teams"):
        _not_for_kind(body, row.kind)
    elif any(getattr(body, f) is not None for f in (*SLACK_FIELDS[::2], *TEAMS_FIELDS)):
        raise invalid("channel_field_not_for_kind", "These fields are for Slack or Teams channels.")
    replaced = {
        name: getattr(body, name)
        for name in ("bot_token", "app_token", "app_password")
        if row.kind in ("slack", "teams") and getattr(body, name) is not None
    }
    if row.kind == "slack" and body.team_id is not None:
        config["team_id"] = _slack_team(body.team_id)
    if row.kind == "teams" and body.app_id is not None:
        config["app_id"] = _teams_id(body.app_id, "channel_teams_app_invalid")
        await _app_free(session, "teams", "app_id", config["app_id"], own=row.id)
    if row.kind == "teams" and body.tenant_id is not None:
        config["tenant_id"] = _teams_id(body.tenant_id, "channel_teams_tenant_invalid")
    if row.kind == "slack" and (body.bot_token is not None or body.team_id is not None):
        tokens = {**service.channel_secret(row, settings), **replaced}
        config["bot_id"] = await _slack_app(
            config, tokens["bot_token"], tokens["app_token"], settings
        )
        await _app_free(session, "slack", "bot_id", config["bot_id"], own=row.id)
    if replaced:
        secret = service.channel_secret(row, settings)
        row.secret_encrypted = service.seal_secret({**secret, **replaced}, settings)
        await _token_replaced(session, request, actor, project_id, row.id)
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


async def _token_replaced(session, request: Request, actor, project_id, channel_id) -> None:
    """r2 NOTE-5: the update's own row shows the config only (the token is in the encrypted
    secret), so a replaced bot token is its own row, in the same transaction, without the token."""
    request_id, ip = request_context(request)
    await write_event(
        session,
        AuditEntry(
            action="replace_channel_bot_token",
            resource_type="channel",
            outcome="success",
            actor_type=actor.actor_type,
            actor_id=actor.actor_id,
            project_id=str(project_id),
            resource_id=str(channel_id),
            after={"bot_token_replaced": True},
            request_id=request_id,
            ip=ip,
            via_key_id=getattr(actor, "via_key_id", None),
        ),
    )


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
    # Whatever else the channel keeps (Mattermost: the bot token) stays; only the key changes.
    secret = service.channel_secret(row, settings)
    row.secret_encrypted = service.seal_secret({**secret, "signing_key": key}, settings)
    row.updated_at = datetime.now(UTC)
    await session.flush()
    await session.refresh(row)
    out = await _out(session, row)
    return ChannelCreated(**out.model_dump(), signing_key=key)


@router.post("/{channel_id}/test", response_model=ChannelTestResult, summary="Test the connection")
async def test_channel(
    project_id: UUID, channel_id: UUID, actor: Admin, session: SessionDep, settings: SettingsDep
):
    """Mattermost: the server answers and the bot token is valid (`GET /api/v4/users/me`).
    Slack: `auth.test` with the bot token. Teams: the bot's client-credentials token.
    A failure is an answer with its code (`mattermost_unreachable`, `slack_token_invalid`,
    `teams_token_invalid`, ...), not an error: the screen shows it next to the channel."""
    row = await _channel(session, project_id, channel_id)
    if row.kind == "widget":
        raise invalid("channel_test_not_for_kind", "Only chat channels have a server to test.")
    secret = service.channel_secret(row, settings)
    config = row.config or {}
    if row.kind == "slack":
        api = slack.WebApi(secret["bot_token"], secret["app_token"], settings)
    elif row.kind == "teams":
        api = teams.Connector(
            config["app_id"], secret["app_password"], config["tenant_id"], settings
        )
    else:
        api = RestApi(config["server_url"], secret["bot_token"], settings)
    try:
        if row.kind == "teams":
            await api.token()
            name = None
        elif row.kind == "slack":
            name = (await api.me()).user_id
        else:
            name = (await api.me()).username
    except ChannelApiError as exc:
        return ChannelTestResult(ok=False, code=exc.code, bot_username=None)
    finally:
        await api.aclose()
    return ChannelTestResult(ok=True, code=None, bot_username=name)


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
