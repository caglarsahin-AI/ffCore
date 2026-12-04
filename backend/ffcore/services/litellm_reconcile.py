"""Reconciler: the `providers` and `models` tables are the only source of LiteLLM's model list
(P1, R1.4, C1). `make render-litellm` and every catalog change run it; there is no config file
model_list and no restart.

The desired state is computed from the tables, compared with LiteLLM's `/model/info`, and the
difference applied with `/model/new|update|delete`. Each deployment carries `model_info.id` =
`models.id` (the client recognises fallbacks by it, U3) and `ffcore_hash`, a digest of the
desired parameters including the decrypted key, because `/model/info` never returns the key
(U2). A row that cannot be written is not skipped silently: it is reported as a problem with a
code and logged. LiteLLM's `/config/update` is never called; it stores the master key in plain
text (K-01-0004).
"""

import asyncio
import hashlib
import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

import httpx2
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ffcore.core.config import Settings
from ffcore.core.egress import (
    EgressDenied,
    EgressError,
    EgressPolicy,
    EgressTimeout,
    SafeOutboundClient,
    is_platform_target,
)
from ffcore.core.secrets import decrypt_json
from ffcore.models.catalog import Model, Provider, ProviderProject, litellm_name
from ffcore.models.identity import Project
from ffcore.services.catalog_events import CatalogChanged
from ffcore.services.litellm_client import (
    LiteLLMError,
    LiteLLMNotConfigured,
    LiteLLMSettings,
    litellm_settings,
    safe_error,
)

log = logging.getLogger("ffcore.litellm_reconcile")

ADMIN_TIMEOUT = EgressTimeout(connect=5, read=30, total=60)
NUM_RETRIES = 2

# Driver -> (LiteLLM model prefix, upstream base URL used for the egress check and api_base).
_PUBLIC_BASE = {
    "anthropic": "https://api.anthropic.com",
    "openai": "https://api.openai.com/v1",
}


class ReconcileProblem(Exception):
    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class DesiredModel:
    name: str
    litellm_params: dict[str, Any] = field(repr=False)
    model_info: dict[str, Any]

    @property
    def id(self) -> str:
        return self.model_info["id"]


@dataclass
class ReconcileReport:
    created: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    deleted: list[str] = field(default_factory=list)
    problems: list[dict[str, str]] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return bool(self.created or self.updated or self.deleted)


def _upstream(driver: str, config: dict[str, str], model_id: str) -> tuple[str, dict[str, Any]]:
    """LiteLLM params that locate the model, without retries, timeouts or policy."""
    if driver in ("anthropic", "openai"):
        base = (config.get("base_url") or _PUBLIC_BASE[driver]).rstrip("/")
        params = {"model": f"{driver}/{model_id}", "api_key": config["api_key"]}
        if config.get("base_url"):
            params["api_base"] = base
        return base, params
    if driver == "azure_openai":
        base = config["api_base"].rstrip("/")
        return base, {
            "model": f"azure/{model_id}",
            "api_key": config["api_key"],
            "api_base": base,
            "api_version": config["api_version"],
        }
    if driver == "bedrock":
        region = config["region"]
        return f"https://bedrock-runtime.{region}.amazonaws.com", {
            "model": f"bedrock/{model_id}",
            "aws_access_key_id": config["aws_access_key_id"],
            "aws_secret_access_key": config["aws_secret_access_key"],
            "aws_region_name": region,
        }
    if driver == "openai_compatible":
        base = config["base_url"].rstrip("/")
        params = {"model": f"openai/{model_id}", "api_base": base}
        # LiteLLM's openai client needs some key; a keyless server ignores it.
        params["api_key"] = config.get("api_key") or "none"
        return base, params
    if driver == "ollama":
        # Ollama's OpenAI endpoint: the one that reads reasoning_effort (D6, PayCore llm.py).
        base = config["base_url"].rstrip("/") + "/v1"
        return base, {"model": f"openai/{model_id}", "api_base": base, "api_key": "ollama"}
    if driver == "vllm":
        base = config["base_url"].rstrip("/") + "/v1"
        params = {"model": f"hosted_vllm/{model_id}", "api_base": base}
        if config.get("api_key"):
            params["api_key"] = config["api_key"]
        return base, params
    raise ReconcileProblem("driver_not_servable", f"driver {driver} does not serve chat models")


def _per_token(pricing: dict[str, Any], key: str) -> float | None:
    value = pricing.get(key)
    return None if value is None else float(value) / 1_000_000


