"""Test only (package 16-3): a fake Microsoft Graph for SharePoint/OneDrive document libraries.

Stdlib only; started in the test process on 127.0.0.1 (unit and integration tests), never part
of an installation; no Microsoft address is contacted anywhere in the tests. It serves the
subset the SharePoint driver calls, from synthetic data loaded with `POST /_state`, and records
every request (`GET /_requests`) so a test proves what a run asked for.

  POST /{tenant}/oauth2/v2.0/token          client credentials → access token (form body)
  GET  /v1.0/sites/{site}                   id, name, webUrl
  GET  /v1.0/sites/{site}/drives            document libraries
  GET  /v1.0/drives/{drive}/root/delta      every item (no token) or changes since `token`;
                                            `@odata.nextLink` per page, `@odata.deltaLink` last
  GET  /v1.0/drives/{drive}/items/{id}/permissions
  GET  /download/{drive}/{id}               file bytes, pre-authenticated like the real
                                            `@microsoft.graph.downloadUrl`: a request that
                                            carries an Authorization header is refused (400),
                                            so a test proves the token never leaves for it.
Control: GET /_requests, POST /_reset, POST /_state, POST /_fault
{"rate_limit": n, "retry_after": s, "cut_listing_after": n, "cut_delta_after": n,
"expire_token": true}. `cut_listing_after` drops every listing (the count too) from item n;
`cut_delta_after` only a delta asked with a token (the count lists without one).
r2 (R-16-0021): `page_size` n items per delta page; `next_link_base` an origin the first
next link points at (another host); `self_next_link` a next link that names the page
itself; `site_web_base` the origin of the site's webUrl (its download host).
  GET  /v1.0/drives/{drive}/items/{id}    one item, with `parentReference.path` (r2: a delta
                                            item marked `no_path` lacks it, as Graph's
                                            delta may for SharePoint)

State: {"tenant", "client_id", "client_secret", "sites": {site_id: {"name", "drives":
{drive_id: {"name", "items": [{"id", "name", "path" ("/Folder/sub"), "content", "when",
"version", "folder"?, "deleted"?, "permissions"?: [...], "permissions_page"?: n,
"no_path"?: true, "no_item"?: true, "view"?: {...}}]}}}}} (`view`: the delta answers that
dict as is, a malformed item; `no_item`: the item endpoint answers 404). An item's `version` is the
change sequence: a delta with token t returns the items whose version is greater than t
(deleted ones as `deleted` facets); the deltaLink token is the highest version.
"""

import base64
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlsplit

LOCK = threading.Lock()
STATE: dict = {}
REQUESTS: list[dict] = []
FAULT: dict = {}
TOKENS: set[str] = set()
PAGE = 200


