"""fix/247-assignment r1 reviewer probe (inceleyici-d9b). Not part of the branch.

Run the same file on the base (b6e9ba94) and on r1 (ce7d2bb6) and diff the outputs.
P1 no-separator values (new false negatives?), P2 new positives / right-boundary negatives,
P3 corpus: find_api_tokens + Kapı 0 must be byte-identical; find_secrets changes listed by category.
Run from backend/: python -I rv_247_r1_probe.py
"""

import hashlib
import json
import random
import string
import sys

sys.path.insert(0, ".")

from ffcore.guardrails.rules import find_api_tokens, find_secrets  # noqa: E402
from ffcore.knowledge import scope  # noqa: E402

TOK = "Zx9qT2mK7vB4nR8wL1pY6sD3h"


def pw(text):
    return [(f.category, text[f.start:f.end]) for f in find_secrets(text) if f.category == "PASSWORD"]


P1 = [
    "password hunter", "şifre Güvenli", "parola Ankara-2025", "password Summer.2024",
    "password Galatasaray_1905", "şifre Çağlar.1990", "şifre Ankara2025", "password Ab12",
    "password Ab12cd", "password qwerty123", "şifre ŞİFRE2025", "password P@ssw0rd",
    "password Пароль", 'password "letmein!"', "password 'Sunshine'", "şifrem Kedi-123",
    "parolam istanbul.34", "pwd /home/user/projects", "cd $(pwd)/build",
    "password: abcde", "password=abcde", "password:abc12", "password 123456",
    "password-2025-policy.pdf", "password-reset-guide.md", "Şifre sıfırlama talepleri",
]
P2 = [
    "user_password = request.form", "POSTGRES_PASSWORD: Zx9qT2mK", "export X_PASSWORD=abc12345",
    'DB_PASSWORD="Zx9qT2mK"', "password: ${DB_PASSWORD}", "  password: changeme",
    "__password__ = 'Zx9qT2mK'", "PASSWORD_MIN_LENGTH=12", "password_hash = bcrypt(x)",
    "reset_password_url = '/r'", "DB_PASSWORD_FILE=/run/secrets/db", "mypassword=Zx9qT2mK",
    "1password=Zx9qT2mK", "ŞİFRE: Abc12345", "PAROLA=Abc12345", "password is required",
    "The password isolation-policy", "Şifre: değiştirilmeli", "app.password=Zx9qT2mK",
    "password-Zx9qT2mK7.txt",
]
print("== P1 no separator")
for t in P1:
    print(f"P1 {t!r:34} PASSWORD={pw(t)}")
print("== P2 positives and right boundary")
for t in P2:
    print(f"P2 {t!r:34} PASSWORD={pw(t)}")

rnd = random.Random(247)
ALPHA = string.ascii_letters + string.digits + "+/=_-:= .@\"'ışçğüöİŞ"
WORDS = ["password", "PASSWORD", "DB_PASSWORD", "_pwd", "şifre", "Şifre", "parola", "token",
         "secret", "api_key", "Bearer", "pwd", "is", " is ", "izin", "AKIA", "sk-", "://u:",
         "=", ":", "-", "_", ".", "2025", "sıfırlama", "reset"]
corpus = []
for _ in range(5000):
    parts = []
    for _ in range(rnd.randint(1, 6)):
        if rnd.random() < 0.45:
            parts.append(rnd.choice(WORDS))
        else:
            parts.append("".join(rnd.choice(ALPHA) for _ in range(rnd.randint(2, 30))))
    corpus.append(rnd.choice(["", " ", "-", "_", "/"]).join(parts))
corpus += [f"password-{TOK}.txt", f"DB_PASSWORD={TOK}", f"it/password-policy/{TOK}.md"]

api, gate = hashlib.sha256(), hashlib.sha256()
for text in corpus:
    api.update(json.dumps([text, [(f.category, f.start, f.end, f.score) for f in
                                  find_api_tokens(text)]], ensure_ascii=False).encode())
    base = text.rsplit("/", 1)[-1]
    gate.update(json.dumps([base, scope.gate0_upload(base, 100)], ensure_ascii=False).encode())
    print("S", json.dumps([text, [(f.category, f.start, f.end) for f in find_secrets(text)]],
                          ensure_ascii=False))
print("CORPUS", len(corpus), "API_SHA256", api.hexdigest(), "GATE0_SHA256", gate.hexdigest())
