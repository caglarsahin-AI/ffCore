"""15-3: a Microsoft Teams channel end to end on the real app, runtime and 07 (K-153-0001, S2 A).

POST /channels/teams/messages as Bot Framework calls it: a JWT signed with a local key pair whose
public half the test's OpenID metadata/JWKS serve (no network), the activity as Teams sends it.
The Bot Connector is an in-memory fake of `TeamsApi` (messages, card updates, member lookups).
Everything behind it is real and shared with Mattermost and Slack. Teams is llmaas only: in
airgap the channel cannot be created and the endpoint knows no bot (401).
"""

import asyncio
import json
import time
import uuid

import jwt
import pytest
import redis
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from ffcore.api import channel_actions, channel_teams
from ffcore.channels import adapters, teams, texts
from ffcore.channels.dialect import Target
from ffcore.channels.teams import ISSUER, OPENID_URL, BotAuth, TeamsCall, TeamsMember
from ffcore.core import db
from ffcore.models.channels import ChannelRow
from ffcore.runtime.state import ToolOutcome
from tests.integration.conftest import audit_rows
from tests.integration.runs_fixtures import *  # noqa: F403 - fixtures
from tests.integration.runs_fixtures import InlineQueue, publish
from tests.integration.runtime_support import (
    Ports,
    ScriptedModel,
    ScriptedRetriever,
    ScriptedTools,
    definition,
    source,
    turn,
)

ANSWER = "Fesih bildirim süresi 30 gündür [1]."
SQL_TOOL = "mcp-sql__run_sql"
APPROVAL = definition(
    knowledge=[],
    tools=[{"tool_key": "mcp-sql", "actions": ["run_sql"]}],
    approval={"actions": ["mcp-sql.run_sql"], "assign_to": "analyst"},
    limits={"max_tool_calls": 2},
)
TENANT = "tenant-kurum"
SERVICE = "https://smba.trafficmanager.net/emea/"
JWKS_URL = "https://login.botframework.com/v1/.well-known/keys"
PATH = "/channels/teams/messages"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _p(project_id, path=""):
    return f"/api/v1/projects/{project_id}{path}"


async def _fetch(url):
    if url == OPENID_URL:
        return {"issuer": ISSUER, "jwks_uri": JWKS_URL}
    if url == JWKS_URL:
        jwk = json.loads(RSAAlgorithm.to_jwk(KEY.public_key()))
        return {"keys": [{**jwk, "kid": "k1", "endorsements": ["msteams"]}]}
    raise AssertionError(url)


def _token(app_id, *, key=KEY, service=SERVICE, **claims) -> str:
    now = int(time.time())
    body = {"iss": ISSUER, "aud": app_id, "exp": now + 3600, "nbf": now - 60, "serviceurl": service}
    body.update(claims)
    return jwt.encode(body, key, algorithm="RS256", headers={"kid": "k1"})


class FakeConnector:
    """TeamsApi in memory: activities per conversation, card updates, Entra members."""

    def __init__(self):
        self.members: dict[str, TeamsMember] = {}
        self.sent: list[tuple[str, str, dict]] = []
        self.updates: list[tuple[str, str, str, dict]] = []

    def add(self, aad_id: str, email: str, tenant: str = TENANT) -> str:
        self.members[aad_id] = TeamsMember(aad_id, email, "", tenant)
        return aad_id

    async def member(self, service_url, conversation_id, member_id):
        if member_id not in self.members:
            raise teams.TeamsError("teams_request_failed", 404)
        return self.members[member_id]

    async def send(self, service_url, conversation_id, activity, reply_to=None):
        self.sent.append((service_url, conversation_id, activity))
        return f"sent-{len(self.sent)}"

    async def update(self, service_url, conversation_id, activity_id, activity):
        self.updates.append((service_url, conversation_id, activity_id, activity))

    async def aclose(self):
        pass

    def messages(self, conversation_id):
        return [a for _, c, a in self.sent if c == conversation_id and a.get("type") == "message"]


