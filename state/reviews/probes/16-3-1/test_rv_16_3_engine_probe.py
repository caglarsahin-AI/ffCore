"""Reviewer probe for 16-3-1 r1 (not part of the branch): the engine with items whose
`parentReference.path` is missing, out-of-scope moves, and the hand-delete rule."""

import json

from tests.fakes import fake_graph
from tests.integration.sources_support import API, documents, found
from tests.integration.test_16_3_sharepoint import (  # noqa: F401  (fixtures)
    NEW,
    control,
    create_source,
    cursor,
    delta,
    full,
    graph,
    item,
    open_to_analysts,
    src_world,
    state,
)


def short(raw):
    keys = ("status", "added", "updated", "deleted", "skipped", "prune_decision", "errors", "error")
    return {k: raw.get(k) for k in keys if k in raw}


def test_rv_e1_item_without_parent_path(graph, pg, monkeypatch):  # noqa: F811
    w = graph
    original = fake_graph.Handler._view

    def view(self, drive_id, entry):
        out = original(self, drive_id, entry)
        if entry.get("nopath") and "parentReference" in out:
            out["parentReference"] = {"driveId": drive_id, "id": "parent-id"}
        return out

    monkeypatch.setattr(fake_graph.Handler, "_view", view)
    items = [item(n) for n in range(1, 11)]
    control(w, "/_state", state(items))
    source = create_source(w)
    open_to_analysts(w, source["id"])
    raw, *_ = full(w, source["id"])
    print("RV E1 full, every item with a path:", short(raw), "| documents:", len(documents(pg, w["kb"])))

    # file 5 changes; this time Graph sends it without parentReference.path
    items[4] = item(5, marker="yenimetin", version=21, when=NEW, nopath=True)
    control(w, "/_state", state(items))
    raw, *_ = delta(w, source["id"])
    print("RV E1 delta, the changed file has no parent path:", short(raw), "| documents:", len(documents(pg, w["kb"])))
    print("RV E1 old text still found:", found(w, "analyst", "dosyaimi5"), "| new text found:", found(w, "analyst", "yenimetin"))
    print("RV E1 cursor moved:", json.loads(cursor(pg, source["id"])))
    alerts = pg.execute("SELECT kind, severity FROM alerts ORDER BY created_at DESC LIMIT 3").fetchall() if pg.execute("SELECT to_regclass('alerts')").fetchone()[0] else "no alerts table"
    print("RV E1 latest alerts:", alerts)


def test_rv_e2_every_item_without_parent_path(graph, pg, monkeypatch):  # noqa: F811
    w = graph
    original = fake_graph.Handler._view

    def view(self, drive_id, entry):
        out = original(self, drive_id, entry)
        if "parentReference" in out and not entry.get("deleted"):
            out["parentReference"] = {"driveId": drive_id, "id": "parent-id"}
        return out

    monkeypatch.setattr(fake_graph.Handler, "_view", view)
    control(w, "/_state", state([item(n) for n in range(1, 11)]))
    source = create_source(w, key="sp2")
    tested = w["admin"].post(f"{API}/projects/{w['project']}/data-sources/{source['id']}/test") if "project" in w else None
    if tested is not None:
        print("RV E2 connection test:", tested.status_code, tested.text[:200])
    raw, *_ = full(w, source["id"])
    print("RV E2 first full run, no item has a parent path:", short(raw), "| documents:", len(documents(pg, w["kb"])))


def test_rv_e3_hand_delete_rule(graph, pg):  # noqa: F811
    w = graph
    control(w, "/_state", state([item(n) for n in range(1, 4)]))
    source = create_source(w, key="sp3")
    open_to_analysts(w, source["id"])
    full(w, source["id"])
    docs = documents(pg, w["kb"])
    doc_id = docs[0][0] if docs and isinstance(docs[0], tuple | list) else docs[0]
    base = f"{API}/projects/{w['project']}/knowledge-bases/{w['kb']}" if "project" in w else None
    print("RV E3 world keys:", sorted(k for k in w if isinstance(k, str)))
    if base is None:
        return
    one = w["admin"].get(f"{base}/documents/{doc_id}")
    body = one.json() if one.status_code == 200 else {}
    print("RV E3 document:", one.status_code, {k: body.get(k) for k in ("source", "source_url", "data_source_id")})
    print("RV E3 delete by hand:", w["admin"].delete(f"{base}/documents/{doc_id}").status_code)
    patched = w["admin"].patch(f"{base}/documents/{doc_id}", json={"metadata": {"data_source_id": None}})
    print("RV E3 patch metadata.data_source_id away:", patched.status_code, patched.text[:160])
    print("RV E3 delete after the patch:", w["admin"].delete(f"{base}/documents/{doc_id}").status_code)
    row = pg.execute(
        "SELECT after::text FROM audit_events WHERE resource_id = %s ORDER BY ts DESC LIMIT 1", (str(doc_id),)
    ).fetchone()
    print("RV E3 last audit row of the document:", (row[0][:300] if row else None))
