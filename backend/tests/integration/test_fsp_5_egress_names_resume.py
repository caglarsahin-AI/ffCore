"""fix/secrets-paths r5 (r4 review MAJOR-1) on the real graph, runner and checkpointer: every
attempt gets a fresh RunContext, so a run that resumes after an approval or ask_user starts with
no document names. They come back from the checkpointed `state["sources"]` (only sources that
passed egress), and the SOURCES message and the search result pass enforce egress `secrets`
again. The guard is the real 08 engine with that rule."""

import os
import uuid

import pytest
from pydantic import SecretStr

from ffcore.guardrails.engine import EvalContext, evaluate
from ffcore.guardrails.masking import MemoryTokenStore
from ffcore.guardrails.schemas import PolicySpec, ResolvedPolicy, Rule
from ffcore.runtime.state import GuardResult, ToolOutcome
from tests.integration.runtime_support import (
    Harness,
    Ports,
    ScriptedModel,
    ScriptedRetriever,
    ScriptedTools,
    definition,
    run_row,
    seed_run,
    setup,
    source,
    turn,
)

CONFLUENCE = "confluence/DEMO/2001/2001.md"
ARCHITECTURE = "confluence/ENG/12345678/architecture-overview.md"
SQL_TOOL = "mcp-sql__run_sql"
SQL_SCHEMA = [
    {"type": "function", "function": {"name": SQL_TOOL, "parameters": {"type": "object"}}}
]


class EngineSecretsGuard:
    """Enforce egress `secrets` on the real engine; records the names of every egress check."""

    def __init__(self):
        rule = Rule(type="secrets", action="block", stages=["egress"])
        self.policy = ResolvedPolicy(key="p", spec=PolicySpec(rules=[rule], mode="enforce"))
        self.names: list[tuple[str, ...]] = []

    async def check(self, stage, text, *, tool=None, document_names=()):
        if stage != "egress":
            return GuardResult("allow", text, None, None, 0)
        self.names.append(tuple(document_names))
        ctx = EvalContext(
            egress_enabled=True,
            run_id="r",
            project_id="p",
            token_store=MemoryTokenStore(),
            document_names=tuple(document_names),
        )
        decision = await evaluate(text, "egress", self.policy, ctx=ctx)
        reference = str(uuid.uuid4())
        return GuardResult(decision.action, decision.text_out, decision.message, reference, 1)


@pytest.fixture
def harness(database_url, app_settings):
    setup(database_url)
    settings = app_settings.model_copy(
        update={
            "database_url": SecretStr(database_url),
            "redis_url": SecretStr(os.environ["REDIS_URL"]),
        }
    )
    return Harness(database_url, settings)


def _approval_definition():
    return definition(
        tools=[{"tool_key": "mcp-sql", "actions": ["run_sql"]}],
        approval={"actions": ["mcp-sql.run_sql"], "assign_to": "analyst"},
        limits={"max_tool_calls": 1},
    )


def _approval_ports(model, hits, guard):
    tools = ScriptedTools(
        schema=SQL_SCHEMA,
        approval={SQL_TOOL},
        results={SQL_TOOL: ToolOutcome("rows: 3", False, 7, False, 12)},
    )
    return Ports(model, ScriptedRetriever(hits), tools=tools, guard=guard)


def test_fsp_5_resume_after_approval_keeps_names(harness, pg, make_project):
    run_id = seed_run(pg, make_project(), _approval_definition())
    model = ScriptedModel(turn(tools=[(SQL_TOOL, {"sql": "select 1"})]), turn("3 [1]."))
    hits = [source(1, name=CONFLUENCE), source(2, name=ARCHITECTURE)]
    guard = EngineSecretsGuard()
    ports = _approval_ports(model, hits, guard)
    assert harness.run(run_id, ports) == "waiting_approval"
    status = harness.run(run_id, ports, {"decision": "approved", "comment": None})
    assert status == "completed", run_row(pg, run_id)["error_code"]
    assert len(model.calls) == 2


def test_fsp_5_resume_after_ask_user_keeps_search_names(harness, pg, make_project):
    doc = definition(
        knowledge=[{"kb_key": "sozlesmeler", "mode": "tool", "top_k": 4}], ask_user=True
    )
    run_id = seed_run(pg, make_project(), doc)
    model = ScriptedModel(
        turn(tools=[("search_documents", {"query": "fesih", "kb_key": "sozlesmeler"})]),
        turn(tools=[("ask_user_question", {"question": "Hangi sözleşme?"})]),
        turn("30 gün [1]."),
    )
    guard = EngineSecretsGuard()
    ports = Ports(model, ScriptedRetriever([source(1, name=CONFLUENCE)]), guard=guard)
    assert harness.run(run_id, ports) == "waiting_user"
    status = harness.run(run_id, ports, {"answer": "Hizmet sözleşmesi"})
    assert status == "completed", run_row(pg, run_id)["error_code"]
    assert len(model.calls) == 3


def test_fsp_5_blocked_source_name_not_rebuilt_on_resume(harness, pg, make_project):
    run_id = seed_run(pg, make_project(), _approval_definition())
    model = ScriptedModel(turn(tools=[(SQL_TOOL, {"sql": "select 1"})]), turn("3 [2]."))
    hits = [
        source(1, name=CONFLUENCE, text="Erişim AKIAIOSFODNN7EXAMPLE burada."),
        source(2, name=ARCHITECTURE),
    ]
    guard = EngineSecretsGuard()
    ports = _approval_ports(model, hits, guard)
    assert harness.run(run_id, ports) == "waiting_approval"
    first = len(guard.names)
    status = harness.run(run_id, ports, {"decision": "approved", "comment": None})
    assert status == "completed", run_row(pg, run_id)["error_code"]
    resumed = guard.names[first:]
    assert resumed and all(names == (ARCHITECTURE,) for names in resumed if names), resumed
    assert all(CONFLUENCE not in names for names in guard.names)
