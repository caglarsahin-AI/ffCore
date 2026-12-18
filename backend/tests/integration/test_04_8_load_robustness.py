"""04-8: what the first large load on 0.2.4 found (BUG-299, BUG-300, BUG-301, BUG-302).

A document that did not get into the search is an error of the run and, when the vector store or
the embedding service was the reason, is taken again by the next delta; five of them in a row end
the run; one document never ends a rebuild; NUL and lone surrogates do not reach silver or the
database; gold does not bring back the text of an older version.
"""

import asyncio
import json
import uuid
from email.message import EmailMessage
from pathlib import Path

import pytest

from ffcore.knowledge import ingest, jobs
from ffcore.knowledge.convert.types import failed
from ffcore.knowledge.vectorstore.base import VectorStoreError
from tests.converters import convert_without_weights
from tests.integration import sources_support, test_16_1_attachments
from tests.integration.sources_support import (
    create_fs_source,
    document_text,
    drain,
    found,
    runs,
    sources_url,
    sync,
    write_tree,
)

src_world = sources_support.src_world
issues = test_16_1_attachments.issues
RECENT = test_16_1_attachments.RECENT


def load(w, count):
    """A source with `count` files, its raw and silver runs done."""
    files = {f"b{n}.md": document_text(f"Belge {n}", f"isaret{n}x") for n in range(count)}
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


class Switch:
    """Breaks the vector store's publication or the embedding client while `on`."""

    def __init__(self, monkeypatch, settings):
        self.on = None
        store_class = type(jobs.get_vector_store(settings))
        publish, embed = store_class.upsert, ingest.LocalEmbedClient.embed

        async def upsert(store, chunks):
            if self.on == "store":
                raise VectorStoreError("vector_store_error", "Qdrant PUT /points: 500")
            if self.on == "refused":
                raise VectorStoreError("vector_store_rejected", "Qdrant PUT /points: 413")
            return await publish(store, chunks)

        remove = store_class.delete_by_document

        async def delete(store, document_id):
            if self.on == "delete":
                raise VectorStoreError("vector_store_error", "Qdrant POST /points/delete: 500")
            return await remove(store, document_id)

        async def vectors(client, texts):
            if self.on == "embedding":
                raise RuntimeError("internal embed failed: 503")
            return await embed(client, texts)

        monkeypatch.setattr(store_class, "upsert", upsert)
        monkeypatch.setattr(store_class, "delete_by_document", delete)

        async def delete_in_kb(store, kb_id, document_id):  # FOLLOWUP-331: Qdrant's own path
            return await delete(store, document_id)

        monkeypatch.setattr(store_class, "delete_document_in_kb", delete_in_kb)
        monkeypatch.setattr(ingest.LocalEmbedClient, "embed", vectors)


@pytest.fixture
def switch(src_world, monkeypatch):
    return Switch(monkeypatch, src_world["settings"])


def items(pg, source):
    """external id → (silver is done, document status, the code of its error)."""
    return {
        name: (hash_ is not None and hash_ == content, status, (error or "").split(":")[0])
        for name, hash_, content, status, error in pg.execute(
            "SELECT i.external_id, i.silver_hash, i.content_hash, d.status, d.error"
            " FROM source_items i LEFT JOIN documents d ON d.id = i.document_id"
            " WHERE i.data_source_id = %s ORDER BY i.external_id",
            (source["id"],),
        ).fetchall()
    }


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


# --- 1, 2: errors of the store and of the embedding service -----------------------------------


