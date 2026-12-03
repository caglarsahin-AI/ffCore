"""The format translator (15-2, K-152-0001 item 2): a `ChannelReply` in a channel's own dialect.

`Formatter` is the contract every chat channel implements: Mattermost (Markdown as the
platform writes it, tables included), Slack mrkdwn and Teams Adaptive Cards (15-3, below). Common
rules: sources as a link list of at most CHANNEL_MAX_SOURCES, tool calls as one short summary
line, an approval as two buttons whose context is signed (channels/actions.py), an error with
its code. The channel's language comes from its `config.locale` (channels/texts.py).

What the room would act on is defused (15-2 r2 MAJOR-1): the text comes from the model, which
reads documents and tool results anyone could have written, and source names come from the
documents. A channel-wide mention (`@channel`, `@all`, `@here`) gets a zero-width space and
notifies nobody; an image (`![alt](url)`) becomes its alt text and its address in a code span,
so no client fetches it on sight (a leak path); a source name, an action, a role and a tool name
are escaped, so they cannot close their link or open a new one. Ordinary links and Markdown stay.
"""

import json
import re
from collections import Counter
from collections.abc import Callable
from typing import Any, Protocol, runtime_checkable

from ffcore.channels import texts
from ffcore.channels.replies import ChannelReply, SourceLink

Signer = Callable[[str, str], dict]  # (approval_id, decision) -> signed button context


@runtime_checkable
class Formatter(Protocol):
    def render(
        self, reply: ChannelReply, *, action_url: str | None = None, sign: Signer | None = None
    ) -> dict[str, Any]: ...


ZWSP = "\u200b"
_MENTION = re.compile(r"(?<![\w.@-])@(channel|all|here)\b", re.IGNORECASE)
_IMAGE = re.compile(r"!\[([^\]]*)\]\(\s*<?([^)\s>]*)>?[^)]*\)")
_INLINE = re.compile(r"([\\\[\]()!<>`])")


def defuse_mentions(text: str) -> str:
    return _MENTION.sub(lambda m: f"@{ZWSP}{m.group(1)}", text)


def _image_as_text(match: re.Match) -> str:
    alt, url = match.group(1).strip(), match.group(2).replace("`", "%60")
    return " ".join(part for part in (alt, f"`{url}`" if url else "") if part)


def safe_markdown(text: str) -> str:
    """Model text as Markdown, minus what would notify the room or fetch an address."""
    text = _IMAGE.sub(_image_as_text, text).replace("![", "!\\[")
    return defuse_mentions(text)


def inline(text: str) -> str:
    """A name inside our own Markdown: plain text, no link or image of its own."""
    return defuse_mentions(_INLINE.sub(r"\\\1", text))


def link_target(url: str) -> str:
    for char, code in ((" ", "%20"), ("(", "%28"), (")", "%29"), ("<", "%3C"), (">", "%3E")):
        url = url.replace(char, code)
    return url


def tool_summary(tools: list[str]) -> str:
    counts = Counter(inline(t) for t in tools if t)
    return ", ".join(f"{name} ×{n}" if n > 1 else name for name, n in counts.items())


class MattermostFormatter:
    def __init__(self, *, max_sources: int, locale: str = texts.DEFAULT_LOCALE):
        if locale not in texts.LOCALES:
            raise ValueError(f"channel_locale_unknown: {locale}")
        self.max_sources = max_sources
        self.locale = locale

    def _t(self, key: str, **values: str) -> str:
        return texts.text(self.locale, key, **values)

    def _source(self, source: SourceLink) -> str:
        label = inline(source.title) if source.title else f"\\[{source.n}\\]"
        if source.page is not None:
            label = f"{label}, {self._t('page')} {source.page}"
        if source.url:
            return f"{source.n}. [{label}]({link_target(source.url)})"
        return f"{source.n}. {label}"

    def _body(self, reply: ChannelReply) -> str:
        parts: list[str] = []
        if reply.text.strip():
            parts.append(safe_markdown(reply.text.strip()))
        if reply.status == "question" and reply.question:
            parts.append(self._t("question", question=safe_markdown(reply.question)))
        if reply.status == "error":
            parts.append(self._t("error", code=reply.error_code or "run_failed"))
        shown = reply.sources[: self.max_sources]
        if shown:
            lines = "\n".join(self._source(s) for s in shown)
            parts.append(f"**{self._t('sources')}**\n{lines}")
        summary = tool_summary(reply.tools)
        if summary:
            parts.append(f"_{self._t('tools')}: {summary}_")
        return "\n\n".join(parts)

    def render(
        self, reply: ChannelReply, *, action_url: str | None = None, sign: Signer | None = None
    ) -> dict[str, Any]:
        out: dict[str, Any] = {"message": self._body(reply)}
        if reply.status == "approval" and reply.approval is not None:
            if action_url is None or sign is None:
                raise ValueError("channel_action_url_missing: an approval needs signed buttons")
            approval = reply.approval
            buttons = [
                ("approve", "approved", self._t("approve")),
                ("reject", "rejected", self._t("reject")),
            ]
            out["props"] = {
                "attachments": [
                    {
                        "title": self._t("approval_title", action=inline(approval.action)),
                        "text": "\n".join(
                            [
                                self._t("approval_assignee", role=inline(approval.assign_to)),
                                self._t("approval_note"),
                            ]
                        ),
                        "actions": [
                            {
                                "id": button_id,
                                "name": label,
                                "type": "button",
                                "integration": {
                                    "url": action_url,
                                    "context": sign(approval.approval_id, decision),
                                },
                            }
                            for button_id, decision, label in buttons
                        ],
                    }
                ]
            }
        return out


