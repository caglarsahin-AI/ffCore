"""FOLLOWUP-263: a data source carries a named text filter (19's `pii_regex` / `pii_ner`).

Silver, chunks and the document metadata of a source with a filter are masked; raw stays byte
for byte. A personnel-data source (PRSIM) is refused unless its filter is `pii_ner` (KARARLAR
karar 5: "until 08 full brings name recognition"). The filter is fixed once the source has
synced (`409 text_filter_locked`): a change would leave earlier documents under the old filter
without saying so.
"""

import asyncio
import uuid
from pathlib import Path

import psycopg
import pytest

from ffcore.guardrails.findings import Finding
from ffcore.knowledge import ingest, ingest_mask, jobs
from ffcore.knowledge.convert.types import failed
from ffcore.sources import engine
from tests.integration import sources_support
from tests.integration.engines import worker_engine
from tests.integration.sources_support import (
    PROSE,
    create_fs_source,
    document_text,
    drain,
    sources_url,
    sync,
    write_tree,
)
from tests.integration.test_16_1_migration import _source as migration_source
from tests.integration.test_16_2_atlassian import PAT, atl, control, create_source

src_world = sources_support.src_world
__all__ = ["atl"]  # fixture used by name below
NAME = "Ayşe Demir"
EMAIL = "destek@example.test"


class FakeNer:
    model, revision = "acme/turkish-ner", "0123456789abcdef"

    async def find(self, text, categories):
        out, start = [], text.find(NAME)
        while start != -1:
            out.append(Finding("PERSON", start, start + len(NAME), 0.97, "ner", NAME))
            start = text.find(NAME, start + 1)
        return out


@pytest.fixture
def fake_ner(monkeypatch):
    monkeypatch.setattr(ingest_mask, "ner_client", lambda: FakeNer())


def _code(response):
    return response.json()["error"]["code"]


def _texts(pg, kb_id):
    rows = pg.execute(
        "SELECT silver_path, raw_path, metadata FROM documents"
        " WHERE kb_id = %s AND deleted_at IS NULL",
        (kb_id,),
    ).fetchall()
    chunks = " ".join(
        r[0] for r in pg.execute("SELECT text FROM chunks WHERE kb_id = %s", (kb_id,))
    )
    return rows, chunks


def test_263_default_is_no_filter_and_unknown_name_refused(src_world):
    w = src_world
    source = create_fs_source(w)
    assert source["text_filter"] is None
    bad = w["super"].post(
        sources_url(w),
        json={
            "key": "baska",
            "name": "x",
            "kb_id": w["kb"],
            "kind": "fs",
            "config": {"root": "paylasim"},
            "text_filter": "names_off",
        },
    )
    assert bad.status_code == 422, bad.text


def test_263_pii_ner_masks_silver_chunks_and_keeps_raw(src_world, pg, fake_ner):
    w = src_world
    write_tree(
        w["root"],
        {"izin.md": document_text("İzin", f"Sorumlu {NAME}, iletişim {EMAIL}.")},
    )
    source = create_fs_source(w, text_filter="pii_ner")
    assert source["text_filter"] == "pii_ner"
    sync(w, source["id"])
    drain(w)
    rows, chunks = _texts(pg, w["kb"])
    assert len(rows) == 1
    silver_path, raw_path, meta = rows[0]
    silver = Path(silver_path).read_text(encoding="utf-8")
    assert NAME in Path(raw_path).read_text(encoding="utf-8")  # raw byte for byte
    for value in (NAME, EMAIL):
        assert value not in silver and value not in chunks
    assert "[PERSON]" in chunks and "[EMAIL_ADDRESS]" in chunks
    assert meta["text_filter"] == f"pii_ner@{ingest_mask.PII_NER_VERSION}"


def test_263_without_filter_nothing_is_masked(src_world, pg):
    w = src_world
    write_tree(w["root"], {"izin.md": document_text("İzin", f"İletişim {EMAIL}.")})
    source = create_fs_source(w)
    sync(w, source["id"])
    drain(w)
    rows, chunks = _texts(pg, w["kb"])
    assert EMAIL in chunks and "text_filter" not in rows[0][2]


def test_263_prsim_needs_pii_ner(src_world, pg, fake_ner):
    w = src_world
    (w["base"] / "prsim").mkdir()
    write_tree(w["base"] / "prsim", {"ozluk.md": document_text("Özlük", f"Personel {NAME}.")})
    for text_filter in (None, "pii_regex"):
        refused = w["super"].post(
            sources_url(w),
            json={
                "key": f"prsim-{text_filter or 'none'}".replace("_", "-"),
                "name": "PRSIM",
                "kb_id": w["kb"],
                "kind": "fs",
                "config": {"root": "prsim"},
                "text_filter": text_filter,
            },
        )
        assert refused.status_code == 422 and _code(refused) == "prsim_requires_ner"
    source = create_fs_source(w, key="prsim", root="prsim", text_filter="pii_ner")
    sync(w, source["id"])
    drain(w)
    errors = w["admin"].get(sources_url(w, f"/{source['id']}/items")).json()["data"]
    assert not any("prsim_requires_ner" in (item.get("last_error") or "") for item in errors)
    rows, chunks = _texts(pg, w["kb"])
    assert len(rows) == 1 and NAME not in chunks and "[PERSON]" in chunks


