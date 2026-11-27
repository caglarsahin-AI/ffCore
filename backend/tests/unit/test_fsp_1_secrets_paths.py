"""fix/secrets-paths (BUG-246): the `secrets` rule took data-source document names
(`<source_key>/<folder>/<file>`) for API tokens. `_TOKEN` contains `/` but the plain-identifier
exemption split only at `-` and `_`, so the whole path was one high-entropy value and an enforce
egress policy blocked every answer built on a data source. `/` is now a segment boundary like
`-` and `_`; the entropy floor and the unverified-letter limit are unchanged, so random
segments joined by `/` are still caught.
"""

import asyncio

import pytest

from ffcore.guardrails.engine import EvalContext, evaluate
from ffcore.guardrails.masking import MemoryTokenStore
from ffcore.guardrails.rules import find_secrets
from ffcore.guardrails.schemas import PolicySpec, ResolvedPolicy, Rule
from ffcore.runtime.prompting import Source, user_message

PATHS = [
    "politika-klasoru/politikalar/seyahat.md",
    "ik-paylasim/politikalar/izin.md",
    "kalite/prosedurler/dezenfeksiyon-talimati.md",
]


@pytest.mark.parametrize("path", PATHS)
def test_fsp_1_document_paths_are_plain(path):
    assert not find_secrets(path), path
    assert not find_secrets(f"[1] {path} (updated 2026-11-20) politikalar\nmetin"), path


@pytest.mark.parametrize(
    "token",
    [
        "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",  # AWS secret key shape
        "aGVsbG8gd29ybGQgdGhpcyBpcyBh/+=dGVzdA==",  # base64 with / + =
        "temizlik/kemubcrdlsbq/hizmet",  # one random segment among words
        "QWERTYZXCV/PLMOKNIJBU/YHGTRFVBNM",  # random upper-case segments
        "xkqvbzrtwplm/hjgfdsnmcvbx",  # random lower-case segments
    ],
)
def test_fsp_1_slash_secrets_still_found(token):
    assert [f.category for f in find_secrets(f"anahtar {token} burada")] == ["API_TOKEN"], token


def _source(n, name):
    return Source(
        n=n,
        kb_key="kb",
        chunk_id=f"c{n}",
        document_id=f"d{n}",
        document_name=name,
        page=None,
        breadcrumb="Politikalar > İzin",
        text="Yıllık izin talepleri en az iki hafta önce yöneticiye iletilir.",
        updated_at_source="2026-11-20T00:00:00Z",
        rerank_score=None,
    )


def test_fsp_1_sources_message_allowed_at_enforce_egress():
    message = user_message(
        "Yıllık izin için ne zaman başvurmalıyım?",
        [_source(1, PATHS[1]), _source(2, PATHS[0])],
    )
    rule = Rule(type="secrets", action="block", stages=["egress"])
    policy = ResolvedPolicy(key="p", spec=PolicySpec(rules=[rule], mode="enforce"))
    ctx = EvalContext(
        egress_enabled=True, run_id="r1", project_id="p1", token_store=MemoryTokenStore()
    )
    decision = asyncio.run(evaluate(message, "egress", policy, ctx=ctx))
    assert decision.action == "allow", [(e.rule, e.status) for e in decision.events]
