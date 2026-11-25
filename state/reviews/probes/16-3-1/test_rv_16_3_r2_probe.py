"""Reviewer probe for 16-3-1 r2 (not part of the branch): folder-id path resolution through
the engine (egress shape, one call per folder per run, cache), a file whose path can never be
told across runs, a full run with such a file, and Graph-supplied ids in the item path."""

import json

from tests.integration.sources_support import documents, found
from tests.integration.test_16_3_sharepoint import (  # noqa: F401  (fixtures)
    NEW,
    OLD,
    asked,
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


def folder(fid, name, path, parent=None):
    out = {"id": fid, "name": name, "path": path, "folder": True, "when": OLD, "version": 0}
    if parent:
        out["parent_id"] = parent
    return out


def item_calls(w, since):
    return [
        (r.get("host"), r["path"], r.get("query"), r.get("authorization"))
        for r in asked(w)[since:]
        if "/items/" in r["path"] and not r["path"].endswith("/permissions")
        and "/content" not in r["path"]
    ]


def test_rv_r2_a_resolution_egress_and_cache(graph, pg):  # noqa: F811
    w = graph
    items = [
        folder("f-rap", "Raporlar", "/"),
        folder("f-alt", "Alt", "/Raporlar", parent="f-rap"),
        *(item(n) for n in range(1, 4)),
        *(item(n, folder="/Raporlar/Alt") for n in range(4, 7)),
    ]
    control(w, "/_state", state(items))
    source = create_source(w)
    open_to_analysts(w, source["id"])
    raw, *_ = full(w, source["id"])
    print("RV A full:", short(raw))
    # three path-less changes in /Raporlar/Alt (same folder) and one in /Raporlar
    n0 = len(asked(w))
    items[5] = item(4, marker="yeniA4", version=40, when=NEW, folder="/Raporlar/Alt", no_path=True, parent_id="f-alt")
    items[6] = item(5, marker="yeniA5", version=41, when=NEW, folder="/Raporlar/Alt", no_path=True, parent_id="f-alt")
    items[7] = item(6, marker="yeniA6", version=42, when=NEW, folder="/Raporlar/Alt", no_path=True, parent_id="f-alt")
    items[2] = item(1, marker="yeniA1", version=43, when=NEW, no_path=True, parent_id="f-rap")
    control(w, "/_state", state(items))
    raw, *_ = delta(w, source["id"])
    print("RV A delta, 4 path-less changes in 2 folders:", short(raw))
    print("RV A item-endpoint calls this run:", item_calls(w, 0))
    print("RV A new texts found:", [found(w, "analyst", m) for m in ("yeniA1", "yeniA4", "yeniA5", "yeniA6")])
    print("RV A cursor:", json.loads(cursor(pg, source["id"])))


def test_rv_r2_b_permanent_missing_path_across_runs(graph, pg):  # noqa: F811
    w = graph
    items = [item(n) for n in range(1, 6)]
    control(w, "/_state", state(items))
    source = create_source(w)
    open_to_analysts(w, source["id"])
    full(w, source["id"])
    before = cursor(pg, source["id"])
    items[1] = item(2, marker="kayip2", version=50, when=NEW, no_path=True, parent_id="nowhere")
    control(w, "/_state", state(items))
    for n in (1, 2):
        raw, *_ = delta(w, source["id"])
        print(f"RV B delta {n}:", short(raw), "| cursor same:", cursor(pg, source["id"]) == before)
    # an unrelated, resolvable change arrives meanwhile: is it applied while the cursor is held?
    items[3] = item(4, marker="yeni4", version=51, when=NEW)
    control(w, "/_state", state(items))
    raw, *_ = delta(w, source["id"])
    print("RV B delta 3 (+ a normal change):", short(raw), "| yeni4 found:", found(w, "analyst", "yeni4"),
          "| cursor same:", cursor(pg, source["id"]) == before)
    raw, *_ = full(w, source["id"])
    print("RV B full with the path-less file:", short(raw), "| documents:", len(documents(pg, w["kb"])),
          "| old text 2 found:", found(w, "analyst", "dosyaimi2"), "| cursor same:", cursor(pg, source["id"]) == before)
    # the file is then deleted at the source: the tombstone frees the run
    items[1] = {**items[1], "deleted": True, "version": 52}
    control(w, "/_state", state(items))
    raw, *_ = delta(w, source["id"])
    print("RV B delta after the source deleted it:", short(raw), "| documents:", len(documents(pg, w["kb"])),
          "| cursor moved:", cursor(pg, source["id"]) != before)


def test_rv_r2_c_graph_supplied_parent_id_in_path(graph, pg):  # noqa: F811
    w = graph
    items = [item(n) for n in range(1, 4)]
    control(w, "/_state", state(items))
    source = create_source(w)
    open_to_analysts(w, source["id"])
    full(w, source["id"])
    n0 = len(asked(w))
    items[0] = item(1, marker="yeniC", version=60, when=NEW, no_path=True, parent_id="../../../users?x=1#y")
    control(w, "/_state", state(items))
    raw, *_ = delta(w, source["id"])
    print("RV C delta, parent id with dot segments and a query:", short(raw))
    print("RV C item-endpoint and other calls this run:",
          [(r.get("host"), r["path"], r.get("query"), r.get("authorization")) for r in asked(w)
           if "/delta" not in r["path"] and "/token" not in r["path"] and "/content" not in r["path"]])