def _texts(activity: dict) -> str:
    found = [activity.get("text") or ""]

    def walk(node):
        if isinstance(node, dict):
            if node.get("type") == "TextBlock":
                found.append(node["text"])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(activity.get("attachments", []))
    return "\n".join(found)


def _submits(activity: dict) -> list[dict]:
    out = []

    def walk(node):
        if isinstance(node, dict):
            if node.get("type") == "Action.Submit":
                out.append(node)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(activity.get("attachments", []))
    return out


@pytest.fixture(autouse=True)
def _clean_counters():
    client = redis.Redis.from_url(__import__("os").environ["REDIS_URL"])
    for key in client.scan_iter("ffcore:channels:*"):
        client.delete(key)
    yield
    client.close()


@pytest.fixture
def tm(make_project, make_user, client_factory, pg, harness, use_queue, app, app_settings):
    project_id = make_project()
    _, admin_email = make_user(memberships={project_id: ("admin", "edit")})
    asker_id, asker_email = make_user(memberships={project_id: ("user", "edit")})
    _, analyst_email = make_user(memberships={project_id: ("analyst", "edit")})
    _, reader_email = make_user(memberships={project_id: ("analyst", "read")})
    publish(pg, project_id, definition())
    admin = client_factory(admin_email)
    app_id = str(uuid.uuid4())  # one bot per test: the endpoint finds its channel by audience
    created = admin.post(
        _p(project_id, "/channels"),
        json={
            "kind": "teams",
            "name": "Teams",
            "agent_key": "asistan",
            "app_id": app_id,
            "tenant_id": TENANT,
            "app_password": "dummy-teams-app-password",
            "locale": "tr",
        },
    )
    fake = FakeConnector()
    spawned: list = []
    app.dependency_overrides[channel_teams.bot_auth_dependency] = lambda: BotAuth(fetch=_fetch)
    app.dependency_overrides[channel_teams.teams_api_dependency] = lambda: (
        lambda channel, settings: fake
    )
    app.dependency_overrides[channel_actions.spawn_dependency] = lambda: spawned.append
    anon = client_factory()
    if app_settings.deploy_profile == "airgap":
        assert created.status_code == 422, created.text
        assert created.json()["error"]["code"] == "channel_kind_not_available"
        # nothing to answer for: the endpoint knows no such bot
        refused = anon.post(
            PATH,
            json=_activity(app_id, "aad-x", "x"),
            headers={"Authorization": f"Bearer {_token(app_id)}"},
        )
        assert refused.status_code == 401
        pytest.skip("Teams is llmaas only")
    assert created.status_code == 201, created.text
    return {
        "project_id": project_id,
        "channel_id": created.json()["id"],
        "created": created.json(),
        "app_id": app_id,
        "admin": admin,
        "admin_email": admin_email,
        "client_factory": client_factory,
        "anon": anon,
        "asker_id": asker_id,
        "fake": fake,
        "spawned": spawned,
        "asker": fake.add("aad-asker", asker_email),
        "analyst": fake.add("aad-analyst", analyst_email),
        "reader": fake.add("aad-reader", reader_email),
        "stranger": fake.add("aad-stranger", "nobody@elsewhere.test"),
        "pg": pg,
        "harness": harness,
        "use_queue": use_queue,
        "settings": app_settings,
    }


def _activity(app_id, aad_id, text, *, conversation="a:personal-1", kind="personal", **over):
    activity = {
        "type": "message",
        "id": f"act-{uuid.uuid4().hex[:8]}",
        "channelId": "msteams",
        "serviceUrl": SERVICE,
        "from": {"id": f"29:{aad_id}", "aadObjectId": aad_id, "name": aad_id},
        "recipient": {"id": f"28:{app_id}", "name": "Asistan"},
        "conversation": {"id": conversation, "conversationType": kind, "tenantId": TENANT},
        "channelData": {"tenant": {"id": TENANT}},
        "text": text,
    }
    activity.update(over)
    return activity


