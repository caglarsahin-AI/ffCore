"""15-2: the channel core without a stack (K-152-0001 items 1-3, 5).

The reply collector (run events -> one reply, typing, one "preparing" message), the format
translator (Formatter contract, Mattermost Markdown), the signed approval buttons (S4) and the
Mattermost post reading (DM, mention, own posts, thread root).
"""

import asyncio
import json

import pytest

from ffcore.channels import actions, aggregator, formatting, mattermost, texts
from ffcore.channels.replies import ApprovalPrompt, ChannelReply, SourceLink
from ffcore.runtime.events import SseMessage

KEY = "k" * 43
CHANNEL = "6f1c2c1e-6a51-4f4e-9b1e-3c3f0c7f2a11"
APPROVAL = "0b5e8f7a-2d0e-4a43-8a8e-2f7a6e2b1c90"


def _sse(n, event, data):
    return SseMessage(f"{n}-0", event, data).render()


async def _chunks(items, delay=0.0):
    for item in items:
        if delay:
            await asyncio.sleep(delay)
        yield item


class Sink:
    def __init__(self):
        self.typing = 0
        self.interims = 0

    async def on_typing(self):
        self.typing += 1

    async def on_interim(self):
        self.interims += 1


def _source(n, name="Sözleşme.pdf", url=None, page=3):
    return {
        "n": n,
        "kb_key": "kb",
        "chunk_id": f"c{n}",
        "document_id": f"d{n}",
        "document_name": name,
        "page": page,
        "breadcrumb": "Bölüm 1",
        "updated_at_source": None,
        "rerank_score": None,
        "source_url": url,
    }


# --- aggregator ---


def test_15_2_aggregator_one_reply_with_sources_and_tools():
    chunks = [
        ": keepalive\n\n",
        _sse(1, "progress", {"run_id": "r1"}),
        _sse(2, "sources", {"sources": [_source(1), _source(2, "Ek.pdf")], "blocked": []}),
        _sse(3, "tool_call", {"tool_call_id": "t1", "name": "search_kb", "arguments": {}}),
        _sse(4, "token", {"text": "Fesih süresi "}),
        _sse(5, "token", {"text": "30 gündür [1]."}),
        _sse(6, "done", {"run_id": "r1", "status": "completed"}),
    ]
    sink = Sink()
    reply = asyncio.run(aggregator.collect(_chunks(chunks), sink, interim_after_s=15))
    assert reply.status == "done"
    assert reply.run_id == "r1"
    assert reply.text == "Fesih süresi 30 gündür [1]."
    assert [s.n for s in reply.sources] == [1, 2]
    assert reply.tools == ["search_kb"]
    assert sink.interims == 0


def test_15_2_aggregator_sources_deduplicated_by_number():
    chunks = [
        _sse(1, "sources", {"sources": [_source(1)], "blocked": []}),
        _sse(2, "sources", {"sources": [_source(1), _source(2)], "blocked": []}),
        _sse(3, "done", {"run_id": "r", "status": "completed"}),
    ]
    reply = asyncio.run(aggregator.collect(_chunks(chunks), Sink(), interim_after_s=15))
    assert [s.n for s in reply.sources] == [1, 2]


def test_15_2_aggregator_approval_question_and_error_end_the_segment():
    approval = {
        "action": "create_ticket",
        "arguments": {"title": "x"},
        "assign_to": "analyst",
        "approval_id": APPROVAL,
        "expires_at": None,
    }
    reply = asyncio.run(
        aggregator.collect(
            _chunks(
                [
                    _sse(1, "token", {"text": "Bir kayıt açacağım."}),
                    _sse(2, "approval_required", approval),
                ]
            ),
            Sink(),
            interim_after_s=15,
        )
    )
    assert reply.status == "approval"
    assert reply.approval == ApprovalPrompt(
        approval_id=APPROVAL,
        action="create_ticket",
        arguments={"title": "x"},
        assign_to="analyst",
        expires_at=None,
    )
    assert reply.last_event_id == "2-0"
    question = asyncio.run(
        aggregator.collect(
            _chunks([_sse(1, "question", {"question": "Hangi yıl?"})]), Sink(), interim_after_s=15
        )
    )
    assert (question.status, question.question) == ("question", "Hangi yıl?")
    error = asyncio.run(
        aggregator.collect(
            _chunks([_sse(1, "error", {"code": "budget_exceeded", "status": "failed"})]),
            Sink(),
            interim_after_s=15,
        )
    )
    assert (error.status, error.error_code) == ("error", "budget_exceeded")


