"""15-2 r2 (K-152-0010) on the real app, runtime and stores: the r1 findings' fixes.

MAJOR-2 a room answer keeps placeholders, a direct message reveals them to their owner;
MAJOR-3 (b) an e-mail/password Mattermost account is not matched unless the channel trusts
them; MINOR-1 a thread is one conversation per person, and a stale one is replaced; MINOR-2 an
`ask_user` question is answered in its thread; NOTE-3 creation refuses another kind's fields;
NOTE-5 a replaced bot token is in the audit trail. Fixtures and helpers: test_15_2_mattermost.
"""

import asyncio
import json
import os
import uuid

import anyio
import pytest
import redis.asyncio as aioredis

from ffcore.channels import chat
from ffcore.core import db
from ffcore.guardrails.masking import RedisTokenStore
from tests.integration.conftest import audit_rows
from tests.integration.runs_fixtures import *  # noqa: F403 - fixtures
from tests.integration.runs_fixtures import InlineQueue, publish
from tests.integration.runtime_support import (
    Ports,
    ScriptedModel,
    ScriptedRetriever,
    definition,
    seed_run,
    source,
    turn,
)
from tests.integration.test_15_2_mattermost import (  # noqa: F401 - the fixture
    BOT_TOKEN,
    CALLBACK,
    SERVER,
    _answer_queue,
    _ask,
    _p,
    _post,
    _tr,
    mm,
)

NAME = "Ayşe Kaya"
STORED = "Sayın <<PII_1>>, başvurunuz alındı."


def _room_post(user, text="Fesih süresi nedir?", *, thread=None):
    post = _post(user, text, thread=thread)
    return type(post)(**{**post.__dict__, "channel_id": "mm-room", "direct": False})


# --- MAJOR-2: whose eyes the answer is for --------------------------------------------------


def _masked_run(m):
    run_id = seed_run(m["pg"], m["project_id"], definition(knowledge=[]), status="completed")
    m["pg"].execute("UPDATE runs SET user_id = %s WHERE id = %s", (m["asker_id"], run_id))
    m["pg"].execute(
        "INSERT INTO run_events (run_id, seq, type, payload) VALUES (%s, 1, 'answer', %s)",
        (run_id, json.dumps({"text": STORED})),
    )
    return run_id


def _read(m, run_id, *, direct):
    async def go():
        client = aioredis.from_url(os.environ["REDIS_URL"])
        try:
            store = RedisTokenStore(client, 60)
            assert await store.token_for(str(run_id), "PERSON:" + NAME, NAME) == "<<PII_1>>"
        finally:
            await client.aclose()
        out = []
        with anyio.fail_after(20):
            async for chunk in chat.run_chunks(
                m["settings"],
                uuid.UUID(str(m["project_id"])),
                run_id,
                uuid.UUID(str(m["asker_id"])),
                None,
                direct=direct,
            ):
                out.append(chunk)
        return "".join(out)

    return asyncio.run(go())


def test_15_2_r2_room_answer_keeps_placeholders(mm):  # noqa: F811
    text = _read(mm, _masked_run(mm), direct=False)
    assert "<<PII_1>>" in text and NAME not in text


def test_15_2_r2_direct_answer_reveals_to_its_owner(mm):  # noqa: F811
    text = _read(mm, _masked_run(mm), direct=True)
    assert NAME in text and "<<PII_1>>" not in text


