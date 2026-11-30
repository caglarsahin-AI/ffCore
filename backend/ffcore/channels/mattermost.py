"""Mattermost (15-2, S1 A): a bot account; messages in over the WebSocket, answers out over REST v4.

The bot receives direct messages and `@bot` mentions in rooms (`posted` events); an answer goes
into the post's thread (`root_id`), so a thread is one platform conversation (channel_threads).
The kurum's Mattermost is an internal host: REST calls go through the egress policy client
(`core/egress.py`, ALLOWED_INTERNAL_HOSTS), never a library's own HTTP stack.

`MattermostApi` is what the flow needs from the server. `RestApi` implements it with httpx2 (a
current dependency). The WebSocket side (`events()`) waits for the user's choice of client (S2,
C class): until then it is an interface only, and the tests drive it with an in-memory fake.
"""

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, Protocol

import anyio

from ffcore.core.config import Settings
from ffcore.core.egress import EgressTimeout, policy_http_client

API = "/api/v4"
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
