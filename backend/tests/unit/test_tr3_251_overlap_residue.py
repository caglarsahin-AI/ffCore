"""triage-3 FOLLOWUP-251 (fix/247-assignment r1 NOTE-3): when a 0.9 PASSWORD finding overlaps a
0.8 API_TOKEN, `resolve_overlaps` dropped the whole token. A token that starts left of the
password keyword (`AbCdEfGhIjKl_pwd=Zx9qW3eR7tY8uI`) left its left part in no finding: `block`
still blocked, but `redact` and `mask` showed that part. The part of a losing secret outside the
winners is now a finding of its own (same category); `block` does not change, and a loser wholly
inside a winner adds nothing.
"""

import asyncio
import random
import string

from ffcore.guardrails import rules
from ffcore.guardrails.engine import EvalContext, evaluate
from ffcore.guardrails.masking import MemoryTokenStore
from ffcore.guardrails.rules import _secret_hits, find_api_tokens, find_secrets
from ffcore.guardrails.schemas import PolicySpec, ResolvedPolicy, Rule


def _runs(text, positions):
    """Contiguous runs of `positions` as substrings of `text`."""
    runs, start = [], None
    for i, pos in enumerate(positions):
        if start is None:
            start = pos
        if i + 1 == len(positions) or positions[i + 1] != pos + 1:
            runs.append(text[start : pos + 1])
            start = None
    return runs


EMBEDDED = "AbCdEfGhIjKl_pwd=Zx9qW3eR7tY8uI"
LEFT = "AbCdEfGhIjKl_pwd="


def _decide(text, action):
    rule = Rule(type="secrets", action=action, stages=["egress"])
    policy = ResolvedPolicy(key="p", spec=PolicySpec(rules=[rule], mode="enforce"))
    ctx = EvalContext(
        egress_enabled=True, run_id="r1", project_id="p1", token_store=MemoryTokenStore()
    )
    return asyncio.run(evaluate(text, "egress", policy, ctx=ctx))


def test_tr3_251_left_part_of_the_token_is_a_finding():
    found = find_secrets(f"x {EMBEDDED} y")
    spans = [(f.category, f.start, f.end) for f in found]
    assert spans == [
        ("API_TOKEN", 2, 2 + len(LEFT)),
        ("PASSWORD", 2 + len(LEFT), 2 + len(EMBEDDED)),
    ]


def test_tr3_251_redact_leaves_no_part_of_the_token():
    decision = _decide(f"config {EMBEDDED} end", "redact")
    assert decision.action == "redact"
    assert "AbCdEf" not in decision.text_out and "Zx9qW3" not in decision.text_out
    assert decision.text_out.startswith("config ") and decision.text_out.endswith(" end")


def test_tr3_251_block_is_unchanged():
    decision = _decide(f"config {EMBEDDED} end", "block")
    assert decision.action == "block" and decision.text_out == ""


def test_tr3_251_name_left_of_the_value_is_not_a_finding():
    """The token spans `DB_PASSWORD=<value>`; its outside part is the setting name, not a
    secret, and stays readable (r1 NOTE-3: the real assignment line was never the problem)."""
    found = find_secrets("DB_PASSWORD=Zx9qW3eR7tY8uIo2pL4kJ")
    assert [(f.category, f.value) for f in found] == [("PASSWORD", "Zx9qW3eR7tY8uIo2pL4kJ")]
    found = find_secrets("x POSTGRES_PASSWORD=Zx9qW3eR7tY8uIo2pL4kJ")
    assert [f.category for f in found] == ["PASSWORD"]
    found = find_secrets("x api_key_pwd=Zx9qW3eR7tY8uIo2pL4kJ")
    assert [f.category for f in found] == ["PASSWORD"]


def test_tr3_251_gate0_token_findings_unchanged():
    """Kapı 0 (`find_api_tokens`) has no password rule: the token is one finding as before."""
    found = find_api_tokens(EMBEDDED)
    assert [(f.category, f.start, f.end) for f in found] == [("API_TOKEN", 0, len(EMBEDDED))]


def test_tr3_251_every_raw_hit_character_stays_covered():
    """Property: every character of every raw secret hit lies in some returned finding, except
    parts that are only a name or a number once edge separators are dropped."""
    rnd = random.Random(251)
    alphabet = string.ascii_letters + string.digits + "_-/=+"
    words = ["password=", "_pwd=", "şifre: ", "token=", "api_key=", " ", "\n", "x"]
    for _ in range(3000):
        text = "".join(
            rnd.choice(words) if rnd.random() < 0.2 else rnd.choice(alphabet)
            for _ in range(rnd.randint(10, 90))
        )
        found = find_secrets(text)
        covered = {i for f in found for i in range(f.start, f.end)}
        for hit in _secret_hits(text, passwords=True):
            missing = sorted(set(range(hit.start, hit.end)) - covered)
            for part in _runs(text, missing):
                # Before the fix there is no `_is_inert`: every missing part counts.
                assert getattr(rules, "_is_inert", lambda _: False)(part), (text, hit, part)
        ordered = sorted((f.start, f.end) for f in found)
        assert all(a[1] <= b[0] for a, b in zip(ordered, ordered[1:], strict=False)), text
