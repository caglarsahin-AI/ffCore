"""15-2b: the Mattermost listener's parts without a stack (K-152-0004, S2 A + S2b A).

The bot WebSocket client against a real local `websockets` server on 127.0.0.1 (no network
beyond loopback): events in, the bot token in the header, the egress rules before any dial,
401 and redirects refused with codes. The pending registry's claim rules on an in-memory hash,
the channel fingerprint and the compose service.
"""

import json
import uuid
from http import HTTPStatus
from pathlib import Path

import anyio
import pytest
import yaml
from websockets.asyncio.server import serve

from ffcore.channels import listener, pending
from ffcore.channels.mattermost import MattermostError, WebSocketEvents, ws_url
from ffcore.models.channels import ChannelRow

REPO = Path(__file__).resolve().parents[3]
TOKEN = "dummy-mattermost-bot-token-15-2b"


def test_15_2b_ws_url_follows_the_server_scheme():
    assert ws_url("https://mm.kurum.local") == "wss://mm.kurum.local/api/v4/websocket"
    assert ws_url("http://mm:8065/") == "ws://mm:8065/api/v4/websocket"


def _local(settings):
    return settings.model_copy(update={"allowed_internal_hosts": ["127.0.0.1"]})


async def _read(events: WebSocketEvents) -> list[dict]:
    return [event async for event in events.events()]


def _with_server(handler, check, *, process_request=None):
    seen: dict = {}

    async def go():
        async def recording(connection, request):
            seen["authorization"] = request.headers.get("Authorization")
            if process_request is not None:
                return process_request(connection, request)
            return None

        async with serve(handler, "127.0.0.1", 0, process_request=recording) as server:
            port = server.sockets[0].getsockname()[1]
            await check(f"http://127.0.0.1:{port}", seen)

    anyio.run(go)


def test_15_2b_socket_yields_events_with_the_bot_token(settings):
    async def handler(socket):
        await socket.send(json.dumps({"event": "hello", "data": {}}))
        await socket.send("not json")  # logged and skipped, the stream goes on
        await socket.send(json.dumps({"event": "posted", "data": {"post": "{}"}}))

    async def check(url, seen):
        events = await _read(WebSocketEvents(url, TOKEN, _local(settings)))
        assert [e["event"] for e in events] == ["hello", "posted"]
        assert seen["authorization"] == f"Bearer {TOKEN}"

    _with_server(handler, check)


def test_15_2b_socket_refusals_are_coded(settings):
    async def handler(socket):
        await socket.send("{}")

    def unauthorized(connection, request):
        return connection.respond(HTTPStatus.UNAUTHORIZED, "no\n")

    async def check_401(url, seen):
        with pytest.raises(MattermostError) as exc:
            await _read(WebSocketEvents(url, TOKEN, _local(settings)))
        assert exc.value.code == "mattermost_token_invalid" and exc.value.status == 401

    _with_server(handler, check_401, process_request=unauthorized)

    def redirect(connection, request):
        response = connection.respond(HTTPStatus.FOUND, "")
        response.headers["Location"] = "ws://elsewhere.example/api/v4/websocket"
        return response

    async def check_redirect(url, seen):
        with pytest.raises(MattermostError) as exc:
            await _read(WebSocketEvents(url, TOKEN, _local(settings)))
        assert exc.value.code == "mattermost_request_failed" and exc.value.status == 302

    _with_server(handler, check_redirect, process_request=redirect)


def test_15_2b_socket_checks_egress_before_dialing(settings):
    dialed = []

    async def resolver(host, port):
        dialed.append(host)
        return ["10.0.0.5"]

    offline = settings.model_copy(update={"offline": True, "allowed_internal_hosts": []})
    with pytest.raises(MattermostError) as exc:
        anyio.run(_read, WebSocketEvents("https://mm.outside.example", TOKEN, offline))
    assert exc.value.code == "mattermost_unreachable"
    # an allowlisted external name resolving to a private address is refused at the check
    open_ = settings.model_copy(
        update={"offline": False, "egress_allowlist": ["mm.outside.example"]}
    )
    with pytest.raises(MattermostError) as exc:
        anyio.run(
            _read, WebSocketEvents("https://mm.outside.example", TOKEN, open_, resolver=resolver)
        )
    assert exc.value.code == "mattermost_unreachable" and dialed == ["mm.outside.example"]
    proxied = open_.model_copy(update={"egress_proxy_url": "http://egress-proxy:3128"})
    with pytest.raises(MattermostError) as exc:
        anyio.run(_read, WebSocketEvents("https://mm.outside.example", TOKEN, proxied))
    assert exc.value.code == "mattermost_ws_via_proxy"