# --- 15-3: Slack mrkdwn ----------------------------------------------------------------------
#
# Slack's control sequences all open with "<": `<!channel>`, `<!here>`, `<!subteam^…>`,
# `<@U…>`, `<#C…>`, `<url|text>`. Slack asks for exactly three escapes (`&`, `<`, `>`), so the
# model's text is escaped whole and none of its sequences acts; the only "<…>" in the message are
# the links this module writes itself, to http(s) and mailto targets with `|` and `>` encoded.
# `link_names` stays off and unfurling is off (adapters.SlackAdapter), so a bare `@here` or a
# bare address does nothing either. Markdown is translated to mrkdwn: `**b**` -> `*b*`,
# `*i*` -> `_i_`, `~~s~~` -> `~s~`, a heading -> bold, `[t](u)` -> `<u|t>`, a table -> a code
# block (Slack has none). Nothing is cut: a long answer is split into sections (3,000 each).

SLACK_SECTION_MAX = 3000  # characters of mrkdwn per section block (Slack's limit)
SLACK_BLOCKS_MAX = 50  # blocks per message (Slack's limit)
SLACK_APPROVE, SLACK_REJECT = "ffcore_approve", "ffcore_reject"
_LINK_SCHEMES = ("http://", "https://", "mailto:")
_MD_LINK = re.compile(r"\[([^\]\n]*)\]\(\s*<?([^)\n>]*?)>?\s*\)")
_FENCE = re.compile(r"^```[^\n]*\n(.*?)^```[ \t]*$", re.MULTILINE | re.DOTALL)
_CODE_SPAN = re.compile(r"`[^`\n]+`")
_BOLD = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*|__(?=\S)(.+?)(?<=\S)__")
_ITALIC = re.compile(r"(?<![\*\w])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![\*\w])")
_STRIKE = re.compile(r"~~(?=\S)(.+?)(?<=\S)~~")
_HEADING = re.compile(r"^#{1,6}[ \t]+(.+?)[ \t]*#*[ \t]*$", re.MULTILINE)
_BULLET = re.compile(r"^([ \t]*)[*+-][ \t]+", re.MULTILINE)
_MARK = "\x01"


def slack_escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _slack_label(text: str) -> str:
    """A link's text in our own `<url|text>`: escaped, and no `|` (it would end the url)."""
    return slack_escape(defuse_mentions(text)).replace("|", "∣").replace("\n", " ")


def _slack_target(url: str) -> str | None:
    url = url.strip()
    if not url.lower().startswith(_LINK_SCHEMES):
        return None
    return slack_escape(link_target(url)).replace("|", "%7C")


def _slack_link(match: re.Match) -> str:
    label, url = match.group(1).strip(), match.group(2).strip()
    target = _slack_target(url)
    if target is None:
        # Not a web or mail address (javascript:, data:, a relative path): text, never a link.
        shown = f"`{slack_escape(url).replace('`', '%60')}`" if url else ""
        return " ".join(p for p in (_slack_label(label), shown) if p)
    return f"<{target}|{_slack_label(label) or target}>"


def _slack_prose(text: str) -> str:
    """Prose outside code: escaped first, then the few Markdown forms mrkdwn knows."""
    out: list[str] = []
    last = 0
    for span in _CODE_SPAN.finditer(text):
        out.append(_slack_inline(text[last : span.start()]))
        out.append(slack_escape(span.group(0)))
        last = span.end()
    out.append(_slack_inline(text[last:]))
    return "".join(out)


