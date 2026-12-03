"""15-1: allowed origins (fail-closed, K-15-0001 karar 4), kind availability per profile, the
widget session's path scope, and the widget assets carry no external address (airgap)."""

import re
import uuid
from pathlib import Path

import pytest

from ffcore.channels import kinds, scope
from ffcore.channels.origins import OriginRefused, normalize_origins
from ffcore.core.config import Settings
from tests.dummy import OBO_SECRET, SERVICE_TOKEN, SETTINGS_03A

REPO = Path(__file__).resolve().parents[3]


def _settings(profile="llmaas", internal=()):
    return Settings(
        deploy_profile=profile,
        offline=profile == "airgap",
        service_token=SERVICE_TOKEN,
        obo_jwt_secret=OBO_SECRET,
        allowed_internal_hosts=list(internal),
        **SETTINGS_03A,
    )


# --- origins ---


def test_15_1_origins_normalized():
    out = normalize_origins(
        ["https://Intranet.Kurum.Local", "https://portal.kurum.local:8443/"], _settings()
    )
    assert out == ["https://intranet.kurum.local", "https://portal.kurum.local:8443"]


@pytest.mark.parametrize(
    ("value", "code"),
    [
        ([], "channel_origins_required"),
        (["*"], "channel_origin_invalid"),
        (["https://*.kurum.local"], "channel_origin_invalid"),
        (["https://intranet.kurum.local/sayfa"], "channel_origin_invalid"),
        (["https://intranet.kurum.local?x=1"], "channel_origin_invalid"),
        (["intranet.kurum.local"], "channel_origin_invalid"),
        (["ftp://intranet.kurum.local"], "channel_origin_invalid"),
        (["https://user@intranet.kurum.local"], "channel_origin_invalid"),
        (["http://intranet.kurum.local"], "channel_origin_http_refused"),
        (["https://a.example 'self'"], "channel_origin_invalid"),
        (["https://a.example;script-src"], "channel_origin_invalid"),
    ],
)
def test_15_1_origins_refused(value, code):
    with pytest.raises(OriginRefused) as refused:
        normalize_origins(value, _settings())
    assert refused.value.code == code


def test_15_1_origins_http_only_for_internal_hosts():
    settings = _settings(internal=["intranet.kurum.local"])
    assert normalize_origins(["http://intranet.kurum.local:8080"], settings) == [
        "http://intranet.kurum.local:8080"
    ]
    with pytest.raises(OriginRefused):
        normalize_origins(["http://other.kurum.local"], settings)


def test_15_1_origins_deduplicated_and_bounded():
    many = [f"https://h{i}.kurum.local" for i in range(kinds.MAX_ORIGINS + 1)]
    with pytest.raises(OriginRefused) as refused:
        normalize_origins(many, _settings())
    assert refused.value.code == "channel_origins_too_many"
    assert normalize_origins(["https://a.local", "https://A.local/"], _settings()) == [
        "https://a.local"
    ]


# --- kinds per profile (a configuration value, not an `if profile` branch) ---


@pytest.mark.parametrize("profile", ["llmaas", "airgap"])
def test_15_1_widget_available_in_both_profiles(profile):
    assert kinds.available("widget", _settings(profile))


def test_15_1_slack_teams_llmaas_only_and_not_in_this_slice():
    for kind in ("slack", "teams"):
        assert kinds.PROFILES[kind] == ("llmaas",)
        assert not kinds.available(kind, _settings("airgap"))
    # 15-1 built the widget, 15-2 Mattermost, 15-3 Slack and Teams (llmaas only, above).
    assert kinds.CREATABLE == ("widget", "mattermost", "slack", "teams")
    assert kinds.PROFILES["mattermost"] == ("llmaas", "airgap")


# --- the widget session's scope (K-15-0001 karar 5: only the chat's own run calls) ---

