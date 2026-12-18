"""04-10: a second silver run takes the NER results from the database; the table holds no text."""

import asyncio
import hashlib
import json
import logging
import uuid
from pathlib import Path

import pytest

from ffcore.guardrails.recognizers import ner
from ffcore.knowledge import ingest, ingest_mask, jobs, ner_store
from tests.integration import sources_support
from tests.integration.engines import worker_engine
from tests.integration.sources_support import (
    create_fs_source,
    document_text,
    drain,
    sources_url,
    sync,
    write_tree,
)

src_world = sources_support.src_world
NAME = "Ayşe Demir"


class Api:
    """The API's NER behind the real `HttpNer`: one entry per request."""

    def __init__(self, settings):
        self.texts, self.checks, self.mismatch = [], 0, False
        self.settings = settings.model_copy(
            update={"ner_model": "acme/turkish-ner", "ner_revision": uuid.uuid4().hex}
        )

    async def post(self, client, text, categories):
        if self.mismatch:
            raise ner.NerUnavailable("API runs another NER", status=200, code="ner_model_mismatch")
        if text == ner.READINESS_TEXT:  # once per run (R-0410-0001 MINOR-2)
            self.checks += 1
            return []
        self.texts.append(text)
        hits, at = [], text.find(NAME)
        while at != -1:
            hits.append(("PERSON", at, at + len(NAME), 0.97, "ner"))
            at = text.find(NAME, at + 1)
        return hits


@pytest.fixture
def world(src_world, monkeypatch, pg):
    w = src_world
    pg.execute("DELETE FROM ner_results")
    w["api"] = api = Api(w["settings"])

    async def post(client, text, categories):
        return await api.post(client, text, categories)

    monkeypatch.setattr(ner.HttpNer, "_post", post)
    monkeypatch.setattr(ingest_mask, "ner_client", lambda: ner.HttpNer(api.settings))
    write_tree(
        w["root"],
        {f"izin-{n}.md": document_text(f"İzin {n}", f"Sorumlu {NAME}, sıra {n}.") for n in (1, 2)},
    )
    w["source"] = create_fs_source(w, text_filter="pii_ner")["id"]
    sync(w, w["source"])
    drain(w)
    return w


def silver(pg, w):
    paths = [
        Path(r[0])
        for r in pg.execute(
            "SELECT silver_path FROM documents WHERE kb_id = %s ORDER BY filename", (w["kb"],)
        )
    ]
    assert len(paths) == 2
    return [p.read_bytes() for path in paths for p in (path, path.with_suffix(".raw.md"))]


def test_04_10_the_second_silver_run_asks_nothing_and_writes_the_same_bytes(world, pg, caplog):
    w, api = world, world["api"]
    first, asked, checks = silver(pg, w), len(api.texts), api.checks
    assert asked > 0 and b"[PERSON]" in first[0] and NAME.encode() not in b"".join(first)
    with caplog.at_level(logging.INFO, "ffcore"):
        sync(w, w["source"], layer="silver", mode="full")
        drain(w)
    assert len(api.texts) == asked and api.checks == checks + 1
    assert silver(pg, w) == first
    lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("silver_ner")]
    assert len(lines) == 1 and " asked=0" in lines[0] and " stored=0" not in lines[0]


def test_04_10_a_rebuild_of_the_knowledge_base_takes_them_too(world, pg, caplog):
    w, api = world, world["api"]
    first, asked, checks = silver(pg, w), len(api.texts), api.checks

    async def rebuild():
        async with worker_engine(w["database_url"]):
            return await ingest.reindex_silver(
                uuid.UUID(w["kb"]),
                full=True,
                settings=w["settings"],
                store=jobs.get_vector_store(w["settings"]),
                embed_client=ingest.LocalEmbedClient(w["settings"]),
            )

    with caplog.at_level(logging.INFO, "ffcore"):
        assert asyncio.run(rebuild()).documents == 2
    assert len(api.texts) == asked and silver(pg, w) == first
    assert api.checks == checks + 1
    assert any(
        r.getMessage().startswith("silver_ner kb=") and " asked=0" in r.getMessage()
        for r in caplog.records
    )


def test_04_10_an_api_on_another_model_stops_a_run_whose_texts_are_all_kept(world, pg, caplog):
    """R-0410-0001 MINOR-2: before 04-10 every text failed; a kept result must not hide it."""
    w, api = world, world["api"]
    first = silver(pg, w)
    api.mismatch = True
    with caplog.at_level(logging.ERROR, "ffcore"):
        queued = sync(w, w["source"], layer="silver", mode="full")
        drain(w)
    run = next(r for r in sources_support.runs(w, w["source"]) if r["id"] == queued["id"])
    # Every document failed, none updated: a run ends `completed` with its item errors (16).
    assert run["updated"] == run["added"] == 0, run
    assert [(e["code"], e["detail"]) for e in run["errors"]] == [
        ("ingest_failed", "NerUnavailable")
    ] * 2, run["errors"]
    assert "ner_store_check_failed code=ner_model_mismatch" in caplog.text
    assert silver(pg, w) == first  # nothing written from the kept results


