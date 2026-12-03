"""Microsoft Teams (15-3, S2 A): a Bot Framework bot; activities in over HTTPS, answers out over
the Bot Connector REST API. llmaas only (Microsoft's cloud; kinds.PROFILES).

In: Teams posts each activity to POST /channels/teams/messages (the one path the TLS proxy's
public listener forwards, deploy/tls/nginx.conf). Nothing in it is trusted before its token is:
`BotAuth.verify` checks the Bot Framework JWT the way Microsoft documents it (RS256 only; the
key from Bot Framework's OpenID metadata and JWKS, fetched through the egress client and only
from login.botframework.com; issuer `https://api.botframework.com`; audience = the channel's
bot app id; expiry and not-before with LEEWAY_S of clock skew; the `serviceurl` claim equal to
the activity's `serviceUrl`; the key endorsed for the activity's channel, `msteams`). An unknown
key id refreshes the keys once (Microsoft rotates them), then the request is refused; keys that
cannot be fetched refuse every request with 503 (fail-closed), never accept one unchecked.

Out: an OAuth client-credentials token from the bot's own Entra tenant (single-tenant bot), then
the Connector at the activity's `serviceUrl`, which must be a Microsoft host (SERVICE_HOSTS; an
SSRF guard on top of EGRESS_ALLOWLIST). The service URL is remembered per channel after a
verified request, so an answer delivered later by the listener knows where to go.

`read_activity` turns an activity into a question (`IncomingPost`), an approval card's submit
(`Pressed`) or nothing. A bot's message (`from.role == "bot"`), our own, another channel than
`msteams`, and a room message that does not mention the bot are no questions.
"""

import html
import json
import logging
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import quote

import anyio
import httpx2
import jwt
from jwt.algorithms import RSAAlgorithm

from ffcore.channels.dialect import ChannelApiError, Pressed, Target
from ffcore.channels.mattermost import IncomingPost
from ffcore.core.config import Settings
from ffcore.core.egress import EgressTimeout, policy_http_client

log = logging.getLogger(__name__)

OPENID_URL = "https://login.botframework.com/v1/.well-known/openidconfiguration"
KEYS_HOST = "login.botframework.com"
ISSUER = "https://api.botframework.com"
CHANNEL_ID = "msteams"
LEEWAY_S = 300  # Microsoft's guidance: five minutes of clock skew
KEYS_TTL_S = 24 * 3600
MISS_REFRESH_EVERY_S = 60  # an unknown key id refreshes the keys at most this often
TOKEN_URL = "https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token"
TOKEN_SCOPE = "https://api.botframework.com/.default"
TOKEN_MARGIN_S = 300
SERVICE_HOSTS = ("smba.trafficmanager.net",)  # the public cloud's Bot Connector (docs: others)
SERVICE_URL_TTL_S = 30 * 24 * 3600
SERVICE_URL_PREFIX = "ffcore:channels:teams:service"
TIMEOUT = EgressTimeout(connect=5.0, read=15.0, total=20.0)


class TeamsError(ChannelApiError):
    """A Bot Connector refusal or failure with its code (`teams_unreachable`,
    `teams_token_invalid`, `teams_request_failed`, `teams_service_url_refused`,
    `teams_service_url_unknown`)."""


class TeamsAuthError(Exception):
    """An inbound request refused before anything in it is used: 401 for the token, 503 when
    the keys cannot be fetched."""

    def __init__(self, code: str, status: int = 401):
        super().__init__(code)
        self.code = code
        self.status = status


@dataclass(frozen=True)
class TeamsMember:
    aad_object_id: str
    email: str
    upn: str
    tenant_id: str


class TeamsApi(Protocol):
    async def send(
        self,
        service_url: str,
        conversation_id: str,
        activity: dict[str, Any],
        reply_to: str | None = None,
    ) -> str: ...

    async def update(
        self, service_url: str, conversation_id: str, activity_id: str, activity: dict[str, Any]
    ) -> None: ...

    async def member(
        self, service_url: str, conversation_id: str, member_id: str
    ) -> TeamsMember: ...


