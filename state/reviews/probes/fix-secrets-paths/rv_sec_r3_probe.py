"""fix/secrets-paths r3 reviewer probe (inceleyici-d9b). Not part of the branch.

Q1 Kapı 0 (basename only) on r1/r2 names, connector paths, folder secrets, backslash names.
Q2 Folder secrets through the REAL SOURCES header (`prompting.user_message`) and the real
   engine at egress, enforce and monitor (the branch test uses a hand-made header).
Run from backend/: python -I rv_sec_r3_probe.py
"""

import asyncio
import sys

sys.path.insert(0, ".")

from ffcore.guardrails.engine import EvalContext, evaluate  # noqa: E402
from ffcore.guardrails.masking import MemoryTokenStore  # noqa: E402
from ffcore.guardrails.rules import find_api_tokens, find_secrets  # noqa: E402
from ffcore.guardrails.schemas import PolicySpec, ResolvedPolicy, Rule  # noqa: E402
from ffcore.knowledge import scope  # noqa: E402
from ffcore.runtime.prompting import Source, user_message  # noqa: E402
from ffcore.sources import gate0  # noqa: E402

TOK = "Zx9qT2mK7vB4nR8wL1pY6sD3h"
NAMES = [
    # r1 P1 / r2
    f"password-{TOK}.txt", f"pwd-{TOK}.md", f"Şifre-{TOK}.docx", f"password {TOK}.txt",
    f"it/password-policy/{TOK}.md", f"anahtar-{TOK}.txt", f"password_{TOK}.pdf",
    "password-reset-guide.md", "şifre-sıfırlama-talimatı.docx", "ik-paylasim/politikalar/izin.md",
    # connector paths (gate red K-SEC-0009)
    "confluence/DEMO/2001/2001.md", "confluence/ENG/12345678/architecture-overview.md",
    # folder secrets (known limit)
    "export/wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY.md",
    f"password-reset/{TOK}/notes.md",
    "AKIAIOSFODNN7EXAMPLE/notes.md",
    f"confluence/{TOK}/2001/2001.md",
    # key split between folder and file name, file part < 24 characters
    "keys/Zx9qT2mK7vB4/nR8wL1pY6sD3hQ.md",
    # Windows separators (PurePosixPath does not split them)
    f"C:\\Users\\a\\{TOK}.txt",
    "C:\\Users\\a\\confluence\\DEMO\\2001.md",
    f"export\\{TOK}\\notes.md",
]
print("== Q1 Kapi 0 (basename)")
for name in NAMES:
    print(
        f"{name!r:60} upload={scope.gate0_upload(name, 100)} "
        f"decide={gate0.decide(name, 100, None, min_date=None)} "
        f"full_path_api={[f.category for f in find_api_tokens(name)]}"
    )


def src(name):
    return Source(
        n=1, kb_key="kb", chunk_id="c1", document_id="d1", document_name=name, page=None,
        breadcrumb="Notlar", text="Yillik izin iki hafta once bildirilir.",
        updated_at_source="2026-11-20T00:00:00Z", rerank_score=None,
    )


print("== Q2 folder secrets through the real SOURCES header at egress")
FOLDER = NAMES[12:17] + [NAMES[19]]
for name in FOLDER:
    msg = user_message("Soru?", [src(name)])
    header = next(line for line in msg.splitlines() if name in line)
    cats = [f.category for f in find_secrets(msg)]
    out = []
    for mode in ("enforce", "monitor"):
        policy = ResolvedPolicy(
            key="p",
            spec=PolicySpec(rules=[Rule(type="secrets", action="block", stages=["egress"])], mode=mode),
        )
        ctx = EvalContext(egress_enabled=True, run_id="r1", project_id="p1", token_store=MemoryTokenStore())
        d = asyncio.run(evaluate(msg, "egress", policy, ctx=ctx))
        out.append(f"{mode}={d.action}")
    print(f"{name!r:55} header={header!r:.90} find_secrets={cats} {' '.join(out)}")
