"""An approval decided from a chat channel's button (15-2 rules, shared by 15-3; S3 A).

`decide_press` is 15-2's decision, moved here unchanged so Mattermost (api/channel_actions.py),
Slack (a Socket Mode press, channels/listener.py) and Teams (a card submit,
api/channel_teams.py) decide the same way:

- the presser counts only through a **verified** channel identity (`channel_identities`
  with `verified_at`); none is 403 `channel_identity_unverified` and "you have no account";
- the project grant is membership only (`core.auth.project_grant`), then 07's own
  `approvals.decide` (role, `access=edit`, pending, TTL) and `resume_run` in one transaction;
  a refusal keeps 07's status and code (07 audited it);
- the run goes on in its thread (`channel_threads`), read with that thread's eyes (r2 MAJOR-2).

`handle_press` adds the part every socket- or card-based channel needs around it: the button's
signed context (channels/actions.py; unsigned, altered, foreign or expired is 401, audited),
telling the presser, replacing the decided message, and the next answer segment (registered in
the pending registry before it is handed off).
"""

import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select

from ffcore.channels import actions, adapters, service, texts, threads
from ffcore.channels.dialect import ChannelApiError, Pressed, Target
from ffcore.core import db
from ffcore.core.auth import Actor, project_grant
from ffcore.core.config import Settings
from ffcore.core.errors import ApiError
from ffcore.models.channels import ChannelIdentity, ChannelRow
from ffcore.models.runs import Run
from ffcore.runtime import resume
from ffcore.services import approvals

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Outcome:
    """A press's result: 200 with what comes next, or a refusal with its code.

    `tell_key`/`tell_values` is what the presser is told (channels/texts.py); `audit` is False
    when 07 already wrote the refusal (approvals.decide / resume_run)."""

    status: int
    code: str
    message: str = ""
    tell_key: str | None = None
    tell_values: dict[str, str] = field(default_factory=dict)
    actor_id: str = "anonymous"
    audit: bool = True
    run_id: uuid.UUID | None = None
    user_id: uuid.UUID | None = None
    after: str | None = None
    target: Target | None = None
    direct: bool = False


async def decide_press(
    session,
    channel: ChannelRow,
    sub: str,
    *,
    approval_id: str,
    decision: str,
    settings: Settings,
    queue,
    request_id: str | None = None,
    ip: str | None = None,
) -> Outcome:
    if channel.status != "active":
        return Outcome(
            403,
            "channel_disabled",
            tell_key="unavailable",
            tell_values={"code": "channel_disabled"},
        )
    identity = await session.scalar(
        select(ChannelIdentity).where(
            ChannelIdentity.channel_id == channel.id,
            ChannelIdentity.external_user_id == service.external_user_id(sub, "", settings),
        )
    )
    if identity is None or identity.user_id is None or identity.verified_at is None:
        return Outcome(403, "channel_identity_unverified", tell_key="no_account")
    actor = Actor(actor_type="user", actor_id=str(identity.user_id))
    grant, denied = await project_grant(actor, str(channel.project_id))
    if grant is None:
        code = denied or "not_member"
        return Outcome(
            403, code, tell_key="forbidden", tell_values={"code": code}, actor_id=actor.actor_id
        )
    try:
        row = await approvals.decide(
            session,
            project_id=channel.project_id,
            approval_id=uuid.UUID(approval_id),
            actor=actor,
            grant=grant,
            decision=decision,
            note=None,
            now=datetime.now(UTC),
            request_id=request_id,
            ip=ip,
        )
        after = await resume.resume_run(
            session,
            queue,
            settings,
            project_id=channel.project_id,
            run_id=row.run_id,
            actor=actor,
            decision=decision,
            comment=None,
            request_id=request_id,
            ip=ip,
        )
    except ApiError as exc:
        await session.rollback()
        return Outcome(
            exc.status_code,
            exc.code,
            message=exc.message,
            tell_key="forbidden" if exc.status_code == 403 else "approval_gone",
            tell_values={"code": exc.code},
            actor_id=actor.actor_id,
            audit=False,
        )
    run = await session.get(Run, row.run_id)
    thread = (
        await threads.thread_of(session, channel.id, run.conversation_id)
        if run is not None and run.conversation_id is not None
        else None
    )
    if thread is None:
        # A run started outside this channel (console, widget) decided here: its answer stays
        # where it was asked; logged so the missing thread is visible.
        log.warning("channel_action_no_thread channel=%s run=%s", channel.id, row.run_id)
        return Outcome(200, decision, actor_id=actor.actor_id, run_id=row.run_id)
    return Outcome(
        200,
        decision,
        actor_id=actor.actor_id,
        run_id=row.run_id,
        user_id=run.user_id,
        after=after,
        target=Target(channel_id=thread.external_channel_id, thread_id=thread.external_thread_id),
        direct=thread.direct,
    )


