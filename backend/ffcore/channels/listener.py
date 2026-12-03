"""The channel listener (15-2b, S2b A): `python -m ffcore.channels.listener`, compose service
`channel-listener`, the backend image.

For every active chat channel the listener takes the channel's Redis lease (one socket per
channel, however many replicas run), opens the channel's socket and answers each question through
the same flow as the tests (`read_post` -> `chat.handle_post`): Mattermost's bot WebSocket (15-2b)
and Slack's Socket Mode (15-3; a button press arrives there too -> `decisions.handle_press`).
Teams calls in over HTTPS (api/channel_teams.py): its channels have no socket, the lease covers
only the recovery sweep. Next to the socket it sweeps the
channel's pending answers (channels/pending.py): a segment whose process died (a listener, or
the backend after an approval button) is claimed and delivered again into its thread.

Every few seconds the listener reads the channel list: a new channel is taken, a disabled or
deleted one is let go, a changed one (token, server, language) is restarted. A broken socket is
logged with its code and reopened with a growing pause; a lost lease stops that channel at once.
Nothing here decides who may ask: that stays in `handle_post` (identity, membership, limits).
"""

import hashlib
import logging
import uuid
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

import anyio
from sqlalchemy import select

from ffcore.channels import chat, decisions, pending, service, slack, teams
from ffcore.channels.dialect import ChannelApiError, Pressed
from ffcore.channels.mattermost import (
    IncomingPost,
    MattermostApi,
    MattermostEvents,
    RestApi,
    WebSocketEvents,
    read_post,
)
from ffcore.core import db
from ffcore.core.config import Settings, get_settings
from ffcore.models.channels import ChannelRow
from ffcore.runtime import events as run_events
from ffcore.runtime.queue import RunQueue, get_run_queue

log = logging.getLogger(__name__)

LEASE_PREFIX = "ffcore:channels:listener"
KINDS = ("mattermost", "slack", "teams")  # chat channels; the widget has no listener
RECONNECT_S = (1.0, 2.0, 5.0, 10.0, 30.0)
ANSWERS_AT_ONCE = 16  # per channel; the channel's rate limit and LLM_SLOTS bound the rest
ALERT_AFTER = 5  # failures in a row before the admins hear of it (r2 MINOR-3)

_RENEW = """
if redis.call('get', KEYS[1]) == ARGV[1] then
  return redis.call('pexpire', KEYS[1], ARGV[2])
end
return 0
"""
_RELEASE = """
if redis.call('get', KEYS[1]) == ARGV[1] then
  return redis.call('del', KEYS[1])
end
return 0
"""


class Lease:
    """The channel's lease: SET NX PX, renewed and released only by its holder's token."""

    def __init__(self, client, channel_id, holder: str, ttl_s: float):
        self.client, self.key, self.holder = client, f"{LEASE_PREFIX}:{channel_id}", holder
        self.ttl_ms = int(ttl_s * 1000)

    async def acquire(self) -> bool:
        return bool(await self.client.set(self.key, self.holder, nx=True, px=self.ttl_ms))

    async def renew(self) -> bool:
        return bool(await self.client.eval(_RENEW, 1, self.key, self.holder, self.ttl_ms))

    async def release(self) -> None:
        await self.client.eval(_RELEASE, 1, self.key, self.holder)


def _api(channel: ChannelRow, settings: Settings) -> MattermostApi:
    """The channel's client: Mattermost REST, Slack Web API, or the Teams Bot Connector."""
    secret = service.channel_secret(channel, settings)
    config = channel.config or {}
    if channel.kind == "slack":
        return slack.WebApi(secret["bot_token"], secret["app_token"], settings)
    if channel.kind == "teams":
        connector = teams.Connector(
            config["app_id"], secret["app_password"], config["tenant_id"], settings
        )
        return teams.TeamsCall(api=connector)
    return RestApi(config["server_url"], secret["bot_token"], settings)


def _events(channel: ChannelRow, settings: Settings) -> MattermostEvents | None:
    """The channel's socket; None for Teams (it calls in, api/channel_teams.py)."""
    if channel.kind == "teams":
        return None
    secret = service.channel_secret(channel, settings)
    if channel.kind == "slack":
        opener = slack.WebApi(secret["bot_token"], secret["app_token"], settings)
        return slack.SocketModeEvents(opener, settings)
    return WebSocketEvents(channel.config["server_url"], secret["bot_token"], settings)


def _read(channel: ChannelRow, event: dict, bot) -> IncomingPost | Pressed | None:
    if channel.kind == "mattermost":
        return read_post(event, bot)
    if channel.kind == "slack":
        return slack.read_envelope(event, bot)
    return None


