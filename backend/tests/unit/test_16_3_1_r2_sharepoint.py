"""16-3-1 r2 (R-16-0021, K-16-0041): the reviewer's scenarios against the fake Graph.

MAJOR-1 a file without a path is a coded item error, never a tombstone (E1, E2); MINOR-1 the
token goes only to the Graph origin (T1); MINOR-2 a next link seen before is `pagination_loop`
(T2); MINOR-3 site ids are checked (T5); NOTE-3 every permission page is read (T4); NOTE-4 a
malformed item or cursor is coded; NOTE-7 folders and patterns match without case.
"""

import asyncio
import threading

import pytest
from pydantic import ValidationError

from ffcore.sources.base import SourceError
from ffcore.sources.sharepoint import SharePointConfig
from tests.fakes import fake_graph
from tests.unit import test_16_3_sharepoint as first
from tests.unit.test_16_3_sharepoint import OLD, collect, control, driver_for, files, seen

fake, local = first.fake, first.local


@pytest.fixture
def other():
    """A second host on loopback (shares the fake's state; only its address differs)."""
    server = fake_graph.serve(0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://localhost:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def with_items(extra, n=2):
    state = files(n=n)
    state["sites"]["site-1"]["drives"]["d1"]["items"].extend(extra)
    return state


def listing(driver, since=None):
    return asyncio.run(collect(driver.list_changes(since)))


def test_16_3_1_r2_missing_path_is_an_item_error_not_a_tombstone(fake, local):
    # E1: a changed file without parentReference.path is neither deleted nor listed.
    lost = {"id": "i-x", "name": "kayip.docx", "content": "x", "when": OLD, "version": 90}
    control(fake, "/_state", with_items([{**lost, "path": "/Raporlar", "no_path": True}]))
    driver = driver_for(fake, local)
    refs = {r.external_id: r for r in listing(driver)}
    missing = refs["d1:i-x"]
    assert missing.deleted is False and missing.refused == "item_path_missing"
    assert not any(r.deleted for r in refs.values())
    # The count leaves it out (it is not seen) and the connection test names it.
    assert asyncio.run(driver.count()) == 3
    test = asyncio.run(driver.test_connection())
    assert test.reachable is True and test.count == 3
    assert test.error_code == "item_path_missing" and "1" in (test.detail or "")
    asyncio.run(driver.aclose())


def test_16_3_1_r2_no_path_anywhere_is_never_a_silent_empty_source(fake, local):
    # E2: every file without a path: the test does not answer "reachable, 0" alone.
    state = files(n=3)
    for item in state["sites"]["site-1"]["drives"]["d1"]["items"]:
        item["no_path"] = True
    control(fake, "/_state", state)
    driver = driver_for(fake, local)
    refs = listing(driver)
    files_seen = [r for r in refs if r.external_id != "d1:f-root"]
    assert files_seen and all(r.refused == "item_path_missing" for r in files_seen)
    test = asyncio.run(driver.test_connection())
    assert (test.count, test.error_code) == (0, "item_path_missing")
    asyncio.run(driver.aclose())


def test_16_3_1_r2_token_goes_only_to_the_graph_origin(fake, local, other):
    # T1: the site host serves downloads; a next link there is refused, the token stays home.
    control(fake, "/_state", files(n=3))
    control(fake, "/_fault", {"site_web_base": other, "next_link_base": other, "page_size": 2})
    driver = driver_for(fake, local)
    with pytest.raises(SourceError) as error:
        listing(driver)
    assert error.value.code == "foreign_url"
    other_host = other.split("//", 1)[1]
    assert [r for r in seen(fake) if r["host"] == other_host] == []
    # The site origin is a download origin only: a JSON call there is refused too.
    with pytest.raises(SourceError) as error:
        asyncio.run(driver._http.get_json(f"{other}/v1.0/sites/site-1"))
    assert error.value.code == "foreign_url"
    asyncio.run(driver.aclose())


def test_16_3_1_r2_a_next_link_seen_before_is_a_pagination_loop(fake, local):
    # T2: Graph names the same page again: the listing and the count stop with a code.
    control(fake, "/_state", files(n=3))
    control(fake, "/_fault", {"self_next_link": True})
    driver = driver_for(fake, local)
    for call in (lambda: listing(driver), lambda: asyncio.run(driver.count())):
        with pytest.raises(SourceError) as error:
            call()
        assert error.value.code == "pagination_loop"
    deltas = [r for r in seen(fake) if r["path"].endswith("/root/delta")]
    assert len(deltas) <= 4  # two calls, each refused at the first repeat
    asyncio.run(driver.aclose())


@pytest.mark.parametrize(
    "site_id", ["", " ", "s1/../../users", "s1/drives", "s1?x=1", "s1#a", "..", "s 1"]
)
def test_16_3_1_r2_site_ids_are_checked(site_id):
    # T5: a site id is one path segment of Graph's own form (host,guid,guid or a plain id).
    with pytest.raises(ValidationError):
        SharePointConfig(site_ids=[site_id])


def test_16_3_1_r2_site_id_forms_graph_gives_are_kept():
    config = SharePointConfig(
        site_ids=["contoso.sharepoint.com,2c7a-41,8b9e-77", "site-1", " site-2 "]
    )
    assert config.site_ids == ["contoso.sharepoint.com,2c7a-41,8b9e-77", "site-1", "site-2"]


def test_16_3_1_r2_every_permission_page_is_read(fake, local):
    # T4 / NOTE-3: the second page's group is not lost (it would leave the file admin-only).
    permissions = [
        {"grantedToV2": {"group": {"id": "g1", "displayName": "Finans"}}},
        {"grantedToV2": {"group": {"id": "g2", "displayName": "Hukuk"}}},
        {"grantedToV2": {"siteGroup": {"displayName": "Uyeler"}}},
    ]
    state = files(n=1)
    state["sites"]["site-1"]["drives"]["d1"]["items"][1].update(
        {"permissions": permissions, "permissions_page": 1}
    )
    control(fake, "/_state", state)
    driver = driver_for(fake, local)
    ref = next(r for r in listing(driver) if r.external_id == "d1:i0")
    acl = asyncio.run(driver.acl(ref, None))
    assert acl.groups == ("group:Finans", "group:Hukuk", "sitegroup:Uyeler")
    asyncio.run(driver.aclose())


def test_16_3_1_r2_malformed_answers_are_coded(fake, local):
    # NOTE-4: a broken date, a missing id: an item error; the listing goes on.
    bad_date = {
        "id": "i-d",
        "name": "tarih.docx",
        "path": "/Raporlar",
        "content": "x",
        "when": "dun aksam",
        "version": 80,
    }
    no_id = {"id": "i-n", "view": {"name": "kimliksiz.docx", "file": {}}, "version": 81}
    control(fake, "/_state", with_items([bad_date, no_id]))
    driver = driver_for(fake, local)
    refs = listing(driver)
    coded = sorted(r.refused for r in refs if r.refused)
    assert coded == ["item_malformed", "item_malformed"]
    assert sum(1 for r in refs if r.refused is None and not r.deleted) == 3  # the good files
    # A permission entry that is not an object, and a cursor that is not the driver's own.
    good = next(r for r in refs if r.external_id == "d1:i0")
    state = files(n=1)
    state["sites"]["site-1"]["drives"]["d1"]["items"][1]["permissions"] = [{"grantedToV2": "x"}]
    control(fake, "/_state", state)
    with pytest.raises(SourceError) as error:
        asyncio.run(driver.acl(good, None))
    assert error.value.code == "item_malformed"
    for cursor in ("not json", '["a"]', '{"d1": 5}'):
        with pytest.raises(SourceError) as error:
            listing(driver_for(fake, local), cursor)
        assert error.value.code == "cursor_malformed", cursor
    asyncio.run(driver.aclose())


def test_16_3_1_r2_folders_and_patterns_match_without_case(fake, local):
    # NOTE-7: SharePoint paths are case-insensitive; `/raporlar` and `*.docx` take OZET.DOCX.
    upper = {
        "id": "i-o",
        "name": "OZET.DOCX",
        "path": "/Raporlar",
        "content": "x",
        "when": OLD,
        "version": 70,
    }
    control(fake, "/_state", with_items([upper], n=1))
    driver = driver_for(fake, local, folder_paths=["/raporlar"], include_globs=["*.docx"])
    refs = {r.external_id: r for r in listing(driver)}
    assert refs["d1:i-o"].deleted is False and refs["d1:i-o"].refused is None
    assert refs["d1:i0"].deleted is False
    assert refs["d1:i-ik"].deleted is True  # /IK stays out of scope
    asyncio.run(driver.aclose())


def test_16_3_1_r2_a_path_less_file_resolves_through_its_parent_folder(fake, local):
    # K-16-0043 A: a delta file without a path gets it from its parent folder's own item,
    # one call per folder per run; a parent Graph does not know is item_path_missing.
    moved = [
        {
            "id": f"i-y{k}",
            "name": f"yeni-{k}.docx",
            "path": "/Raporlar",
            "content": "y",
            "when": OLD,
            "version": 90 + k,
            "no_path": True,
            "parent_id": "f-root",
        }
        for k in range(2)
    ]
    orphan = {
        "id": "i-o",
        "name": "yetim.docx",
        "path": "/Raporlar",
        "content": "o",
        "when": OLD,
        "version": 95,
        "no_path": True,
        "parent_id": "f-yok",
    }
    control(fake, "/_state", with_items([*moved, orphan]))
    driver = driver_for(fake, local)
    link = f"{fake}/v1.0/drives/d1/root/delta?token=60"
    refs = {r.external_id: r for r in listing(driver, f'{{"d1": "{link}"}}')}
    for k in range(2):
        ref = refs[f"d1:i-y{k}"]
        assert ref.refused is None and ref.deleted is False
        assert ref.extra["relpath"] == f"Raporlar/yeni-{k}.docx"
        assert ref.breadcrumb_parts == ("Operasyon", "Belgeler", "Raporlar", f"yeni-{k}.docx")
    assert refs["d1:i-o"].refused == "item_path_missing"
    items_calls = [r for r in seen(fake) if "/items/" in r["path"]]
    assert sorted(r["path"] for r in items_calls) == [
        "/v1.0/drives/d1/items/f-root",
        "/v1.0/drives/d1/items/f-yok",
    ]
    assert all(r["authorization"] and r["host"] == fake.split("//")[1] for r in items_calls)
    # The count resolves the same way (D4 compares it with what the listing saw).
    count_driver = driver_for(fake, local)
    assert asyncio.run(count_driver.count()) == 5 and count_driver.path_missing == 1
    asyncio.run(driver.aclose())
    asyncio.run(count_driver.aclose())