def _send(t, activity, *, token=None, headers=None):
    headers = (
        headers
        if headers is not None
        else {"Authorization": f"Bearer {token or _token(t['app_id'])}"}
    )
    return t["anon"].post(PATH, json=activity, headers=headers)


def _run_spawned(t):
    work, t["spawned"][:] = list(t["spawned"]), []

    async def go():
        return [await w for w in work]

    return asyncio.run(go())


def _answer_queue(t, *answers):
    model = ScriptedModel(*(turn(a) for a in (answers or (ANSWER,) * 6)))
    return t["use_queue"](InlineQueue(t["harness"], Ports(model, ScriptedRetriever([source()]))))


def _ask(t, who, text="Fesih süresi nedir?", **over):
    activity = _activity(t["app_id"], who, text, **over)
    response = _send(t, activity)
    assert response.status_code == 200, response.text
    results = _run_spawned(t)
    return activity, (results[0] if results else None)


def _tr(key, **values):
    return texts.text("tr", key, **values)


# --- the endpoint's gate ------------------------------------------------------------------------


def test_15_3_teams_unsigned_request_is_401(tm):
    """Acceptance: an unsigned request from "Teams" is refused with 401 (and audited)."""
    t = tm
    response = _send(t, _activity(t["app_id"], t["asker"], "x"), headers={})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "teams_token_missing"
    assert not t["spawned"] and not t["fake"].sent
    rows = (
        t["pg"]
        .execute(
            "SELECT after FROM audit_events WHERE action = 'channel.teams_token_missing' "
            "ORDER BY ts DESC LIMIT 1"
        )
        .fetchone()
    )
    assert rows is not None and rows[0]["kind"] == "teams"


@pytest.mark.parametrize(
    ("token", "code"),
    [
        (lambda t: _token(t["app_id"], key=OTHER), "teams_token_invalid"),
        (lambda t: _token(t["app_id"], exp=int(time.time()) - 3600), "teams_token_invalid"),
        (lambda t: _token(str(uuid.uuid4())), "teams_bot_unknown"),
        (
            lambda t: _token(t["app_id"], service="https://smba.trafficmanager.net/amer/"),
            "teams_service_url_mismatch",
        ),
        (lambda t: "not.a.jwt", "teams_token_invalid"),
    ],
)
def test_15_3_teams_bad_tokens_are_401_and_audited(tm, token, code):
    t = tm
    response = _send(t, _activity(t["app_id"], t["asker"], "x"), token=token(t))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == code
    assert not t["spawned"]
    assert (
        t["pg"]
        .execute("SELECT count(*) FROM audit_events WHERE action = %s", (f"channel.{code}",))
        .fetchone()[0]
        >= 1
    )


def test_15_3_teams_keys_unreachable_is_503(tm, app):
    t = tm

    async def down(url):
        raise OSError("down")

    app.dependency_overrides[channel_teams.bot_auth_dependency] = lambda: BotAuth(fetch=down)
    response = _send(t, _activity(t["app_id"], t["asker"], "x"))
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "teams_keys_unavailable"
    assert not t["spawned"]


def test_15_3_teams_foreign_service_url_is_refused(tm):
    """A token whose serviceurl claim matches the activity, but not a Microsoft host (SSRF)."""
    t = tm
    evil = "https://evil.example/"
    activity = _activity(t["app_id"], t["asker"], "x", serviceUrl=evil)
    response = _send(t, activity, token=_token(t["app_id"], service=evil))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "teams_service_url_refused"
    assert not t["spawned"] and not t["fake"].sent
    assert audit_rows(t["pg"], "channel.teams_service_url_refused", project=t["project_id"])