def desired_model(project_key: str, model: Any, provider: Any, settings: Settings) -> DesiredModel:
    """One `models` row (with its provider and decrypted config) as a LiteLLM deployment."""
    if model.upstream_api != "chat":
        raise ReconcileProblem(
            "upstream_api_unsupported", f"upstream_api={model.upstream_api} is not wired yet"
        )
    policy = model.request_policy or {}
    if policy.get("forward_unknown_params"):
        raise ReconcileProblem(
            "forward_unknown_params_unsupported",
            "LiteLLM has no per-model switch for forwarding unknown parameters",
        )
    base, params = _upstream(provider.driver, provider.config, model.model_id)
    if is_platform_target(base, settings):
        # FOLLOWUP-194: LiteLLM would call the backend in the provider's name (a row saved
        # before the rule, or written around the API).
        raise ReconcileProblem("endpoint_is_platform", "upstream is the FFCore backend")
    try:
        EgressPolicy(settings).check_url(httpx2.URL(base))
    except EgressDenied as exc:
        raise ReconcileProblem(exc.code, f"upstream {exc.origin} refused") from None

    params["timeout"] = settings.llm_call_timeout_s
    params["num_retries"] = NUM_RETRIES
    if policy.get("drop_unsupported_params"):
        params["drop_params"] = True
    if policy.get("reject_params"):
        params["additional_drop_params"] = list(policy["reject_params"])
    if policy.get("extra_body"):
        # Through extra_body, not as a direct parameter: LiteLLM validates direct parameters
        # per model and refuses reasoning_effort for unknown ones (measured, v1.80.0).
        params["extra_body"] = dict(policy["extra_body"])
    limits = model.limits or {}
    for key in ("temperature", "max_tokens"):
        if limits.get(key) is not None:
            params[key] = limits[key]

    pricing = model.pricing or {}
    # LiteLLM computes the response cost only from these in litellm_params (measured, 02 M3);
    # in model_info alone they were shown but never used, and every cost read 0.
    for key, column in (
        ("input_cost_per_token", "input_per_1m"),
        ("output_cost_per_token", "output_per_1m"),
        ("cache_read_input_token_cost", "cached_per_1m"),
    ):
        value = _per_token(pricing, column)
        if value is not None:
            params[key] = value

    caps = model.capabilities or {}
    info: dict[str, Any] = {
        "id": str(model.id),
        "ffcore_managed": True,
        "ffcore_model_key": model.key,
        "supports_function_calling": bool(caps.get("tool_calls")),
        "supports_reasoning": bool(caps.get("reasoning")),
        "supports_response_schema": bool(caps.get("structured_outputs")),
        "supports_vision": "image" in (model.input_types or []),
        "max_input_tokens": limits.get("context_window"),
        "max_output_tokens": limits.get("max_output"),
        "input_cost_per_token": _per_token(pricing, "input_per_1m"),
        "output_cost_per_token": _per_token(pricing, "output_per_1m"),
        "cache_read_input_token_cost": _per_token(pricing, "cached_per_1m"),
    }
    info = {k: v for k, v in info.items() if v is not None}
    digest = json.dumps([params, info], sort_keys=True, default=str).encode()
    info["ffcore_hash"] = hashlib.sha256(digest).hexdigest()
    name = litellm_name(project_key, model.key)
    return DesiredModel(name=name, litellm_params=params, model_info=info)


def _checked(
    project_key: str,
    model: Any,
    provider: Any,
    config: dict[str, str],
    assigned: bool,
    settings: Settings,
) -> DesiredModel:
    if not assigned:
        raise ReconcileProblem("provider_not_assigned", "provider is not assigned to the project")
    return desired_model(project_key, model, _ProviderView(provider.driver, config), settings)


def gateway_problem(
    project_key: str,
    model: Any,
    provider: Any,
    config: dict[str, str],
    assigned: bool,
    settings: Settings,
) -> dict[str, str] | None:
    """(FOLLOWUP-259) Why the next reconcile will not write this row to LiteLLM, by the rules
    desired_state applies (egress policy, provider assignment, unsupported options); no network
    call. None when it will, and for rows that never go to LiteLLM (inactive, not `llm`)."""
    if model.category != "llm" or not model.is_active or model.deleted_at is not None:
        return None
    if not provider.is_active:
        return {"code": "provider_inactive", "detail": "the provider is turned off"}
    try:
        _checked(project_key, model, provider, config, assigned, settings)
    except ReconcileProblem as exc:
        return {"code": exc.code, "detail": exc.detail}
    return None


