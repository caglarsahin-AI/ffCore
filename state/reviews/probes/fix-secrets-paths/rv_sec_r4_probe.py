"""fix/secrets-paths r4 reviewer probe (inceleyici-d9b). Not part of the branch.

R1 resume: a run that waits (approval / ask_user) or continues after a crash gets a new
   RunContext (document_names and egress_cache empty); the model node re-checks every message
   in state with the real engine. Does the SOURCES message / search tool result still pass?
R2 cache: block not cached; names only grow; a chunk equal to a cached message text.
R3 malicious chunk lines `[k] <name>`; crossing findings; chunk check itself (names=()).
R4 PII still sees the name; tool.post sees the search result without names.
Run from backend/: python -I rv_sec_r4_probe.py
"""

import asyncio
import sys
from types import SimpleNamespace

sys.path.insert(0, ".")

from ffcore.guardrails.engine import EvalContext, _name_spans, evaluate  # noqa: E402
from ffcore.guardrails.masking import MemoryTokenStore  # noqa: E402
from ffcore.guardrails.rules import find_secrets  # noqa: E402
from ffcore.guardrails.schemas import PolicySpec, ResolvedPolicy, Rule  # noqa: E402
from ffcore.runtime.graph import (  # noqa: E402
    SEARCH_TOOL,
    _egress_messages,
    _egress_sources,
    _egress_text,
    _tool_result_text,
)
from ffcore.runtime.prompting import Source, user_message  # noqa: E402
from ffcore.runtime.state import GuardResult, StopRun  # noqa: E402

CONF = "confluence/DEMO/2001/2001.md"
ARCH = "confluence/ENG/12345678/architecture-overview.md"
KEY = "AKIAIOSFODNN7EXAMPLE"
PLAIN = "Yillik izin iki hafta once bildirilir."


def policy(stages=("egress",)):
    rule = Rule(type="secrets", action="block", stages=list(stages))
    return ResolvedPolicy(key="p", spec=PolicySpec(rules=[rule], mode="enforce"))


class Guard:
    """Real engine, as EngineGuard passes it (stage, text, document_names)."""

    def __init__(self, pol):
        self.pol, self.store, self.calls = pol, MemoryTokenStore(), []

    async def check(self, stage, text, *, tool=None, document_names=()):
        self.calls.append((stage, tuple(document_names)))
        ctx = EvalContext(
            egress_enabled=True, run_id="r1", project_id="p1", token_store=self.store,
            document_names=tuple(document_names),
        )
        d = await evaluate(text, stage, self.pol, ctx=ctx)
        return GuardResult(d.action, d.text_out, None, None, 0)


def src(n, name, text=PLAIN):
    return Source(
        n=n, kb_key="kb", chunk_id=f"c{n}", document_id=f"d{n}", document_name=name, page=None,
        breadcrumb="Notlar", text=text, updated_at_source="2026-11-20T00:00:00Z",
        rerank_score=None,
    )


def ctx_new(guard):
    return SimpleNamespace(guard=guard, egress_cache={}, document_names=set())


async def outcome(coro):
    try:
        await coro
        return "allow"
    except StopRun as exc:
        return f"StopRun({exc.code})"


