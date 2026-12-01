"""fix/247-assignment (BUG-247): the password-keyword rule kept its separator (`:`, `=`, `is`)
optional, so Turkish prose ("Şifre sıfırlama talepleri…") and document names
(`password-reset-guide.md`) were PASSWORD findings, and an enforce egress policy blocked the
answer of a password-reset FAQ. Without a separator, a value made only of letter or digit parts
(at least one of letters) is prose or a name, not a password; with a separator it is always an
assignment. The keyword may follow `_` (`DB_PASSWORD=`, K-247-0002 V2 A) but not run on into
a longer name (`PASSWORD_MIN_LENGTH`, `password_hash`).
"""

import asyncio

import pytest

from ffcore.guardrails.engine import EvalContext, evaluate
from ffcore.guardrails.masking import MemoryTokenStore
from ffcore.guardrails.rules import find_api_tokens, find_secrets
from ffcore.guardrails.schemas import PolicySpec, ResolvedPolicy, Rule
from ffcore.knowledge import scope
from ffcore.runtime.prompting import Source, user_message

# tests/e2e/scenarios/test_18_ds_sources.py SSS: the sentence behind test_18_ds7's block.
SSS = "Şifre sıfırlama talepleri destek portalından açılır"


@pytest.mark.parametrize(
    "text",
    [
        SSS,
        "Şifre sıfırlama talepleri BT masasına iletilir.",
        "şifre yenileme ekranı",
        "password reset link",
        "password policy requires rotation",
        "Parola politikası gereği",
        "parola politikası",
        "Şifre değiştirme: Ayarlar",
        "şifre (sıfırlama) adımları",
        "password-reset-guide.md",
        "şifre-sıfırlama-talimatı.docx",
        "parola_politikasi.pdf",
        "password-2025-policy.pdf",
    ],
)
def test_f247_prose_and_names_are_not_passwords(text):
    assert not find_secrets(text), text


@pytest.mark.parametrize(
    "text",
    [
        "şifre: Abc12345!",
        "Geçici şifre: Bahar6531!",
        "password=Zx9qT2mK",
        "parola=xyz789",
        "şifre Abc12345!",
        "password hunter2",
        "password: hunter",
        "password island123",
        "password-Zx9qT2mK7vB4nR8wL1pY6sD3h.txt",
        'DB_PASSWORD="Zx9qT2mK"',
        "POSTGRES_PASSWORD: Zx9qT2mK",
        "export DB_PASSWORD=Zx9qT2mK",
        "postgres://app:Zx9qT2mK@db:5432/ffcore",
    ],
)
def test_f247_assignments_still_found(text):
    assert "PASSWORD" in [f.category for f in find_secrets(text)], text


@pytest.mark.parametrize(
    "text",
    [
        # r1 MAJOR-1 (K-247-0005 A): a word joined to a number is a common password, and a
        # value that opens with a quote is quoted, not prose; both were findings at b6e9ba94.
        "password Summer.2024",
        "parola Ankara-2025",
        "şifrem Kedi-123",
        "password Galatasaray_1905",
        "şifre Çağlar.1990",
        "parolam istanbul.34",
        "Wi-Fi şifresi Summer.2024",
        'password "letmein!"',
        "password 'Sunshine'",
    ],
)
def test_f247_r2_word_and_number_or_quoted_is_a_password(text):
    assert "PASSWORD" in [f.category for f in find_secrets(text)], text


@pytest.mark.parametrize(
    "text",
    [
        # r2 MINOR-1 (K-247-0008 A): words and a number after a space are a passphrase; only a
        # name joined to the keyword (`password-2025-policy.pdf`) may carry a number.
        "password Blue-Horse-42",
        "şifre Mavi.At.1923",
        "parola Ankara-2025-plan",
        "password 1905_Galatasaray_SK",
    ],
)
def test_f247_r3_words_and_number_after_a_space_is_a_password(text):
    assert "PASSWORD" in [f.category for f in find_secrets(text)], text


@pytest.mark.parametrize(
    "text",
    [
        "pwd /home/user/projects",
        "cd $(pwd)/build",
        "password-2025-policy.pdf",
        "şifre-2026-yenileme-talimatı.docx",
        # Letters only stays prose whether joined or after a space (the known `hunter` limit).
        "password correct-horse-battery-staple",
    ],
)
def test_f247_r2_paths_and_named_numbers_stay_plain(text):
    assert "PASSWORD" not in [f.category for f in find_secrets(text)], text


@pytest.mark.parametrize(
    "text",
    [
        "PASSWORD_MIN_LENGTH=12",
        # An API_TOKEN by entropy before this change too (the `_TOKEN` rule); no PASSWORD.
        "DB_PASSWORD_FILE=/run/secrets/db",
        "password_hash",
        "reset_password_url",
    ],
)
def test_f247_keyword_inside_a_longer_name_is_not_a_password(text):
    assert "PASSWORD" not in [f.category for f in find_secrets(text)], text


# find_api_tokens (Kapı 0's check) at b6e9ba94: the password rule never runs in it.
API_TOKENS_BEFORE = [
    ("password-Zx9qT2mK7vB4nR8wL1pY6sD3h.txt", [(0, 34)]),
    ("pwd-Zx9qT2mK7vB4nR8wL1pY6sD3h.md", [(0, 29)]),
    ("Şifre-Zx9qT2mK7vB4nR8wL1pY6sD3h.docx", [(1, 31)]),
    ("password Zx9qT2mK7vB4nR8wL1pY6sD3h.txt", [(9, 34)]),
    ("it/password-policy/Zx9qT2mK7vB4nR8wL1pY6sD3h.md", [(0, 44)]),
    # FOLLOWUP-253 (triage-3): a `*_FILE` setting's absolute path is a path, no longer a token.
    ("DB_PASSWORD_FILE=/run/secrets/db", []),
    ("export DB_PASSWORD=Zx9qT2mK", []),
    ("şifre: Abc12345!", []),
    (SSS, []),
    ("password-reset-guide.md", []),
]


@pytest.mark.parametrize(("text", "spans"), API_TOKENS_BEFORE)
def test_f247_api_tokens_and_gate0_unchanged(text, spans):
    found = find_api_tokens(text)
    assert [(f.category, f.start, f.end) for f in found] == [("API_TOKEN", *s) for s in spans]
    expected = ("skipped", "name_secret") if spans else ("ok", None)
    if "/" not in text and " " not in text:  # a base name, as Kapı 0 sees it
        assert scope.gate0_upload(text, 100) == expected, text


def test_f247_sss_sentence_allowed_at_enforce_egress():
    source = Source(
        n=1,
        kb_key="kb",
        chunk_id="c1",
        document_id="d1",
        document_name="destek/sss.md",
        page=None,
        breadcrumb="Destek > SSS",
        text=f"{SSS}. Şifre yenileme ekranı Ayarlar menüsündedir.",
        updated_at_source="2026-11-20T00:00:00Z",
        rerank_score=None,
    )
    message = user_message("Şifremi nasıl sıfırlarım?", [source])
    rule = Rule(type="secrets", action="block", stages=["egress"])
    policy = ResolvedPolicy(key="p", spec=PolicySpec(rules=[rule], mode="enforce"))
    ctx = EvalContext(
        egress_enabled=True, run_id="r1", project_id="p1", token_store=MemoryTokenStore()
    )
    decision = asyncio.run(evaluate(message, "egress", policy, ctx=ctx))
    assert decision.action == "allow", [(e.rule, e.status) for e in decision.events]