def test_15_2_aggregator_stream_ending_without_outcome_is_an_error():
    # Fail-loud (ARCH-06): never a silent empty reply.
    reply = asyncio.run(
        aggregator.collect(
            _chunks([_sse(1, "token", {"text": "yarım"})]), Sink(), interim_after_s=15
        )
    )
    assert (reply.status, reply.error_code) == ("error", "channel_stream_ended")


def test_15_2_aggregator_typing_and_one_interim_after_threshold():
    chunks = [
        _sse(1, "token", {"text": "a"}),
        _sse(2, "token", {"text": "b"}),
        _sse(3, "token", {"text": "c"}),
        _sse(4, "done", {"run_id": "r", "status": "completed"}),
    ]
    sink = Sink()
    reply = asyncio.run(
        aggregator.collect(
            _chunks(chunks, delay=0.05), sink, interim_after_s=0.08, typing_every_s=0.02
        )
    )
    assert reply.text == "abc"
    assert sink.interims == 1  # once, however long it takes
    assert sink.typing >= 2


def test_15_2_aggregator_no_interim_when_fast():
    sink = Sink()
    asyncio.run(
        aggregator.collect(
            _chunks([_sse(1, "done", {"run_id": "r", "status": "completed"})]),
            sink,
            interim_after_s=5,
            typing_every_s=1,
        )
    )
    assert sink.interims == 0


# --- formatter ---


def _reply(**over):
    base = {
        "run_id": "r1",
        "status": "done",
        "text": "| a | b |\n|---|---|\n| 1 | 2 |\n\n**Cevap** [1]",
        "sources": [
            SourceLink(n=1, title="Sözleşme.pdf", url="https://dms.kurum.local/1", page=3),
            SourceLink(n=2, title="Ek.pdf", url=None, page=None),
            SourceLink(n=3, title="C.pdf", url=None, page=1),
            SourceLink(n=4, title="D.pdf", url=None, page=1),
        ],
        "tools": ["search_kb", "search_kb", "create_ticket"],
    }
    base.update(over)
    return ChannelReply(**base)


def test_15_2_formatter_contract():
    # Every channel's formatter is a Formatter; 15-3 adds Slack and Teams behind the same call.
    f = formatting.MattermostFormatter(max_sources=3, locale="en")
    assert isinstance(f, formatting.Formatter)
    out = f.render(_reply())
    message = out["message"]
    assert message.startswith("| a | b |")  # Markdown as is, tables included (Mattermost)
    assert "[Sözleşme.pdf, p. 3](https://dms.kurum.local/1)" in message
    assert "Ek.pdf" in message and "C.pdf" in message
    assert "D.pdf" not in message  # at most max_sources
    assert "search_kb ×2" in message and "create_ticket" in message  # short tool summary
    assert "props" not in out  # no buttons without an approval


def test_15_2_formatter_turkish_texts():
    f = formatting.MattermostFormatter(max_sources=3, locale="tr")
    message = f.render(_reply())["message"]
    assert texts.text("tr", "sources") in message
    assert texts.text("en", "sources") not in message


def test_15_2_formatter_approval_has_signed_buttons():
    reply = _reply(
        status="approval",
        text="Kayıt açacağım.",
        sources=[],
        tools=[],
        approval=ApprovalPrompt(APPROVAL, "create_ticket", {"title": "x"}, "analyst", None),
    )
    f = formatting.MattermostFormatter(max_sources=3, locale="en")
    out = f.render(
        reply,
        action_url="https://ffcore.kurum.local/api/v1/channels/c/mattermost/actions",
        sign=lambda approval_id, decision: actions.sign(
            KEY, CHANNEL, approval_id, decision, expires_at=2_000_000_000
        ),
    )
    attachment = out["props"]["attachments"][0]
    names = [a["id"] for a in attachment["actions"]]
    assert names == ["approve", "reject"]  # Mattermost action ids: letters only
    for button in attachment["actions"]:
        context = button["integration"]["context"]
        assert context["approval_id"] == APPROVAL
        decision = {"approve": "approved", "reject": "rejected"}[button["id"]]
        assert actions.verify(KEY, CHANNEL, context, now=1_900_000_000) == (APPROVAL, decision)


