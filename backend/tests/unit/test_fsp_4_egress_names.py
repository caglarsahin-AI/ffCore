"""fix/secrets-paths r4 (BUG-246 egress part; user decision A, K-SEC-0015, plan K-SEC-0016):
egress `secrets` does not count a finding that lies inside a document name where the name heads
its source (`[n] <name>` at a line start: the SOURCES block and the search tool result). Kapı 0
checked the name's file part for API tokens before the document entered the knowledge base.

Nothing is cut from the text: the model still sees the name, only the `secrets` finding inside
its span is not counted. A finding that crosses the span counts (fail-closed). The chunk text,
the question and the model's own text are checked in full; PII rules still see the name. The
names come only from sources that passed egress in this run (`RunContext.document_names`).
"""

import asyncio
from types import SimpleNamespace

import pytest

from ffcore.guardrails.engine import EvalContext, evaluate
from ffcore.guardrails.masking import MemoryTokenStore
from ffcore.guardrails.rules import find_secrets
from ffcore.guardrails.schemas import PiiPolicySpec, PolicySpec, ResolvedPolicy, Rule
from ffcore.runtime.graph import guard_in, model, retrieve, tools
from ffcore.runtime.prompting import Source, user_message
from ffcore.runtime.state import GuardResult, StopRun
from tests.unit.test_08t_source_egress import BLOB, _ctx, _state, _tool_state
from tests.unit.test_134_egress_all_messages import MaskingGuard

run = asyncio.run
CONFLUENCE = "confluence/DEMO/2001/2001.md"
ARCHITECTURE = "confluence/ENG/12345678/architecture-overview.md"
FOLDER_SECRET = "keys/Zx9qT4mN8vB2kL7pR3wY6hJ1/notes.md"
AWS_KEY = "AKIAIOSFODNN7EXAMPLE"
RANDOM_KEY = "Zx9qT2mK7vB4nR8wL1pY6sD3hQ5"
PLAIN = "Yıllık izin talepleri en az iki hafta önce yöneticiye iletilir."
QUESTION = "Yıllık izin için ne zaman başvurmalıyım?"


def _source(n, name, text=PLAIN):
    return Source(
        n=n,
        kb_key="kb",
        chunk_id=f"c{n}",
        document_id=f"d{n}",
        document_name=name,
        page=None,
        breadcrumb="Politikalar > İzin",
        text=text,
        updated_at_source="2026-11-20T00:00:00Z",
        rerank_score=None,
    )


def _secrets_policy():
    rule = Rule(type="secrets", action="block", stages=["egress"])
    return ResolvedPolicy(key="p", spec=PolicySpec(rules=[rule], mode="enforce"))


def _egress(text, names, policy=None):
    ctx = EvalContext(
        egress_enabled=True,
        run_id="r1",
        project_id="p1",
        token_store=MemoryTokenStore(),
        document_names=tuple(names),
    )
    return run(evaluate(text, "egress", policy or _secrets_policy(), ctx=ctx))


def test_fsp_4_connector_names_allowed_at_enforce_egress():
    message = user_message(QUESTION, [_source(1, CONFLUENCE), _source(2, ARCHITECTURE)])
    decision = _egress(message, [CONFLUENCE, ARCHITECTURE])
    assert decision.action == "allow", [e.findings for e in decision.events]
    assert decision.text_out == message  # nothing cut


def test_fsp_4_without_names_the_old_finding_stays():
    message = user_message(QUESTION, [_source(1, CONFLUENCE)])
    assert _egress(message, []).action == "block"


@pytest.mark.parametrize("key", [AWS_KEY, RANDOM_KEY])
def test_fsp_4_key_in_chunk_text_still_blocks(key):
    sources = [_source(1, CONFLUENCE, f"Erişim anahtarı {key} burada."), _source(2, ARCHITECTURE)]
    message = user_message(QUESTION, sources)
    assert _egress(message, [CONFLUENCE, ARCHITECTURE]).action == "block", key


def test_fsp_4_name_outside_the_header_is_checked():
    in_question = user_message(f"{CONFLUENCE} ne diyor?", [_source(1, CONFLUENCE)])
    assert _egress(in_question, [CONFLUENCE]).action == "block"
    mid_chunk = user_message(QUESTION, [_source(1, CONFLUENCE, f"Bkz. {CONFLUENCE} sayfası.")])
    assert _egress(mid_chunk, [CONFLUENCE]).action == "block"


def test_fsp_4_finding_crossing_the_name_counts():
    name = "notes-----BEGIN"
    text = f"[1] {name} PRIVATE KEY-----\n{PLAIN}"
    assert _egress(text, [name]).action == "block"


def test_fsp_4_folder_secret_in_name_is_a_known_limit():
    # K-SEC-0010 / K-SEC-0015: Kapı 0 judged the file name; a key in a folder passes both.
    message = user_message(QUESTION, [_source(1, FOLDER_SECRET)])
    assert _egress(message, []).action == "block"
    assert _egress(message, [FOLDER_SECRET]).action == "allow"


def test_fsp_4_search_tool_header_allowed():
    text = f"[3] {CONFLUENCE} (Politikalar > İzin)\n{PLAIN}"
    assert _egress(text, [CONFLUENCE]).action == "allow"
    assert _egress(text, []).action == "block"


def test_fsp_4_pii_still_sees_the_name():
    name = "ik/ali.veli@example.com/izin.md"
    pii = PiiPolicySpec.model_validate(
        {"engine": "regex", "default_action": "tokenize", "categories": {"EMAIL_ADDRESS": {}}}
    )
    spec = PolicySpec.model_validate(
        {
            "mode": "enforce",
            "rules": [
                {"type": "pii", "action": "tokenize", "pii_policy_key": "p", "stages": ["egress"]}
            ],
        }
    )
    policy = ResolvedPolicy(key="t", spec=spec, pii_policies={"p": pii}, builtin=False)
    message = user_message(QUESTION, [_source(1, name)])
    decision = _egress(message, [name], policy)
    assert "ali.veli@example.com" not in decision.text_out


