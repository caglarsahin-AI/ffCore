"""What is installed (10-7): the vector store in use, running and tested versions, the models,
and the converter settings (FOLLOWUP-337).

Read only, but for the converter's thread count (FOLLOWUP-339, core.installation_settings).
Every service is asked at the same time and each has READ_TIMEOUT_S, so a service that
does not answer costs its own line, never the page. A version that cannot be read is `unknown`
with a reason; the reason is a code, because an error text may carry an address. A version other
than the tested one is information for the administrator and no readiness failure.
"""

import asyncio
import logging
import os
import re
from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy import func, select, text

from ffcore.core import db
from ffcore.core.config import Settings
from ffcore.core.egress import (
    EgressDenied,
    EgressTimeout,
    EgressTimeoutError,
    SafeOutboundClient,
)
from ffcore.core.installation_schemas import (
    Component,
    ComponentVersion,
    ConversionSettings,
    InstallationOut,
    InstalledModel,
    InstalledModels,
    VectorStoreState,
    VersionReason,
)
from ffcore.core.installation_settings import CONVERT_THREADS_MAX, INVALID, Threads, applied
from ffcore.models.sources import DataSource

log = logging.getLogger("ffcore.installation")

READ_TIMEOUT_S = 3.0
# The versions in deploy/docker-compose.yml, as each server reports itself; the test
# test_10_7_tested_versions_are_the_compose_versions keeps the two equal. Postgres: the image tag
# names the major version only.
TESTED_VERSIONS: dict[str, str] = {
    "postgres": "16",
    "pgvector": "0.8.1",
    "redis": "7.4.6",
    "qdrant": "1.11.3",
    "litellm": "1.80.0",
    "langfuse": "3.120.0",
}
_VERSION = re.compile(r"\d[0-9A-Za-z.+_-]{0,63}")

Probe = Callable[[], Awaitable[Any]]


class ServiceErrorStatus(Exception):
    """The service answered, but not with 200 (e.g. 401 for a wrong key, 503): said with its
    status, never as "answered without a version" (R-107-0001 m-1)."""

    def __init__(self, status_code: int):
        super().__init__(status_code)
        self.status_code = status_code


def _clean(value: object) -> str | None:
    """A version and nothing else: whatever a server sends is shown to people."""
    if not isinstance(value, str):
        return None
    value = value.removeprefix("v")
    return value if _VERSION.fullmatch(value) else None


def version_row(component: Component, running: str, *, tested: str | None) -> ComponentVersion:
    running = running.removeprefix("v")
    if tested is None:
        state = "reported"
    else:
        # "16" is tested: every 16.x is the tested version.
        same = running == tested or running.startswith(f"{tested}.")
        state = "same" if same else "different"
    return ComponentVersion(
        component=component, running=running, tested=tested, state=state, reason=None
    )


def _unknown(
    component: Component, reason: VersionReason, status_code: int | None = None
) -> ComponentVersion:
    return ComponentVersion(
        component=component,
        running=None,
        tested=TESTED_VERSIONS.get(component),
        state="unknown",
        reason=reason,
        status_code=status_code,
    )


async def read_version(component: Component, probe: Probe | None) -> ComponentVersion:
    """One line of the list. `probe` None: the service is not configured."""
    if probe is None:
        return _unknown(component, "not_configured")
    reason: VersionReason
    try:
        running = _clean(await asyncio.wait_for(probe(), READ_TIMEOUT_S))
    except (TimeoutError, EgressTimeoutError):
        reason = "timeout"
    except EgressDenied:
        reason = "refused"
    except ServiceErrorStatus as exc:
        return _unknown(component, "error_status", exc.status_code)
    except Exception as exc:  # noqa: BLE001 - said on the page as `unreachable`, type logged
        log.warning("version of %s could not be read: %s", component, type(exc).__name__)
        reason = "unreachable"
    else:
        if running is not None:
            return version_row(component, running, tested=TESTED_VERSIONS.get(component))
        reason = "version_not_reported"
    return _unknown(component, reason)


async def _get_json(url: str, settings: Settings, headers: dict[str, str] | None = None) -> dict:
    limit = READ_TIMEOUT_S
    timeout = EgressTimeout(connect=limit, read=limit, total=limit)
    async with SafeOutboundClient(timeout=timeout, settings=settings) as client:
        response = await client.request("GET", url, headers=headers or {})
    if response.status_code != 200:
        raise ServiceErrorStatus(response.status_code)
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


async def _scalar(statement: str) -> str | None:
    async with db.session_scope() as session:
        return await session.scalar(text(statement))


async def _postgres() -> str | None:
    # "16.10 (Debian 16.10-1.pgdg12+1)"
    return ((await _scalar("SHOW server_version")) or "").split(" ")[0]


async def _pgvector() -> str | None:
    return await _scalar("SELECT extversion FROM pg_extension WHERE extname = 'vector'")


def _qdrant(settings: Settings) -> Probe | None:
    if not settings.qdrant_url:
        return None
    key = settings.qdrant_api_key
    headers = {"api-key": key.get_secret_value()} if key else {}

    async def probe() -> Any:
        base = settings.qdrant_url.rstrip("/")
        return (await _get_json(f"{base}/", settings, headers)).get("version")

    return probe