def test_15_2_formatter_error_and_unmatched_texts_are_coded():
    f = formatting.MattermostFormatter(max_sources=3, locale="en")
    out = f.render(
        _reply(status="error", text="", sources=[], tools=[], error_code="budget_exceeded")
    )
    assert "budget_exceeded" in out["message"]


def test_15_2_texts_have_the_same_keys_in_both_languages():
    assert set(texts.TEXTS["en"]) == set(texts.TEXTS["tr"])


# --- signed approval buttons (S4) ---


def test_15_2_action_signature_round_trip_and_refusals():
    context = actions.sign(KEY, CHANNEL, APPROVAL, "approved", expires_at=1000)
    assert actions.verify(KEY, CHANNEL, context, now=999) == (APPROVAL, "approved")
    with pytest.raises(actions.ActionRefused, match="action_expired"):
        actions.verify(KEY, CHANNEL, context, now=1001)
    with pytest.raises(actions.ActionRefused, match="action_signature_invalid"):
        actions.verify("x" * 43, CHANNEL, context, now=999)
    with pytest.raises(actions.ActionRefused, match="action_signature_invalid"):
        actions.verify(KEY, "another-channel", context, now=999)
    tampered = {**context, "decision": "rejected"}
    with pytest.raises(actions.ActionRefused, match="action_signature_invalid"):
        actions.verify(KEY, CHANNEL, tampered, now=999)
    with pytest.raises(actions.ActionRefused, match="action_signature_missing"):
        actions.verify(KEY, CHANNEL, {"approval_id": APPROVAL, "decision": "approved"}, now=1)
    with pytest.raises(actions.ActionRefused, match="action_decision_invalid"):
        actions.sign(KEY, CHANNEL, APPROVAL, "maybe", expires_at=1000)


# --- Mattermost posts ---


def _event(message, *, channel_type="D", user_id="u1", root_id="", post_id="p1", kind=""):
    post = {
        "id": post_id,
        "user_id": user_id,
        "channel_id": "mmchan",
        "root_id": root_id,
        "message": message,
        "type": kind,
    }
    return {
        "event": "posted",
        "data": {"channel_type": channel_type, "post": json.dumps(post)},
    }


BOT = mattermost.BotIdentity(user_id="bot1", username="asistan")


def test_15_2_mattermost_dm_is_read():
    post = mattermost.read_post(_event("fesih süresi nedir"), BOT)
    assert post == mattermost.IncomingPost(
        post_id="p1",
        user_id="u1",
        channel_id="mmchan",
        thread_id="p1",
        text="fesih süresi nedir",
        direct=True,
    )


def test_15_2_mattermost_mention_in_a_room_and_thread_root():
    post = mattermost.read_post(
        _event("@asistan fesih süresi nedir", channel_type="O", root_id="r9"), BOT
    )
    assert (post.text, post.thread_id, post.direct) == ("fesih süresi nedir", "r9", False)


@pytest.mark.parametrize(
    "event",
    [
        _event("merhaba", channel_type="O"),  # a room message without a mention
        _event("@asistan selam", user_id="bot1"),  # its own post
        _event("x joined", kind="system_join_channel"),  # a system post
        {"event": "typing", "data": {}},  # not a post
        _event("@asistan", channel_type="O"),  # a mention with nothing to ask
    ],
)
def test_15_2_mattermost_ignored_events(event):
    assert mattermost.read_post(event, BOT) is None


def test_15_2_mattermost_post_payload_answers_in_the_thread():
    payload = mattermost.post_payload("mmchan", "p1", {"message": "cevap"})
    assert payload == {"channel_id": "mmchan", "root_id": "p1", "message": "cevap"}
