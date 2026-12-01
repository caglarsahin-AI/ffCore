"""Mattermost (15-2, S1 A): a bot account; messages in over the WebSocket, answers out over REST v4.

The bot receives direct messages and `@bot` mentions in rooms (`posted` events); an answer goes
into the post's thread (`root_id`), so a thread is one platform conversation (channel_threads).
The kurum's Mattermost is an internal host: REST calls go through the egress policy client
(`core/egress.py`, ALLOWED_INTERNAL_HOSTS), never a library's own HTTP stack.

`MattermostApi` is what the flow needs from the server. `RestApi` implements it with httpx2 (a
current dependency). `WebSocketEvents` reads the bot's event stream with `websockets` (15-2b,
S2 A: a thin client, no SDK): the server URL passes the same egress rules first (OFFLINE,
allowlist or ALLOWED_INTERNAL_HOSTS, every resolved address), the socket dials the checked
address, and no proxy or redirect is followed.
"""

import json
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, Protocol

import anyio
import httpx2
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus, WebSocketException

from ffcore.core.config import Settings
from ffcore.core.egress import (
    EgressError,
    EgressTimeout,
    check_http_destination,
    policy_http_client,
    system_resolver,
)

log = logging.getLogger(__name__)

API = "/api/v4"
WS_PATH = API + "/websocket"
WS_OPEN_TIMEOUT_S = 10.0
WS_MAX_MESSAGE = 4 * 1024 * 1024  # a post event carries one post; Mattermost caps posts at 16k
TIMEOUT = EgressTimeout(connect=5.0, read=15.0, total=20.0)


@dataclass(frozen=True)
class BotIdentity:
    user_id: str
    username: str


@dataclass(frozen=True)
class IncomingPost:
    post_id: str
    user_id: str
    channel_id: str
    thread_id: str  # the root post: a reply's root_id, or the post itself when it starts one
    text: str
    direct: bool


@dataclass(frozen=True)
class MattermostUser:
    user_id: str
    username: str
    email: str  # empty when the server's privacy settings hide it from the bot
    # How the account signs in: "" for Mattermost's own e-mail/password (its owner can change
    # the e-mail), else the directory ("ldap", "saml", "gitlab", "office365", ...).
    auth_service: str = ""


class MattermostError(Exception):
    def __init__(self, code: str, status: int | None = None):
        super().__init__(code if status is None else f"{code} ({status})")
        self.code = code
        self.status = status


class MattermostApi(Protocol):
    async def me(self) -> BotIdentity: ...

    async def user(self, user_id: str) -> MattermostUser: ...

    async def create_post(self, payload: dict[str, Any]) -> str: ...

    async def typing(self, channel_id: str, parent_id: str) -> None: ...

    async def ephemeral(self, user_id: str, channel_id: str, message: str) -> None: ...


class MattermostEvents(Protocol):
    def events(self) -> AsyncIterator[dict]: ...


# A post that is not its user's own typing (15-2 r2 MAJOR-3 a): an incoming webhook posts under
# its creator's user id (anyone with the URL writes as them), a bot or integration likewise, and
# `override_username` shows another name. None of them asks a question in anyone's name.
NOT_A_PERSON = (
    ("from_webhook", "channel_post_from_webhook"),
    ("from_bot", "channel_post_from_bot"),
    ("override_username", "channel_post_overridden_name"),
)


def _not_a_person(props: dict) -> str | None:
    for prop, code in NOT_A_PERSON:
        value = props.get(prop)
        if prop == "override_username" and value:
            return code
        if str(value).lower() == "true":
            return code
    return None


def read_post(event: dict, bot: BotIdentity) -> IncomingPost | None:
    """The question in a `posted` event, or None when the bot is not being asked anything."""
    if event.get("event") != "posted":
        return None
    data = event.get("data") or {}
    try:
        post = json.loads(data.get("post") or "{}")
    except (TypeError, ValueError):
        return None
    if not post.get("id") or post.get("type") or post.get("user_id") == bot.user_id:
        return None
    props = post.get("props") if isinstance(post.get("props"), dict) else {}
    refused = _not_a_person(props)
    if refused is not None:
        log.info("channel_post_ignored code=%s post=%s", refused, post["id"])
        return None
    text = str(post.get("message") or "").strip()
    direct = data.get("channel_type") == "D"
    if not direct:
        mention = f"@{bot.username}"
        words = text.split()
        if mention not in words:
            return None
        text = " ".join(w for w in words if w != mention).strip()
    if not text:
        return None
    return IncomingPost(
        post_id=str(post["id"]),
        user_id=str(post["user_id"]),
        channel_id=str(post["channel_id"]),
        thread_id=str(post.get("root_id") or post["id"]),
        text=text,
        direct=direct,
    )