def _redis(settings: Settings) -> Probe | None:
    if settings.redis_url is None:
        return None

    async def probe() -> Any:
        import redis.asyncio as aioredis

        client = aioredis.from_url(settings.redis_url.get_secret_value())
        try:
            return (await client.info("server")).get("redis_version")
        finally:
            await client.aclose()

    return probe


def _http(base: str | None, path: str, field: str, settings: Settings) -> Probe | None:
    if not base:
        return None

    async def probe() -> Any:
        return (await _get_json(f"{base.rstrip('/')}{path}", settings)).get(field)

    return probe


def _ffcore(settings: Settings) -> Probe | None:
    if not settings.ffcore_version:
        return None

    async def probe() -> Any:
        return settings.ffcore_version

    return probe


async def vector_store_state(settings: Settings) -> VectorStoreState:
    """Does the installation's store answer? Also the project readiness check `vector_provider`."""
    from ffcore.knowledge.jobs import get_vector_store
    from ffcore.knowledge.vectorstore.base import VectorStoreError

    code: str | None = None
    try:
        store = get_vector_store(settings)
        if store.name == "qdrant":
            await asyncio.wait_for(store._call("GET", "/collections"), READ_TIMEOUT_S)
        elif await asyncio.wait_for(_pgvector(), READ_TIMEOUT_S) is None:
            code = "vector_store_unavailable"
    except VectorStoreError as exc:
        code = exc.code
    except Exception as exc:  # noqa: BLE001 - said as unavailable, type logged
        log.warning("vector store did not answer: %s", type(exc).__name__)
        code = "vector_store_unavailable"
    return VectorStoreState(backend=settings.vector_backend, ok=code is None, code=code)


def models_out(settings: Settings) -> InstalledModels:
    from ffcore.knowledge.models import REVISIONS

    def installed(name: str) -> InstalledModel:
        return InstalledModel(name=name, revision=REVISIONS.get(name))

    ner = None
    if settings.ner_model:
        ner = InstalledModel(name=settings.ner_model, revision=settings.ner_revision or None)
    return InstalledModels(
        embedding=installed(settings.embed_model),
        rerank=installed(settings.rerank_model),
        ner=ner,
        stand_ins=settings.fake_embed,
    )


def cores() -> int:
    """The cores this process may run on (a container's cpuset included); information only."""
    if hasattr(os, "sched_getaffinity"):
        return len(os.sched_getaffinity(0))
    return os.cpu_count() or 1


async def widest_parallel_documents() -> int:
    """320b (K-106-0097): the ingest worker converts at most this many documents at once, the
    largest `parallel_documents` of the active, undeleted data sources; 1 without any."""
    async with db.session_scope() as session:
        widest = await session.scalar(
            select(func.max(DataSource.parallel_documents)).where(
                DataSource.deleted_at.is_(None), DataSource.status == "active"
            )
        )
    return widest or 1


def conversion_out(
    settings: Settings,
    *,
    cores: int,
    parallel_documents: int = 1,
    threads: Threads | None = None,
) -> ConversionSettings:
    """`threads`: the value in effect (FOLLOWUP-339); None is the environment's.
    `parallel_documents` (320b): the widest active source; 1 without any."""
    if threads is None:
        threads = Threads(settings.convert_threads, "environment", settings.convert_threads)
    settings = applied(settings, threads)
    total = parallel_documents * settings.convert_threads
    return ConversionSettings(
        threads=settings.convert_threads,
        threads_source=threads.source,
        threads_stored=threads.stored,
        threads_error=INVALID if threads.source == "invalid" else None,
        threads_environment=threads.environment,
        threads_max=CONVERT_THREADS_MAX,
        cpu_limit_seconds=settings.convert_cpu_limit_effective,
        cpu_limit_source=settings.convert_cpu_limit_source,
        layout_timeout_seconds=settings.convert_layout_timeout_seconds,
        timeout_seconds=settings.convert_timeout_seconds,
        parallel_documents=parallel_documents,
        threads_total=total,
        cores=cores,
        over_cores=total > cores,
    )


async def read_installation(settings: Settings, threads: Threads | None = None) -> InstallationOut:
    store: tuple[Component, Probe | None] = (
        ("qdrant", _qdrant(settings))
        if settings.vector_backend == "qdrant"
        else ("pgvector", _pgvector)
    )
    probes: list[tuple[Component, Probe | None]] = [
        ("ffcore", _ffcore(settings)),
        ("postgres", _postgres),
        store,
        ("redis", _redis(settings)),
        ("litellm", _http(settings.litellm_url, "/health/readiness", "litellm_version", settings)),
        ("langfuse", _http(settings.langfuse_host, "/api/public/health", "version", settings)),
    ]
    state, *components = await asyncio.gather(
        vector_store_state(settings), *(read_version(name, probe) for name, probe in probes)
    )
    return InstallationOut(
        vector_store=state,
        components=components,
        models=models_out(settings),
        conversion=conversion_out(
            settings,
            cores=cores(),
            parallel_documents=await widest_parallel_documents(),
            threads=threads,
        ),
    )