@dataclass
class TeamsCall:
    """What the chat flow talks to for one Teams request: the connector and where to answer.

    From the endpoint: the activity's (verified) service URL, the sender's tenant and the
    conversation. From the listener (a recovered answer): no activity, so `service_url` is None
    and the channel's remembered one is used."""

    api: Any
    service_url: str | None = None
    sender_tenant: str = ""
    conversation_id: str = ""


# --- the inbound token ------------------------------------------------------------------------


def _bearer(header: str | None) -> str:
    if not header or not header.startswith("Bearer ") or not header[7:].strip():
        raise TeamsAuthError("teams_token_missing")
    return header[7:].strip()


def unverified_audience(header: str | None) -> str:
    """The token's audience (the bot's app id), read only to find the channel whose app id the
    token must then be verified against; nothing else is taken from an unverified token."""
    token = _bearer(header)
    try:
        claims = jwt.decode(token, options={"verify_signature": False})
    except jwt.PyJWTError:
        raise TeamsAuthError("teams_token_invalid") from None
    audience = claims.get("aud")
    if not isinstance(audience, str) or not audience:
        raise TeamsAuthError("teams_token_invalid")
    return audience


def _same_url(a: object, b: object) -> bool:
    return (
        isinstance(a, str) and isinstance(b, str) and a.rstrip("/").lower() == b.rstrip("/").lower()
    )


Fetch = Callable[[str], Awaitable[dict]]


def egress_fetch(settings: Settings) -> Fetch:
    async def fetch(url: str) -> dict:
        async with policy_http_client(timeout=TIMEOUT, settings=settings) as client:
            with anyio.fail_after(TIMEOUT.total):
                response = await client.get(url)
            response.raise_for_status()
            return response.json()

    return fetch


class BotAuth:
    """Bot Framework's JWT check; one instance per process keeps the keys (KEYS_TTL_S)."""

    def __init__(self, *, fetch: Fetch | None = None, settings: Settings | None = None, now=None):
        if fetch is None:
            if settings is None:
                raise ValueError("BotAuth needs a fetch or the settings for the egress client")
            fetch = egress_fetch(settings)
        self._fetch = fetch
        self._now = now or time.time
        self._keys: dict[str, dict] = {}
        self._loaded_at: float | None = None
        self._missed_at: float | None = None
        self._lock = anyio.Lock()

    async def _load(self) -> None:
        try:
            metadata = await self._fetch(OPENID_URL)
            jwks_uri = str(metadata["jwks_uri"])
            target = httpx2.URL(jwks_uri)
            if target.scheme != "https" or target.host != KEYS_HOST:
                raise ValueError(f"keys from another host: {target.host}")
            keys = (await self._fetch(jwks_uri))["keys"]
            self._keys = {str(k["kid"]): k for k in keys if isinstance(k, dict) and k.get("kid")}
        except Exception as exc:  # noqa: BLE001 - any failure: no keys, refuse (fail-closed)
            log.error("teams_keys_unavailable error=%s", type(exc).__name__)
            raise TeamsAuthError("teams_keys_unavailable", 503) from exc
        self._loaded_at = self._now()

    async def _key(self, kid: str) -> dict:
        async with self._lock:
            now = self._now()
            if self._loaded_at is None or now - self._loaded_at > KEYS_TTL_S:
                await self._load()
            if kid not in self._keys and (
                self._missed_at is None or now - self._missed_at > MISS_REFRESH_EVERY_S
            ):
                self._missed_at = now
                await self._load()  # Microsoft may have rotated: refresh once, then refuse
            key = self._keys.get(kid)
        if key is None:
            raise TeamsAuthError("teams_key_unknown")
        return key

    async def verify(self, header: str | None, activity: dict, *, audience: str) -> dict:
        token = _bearer(header)
        try:
            head = jwt.get_unverified_header(token)
        except jwt.PyJWTError:
            raise TeamsAuthError("teams_token_invalid") from None
        if head.get("alg") != "RS256" or not head.get("kid"):
            raise TeamsAuthError("teams_token_invalid")
        jwk = await self._key(str(head["kid"]))
        try:
            key = RSAAlgorithm.from_jwk(json.dumps(jwk))
            claims = jwt.decode(
                token,
                key,
                algorithms=["RS256"],
                audience=audience,
                issuer=ISSUER,
                options={
                    "verify_exp": False,
                    "verify_nbf": False,
                    "require": ["exp", "iss", "aud"],
                },
            )
        except (jwt.PyJWTError, ValueError, TypeError):
            raise TeamsAuthError("teams_token_invalid") from None
        now = self._now()
        try:
            expires, not_before = float(claims["exp"]), float(claims.get("nbf", now))
        except (TypeError, ValueError):
            raise TeamsAuthError("teams_token_invalid") from None
        if now > expires + LEEWAY_S or now < not_before - LEEWAY_S:
            raise TeamsAuthError("teams_token_invalid")
        if not _same_url(claims.get("serviceurl"), activity.get("serviceUrl")):
            raise TeamsAuthError("teams_service_url_mismatch")
        if activity.get("channelId", CHANNEL_ID) not in (jwk.get("endorsements") or []):
            raise TeamsAuthError("teams_key_not_endorsed")
        return claims


