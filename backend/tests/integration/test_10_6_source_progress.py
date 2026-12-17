"""10-6 (FOLLOWUP-310): a running run shows how far it is while it works, with the number of items
it will do, and a source says in which state its documents are."""

import uuid

import pytest

from ffcore.sources import engine
from ffcore.sources.base import SourceError
from tests.integration import sources_support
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
NAMES = ("a.md", "b.md", "c.md")


@pytest.fixture
def filled(src_world):
    w = src_world
    write_tree(w["root"], {name: document_text(name) for name in NAMES})
    # 320b: these runs are watched document by document; several at once is test_320b_*.
    w["source"] = create_fs_source(w, parallel_documents=1)["id"]
    return w


def status(w, client="admin"):
    return w[client].get(sources_url(w, f"/{w['source']}/document-status"))


def counts(w):
    body = status(w).json()
    assert sum(v for k, v in body.items() if k != "items") == body["items"]
    return {k: v for k, v in body.items() if v}


def latest(w, layer):
    return next(r for r in runs(w, w["source"]) if r["layer"] == layer)


def watch(monkeypatch, pg, name, source):
    """What the source's running run row says each time the engine function `name` starts on an
    item. Only this source's: a run another test left running in the same database is not it."""
    monkeypatch.setattr(engine, "PROGRESS_EVERY_S", 0)
    seen, real = [], getattr(engine, name)

    async def watched(*args, **kwargs):
        seen.append(
            pg.execute(
                "SELECT total, listed, jsonb_array_length(errors) FROM sync_runs"
                " WHERE status = 'running' AND data_source_id = %s",
                (source,),
            ).fetchone()
        )
        return await real(*args, **kwargs)

    monkeypatch.setattr(engine, name, watched)
    return seen


def test_10_6_a_run_shows_its_total_and_its_counters_while_it_works(filled, pg, monkeypatch):
    w = filled
    raw = watch(monkeypatch, pg, "_raw_item", w["source"])
    silver = watch(monkeypatch, pg, "_silver_item", w["source"])
    sync(w, w["source"])
    drain(w)
    assert raw == [(3, 0, 0), (3, 1, 0), (3, 2, 0)]
    # 327: silver finishes the first document alone, then the next ones after their group's
    # embedding call: the counters move when the group is done, still one per document.
    assert silver == [(3, 0, 0), (3, 1, 0), (3, 1, 0)]
    assert [(latest(w, x)["total"], latest(w, x)["listed"]) for x in ("raw", "silver")] == [
        (3, 3),
        (3, 3),
    ]


def test_10_6_a_silver_delta_counts_only_what_waits(filled):
    w = filled
    sync(w, w["source"])
    drain(w)
    write_tree(w["root"], {"b.md": document_text("b.md", "yeni")})
    sync(w, w["source"])
    drain(w)
    assert (latest(w, "silver")["mode"], latest(w, "silver")["total"]) == ("delta", 1)
    sync(w, w["source"], layer="silver", mode="full")
    drain(w)
    assert latest(w, "silver")["total"] == 3


def test_10_6_a_raw_delta_and_an_emptying_run_have_no_total(filled):
    w = filled
    sync(w, w["source"])
    drain(w)
    sync(w, w["source"], mode="delta")
    drain(w)
    assert (latest(w, "raw")["mode"], latest(w, "raw")["total"]) == ("delta", None)
    edit = {"schedule": {"kind": "manual"}}
    assert w["super"].patch(sources_url(w, f"/{w['source']}"), json=edit).status_code == 200
    assert w["admin"].post(sources_url(w, f"/{w['source']}/empty")).status_code == 202
    drain(w)
    assert (latest(w, "raw")["empty"], latest(w, "raw")["total"]) == (True, None)
    assert counts(w) == {}


def test_10_6_a_gold_run_shows_its_documents(filled, pg, monkeypatch):
    w = filled
    sync(w, w["source"])
    drain(w)
    monkeypatch.setattr(engine, "PROGRESS_EVERY_S", 0)
    seen, real = [], engine.ingest._gold

    async def watched(*args, **kwargs):
        seen.append(
            pg.execute(
                "SELECT total, listed, updated FROM sync_runs"
                " WHERE status = 'running' AND data_source_id = %s",
                (w["source"],),
            ).fetchone()
        )
        return await real(*args, **kwargs)

    monkeypatch.setattr(engine.ingest, "_gold", watched)
    sync(w, w["source"], layer="gold")
    drain(w)
    assert seen == [(3, 0, 0), (3, 1, 1), (3, 2, 2)]
    gold = latest(w, "gold")
    assert (gold["total"], gold["listed"], gold["updated"]) == (3, 3, 3)