def test_263_filter_is_locked_after_the_first_sync(src_world, fake_ner):
    # A network folder's registrar is the superadmin; the filter is a "reads" field (policy).
    w = src_world
    write_tree(w["root"], {"a.md": document_text("A")})
    source = create_fs_source(w)
    url = sources_url(w, f"/{source['id']}")
    assert w["admin"].patch(url, json={"text_filter": "pii_ner"}).status_code == 403
    changed = w["super"].patch(url, json={"text_filter": "pii_regex"})
    assert changed.status_code == 200 and changed.json()["text_filter"] == "pii_regex"
    sync(w, source["id"])
    drain(w)
    locked = w["super"].patch(url, json={"text_filter": "pii_ner"})
    assert locked.status_code == 409 and _code(locked) == "text_filter_locked"
    same = w["super"].patch(url, json={"text_filter": "pii_regex"})
    assert same.status_code == 200  # the same value is not a change


def test_263_migration_16_0002_round_trip(scratch_db):
    db = scratch_db
    heads = [line for line in db.run("heads").splitlines() if line.strip()]
    assert len(heads) == 1 and heads[0].startswith("320b_0001")  # FOLLOWUP-267, then 273, 320b

    def columns():
        return {
            r[0]
            for r in db.conn.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = 'data_sources'"
            ).fetchall()
        }

    assert "text_filter" in columns()
    source = migration_source(db)
    db.conn.execute("UPDATE data_sources SET text_filter = 'pii_ner' WHERE id = %s", (source,))
    with pytest.raises(psycopg.errors.CheckViolation):
        db.conn.execute(
            "UPDATE data_sources SET text_filter = 'names_off' WHERE id = %s", (source,)
        )
    db.conn.rollback()
    db.run("downgrade", "15_0002")
    assert "text_filter" not in columns()
    db.run("upgrade", "head")
    assert "text_filter" in columns()


# --- rv022: the engine gate (R-022-8, R-022-10), the item list (R-022-9), the lock (R-022-12) ---


def _prsim_fs(w, root="paylasim"):
    """A personnel-data file under a `prsim/` folder of an ordinary root: the API's root check
    does not see it, only the engine's path rule (raw_staging.personnel_data) does."""
    (w["base"] / root).mkdir(exist_ok=True)
    write_tree(
        w["base"] / root,
        {"prsim/ozluk.md": document_text(f"{NAME} özlük", f"Personel {NAME}.")},
    )


def _items(w, source_id):
    response = w["developer"].get(sources_url(w, f"/{source_id}/items"))
    assert response.status_code == 200, response.text
    return response


def _chunk_count(pg, kb_id):
    return pg.execute("SELECT count(*) FROM chunks WHERE kb_id = %s", (kb_id,)).fetchone()[0]


def _raw_only(w):
    """The raw job alone; the silver run it queues stays on the ingest queue."""
    function, run_id = w["sync_queue"].jobs.pop(0)
    assert function == engine.SYNC_RAW_JOB

    async def go():
        async with worker_engine(w["database_url"]):
            return await engine.run_raw(
                uuid.UUID(run_id),
                settings=w["settings"],
                store=jobs.get_vector_store(w["settings"]),
                ingest_queue=w["ingest_queue"],
                http=None,
            )

    return asyncio.run(go())


def test_263_prsim_folder_on_the_path_refused_by_the_engine(src_world, pg):
    w = src_world
    _prsim_fs(w)
    source = create_fs_source(w)  # the root is not personnel data; the API lets it through
    sync(w, source["id"])
    raw, *_ = drain(w)
    assert {e["code"] for e in raw["errors"]} == {"prsim_requires_ner"}
    (item,) = _items(w, source["id"]).json()["data"]
    assert item["last_error"] == "prsim_requires_ner"
    assert item["title"] == item["external_id"] == "prsim/ozluk.md"  # not the raw title
    rows, chunks = _texts(pg, w["kb"])
    assert rows == [] and chunks == ""


