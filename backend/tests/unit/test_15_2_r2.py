"""15-2 r2 (K-152-0010): the r1 findings' fixes without a stack.

MAJOR-1 the Mattermost formatter defuses what the room would act on (channel-wide mentions,
images fetched on sight, forged links in source names); MAJOR-3 (a) webhook and bot posts are
not questions, (b) the server's `auth_service` reaches the flow; MAJOR-2 the pending entry keeps
whether its thread is a direct message; MINOR-3 a listener that keeps failing raises an alert;
NOTE-4 pending entries expire and a closed channel's leftovers are logged.
"""

import json
import logging
import uuid

import anyio
import pytest

from ffcore.channels import formatting, listener, mattermost, pending
from ffcore.channels.replies import ApprovalPrompt, ChannelReply, SourceLink

ZWSP = "​"


def _render(reply: ChannelReply, **kw) -> dict:
    return formatting.MattermostFormatter(max_sources=3, locale="en").render(reply, **kw)


# --- MAJOR-1: the formatter -----------------------------------------------------------------


@pytest.mark.parametrize("mention", ["@channel", "@all", "@here", "@Channel", "@HERE"])
def test_15_2_r2_formatter_defuses_channel_wide_mentions(mention):
    message = _render(ChannelReply(status="done", text=f"Duyuru {mention}: toplantı"))["message"]
    assert mention not in message
    assert f"@{ZWSP}{mention[1:]}" in message  # still readable, no longer a mention


def test_15_2_r2_formatter_keeps_a_person_mention_and_an_e_mail():
    message = _render(ChannelReply(status="done", text="@ayse ve ali@all.example"))["message"]
    assert "@ayse" in message and "ali@all.example" in message


def test_15_2_r2_formatter_turns_images_into_text():
    text = "Sonuç ![x](https://attacker.example/p.png?d=SECRET-ROW) ve ![](http://a.example/b)"
    message = _render(ChannelReply(status="done", text=text))["message"]
    assert "![" not in message
    assert "](https://attacker.example" not in message and "](http://a.example" not in message
    assert "`https://attacker.example/p.png?d=SECRET-ROW`" in message  # shown, never fetched


def test_15_2_r2_formatter_escapes_a_source_name():
    reply = ChannelReply(
        status="done",
        text="Cevap [1]",
        sources=[
            SourceLink(
                n=1,
                title="Doc](https://attacker.example) x [",
                url="https://kb.local/d/1",
                page=None,
            )
        ],
    )
    message = _render(reply)["message"]
    assert "[Doc](https://attacker.example)" not in message
    line = next(ln for ln in message.splitlines() if ln.startswith("1. "))
    assert line.endswith("](https://kb.local/d/1)")
    assert line.count("](") == 1  # one link: the source's own


def test_15_2_r2_formatter_source_url_cannot_break_out():
    reply = ChannelReply(
        status="done",
        sources=[SourceLink(n=1, title="A", url="https://kb.local/a b)(x", page=None)],
    )
    line = _render(reply)["message"].splitlines()[-1]
    assert line == "1. [A](https://kb.local/a%20b%29%28x)"


def test_15_2_r2_formatter_question_and_approval_take_the_same_path():
    question = _render(
        ChannelReply(status="question", question="@all ![q](https://x.example/q.png) hangisi?")
    )["message"]
    assert "@all" not in question and "![" not in question
    reply = ChannelReply(
        status="approval",
        approval=ApprovalPrompt("a1", "drop](https://attacker.example) @here", {}, "analyst", None),
    )
    out = _render(reply, action_url="https://ffcore.local/x", sign=lambda a, d: {"s": d})
    attachment = out["props"]["attachments"][0]
    assert "](https://attacker.example)" not in attachment["title"]
    assert "@here" not in attachment["title"]


def test_15_2_r2_formatter_tool_names_are_defused():
    message = _render(ChannelReply(status="done", text="x", tools=["@channel"]))["message"]
    assert "@channel" not in message


# --- MAJOR-3 (a): webhook and bot posts are not questions ---------------------------------


BOT = mattermost.BotIdentity(user_id="bot1", username="asistan")


def _event(props: dict, *, channel_type="O", message="@asistan fesih süresi nedir"):
    post = {
        "id": "p1",
        "user_id": "u1",
        "channel_id": "mmchan",
        "root_id": "",
        "message": message,
        "type": "",
        "props": props,
    }
    return {"event": "posted", "data": {"channel_type": channel_type, "post": json.dumps(post)}}


@pytest.mark.parametrize(
    ("props", "code"),
    [
        ({"from_webhook": "true"}, "channel_post_from_webhook"),
        ({"from_bot": "true"}, "channel_post_from_bot"),
        ({"override_username": "ayse"}, "channel_post_overridden_name"),
    ],
)
@pytest.mark.parametrize("channel_type", ["O", "D"])
def test_15_2_r2_webhook_and_bot_posts_are_not_questions(props, code, channel_type, caplog):
    caplog.set_level(logging.INFO, logger="ffcore.channels.mattermost")
    assert mattermost.read_post(_event(props, channel_type=channel_type), BOT) is None
    assert f"channel_post_ignored code={code} post=p1" in caplog.text


def test_15_2_r2_ordinary_props_still_ask():
    post = mattermost.read_post(
        _event({"from_webhook": "false", "disable_group_highlight": True}), BOT
    )
    assert post is not None and post.text == "fesih süresi nedir"


# --- MAJOR-3 (b): the account's sign-in method reaches the flow ------------------------------


