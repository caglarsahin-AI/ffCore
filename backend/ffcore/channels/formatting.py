"""The format translator (15-2, K-152-0001 item 2): a `ChannelReply` in a channel's own dialect.

`Formatter` is the contract every chat channel implements: Mattermost here (Markdown as the
platform writes it, tables included), Slack mrkdwn and Teams Adaptive Cards in 15-3. Common
rules: sources as a link list of at most CHANNEL_MAX_SOURCES, tool calls as one short summary
line, an approval as two buttons whose context is signed (channels/actions.py), an error with
its code. The channel's language comes from its `config.locale` (channels/texts.py).
"""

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


def tool_summary(tools: list[str]) -> str:
    counts = Counter(t for t in tools if t)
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
        label = source.title or f"[{source.n}]"
        if source.page is not None:
            label = f"{label}, {self._t('page')} {source.page}"
        return f"{source.n}. [{label}]({source.url})" if source.url else f"{source.n}. {label}"

    def _body(self, reply: ChannelReply) -> str:
        parts: list[str] = []
        if reply.text.strip():
            parts.append(reply.text.strip())
        if reply.status == "question" and reply.question:
            parts.append(self._t("question", question=reply.question))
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
                        "title": self._t("approval_title", action=approval.action),
                        "text": "\n".join(
                            [
                                self._t("approval_assignee", role=approval.assign_to),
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
