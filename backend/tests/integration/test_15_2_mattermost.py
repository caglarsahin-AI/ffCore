"""15-2: a Mattermost channel end to end on the real app, runtime and 07 (K-152-0001).

The Mattermost server is an in-memory fake of `MattermostApi` (no network): the flow reads its
users, posts into its threads and sends its ephemeral messages. Everything behind it is real:
channel CRUD, identities, the 06a run (InlineQueue, scripted model), the run's own event stream,
channel_threads, 07's approval decision and resume, the audit trail.
"""

import asyncio
import uuid

import pytest
import redis

from ffcore.api import channel_actions
from ffcore.channels import chat, texts
from ffcore.channels.mattermost import IncomingPost, MattermostError, MattermostUser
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
SERVER = "https://mm.kurum.local"
CALLBACK = "https://ffcore.kurum.local"
BOT_TOKEN = "dummy-mattermost-bot-token-15-2"


def _p(project_id, path=""):
    return f"/api/v1/projects/{project_id}{path}"


class FakeMattermost:
    """MattermostApi in memory: users by id, posts per thread, typing and ephemeral messages."""

    def __init__(self):
        self.users: dict[str, MattermostUser] = {}
        self.posts: list[dict] = []
        self.ephemerals: list[tuple[str, str, str]] = []
        self.typing_calls = 0

    def add(self, mm_id: str, email: str, auth_service: str = "ldap") -> str:
        # 15-2 r2 MAJOR-3: a directory (SSO/LDAP) account by default; "" is e-mail/password.
        self.users[mm_id] = MattermostUser(
            user_id=mm_id, username=mm_id, email=email, auth_service=auth_service
        )
        return mm_id

    async def me(self):
        raise AssertionError("not used by the flow")

    async def user(self, user_id):
        if user_id not in self.users:
            raise MattermostError("mattermost_request_failed", 404)
        return self.users[user_id]

    async def create_post(self, payload):
        self.posts.append(payload)
        return f"post-{len(self.posts)}"

    async def typing(self, channel_id, parent_id):
        self.typing_calls += 1

    async def ephemeral(self, user_id, channel_id, message):
        self.ephemerals.append((user_id, channel_id, message))

    def thread(self, thread_id):
        return [p for p in self.posts if p["root_id"] == thread_id]


@pytest.fixture(autouse=True)
def _clean_counters():
    client = redis.Redis.from_url(__import__("os").environ["REDIS_URL"])
    for key in client.scan_iter("ffcore:channels:*"):
        client.delete(key)
    yield
    client.close()


@pytest.fixture
def mm(make_project, make_user, client_factory, pg, harness, use_queue, app, app_settings):
    project_id = make_project()
    _, admin_email = make_user(memberships={project_id: ("admin", "edit")})
    asker_id, asker_email = make_user(memberships={project_id: ("user", "edit")})
    _, analyst_email = make_user(memberships={project_id: ("analyst", "edit")})
    _, reader_email = make_user(memberships={project_id: ("analyst", "read")})
    _, outsider_email = make_user()
    publish(pg, project_id, definition())
    admin = client_factory(admin_email)
    created = admin.post(
        _p(project_id, "/channels"),
        json={
            "kind": "mattermost",
            "name": "Mattermost",
            "agent_key": "asistan",
            "server_url": SERVER,
            "callback_base_url": CALLBACK,
            "bot_token": BOT_TOKEN,
            "locale": "tr",
        },
    )
    assert created.status_code == 201, created.text
    fake = FakeMattermost()
    spawned: list = []
    app.dependency_overrides[channel_actions.mattermost_api_dependency] = lambda: (
        lambda channel, settings: fake
    )
    app.dependency_overrides[channel_actions.spawn_dependency] = lambda: spawned.append
    return {
        "project_id": project_id,
        "channel_id": created.json()["id"],
        "created": created.json(),
        "admin": admin,
        "asker_id": asker_id,
        "fake": fake,
        "spawned": spawned,
        "mm_asker": fake.add("mm-asker", asker_email),
        "mm_analyst": fake.add("mm-analyst", analyst_email),
        "mm_reader": fake.add("mm-reader", reader_email),
        "mm_outsider": fake.add("mm-outsider", outsider_email),
        "mm_stranger": fake.add("mm-stranger", "nobody@elsewhere.test"),
        "mm_hidden": fake.add("mm-hidden", ""),
        "pg": pg,
        "harness": harness,
        "use_queue": use_queue,
        "settings": app_settings,
        "client_factory": client_factory,
    }