# --- the outbound connector -------------------------------------------------------------------


def service_url_allowed(url: object) -> bool:
    """A Bot Connector address Teams may give us: https, a Microsoft host, no credentials or
    unusual port (the activity's serviceUrl is where we send the bot's token)."""
    if not isinstance(url, str):
        return False
    try:
        target = httpx2.URL(url)
    except Exception:  # noqa: BLE001 - anything that does not parse is refused
        return False
    return (
        target.scheme == "https"
        and target.host in SERVICE_HOSTS
        and not target.userinfo
        and target.port in (None, 443)
    )


class Connector:
    """TeamsApi over the Bot Connector with the bot's client-credentials token."""

    def __init__(
        self, app_id: str, app_password: str, tenant_id: str, settings: Settings, *, client=None
    ):
        self._app_id, self._password, self._tenant = app_id, app_password, tenant_id
        self._client = client or policy_http_client(timeout=TIMEOUT, settings=settings)
        self._token: tuple[str, float] | None = None

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _request(self, method: str, url: str, **kwargs) -> httpx2.Response:
        try:
            with anyio.fail_after(TIMEOUT.total):
                return await self._client.request(method, url, **kwargs)
        except Exception as exc:  # connection, egress refusal, timeout: coded, never silent
            raise TeamsError("teams_unreachable") from exc

    async def token(self) -> str:
        if self._token is not None and self._token[1] - TOKEN_MARGIN_S > time.monotonic():
            return self._token[0]
        response = await self._request(
            "POST",
            TOKEN_URL.format(tenant=quote(self._tenant, safe="")),
            data={
                "grant_type": "client_credentials",
                "client_id": self._app_id,
                "client_secret": self._password,
                "scope": TOKEN_SCOPE,
            },
        )
        if response.status_code in (400, 401):
            raise TeamsError("teams_token_invalid", response.status_code)
        if response.status_code >= 400:
            raise TeamsError("teams_request_failed", response.status_code)
        data = response.json()
        self._token = (str(data["access_token"]), time.monotonic() + float(data["expires_in"]))
        return self._token[0]

    async def _call(self, method: str, service_url: str, path: str, body=None) -> Any:
        if not service_url_allowed(service_url):
            raise TeamsError("teams_service_url_refused")
        token = await self.token()
        response = await self._request(
            method,
            service_url.rstrip("/") + path,
            json=body,
            headers={"Authorization": f"Bearer {token}"},
        )
        if response.status_code == 401:
            self._token = None
            raise TeamsError("teams_token_invalid", 401)
        if response.status_code >= 400:
            raise TeamsError("teams_request_failed", response.status_code)
        return response.json() if response.content else None

    @staticmethod
    def _conversation(conversation_id: str) -> str:
        return "/v3/conversations/" + quote(conversation_id, safe="")

    async def send(self, service_url, conversation_id, activity, reply_to=None) -> str:
        path = self._conversation(conversation_id) + "/activities"
        if reply_to:
            path += "/" + quote(reply_to, safe="")
        data = await self._call("POST", service_url, path, activity)
        return str((data or {}).get("id") or "")

    async def update(self, service_url, conversation_id, activity_id, activity) -> None:
        path = self._conversation(conversation_id) + "/activities/" + quote(activity_id, safe="")
        await self._call("PUT", service_url, path, activity)

    async def member(self, service_url, conversation_id, member_id) -> TeamsMember:
        path = self._conversation(conversation_id) + "/members/" + quote(member_id, safe="")
        data = await self._call("GET", service_url, path) or {}
        return TeamsMember(
            aad_object_id=str(data.get("aadObjectId") or ""),
            email=str(data.get("email") or ""),
            upn=str(data.get("userPrincipalName") or ""),
            tenant_id=str(data.get("tenantId") or ""),
        )


