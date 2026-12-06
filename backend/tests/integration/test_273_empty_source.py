"""FOLLOWUP-273: emptying a data source, then deleting it (the runbook's rollback path).

An emptying run (`POST .../data-sources/{id}/empty`, project admin, audited) never contacts or
lists the source: it deletes every item the source brought, in the safe delete order (vector
store first, nothing else when that fails; rows, runs and retained text; silver and raw files).
It works for every kind and also when the source system is gone. Proved here for a network
folder (root removed), Confluence (fake Atlassian refusing every request, a shared attachment)
and Jira; refused while a run is queued, for a developer, and for an active scheduled source;
a vector store failure leaves everything in place. Afterwards `DELETE` is 204.
"""

import shutil
from pathlib import Path

import pytest

from ffcore.knowledge import removal
from ffcore.knowledge.vectorstore.base import VectorStoreError
from tests.integration import sources_support, test_16_2_atlassian
from tests.integration.conftest import audit_rows
from tests.integration.sources_support import (
    API,
    age_tree,
    create_fs_source,
    document_text,
    documents,
    drain,
    found,
    runs,
    search,
    sources_url,
    sync,
    write_tree,
)
from tests.integration.test_16_2_atlassian import (
    PROSE,
    asked,
    control,
    create_source,
    issue,
    open_to_analysts,
    page,
    state,
)

src_world = sources_support.src_world
atl = test_16_2_atlassian.atl

FILES = {
    f"belgeler/belge-{n:02d}.md": document_text(f"Belge {n}", f"bos{n:02d}z") for n in range(6)
}
# A registered source is scheduled by default; the runbook sets it to manual first.
MANUAL = {"kind": "manual"}


def full(w, source_id):
    sync(w, source_id, mode="full")
    return drain(w)


def empty(w, source_id, client="admin"):
    return w[client].post(sources_url(w, f"/{source_id}/empty"))


def ledger(pg, source_id):
    return pg.execute(
        "SELECT i.id, i.external_id, i.state, i.raw_path, i.document_id, d.silver_path"
        " FROM source_items i LEFT JOIN documents d ON d.id = i.document_id"
        " WHERE i.data_source_id = %s ORDER BY i.external_id",
        (source_id,),
    ).fetchall()


def attachment_files(pg, source_id):
    return [
        Path(p)
        for (p,) in pg.execute(
            "SELECT a.raw_path FROM source_attachments a"
            " JOIN source_items i ON i.id = a.source_item_id"
            " WHERE i.data_source_id = %s AND a.raw_path IS NOT NULL",
            (source_id,),
        ).fetchall()
    ]


def assert_emptied(w, pg, source_id, before, run, marker):
    """Every layer of every item the source had is gone; the counts reconcile."""
    active = [row for row in before if row[2] == "active"]
    assert run["status"] == "completed", run
    assert run["empty"] is True and run["layer"] == "raw" and run["prune_decision"] == "done"
    assert run["deleted"] == len(active) == run["count_before"] and run["count_after"] == 0
    assert run["listed"] == 0 and run["added"] == run["updated"] == 0
    after = {row[0]: row for row in ledger(pg, source_id)}
    assert {row[2] for row in after.values()} == {"deleted"}  # the ledger keeps its rows
    assert all(row[3] is None for row in after.values())
    for _id, _ext, _state, raw_path, document_id, silver_path in active:
        if raw_path:
            assert not Path(raw_path).parent.exists()  # raw (and the rendered page under it)
        if document_id:
            deleted_at, chunks = pg.execute(
                "SELECT deleted_at, (SELECT count(*) FROM chunks WHERE document_id = d.id)"
                " FROM documents d WHERE id = %s",
                (document_id,),
            ).fetchone()
            assert deleted_at is not None and chunks == 0
        if silver_path:
            assert not Path(silver_path).exists()  # silver
    assert documents(pg, w["kb"]) == []
    assert search(w, "admin", marker) == []  # the vector store holds nothing of the KB
    assert w["admin"].get(sources_url(w, f"/{source_id}")).json()["items"] == 0
    listed = [r for r in runs(w, source_id) if r["empty"]]
    assert [r["id"] for r in listed] == [run["id"]]


def cursors(pg, source_id):
    return pg.execute(
        "SELECT count(*) FROM source_sync_state WHERE data_source_id = %s", (source_id,)
    ).fetchone()[0]


def assert_deletable(w, source_id):
    response = w["admin"].delete(sources_url(w, f"/{source_id}"))
    assert response.status_code == 204, response.text
    assert w["admin"].get(sources_url(w, f"/{source_id}")).status_code == 404