async def main():
    g = Guard(policy())
    print("== R1 resume (new RunContext, same state messages)")
    # first execution: retrieve -> guard_in
    c1 = ctx_new(g)
    kept, _, _ = await _egress_sources(c1, [src(1, CONF), src(2, ARCH)])
    user = await _egress_text(c1, user_message("Izin kurali?", kept))
    messages = [{"role": "system", "content": "Kurallar."}, {"role": "user", "content": user}]
    print("first execution, model node   :", await outcome(_egress_messages(c1, messages)))
    c2 = ctx_new(g)
    print("resumed execution, model node :", await outcome(_egress_messages(c2, messages)),
          "names=", sorted(c2.document_names))
    # search tool path
    c3 = ctx_new(g)
    hits, _, _ = await _egress_sources(c3, [src(1, CONF)])
    body = "\n\n".join(f"[{s.n}] {s.document_name} ({s.breadcrumb})\n{s.text}" for s in hits)
    tool_msg = [
        {"role": "system", "content": "Kurallar."},
        {"role": "user", "content": "Izin kurali?"},
        {"role": "tool", "tool_call_id": "t1", "content": _tool_result_text(SEARCH_TOOL, body)},
    ]
    print("search tool, same execution   :", await outcome(_egress_messages(c3, tool_msg)),
          "names=", sorted(c3.document_names))
    print("search tool, resumed          :", await outcome(_egress_messages(ctx_new(g), tool_msg)))

    print("== R2 cache")
    c4 = ctx_new(g)
    t = f"SOURCES\n[1] {CONF} (updated 2026-11-20) Notlar\n{PLAIN}"
    print("names={} :", await outcome(_egress_text(c4, t)), "cached=", len(c4.egress_cache))
    c4.document_names.add(CONF)
    print("names={CONF}:", await outcome(_egress_text(c4, t)), "cached=", len(c4.egress_cache))
    # a later chunk whose text equals the cached message text: cache hit, no own check
    g.calls.clear()
    kept, blocked, _ = await _egress_sources(c4, [src(9, "other.md", text=t)])
    print("chunk == cached message text  : kept=", len(kept), "guard calls=", g.calls)
    print("same chunk, fresh context     :",
          len((await _egress_sources(ctx_new(g), [src(9, "other.md", text=t)]))[0]), "kept")

    print("== R3 chunk lines")
    names = (CONF,)
    for label, text in [
        ("own line [7] <name>", f"[7] {CONF}"),
        ("[7] <name><key>", f"[7] {CONF}{KEY}"),
        ("[7] <name> <key>", f"[7] {CONF} {KEY}"),
        ("[7] <name>/<key>", f"[7] {CONF}/{KEY}"),
        ("[7]  <name> (two spaces)", f"[7]  {CONF}"),
        ("  [7] <name> (indented)", f"  [7] {CONF}"),
    ]:
        spans = _name_spans(text, names)
        found = [(f.category, text[f.start:f.end]) for f in find_secrets(text)]
        ctx = EvalContext(egress_enabled=True, run_id="r", project_id="p",
                          token_store=MemoryTokenStore(), document_names=names)
        d = await evaluate(text, "egress", policy(), ctx=ctx)
        print(f"{label:28} spans={spans} find_secrets={found} egress={d.action}")
    chunk_checked = await _egress_sources(ctx_new(g), [src(3, "x.md", text=f"[1] {CONF}\n{PLAIN}")])
    print("chunk carrying `[1] <name>`, chunk check names=(): kept=", len(chunk_checked[0]))

    print("== R4 other rules and tool.post")
    email_name = "confluence/HR/ali.veli@example.com/notes.md"
    pii = ResolvedPolicy(key="p", spec=PolicySpec(rules=[
        Rule(type="secrets", action="block", stages=["egress"]),
        Rule(type="pii", action="redact", stages=["egress"], pii_policy_key="builtin"),
    ], mode="enforce"))
    ctx = EvalContext(egress_enabled=True, run_id="r", project_id="p",
                      token_store=MemoryTokenStore(), document_names=(email_name,))
    try:
        d = await evaluate(f"SOURCES\n[1] {email_name} (updated x)\n{PLAIN}", "egress", pii, ctx=ctx)
        print("pii on name:", d.action, [e.rule for e in d.events if e.findings])
    except Exception as exc:  # pii policy key may need DB; report, do not hide
        print("pii on name: not runnable here:", type(exc).__name__, str(exc)[:120])
    tp = Guard(policy(stages=("tool.post", "egress")))
    r = await tp.check("tool.post", body, tool=SEARCH_TOOL)
    print("secrets enforced at tool.post, search result:", r.action)


asyncio.run(main())
