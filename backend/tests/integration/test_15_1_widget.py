"""15-1: widget channels end to end on the real app (K-15-0001, K-15-0003).

Channel CRUD (admin, key once), the public embed setup, the intranet token exchange (every
refusal coded and audited, one-time jti, limits, Redis down 503), the widget session's scope,
the 06a run rule, and acceptance 1: the widget's answer and sources equal the 11 chat's.
"""

import json
import logging
import time
import uuid

import jwt
import pytest
import redis

from ffcore.channels import service
from tests.integration.conftest import audit_rows
from tests.integration.runs_fixtures import *  # noqa: F403 - fixtures
from tests.integration.runs_fixtures import InlineQueue, parse_sse, post_run, publish
from tests.integration.runtime_support import (
    Ports,
    ScriptedModel,
    ScriptedRetriever,
    definition,
    source,
    turn,
)

ORIGIN = "https://intranet.kurum.local"
ANSWER = "Fesih bildirim süresi 30 gündür [1]."


def _p(project_id, path=""):
    return f"/api/v1/projects/{project_id}{path}"


def _token(channel_id, key, email, **over):
    now = int(time.time())
    claims = {
        "iss": str(channel_id),
        "aud": "ffcore-widget",
        "sub": f"intranet-{email}",
        "email": email,
        "iat": now,
        "exp": now + 120,
        "jti": uuid.uuid4().hex,
        **over,
    }
    return jwt.encode({k: v for k, v in claims.items() if v is not None}, key, algorithm="HS256")


@pytest.fixture(autouse=True)
def _clean_counters():
    client = redis.Redis.from_url(__import__("os").environ["REDIS_URL"])
    for key in client.scan_iter("ffcore:channels:*"):
        client.delete(key)
    yield
    client.close()