def _answer_queue(m, *answers):
    model = ScriptedModel(*(turn(a) for a in (answers or (ANSWER,) * 6)))
    return m["use_queue"](InlineQueue(m["harness"], Ports(model, ScriptedRetriever([source()]))))


def _post(user, text="Fesih süresi nedir?", *, thread=None, post_id=None):
    post_id = post_id or f"p-{uuid.uuid4().hex[:8]}"
    return IncomingPost(
        post_id=post_id,
        user_id=user,
        channel_id="mm-dm",
        thread_id=thread or post_id,
        text=text,
        direct=True,
    )


def _ask(m, post, queue):
    async def go():
        async with db.session_scope() as session:
            channel = await session.get(ChannelRow, uuid.UUID(m["channel_id"]))
            session.expunge(channel)
        return await chat.handle_post(channel, post, m["fake"], m["settings"], queue)

    return asyncio.run(go())


def _tr(key, **values):
    return texts.text("tr", key, **values)


# --- channel API ------------------------------------------------------------------------------


def test_15_2_create_keeps_the_token_secret_and_rotation_keeps_it(mm):
    m = mm
    body = m["created"]
    assert body["kind"] == "mattermost" and body["server_url"] == SERVER
    assert body["callback_base_url"] == CALLBACK and body["locale"] == "tr"
    assert "bot_token" not in body and BOT_TOKEN not in str(body)
    stored = (
        m["pg"]
        .execute(
            "SELECT config::text, secret_encrypted FROM channels WHERE id = %s", (m["channel_id"],)
        )
        .fetchone()
    )
    assert BOT_TOKEN not in stored[0] and BOT_TOKEN.encode() not in bytes(stored[1])
    rotated = m["admin"].post(_p(m["project_id"], f"/channels/{m['channel_id']}/rotate-key"))
    assert rotated.status_code == 200, rotated.text

    async def secret():
        from ffcore.channels import service

        async with db.session_scope() as session:
            row = await session.get(ChannelRow, uuid.UUID(m["channel_id"]))
            return service.channel_secret(row, m["settings"])

    after = asyncio.run(secret())
    assert after["bot_token"] == BOT_TOKEN and after["signing_key"] == rotated.json()["signing_key"]
    rows = audit_rows(m["pg"], "create_channel", project=m["project_id"])
    assert rows and BOT_TOKEN not in str(rows)


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"bot_token": None}, "channel_mattermost_config_missing"),
        ({"server_url": None}, "channel_mattermost_config_missing"),
        ({"callback_base_url": None}, "channel_mattermost_config_missing"),
        ({"server_url": "http://mm.kurum.local"}, "channel_origin_http_refused"),
    ],
)
def test_15_2_create_refusals(mm, body, code):
    full = {
        "kind": "mattermost",
        "name": f"mm-{uuid.uuid4().hex[:6]}",
        "agent_key": "asistan",
        "server_url": SERVER,
        "callback_base_url": CALLBACK,
        "bot_token": BOT_TOKEN,
        **body,
    }
    response = mm["admin"].post(
        _p(mm["project_id"], "/channels"), json={k: v for k, v in full.items() if v is not None}
    )
    assert response.status_code == 422 and response.json()["error"]["code"] == code


def test_15_2_widget_refuses_mattermost_fields_and_test_route(mm):
    m = mm
    widget = m["admin"].post(
        _p(m["project_id"], "/channels"),
        json={
            "kind": "widget",
            "name": "W",
            "agent_key": "asistan",
            "allowed_origins": ["https://intranet.kurum.local"],
        },
    )
    assert widget.status_code == 201
    wid = widget.json()["id"]
    patched = m["admin"].patch(_p(m["project_id"], f"/channels/{wid}"), json={"bot_token": "x"})
    assert patched.json()["error"]["code"] == "channel_field_not_for_kind"
    tested = m["admin"].post(_p(m["project_id"], f"/channels/{wid}/test"))
    assert tested.json()["error"]["code"] == "channel_test_not_for_kind"