@pytest.mark.parametrize(
    ("broken", "code"), [("store", "vector_store_error"), ("embedding", "embedding_failed")]
)
def test_04_8_a_document_that_was_not_indexed_is_an_error_and_is_taken_again(
    src_world, pg, switch, broken, code
):
    w = src_world
    switch.on = broken
    source, (_, silver) = load(w, 3)
    assert (silver["status"], silver["listed"]) == ("completed", 3)
    assert (silver["added"], silver["updated"]) == (0, 0)
    assert [(e["external_id"], e["code"]) for e in silver["errors"]] == [
        (f"b{n}.md", code) for n in range(3)
    ]
    assert not any(done for done, _, _ in items(pg, source).values())
    states = pg.execute(
        "SELECT DISTINCT status, split_part(error, ':', 1) FROM documents WHERE kb_id = %s",
        (w["kb"],),
    ).fetchall()
    assert states == [("failed", code)]

    switch.on = None
    sync(w, source["id"], layer="silver", mode="delta")
    (again,) = drain(w)
    assert (again["listed"], again["errors"]) == (3, [])
    assert set(items(pg, source).values()) == {(True, "indexed", "")}
    assert found(w, "analyst", "isaret1x")


def test_04_8_a_full_run_opens_an_item_that_was_done_before(src_world, pg, switch):
    w = src_world
    source, _ = load(w, 2)
    assert set(items(pg, source).values()) == {(True, "indexed", "")}
    switch.on = "store"
    sync(w, source["id"], layer="silver", mode="full")
    (full,) = drain(w)
    assert len(full["errors"]) == 2 and full["updated"] == 0
    switch.on = None
    sync(w, source["id"], layer="silver", mode="delta")
    (again,) = drain(w)
    assert (again["listed"], again["updated"]) == (2, 2)
    assert set(items(pg, source).values()) == {(True, "indexed", "")}


# --- 3: the early stop -------------------------------------------------------------------------


def test_04_8_five_errors_in_a_row_end_the_run_and_leave_the_rest(src_world, pg, switch):
    w = src_world
    switch.on = "store"
    source, (_, silver) = load(w, 8)
    assert silver == {"status": "failed", "error": "vector_store_error"}
    run = next(r for r in runs(w, source["id"]) if r["layer"] == "silver")
    assert (run["status"], run["error"], run["listed"]) == ("failed", "vector_store_error", 5)
    states = items(pg, source)
    assert [states[f"b{n}.md"][1] for n in range(8)] == ["failed"] * 5 + [None] * 3

    switch.on = None
    sync(w, source["id"], layer="silver", mode="delta")
    (again,) = drain(w)
    assert (again["status"], again["listed"]) == ("completed", 8)

    switch.on = "store"
    sync(w, source["id"], layer="gold", mode="full")
    (gold,) = drain(w)
    assert gold == {"status": "failed", "error": "vector_store_error"}
    run = next(r for r in runs(w, source["id"]) if r["layer"] == "gold")
    assert (run["listed"], run["updated"]) == (5, 0)
    assert [e["code"] for e in run["errors"]] == ["vector_store_error"] * 6


@pytest.mark.parametrize("layer", ["gold", "silver"])
def test_04_8_a_rebuild_stops_by_the_same_rule(src_world, pg, switch, layer):
    w = src_world
    source, _ = load(w, 7)
    switch.on = "store"
    with pytest.raises(ingest.ReindexStopped) as stopped:
        rebuild(w, layer)
    assert stopped.value.code == "vector_store_error"
    count = sorted(status for _, status, _ in items(pg, source).values())
    assert count == ["failed"] * 5 + ["indexed"] * 2


def test_04_8_r1_a_stopped_full_run_goes_on_with_the_next_delta(src_world, pg, switch):
    """R-025-0001 MAJOR-1: the documents a full run did not reach were done before it."""
    w = src_world
    source, _ = load(w, 8)
    switch.on = "store"
    sync(w, source["id"], layer="silver", mode="full")
    (full,) = drain(w)
    assert full == {"status": "failed", "error": "vector_store_error"}
    switch.on = None
    sync(w, source["id"], layer="silver", mode="delta")
    (again,) = drain(w)
    assert (again["status"], again["listed"], again["updated"]) == ("completed", 8, 8)
    assert set(items(pg, source).values()) == {(True, "indexed", "")}


