"""Each chat channel's adapter (15-3, S3 A): what differs between Mattermost, Slack and Teams.

`adapter_for(channel, api, settings)` wraps the channel's client for the shared flow
(channels/chat.py, channels/decisions.py). The flow decides who may ask and what is answered; an
adapter only posts, shows "typing", tells one person, replaces a decided approval message, and
says who is asking and whether the channel can vouch for them (S4 A, K-153-0002 condition 4):

- Mattermost (15-2 r2 MAJOR-3 b): a directory account (`auth_service`), or an e-mail/password
  account only with the channel's explicit `trust_email_accounts`.
- Slack: an e-mail Slack confirmed (`is_email_confirmed`), a member of the channel's workspace
  (`team_id`), not a guest (`is_restricted`, `is_ultra_restricted`), not from another
  organisation (Slack Connect `is_stranger`), not a bot, not deleted. No switch relaxes this.
- Teams: the sender's tenant is the channel's tenant, the sender has an Entra object id, and
  the directory's answer (Bot Connector members) is about that same object in that tenant; the
  e-mail (or UPN) comes from that answer, never from the message. No switch relaxes this.

A person the channel cannot vouch for is refused with `channel_identity_unverifiable` and told
why; nothing is mapped silently.
"""

from typing import Any

from ffcore.channels.dialect import Person, Pressed, Target
from ffcore.channels.formatting import (
    MattermostFormatter,
    SlackFormatter,
    TeamsFormatter,
    slack_escape,
)
from ffcore.channels.mattermost import post_payload
from ffcore.channels.teams import TeamsCall, service_url_of
from ffcore.core.config import Settings
from ffcore.core.errors import ApiError
from ffcore.models.channels import ChannelRow
from ffcore.runtime import events as run_events

ACTION_PATH = "/api/v1/channels/{channel_id}/mattermost/actions"
UNVERIFIABLE = "channel_identity_unverifiable"


def _config(channel: ChannelRow) -> dict:
    return channel.config or {}


class MattermostAdapter:
    kind = "mattermost"
    run_channel = "mattermost"

    def __init__(self, api, channel: ChannelRow):
        self.api, self.channel = api, channel

    def sub(self, user_id: str) -> str:
        return f"mattermost:{user_id}"

    async def say(self, target: Target, message: str) -> None:
        await self.api.create_post(
            post_payload(target.channel_id, target.thread_id, {"message": message})
        )

    async def typing(self, target: Target) -> None:
        await self.api.typing(target.channel_id, target.thread_id)

    async def post(self, target: Target, rendered: dict[str, Any]) -> None:
        await self.api.create_post(post_payload(target.channel_id, target.thread_id, rendered))

    async def person(self, user_id: str) -> Person:
        person = await self.api.user(user_id)
        sub = self.sub(user_id)
        if not person.email:
            # The server's privacy settings hide e-mails from the bot (docs: ShowEmailAddress).
            return Person(sub, refusal="email_hidden", text_key="email_hidden")
        if not person.auth_service and not _config(self.channel).get("trust_email_accounts"):
            return Person(sub, refusal=UNVERIFIABLE, text_key="identity_unverifiable")
        return Person(sub, email=person.email)

    def formatter(self, *, max_sources: int, locale: str):
        return MattermostFormatter(max_sources=max_sources, locale=locale)

    def action_url(self) -> str:
        base = str(_config(self.channel).get("callback_base_url") or "").rstrip("/")
        if not base:
            raise ApiError(
                500, "api_error", "channel_callback_url_missing", "The channel has no callback URL."
            )
        return base + ACTION_PATH.format(channel_id=self.channel.id)

    async def tell(self, pressed: Pressed, message: str) -> None:
        await self.api.ephemeral(pressed.user_id, pressed.channel_id, message)

    async def decided(self, pressed: Pressed, message: str) -> None:
        """Mattermost replaces the buttons from the action's own answer (api/channel_actions)."""


