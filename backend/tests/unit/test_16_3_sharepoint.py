"""16-3: the SharePoint driver against the in-process fake Graph (no Microsoft address).

The fake records every request, so each test proves what was asked: a full listing without a
token and a delta with the kept link, downloads without the Graph token, the token renewed once
when it expires, permissions mapped without opening sharing links silently.
"""

import asyncio
import json
import threading
import urllib.request

import pytest
from pydantic import ValidationError

from ffcore.sources import registry
from ffcore.sources.base import SourceError, SourceSpec
from ffcore.sources.sharepoint import SharePointConfig, SharePointDriver
from tests.fakes import fake_graph

SECRET = {"tenant_id": "tenant-1", "client_id": "app-1", "client_secret": "dummy-not-secret-16-3"}
OLD = "2026-01-05T10:00:00Z"
NEW = "2026-11-20T10:00:00Z"


@pytest.fixture
def fake():
    server = fake_graph.serve(0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


@pytest.fixture
def local(settings):
    return settings.model_copy(update={"allowed_internal_hosts": ["127.0.0.1"]})


def control(base, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(base + path, data=data, method="POST" if data else "GET")
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.loads(response.read())


def seen(base):
    return control(base, "/_requests")["requests"]


def files(n=5, **extra):
    items = [
        {"id": "f-root", "name": "Raporlar", "path": "/", "folder": True, "when": OLD, "version": 1}
    ]
    for k in range(n):
        items.append(
            {
                "id": f"i{k}",
                "name": f"rapor-{k}.docx",
                "path": "/Raporlar",
                "content": f"metin {k}",
                "when": OLD,
                "version": k + 2,
            }
        )
    items.append(
        {
            "id": "i-ik",
            "name": "maas.xlsx",
            "path": "/IK",
            "content": "x",
            "when": OLD,
            "version": 50,
        }
    )
    return {
        "tenant": "tenant-1",
        "client_id": "app-1",
        "client_secret": SECRET["client_secret"],
        "sites": {
            "site-1": {"name": "Operasyon", "drives": {"d1": {"name": "Belgeler", "items": items}}}
        },
        **extra,
    }


def driver_for(base, settings, **config):
    spec = SourceSpec(
        id="s",
        kind="sharepoint",
        deployment="cloud",
        config={
            "site_ids": ["site-1"],
            "graph_url": f"{base}/v1.0",
            "authority_url": base,
            **config,
        },
    )
    driver = SharePointDriver(spec, SECRET, None, settings)
    driver._http._gaps = {"read": 0, "download": 0}  # no pacing in tests
    return driver


async def collect(gen):
    return [x async for x in gen]


def test_16_3_full_listing_count_scope_and_token_free_download(fake, local):
    control(fake, "/_state", files())
    driver = driver_for(fake, local, folder_paths=["/Raporlar"], exclude_globs=["*-4.docx"])

    async def go():
        count = await driver.count()
        items = await collect(driver.list_changes(None))
        raw = await driver.fetch_raw(
            next(i for i in items if not i.deleted and i.title == "rapor-1.docx")
        )
        cursor = driver.next_cursor()
        await driver.aclose()
        return count, items, raw, cursor

    count, items, raw, cursor = asyncio.run(go())
    live = [i for i in items if not i.deleted]
    assert count == 4 and [i.title for i in live] == [f"rapor-{k}.docx" for k in range(4)]
    # Out of scope (IK folder, excluded glob) is reported as a tombstone, never fetched.
    assert {i.external_id for i in items if i.deleted} == {"d1:i4", "d1:i-ik"}
    assert live[1].breadcrumb_parts == ("Operasyon", "Belgeler", "Raporlar", "rapor-1.docx")
    assert raw.content == b"metin 1" and raw.ext == "docx"
    requests = seen(fake)
    assert [r["path"] for r in requests if r["method"] == "POST"] == ["/tenant-1/oauth2/v2.0/token"]
    download = [r for r in requests if r["path"].startswith("/download/")]
    assert len(download) == 1 and download[0]["authorization"] is False  # the token stays home
    assert json.loads(cursor) == {"d1": f"{fake}/v1.0/drives/d1/root/delta?token=50"}


def test_16_3_delta_uses_the_kept_link_and_reports_deletions(fake, local):
    state = files()
    control(fake, "/_state", state)
    driver = driver_for(fake, local)

    async def first():
        items = await collect(driver.list_changes(None))
        return items, driver.next_cursor()

    _, cursor = asyncio.run(first())
    state["sites"]["site-1"]["drives"]["d1"]["items"][2].update(
        content="yeni", when=NEW, version=60
    )
    state["sites"]["site-1"]["drives"]["d1"]["items"][3] = {
        "id": "i2",
        "deleted": True,
        "version": 61,
    }
    control(fake, "/_state", state)
    delta = driver_for(fake, local)

    async def second():
        items = await collect(delta.list_changes(cursor))
        await delta.aclose()
        await driver.aclose()
        return items, delta.next_cursor()

    items, after = asyncio.run(second())
    assert [(i.external_id, i.deleted) for i in items] == [("d1:i1", False), ("d1:i2", True)]
    listing = [r for r in seen(fake) if r["path"].endswith("/root/delta")]
    assert [r["query"].get("token") for r in listing] == [["50"]]
    assert json.loads(after) == {"d1": f"{fake}/v1.0/drives/d1/root/delta?token=61"}


def test_16_3_permissions_never_open_sharing_links_silently(fake, local):
    state = files(n=1)
    state["sites"]["site-1"]["drives"]["d1"]["items"][1]["permissions"] = [
        {"roles": ["read"], "grantedToV2": {"group": {"displayName": "Finans", "id": "g1"}}},
        {"roles": ["write"], "grantedToV2": {"siteGroup": {"displayName": "Operasyon Üyeleri"}}},
        {"roles": ["read"], "grantedToV2": {"user": {"email": "ayse@example.test"}}},
        {"roles": ["read"], "link": {"scope": "organization", "type": "view"}},
        {"roles": ["read"], "link": {"scope": "anonymous", "type": "view"}},
        {
            "roles": ["read"],
            "link": {"scope": "users"},
            "grantedToIdentitiesV2": [{"user": {"email": "mehmet@example.test"}}],
        },
    ]
    control(fake, "/_state", state)
    driver = driver_for(fake, local)

    async def go():
        items = [i for i in await collect(driver.list_changes(None)) if not i.deleted]
        acl = await driver.acl(items[0], await driver.fetch_raw(items[0]))
        await driver.aclose()
        return acl

    acl = asyncio.run(go())
    assert acl.groups == (
        "group:Finans",
        "sitegroup:Operasyon Üyeleri",
        "link_scope:organization",
        "link_scope:anonymous",
    )
    assert acl.user_emails == ("ayse@example.test", "mehmet@example.test")


def test_16_3_expired_token_is_renewed_once_and_wrong_secret_is_coded(fake, local):
    control(fake, "/_state", files(n=1))
    driver = driver_for(fake, local)

    async def go():
        first = await driver.count()
        control(fake, "/_fault", {"expire_token": True})
        second = await driver.count()
        await driver.aclose()
        return first, second

    assert asyncio.run(go()) == (2, 2)  # rapor-0 and the IK file: no folder filter
    assert [r["path"] for r in seen(fake) if r["method"] == "POST"] == [
        "/tenant-1/oauth2/v2.0/token"
    ] * 2
    control(fake, "/_state", {**files(n=1), "client_secret": "another"})
    result = asyncio.run(driver_for(fake, local).test_connection())
    assert not result.reachable and result.error_code == "source_auth_failed"
    assert SECRET["client_secret"] not in (result.detail or "")


def test_16_3_rate_limit_waits_and_foreign_links_are_refused(fake, local):
    control(fake, "/_state", files(n=1))
    control(fake, "/_fault", {"rate_limit": 2, "retry_after": 4})
    driver = driver_for(fake, local)
    waits = []

    async def fake_sleep(seconds):
        waits.append(seconds)

    driver._http._sleep = fake_sleep
    assert asyncio.run(driver.count()) == 2
    assert [w for w in waits if w >= 1] == [4.0, 4.0]
    with pytest.raises(SourceError) as error:
        driver._http.url("https://elsewhere.example.test/download/x")
    assert error.value.code == "foreign_url"
    asyncio.run(driver.aclose())


def test_16_3_config_and_registry_rules(settings):
    with pytest.raises(ValidationError):
        SharePointConfig(site_ids=[])
    with pytest.raises(ValidationError, match="'..'"):
        SharePointConfig(site_ids=["s"], folder_paths=["/a/../b"])
    assert SharePointConfig(site_ids=["s"], folder_paths=["Raporlar/", "/"]).folder_paths == [
        "/",
        "/Raporlar",
    ]
    assert registry.BUILTIN["sharepoint"] is SharePointDriver
    assert registry._check("sharepoint", SharePointDriver) is SharePointDriver
    offline = settings.model_copy(update={"offline": True})
    with pytest.raises(SourceError) as error:
        registry.driver_for("sharepoint", "cloud", offline)
    assert error.value.code == "source_kind_unavailable"
    with pytest.raises(SourceError) as error:
        registry.driver_for("sharepoint", "server", settings)
    assert error.value.code == "deployment_invalid"


def test_16_3_cursor_survives_the_count_after_the_listing(fake, local):
    # The engine counts before and after a full listing (D4); the second count must not
    # replace the listing's deltaLinks, or the next delta would start from nothing.
    control(fake, "/_state", files(n=2))
    driver = driver_for(fake, local)

    async def go():
        await driver.count()
        await collect(driver.list_changes(None))
        await driver.count()
        cursor = driver.next_cursor()
        await driver.aclose()
        return cursor

    assert json.loads(asyncio.run(go())) == {"d1": f"{fake}/v1.0/drives/d1/root/delta?token=50"}
