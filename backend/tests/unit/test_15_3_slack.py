"""15-3: Slack's parts without a stack (K-153-0001, S1 A; K-153-0002 condition 2).

Socket Mode against a real local `websockets` server on 127.0.0.1 (no network beyond loopback):
the connection URL comes from `apps.connections.open`, every envelope is acknowledged at once
(before it is handled), a redelivered envelope is handled once, `disconnect` ends the socket.
Through the egress overlay the socket is tunnelled through the forward proxy (CONNECT), here a
tiny local one. Events become questions or button presses; a bot's message is no question.
The Web API client over a mock transport, the identity rules over a fake API.
"""

import asyncio
import json
import uuid

import anyio
import httpx2
import pytest
from websockets.asyncio.server import serve

from ffcore.channels import adapters, kinds
from ffcore.channels.dialect import Pressed
from ffcore.channels.mattermost import IncomingPost
from ffcore.channels.slack import (
    SlackBot,
    SlackError,
    SlackUser,
    SocketModeEvents,
    WebApi,
    read_envelope,
)
from ffcore.models.channels import ChannelRow

BOT = SlackBot(user_id="UBOT", team_id="T1", bot_id="BBOT")


def _local(settings):
    return settings.model_copy(update={"allowed_internal_hosts": ["127.0.0.1"]})


def _mention(text="<@UBOT> Fesih süresi nedir?", **event) -> dict:
    return {
        "envelope_id": event.pop("envelope_id", "env-1"),
        "type": "events_api",
        "payload": {
            "team_id": event.pop("team_id", "T1"),
            "event_id": event.pop("event_id", "Ev1"),
            "type": "event_callback",
            "event": {
                "type": "app_mention",
                "user": "U1",
                "text": text,
                "ts": "1700000000.000100",
                "channel": "C1",
                **event,
            },
        },
    }


def _dm(text="Fesih süresi nedir?", **event) -> dict:
    envelope = _mention(text, **event)
    envelope["payload"]["event"].update(type="message", channel_type="im", channel="D1")
    envelope["payload"]["event"].update(event)
    return envelope


def _press(value, action_id="ffcore_approve", **over) -> dict:
    payload = {
        "type": "block_actions",
        "user": {"id": "U2", "username": "ayse", "team_id": "T1"},
        "team": {"id": "T1"},
        "channel": {"id": "C1"},
        "container": {
            "type": "message",
            "message_ts": "1700000000.000300",
            "channel_id": "C1",
            "thread_ts": "1700000000.000100",
        },
        "actions": [{"action_id": action_id, "value": value}],
    }
    payload.update(over)
    return {"envelope_id": "env-p", "type": "interactive", "payload": payload}


# --- reading events ---


def test_15_3_slack_mention_is_a_question_in_its_thread():
    post = read_envelope(_mention(), BOT)
    assert isinstance(post, IncomingPost)
    assert post.text == "Fesih süresi nedir?"  # the bot's own mention is not part of it
    assert post.user_id == "U1" and post.channel_id == "C1"
    assert post.thread_id == "1700000000.000100" and not post.direct
    reply = read_envelope(_mention(thread_ts="1699999999.000001"), BOT)
    assert reply.thread_id == "1699999999.000001"  # inside a thread: that thread


def test_15_3_slack_text_entities_are_read_as_written():
    post = read_envelope(_mention("<@UBOT> A &amp; B &lt;3 &gt; 2 <@U9> bak"), BOT)
    assert post.text == "A & B <3 > 2 <@U9> bak"


def test_15_3_slack_dm_is_direct():
    post = read_envelope(_dm(), BOT)
    assert post.direct and post.channel_id == "D1" and post.text == "Fesih süresi nedir?"


@pytest.mark.parametrize(
    "envelope",
    [
        _dm(bot_id="B999"),  # another bot or integration
        _dm(subtype="bot_message"),
        _dm(subtype="message_changed"),
        _dm(user="UBOT"),  # our own message
        _mention(team_id="T2"),  # another workspace's event
        _dm(channel_type="channel"),  # a room message without our mention
        _mention("<@UBOT>   "),  # nothing asked
        {"envelope_id": "x", "type": "slash_commands", "payload": {}},
        {"type": "hello"},
    ],
)
def test_15_3_slack_what_is_not_a_question(envelope):
    assert read_envelope(envelope, BOT) is None