def test_15_2_r2_room_post_is_read_as_a_room(mm):  # noqa: F811
    """The flag travels: a room question's answer is read with the room's eyes, and its thread
    remembers it for the segment after an approval button."""
    m = mm
    seen = []

    async def spy(settings, project_id, run_id, user_id, after, *, direct):
        seen.append(direct)
        async for chunk in chat.run_chunks(
            settings, project_id, run_id, user_id, after, direct=direct
        ):
            yield chunk

    queue = _answer_queue(m)

    async def ask(post):
        from ffcore.models.channels import ChannelRow

        async with db.session_scope() as session:
            channel = await session.get(ChannelRow, uuid.UUID(m["channel_id"]))
            session.expunge(channel)
        return await chat.handle_post(channel, post, m["fake"], m["settings"], queue, chunks=spy)

    assert asyncio.run(ask(_room_post(m["mm_asker"]))) is not None
    assert asyncio.run(ask(_post(m["mm_asker"]))) is not None
    assert seen == [False, True]
    rows = (
        m["pg"]
        .execute(
            "SELECT external_channel_id, direct FROM channel_threads WHERE channel_id = %s",
            (m["channel_id"],),
        )
        .fetchall()
    )
    assert sorted(rows) == [("mm-dm", True), ("mm-room", False)]


# --- MAJOR-3 (b): e-mail/password accounts ---------------------------------------------------


def test_15_2_r2_email_account_is_not_matched_unless_trusted(mm):  # noqa: F811
    m = mm
    local = m["fake"].add("mm-local", m["fake"].users[m["mm_asker"]].email, auth_service="")
    queue = _answer_queue(m)
    post = _post(local)
    assert _ask(m, post, queue) is None
    (said,) = m["fake"].thread(post.thread_id)
    assert said["message"] == _tr("identity_unverifiable")
    assert not queue.jobs
    rows = audit_rows(m["pg"], "channel.channel_identity_unverifiable", project=m["project_id"])
    assert rows
    mapped = (
        m["pg"]
        .execute(
            "SELECT count(*) FROM channel_identities WHERE channel_id = %s AND user_id IS NOT NULL",
            (m["channel_id"],),
        )
        .fetchone()[0]
    )
    assert mapped == 0
    assert m["created"]["trust_email_accounts"] is False
    patched = m["admin"].patch(
        _p(m["project_id"], f"/channels/{m['channel_id']}"), json={"trust_email_accounts": True}
    )
    assert patched.status_code == 200 and patched.json()["trust_email_accounts"] is True
    assert _ask(m, _post(local), _answer_queue(m)) is not None


# --- MINOR-1: one conversation per person in a thread ----------------------------------------


def _conversation(m, run_id):
    return (
        m["pg"].execute("SELECT conversation_id FROM runs WHERE id = %s", (run_id,)).fetchone()[0]
    )


def test_15_2_r2_second_person_in_a_thread_gets_their_own_conversation(mm):  # noqa: F811
    m = mm
    queue = _answer_queue(m)
    first = _room_post(m["mm_asker"])
    run_a = _ask(m, first, queue).run_id
    reply_b = _ask(m, _room_post(m["mm_analyst"], "Ya ihbar?", thread=first.thread_id), queue)
    assert reply_b is not None and reply_b.status == "done", reply_b
    assert _conversation(m, run_a) != _conversation(m, reply_b.run_id)
    run_a2 = _ask(m, _room_post(m["mm_asker"], "Peki?", thread=first.thread_id), queue).run_id
    assert _conversation(m, run_a2) == _conversation(m, run_a)  # A keeps their context
    rows = (
        m["pg"]
        .execute(
            "SELECT count(*) FROM channel_threads WHERE channel_id = %s"
            " AND external_thread_id = %s",
            (m["channel_id"], first.thread_id),
        )
        .fetchone()[0]
    )
    assert rows == 2


def test_15_2_r2_thread_after_an_agent_change_starts_anew(mm):  # noqa: F811
    m = mm
    queue = _answer_queue(m)
    first = _post(m["mm_asker"])
    run1 = _ask(m, first, queue).run_id
    publish(m["pg"], m["project_id"], definition(), key="ikinci")
    m["admin"].patch(
        _p(m["project_id"], f"/channels/{m['channel_id']}"), json={"agent_key": "ikinci"}
    )
    reply = _ask(m, _post(m["mm_asker"], "Peki?", thread=first.thread_id), _answer_queue(m))
    assert reply is not None and reply.status == "done", reply
    new = _conversation(m, reply.run_id)
    assert new != _conversation(m, run1)
    (row,) = (
        m["pg"]
        .execute(
            "SELECT conversation_id FROM channel_threads WHERE channel_id = %s"
            " AND external_thread_id = %s",
            (m["channel_id"], first.thread_id),
        )
        .fetchall()
    )
    assert row[0] == new  # the thread now goes on in the new conversation


