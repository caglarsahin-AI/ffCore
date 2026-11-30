"""Request and response bodies of the 06a API (agents, versions, runs, run events).

Source of `backend/openapi/06a.yaml`; the console (10b-poc-2) generates its types from that file.
Changes after the draft are additive only.
"""

from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, Field, SecretStr

from ffcore.api.schemas import Patch, Strict
from ffcore.runtime.contracts import (
    AgentKind,
    AgentStatus,
    Channel,
    OutcomeLabel,
    RunEventType,
    RunStatus,
    TriggerType,
)
from ffcore.runtime.definition import KEY_PATTERN, AgentDefinition

AgentKey = Annotated[
    str, Field(pattern=KEY_PATTERN, description="Agent key, unique within the project (C1).")
]


class AgentCreate(Strict):
    """First step of the two-step creation: name, description and model. The first draft
    version gets a minimal definition; the rest is filled with PUT .../versions/{version}."""

    key: AgentKey
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    model: str = Field(description="Project model key, e.g. chat-default.")


def _not_blank(value: str) -> str:
    if not value.strip():
        raise ValueError("must not be blank")
    return value


PortalText = Annotated[str, AfterValidator(_not_blank)]


class PortalConfig(Strict):
    """What the chat shows for this agent (11-2, K-11-0005 S2): a welcome text, up to three
    example questions (a click fills the message box; the user sends) and an accent colour. The
    server checks the hex form only; the console derives readable light and dark tones (S3)."""

    welcome: PortalText | None = Field(default=None, max_length=500)
    examples: list[Annotated[PortalText, Field(max_length=200)]] = Field(
        default_factory=list, max_length=3
    )
    accent: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")


class AgentUpdate(Patch):
    name: str = Field(default=None, min_length=1, max_length=200)
    description: str = Field(default=None, max_length=2000)
    portal_config: PortalConfig | None = Field(
        default=None, description="Chat portal settings; null clears them (11-2)."
    )


class AgentOut(BaseModel):
    id: UUID
    project_id: UUID
    key: AgentKey
    name: str
    description: str
    status: AgentStatus
    kind: AgentKind
    current_version_id: UUID | None = Field(description="The published version, if any.")
    latest_version: int = Field(description="Highest version number (draft or published).")
    created_at: datetime
    updated_at: datetime
    portal_config: PortalConfig | None = None


class AgentList(BaseModel):
    items: list[AgentOut]


class VersionOut(BaseModel):
    id: UUID
    agent_id: UUID
    version: int
    definition: AgentDefinition
    created_by: str = Field(description="Actor id that created the version.")
    created_at: datetime
    published_at: datetime | None
    eval_run_id: UUID | None = Field(
        description="The exam that opened the publish gate (09-2); null when the gate was forced "
        "or the agent has no bound suite."
    )


class VersionList(BaseModel):
    items: list[VersionOut]


class VersionUpdate(Strict):
    definition: AgentDefinition


class VersionCreate(Strict):
    from_version: int | None = Field(
        default=None, ge=1, description="Copy this version; default: the latest."
    )


class PublishRequest(Strict):
    version: int = Field(ge=1)
    # 09-2 exam gate (additive): an admin may publish past a failed gate, with a reason that is
    # audited (`eval_gate_forced`).
    force: bool = Field(default=False, description="Admin only: publish past the exam gate.")
    force_reason: str | None = Field(
        default=None, min_length=1, max_length=500, description="Required with force; audited."
    )


class RollbackRequest(Strict):
    version: int = Field(ge=1, description="A version that was published before.")


# A run's input limit; 14 bounds its recall query by it (memory.recall.recall_query).
RUN_INPUT_MAX = 20000


class RunCreate(Strict):
    input: str = Field(min_length=1, max_length=RUN_INPUT_MAX)
    variables: dict[str, str] = Field(default_factory=dict)
    conversation_id: UUID | None = Field(
        default=None, description="Continue this conversation; omitted: a new one."
    )
    channel: Literal[Channel.chat, Channel.test, Channel.widget] = Field(
        default=Channel.chat,
        description="`test` marks playground runs (console 'try' panel); `widget` (15) is "
        "accepted only with a widget session, which in turn accepts nothing else.",
    )
    version: int | None = Field(
        default=None,
        ge=1,
        description="Test a specific version (channel=test only); default: the published one.",
    )


class FeedbackRequest(Strict):
    """Expert review of a completed run (F9, K-06a-0005), or the chat user's vote on their own
    answer (11-2, K-11-0005 S1)."""

    vote: Literal["correct", "partial", "wrong"]
    note: str | None = Field(default=None, max_length=2000)
    source: Literal["review", "chat"] = Field(
        default="review",
        description="review: the expert's review (messages.feedback, score expert_feedback). "
        "chat: the run's own user rating the answer (messages.user_feedback, score "
        "user_feedback); it leaves the review queue (feedback=pending) as it is.",
    )


class FeedbackOut(BaseModel):
    run_id: UUID
    vote: Literal["correct", "partial", "wrong"]
    note: str | None
    by: str
    at: datetime
    score_sent: bool = Field(
        description="A Langfuse score was handed over (the run has a trace and tracing is on)."
    )


