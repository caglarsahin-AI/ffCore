"""15-3 r2 without a stack (K-153-0008): the public listener's limits, the activity size
setting, and the Teams decision card's name (NOTE-2)."""

import re
from pathlib import Path

import yaml

from ffcore.channels.formatting import TeamsFormatter
from ffcore.core.config import Settings

REPO = Path(__file__).resolve().parents[3]


def _public_server(conf: str) -> str:
    return conf.split("listen 9443 ssl;", 1)[1]


def test_15_3_r2_public_listener_caps_size_and_rate():
    conf = (REPO / "deploy" / "tls" / "nginx.conf").read_text("utf-8")
    http_block = conf.split("server {", 1)[0]
    zone = re.search(
        r"limit_req_zone \$binary_remote_addr zone=teams_public:\S+ rate=\S+;", http_block
    )
    assert zone, "the http block defines the teams_public rate zone"
    teams = (
        _public_server(conf).split("location = /channels/teams/messages {", 1)[1].split("}", 1)[0]
    )
    assert "client_max_body_size 1m;" in teams
    assert re.search(r"limit_req zone=teams_public burst=\d+ nodelay;", teams)
    assert "proxy_pass http://backend:8000/channels/teams/messages;" in teams  # unchanged


def test_15_3_r2_activity_size_is_a_setting(settings):
    assert settings.channel_teams_max_activity_bytes == 256 * 1024
    compose = yaml.safe_load((REPO / "deploy" / "docker-compose.yml").read_text("utf-8"))
    env = compose["x-app-env"]
    assert env["CHANNEL_TEAMS_MAX_ACTIVITY_BYTES"] == "${CHANNEL_TEAMS_MAX_ACTIVITY_BYTES:-262144}"
    example = (REPO / ".env.example").read_text("utf-8")
    assert "\nCHANNEL_TEAMS_MAX_ACTIVITY_BYTES=262144\n" in example
    assert Settings.model_fields["channel_teams_max_activity_bytes"].metadata  # bounded


def test_15_3_r2_decided_card_name_cannot_make_a_link():
    activity = TeamsFormatter.decided_card("Approved by [x](https://evil.example) <at>y</at>.")
    text = activity["attachments"][0]["content"]["body"][0]["text"]
    assert "[x](https" not in text and "\\[x\\]" in text
    assert "<at" not in text.lower()
