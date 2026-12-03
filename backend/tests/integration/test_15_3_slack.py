"""15-3: a Slack channel end to end on the real app, runtime and 07 (K-153-0001, S1 A).

Slack is an in-memory fake of `SlackApi` (no network): the flow reads its users, posts into its
threads, updates the approval message and sends ephemeral messages. Everything behind it is real
and shared with Mattermost (15-2): channel CRUD, identities, the 06a run, the run's own event
stream, channel_threads, 07's decision and resume, the audit trail, the listener's lease.
Slack is llmaas only: in airgap the channel cannot be created (422) and the rest is skipped.
"""

import asyncio
import json
import uuid

import anyio
import pytest
import redis

from ffcore.channels import chat, decisions, listener, slack, texts
from ffcore.channels.dialect import Pressed
from ffcore.channels.mattermost import IncomingPost
from ffcore.channels.slack import SlackBot, SlackError, SlackUser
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
TEAM = "T0KURUM"
BOT = SlackBot(user_id="UBOT", team_id=TEAM, bot_id="BBOT")
BOT_TOKEN = "dummy-slack-bot-token-15-3"
APP_TOKEN = "dummy-slack-app-token-15-3"


def _p(project_id, path=""):
    return f"/api/v1/projects/{project_id}{path}"


class FakeSlack:
    """SlackApi in memory: users by id, messages per thread, updates and ephemeral messages."""

    def __init__(self):
        self.users: dict[str, SlackUser] = {}
        self.posts: list[dict] = []
        self.updates: list[tuple[str, str, dict]] = []
        self.ephemerals: list[tuple[str, str, str, str | None]] = []

    def add(self, slack_id: str, email: str, **over) -> str:
        base = dict(
            user_id=slack_id,
            team_id=TEAM,
            name=slack_id,
            email=email,
            email_confirmed=True,
            is_bot=False,
            deleted=False,
            restricted=False,
            ultra_restricted=False,
            stranger=False,
        )
        base.update(over)
        self.users[slack_id] = SlackUser(**base)
        return slack_id

    async def me(self):
        return BOT

    async def user(self, user_id):
        if user_id not in self.users:
            raise SlackError("slack_request_failed")
        return self.users[user_id]

    async def post_message(self, payload):
        self.posts.append(payload)
        return f"17000000{len(self.posts):02d}.000000"

    async def update_message(self, channel, ts, payload):
        self.updates.append((channel, ts, payload))

    async def post_ephemeral(self, channel, user, text, thread_ts=None):
        self.ephemerals.append((channel, user, text, thread_ts))

    async def open_connection(self):
        raise AssertionError("not used here")

    def thread(self, thread_ts):
        return [p for p in self.posts if p.get("thread_ts") == thread_ts]


def _shown(message: dict) -> str:
    parts = [message.get("text", "")]
    for block in message.get("blocks", []):
        if isinstance(block.get("text"), dict):
            parts.append(block["text"]["text"])
        for element in block.get("elements", []):
            if isinstance(element.get("text"), dict):
                parts.append(element["text"]["text"])
    return "\n".join(parts)


@pytest.fixture(autouse=True)
def _clean_counters():
    client = redis.Redis.from_url(__import__("os").environ["REDIS_URL"])
    for key in client.scan_iter("ffcore:channels:*"):
        client.delete(key)
    yield
    client.close()