def test_15_2_connection_test_reports_its_code(mm):
    # No network in the test stack: the server is unreachable, which is an answer, not a 500.
    m = mm
    tested = m["admin"].post(_p(m["project_id"], f"/channels/{m['channel_id']}/test"))
    assert tested.status_code == 200, tested.text
    assert tested.json() == {"ok": False, "code": "mattermost_unreachable", "bot_username": None}


def test_15_2_kinds_list_mattermost_creatable(mm):
    items = {i["kind"]: i for i in mm["admin"].get("/api/v1/channel-kinds").json()["items"]}
    assert items["mattermost"] == {"kind": "mattermost", "available": True, "creatable": True}
    llmaas = mm["settings"].deploy_profile == "llmaas"  # 15-3: Slack and Teams, llmaas only
    assert items["slack"]["creatable"] is llmaas and items["teams"]["creatable"] is llmaas


# --- questions ----------------------------------------------------------------------------------


def test_15_2_mattermost_dm_reply(mm):
    """Acceptance: a question in Mattermost gets one answer with sources in its thread."""
    m = mm
    queue = _answer_queue(m)
    post = _post(m["mm_asker"])
    reply = _ask(m, post, queue)
    assert reply is not None and reply.status == "done"
    (answer,) = m["fake"].thread(post.thread_id)
    assert answer["channel_id"] == "mm-dm"
    assert answer["message"].startswith(ANSWER)
    assert _tr("sources") in answer["message"] and "hizmet-sozlesmesi.pdf" in answer["message"]
    run_id = reply.run_id
    channel, user_id = (
        m["pg"].execute("SELECT channel, user_id FROM runs WHERE id = %s", (run_id,)).fetchone()
    )
    assert channel == "mattermost" and str(user_id) == str(m["asker_id"])
    (row,) = [
        r
        for r in audit_rows(m["pg"], "start_run", project=m["project_id"])
        if r[2].get("channel") == "mattermost"
    ]
    assert row[2]["channel_id"] == m["channel_id"]
    identity = (
        m["pg"]
        .execute(
            "SELECT user_id, verified_at, email_hint FROM channel_identities WHERE channel_id = %s",
            (m["channel_id"],),
        )
        .fetchone()
    )
    assert str(identity[0]) == str(m["asker_id"]) and identity[1] is not None
    assert "@" in identity[2] and "***" in identity[2]
    stats = m["admin"].get(_p(m["project_id"], f"/channels/{m['channel_id']}/stats")).json()
    assert stats["runs"] == 1


def test_15_2_thread_keeps_conversation(mm):
    """Acceptance: the second question in the same thread keeps the first one's context."""
    m = mm
    queue = _answer_queue(m)
    first = _post(m["mm_asker"])
    run1 = _ask(m, first, queue).run_id
    run2 = _ask(m, _post(m["mm_asker"], "Peki ihbar?", thread=first.thread_id), queue).run_id
    run3 = _ask(m, _post(m["mm_asker"], "Yeni konu"), queue).run_id
    convs = {
        str(r[0]): r[1]
        for r in m["pg"]
        .execute(
            "SELECT id, conversation_id FROM runs WHERE id = ANY(%s)",
            ([uuid.UUID(run1), uuid.UUID(run2), uuid.UUID(run3)],),
        )
        .fetchall()
    }
    assert convs[run1] == convs[run2] != convs[run3]
    threads = (
        m["pg"]
        .execute(
            "SELECT external_thread_id, conversation_id FROM channel_threads WHERE channel_id = %s",
            (m["channel_id"],),
        )
        .fetchall()
    )
    assert {t[0] for t in threads} == {first.thread_id, _thread_of(m, run3)}
    assert len(m["fake"].thread(first.thread_id)) == 2


def _thread_of(m, run_id):
    return (
        m["pg"]
        .execute(
            "SELECT t.external_thread_id FROM channel_threads t JOIN runs r"
            " ON r.conversation_id = t.conversation_id WHERE r.id = %s",
            (run_id,),
        )
        .fetchone()[0]
    )


