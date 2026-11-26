"""Reviewer probe mkt-ekran r3 (not on the branch); copied into tests/mkt/.

R1 every chunk of the HR documents under the seed's chunk_size, with the product's chunker:
   section path and estimated tokens (does each numbered section stand alone, any chunk under
   the 20-token gate?), and the same at the old default 400 (the r2 card's cause).
R2 the r3 seed's KB body carries only fields the product's create schema declares.
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "backend"))
sys.path.insert(0, str(REPO))

from ffcore.api.knowledge_schemas import KnowledgeBaseCreate  # noqa: E402
from ffcore.knowledge import chunking  # noqa: E402

from tests.mkt import seed  # noqa: E402


def _paths(kb, name, size):
    text = (HERE / "belgeler" / name).read_text(encoding="utf-8")
    settings = chunking.ChunkSettings.from_kb(size)
    chunks = chunking.chunk_markdown(text, breadcrumb=f"{kb['name']} › {name}", settings=settings)
    return [(c.section_path, chunking.approx_tokens(c.body)) for c in chunks]


def test_rv_r1_chunks():
    for kb in seed.KBS:
        for name, date in kb["files"]:
            now = _paths(kb, name, kb["chunk_size"])
            print(f"RV R1 {kb['key']} {name} {date} size={kb['chunk_size']}: {now}")
            assert all(tokens >= 20 for _, tokens in now)
    hr = seed.KBS[0]
    old = _paths(hr, "izin-ve-uzaktan-calisma-politikasi.md", 400)
    print(f"RV R1 old default 400: {old}")


def test_rv_r2_kb_body_fields():
    fields = set(KnowledgeBaseCreate.model_fields)
    for kb in seed.KBS:
        body = {"key": kb["key"], "name": kb["name"], "chunk_size": kb["chunk_size"]}
        KnowledgeBaseCreate(**body)
        print(f"RV R2 {kb['key']} body keys {sorted(body)} in schema: {set(body) <= fields}")
        assert set(body) <= fields
