"""fix/secrets-paths r5 reviewer probe (inceleyici-d9b). Not part of the branch.

R1 (r4 probe) again on r5: a fresh context per attempt; the model node restores the names from
   the checkpointed state["sources"] (`_restore_document_names`) before `_egress_messages`.
R1b without the restore (r4 behaviour) for contrast.
R5 blocked source: its name is not in state["sources"], so not exempt on resume.
Run from backend/: python -I rv_sec_r5_probe.py
"""

import asyncio
import sys
from types import SimpleNamespace

sys.path.insert(0, ".")

from ffcore.guardrails.engine import EvalContext, evaluate  # noqa: E402
from ffcore.guardrails.masking import MemoryTokenStore  # noqa: E402
from ffcore.guardrails.schemas import PolicySpec, ResolvedPolicy, Rule  # noqa: E402
from ffcore.runtime.graph import (  # noqa: E402
    SEARCH_TOOL,
    _egress_messages,
    _egress_sources,
    _egress_text,
    _restore_document_names,
    _source_payload,
    _tool_result_text,
)
from ffcore.runtime.prompting import Source, user_message  # noqa: E402
from ffcore.runtime.state import GuardResult, StopRun  # noqa: E402

CONF = "confluence/DEMO/2001/2001.md"
ARCH = "confluence/ENG/12345678/architecture-overview.md"
KEY = "AKIAIOSFODNN7EXAMPLE"
PLAIN = "Yillik izin iki hafta once bildirilir."


class Guard:
    def __init__(self):
        rule = Rule(type="secrets", action="block", stages=["egress"])
        self.pol = ResolvedPolicy(key="p", spec=PolicySpec(rules=[rule], mode="enforce"))
        self.store = MemoryTokenStore()

    async def check(self, stage, text, *, tool=None, document_names=()):
        ctx = EvalContext(egress_enabled=True, run_id="r1", project_id="p1",
                          token_store=self.store, document_names=tuple(document_names))
        d = await evaluate(text, stage, self.pol, ctx=ctx)
        return GuardResult(d.action, d.text_out, None, None, 0)


def src(n, name, text=PLAIN):
    return Source(n=n, kb_key="kb", chunk_id=f"c{n}", document_id=f"d{n}", document_name=name,
                  page=None, breadcrumb="Notlar", text=text,
                  updated_at_source="2026-11-20T00:00:00Z", rerank_score=None)


def fresh(g):
    return SimpleNamespace(guard=g, egress_cache={}, document_names=set())


async def outcome(coro):
    try:
        await coro
        return "allow"
    except StopRun as exc:
        return f"StopRun({exc.code})"


async def resumed(g, state, restore=True):
    c = fresh(g)
    if restore:
        _restore_document_names(c, state)
    return await outcome(_egress_messages(c, state["messages"])), sorted(c.document_names)


async def main():
    g = Guard()
    print("== R1 always-path, resume")
    c1 = fresh(g)
    kept, blocked, _ = await _egress_sources(c1, [src(1, CONF), src(2, ARCH)])
    user = await _egress_text(c1, user_message("Izin kurali?", kept))
    state = {"messages": [{"role": "system", "content": "Kurallar."},
                          {"role": "user", "content": user}],
             "sources": _source_payload(kept)}
    print("first execution         :", await outcome(_egress_messages(c1, state["messages"])))
    print("resumed, r5 restore     :", *await resumed(g, state))
    print("resumed, no restore (r4):", *await resumed(g, state, restore=False))

    print("== R1 search tool, resume")
    c3 = fresh(g)
    hits, _, _ = await _egress_sources(c3, [src(1, CONF)])
    body = "\n\n".join(f"[{s.n}] {s.document_name} ({s.breadcrumb})\n{s.text}" for s in hits)
    st = {"messages": [{"role": "user", "content": "Izin kurali?"},
                       {"role": "tool", "tool_call_id": "t1",
                        "content": _tool_result_text(SEARCH_TOOL, body)}],
          "sources": [*_source_payload(hits)]}
    print("resumed, r5 restore     :", *await resumed(g, st))
    print("resumed, no restore (r4):", *await resumed(g, st, restore=False))

    print("== R5 blocked source not exempt on resume")
    c5 = fresh(g)
    kept, blocked, _ = await _egress_sources(c5, [src(1, CONF, text=f"Erisim {KEY} burada."),
                                                  src(2, ARCH)])
    print("kept:", [s.document_name for s in kept], "blocked:", [b["document_name"] for b in blocked])
    payload = _source_payload(kept)
    # a header for the blocked name (e.g. carried in another message) stays a finding on resume
    st5 = {"messages": [{"role": "user", "content": f"SOURCES\n[1] {CONF} (updated x)\n{PLAIN}"}],
           "sources": payload}
    print("blocked name on resume  :", *await resumed(g, st5))
    st6 = {"messages": [{"role": "user", "content": user_message("Soru?", kept)}],
           "sources": payload}
    print("kept-only SOURCES resume:", *await resumed(g, st6))
    print("key in kept chunk resume:", *await resumed(g, {
        "messages": [{"role": "user", "content": f"SOURCES\n[2] {ARCH} (updated x)\n{KEY}"}],
        "sources": payload}))


asyncio.run(main())
