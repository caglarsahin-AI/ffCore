"""SharePoint Online / OneDrive document libraries as a data source (16-3, `llmaas` only).

Microsoft Graph v1.0 over `SafeOutboundClient` (K-16-0026 S1 A: no SDK, so the egress
allowlist, the forward proxy and the private-address rule apply; OFFLINE refuses the kind).
An application identity (client credentials): `secret {tenant_id, client_id, client_secret}`,
the token from `<authority>/<tenant>/oauth2/v2.0/token`, renewed once when Graph answers 401
and never logged. `config.site_ids[]` (required) names the sites; `drive_names[]` narrows the
libraries, `folder_paths[]` and `include_globs` / `exclude_globs` the files (the network
folder's rule: shell patterns on the path inside the library, `*` crosses `/`).

- **listing:** per library `GET /drives/{id}/root/delta`, following `@odata.nextLink`. A full
  run asks without a token (every item) and keeps the new `@odata.deltaLink`s; a delta run asks
  with the kept links. The cursor is the driver's own (`cursor_kind = "token"`): a JSON map
  library → deltaLink, stored by the engine only when the run had no error.
- **deletions (R10.3):** an item with the `deleted` facet, or one moved out of the configured
  folders or globs, is a tombstone (`tombstones = True`); the engine applies the same safe
  delete rule as a full run, the ratio over the source's total (C20).
- **count (K-16-0026 S2 A):** Graph gives no item total for a library, so the driver counts
  by a listing (a delta without a token, metadata only), before and after a full listing.
- **bytes:** the item's pre-authenticated `@microsoft.graph.downloadUrl`, on the site's own
  host (allowed beside the Graph origin), fetched **without** the Graph token. The file is the
  document; there are no attachments. Kapı 0 decides from the listing (name, size, date).
- **permissions (C15, S3 A):** `GET /drives/{d}/items/{i}/permissions` (the effective list,
  inherited ones included): Azure AD groups → `group:<name>`, SharePoint groups →
  `sitegroup:<name>`, people → their e-mail (matched to platform users), sharing links with
  scope `anonymous` or `organization` → `link_scope:<scope>` (never opened silently: a mapping
  row decides), links to named people → those people. No permission → no group → admins only.
"""

import fnmatch
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from posixpath import join as posix_join
from urllib.parse import quote, urlencode, urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ffcore.core.config import Settings
from ffcore.core.egress import EgressError
from ffcore.sources.atlassian import (
    MAX_TRIES,
    RETRYABLE,
    AtlassianHttp,
    PageGuard,
    _origin,
    _raise_for,
    _retry_after,
)
from ffcore.sources.base import (
    AttachmentRef,
    ConnectionTest,
    ItemRef,
    RawPayload,
    Rendered,
    SourceAcl,
    SourceError,
    SourceSpec,
)

GRAPH_URL = "https://graph.microsoft.com/v1.0"
AUTHORITY_URL = "https://login.microsoftonline.com"
SCOPE = "https://graph.microsoft.com/.default"
MAX_BYTES = 500 * 1024 * 1024  # Kapı 0's attachment limit; a library file is read whole
MAX_DEPTH = 64  # K-16-0043: folders above a path-less file resolved one by one, at most


def _seg(graph_id: str) -> str:
    """An id Graph answered with, as one path segment (16-3-1 r2 NOTE-1): `/`, `?`, `#` and
    `%` are escaped, so the app token never reaches another Graph endpoint. A whole `.` or `..`
    segment would still be resolved by the HTTP client, so its dots are escaped too."""
    segment = quote(graph_id, safe="")
    return segment.replace(".", "%2E") if segment in (".", "..") else segment


def _http_url(value: str) -> str:
    parts = urlsplit(value.strip())
    if parts.scheme not in ("https", "http") or not parts.hostname:
        raise ValueError("must be an http(s) URL")
    if parts.username or parts.password or parts.query or parts.fragment:
        raise ValueError("must not carry credentials, a query or a fragment")
    return value.strip().rstrip("/")


class SharePointConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    site_ids: list[str] = Field(min_length=1, max_length=50, description="Graph site ids.")
    drive_names: list[str] = Field(default_factory=list, description="Empty: every library.")
    folder_paths: list[str] = Field(default_factory=list, description="Empty: the whole library.")
    include_globs: list[str] = Field(default_factory=list)
    exclude_globs: list[str] = Field(default_factory=list)
    # Sovereign clouds and the tests' fake Graph; the defaults are Microsoft's global cloud.
    graph_url: str = GRAPH_URL
    authority_url: str = AUTHORITY_URL

    @field_validator("graph_url", "authority_url")
    @classmethod
    def _urls(cls, value: str) -> str:
        return _http_url(value)

    @field_validator("site_ids")
    @classmethod
    def _sites(cls, value: list[str]) -> list[str]:
        # R-16-0021 MINOR-3: a site id is written into the Graph path; it is one segment of
        # Graph's own form (`host,guid,guid` or a plain id), never a path, query or `..`.
        out = []
        for site_id in value:
            clean = site_id.strip()
            if (
                not clean
                or clean in (".", "..")
                or any(c in clean for c in "/?#\\%")
                or any(c.isspace() for c in clean)
            ):
                raise ValueError("a site id is one Graph id (host,guid,guid), not a path")
            out.append(clean)
        return out

    @field_validator("folder_paths")
    @classmethod
    def _folders(cls, value: list[str]) -> list[str]:
        out = []
        for path in value:
            clean = "/" + path.strip().strip("/")
            if ".." in clean.split("/"):
                raise ValueError("folder path must not contain '..'")
            out.append(clean.rstrip("/") or "/")
        return sorted(dict.fromkeys(out))


class SharePointSecret(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    tenant_id: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9.-]+$")
    client_id: str = Field(min_length=1, max_length=100)
    client_secret: str = Field(min_length=1, max_length=4096, repr=False)


class GraphHttp(AtlassianHttp):
    """`AtlassianHttp` (pacing, Retry-After, origin rule) with a client-credentials token."""

    def __init__(self, config: SharePointConfig, secret: dict, settings: Settings, *, client=None):
        super().__init__(config.graph_url, "", settings, client=client)
        self._token_url = f"{config.authority_url}/{secret['tenant_id']}/oauth2/v2.0/token"
        self._form = urlencode(
            {
                "grant_type": "client_credentials",
                "client_id": secret["client_id"],
                "client_secret": secret["client_secret"],
                "scope": SCOPE,
            }
        )
        self.allow_origin(self._token_url)
        self._headers.pop("Authorization", None)

    async def _token(self) -> None:
        for attempt in range(1, MAX_TRIES + 1):
            async with self._slots:
                await self._pace("read")
                try:
                    response = await self._http("read").request(
                        "POST",
                        self._token_url,
                        headers={"Content-Type": "application/x-www-form-urlencoded"},
                        content=self._form,
                    )
                except EgressError as exc:
                    raise SourceError(
                        exc.code, "the identity provider could not be reached"
                    ) from None
            if response.status_code in RETRYABLE and attempt < MAX_TRIES:
                await self._sleep(_retry_after(response, attempt))
                continue
            if response.status_code in (400, 401):
                # invalid_client / unauthorized_client: the body is not logged (it may echo ids).
                raise SourceError(
                    "source_auth_failed", "the identity provider refused the credentials"
                )
            _raise_for(response.status_code)
            try:
                token = json.loads(response.content)["access_token"]
            except (ValueError, KeyError, TypeError):
                raise SourceError(
                    "source_bad_response", "the identity provider answered no token"
                ) from None
            self._headers["Authorization"] = f"Bearer {token}"
            return
        raise SourceError("rate_limited", "the identity provider kept refusing")

    async def get_json(self, link: str, params: dict | None = None) -> dict:
        # R-16-0021 MINOR-1: a call with the token goes to the Graph origin only; the site
        # host (an allowed origin for the pre-authenticated downloads) never gets it.
        if _origin(self.url(link)) != _origin(self.base):
            raise SourceError("foreign_url", "Graph linked to another host; not followed")
        if "Authorization" not in self._headers:
            await self._token()
        try:
            return await super().get_json(link, params)
        except SourceError as exc:
            if exc.code != "source_auth_failed":
                raise
        await self._token()  # the token expired in the middle of a run: renewed once
        return await super().get_json(link, params)


