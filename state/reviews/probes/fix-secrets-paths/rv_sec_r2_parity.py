"""fix/secrets-paths r2 reviewer probe: dump find_secrets output on a fixed corpus (seed 247) as
one JSON line per input, so the r1 SHA (15826dd8) and the r2 SHA (9d3b323e) can be diffed.
Also prints Kapı 0 verdicts for the r1 P1 names. Run from backend/: python -I rv_sec_r2_parity.py
"""

import hashlib
import json
import random
import string
import sys

sys.path.insert(0, ".")

from ffcore.guardrails.rules import find_secrets  # noqa: E402
from ffcore.knowledge import scope  # noqa: E402
from ffcore.sources import gate0  # noqa: E402

TOK = "Zx9qT2mK7vB4nR8wL1pY6sD3h"
FIXED = [
    f"password-{TOK}.txt", f"pwd-{TOK}.md", f"Şifre-{TOK}.docx", f"password {TOK}.txt",
    f"it/password-policy/{TOK}.md", f"anahtar-{TOK}.txt", f"password_{TOK}.pdf",
    "password-reset-guide.md", "şifre-sıfırlama-talimatı.docx", "parola_politikasi.pdf",
    "ik-paylasim/politikalar/izin.md", "password: Abc12345!", "şifre Gizli2026x",
    "postgres://app:S3cretPw@db:5432/x", "mysql://u:p4ssw0rd@h/db",
    "API_KEY=abcd1234efgh5678", "Authorization: Bearer abcdef1234567890xyz",
    "sk-ant-abcdefghijklmnopqrstuvwxyz012345", "AKIAIOSFODNN7EXAMPLE",
    "ghp_A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
    "deadbeefdeadbeefdeadbeefdeadbeef0123", "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjMifQ.abcdefghijk",
    "-----BEGIN RSA PRIVATE KEY-----", f"password={TOK} token: {TOK[:15]}",
    "parola sıfırlama için şifre: Qw3rty!9 kullanın",
]
rnd = random.Random(247)
ALPHA = string.ascii_letters + string.digits + "+/=_-:= .@"
WORDS = ["password", "şifre", "parola", "token", "secret", "api_key", "Bearer", "pwd", "izin",
         "politikalar/", "AKIA", "sk-", "://u:", "@h", "=", ":"]
corpus = list(FIXED)
for _ in range(3000):
    parts = []
    for _ in range(rnd.randint(1, 6)):
        if rnd.random() < 0.4:
            parts.append(rnd.choice(WORDS))
        else:
            parts.append("".join(rnd.choice(ALPHA) for _ in range(rnd.randint(3, 40))))
    corpus.append(rnd.choice(["", " ", "-", "/"]).join(parts))

h = hashlib.sha256()
for text in corpus:
    line = json.dumps(
        [text, [(f.category, f.start, f.end, f.score, f.evidence) for f in find_secrets(text)]],
        ensure_ascii=False,
    )
    h.update(line.encode())
    print("F", line)
print("CORPUS", len(corpus), "SHA256", h.hexdigest())
for name in FIXED[:11]:
    print(
        "G", f"{name!r:55}", scope.gate0_upload(name, 100),
        gate0.decide(name, 100, None, min_date=None),
    )