def test_10_6_the_total_stays_over_the_slices(filled, pg):
    """The worker's slices: the second one counts on, the total is the first one's."""
    import asyncio

    from ffcore.knowledge import ingest, jobs
    from tests.converters import convert_without_weights

    w = filled
    sync(w, w["source"])
    # raw only: the silver message stays on the queue
    asyncio.run(
        engine.run_raw(
            uuid.UUID(w["sync_queue"].jobs.pop(0)[1]),
            settings=w["settings"],
            store=jobs.get_vector_store(w["settings"]),
            ingest_queue=w["ingest_queue"],
        )
    )
    seen = []
    while w["ingest_queue"].jobs:
        _, run_id = w["ingest_queue"].jobs.pop(0)
        asyncio.run(
            engine.run_layer(
                uuid.UUID(run_id),
                settings=w["settings"],
                store=jobs.get_vector_store(w["settings"]),
                embed_client=ingest.LocalEmbedClient(w["settings"]),
                convert=convert_without_weights,
                ingest_queue=w["ingest_queue"],
                slice_s=0.0,
            )
        )
        seen.append((latest(w, "silver")["total"], latest(w, "silver")["listed"]))
    assert seen == [(3, 1), (3, 2), (3, 3)]


def test_10_6_the_source_says_the_state_of_its_documents(filled, pg, monkeypatch):
    w = filled
    write_tree(w["root"], {f"{n}.md": document_text(n) for n in "defgh"})
    assert counts(w) == {}
    real = engine._silver_item

    async def some_fail(item, *args):
        if item.external_id == "d.md":  # before it has a document
            raise SourceError("item_malformed", "broken")
        if item.external_id == "e.md":
            raise SourceError("item_timeout", "slow")
        return await real(item, *args)

    monkeypatch.setattr(engine, "_silver_item", some_fail)
    sync(w, w["source"])
    drain(w)
    run = latest(w, "silver")
    assert (run["status"], len(run["errors"])) == ("completed", 2)
    assert counts(w) == {"items": 8, "indexed": 6, "failed": 1, "timeout": 1}

    def document(name, value):
        pg.execute(
            "UPDATE documents SET status = %s WHERE id ="
            " (SELECT document_id FROM source_items"
            " WHERE external_id = %s AND data_source_id = %s)",
            (value, name, w["source"]),
        )

    document("a.md", "failed")
    document("b.md", "skipped")
    document("c.md", "timeout")
    document("f.md", "embedding")
    # skipped before it was read: it never gets a document
    pg.execute(
        "UPDATE source_items SET document_id = NULL, raw_path = NULL, gate0_status = 'skipped'"
        " WHERE external_id = 'g.md' AND data_source_id = %s",
        (w["source"],),
    )
    assert counts(w) == {
        "items": 8,
        "indexed": 1,
        "skipped": 1,
        "failed": 2,
        "timeout": 2,
        "in_progress": 1,
        "not_loaded": 1,
    }
    # a new run takes the two again: until it fails them too, they wait
    sync(w, w["source"], layer="silver", mode="delta")
    assert counts(w)["in_progress"] == 3


@pytest.mark.parametrize(("slow", "state"), [(True, "timeout"), (False, "failed")])
def test_10_6_a_document_left_half_done_is_not_waiting(filled, monkeypatch, slow, state):
    """R-106-0001 MAJOR-1: the run gave the item up after its document was registered."""
    import asyncio

    w = filled
    real = engine.ingest.ingest_document

    async def gives_up(document_id, **kwargs):
        if len(seen) == 1:
            seen.append(document_id)
            if slow:
                await asyncio.sleep(60)
            raise RuntimeError("broken")
        seen.append(document_id)
        return await real(document_id, **kwargs)

    seen: list = []
    sync(w, w["source"])
    monkeypatch.setattr(engine.ingest, "ingest_document", gives_up)
    if slow:
        monkeypatch.setattr(engine.jobs, "ITEM_TIMEOUT_S", 8)
    drain(w)
    run = latest(w, "silver")
    assert (run["status"], run["listed"], len(run["errors"])) == ("completed", 3, 1)
    assert counts(w) == {"items": 3, "indexed": 2, state: 1}


def test_10_6_a_document_deleted_by_hand_is_not_loaded(filled, pg):
    w = filled
    sync(w, w["source"])
    drain(w)
    pg.execute(
        "UPDATE documents SET deleted_at = now() WHERE kb_id = %s AND filename LIKE '%%a.md'",
        (w["kb"],),
    )
    assert counts(w) == {"items": 3, "indexed": 2, "not_loaded": 1}


def test_10_6_who_reads_the_document_state(filled, make_project):
    w = filled
    assert status(w, "developer").status_code == 200  # the same reader as `items`
    assert status(w, "analyst").status_code == 403
    other = dict(w, project=str(make_project()))
    assert status(other, "super").status_code == 404  # the source of another project


def test_10_6_migration_round_trip(scratch_db):
    db = scratch_db

    def column():
        return db.conn.execute(
            "SELECT data_type, is_nullable FROM information_schema.columns"
            " WHERE table_name = 'sync_runs' AND column_name = 'total'"
        ).fetchone()

    heads = [line for line in db.run("heads").splitlines() if line.strip()]
    assert len(heads) == 1 and heads[0].startswith("320b_0001")
    assert column() == ("integer", "YES")
    db.alembic("downgrade", "10_0001")
    assert column() is None
    db.alembic("upgrade", "heads")
    assert column() == ("integer", "YES")
