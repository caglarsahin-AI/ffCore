"""fix/secrets-paths (BUG-246, user decision 27 November 2026): Kapı 0 checks the document name
for secrets, so a name that carries a key never enters the knowledge base (and never reaches
egress as a SOURCES header). The skip is recorded as `name_secret`; the value is not.

Only API_TOKEN findings count at Kapı 0 (K-SEC-0002, V2 A): the password-keyword rule takes
legitimate names such as `password-reset-guide.md` for assignments, and a permanent ingest
refusal of such a document would be a wrong refusal. Egress still checks the name with every
category.
"""

from datetime import datetime

import pytest

from ffcore.knowledge import scope
from ffcore.sources import gate0

SECRET_NAMES = [
    "anahtar-Zx9qT2mK7vB4nR8wL1pY6sD3h.txt",
    "export/wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY.md",
    "ghp_A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8.pdf",
    "anahtar-Zx9qT2mK7vB4nR8wL1pY6sD3h.exe",  # the name is checked before the format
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


def test_fsp_2_decide_name_secret():
    when = datetime(2026, 11, 20)
    assert gate0.decide(SECRET_NAMES[0], 100, when, min_date=None) == ("skipped", "name_secret")
    assert gate0.decide("ik-paylasim/politikalar/izin.md", 100, when, min_date=None) == (
        "ok",
        None,
    )