def _content(item: dict) -> bytes:
    if "content_b64" in item:
        return base64.b64decode(item["content_b64"])
    return item.get("content", "").encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    server_version = "fake-graph/1"

    def log_message(self, *args) -> None:  # quiet: the tests read /_requests
        pass

    def _send(self, status: int, payload=None, *, raw: bytes | None = None, headers=None) -> None:
        body = raw if raw is not None else json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header(
            "Content-Type", "application/octet-stream" if raw is not None else "application/json"
        )
        self.send_header("Content-Length", str(len(body)))
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> bytes:
        length = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(length) if length else b""

    def _base(self) -> str:
        return f"http://{self.headers.get('Host')}"

    def _record(self, url) -> None:
        with LOCK:
            REQUESTS.append(
                {
                    "method": self.command,
                    "path": url.path,
                    "query": parse_qs(url.query),
                    "authorization": "Authorization" in self.headers,
                    "host": self.headers.get("Host"),
                }
            )

    # -- control -----------------------------------------------------------------------

    def _control(self, url) -> bool:
        global STATE
        if url.path == "/_requests":
            with LOCK:
                self._send(200, {"requests": list(REQUESTS)})
        elif url.path == "/_reset" and self.command == "POST":
            with LOCK:
                REQUESTS.clear()
                FAULT.clear()
            self._send(200, {"ok": True})
        elif url.path == "/_state" and self.command == "POST":
            data = json.loads(self._body() or b"{}")
            with LOCK:
                STATE = data
                REQUESTS.clear()
                FAULT.clear()
                TOKENS.clear()
            self._send(200, {"ok": True})
        elif url.path == "/_fault" and self.command == "POST":
            data = json.loads(self._body() or b"{}")
            with LOCK:
                FAULT.clear()
                FAULT.update(data)
                if data.get("expire_token"):
                    TOKENS.clear()
            self._send(200, {"ok": True})
        else:
            return False
        return True

    # -- routes --------------------------------------------------------------------------

    def do_GET(self) -> None:  # noqa: N802
        self._route()

    def do_POST(self) -> None:  # noqa: N802
        self._route()

    def _route(self) -> None:
        url = urlsplit(self.path)
        if self._control(url):
            return
        self._record(url)
        if url.path.endswith("/oauth2/v2.0/token") and self.command == "POST":
            self._token(url)
            return
        if url.path.startswith("/download/"):
            self._download(url)
            return
        auth = self.headers.get("Authorization", "")
        if not auth.startswith("Bearer ") or auth[len("Bearer ") :] not in TOKENS:
            self._send(401, {"error": {"code": "InvalidAuthenticationToken"}})
            return
        if FAULT.get("rate_limit", 0) > 0:
            with LOCK:
                FAULT["rate_limit"] -= 1
            self._send(
                429,
                {"error": {"code": "TooManyRequests"}},
                headers={"Retry-After": str(FAULT.get("retry_after", 1))},
            )
            return
        query = {k: v[-1] for k, v in parse_qs(url.query).items()}
        # 16-3-2 (NOTE-1): one percent-encoded segment is one id, as in Graph
        parts = [unquote(p) for p in url.path.split("/") if p]
        if parts[:1] != ["v1.0"]:
            self._send(404, {"error": {"code": "itemNotFound"}})
            return
        self._dispatch(parts[1:], query)

    def _token(self, url) -> None:
        tenant = url.path.split("/")[1]
        form = {k: v[-1] for k, v in parse_qs(self._body().decode()).items()}
        ok = (
            tenant == STATE.get("tenant")
            and form.get("grant_type") == "client_credentials"
            and form.get("client_id") == STATE.get("client_id")
            and form.get("client_secret") == STATE.get("client_secret")
            and form.get("scope") == "https://graph.microsoft.com/.default"
        )
        if not ok:
            self._send(401, {"error": "invalid_client"})
            return
        token = f"fake-token-{len(TOKENS) + 1}"
        with LOCK:
            TOKENS.add(token)
        self._send(200, {"access_token": token, "token_type": "Bearer", "expires_in": 3599})

    def _download(self, url) -> None:
        if "Authorization" in self.headers:
            self._send(400, {"error": "a pre-authenticated URL takes no Authorization header"})
            return
        _, _, drive_id, item_id = url.path.split("/", 3)
        item = self._item(drive_id, item_id)
        if item is None or item.get("deleted"):
            self._send(404, {"error": {"code": "itemNotFound"}})
            return
        self._send(200, raw=_content(item))

    def _drive(self, drive_id: str) -> tuple[str, dict] | None:
        for site_id, site in STATE.get("sites", {}).items():
            if drive_id in site.get("drives", {}):
                return site_id, site["drives"][drive_id]
        return None

    def _item(self, drive_id: str, item_id: str) -> dict | None:
        found = self._drive(drive_id)
        if found is None:
            return None
        return next((i for i in found[1].get("items", []) if i["id"] == item_id), None)

    def _dispatch(self, parts: list[str], q: dict) -> None:
        sites = STATE.get("sites", {})
        if len(parts) == 2 and parts[0] == "sites":
            site = sites.get(parts[1])
            if site is None:
                self._send(404, {"error": {"code": "itemNotFound"}})
                return
            self._send(
                200,
                {
                    "id": parts[1],
                    "name": site["name"],
                    "displayName": site["name"],
                    "webUrl": f"{FAULT.get('site_web_base') or self._base()}"
                    f"/sites/{quote(site['name'])}",
                },
            )
        elif len(parts) == 3 and parts[0] == "sites" and parts[2] == "drives":
            site = sites.get(parts[1])
            if site is None:
                self._send(404, {"error": {"code": "itemNotFound"}})
                return
            drives = [
                {"id": d, "name": v["name"], "driveType": "documentLibrary"}
                for d, v in site.get("drives", {}).items()
            ]
            self._send(200, {"value": drives})
        elif len(parts) == 4 and parts[0] == "drives" and parts[2:] == ["root", "delta"]:
            self._delta(parts[1], q)
        elif (
            len(parts) == 5
            and parts[0] == "drives"
            and parts[2] == "items"
            and parts[4] == "permissions"
        ):
            item = self._item(parts[1], parts[3])
            if item is None or item.get("deleted"):
                self._send(404, {"error": {"code": "itemNotFound"}})
                return
            every = item.get("permissions", [])
            size = item.get("permissions_page") or len(every) or 1
            start = int(q.get("skip", 0))
            payload = {"value": every[start : start + size]}
            if start + size < len(every):
                seg = (quote(parts[1], safe=""), quote(parts[3], safe=""))
                link = f"{self._base()}/v1.0/drives/{seg[0]}/items/{seg[1]}/permissions"
                payload["@odata.nextLink"] = f"{link}?skip={start + size}"
            self._send(200, payload)
        elif len(parts) == 4 and parts[0] == "drives" and parts[2] == "items":
            item = self._item(parts[1], parts[3])
            if item is None or item.get("deleted") or item.get("no_item"):
                self._send(404, {"error": {"code": "itemNotFound"}})
                return
            view = self._view(parts[1], {**item, "no_path": False})
            view.pop("@microsoft.graph.downloadUrl", None)
            self._send(200, view)
        else:
            self._send(404, {"error": {"code": "itemNotFound"}})

    def _delta(self, drive_id: str, q: dict) -> None:
        found = self._drive(drive_id)
        if found is None:
            self._send(404, {"error": {"code": "itemNotFound"}})
            return
        _, drive = found
        items = sorted(drive.get("items", []), key=lambda i: (i.get("version", 0), i["id"]))
        token = q.get("token")
        if token is None:
            changed = [i for i in items if not i.get("deleted")]
        else:
            changed = [i for i in items if i.get("version", 0) > int(token)]
        start = int(q.get("skip", 0))
        cut = FAULT.get("cut_listing_after")
        if cut is None and token is not None:
            cut = FAULT.get("cut_delta_after")
        if cut is not None and start >= cut:
            self.close_connection = True
            self.connection.shutdown(2)
            return
        page = FAULT.get("page_size") or PAGE
        chunk = changed[start : start + page]
        base = f"{self._base()}/v1.0/drives/{drive_id}/root/delta"
        payload = {"value": [self._view(drive_id, i) for i in chunk]}
        if FAULT.get("self_next_link"):
            payload["@odata.nextLink"] = f"{self._base()}{self.path}"
        elif start + page < len(changed):
            more = f"skip={start + page}" + (f"&token={token}" if token is not None else "")
            if start == 0 and FAULT.get("next_link_base"):
                base = f"{FAULT['next_link_base']}/v1.0/drives/{drive_id}/root/delta"
            payload["@odata.nextLink"] = f"{base}?{more}"
        else:
            top = max([i.get("version", 0) for i in items] + [int(token or 0)])
            payload["@odata.deltaLink"] = f"{base}?token={top}"
        self._send(200, payload)

    def _view(self, drive_id: str, item: dict) -> dict:
        if "view" in item:
            return item["view"]
        if item.get("deleted"):
            return {
                "id": item["id"],
                "deleted": {"state": "deleted"},
                "parentReference": {"driveId": drive_id},
            }
        folder = item.get("path", "").rstrip("/")
        view = {
            "id": item["id"],
            "name": item["name"],
            "lastModifiedDateTime": item["when"],
            "webUrl": f"{self._base()}/sites/doc{quote(folder)}/{quote(item['name'])}",
            "parentReference": {"driveId": drive_id, "path": f"/drives/{drive_id}/root:{folder}"},
        }
        if item.get("parent_id"):
            view["parentReference"]["id"] = item["parent_id"]
        if item.get("no_path"):
            del view["parentReference"]["path"]
        if item.get("folder"):
            view["folder"] = {"childCount": 0}
        else:
            content = _content(item)
            view["size"] = item.get("size", len(content))
            view["file"] = {"mimeType": item.get("mimeType", "application/octet-stream")}
            view["@microsoft.graph.downloadUrl"] = (
                f"{self._base()}/download/{drive_id}/{item['id']}"
            )
        return view


def serve(port: int = 0) -> ThreadingHTTPServer:
    """In the test process on loopback only."""
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
