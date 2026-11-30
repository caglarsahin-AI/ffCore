"""fix/247-assignment r2 reviewer probe, extra cases (inceleyici-d9b). Not part of the branch.
Two-letter-part names with a number, letters-only passphrases, quotes behind other edge chars.
Run from backend/: python -I rv_247_r2_extra.py
"""

import sys

sys.path.insert(0, ".")

from ffcore.guardrails.rules import find_secrets  # noqa: E402

X = [
    "parola Ankara-2025-plan", "password Blue-Horse-42", "password 42-Blue-Horse",
    "şifre Mavi.At.1923", "password correct-horse-battery-staple", "password Ankara.2025.tr",
    "password-2025.pdf", "password-v2-guide.md", "şifre-2026-yenileme-talimatı.docx",
    "password (Sunshine)", 'password ("letmein!")', "password `letmein`", "password «Sunshine»",
    "password “Sunshine”", "password Summer.2024!", "password Summer-2024-", "password .Summer2024",
    "Wi-Fi şifresi Summer.2024", "şifre 2025-Ankara", "password 1905_Galatasaray_SK",
]
for t in X:
    found = [(f.category, t[f.start:f.end]) for f in find_secrets(t) if f.category == "PASSWORD"]
    print(f"X {t!r:42} PASSWORD={found}")
