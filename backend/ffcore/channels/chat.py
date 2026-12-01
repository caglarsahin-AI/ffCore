"""A question asked in a chat channel, answered in its thread (15-2; Mattermost first, 15-3 next).

incoming post -> per-channel limit -> the person behind it (a directory account's e-mail -> 17
resolver -> project member) -> the person's conversation in the thread (channel_threads) -> the
answer to their waiting question (`resume_run`), or 06a `start_run` (channel=mattermost, the
channel's agent, published version) -> the reply collector over the run's own event stream ->
one formatted answer in the thread. Every refusal is told to the person in the channel's
language and written to the audit trail with its code (fail-loud); nothing is dropped silently.

The run is the person's own: their role, access and memory, as in the console chat (11). Its
answer is read with the eyes of whoever sees the thread (r2 MAJOR-2): in a direct message the
owner's reveal of masked values (`exit_mode`), in a room or group message the placeholders as
stored, because the room's members read it too. The documents the asker may read are still the
asker's (docs/kanallar.md: known limits).

An e-mail/password Mattermost account is not matched (r2 MAJOR-3 b): its owner can change the
address and claim someone else's account. A channel accepts them only with its explicit
`trust_email_accounts` (off by default).
"""

import logging
import uuid
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select

from ffcore.api.runs import (
    _finished,
    _queued_event,
    _replay_rows,
    exit_hook,
    exit_mode,
    live_transform,
)
from ffcore.channels import actions, aggregator, pending, service, texts, threads
from ffcore.channels.formatting import MattermostFormatter
from ffcore.channels.mattermost import IncomingPost, MattermostApi, MattermostError, post_payload
from ffcore.channels.replies import ChannelReply
from ffcore.core import db
from ffcore.core.audit import AuditEntry, write_event
from ffcore.core.auth import Actor
from ffcore.core.config import Settings
from ffcore.core.errors import ApiError
from ffcore.core.identity import LoginRefused, resolve_external_identity
from ffcore.models.agents import AgentVersion
from ffcore.models.channels import ChannelIdentity, ChannelRow
from ffcore.models.identity import ProjectMember, User
from ffcore.models.runs import Run
from ffcore.runtime import events as run_events
from ffcore.runtime import resume
from ffcore.runtime.contracts import Channel, RunStatus
from ffcore.runtime.queue import RunQueue
from ffcore.services.runs_start import start_run

log = logging.getLogger(__name__)

ACTION_PATH = "/api/v1/channels/{channel_id}/mattermost/actions"
BUTTON_TTL_S = 7 * 24 * 3600  # a button outlives its approval; 07's TTL decides, not this


@dataclass(frozen=True)
class Target:
    """Where a run's answers go: a Mattermost channel and the thread's root post."""

    channel_id: str
    thread_id: str


def locale_of(channel: ChannelRow) -> str:
    return (channel.config or {}).get("locale") or texts.DEFAULT_LOCALE


def mattermost_sub(user_id: str) -> str:
    """The stable channel identity of a Mattermost user (its id, not its e-mail)."""
    return f"mattermost:{user_id}"


def action_url(channel: ChannelRow) -> str:
    base = str((channel.config or {}).get("callback_base_url") or "").rstrip("/")
    if not base:
        raise ApiError(
            500, "api_error", "channel_callback_url_missing", "The channel has no callback URL."
        )
    return base + ACTION_PATH.format(channel_id=channel.id)


def signer(channel: ChannelRow, settings: Settings, *, now: float | None = None):
    key = service.signing_key(channel, settings)
    expires_at = int((now if now is not None else datetime.now(UTC).timestamp()) + BUTTON_TTL_S)

    def sign(approval_id: str, decision: str) -> dict:
        return actions.sign(key, str(channel.id), approval_id, decision, expires_at=expires_at)

    return sign


async def say(api: MattermostApi, target: Target, message: str) -> None:
    await api.create_post(post_payload(target.channel_id, target.thread_id, {"message": message}))


