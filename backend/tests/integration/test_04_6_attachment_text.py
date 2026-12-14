"""04-6 (FOLLOWUP-280, 281) through the whole pipeline: a data source, `ingest-raw` and a silver
reindex of the knowledge base.

- A weak body with a usable attachment is indexed, `flagged`, and the attachment is found; with
  an unusable attachment or none it is skipped as before.
- A silver reindex (full, not full, preset) keeps the attachments, their order and their count,
  also for a document that lost them in an earlier reindex; a file gone from raw is recorded.
- The same body with other attachments is another record; with the same ones it is a copy.
- The document shows its attachments, and personnel data never shows a real name or a path.
"""

import asyncio
import json
import uuid
from pathlib import Path

import pytest

from ffcore.knowledge import ingest, ingest_mask, jobs
from tests.converters import convert_without_weights
from tests.integration import sources_support, test_16_1_attachments
from tests.integration.sources_support import (
    API,
    document_text,
    drain,
    found,
    sources_url,
    sync,
)
from tests.integration.test_04a_api import create_kb, queue, settings, world
from tests.integration.test_08t_21_text_filter_mismatch import _run

__all__ = ["queue", "settings", "world"]  # fixtures used by name below

src_world = sources_support.src_world
issues = test_16_1_attachments.issues
RECENT = test_16_1_attachments.RECENT
files = test_16_1_attachments.files

WEAK = "Özet Yetki Talebi Sistem Raporlama Öncelik Orta Durum Kapalı Bileşen Yetkilendirme " * 3


def md(marker):
    return (document_text("Ek", marker).encode(), None, RECENT)


def rows(pg, kb_id):
    """document file name → (status, gate2, attachment rows, attachment chunk breadcrumbs)."""
    out = {}
    for doc_id, filename, status, gate2, reason in pg.execute(
        "SELECT id, filename, status, gate2_status, gate2_reason FROM documents"
        " WHERE kb_id = %s AND deleted_at IS NULL",
        (kb_id,),
    ).fetchall():
        attachments = pg.execute(
            "SELECT filename, gate0_status, gate0_reason, gate2_status, gate2_reason"
            " FROM attachments WHERE document_id = %s",
            (doc_id,),
        ).fetchall()
        crumbs = pg.execute(
            "SELECT breadcrumb, text FROM chunks WHERE document_id = %s AND breadcrumb LIKE"
            " '%%Ek: %%' AND chunk_status <> 'skipped' ORDER BY ordinal",
            (doc_id,),
        ).fetchall()
        out[filename] = SimpleDoc(doc_id, status, (gate2, reason), attachments, crumbs)
    return out


class SimpleDoc:
    def __init__(self, id, status, gate2, attachments, chunks):
        self.id, self.status, self.gate2 = id, status, gate2
        self.attachments, self.chunks = attachments, chunks


def reindex(config, kb_id, **over):
    options = {"full": True, **over}
    return asyncio.run(
        ingest.reindex_silver(
            uuid.UUID(str(kb_id)),
            settings=config,
            store=jobs.get_vector_store(config),
            embed_client=ingest.LocalEmbedClient(config),
            convert=convert_without_weights,
            **options,
        )
    )


def source_of_issues(w, pages, issues):
    issues.pages = pages
    response = w["admin"].post(
        sources_url(w),
        json={
            "key": "ops",
            "name": "OPS",
            "kb_id": w["kb"],
            "kind": "jira",
            "deployment": "server",
            "config": {"project": "OPS"},
            # The database is shared by the whole test session: no other test's tick starts it.
            "schedule": {"kind": "manual"},
        },
    )
    assert response.status_code == 201, response.text
    sync(w, response.json()["id"])
    raw, silver = drain(w)
    assert raw["status"] == silver["status"] == "completed", (raw, silver)
    return response.json()


def page(body, **entries):
    return {"title": "Kayıt", "body": body, "files": files(**entries)}


def test_04_6_1_weak_body_with_a_good_attachment_is_indexed_from_a_source(src_world, issues, pg):
    w = src_world
    source_of_issues(
        w,
        {
            "OPS-1": page(WEAK + "birinci", **{"mail.md": md("ekmetni1")}),
            "OPS-2": page(WEAK + "ikinci", **{"zayif.md": (WEAK.encode(), None, RECENT)}),
            "OPS-3": page(WEAK + "ucuncu"),
        },
        issues,
    )
    docs = rows(pg, w["kb"])
    good, weak, alone = (docs[f"ops/OPS-{n}.md"] for n in (1, 2, 3))
    assert (good.status, good.gate2) == ("indexed", ("flagged", "no_prose"))
    assert found(w, "admin", "ekmetni1")
    assert (weak.status, weak.gate2) == ("skipped", ("skipped", "no_prose"))
    assert (alone.status, alone.gate2) == ("skipped", ("skipped", "no_prose"))
    assert weak.chunks == alone.chunks == []


