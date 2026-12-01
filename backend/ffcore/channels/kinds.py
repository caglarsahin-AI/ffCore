"""Channel kinds and the profiles each one works in (a configuration table, not an `if profile`).

Slack and Teams need an outside service (slack.com, Microsoft's Bot Framework): llmaas only
(brief 15). The widget and Mattermost stay inside the institution: both profiles. 15-1 created
the widget, 15-2 Mattermost, 15-3 Slack and Teams. In airgap Slack and Teams are refused at
creation (422 `channel_kind_not_available`) and the screen shows them disabled with the reason.
"""

from ffcore.core.config import Settings

KINDS = ("widget", "slack", "teams", "mattermost")
PROFILES: dict[str, tuple[str, ...]] = {
    "widget": ("llmaas", "airgap"),
    "mattermost": ("llmaas", "airgap"),
    "slack": ("llmaas",),
    "teams": ("llmaas",),
}
CREATABLE = ("widget", "mattermost", "slack", "teams")  # still bounded by PROFILES
STATUSES = ("active", "disabled")

MAX_ORIGINS = 20
GREETING_MAX = 500
RATE_LIMIT_DEFAULT = 60  # requests per channel per minute (brief 15 "kanal başına dakikada")
RATE_LIMIT_MAX = 6000
# K-15-0003 (a): the unauthenticated exchange is also bounded per client address. Behind the
# console's /api/v1 rewrite the backend sees the frontend's address, so this bucket is per
# proxy, not per browser (known limit, PR note): high enough for an intranet's morning start.
EXCHANGE_PER_IP_PER_MIN = 300


def available(kind: str, settings: Settings) -> bool:
    return settings.deploy_profile in PROFILES.get(kind, ())


def creatable(kind: str, settings: Settings) -> bool:
    return kind in CREATABLE and available(kind, settings)