def test_15_3_slack_button_press_is_read():
    context = {"approval_id": "a", "decision": "approved", "sig": "s"}
    pressed = read_envelope(_press(json.dumps(context)), BOT)
    assert isinstance(pressed, Pressed)
    assert pressed.user_id == "U2" and pressed.user_name == "ayse"
    assert pressed.context == context
    assert pressed.channel_id == "C1" and pressed.thread_id == "1700000000.000100"
    assert pressed.message_ref == "1700000000.000300"
    # unreadable value: still a press (refused as unsigned, audited), never a crash
    assert read_envelope(_press("not json"), BOT).context == {}
    assert read_envelope(_press("{}", action_id="someone_elses_button"), BOT) is None
    other = _press("{}", user={"id": "U3", "username": "x", "team_id": "T2"})
    assert read_envelope(other, BOT) is None  # another workspace's press


# --- Socket Mode ---


class OpenApi:
    def __init__(self, url):
        self.url = url
        self.opened = 0

    async def open_connection(self) -> str:
        self.opened += 1
        return self.url


def test_15_3_slack_socket_acks_every_envelope_and_dedupes(settings):
    received: list = []
    first = _mention()
    second = _dm(envelope_id="env-2", event_id="Ev2", ts="1700000000.000200")
    redelivered = {**first, "retry_attempt": 1, "retry_reason": "timeout"}

    async def handler(socket):
        await socket.send(json.dumps({"type": "hello", "num_connections": 1}))
        for envelope in (first, redelivered, second):
            await socket.send(json.dumps(envelope))
            received.append(json.loads(await socket.recv()))  # the ack, before the next one
        await socket.send(json.dumps({"type": "disconnect", "reason": "refresh_requested"}))
        try:
            await socket.recv()
        except Exception:  # noqa: BLE001 - the client closes after disconnect
            pass

    async def go():
        async with serve(handler, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            api = OpenApi(f"ws://127.0.0.1:{port}/link/?ticket=t")
            events = SocketModeEvents(api, _local(settings))
            got = [e async for e in events.events()]
            return api, got

    api, got = anyio.run(go)
    assert api.opened == 1
    assert [a["envelope_id"] for a in received] == ["env-1", "env-1", "env-2"]
    assert [e["envelope_id"] for e in got] == ["env-1", "env-2"]  # handled once


def test_15_3_slack_socket_dedupe_survives_a_reconnect(settings):
    async def handler(socket):
        await socket.send(json.dumps(_mention()))
        await socket.recv()
        await socket.send(json.dumps({"type": "disconnect", "reason": "refresh_requested"}))

    async def go():
        async with serve(handler, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            events = SocketModeEvents(OpenApi(f"ws://127.0.0.1:{port}/"), _local(settings))
            one = [e async for e in events.events()]
            two = [e async for e in events.events()]  # the listener reopens the same object
            return one, two

    one, two = anyio.run(go)
    assert len(one) == 1 and two == []


def test_15_3_slack_socket_checks_egress_before_dialing(settings):
    offline = settings.model_copy(update={"offline": True, "allowed_internal_hosts": []})
    events = SocketModeEvents(OpenApi("wss://wss-primary.slack.com/link/?ticket=t"), offline)
    with pytest.raises(SlackError) as exc:
        anyio.run(lambda: _drain(events))
    assert exc.value.code == "slack_unreachable"
    not_listed = settings.model_copy(update={"egress_allowlist": ["slack.com"]})
    events = SocketModeEvents(OpenApi("wss://wss-primary.slack.com/link/"), not_listed)
    with pytest.raises(SlackError) as exc:
        anyio.run(lambda: _drain(events))
    assert exc.value.code == "slack_unreachable"
    other = SocketModeEvents(OpenApi("https://wss-primary.slack.com/link/"), not_listed)
    with pytest.raises(SlackError) as exc:
        anyio.run(lambda: _drain(other))
    assert exc.value.code == "slack_socket_url_invalid"


async def _drain(events):
    return [e async for e in events.events()]


def test_15_3_slack_socket_goes_through_the_egress_proxy(settings):
    """The egress overlay's forward proxy carries the socket (CONNECT), the host name is sent to
    the proxy unresolved (the app network has no outside DNS)."""
    connects: list[str] = []

    async def handler(socket):
        await socket.send(json.dumps(_mention()))
        await socket.recv()
        await socket.send(json.dumps({"type": "disconnect", "reason": "refresh_requested"}))

    async def go():
        async with serve(handler, "127.0.0.1", 0) as server:
            ws_port = server.sockets[0].getsockname()[1]

            async def tunnel(reader, writer):
                request = await reader.readuntil(b"\r\n\r\n")
                connects.append(request.split(b"\r\n", 1)[0].decode())
                up_reader, up_writer = await asyncio.open_connection("127.0.0.1", ws_port)
                writer.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
                await writer.drain()

                async def pipe(src, dst):
                    try:
                        while data := await src.read(65536):
                            dst.write(data)
                            await dst.drain()
                    except Exception:  # noqa: BLE001 - either side closing ends the pipe
                        pass
                    finally:
                        dst.close()

                await asyncio.gather(pipe(reader, up_writer), pipe(up_reader, writer))

            proxy = await asyncio.start_server(tunnel, "127.0.0.1", 0)
            proxy_port = proxy.sockets[0].getsockname()[1]
            proxied = settings.model_copy(
                update={
                    "egress_allowlist": ["*.slack.com"],
                    "egress_proxy_url": f"http://127.0.0.1:{proxy_port}",
                    "allowed_internal_hosts": ["127.0.0.1"],
                }
            )
            events = SocketModeEvents(OpenApi("ws://wss-primary.slack.com/link/"), proxied)
            try:
                return [e async for e in events.events()]
            finally:
                proxy.close()

    got = asyncio.run(go())
    assert len(got) == 1
    assert connects == ["CONNECT wss-primary.slack.com:80 HTTP/1.1"]


def test_15_3_slack_socket_unreachable_proxy_is_coded_not_bypassed(settings):
    proxied = settings.model_copy(
        update={
            "egress_allowlist": ["*.slack.com"],
            "egress_proxy_url": "http://127.0.0.1:9",
            "allowed_internal_hosts": ["127.0.0.1"],
        }
    )
    events = SocketModeEvents(OpenApi("wss://wss-primary.slack.com/link/"), proxied)
    with pytest.raises(SlackError) as exc:
        anyio.run(lambda: _drain(events))
    assert exc.value.code == "slack_unreachable"


# --- the Web API client ---


def _client(handler, token):
    return httpx2.AsyncClient(
        transport=httpx2.MockTransport(handler), headers={"Authorization": f"Bearer {token}"}
    )


def test_15_3_slack_web_api_calls_and_codes(settings):
    calls: list[tuple[str, str, dict]] = []

    def handler(request):
        # users.info is a read method: a query string; the others take a JSON body
        body = (
            dict(request.url.params)
            if request.method == "GET"
            else json.loads(request.content or b"{}")
        )
        calls.append((request.url.path, request.headers["Authorization"], body))
        path = request.url.path
        if path == "/api/auth.test":
            return httpx2.Response(
                200, json={"ok": True, "user_id": "UBOT", "team_id": "T1", "bot_id": "BBOT"}
            )
        if path == "/api/users.info":
            return httpx2.Response(
                200,
                json={
                    "ok": True,
                    "user": {
                        "id": "U1",
                        "team_id": "T1",
                        "name": "ali",
                        "is_bot": False,
                        "deleted": False,
                        "is_restricted": False,
                        "is_ultra_restricted": False,
                        "is_email_confirmed": True,
                        "profile": {"email": "ali@kurum.local"},
                    },
                },
            )
        if path == "/api/chat.postMessage":
            return httpx2.Response(200, json={"ok": True, "ts": "1.2"})
        if path == "/api/apps.connections.open":
            return httpx2.Response(200, json={"ok": True, "url": "wss://wss-primary.slack.com/x"})
        return httpx2.Response(200, json={"ok": False, "error": "unknown_method"})

    async def go():
        api = WebApi(
            "xoxb-bot",
            "xapp-app",
            settings,
            client=_client(handler, "xoxb-bot"),
            app_client=_client(handler, "xapp-app"),
        )
        bot = await api.me()
        user = await api.user("U1")
        ts = await api.post_message({"channel": "C1", "thread_ts": "1.1", "text": "x"})
        url = await api.open_connection()
        with pytest.raises(SlackError) as exc:
            await api.update_message("C1", "1.2", {"text": "y"})  # unknown_method here
        await api.aclose()
        return bot, user, ts, url, exc.value

    bot, user, ts, url, error = anyio.run(go)
    assert bot == BOT and ts == "1.2" and url == "wss://wss-primary.slack.com/x"
    assert user.email == "ali@kurum.local" and user.email_confirmed and user.team_id == "T1"
    assert error.code == "slack_request_failed"
    open_call = [c for c in calls if c[0] == "/api/apps.connections.open"][0]
    assert open_call[1] == "Bearer xapp-app"  # the app-level token opens the socket
    assert all(c[1] == "Bearer xoxb-bot" for c in calls if c[0] != "/api/apps.connections.open")
    users_info = [c for c in calls if c[0] == "/api/users.info"][0]
    assert users_info[2] == {"user": "U1"}


@pytest.mark.parametrize(
    ("answer", "code"),
    [
        (httpx2.Response(200, json={"ok": False, "error": "invalid_auth"}), "slack_token_invalid"),
        (httpx2.Response(200, json={"ok": False, "error": "token_revoked"}), "slack_token_invalid"),
        (httpx2.Response(429, headers={"Retry-After": "3"}), "slack_rate_limited"),
        (httpx2.Response(500), "slack_request_failed"),
    ],
)
def test_15_3_slack_web_api_refusals_are_coded(settings, answer, code):
    async def go():
        api = WebApi(
            "xoxb",
            "xapp",
            settings,
            client=_client(lambda r: answer, "xoxb"),
            app_client=_client(lambda r: answer, "xapp"),
        )
        try:
            await api.me()
        finally:
            await api.aclose()

    with pytest.raises(SlackError) as exc:
        anyio.run(go)
    assert exc.value.code == code


def test_15_3_slack_web_api_unreachable_is_coded(settings):
    def broken(request):
        raise httpx2.ConnectError("down")

    async def go():
        api = WebApi(
            "xoxb", "xapp", settings, client=_client(broken, "x"), app_client=_client(broken, "x")
        )
        try:
            await api.me()
        finally:
            await api.aclose()

    with pytest.raises(SlackError) as exc:
        anyio.run(go)
    assert exc.value.code == "slack_unreachable"


# --- who is asking (S4 A, K-153-0002 condition 4) ---


def _channel(team_id="T1") -> ChannelRow:
    return ChannelRow(
        id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        kind="slack",
        name="Slack",
        config={"team_id": team_id, "locale": "en"},
        status="active",
        created_by="t",
    )


class People:
    def __init__(self, user: SlackUser):
        self._user = user

    async def user(self, user_id):
        return self._user


def _user(**over) -> SlackUser:
    base = dict(
        user_id="U1",
        team_id="T1",
        name="ali",
        email="ali@kurum.local",
        email_confirmed=True,
        is_bot=False,
        deleted=False,
        restricted=False,
        ultra_restricted=False,
        stranger=False,
    )
    base.update(over)
    return SlackUser(**base)


@pytest.mark.parametrize(
    ("over", "refusal"),
    [
        ({}, None),
        ({"email_confirmed": False}, "channel_identity_unverifiable"),
        ({"team_id": "T2"}, "channel_identity_unverifiable"),
        ({"restricted": True}, "channel_identity_unverifiable"),  # multi-channel guest
        ({"ultra_restricted": True}, "channel_identity_unverifiable"),  # single-channel guest
        ({"stranger": True}, "channel_identity_unverifiable"),  # Slack Connect
        ({"is_bot": True}, "channel_identity_unverifiable"),
        ({"deleted": True}, "channel_identity_unverifiable"),
        ({"email": ""}, "email_hidden"),
    ],
)
def test_15_3_slack_identity_rules(settings, over, refusal):
    adapter = adapters.adapter_for(_channel(), People(_user(**over)), settings)
    person = anyio.run(adapter.person, "U1")
    assert person.refusal == refusal
    assert person.sub == "slack:T1:U1"
    if refusal is None:
        assert person.email == "ali@kurum.local"


def test_15_3_slack_and_teams_are_llmaas_only(settings):
    airgap = settings.model_copy(update={"deploy_profile": "airgap"})
    for kind in ("slack", "teams"):
        assert kinds.creatable(kind, settings)
        assert not kinds.creatable(kind, airgap) and not kinds.available(kind, airgap)
