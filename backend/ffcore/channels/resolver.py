"""The widget session's credential resolver (registered in main.py after the API keys).

`Authorization: Bearer <widget session>` (issued by POST /auth/exchange) becomes the platform
user, inside the channel's project only and only for the channel's chat (channels/scope.py; any
other route is 403 `widget_scope`, audited). A token whose user, token version, channel or
binding no longer holds resolves to nobody (401 from resolve_actor): the widget then asks its
page for a fresh intranet token, it never keeps going on a stale grant.

r1 MAJOR-1 (K-15-0009 A): the resource a route acts on is bound to the channel here, before the
route runs, so the shared run, approval and conversation routes stay as they are:
- a run: `channel = widget`, the channel's agent, the session's own user;
- an approval: its run, by the same rule;
- a conversation (reading it, or continuing it with a new run): the session's own user, the
  channel's agent, and at least one widget run in it (a console conversation stays closed).
An unknown id is refused the same way (fail-closed). Every refusal is `channel.scope_denied`.
"""

import uuid

from fastapi import Request
from sqlalchemy import exists, select

from ffcore.channels import scope
from ffcore.channels.service import default_agent
from ffcore.core import db
from ffcore.core.audit import AuditEntry, request_context, write_event_detached
from ffcore.core.auth import Actor, verify_widget_session_token
from ffcore.core.config import Settings
from ffcore.core.errors import ApiError
from ffcore.models.approvals import Approval
from ffcore.models.channels import ChannelRow
from ffcore.models.identity import User
from ffcore.models.runs import Conversation, Run
from ffcore.runtime.contracts import Channel


def _bearer(request: Request) -> str | None:
    kind, _, value = request.headers.get("authorization", "").partition(" ")
    return value.strip() if kind.lower() == "bearer" and value.strip() else None


def _uuid(value) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value))
    except ValueError:
        return None


async def _widget_run(session, run_id, *, project_id, agent_id, user_id) -> bool:
    found = await session.scalar(
        select(Run.id).where(
            Run.id == run_id,
            Run.project_id == project_id,
            Run.channel == Channel.widget,
            Run.agent_id == agent_id,
            Run.user_id == user_id,
        )
    )
    return found is not None


async def _widget_conversation(session, conversation_id, *, project_id, agent_id, user_id):
    found = await session.scalar(
        select(Conversation.id).where(
            Conversation.id == conversation_id,
            Conversation.project_id == project_id,
            Conversation.agent_id == agent_id,
            Conversation.user_id == user_id,
            Conversation.deleted_at.is_(None),
            exists().where(Run.conversation_id == Conversation.id, Run.channel == Channel.widget),
        )
    )
    return found is not None


async def _bound(request: Request, matched: scope.Match, **owner) -> bool:
    """True when the matched route's resource belongs to this channel's chat."""
    async with db.session_scope() as session:
        if matched.rule == "start_run":
            # A new conversation is always fine; continuing one must be a widget conversation.
            try:
                body = await request.json()
            except ValueError:
                return True  # the route answers its own 422
            conversation = body.get("conversation_id") if isinstance(body, dict) else None
            if conversation is None:
                return True
            target = _uuid(conversation)
            return target is not None and await _widget_conversation(session, target, **owner)
        target = _uuid(matched.resource_id)
        if target is None:
            return False
        if matched.rule == "conversation":
            return await _widget_conversation(session, target, **owner)
        if matched.rule == "approval":
            target = await session.scalar(
                select(Approval.run_id).where(
                    Approval.id == target,
                    Approval.project_id == owner["project_id"],
                    Approval.deleted_at.is_(None),
                )
            )
            if target is None:
                return False
        return await _widget_run(session, target, **owner)


async def _refuse(request: Request, user: User, channel: ChannelRow, reason: str) -> ApiError:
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
            after={"method": request.method, "path": request.url.path, "reason": reason},
            request_id=request_id,
            ip=ip,
        )
    )
    return ApiError(
        403,
        "permission_error",
        "widget_scope",
        "A widget session reaches only its own chat.",
    )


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
    matched = scope.match(
        request.method, request.url.path, project_id=claims.project_id, agent_key=agent.key
    )
    if matched is None:
        raise await _refuse(request, user, channel, "route_outside_chat")
    owner = {"project_id": channel.project_id, "agent_id": agent.id, "user_id": user.id}
    if not await _bound(request, matched, **owner):
        raise await _refuse(request, user, channel, "resource_not_in_channel")
    return Actor(
        actor_type="user",
        actor_id=str(user.id),
        project_id=claims.project_id,
        channel_id=str(channel.id),
    )
