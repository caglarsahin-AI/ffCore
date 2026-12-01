"""triage-3 FOLLOWUP-249 (R-SEC-0004 NOTE-2): the `tool.post` stage checked the search tool's
result without the document names, so with `secrets` enforced at `tool.post` a connector document
name (`confluence/DEMO/2001/2001.md`, BUG-246) heading a hit blocked the tool call, though the
same name passes `egress`. The search tool's result is now checked with the names of the hits
that passed egress (as in the SOURCES block, KARAR 28 Kasım A); the passage text is never
exempt, and another tool's result gets no names.
"""

import asyncio
from types import SimpleNamespace

from ffcore.guardrails.engine import EvalContext, evaluate
from ffcore.guardrails.masking import MemoryTokenStore
from ffcore.guardrails.schemas import PolicySpec, ResolvedPolicy, Rule
from ffcore.runtime.graph import BLOCKED_TOOL_TEXT, tools
from ffcore.runtime.state import GuardResult
from tests.unit.test_08t_source_egress import _ctx, _tool_state
from tests.unit.test_fsp_4_egress_names import CONFLUENCE, PLAIN, RANDOM_KEY, _source

run = asyncio.run


class StagesSecretsGuard:
    """The real engine with an enforce `secrets` block rule at `egress` and `tool.post`."""

    def __init__(self):
        self.calls = []

    async def check(self, stage, text, *, tool=None, document_names=()):
        self.calls.append((stage, tool, tuple(document_names)))
        rule = Rule(type="secrets", action="block", stages=["egress", "tool.post"])
        policy = ResolvedPolicy(key="p", spec=PolicySpec(rules=[rule], mode="enforce"))
        ctx = EvalContext(
            egress_enabled=True,
            run_id="r1",
            project_id="p1",
            token_store=MemoryTokenStore(),
            tool=tool,
            document_names=tuple(document_names),
        )
        decision = await evaluate(text, stage, policy, ctx=ctx)
        return GuardResult(decision.action, decision.text_out, decision.message, "ref", 1)


class NamedRetriever:
    def __init__(self, sources):
        self.sources = sources

    async def search(self, kb_key, query, top_k, scope):
        return list(self.sources), {"hits": len(self.sources)}


def _search(guard, sources):
    ctx, _ = _ctx(guard, [], knowledge_mode="tool")
    ctx.retriever = NamedRetriever(sources)
    out = run(tools(_tool_state(), SimpleNamespace(context=ctx)))
    return out["messages"][-1]["content"]


def test_tr3_249_search_result_with_a_connector_name_passes_tool_post():
    guard = StagesSecretsGuard()
    content = _search(guard, [_source(1, CONFLUENCE)])
    assert BLOCKED_TOOL_TEXT not in content and CONFLUENCE in content and PLAIN in content
    ((_, tool, names),) = [c for c in guard.calls if c[0] == "tool.post"]
    assert tool == "search_documents" and names == (CONFLUENCE,)


def test_tr3_249_only_the_name_is_exempt_at_tool_post():
    """The passage passes egress alone; in the tool result only the name in its header is
    exempt. A key elsewhere on the header line (the breadcrumb) is checked and blocks."""
    guard = StagesSecretsGuard()
    source = _source(1, CONFLUENCE)
    source.breadcrumb = f"Politikalar > {RANDOM_KEY}"
    content = _search(guard, [source])
    assert BLOCKED_TOOL_TEXT in content and RANDOM_KEY not in content


def test_tr3_249_other_tools_get_no_names():
    guard = StagesSecretsGuard()
    ctx, _ = _ctx(guard, [], knowledge_mode="tool")
    ctx.document_names = {CONFLUENCE}
    outcome = SimpleNamespace(
        text=f"[1] {CONFLUENCE} (x)\n{PLAIN}", truncated=False, is_error=False, error_code=None
    )

    async def call(name, arguments):
        return outcome

    ctx.tools = SimpleNamespace(call=call, schemas=lambda: [])
    state = _tool_state()
    state["pending_tool"] = {**state["pending_tool"], "name": "jira.search", "arguments": {}}
    out = run(tools(state, SimpleNamespace(context=ctx)))
    assert BLOCKED_TOOL_TEXT in out["messages"][-1]["content"]
    assert [names for stage, _, names in guard.calls if stage == "tool.post"] == [()]
