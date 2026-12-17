import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from ffcore.api import api_router, channel_teams, facade, internal, memories
from ffcore.api.upload_limit import UploadSizeLimit
from ffcore.channels.resolver import widget_session_resolver
from ffcore.core.audit import ensure_audit_partitions
from ffcore.core.auth import register_credential_resolver
from ffcore.core.config import get_settings, warn_removed_settings
from ffcore.core.errors import install_error_handlers
from ffcore.core.logging import AccessLogMiddleware, configure_logging
from ffcore.core.proxies import TrustedProxyHeaders
from ffcore.core.readiness import router as readiness_router
from ffcore.core.readiness import warmup
from ffcore.core.session import session_resolver
from ffcore.core.tracing import init_tracing, shutdown_tracing
from ffcore.knowledge.embed import apply_model_threads, probe_dimension
from ffcore.services import catalog_events
from ffcore.services.keys import api_key_resolver
from ffcore.services.litellm_reconcile import background_scheduler
from ffcore.services.mcp_publish import app as published_mcp
from ffcore.services.providers import register_embedding_probe

log = logging.getLogger("ffcore.main")

# Console sessions (03a); resolve_actor stays the single verification point (C2).
register_credential_resolver(session_resolver)
# API keys (03c): `Bearer ffk_...`, after the service token and the session cookie.
register_credential_resolver(api_key_resolver)
# 15: widget sessions (`Bearer`, POST /auth/exchange), limited to their channel's chat.
register_credential_resolver(widget_session_resolver)
# 04a: the in-process embedding model measures its own dimension for 03a's model registration.
register_embedding_probe("local_flagembedding", probe_dimension)


@asynccontextmanager
async def lifespan(app: FastAPI):
    def settings():
        # The request dependency, so an override (tests) applies to the background run too.
        return app.dependency_overrides.get(get_settings, get_settings)()

    # 02: one log configuration, secrets scrubbed, third-party HTTP loggers quiet (FOLLOWUP-49).
    configure_logging(settings())
    warn_removed_settings()
    # K-106-0066: before any model loads; the number in effect goes to the log.
    apply_model_threads(settings())
    # 325: INGEST_NAME_MASKING said and published; the workers must have the same value.
    from ffcore.knowledge import name_masking

    await name_masking.start(settings(), "api")
    # 08 tam 1b: GUARDRAIL_EGRESS_NER=true without a NER model or its weights stops the start-up.
    from ffcore.guardrails.settings import (
        check_egress_ner,
        check_ner_weights,
        get_guardrail_settings,
    )

    check_egress_ner(get_guardrail_settings(), settings())
    check_ner_weights(get_guardrail_settings(), settings())
    # 02: Langfuse client; a half or non-internal configuration stops the start-up here.
    app.state.langfuse = init_tracing(settings())
    # The schema comes from the migrate service; this only adds missing monthly partitions.
    await ensure_audit_partitions(2)

    # 01: LiteLLM's models follow the tables. One reconcile at start and one after each catalog
    # change, in the background; a failure is logged and retried, start-up goes on (S4).

    scheduler = None
    if settings().litellm_url:
        scheduler = background_scheduler(settings)
        catalog_events.subscribe(scheduler.on_change)
        scheduler.on_change()
    else:
        log.error("litellm_not_configured LITELLM_URL is not set; model calls will fail")
    app.state.litellm_scheduler = scheduler
    # 04a: models load in the background; /readyz answers 503 "warming" until they are in.
    warming = asyncio.create_task(warmup(settings()))
    yield
    warming.cancel()
    if scheduler is not None:
        catalog_events.unsubscribe(scheduler.on_change)
        # FOLLOWUP-90: a reconcile cut short must not leave its transaction open.
        await scheduler.stop()
    shutdown_tracing()  # flushes what is still buffered


app = FastAPI(title="FFCore", lifespan=lifespan)
install_error_handlers(app)
# 04a: upload size checked before the multipart body is parsed (review r1 MAJOR-5).
app.add_middleware(UploadSizeLimit)
# 02 r1: the access line, outermost (method, path, status, duration; no query string).
app.add_middleware(AccessLogMiddleware)
# FOLLOWUP-252: the client's address from a trusted proxy's X-Forwarded-For, outermost.
app.add_middleware(
    TrustedProxyHeaders,
    settings=lambda: app.dependency_overrides.get(get_settings, get_settings)(),
)
app.include_router(api_router)
app.include_router(internal.router)
# 06b: the OpenAI-compatible facade at /v1 (C11), outside /api/v1 like OpenAI's own paths.
app.include_router(facade.router)
app.include_router(internal.facade_router)
# 14: the worker's memory recall and extraction writes (service account only).
app.include_router(memories.internal_router)
app.include_router(readiness_router)
# 15-3: Microsoft Teams calls the bot here, outside /api/v1 (the TLS proxy's one public path).
app.include_router(channel_teams.router)
# 05b: published MCP servers at /mcp/{key}/, the second external surface (PLAN 5 R1.2, C14).
app.mount("/mcp", published_mcp)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}
