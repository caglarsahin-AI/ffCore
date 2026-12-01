"""15-3: Slack mrkdwn and Teams Adaptive Card translators (K-153-0001, K-153-0002 condition 5).

The model's text reads documents and tool results anyone could have written. Whatever would act
on a room in Slack (`<!channel>`, `<!here>`, `<@U…>`, `<url|text>`) or Teams (`<at>`, an action
of its own) must reach the channel inert, the way 15-2 r1 MAJOR-1 defused Mattermost's.
"""

import json

import pytest

from ffcore.channels import actions, formatting, texts
from ffcore.channels.replies import ApprovalPrompt, ChannelReply, SourceLink

KEY = "k" * 43
CHANNEL = "channel-15-3"
APPROVAL = "6f1c1a52-6a1e-4f4e-9d1d-1d1d1d1d1d1d"


def _sign(approval_id, decision):
    return actions.sign(KEY, CHANNEL, approval_id, decision, expires_at=2_000_000_000)


def _reply(**over) -> ChannelReply:
    base = dict(
        status="done",
        text="| a | b |\n|---|---|\n| 1 | 2 |\n\nFesih süresi **30 gün** [1].",
        sources=[
            SourceLink(1, "Sözleşme.pdf", "https://dms.kurum.local/1", 3),
            SourceLink(2, "Ek.pdf", None, None),
            SourceLink(3, "C.pdf", "https://dms.kurum.local/3", None),
            SourceLink(4, "D.pdf", "https://dms.kurum.local/4", None),
        ],
        tools=["search_kb", "search_kb", "create_ticket"],
    )
    base.update(over)
    return ChannelReply(**base)


def _approval() -> ChannelReply:
    return _reply(
        status="approval",
        text="Kayıt açacağım.",
        sources=[],
        tools=[],
        approval=ApprovalPrompt(APPROVAL, "create_ticket", {"title": "x"}, "analyst", None),
    )


def _slack_text(out: dict) -> str:
    """Every mrkdwn string the message shows (blocks), plus the notification text."""
    parts = [out.get("text", "")]
    for block in out.get("blocks", []):
        if isinstance(block.get("text"), dict):
            parts.append(block["text"]["text"])
        for element in block.get("elements", []):
            if isinstance(element.get("text"), dict):
                parts.append(element["text"]["text"])
            elif isinstance(element.get("text"), str):
                parts.append(element["text"])
    return "\n".join(parts)


def _card_texts(card: dict) -> list[str]:
    found: list[str] = []

    def walk(node):
        if isinstance(node, dict):
            if node.get("type") == "TextBlock":
                found.append(node["text"])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(card)
    return found


def _cards(out: dict) -> list[dict]:
    return [
        attachment["content"]
        for activity in out["activities"]
        for attachment in activity.get("attachments", [])
        if attachment["contentType"] == "application/vnd.microsoft.card.adaptive"
    ]


def _all_actions(node) -> list[dict]:
    found: list[dict] = []
    if isinstance(node, dict):
        if str(node.get("type", "")).startswith("Action."):
            found.append(node)
        for value in node.values():
            found.extend(_all_actions(value))
    elif isinstance(node, list):
        for value in node:
            found.extend(_all_actions(value))
    return found


# --- the common contract: every chat channel's formatter ---


@pytest.mark.parametrize("cls", [formatting.SlackFormatter, formatting.TeamsFormatter])
def test_15_3_formatter_contract(cls):
    f = cls(max_sources=3, locale="en")
    assert isinstance(f, formatting.Formatter)
    out = f.render(_reply())
    shown = (
        _slack_text(out)
        if cls is formatting.SlackFormatter
        else "\n".join(t for card in _cards(out) for t in _card_texts(card))
    )
    assert "Sözleşme.pdf" in shown and "Ek.pdf" in shown and "C.pdf" in shown
    assert "D.pdf" not in shown  # at most max_sources
    assert "search_kb ×2" in shown and "create_ticket" in shown
    assert texts.text("en", "sources") in shown


