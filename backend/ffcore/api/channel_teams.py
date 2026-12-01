"""POST /channels/teams/messages: Microsoft Teams calls the bot (15-3, S2 A + S6 A).

The one path the TLS proxy's public listener forwards (deploy/tls/nginx.conf, 12/C16), outside
/api/v1 and without a session: Bot Framework's JWT is the only credential.

1. The token's audience (the bot's app id) finds the active Teams channel; none is 401
   `teams_bot_unknown` (a disabled or deleted channel included).
2. `BotAuth.verify` checks the token against that app id (channels/teams.py); 401 with its code,
   or 503 `teams_keys_unavailable` when Microsoft's keys cannot be fetched (fail-closed).
3. The activity's service URL must be a Microsoft host: 403 `teams_service_url_refused` (SSRF);
   only then is it remembered for the channel (answers delivered later go there).
4. A question is answered in the background and the request returns 200 at once (S6 A: Bot
   Framework expects an answer within seconds, a CPU model takes longer); the answer is in the
   pending registry, so the listener's sweep delivers it if this process stops.
   An approval card's submit is decided here (channels/decisions.py): 401 for an unsigned or
   altered card, 403 for an unverified or unauthorised presser, each told and audited.

Every refusal is an audit row with its code (fail-loud); no e-mail, token or activity text in it.
"""

import logging
from collections.abc import Awaitable, Callable
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select

from ffcore.api.channel_actions import SpawnDep
from ffcore.api.common import SessionDep
from ffcore.api.runs import QueueDep
from ffcore.channels import chat, decisions, service
from ffcore.channels.dialect import Pressed
from ffcore.channels.teams import (
    BotAuth,
    Connector,
    TeamsAuthError,
    TeamsCall,
    read_activity,
    remember_service_url,
    service_url_allowed,
    unverified_audience,
)
from ffcore.core.audit import request_context
from ffcore.core.config import Settings, get_settings
from ffcore.models.channels import ChannelRow
from ffcore.runtime import events as run_events

log = logging.getLogger(__name__)

PATH = "/channels/teams/messages"
router = APIRouter(tags=["channels"])
SettingsDep = Annotated[Settings, Depends(get_settings)]

_auth: BotAuth | None = None


def bot_auth_dependency(settings: SettingsDep) -> BotAuth:
    """One BotAuth per process: it keeps Microsoft's keys (channels/teams.py KEYS_TTL_S)."""
    global _auth
    if _auth is None:
        _auth = BotAuth(settings=settings)
    return _auth


def teams_api(channel: ChannelRow, settings: Settings) -> Connector:
    secret = service.channel_secret(channel, settings)
    config = channel.config or {}
    return Connector(config["app_id"], secret["app_password"], config["tenant_id"], settings)


def teams_api_dependency() -> Callable[[ChannelRow, Settings], Any]:
    return teams_api


BotAuthDep = Annotated[BotAuth, Depends(bot_auth_dependency)]
TeamsApiDep = Annotated[Callable[[ChannelRow, Settings], Any], Depends(teams_api_dependency)]
_TYPES = {401: "authentication_error", 403: "permission_error", 503: "api_error"}


def _refused(status: int, code: str) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={
            "error": {
                "type": _TYPES.get(status, "invalid_request_error"),
                "code": code,
                "message": f"Refused: {code}.",
            }
        },
    )


async def _close(api) -> None:
    close = getattr(api, "aclose", None)
    if close is not None:
        await close()


async def _answer(channel, post, call: TeamsCall, settings, queue):
    try:
        return await chat.handle_post(channel, post, call, settings, queue)
    finally:
        await _close(call.api)


async def _then_close(api, work: Awaitable[Any]) -> None:
    try:
        await work
    finally:
        await _close(api)


@router.post(PATH, summary="An activity from Microsoft Teams (called by Bot Framework)")
async def teams_messages(
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    queue: QueueDep,
    spawn: SpawnDep,
    auth: BotAuthDep,
    api_for: TeamsApiDep,
):
    request_id, ip = request_context(request)
    header = request.headers.get("Authorization")
    try:
        body = await request.json()
    except ValueError:
        body = None
    activity = body if isinstance(body, dict) else {}

    async def refuse(status: int, code: str, channel: ChannelRow | None = None) -> JSONResponse:
        await service.record_refusal(
            f"channel.{code}",
            channel_id=str(channel.id) if channel is not None else None,
            project_id=str(channel.project_id) if channel is not None else None,
            after={"kind": "teams", "reason": code},
            request_id=request_id,
            ip=ip,
        )
        return _refused(status, code)

    try:
        audience = unverified_audience(header)
    except TeamsAuthError as exc:
        return await refuse(exc.status, exc.code)
    channel = await session.scalar(
        select(ChannelRow).where(
            ChannelRow.kind == "teams",
            ChannelRow.status == "active",
            ChannelRow.deleted_at.is_(None),
            ChannelRow.config["app_id"].as_string() == audience,
        )
    )
    if channel is None:
        return await refuse(401, "teams_bot_unknown")
    session.expunge(channel)
    try:
        await auth.verify(header, activity, audience=audience)
    except TeamsAuthError as exc:
        return await refuse(exc.status, exc.code, channel)
    service_url = activity.get("serviceUrl")
    if not service_url_allowed(service_url):
        return await refuse(403, "teams_service_url_refused", channel)
    client = run_events.redis_client(settings)
    try:
        await remember_service_url(client, channel.id, service_url)
    finally:
        await client.aclose()

    item = read_activity(activity, str(channel.config["app_id"]))
    if item is None:
        return JSONResponse(status_code=200, content={})
    tenant = str(((activity.get("channelData") or {}).get("tenant") or {}).get("id") or "")
    call = TeamsCall(
        api=api_for(channel, settings),
        service_url=service_url,
        sender_tenant=tenant,
        conversation_id=item.channel_id,
    )
    if isinstance(item, Pressed):
        handed_off = False

        def hand_off(work: Awaitable[Any]) -> None:
            nonlocal handed_off
            handed_off = True
            spawn(_then_close(call.api, work))

        try:
            outcome = await decisions.handle_press(
                channel, item, call, settings, queue, spawn=hand_off, request_id=request_id, ip=ip
            )
        finally:
            if not handed_off:
                await _close(call.api)
        if outcome.status != 200:
            return _refused(outcome.status, outcome.code)
        return JSONResponse(status_code=200, content={})
    spawn(_answer(channel, item, call, settings, queue))
    return JSONResponse(status_code=200, content={})
