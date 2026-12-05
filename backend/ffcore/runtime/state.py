"""What a run carries: the checkpointed state, the per-attempt context, and the ports.

`RunState` is checkpointed by LangGraph (Postgres, `checkpoints` schema): plain JSON-like values
only. `RunContext` is passed as LangGraph's runtime context: never checkpointed, rebuilt by the
worker on every attempt (a resumed run gets fresh clients). Nodes reach the outside world only
through the ports, so tests run the real graph with scripted ports.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Protocol, TypedDict

from ffcore.runtime.definition import AgentDefinition
from ffcore.runtime.events import RunEventWriter
from ffcore.runtime.prompting import Budget, Source


class RunState(TypedDict, total=False):
    question: str
    # Model conversation of this run (system + history + this turn), OpenAI message dicts.
    messages: list[dict[str, Any]]
    iteration: int
    tool_calls_used: int
    # Calls per model-facing tool name, for an action's own max_calls_per_run (05a).
    tool_counts: dict[str, int]
    sources: list[dict[str, Any]]
    pending_tool: dict[str, Any] | None
    answer: str
    outcome: str
    confidence: float | None
    # Milliseconds spent per kind, for the "where did the time go" fields (B1).
    timing: dict[str, int]
    usage: dict[str, int]
    # FOLLOWUP-265: the priced calls' sum (`usd`, a decimal string) and the calls that
    # have no cost ({model, reason}); any of those leaves `runs.cost_usd` NULL.
    cost: dict[str, Any]
    # 14: ids of the memory items in the system message (the recorded copy masks their text)
    # and whether the run may teach memory once it is completed (memory on, not opted out).
    memory_ids: list[str]
    memory_extract: bool
    # FOLLOWUP-266: how many history messages follow the system message (oldest first); the
    # tool loop's budget check drops them in pairs when the prompt grows past the room.
    history_messages: int


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class ModelTurn:
    content: str
    tool_calls: list[ToolCall]
    finish_reason: str | None
    usage: dict[str, Any] | None
    fallback: dict[str, str] | None
    model: str
    ms: int
    queue_ms: int = 0
    # LiteLLM's call id (x-litellm-call-id); None when LiteLLM did not send it (K-06a-0007).
    call_id: str | None = None
    # FOLLOWUP-265: the quota gate's price of the call (`models.pricing` x tokens, 03c U2),
    # or why there is none (`pricing_missing`, FOLLOWUP-69); never a 0 for unknown.
    cost_usd: Decimal | None = None
    cost_unknown: str | None = None


@dataclass
class ToolOutcome:
    text: str
    truncated: bool
    total_chars: int
    is_error: bool
    latency_ms: int
    # The closed code of a call that produced no result (05a ToolCallError), or of an mcp-sql
    # refusal or database error returned as a tool error (`sql_rejected`, `sql_error`; 09-1 r2
    # MAJOR-r2-3), else None.
    error_code: str | None = None


@dataclass
class GuardResult:
    action: str  # allow or an action_taken value (C4)
    text: str
    message: str | None
    reference_id: str | None
    events: int


class ModelCaller(Protocol):
    async def call(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]],
        max_tokens: int,
        on_token: Callable[[str], Awaitable[None]] | None,
    ) -> ModelTurn: ...


class Retriever(Protocol):
    async def search(
        self, kb_key: str, query: str, top_k: int | None, scope: list[str]
    ) -> tuple[list[Source], dict[str, Any]]: ...


class ToolRunner(Protocol):
    def schemas(self) -> list[dict[str, Any]]: ...

    def needs_approval(self, name: str) -> bool: ...

    # FOLLOWUP-267: True asks on every call; False lets an approved twin in the run answer.
    def approve_every_call(self, name: str) -> bool: ...

    def max_calls(self, name: str) -> int | None: ...

    async def call(self, name: str, arguments: dict[str, Any]) -> ToolOutcome: ...


class Guard(Protocol):
    async def check(
        self,
        stage: str,
        text: str,
        *,
        tool: str | None = None,
        document_names: tuple[str, ...] = (),
    ) -> GuardResult: ...


@dataclass(frozen=True)
class ApprovalTicket:
    """07's answer for a tool call that needs approval: the approval to wait for, or (`reused`)
    an approved twin in this run that answers without asking again."""

    approval_id: str
    expires_at: str
    reused: bool


class ApprovalGate(Protocol):
    """07 (services.approvals.RunApprovalGate): opens the approval of one tool call."""

    async def open(
        self,
        *,
        tool_call_id: str,
        action: str,
        arguments: dict[str, Any],
        assign_to: str,
        every_call: bool = False,
    ) -> ApprovalTicket: ...

    async def verify(
        self, *, approval_id: str | None, tool_call_id: str, action: str, arguments: dict[str, Any]
    ) -> bool:
        """FOLLOWUP-267: the arguments about to run hash to the approval's `args_hash`."""
        ...


class MemoryPort(Protocol):
    """14: recall for `prepare` (memory.recall.HttpMemory, or OffMemory when memory does
    nothing for the run); `share` is the budget's memory share in tokens."""

    async def recall(self, question: str, share: int) -> Any: ...


class StopRun(Exception):
    """Ends a run at a step boundary with a final status and code (never a silent stop)."""

    def __init__(self, status: str, code: str | None, message: str | None = None, **extra):
        super().__init__(code or status)
        self.status = status
        self.code = code
        self.message = message
        self.extra = extra


@dataclass
class RunContext:
    run_id: str
    project_id: str
    user_id: str | None
    definition: AgentDefinition
    events: RunEventWriter
    model: ModelCaller
    retriever: Retriever
    tools: ToolRunner
    guard: Guard
    # Checked before every node: cancel, abandon, run timeout (raises StopRun).
    boundary: Callable[[str], Awaitable[None]]
    system: dict[str, str] = field(default_factory=dict)
    history: list[dict[str, str]] = field(default_factory=list)
    budget: Budget | None = None
    # message text hash -> its egress-checked text, for this run execution (graph._egress_messages).
    egress_cache: dict[str, str] = field(default_factory=dict)
    # Names of the sources that passed egress in this run (retrieval and the search tool); egress
    # `secrets` skips them where they head their source (BUG-246, K-SEC-0015). A resumed run
    # rebuilds them from `state["sources"]` (graph._restore_document_names, r5).
    document_names: set[str] = field(default_factory=set)
    # Tokens go to the client while the model writes, unless an enforce-mode policy checks
    # output first (then the answer is shown after output.pre).
    stream_live: bool = True
    # 07's approval queue; a tool call that needs approval without it fails the run
    # (`approval_gate_missing`), it never runs unapproved or waits unrecorded.
    approvals: ApprovalGate | None = None
    # 14: the user's memory; None for a run without one (tests, a key's run without a user).
    memory: MemoryPort | None = None
