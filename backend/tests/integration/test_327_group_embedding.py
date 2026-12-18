"""327 and 326 with the database: the multi-document paths embed in groups, with the same result.

A gold rebuild, a silver rebuild and a data source's silver run send the chunks of several
documents in one `/internal/embed` request (at most EMBED_BATCH_SIZE texts) instead of one
request a document. Every chunk still has the vector of its own text, the counters and the
progress are those of one document at a time, and a text that breaks the embedding call fails its
own document only: its error is on its row, the others are indexed, none is left out.
326: with INGEST_STEP_TIMING each document logs one line of step times, and the group its own.
"""

import asyncio
import logging
import uuid

import pytest

from ffcore.knowledge import ingest, jobs
from ffcore.knowledge.embed import FakeEmbedder
from tests.converters import convert_without_weights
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
COUNT = 10


class Requests:
    """The texts of every request to the embedding service; a text with `poison` breaks it."""

    def __init__(self, monkeypatch):
        self.sizes: list[int] = []
        self.texts: list[list[str]] = []
        self.poison: str | None = None
        # The service is away from this request on (an outage mid-run).
        self.down_after: int | None = None
        real = ingest.LocalEmbedClient.embed

        async def embed(client, texts):
            self.sizes.append(len(texts))
            self.texts.append(list(texts))
            if self.poison and any(self.poison in t for t in texts):
                raise RuntimeError("internal embed failed: 500")
            if self.down_after is not None and len(self.sizes) > self.down_after:
                raise RuntimeError("internal embed failed: 503")
            return await real(client, texts)

        monkeypatch.setattr(ingest.LocalEmbedClient, "embed", embed)


@pytest.fixture
def requests(monkeypatch):
    return Requests(monkeypatch)


def load(w, count=COUNT, poison_at=None):
    files = {
        f"b{n:02d}.md": document_text(f"Belge {n}", "zehir" if n == poison_at else f"isaret{n}x")
        for n in range(count)
    }
    write_tree(w["root"], files)
    # 320b: these runs are watched document by document; several at once is test_320b_*.
    source = create_fs_source(w, schedule={"kind": "manual"}, parallel_documents=1)
    response = w["admin"].put(
        sources_url(w, f"/{source['id']}/acl-mappings"),
        json={"mappings": [{"external_group": "*", "role": "analyst"}]},
    )
    assert response.status_code == 200, response.text
    sync(w, source["id"])
    return source, drain(w)


def rebuild(w, layer, **over):
    config = w["settings"]
    options = {"full": True, **over}
    if layer == "silver":
        options["convert"] = convert_without_weights
    return asyncio.run(
        getattr(ingest, f"reindex_{layer}")(
            uuid.UUID(w["kb"]),
            settings=config,
            store=jobs.get_vector_store(config),
            embed_client=ingest.LocalEmbedClient(config),
            **options,
        )
    )


def states(pg, kb):
    """file name → (document status, the code of its error)."""
    return {
        name: (status, (error or "").split(":")[0])
        for name, status, error in pg.execute(
            "SELECT filename, status, error FROM documents"
            " WHERE kb_id = %s AND deleted_at IS NULL ORDER BY filename",
            (kb,),
        ).fetchall()
    }


def assert_own_vectors(pg, w):
    """Every searchable chunk holds the vector of its own text (FAKE_EMBED is deterministic)."""
    fake = FakeEmbedder(w["settings"].embed_model, w["settings"].embed_dim)
    rows = pg.execute(
        "SELECT text, embedding::text, sparse FROM chunks WHERE kb_id = %s"
        " AND chunk_status <> 'skipped'",
        (w["kb"],),
    ).fetchall()
    assert len(rows) >= COUNT - 1
    for text, vector, sparse in rows:
        expected = fake.encode([text])
        assert [float(x) for x in vector.strip("[]").split(",")] == pytest.approx(
            expected.dense[0], abs=1e-6
        )
        assert {int(k): v for k, v in sparse.items()} == pytest.approx(expected.sparse[0])


def drop_vectors(pg, w):
    """Without stored vectors a gold rebuild embeds every chunk again."""
    pg.execute("DELETE FROM chunks WHERE kb_id = %s", (w["kb"],))


# --- 327: fewer requests, the same vectors -----------------------------------------------------


def test_327_a_source_silver_run_embeds_its_documents_together(src_world, pg, requests):
    w = src_world
    _, (_, silver) = load(w)
    assert (silver["status"], silver["listed"], silver["added"]) == ("completed", COUNT, COUNT)
    assert requests.sizes and len(requests.sizes) < COUNT and max(requests.sizes) <= 64
    assert set(states(pg, w["kb"]).values()) == {("indexed", "")}
    assert_own_vectors(pg, w)


