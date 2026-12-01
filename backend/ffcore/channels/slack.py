"""Slack (15-3, S1 A): a Slack app in Socket Mode; events in over the socket, answers over the
Web API. llmaas only (slack.com is outside the institution; kinds.PROFILES).

Socket Mode means no inbound port: the listener asks `apps.connections.open` (the app-level
token) for a one-time WebSocket URL and dials out. Every envelope on the socket is acknowledged
at once, before it is handled (Slack waits three seconds, then redelivers); a redelivered
envelope (same `envelope_id`, or the same Events API `event_id`) is handled once. A button press
(Block Kit `block_actions`) comes over the same socket, so approvals need no inbound HTTP and no
signing secret: the socket itself is authenticated by the app token.

A thin client, no SDK (S1 A, K-153-0002): REST calls go through the egress policy client
(`core/egress.py`), the socket URL passes the same host rules first (OFFLINE, EGRESS_ALLOWLIST,
every resolved address), and with the egress overlay (EGRESS_PROXY_URL) the socket is tunnelled
through the forward proxy by host name (HTTP CONNECT), never dialed directly. A proxy that
cannot be reached is a coded failure, not a direct connection.

`read_envelope` turns an envelope into a question (`IncomingPost`), a button press (`Pressed`)
or nothing. A bot's or an integration's message (`bot_id`, any `subtype`), our own, and another
workspace's events are no questions (15-2 r1 MAJOR-3 a).
"""

import json
import logging
import re
from collections import OrderedDict
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, Protocol

import anyio
import httpx2
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus, WebSocketException

from ffcore.channels.dialect import ChannelApiError, Pressed
from ffcore.channels.formatting import SLACK_APPROVE, SLACK_REJECT
from ffcore.channels.mattermost import IncomingPost
from ffcore.core.config import Settings
from ffcore.core.egress import (
    EgressError,
    EgressTimeout,
    check_http_destination,
    policy_http_client,
    system_resolver,
)

log = logging.getLogger(__name__)

API = "https://slack.com/api/"
TIMEOUT = EgressTimeout(connect=5.0, read=15.0, total=20.0)
WS_OPEN_TIMEOUT_S = 10.0
WS_MAX_MESSAGE = 4 * 1024 * 1024
SEEN_MAX = 2000  # envelope and event ids remembered per channel for redelivery
TOKEN_ERRORS = {"invalid_auth", "not_authed", "token_revoked", "token_expired", "account_inactive"}
ACTION_IDS = (SLACK_APPROVE, SLACK_REJECT)


class SlackError(ChannelApiError):
    """A Slack refusal or failure with its code (`slack_unreachable`, `slack_token_invalid`,
    `slack_rate_limited`, `slack_request_failed`, `slack_socket_url_invalid`)."""


@dataclass(frozen=True)
class SlackBot:
    user_id: str
    team_id: str
    bot_id: str


@dataclass(frozen=True)
class SlackUser:
    user_id: str
    team_id: str
    name: str
    email: str  # empty without the users:read.email scope
    email_confirmed: bool  # Slack confirmed the address belongs to the account
    is_bot: bool
    deleted: bool
    restricted: bool  # a multi-channel guest
    ultra_restricted: bool  # a single-channel guest
    stranger: bool  # from another organisation (Slack Connect)


class SlackApi(Protocol):
    async def me(self) -> SlackBot: ...

    async def user(self, user_id: str) -> SlackUser: ...

    async def post_message(self, payload: dict[str, Any]) -> str: ...

    async def update_message(self, channel: str, ts: str, payload: dict[str, Any]) -> None: ...

    async def post_ephemeral(
        self, channel: str, user: str, text: str, thread_ts: str | None = None
    ) -> None: ...

    async def open_connection(self) -> str: ...


