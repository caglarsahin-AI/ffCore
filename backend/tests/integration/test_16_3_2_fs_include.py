"""16-3-2 (K-16-0055): a network folder with an empty include list is refused on save, and a
source stored with one fails its run (and its test) with `config_invalid`, never a completed run
that lists no file."""

import json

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


def test_16_3_2_empty_include_list_is_refused_on_create_and_change(src_world):
    w = src_world
    body = {
        "key": "bos-liste",
        "name": "bos-liste",
        "kb_id": w["kb"],
        "kind": "fs",
        "config": {"root": "paylasim", "include_globs": []},
        "schedule": {"kind": "manual"},
    }
    created = w["super"].post(sources_url(w), json=body)
    assert created.status_code == 422, created.text
    assert created.json()["error"]["code"] == "config_invalid"
    assert "include_globs" in created.json()["error"]["message"]
    source = create_fs_source(w, schedule={"kind": "manual"})
    changed = w["super"].patch(
        sources_url(w, f"/{source['id']}"),
        json={"config": {"root": "paylasim", "include_globs": [" "]}},
    )
    assert changed.status_code == 422, changed.text
    assert changed.json()["error"]["code"] == "config_invalid"


def test_16_3_2_stored_empty_include_list_fails_the_run_and_the_test(src_world, pg):
    w = src_world
    write_tree(w["root"], {"a.md": document_text("A")})
    source = create_fs_source(w, schedule={"kind": "manual"})
    # Saved before the check (or written around the API): the run says why, it never lists 0.
    pg.execute(
        "UPDATE data_sources SET config = %s::jsonb WHERE id = %s",
        (json.dumps({"root": "paylasim", "include_globs": []}), source["id"]),
    )
    tested = w["admin"].post(sources_url(w, f"/{source['id']}/test"))
    assert tested.status_code == 200, tested.text
    assert tested.json()["reachable"] is False
    assert tested.json()["error_code"] == "config_invalid"
    sync(w, source["id"])
    drain(w)
    (run,) = runs(w, source["id"])
    assert run["status"] == "failed" and run["error"] == "config_invalid", run
    listed = w["admin"].get(sources_url(w, f"/{source['id']}")).json()
    assert listed["last_error"] == "config_invalid"
