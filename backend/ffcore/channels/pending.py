"""Answers on their way to a chat thread (15-2b, S2b A): what a restart must not lose.

Each answer segment (a question's run, or the part after an approval button) is written here
before it is collected and removed once its post is in the thread. While the segment waits, its
"typing" heartbeat refreshes `seen`. An entry whose heartbeat stopped belongs to a process that
died (backend or listener); the channel's listener claims it (HDEL: one taker) and delivers it
again from the same point. A recovered answer is tried once: a second failure is logged and
dropped, never retried forever.
"""

import json
import uuid
from dataclasses import dataclass

PREFIX = "ffcore:channels:pending"


@dataclass(frozen=True)
class Pending:
    run_id: uuid.UUID
    user_id: uuid.UUID
    channel_id: str  # the Mattermost channel
    thread_id: str
    after: str | None
    seen: float


def key(channel_id) -> str:
    return f"{PREFIX}:{channel_id}"


def _value(entry: Pending) -> str:
    return json.dumps(
        {
            "user_id": str(entry.user_id),
            "channel_id": entry.channel_id,
            "thread_id": entry.thread_id,
            "after": entry.after,
            "seen": entry.seen,
        }
    )


async def add(client, channel_id, entry: Pending) -> None:
    await client.hset(key(channel_id), str(entry.run_id), _value(entry))


async def touch(client, channel_id, run_id, now: float) -> None:
    raw = await client.hget(key(channel_id), str(run_id))
    if raw is None:
        return
    data = json.loads(raw)
    data["seen"] = now
    await client.hset(key(channel_id), str(run_id), json.dumps(data))


async def done(client, channel_id, run_id) -> None:
    await client.hdel(key(channel_id), str(run_id))


async def stale(client, channel_id, *, older_than_s: float, now: float) -> list[Pending]:
    found = []
    for field, raw in (await client.hgetall(key(channel_id))).items():
        data = json.loads(raw)
        if now - float(data["seen"]) < older_than_s:
            continue
        found.append(
            Pending(
                run_id=uuid.UUID(field.decode() if isinstance(field, bytes) else field),
                user_id=uuid.UUID(data["user_id"]),
                channel_id=data["channel_id"],
                thread_id=data["thread_id"],
                after=data.get("after"),
                seen=float(data["seen"]),
            )
        )
    return found


async def claim(client, channel_id, run_id) -> bool:
    """True for exactly one claimant (a listener and a late original cannot both deliver)."""
    return bool(await client.hdel(key(channel_id), str(run_id)))