def test_04_6_2_reindex_keeps_the_attachments_of_a_source(src_world, issues, pg):
    w = src_world
    source_of_issues(
        w,
        {"OPS-1": page(WEAK, **{f"ek-{n:02d}.md": md(f"sira{n:02d}") for n in (1, 2, 10)})},
        issues,
    )
    before = rows(pg, w["kb"])["ops/OPS-1.md"]
    assert len(before.attachments) == 3 and before.chunks
    for _ in range(2):
        reindex(w["settings"], w["kb"])
        after = rows(pg, w["kb"])["ops/OPS-1.md"]
        assert (after.status, after.gate2) == (before.status, before.gate2)
        assert after.chunks == before.chunks  # breadcrumbs, texts and order
        assert sorted(after.attachments) == sorted(before.attachments)  # no second set of rows

    # Not full: only a failed document is processed again, with its attachments.
    pg.execute("UPDATE documents SET status = 'failed' WHERE id = %s", (before.id,))
    reindex(w["settings"], w["kb"], full=False)
    assert rows(pg, w["kb"])["ops/OPS-1.md"].chunks == before.chunks

    # A document that lost them in an earlier reindex: the source item still names them.
    pg.execute("DELETE FROM chunks WHERE document_id = %s", (before.id,))
    pg.execute("DELETE FROM attachments WHERE document_id = %s", (before.id,))
    reindex(w["settings"], w["kb"])
    assert rows(pg, w["kb"])["ops/OPS-1.md"].chunks == before.chunks

    # A file gone from raw is recorded with its code, the rest goes on.
    (gone,) = Path(w["settings"].knowledge_storage_dir).rglob("ek-02.md")
    gone.unlink()
    reindex(w["settings"], w["kb"])
    after = rows(pg, w["kb"])["ops/OPS-1.md"]
    assert after.status == "indexed"
    states = {a[0]: a[1:3] for a in after.attachments}
    assert states["ek-02.md"] == ("skipped", "file_missing")
    assert len(after.attachments) == 3
    assert not any("sira02" in text for _, text in after.chunks)
    assert any("sira10" in text for _, text in after.chunks)


class FakeNer:
    model, revision = "acme/turkish-ner", "0123456789abcdef"

    async def find(self, text, categories):
        return []


