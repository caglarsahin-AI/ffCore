"""Request and response bodies of the channel API (15)."""

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import Field

from ffcore.api.schemas import MeResponse, Strict
from ffcore.channels.kinds import GREETING_MAX, MAX_ORIGINS, RATE_LIMIT_DEFAULT, RATE_LIMIT_MAX

NAME_MAX = 120
TOKEN_MAX = 4096
URL_MAX = 300
ID_MAX = 64


class ChannelKind(StrEnum):
    widget = "widget"
    slack = "slack"
    teams = "teams"
    mattermost = "mattermost"


class ChannelLocale(StrEnum):
    en = "en"
    tr = "tr"


class ChannelStatus(StrEnum):
    active = "active"
    disabled = "disabled"


class ChannelCreate(Strict):
    kind: ChannelKind
    name: str = Field(min_length=1, max_length=NAME_MAX)
    agent_key: str = Field(min_length=1, max_length=64, description="The answering agent.")
    allowed_origins: list[str] = Field(
        default_factory=list,
        max_length=MAX_ORIGINS,
        description="Widget: exact origins of the pages that embed the widget (https; http only "
        "for ALLOWED_INTERNAL_HOSTS). Empty is refused for a widget: 422 "
        "channel_origins_required. Not used by Mattermost.",
    )
    greeting: str | None = Field(default=None, max_length=GREETING_MAX)
    rate_limit_per_min: int = Field(default=RATE_LIMIT_DEFAULT, ge=1, le=RATE_LIMIT_MAX)
    server_url: str | None = Field(
        default=None,
        max_length=URL_MAX,
        description="Mattermost: the kurum's Mattermost address (an origin; http only for "
        "ALLOWED_INTERNAL_HOSTS). Required for Mattermost: 422 channel_mattermost_config_missing.",
    )
    bot_token: str | None = Field(
        default=None,
        min_length=1,
        max_length=TOKEN_MAX,
        description="Mattermost: the bot account's access token. Stored encrypted, never returned.",
    )
    callback_base_url: str | None = Field(
        default=None,
        max_length=URL_MAX,
        description="Mattermost: the FFCore address the Mattermost server reaches for approval "
        "buttons (an origin). Required for Mattermost.",
    )
    locale: ChannelLocale = Field(
        default=ChannelLocale.en, description="The language the platform writes in the channel."
    )
    trust_email_accounts: bool | None = Field(
        default=None,
        description="Mattermost: also match accounts that sign in with Mattermost's own e-mail and "
        "password (their owner can change the e-mail address and claim another person's "
        "platform account). Off by default: only directory accounts (SSO, LDAP) are matched.",
    )
    team_id: str | None = Field(
        default=None,
        max_length=ID_MAX,
        description="Slack: the workspace's team id (T…, E… for Enterprise Grid). Only its own "
        "members are answered. Required for Slack: 422 channel_slack_config_missing.",
    )
    app_token: str | None = Field(
        default=None,
        min_length=1,
        max_length=TOKEN_MAX,
        description="Slack: the app-level token (connections:write) that opens the Socket Mode "
        "connection. Stored encrypted, never returned. `bot_token` is the bot token (xoxb).",
    )
    app_id: str | None = Field(
        default=None,
        max_length=ID_MAX,
        description="Teams: the bot's Microsoft app id (the Azure Bot registration). Bot "
        "Framework's tokens must carry it as their audience. Required for Teams.",
    )
    tenant_id: str | None = Field(
        default=None,
        max_length=ID_MAX,
        description="Teams: the organisation's Entra tenant id (single-tenant bot). Only its "
        "users are answered. Required for Teams.",
    )
    app_password: str | None = Field(
        default=None,
        min_length=1,
        max_length=TOKEN_MAX,
        description="Teams: the bot's client secret. Stored encrypted, never returned.",
    )


class ChannelUpdate(Strict):
    name: str | None = Field(default=None, min_length=1, max_length=NAME_MAX)
    agent_key: str | None = Field(default=None, min_length=1, max_length=64)
    allowed_origins: list[str] | None = Field(default=None, max_length=MAX_ORIGINS)
    greeting: str | None = Field(default=None, max_length=GREETING_MAX)
    rate_limit_per_min: int | None = Field(default=None, ge=1, le=RATE_LIMIT_MAX)
    status: ChannelStatus | None = None
    server_url: str | None = Field(default=None, max_length=URL_MAX)
    bot_token: str | None = Field(
        default=None, min_length=1, max_length=TOKEN_MAX, description="Replaces the stored token."
    )
    callback_base_url: str | None = Field(default=None, max_length=URL_MAX)
    locale: ChannelLocale | None = None
    trust_email_accounts: bool | None = Field(default=None, description="Mattermost only.")
    team_id: str | None = Field(default=None, max_length=ID_MAX, description="Slack only.")
    app_token: str | None = Field(
        default=None, min_length=1, max_length=TOKEN_MAX, description="Slack: replaces it."
    )
    app_id: str | None = Field(default=None, max_length=ID_MAX, description="Teams only.")
    tenant_id: str | None = Field(default=None, max_length=ID_MAX, description="Teams only.")
    app_password: str | None = Field(
        default=None, min_length=1, max_length=TOKEN_MAX, description="Teams: replaces it."
    )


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
    server_url: str | None = Field(default=None, description="Mattermost only.")
    callback_base_url: str | None = Field(default=None, description="Mattermost only.")
    locale: ChannelLocale = ChannelLocale.en
    trust_email_accounts: bool = Field(
        default=False, description="Mattermost only: e-mail/password accounts are matched too."
    )
    team_id: str | None = Field(default=None, description="Slack only.")
    app_id: str | None = Field(default=None, description="Teams only.")
    tenant_id: str | None = Field(default=None, description="Teams only.")
    created_by: str
    created_at: datetime
    updated_at: datetime


class ChannelCreated(ChannelOut):
    signing_key: str = Field(
        description="The channel's signing key, shown only in this answer (creation or rotation). "
        "Widget: the intranet backend signs its tokens with it. Mattermost: FFCore signs its "
        "approval buttons with it (Slack, Teams: likewise); nothing to configure. Never "
        "returned again."
    )


class ChannelList(Strict):
    items: list[ChannelOut]


class ChannelKindOut(Strict):
    kind: ChannelKind
    available: bool = Field(description="Works in this installation's profile.")
    creatable: bool = Field(description="Can be added in this installation now.")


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


class ChannelTestResult(Strict):
    ok: bool
    code: str | None = Field(description="Why the test failed (null when ok).")
    bot_username: str | None = Field(description="The bot account the token belongs to.")