PID = str(uuid.uuid4())
RUN = str(uuid.uuid4())
CONV = str(uuid.uuid4())
APPROVAL = str(uuid.uuid4())
P = f"/api/v1/projects/{PID}"


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", f"{P}/agents/asistan/runs"),
        ("GET", f"{P}/runs/{RUN}"),
        ("GET", f"{P}/runs/{RUN}/events"),
        ("GET", f"{P}/runs/{RUN}/stream"),
        ("GET", f"{P}/runs/{RUN}/sources/{uuid.uuid4()}"),
        ("POST", f"{P}/runs/{RUN}/resume"),
        ("POST", f"{P}/runs/{RUN}/feedback"),
        ("POST", f"{P}/runs/{RUN}/cancel"),
        ("GET", f"{P}/conversations/{CONV}/messages"),
        ("POST", f"{P}/approvals/{APPROVAL}/approve"),
        ("POST", f"{P}/approvals/{APPROVAL}/reject"),
    ],
)
def test_15_1_scope_allows_chat_calls(method, path):
    assert scope.allowed(method, path, project_id=PID, agent_key="asistan")


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", f"{P}/agents/baska/runs"),
        ("POST", f"/api/v1/projects/{uuid.uuid4()}/agents/asistan/runs"),
        ("GET", f"{P}/runs"),
        ("GET", f"{P}/conversations"),
        ("DELETE", f"{P}/conversations/{CONV}"),
        ("GET", f"{P}/approvals"),
        ("GET", f"{P}/channels"),
        ("GET", "/api/v1/auth/me"),
        ("POST", "/api/v1/auth/logout"),
        ("GET", f"{P}/memories"),
        ("GET", f"{P}/runs/{RUN}/../../channels"),
        ("GET", f"{P}/agents/asistan"),
        ("POST", "/v1/chat/completions"),
    ],
)
def test_15_1_scope_refuses_everything_else(method, path):
    assert not scope.allowed(method, path, project_id=PID, agent_key="asistan")


# --- airgap: the widget loads nothing from outside the FFCore origin (acceptance 1b) ---

WIDGET_SOURCES = [
    REPO / "frontend" / "public" / "widget" / "ffcore-widget.js",
    *sorted((REPO / "frontend" / "app" / "(widget)").rglob("*.ts*")),
    *sorted((REPO / "frontend" / "components" / "widget").rglob("*.ts*")),
]
ABSOLUTE_URL = re.compile(r"""["'`(]\s*(?:https?:)?//[A-Za-z0-9]""")


def test_15_1_widget_sources_exist():
    assert WIDGET_SOURCES[0].is_file()
    assert len(WIDGET_SOURCES) >= 3


@pytest.mark.parametrize("path", WIDGET_SOURCES, ids=lambda p: p.name)
def test_15_1_widget_no_external_urls(path):
    text = path.read_text(encoding="utf-8")
    assert not ABSOLUTE_URL.findall(text), f"{path}: absolute URL in widget asset"


# r1 MAJOR-1: the matched rule names the resource the resolver must bind to the channel.
@pytest.mark.parametrize(
    ("method", "path", "expected"),
    [
        ("POST", f"{P}/agents/asistan/runs", ("start_run", None)),
        ("GET", f"{P}/runs/{RUN}", ("run", RUN)),
        ("GET", f"{P}/runs/{RUN}/stream", ("run", RUN)),
        ("POST", f"{P}/runs/{RUN}/cancel", ("run", RUN)),
        ("GET", f"{P}/conversations/{CONV}/messages", ("conversation", CONV)),
        ("POST", f"{P}/approvals/{APPROVAL}/reject", ("approval", APPROVAL)),
        ("GET", f"{P}/runs", None),
    ],
)
def test_15_1_scope_match_names_the_resource(method, path, expected):
    match = scope.match(method, path, project_id=PID, agent_key="asistan")
    assert (None if match is None else (match.rule, match.resource_id)) == expected