def test_273_fs_source_is_emptied_without_its_folder_and_then_deleted(src_world, pg):
    w = src_world
    write_tree(w["root"], FILES)
    source = create_fs_source(w, schedule=MANUAL)
    full(w, source["id"])
    assert len(documents(pg, w["kb"])) == 6
    blocked = w["admin"].delete(sources_url(w, f"/{source['id']}"))
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "data_source_has_items"
    before = ledger(pg, source["id"])
    assert cursors(pg, source["id"]) > 0  # raw, silver and gold each kept one
    shutil.rmtree(w["root"])  # the share is gone: emptying never lists it
    response = empty(w, source["id"])
    assert response.status_code == 202, response.text
    queued = response.json()
    assert queued["empty"] is True and queued["status"] == "queued"
    (run,) = drain(w)
    run = next(r for r in runs(w, source["id"]) if r["id"] == queued["id"])
    assert_emptied(w, pg, source["id"], before, run, "bos03z")
    assert cursors(pg, source["id"]) == 0  # R-023-1: a later sync starts afresh
    audited = audit_rows(pg, "empty_data_source", "success", project=w["project"])
    assert [row[0] for row in audited] == [w["admin_id"]]
    assert_deletable(w, source["id"])


def test_273_confluence_is_emptied_while_atlassian_refuses_everything(atl, pg):
    w = atl
    shared = {"title": "kilavuz.txt", "content": PROSE * 20}
    pages = [page(n, attachments=[shared] if n < 2 else []) for n in range(5)]
    control(w, "/_state", state(pages))
    source = create_source(w)
    open_to_analysts(w, source["id"])
    full(w, source["id"])
    assert len(documents(pg, w["kb"])) == 5
    files = attachment_files(pg, source["id"])
    # One downloaded file, borrowed by the second page (shared_from): both rows point at it.
    assert len(files) == 2 and len(set(files)) == 1 and files[0].is_file()
    before = ledger(pg, source["id"])
    control(w, "/_state", state(pages, auth=[]))  # every request is now refused
    seen = len(asked(w))
    response = empty(w, source["id"])
    assert response.status_code == 202, response.text
    drain(w)
    assert len(asked(w)) == seen  # the source was never contacted
    run = next(r for r in runs(w, source["id"]) if r["empty"])
    assert_emptied(w, pg, source["id"], before, run, "sayfaimi3")
    # The owner and its borrower both left: the file has no heir and is removed once.
    assert not files[0].exists() and attachment_files(pg, source["id"]) == []
    assert run["errors"] == []
    assert_deletable(w, source["id"])


def test_273_jira_is_emptied_and_deleted(atl, pg):
    w = atl
    control(
        w,
        "/_state",
        {
            "auth": ["Bearer dummy-not-secret-pat-16-2-int"],
            "jira": {"projects": {"OPS": {}}, "issues": [issue(n) for n in range(4)]},
        },
    )
    source = create_source(w, kind="jira", key="jira", config={"jql": "project = OPS"})
    full(w, source["id"])
    assert len(documents(pg, w["kb"])) == 4
    before = ledger(pg, source["id"])
    seen = len(asked(w))
    assert empty(w, source["id"]).status_code == 202
    drain(w)
    assert len(asked(w)) == seen
    run = next(r for r in runs(w, source["id"]) if r["empty"])
    assert_emptied(w, pg, source["id"], before, run, "sorunkodu2")
    assert_deletable(w, source["id"])


def test_273_refused_while_queued_for_a_developer_and_while_scheduled(src_world, pg):
    w = src_world
    write_tree(w["root"], FILES)
    source = create_fs_source(w, schedule={"kind": "daily", "at": "02:00"})
    full(w, source["id"])
    # An active source with a schedule would refill itself: pause it or set manual first.
    scheduled = empty(w, source["id"])
    assert scheduled.status_code == 409, scheduled.text
    assert scheduled.json()["error"]["code"] == "data_source_scheduled"
    paused = w["admin"].patch(sources_url(w, f"/{source['id']}"), json={"status": "paused"})
    assert paused.status_code == 200, paused.text
    assert empty(w, source["id"], client="developer").status_code == 403
    assert empty(w, source["id"], client="analyst").status_code == 403
    # Back to active with a manual schedule (the runbook's first step); a queued run refuses.
    resumed = w["admin"].patch(
        sources_url(w, f"/{source['id']}"),
        json={"status": "active", "schedule": {"kind": "manual"}},
    )
    assert resumed.status_code == 200, resumed.text
    sync(w, source["id"], mode="delta")  # queued, not drained
    busy = empty(w, source["id"])
    assert busy.status_code == 409 and busy.json()["error"]["code"] == "sync_running"
    drain(w)
    assert len(documents(pg, w["kb"])) == 6  # nothing was deleted by the refusals
    assert all(not r["empty"] for r in runs(w, source["id"]))
    # Manual and active is allowed, as paused is.
    assert empty(w, source["id"]).status_code == 202
    drain(w)
    assert documents(pg, w["kb"]) == []


