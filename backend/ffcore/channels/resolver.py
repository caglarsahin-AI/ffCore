"""The widget session's credential resolver (registered in main.py after the API keys).

`Authorization: Bearer <widget session>` (issued by POST /auth/exchange) becomes the platform
user, inside the channel's project only and only for the channel's chat (channels/scope.py; any
other route is 403 `widget_scope`, audited). A token whose user, token version, channel or
binding no longer holds resolves to nobody (401 from resolve_actor): the widget then asks its
page for a fresh intranet token, it never keeps going on a stale grant.
"""

import uuid

from fastapi import Request
from sqlalchemy import select

from ffcore.channels import scope
from ffcore.channels.service import default_agent
from ffcore.core import db
from ffcore.core.audit import AuditEntry, request_context, write_event_detached
from ffcore.core.auth import Actor, verify_widget_session_token
from ffcore.core.config import Settings
from ffcore.core.errors import ApiError
from ffcore.models.channels import ChannelRow
from ffcore.models.identity import User


def _bearer(request: Request) -> str | None:
    kind, _, value = request.headers.get("authorization", "").partition(" ")
    return value.strip() if kind.lower() == "bearer" and value.strip() else None


async def widget_session_resolver(request: Request, settings: Settings) -> Actor | None:
    token = _bearer(request)
    if token is None:
        return None
    claims = verify_widget_session_token(token, settings)
    if claims is None:
        return None
    try:
        user_id, channel_id = uuid.UUID(claims.user_id), uuid.UUID(claims.channel_id)
    except ValueError:
        return None
    async with db.session_scope() as session:
        user = await session.scalar(select(User).where(User.id == user_id))
        channel = await session.scalar(
            select(ChannelRow).where(ChannelRow.id == channel_id, ChannelRow.deleted_at.is_(None))
        )
        agent = await default_agent(session, channel_id) if channel is not None else None
    if (
        user is None
        or user.deleted_at is not None
        or not user.is_active
        or user.must_change_password
        or user.token_version != claims.token_version
        or channel is None
        or channel.status != "active"
        or channel.kind != "widget"
        or str(channel.project_id) != claims.project_id
        or agent is None
    ):
        return None
    if not scope.allowed(
        request.method, request.url.path, project_id=claims.project_id, agent_key=agent.key
    ):
        request_id, ip = request_context(request)
        await write_event_detached(
            AuditEntry(
                action="channel.scope_denied",
                resource_type="channel",
                outcome="denied",
                actor_type="user",
                actor_id=str(user.id),
                resource_id=str(channel.id),
                project_id=str(channel.project_id),
                after={"method": request.method, "path": request.url.path},
                request_id=request_id,
                ip=ip,
            )
        )
        raise ApiError(
            403,
            "permission_error",
            "widget_scope",
            "A widget session reaches only its own chat.",
        )
    return Actor(
        actor_type="user",
        actor_id=str(user.id),
        project_id=claims.project_id,
        channel_id=str(channel.id),
    )