@pytest.fixture
def sl(
    make_project, make_user, client_factory, pg, harness, use_queue, app, app_settings, monkeypatch
):
    # r2 MINOR-1: creating (or re-keying) a Slack channel asks Slack who the app is (auth.test);
    # no network here, so the Web API's answer is this workspace's bot; one app per channel, so
    # every test's channel has its own bot id (the database is shared between tests).
    app_bot = SlackBot(user_id="UBOT", team_id=TEAM, bot_id=f"B{uuid.uuid4().hex[:8].upper()}")

    async def me(self):
        return app_bot

    monkeypatch.setattr(slack.WebApi, "me", me)
    project_id = make_project()
    _, admin_email = make_user(memberships={project_id: ("admin", "edit")})
    asker_id, asker_email = make_user(memberships={project_id: ("user", "edit")})
    _, analyst_email = make_user(memberships={project_id: ("analyst", "edit")})
    _, reader_email = make_user(memberships={project_id: ("analyst", "read")})
    publish(pg, project_id, definition())
    admin = client_factory(admin_email)
    created = admin.post(
        _p(project_id, "/channels"),
        json={
            "kind": "slack",
            "name": "Slack",
            "agent_key": "asistan",
            "team_id": TEAM,
            "bot_token": BOT_TOKEN,
            "app_token": APP_TOKEN,
            "locale": "tr",
        },
    )
    if app_settings.deploy_profile == "airgap":
        # Acceptance: Slack is not offered in airgap (a configuration value, kinds.PROFILES).
        assert created.status_code == 422, created.text
        assert created.json()["error"]["code"] == "channel_kind_not_available"
        pytest.skip("Slack is llmaas only")
    assert created.status_code == 201, created.text
    fake = FakeSlack()
    return {
        "project_id": project_id,
        "channel_id": created.json()["id"],
        "created": created.json(),
        "admin": admin,
        "asker_id": asker_id,
        "bot_id": app_bot.bot_id,
        "fake": fake,
        "asker": fake.add("UASKER", asker_email),
        "analyst": fake.add("UANALYST", analyst_email),
        "reader": fake.add("UREADER", reader_email),
        "stranger": fake.add("USTRANGER", "nobody@elsewhere.test"),
        "pg": pg,
        "harness": harness,
        "use_queue": use_queue,
        "settings": app_settings,
    }


def _answer_queue(s, *answers):
    model = ScriptedModel(*(turn(a) for a in (answers or (ANSWER,) * 6)))
    return s["use_queue"](InlineQueue(s["harness"], Ports(model, ScriptedRetriever([source()]))))


def _post(user, text="Fesih süresi nedir?", *, thread=None, direct=False):
    ts = f"1700{uuid.uuid4().int % 10**6:06d}.000100"
    return IncomingPost(
        post_id=ts,
        user_id=user,
        channel_id="D1" if direct else "C1",
        thread_id=thread or ts,
        text=text,
        direct=direct,
    )


async def _channel(s) -> ChannelRow:
    async with db.session_scope() as session:
        channel = await session.get(ChannelRow, uuid.UUID(s["channel_id"]))
        session.expunge(channel)
    return channel


def _ask(s, post, queue):
    async def go():
        return await chat.handle_post(await _channel(s), post, s["fake"], s["settings"], queue)

    return asyncio.run(go())


def _tr(key, **values):
    return texts.text("tr", key, **values)


# --- channel API ------------------------------------------------------------------------------


def test_15_3_slack_create_keeps_both_tokens_secret(sl):
    s = sl
    body = s["created"]
    assert body["kind"] == "slack" and body["team_id"] == TEAM and body["locale"] == "tr"
    assert BOT_TOKEN not in str(body) and APP_TOKEN not in str(body)
    stored = (
        s["pg"]
        .execute(
            "SELECT config::text, secret_encrypted FROM channels WHERE id = %s", (s["channel_id"],)
        )
        .fetchone()
    )
    for token in (BOT_TOKEN, APP_TOKEN):
        assert token not in stored[0] and token.encode() not in bytes(stored[1])
    replaced = s["admin"].patch(
        _p(s["project_id"], f"/channels/{s['channel_id']}"), json={"app_token": "dummy-new"}
    )
    assert replaced.status_code == 200, replaced.text
    rows = audit_rows(s["pg"], "replace_channel_bot_token", project=s["project_id"])
    assert rows and "dummy-new" not in str(rows)


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"bot_token": None}, "channel_slack_config_missing"),
        ({"app_token": None}, "channel_slack_config_missing"),
        ({"team_id": None}, "channel_slack_config_missing"),
        ({"team_id": "not a team"}, "channel_slack_team_invalid"),
        ({"server_url": "https://mm.kurum.local"}, "channel_field_not_for_kind"),
        ({"allowed_origins": ["https://intranet.kurum.local"]}, "channel_field_not_for_kind"),
        ({"tenant_id": "x"}, "channel_field_not_for_kind"),
    ],
)
def test_15_3_slack_create_refusals(sl, body, code):
    full = {
        "kind": "slack",
        "name": f"sl-{uuid.uuid4().hex[:6]}",
        "agent_key": "asistan",
        "team_id": TEAM,
        "bot_token": BOT_TOKEN,
        "app_token": APP_TOKEN,
        **body,
    }
    response = sl["admin"].post(
        _p(sl["project_id"], "/channels"), json={k: v for k, v in full.items() if v is not None}
    )
    assert response.status_code == 422 and response.json()["error"]["code"] == code