class SharePointDriver:
    kind = "sharepoint"
    tombstones = True
    cursor_kind = "token"
    deployments = ("cloud",)
    internet_deployments = ("cloud",)
    config_model = SharePointConfig
    secret_model = SharePointSecret
    count_method = "listing"
    # Addresses the API checks against the platform's own services (16-2 rule).
    url_fields = ("graph_url", "authority_url")

    def __init__(self, spec: SourceSpec, secret: dict | None, http, settings: Settings) -> None:
        if not secret:
            raise SourceError("secret_required", "SharePoint sources need an application identity")
        self._config = SharePointConfig.model_validate(spec.config)
        self._http = GraphHttp(self._config, secret, settings, client=http)
        self._drives: list[dict] | None = None
        self._links: dict[str, str] = {}
        self._listed: dict[str, dict] = {}
        self.path_missing = 0  # files the last count met without a path (MAJOR-1)
        # K-16-0043 A: folder id → path (None: cannot be told) and the listing's folders.
        self._folders: dict[tuple[str, str], str | None] = {}
        self._nodes: dict[tuple[str, str], tuple[str | None, str]] = {}

    # -- scope ---------------------------------------------------------------------------

    async def _libraries(self) -> list[dict]:
        if self._drives is None:
            drives = []
            for site_id in self._config.site_ids:
                site = await self._http.get_json(f"/sites/{site_id}")
                if site.get("webUrl"):
                    self._http.allow_origin(site["webUrl"])  # downloadUrl lives on the site host
                body = await self._http.get_json(f"/sites/{site_id}/drives")
                for drive in body.get("value", []):
                    if (
                        self._config.drive_names
                        and drive.get("name") not in self._config.drive_names
                    ):
                        continue
                    drives.append(
                        {
                            "id": drive["id"],
                            "name": drive.get("name", ""),
                            "site": site.get("displayName") or site.get("name") or site_id,
                        }
                    )
            self._drives = drives
        return self._drives

    @staticmethod
    def _folder_of(item: dict) -> str | None:
        """The folder `parentReference.path` names (`/A/B`, `/` for the root), or None."""
        parent = (item.get("parentReference") or {}).get("path") or ""
        _, sep, folder = parent.partition("root:")
        return (folder or "/") if sep else None

    def _note_folder(self, drive_id: str, item: dict) -> None:
        """A folder the listing passed: its name and parent, so a later child without a path
        resolves without a call (a full listing carries every folder)."""
        if isinstance(item, dict) and isinstance(item.get("id"), str):
            if "root" in item:
                self._folders[(drive_id, item["id"])] = "/"
            elif "folder" in item:
                parent = item.get("parentReference") or {}
                self._nodes[(drive_id, item["id"])] = (parent.get("id"), item.get("name", ""))
                folder = self._folder_of(item)
                if folder is not None:
                    self._folders[(drive_id, item["id"])] = posix_join(folder, item["name"])

    async def _folder_path(self, drive_id: str, folder_id: str | None, depth: int = 0):
        """K-16-0043 A: a folder's path from its id (the listing's folders first, then
        `GET /drives/{d}/items/{id}` once per folder per run); None when it cannot be told
        (404, no name or parent, deeper than MAX_DEPTH)."""
        if not isinstance(folder_id, str) or depth > MAX_DEPTH:
            return None
        key = (drive_id, folder_id)
        if key in self._folders:
            return self._folders[key]
        if key in self._nodes:
            parent_id, name = self._nodes[key]
        else:
            try:
                body = await self._http.get_json(
                    f"/drives/{_seg(drive_id)}/items/{_seg(folder_id)}",
                    {"$select": "id,name,parentReference,root"},
                )
            except SourceError as exc:
                if exc.code != "source_not_found":
                    raise
                self._folders[key] = None
                return None
            if not isinstance(body, dict):
                return None
            if "root" in body:
                self._folders[key] = "/"
                return "/"
            folder = self._folder_of(body)
            if folder is not None and body.get("name"):
                self._folders[key] = posix_join(folder, body["name"])
                return self._folders[key]
            parent_id, name = (body.get("parentReference") or {}).get("id"), body.get("name")
        if not name:
            return None
        above = await self._folder_path(drive_id, parent_id, depth + 1)
        self._folders[key] = None if above is None else posix_join(above, name)
        return self._folders[key]

    async def _relpath(self, drive_id: str, item: dict) -> str | None:
        """The path inside the library, or None when it cannot be told (R-16-0021 MAJOR-1:
        such an item is a coded error, never "moved out of scope"). Graph's delta may leave
        `parentReference.path` out (SharePoint, OneDrive for Business): the parent folder is
        then resolved by its id (K-16-0043 A)."""
        folder = self._folder_of(item)
        if folder is None:
            folder = await self._folder_path(
                drive_id, (item.get("parentReference") or {}).get("id")
            )
        if folder is None:
            return None
        return posix_join(folder, item.get("name", "")).lstrip("/")

    def _in_scope(self, relpath: str) -> bool:
        # NOTE-7: SharePoint paths are case-insensitive; folders and patterns match so too.
        path = "/" + relpath.casefold()
        relpath = relpath.casefold()
        if self._config.folder_paths and not any(
            f == "/" or path.startswith(f.casefold() + "/") for f in self._config.folder_paths
        ):
            return False
        if self._config.include_globs and not any(
            fnmatch.fnmatchcase(relpath, g.casefold()) for g in self._config.include_globs
        ):
            return False
        return not any(
            fnmatch.fnmatchcase(relpath, g.casefold()) for g in self._config.exclude_globs
        )

    async def _pages(self, link: str) -> AsyncIterator[dict]:
        """A Graph collection, following `@odata.nextLink` under the 16-2 page guard
        (R-16-0021 MINOR-2: a link seen before is `pagination_loop`, not an endless run)."""
        guard = PageGuard()
        while link:
            guard.next(link)
            body = await self._http.get_json(link)
            if not isinstance(body, dict) or not isinstance(body.get("value", []), list):
                raise SourceError("source_bad_response", "Graph answered no item collection")
            yield body
            link = body.get("@odata.nextLink")
            if link is not None and not isinstance(link, str):
                raise SourceError("source_bad_response", "Graph answered a malformed next link")

    async def _delta(self, drive: dict, link: str | None) -> AsyncIterator[dict]:
        async for body in self._pages(link or f"/drives/{_seg(drive['id'])}/root/delta"):
            for item in body.get("value", []):
                yield item
            if isinstance(body.get("@odata.deltaLink"), str):
                self._links[drive["id"]] = body["@odata.deltaLink"]

    # -- interface -----------------------------------------------------------------------

    async def test_connection(self) -> ConnectionTest:
        try:
            count = await self.count()
        except SourceError as exc:
            return ConnectionTest(reachable=False, error_code=exc.code, detail=exc.detail)
        if self.path_missing:
            # R-16-0021 E2: files without a path are not counted; the test says so instead
            # of answering "reachable, N" alone.
            return ConnectionTest(
                reachable=True,
                count=count,
                error_code="item_path_missing",
                detail=f"{self.path_missing} files came without a path and are not indexed",
            )
        return ConnectionTest(reachable=True, count=count)

    async def count(self) -> int | None:
        # The engine counts before and after a full listing (D4): a count's links are not
        # the listing's cursor, so the listing's links are kept as they were. A path is
        # resolved as the listing resolves it (the scope needs it, and D4 compares the count
        # with what the listing saw); a file whose path cannot be told is not counted (the
        # listing refuses it, so it is not seen either) and is reported in `path_missing`.
        listing_links, total, missing = self._links, 0, 0
        self._links = {}
        try:
            for drive in await self._libraries():
                async for item in self._delta(drive, None):
                    self._note_folder(drive["id"], item)
                    if not isinstance(item, dict) or "file" not in item or item.get("deleted"):
                        continue
                    try:
                        relpath = await self._relpath(drive["id"], item)
                    except (TypeError, AttributeError):
                        relpath = None  # malformed: the listing names it item_malformed
                    if relpath is None:
                        missing += 1
                        continue
                    total += self._in_scope(relpath)
        finally:
            self._links = listing_links
        self.path_missing = missing
        return total

    def next_cursor(self) -> str:
        return json.dumps(self._links, sort_keys=True)

    async def list_changes(self, since: str | None) -> AsyncIterator[ItemRef]:
        previous = _cursor(since)
        self._links = {}
        for drive in await self._libraries():
            # A library added to the scope since the last run has no link: it is listed whole.
            async for item in self._delta(drive, previous.get(drive["id"])):
                self._note_folder(drive["id"], item)
                try:
                    ref = await self._ref(drive, item)
                except (KeyError, TypeError, ValueError, AttributeError):
                    # NOTE-4: a malformed item is an item error; the listing goes on.
                    item_id = item.get("id") if isinstance(item, dict) else None
                    external_id = f"{drive['id']}:{item_id if isinstance(item_id, str) else '?'}"
                    ref = ItemRef(
                        external_id=external_id, title=external_id, refused="item_malformed"
                    )
                if ref is not None:
                    yield ref

    async def _ref(self, drive: dict, item: dict) -> ItemRef | None:
        external_id = f"{drive['id']}:{item['id']}"
        if not isinstance(item["id"], str):
            raise TypeError("item id")
        if item.get("deleted"):
            return ItemRef(external_id=external_id, title=external_id, deleted=True)
        if "file" not in item:
            return None  # folders and other facets
        relpath = await self._relpath(drive["id"], item)
        if relpath is None:
            # MAJOR-1: no path is not "out of scope": the file stays, the run names it.
            return ItemRef(
                external_id=external_id,
                title=item.get("name") or external_id,
                refused="item_path_missing",
            )
        if not self._in_scope(relpath):
            # Moved out of the folders or globs: it leaves like a deleted file.
            return ItemRef(external_id=external_id, title=external_id, deleted=True)
        parts = tuple(p for p in relpath.split("/") if p)
        ref = ItemRef(
            external_id=external_id,
            title=item.get("name", external_id),
            url=item.get("webUrl"),
            updated_at=_when(item.get("lastModifiedDateTime")),
            size=item.get("size"),
            space=drive["name"],
            breadcrumb_parts=(drive["site"], drive["name"], *parts),
            extra={"name": item.get("name", ""), "relpath": relpath},
        )
        self._listed[external_id] = item
        return ref

    async def fetch_raw(self, item: ItemRef) -> RawPayload:
        listed = self._listed.pop(item.external_id, None)
        if listed is None:
            raise SourceError("item_not_listed", f"file {item.external_id} was not in the listing")
        link = listed.get("@microsoft.graph.downloadUrl")
        if not link:
            raise SourceError("attachment_gone", "the listing gave no download link")
        chunks, size = [], 0
        async with self._http.stream(link, authorized=False) as body:
            async for chunk in body:
                size += len(chunk)
                if size > MAX_BYTES:
                    raise SourceError("too_large", "the file is over the 500 MB limit")
                chunks.append(chunk)
        name = item.extra.get("name") or item.title
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else "bin"
        return RawPayload(content=b"".join(chunks), ext=ext)

    async def list_attachments(
        self, item: ItemRef, raw: RawPayload
    ) -> AsyncIterator[AttachmentRef]:
        return
        yield  # the file is the document: no attachments

    @asynccontextmanager
    async def fetch_attachment(self, item: ItemRef, attachment: AttachmentRef):
        raise SourceError("attachment_gone", "SharePoint files have no attachments")
        yield  # pragma: no cover

    async def acl(self, item: ItemRef, raw: RawPayload) -> SourceAcl:
        drive_id, item_id = item.external_id.split(":", 1)
        groups: list[str] = []
        emails: list[str] = []
        # NOTE-3: every page of the permission list (a missing page would close the file).
        async for body in self._pages(
            f"/drives/{_seg(drive_id)}/items/{_seg(item_id)}/permissions"
        ):
            try:
                _permissions(body.get("value", []), groups, emails)
            except (KeyError, TypeError, ValueError, AttributeError):
                # NOTE-4: a malformed permission entry is this item's error, never "no group".
                raise SourceError(
                    "item_malformed", "Graph answered a malformed permission entry"
                ) from None
        return SourceAcl(
            groups=tuple(dict.fromkeys(groups)), user_emails=tuple(dict.fromkeys(emails))
        )

    def render(self, item: ItemRef, raw: RawPayload) -> Rendered:
        name = item.extra.get("name") or item.title
        return Rendered(content=raw.content, filename=name, breadcrumb=item.breadcrumb_parts)

    async def aclose(self) -> None:
        await self._http.aclose()