def test_04_8_r1_a_full_run_in_slices_opens_its_items_once(src_world, pg, monkeypatch):
    w = src_world
    source, _ = load(w, 4)
    monkeypatch.setattr(jobs, "SLICE_S", 0)
    sync(w, source["id"], layer="silver", mode="full")
    drain(w)
    run = next(r for r in runs(w, source["id"]) if r["layer"] == "silver")
    assert (run["status"], run["listed"], run["updated"]) == ("completed", 4, 4)
    assert set(items(pg, source).values()) == {(True, "indexed", "")}


def test_04_8_r1_documents_the_store_refuses_do_not_lock_the_source(src_world, pg, switch):
    """R-025-0001 MAJOR-3: the store is up and refuses these documents, each time."""
    w = src_world
    switch.on = "refused"
    source, (_, silver) = load(w, 7)
    assert (silver["status"], silver["listed"], silver["added"]) == ("completed", 7, 0)
    assert {e["code"] for e in silver["errors"]} == {"vector_store_rejected"}
    assert set(items(pg, source).values()) == {(True, "failed", "vector_store_rejected")}
    switch.on = None
    (w["root"] / "c.md").write_text(document_text("Yeni", "yenibelgex"), "utf-8")
    sync(w, source["id"])
    _, again = drain(w)
    assert (again["listed"], again["added"]) == (1, 1)


@pytest.mark.parametrize("run_of", ["source", "rebuild"])
def test_04_8_r1_a_refused_text_is_not_found_after_a_store_error(
    src_world, pg, switch, monkeypatch, run_of
):
    """R-025-0001 MINOR-1: the gates refuse the new text while the store cannot delete the old."""
    w = src_world
    source, _ = load(w, 2)
    monkeypatch.setattr(ingest.gates, "document_quality", lambda body, **_: ("skipped", "no_prose"))
    switch.on = "delete"
    if run_of == "source":
        sync(w, source["id"], layer="silver", mode="full")
        (run,) = drain(w)
        assert [e["code"] for e in run["errors"]] == ["vector_store_error"] * 2
        assert not any(done for done, _, _ in items(pg, source).values())
    else:
        assert set(rebuild(w, "silver").errors.values()) == {"vector_store_error"}
    assert {v[1:] for v in items(pg, source).values()} == {("failed", "vector_store_error")}
    switch.on = None
    assert rebuild(w, "gold").documents == 0
    assert not found(w, "analyst", "isaret0x")
    rebuild(w, "silver", full=False)
    assert {status for _, status, _ in items(pg, source).values()} == {"skipped"}


def test_04_8_r1_a_bad_file_between_neither_counts_nor_starts_again(
    src_world, pg, switch, monkeypatch
):
    """R-025-0001 NOTE-3."""
    w = src_world
    BrokenFile(monkeypatch)
    (w["root"] / "b2a.md").write_text(document_text("Bozuk", "bozukdosya"), "utf-8")
    switch.on = "store"
    source, (_, silver) = load(w, 8)
    assert silver == {"status": "failed", "error": "vector_store_error"}
    run = next(r for r in runs(w, source["id"]) if r["layer"] == "silver")
    assert run["listed"] == 6  # five of the store and the file


# --- 2, 6: a file that cannot be converted ------------------------------------------------------


class BrokenFile:
    """The converter refuses the files whose text says so; counts what it was asked for."""

    def __init__(self, monkeypatch):
        self.asked = []
        monkeypatch.setattr(sources_support, "convert_without_weights", self)

    def __call__(self, path, filename, settings):
        self.asked.append(filename)
        if "bozukdosya" in Path(path).read_text("utf-8"):
            return failed("test", "docling_failed", "conversion failed in the test")
        return convert_without_weights(path, filename, settings)


