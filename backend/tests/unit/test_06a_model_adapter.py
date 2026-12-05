"""06a model adapter: streamed tool-call fragments become whole calls; broken JSON is shown, not
guessed. LiteLLM is replaced here; the real path is in test_06a_adapters."""

import asyncio
import contextlib
from types import SimpleNamespace

from ffcore.runtime import adapters
from ffcore.runtime.contracts import JobClass
from ffcore.services.litellm_client import ModelTarget, StreamResult


class FakeSlots:
    @contextlib.asynccontextmanager
    async def acquire(self, job_class):
        yield 0.25


def _chunks():
    calls = [
        {
            "index": 0,
            "id": "c1",
            "function": {"name": "mcp-sql__run_sql", "arguments": '{"sql": "sel'},
        },
        {"index": 0, "function": {"arguments": 'ect 1"}'}},
        {"index": 1, "id": "c2", "function": {"name": "search_documents", "arguments": "{bad"}},
    ]
    for part in calls:
        yield {"choices": [{"delta": {"tool_calls": [part]}}]}
    yield {"choices": [{"delta": {}, "finish_reason": "tool_calls"}]}


class FakeClient:
    def __init__(self, settings):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return None

    @contextlib.asynccontextmanager
    async def chat_stream(self, target, messages, *, user, metadata, **params):
        assert params["tools"] and params["max_tokens"] == 100
        result = StreamResult(finish_reason="tool_calls", usage={"prompt_tokens": 3})

        class Stream:
            def __init__(self):
                self.result = result

            async def __aiter__(self):
                for chunk in _chunks():
                    yield chunk

        yield Stream()


def test_06a_tool_call_fragments_are_assembled(monkeypatch):
    async def target(session, project_id, key):
        return ModelTarget("p.chat-default", "id-1")

    monkeypatch.setattr(adapters, "LiteLLMClient", FakeClient)
    monkeypatch.setattr(adapters, "resolve_target", target)
    model = adapters.LiteLLMModel(
        SimpleNamespace(),
        None,
        FakeSlots(),
        run_id="r",
        project_id="p",
        user_id="u",
        model_key="chat-default",
        job_class=JobClass.interactive,
    )
    turn = asyncio.run(model.call([], tools=[{"type": "function"}], max_tokens=100, on_token=None))
    assert [(c.id, c.name) for c in turn.tool_calls] == [
        ("c1", "mcp-sql__run_sql"),
        ("c2", "search_documents"),
    ]
    assert turn.tool_calls[0].arguments == {"sql": "select 1"}
    assert turn.tool_calls[1].arguments == {"_unparseable_arguments": "{bad"}
    assert turn.queue_ms == 250 and turn.fallback is None


# --- FOLLOWUP-265 R-022-20: a call that reported no usage has no cost, not a 0 ------------------


class FakeQuota:
    def __init__(self):
        self.committed = []

    async def check(self, model_id, *, input_tokens):
        from ffcore.services.quota import Decision

        return Decision("allow")

    def hold(self):
        return contextlib.nullcontext(None)

    async def commit(self, *, call_id, model_id, model_name, usage):
        from decimal import Decimal

        self.committed.append(usage)
        tokens = int(usage.get("prompt_tokens") or 0) + int(usage.get("completion_tokens") or 0)
        return Decimal(tokens) / 1000


def _turn_with_usage(monkeypatch, usage):
    from ffcore.runtime.state import ModelTurn

    async def target(session, project_id, key):
        return ModelTarget("p.chat-default", "id-1")

    async def answered(self, target, messages, params, on_token):
        return ModelTurn("ok", [], "stop", usage, None, "p.chat-default", 5, call_id="c-1")

    monkeypatch.setattr(adapters, "resolve_target", target)
    monkeypatch.setattr(adapters.LiteLLMModel, "_call", answered)
    quota = FakeQuota()
    model = adapters.LiteLLMModel(
        SimpleNamespace(),
        None,
        FakeSlots(),
        run_id="r",
        project_id="p",
        user_id="u",
        model_key="chat-default",
        job_class=JobClass.interactive,
        quota=quota,
    )
    turn = asyncio.run(model.call([], tools=[], max_tokens=100, on_token=None))
    return turn, quota


def test_265_call_without_usage_has_no_cost(monkeypatch):
    for usage in (None, {}, {"prompt_tokens": 3}, {"completion_tokens": 2}):
        turn, quota = _turn_with_usage(monkeypatch, usage)
        assert (turn.cost_usd, turn.cost_unknown) == (None, "usage_not_reported"), usage
        assert len(quota.committed) == 1  # the quota still counts what was reported


def test_265_call_with_usage_keeps_its_price(monkeypatch):
    from decimal import Decimal

    turn, _ = _turn_with_usage(monkeypatch, {"prompt_tokens": 3, "completion_tokens": 2})
    assert (turn.cost_usd, turn.cost_unknown) == (Decimal("0.005"), None)