def post_payload(channel_id: str, root_id: str, rendered: dict[str, Any]) -> dict[str, Any]:
    return {"channel_id": channel_id, "root_id": root_id, **rendered}


class RestApi:
    """MattermostApi over REST v4 with the bot's personal access token."""

    def __init__(self, server_url: str, token: str, settings: Settings, *, client=None):
        self._base = server_url.rstrip("/") + API
        self._client = client or policy_http_client(
            timeout=TIMEOUT, settings=settings, headers={"Authorization": f"Bearer {token}"}
        )
        self._bot: BotIdentity | None = None

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _call(self, method: str, path: str, body: dict | None = None) -> Any:
        try:
            # The policy client bounds connect and read; the whole call is bounded here.
            with anyio.fail_after(TIMEOUT.total):
                response = await self._client.request(method, self._base + path, json=body)
        except Exception as exc:  # connection, egress refusal, timeout: coded, never silent
            raise MattermostError("mattermost_unreachable") from exc
        if response.status_code == 401:
            raise MattermostError("mattermost_token_invalid", 401)
        if response.status_code >= 400:
            raise MattermostError("mattermost_request_failed", response.status_code)
        return response.json() if response.content else None

    async def me(self) -> BotIdentity:
        if self._bot is None:
            data = await self._call("GET", "/users/me")
            self._bot = BotIdentity(user_id=str(data["id"]), username=str(data["username"]))
        return self._bot

    async def user(self, user_id: str) -> MattermostUser:
        data = await self._call("GET", f"/users/{user_id}")
        return MattermostUser(
            user_id=str(data["id"]),
            username=str(data.get("username", "")),
            email=str(data.get("email") or ""),
            auth_service=str(data.get("auth_service") or ""),
        )

    async def create_post(self, payload: dict[str, Any]) -> str:
        data = await self._call("POST", "/posts", payload)
        return str(data["id"])

    async def typing(self, channel_id: str, parent_id: str) -> None:
        bot = await self.me()
        await self._call(
            "POST",
            f"/users/{bot.user_id}/typing",
            {"channel_id": channel_id, "parent_id": parent_id},
        )

    async def ephemeral(self, user_id: str, channel_id: str, message: str) -> None:
        await self._call(
            "POST",
            "/posts/ephemeral",
            {"user_id": user_id, "post": {"channel_id": channel_id, "message": message}},
        )


class _NoRedirect(connect):
    """A redirect would lead the socket away from the checked address: refused, not followed."""

    def process_redirect(self, exc: Exception) -> Exception | str:
        return exc


def ws_url(server_url: str) -> str:
    base = server_url.rstrip("/")
    scheme, rest = base.split("://", 1)
    return ("wss" if scheme == "https" else "ws") + "://" + rest + WS_PATH


class WebSocketEvents:
    """MattermostEvents over the server's WebSocket with the bot's token.

    `events()` yields each JSON event until the server closes the socket; a refused, failed or
    broken connection is a coded MattermostError (the listener logs it and reconnects)."""

    def __init__(
        self, server_url: str, token: str, settings: Settings, *, resolver=system_resolver
    ):
        self._server_url = server_url
        self._token = token
        self._settings = settings
        self._resolver = resolver

    async def events(self) -> AsyncIterator[dict]:
        try:
            addresses = await check_http_destination(
                self._settings, self._server_url, resolver=self._resolver
            )
        except EgressError as exc:
            raise MattermostError("mattermost_unreachable") from exc
        if not addresses:
            # Only an external host behind EGRESS_PROXY_URL comes back without addresses; the
            # listener does not tunnel a socket through the proxy (docs/kanallar.md).
            raise MattermostError("mattermost_ws_via_proxy")
        target = httpx2.URL(self._server_url)
        port = target.port or (443 if target.scheme == "https" else 80)
        try:
            async with _NoRedirect(
                ws_url(self._server_url),
                additional_headers={"Authorization": f"Bearer {self._token}"},
                proxy=None,
                open_timeout=WS_OPEN_TIMEOUT_S,
                max_size=WS_MAX_MESSAGE,
                host=addresses[0],
                port=port,
            ) as socket:
                async for raw in socket:
                    try:
                        event = json.loads(raw)
                    except (TypeError, ValueError):
                        log.warning("mattermost_event_unreadable bytes=%d", len(raw))
                        continue
                    if isinstance(event, dict):
                        yield event
        except InvalidStatus as exc:
            status = exc.response.status_code
            code = "mattermost_token_invalid" if status == 401 else "mattermost_request_failed"
            raise MattermostError(code, status) from exc
        except (OSError, TimeoutError, WebSocketException) as exc:
            raise MattermostError("mattermost_unreachable") from exc