def tree(tmp_path, source, items):
    kind, space = source.split(":")
    base = tmp_path / "raw"
    for item, (body, attachments) in items.items():
        here = base / kind / space / item
        here.mkdir(parents=True)
        (here / f"{item}.md").write_text(body, encoding="utf-8")
        for name, text in attachments.items():
            (here / name).write_text(text, encoding="utf-8")
        meta = {
            "source": source,
            "source_item_id": f"{kind}:{item}",
            "title": item,
            "attachments": list(attachments),
        }
        (here / f"{item}.md.meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return base


def test_04_6_2b_ingest_raw_and_reindex_keep_ek_n_and_show_no_name(
    world, pg, settings, tmp_path, monkeypatch
):
    monkeypatch.setattr(ingest_mask, "ner_client", lambda: FakeNer())
    kb = create_kb(world, key="prsim-ek")
    names = ["Zehra_Ak.md", "Ali_Can.md"]  # the meta's order, not the alphabet's
    base = tree(
        tmp_path,
        "jira:PRSIM",
        {
            "PRSIM-1": (
                WEAK,
                {n: document_text("Ek", m) for n, m in zip(names, ("zzek", "aaek"), strict=True)},
            )
        },
    )
    report = _run(
        settings, pg, world, kb["key"], base, sources=["jira:PRSIM"], text_filter="pii_ner"
    )
    assert report.statuses == {"indexed": 1}, report.lines()
    (before,) = rows(pg, kb["id"]).values()
    assert before.gate2 == ("flagged", "no_prose")

    def crumb_of(doc, marker):
        (crumb,) = {c for c, text in doc.chunks if marker in text}
        # `… › Ek: Ek 1 › Ek`: the attachment's shown name, then its own heading.
        return crumb.split("Ek: ", 1)[1].split(" › ")[0]

    assert (crumb_of(before, "zzek"), crumb_of(before, "aaek")) == ("Ek 1", "Ek 2")
    reindex(settings, kb["id"])
    reindex(settings, kb["id"], preset="engine:markdown")
    (after,) = rows(pg, kb["id"]).values()
    assert after.chunks == before.chunks
    assert sorted(a[0] for a in after.attachments) == ["Ek 1", "Ek 2"]
    assert not any(n[:-3] in crumb + text for n in names for crumb, text in after.chunks)

    url = f"{API}/projects/{world['project']}/knowledge-bases/{kb['id']}/documents"
    listed = world["admin"].get(url)
    one = world["admin"].get(f"{url}/{after.id}")
    assert [a["name"] for a in one.json()["attachments"]] == ["Ek 1", "Ek 2"]
    assert listed.json()["data"][0]["attachments"] == one.json()["attachments"]
    for answer in (listed.text, one.text):
        assert "Zehra" not in answer and "Ali_Can" not in answer
        assert "raw_path" not in answer and str(tmp_path) not in answer


def test_04_6_r1_two_weak_records_with_the_same_named_attachment(src_world, issues, pg):
    """MAJOR-1: the second one borrowed the first one's file and stayed out with `no_prose`."""
    w = src_world
    first, second = document_text("Ek", "formbir"), document_text("Ek", "formiki")
    assert first != second and len(first) == len(second)  # name and size do not tell them apart
    source_of_issues(
        w,
        {
            "OPS-1": page(WEAK + "birinci", **{"form.md": (first.encode(), None, RECENT)}),
            "OPS-2": page(WEAK + "ikinci", **{"form.md": (second.encode(), None, RECENT)}),
        },
        issues,
    )
    docs = rows(pg, w["kb"])
    for key, marker, other in (("OPS-1", "formbir", "formiki"), ("OPS-2", "formiki", "formbir")):
        doc = docs[f"ops/{key}.md"]
        assert (doc.status, doc.gate2) == ("indexed", ("flagged", "no_prose"))
        texts = " ".join(text for _, text in doc.chunks)
        assert marker in texts and other not in texts  # its own content, never the other's
        assert [a[0] for a in doc.attachments] == ["form.md"]


def test_04_6_r1_a_copied_page_with_its_attachment_is_still_a_copy(src_world, issues, pg):
    w = src_world
    copy = page(WEAK, **{"form.md": md("kopyaek")})
    source_of_issues(w, {"OPS-1": copy, "OPS-2": copy}, issues)
    docs = rows(pg, w["kb"])
    assert docs["ops/OPS-1.md"].status == "indexed"
    second = docs["ops/OPS-2.md"]
    # Kapı 1 decided: no Kapı 2 result beside it.
    assert second.status == "skipped" and second.gate2 == (None, None)


def test_04_6_r1_a_missing_file_in_a_source_silver_run_is_recorded(src_world, issues, pg, caplog):
    w = src_world
    source = source_of_issues(
        w, {"OPS-1": page(WEAK, **{"Zehra_Ak.md": md("kayipek"), "b.md": md("kalanek")})}, issues
    )
    (gone,) = Path(w["settings"].knowledge_storage_dir).rglob("Zehra_Ak.md")
    gone.unlink()
    caplog.clear()
    sync(w, source["id"], layer="silver", mode="full")
    silver = drain(w)[0]
    assert silver["status"] == "completed" and silver["errors"] == []
    states = {a[0]: a[1:3] for a in rows(pg, w["kb"])["ops/OPS-1.md"].attachments}
    assert states["Zehra_Ak.md"] == ("skipped", "file_missing")
    assert "Zehra" not in caplog.text
    # The next full raw run reads the file again and silver takes it.
    sync(w, source["id"], mode="full")
    drain(w)
    assert found(w, "admin", "kayipek")


@pytest.mark.parametrize("same", [False, True])
def test_04_6_3_the_same_body_is_a_copy_only_with_the_same_attachment(src_world, issues, pg, same):
    w = src_world
    source_of_issues(
        w,
        {
            # The driver renders the key's title and body: equal here.
            "OPS-1": page(WEAK, **{"a.md": md("ortakmetin")}),
            "OPS-2": page(WEAK, **{"b.md": md("ortakmetin" if same else "baskametin")}),
        },
        issues,
    )
    docs = rows(pg, w["kb"])
    first, second = docs["ops/OPS-1.md"], docs["ops/OPS-2.md"]
    assert first.status == "indexed"
    if same:
        assert second.status == "skipped"
    else:
        assert second.status == "indexed"
        assert found(w, "admin", "baskametin")