def _permissions(entries: list, groups: list[str], emails: list[str]) -> None:
    for permission in entries:
        link = permission.get("link")
        if link is not None and link.get("scope") in ("anonymous", "organization"):
            groups.append(f"link_scope:{link['scope']}")
            continue
        identities = permission.get("grantedToIdentitiesV2") or []
        granted = permission.get("grantedToV2")
        for identity in ([granted] if granted else []) + list(identities):
            group = identity.get("group")
            site_group = identity.get("siteGroup")
            person = identity.get("user") or identity.get("siteUser") or {}
            if group and (group.get("displayName") or group.get("id")):
                groups.append(f"group:{group.get('displayName') or group['id']}")
            if site_group and site_group.get("displayName"):
                groups.append(f"sitegroup:{site_group['displayName']}")
            if person.get("email"):
                emails.append(person["email"])


def _cursor(since: str | None) -> dict[str, str]:
    """The driver's own cursor: library id → deltaLink. Anything else is `cursor_malformed`
    (NOTE-4): the listing stops with a code and the kept cursor stays; a full run (which
    lists without it) writes a new one."""
    if not since:
        return {}
    try:
        links = json.loads(since)
    except ValueError:
        links = None
    if not isinstance(links, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in links.items()
    ):
        raise SourceError("cursor_malformed", "the kept cursor is not a map of delta links")
    return links


def _when(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))
