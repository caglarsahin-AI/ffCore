"""320b with the database: a data source's documents several at a time, with the same result.

`data_sources.parallel_documents` (1..8, default 3, existing sources included) is how many
documents of the source a silver or gold run works on at once; a knowledge base rebuild takes the
value of each document's source, 1 for a document without one. With 1 and with 3 the same corpus
ends with the same document states, chunks, vectors and copy decisions (`duplicate_of`); the
counters `reused` and `embedded` may split differently (a chunk's vector is taken over from
another document only once that one is written), the vectors are the same.
"""

import asyncio
import logging
import time
import uuid

import pytest

from ffcore.knowledge import embed_group, ingest, jobs
from ffcore.sources import engine
from tests.converters import convert_without_weights
from tests.integration import sources_support
from tests.integration.engines import worker_engine
from tests.integration.sources_support import (
    create_fs_source,
    document_text,
    drain,
    runs,
    sources_url,
    sync,
    write_tree,
)

src_world = sources_support.src_world

# Two pairs of copies: the copy decision depends on which of the two was decided first.
TEXTS = {
    **{f"b{n:02d}.md": document_text(f"Belge {n}", f"isaret{n}x") for n in range(10)},
    "c01.md": document_text("Kopya", "ayni metin bir"),
    "c02.md": document_text("Kopya", "ayni metin bir"),
    "d01.md": document_text("Ikinci kopya", "ayni metin iki"),
    "d02.md": document_text("Ikinci kopya", "ayni metin iki"),
}


def in_worker(w, work):
    async def go():
        async with worker_engine(w["database_url"]):
            return await work()

    return asyncio.run(go())


def load(w, width, files=TEXTS):
    write_tree(w["root"], files)
    source = create_fs_source(w, schedule={"kind": "manual"}, parallel_documents=width)
    assert source["parallel_documents"] == width
    response = w["admin"].put(
        sources_url(w, f"/{source['id']}/acl-mappings"),
        json={"mappings": [{"external_group": "*", "role": "analyst"}]},
    )
    assert response.status_code == 200, response.text
    sync(w, source["id"])
    drain(w)
    return source


def set_width(w, source, width):
    response = w["admin"].patch(
        sources_url(w, f"/{source['id']}"), json={"parallel_documents": width}
    )
    assert response.status_code == 200, response.text
    assert response.json()["parallel_documents"] == width


def base(filename):
    """A source document's name is under its share (`paylasim/b00.md`)."""
    return filename.rsplit("/", 1)[-1]


def snapshot(pg, kb):
    """Everything a run decides, by file name: state, copy, chunks with their vectors."""
    names = {
        id_: base(filename)
        for id_, filename in pg.execute(
            "SELECT id, filename FROM documents WHERE kb_id = %s AND deleted_at IS NULL", (kb,)
        ).fetchall()
    }
    documents = {
        base(filename): (status, (error or "").split(":")[0], names.get(duplicate_of), text_hash)
        for filename, status, error, duplicate_of, text_hash in pg.execute(
            "SELECT filename, status, error, duplicate_of, text_hash FROM documents"
            " WHERE kb_id = %s AND deleted_at IS NULL",
            (kb,),
        ).fetchall()
    }
    chunks = sorted(
        (base(row[0]), *row[1:])
        for row in pg.execute(
            "SELECT d.filename, c.ordinal, c.text, c.chunk_status, c.embedding::text,"
            " c.sparse::text"
            " FROM chunks c JOIN documents d ON d.id = c.document_id"
            " WHERE c.kb_id = %s AND d.deleted_at IS NULL",
            (kb,),
        ).fetchall()
    )
    return documents, chunks


def settled(documents):
    """Every document indexed, but a copy: that one is skipped and names the one it copies."""
    return all(
        state == "indexed" if copy_of is None else state == "skipped"
        for state, _, copy_of, _ in documents.values()
    )


def silver_run(w, source, mode="full"):
    sync(w, source["id"], layer="silver", mode=mode)
    drain(w)
    return [r for r in runs(w, source["id"]) if r["layer"] == "silver"][0]


# --- the field --------------------------------------------------------------------------------


def test_320b_a_new_source_works_on_three_documents_at_once(src_world):
    w = src_world
    source = create_fs_source(w, schedule={"kind": "manual"})
    assert source["parallel_documents"] == 3
    got = w["admin"].get(sources_url(w, f"/{source['id']}")).json()
    assert got["parallel_documents"] == 3