async def _courtesy(work: Awaitable[Any], channel: ChannelRow, what: str) -> None:
    try:
        await work
    except ChannelApiError as exc:
        log.warning("channel_%s_failed kind=%s code=%s", what, channel.kind, exc.code)


async def handle_press(
    channel: ChannelRow,
    pressed: Pressed,
    api,
    settings: Settings,
    queue,
    *,
    chunks: Callable[..., AsyncIterator[str]] | None = None,
    spawn: Callable[[Awaitable[Any]], None] | None = None,
    request_id: str | None = None,
    ip: str | None = None,
) -> Outcome:
    """A press from Slack or Teams, decided; the next segment awaited here or `spawn`ed."""
    from ffcore.channels import chat

    adapter = adapters.adapter_for(channel, api, settings)
    locale = chat.locale_of(channel)

    async def audit(code: str, actor_id: str = "anonymous") -> None:
        await service.record_refusal(
            f"channel.{code}",
            channel_id=str(channel.id),
            project_id=str(channel.project_id),
            actor_type="user" if actor_id != "anonymous" else "system",
            actor_id=actor_id,
            after={"kind": channel.kind, "reason": code},
            request_id=request_id,
            ip=ip,
        )

    try:
        approval_id, decision = actions.verify(
            service.signing_key(channel, settings),
            str(channel.id),
            pressed.context,
            now=datetime.now(UTC).timestamp(),
        )
    except actions.ActionRefused as exc:
        await audit(exc.code)
        await _courtesy(
            adapter.tell(pressed, texts.text(locale, "approval_gone", code=exc.code)),
            channel,
            "tell",
        )
        return Outcome(401, exc.code, message=f"Refused: {exc.code}.")
    async with db.session_scope() as session:
        outcome = await decide_press(
            session,
            channel,
            adapter.sub(pressed.user_id),
            approval_id=approval_id,
            decision=decision,
            settings=settings,
            queue=queue,
            request_id=request_id,
            ip=ip,
        )
    if outcome.status != 200:
        if outcome.tell_key is not None:
            message = texts.text(locale, outcome.tell_key, **outcome.tell_values)
            await _courtesy(adapter.tell(pressed, message), channel, "tell")
        if outcome.audit:
            await audit(outcome.code, outcome.actor_id)
        return outcome
    who = pressed.user_name or pressed.user_id
    done = texts.text(locale, "approved_by" if decision == "approved" else "rejected_by", user=who)
    await _courtesy(adapter.decided(pressed, done), channel, "decided")
    if outcome.target is None:
        return outcome
    await chat.expect(
        settings,
        channel,
        outcome.target,
        run_id=outcome.run_id,
        user_id=outcome.user_id,
        after=outcome.after,
        direct=outcome.direct,
    )
    work = chat.deliver(
        channel,
        api,
        settings,
        outcome.target,
        run_id=outcome.run_id,
        user_id=outcome.user_id,
        after=outcome.after,
        direct=outcome.direct,
        **({"chunks": chunks} if chunks is not None else {}),
    )
    if spawn is not None:
        spawn(work)
    else:
        await work
    return outcome