class _Sink:
    def __init__(self, api: MattermostApi, target: Target, locale: str, heartbeat=None):
        self.api, self.target, self.locale = api, target, locale
        self.heartbeat = heartbeat

    async def on_typing(self) -> None:
        if self.heartbeat is not None:
            await self.heartbeat()
        try:
            await self.api.typing(self.target.channel_id, self.target.thread_id)
        except MattermostError:
            # "typing" is a courtesy: a failed one is logged, the answer still goes out.
            log.warning("mattermost_typing_failed channel=%s", self.target.channel_id)

    async def on_interim(self) -> None:
        await say(self.api, self.target, texts.text(self.locale, "preparing"))


async def run_chunks(
    settings: Settings,
    project_id: uuid.UUID,
    run_id: uuid.UUID,
    user_id: uuid.UUID,
    after,
    *,
    direct: bool = False,
) -> AsyncIterator[str]:
    """The run's SSE text as the console chat reads it: same stream, same masks. The owner's
    reveal only in a direct message; a room reads the placeholders as any other reader."""
    client = run_events.redis_client(settings)
    try:
        async with db.session_scope() as session:
            run = await session.get(Run, run_id)
            mode = await exit_mode(session, run, str(user_id) if direct else None)
        reveal = exit_hook(client, run_id, mode, after=after)
        async for chunk in run_events.follow(
            client,
            run_id,
            after=after,
            keepalive_s=settings.sse_keepalive_s,
            grace_s=settings.run_abandon_grace_s,
            replay_rows=_replay_rows(project_id, run_id, reveal),
            finished=_finished(run_id),
            transform=live_transform(reveal),
        ):
            yield chunk
    finally:
        await client.aclose()


async def deliver(
    channel: ChannelRow,
    api: MattermostApi,
    settings: Settings,
    target: Target,
    *,
    run_id: uuid.UUID,
    user_id: uuid.UUID,
    after: str | None = None,
    chunks: Callable[..., AsyncIterator[str]] = run_chunks,
    register: bool = True,
    direct: bool = False,
) -> ChannelReply:
    """One segment of the run, answered in the thread (an approval ends it with buttons).

    The segment is in the pending registry until its post is in the thread, so a process that
    dies on the way leaves it for the channel's listener to deliver (channels/pending.py).
    `register=False` is that recovery: the claimed entry is not written again, so a recovered
    answer that fails a second time is not retried forever."""
    locale = locale_of(channel)
    client = run_events.redis_client(settings)
    entry = pending.Pending(
        run_id=run_id,
        user_id=user_id,
        channel_id=target.channel_id,
        thread_id=target.thread_id,
        after=after,
        seen=_now(),
        direct=direct,
    )
    try:
        heartbeat = None
        if register:
            await pending.add(client, channel.id, entry)

            async def heartbeat() -> None:
                await pending.touch(client, channel.id, run_id, _now())

        reply = await aggregator.collect(
            chunks(settings, channel.project_id, run_id, user_id, after, direct=direct),
            _Sink(api, target, locale, heartbeat),
            interim_after_s=settings.channel_interim_after_s,
        )
        formatter = MattermostFormatter(max_sources=settings.channel_max_sources, locale=locale)
        rendered = formatter.render(
            reply, action_url=action_url(channel), sign=signer(channel, settings)
        )
        await api.create_post(post_payload(target.channel_id, target.thread_id, rendered))
        if register:
            await pending.done(client, channel.id, run_id)
    finally:
        await client.aclose()
    return reply


async def expect(
    settings: Settings,
    channel: ChannelRow,
    target: Target,
    *,
    run_id: uuid.UUID,
    user_id: uuid.UUID,
    after: str | None,
    direct: bool = False,
) -> None:
    """Put a segment in the pending registry before it is handed to a background task."""
    client = run_events.redis_client(settings)
    try:
        entry = pending.Pending(
            run_id, user_id, target.channel_id, target.thread_id, after, _now(), direct
        )
        await pending.add(client, channel.id, entry)
    finally:
        await client.aclose()


