"""15-2b: the channel listener on the real app, runtime, Redis and 07 (K-152-0004, S2b A).

Mattermost is a fake (REST in memory, the WebSocket as a list of events); everything behind it
is real: the channel's Redis lease, the pending registry, the 06a run, the approval button,
channel_threads. The headline: an answer whose process stopped is delivered by the listener.
"""

import asyncio
import json
import time
import uuid

import anyio
import redis

from ffcore.channels import chat, listener, pending
from ffcore.channels.mattermost import BotIdentity, MattermostError
from ffcore.core import db
from ffcore.models.channels import ChannelRow
from ffcore.runtime import events as run_events
from tests.integration.runs_fixtures import *  # noqa: F403 - fixtures
from tests.integration.test_15_2_mattermost import (  # noqa: F401 - fixtures
    ANSWER,
    FakeMattermost,
    _answer_queue,
    _ask,
    _clean_counters,
    _post,
    _press,
    _verify,
    _waiting,
    mm,
)

BOT = BotIdentity(user_id="mm-bot", username="ffcore")


class Bot(FakeMattermost):
    """The fake server with a bot account; `fail_posts` makes the next posts fail."""

    def __init__(self, base: FakeMattermost):
        super().__init__()
        self.users, self.posts, self.ephemerals = base.users, base.posts, base.ephemerals
        self.fail_posts = 0

    async def me(self):
        return BOT

    async def create_post(self, payload):
        if self.fail_posts:
            self.fail_posts -= 1
            raise MattermostError("mattermost_unreachable")
        return await super().create_post(payload)


class Socket:
    """MattermostEvents: the given events once, then an open, quiet socket."""

    def __init__(self, events):
        self.items, self.opened = list(events), 0

    async def events(self):
        self.opened += 1
        for item in self.items:
            yield item
        self.items = []
        await anyio.sleep_forever()


def _posted(user, text, *, post_id=None, channel_type="D"):
    post = {
        "id": post_id or f"p-{uuid.uuid4().hex[:8]}",
        "user_id": user,
        "channel_id": "mm-dm",
        "root_id": "",
        "message": text,
        "type": "",
    }
    return {"event": "posted", "data": {"post": json.dumps(post), "channel_type": channel_type}}


async def _channel(m) -> ChannelRow:
    async with db.session_scope() as session:
        row = await session.get(ChannelRow, uuid.UUID(m["channel_id"]))
        session.expunge(row)
    return row


def _registry(m) -> dict:
    client = redis.Redis.from_url(m["settings"].redis_url.get_secret_value())
    try:
        return client.hgetall(pending.key(m["channel_id"]))
    finally:
        client.close()


def _age(m, seconds=3600):
    """Every pending entry of the channel looks as old as a dead process's."""
    client = redis.Redis.from_url(m["settings"].redis_url.get_secret_value())
    try:
        for field, raw in client.hgetall(pending.key(m["channel_id"])).items():
            data = json.loads(raw)
            data["seen"] -= seconds
            client.hset(pending.key(m["channel_id"]), field, json.dumps(data))
    finally:
        client.close()


def _recover(m, bot, queue) -> int:
    async def go():
        channel = await _channel(m)
        client = run_events.redis_client(m["settings"])
        try:
            return await listener.recover(
                channel, bot, m["settings"], client, listener.Wiring(queue=queue)
            )
        finally:
            await client.aclose()

    return asyncio.run(go())


def test_15_2_listener_recovers_pending(mm):  # noqa: F811 - the imported fixture
    """Acceptance: the backend stops after an approval button; the listener delivers the rest."""
    m = mm
    bot = Bot(m["fake"])
    _verify(m, m["mm_analyst"])
    post, reply, buttons, queue = _waiting(m)
    assert _press(m, buttons["approve"], m["mm_analyst"]).status_code == 200
    (work,) = m["spawned"]
    work.close()  # the process died before the segment ran: nothing was posted
    assert str(reply.run_id).encode() in _registry(m)
    assert _recover(m, bot, queue) == 0  # a fresh entry may still be in someone's hands
    _age(m)
    assert _recover(m, bot, queue) == 1
    final = bot.thread(post.thread_id)[-1]
    assert final["message"].startswith("Bir satır var.")
    assert _registry(m) == {}
    assert _recover(m, bot, queue) == 0  # delivered once, never twice