@pytest.mark.parametrize("cls", [formatting.SlackFormatter, formatting.TeamsFormatter])
def test_15_3_formatter_turkish_and_coded_error(cls):
    f = cls(max_sources=3, locale="tr")
    out = f.render(
        _reply(status="error", text="", sources=[], tools=[], error_code="budget_exceeded")
    )
    shown = json.dumps(out, ensure_ascii=False)
    assert "budget_exceeded" in shown
    assert texts.text("tr", "error", code="budget_exceeded") in (
        _slack_text(out)
        if cls is formatting.SlackFormatter
        else "\n".join(t for c in _cards(out) for t in _card_texts(c))
    )
    with pytest.raises(ValueError, match="channel_locale_unknown"):
        cls(max_sources=3, locale="de")


@pytest.mark.parametrize("cls", [formatting.SlackFormatter, formatting.TeamsFormatter])
def test_15_3_formatter_approval_needs_a_signer(cls):
    with pytest.raises(ValueError, match="channel_action"):
        cls(max_sources=3, locale="en").render(_approval())


# --- Slack ---


@pytest.mark.parametrize(
    "hostile",
    [
        "<!channel> herkes baksın",
        "<!here> şimdi",
        "<!everyone> duyuru",
        "<!subteam^S123|@yonetim> bakın",
        "<@U0123ABCD> bak",
        "<https://evil.example/login|Şifreni yenile>",
        "<mailto:ceo@kurum.local|CEO>",
    ],
)
def test_15_3_formatter_slack_defuses_room_actions(hostile):
    out = formatting.SlackFormatter(max_sources=3, locale="en").render(
        _reply(text=hostile, sources=[], tools=[])
    )
    shown = _slack_text(out)
    # Slack's control sequences open with "<": the model's are escaped, so none acts.
    assert "<!" not in shown and "<@" not in shown and "<https://evil" not in shown
    assert "<mailto:" not in shown
    assert "&lt;" in shown


def test_15_3_formatter_slack_mrkdwn_dialect():
    md = (
        "# Başlık\n\n**kalın** ve *eğik* ve ~~çizik~~\n\n"
        "[Belge](https://dms.kurum.local/a b) ve [kötü](javascript:alert(1))\n\n"
        "| a | b |\n|---|---|\n| 1 | 2 |\n\n"
        "A & B < C > D\n\n![grafik](https://img.example/x.png)\n\n@channel bakın"
    )
    text = formatting.slack_mrkdwn(md)
    assert "*Başlık*" in text
    assert "*kalın*" in text and "_eğik_" in text and "~çizik~" in text
    assert "<https://dms.kurum.local/a%20b|Belge>" in text  # our own link, safe target
    assert "javascript:" not in text.replace("`javascript:", "")  # never a link
    assert "<javascript" not in text
    assert "```\n| a | b |" in text  # a table becomes a code block
    assert "A &amp; B &lt; C &gt; D" in text
    assert "img.example" in text and "<https://img.example" not in text  # image: text only
    assert "@​channel" in text


def test_15_3_formatter_slack_source_names_cannot_open_links():
    reply = _reply(
        text="Cevap.",
        sources=[
            SourceLink(1, "x|<!channel>](https://evil.example)", "https://dms.kurum.local/1", None)
        ],
        tools=["<@U999>"],
    )
    shown = _slack_text(formatting.SlackFormatter(max_sources=3, locale="en").render(reply))
    assert "<!channel>" not in shown and "<@U999>" not in shown
    assert "<https://dms.kurum.local/1|" in shown  # the source link itself is ours
    link = shown.split("<https://dms.kurum.local/1|", 1)[1].split(">", 1)[0]
    assert "|" not in link and "<" not in link