def _now() -> float:
    return datetime.now(UTC).timestamp()


async def _refuse(
    api: MattermostApi,
    target: Target,
    channel: ChannelRow,
    reason: str,
    text_key: str,
    *,
    actor_id: str = "anonymous",
    **values: str,
) -> None:
    await service.record_refusal(
        f"channel.{reason}",
        channel_id=str(channel.id),
        project_id=str(channel.project_id),
        actor_type="user" if actor_id != "anonymous" else "system",
        actor_id=actor_id,
        after={"kind": channel.kind, "reason": reason},
    )
    await say(api, target, texts.text(locale_of(channel), text_key, **values))


async def alert_unmatched(session, channel: ChannelRow, settings: Settings) -> None:
    """K-15-0004 A for chat channels: the project's admins hear of unmatched users (03c alert,
    once per channel and hour; no e-mail in it). The widget's twin lives in api/widget.py."""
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


async def _person(session, channel, api, target, post, settings) -> User | None:
    """The platform account behind a Mattermost user, or None after a told refusal."""
    try:
        person = await api.user(post.user_id)
    except MattermostError as exc:
        await _refuse(api, target, channel, exc.code, "unavailable", code=exc.code)
        return None
    sub = mattermost_sub(post.user_id)
    if not person.email:
        # The server's privacy settings hide e-mails from the bot: no mapping is possible, and
        # saying so beats an answer to nobody (docs/kanallar.md: ShowEmailAddress).
        await _refuse(api, target, channel, "email_hidden", "email_hidden")
        return None
    if not person.auth_service and not (channel.config or {}).get("trust_email_accounts"):
        # r2 MAJOR-3 b: Mattermost's own e-mail/password account; its owner sets the address.
        await _refuse(
            api, target, channel, "channel_identity_unverifiable", "identity_unverifiable"
        )
        return None
    try:
        user = await resolve_external_identity(session, email=person.email, settings=settings)
    except LoginRefused:
        user = None
    refusal = None
    if user is None:
        refusal = "channel_identity_unmatched"
    else:
        member = await session.scalar(
            select(ProjectMember.user_id).where(
                ProjectMember.project_id == channel.project_id, ProjectMember.user_id == user.id
            )
        )
        if member is None:
            refusal = "channel_not_member"
    await service.record_identity(
        session,
        channel,
        sub=sub,
        email=person.email,
        user_id=user.id if user is not None else None,
        refusal=refusal,
        settings=settings,
    )
    if refusal == "channel_identity_unmatched":
        await alert_unmatched(session, channel, settings)
    await session.commit()
    if refusal is not None:
        key = "no_account" if refusal == "channel_identity_unmatched" else "not_member"
        actor = str(user.id) if user is not None else "anonymous"
        await _refuse(api, target, channel, refusal, key, actor_id=actor)
        return None
    return user