def _slack_inline(text: str) -> str:
    links: list[str] = []

    def keep(match: re.Match) -> str:
        links.append(_slack_link(match))
        return f"{_MARK}L{len(links) - 1}{_MARK}"

    text = _MD_LINK.sub(keep, text)
    text = slack_escape(text)
    text = _HEADING.sub(lambda m: f"{_MARK}B{m.group(1)}{_MARK}B", text)
    text = _BULLET.sub(lambda m: f"{m.group(1)}• ", text)
    text = _BOLD.sub(lambda m: f"{_MARK}B{m.group(1) or m.group(2)}{_MARK}B", text)
    text = _ITALIC.sub(lambda m: f"_{m.group(1)}_", text)
    text = _STRIKE.sub(lambda m: f"~{m.group(1)}~", text)
    text = text.replace(f"{_MARK}B", "*")
    return re.sub(f"{_MARK}L(\\d+){_MARK}", lambda m: links[int(m.group(1))], text)


def _is_table(line: str) -> bool:
    return line.lstrip().startswith("|")


def _segments(text: str) -> list[tuple[str, str]]:
    """("code" | "prose", text) in order: fenced code blocks and Markdown tables are code."""
    out: list[tuple[str, str]] = []
    last = 0
    for fence in _FENCE.finditer(text):
        out.extend(_tables(text[last : fence.start()]))
        out.append(("code", fence.group(1).rstrip("\n")))
        last = fence.end()
    out.extend(_tables(text[last:]))
    return [(kind, body) for kind, body in out if body.strip()]


def _tables(text: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    buffer: list[str] = []
    kind = "prose"
    for line in text.split("\n"):
        line_kind = "code" if _is_table(line) else "prose"
        if line_kind != kind and buffer:
            out.append((kind, "\n".join(buffer)))
            buffer = []
        kind = line_kind
        buffer.append(line)
    if buffer:
        out.append((kind, "\n".join(buffer)))
    return out


def slack_mrkdwn(markdown: str) -> str:
    """The model's Markdown as Slack mrkdwn, minus what would act on the room."""
    parts = []
    for kind, body in _segments(safe_markdown(markdown)):
        if kind == "code":
            parts.append(f"```\n{slack_escape(body)}\n```")
        else:
            parts.append(_slack_prose(body).strip("\n"))
    return "\n\n".join(p for p in parts if p)


def _chunks(text: str, limit: int) -> list[str]:
    """`text` in pieces of at most `limit` characters, split between paragraphs where possible,
    else between lines, else anywhere; every character kept (fail-loud: no cutting)."""
    pieces: list[str] = []
    current = ""
    for paragraph in text.split("\n\n"):
        candidate = f"{current}\n\n{paragraph}" if current else paragraph
        if len(candidate) <= limit:
            current = candidate
            continue
        if current:
            pieces.append(current)
        while len(paragraph) > limit:
            cut = paragraph.rfind("\n", 0, limit)
            cut = cut if cut > 0 else limit
            pieces.append(paragraph[:cut])
            paragraph = paragraph[cut:].lstrip("\n")
        current = paragraph
    if current:
        pieces.append(current)
    return pieces


class SlackFormatter:
    def __init__(self, *, max_sources: int, locale: str = texts.DEFAULT_LOCALE):
        if locale not in texts.LOCALES:
            raise ValueError(f"channel_locale_unknown: {locale}")
        self.max_sources = max_sources
        self.locale = locale

    def _t(self, key: str, **values: str) -> str:
        return slack_escape(texts.text(self.locale, key, **values))

    def _source(self, source: SourceLink) -> str:
        label = _slack_label(source.title) if source.title else f"[{source.n}]"
        if source.page is not None:
            label = f"{label}, {self._t('page')} {source.page}"
        target = _slack_target(source.url) if source.url else None
        return f"{source.n}. <{target}|{label}>" if target else f"{source.n}. {label}"

    def _body(self, reply: ChannelReply) -> str:
        parts: list[str] = []
        if reply.text.strip():
            parts.append(slack_mrkdwn(reply.text.strip()))
        if reply.status == "question" and reply.question:
            asked = texts.text(self.locale, "question", question="\x00")
            before, after = (slack_escape(p) for p in asked.split("\x00", 1))
            parts.append(before + slack_mrkdwn(reply.question) + after)
        if reply.status == "error":
            parts.append(self._t("error", code=reply.error_code or "run_failed"))
        shown = reply.sources[: self.max_sources]
        if shown:
            lines = "\n".join(self._source(s) for s in shown)
            parts.append(f"*{self._t('sources')}*\n{lines}")
        counts = Counter(_slack_label(t) for t in reply.tools if t)
        if counts:
            summary = ", ".join(f"{n} ×{c}" if c > 1 else n for n, c in counts.items())
            parts.append(f"_{self._t('tools')}: {summary}_")
        return "\n\n".join(parts)

    def render(
        self, reply: ChannelReply, *, action_url: str | None = None, sign: Signer | None = None
    ) -> dict[str, Any]:
        body = self._body(reply)
        blocks: list[dict[str, Any]] = [
            {"type": "section", "text": {"type": "mrkdwn", "text": piece}}
            for piece in _chunks(body, SLACK_SECTION_MAX)
        ]
        if reply.status == "approval" and reply.approval is not None:
            if sign is None:
                raise ValueError("channel_action_signer_missing: an approval needs signed buttons")
            approval = reply.approval
            heading = self._t("approval_title", action="\x00").replace(
                "\x00", _slack_label(approval.action)
            )
            assignee = self._t("approval_assignee", role="\x00").replace(
                "\x00", _slack_label(approval.assign_to)
            )
            blocks.append(
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": f"*{heading}*\n{assignee}\n{self._t('approval_note')}",
                    },
                }
            )
            blocks.append(
                {
                    "type": "actions",
                    "block_id": "ffcore_approval",
                    "elements": [
                        {
                            "type": "button",
                            "action_id": action_id,
                            "style": style,
                            "text": {"type": "plain_text", "text": texts.text(self.locale, key)},
                            "value": json.dumps(
                                sign(approval.approval_id, decision), separators=(",", ":")
                            ),
                        }
                        for action_id, decision, key, style in (
                            (SLACK_APPROVE, "approved", "approve", "primary"),
                            (SLACK_REJECT, "rejected", "reject", "danger"),
                        )
                    ],
                }
            )
        if len(blocks) > SLACK_BLOCKS_MAX:
            raise ValueError(f"slack_message_too_long: {len(blocks)} blocks")
        fallback = blocks[0]["text"]["text"] if blocks else ""
        return {"text": fallback, "blocks": blocks}