def test_15_3_slack_connection_test_reports_its_code(sl, monkeypatch):
    # The fixture's auth.test answers for creation; here Slack is out of reach, as without network.
    async def unreachable(self):
        raise SlackError("slack_unreachable")

    monkeypatch.setattr(slack.WebApi, "me", unreachable)
    tested = sl["admin"].post(_p(sl["project_id"], f"/channels/{sl['channel_id']}/test"))
    assert tested.status_code == 200, tested.text
    assert tested.json()["ok"] is False and tested.json()["code"] == "slack_unreachable"


def test_15_3_kinds_list_slack_and_teams_creatable_in_llmaas(sl):
    items = {i["kind"]: i for i in sl["admin"].get("/api/v1/channel-kinds").json()["items"]}
    assert items["slack"] == {"kind": "slack", "available": True, "creatable": True}
    assert items["teams"] == {"kind": "teams", "available": True, "creatable": True}


# --- questions ----------------------------------------------------------------------------------


def test_15_3_slack_mention_reply(sl):
    """Acceptance: `@asistan fesih süresi nedir` gets one answer with sources in its thread."""
    s = sl
    post = _post(s["asker"], "fesih süresi nedir")
    reply = _ask(s, post, _answer_queue(s))
    assert reply is not None and reply.status == "done"
    (answer,) = s["fake"].thread(post.thread_id)
    assert answer["channel"] == "C1"
    assert answer["unfurl_links"] is False and answer["unfurl_media"] is False
    shown = _shown(answer)
    assert ANSWER in shown
    assert _tr("sources") in shown and "hizmet-sozlesmesi.pdf" in shown
    channel, user_id = (
        s["pg"]
        .execute("SELECT channel, user_id FROM runs WHERE id = %s", (reply.run_id,))
        .fetchone()
    )
    assert channel == "slack" and str(user_id) == str(s["asker_id"])
    (row,) = [
        r
        for r in audit_rows(s["pg"], "start_run", project=s["project_id"])
        if r[2].get("channel") == "slack"
    ]
    assert row[2]["channel_id"] == s["channel_id"]
    identity = (
        s["pg"]
        .execute(
            "SELECT user_id, verified_at FROM channel_identities WHERE channel_id = %s",
            (s["channel_id"],),
        )
        .fetchone()
    )
    assert str(identity[0]) == str(s["asker_id"]) and identity[1] is not None


def test_15_3_slack_thread_keeps_conversation(sl):
    """Acceptance: the second question in the same thread keeps the first one's context."""
    s = sl
    queue = _answer_queue(s)
    first = _post(s["asker"])
    run1 = _ask(s, first, queue).run_id
    run2 = _ask(s, _post(s["asker"], "Peki ihbar?", thread=first.thread_id), queue).run_id
    run3 = _ask(s, _post(s["asker"], "Yeni konu"), queue).run_id
    convs = dict(
        s["pg"]
        .execute(
            "SELECT id::text, conversation_id FROM runs WHERE id = ANY(%s)",
            ([uuid.UUID(run1), uuid.UUID(run2), uuid.UUID(run3)],),
        )
        .fetchall()
    )
    assert convs[run1] == convs[run2] != convs[run3]


def test_15_3_slack_dm_is_answered(sl):
    s = sl
    post = _post(s["asker"], direct=True)
    assert _ask(s, post, _answer_queue(s)).status == "done"
    (answer,) = s["fake"].thread(post.thread_id)
    assert answer["channel"] == "D1"