@pytest.mark.parametrize(
    ("who", "text_key", "reason"),
    [
        ("mm_stranger", "no_account", "channel_identity_unmatched"),
        ("mm_outsider", "not_member", "channel_not_member"),
        ("mm_hidden", "email_hidden", "email_hidden"),
    ],
)
def test_15_2_refused_people_are_told_and_audited(mm, who, text_key, reason):
    """Acceptance: a user with no platform account gets a polite refusal and is listed."""
    m = mm
    queue = _answer_queue(m)
    post = _post(m[who])
    assert _ask(m, post, queue) is None
    (said,) = m["fake"].thread(post.thread_id)
    assert said["message"] == _tr(text_key)
    assert not queue.jobs  # no run
    rows = audit_rows(m["pg"], f"channel.{reason}", project=m["project_id"])
    assert rows and "elsewhere.test" not in str(rows)
    if reason == "channel_identity_unmatched":
        listed = (
            m["admin"]
            .get(_p(m["project_id"], f"/channels/{m['channel_id']}/identities?unmatched=true"))
            .json()["items"]
        )
        assert [i["email_hint"] for i in listed] == ["n***@elsewhere.test"]


def test_15_2_rate_limited(mm):
    m = mm
    m["admin"].patch(
        _p(m["project_id"], f"/channels/{m['channel_id']}"), json={"rate_limit_per_min": 1}
    )
    queue = _answer_queue(m)
    assert _ask(m, _post(m["mm_asker"]), queue) is not None
    post = _post(m["mm_asker"])
    assert _ask(m, post, queue) is None
    assert m["fake"].thread(post.thread_id)[0]["message"] == _tr("rate_limited")
    assert audit_rows(m["pg"], "channel.rate_limited", project=m["project_id"])


def test_15_2_disabled_channel_is_told(mm):
    m = mm
    m["admin"].patch(
        _p(m["project_id"], f"/channels/{m['channel_id']}"), json={"status": "disabled"}
    )
    post = _post(m["mm_asker"])
    assert _ask(m, post, _answer_queue(m)) is None
    message = m["fake"].thread(post.thread_id)[0]["message"]
    assert message == _tr("unavailable", code="channel_disabled")


# --- approvals in the channel -----------------------------------------------------------------


def _approval_queue(m):
    publish(m["pg"], m["project_id"], APPROVAL, key="sql")
    m["admin"].patch(_p(m["project_id"], f"/channels/{m['channel_id']}"), json={"agent_key": "sql"})
    tools = ScriptedTools(
        schema=[{"type": "function", "function": {"name": SQL_TOOL, "parameters": {}}}],
        approval={SQL_TOOL},
        results={SQL_TOOL: ToolOutcome("rows: 1", False, 7, False, 5)},
    )
    model = ScriptedModel(turn(tools=[(SQL_TOOL, {"sql": "select 1"})]), turn("Bir satır var."))
    return m["use_queue"](InlineQueue(m["harness"], Ports(model, tools=tools)))


def _verify(m, mm_user):
    """A person's identity is verified once they asked something (their first message)."""
    queue = _answer_queue(m, "Merhaba.")
    assert _ask(m, _post(mm_user, "merhaba"), queue) is not None


def _waiting(m):
    queue = _approval_queue(m)
    post = _post(m["mm_asker"], "Kaç satır var?")
    reply = _ask(m, post, queue)
    assert reply.status == "approval", reply
    (message,) = m["fake"].thread(post.thread_id)
    buttons = message["props"]["attachments"][0]["actions"]
    return post, reply, {b["id"]: b for b in buttons}, queue


def _press(m, button, mm_user, **over):
    anon = m["client_factory"]()
    return anon.post(
        button["integration"]["url"].replace(CALLBACK, ""),
        json={
            "user_id": mm_user,
            "user_name": mm_user,
            "channel_id": "mm-dm",
            "post_id": "p-buttons",
            "context": button["integration"]["context"],
            **over,
        },
    )