class SlackAdapter:
    kind = "slack"
    run_channel = "slack"
    # No unfurling: a bare address in an answer is not fetched for a preview (a leak path).
    _QUIET = {"unfurl_links": False, "unfurl_media": False}

    def __init__(self, api, channel: ChannelRow):
        self.api, self.channel = api, channel
        self.team_id = str(_config(channel).get("team_id") or "")

    def sub(self, user_id: str) -> str:
        return f"slack:{self.team_id}:{user_id}"

    async def say(self, target: Target, message: str) -> None:
        await self.api.post_message(
            {
                "channel": target.channel_id,
                "thread_ts": target.thread_id,
                "text": slack_escape(message),
                **self._QUIET,
            }
        )

    async def typing(self, target: Target) -> None:
        """Slack has no typing indicator for apps; the interim message is the sign of life."""

    async def post(self, target: Target, rendered: dict[str, Any]) -> None:
        await self.api.post_message(
            {"channel": target.channel_id, "thread_ts": target.thread_id, **rendered, **self._QUIET}
        )

    async def person(self, user_id: str) -> Person:
        user = await self.api.user(user_id)
        sub = self.sub(user_id)
        if (
            not self.team_id
            or user.team_id != self.team_id
            or user.deleted
            or user.is_bot
            or user.restricted
            or user.ultra_restricted
            or user.stranger
        ):
            return Person(sub, refusal=UNVERIFIABLE, text_key="identity_unverifiable_slack")
        if not user.email:
            return Person(sub, refusal="email_hidden", text_key="email_hidden")
        if not user.email_confirmed:
            return Person(sub, refusal=UNVERIFIABLE, text_key="identity_unverifiable_slack")
        return Person(sub, email=user.email)

    def formatter(self, *, max_sources: int, locale: str):
        return SlackFormatter(max_sources=max_sources, locale=locale)

    def action_url(self) -> None:
        return None  # a press comes back over the Socket Mode socket

    async def tell(self, pressed: Pressed, message: str) -> None:
        await self.api.post_ephemeral(
            pressed.channel_id, pressed.user_id, slack_escape(message), pressed.thread_id or None
        )

    async def decided(self, pressed: Pressed, message: str) -> None:
        text = slack_escape(message)
        await self.api.update_message(
            pressed.channel_id,
            pressed.message_ref,
            {
                "text": text,
                "blocks": [{"type": "section", "text": {"type": "mrkdwn", "text": text}}],
            },
        )


class TeamsAdapter:
    kind = "teams"
    run_channel = "teams"

    def __init__(self, call: TeamsCall, channel: ChannelRow, settings: Settings):
        self.call, self.channel, self.settings = call, channel, settings
        self.tenant_id = str(_config(channel).get("tenant_id") or "")

    def sub(self, user_id: str) -> str:
        return f"teams:{user_id}"

    async def _service(self) -> str:
        if self.call.service_url:
            return self.call.service_url
        client = run_events.redis_client(self.settings)
        try:
            return await service_url_of(client, self.channel.id)
        finally:
            await client.aclose()

    async def _send(self, conversation_id: str, activity: dict[str, Any]) -> None:
        await self.call.api.send(await self._service(), conversation_id, activity)

    async def say(self, target: Target, message: str) -> None:
        await self._send(
            target.channel_id, {"type": "message", "text": message, "textFormat": "plain"}
        )

    async def typing(self, target: Target) -> None:
        await self._send(target.channel_id, {"type": "typing"})

    async def post(self, target: Target, rendered: dict[str, Any]) -> None:
        for activity in rendered["activities"]:
            await self._send(target.channel_id, activity)

    async def person(self, user_id: str) -> Person:
        sub = self.sub(user_id)
        if not user_id or not self.tenant_id or self.call.sender_tenant != self.tenant_id:
            return Person(sub, refusal=UNVERIFIABLE, text_key="identity_unverifiable_teams")
        member = await self.call.api.member(
            await self._service(), self.call.conversation_id, user_id
        )
        if member.aad_object_id != user_id or (
            member.tenant_id and member.tenant_id != self.tenant_id
        ):
            return Person(sub, refusal=UNVERIFIABLE, text_key="identity_unverifiable_teams")
        email = member.email or member.upn
        if not email:
            return Person(sub, refusal="email_hidden", text_key="email_hidden")
        return Person(sub, email=email, upn=member.upn)

    def formatter(self, *, max_sources: int, locale: str):
        return TeamsFormatter(max_sources=max_sources, locale=locale)

    def action_url(self) -> None:
        return None  # a card's submit comes back to POST /channels/teams/messages

    async def tell(self, pressed: Pressed, message: str) -> None:
        # Teams has no ephemeral message for bots: the reply goes into the conversation.
        await self.say(Target(pressed.channel_id, pressed.thread_id), message)

    async def decided(self, pressed: Pressed, message: str) -> None:
        if not pressed.message_ref:
            return
        card = TeamsFormatter.decided_card(message)
        await self.call.api.update(
            await self._service(), pressed.channel_id, pressed.message_ref, card
        )


def adapter_for(channel: ChannelRow, api, settings: Settings):
    """The chat channel's adapter around its client (`api`)."""
    if channel.kind == "mattermost":
        return MattermostAdapter(api, channel)
    if channel.kind == "slack":
        return SlackAdapter(api, channel)
    if channel.kind == "teams":
        call = api if isinstance(api, TeamsCall) else TeamsCall(api=api)
        return TeamsAdapter(call, channel, settings)
    raise ValueError(f"channel_kind_not_chat: {channel.kind}")
