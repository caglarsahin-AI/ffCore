"""Reviewer probe for 16-3-1 r1 (not part of the branch): the SharePoint driver against a
scripted Graph (server A: Graph + authority) and a separate site host (server B)."""

import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from pydantic import ValidationError

from ffcore.sources.base import ItemRef, SourceError, SourceSpec
from ffcore.sources.sharepoint import SharePointConfig, SharePointDriver, SharePointSecret

SECRET = {"tenant_id": "t", "client_id": "app-1", "client_secret": "dummy-not-secret-rv-16-3"}


class Scripted(BaseHTTPRequestHandler):
    routes: dict = {}
    seen: list = []
    tokens = 0

    def log_message(self, *args):
        return None

    def _answer(self):
        path = self.path.split("?")[0]
        type(self).seen.append(
            {
                "port": self.server.server_address[1],
                "method": self.command,
                "path": self.path,
                "auth": self.headers.get("Authorization"),
            }
        )
        entry = type(self).routes.get(path, (404, {}, b"{}"))
        if callable(entry):
            entry = entry()
        status, headers, body = entry
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        self._answer()

    def do_POST(self):  # noqa: N802
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self._answer()


def js(payload, status=200, headers=None):
    return (status, headers or {}, json.dumps(payload).encode())


@pytest.fixture
def world(settings):
    Scripted.routes, Scripted.seen, Scripted.tokens = {}, [], 0
    servers = [ThreadingHTTPServer(("127.0.0.1", 0), Scripted) for _ in range(3)]
    for server in servers:
        threading.Thread(target=server.serve_forever, daemon=True).start()
    a, b, c = (f"http://127.0.0.1:{s.server_address[1]}" for s in servers)

    def token():
        Scripted.tokens += 1
        return js({"access_token": f"TOK-{Scripted.tokens}"})

    Scripted.routes.update(
        {
            "/t/oauth2/v2.0/token": token,
            "/v1.0/sites/s1": js({"id": "s1", "displayName": "Site", "webUrl": f"{b}/sites/x"}),
            "/v1.0/sites/s1/drives": js({"value": [{"id": "d1", "name": "Docs"}]}),
        }
    )
    local = settings.model_copy(update={"allowed_internal_hosts": ["127.0.0.1"]})
    yield {"a": a, "b": b, "c": c, "settings": local}
    for server in servers:
        server.shutdown()
        server.server_close()


def driver_for(w, **config):
    spec = SourceSpec(
        id="s",
        kind="sharepoint",
        deployment="cloud",
        config={"site_ids": ["s1"], "graph_url": f"{w['a']}/v1.0", "authority_url": w["a"], **config},
    )
    driver = SharePointDriver(spec, SECRET, None, w["settings"])
    driver._http._gaps = {"read": 0, "download": 0}
    driver._http._sleep = lambda s: asyncio.sleep(0)
    return driver


def file(w, n, folder="/A", name=None, download=None, **extra):
    view = {
        "id": f"i{n}",
        "name": name or f"f{n}.docx",
        "lastModifiedDateTime": "2026-01-05T10:00:00Z",
        "webUrl": f"{w['b']}/sites/x{folder}/f{n}.docx",
        "parentReference": {"driveId": "d1", "path": f"/drives/d1/root:{folder.rstrip('/')}"},
        "size": 3,
        "file": {},
        "@microsoft.graph.downloadUrl": download or f"{w['b']}/dl/{n}",
    }
    view.update(extra)
    return {k: v for k, v in view.items() if v is not ...}


def delta_page(w, items, link="DELTA1", next_link=None):
    body = {"value": items}
    if next_link:
        body["@odata.nextLink"] = next_link
    else:
        body["@odata.deltaLink"] = f"{w['a']}/v1.0/drives/d1/root/delta?token={link}"
    return js(body)


def run(coro, timeout=8):
    async def bounded():
        return await asyncio.wait_for(coro, timeout)

    try:
        value = asyncio.run(bounded())
    except SourceError as exc:
        return f"SourceError {exc.code}: {exc.detail}"[:150]
    except TimeoutError:
        return f"NO END within {timeout} s (no guard)"
    except Exception as exc:  # noqa: BLE001
        return f"{type(exc).__name__}: {str(exc)[:110]}"
    return value


async def collect(gen):
    return [x async for x in gen]