def test_273_vector_store_failure_leaves_everything_in_place(src_world, pg, monkeypatch):
    w = src_world
    write_tree(w["root"], FILES)
    source = create_fs_source(w, schedule=MANUAL)
    full(w, source["id"])
    before = ledger(pg, source["id"])

    async def broken(store, document_ids):
        raise VectorStoreError("vector_store_unavailable", "injected")

    monkeypatch.setattr(removal, "remove_vectors", broken)
    assert empty(w, source["id"]).status_code == 202
    drain(w)
    run = next(r for r in runs(w, source["id"]) if r["empty"])
    assert run["status"] == "failed" and run["error"] == "prune_failed"
    assert run["prune_decision"] == "prune_failed" and run["deleted"] == 0
    assert [e["code"] for e in run["errors"]] == ["prune_failed"]
    assert ledger(pg, source["id"]) == before  # rows, paths and documents untouched
    for _id, _ext, _state, raw_path, _doc, silver_path in before:
        assert Path(raw_path).is_file() and Path(silver_path).is_file()
    assert len(documents(pg, w["kb"])) == 6 and found(w, "admin", "bos03z")
    blocked = w["admin"].delete(sources_url(w, f"/{source['id']}"))
    assert blocked.status_code == 409
    monkeypatch.undo()
    # Once the store is back, the same emptying run succeeds.
    assert empty(w, source["id"]).status_code == 202
    drain(w)
    assert documents(pg, w["kb"]) == []
    assert_deletable(w, source["id"])


def test_273_delta_after_emptying_reads_every_item_again(src_world, pg):
    """R-023-1: the emptied source is reopened (the rollback path); its cursors were cleared, so
    a delta reads every file again, also files older than the last run's start."""
    w = src_world
    write_tree(w["root"], FILES)
    age_tree(w["root"], 7200)
    source = create_fs_source(w, schedule=MANUAL)
    full(w, source["id"])
    assert len(documents(pg, w["kb"])) == 6 and cursors(pg, source["id"]) > 0
    assert empty(w, source["id"]).status_code == 202
    drain(w)
    assert documents(pg, w["kb"]) == [] and cursors(pg, source["id"]) == 0
    shutil.rmtree(w["root"])
    write_tree(w["root"], FILES)
    age_tree(w["root"], 7200)  # unchanged files, older than every run: only a fresh delta sees them
    sync(w, source["id"], mode="delta")
    raw, *_ = drain(w)
    assert raw["status"] == "completed" and raw["listed"] == 6, raw
    assert len(documents(pg, w["kb"])) == 6 and found(w, "admin", "bos04z")


def test_273_failure_after_the_vector_step_is_empty_failed_and_unlocks(src_world, pg, monkeypatch):
    """R-023-2: an unexpected error ends the run `failed/empty_failed` (never left running), the
    rows stay (one transaction), and the next emptying request is accepted."""
    w = src_world
    write_tree(w["root"], FILES)
    source = create_fs_source(w, schedule=MANUAL)
    full(w, source["id"])

    async def broken(session, document_ids):
        raise RuntimeError("injected after the vector step")

    monkeypatch.setattr(removal, "remove_rows", broken)
    assert empty(w, source["id"]).status_code == 202
    with pytest.raises(RuntimeError):
        drain(w)
    run = next(r for r in runs(w, source["id"]) if r["empty"])
    assert run["status"] == "failed" and run["error"] == "empty_failed"
    assert len(documents(pg, w["kb"])) == 6  # the row changes were rolled back
    assert {row[2] for row in ledger(pg, source["id"])} == {"active"}
    monkeypatch.undo()
    again = empty(w, source["id"])
    assert again.status_code == 202, again.text
    drain(w)
    assert documents(pg, w["kb"]) == []
    assert_deletable(w, source["id"])


def test_273_paused_source_of_a_deleted_knowledge_base_is_emptied(src_world, pg):
    """R-023-2: a paused source whose knowledge base was deleted can no longer sync (kb_deleted);
    emptying still clears its ledger, and then it can be deleted."""
    w = src_world
    write_tree(w["root"], FILES)
    source = create_fs_source(w, schedule=MANUAL)
    full(w, source["id"])
    paused = w["admin"].patch(sources_url(w, f"/{source['id']}"), json={"status": "paused"})
    assert paused.status_code == 200, paused.text
    gone = w["admin"].delete(f"{API}/projects/{w['project']}/knowledge-bases/{w['kb']}")
    assert gone.status_code == 204, gone.text
    assert w["admin"].get(sources_url(w, f"/{source['id']}")).json()["items"] == 6
    assert empty(w, source["id"]).status_code == 202
    (run,) = drain(w)
    assert run["status"] == "completed" and run["deleted"] == 6, run
    assert {row[2] for row in ledger(pg, source["id"])} == {"deleted"}
    assert_deletable(w, source["id"])