async def desired_state(
    session: AsyncSession, settings: Settings
) -> tuple[list[DesiredModel], list[dict[str, str]]]:
    """Live chat models of active providers assigned to the model's project. Embedding and other
    categories never reach LiteLLM (C10 reversed)."""
    rows = await session.execute(
        select(Model, Provider, Project.key)
        .join(Provider, Provider.id == Model.provider_id)
        .join(Project, Project.id == Model.project_id)
        .where(
            Model.deleted_at.is_(None),
            Model.is_active.is_(True),
            Model.category == "llm",
            Provider.is_active.is_(True),
            # A deleted project's models leave LiteLLM at the next reconcile (r1 MINOR-1).
            Project.deleted_at.is_(None),
        )
        .order_by(Project.key, Model.key)
    )
    links = await session.execute(select(ProviderProject.provider_id, ProviderProject.project_id))
    assigned = {(provider_id, project_id) for provider_id, project_id in links}
    desired: list[DesiredModel] = []
    problems: list[dict[str, str]] = []
    for model, provider, project_key in rows.all():
        name = litellm_name(project_key, model.key)
        try:
            config = decrypt_json(provider.config_encrypted, settings)
            is_assigned = (provider.id, model.project_id) in assigned
            desired.append(_checked(project_key, model, provider, config, is_assigned, settings))
            pricing = model.pricing or {}
            if pricing.get("input_per_1m") is None or pricing.get("output_per_1m") is None:
                # Served, but costs read 0 until a price is entered (S3, FOLLOWUP-69).
                log.warning("pricing_missing model=%s", name)
        except ReconcileProblem as exc:
            problems.append({"model": name, "code": exc.code, "detail": exc.detail})
    return desired, problems


@dataclass(frozen=True)
class _ProviderView:
    driver: str
    config: dict[str, str] = field(repr=False)


class LiteLLMAdmin:
    """LiteLLM management API with the master key, through SafeOutboundClient (C5)."""

    def __init__(self, conf: LiteLLMSettings, settings: Settings, **client_options) -> None:
        self._conf = conf
        self._client = SafeOutboundClient(
            timeout=ADMIN_TIMEOUT, settings=settings, **client_options
        )

    async def __aenter__(self) -> "LiteLLMAdmin":
        return self

    async def __aexit__(self, *exc_info) -> None:
        await self._client.aclose()

    async def _call(self, method: str, path: str, body: Any = None, params=None) -> Any:
        if path.startswith("/config/"):
            # Stores general_settings (master key, database URL) in plain text (K-01-0004).
            raise RuntimeError("LiteLLM /config/* is never called by FFCore")
        response = await self._client.request(
            method,
            f"{self._conf.url}{path}",
            headers={"Authorization": f"Bearer {self._conf.master_key}"},
            json=body,
            params=params,
        )
        if response.status_code >= 400:
            raise LiteLLMError(response.status_code, path, safe_error(response))
        return response.json() if response.content else None

    async def model_info(self) -> list[dict[str, Any]]:
        return (await self._call("GET", "/model/info"))["data"]

    async def model_new(self, d: DesiredModel) -> None:
        await self._call("POST", "/model/new", _deployment(d))

    async def model_update(self, d: DesiredModel) -> None:
        # PATCH /model/{id}/update applies litellm_params and model_info; POST /model/update
        # answers 200 and changes nothing on v1.80.0 (measured, 02).
        await self._call("PATCH", f"/model/{d.id}/update", _deployment(d))

    async def model_delete(self, model_id: str) -> None:
        await self._call("POST", "/model/delete", {"id": model_id})

    async def ensure_internal_key(self) -> bool:
        """Registers LITELLM_INTERNAL_KEY once (A4: the backend's only key). True if created.
        The lookup sends the key's hash, never the key: LiteLLM's access log records URLs (r1
        MAJOR-1). The key itself goes only in the /key/generate body."""
        key = self._conf.internal_key
        try:
            await self._call("GET", "/key/info", params={"key": key_hash(key)})
            return False
        except LiteLLMError as exc:
            if exc.status not in (400, 404):
                raise
        body = {"key": key, "key_alias": "ffcore-backend", "metadata": {"ffcore": True}}
        await self._call("POST", "/key/generate", body)
        return True


def _deployment(d: DesiredModel) -> dict[str, Any]:
    return {"model_name": d.name, "litellm_params": d.litellm_params, "model_info": d.model_info}


def key_hash(key: str) -> str:
    """LiteLLM's id of a virtual key: sha256 of the key (its `hash_token`); not a credential,
    /v1/* refuses it (measured by the reviewer on v1.80.0)."""
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _safe_exc(exc: BaseException) -> str:
    """Exception text that may be logged: our own messages only (r1 MAJOR-2)."""
    if isinstance(exc, LiteLLMError | LiteLLMNotConfigured):
        return f"{type(exc).__name__}: {exc}"
    if isinstance(exc, EgressError):
        return f"{type(exc).__name__}: {exc.code}"
    return type(exc).__name__