def brief(items):
    if isinstance(items, str):
        return items
    return [(i.external_id, "TOMBSTONE" if i.deleted else i.extra.get("relpath")) for i in items]


def auth_by_port(w):
    names = {w["a"].rsplit(":", 1)[1]: "graph", w["b"].rsplit(":", 1)[1]: "site", w["c"].rsplit(":", 1)[1]: "third"}
    return [(names[str(r["port"])], r["method"], r["path"][:40], "Bearer" if r["auth"] else None) for r in Scripted.seen]


def test_rv_t1_where_the_token_goes(world):
    w = world
    Scripted.routes["/v1.0/drives/d1/root/delta"] = delta_page(w, [file(w, 1)], next_link=f"{w['b']}/v1.0/page2")
    Scripted.routes["/v1.0/page2"] = delta_page(w, [file(w, 2, download=f"{w['a']}/dl/2"), file(w, 3, download=f"{w['c']}/dl/3"), file(w, 4, download=...)])
    for n in (1, 2, 3):
        Scripted.routes[f"/dl/{n}"] = (200, {}, b"abc")
    driver = driver_for(w)
    items = run(collect(driver.list_changes(None)))
    print("RV T1 listing with a nextLink on the site host:", brief(items))
    print("RV T1 requests so far:", auth_by_port(w))
    if not isinstance(items, str):
        for item in items:
            before = len(Scripted.seen)
            result = run(driver.fetch_raw(item))
            print(f"RV T1 download {item.external_id}:", result if isinstance(result, str) else f"ok {result.content!r}", "| requests:", auth_by_port(w)[before:])
    print("RV T1 cursor:", driver.next_cursor())
    run(driver.aclose())


def test_rv_t2_pagination_and_cursor(world):
    w = world
    Scripted.routes["/v1.0/drives/d1/root/delta"] = delta_page(w, [file(w, 1)], next_link=f"{w['a']}/v1.0/drives/d1/root/delta")
    driver = driver_for(w)
    print("RV T2 nextLink -> the same page:", brief(run(collect(driver.list_changes(None)), timeout=6)), "| pages asked:", sum(r["path"].startswith("/v1.0/drives/d1/root/delta") for r in Scripted.seen))
    print("RV T2 count() with the same loop:", run(driver.count(), timeout=6))
    Scripted.routes["/v1.0/drives/d1/root/delta"] = js({"value": [file(w, 1)]})
    driver = driver_for(w)
    print("RV T2 last page without deltaLink:", brief(run(collect(driver.list_changes(None)))), "| cursor:", driver.next_cursor())
    Scripted.routes["/v1.0/drives/d1/root/delta"] = delta_page(w, [file(w, 1)])
    driver = driver_for(w)
    for label, since in (
        ("cursor not JSON", "not-json"),
        ("cursor a JSON list", "[]"),
        ("cursor link on another host", json.dumps({"d1": f"{w['c']}/v1.0/drives/d1/root/delta?token=1"})),
        ("cursor of a drive no longer in scope", json.dumps({"gone": f"{w['a']}/x"})),
    ):
        print(f"RV T2 {label}:", brief(run(collect(driver.list_changes(since)))), "| new cursor:", driver.next_cursor())
    for status in (410, 404, 403, 500):
        Scripted.routes["/v1.0/drives/d1/root/delta"] = js({"error": {"code": "resyncRequired"}}, status)
        driver = driver_for(w)
        before = Scripted.tokens
        print(f"RV T2 delta answers {status}:", brief(run(collect(driver.list_changes(None)))), "| token requests:", Scripted.tokens - before)
    Scripted.routes["/v1.0/drives/d1/root/delta"] = js({"error": {}}, 401)
    driver = driver_for(w)
    before = Scripted.tokens
    print("RV T2 delta always 401:", brief(run(collect(driver.list_changes(None)))), "| token requests:", Scripted.tokens - before)


