"""What a channel says back for one run segment (15-2): kind-neutral, the formatter's input.

A segment ends at the run's outcome (`done`, `error`) or where it waits for a person
(`approval`, `question`); after an approval the run goes on in a new segment (`last_event_id`
is where the next one follows from).
"""

from dataclasses import dataclass, field
from typing import Any

STATUSES = ("done", "approval", "question", "error")


@dataclass(frozen=True)
class SourceLink:
    n: int
    title: str
    url: str | None
    page: int | None


@dataclass(frozen=True)
class ApprovalPrompt:
    approval_id: str
    action: str
    arguments: Any
    assign_to: str
    expires_at: str | None


@dataclass
class ChannelReply:
    status: str
    run_id: str | None = None
    text: str = ""
    sources: list[SourceLink] = field(default_factory=list)
    tools: list[str] = field(default_factory=list)
    approval: ApprovalPrompt | None = None
    question: str | None = None
    error_code: str | None = None
    last_event_id: str | None = None