@dataclass
class Wiring:
    """What the listener talks to; the tests swap the Mattermost side for fakes."""

    queue: RunQueue
    api_for: Callable[[ChannelRow, Settings], MattermostApi] = _api
    events_for: Callable[[ChannelRow, Settings], MattermostEvents | None] = _events
    chunks: Callable[..., AsyncIterator[str]] = chat.run_chunks
    reconnect_s: tuple[float, ...] = RECONNECT_S
    poll_s: float | None = None  # default: a third of the lease
    holder: str = field(default_factory=lambda: uuid.uuid4().hex)


def fingerprint(channel: ChannelRow) -> str:
    """Changes when anything the socket depends on changes (server, token, language, status)."""
    digest = hashlib.sha256()
    digest.update(repr(sorted((channel.config or {}).items())).encode())
    digest.update(bytes(channel.secret_encrypted or b""))
    digest.update(channel.status.encode())
    return digest.hexdigest()


async def active_channels() -> list[ChannelRow]:
    async with db.session_scope() as session:
        rows = list(
            await session.scalars(
                select(ChannelRow).where(
                    ChannelRow.kind.in_(KINDS),
                    ChannelRow.status == "active",
                    ChannelRow.deleted_at.is_(None),
                )
            )
        )
        for row in rows:
            session.expunge(row)
    return rows


async def recover(
    channel: ChannelRow, api: MattermostApi, settings: Settings, client, wiring: Wiring
) -> int:
    """Deliver the channel's answers whose process stopped; the number delivered."""
    now = datetime.now(UTC).timestamp()
    delivered = 0
    for entry in await pending.stale(
        client, channel.id, older_than_s=2 * settings.channel_listener_lease_s, now=now
    ):
        if not await pending.claim(client, channel.id, entry.run_id):
            continue  # another claimant, or the original finished meanwhile
        log.info("channel_answer_recovering channel=%s run=%s", channel.id, entry.run_id)
        try:
            await chat.deliver(
                channel,
                api,
                settings,
                chat.Target(channel_id=entry.channel_id, thread_id=entry.thread_id),
                run_id=entry.run_id,
                user_id=entry.user_id,
                after=entry.after,
                chunks=wiring.chunks,
                register=False,
                direct=entry.direct,
            )
            delivered += 1
        except Exception:  # noqa: BLE001 - tried once; logged with the run, never retried forever
            log.exception(
                "channel_answer_recovery_failed channel=%s run=%s", channel.id, entry.run_id
            )
    return delivered


async def _answer(channel, post, api, settings, wiring, limiter) -> None:
    async with limiter:
        try:
            await chat.handle_post(channel, post, api, settings, wiring.queue, chunks=wiring.chunks)
        except Exception:  # noqa: BLE001 - one question's failure must not stop the channel
            log.exception("channel_answer_failed channel=%s post=%s", channel.id, post.post_id)


async def _press(channel, pressed, api, settings, wiring, limiter) -> None:
    async with limiter:
        try:
            await decisions.handle_press(
                channel, pressed, api, settings, wiring.queue, chunks=wiring.chunks
            )
        except Exception:  # noqa: BLE001 - one press's failure must not stop the channel
            log.exception("channel_press_failed channel=%s", channel.id)


async def _alert(channel, settings: Settings, code: str) -> None:
    """r2 MINOR-3: the project's admins hear that nobody is answering (03c alert, once per
    channel and hour; channel name and code only)."""
    from ffcore.services import alerts

    hour = datetime.now(UTC).strftime("%Y-%m-%dT%H")
    await alerts.emit(
        settings,
        "channel_listener_failed",
        {"channel_id": str(channel.id), "channel": channel.name, "code": code},
        project_id=channel.project_id,
        dedupe_key=f"channel_listener_failed:{channel.id}:{hour}",
    )


async def _listen(channel, api, events, settings, wiring, tg) -> None:
    """The socket, reopened with a growing pause after each failure, until cancelled. From the
    ALERT_AFTER-th failure in a row (a revoked token, a server gone) the admins are alerted."""
    limiter = anyio.CapacityLimiter(ANSWERS_AT_ONCE)
    failures = 0
    while True:
        try:
            bot = await api.me()
            async for event in events.events():
                failures = 0
                item = _read(channel, event, bot)
                if isinstance(item, Pressed):
                    tg.start_soon(_press, channel, item, api, settings, wiring, limiter)
                elif item is not None:
                    tg.start_soon(_answer, channel, item, api, settings, wiring, limiter)
            log.warning("channel_socket_closed channel=%s", channel.id)
        except ChannelApiError as exc:
            log.warning("channel_socket_failed channel=%s code=%s", channel.id, exc.code)
            if failures + 1 >= ALERT_AFTER:
                try:
                    await _alert(channel, settings, exc.code)
                except Exception:  # noqa: BLE001 - the alert store down must not stop the socket
                    log.exception("channel_listener_alert_failed channel=%s", channel.id)
        pause = wiring.reconnect_s[min(failures, len(wiring.reconnect_s) - 1)]
        failures += 1
        await anyio.sleep(pause)


