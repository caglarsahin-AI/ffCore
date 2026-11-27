"""fix/secrets-paths (BUG-246, user decision 27 November 2026): Kapı 0 checks the document name
for secrets, so a name that carries a key never enters the knowledge base (and never reaches
egress as a SOURCES header). The skip is recorded as `name_secret`; the value is not.

Only API_TOKEN findings count at Kapı 0 (K-SEC-0002, V2 A): the password-keyword rule takes
legitimate names such as `password-reset-guide.md` for assignments, and a permanent ingest
refusal of such a document would be a wrong refusal. A token after a password keyword still
counts (r1 MAJOR-1): the API token detectors run without the password rule, so its overlap does
not hide them. Egress still checks the name with every category.
"""

from datetime import datetime

import pytest

from ffcore.guardrails.rules import find_secrets
from ffcore.knowledge import scope
from ffcore.sources import gate0

SECRET_NAMES = [
    "anahtar-Zx9qT2mK7vB4nR8wL1pY6sD3h.txt",
    # r3: the key split by `/` into folders moved to test_fsp_3 (a folder secret, egress's).
    "ghp_A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8.pdf",
    "anahtar-Zx9qT2mK7vB4nR8wL1pY6sD3h.exe",  # the name is checked before the format
    # r1 MAJOR-1: a password keyword before the key; its PASSWORD finding (0.9) won the overlap
    # over the API_TOKEN (0.8), and the name passed.
    "password-Zx9qT2mK7vB4nR8wL1pY6sD3h.txt",
    "pwd-Zx9qT2mK7vB4nR8wL1pY6sD3h.md",
    "Şifre-Zx9qT2mK7vB4nR8wL1pY6sD3h.docx",
    "password Zx9qT2mK7vB4nR8wL1pY6sD3h.txt",
    "it/password-policy/Zx9qT2mK7vB4nR8wL1pY6sD3h.md",
]


@pytest.mark.parametrize("name", SECRET_NAMES)
def test_fsp_2_gate0_name_secret(name):
    assert scope.gate0_upload(name, 100) == ("skipped", "name_secret"), name


@pytest.mark.parametrize(
    "name",
    [
        "ik-paylasim/politikalar/izin.md",
        "SZL-2025-003_temizlik-hizmet.txt",
        "password-reset-guide.md",
        "şifre-sıfırlama-talimatı.docx",
        "parola_politikasi.pdf",
    ],
)
def test_fsp_2_gate0_plain_names_pass(name):
    assert scope.gate0_upload(name, 100) == ("ok", None), name


def test_fsp_2_gate0_other_reasons_unchanged():
    assert scope.gate0_upload("rapor.exe", 100) == ("skipped", "binary")
    assert scope.gate0_upload("notlar.txt", 50 * 1024 * 1024) == ("skipped", "too_large")


@pytest.mark.parametrize("name", SECRET_NAMES[3:])
def test_fsp_2_egress_findings_unchanged(name):
    # Kapı 0 reads API tokens without the password-keyword rule; find_secrets (every stage and
    # egress) still resolves the overlap as before.
    assert [f.category for f in find_secrets(name)] == ["PASSWORD"], name


def test_fsp_2_decide_name_secret():
    when = datetime(2026, 11, 20)
    for name in (SECRET_NAMES[0], SECRET_NAMES[3], SECRET_NAMES[7]):
        assert gate0.decide(name, 100, when, min_date=None) == ("skipped", "name_secret"), name
    assert gate0.decide("ik-paylasim/politikalar/izin.md", 100, when, min_date=None) == (
        "ok",
        None,
    )