def test_15_2b_answer_lost_on_the_way_is_recovered_once(mm):  # noqa: F811 - the imported fixture
    """The post failed (listener gone, server down): the answer is in the registry, recovered
    once; a recovery that fails again is dropped and logged, not retried forever."""
    m = mm
    bot = Bot(m["fake"])
    queue = _answer_queue(m)
    post = _post(m["mm_asker"])
    bot.fail_posts = 1

    async def ask():
        return await chat.handle_post(await _channel(m), post, bot, m["settings"], queue)

    try:
        asyncio.run(ask())
        raise AssertionError("the failed post must surface")
    except MattermostError:
        pass
    assert bot.thread(post.thread_id) == []
    _age(m)
    assert _recover(m, bot, queue) == 1
    (answer,) = bot.thread(post.thread_id)
    assert answer["message"].startswith(ANSWER)

    second = _post(m["mm_asker"], "Bir soru daha?")
    bot.fail_posts = 1
    try:
        asyncio.run(chat.handle_post(asyncio.run(_channel(m)), second, bot, m["settings"], queue))
    except MattermostError:
        pass
    _age(m)
    bot.fail_posts = 1  # the recovery fails too
    assert _recover(m, bot, queue) == 0
    assert _registry(m) == {} and bot.thread(second.thread_id) == []


def test_15_2b_lease_is_one_holder_at_a_time(mm):  # noqa: F811 - the imported fixture
    m = mm

    async def go():
        client = run_events.redis_client(m["settings"])
        try:
            first = listener.Lease(client, m["channel_id"], "a", 5)
            second = listener.Lease(client, m["channel_id"], "b", 5)
            assert await first.acquire() and not await second.acquire()
            assert await first.renew() and not await second.renew()
            await second.release()  # not the holder: nothing happens
            assert not await second.acquire()
            await first.release()
            assert await second.acquire()
            await second.release()
        finally:
            await client.aclose()

    asyncio.run(go())


def test_15_2b_listener_answers_from_the_socket_and_lets_go(mm):  # noqa: F811 - the imported fixture
    """The listener takes the channel's lease, answers a DM and an @mention in a room, ignores
    its own posts and other rooms' chatter, and releases the lease when it stops."""
    m = mm
    bot = Bot(m["fake"])
    queue = _answer_queue(m)
    asked = _posted(m["mm_asker"], "Fesih süresi nedir?", post_id="p-dm")
    mention = _posted(m["mm_asker"], "@ffcore Fesih süresi?", post_id="p-room", channel_type="O")
    chatter = _posted(m["mm_asker"], "öğle yemeği?", channel_type="O")
    own = _posted(BOT.user_id, "kendi cevabım")
    socket = Socket([{"event": "hello", "data": {}}, chatter, own, asked, mention])
    wiring = listener.Wiring(
        queue=queue,
        api_for=lambda channel, settings: bot,
        # Channels left by other tests are active too: each gets its own quiet socket, so the
        # questions reach only this test's channel (one socket per channel, as in a deployment).
        events_for=lambda channel, settings: (
            socket if str(channel.id) == m["channel_id"] else Socket([])
        ),
        poll_s=0.2,
    )
    lease_key = f"{listener.LEASE_PREFIX}:{m['channel_id']}"

    async def go():
        stop = anyio.Event()
        holder = {}

        async def watch():
            deadline = time.monotonic() + 60
            client = run_events.redis_client(m["settings"])
            try:
                while time.monotonic() < deadline:
                    value = await client.get(lease_key)
                    if value is not None:
                        holder["value"] = value
                    if bot.thread("p-dm") and bot.thread("p-room"):
                        break
                    await anyio.sleep(0.1)
            finally:
                await client.aclose()
                stop.set()

        async with anyio.create_task_group() as tg:
            tg.start_soon(watch)
            await listener.run(m["settings"], wiring, stop=stop)
        return holder

    holder = asyncio.run(go())
    assert holder.get("value") == wiring.holder.encode()
    (dm,) = bot.thread("p-dm")
    (room,) = bot.thread("p-room")
    assert dm["message"].startswith(ANSWER) and room["message"].startswith(ANSWER)
    assert len(bot.posts) == 2 and socket.opened == 1
    client = redis.Redis.from_url(m["settings"].redis_url.get_secret_value())
    try:
        assert client.get(lease_key) is None
    finally:
        client.close()