@pytest.mark.parametrize(
    ("over", "reason", "key"),
    [
        (
            {"email_confirmed": False},
            "channel_identity_unverifiable",
            "identity_unverifiable_slack",
        ),
        ({"restricted": True}, "channel_identity_unverifiable", "identity_unverifiable_slack"),
        ({"stranger": True}, "channel_identity_unverifiable", "identity_unverifiable_slack"),
        ({"team_id": "T0OTHER"}, "channel_identity_unverifiable", "identity_unverifiable_slack"),
        ({"email": ""}, "email_hidden", "email_hidden"),
    ],
)
def test_15_3_slack_unverifiable_people_are_told_and_audited(sl, over, reason, key):
    s = sl
    rest = {k: v for k, v in over.items() if k != "email"}
    email = over.get("email", "someone@kurum.local")
    who = s["fake"].add(f"U{uuid.uuid4().hex[:6].upper()}", email, **rest)
    post = _post(who)
    assert _ask(s, post, _answer_queue(s)) is None
    (told,) = s["fake"].thread(post.thread_id)
    assert told["text"] == _tr(key)
    rows = audit_rows(s["pg"], f"channel.{reason}", project=s["project_id"])
    assert rows and rows[-1][2]["kind"] == "slack"
    mapped = s["pg"].execute(
        "SELECT count(*) FROM channel_identities WHERE channel_id = %s AND user_id IS NOT NULL",
        (s["channel_id"],),
    )
    assert mapped.fetchone()[0] == 0  # no silent mapping


def test_15_3_slack_unmatched_person_is_told_and_listed(sl):
    """Acceptance: a Slack user whose e-mail is not on the platform gets a polite refusal and
    is listed as unmatched."""
    s = sl
    post = _post(s["stranger"])
    assert _ask(s, post, _answer_queue(s)) is None
    (told,) = s["fake"].thread(post.thread_id)
    assert told["text"] == _tr("no_account")
    listed = s["admin"].get(_p(s["project_id"], f"/channels/{s['channel_id']}/identities"))
    assert listed.status_code == 200
    assert any(i["user_id"] is None for i in listed.json()["items"])


# --- approvals in the channel -----------------------------------------------------------------


def _approval_queue(s):
    publish(s["pg"], s["project_id"], APPROVAL, key="sql")
    s["admin"].patch(_p(s["project_id"], f"/channels/{s['channel_id']}"), json={"agent_key": "sql"})
    tools = ScriptedTools(
        schema=[{"type": "function", "function": {"name": SQL_TOOL, "parameters": {}}}],
        approval={SQL_TOOL},
        results={SQL_TOOL: ToolOutcome("rows: 1", False, 7, False, 5)},
    )
    model = ScriptedModel(turn(tools=[(SQL_TOOL, {"sql": "select 1"})]), turn("Bir satır var."))
    return s["use_queue"](InlineQueue(s["harness"], Ports(model, tools=tools)))


def _verify(s, who):
    assert _ask(s, _post(who, "merhaba"), _answer_queue(s, "Merhaba.")) is not None


def _waiting(s):
    queue = _approval_queue(s)
    post = _post(s["asker"], "Kaç satır var?")
    reply = _ask(s, post, queue)
    assert reply.status == "approval", reply
    (message,) = s["fake"].thread(post.thread_id)
    buttons = {
        e["action_id"]: e
        for b in message["blocks"]
        if b["type"] == "actions"
        for e in b["elements"]
    }
    return post, reply, buttons, queue


def _press(s, post, button, who, queue, *, value=None):
    pressed = Pressed(
        user_id=who,
        user_name=who.lower(),
        context=json.loads(value if value is not None else button["value"]),
        channel_id=post.channel_id,
        thread_id=post.thread_id,
        message_ref="1700999999.000300",
    )

    async def go():
        return await decisions.handle_press(
            await _channel(s), pressed, s["fake"], s["settings"], queue
        )

    return asyncio.run(go())


def test_15_3_slack_approval_button_approves(sl):
    """Acceptance: an approval in Slack; an authorized person's button finishes the run."""
    s = sl
    _verify(s, s["analyst"])
    post, reply, buttons, queue = _waiting(s)
    assert buttons["ffcore_approve"]["text"]["text"] == _tr("approve")
    outcome = _press(s, post, buttons["ffcore_approve"], s["analyst"], queue)
    assert outcome.status == 200 and outcome.code == "approved"
    final = s["fake"].thread(post.thread_id)[-1]
    assert "Bir satır var." in _shown(final)
    ((channel, ts, update),) = s["fake"].updates
    assert channel == "C1" and ts == "1700999999.000300"
    assert _tr("approved_by", user=s["analyst"].lower()) in _shown(update)
    assert not any(b["type"] == "actions" for b in update.get("blocks", []))  # buttons gone
    status = s["pg"].execute("SELECT status FROM runs WHERE id = %s", (reply.run_id,)).fetchone()
    assert status[0] == "completed"