class WebApi:
    """SlackApi over the Web API: the bot token for messages and users, the app-level token
    (connections:write) only to open the socket."""

    def __init__(
        self,
        bot_token: str,
        app_token: str,
        settings: Settings,
        *,
        client=None,
        app_client=None,
    ):
        self._client = client or policy_http_client(
            timeout=TIMEOUT, settings=settings, headers={"Authorization": f"Bearer {bot_token}"}
        )
        self._app_client = app_client or policy_http_client(
            timeout=TIMEOUT, settings=settings, headers={"Authorization": f"Bearer {app_token}"}
        )
        self._bot: SlackBot | None = None

    async def aclose(self) -> None:
        await self._client.aclose()
        await self._app_client.aclose()

    async def _call(
        self, method: str, *, body: dict | None = None, query: dict | None = None, app=False
    ) -> dict:
        client = self._app_client if app else self._client
        try:
            with anyio.fail_after(TIMEOUT.total):
                if query is not None:
                    response = await client.request("GET", API + method, params=query)
                else:
                    response = await client.request("POST", API + method, json=body or {})
        except Exception as exc:  # connection, egress refusal, timeout: coded, never silent
            raise SlackError("slack_unreachable") from exc
        if response.status_code == 429:
            raise SlackError("slack_rate_limited", 429)
        if response.status_code >= 400:
            raise SlackError("slack_request_failed", response.status_code)
        try:
            data = response.json()
        except ValueError as exc:
            raise SlackError("slack_request_failed", response.status_code) from exc
        if not data.get("ok"):
            error = str(data.get("error") or "")
            log.warning("slack_call_refused method=%s error=%s", method, error)
            if error in TOKEN_ERRORS:
                raise SlackError("slack_token_invalid")
            if error == "ratelimited":
                raise SlackError("slack_rate_limited")
            raise SlackError("slack_request_failed")
        return data

    async def me(self) -> SlackBot:
        if self._bot is None:
            data = await self._call("auth.test")
            self._bot = SlackBot(
                user_id=str(data["user_id"]),
                team_id=str(data["team_id"]),
                bot_id=str(data.get("bot_id") or ""),
            )
        return self._bot

    async def user(self, user_id: str) -> SlackUser:
        data = (await self._call("users.info", query={"user": user_id}))["user"]
        profile = data.get("profile") or {}
        return SlackUser(
            user_id=str(data["id"]),
            team_id=str(data.get("team_id") or ""),
            name=str(data.get("name") or ""),
            email=str(profile.get("email") or ""),
            email_confirmed=data.get("is_email_confirmed") is True,
            is_bot=bool(data.get("is_bot")),
            deleted=bool(data.get("deleted")),
            restricted=bool(data.get("is_restricted")),
            ultra_restricted=bool(data.get("is_ultra_restricted")),
            stranger=bool(data.get("is_stranger")),
        )

    async def post_message(self, payload: dict[str, Any]) -> str:
        return str((await self._call("chat.postMessage", body=payload))["ts"])

    async def update_message(self, channel: str, ts: str, payload: dict[str, Any]) -> None:
        await self._call("chat.update", body={"channel": channel, "ts": ts, **payload})

    async def post_ephemeral(
        self, channel: str, user: str, text: str, thread_ts: str | None = None
    ) -> None:
        body = {"channel": channel, "user": user, "text": text}
        if thread_ts:
            body["thread_ts"] = thread_ts
        await self._call("chat.postEphemeral", body=body)

    async def open_connection(self) -> str:
        return str((await self._call("apps.connections.open", app=True))["url"])


class _NoRedirect(connect):
    """A redirect would lead the socket away from the checked host: refused, not followed."""

    def process_redirect(self, exc: Exception) -> Exception | str:
        return exc


class SocketModeEvents:
    """The channel's Socket Mode stream. `events()` opens a fresh connection URL each time it is
    called (the listener calls it again after a close) and yields each envelope once, already
    acknowledged; `disconnect` ends it. The ids seen survive reconnects (this object lives as long
    as the listener holds the channel's lease, so one process sees one channel's envelopes)."""

    def __init__(self, api, settings: Settings, *, resolver=system_resolver):
        self._api = api
        self._settings = settings
        self._resolver = resolver
        self._seen: OrderedDict[str, None] = OrderedDict()

    async def aclose(self) -> None:
        close = getattr(self._api, "aclose", None)
        if close is not None:
            await close()

    def _first_time(self, *ids: str) -> bool:
        known = any(i in self._seen for i in ids if i)
        for i in ids:
            if i:
                self._seen[i] = None
                self._seen.move_to_end(i)
        while len(self._seen) > SEEN_MAX:
            self._seen.popitem(last=False)
        return not known

    async def _dial(self, url: str) -> dict[str, Any]:
        scheme, _, rest = url.partition("://")
        if scheme not in ("ws", "wss") or not rest:
            raise SlackError("slack_socket_url_invalid")
        checked = ("https" if scheme == "wss" else "http") + "://" + rest
        try:
            addresses = await check_http_destination(
                self._settings, checked, resolver=self._resolver
            )
        except EgressError as exc:
            raise SlackError("slack_unreachable") from exc
        if addresses:
            target = httpx2.URL(checked)
            port = target.port or (443 if scheme == "wss" else 80)
            return {"proxy": None, "host": addresses[0], "port": port}
        # The egress overlay: an external host goes through the forward proxy by name (CONNECT);
        # the proxy resolves it and refuses private addresses (deploy/egress/squid.conf).
        return {"proxy": self._settings.egress_proxy_url}

    async def events(self) -> AsyncIterator[dict]:
        url = await self._api.open_connection()
        dial = await self._dial(url)
        try:
            async with _NoRedirect(
                url, open_timeout=WS_OPEN_TIMEOUT_S, max_size=WS_MAX_MESSAGE, **dial
            ) as socket:
                async for raw in socket:
                    try:
                        message = json.loads(raw)
                    except (TypeError, ValueError):
                        log.warning("slack_envelope_unreadable bytes=%d", len(raw))
                        continue
                    if not isinstance(message, dict):
                        continue
                    kind = message.get("type")
                    if kind == "disconnect":
                        log.info("slack_socket_disconnect reason=%s", message.get("reason"))
                        return
                    envelope_id = str(message.get("envelope_id") or "")
                    if not envelope_id:
                        continue  # hello and other notices
                    # Acknowledge first: Slack redelivers what is not acked within 3 seconds.
                    await socket.send(json.dumps({"envelope_id": envelope_id}))
                    event_id = str((message.get("payload") or {}).get("event_id") or "")
                    if not self._first_time(envelope_id, event_id):
                        log.info("slack_envelope_redelivered envelope=%s", envelope_id)
                        continue
                    yield message
        except InvalidStatus as exc:
            status = exc.response.status_code
            code = "slack_token_invalid" if status == 401 else "slack_request_failed"
            raise SlackError(code, status) from exc
        except (OSError, TimeoutError, WebSocketException) as exc:
            raise SlackError("slack_unreachable") from exc