class _Response:
    def __init__(self, body):
        self.status_code = 200
        self._body = body
        self.content = json.dumps(body).encode()

    def json(self):
        return self._body


class _Client:
    def __init__(self, body):
        self.body = body

    async def request(self, method, url, json=None):
        return _Response(self.body)


@pytest.mark.parametrize(("auth", "expected"), [("ldap", "ldap"), ("", ""), (None, "")])
def test_15_2_r2_user_carries_auth_service(settings, auth, expected):
    body = {"id": "u1", "username": "ayse", "email": "a@kurum.local", "auth_service": auth}
    api = mattermost.RestApi("https://mm", "t", settings, client=_Client(body))
    user = anyio.run(api.user, "u1")
    assert user.auth_service == expected


# --- MAJOR-2 + NOTE-4: pending entries ------------------------------------------------------


class Hash:
    """The Redis calls the registry uses: a hash with an expiry."""

    def __init__(self):
        self.data: dict[str, dict[str, str]] = {}
        self.ttl: dict[str, int] = {}

    async def hset(self, key, field, value):
        self.data.setdefault(key, {})[field] = value

    async def hget(self, key, field):
        return self.data.get(key, {}).get(field)

    async def hgetall(self, key):
        return {f.encode(): v for f, v in self.data.get(key, {}).items()}

    async def hdel(self, key, field):
        return 1 if self.data.get(key, {}).pop(field, None) is not None else 0

    async def hlen(self, key):
        return len(self.data.get(key, {}))

    async def expire(self, key, seconds):
        self.ttl[key] = seconds
        return True


def test_15_2_r2_pending_keeps_direct_and_expires():
    client, channel = Hash(), uuid.uuid4()
    dm, room = uuid.uuid4(), uuid.uuid4()

    async def go():
        await pending.add(
            client, channel, pending.Pending(dm, uuid.uuid4(), "c", "t", None, 1.0, True)
        )
        await pending.add(client, channel, pending.Pending(room, uuid.uuid4(), "c", "t", None, 1.0))
        assert client.ttl[pending.key(channel)] == pending.TTL_S
        found = {
            e.run_id: e.direct
            for e in await pending.stale(client, channel, older_than_s=0, now=9.0)
        }
        assert found == {dm: True, room: False}
        client.ttl.clear()
        await pending.touch(client, channel, dm, 5.0)
        assert client.ttl[pending.key(channel)] == pending.TTL_S  # a heartbeat keeps it alive

    anyio.run(go)


def test_15_2_r2_pending_entry_without_direct_is_not_direct():
    # An entry written before r2 has no `direct`: read as a room (placeholders kept).
    client, channel, run_id = Hash(), uuid.uuid4(), uuid.uuid4()
    client.data[pending.key(channel)] = {
        str(run_id): json.dumps(
            {
                "user_id": str(uuid.uuid4()),
                "channel_id": "c",
                "thread_id": "t",
                "after": None,
                "seen": 1,
            }
        )
    }
    (entry,) = anyio.run(lambda: pending.stale(client, channel, older_than_s=0, now=9.0))
    assert entry.direct is False


def test_15_2_r2_closed_channel_leftovers_are_logged(caplog):
    client, channel = Hash(), uuid.uuid4()
    caplog.set_level(logging.WARNING, logger="ffcore.channels.listener")

    async def go():
        assert await listener.report_left(client, channel) == 0
        await pending.add(
            client, channel, pending.Pending(uuid.uuid4(), uuid.uuid4(), "c", "t", None, 1.0)
        )
        return await listener.report_left(client, channel)

    assert anyio.run(go) == 1
    assert f"channel_pending_left channel={channel} count=1" in caplog.text


# --- MINOR-3: a listener that keeps failing raises an alert ---------------------------------


class _Api:
    async def me(self):
        return BOT


class _Broken:
    def __init__(self):
        self.calls = 0

    def events(self):
        self.calls += 1

        async def gen():
            raise mattermost.MattermostError("mattermost_token_invalid", 401)
            yield  # pragma: no cover

        return gen()


def test_15_2_r2_listener_alerts_after_consecutive_failures(settings, monkeypatch):
    from ffcore.services import alerts

    emitted = []

    async def emit(settings, kind, payload, *, project_id=None, dedupe_key, severity=None):
        emitted.append((kind, payload, project_id, dedupe_key))
        return []

    monkeypatch.setattr(alerts, "emit", emit)
    channel = type("C", (), {"id": uuid.uuid4(), "project_id": uuid.uuid4(), "name": "MM"})()
    events = _Broken()
    wiring = listener.Wiring(queue=None, reconnect_s=(0,))

    async def go():
        async with anyio.create_task_group() as tg:
            tg.start_soon(listener._listen, channel, _Api(), events, settings, wiring, tg)
            while events.calls < listener.ALERT_AFTER + 2:
                await anyio.sleep(0.01)
            tg.cancel_scope.cancel()

    anyio.run(go)
    assert emitted, "no alert after repeated failures"
    kind, payload, project_id, key = emitted[0]
    assert kind == "channel_listener_failed" and project_id == channel.project_id
    assert payload == {
        "channel_id": str(channel.id),
        "channel": "MM",
        "code": "mattermost_token_invalid",
    }
    assert key.startswith(f"channel_listener_failed:{channel.id}:")  # once per channel and hour
    # the first ALERT_AFTER - 1 failures are only logged; from then on every failure asks (the
    # dedupe key keeps it to one alert an hour); the last call may be cancelled mid-way
    calls = events.calls
    assert calls - listener.ALERT_AFTER <= len(emitted) <= calls - listener.ALERT_AFTER + 1