def test_15_3_teams_disabled_channel_is_refused(tm):
    t = tm
    t["admin"].patch(
        _p(t["project_id"], f"/channels/{t['channel_id']}"), json={"status": "disabled"}
    )
    response = _send(t, _activity(t["app_id"], t["asker"], "x"))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "teams_bot_unknown"


# --- questions ----------------------------------------------------------------------------------


def test_15_3_teams_personal_reply(tm):
    t = tm
    _answer_queue(t)
    activity, reply = _ask(t, t["asker"])
    assert reply is not None and reply.status == "done"
    (answer,) = t["fake"].messages("a:personal-1")
    shown = _texts(answer)
    assert ANSWER in shown and _tr("sources") in shown and "hizmet-sozlesmesi.pdf" in shown
    assert all(s == SERVICE for s, _, _ in t["fake"].sent)
    channel, user_id = (
        t["pg"]
        .execute("SELECT channel, user_id FROM runs WHERE id = %s", (reply.run_id,))
        .fetchone()
    )
    assert channel == "teams" and str(user_id) == str(t["asker_id"])
    (row,) = [
        r
        for r in audit_rows(t["pg"], "start_run", project=t["project_id"])
        if r[2].get("channel") == "teams"
    ]
    assert row[2]["channel_id"] == t["channel_id"]


def test_15_3_teams_channel_mention_reply_keeps_its_thread(tm):
    t = tm
    queue = _answer_queue(t)
    room = "19:room@thread.tacv2;messageid=1700"
    mention = {
        "conversation": room,
        "kind": "channel",
        "entities": [
            {
                "type": "mention",
                "text": "<at>Asistan</at>",
                "mentioned": {"id": f"28:{t['app_id']}", "name": "Asistan"},
            }
        ],
    }
    _, first = _ask(t, t["asker"], "<at>Asistan</at> Fesih süresi nedir?", **mention)
    _, second = _ask(t, t["asker"], "<at>Asistan</at> Peki ihbar?", **mention)
    assert len(t["fake"].messages(room)) == 2
    convs = dict(
        t["pg"]
        .execute(
            "SELECT id::text, conversation_id FROM runs WHERE id = ANY(%s)",
            ([uuid.UUID(first.run_id), uuid.UUID(second.run_id)],),
        )
        .fetchall()
    )
    assert convs[first.run_id] == convs[second.run_id]
    assert queue is not None


def test_15_3_teams_wrong_tenant_is_unverifiable(tm):
    t = tm
    _answer_queue(t)
    activity, reply = _ask(t, t["asker"], channelData={"tenant": {"id": "another-tenant"}})
    assert reply is None
    (told,) = t["fake"].messages("a:personal-1")
    assert told["text"] == _tr("identity_unverifiable_teams")
    rows = audit_rows(t["pg"], "channel.channel_identity_unverifiable", project=t["project_id"])
    assert rows and rows[-1][2]["kind"] == "teams"


def test_15_3_teams_unmatched_person_is_told(tm):
    t = tm
    _answer_queue(t)
    _, reply = _ask(t, t["stranger"])
    assert reply is None
    (told,) = t["fake"].messages("a:personal-1")
    assert told["text"] == _tr("no_account")


def test_15_3_teams_answer_goes_to_the_remembered_service_url(tm):
    """A segment delivered by the listener (no activity at hand) goes where Teams last called
    from: the service URL is remembered per channel, only after its token was verified."""
    t = tm
    _answer_queue(t)
    _ask(t, t["asker"])

    async def go():
        async with db.session_scope() as session:
            channel = await session.get(ChannelRow, uuid.UUID(t["channel_id"]))
            session.expunge(channel)
        adapter = adapters.adapter_for(channel, TeamsCall(api=t["fake"]), t["settings"])
        await adapter.say(Target(channel_id="a:personal-1", thread_id="a:personal-1"), "x")

    asyncio.run(go())
    assert t["fake"].sent[-1][0] == SERVICE


