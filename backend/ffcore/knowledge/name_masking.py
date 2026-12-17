"""`INGEST_NAME_MASKING` (325, KARARLAR 2026-12-17, K-106-0060): the same value in every service.

The backend (`ingest-raw`, the sources API's `effective_text_filter`) and the ingest worker
(registration and silver of data-source items, uploads, reindex) apply the setting. The sync
worker applies nothing: it reads the value and publishes it, so a different one in its
environment shows. Each says it at start-up (a warning when names are not masked) and publishes
it in one Redis hash, `service -> true|false`. `/readyz` and the start of every ingest job and
`ingest-raw` compare the hash with their own value: a difference is
`ingest_name_masking_mismatch`, logged as an error and a failed readiness check, never silent.
Where this process would let names in that another service masks (this `false`, another
`true`), the work stops before it starts (`guard`); the other way it is logged only.
"""

import logging

from ffcore.core.config import Settings

KEY = "ffcore:ingest_name_masking"
CODE = "ingest_name_masking_mismatch"
OFF_CODE = "ingest_name_masking_off"  # K-106-0071: the start-up warning when names are not masked
log = logging.getLogger("ffcore.knowledge.name_masking")


def value(settings: Settings) -> str:
    return "true" if settings.ingest_name_masking else "false"


def announce(settings: Settings, service: str) -> None:
    if settings.ingest_name_masking:
        log.info("ingest_name_masking=true service=%s: pii_ner masks person names", service)
    else:
        log.warning(
            "%s ingest_name_masking=false service=%s: pii_ner is applied as pii_regex (identifiers "
            "masked, person names not looked for); INGEST_NAME_MASKING",
            OFF_CODE,
            service,
        )


def mismatch(values: dict[str, str]) -> str | None:
    """`service=value, ...` when the services differ, else None."""
    if len(set(values.values())) <= 1:
        return None
    return describe(values)


def describe(values: dict[str, str]) -> str:
    return ", ".join(f"{k}={v}" for k, v in sorted(values.items()))


def _client(settings: Settings):
    import redis.asyncio as aioredis

    return aioredis.from_url(
        settings.redis_url.get_secret_value(), socket_connect_timeout=5, socket_timeout=5
    )


async def publish(settings: Settings, service: str) -> None:
    client = _client(settings)
    try:
        await client.hset(KEY, service, value(settings))
    finally:
        await client.aclose()


async def published(settings: Settings, redis=None) -> dict[str, str]:
    """The hash; read on `redis` (an arq job's own connection) when given, else a new client."""
    if redis is not None:
        raw = await redis.hgetall(KEY)
    else:
        client = _client(settings)
        try:
            raw = await client.hgetall(KEY)
        finally:
            await client.aclose()
    return {k.decode(): v.decode() for k, v in raw.items()}


class NamesWouldEnter(Exception):
    """This process does not mask names while another service does (R-325-0001 MINOR-1)."""

    code = CODE

    def __init__(self, detail: str) -> None:
        super().__init__(f"{CODE}: {detail}")
        self.detail = detail


async def _compare(settings: Settings, service: str, redis=None) -> dict[str, str] | None:
    """The published values with this process's own (None when they cannot be read); a
    difference is logged with the code. A job passes its arq connection (`ctx["redis"]`)."""
    if redis is None and settings.redis_url is None:
        return None
    try:
        values = {**await published(settings, redis), service: value(settings)}
    except Exception as exc:  # noqa: BLE001 - said with its type; readiness reports Redis
        log.error("%s check failed service=%s error=%s", CODE, service, type(exc).__name__)
        return None
    detail = mismatch(values)
    if detail is not None:
        log.error("%s service=%s: %s (set the same value in all three)", CODE, service, detail)
    return values


async def warn_if_mismatch(settings: Settings, service: str, redis=None) -> str | None:
    """Logged with the code when the values differ; the detail, else None."""
    values = await _compare(settings, service, redis)
    return None if values is None else mismatch(values)


async def guard(settings: Settings, service: str, redis=None) -> None:
    """`warn_if_mismatch`, and `NamesWouldEnter` when this process is `false` while another
    service says `true`: names would enter unmasked where the installation masks them. The
    other way (this `true`) masks more than asked and is only logged."""
    values = await _compare(settings, service, redis)
    if values is not None and not settings.ingest_name_masking and "true" in values.values():
        raise NamesWouldEnter(describe(values))


async def start(settings: Settings, service: str) -> None:
    """At start-up: say the value, publish it, compare with the others."""
    announce(settings, service)
    if settings.redis_url is None:
        return
    try:
        await publish(settings, service)
    except Exception as exc:  # noqa: BLE001 - said with its type; readiness reports Redis
        log.error(
            "ingest_name_masking_unpublished service=%s error=%s", service, type(exc).__name__
        )
        return
    await warn_if_mismatch(settings, service)
