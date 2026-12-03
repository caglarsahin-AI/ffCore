"""A pressed approval button in a chat channel (15-2, K-152-0001 item 3; S4 A).

POST /channels/{channel_id}/mattermost/actions is called by the kurum's Mattermost server, not by
a signed-in user: there is no session. What makes it safe:

- the button's `context` is signed with the channel's key (channels/actions.py): an unsigned,
  altered, foreign or expired one is 401 `action_signature_*` / `action_expired`, audited;
- the presser is Mattermost's `user_id`, accepted only through a **verified** channel identity
  (`channel_identities.verified_at`): none is 403 `channel_identity_unverified`, and the person
  is told "you have no account" in the channel (an ephemeral message);
- the decision is 07's own: project grant (membership only, `core.auth.project_grant`), then
  `approvals.decide` (role, `access=edit`, pending, TTL) and `resume_run` in one transaction.
  A refusal keeps 07's status and code; the person is told why, ephemerally.

On success the post's buttons are replaced by who decided, and the run's next segment is
answered in its thread (channel_threads) in the background (`spawn`).
"""

import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select

from ffcore.api.common import SessionDep
from ffcore.api.runs import QueueDep
from ffcore.channels import actions, chat, decisions, service, texts
from ffcore.channels.mattermost import MattermostApi, MattermostError, RestApi
from ffcore.core.audit import request_context
from ffcore.core.config import Settings, get_settings
from ffcore.core.errors import ApiError
from ffcore.core.secrets import decrypt_json
from ffcore.models.channels import ChannelRow

log = logging.getLogger(__name__)

router = APIRouter(tags=["channels"])
SettingsDep = Annotated[Settings, Depends(get_settings)]

_background: set[asyncio.Task] = set()


def spawn_background(work: Awaitable[Any]) -> None:
    """Run the next answer segment after this response (a strong reference keeps the task)."""
    task = asyncio.ensure_future(work)
    _background.add(task)
    task.add_done_callback(_background.discard)


def spawn_dependency() -> Callable[[Awaitable[Any]], None]:
    return spawn_background


def mattermost_api(channel: ChannelRow, settings: Settings) -> MattermostApi:
    secret = decrypt_json(channel.secret_encrypted, settings)
    return RestApi(channel.config["server_url"], secret["bot_token"], settings)


def mattermost_api_dependency() -> Callable[[ChannelRow, Settings], MattermostApi]:
    return mattermost_api


SpawnDep = Annotated[Callable[[Awaitable[Any]], None], Depends(spawn_dependency)]
ApiFactoryDep = Annotated[
    Callable[[ChannelRow, Settings], MattermostApi], Depends(mattermost_api_dependency)
]


def _refused(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"error": {"type": "permission_error", "code": code, "message": message}},
    )


async def _close(api: MattermostApi) -> None:
    close = getattr(api, "aclose", None)
    if close is not None:
        await close()


async def _deliver_and_close(api: MattermostApi, work: Awaitable[Any]) -> None:
    try:
        await work
    finally:
        await _close(api)


async def _tell(api: MattermostApi, body: dict, message: str) -> None:
    try:
        await api.ephemeral(str(body.get("user_id", "")), str(body.get("channel_id", "")), message)
    except MattermostError:
        log.warning("mattermost_ephemeral_failed")


@router.post(
    "/channels/{channel_id}/mattermost/actions",
    summary="A pressed approval button (called by the Mattermost server)",
)
async def mattermost_action(
    channel_id: uuid.UUID,
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    queue: QueueDep,
    spawn: SpawnDep,
    api_for: ApiFactoryDep,
):
    request_id, ip = request_context(request)
    try:
        body = await request.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise ApiError(422, "invalid_request_error", "action_body_invalid", "A JSON object.")
    channel = await session.scalar(
        select(ChannelRow).where(
            ChannelRow.id == channel_id,
            ChannelRow.kind == "mattermost",
            ChannelRow.deleted_at.is_(None),
        )
    )
    if channel is None:
        raise ApiError(404, "not_found_error", "channel_not_found", "No such channel.")

    async def refuse(status: int, code: str, *, actor_id="anonymous", after=None) -> JSONResponse:
        await service.record_refusal(
            f"channel.{code}",
            channel_id=str(channel.id),
            project_id=str(channel.project_id),
            actor_type="user" if actor_id != "anonymous" else "system",
            actor_id=actor_id,
            after={"kind": "mattermost", "reason": code, **(after or {})},
            request_id=request_id,
            ip=ip,
        )
        return _refused(status, code, f"Refused: {code}.")

    try:
        approval_id, decision = actions.verify(
            service.signing_key(channel, settings),
            str(channel.id),
            body.get("context"),
            now=datetime.now(UTC).timestamp(),
        )
    except actions.ActionRefused as exc:
        return await refuse(401, exc.code)
    locale = chat.locale_of(channel)
    api = api_for(channel, settings)
    handed_off = False
    try:
        answer = await _decide(
            channel,
            api,
            body,
            locale,
            refuse,
            session,
            settings,
            queue,
            request_id,
            ip,
            approval_id,
            decision,
        )
        if isinstance(answer, tuple):
            work, answer = answer
            spawn(_deliver_and_close(api, work))
            handed_off = True
        return answer
    finally:
        if not handed_off:
            await _close(api)


async def _decide(
    channel,
    api,
    body,
    locale,
    refuse,
    session,
    settings,
    queue,
    request_id,
    ip,
    approval_id,
    decision,
):
    """The answer to Mattermost, or (the next answer segment to run, the answer). The decision
    itself is channels/decisions.py (15-3: shared with Slack and Teams, unchanged)."""
    outcome = await decisions.decide_press(
        session,
        channel,
        chat.mattermost_sub(str(body.get("user_id", ""))),
        approval_id=approval_id,
        decision=decision,
        settings=settings,
        queue=queue,
        request_id=request_id,
        ip=ip,
    )
    if outcome.status != 200:
        await _tell(api, body, texts.text(locale, outcome.tell_key, **outcome.tell_values))
        if outcome.audit:
            return await refuse(outcome.status, outcome.code, actor_id=outcome.actor_id)
        return _refused(outcome.status, outcome.code, outcome.message)
    who = str(body.get("user_name") or "")
    done = texts.text(locale, "approved_by" if decision == "approved" else "rejected_by", user=who)
    answer = {"update": {"props": {"attachments": [{"text": done}]}}}
    if outcome.target is None:
        return answer  # decided outside a channel thread (logged by decide_press)
    # Registered before the hand-off: if this process stops before the segment even starts, the
    # channel's listener still finds it (15-2b, channels/pending.py).
    # r2 MAJOR-2: the thread decides whose eyes read the rest of the answer (room: placeholders).
    await chat.expect(
        settings,
        channel,
        outcome.target,
        run_id=outcome.run_id,
        user_id=outcome.user_id,
        after=outcome.after,
        direct=outcome.direct,
    )
    work = chat.deliver(
        channel,
        api,
        settings,
        outcome.target,
        run_id=outcome.run_id,
        user_id=outcome.user_id,
        after=outcome.after,
        direct=outcome.direct,
    )
    return work, answer
