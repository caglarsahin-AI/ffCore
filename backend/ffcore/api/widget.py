"""The web widget's two unauthenticated routes (15-1, K-15-0001 karar 2 and 4).

GET /widget/{channel_id}/embed: what the widget page needs before anyone signs in: its allowed
origins (the page's `frame-ancestors`, which the browser shows anyway), the agent's name and the
greeting. No key, no user. An unknown, deleted or non-widget channel is 404.

POST /auth/exchange: the intranet's short-lived token (HS256, the channel's signing key) for a
widget session (bearer, 15 min). Fail-closed throughout: per address and per channel limits
(429), one-time `jti` (replay 401), Redis down 503, a disabled channel 403, no platform account
403 `channel_identity_unmatched` (listed as unmatched), not a project member 403
`channel_not_member`. Every refusal is an audit row with its reason; the answer carries the code
only. The 17 resolver maps the e-mail (ARCH-09); with AUTO_PROVISION_FROM_CHANNELS and a
directory it may create the account (JIT), never otherwise.
"""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select

from ffcore.api.auth import me_payload
from ffcore.api.channels_schemas import WidgetEmbed, WidgetExchange, WidgetSession
from ffcore.api.common import ERROR_RESPONSES, SessionDep, not_found
from ffcore.channels import kinds, service
from ffcore.core.audit import AuditEntry, request_context, write_event
from ffcore.core.auth import (
    WIDGET_SESSION_TTL_S,
    WidgetTokenRefused,
    issue_widget_session_token,
    verify_widget_intranet_token,
)
from ffcore.core.config import Settings, get_settings
from ffcore.core.errors import ApiError
from ffcore.core.identity import LoginRefused, resolve_external_identity
from ffcore.core.ldap_auth import LdapDirectory, get_ldap_directory
from ffcore.models.channels import ChannelIdentity, ChannelRow
from ffcore.models.identity import Project, ProjectMember

router = APIRouter(tags=["channels"], responses=ERROR_RESPONSES)
SettingsDep = Annotated[Settings, Depends(get_settings)]
DirectoryDep = Annotated[LdapDirectory | None, Depends(get_ldap_directory)]


async def _widget_channel(session, channel_id: uuid.UUID) -> ChannelRow | None:
    return await session.scalar(
        select(ChannelRow).where(
            ChannelRow.id == channel_id,
            ChannelRow.kind == "widget",
            ChannelRow.deleted_at.is_(None),
        )
    )


@router.get("/widget/{channel_id}/embed", response_model=WidgetEmbed, summary="Widget page setup")
async def widget_embed(channel_id: uuid.UUID, session: SessionDep):
    channel = await _widget_channel(session, channel_id)
    agent = await service.default_agent(session, channel_id) if channel is not None else None
    if channel is None or agent is None:
        raise not_found("channel")
    config = channel.config or {}
    accent = (agent.portal_config or {}).get("accent") if hasattr(agent, "portal_config") else None
    return WidgetEmbed(
        channel_id=channel.id,
        project_id=channel.project_id,
        status=channel.status,
        allowed_origins=list(config.get("allowed_origins", [])),
        agent_key=agent.key,
        agent_name=agent.name,
        greeting=config.get("greeting"),
        accent=accent if isinstance(accent, str) else None,
    )


async def _alert_unmatched(session, channel: ChannelRow, settings: Settings) -> None:
    """K-15-0004 A: the project's admins hear of it (03c alerts; once per channel and hour). The
    payload names the channel and the count of unmatched users, never an e-mail."""
    from ffcore.services import alerts

    unmatched = await session.scalar(
        select(func.count())
        .select_from(ChannelIdentity)
        .where(ChannelIdentity.channel_id == channel.id, ChannelIdentity.user_id.is_(None))
    )
    hour = datetime.now(UTC).strftime("%Y-%m-%dT%H")
    await alerts.emit(
        settings,
        "channel_identity_unmatched",
        {"channel_id": str(channel.id), "channel": channel.name, "unmatched": int(unmatched or 0)},
        project_id=channel.project_id,
        dedupe_key=f"channel_identity_unmatched:{channel.id}:{hour}",
    )


def _refused(status: int, code: str, message: str) -> ApiError:
    kind = {401: "authentication_error", 429: "rate_limit_error", 503: "api_error"}
    return ApiError(status, kind.get(status, "permission_error"), code, message)


INVALID = (401, "widget_token_invalid", "The widget's sign-in token was not accepted.")
UNMATCHED = (
    403,
    "channel_identity_unmatched",
    "You have no account on the platform yet; ask your administrator.",
)


