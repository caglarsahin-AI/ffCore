"""16-3-1 acceptance: SharePoint/OneDrive libraries through the sync engine, against a fake Graph.

The fake (`tests/fakes/fake_graph.py`) runs in the test process on 127.0.0.1, an internal host
for these tests only (`allowed_internal_hosts`); no Microsoft address is contacted. The cursor is
the driver's own token (a JSON map library → deltaLink): a full run lists every file, a delta
asks with the kept link and removes the files Graph reports deleted in the same run (R10.3), the
safe delete rule applies to tombstones too, and a run with an error keeps the cursor. A document
that came from a source cannot be deleted by hand (409): the next run would bring it back.
"""

import io
import json
import threading
import urllib.request

import pytest

from ffcore.core.config import get_settings
from tests.fakes import fake_graph
from tests.integration import sources_support
from tests.integration.sources_support import (
    API,
    PROSE,
    documents,
    drain,
    found,
    sources_url,
    sync,
)

src_world = sources_support.src_world
SECRET = {"tenant_id": "tenant-1", "client_id": "app-1", "client_secret": "dummy-not-secret-16-3"}
OLD = "2026-01-05T10:00:00Z"
NEW = "2026-11-20T10:00:00Z"


@pytest.fixture
def graph(src_world):
    server = fake_graph.serve(0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    w = src_world
    settings = w["settings"].model_copy(
        update={"allowed_internal_hosts": [*w["settings"].allowed_internal_hosts, "127.0.0.1"]}
    )
    w["settings"] = settings
    w["admin"].app.dependency_overrides[get_settings] = lambda: settings
    w["fake"] = f"http://127.0.0.1:{server.server_address[1]}"
    yield w
    server.shutdown()
    server.server_close()


def control(w, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(w["fake"] + path, data=data, method="POST" if data else "GET")
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.loads(response.read())


def asked(w):
    return control(w, "/_requests")["requests"]


def item(n, *, marker=None, version=None, folder="/Raporlar", **extra):
    text = f"# Rapor {n}\n\n" + (PROSE + f"{marker or f'dosyaimi{n}'} ") * 6
    return {
        "id": f"i{n}",
        "name": f"rapor-{n:03d}.md",
        "path": folder,
        "content": text,
        "when": OLD,
        "version": version if version is not None else n + 1,
        **extra,
    }


def state(items, **extra):
    return {
        "tenant": SECRET["tenant_id"],
        "client_id": SECRET["client_id"],
        "client_secret": SECRET["client_secret"],
        "sites": {
            "site-1": {"name": "Operasyon", "drives": {"d1": {"name": "Belgeler", "items": items}}}
        },
        **extra,
    }


def create_source(w, key="sp", config=None, client="admin", **extra):
    body = {
        "key": key,
        "name": key,
        "kb_id": w["kb"],
        "kind": "sharepoint",
        "deployment": "cloud",
        "config": {
            "site_ids": ["site-1"],
            "graph_url": f"{w['fake']}/v1.0",
            "authority_url": w["fake"],
            **(config or {}),
        },
        "secret": SECRET,
        "schedule": {"kind": "manual"},
    }
    body.update(extra)
    response = w[client].post(sources_url(w), json=body)
    assert response.status_code == 201, response.text
    return response.json()


def open_to_analysts(w, source_id, group="*"):
    response = w["admin"].put(
        sources_url(w, f"/{source_id}/acl-mappings"),
        json={"mappings": [{"external_group": group, "role": "analyst"}]},
    )
    assert response.status_code == 200, response.text


def full(w, source_id, **extra):
    sync(w, source_id, mode="full", **extra)
    return drain(w)


def delta(w, source_id):
    sync(w, source_id, mode="delta")
    return drain(w)


def cursor(pg, source_id):
    row = pg.execute(
        "SELECT cursor FROM source_sync_state WHERE data_source_id = %s AND layer = 'raw'",
        (source_id,),
    ).fetchone()
    return row[0] if row else None


def test_16_3_sharepoint_registration_masking_and_offline(graph):
    w = graph
    control(w, "/_state", state([item(1), item(2)]))
    source = create_source(w)
    assert source["secret"] == {"tenant_id": "***", "client_id": "***", "client_secret": "***"}
    assert SECRET["client_secret"] not in json.dumps(source)
    tested = w["admin"].post(sources_url(w, f"/{source['id']}/test"))
    assert tested.status_code == 200, tested.text
    assert tested.json()["reachable"] is True and tested.json()["count"] == 2
    # Only the cloud deployment exists; a credential missing a field is refused without echo.
    for extra, code in (
        ({"deployment": "server"}, "deployment_invalid"),
        ({"secret": {"tenant_id": "t", "client_id": "c"}}, "secret_invalid"),
        ({"config": {"site_ids": []}}, "config_invalid"),
    ):
        body = {
            "key": "yanlis",
            "name": "y",
            "kb_id": w["kb"],
            "kind": "sharepoint",
            "deployment": "cloud",
            "config": {"site_ids": ["site-1"]},
            "secret": SECRET,
            **extra,
        }
        refused = w["admin"].post(sources_url(w), json=body)
        assert refused.status_code == 422 and refused.json()["error"]["code"] == code, refused.text
        assert SECRET["client_secret"] not in refused.text
    # The sign-in address must not point at the platform itself (every URL field, FOLLOWUP-194).
    platform = w["admin"].post(
        sources_url(w),
        json={
            "key": "ic",
            "name": "i",
            "kb_id": w["kb"],
            "kind": "sharepoint",
            "deployment": "cloud",
            "config": {"site_ids": ["s"], "authority_url": "http://backend:9000"},
            "secret": SECRET,
        },
    )
    assert platform.status_code == 400, platform.text
    assert platform.json()["error"]["code"] == "endpoint_is_platform"
    # airgap: OFFLINE refuses the kind (the profile difference is the OFFLINE value).
    offline = w["settings"].model_copy(update={"offline": True})
    w["admin"].app.dependency_overrides[get_settings] = lambda: offline
    try:
        refused = w["admin"].post(
            sources_url(w),
            json={
                "key": "kapali",
                "name": "k",
                "kb_id": w["kb"],
                "kind": "sharepoint",
                "deployment": "cloud",
                "config": {"site_ids": ["site-1"]},
                "secret": SECRET,
            },
        )
    finally:
        w["admin"].app.dependency_overrides[get_settings] = lambda: w["settings"]
    assert refused.status_code == 422 and refused.json()["error"]["code"] == (
        "source_kind_unavailable"
    )


def test_16_3_sharepoint_delta_tombstone_removes_in_the_same_run(graph, pg):
    w = graph
    items = [item(n) for n in range(1, 11)]
    control(w, "/_state", state(items))
    source = create_source(w)
    open_to_analysts(w, source["id"])
    raw, *_ = full(w, source["id"])
    assert raw["status"] == "completed" and raw["added"] == 10
    assert len(documents(pg, w["kb"])) == 10 and found(w, "analyst", "dosyaimi3")
    kept = json.loads(cursor(pg, source["id"]))
    assert kept == {"d1": f"{w['fake']}/v1.0/drives/d1/root/delta?token=11"}
    # Downloads go to the pre-authenticated URL without the Graph token.
    downloads = [r for r in asked(w) if r["path"].startswith("/download/")]
    assert len(downloads) == 10 and not any(r["authorization"] for r in downloads)

    # File 3 is deleted at the source, file 5 changes: one delta run, asked with the kept link.
    items[2] = {"id": "i3", "deleted": True, "version": 20}
    items[4] = item(5, marker="yenimetin", version=21, when=NEW)
    control(w, "/_state", state(items))
    raw, *_ = delta(w, source["id"])
    assert raw["status"] == "completed", raw
    assert raw["deleted"] == 1 and raw["updated"] == 1 and raw["prune_decision"] == "done"
    listings = [r for r in asked(w) if r["path"].endswith("/root/delta") and "token" in r["query"]]
    assert listings and all(r["query"]["token"] == ["11"] for r in listings)
    assert len(documents(pg, w["kb"])) == 9
    assert not found(w, "analyst", "dosyaimi3") and found(w, "analyst", "yenimetin")
    assert json.loads(cursor(pg, source["id"])) == {
        "d1": f"{w['fake']}/v1.0/drives/d1/root/delta?token=21"
    }


def test_16_3_sharepoint_tombstone_ratio_refused_with_an_alert(graph, pg):
    w = graph
    rule = w["admin"].post(
        f"{API}/projects/{w['project']}/alert-rules",
        json={"kind": "prune_refused", "channel": "ui"},
    )
    assert rule.status_code in (200, 201), rule.text
    items = [item(n) for n in range(1, 101)]
    control(w, "/_state", state(items))
    source = create_source(w)
    full(w, source["id"])
    assert len(documents(pg, w["kb"])) == 100
    # 30 of 100 files reported deleted at once (over the 0.2 ratio): refused, nothing removed.
    kept = cursor(pg, source["id"])
    for n in range(30):
        items[n] = {"id": f"i{n + 1}", "deleted": True, "version": 200 + n}
    control(w, "/_state", state(items))
    raw, *_ = delta(w, source["id"])
    assert raw["prune_decision"] == "prune_refused" and raw["deleted"] == 0
    assert len(documents(pg, w["kb"])) == 100
    (payload,) = pg.execute(
        "SELECT payload FROM alerts WHERE kind = 'prune_refused' AND project_id = %s",
        (w["project"],),
    ).fetchone()
    assert payload["to_delete"] == 30 and payload["data_source_id"] == source["id"]
    # K-16-0034: the refused deletions are not lost; the run carries the error and the link
    # stays, so the next delta reports them again (and is refused again).
    assert any(e["code"] == "prune_refused" for e in raw["errors"]), raw["errors"]
    assert cursor(pg, source["id"]) == kept
    raw, *_ = delta(w, source["id"])
    assert raw["prune_decision"] == "prune_refused" and cursor(pg, source["id"]) == kept
    # The admin's forced full run removes them and moves the link.
    raw, *_ = full(w, source["id"], force_prune=True)
    assert raw["status"] == "completed" and raw["deleted"] == 30, raw
    assert len(documents(pg, w["kb"])) == 70
    assert json.loads(cursor(pg, source["id"]))["d1"].endswith("token=229")


def test_16_3_token_cursor_stays_when_the_run_fails(graph, pg):
    w = graph
    items = [item(n) for n in range(1, 4)]
    control(w, "/_state", state(items))
    source = create_source(w)
    full(w, source["id"])
    before = cursor(pg, source["id"])
    assert json.loads(before)["d1"].endswith("token=4")
    items[0] = item(1, marker="degisti", version=10, when=NEW)
    control(w, "/_state", state(items))
    # The delta listing drops (the count before it succeeds): the run fails, the kept link
    # stays (the next delta asks again).
    control(w, "/_fault", {"cut_delta_after": 0})
    raw, *_ = delta(w, source["id"])
    assert raw["status"] == "failed" and raw["prune_decision"] == "listing_failed"
    assert cursor(pg, source["id"]) == before
    control(w, "/_fault", {})
    raw, *_ = delta(w, source["id"])
    assert raw["status"] == "completed" and raw["updated"] == 1
    assert json.loads(cursor(pg, source["id"]))["d1"].endswith("token=10")


def test_16_3_sharepoint_permissions_map_and_sharing_links_stay_closed(graph, pg):
    w = graph
    finance = item(1, marker="finansmetni")
    finance["permissions"] = [
        {"roles": ["read"], "grantedToV2": {"group": {"displayName": "Finans", "id": "g1"}}}
    ]
    shared = item(2, marker="paylasimmetni")
    shared["permissions"] = [
        {"roles": ["read"], "link": {"scope": "organization", "type": "view"}},
    ]
    nobody = item(3, marker="izinsizmetin")
    nobody["permissions"] = []
    control(w, "/_state", state([finance, shared, nobody]))
    source = create_source(w)
    open_to_analysts(w, source["id"], group="group:Finans")
    full(w, source["id"])
    assert found(w, "analyst", "finansmetni")
    # An organisation-wide sharing link is reported as a group, never opened by itself.
    assert not found(w, "analyst", "paylasimmetni")
    assert not found(w, "analyst", "izinsizmetin") and found(w, "admin", "izinsizmetin")
    reported = json.dumps(
        pg.execute(
            "SELECT acl_source FROM source_items WHERE data_source_id = %s", (source["id"],)
        ).fetchall()
    )
    assert "link_scope:organization" in reported and "group:Finans" in reported


def _upload(w, name, text):
    files = {"files": (name, io.BytesIO(text.encode()), "text/markdown")}
    url = f"{API}/projects/{w['project']}/knowledge-bases/{w['kb']}/documents"
    response = w["admin"].post(url, files=files)
    assert response.status_code in (200, 201, 202), response.text
    return response.json()


def test_16_3_document_from_source_cannot_be_deleted(graph, pg):
    w = graph
    control(w, "/_state", state([item(1)]))
    source = create_source(w)
    full(w, source["id"])
    ((doc_id, *_),) = documents(pg, w["kb"])
    url = f"{API}/projects/{w['project']}/knowledge-bases/{w['kb']}/documents"
    shown = w["admin"].get(f"{url}/{doc_id}").json()
    assert shown["data_source_id"] == source["id"] and shown["source"] == "sharepoint:Belgeler"
    assert shown["source_url"].startswith(w["fake"] + "/sites/doc/Raporlar/")
    refused = w["admin"].delete(f"{url}/{doc_id}")
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "document_from_source"
    assert len(documents(pg, w["kb"])) == 1
    # An uploaded document has no source and is deleted as before.
    _upload(w, "elle.md", "# Elle\n\n" + PROSE * 4)
    drain(w)
    uploaded = next(d for d in documents(pg, w["kb"]) if d[1] == "elle.md")
    listed = w["admin"].get(f"{url}/{uploaded[0]}").json()
    assert listed["data_source_id"] is None and listed["source"] is None
    assert listed["source_url"] is None
    assert w["admin"].delete(f"{url}/{uploaded[0]}").status_code == 204
    # The source keeps its documents until a full run removes them (16-1 delete rule).
    kept = w["admin"].delete(sources_url(w, f"/{source['id']}"))
    assert kept.status_code == 409 and kept.json()["error"]["code"] == "data_source_has_items"


def test_16_3_1_r2_a_change_without_a_path_is_an_error_not_a_deletion(graph, pg):
    # R-16-0021 MAJOR-1 E1: Graph sends a changed file without parentReference.path. The file
    # stays indexed with its old text, the run carries a coded item error, the link stays.
    w = graph
    items = [item(n) for n in range(1, 11)]
    control(w, "/_state", state(items))
    source = create_source(w)
    open_to_analysts(w, source["id"])
    raw, *_ = full(w, source["id"])
    assert raw["status"] == "completed" and raw["added"] == 10
    before = cursor(pg, source["id"])
    items[2] = item(3, marker="yolsuz", version=30, when=NEW, no_path=True)
    control(w, "/_state", state(items))
    raw, *_ = delta(w, source["id"])
    assert raw["status"] == "completed" and raw["deleted"] == 0, raw
    assert {"code": "item_path_missing", "external_id": "d1:i3"} in [
        {k: e[k] for k in ("code", "external_id") if k in e} for e in raw["errors"]
    ]
    assert len(documents(pg, w["kb"])) == 10 and found(w, "analyst", "dosyaimi3")
    assert cursor(pg, source["id"]) == before
    # The item row names the error (the screen shows it per item).
    (last_error,) = pg.execute(
        "SELECT last_error FROM source_items WHERE data_source_id = %s AND external_id = %s",
        (source["id"], "d1:i3"),
    ).fetchone()
    assert last_error == "item_path_missing"


def test_16_3_1_r2_a_path_less_change_resolves_through_its_folder(graph, pg):
    # K-16-0043 A: the same change without a path, its folder known to Graph: the document
    # is updated in place (no deletion, no error) and the link moves.
    w = graph
    folder = {
        "id": "f-rap",
        "name": "Raporlar",
        "path": "/",
        "folder": True,
        "when": OLD,
        "version": 0,
    }
    items = [folder, *(item(n) for n in range(1, 6))]
    control(w, "/_state", state(items))
    source = create_source(w)
    open_to_analysts(w, source["id"])
    raw, *_ = full(w, source["id"])
    assert raw["status"] == "completed" and raw["added"] == 5
    items[3] = item(3, marker="yolsuzyeni", version=30, when=NEW, no_path=True, parent_id="f-rap")
    control(w, "/_state", state(items))
    raw, *_ = delta(w, source["id"])
    assert raw["status"] == "completed" and raw["errors"] == [], raw
    assert raw["updated"] == 1 and raw["deleted"] == 0
    assert len(documents(pg, w["kb"])) == 5 and found(w, "analyst", "yolsuzyeni")
    assert json.loads(cursor(pg, source["id"]))["d1"].endswith("token=30")
