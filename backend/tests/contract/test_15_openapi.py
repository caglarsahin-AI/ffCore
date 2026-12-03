"""15-1: the committed OpenAPI draft (`backend/openapi/15.yaml`) equals what the app serves; the
06a change is additive (RunCreate.channel gains `widget`) and the signing key appears only in
the creation and rotation answers."""

from pathlib import Path

import yaml

from ffcore.api.openapi_export import render

DRAFT = Path(__file__).resolve().parents[2] / "openapi" / "15.yaml"
REGENERATE = "python -m ffcore.api.openapi_export 15 > openapi/15.yaml"
C = "/api/v1/projects/{project_id}/channels"

EXPECTED = {
    "/api/v1/channel-kinds": {"get"},
    C: {"get", "post"},
    C + "/{channel_id}": {"get", "patch", "delete"},
    C + "/{channel_id}/rotate-key": {"post"},
    C + "/{channel_id}/identities": {"get"},
    C + "/{channel_id}/stats": {"get"},
    C + "/{channel_id}/test": {"post"},  # 15-2: Mattermost connection test
    "/api/v1/widget/{channel_id}/embed": {"get"},
    "/api/v1/auth/exchange": {"post"},
    "/api/v1/channels/{channel_id}/mattermost/actions": {"post"},  # 15-2: called by Mattermost
    "/channels/teams/messages": {"post"},  # 15-3: called by Bot Framework (outside /api/v1)
}


def test_15_openapi_draft_matches_app():
    assert DRAFT.exists(), f"missing {DRAFT}; regenerate with: {REGENERATE}"
    assert DRAFT.read_text(encoding="utf-8") == render("15"), f"draft drifted; run: {REGENERATE}"


def test_15_openapi_paths():
    spec = yaml.safe_load(render("15"))
    assert {p: set(m) for p, m in spec["paths"].items()} == EXPECTED


def test_15_06a_run_channel_gains_widget_additively():
    schemas = yaml.safe_load(render("06a"))["components"]["schemas"]
    channel = schemas["RunCreate"]["properties"]["channel"]
    assert set(channel["enum"]) == {"chat", "test", "widget"}
    assert channel["default"] == "chat"
    assert "channel" not in schemas["RunCreate"].get("required", [])


def test_15_signing_key_only_in_created_answers():
    schemas = yaml.safe_load(render("15"))["components"]["schemas"]
    holders = {n for n, s in schemas.items() if "signing_key" in s.get("properties", {})}
    assert holders == {"ChannelCreated"}
    for name in ("ChannelOut", "WidgetEmbed", "WidgetSession", "ChannelIdentityOut"):
        props = schemas[name]["properties"]
        assert not {"signing_key", "secret", "secret_encrypted", "email"} & set(props), name
