"""FOLLOWUP-266 (K2): the context budget holds as a whole.

The three shares together never exceed what the fixed part leaves (`trim_order` says which share
gives way first), an oversize tools schema is a coded refusal, and every model call of the tool
loop checks the whole prompt again; what was dropped is in the `budget` event.
"""

import pytest

from ffcore.memory import recall as memory_recall
from ffcore.runtime.definition import parse_definition
from ffcore.runtime.prompting import (
    BudgetError,
    Source,
    check_loop,
    fit_history,
    fit_sources,
    messages_tokens,
    plan_budget,
)


def _definition(context_tokens=2500, **policy):
    return parse_definition(
        {
            "model": "chat-default",
            "system_prompt": "S",
            "limits": {"context_tokens": context_tokens},
            "context_policy": policy,
        }
    )


OVER = {"history_max_tokens": 1000, "rag_max_tokens": 1000, "memory_max_tokens": 300}


def test_266_shares_over_left_are_trimmed_in_trim_order():
    d = _definition(**OVER, trim_order=["history", "rag", "memory"])
    budget = plan_budget(d, "system", [])
    assert 1300 < budget.left < 2300  # each share fits alone, the three together do not
    assert sum(budget.shares.values()) == budget.left
    assert budget.shares["memory"] == 300 and budget.shares["rag"] == 1000
    assert budget.shares["history"] == budget.left - 1300
    assert budget.trimmed == {"history": 2300 - budget.left}


def test_266_shares_within_left_are_not_trimmed():
    d = _definition(context_tokens=16000)
    budget = plan_budget(d, "system", [])
    assert budget.shares == {"history": 3000, "rag": 4000, "memory": 300}
    assert budget.trimmed == {}


def test_266_trim_order_changes_the_outcome():
    first = plan_budget(_definition(**OVER, trim_order=["history", "rag", "memory"]), "s", [])
    other = plan_budget(_definition(**OVER, trim_order=["memory", "rag", "history"]), "s", [])
    assert first.shares != other.shares
    # memory gives way first, then rag; history keeps its whole share
    assert other.shares["memory"] == 0 and other.shares["history"] == 1000
    assert other.shares["rag"] == other.left - 1000
    assert other.trimmed == {"memory": 300, "rag": 1000 - other.shares["rag"]}
    assert sum(other.shares.values()) == other.left


def test_266_fitted_parts_together_stay_within_left():
    d = _definition(**OVER, trim_order=["rag", "history", "memory"])
    budget = plan_budget(d, "system", [])
    turns = []
    for _ in range(6):
        turns += [{"role": "user", "content": "q " * 150}, {"role": "assistant", "content": "a"}]
    fit_history(budget, turns, 6)
    chunks = [
        Source(i, "kb", f"c{i}", "d", "doc.pdf", 1, "B", "w " * 200, None, 0.5) for i in range(8)
    ]
    fit_sources(budget, chunks)
    items = [{"id": i, "kind": "fact", "text": "m " * 40} for i in range(10)]
    _, _, memory_used = memory_recall.fit(items, budget.shares["memory"])
    total = budget.used["history"] + budget.used["rag"] + memory_used
    assert total <= budget.left


def test_266_oversize_tools_schema_is_a_coded_refusal():
    d = _definition(context_tokens=16000, tools_schema_max_tokens=50)
    schema = [{"type": "function", "function": {"name": "t", "description": "word " * 200}}]
    with pytest.raises(BudgetError) as caught:
        plan_budget(d, "system", schema)
    assert caught.value.code == "tools_schema_too_large"
    assert isinstance(caught.value, ValueError)
    # within the limit the schema is part of the fixed part
    small = [{"type": "function", "function": {"name": "t", "description": "short"}}]
    budget = plan_budget(d, "system", small)
    assert budget.tools_tokens > 0 and budget.fixed_tokens > budget.tools_tokens


def test_266_fixed_part_refusal_keeps_its_code():
    d = _definition(context_tokens=1000)
    with pytest.raises(BudgetError) as caught:
        plan_budget(d, "word " * 2000, [])
    assert caught.value.code == "context_configuration_invalid"


def _conversation(tool_text: str) -> list[dict]:
    history = []
    for i in range(3):
        history += [
            {"role": "user", "content": f"old question {i} " + "h " * 100},
            {"role": "assistant", "content": f"old answer {i}"},
        ]
    return [
        {"role": "system", "content": "system " * 20},
        *history,
        {"role": "user", "content": "the question"},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {"id": "1", "type": "function", "function": {"name": "t", "arguments": "{}"}}
            ],
        },
        {"role": "tool", "tool_call_id": "1", "content": tool_text},
    ]


def test_266_loop_recheck_with_growing_tool_results():
    d = _definition(context_tokens=1500)  # output reserve 800: about 700 for the prompt
    small = check_loop(d, _conversation("ok"), [], history_messages=6)
    assert small.fits and small.dropped_turns == 0 and small.messages == _conversation("ok")

    # a larger result: the oldest history turns give way, the newest stay, order kept
    grown = check_loop(d, _conversation("r " * 250), [], history_messages=6)
    assert grown.fits and grown.dropped_turns >= 1
    assert grown.history_messages == 6 - 2 * grown.dropped_turns
    assert grown.total <= grown.limit
    assert messages_tokens(grown.messages) == grown.total
    kept_history = [m["content"] for m in grown.messages[1 : 1 + grown.history_messages]]
    assert kept_history[-1] == "old answer 2"
    assert grown.messages[-1]["content"] == "r " * 250

    # larger than the whole prompt room: all history is gone and it still does not fit
    huge = check_loop(d, _conversation("r " * 2000), [], history_messages=6)
    assert not huge.fits and huge.dropped_turns == 3 and huge.history_messages == 0
    assert huge.total > huge.limit


def test_266_loop_limit_counts_tools_schema_and_output_reserve():
    d = _definition(context_tokens=1500)
    schema = [{"type": "function", "function": {"name": "t", "description": "word " * 100}}]
    plain = check_loop(d, _conversation("ok"), [], history_messages=6)
    with_tools = check_loop(d, _conversation("ok"), schema, history_messages=6)
    assert plain.limit == 1500 - 800
    assert with_tools.limit < plain.limit


def test_266_budget_event_shows_the_trim():
    d = _definition(**OVER, trim_order=["memory", "history", "rag"])
    budget = plan_budget(d, "system", [])
    planned = budget.event()["planned"]
    assert planned["context_tokens"] == 2500
    assert planned["left"] == budget.left
    assert planned["trim_order"] == ["memory", "history", "rag"]
    assert planned["trimmed_shares"] == budget.trimmed
    assert planned["memory_share"] == 0

    loop = check_loop(_definition(context_tokens=1500), _conversation("r " * 250), [], 6)
    event = loop.event()
    assert event["phase"] == "loop"
    assert event["used"] == {"total": loop.total, "limit": loop.limit}
    assert event["dropped"] == {"history_turns": loop.dropped_turns}
    assert event["fits"] is True
