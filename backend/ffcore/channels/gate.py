"""The widget's rule on the 06a run route (K-15-0001 karar 3; one call in api/runs.py).

A widget session starts only `channel=widget` runs (403 `widget_channel_forced` otherwise) and
counts against its channel's per-minute limit (429 `channel_rate_limited`). `channel=widget`
without a widget session is 403 `widget_channel_needs_widget_session`: a console user cannot
pass a run off as a widget's.
"""

import uuid

from ffcore.channels import kinds, service
from ffcore.core import db
from ffcore.core.auth import Actor
from ffcore.core.config import Settings
from ffcore.core.errors import ApiError
from ffcore.models.channels import ChannelRow
from ffcore.runtime.contracts import Channel


async def widget_run_gate(actor: Actor, channel: str, settings: Settings) -> None:
    if actor.channel_id is None:
        if channel == Channel.widget:
            raise ApiError(
                403,
                "permission_error",
                "widget_channel_needs_widget_session",
                "channel=widget is for runs started from a widget.",
            )
        return
    if channel != Channel.widget:
        raise ApiError(
            403,
            "permission_error",
            "widget_channel_forced",
            "A widget session starts widget runs only (channel=widget).",
        )
    async with db.session_scope() as session:
        row = await session.get(ChannelRow, uuid.UUID(actor.channel_id))
        limit = int((row.config or {}).get("rate_limit_per_min", kinds.RATE_LIMIT_DEFAULT))
    if not await service.count_hit(settings, f"channel:{actor.channel_id}", limit):
        await service.record_refusal(
            "channel.rate_limited",
            channel_id=actor.channel_id,
            project_id=actor.project_id,
            actor_type="user",
            actor_id=actor.actor_id,
            after={"bucket": "channel", "limit": limit, "route": "run"},
        )
        raise service.rate_limited()