async def apply(
    admin: LiteLLMAdmin, desired: list[DesiredModel], dry_run: bool = False
) -> ReconcileReport:
    """Makes /model/info equal to `desired`. Order: create and update first, delete last, so a
    replaced model never leaves a gap. `dry_run` only reports the difference."""
    report = ReconcileReport()
    current = {m["model_info"]["id"]: m for m in await admin.model_info()}
    wanted = {d.id: d for d in desired}
    for model_id, d in wanted.items():
        existing = current.get(model_id)
        if existing is None:
            if not dry_run:
                await admin.model_new(d)
            report.created.append(d.name)
        elif (
            existing["model_info"].get("ffcore_hash") != d.model_info["ffcore_hash"]
            or existing["model_name"] != d.name
        ):
            if not dry_run:
                await admin.model_update(d)
            report.updated.append(d.name)
    for model_id, existing in current.items():
        if model_id not in wanted:
            if not existing["model_info"].get("ffcore_managed"):
                log.warning("litellm_unmanaged_model_removed name=%s", existing["model_name"])
            if not dry_run:
                await admin.model_delete(model_id)
            report.deleted.append(existing["model_name"])
    return report


async def reconcile(
    session: AsyncSession, settings: Settings, dry_run: bool = False, **client_options
) -> ReconcileReport:
    desired, problems = await desired_state(session, settings)
    async with LiteLLMAdmin(litellm_settings(settings), settings, **client_options) as admin:
        if not dry_run:
            await admin.ensure_internal_key()
        report = await apply(admin, desired, dry_run)
    report.problems = problems
    for problem in problems:
        log.error("litellm_model_not_written model=%s code=%s", problem["model"], problem["code"])
    log.info(
        "litellm_reconciled created=%d updated=%d deleted=%d problems=%d",
        len(report.created),
        len(report.updated),
        len(report.deleted),
        len(problems),
    )
    return report


class ReconcileScheduler:
    """Catalog events -> background reconcile (S1, FOLLOWUP-56). `on_change` is the catalog event
    listener: it never raises and never calls LiteLLM itself; it marks the catalog dirty and
    starts one task on the running loop. Events that arrive while a run is going on lead to one
    more run, not one per event. A failed run is retried with exponential backoff; after the
    last attempt it is logged as `litellm_reconcile_failed` and `last_error` is set (the next
    event, a restart or `make render-litellm` tries again)."""

    def __init__(
        self,
        run: Callable[[], Awaitable[ReconcileReport]],
        retries: int = 3,
        base_delay: float = 1.0,
    ) -> None:
        self._run = run
        self._retries = retries
        self._base_delay = base_delay
        self._dirty = False
        self._task: asyncio.Task | None = None
        self.last_error: str | None = None
        self.runs = 0

    def on_change(self, change: CatalogChanged | None = None) -> None:
        try:
            self._dirty = True
            if self._task is None or self._task.done():
                self._task = asyncio.get_running_loop().create_task(self._worker())
        except Exception as exc:  # the listener must not break the caller's commit
            log.error("litellm_reconcile_not_scheduled error=%s", type(exc).__name__)

    async def stop(self) -> None:
        """Cancel a running reconcile and wait for it (FOLLOWUP-90): its session rolls back
        while the loop still runs, instead of the task outliving the app with an open
        transaction. Idempotent. Only the reconcile task's own cancellation is swallowed; a
        cancellation of the caller is raised again (r2 MINOR-2)."""
        task, self._task = self._task, None
        self._dirty = False
        if task is None or task.done():
            return
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            current = asyncio.current_task()
            if current is not None and current.cancelling():
                raise

    async def wait_idle(self) -> None:
        while self._task is not None and not self._task.done():
            await asyncio.shield(self._task)

    async def _worker(self) -> None:
        while self._dirty:
            self._dirty = False
            for attempt in range(1, self._retries + 1):
                try:
                    self.runs += 1
                    await self._run()
                    self.last_error = None
                    break
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    self.last_error = type(exc).__name__
                    if attempt == self._retries:
                        log.error(
                            "litellm_reconcile_failed attempts=%d error=%s", attempt, _safe_exc(exc)
                        )
                    else:
                        log.warning(
                            "litellm_reconcile_retry attempt=%d error=%s", attempt, _safe_exc(exc)
                        )
                        await asyncio.sleep(self._base_delay * 2 ** (attempt - 1))


def background_scheduler(settings: Callable[[], Settings]) -> ReconcileScheduler:
    """The backend's scheduler: reconciles the configured database with the same settings the
    requests use (`settings` is read at every run)."""
    from ffcore.core import db

    async def run() -> ReconcileReport:
        async with db.session_scope() as session:
            return await reconcile(session, settings())

    return ReconcileScheduler(run)