def test_15_2b_socket_unreachable_is_coded(settings):
    with pytest.raises(MattermostError) as exc:
        anyio.run(_read, WebSocketEvents("http://127.0.0.1:9", TOKEN, _local(settings)))
    assert exc.value.code == "mattermost_unreachable"


class Hash:
    """The Redis hash calls the registry uses."""

    def __init__(self):
        self.data: dict[str, dict[str, str]] = {}

    async def hset(self, key, field, value):
        self.data.setdefault(key, {})[field] = value

    async def hget(self, key, field):
        return self.data.get(key, {}).get(field)

    async def hgetall(self, key):
        return {f.encode(): v for f, v in self.data.get(key, {}).items()}

    async def hdel(self, key, field):
        return 1 if self.data.get(key, {}).pop(field, None) is not None else 0

    async def expire(self, key, seconds):  # r2 NOTE-4: the registry's expiry
        return True


def test_15_2b_pending_registry_stale_and_one_claimant():
    client, channel = Hash(), uuid.uuid4()
    old, fresh = uuid.uuid4(), uuid.uuid4()

    def entry(run_id, seen):
        return pending.Pending(run_id, uuid.uuid4(), "mm-dm", "root-1", "5-0", seen)

    async def go():
        await pending.add(client, channel, entry(old, 100.0))
        await pending.add(client, channel, entry(fresh, 100.0))
        await pending.touch(client, channel, fresh, 190.0)  # its heartbeat is alive
        found = await pending.stale(client, channel, older_than_s=60, now=200.0)
        assert [e.run_id for e in found] == [old]
        assert found[0].after == "5-0" and found[0].thread_id == "root-1"
        assert await pending.claim(client, channel, old) is True
        assert await pending.claim(client, channel, old) is False  # the second claimant loses
        await pending.touch(client, channel, old, 210.0)  # a late heartbeat does not revive it
        left = await pending.stale(client, channel, older_than_s=0, now=300.0)
        assert [e.run_id for e in left] == [fresh]
        await pending.done(client, channel, fresh)
        assert await pending.stale(client, channel, older_than_s=0, now=300.0) == []

    anyio.run(go)


def test_15_2b_fingerprint_changes_with_what_the_socket_depends_on():
    def row(**kw):
        values = {
            "kind": "mattermost",
            "config": {"server_url": "https://mm", "locale": "en"},
            "secret_encrypted": b"a",
            "status": "active",
        }
        values.update(kw)
        return ChannelRow(**values)

    base = listener.fingerprint(row())
    assert listener.fingerprint(row()) == base
    assert listener.fingerprint(row(secret_encrypted=b"b")) != base  # token or key rotated
    assert listener.fingerprint(row(config={"server_url": "https://mm", "locale": "tr"})) != base
    assert listener.fingerprint(row(status="disabled")) != base


def test_15_2b_compose_runs_the_listener_from_the_backend_image():
    compose = yaml.safe_load((REPO / "deploy" / "docker-compose.yml").read_text("utf-8"))
    services = compose["services"]
    spec = services["channel-listener"]
    assert spec["image"] == services["backend"]["image"]
    assert spec["command"] == ["python", "-m", "ffcore.channels.listener"]
    assert "ports" not in spec and "build" not in spec
    assert spec["depends_on"]["backend"]["condition"] == "service_healthy"
    env = spec["environment"]
    assert env["CHANNEL_LISTENER_LEASE_S"] == "${CHANNEL_LISTENER_LEASE_S:-30}"
    assert env["DATABASE_URL"] == services["backend"]["environment"]["DATABASE_URL"]
    example = (REPO / ".env.example").read_text("utf-8")
    assert "\nCHANNEL_LISTENER_LEASE_S=30\n" in example