def test_263_prsim_folder_on_the_path_indexed_masked_with_pii_ner(src_world, pg, fake_ner):
    w = src_world
    _prsim_fs(w)
    source = create_fs_source(w, text_filter="pii_ner")
    sync(w, source["id"])
    raw, *_ = drain(w)
    assert raw["errors"] == [] and raw["added"] == 1
    rows, chunks = _texts(pg, w["kb"])
    assert len(rows) == 1 and NAME not in chunks and "[PERSON]" in chunks
    assert NAME not in rows[0][2]["title"]
    listed = _items(w, source["id"])
    assert NAME not in listed.text
    assert listed.json()["data"][0]["title"] == rows[0][2]["title"]  # the masked title


def test_263_silver_refuses_personnel_data_when_the_filter_is_gone(src_world, pg, fake_ner):
    """R-022-8: raw read PRSIM items under pii_ner, then the filter is NULL (any way: here the
    database); the silver run reloads the source and refuses them, writing no chunk."""
    w = src_world
    _prsim_fs(w)
    source = create_fs_source(w, text_filter="pii_ner")
    sync(w, source["id"])
    raw = _raw_only(w)
    assert raw["status"] == "completed" and raw["added"] == 1
    pg.execute("UPDATE data_sources SET text_filter = NULL WHERE id = %s", (source["id"],))
    (silver, *_) = drain(w)
    assert {e["code"] for e in silver["errors"]} == {"prsim_requires_ner"}, silver
    assert silver["added"] == 0 and _chunk_count(pg, w["kb"]) == 0
    rows, _ = _texts(pg, w["kb"])
    assert rows == []


def test_263_reindex_refuses_personnel_data_without_a_filter_label(src_world, pg, fake_ner):
    """R-022-8: a personnel-data document without a filter label would reconvert unmasked;
    the reindex check refuses it, with or without the M3 flag."""
    w = src_world
    _prsim_fs(w)
    source = create_fs_source(w, text_filter="pii_ner")
    sync(w, source["id"])
    drain(w)
    kb = uuid.UUID(w["kb"])
    assert asyncio.run(ingest.check_reindex_silver(kb, full=True)) == 0
    pg.execute(
        "UPDATE documents SET metadata = metadata - 'text_filter' WHERE kb_id = %s", (w["kb"],)
    )
    for accept in (False, True):
        with pytest.raises(ingest.ReindexRefused) as refused:
            asyncio.run(ingest.check_reindex_silver(kb, full=True, accept_personnel_data=accept))
        assert refused.value.code == "prsim_requires_ner"


def test_263_filter_locked_while_a_sync_is_queued(src_world):
    """R-022-8 (2) and R-022-12: a queued run locks the filter (it may write items under the
    one it loads); the source says so in `text_filter_locked`, the rule the server applies."""
    w = src_world
    source = create_fs_source(w, text_filter="pii_ner")
    assert source["text_filter_locked"] is False
    url = sources_url(w, f"/{source['id']}")
    sync(w, source["id"])
    assert w["super"].get(url).json()["text_filter_locked"] is True
    locked = w["super"].patch(url, json={"clear_text_filter": True})
    assert locked.status_code == 409 and _code(locked) == "text_filter_locked"
    assert w["super"].get(url).json()["text_filter"] == "pii_ner"


def test_263_unlocked_clear_text_filter(src_world):
    """R-022-13: clearing an unlocked filter goes back to none."""
    w = src_world
    source = create_fs_source(w, text_filter="pii_regex")
    cleared = w["super"].patch(sources_url(w, f"/{source['id']}"), json={"clear_text_filter": True})
    assert cleared.status_code == 200 and cleared.json()["text_filter"] is None


ATTACHMENT = "Ayse_Demir_ozgecmis.txt"


def _prsim_space(w):
    control(
        w,
        "/_state",
        {
            "auth": [f"Bearer {PAT}"],
            "confluence": {
                "spaces": {"PRSIM": {}},
                "pages": [
                    {
                        "id": "700",
                        "space": "PRSIM",
                        "title": f"{NAME} özlük",
                        "body": f"<p>{PROSE * 4} Personel {NAME}.</p>",
                        "when": "2026-11-01T00:00:00+00:00",
                        "attachments": [
                            {"title": ATTACHMENT, "content": f"{PROSE * 20} {NAME}"},
                            {"title": "buyuk.pdf", "content": "x", "size": 600 * 1024 * 1024},
                        ],
                    }
                ],
            },
        },
    )


def test_263_confluence_prsim_space_refused_without_pii_ner(atl, pg):
    w = atl
    _prsim_space(w)
    for key, text_filter in (("ik", None), ("ik-regex", "pii_regex")):
        source = create_source(w, key=key, text_filter=text_filter)
        sync(w, source["id"])
        raw, *_ = drain(w)
        assert {e["code"] for e in raw["errors"]} == {"prsim_requires_ner"}, raw
        assert _texts(pg, w["kb"]) == ([], "")
        listed = _items(w, source["id"])
        (item,) = listed.json()["data"]
        assert item["last_error"] == "prsim_requires_ner"
        assert NAME not in listed.text  # the refused item shows its id, not its title