def test_rv_t3_scope_and_paths(world):
    w = world
    items = [
        file(w, 1, folder="/Raporlar"),
        file(w, 2, folder="/Raporlar2"),
        file(w, 3, folder="/raporlar"),
        file(w, 4, folder="/Raporlar", name="OZET.DOCX"),
        file(w, 5, folder="/Raporlar/alt"),
        file(w, 6, parentReference={"driveId": "d1"}),
        file(w, 7, parentReference={"driveId": "d1", "path": "/drive/root:/Raporlar"}),
        file(w, 8, parentReference=...),
        {"id": "i9", "name": "x", "parentReference": {"driveId": "d1"}},
        {"id": "i10", "deleted": {"state": "deleted"}},
        file(w, 11, folder="/Raporlar", name=...),
        file(w, 12, folder="/Raporlar", lastModifiedDateTime="yesterday"),
    ]
    Scripted.routes["/v1.0/drives/d1/root/delta"] = delta_page(w, items[:11])
    driver = driver_for(w, folder_paths=["/Raporlar"], include_globs=["*.docx"])
    print("RV T3 scope /Raporlar + *.docx:", brief(run(collect(driver.list_changes(None)))))
    print("RV T3 count:", run(driver.count()))
    driver = driver_for(w)
    print("RV T3 no filter at all:", brief(run(collect(driver.list_changes(None)))))
    print("RV T3 count without filter:", run(driver.count()))
    Scripted.routes["/v1.0/drives/d1/root/delta"] = delta_page(w, [items[11]])
    print("RV T3 bad date in an item:", brief(run(collect(driver_for(w).list_changes(None)))))
    Scripted.routes["/v1.0/drives/d1/root/delta"] = delta_page(w, [{"name": "no id", "file": {}}])
    print("RV T3 item without id:", brief(run(collect(driver_for(w).list_changes(None)))))


def test_rv_t4_permissions(world):
    w = world
    item = ItemRef(external_id="d1:i1", title="t")

    def acl(permissions, status=200, extra=None):
        body = {"value": permissions, **(extra or {})}
        Scripted.routes["/v1.0/drives/d1/items/i1/permissions"] = js(body, status)
        driver = driver_for(w)
        before = Scripted.tokens
        result = run(driver.acl(item, None))
        if not isinstance(result, str):
            result = f"groups={list(result.groups)} emails={list(result.user_emails)}"
        return f"{result} | token requests {Scripted.tokens - before}"

    user = {"user": {"email": "Ayse@Example.test", "displayName": "Ayse"}}
    cases = {
        "anonymous link": [{"link": {"scope": "anonymous"}}],
        "organization link": [{"link": {"scope": "organization"}, "grantedToIdentitiesV2": [user]}],
        "users link with people": [{"link": {"scope": "users"}, "grantedToIdentitiesV2": [user]}],
        "link without scope": [{"link": {"type": "view"}}],
        "link scope existingAccess": [{"link": {"scope": "existingAccess"}}],
        "link scope ORGANIZATION (case)": [{"link": {"scope": "Organization"}}],
        "link null, grantedToV2 user": [{"link": None, "grantedToV2": user}],
        "legacy grantedTo only": [{"grantedTo": user}],
        "legacy grantedToIdentities only": [{"grantedToIdentities": [user]}],
        "group with name": [{"grantedToV2": {"group": {"displayName": "Finans", "id": "g-1"}}}],
        "group with id only": [{"grantedToV2": {"group": {"id": "g-1"}}}],
        "two groups, same name, different ids": [{"grantedToV2": {"group": {"displayName": "Finans", "id": "g-1"}}}, {"grantedToV2": {"group": {"displayName": "Finans", "id": "g-2"}}}],
        "site group": [{"grantedToV2": {"siteGroup": {"displayName": "Site Members", "id": "5"}}}],
        "everyone except external (siteUser, no email)": [{"grantedToV2": {"siteUser": {"displayName": "Everyone except external users", "loginName": "c:0-.f|rolemanager|spo-grid-all-users/x"}}}],
        "user with userPrincipalName only": [{"grantedToV2": {"user": {"userPrincipalName": "a@example.test", "displayName": "A"}}}],
        "user and siteUser both": [{"grantedToV2": {"user": {"displayName": "no mail"}, "siteUser": {"email": "site@example.test"}}}],
        "roles empty / restricted": [{"roles": [], "grantedToV2": user}],
        "application identity": [{"grantedToV2": {"application": {"displayName": "App", "id": "a"}}}],
        "empty list": [],
        "grantedToV2 not a dict": [{"grantedToV2": "x"}],
    }
    for label, permissions in cases.items():
        print(f"RV T4 {label:46} -> {acl(permissions)}")
    print("RV T4 second page holds an anonymous link        ->", acl([{"grantedToV2": user}], extra={"@odata.nextLink": f"{w['a']}/v1.0/perm2"}))
    for status in (403, 404, 429, 500):
        print(f"RV T4 permissions answer {status}                      -> {acl([], status)}")


