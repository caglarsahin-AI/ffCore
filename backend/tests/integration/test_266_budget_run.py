"""FOLLOWUP-266 (K2) on the real graph and runner: the `budget` event shows the planned trim,
the tool loop re-checks the whole prompt before each model call, and the two budget refusals
are coded run failures."""

import os

import pytest
from pydantic import SecretStr

from ffcore.runtime.state import ToolOutcome
from tests.integration.runtime_support import (
    Harness,
    Ports,
    ScriptedModel,
    ScriptedTools,
    definition,
    events,
    run_row,
    seed_run,
    setup,
    turn,
)

TOOL = "mcp-sql__run_sql"
SCHEMA = [{"type": "function", "function": {"name": TOOL, "parameters": {"type": "object"}}}]


def _definition(context_tokens=2000, **policy):
    return definition(
        knowledge=[],
        tools=[{"tool_key": "mcp-sql", "actions": ["run_sql"]}],
        limits={"max_tool_calls": 2, "context_tokens": context_tokens},
        context_policy=policy,
        answer_rules={"cite_sources": False, "unknown_reply": "Veride yok."},
    )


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


@pytest.fixture
def project(make_project):
    return make_project()


def _ports(model, text, schema=SCHEMA):
    tools = ScriptedTools(schema=schema, results={TOOL: ToolOutcome(text, False, 7, False, 12)})
    return Ports(model, tools=tools)


def _typed(pg, run_id, kind):
    return [p for _, t, p in events(pg, run_id) if t == kind]


def test_266_planned_budget_event_shows_the_trim(harness, pg, project):
    # left is about 2100 here: the three shares (2300) give way by about 200, rag first
    doc = _definition(
        3000, history_max_tokens=1000, rag_max_tokens=1000, trim_order=["rag", "history", "memory"]
    )
    run_id = seed_run(pg, project, doc)
    model = ScriptedModel(turn(tools=[(TOOL, {"sql": "select 1"})]), turn("1 satır."))
    assert harness.run(run_id, _ports(model, "rows: 1")) == "completed"
    (planned,) = _typed(pg, run_id, "budget")  # the result fits: no loop event
    plan = planned["planned"]
    assert plan["trim_order"] == ["rag", "history", "memory"]
    assert set(plan["trimmed_shares"]) == {"rag"}
    assert plan["history_share"] + plan["rag_share"] + plan["memory_share"] == plan["left"]


def test_266_tool_result_past_the_room_fails_coded(harness, pg, project):
    run_id = seed_run(pg, project, _definition())
    model = ScriptedModel(turn(tools=[(TOOL, {"sql": "select *"})]), turn("never"))
    assert harness.run(run_id, _ports(model, "r " * 1000)) == "failed"
    assert run_row(pg, run_id)["error_code"] == "context_budget_exceeded"
    assert len(model.calls) == 1  # the second call was never made
    loop = [b for b in _typed(pg, run_id, "budget") if b.get("phase") == "loop"]
    assert len(loop) == 1 and loop[0]["fits"] is False
    assert loop[0]["used"]["total"] > loop[0]["used"]["limit"]
    (error,) = _typed(pg, run_id, "error")
    assert error["code"] == "context_budget_exceeded"


def test_266_oversize_tools_schema_fails_at_start(harness, pg, project):
    run_id = seed_run(pg, project, _definition(tools_schema_max_tokens=10))
    model = ScriptedModel()
    big = [{"type": "function", "function": {"name": TOOL, "description": "word " * 100}}]
    assert harness.run(run_id, _ports(model, "x", schema=big)) == "failed"
    assert run_row(pg, run_id)["error_code"] == "tools_schema_too_large"
    assert model.calls == []