def test_04_8_a_bad_file_is_an_error_and_is_not_converted_again(src_world, pg, monkeypatch):
    w = src_world
    broken = BrokenFile(monkeypatch)
    (w["root"] / "a.md").write_text(document_text("Bozuk", "bozukdosya"), "utf-8")
    source, (_, silver) = load(w, 2)
    assert (silver["status"], silver["listed"], silver["added"]) == ("completed", 3, 2)
    assert [(e["external_id"], e["code"]) for e in silver["errors"]] == [("a.md", "docling_failed")]
    assert items(pg, source)["a.md"] == (True, "failed", "docling_failed")
    broken.asked.clear()
    sync(w, source["id"], layer="silver", mode="delta")
    (again,) = drain(w)
    assert (again["status"], again["listed"]) == ("completed", 0) and broken.asked == []


@pytest.mark.parametrize("same_bytes", [False, True])
def test_04_8_gold_does_not_bring_back_the_text_before(src_world, pg, monkeypatch, same_bytes):
    """A new version that cannot be converted, and the same version when it no longer can."""
    w = src_world
    source, _ = load(w, 6)
    broken = BrokenFile(monkeypatch)
    if same_bytes:
        monkeypatch.setattr(
            broken.__class__,
            "__call__",
            lambda self, path, name, config: failed("test", "docling_failed", "broken"),
        )
        sync(w, source["id"], layer="silver", mode="full")
    else:
        text = document_text("Belge 0", "bozukdosya yenimetin")
        (w["root"] / "b0.md").write_text(text, "utf-8")
        sync(w, source["id"], mode="full")
    drain(w)
    ((document_id, status, path),) = pg.execute(
        "SELECT id, status, silver_path FROM documents"
        " WHERE kb_id = %s AND filename LIKE '%%b0.md'",
        (w["kb"],),
    ).fetchall()
    assert status == "failed"
    rebuild(w, "gold")
    sync(w, source["id"], layer="gold", mode="full")
    drain(w)
    assert items(pg, source)["b0.md"][1] == "failed"
    assert not found(w, "analyst", "isaret0x")

    # Personal data: the old silver file goes when the document goes.
    files = [Path(path), Path(path).with_suffix(".raw.md")]
    assert all(f.exists() for f in files)
    (w["root"] / "b0.md").unlink()
    sync(w, source["id"], mode="full")
    assert drain(w)[0]["deleted"] == 1
    assert not any(f.exists() for f in files)
    assert not list(files[0].parent.glob(f"{document_id}*"))


# --- 4: one document does not end a rebuild -----------------------------------------------------


@pytest.mark.parametrize("layer", ["gold", "silver"])
def test_04_8_one_document_does_not_end_a_rebuild(src_world, pg, monkeypatch, layer):
    w = src_world
    source, _ = load(w, 4)
    bad = pg.execute(
        "SELECT document_id FROM source_items WHERE data_source_id = %s AND external_id = 'b1.md'",
        (source["id"],),
    ).fetchone()[0]
    name = "_gold" if layer == "gold" else "ingest_document"
    real = getattr(ingest, name)

    async def document(document_id, **kwargs):
        if document_id == bad:
            raise ValueError("a sentence of the document")
        return await real(document_id, **kwargs)

    monkeypatch.setattr(ingest, name, document)
    report = rebuild(w, layer)
    assert (report.documents, report.failed, report.position) == (4, 1, None)
    states = items(pg, source)
    assert states.pop("b1.md")[1:] == ("failed", "ingest_failed")
    assert {status for _, status, _ in states.values()} == {"indexed"}
    (error,) = pg.execute("SELECT error FROM documents WHERE id = %s", (bad,)).fetchone()
    assert error == "ingest_failed: ValueError"


