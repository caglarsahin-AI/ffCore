"""16-3-2 plan addendum (16-3-1 r2 NOTE-1, K-16-0048): an id Graph answers with is one path
segment. A parent id like `../../../users?x=1#y` must not send the app token to another Graph
endpoint (dot segments resolved, query and fragment cut); an item id with `/` reaches its own
permissions, not a different path."""

import asyncio

from tests.unit import test_16_3_1_r2_sharepoint as r2
from tests.unit import test_16_3_sharepoint as first
from tests.unit.test_16_3_sharepoint import OLD, control, driver_for, files, seen

fake, local = first.fake, first.local

HOSTILE = "../../../users?x=1#y"


def test_16_3_2_a_parent_id_from_graph_is_one_path_segment(fake, local):
    child = {
        "id": "i-h",
        "name": "yolsuz.docx",
        "path": "/Raporlar",
        "content": "h",
        "when": OLD,
        "version": 99,
        "no_path": True,
        "parent_id": HOSTILE,
    }
    control(fake, "/_state", r2.with_items([child]))
    driver = driver_for(fake, local)
    link = f"{fake}/v1.0/drives/d1/root/delta?token=60"
    refs = {r.external_id: r for r in r2.listing(driver, f'{{"d1": "{link}"}}')}
    # Graph knows no such folder: the file is a coded item error, not a call elsewhere.
    assert refs["d1:i-h"].refused == "item_path_missing"
    paths = [r["path"] for r in seen(fake)]
    assert "/v1.0/drives/d1/items/..%2F..%2F..%2Fusers%3Fx%3D1%23y" in paths
    assert not any(p.startswith("/v1.0/users") for p in paths), paths
    asyncio.run(driver.aclose())


def test_16_3_2_a_dot_segment_id_is_not_resolved(fake, local):
    # A bare ".." would make /drives/d1/items/.. into /drives/d1 (the drive itself).
    child = {
        "id": "i-p",
        "name": "nokta.docx",
        "path": "/Raporlar",
        "content": "p",
        "when": OLD,
        "version": 98,
        "no_path": True,
        "parent_id": "..",
    }
    control(fake, "/_state", r2.with_items([child]))
    driver = driver_for(fake, local)
    link = f"{fake}/v1.0/drives/d1/root/delta?token=60"
    refs = {r.external_id: r for r in r2.listing(driver, f'{{"d1": "{link}"}}')}
    assert refs["d1:i-p"].refused == "item_path_missing"
    paths = [r["path"] for r in seen(fake)]
    assert "/v1.0/drives/d1/items/%2E%2E" in paths
    assert "/v1.0/drives/d1" not in paths and "/v1.0/drives/d1/" not in paths
    asyncio.run(driver.aclose())


def test_16_3_2_an_item_id_from_graph_is_one_path_segment(fake, local):
    state = files(n=1)
    item = state["sites"]["site-1"]["drives"]["d1"]["items"][1]
    item["id"] = "a/b?c#d"
    item["permissions"] = [{"grantedToV2": {"group": {"id": "g1", "displayName": "Finans"}}}]
    control(fake, "/_state", state)
    driver = driver_for(fake, local)
    ref = next(r for r in r2.listing(driver) if r.external_id == "d1:a/b?c#d")
    acl = asyncio.run(driver.acl(ref, None))
    assert acl.groups == ("group:Finans",)
    paths = [r["path"] for r in seen(fake)]
    assert "/v1.0/drives/d1/items/a%2Fb%3Fc%23d/permissions" in paths
    asyncio.run(driver.aclose())