def test_fsp_4_find_secrets_unchanged():
    # rules.py is untouched: the header finding is still there for every other caller.
    message = user_message(QUESTION, [_source(1, CONFLUENCE)])
    assert [f.category for f in find_secrets(message)] == ["API_TOKEN"]


class NamesGuard(MaskingGuard):
    """Records the names each egress check was given."""

    def __init__(self, block_word=None):
        super().__init__(block_word=block_word)
        self.names = []

    async def check(self, stage, text, *, tool=None, document_names=()):
        if stage == "egress":
            self.names.append((text, tuple(document_names)))
        return await super().check(stage, text, tool=tool)


def test_fsp_4_only_sources_that_passed_egress_fill_the_names():
    guard = NamesGuard(block_word=BLOB)
    ctx, _ = _ctx(guard, [BLOB, "Fesih süresi otuz gündür."])
    state = _state()
    update = run(retrieve(state, SimpleNamespace(context=ctx)))
    assert ctx.document_names == {"doc-2"}  # doc-1 was blocked at egress
    state.update(update)
    run(guard_in(state, SimpleNamespace(context=ctx)))
    text, names = guard.names[-1]
    assert text.startswith("SOURCES") and names == ("doc-2",)
    # Each chunk alone is checked without names (its text is never exempt).
    assert all(n == () for t, n in guard.names[:-1])


def test_fsp_4_search_tool_fills_names_from_passed_hits_only():
    guard = NamesGuard(block_word=BLOB)
    ctx, _ = _ctx(guard, [BLOB, "Fesih süresi otuz gündür."], knowledge_mode="tool")
    run(tools(_tool_state(), SimpleNamespace(context=ctx)))
    assert ctx.document_names == {"doc-2"}


# r5 (r4 review MAJOR-1): a run that resumes (after an approval, ask_user or a crash) gets a
# fresh RunContext; the names come back from the checkpointed `state["sources"]`, which holds
# only the sources that passed egress (retrieve keeps `kept`, the search tool appends its kept
# hits; a blocked chunk is named only in the `sources` event's `blocked`).


class EngineSecretsGuard:
    """The real engine with an enforce egress `secrets` rule, as EngineGuard calls it."""

    def __init__(self):
        self.names = []

    async def check(self, stage, text, *, tool=None, document_names=()):
        if stage != "egress":
            return GuardResult("allow", text, None, None, 0)
        self.names.append(tuple(document_names))
        ctx = EvalContext(
            egress_enabled=True,
            run_id="r1",
            project_id="p1",
            token_store=MemoryTokenStore(),
            document_names=tuple(document_names),
        )
        decision = await evaluate(text, "egress", _secrets_policy(), ctx=ctx)
        return GuardResult(decision.action, decision.text_out, decision.message, "ref", 1)


def _fresh(guard):
    ctx, rec = _ctx(guard, [])
    assert ctx.document_names == set()
    return ctx, rec


def _resumed_state(messages, sources):
    return _state() | {"messages": messages, "sources": [s.public() for s in sources]}


SOURCES = [_source(1, CONFLUENCE), _source(2, ARCHITECTURE)]
USER = {"role": "user", "content": user_message(QUESTION, SOURCES)}
SYSTEM = {"role": "system", "content": "You answer from the sources."}


def test_fsp_4_resumed_model_call_allows_sources_message():
    # After an approval or ask_user the model node runs first on a fresh context.
    ctx, rec = _fresh(EngineSecretsGuard())
    run(model(_resumed_state([SYSTEM, USER], SOURCES), SimpleNamespace(context=ctx)))
    assert rec.sent and ctx.document_names == {CONFLUENCE, ARCHITECTURE}


def test_fsp_4_resumed_model_call_allows_search_result():
    hits = [_source(3, CONFLUENCE)]
    function = {"name": "search_documents", "arguments": "{}"}
    calls = [{"id": "t1", "type": "function", "function": function}]
    result = f"[3] {CONFLUENCE} (Politikalar > İzin)\n{PLAIN}"
    messages = [
        SYSTEM,
        {"role": "user", "content": QUESTION},
        {"role": "assistant", "content": "", "tool_calls": calls},
        {"role": "tool", "tool_call_id": "t1", "content": result},
    ]
    ctx, rec = _fresh(EngineSecretsGuard())
    run(model(_resumed_state(messages, hits), SimpleNamespace(context=ctx)))
    assert rec.sent


def test_fsp_4_guard_in_after_crash_allows():
    # A crash between retrieve and guard_in: guard_in resumes on a fresh context.
    ctx, _ = _fresh(EngineSecretsGuard())
    state = _state() | {
        "question": QUESTION,
        "sources": [s.public() | {"text": s.text} for s in SOURCES],
    }
    update = run(guard_in(state, SimpleNamespace(context=ctx)))
    assert update["messages"][-1]["content"].startswith("SOURCES")


def test_fsp_4_resumed_name_not_in_state_is_not_exempt():
    # A header whose name is not among the state's sources (a blocked chunk never is) stays a
    # finding on resume.
    ctx, rec = _fresh(EngineSecretsGuard())
    with pytest.raises(StopRun) as raised:
        run(model(_resumed_state([SYSTEM, USER], SOURCES[1:]), SimpleNamespace(context=ctx)))
    assert raised.value.code == "guardrail_block" and rec.sent == []
