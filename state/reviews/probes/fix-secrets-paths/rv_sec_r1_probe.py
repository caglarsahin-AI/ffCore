"""fix/secrets-paths r1 reviewer probe (inceleyici-d9b). Not part of the branch.

P1  PASSWORD (0.9) over API_TOKEN (0.8) in resolve_overlaps: does a secret-carrying name pass
    Kapı 0 (`scope.gate0_upload`)? Shows the raw (pre-overlap) API_TOKEN hit next to it.
P2  `/` as a segment boundary: false-negative delta on random slash-bearing tokens (old
    `[-_]` vs new `[-_/]`), seed 246.
P3  The same name in a SOURCES block at egress: enforce and monitor decisions.
Run from backend/: python -I rv_sec_r1_probe.py  (sys.path set below).
"""

import asyncio
import random
import re
import string
import sys

sys.path.insert(0, ".")

from ffcore.guardrails import rules  # noqa: E402
from ffcore.guardrails.engine import EvalContext, evaluate  # noqa: E402
from ffcore.guardrails.masking import MemoryTokenStore  # noqa: E402
from ffcore.guardrails.schemas import PolicySpec, ResolvedPolicy, Rule  # noqa: E402
from ffcore.knowledge import scope  # noqa: E402
from ffcore.runtime.prompting import Source, user_message  # noqa: E402
from ffcore.sources import gate0  # noqa: E402

TOK = "Zx9qT2mK7vB4nR8wL1pY6sD3h"


def raw_api(name):
    """API_TOKEN hits before resolve_overlaps (find_secrets with the overlap step bypassed)."""
    orig = rules.resolve_overlaps
    rules.resolve_overlaps = lambda hits: list(hits)
    try:
        return [f.category for f in rules.find_secrets(name)]
    finally:
        rules.resolve_overlaps = orig


print("== P1 Kapi 0 with a password keyword before a secret")
P1 = [
    f"anahtar-{TOK}.txt",  # control (test K4)
    f"password-{TOK}.txt",
    f"password_{TOK}.pdf",
    f"pwd-{TOK}.md",
    f"Şifre-{TOK}.docx",
    f"parola_{TOK}.txt",
    f"password {TOK}.txt",
    f"it/password-policy/{TOK}.md",
    f"password-reset/wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY.md",
    f"password-AKIAIOSFODNN7EXAMPLE.txt",  # vendor 0.95 beats 0.9
    f"password-ghp_A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8.txt",
    f"passwordx{TOK}.txt",  # no word boundary: no assignment
]
for name in P1:
    resolved = [(f.category, round(f.score, 2)) for f in rules.find_secrets(name)]
    print(
        f"{name!r:70} gate0_upload={scope.gate0_upload(name, 100)} "
        f"decide={gate0.decide(name, 100, None, min_date=None)} resolved={resolved} "
        f"raw={raw_api(name)}"
    )

print("== P2 false negatives of / as a segment boundary (seed 246)")
rnd = random.Random(246)
B64 = string.ascii_letters + string.digits + "+/"


def found(value, segments):
    orig = rules._SEGMENTS
    rules._SEGMENTS = re.compile(segments)
    try:
        return any(f.category == "API_TOKEN" for f in rules.find_secrets(f"x {value} y"))
    finally:
        rules._SEGMENTS = orig


def shapes():
    yield "base64-40", lambda: "".join(rnd.choice(B64) for _ in range(40))
    yield "aws-secret-40", lambda: "".join(rnd.choice(B64) for _ in range(40))
    yield "b64-with-3-slashes", lambda: "/".join(
        "".join(rnd.choice(string.ascii_letters + string.digits) for _ in range(10))
        for _ in range(4)
    )
    yield "lower-random/3", lambda: "/".join(
        "".join(rnd.choice(string.ascii_lowercase) for _ in range(9)) for _ in range(3)
    )
    yield "pronounceable/3", lambda: "/".join(
        "".join(rnd.choice("bcdfgklmnprstvz") + rnd.choice("aeiou") for _ in range(4))
        for _ in range(3)
    )
    yield "lower+digit/3", lambda: "/".join(
        "".join(rnd.choice(string.ascii_lowercase + string.digits) for _ in range(9))
        for _ in range(3)
    )


N = 2000
for label, gen in shapes():
    values = [gen() for _ in range(N)]
    old = sum(found(v, r"[-_]") for v in values)
    new = sum(found(v, r"[-_/]") for v in values)
    lost = [v for v in values if found(v, r"[-_]") and not found(v, r"[-_/]")]
    print(f"{label:20} n={N} old={old} new={new} lost={len(lost)} sample={lost[:3]}")


print("== P3 egress with the P1 name in a SOURCES block")


def src(name):
    return Source(
        n=1,
        kb_key="kb",
        chunk_id="c1",
        document_id="d1",
        document_name=name,
        page=None,
        breadcrumb="IT",
        text="Yillik izin iki hafta once bildirilir.",
        updated_at_source="2026-11-20T00:00:00Z",
        rerank_score=None,
    )


for mode in ("enforce", "monitor"):
    for name in (f"password-{TOK}.txt", "password-reset-guide.md", "ik-paylasim/politikalar/izin.md"):
        msg = user_message("Soru?", [src(name)])
        policy = ResolvedPolicy(
            key="p",
            spec=PolicySpec(
                rules=[Rule(type="secrets", action="block", stages=["egress"])], mode=mode
            ),
        )
        ctx = EvalContext(
            egress_enabled=True, run_id="r1", project_id="p1", token_store=MemoryTokenStore()
        )
        d = asyncio.run(evaluate(msg, "egress", policy, ctx=ctx))
        print(f"{mode:8} {name!r:45} action={d.action} events={[(e.rule, e.status, getattr(e, 'detail', None)) for e in d.events]}")