def test_04_8_a_gold_run_names_the_document_that_failed(src_world, monkeypatch, pg):
    w = src_world
    source, _ = load(w, 3)
    real, calls = ingest._gold, []

    async def gold(document_id, **kwargs):
        calls.append(document_id)
        if len(calls) == 2:
            raise ValueError("a sentence of the document")
        return await real(document_id, **kwargs)

    monkeypatch.setattr(ingest, "_gold", gold)
    sync(w, source["id"], layer="gold", mode="full")
    (run,) = drain(w)
    assert (run["status"], run["listed"], run["updated"]) == ("completed", 3, 2)
    ((name, code),) = [(e["external_id"], e["code"]) for e in run["errors"]]
    assert code == "ingest_failed" and items(pg, source)[name][1] == "failed"


# --- 5: NUL and lone surrogates -----------------------------------------------------------------


def with_nul(title, marker):
    return document_text(title, f"{marker[:3]}\x00{marker[3:]}")


def mail(marker):
    message = EmailMessage()
    message["From"], message["To"] = "a@ornek.test", "b@ornek.test"
    message["Subject"] = "Süreç bilgisi"
    message.set_content("GOVDE")
    body = with_nul("Posta", marker).encode()
    return message.as_bytes().split(b"\n\n", 1)[0].replace(b"7bit", b"8bit") + b"\n\n" + body


def test_04_8_files_with_nul_are_indexed_and_found(src_world, pg):
    w = src_world
    for ext in ("txt", "log", "md"):
        (w["root"] / f"not.{ext}").write_text(with_nul(f"Not {ext}", f"isa{ext}z"), "utf-8")
    (w["root"] / "not.eml").write_bytes(mail("isaemlz"))
    source, (_, silver) = load(w, 1)
    assert (silver["status"], silver["errors"]) == ("completed", [])
    assert {status for _, status, _ in items(pg, source).values()} == {"indexed"}
    for ext in ("txt", "log", "md", "eml"):
        assert found(w, "analyst", f"isa{ext}z"), ext
    for (path,) in pg.execute(
        "SELECT silver_path FROM documents WHERE kb_id = %s", (w["kb"],)
    ).fetchall():
        for file in (Path(path), Path(path).with_suffix(".raw.md")):
            assert b"\x00" not in file.read_bytes()


def test_04_8_an_attachment_and_a_title_with_nul(src_world, pg, issues, monkeypatch):
    w = src_world
    issues.pages = {
        "OPS-1": {
            "title": "Ödeme\x00 kaydı\udc00",
            "body": document_text("Kayıt", "ops\x00bir"),
            "files": test_16_1_attachments.files(
                **{"ek.txt": (with_nul("Ek", "ekbirz").encode(), None, RECENT)}
            ),
        }
    }
    # The driver's own JSON holds the title; a lone surrogate reaches it only as an escape.
    response = w["admin"].post(
        sources_url(w),
        json={
            "key": "ops",
            "name": "OPS",
            "kb_id": w["kb"],
            "kind": "jira",
            "deployment": "server",
            "config": {"project": "OPS"},
            "schedule": {"kind": "manual"},
        },
    )
    assert response.status_code == 201, response.text
    monkeypatch.setattr(
        issues,
        "render",
        lambda self, item, raw: test_16_1_attachments.Rendered(
            content=f"# {item.title}\n\n{json.loads(raw.content)['body']}".encode(),
            filename="OPS-1.md",
            breadcrumb=("OPS", "OPS-1\x00"),
        ),
    )
    sync(w, response.json()["id"])
    raw, silver = drain(w)
    assert (raw["errors"], silver["errors"]) == ([], [])
    ((status, meta, breadcrumb),) = pg.execute(
        "SELECT status, metadata, breadcrumb FROM documents WHERE kb_id = %s", (w["kb"],)
    ).fetchall()
    assert (status, meta["title"]) == ("indexed", "Ödeme kaydı")
    assert breadcrumb.endswith("OPS › OPS-1")
    chunks = " ".join(
        row[0] for row in pg.execute("SELECT text FROM chunks WHERE kb_id = %s", (w["kb"],))
    )
    assert "opsbir" in chunks and "ekbirz" in chunks