def test_rv_t5_token_download_config(world):
    w = world
    Scripted.routes["/v1.0/drives/d1/root/delta"] = delta_page(w, [file(w, 1), file(w, 2), file(w, 3), file(w, 4)])
    Scripted.routes["/dl/1"] = (302, {"Location": f"{w['b']}/dl/real"}, b"")
    Scripted.routes["/dl/real"] = (200, {}, b"abc")
    Scripted.routes["/dl/2"] = (404, {}, b"")
    Scripted.routes["/dl/3"] = (401, {}, b"expired")
    Scripted.routes["/dl/4"] = (200, {}, b"x" * 10)
    driver = driver_for(w)
    items = run(collect(driver.list_changes(None)))
    for item, label in zip(items, ("302 on the same host", "404", "401 (link expired)", "200, 10 bytes (listing said 3)"), strict=False):
        result = run(driver.fetch_raw(item))
        print(f"RV T5 download {label}:", result if isinstance(result, str) else f"ok {len(result.content)} bytes ext={result.ext}")
    print("RV T5 fetch_raw of an item not listed:", run(driver.fetch_raw(ItemRef(external_id="d1:nope", title="t"))))

    for label, route in (
        ("token 200 without access_token", js({"token_type": "Bearer"})),
        ("token 200 not JSON", (200, {}, b"<html>")),
        ("token 400 invalid_client (body echoes the secret)", js({"error": "invalid_client", "error_description": SECRET["client_secret"]}, 400)),
        ("token 302", (302, {"Location": f"{w['c']}/token"}, b"")),
        ("token 500", js({}, 500)),
        ("token 429 always", js({}, 429, {"Retry-After": "0"})),
    ):
        Scripted.routes["/t/oauth2/v2.0/token"] = route
        fresh = driver_for(w)
        before = len(Scripted.seen)
        result = run(collect(fresh.list_changes(None)))
        posts = [r for r in Scripted.seen[before:] if r["method"] == "POST"]
        print(f"RV T5 {label}:", brief(result), "| token posts:", len(posts), "| secret in the message:", SECRET["client_secret"] in str(result))

    secret = SharePointSecret(**SECRET)
    print("RV T5 secret repr hides client_secret:", SECRET["client_secret"] not in repr(secret), "| str:", SECRET["client_secret"] not in str(secret))
    try:
        SharePointSecret(tenant_id="a/b", client_id="x", client_secret=SECRET["client_secret"])
    except ValidationError as exc:
        print("RV T5 tenant 'a/b' refused; secret in the error text:", SECRET["client_secret"] in str(exc))
    for label, config in (
        ("site id with a path", {"site_ids": ["s1/../../users"]}),
        ("site id with a query", {"site_ids": ["s1?$expand=x"]}),
        ("site id empty", {"site_ids": [""]}),
        ("51 sites", {"site_ids": [f"s{i}" for i in range(51)]}),
        ("graph_url http, external host", {"site_ids": ["s"], "graph_url": "http://graph.example.test/v1.0"}),
        ("graph_url with userinfo", {"site_ids": ["s"], "graph_url": "https://u:p@graph.example.test"}),
        ("authority ftp", {"site_ids": ["s"], "authority_url": "ftp://x"}),
        ("folder ..", {"site_ids": ["s"], "folder_paths": ["/a/../b"]}),
        ("unknown field", {"site_ids": ["s"], "base_url": "https://x"}),
    ):
        try:
            model = SharePointConfig.model_validate(config)
            print(f"RV T5 config {label}: accepted", {k: v for k, v in model.model_dump().items() if k in ("site_ids", "graph_url", "folder_paths")} if len(config.get("site_ids", [])) < 5 else "")
        except ValidationError as exc:
            print(f"RV T5 config {label}: refused ({exc.errors()[0]['type']})")
    Scripted.routes["/t/oauth2/v2.0/token"] = lambda: js({"access_token": "TOK"})
    Scripted.routes["/v1.0/sites/s1/../../users"] = js({"id": "x"})
    Scripted.routes["/v1.0/users"] = js({"id": "users-endpoint"})
    odd = driver_for(w, site_ids=["s1/../../users"])
    before = len(Scripted.seen)
    print("RV T5 run with site id 's1/../../users':", brief(run(collect(odd.list_changes(None)))), "| paths asked:", [r["path"] for r in Scripted.seen[before:] if r["method"] == "GET"])