async def report_left(client, channel_id) -> int:
    """r2 NOTE-4: a channel let go for good (disabled, deleted) may leave answers on their way;
    nobody delivers them now, so they are logged (the registry expires them, pending.TTL_S)."""
    left = int(await client.hlen(pending.key(channel_id)))
    if left:
        log.warning("channel_pending_left channel=%s count=%d", channel_id, left)
    return left


async def _keep_lease(lease: Lease, scope: anyio.CancelScope, every_s: float) -> None:
    while True:
        await anyio.sleep(every_s)
        if not await lease.renew():
            log.error("channel_lease_lost key=%s", lease.key)
            scope.cancel()
            return


async def _sweep(channel, api, settings, client, wiring, every_s: float) -> None:
    while True:
        await recover(channel, api, settings, client, wiring)
        await anyio.sleep(every_s)


async def serve_channel(
    channel: ChannelRow, settings: Settings, client, lease: Lease, wiring: Wiring
) -> None:
    """One channel while its lease holds: the socket, the lease renewal, the recovery sweep."""
    every_s = settings.channel_listener_lease_s / 3
    api = wiring.api_for(channel, settings)
    events = wiring.events_for(channel, settings)
    log.info("channel_listening channel=%s", channel.id)
    try:
        async with anyio.create_task_group() as tg:
            tg.start_soon(_keep_lease, lease, tg.cancel_scope, every_s)
            tg.start_soon(_sweep, channel, api, settings, client, wiring, every_s)
            if events is not None:
                tg.start_soon(_listen, channel, api, events, settings, wiring, tg)
    finally:
        with anyio.CancelScope(shield=True):
            for owner in (api, getattr(api, "api", None), events):
                close = getattr(owner, "aclose", None)
                if close is not None:
                    await close()
            await lease.release()
        log.info("channel_released channel=%s", channel.id)


async def run(settings: Settings, wiring: Wiring, *, stop: anyio.Event | None = None) -> None:
    """Take, keep and let go of channels until `stop` is set (or forever)."""
    stop = stop or anyio.Event()
    poll_s = wiring.poll_s or settings.channel_listener_lease_s / 3
    client = run_events.redis_client(settings)
    running: dict[uuid.UUID, tuple[str, anyio.CancelScope]] = {}

    async def guarded(channel: ChannelRow, lease: Lease, scope: anyio.CancelScope) -> None:
        try:
            with scope:
                await serve_channel(channel, settings, client, lease, wiring)
        except Exception:  # noqa: BLE001 - logged; the next poll takes the channel again
            log.exception("channel_listener_failed channel=%s", channel.id)
        finally:
            if running.get(channel.id, (None, None))[1] is scope:
                running.pop(channel.id, None)

    try:
        async with anyio.create_task_group() as tg:
            while not stop.is_set():
                channels = {c.id: c for c in await active_channels()}
                for channel_id, (mark, scope) in list(running.items()):
                    current = channels.get(channel_id)
                    if current is None or fingerprint(current) != mark:
                        scope.cancel()  # let go: disabled, deleted or changed (taken next poll)
                        running.pop(channel_id, None)
                        if current is None:
                            await report_left(client, channel_id)
                for channel_id, channel in channels.items():
                    if channel_id in running:
                        continue
                    lease = Lease(
                        client, channel_id, wiring.holder, settings.channel_listener_lease_s
                    )
                    if await lease.acquire():
                        scope = anyio.CancelScope()
                        running[channel_id] = (fingerprint(channel), scope)
                        tg.start_soon(guarded, channel, lease, scope)
                with anyio.move_on_after(poll_s):
                    await stop.wait()
            tg.cancel_scope.cancel()
    finally:
        with anyio.CancelScope(shield=True):
            await client.aclose()


def main() -> None:
    from ffcore.core.logging import configure_logging

    settings = get_settings()
    configure_logging(settings)
    anyio.run(run, settings, Wiring(queue=get_run_queue(settings)))


if __name__ == "__main__":
    main()