def test_320b_an_existing_source_gets_three(src_world, pg):
    """The migration's default: a row written without the column (as before 320b) holds 3."""
    w = src_world
    source = create_fs_source(w, schedule={"kind": "manual"})
    default = pg.execute(
        "SELECT column_default, is_nullable FROM information_schema.columns"
        " WHERE table_name = 'data_sources' AND column_name = 'parallel_documents'"
    ).fetchone()
    assert default == ("3", "NO")
    pg.execute(
        "UPDATE data_sources SET parallel_documents = DEFAULT WHERE id = %s", (source["id"],)
    )
    assert w["admin"].get(sources_url(w, f"/{source['id']}")).json()["parallel_documents"] == 3


@pytest.mark.parametrize("value", [0, 9])
def test_320b_out_of_one_to_eight_is_refused(src_world, pg, value):
    w = src_world
    body = {
        "key": "disi",
        "name": "x",
        "kb_id": w["kb"],
        "kind": "fs",
        "config": {"root": "paylasim"},
    }
    response = w["super"].post(sources_url(w), json={**body, "parallel_documents": value})
    assert response.status_code == 422
    source = create_fs_source(w, schedule={"kind": "manual"})
    response = w["admin"].patch(
        sources_url(w, f"/{source['id']}"), json={"parallel_documents": value}
    )
    assert response.status_code == 422
    with pytest.raises(Exception, match="parallel_documents"):
        pg.execute(
            "UPDATE data_sources SET parallel_documents = %s WHERE id = %s", (value, source["id"])
        )


def test_320b_it_changes_on_a_source_that_has_read(src_world):
    """Unlike the text filter, it is how a run works, not what it writes: it changes any time."""
    w = src_world
    source = load(w, 1, {"b00.md": TEXTS["b00.md"]})
    got = w["admin"].get(sources_url(w, f"/{source['id']}")).json()
    assert got["text_filter_locked"] is True
    set_width(w, source, 5)


# --- the same result with 1 and with 3 --------------------------------------------------------


def test_320b_one_and_three_give_the_same_documents_chunks_vectors_and_copies(src_world, pg):
    w = src_world
    source = load(w, 1)
    first = snapshot(pg, w["kb"])
    documents, chunks = first
    assert len(documents) == len(TEXTS)
    assert documents["c02.md"][2] == "c01.md" and documents["c01.md"][2] is None
    assert documents["d02.md"][2] == "d01.md" and documents["d01.md"][2] is None
    # The same corpus again, with one and with three at a time: the same everything.
    assert silver_run(w, source)["status"] == "completed"
    one = snapshot(pg, w["kb"])
    set_width(w, source, 3)
    assert silver_run(w, source)["status"] == "completed"
    three = snapshot(pg, w["kb"])
    assert three == one == first


@pytest.mark.parametrize("layer", ["silver", "gold"])
def test_320b_a_rebuild_with_three_gives_what_one_gives(src_world, pg, layer):
    w = src_world
    source = load(w, 1)
    config = w["settings"]

    def rebuild():
        options = {"convert": convert_without_weights} if layer == "silver" else {}
        return in_worker(
            w,
            lambda: getattr(ingest, f"reindex_{layer}")(
                uuid.UUID(w["kb"]),
                full=True,
                settings=config,
                store=jobs.get_vector_store(config),
                embed_client=ingest.LocalEmbedClient(config),
                **options,
            ),
        )

    one = rebuild()
    before = snapshot(pg, w["kb"])
    set_width(w, source, 3)
    three = rebuild()
    assert snapshot(pg, w["kb"]) == before
    # A copy has no gold of its own: the gold rebuild goes over the two pairs' first ones only.
    expected = len(TEXTS) if layer == "silver" else len(TEXTS) - 2
    assert (three.documents, three.failed) == (one.documents, one.failed) == (expected, 0)
    # The split between reused and embedded may differ; the sum is the same chunks.
    assert three.reused + three.embedded == one.reused + one.embedded


def slow_first_copies(monkeypatch, seconds=1.0):
    """The first copy of each pair converts slowly: with three at a time its later twin would
    otherwise decide first, and be the one the other is a copy of."""

    def convert(path, filename, settings):
        if filename.endswith(("c01.md", "d01.md")):
            time.sleep(seconds)
        return convert_without_weights(path, filename, settings)

    monkeypatch.setattr(sources_support, "convert_without_weights", convert)
    return convert


def test_320b_a_copy_decided_side_by_side_is_the_one_of_one_at_a_time(src_world, pg, monkeypatch):
    w = src_world
    slow_first_copies(monkeypatch)
    load(w, 3)
    documents, _ = snapshot(pg, w["kb"])
    assert documents["c02.md"][2] == "c01.md" and documents["c01.md"][2] is None
    assert documents["d02.md"][2] == "d01.md" and documents["d01.md"][2] is None
    assert settled(documents)


