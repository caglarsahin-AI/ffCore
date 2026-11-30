"""Channel rules shared by the routes: the signing key, identity rows, rate limits, replay.

Redis carries the per-minute counters and the intranet token's one-time `jti`. Redis down is
503 `channel_backend_unavailable` (K-15-0003 b): never an unchecked token, never an unbounded
channel. No raw e-mail is kept (K-15-0003 d): HMAC values under SECRET_KEY and a masked hint.
"""

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime

import redis.asyncio as aioredis
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ffcore.core.config import Settings
from ffcore.core.errors import ApiError
from ffcore.core.secrets import decrypt_json, encrypt_json
from ffcore.models.agents import Agent
from ffcore.models.channels import ChannelBinding, ChannelIdentity, ChannelRow

WINDOW_S = 60
_PREFIX = "ffcore:channels"


def new_signing_key() -> str:
    return secrets.token_urlsafe(32)


def seal_key(key: str, settings: Settings) -> bytes:
    return encrypt_json({"signing_key": key}, settings)


def seal_secret(secret: dict, settings: Settings) -> bytes:
    """15-2: a chat channel keeps more than its key (Mattermost: the bot token too)."""
    if not secret.get("signing_key"):
        raise ValueError("a channel secret carries its signing key")
    return encrypt_json(secret, settings)


def channel_secret(channel: ChannelRow, settings: Settings) -> dict:
    if channel.secret_encrypted is None:
        raise ApiError(500, "api_error", "channel_key_missing", "This channel has no signing key.")
    return decrypt_json(channel.secret_encrypted, settings)


def signing_key(channel: ChannelRow, settings: Settings) -> str:
    if channel.secret_encrypted is None:
        raise ApiError(500, "api_error", "channel_key_missing", "This channel has no signing key.")
    return decrypt_json(channel.secret_encrypted, settings)["signing_key"]


def _hmac(value: str, settings: Settings, label: str) -> str:
    key = settings.secret_key.get_secret_value().encode()
    return hmac.new(key, f"{label}:{value}".encode(), hashlib.sha256).hexdigest()


def email_hash(email: str, settings: Settings) -> str:
    return _hmac(email.strip().lower(), settings, "email")


def external_user_id(sub: str | None, email: str, settings: Settings) -> str:
    return "h:" + _hmac(sub if sub else email.strip().lower(), settings, "sub" if sub else "email")


def email_hint(email: str) -> str:
    local, _, domain = email.strip().lower().partition("@")
    return f"{local[:1]}***@{domain}"


def backend_unavailable() -> ApiError:
    return ApiError(
        503,
        "api_error",
        "channel_backend_unavailable",
        "The channel service cannot check this request now; try again shortly.",
    )


def rate_limited() -> ApiError:
    return ApiError(
        429, "rate_limit_error", "channel_rate_limited", "Too many requests; try again shortly."
    )


def redis_client(settings: Settings):
    if settings.redis_url is None:
        raise backend_unavailable()
    return aioredis.from_url(settings.redis_url.get_secret_value())


async def count_hit(settings: Settings, bucket: str, limit: int, *, redis=None) -> bool:
    """One request in this minute's bucket; False when the limit is passed. Redis down: 503."""
    client = redis or redis_client(settings)
    key = f"{_PREFIX}:rate:{bucket}:{int(datetime.now(UTC).timestamp()) // WINDOW_S}"
    try:
        async with client.pipeline(transaction=True) as pipe:
            count, _ = await pipe.incr(key).expire(key, WINDOW_S * 2).execute()
    except Exception:  # noqa: BLE001 - fail closed: no counter, no request
        raise backend_unavailable() from None
    finally:
        if redis is None:
            await client.aclose()
    return int(count) <= limit


async def claim_jti(settings: Settings, channel_id: str, jti: str, ttl_s: int, *, redis=None):
    """True the first time; the key lives as long as the token could still be accepted
    (TTL = exp + skew - now, K-15-0003 b). Redis down: 503."""
    client = redis or redis_client(settings)
    digest = hashlib.sha256(jti.encode()).hexdigest()
    try:
        fresh = await client.set(f"{_PREFIX}:jti:{channel_id}:{digest}", "1", nx=True, ex=ttl_s)
    except Exception:  # noqa: BLE001 - fail closed: a replay cannot be ruled out
        raise backend_unavailable() from None
    finally:
        if redis is None:
            await client.aclose()
    return bool(fresh)


async def default_agent(session: AsyncSession, channel_id: uuid.UUID) -> Agent | None:
    return await session.scalar(
        select(Agent)
        .join(ChannelBinding, ChannelBinding.agent_id == Agent.id)
        .where(
            ChannelBinding.channel_id == channel_id,
            ChannelBinding.scope == "default",
            Agent.deleted_at.is_(None),
        )
    )


async def record_identity(
    session: AsyncSession,
    channel: ChannelRow,
    *,
    sub: str | None,
    email: str,
    user_id: uuid.UUID | None,
    refusal: str | None,
    settings: Settings,
) -> None:
    """Upsert the channel user; matched = a platform user behind a signed token."""
    now = datetime.now(UTC)
    values = {
        "id": uuid.uuid4(),
        "channel_id": channel.id,
        "external_user_id": external_user_id(sub, email, settings),
        "email_hash": email_hash(email, settings),
        "email_hint": email_hint(email),
        "user_id": user_id,
        "verified_at": now if user_id is not None and refusal is None else None,
        "last_seen_at": now,
        "last_refusal": refusal,
    }
    statement = insert(ChannelIdentity).values(**values)
    update = {
        k: statement.excluded[k]
        for k in ("email_hash", "email_hint", "user_id", "last_seen_at", "last_refusal")
    }
    if values["verified_at"] is not None:
        update["verified_at"] = statement.excluded.verified_at
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=["channel_id", "external_user_id"], set_=update
        )
    )


async def record_refusal(
    action: str,
    *,
    channel_id: str | None,
    project_id: str | None,
    actor_id: str = "anonymous",
    actor_type: str = "system",
    after: dict | None = None,
    request_id: str | None = None,
    ip: str | None = None,
    outcome: str = "denied",
) -> None:
    """Every refusal on a channel path is an audit row (fail-loud, ARCH-06); no e-mail in it."""
    from ffcore.core.audit import AuditEntry, write_event_detached

    await write_event_detached(
        AuditEntry(
            action=action,
            resource_type="channel",
            outcome=outcome,
            actor_type=actor_type,
            actor_id=actor_id,
            project_id=project_id,
            resource_id=channel_id,
            after=after,
            request_id=request_id,
            ip=ip,
        )
    )
