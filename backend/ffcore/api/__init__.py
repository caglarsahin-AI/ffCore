"""Application API under /api/v1."""

from fastapi import APIRouter

from ffcore.api import (
    agents,
    alerts,
    approvals,
    approvals_internal,
    audit,
    auth,
    channel_actions,
    channels,
    conversations,
    eval,
    guardrails,
    identity,
    installation,
    keys,
    knowledge,
    mcp_servers,
    memories,
    models,
    notifications,
    projects,
    providers,
    quotas,
    retention,
    runs,
    sources,
    tools,
    tools_internal,
    usage,
    users,
    widget,
)

API_PREFIX = "/api/v1"

api_router = APIRouter(prefix=API_PREFIX)
for _module in (
    auth,
    users,
    projects,
    providers,
    models,
    audit,
    guardrails,
    knowledge,
    tools,
    tools_internal,
    agents,
    runs,
    conversations,
    approvals,
    approvals_internal,
    keys,
    quotas,
    usage,
    alerts,
    notifications,
    retention,
    eval,
    mcp_servers,
    memories,
    sources,
    identity,  # 17
    installation,  # 10-7
    channels,  # 15
    widget,  # 15: the widget's unauthenticated embed and token exchange
    channel_actions,  # 15-2: chat channel approval buttons (called by the channel's server)
):
    api_router.include_router(_module.router)
# 06b: the agent manifest routes (their own OpenAPI tag).
api_router.include_router(agents.manifest_router)
api_router.include_router(agents.external_router)
# 15: GET /channel-kinds (no project).
api_router.include_router(channels.kinds_router)