def test_04_10_the_table_holds_no_text_name_or_plain_hash(world, pg):
    texts = world["api"].texts
    columns = [
        r[0]
        for r in pg.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = 'ner_results'"
        )
    ]
    assert sorted(columns) == ["created_at", "findings", "key", "last_used_at"]
    rows = pg.execute("SELECT key, findings FROM ner_results").fetchall()
    assert len(rows) == len(set(texts))
    plain = {hashlib.sha256(t.encode()).digest() for t in texts}
    assert plain.isdisjoint(bytes(key) for key, _ in rows)
    for _, findings in rows:
        assert "Ayşe" not in json.dumps(findings, ensure_ascii=False)
        for category, start, end, score in findings:
            assert category == "PERSON" and end - start == len(NAME) and 0 < score <= 1


def test_04_10_a_deleted_document_keeps_its_rows_but_nothing_that_leads_to_it(world, pg):
    """R-0410-0001 MINOR-3 (A): its rows stay until 90 days without a read (docs say so); a
    row holds no id, hash or name, so without SECRET_KEY nothing leads back to the text."""
    w = world
    rows = pg.execute("SELECT count(*) FROM ner_results").fetchone()[0]
    document_id, sha256, text_hash = pg.execute(
        "SELECT id, sha256, text_hash FROM documents"
        " WHERE kb_id = %s AND filename LIKE '%%izin-1%%'",
        (w["kb"],),
    ).fetchone()
    (w["root"] / "izin-1.md").unlink()
    w["admin"].patch(sources_url(w, f"/{w['source']}"), json={"prune_max_ratio": 1.0})
    sync(w, w["source"])
    drain(w)
    left = "SELECT count(*) FROM documents WHERE id = %s AND deleted_at IS NULL"
    assert pg.execute(left, (document_id,)).fetchone()[0] == 0
    assert pg.execute("SELECT count(*) FROM ner_results").fetchone()[0] == rows
    kept = " ".join(str(r[0]) for r in pg.execute("SELECT t::text FROM ner_results t"))
    for trace in (str(document_id), document_id.hex, sha256, text_hash, "izin-", "Ayşe"):
        assert trace not in kept
    foreign = pg.execute(
        "SELECT count(*) FROM pg_constraint WHERE contype = 'f'"
        " AND 'ner_results'::regclass IN (conrelid, confrelid)"
    ).fetchone()[0]
    assert foreign == 0


def test_04_10_a_broken_record_is_asked_again_and_the_file_is_masked(world, pg):
    w, api = world, world["api"]
    first, asked = silver(pg, w), len(api.texts)
    pg.execute("""UPDATE ner_results SET findings = '[["PERSON", 0, 9999999, 0.9]]'""")
    sync(w, w["source"], layer="silver", mode="full")
    drain(w)
    assert len(api.texts) > asked and silver(pg, w) == first
    again = len(api.texts)
    sync(w, w["source"], layer="silver", mode="full")
    drain(w)
    assert len(api.texts) == again  # the broken rows were replaced


def test_04_10_unread_results_are_removed_and_read_ones_stay(world, pg):
    w = world
    settings = w["settings"].model_copy(update={"retention_batch": 2})
    total = pg.execute("SELECT count(*) FROM ner_results").fetchone()[0]
    assert total > 2

    def purge():
        async def go():
            async with worker_engine(w["database_url"]):
                return await ner_store.purge(settings)

        return asyncio.run(go())

    assert purge() == 0
    pg.execute("UPDATE ner_results SET last_used_at = now() - interval '89 days'")
    assert purge() == 0
    sync(w, w["source"], layer="silver", mode="full")  # reads them: their time starts again
    drain(w)
    # The title is masked when the document is registered, so its row was not read here.
    young = "SELECT count(*) FROM ner_results WHERE last_used_at > now() - interval '1 hour'"
    read = pg.execute(young).fetchone()[0]
    assert 0 < read < total
    pg.execute("UPDATE ner_results SET last_used_at = last_used_at - interval '2 days'")
    assert purge() == total - read
    assert pg.execute("SELECT count(*) FROM ner_results").fetchone()[0] == read


def test_04_10_migration_round_trip(scratch_db):
    db = scratch_db
    heads = [line for line in db.run("heads").splitlines() if line.strip()]
    assert len(heads) == 1 and heads[0].startswith("339_0001")  # 0.2.6: 320b, 339 above it
    assert "ner_results" in db.tables()
    db.alembic("downgrade", "10_0003")
    assert "ner_results" not in db.tables()
    db.alembic("upgrade", "heads")
    assert "ner_results" in db.tables()