# --- approvals in the channel -----------------------------------------------------------------


def _approval_queue(t):
    publish(t["pg"], t["project_id"], APPROVAL, key="sql")
    t["admin"].patch(_p(t["project_id"], f"/channels/{t['channel_id']}"), json={"agent_key": "sql"})
    tools = ScriptedTools(
        schema=[{"type": "function", "function": {"name": SQL_TOOL, "parameters": {}}}],
        approval={SQL_TOOL},
        results={SQL_TOOL: ToolOutcome("rows: 1", False, 7, False, 5)},
    )
    model = ScriptedModel(turn(tools=[(SQL_TOOL, {"sql": "select 1"})]), turn("Bir satır var."))
    return t["use_queue"](InlineQueue(t["harness"], Ports(model, tools=tools)))


def _verify(t, who):
    _answer_queue(t, "Merhaba.")
    _, reply = _ask(t, who, "merhaba", conversation=f"a:personal-{who}")
    assert reply is not None


def _waiting(t):
    _approval_queue(t)
    _, reply = _ask(t, t["asker"], "Kaç satır var?")
    assert reply.status == "approval", reply
    (card,) = t["fake"].messages("a:personal-1")
    return reply, {s["data"]["ffcore_action"]["decision"]: s for s in _submits(card)}


def _press(t, who, submit, *, context=None):
    activity = _activity(
        t["app_id"],
        who,
        None,
        value={
            "ffcore_action": context if context is not None else submit["data"]["ffcore_action"]
        },
        replyToId="sent-card",
    )
    return _send(t, activity)


def test_15_3_teams_approval_card_approves(tm):
    """Acceptance: an approval in Teams; an authorized person's button finishes the run."""
    t = tm
    _verify(t, t["analyst"])
    reply, submits = _waiting(t)
    assert set(submits) == {"approved", "rejected"}
    assert submits["approved"]["title"] == _tr("approve")
    pressed = _press(t, t["analyst"], submits["approved"])
    assert pressed.status_code == 200, pressed.text
    _run_spawned(t)
    final = t["fake"].messages("a:personal-1")[-1]
    assert "Bir satır var." in _texts(final)
    ((_, conversation, activity_id, update),) = t["fake"].updates
    assert conversation == "a:personal-1" and activity_id == "sent-card"
    assert _tr("approved_by", user=t["analyst"]) in _texts(update) and not _submits(update)
    status = t["pg"].execute("SELECT status FROM runs WHERE id = %s", (reply.run_id,)).fetchone()
    assert status[0] == "completed"


def test_15_3_teams_approval_card_forbidden(tm):
    """Acceptance: an unauthorized person ("read" access) is told "you are not allowed"."""
    t = tm
    _verify(t, t["reader"])
    reply, submits = _waiting(t)
    pressed = _press(t, t["reader"], submits["approved"])
    assert pressed.status_code == 403
    code = pressed.json()["error"]["code"]
    told = t["fake"].messages("a:personal-1")[-1]
    assert told["text"] == _tr("forbidden", code=code)
    assert not t["spawned"]
    status = t["pg"].execute("SELECT status FROM approvals WHERE run_id = %s", (reply.run_id,))
    assert status.fetchone()[0] == "pending"


def test_15_3_teams_tampered_card_is_401(tm):
    t = tm
    _verify(t, t["analyst"])
    reply, submits = _waiting(t)
    context = {**submits["approved"]["data"]["ffcore_action"], "decision": "rejected"}
    pressed = _press(t, t["analyst"], submits["approved"], context=context)
    assert pressed.status_code == 401
    assert pressed.json()["error"]["code"] == "action_signature_invalid"
    assert audit_rows(t["pg"], "channel.action_signature_invalid", project=t["project_id"])
    status = t["pg"].execute("SELECT status FROM approvals WHERE run_id = %s", (reply.run_id,))
    assert status.fetchone()[0] == "pending"