def test_320b_a_kb_rebuild_decides_copies_in_order_too(src_world, pg, monkeypatch):
    w = src_world
    load(w, 3)
    before = snapshot(pg, w["kb"])
    convert = slow_first_copies(monkeypatch)
    config = w["settings"]
    in_worker(
        w,
        lambda: ingest.reindex_silver(
            uuid.UUID(w["kb"]),
            full=True,
            settings=config,
            store=jobs.get_vector_store(config),
            embed_client=ingest.LocalEmbedClient(config),
            convert=convert,
        ),
    )
    assert snapshot(pg, w["kb"]) == before


def test_320b_a_kb_rebuild_takes_each_documents_source_value_and_one_without(src_world, pg):
    w = src_world
    source = load(w, 4, {"b00.md": TEXTS["b00.md"], "b01.md": TEXTS["b01.md"]})
    ids = [i for (i,) in pg.execute("SELECT id FROM documents WHERE kb_id = %s", (w["kb"],))]
    lanes = in_worker(w, lambda: ingest.document_lanes(uuid.UUID(w["kb"])))
    assert {lanes[i] for i in ids} == {(uuid.UUID(source["id"]), 4)}
    assert lanes.get(uuid.uuid4(), ingest.ahead.ONE) == ingest.ahead.ONE


# --- what a run guarantees, three at a time ----------------------------------------------------


def test_320b_a_failing_document_fails_alone(src_world, pg, monkeypatch):
    w = src_world
    real = ingest.LocalEmbedClient.embed

    async def embed(client, texts):
        if any("isaret4x" in t for t in texts):
            raise RuntimeError("internal embed failed: 500")
        return await real(client, texts)

    monkeypatch.setattr(ingest.LocalEmbedClient, "embed", embed)
    source = load(w, 3)
    documents, _ = snapshot(pg, w["kb"])
    assert documents["b04.md"][:2] == ("failed", "embedding_failed")
    assert settled({name: d for name, d in documents.items() if name != "b04.md"})
    run = [r for r in runs(w, source["id"]) if r["layer"] == "silver"][0]
    assert (run["listed"], len(run["errors"])) == (len(TEXTS), 1)


def test_320b_a_document_over_its_time_gives_up_its_turn(src_world, pg, monkeypatch):
    """K-106-0070 (2) with the database: c01 never ends and is given up after its own limit; the
    documents behind it, waiting for its turn beside it, go on and are counted in order."""
    w = src_world
    real = engine._silver_item

    async def item(row, *args, **kwargs):
        if row.external_id == "c01.md":
            await asyncio.sleep(60)
        return await real(row, *args, **kwargs)

    monkeypatch.setattr(engine, "_silver_item", item)
    monkeypatch.setattr(jobs, "ITEM_TIMEOUT_S", 3)
    source = load(w, 3)
    run = [r for r in runs(w, source["id"]) if r["layer"] == "silver"][0]
    assert run["status"] == "completed"
    assert (run["listed"], run["added"]) == (len(TEXTS), len(TEXTS) - 1)
    assert [(e["external_id"], e["code"]) for e in run["errors"]] == [("c01.md", "item_timeout")]
    documents, _ = snapshot(pg, w["kb"])
    assert "c01.md" not in documents or documents["c01.md"][0] != "indexed"
    others = {name: d for name, d in documents.items() if name != "c01.md"}
    assert len(others) == len(TEXTS) - 1 and settled(others)
    # c01 never decided: its twin owns the text; the other pair is decided as with one at a time.
    assert others["c02.md"][2] is None and others["d02.md"][2] == "d01.md"


def test_320b_infrastructure_errors_in_a_row_stop_the_run(src_world, pg, monkeypatch):
    w = src_world

    async def down(client, texts):
        raise ingest.EmbeddingFailed("embedding service down")

    write_tree(w["root"], TEXTS)
    monkeypatch.setattr(ingest.LocalEmbedClient, "embed", down)
    source = create_fs_source(w, schedule={"kind": "manual"}, parallel_documents=3)
    sync(w, source["id"])
    drain(w)
    run = [r for r in runs(w, source["id"]) if r["layer"] == "silver"][0]
    assert run["status"] == "failed"
    # Five recorded in a row, then nothing more is started; the ones begun beside them end and
    # are counted as they ended (R-327-0002), and the next run takes every one of them again.
    most = ingest.MAX_INFRASTRUCTURE_ERRORS + 3 - 1
    assert ingest.MAX_INFRASTRUCTURE_ERRORS <= run["listed"] <= most
    # One entry per document counted; the run's own error has no external_id.
    assert len([e for e in run["errors"] if e.get("external_id")]) == run["listed"]
    open_items = pg.execute(
        "SELECT count(*) FROM source_items WHERE data_source_id = %s AND silver_hash IS NULL",
        (source["id"],),
    ).fetchone()[0]
    assert open_items == len(TEXTS)