@pytest.mark.parametrize("layer", ["gold", "silver"])
def test_327_a_rebuild_embeds_its_documents_together(src_world, pg, requests, layer):
    w = src_world
    load(w)
    drop_vectors(pg, w)
    requests.sizes.clear()
    seen = []

    async def progress(report):
        seen.append((report.documents, report.failed))

    report = rebuild(w, layer, on_progress=progress)
    assert (report.documents, report.failed, report.position) == (COUNT, 0, None)
    assert report.embedded == sum(requests.sizes) and report.embedded >= COUNT - 1
    assert len(requests.sizes) < COUNT and max(requests.sizes) <= 64
    # The progress is still one document at a time, in order.
    assert seen == [(n, 0) for n in range(1, COUNT + 1)]
    assert set(states(pg, w["kb"]).values()) == {("indexed", "")}
    assert_own_vectors(pg, w)


def test_327_a_gold_rebuild_shows_each_document_before_the_next_one(src_world, pg, monkeypatch):
    """The gold rebuild embeds ahead, then does its documents one by one as before (10-5)."""
    w = src_world
    load(w, 4)
    drop_vectors(pg, w)
    seen, real, done = [], ingest._gold, []

    async def gold(document_id, **kwargs):
        seen.append(len(done))
        return await real(document_id, **kwargs)

    async def progress(report):
        done.append(report.documents)

    monkeypatch.setattr(ingest, "_gold", gold)
    rebuild(w, "gold", on_progress=progress)
    assert seen == [0, 1, 2, 3]


def test_327_vectors_reused_by_text_are_not_asked_for(src_world, pg, requests):
    w = src_world
    load(w)
    requests.sizes.clear()
    report = rebuild(w, "gold")
    assert (report.embedded, requests.sizes) == (0, [])
    assert report.reused >= COUNT - 1


# --- 327: one document's error stays its own -----------------------------------------------------


@pytest.mark.parametrize("layer", ["gold", "silver"])
def test_327_a_text_that_breaks_the_group_fails_only_its_document(src_world, pg, requests, layer):
    w = src_world
    load(w, poison_at=3)
    drop_vectors(pg, w)
    requests.poison = "zehir"
    report = rebuild(w, layer)
    assert (report.documents, report.failed) == (COUNT, 1)
    assert set(report.errors.values()) == {"embedding_failed"}
    found = states(pg, w["kb"])
    bad = [name for name in found if name.endswith("b03.md")]
    assert [found.pop(name) for name in bad] == [("failed", "embedding_failed")]
    assert set(found.values()) == {("indexed", "")} and len(found) == COUNT - 1


def test_327_a_source_silver_run_names_the_document_that_breaks_the_group(src_world, pg, requests):
    w = src_world
    requests.poison = "zehir"
    _, (_, silver) = load(w, poison_at=3)
    assert (silver["status"], silver["listed"]) == ("completed", COUNT)
    assert [(e["external_id"], e["code"]) for e in silver["errors"]] == [
        ("b03.md", "embedding_failed")
    ]
    assert silver["added"] == COUNT - 1
    found = states(pg, w["kb"])
    assert sorted(found.values()).count(("indexed", "")) == COUNT - 1


def test_327_a_skipped_document_between_does_not_stop_the_group(src_world, pg, requests):
    """A document Kapı 1 refuses ends in its first half; the others still embed together."""
    w = src_world
    files = {f"b{n:02d}.md": document_text(f"Belge {n}", f"isaret{n}x") for n in range(COUNT)}
    files["b05.md"] = "kisa"
    write_tree(w["root"], files)
    # 320b: these runs are watched document by document; several at once is test_320b_*.
    source = create_fs_source(w, schedule={"kind": "manual"}, parallel_documents=1)
    sync(w, source["id"])
    _, silver = drain(w)
    assert (silver["status"], silver["listed"]) == ("completed", COUNT)
    found = states(pg, w["kb"])
    assert found.pop(next(n for n in found if n.endswith("b05.md")))[0] == "skipped"
    assert set(found.values()) == {("indexed", "")}
    assert len(requests.sizes) < COUNT - 1


# --- R-327-0001 ----------------------------------------------------------------------------------


def test_327_an_outage_mid_group_stops_a_rebuild_with_none_half_done(src_world, pg, requests):
    """MAJOR-2: the first document goes alone, the next nine wait for their group; the embedding
    service goes away. Five fail in a row and the rebuild stops (04-8); the four still waiting are
    `failed` with `run_stopped`, in the report and its errors: none is left `gated` unsaid."""
    w = src_world
    load(w)
    drop_vectors(pg, w)  # else every vector is reused and nothing is asked
    requests.sizes.clear()
    requests.down_after = 1
    with pytest.raises(ingest.ReindexStopped) as stopped:
        rebuild(w, "silver")
    report = stopped.value.report
    assert (report.documents, report.failed) == (COUNT, COUNT - 1)
    codes = sorted(report.errors.values())
    assert codes == ["embedding_failed"] * 5 + ["run_stopped"] * 4
    found = states(pg, w["kb"])
    assert sorted(found.values()) == sorted(
        [("indexed", "")] + [("failed", "embedding_failed")] * 5 + [("failed", "run_stopped")] * 4
    )