def test_263_confluence_prsim_space_indexed_masked_with_pii_ner(atl, pg, fake_ner):
    w = atl
    _prsim_space(w)
    source = create_source(w, key="ik", text_filter="pii_ner")
    sync(w, source["id"])
    raw, *_ = drain(w)
    assert raw["errors"] == [] and raw["added"] == 1, raw
    rows, chunks = _texts(pg, w["kb"])
    assert len(rows) == 1 and NAME not in chunks and "[PERSON]" in chunks
    shown = [
        r[0]
        for r in pg.execute(
            "SELECT a.filename FROM attachments a JOIN documents d ON d.id = a.document_id"
            " WHERE d.kb_id = %s",
            (w["kb"],),
        )
    ]
    assert shown == ["Ek 1"]
    # R-022-9: the item list shows the silver names and the masked title, never the raw ones.
    listed = _items(w, source["id"])
    (item,) = listed.json()["data"]
    assert ATTACHMENT not in listed.text and "Ayse" not in listed.text and NAME not in listed.text
    assert [a["name"] for a in item["attachments"]] == ["Ek 1", "Ek 2"]
    assert item["attachments"][1]["gate0_status"] == "skipped"
    assert item["title"] == rows[0][2]["title"] and "[PERSON]" in item["title"]
    # Raw and the ledger keep the real names.
    ledger = {
        r[0]
        for r in pg.execute(
            "SELECT a.name FROM source_attachments a JOIN source_items i"
            " ON i.id = a.source_item_id WHERE i.data_source_id = %s",
            (source["id"],),
        )
    }
    assert ledger == {ATTACHMENT, "buyuk.pdf"}


def test_316_a_full_silver_run_masks_the_title_of_an_older_filter_again(src_world, pg, fake_ner):
    """The title is masked when the document is registered; a full run converts the same record."""
    w = src_world
    card = "4111 1111 1111 1111"
    write_tree(w["root"], {"izin.md": document_text("İzin", f"Kart {card} 12/26.")})
    source = create_fs_source(w, text_filter="pii_ner")
    sync(w, source["id"])
    drain(w)
    pg.execute(
        "UPDATE documents SET metadata = metadata || jsonb_build_object("
        "'title', %s::text, 'breadcrumb', %s::text, 'text_filter', 'pii_ner@1') WHERE kb_id = %s",
        (f"Kart {card} 12/26", f"Kart {card} 12/26", w["kb"]),
    )
    sync(w, source["id"], layer="silver", mode="full")
    drain(w)
    rows, chunks = _texts(pg, w["kb"])
    ((silver_path, _, meta),) = rows
    assert meta["text_filter"] == "pii_ner@2"
    assert meta["title"] == meta["breadcrumb"] == "Kart [CREDIT_CARD] 12/26"
    shown = pg.execute("SELECT breadcrumb FROM documents WHERE kb_id = %s", (w["kb"],)).fetchone()
    for text in (Path(silver_path).read_text(encoding="utf-8"), chunks, shown[0]):
        assert "1111" not in text and "[CREDIT_CARD]" in text


def test_316_r1_a_document_that_cannot_be_converted_gets_its_title_masked(src_world, pg, fake_ner):
    w = src_world
    card = "4111 1111 1111 1111"
    write_tree(w["root"], {"izin.md": document_text("İzin", "Metin.")})
    source = create_fs_source(w, text_filter="pii_ner")
    sync(w, source["id"])
    drain(w)
    pg.execute(
        "UPDATE documents SET breadcrumb = %s::text, metadata = metadata || jsonb_build_object("
        "'title', %s::text, 'breadcrumb', %s::text, 'text_filter', 'pii_ner@1') WHERE kb_id = %s",
        (card, f"{card} 12/26", f"{card} 12/26", w["kb"]),
    )
    (document_id,) = pg.execute("SELECT id FROM documents WHERE kb_id = %s", (w["kb"],)).fetchone()

    async def convert_again():
        settings = w["settings"]
        async with worker_engine(w["database_url"]):
            return await ingest.ingest_document(
                document_id,
                settings=settings,
                store=jobs.get_vector_store(settings),
                embed_client=ingest.LocalEmbedClient(settings),
                convert=lambda *a: failed("test", "test_failed", "no conversion in this test"),
            )

    report = asyncio.run(convert_again())
    assert report.status == "failed"
    meta, shown = pg.execute(
        "SELECT metadata, breadcrumb FROM documents WHERE id = %s", (document_id,)
    ).fetchone()
    assert meta["title"] == "[CREDIT_CARD] 12/26" and meta["text_filter"] == "pii_ner@2"
    assert "1111" not in shown and "[CREDIT_CARD]" in shown