def _service_key(channel_id) -> str:
    return f"{SERVICE_URL_PREFIX}:{channel_id}"


async def remember_service_url(client, channel_id, service_url: str) -> None:
    """Called only after the request's token was verified and the URL passed the allowlist."""
    await client.set(_service_key(channel_id), service_url, ex=SERVICE_URL_TTL_S)


async def service_url_of(client, channel_id) -> str:
    raw = await client.get(_service_key(channel_id))
    if raw is None:
        raise TeamsError("teams_service_url_unknown")
    return raw.decode() if isinstance(raw, bytes) else str(raw)


# --- reading activities -----------------------------------------------------------------------

_AT = re.compile(r"</?at>", re.IGNORECASE)


def read_activity(activity: dict, app_id: str) -> IncomingPost | Pressed | None:
    """A Teams activity as a question, an approval card's submit, or nothing for us."""
    if activity.get("type") != "message" or activity.get("channelId") != CHANNEL_ID:
        return None
    sender = activity.get("from") or {}
    recipient = activity.get("recipient") or {}
    bot_ids = {f"28:{app_id}", str(recipient.get("id") or "")}
    if sender.get("role") == "bot" or str(sender.get("id") or "") in bot_ids:
        log.info("channel_post_ignored code=channel_post_from_bot post=%s", activity.get("id"))
        return None
    conversation = activity.get("conversation") or {}
    conversation_id = str(conversation.get("id") or "")
    if not conversation_id:
        return None
    user_id = str(sender.get("aadObjectId") or "")
    value = activity.get("value")
    if isinstance(value, dict) and "ffcore_action" in value:
        context = value.get("ffcore_action")
        return Pressed(
            user_id=user_id,
            context=context if isinstance(context, dict) else {},
            channel_id=conversation_id,
            thread_id=conversation_id,
            message_ref=str(activity.get("replyToId") or ""),
            user_name=str(sender.get("name") or ""),
        )
    text = str(activity.get("text") or "")
    direct = conversation.get("conversationType") == "personal"
    mentioned = False
    for entity in activity.get("entities") or []:
        if (
            isinstance(entity, dict)
            and entity.get("type") == "mention"
            and str((entity.get("mentioned") or {}).get("id") or "") in bot_ids
        ):
            mentioned = True
            if entity.get("text"):
                text = text.replace(str(entity["text"]), " ")
    if not direct and not mentioned:
        return None  # a room message for someone else
    text = " ".join(html.unescape(_AT.sub("", text)).split())
    if not text:
        return None
    return IncomingPost(
        post_id=str(activity.get("id") or ""),
        user_id=user_id,
        channel_id=conversation_id,
        thread_id=conversation_id,
        text=text,
        direct=direct,
    )


__all__ = [
    "BotAuth",
    "Connector",
    "ISSUER",
    "OPENID_URL",
    "Target",
    "TeamsAuthError",
    "TeamsCall",
    "TeamsError",
    "TeamsMember",
    "read_activity",
    "remember_service_url",
    "service_url_allowed",
    "service_url_of",
    "unverified_audience",
]