def test_327_an_outage_mid_group_stops_a_source_run_with_every_item_named(src_world, pg, requests):
    w = src_world
    requests.down_after = 1
    source, (_, silver) = load(w)
    assert silver == {"status": "failed", "error": "embedding_failed"}
    run = next(r for r in runs(w, source["id"]) if r["layer"] == "silver")
    assert (run["listed"], run["added"]) == (COUNT, 1)
    # The items' errors; the run's own (no item) names why it stopped, as in 04-8.
    codes = sorted(e["code"] for e in run["errors"] if e["external_id"] is not None)
    assert codes == ["embedding_failed"] * 5 + ["run_stopped"] * 4
    found = states(pg, w["kb"])
    assert "gated" not in {status for status, _ in found.values()}
    assert sorted(found.values()).count(("failed", "run_stopped")) == 4


def test_327_a_big_document_is_not_embedded_in_the_time_of_the_one_before(src_world, pg, requests):
    """MINOR-1: gold embeds ahead within the first document's own time. A document whose texts do
    not fit what is left of the group is not taken ahead: it is embedded in its own group."""
    w = src_world
    files = {f"b{n:02d}.md": document_text(f"Belge {n}", f"isaret{n}x") for n in range(3)}
    files["b01.md"] = "\n\n".join(document_text(f"Bolum {n}", f"buyuk{n}x") for n in range(12))
    write_tree(w["root"], files)
    # 320b: these runs are watched document by document; several at once is test_320b_*.
    source = create_fs_source(w, schedule={"kind": "manual"}, parallel_documents=1)
    sync(w, source["id"])
    drain(w)
    drop_vectors(pg, w)
    requests.sizes.clear()
    requests.texts.clear()
    w["settings"] = w["settings"].model_copy(update={"embed_batch_size": 4})
    report = rebuild(w, "gold")
    assert (report.documents, report.failed) == (3, 0)

    def big(texts):
        return [("buyuk" in t) for t in texts]

    # The small document before it goes alone, never with the big one's texts.
    assert not any(big(requests.texts[0])), requests.sizes
    assert [texts for texts in requests.texts if len(set(big(texts))) > 1] == []
    assert max(requests.sizes) <= 4


# --- 326: the step timing log --------------------------------------------------------------------


def same(shown: str, real: str) -> bool:
    """An id in a log line: the scrubber masks digit runs that look like a card number with `*`
    (a random id has them now and then); everything else is the id itself."""
    return len(shown) == len(real) and all(a in (b, "*") for a, b in zip(shown, real, strict=True))


def lines(caplog, start):
    return [r.getMessage() for r in caplog.records if r.getMessage().startswith(start)]


@pytest.mark.parametrize("on", [True, False])
def test_326_a_source_silver_run_logs_each_document_and_the_group(src_world, pg, caplog, on):
    w = src_world
    w["settings"] = w["settings"].model_copy(update={"ingest_step_timing": on})
    with caplog.at_level(logging.INFO, logger="ffcore.knowledge.ingest"):
        load(w)
    steps, groups = lines(caplog, "ingest_steps "), lines(caplog, "ingest_embed_group ")
    if not on:
        assert (steps, groups) == ([], [])
        return
    ids = sorted(
        str(i) for (i,) in pg.execute("SELECT id FROM documents WHERE kb_id = %s", (w["kb"],))
    )
    assert len(steps) == COUNT
    shown = sorted(line.split()[1].removeprefix("document=") for line in steps)
    assert all(same(a, b) for a, b in zip(shown, ids, strict=True)), (shown, ids)
    named = sorted(",".join(line.split("documents=")[1] for line in groups).split(","))
    assert all(same(a, b) for a, b in zip(named, ids, strict=True)), (named, ids)
    group_ids = {line.split()[1].removeprefix("group=") for line in groups}
    assert {line.rsplit("group=", 1)[1] for line in steps} <= group_ids
    for line in steps + groups:
        assert "Belge" not in line and ".md" not in line and "isaret" not in line


def test_326_the_api_path_logs_its_one_document(src_world, pg, caplog):
    w = src_world
    w["settings"] = w["settings"].model_copy(update={"ingest_step_timing": True})
    load(w, 1)
    (document_id,) = pg.execute("SELECT id FROM documents WHERE kb_id = %s", (w["kb"],)).fetchone()
    config = w["settings"]
    caplog.clear()  # the lines of the source run before
    with caplog.at_level(logging.INFO, logger="ffcore.knowledge.ingest"):
        asyncio.run(
            ingest.ingest_document(
                document_id,
                settings=config,
                store=jobs.get_vector_store(config),
                embed_client=ingest.LocalEmbedClient(config),
                convert=convert_without_weights,
            )
        )
    (line,) = lines(caplog, "ingest_steps ")
    assert line.startswith(f"ingest_steps document={document_id} convert_ms=")
    assert line.endswith(" group=-")
    fields = dict(part.split("=") for part in line.split()[2:-1])
    assert set(fields) == {f"{s}_ms" for s in ("convert", "mask", "chunk", "embed", "db", "vector")}