@router.post("/auth/exchange", response_model=WidgetSession, summary="Widget token exchange")
async def exchange(
    body: WidgetExchange,
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    directory: DirectoryDep,
):
    """The intranet token for a widget session (bearer, kept in the widget's memory only)."""
    request_id, ip = request_context(request)
    channel_id = str(body.channel_id)

    async def refuse(status, code, message, reason, *, project_id=None, outcome="denied"):
        await session.rollback()
        await service.record_refusal(
            "channel.exchange",
            channel_id=channel_id,
            project_id=project_id,
            after={"code": code, "reason": reason},
            request_id=request_id,
            ip=ip,
            outcome=outcome,
        )
        return _refused(status, code, message)

    if not await service.count_hit(settings, f"ip:{ip}", kinds.EXCHANGE_PER_IP_PER_MIN):
        raise await refuse(429, "channel_rate_limited", "Too many requests.", "ip_limit")
    channel = await _widget_channel(session, body.channel_id)
    if channel is None:
        raise await refuse(*INVALID, "channel_unknown")
    project_id = str(channel.project_id)
    if channel.status != "active":
        raise await refuse(
            403,
            "channel_disabled",
            "This channel is turned off.",
            "channel_disabled",
            project_id=project_id,
        )
    agent = await service.default_agent(session, channel.id)
    if agent is None:
        raise await refuse(
            403,
            "channel_disabled",
            "This channel has no agent.",
            "no_agent",
            project_id=project_id,
        )
    try:
        claims = verify_widget_intranet_token(
            body.token, service.signing_key(channel, settings), channel_id
        )
    except WidgetTokenRefused as refused:
        raise await refuse(*INVALID, refused.reason, project_id=project_id) from None
    # r1 MINOR-1: counted only for a token the channel's key signed, so forged requests
    # cannot lock the channel (the per-address bucket above still counts every request).
    limit = int((channel.config or {}).get("rate_limit_per_min", kinds.RATE_LIMIT_DEFAULT))
    if not await service.count_hit(settings, f"channel:{channel_id}", limit):
        raise await refuse(
            429,
            "channel_rate_limited",
            "Too many requests.",
            "channel_limit",
            project_id=project_id,
        )
    if not await service.claim_jti(settings, channel_id, claims.jti, claims.ttl_s):
        raise await refuse(*INVALID, "widget_token_replayed", project_id=project_id)

    try:
        user = await resolve_external_identity(
            session, email=claims.email, settings=settings, directory=directory
        )
    except LoginRefused as refused:
        raise await refuse(
            refused.status_code,
            refused.code,
            refused.message,
            refused.reason,
            project_id=project_id,
            outcome="error" if refused.status_code >= 500 else "denied",
        ) from None

    async def remember(user_id, refusal):
        await service.record_identity(
            session,
            channel,
            sub=claims.sub,
            email=claims.email,
            user_id=user_id,
            refusal=refusal,
            settings=settings,
        )
        await session.commit()

    if user is None:
        await remember(None, "channel_identity_unmatched")
        await _alert_unmatched(session, channel, settings)
        raise await refuse(*UNMATCHED, "channel_identity_unmatched", project_id=project_id)
    if user.must_change_password:
        await remember(user.id, "password_change_required")
        raise await refuse(
            403,
            "password_change_required",
            "Change your temporary password first.",
            "password_change_required",
            project_id=project_id,
        )
    member = await session.scalar(
        select(ProjectMember.user_id)
        .join(Project, Project.id == ProjectMember.project_id)
        .where(
            ProjectMember.project_id == channel.project_id,
            ProjectMember.user_id == user.id,
            Project.deleted_at.is_(None),
        )
    )
    if member is None:
        await remember(user.id, "channel_not_member")
        raise await refuse(
            403,
            "channel_not_member",
            "Your account is not a member of this channel's project.",
            "channel_not_member",
            project_id=project_id,
        )
    await service.record_identity(
        session,
        channel,
        sub=claims.sub,
        email=claims.email,
        user_id=user.id,
        refusal=None,
        settings=settings,
    )
    await write_event(
        session,
        AuditEntry(
            action="channel.exchange",
            resource_type="channel",
            outcome="success",
            actor_type="user",
            actor_id=str(user.id),
            project_id=project_id,
            resource_id=channel_id,
            after={"agent_key": agent.key},
            request_id=request_id,
            ip=ip,
        ),
    )
    await session.commit()
    token = issue_widget_session_token(
        str(user.id), user.token_version, channel_id, project_id, settings
    )
    return WidgetSession(
        access_token=token,
        expires_in=WIDGET_SESSION_TTL_S,
        project_id=channel.project_id,
        agent_key=agent.key,
        me=await me_payload(session, user, project_id),
    )
