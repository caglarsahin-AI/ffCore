"""FOLLOWUP-265: a finished run carries its model cost (`runs.cost_usd`).

The cost of each call is the quota gate's price (`models.pricing` x tokens, the formula LiteLLM
applies; 03c U2), carried on the model turn. A run sums its calls. A call on a model without a
price (FOLLOWUP-69) leaves the run's cost NULL, never 0, and says why in its run events. The
exam's `latency_cost` scorer then measures `max_usd` instead of `not_measured`.
"""

import asyncio
import os
import uuid
from decimal import Decimal

import pytest
from pydantic import SecretStr

from ffcore.evaluation import engine
from ffcore.models.runs import Run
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

SQL_TOOL = "mcp-sql__run_sql"
SQL_SCHEMA = [
    {"type": "function", "function": {"name": SQL_TOOL, "parameters": {"type": "object"}}}
]
TOOL_DEFINITION = definition(
    knowledge=[],
    tools=[{"tool_key": "mcp-sql", "actions": ["run_sql"]}],
    answer_rules={"cite_sources": False, "unknown_reply": "Yok."},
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


def _two_calls(harness, pg, project, first, second) -> uuid.UUID:
    run_id = seed_run(pg, project, TOOL_DEFINITION)
    tools = ScriptedTools(
        schema=SQL_SCHEMA, results={SQL_TOOL: ToolOutcome("r", False, 1, False, 1)}
    )
    model = ScriptedModel(first, second)
    assert harness.run(run_id, Ports(model, tools=tools)) == "completed"
    return run_id


def test_265_completed_run_carries_the_cost_of_its_calls(harness, pg, project):
    run_id = _two_calls(
        harness,
        pg,
        project,
        turn(tools=[(SQL_TOOL, {"sql": "s"})], cost=Decimal("0.001250")),
        turn("Tamam.", cost=Decimal("0.000375")),
    )
    row = run_row(pg, run_id)
    assert row["cost_usd"] == Decimal("0.001625")
    calls = [p for _, t, p in events(pg, run_id) if t == "llm_call"]
    assert [c["cost_usd"] for c in calls] == ["0.001250", "0.000375"]
    assert all(c.get("cost_unknown") is None for c in calls)


def test_265_unpriced_call_leaves_cost_null_with_the_reason(harness, pg, project):
    run_id = _two_calls(
        harness,
        pg,
        project,
        turn(tools=[(SQL_TOOL, {"sql": "s"})], cost=Decimal("0.001250")),
        turn("Tamam.", cost_unknown="pricing_missing"),
    )
    row = run_row(pg, run_id)
    assert row["cost_usd"] is None  # unknown, never 0 (FOLLOWUP-69)
    calls = [p for _, t, p in events(pg, run_id) if t == "llm_call"]
    assert calls[1]["cost_usd"] is None and calls[1]["cost_unknown"] == "pricing_missing"
    (note,) = [
        p for _, t, p in events(pg, run_id) if t == "progress" and p.get("stage") == "cost_unknown"
    ]
    assert note["reasons"] == ["pricing_missing"] and note["models"] == ["p.chat-default"]


def test_265_call_without_reported_cost_is_unknown_not_zero(harness, pg, project):
    run_id = _two_calls(
        harness,
        pg,
        project,
        turn(tools=[(SQL_TOOL, {"sql": "s"})], cost=Decimal("0.001250")),
        turn("Tamam.", cost=None),
    )
    assert run_row(pg, run_id)["cost_usd"] is None
    (note,) = [
        p for _, t, p in events(pg, run_id) if t == "progress" and p.get("stage") == "cost_unknown"
    ]
    assert note["reasons"] == ["cost_not_reported"]


def test_265_failed_run_carries_the_cost_spent_before_it_stopped(harness, pg, project):
    doc = definition(
        knowledge=[],
        tools=[{"tool_key": "mcp-sql", "actions": ["run_sql"]}],
        limits={"max_turns": 2, "max_tool_calls": 6},
    )
    run_id = seed_run(pg, project, doc)
    tools = ScriptedTools(
        schema=SQL_SCHEMA, results={SQL_TOOL: ToolOutcome("r", False, 1, False, 1)}
    )
    model = ScriptedModel(
        turn("a", tools=[(SQL_TOOL, {"sql": "a"})], cost=Decimal("0.002")),
        turn("b", tools=[(SQL_TOOL, {"sql": "b"})], cost=Decimal("0.003")),
    )
    assert harness.run(run_id, Ports(model, tools=tools)) == "failed"
    assert run_row(pg, run_id)["cost_usd"] == Decimal("0.005000")


def _facts(harness, run_id):
    async def go():
        async with harness.db.session_scope() as session:
            run = await session.get(Run, run_id)
            return await engine.load_facts(session, run)

    return asyncio.run(go())


def test_265_exam_max_usd_is_measured(harness, pg, project):
    run_id = _two_calls(
        harness,
        pg,
        project,
        turn(tools=[(SQL_TOOL, {"sql": "s"})], cost=Decimal("0.001250")),
        turn("Tamam.", cost=Decimal("0.000375")),
    )
    facts = _facts(harness, run_id)
    item = {"id": "i1", "expectedOutput": {}, "metadata": {}}
    cheap, costly = (
        engine.deterministic_scores(item, facts, {"latency_cost": {"max_usd": limit}}, None)[0]
        for limit in (0.01, 0.001)
    )
    assert (cheap.status, cheap.passed, cheap.comment) == ("ok", True, "")
    assert (costly.status, costly.passed, costly.comment) == ("ok", False, "costly")


def test_265_call_without_usage_leaves_cost_null_with_the_reason(harness, pg, project):
    """R-022-20: the adapter says `usage_not_reported` for such a call (unit test); the run
    then has no cost and says why."""
    run_id = _two_calls(
        harness,
        pg,
        project,
        turn(tools=[(SQL_TOOL, {"sql": "s"})], cost=Decimal("0.001250")),
        turn("Tamam.", usage=None, cost_unknown="usage_not_reported"),
    )
    assert run_row(pg, run_id)["cost_usd"] is None
    (note,) = [
        p for _, t, p in events(pg, run_id) if t == "progress" and p.get("stage") == "cost_unknown"
    ]
    assert note["reasons"] == ["usage_not_reported"]