_UNESCAPE = (("&lt;", "<"), ("&gt;", ">"), ("&amp;", "&"))


def _plain(text: str, bot: SlackBot) -> str:
    """The question as the person wrote it: our own mention removed, Slack's escapes undone."""
    text = re.sub(rf"<@{re.escape(bot.user_id)}(\|[^>]*)?>", " ", text)
    for escaped, char in _UNESCAPE:
        text = text.replace(escaped, char)
    return " ".join(text.split())


def _read_event(payload: dict, bot: SlackBot) -> IncomingPost | None:
    if str(payload.get("team_id") or "") != bot.team_id:
        return None  # another workspace's event (a shared channel): not this channel's question
    event = payload.get("event") or {}
    if not isinstance(event, dict):
        return None
    ignored = None
    if event.get("bot_id"):
        ignored = "channel_post_from_bot"
    elif event.get("subtype"):
        ignored = "channel_post_subtype"
    elif not event.get("user") or event.get("user") == bot.user_id:
        ignored = "channel_post_own"
    if ignored is not None:
        log.info("channel_post_ignored code=%s post=%s", ignored, event.get("ts"))
        return None
    etype = event.get("type")
    if etype == "app_mention":
        direct = False
    elif etype == "message" and event.get("channel_type") == "im":
        direct = True
    else:
        return None
    text = _plain(str(event.get("text") or ""), bot)
    ts = str(event.get("ts") or "")
    if not text or not ts or not event.get("channel"):
        return None
    return IncomingPost(
        post_id=ts,
        user_id=str(event["user"]),
        channel_id=str(event["channel"]),
        thread_id=str(event.get("thread_ts") or ts),
        text=text,
        direct=direct,
    )


def _read_press(payload: dict, bot: SlackBot) -> Pressed | None:
    if payload.get("type") != "block_actions":
        return None
    user = payload.get("user") or {}
    if str(user.get("team_id") or bot.team_id) != bot.team_id or not user.get("id"):
        return None
    action = next(
        (a for a in payload.get("actions") or [] if a.get("action_id") in ACTION_IDS), None
    )
    if action is None:
        return None
    try:
        context = json.loads(action.get("value") or "")
    except (TypeError, ValueError):
        context = {}
    container = payload.get("container") or {}
    message = payload.get("message") or {}
    message_ts = str(container.get("message_ts") or message.get("ts") or "")
    return Pressed(
        user_id=str(user["id"]),
        context=context if isinstance(context, dict) else {},
        channel_id=str(
            (payload.get("channel") or {}).get("id") or container.get("channel_id") or ""
        ),
        thread_id=str(container.get("thread_ts") or message.get("thread_ts") or message_ts),
        message_ref=message_ts,
        user_name=str(user.get("username") or user.get("name") or ""),
    )


def read_envelope(envelope: dict, bot: SlackBot) -> IncomingPost | Pressed | None:
    """A Socket Mode envelope as a question, a button press, or nothing for us."""
    payload = envelope.get("payload")
    if not isinstance(payload, dict):
        return None
    if envelope.get("type") == "events_api":
        return _read_event(payload, bot)
    if envelope.get("type") == "interactive":
        return _read_press(payload, bot)
    return None