class RunOut(BaseModel):
    id: UUID
    project_id: UUID
    agent_id: UUID
    agent_version_id: UUID
    conversation_id: UUID | None
    user_id: UUID | None
    api_key_id: UUID | None = Field(description="Set by the facade (06b); null here.")
    channel: Channel
    trigger_type: TriggerType
    status: RunStatus
    input: str
    output: str | None
    partial: bool = Field(description="True when `output` is what was produced before a stop.")
    error_code: str | None
    reference_id: UUID | None = Field(description="Shown to the user on a guardrail block.")
    outcome_label: OutcomeLabel | None
    confidence: float | None
    tokens_in: int | None
    tokens_out: int | None
    cost_usd: float | None
    langfuse_trace_id: str | None
    model_ms: int | None
    tool_ms: int | None
    retrieval_ms: int | None
    unaccounted_ms: int | None
    slowest_step: str | None
    queue_wait_ms: int | None
    queued_at: datetime
    started_at: datetime | None
    ended_at: datetime | None
    feedback: dict[str, Any] | None = Field(
        default=None, description="Expert feedback on the answer (F9), if given."
    )


class RunList(BaseModel):
    items: list[RunOut]


class RunEventOut(BaseModel):
    seq: int
    ts: datetime
    type: RunEventType
    iteration: int | None = Field(description="Model turn this event belongs to (grouping).")
    payload: dict[str, Any]


class RunEventList(BaseModel):
    items: list[RunEventOut]


class ResumeRequest(Strict):
    """Exactly one of `decision` (a run in waiting_approval) or `answer` (waiting_user)."""

    decision: Literal["approved", "rejected"] | None = None
    comment: str | None = Field(default=None, max_length=2000)
    answer: str | None = Field(default=None, min_length=1, max_length=20000)


SSE_DESCRIPTION = (
    "Server-sent events. Event names (C9): token, tool_call, tool_result, approval_required, "
    "question, sources, progress, fallback, done, error; unknown names are to be ignored. "
    "Each event has an `id` (resume with Last-Event-ID). A comment line is sent every "
    "SSE_KEEPALIVE_S. The stream ends after done, error, approval_required or question."
)


# --- 06b: agent manifest (export / import) ---

MANIFEST_VERSION = 1


class ManifestAgent(Strict):
    key: str = Field(pattern=KEY_PATTERN, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    kind: Literal["native", "external"] = "native"


class Manifest(Strict):
    """An agent and one version's definition (C8), portable between installations. Secrets are
    never part of it (an external agent's endpoint credentials stay where they are)."""

    manifest_version: Literal[1] = MANIFEST_VERSION
    agent: ManifestAgent
    version: int | None = Field(default=None, description="The exported version; informative.")
    definition: dict[str, Any]


class ImportResult(BaseModel):
    dry_run: bool
    action: Literal["create", "new_version"]
    agent_key: str
    id: UUID | None = Field(default=None, description="The agent's id (none for a dry run).")
    version: int
    definition: AgentDefinition


# --- 06b-2: external agent (kind: external) ---


class ExternalAgentCreate(Strict):
    """An OpenAI-compatible agent elsewhere. The key is written once and never read back."""

    key: AgentKey
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    base_url: str = Field(
        min_length=1,
        max_length=2000,
        description="OpenAI-compatible base URL; /chat/completions is appended. Must pass the "
        "egress policy (EGRESS_ALLOWLIST, or ALLOWED_INTERNAL_HOSTS; no private address).",
    )
    model: str = Field(min_length=1, max_length=200, description="The model name at the agent.")
    api_key: SecretStr = Field(min_length=1, max_length=4000, description="Write-only.")


class ExternalAgentUpdate(Patch):
    base_url: str = Field(default=None, min_length=1, max_length=2000)
    model: str = Field(default=None, min_length=1, max_length=200)
    api_key: SecretStr = Field(default=None, min_length=1, max_length=4000)


class ExternalEndpoint(BaseModel):
    base_url: str
    model: str
    api_key: Literal["***"] | None = Field(
        description="Never returned; null when no key is set (it is deleted when the base URL "
        "moves to another origin without a new key)."
    )


class ExternalAgentOut(AgentOut):
    external: ExternalEndpoint


# --- 11: the end user chat (K-11-0002) ---


class ChatAgentOut(BaseModel):
    """A published agent a member may chat with. Never its definition, prompt, model or tools:
    the chat is open to `user` members, who do not read agent configuration (S5)."""

    id: UUID
    key: AgentKey
    name: str
    description: str
    portal_config: PortalConfig | None


class ChatAgentList(BaseModel):
    items: list[ChatAgentOut]


class ConversationOut(BaseModel):
    id: UUID
    agent_id: UUID
    agent_key: AgentKey
    title: str = Field(description="The first message's first 60 characters (no model call).")
    created_at: datetime
    last_message_at: datetime


class ConversationList(BaseModel):
    items: list[ConversationOut]


class ChatMessageOut(BaseModel):
    id: UUID
    role: Literal["user", "assistant"]
    content: str
    run_id: UUID | None
    run_status: RunStatus | None = Field(description="The status of the run the message is in.")
    outcome_label: OutcomeLabel | None
    error_code: str | None
    sources: list[dict[str, Any]] | None = Field(
        description="Assistant messages: the cited sources, without chunk text (GET "
        ".../runs/{run_id}/sources/{chunk_id} returns it)."
    )
    feedback: dict[str, Any] | None
    user_feedback: dict[str, Any] | None = Field(
        description="The chat user's own vote (source chat); feedback is the expert's review."
    )
    low_confidence: bool | None = Field(
        description="Set only when the run's version has show_confidence and a "
        "confidence_threshold: true below the threshold. Null otherwise (badge off by default)."
    )
    created_at: datetime


class ChatMessageList(BaseModel):
    items: list[ChatMessageOut]


class SourceChunkOut(BaseModel):
    """The text of one chunk the run cited, read with the caller's document ACL."""

    chunk_id: UUID
    document_id: UUID
    document_name: str
    page: int | None
    breadcrumb: str
    text: str
    updated_at_source: datetime | None