def test_320b_a_cancel_finishes_the_begun_ones_and_starts_no_more(src_world, pg, monkeypatch):
    w = src_world
    write_tree(w["root"], TEXTS)
    source = create_fs_source(w, schedule={"kind": "manual"}, parallel_documents=3)
    sync(w, source["id"])
    asked = 0
    real = engine._cancel_requested

    async def cancel(run_id):
        nonlocal asked
        asked += 1
        return asked >= 2 or await real(run_id)

    monkeypatch.setattr(engine, "_cancel_requested", cancel)
    drain(w)
    run = [r for r in runs(w, source["id"]) if r["layer"] == "silver"][0]
    assert run["status"] == "cancelled"
    done = pg.execute(
        "SELECT count(*) FROM documents WHERE kb_id = %s AND status = 'indexed'", (w["kb"],)
    ).fetchone()[0]
    # Every begun document was finished and counted; none after them was begun.
    assert run["listed"] == done < len(TEXTS)
    assert done <= 2 + 3


def test_320b_slices_go_on_where_they_stood(src_world, pg, monkeypatch):
    w = src_world
    monkeypatch.setattr(jobs, "SLICE_S", 0)
    source = load(w, 3)
    run = [r for r in runs(w, source["id"]) if r["layer"] == "silver"][0]
    assert run["status"] == "completed"
    assert (run["listed"], run["added"]) == (len(TEXTS), len(TEXTS))
    documents, _ = snapshot(pg, w["kb"])
    assert len(documents) == len(TEXTS)
    assert settled(documents)


def test_320b_one_timing_line_a_document(src_world, pg, caplog):
    w = src_world
    w["settings"] = w["settings"].model_copy(update={"ingest_step_timing": True})
    with caplog.at_level(logging.INFO, logger="ffcore.knowledge.ingest"):
        load(w, 3)
    steps = [r.getMessage() for r in caplog.records if r.getMessage().startswith("ingest_steps ")]
    assert len(steps) == len(TEXTS)
    assert len({line.split()[1] for line in steps}) == len(TEXTS)


def test_320b_the_group_wait_still_bounds_a_silver_group(src_world, pg, monkeypatch):
    """327's limit (K-106-0076) with three at a time: a group is sent at the latest after it."""
    w = src_world
    monkeypatch.setattr(embed_group, "GROUP_WAIT_S", 0)
    load(w, 3)
    documents, _ = snapshot(pg, w["kb"])
    assert settled(documents)


# --- the Installation page (K-106-0097 (2)) ---------------------------------------------------


def installed_width(w):
    response = w["admin"].get("/api/v1/installation")
    assert response.status_code == 200, response.text
    conversion = response.json()["conversion"]
    assert conversion["threads_total"] == conversion["parallel_documents"] * conversion["threads"]
    return conversion["parallel_documents"]


def active_widest(pg):
    """The sources of the whole installation count, those other tests left in this database too."""
    return pg.execute(
        "SELECT max(parallel_documents) FROM data_sources"
        " WHERE deleted_at IS NULL AND status = 'active'"
    ).fetchone()[0]


def test_320b_installation_shows_the_widest_active_source(src_world, pg):
    w = src_world
    assert installed_width(w) == (active_widest(pg) or 1)  # no active source: 1
    paused = create_fs_source(w, key="yedi", parallel_documents=8)
    response = w["admin"].patch(sources_url(w, f"/{paused['id']}"), json={"status": "paused"})
    assert response.status_code == 200, response.text
    deleted = create_fs_source(w, key="sekiz", parallel_documents=8)
    response = w["super"].delete(sources_url(w, f"/{deleted['id']}"))
    assert response.status_code in (200, 202, 204), response.text
    # A paused or deleted source converts nothing: it does not count.
    if (active_widest(pg) or 1) < 8:
        assert installed_width(w) < 8
    create_fs_source(w, key="iki", parallel_documents=2)
    create_fs_source(w, key="bes", parallel_documents=8)
    assert installed_width(w) == 8 == active_widest(pg)