# --- 15-3: Teams Adaptive Cards --------------------------------------------------------------
#
# An answer is an Adaptive Card: its text sits in TextBlocks (a JSON string; the card's own
# Markdown subset), so the model's text cannot add an element or an action of its own: the only
# actions on a card are the two Action.Submit buttons written here, with signed data. `<at>` is
# a Teams mention only with a matching `entities` entry, which is never built from model text;
# the tag is defused anyway (a zero-width space after `<`), like `@channel` in Mattermost. Code
# and tables go to monospace blocks (a TextBlock has no code block). A card is kept under
# TEAMS_CARD_MAX_BYTES (Teams refuses ~28 KB); a long answer becomes several cards, nothing cut.

TEAMS_CARD_VERSION = "1.4"
TEAMS_CARD_MAX_BYTES = 24_000
TEAMS_CARD = "application/vnd.microsoft.card.adaptive"
_AT_TAG = re.compile(r"<(\s*/?\s*)(at)\b", re.IGNORECASE)


def _defuse_at(text: str) -> str:
    return _AT_TAG.sub(lambda m: f"<{ZWSP}{m.group(1)}{m.group(2)}", text)


def _teams_link(match: re.Match) -> str:
    label, url = match.group(1).strip(), match.group(2).strip()
    if not url.lower().startswith(_LINK_SCHEMES):
        shown = f"`{url.replace('`', '%60')}`" if url else ""
        return " ".join(p for p in (label, shown) if p)
    return f"[{label}]({link_target(url)})"


def teams_markdown(markdown: str) -> str:
    """The model's Markdown for a TextBlock, minus mentions, images and non-web links."""
    return _defuse_at(_MD_LINK.sub(_teams_link, safe_markdown(markdown)))


def _text_block(text: str, **extra: Any) -> dict[str, Any]:
    return {"type": "TextBlock", "text": text, "wrap": True, **extra}


def _card(body: list[dict], actions: list[dict] | None = None) -> dict[str, Any]:
    card: dict[str, Any] = {
        "type": "AdaptiveCard",
        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
        "version": TEAMS_CARD_VERSION,
        "msteams": {"width": "Full"},
        "body": body,
    }
    if actions:
        card["actions"] = actions
    return card


def _size(card: dict) -> int:
    return len(json.dumps(card).encode())