# --- MINOR-2: an ask_user question answered in the thread ------------------------------------


def test_15_2_r2_question_is_answered_in_the_thread(mm):  # noqa: F811
    m = mm
    publish(m["pg"], m["project_id"], definition(knowledge=[], ask_user=True), key="soran")
    m["admin"].patch(
        _p(m["project_id"], f"/channels/{m['channel_id']}"), json={"agent_key": "soran"}
    )
    model = ScriptedModel(
        turn(tools=[("ask_user_question", {"question": "Hangi sözleşme?"})]), turn("Tamam.")
    )
    queue = m["use_queue"](InlineQueue(m["harness"], Ports(model, ScriptedRetriever([source()]))))
    first = _post(m["mm_asker"], "Fesih süresi?")
    asked = _ask(m, first, queue)
    assert asked.status == "question", asked
    answered = _ask(m, _post(m["mm_asker"], "Hizmet sözleşmesi", thread=first.thread_id), queue)
    assert answered is not None and answered.status == "done", answered
    assert answered.run_id == asked.run_id  # the waiting run went on; no new run
    status = m["pg"].execute("SELECT status FROM runs WHERE id = %s", (asked.run_id,)).fetchone()
    assert status[0] == "completed"
    assert m["fake"].thread(first.thread_id)[-1]["message"].startswith("Tamam.")
    assert audit_rows(m["pg"], "answer_run_question", project=m["project_id"])


# --- NOTE-3 / NOTE-5: the channel API ---------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "extra"),
    [
        ("widget", {"bot_token": "x"}),
        ("widget", {"server_url": SERVER}),
        ("widget", {"trust_email_accounts": True}),
        ("mattermost", {"allowed_origins": ["https://intranet.kurum.local"]}),
        ("mattermost", {"greeting": "Merhaba"}),
    ],
)
def test_15_2_r2_create_refuses_another_kinds_fields(mm, kind, extra):  # noqa: F811
    body = {"kind": kind, "name": f"c-{uuid.uuid4().hex[:6]}", "agent_key": "asistan"}
    if kind == "widget":
        body["allowed_origins"] = ["https://intranet.kurum.local"]
    else:
        body.update(server_url=SERVER, callback_base_url=CALLBACK, bot_token=BOT_TOKEN)
    response = mm["admin"].post(_p(mm["project_id"], "/channels"), json={**body, **extra})
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "channel_field_not_for_kind"


def test_15_2_r2_replaced_bot_token_is_audited(mm):  # noqa: F811
    m = mm
    url = _p(m["project_id"], f"/channels/{m['channel_id']}")
    assert m["admin"].patch(url, json={"bot_token": "dummy-new-token-15-2-r2"}).status_code == 200
    assert m["admin"].patch(url, json={"name": "Yeni ad"}).status_code == 200
    # The update's own row shows the config only (the token lives in the encrypted secret), so
    # the replacement is its own row in the same transaction; a rename writes none.
    rows = audit_rows(m["pg"], "replace_channel_bot_token", project=m["project_id"])
    assert [(r[1], r[2]) for r in rows] == [("success", {"bot_token_replaced": True})]
    assert len(audit_rows(m["pg"], "update_channel", project=m["project_id"])) == 2
    every = (
        m["pg"]
        .execute(
            "SELECT before::text, after::text FROM audit_events WHERE project_id = %s",
            (m["project_id"],),
        )
        .fetchall()
    )
    assert "dummy-new-token-15-2-r2" not in str(every)