@pytest.fixture
def widget(make_project, make_user, client_factory, pg, harness, use_queue, settings):
    """A project, a published agent, an admin who adds a widget channel, a `user` member."""
    project_id = make_project()
    _, admin_email = make_user(memberships={project_id: ("admin", "edit")})
    user_id, user_email = make_user(memberships={project_id: ("user", "edit")})
    publish(pg, project_id, definition())
    model = ScriptedModel(*(turn(ANSWER) for _ in range(6)))
    use_queue(InlineQueue(harness, Ports(model, ScriptedRetriever([source()]))))
    admin = client_factory(admin_email)
    created = admin.post(
        _p(project_id, "/channels"),
        json={
            "kind": "widget",
            "name": "Intranet",
            "agent_key": "asistan",
            "allowed_origins": [ORIGIN],
            "greeting": "Merhaba",
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    return {
        "project_id": project_id,
        "channel_id": body["id"],
        "key": body["signing_key"],
        "admin": admin,
        "user_id": user_id,
        "user_email": user_email,
        "client_factory": client_factory,
        "make_user": make_user,
        "pg": pg,
    }


def _exchange(client, channel_id, token):
    return client.post("/api/v1/auth/exchange", json={"channel_id": channel_id, "token": token})


def _session(w, email=None):
    anon = w["client_factory"]()
    response = _exchange(
        anon, w["channel_id"], _token(w["channel_id"], w["key"], email or w["user_email"])
    )
    assert response.status_code == 200, response.text
    return anon, response.json()


def _bearer(body):
    return {"Authorization": f"Bearer {body['access_token']}"}


def _widget_run(client, w, headers, **body):
    with client.stream(
        "POST",
        _p(w["project_id"], "/agents/asistan/runs"),
        json={"input": "Fesih süresi nedir?", "channel": "widget", **body},
        headers=headers,
    ) as response:
        assert response.status_code == 200, response.read()
        return parse_sse(response.iter_lines())


# --- channels (console) ---------------------------------------------------------------------


def test_15_1_signing_key_once_and_encrypted(widget):
    w = widget
    got = w["admin"].get(_p(w["project_id"], f"/channels/{w['channel_id']}"))
    assert got.status_code == 200
    assert "signing_key" not in got.json() and got.json()["allowed_origins"] == [ORIGIN]
    listed = w["admin"].get(_p(w["project_id"], "/channels")).json()["items"]
    assert w["key"] not in json.dumps(listed)
    stored = (
        w["pg"]
        .execute(
            "SELECT secret_encrypted, config::text FROM channels WHERE id = %s", (w["channel_id"],)
        )
        .fetchone()
    )
    assert w["key"].encode() not in bytes(stored[0]) and w["key"] not in stored[1]
    (row,) = audit_rows(w["pg"], "create_channel", project=w["project_id"])
    assert w["key"] not in json.dumps(row[2]) and row[2]["signing_key"] == "***"


def test_15_1_channels_admin_only_to_change(widget):
    w = widget
    _, dev = w["make_user"](memberships={w["project_id"]: ("developer", "edit")})
    developer = w["client_factory"](dev)
    assert developer.get(_p(w["project_id"], "/channels")).status_code == 200
    refused = developer.post(
        _p(w["project_id"], "/channels"),
        json={"kind": "widget", "name": "B", "agent_key": "asistan", "allowed_origins": [ORIGIN]},
    )
    assert refused.status_code == 403
    assert (
        developer.post(_p(w["project_id"], f"/channels/{w['channel_id']}/rotate-key")).status_code
        == 403
    )


@pytest.mark.parametrize(
    ("body", "code"),
    [
        # Slack and Teams: creatable since 15-3 in llmaas, 422 in airgap (test_15_3_*).
        ({"allowed_origins": []}, "channel_origins_required"),
        ({"allowed_origins": ["https://*.kurum.local"]}, "channel_origin_invalid"),
        ({"allowed_origins": ["http://intranet.kurum.local"]}, "channel_origin_http_refused"),
    ],
)
def test_15_1_create_refusals(widget, body, code):
    w = widget
    payload = {"kind": "widget", "name": "B", "agent_key": "asistan", "allowed_origins": [ORIGIN]}
    response = w["admin"].post(_p(w["project_id"], "/channels"), json={**payload, **body})
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == code


def test_15_1_channel_kinds_follow_the_profile(widget, settings):
    items = {i["kind"]: i for i in widget["admin"].get("/api/v1/channel-kinds").json()["items"]}
    assert items["widget"] == {"kind": "widget", "available": True, "creatable": True}
    llmaas = settings.deploy_profile == "llmaas"
    assert items["slack"]["available"] is llmaas and items["teams"]["available"] is llmaas
    assert items["slack"]["creatable"] is llmaas and items["mattermost"]["available"]


def test_15_1_embed_is_public_and_carries_no_secret(widget):
    w = widget
    anon = w["client_factory"]()
    response = anon.get(f"/api/v1/widget/{w['channel_id']}/embed")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["allowed_origins"] == [ORIGIN] and body["agent_key"] == "asistan"
    assert body["greeting"] == "Merhaba" and body["status"] == "active"
    assert w["key"] not in response.text
    assert anon.get(f"/api/v1/widget/{uuid.uuid4()}/embed").status_code == 404


# --- exchange ---------------------------------------------------------------------------------


def test_15_1_exchange_gives_a_scoped_session(widget):
    w = widget
    _, body = _session(w)
    assert body["token_type"] == "bearer" and body["expires_in"] == 900
    assert body["agent_key"] == "asistan" and body["project_id"] == str(w["project_id"])
    assert [m["project_id"] for m in body["me"]["memberships"]] == [str(w["project_id"])]
    (row,) = [r for r in audit_rows(w["pg"], "channel.exchange", project=w["project_id"])]
    assert row[1] == "success"
    identity = (
        w["pg"]
        .execute(
            "SELECT user_id, verified_at, email_hint FROM channel_identities WHERE channel_id = %s",
            (w["channel_id"],),
        )
        .fetchone()
    )
    assert identity[0] == w["user_id"] and identity[1] is not None
    assert identity[2].startswith(w["user_email"][0]) and "***@" in identity[2]


@pytest.mark.parametrize(
    "case", ["signature", "issuer", "expired", "lifetime", "alg_none", "garbage", "no_email"]
)
def test_15_1_exchange_rejects_bad_tokens(widget, case):
    w = widget
    cid, key, email = w["channel_id"], w["key"], w["user_email"]
    now = int(time.time())
    token = {
        "signature": lambda: _token(cid, "another-dummy-key-0123456789-0123456789", email),
        "issuer": lambda: _token(str(uuid.uuid4()), key, email),
        "expired": lambda: _token(cid, key, email, iat=now - 400, exp=now - 300),
        "lifetime": lambda: _token(cid, key, email, exp=now + 3600),
        "alg_none": lambda: jwt.encode(
            {
                "iss": cid,
                "aud": "ffcore-widget",
                "email": email,
                "iat": now,
                "exp": now + 60,
                "jti": "x",
            },
            None,
            algorithm="none",
        ),
        "garbage": lambda: "not-a-token",
        "no_email": lambda: _token(cid, key, None),
    }[case]()
    response = _exchange(w["client_factory"](), cid, token)
    assert response.status_code == 401, response.text
    assert response.json()["error"]["code"] == "widget_token_invalid"
    rows = audit_rows(w["pg"], "channel.exchange", outcome="denied", project=w["project_id"])
    assert rows and rows[-1][2]["reason"].startswith("widget_token_")


def test_15_1_exchange_token_is_single_use_and_ttl_follows_exp(widget):
    w = widget
    token = _token(w["channel_id"], w["key"], w["user_email"])
    anon = w["client_factory"]()
    assert _exchange(anon, w["channel_id"], token).status_code == 200
    again = _exchange(anon, w["channel_id"], token)
    assert again.status_code == 401
    rows = audit_rows(w["pg"], "channel.exchange", outcome="denied", project=w["project_id"])
    assert rows[-1][2]["reason"] == "widget_token_replayed"
    client = redis.Redis.from_url(__import__("os").environ["REDIS_URL"])
    (key,) = list(client.scan_iter(f"ffcore:channels:jti:{w['channel_id']}:*"))
    ttl = client.ttl(key)
    client.close()
    # exp is now + 120 s; the key lives until exp plus the 30 s clock allowance, no longer.
    assert 0 < ttl <= 150


def test_15_1_exchange_redis_down_is_503(widget, app, settings):
    from pydantic import SecretStr

    from ffcore.core.config import get_settings

    down = settings.model_copy(update={"redis_url": SecretStr("redis://127.0.0.1:1/0")})
    app.dependency_overrides[get_settings] = lambda: down
    try:
        response = _exchange(
            widget["client_factory"](),
            widget["channel_id"],
            _token(widget["channel_id"], widget["key"], widget["user_email"]),
        )
    finally:
        app.dependency_overrides[get_settings] = lambda: settings
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "channel_backend_unavailable"


def test_15_1_exchange_unmatched_is_polite_listed_and_keeps_no_email(widget, caplog):
    w = widget
    stranger = "yabanci.kisi@kurum.example"
    rule = w["admin"].post(
        _p(w["project_id"], "/alert-rules"),
        json={"kind": "channel_identity_unmatched", "channel": "ui"},
    )
    assert rule.status_code == 201, rule.text
    caplog.set_level(logging.DEBUG)
    response = _exchange(
        w["client_factory"](), w["channel_id"], _token(w["channel_id"], w["key"], stranger)
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "channel_identity_unmatched"
    listed = (
        w["admin"]
        .get(_p(w["project_id"], f"/channels/{w['channel_id']}/identities?unmatched=true"))
        .json()["items"]
    )
    assert [i["email_hint"] for i in listed] == ["y***@kurum.example"]
    assert listed[0]["user_id"] is None
    channel = w["admin"].get(_p(w["project_id"], f"/channels/{w['channel_id']}")).json()
    assert channel["unmatched_identities"] == 1
    # K-15-0003 (d): no raw e-mail in channel_identities, in the audit rows or in the log.
    dump = (
        w["pg"]
        .execute("SELECT coalesce(string_agg(t::text, ' '), '') FROM channel_identities t")
        .fetchone()[0]
    )
    audit = (
        w["pg"]
        .execute(
            "SELECT coalesce(string_agg(after::text, ' '), '') FROM audit_events"
            " WHERE resource_id = %s",
            (w["channel_id"],),
        )
        .fetchone()[0]
    )
    assert stranger not in dump and stranger not in audit and stranger not in caplog.text
    # K-15-0004 A: the project's admins are told (03c alert; channel name and count only).
    (payload,) = (
        w["pg"]
        .execute(
            "SELECT payload FROM alerts WHERE kind = 'channel_identity_unmatched'"
            " AND project_id = %s",
            (w["project_id"],),
        )
        .fetchone()
    )
    assert payload == {"channel_id": w["channel_id"], "channel": "Intranet", "unmatched": 1}
    # Once per channel and hour: a second stranger in the same hour adds no alert.
    _exchange(
        w["client_factory"](),
        w["channel_id"],
        _token(w["channel_id"], w["key"], "ikinci@kurum.example"),
    )
    count = (
        w["pg"]
        .execute(
            "SELECT count(*) FROM alerts WHERE kind = 'channel_identity_unmatched'"
            " AND project_id = %s",
            (w["project_id"],),
        )
        .fetchone()[0]
    )
    assert count == 1


def test_15_1_exchange_not_member_and_disabled(widget):
    w = widget
    _, outsider = w["make_user"]()
    response = _exchange(
        w["client_factory"](), w["channel_id"], _token(w["channel_id"], w["key"], outsider)
    )
    assert (response.status_code, response.json()["error"]["code"]) == (403, "channel_not_member")
    w["admin"].patch(
        _p(w["project_id"], f"/channels/{w['channel_id']}"), json={"status": "disabled"}
    )
    response = _exchange(
        w["client_factory"](), w["channel_id"], _token(w["channel_id"], w["key"], w["user_email"])
    )
    assert (response.status_code, response.json()["error"]["code"]) == (403, "channel_disabled")


def test_15_1_rotated_key_refuses_old_tokens(widget):
    w = widget
    rotated = w["admin"].post(_p(w["project_id"], f"/channels/{w['channel_id']}/rotate-key"))
    assert rotated.status_code == 200 and rotated.json()["signing_key"] != w["key"]
    old = _exchange(
        w["client_factory"](), w["channel_id"], _token(w["channel_id"], w["key"], w["user_email"])
    )
    assert old.status_code == 401
    new = _exchange(
        w["client_factory"](),
        w["channel_id"],
        _token(w["channel_id"], rotated.json()["signing_key"], w["user_email"]),
    )
    assert new.status_code == 200


def test_15_1_exchange_limits_per_address_and_channel(widget, monkeypatch):
    from ffcore.channels import kinds

    w = widget
    monkeypatch.setattr(kinds, "EXCHANGE_PER_IP_PER_MIN", 2)
    anon = w["client_factory"]()
    codes = [
        _exchange(
            anon, w["channel_id"], _token(w["channel_id"], w["key"], w["user_email"])
        ).status_code
        for _ in range(3)
    ]
    assert codes == [200, 200, 429]
    rows = audit_rows(w["pg"], "channel.exchange", outcome="denied")
    assert rows[-1][2]["reason"] == "ip_limit"

    monkeypatch.setattr(kinds, "EXCHANGE_PER_IP_PER_MIN", 1000)
    w["admin"].patch(
        _p(w["project_id"], f"/channels/{w['channel_id']}"), json={"rate_limit_per_min": 1}
    )
    _clean = redis.Redis.from_url(__import__("os").environ["REDIS_URL"])
    for key in _clean.scan_iter("ffcore:channels:rate:*"):
        _clean.delete(key)
    _clean.close()
    first = _exchange(anon, w["channel_id"], _token(w["channel_id"], w["key"], w["user_email"]))
    second = _exchange(anon, w["channel_id"], _token(w["channel_id"], w["key"], w["user_email"]))
    assert (first.status_code, second.status_code) == (200, 429)
    rows = audit_rows(w["pg"], "channel.exchange", outcome="denied", project=w["project_id"])
    assert rows[-1][2]["reason"] == "channel_limit"


# --- the widget session -----------------------------------------------------------------------


def test_15_1_widget_same_answer_and_sources_as_chat(widget):
    """Acceptance 1: the widget asks through the same run path as the 11 chat."""
    w = widget
    chat = w["client_factory"](w["user_email"])
    chat_events = post_run(chat, w["project_id"], input="Fesih süresi nedir?")
    anon, body = _session(w)
    widget_events = _widget_run(anon, w, _bearer(body))

    def answer_and_sources(events):
        return [(name, data) for _, name, data in events if name in ("token", "sources")]

    assert answer_and_sources(widget_events) == answer_and_sources(chat_events)
    assert any(name == "sources" for name, _ in answer_and_sources(widget_events))
    assert widget_events[-1][1] == chat_events[-1][1] == "done"
    run_id = widget_events[0][2]["run_id"]
    channel = w["pg"].execute("SELECT channel FROM runs WHERE id = %s", (run_id,)).fetchone()[0]
    assert channel == "widget"
    stored = (
        w["pg"]
        .execute("SELECT content FROM messages WHERE run_id = %s AND role = 'assistant'", (run_id,))
        .fetchone()[0]
    )
    assert stored == ANSWER
    (row,) = [
        r
        for r in audit_rows(w["pg"], "start_run", project=w["project_id"])
        if r[2].get("channel") == "widget"
    ]
    assert row[2]["channel_id"] == w["channel_id"]
    stats = w["admin"].get(_p(w["project_id"], f"/channels/{w['channel_id']}/stats")).json()
    assert stats == {"window_hours": 24, "runs": 1, "failed": 0}
    # The run's own reads go through the same session.
    headers = _bearer(body)
    assert anon.get(_p(w["project_id"], f"/runs/{run_id}"), headers=headers).status_code == 200
    events = anon.get(_p(w["project_id"], f"/runs/{run_id}/events"), headers=headers)
    assert events.status_code == 200


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/channels"),
        ("GET", "/conversations"),
        ("GET", "/runs"),
        ("GET", "/approvals"),
        ("GET", "/memories"),
    ],
)
def test_15_1_widget_session_reaches_only_its_chat(widget, method, path):
    w = widget
    anon, body = _session(w)
    response = anon.request(method, _p(w["project_id"], path), headers=_bearer(body))
    assert response.status_code == 403, response.text
    assert response.json()["error"]["code"] == "widget_scope"
    me = anon.get("/api/v1/auth/me", headers=_bearer(body))
    assert me.json()["error"]["code"] == "widget_scope"
    assert audit_rows(w["pg"], "channel.scope_denied", project=w["project_id"])


def test_15_1_widget_channel_rules_on_the_run_route(widget, pg):
    w = widget
    anon, body = _session(w)
    forced = anon.post(
        _p(w["project_id"], "/agents/asistan/runs"),
        json={"input": "x", "channel": "chat"},
        headers=_bearer(body),
    )
    assert (forced.status_code, forced.json()["error"]["code"]) == (403, "widget_channel_forced")
    publish(pg, w["project_id"], definition(), key="baska")
    other = anon.post(
        _p(w["project_id"], "/agents/baska/runs"),
        json={"input": "x", "channel": "widget"},
        headers=_bearer(body),
    )
    assert (other.status_code, other.json()["error"]["code"]) == (403, "widget_scope")
    console = w["client_factory"](w["user_email"]).post(
        _p(w["project_id"], "/agents/asistan/runs"), json={"input": "x", "channel": "widget"}
    )
    assert console.status_code == 403
    assert console.json()["error"]["code"] == "widget_channel_needs_widget_session"


def test_15_1_widget_run_counts_against_the_channel_limit(widget, monkeypatch):
    # A new minute is a new counter: the three requests below must not fall on both sides of one.
    monkeypatch.setattr(service, "WINDOW_S", 86_400)
    w = widget
    w["admin"].patch(
        _p(w["project_id"], f"/channels/{w['channel_id']}"), json={"rate_limit_per_min": 2}
    )
    anon, body = _session(w)  # 1: the exchange
    _widget_run(anon, w, _bearer(body))  # 2: the run
    refused = anon.post(
        _p(w["project_id"], "/agents/asistan/runs"),
        json={"input": "x", "channel": "widget"},
        headers=_bearer(body),
    )
    assert (refused.status_code, refused.json()["error"]["code"]) == (429, "channel_rate_limited")
    assert audit_rows(w["pg"], "channel.rate_limited", project=w["project_id"])


def test_15_1_widget_read_only_user_chats_but_cannot_decide(widget, pg):
    """07 rules apply through the widget: read access chats, an approval needs edit."""
    w = widget
    _, reader = w["make_user"](memberships={w["project_id"]: ("analyst", "read")})
    anon, body = _session(w, reader)
    events = _widget_run(anon, w, _bearer(body))
    assert [e for e in events if e[1] == "done"]
    # r1: an approval of its own widget run (an unknown id is widget_scope since r2).
    own_run = events[0][2]["run_id"]
    decided = anon.post(
        _p(w["project_id"], f"/approvals/{_approval_on(pg, own_run)}/approve"),
        json={"note": None},
        headers=_bearer(body),
    )
    assert (decided.status_code, decided.json()["error"]["code"]) == (403, "read_only_access")


def test_15_1_disabled_or_deleted_channel_drops_open_sessions(widget):
    w = widget
    anon, body = _session(w)
    path = _p(w["project_id"], f"/channels/{w['channel_id']}")
    w["admin"].patch(path, json={"status": "disabled"})
    response = anon.post(
        _p(w["project_id"], "/agents/asistan/runs"),
        json={"input": "x", "channel": "widget"},
        headers=_bearer(body),
    )
    assert response.status_code == 401
    w["admin"].patch(path, json={"status": "active"})
    assert w["admin"].delete(path).status_code == 204
    response = anon.get(_p(w["project_id"], f"/runs/{uuid.uuid4()}"), headers=_bearer(body))
    assert response.status_code == 401


def test_15_1_read_mode_get_parity(widget):
    """Read access sees every channel GET exactly as edit access (03a parity; the list is
    test_03a_2_read_mode_get_parity)."""
    w = widget
    _, reader = w["make_user"](memberships={w["project_id"]: ("admin", "read")})
    read = w["client_factory"](reader)
    base = _p(w["project_id"], f"/channels/{w['channel_id']}")
    for path in (base, f"{base}/identities", f"{base}/stats"):
        edit_answer, read_answer = w["admin"].get(path), read.get(path)
        assert edit_answer.status_code == read_answer.status_code == 200, path
        assert edit_answer.json() == read_answer.json(), path


# --- r1 MAJOR-1 (K-15-0009 A): the session reaches only its own widget runs of its agent --------


def _approval_on(pg, run_id):
    approval_id = uuid.uuid4()
    pg.execute(
        "INSERT INTO approvals (id, project_id, run_id, tool_call_id, action, arguments,"
        " args_hash, status, assigned_role, expires_at, created_by)"
        " SELECT %s, project_id, id, 'tc-1', 'desk__close', '{}'::jsonb, %s, 'pending',"
        " 'analyst', now() + interval '1 hour', 't' FROM runs WHERE id = %s",
        (approval_id, "a" * 64, run_id),
    )
    return approval_id


def _status_and_code(response):
    try:
        code = (response.json().get("error") or {}).get("code")
    except ValueError:
        code = None
    return response.status_code, code


def _run_calls(project_id, run_id):
    r = _p(project_id, f"/runs/{run_id}")
    return [
        ("GET", r),
        ("GET", f"{r}/events"),
        ("GET", f"{r}/stream"),
        ("GET", f"{r}/sources/{uuid.uuid4()}"),
        ("POST", f"{r}/cancel"),
        ("POST", f"{r}/feedback"),
        ("POST", f"{r}/resume"),
    ]


def test_15_1_widget_session_cannot_reach_other_runs(widget, pg):
    w = widget
    pid = w["project_id"]
    # The same user's console chat run with the same agent, and a run of another agent.
    chat = w["client_factory"](w["user_email"])
    console_events = post_run(chat, pid, input="Konsoldan soru")
    console_run = console_events[0][2]["run_id"]
    console_conversation = console_events[0][2]["conversation_id"]
    publish(pg, pid, definition(), key="baska")
    other_agent_run = post_run(chat, pid, key="baska")[0][2]["run_id"]
    # Another member's widget run.
    _, other_email = w["make_user"](memberships={pid: ("user", "edit")})
    other, other_body = _session(w, other_email)
    other_run = _widget_run(other, w, _bearer(other_body))[0][2]["run_id"]

    anon, body = _session(w)
    headers = _bearer(body)
    for run_id in (console_run, other_agent_run, other_run, str(uuid.uuid4())):
        for method, path in _run_calls(pid, run_id):
            body_json = {} if method == "POST" else None
            response = anon.request(method, path, headers=headers, json=body_json)
            assert _status_and_code(response) == (403, "widget_scope"), (path, response.text)
    messages = anon.get(_p(pid, f"/conversations/{console_conversation}/messages"), headers=headers)
    assert _status_and_code(messages) == (403, "widget_scope")
    rows = audit_rows(pg, "channel.scope_denied", project=pid)
    assert any(r[2].get("reason") == "resource_not_in_channel" for r in rows)

    # Its own widget run and conversation stay open.
    own = _widget_run(anon, w, headers)
    own_run, own_conversation = own[0][2]["run_id"], own[0][2]["conversation_id"]
    assert anon.get(_p(pid, f"/runs/{own_run}"), headers=headers).status_code == 200
    assert anon.get(_p(pid, f"/runs/{own_run}/events"), headers=headers).status_code == 200
    own_messages = anon.get(_p(pid, f"/conversations/{own_conversation}/messages"), headers=headers)
    assert own_messages.status_code == 200

    # r2 MINOR-1: a new widget question cannot continue the console conversation, only its own.
    start = _p(pid, "/agents/asistan/runs")
    into_console = anon.post(
        start,
        json={"input": "Devam", "channel": "widget", "conversation_id": console_conversation},
        headers=headers,
    )
    assert _status_and_code(into_console) == (403, "widget_scope"), into_console.text
    continued = _widget_run(anon, w, headers, conversation_id=own_conversation)
    assert continued[0][2]["conversation_id"] == own_conversation


def test_15_1_widget_approver_cannot_decide_outside_the_channel(widget, pg):
    w = widget
    pid = w["project_id"]
    _, analyst = w["make_user"](memberships={pid: ("analyst", "edit")})
    console = w["client_factory"](analyst)
    console_run = post_run(console, pid)[0][2]["run_id"]
    publish(pg, pid, definition(), key="baska")
    other_agent_run = post_run(console, pid, key="baska")[0][2]["run_id"]
    anon, body = _session(w, analyst)
    headers = _bearer(body)
    own_run = _widget_run(anon, w, headers)[0][2]["run_id"]
    for run_id in (console_run, other_agent_run):
        approval = _approval_on(pg, run_id)
        for verb in ("approve", "reject"):
            response = anon.post(
                _p(pid, f"/approvals/{approval}/{verb}"), json={"note": None}, headers=headers
            )
            assert _status_and_code(response) == (403, "widget_scope"), (run_id, verb)
    unknown = anon.post(
        _p(pid, f"/approvals/{uuid.uuid4()}/approve"), json={"note": None}, headers=headers
    )
    assert _status_and_code(unknown) == (403, "widget_scope")
    # Its own widget run's approval passes the scope; 07 decides the rest.
    own = anon.post(
        _p(pid, f"/approvals/{_approval_on(pg, own_run)}/approve"),
        json={"note": None},
        headers=headers,
    )
    assert _status_and_code(own)[1] != "widget_scope", own.text


# --- r1 MINOR-1 (K-15-0009 A): bad tokens do not spend the channel's bucket ---------------------


def test_15_1_bad_tokens_do_not_lock_the_channel(widget):
    w = widget
    w["admin"].patch(
        _p(w["project_id"], f"/channels/{w['channel_id']}"), json={"rate_limit_per_min": 2}
    )
    anon = w["client_factory"]()
    for _ in range(5):
        junk = _token(w["channel_id"], "another-dummy-key-0123456789-0123456789", "x@y.test")
        assert _exchange(anon, w["channel_id"], junk).status_code == 401
    valid = _exchange(anon, w["channel_id"], _token(w["channel_id"], w["key"], w["user_email"]))
    assert valid.status_code == 200, valid.text