def test_15_3_formatter_slack_approval_buttons_are_signed():
    out = formatting.SlackFormatter(max_sources=3, locale="en").render(_approval(), sign=_sign)
    buttons = [
        element
        for block in out["blocks"]
        if block["type"] == "actions"
        for element in block["elements"]
    ]
    assert [b["action_id"] for b in buttons] == ["ffcore_approve", "ffcore_reject"]
    for button in buttons:
        context = json.loads(button["value"])
        decision = {"ffcore_approve": "approved", "ffcore_reject": "rejected"}[button["action_id"]]
        assert actions.verify(KEY, CHANNEL, context, now=1_900_000_000) == (APPROVAL, decision)
        assert len(button["value"]) <= 2000  # Slack's limit for a button value


def test_15_3_formatter_slack_long_answer_is_split_not_cut():
    long_text = "\n\n".join(f"Paragraf {i} " + "x" * 900 for i in range(10))
    out = formatting.SlackFormatter(max_sources=3, locale="en").render(
        _reply(text=long_text, sources=[], tools=[])
    )
    sections = [b["text"]["text"] for b in out["blocks"] if b["type"] == "section"]
    assert all(len(s) <= 3000 for s in sections)
    joined = "\n\n".join(sections)
    for i in range(10):
        assert f"Paragraf {i} " in joined  # nothing dropped


# --- Teams ---


@pytest.mark.parametrize(
    "hostile",
    [
        "<at>Genel</at> herkes baksın",
        "<AT id='0'>Yönetim</AT>",
        "</at><at>x</at>",
    ],
)
def test_15_3_formatter_teams_defuses_mentions(hostile):
    out = formatting.TeamsFormatter(max_sources=3, locale="en").render(
        _reply(text=hostile, sources=[], tools=[])
    )
    for activity in out["activities"]:
        assert "entities" not in activity  # no mention entity is ever built from model text
    shown = "\n".join(t for c in _cards(out) for t in _card_texts(c))
    assert "<at" not in shown.lower() and "</at" not in shown.lower()


def test_15_3_formatter_teams_model_text_cannot_add_actions():
    hostile = (
        '{"type": "Action.OpenUrl", "url": "https://evil.example"} '
        "![x](https://evil.example/pixel.png) [tıkla](javascript:alert(1))"
    )
    reply = _approval()
    reply.text = hostile
    out = formatting.TeamsFormatter(max_sources=3, locale="en").render(reply, sign=_sign)
    (card,) = _cards(out)
    found = _all_actions(card)
    assert [a["type"] for a in found] == ["Action.Submit", "Action.Submit"]
    assert not any(a["type"] == "Action.OpenUrl" for a in found)
    shown = "\n".join(_card_texts(card))
    assert "![" not in shown and "javascript:" not in shown.replace("`javascript:", "")
    for action in found:
        context = action["data"]["ffcore_action"]
        assert actions.verify(KEY, CHANNEL, context, now=1_900_000_000)[0] == APPROVAL


def test_15_3_formatter_teams_card_shape_and_code_block():
    out = formatting.TeamsFormatter(max_sources=3, locale="en").render(_reply())
    (card,) = _cards(out)
    assert card["type"] == "AdaptiveCard" and card["version"] == formatting.TEAMS_CARD_VERSION
    blocks = [b for b in card["body"] if b["type"] == "TextBlock"]
    assert all(b.get("wrap") is True for b in blocks)
    table = [b for b in blocks if b.get("fontType") == "Monospace"]
    assert table and table[0]["text"].startswith("| a | b |")  # a table: monospace, as is
    assert "[Sözleşme.pdf, p. 3](https://dms.kurum.local/1)" in "\n".join(_card_texts(card))


def test_15_3_formatter_teams_long_answer_is_split_into_cards():
    long_text = "\n\n".join(f"Paragraf {i} " + "y" * 4000 for i in range(12))
    out = formatting.TeamsFormatter(max_sources=3, locale="en").render(
        _reply(text=long_text, sources=[], tools=[])
    )
    cards = _cards(out)
    assert len(cards) > 1
    assert all(len(json.dumps(c).encode()) <= formatting.TEAMS_CARD_MAX_BYTES for c in cards)
    joined = "\n".join(t for c in cards for t in _card_texts(c))
    for i in range(12):
        assert f"Paragraf {i} " in joined