class TeamsFormatter:
    def __init__(self, *, max_sources: int, locale: str = texts.DEFAULT_LOCALE):
        if locale not in texts.LOCALES:
            raise ValueError(f"channel_locale_unknown: {locale}")
        self.max_sources = max_sources
        self.locale = locale

    def _t(self, key: str, **values: str) -> str:
        return texts.text(self.locale, key, **values)

    def _label(self, text: str) -> str:
        return _defuse_at(inline(text))

    def _source(self, source: SourceLink) -> str:
        label = self._label(source.title) if source.title else f"\\[{source.n}\\]"
        if source.page is not None:
            label = f"{label}, {self._t('page')} {source.page}"
        if source.url and source.url.lower().startswith(_LINK_SCHEMES):
            return f"{source.n}. [{label}]({link_target(source.url)})"
        return f"{source.n}. {label}"

    def _blocks(self, reply: ChannelReply) -> list[dict[str, Any]]:
        blocks: list[dict[str, Any]] = []
        if reply.text.strip():
            for kind, body in _segments(teams_markdown(reply.text.strip())):
                if kind == "code":
                    blocks.append(_text_block(body, fontType="Monospace"))
                else:
                    blocks.extend(
                        _text_block(p.strip("\n")) for p in body.split("\n\n") if p.strip()
                    )
        if reply.status == "question" and reply.question:
            asked = self._t("question", question=teams_markdown(reply.question))
            blocks.append(_text_block(asked))
        if reply.status == "error":
            blocks.append(_text_block(self._t("error", code=reply.error_code or "run_failed")))
        shown = reply.sources[: self.max_sources]
        if shown:
            lines = "\n".join(self._source(s) for s in shown)
            blocks.append(_text_block(f"**{self._t('sources')}**\n\n{lines}"))
        counts = Counter(self._label(t) for t in reply.tools if t)
        if counts:
            summary = ", ".join(f"{n} ×{c}" if c > 1 else n for n, c in counts.items())
            blocks.append(_text_block(f"_{self._t('tools')}: {summary}_", isSubtle=True))
        return blocks

    def _approval(self, reply: ChannelReply, sign: Signer | None):
        if sign is None:
            raise ValueError("channel_action_signer_missing: an approval needs signed buttons")
        approval = reply.approval
        body = [
            _text_block(
                self._t("approval_title", action=self._label(approval.action)), weight="Bolder"
            ),
            _text_block(self._t("approval_assignee", role=self._label(approval.assign_to))),
            _text_block(self._t("approval_note"), isSubtle=True),
        ]
        actions = [
            {
                "type": "Action.Submit",
                "title": self._t(key),
                "data": {"ffcore_action": sign(approval.approval_id, decision)},
            }
            for key, decision in (("approve", "approved"), ("reject", "rejected"))
        ]
        return body, actions

    def render(
        self, reply: ChannelReply, *, action_url: str | None = None, sign: Signer | None = None
    ) -> dict[str, Any]:
        blocks = self._blocks(reply)
        actions: list[dict] = []
        if reply.status == "approval" and reply.approval is not None:
            extra, actions = self._approval(reply, sign)
            blocks.extend(extra)
        cards: list[list[dict]] = [[]]
        for block in blocks:
            for piece in self._fit(block):
                if cards[-1] and _size(_card(cards[-1] + [piece])) > TEAMS_CARD_MAX_BYTES:
                    cards.append([])
                cards[-1].append(piece)
        if actions and cards[-1] and _size(_card(cards[-1], actions)) > TEAMS_CARD_MAX_BYTES:
            cards.append([])
        activities = []
        for i, body in enumerate(cards):
            card = _card(body, actions if i == len(cards) - 1 else None)
            activities.append(
                {"type": "message", "attachments": [{"contentType": TEAMS_CARD, "content": card}]}
            )
        return {"activities": activities}

    @staticmethod
    def decided_card(message: str) -> dict[str, Any]:
        """The approval card once decided: who decided, no buttons left."""
        # The presser's name comes from Teams (r2 NOTE-2): escaped like every other name.
        card = _card([_text_block(_defuse_at(inline(message)), weight="Bolder")])
        return {"type": "message", "attachments": [{"contentType": TEAMS_CARD, "content": card}]}

    @staticmethod
    def _fit(block: dict) -> list[dict]:
        """A block too large for one card, as several blocks of the same kind (no cutting)."""
        if _size(_card([block])) <= TEAMS_CARD_MAX_BYTES:
            return [block]
        # A character can take up to six bytes once JSON-escaped (\uXXXX): stay well under.
        return [
            {**block, "text": piece} for piece in _chunks(block["text"], TEAMS_CARD_MAX_BYTES // 8)
        ]
