"""The reply collector (15-2, K-152-0001 item 1): one run's events -> one channel reply.

Channels have no streaming (brief 15): the collector reads the run's own event stream (the same
SSE text the chat gets, `runtime.events.follow`, which also keeps the run marked as listened),
keeps the answer, the sources and the tool names, and returns one `ChannelReply` when the run
ends or waits for a person. Meanwhile the sink shows "typing", and once, if nothing has ended by
`interim_after_s` (CHANNEL_INTERIM_AFTER_S), a "preparing your answer" message (a CPU model can
take minutes). A stream that ends without an outcome is an error reply, never a silent empty one.
"""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Protocol

from ffcore.channels.replies import ApprovalPrompt, ChannelReply, SourceLink

TYPING_EVERY_S = 4.0  # Mattermost shows "typing" for about five seconds per signal


class ReplySink(Protocol):
    async def on_typing(self) -> None: ...

    async def on_interim(self) -> None: ...


def parse_sse(chunk: str) -> tuple[str | None, str, dict] | None:
    """(id, event, data) of one rendered SSE message; None for a keepalive comment."""
    event_id, event, data = None, None, None
    for line in chunk.splitlines():
        if line.startswith("id: "):
            event_id = line[4:]
        elif line.startswith("event: "):
            event = line[7:]
        elif line.startswith("data: "):
            data = json.loads(line[6:])
    if event is None:
        return None
    return event_id, event, data if isinstance(data, dict) else {}


def _source(item: dict) -> SourceLink:
    return SourceLink(
        n=int(item["n"]),
        title=str(item.get("document_name") or ""),
        url=item.get("source_url"),
        page=item.get("page"),
    )


def _apply(reply: ChannelReply, sources: dict[int, SourceLink], event: str, data: dict) -> bool:
    """Fold one event into the reply; True when the segment has ended."""
    if event == "progress" and reply.run_id is None and data.get("run_id"):
        reply.run_id = str(data["run_id"])
    elif event == "token":
        reply.text += str(data.get("text", ""))
    elif event == "sources":
        for item in data.get("sources") or []:
            sources.setdefault(int(item["n"]), _source(item))
    elif event == "tool_call":
        reply.tools.append(str(data.get("name", "")))
    elif event == "approval_required":
        reply.status = "approval"
        reply.approval = ApprovalPrompt(
            approval_id=str(data["approval_id"]),
            action=str(data.get("action", "")),
            arguments=data.get("arguments"),
            assign_to=str(data.get("assign_to", "")),
            expires_at=data.get("expires_at"),
        )
        return True
    elif event == "question":
        reply.status, reply.question = "question", str(data.get("question", ""))
        return True
    elif event == "error":
        reply.status, reply.error_code = "error", str(data.get("code") or "run_failed")
        return True
    elif event == "done":
        reply.status = "done"
        reply.run_id = reply.run_id or (str(data["run_id"]) if data.get("run_id") else None)
        return True
    return False


async def collect(
    chunks: AsyncIterator[str],
    sink: ReplySink,
    *,
    interim_after_s: float,
    typing_every_s: float = TYPING_EVERY_S,
) -> ChannelReply:
    reply = ChannelReply(status="error")
    sources: dict[int, SourceLink] = {}

    async def read() -> bool:
        async for chunk in chunks:
            parsed = parse_sse(chunk)
            if parsed is None:
                continue
            event_id, event, data = parsed
            reply.last_event_id = event_id or reply.last_event_id
            if _apply(reply, sources, event, data):
                return True
        return False

    loop = asyncio.get_running_loop()
    started = loop.time()
    interim_sent = False
    reader = asyncio.ensure_future(read())
    try:
        while True:
            done, _ = await asyncio.wait({reader}, timeout=typing_every_s)
            if done:
                break
            await sink.on_typing()
            if not interim_sent and loop.time() - started >= interim_after_s:
                interim_sent = True
                await sink.on_interim()
        ended = reader.result()
    finally:
        if not reader.done():
            reader.cancel()
    if not ended:
        reply.status, reply.error_code = "error", "channel_stream_ended"
    reply.sources = [sources[n] for n in sorted(sources)]
    return reply
