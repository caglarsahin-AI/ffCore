"""What the chat flow needs from a chat channel (15-3, S3 A): one contract, three channels.

15-2 wrote the flow for Mattermost (`chat.handle_post`, `chat.deliver`, the approval button).
15-3 keeps that flow and its security rules in one place and lets each channel bring only what
differs: how to post into a thread, how to show "typing", how to tell one person something, who
the person is (and whether the channel's own word for it can be trusted), the formatter.

A channel's adapter (channels/adapters.py) wraps the channel's client: Mattermost's REST API,
Slack's Web API, Teams' Bot Connector. Its failures are `ChannelApiError`s with a code; the flow
turns each into a told and audited refusal, never into silence.
"""

from dataclasses import dataclass
from typing import Any, Protocol


class ChannelApiError(Exception):
    """A channel's own API refused or could not be reached; `code` is what the person and the
    audit trail see (`mattermost_unreachable`, `slack_token_invalid`, `teams_request_failed`)."""

    def __init__(self, code: str, status: int | None = None):
        super().__init__(code if status is None else f"{code} ({status})")
        self.code = code
        self.status = status


@dataclass(frozen=True)
class Target:
    """Where a run's answers go: the channel's room or chat and its thread (Mattermost: the
    thread's root post; Slack: the thread's ts; Teams: the conversation, threads included)."""

    channel_id: str
    thread_id: str


@dataclass(frozen=True)
class Person:
    """Who is asking, in the channel's own words. `sub` is the stable channel identity (an id,
    never an e-mail). `refusal` is set when the channel cannot vouch for the person; `text_key`
    is what they are told (channels/texts.py)."""

    sub: str
    email: str = ""
    upn: str = ""
    refusal: str | None = None
    text_key: str | None = None


@dataclass(frozen=True)
class Pressed:
    """An approval button pressed in the channel (Slack Block Kit, Teams Adaptive Card).

    `context` is the button's signed context as the channel gave it back (channels/actions.py);
    an unreadable one is `{}` and is refused as unsigned. `message_ref` is the message with the
    buttons (Slack ts, Teams activity id), replaced by who decided."""

    user_id: str
    context: dict
    channel_id: str
    thread_id: str
    message_ref: str
    user_name: str = ""


class ChatAdapter(Protocol):
    kind: str
    run_channel: str  # runs.channel (06a's Channel enum)

    def sub(self, user_id: str) -> str: ...

    async def say(self, target: Target, message: str) -> None: ...

    async def typing(self, target: Target) -> None: ...

    async def post(self, target: Target, rendered: dict[str, Any]) -> None: ...

    async def person(self, user_id: str) -> Person: ...

    def formatter(self, *, max_sources: int, locale: str): ...

    def action_url(self) -> str | None: ...

    async def tell(self, pressed: Pressed, message: str) -> None: ...

    async def decided(self, pressed: Pressed, message: str) -> None: ...