def test_15_3_slack_approval_button_forbidden(sl):
    """Acceptance: an unauthorized person ("read" access) is told "you are not allowed"."""
    s = sl
    _verify(s, s["reader"])
    post, reply, buttons, queue = _waiting(s)
    outcome = _press(s, post, buttons["ffcore_approve"], s["reader"], queue)
    assert outcome.status == 403
    (told,) = s["fake"].ephemerals
    assert told[:3] == ("C1", s["reader"], _tr("forbidden", code=outcome.code))
    status = s["pg"].execute("SELECT status FROM approvals WHERE run_id = %s", (reply.run_id,))
    assert status.fetchone()[0] == "pending"


def test_15_3_slack_tampered_or_unverified_press_is_refused(sl):
    s = sl
    _verify(s, s["analyst"])
    post, reply, buttons, queue = _waiting(s)
    context = json.loads(buttons["ffcore_approve"]["value"])
    tampered = json.dumps({**context, "decision": "rejected"})
    outcome = _press(s, post, buttons["ffcore_approve"], s["analyst"], queue, value=tampered)
    assert (outcome.status, outcome.code) == (401, "action_signature_invalid")
    assert audit_rows(s["pg"], "channel.action_signature_invalid", project=s["project_id"])
    stranger = s["fake"].add("UNEVERASKED", "never@kurum.local")
    outcome = _press(s, post, buttons["ffcore_approve"], stranger, queue)
    assert (outcome.status, outcome.code) == (403, "channel_identity_unverified")
    assert s["fake"].ephemerals[-1][2] == _tr("no_account")
    status = s["pg"].execute("SELECT status FROM approvals WHERE run_id = %s", (reply.run_id,))
    assert status.fetchone()[0] == "pending"


# --- the listener: one socket per channel, questions and presses from it ----------------------


class Socket:
    """SlackEvents: the given envelopes once, then an open, quiet socket."""

    def __init__(self, envelopes):
        self.items, self.opened = list(envelopes), 0

    async def events(self):
        self.opened += 1
        for item in self.items:
            yield item
        self.items = []
        await anyio.sleep_forever()


def _envelope(user, text, *, ts, channel="D1", channel_type="im"):
    return {
        "envelope_id": f"env-{ts}",
        "type": "events_api",
        "payload": {
            "team_id": TEAM,
            "event_id": f"Ev{ts}",
            "type": "event_callback",
            "event": {
                "type": "message",
                "channel_type": channel_type,
                "user": user,
                "text": text,
                "ts": ts,
                "channel": channel,
            },
        },
    }


def test_15_3_listener_answers_from_the_slack_socket(sl):
    s = sl
    asked = _envelope(s["asker"], "Fesih süresi nedir?", ts="1700000001.000100")
    own = _envelope("UBOT", "kendi cevabım", ts="1700000002.000100")
    socket = Socket([own, asked])
    wiring = listener.Wiring(
        queue=_answer_queue(s),
        api_for=lambda channel, settings: s["fake"],
        events_for=lambda channel, settings: (
            socket if str(channel.id) == s["channel_id"] else Socket([])
        ),
        poll_s=0.2,
    )

    async def go():
        stop = anyio.Event()

        async def watch():
            with anyio.move_on_after(60):
                while not s["fake"].thread("1700000001.000100"):
                    await anyio.sleep(0.1)
            stop.set()

        async with anyio.create_task_group() as tg:
            tg.start_soon(watch)
            await listener.run(s["settings"], wiring, stop=stop)

    asyncio.run(go())
    (answer,) = s["fake"].thread("1700000001.000100")
    assert answer["channel"] == "D1" and len(s["fake"].posts) == 1 and socket.opened == 1