def test_15_2_approval_button_approves(mm):
    """Acceptance: an approval in the channel; an authorized person's button finishes the run."""
    m = mm
    _verify(m, m["mm_analyst"])
    post, reply, buttons, _ = _waiting(m)
    assert buttons["approve"]["integration"]["url"] == (
        f"{CALLBACK}/api/v1/channels/{m['channel_id']}/mattermost/actions"
    )
    assert buttons["approve"]["name"] == _tr("approve")
    pressed = _press(m, buttons["approve"], m["mm_analyst"])
    assert pressed.status_code == 200, pressed.text
    assert pressed.json()["update"]["props"]["attachments"][0]["text"] == _tr(
        "approved_by", user=m["mm_analyst"]
    )
    (pending,) = m["spawned"]
    asyncio.run(pending)
    final = m["fake"].thread(post.thread_id)[-1]
    assert final["message"].startswith("Bir satır var.")
    status = m["pg"].execute("SELECT status FROM runs WHERE id = %s", (reply.run_id,)).fetchone()
    assert status[0] == "completed"
    decided = m["pg"].execute("SELECT status FROM approvals WHERE run_id = %s", (reply.run_id,))
    assert decided.fetchone()[0] == "approved"


def test_15_2_approval_button_forbidden(mm):
    """Acceptance: an unauthorized person ("read" access) is told "you are not allowed"."""
    m = mm
    _verify(m, m["mm_reader"])
    _, reply, buttons, _ = _waiting(m)
    pressed = _press(m, buttons["approve"], m["mm_reader"])
    assert pressed.status_code == 403, pressed.text
    code = pressed.json()["error"]["code"]
    (told,) = m["fake"].ephemerals
    assert told == (m["mm_reader"], "mm-dm", _tr("forbidden", code=code))
    assert not m["spawned"]
    status = m["pg"].execute("SELECT status FROM approvals WHERE run_id = %s", (reply.run_id,))
    assert status.fetchone()[0] == "pending"


def test_15_2_approval_unverified_403(mm):
    """A button pressed by someone with no verified channel identity: 403, told, audited."""
    m = mm
    _, _, buttons, _ = _waiting(m)
    pressed = _press(m, buttons["approve"], m["mm_analyst"])  # never asked anything here
    assert pressed.status_code == 403
    assert pressed.json()["error"]["code"] == "channel_identity_unverified"
    assert m["fake"].ephemerals == [(m["mm_analyst"], "mm-dm", _tr("no_account"))]
    assert audit_rows(m["pg"], "channel.channel_identity_unverified", project=m["project_id"])


@pytest.mark.parametrize(
    "change",
    [
        lambda c: {**c, "decision": "rejected"},
        lambda c: {**c, "sig": "0" * 64},
        lambda c: {k: v for k, v in c.items() if k != "sig"},
        lambda c: {**c, "approval_id": str(uuid.uuid4())},
    ],
)
def test_15_2_action_signature_refused(mm, change):
    m = mm
    _verify(m, m["mm_analyst"])
    _, reply, buttons, _ = _waiting(m)
    context = change(buttons["approve"]["integration"]["context"])
    pressed = _press(m, buttons["approve"], m["mm_analyst"], context=context)
    assert pressed.status_code == 401, pressed.text
    assert pressed.json()["error"]["code"].startswith("action_signature_")
    code = pressed.json()["error"]["code"]
    assert audit_rows(m["pg"], f"channel.{code}", project=m["project_id"])
    status = m["pg"].execute("SELECT status FROM approvals WHERE run_id = %s", (reply.run_id,))
    assert status.fetchone()[0] == "pending"


def test_15_2_button_of_another_channel_is_refused(mm):
    m = mm
    _verify(m, m["mm_analyst"])
    _, _, buttons, _ = _waiting(m)
    other = (
        m["admin"]
        .post(
            _p(m["project_id"], "/channels"),
            json={
                "kind": "mattermost",
                "name": "Diğer",
                "agent_key": "asistan",
                "server_url": SERVER,
                "callback_base_url": CALLBACK,
                "bot_token": BOT_TOKEN,
            },
        )
        .json()["id"]
    )
    anon = m["client_factory"]()
    pressed = anon.post(
        f"/api/v1/channels/{other}/mattermost/actions",
        json={"user_id": m["mm_analyst"], "context": buttons["approve"]["integration"]["context"]},
    )
    assert pressed.status_code == 401
    assert pressed.json()["error"]["code"] == "action_signature_invalid"
