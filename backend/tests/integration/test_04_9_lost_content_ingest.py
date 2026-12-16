"""04-9: a page that is a table and a compressed drawing reach the index (FOLLOWUP-312, 313)."""

import base64
import urllib.parse
import zlib

from tests.integration import test_04a_ingest as ingest_support
from tests.integration.test_04a_ingest import chunk_rows, doc_row, make_kb, process, upload

settings = ingest_support.settings
configured_db = ingest_support.configured_db

WORDS = "bağlantı süre kuyruk parola oturum sunucu yazıcı terminal rapor şube kasa fatura".split()


def test_04_9_a_long_table_is_indexed_row_by_row(pg, make_project, settings):
    head = "| Parametre | Açıklama | Tip |\n|---|---|---|\n"
    rows = [
        f"| {WORDS[n % 12]}_{n} | {WORDS[(n * 5 + 1) % 12]} {WORDS[(n * 7 + 2) % 12]} ayarı | sayı |"
        for n in range(120)
    ]
    doc_id, _ = upload(
        settings, make_kb(pg, make_project()), "ayarlar.md", (head + "\n".join(rows)).encode()
    )
    process(settings, doc_id)
    row = doc_row(pg, doc_id)
    assert (row[0], row[5], row[6]) == ("indexed", "flagged", "no_prose")
    chunks = chunk_rows(pg, doc_id)
    assert len(chunks) > 1 and {c[2] for c in chunks} == {"flagged"} and all(c[4] for c in chunks)
    assert all(head in c[0] for c in chunks)
    assert [ln for c in chunks for ln in c[0].splitlines() if "_" in ln] == rows


def test_04_9_a_compressed_drawing_is_indexed(pg, make_project, settings):
    cells = "".join(f'<mxCell id="{n}" value="{w} adımı"/>' for n, w in enumerate(WORDS))
    xml = urllib.parse.quote(f"<mxGraphModel><root>{cells}</root></mxGraphModel>", safe="")
    deflate = zlib.compressobj(9, zlib.DEFLATED, -15)
    packed = base64.b64encode(deflate.compress(xml.encode()) + deflate.flush()).decode()
    data = f'<mxfile><diagram name="Akış">{packed}</diagram></mxfile>'.encode()
    doc_id, _ = upload(settings, make_kb(pg, make_project()), "akis.drawio", data)
    process(settings, doc_id)
    assert doc_row(pg, doc_id)[0] == "indexed"
    (chunk,) = chunk_rows(pg, doc_id)
    assert chunk[2] != "skipped" and chunk[4]
    assert all(f"| {w} adımı |" in chunk[0] for w in WORDS)