async def handle_post(
    channel: ChannelRow,
    post: IncomingPost,
    api: MattermostApi,
    settings: Settings,
    queue: RunQueue,
    *,
    chunks: Callable[..., AsyncIterator[str]] = run_chunks,
) -> ChannelReply | None:
    """Answer one question; None when it was refused (and the refusal told and audited)."""
    target = Target(channel_id=post.channel_id, thread_id=post.thread_id)
    if channel.status != "active" or channel.deleted_at is not None:
        await _refuse(
            api, target, channel, "channel_disabled", "unavailable", code="channel_disabled"
        )
        return None
    limit = int((channel.config or {}).get("rate_limit_per_min", 60))
    try:
        within = await service.count_hit(settings, f"channel:{channel.id}", limit)
    except ApiError as exc:
        await _refuse(api, target, channel, exc.code, "unavailable", code=exc.code)
        return None
    if not within:
        await _refuse(api, target, channel, "rate_limited", "rate_limited")
        return None
    async with db.session_scope() as session:
        user = await _person(session, channel, api, target, post, settings)
        if user is None:
            return None
        agent = await service.default_agent(session, channel.id)
        version = (
            await session.get(AgentVersion, agent.current_version_id)
            if agent is not None and agent.current_version_id is not None
            else None
        )
        if version is None:
            await _refuse(
                api,
                target,
                channel,
                "agent_not_published",
                "unavailable",
                actor_id=str(user.id),
                code="agent_not_published",
            )
            return None
        conversation_id = await threads.conversation_for(
            session, channel.id, post.thread_id, user_id=user.id, agent_id=agent.id
        )
        waiting = await _waiting_question(session, conversation_id, user.id)
        if waiting is not None:
            # r2 MINOR-2: the run asked this person a question here; this post is the answer.
            try:
                after = await resume.resume_run(
                    session,
                    queue,
                    settings,
                    project_id=channel.project_id,
                    run_id=waiting,
                    actor=Actor(actor_type="user", actor_id=str(user.id)),
                    answer=post.text,
                )
            except ApiError as exc:
                await session.rollback()
                await _refuse(
                    api,
                    target,
                    channel,
                    exc.code,
                    "unavailable",
                    actor_id=str(user.id),
                    code=exc.code,
                )
                return None
            run_id, user_id = waiting, user.id
        else:
            after = None
            run_id = await _start(
                session,
                channel,
                api,
                target,
                post,
                settings,
                queue,
                user,
                agent,
                version,
                conversation_id,
            )
            if run_id is None:
                return None
            user_id = user.id
    return await deliver(
        channel,
        api,
        settings,
        target,
        run_id=run_id,
        user_id=user_id,
        after=after,
        chunks=chunks,
        direct=post.direct,
    )


async def _waiting_question(session, conversation_id, user_id) -> uuid.UUID | None:
    """The person's run in this conversation that waits for their answer (ask_user)."""
    if conversation_id is None:
        return None
    return await session.scalar(
        select(Run.id)
        .where(
            Run.conversation_id == conversation_id,
            Run.user_id == user_id,
            Run.status == RunStatus.waiting_user,
            Run.deleted_at.is_(None),
        )
        .order_by(Run.created_at.desc())
        .limit(1)
    )


async def _start(
    session, channel, api, target, post, settings, queue, user, agent, version, conversation_id
) -> uuid.UUID | None:
    """06a's run for the question; the thread remembers a new conversation for this person."""

    async def audit(session, run: Run, version: AgentVersion) -> None:
        await write_event(
            session,
            AuditEntry(
                action="start_run",
                resource_type="run",
                outcome="success",
                actor_type="user",
                actor_id=str(user.id),
                project_id=str(channel.project_id),
                resource_id=str(run.id),
                after={
                    "agent_id": str(agent.id),
                    "version": version.version,
                    "channel": Channel.mattermost.value,
                    "channel_id": str(channel.id),
                },
            ),
        )

    try:
        run = await start_run(
            session,
            settings,
            queue,
            project_id=channel.project_id,
            agent=agent,
            version=version,
            user_id=user.id,
            created_by=str(user.id),
            input=post.text,
            variables={},
            channel=Channel.mattermost.value,
            conversation_id=conversation_id,
            audit=audit,
            queued_event=_queued_event,
        )
    except ApiError as exc:
        await _refuse(
            api, target, channel, exc.code, "unavailable", actor_id=str(user.id), code=exc.code
        )
        return None
    if conversation_id is None and run.conversation_id is not None:
        await threads.remember(
            session,
            channel.id,
            external_channel_id=post.channel_id,
            external_thread_id=post.thread_id,
            user_id=user.id,
            conversation_id=run.conversation_id,
            direct=post.direct,
        )
        await session.commit()
    return run.id
