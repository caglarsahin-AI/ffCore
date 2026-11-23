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
from urllib.parse import urlencode, urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ffcore.core.config import Settings
from ffcore.core.egress import EgressError
from ffcore.sources.atlassian import MAX_TRIES, RETRYABLE, AtlassianHttp, _raise_for, _retry_after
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

    def _relpath(self, item: dict) -> str | None:
        parent = (item.get("parentReference") or {}).get("path") or ""
        _, sep, folder = parent.partition("root:")
        if not sep:
            return None
        return posix_join(folder or "/", item.get("name", "")).lstrip("/")

    def _in_scope(self, relpath: str) -> bool:
        path = "/" + relpath
        if self._config.folder_paths and not any(
            f == "/" or path.startswith(f + "/") for f in self._config.folder_paths
        ):
            return False
        if self._config.include_globs and not any(
            fnmatch.fnmatchcase(relpath, g) for g in self._config.include_globs
        ):
            return False
        return not any(fnmatch.fnmatchcase(relpath, g) for g in self._config.exclude_globs)

    async def _delta(self, drive: dict, link: str | None) -> AsyncIterator[dict]:
        link = link or f"/drives/{drive['id']}/root/delta"
        while link:
            body = await self._http.get_json(link)
            for item in body.get("value", []):
                yield item
            if body.get("@odata.deltaLink"):
                self._links[drive["id"]] = body["@odata.deltaLink"]
            link = body.get("@odata.nextLink")

    # -- interface -----------------------------------------------------------------------

    async def test_connection(self) -> ConnectionTest:
        try:
            count = await self.count()
        except SourceError as exc:
            return ConnectionTest(reachable=False, error_code=exc.code, detail=exc.detail)
        return ConnectionTest(reachable=True, count=count)

    async def count(self) -> int | None:
        # The engine counts before and after a full listing (D4): a count's links are not
        # the listing's cursor, so the listing's links are kept as they were.
        listing_links, total = self._links, 0
        self._links = {}
        try:
            for drive in await self._libraries():
                async for item in self._delta(drive, None):
                    if "file" in item and not item.get("deleted"):
                        relpath = self._relpath(item)
                        total += relpath is not None and self._in_scope(relpath)
        finally:
            self._links = listing_links
        return total

    def next_cursor(self) -> str:
        return json.dumps(self._links, sort_keys=True)

    async def list_changes(self, since: str | None) -> AsyncIterator[ItemRef]:
        previous = json.loads(since) if since else {}
        self._links = {}
        for drive in await self._libraries():
            # A library added to the scope since the last run has no link: it is listed whole.
            async for item in self._delta(drive, previous.get(drive["id"])):
                external_id = f"{drive['id']}:{item['id']}"
                if item.get("deleted"):
                    yield ItemRef(external_id=external_id, title=external_id, deleted=True)
                    continue
                if "file" not in item:
                    continue  # folders and other facets
                relpath = self._relpath(item)
                if relpath is None or not self._in_scope(relpath):
                    # Moved out of the folders or globs: it leaves like a deleted file.
                    yield ItemRef(external_id=external_id, title=external_id, deleted=True)
                    continue
                self._listed[external_id] = item
                parts = tuple(p for p in relpath.split("/") if p)
                yield ItemRef(
                    external_id=external_id,
                    title=item.get("name", external_id),
                    url=item.get("webUrl"),
                    updated_at=_when(item.get("lastModifiedDateTime")),
                    size=item.get("size"),
                    space=drive["name"],
                    breadcrumb_parts=(drive["site"], drive["name"], *parts),
                    extra={"name": item.get("name", ""), "relpath": relpath},
                )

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
        body = await self._http.get_json(f"/drives/{drive_id}/items/{item_id}/permissions")
        groups: list[str] = []
        emails: list[str] = []
        for permission in body.get("value", []):
            link = permission.get("link")
            if link is not None and link.get("scope") in ("anonymous", "organization"):
                groups.append(f"link_scope:{link['scope']}")
                continue
            identities = permission.get("grantedToIdentitiesV2") or []
            granted = permission.get("grantedToV2")
            for identity in ([granted] if granted else []) + identities:
                group = identity.get("group")
                site_group = identity.get("siteGroup")
                person = identity.get("user") or identity.get("siteUser") or {}
                if group and (group.get("displayName") or group.get("id")):
                    groups.append(f"group:{group.get('displayName') or group['id']}")
                if site_group and site_group.get("displayName"):
                    groups.append(f"sitegroup:{site_group['displayName']}")
                if person.get("email"):
                    emails.append(person["email"])
        return SourceAcl(
            groups=tuple(dict.fromkeys(groups)), user_emails=tuple(dict.fromkeys(emails))
        )

    def render(self, item: ItemRef, raw: RawPayload) -> Rendered:
        name = item.extra.get("name") or item.title
        return Rendered(content=raw.content, filename=name, breadcrumb=item.breadcrumb_parts)

    async def aclose(self) -> None:
        await self._http.aclose()


def _when(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))
