"""Request and response bodies of the channel API (15)."""

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import Field

from ffcore.api.schemas import MeResponse, Strict
from ffcore.channels.kinds import GREETING_MAX, MAX_ORIGINS, RATE_LIMIT_DEFAULT, RATE_LIMIT_MAX

NAME_MAX = 120
TOKEN_MAX = 4096


class ChannelKind(StrEnum):
    widget = "widget"
    slack = "slack"
    teams = "teams"
    mattermost = "mattermost"


class ChannelStatus(StrEnum):
    active = "active"
    disabled = "disabled"


class ChannelCreate(Strict):
    kind: ChannelKind
    name: str = Field(min_length=1, max_length=NAME_MAX)
    agent_key: str = Field(min_length=1, max_length=64, description="The answering agent.")
    allowed_origins: list[str] = Field(
        max_length=MAX_ORIGINS,
        description="Exact origins of the pages that embed the widget (https; http only for "
        "ALLOWED_INTERNAL_HOSTS). Empty is refused: 422 channel_origins_required.",
    )
    greeting: str | None = Field(default=None, max_length=GREETING_MAX)
    rate_limit_per_min: int = Field(default=RATE_LIMIT_DEFAULT, ge=1, le=RATE_LIMIT_MAX)


class ChannelUpdate(Strict):
    name: str | None = Field(default=None, min_length=1, max_length=NAME_MAX)
    agent_key: str | None = Field(default=None, min_length=1, max_length=64)
    allowed_origins: list[str] | None = Field(default=None, max_length=MAX_ORIGINS)
    greeting: str | None = Field(default=None, max_length=GREETING_MAX)
    rate_limit_per_min: int | None = Field(default=None, ge=1, le=RATE_LIMIT_MAX)
    status: ChannelStatus | None = None


class ChannelOut(Strict):
    id: UUID
    project_id: UUID
    kind: ChannelKind
    name: str
    status: ChannelStatus
    agent_key: str | None
    agent_name: str | None
    allowed_origins: list[str]
    greeting: str | None
    rate_limit_per_min: int
    unmatched_identities: int
    created_by: str
    created_at: datetime
    updated_at: datetime


class ChannelCreated(ChannelOut):
    signing_key: str = Field(
        description="The widget's signing key, shown only in this answer (creation or rotation); "
        "the intranet backend signs its tokens with it. Never returned again."
    )


class ChannelList(Strict):
    items: list[ChannelOut]


class ChannelKindOut(Strict):
    kind: ChannelKind
    available: bool = Field(description="Works in this installation's profile.")
    creatable: bool = Field(description="Can be added now (15-1: the widget only).")


class ChannelKindList(Strict):
    items: list[ChannelKindOut]


class ChannelIdentityOut(Strict):
    id: UUID
    email_hint: str | None = Field(description="Masked (a***@domain); no raw e-mail is stored.")
    user_id: UUID | None = Field(description="Null: no platform account matched (unmatched).")
    user_email: str | None = Field(description="The matched platform account's e-mail.")
    verified_at: datetime | None
    last_seen_at: datetime
    last_refusal: str | None


class ChannelIdentityList(Strict):
    items: list[ChannelIdentityOut]


class ChannelStats(Strict):
    window_hours: int
    runs: int
    failed: int


class WidgetEmbed(Strict):
    channel_id: UUID
    project_id: UUID
    status: ChannelStatus
    allowed_origins: list[str]
    agent_key: str
    agent_name: str
    greeting: str | None
    accent: str | None = None


class WidgetExchange(Strict):
    channel_id: UUID
    token: str = Field(min_length=1, max_length=TOKEN_MAX)


class WidgetSession(Strict):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    project_id: UUID
    agent_key: str
    me: MeResponse
