"""16-3-2 r2 (R-16-0029 NOTE-1, the reviewer's probe B): a Confluence Cloud attachment download
answered with a redirect to the media host fails with `egress_too_many_redirects` (docs: an item
error, the page is indexed) and the media host is never asked (`max_redirects=0`)."""

import asyncio
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from ffcore.sources.base import AttachmentRef, ItemRef, SourceError, SourceSpec
from ffcore.sources.confluence import ConfluenceDriver


class _Media(BaseHTTPRequestHandler):
    seen: list[str] = []  # noqa: RUF012 (one server per test)

    def log_message(self, *args):
        pass

    def do_GET(self):  # noqa: N802
        _Media.seen.append(self.path)
        if self.path.startswith("/wiki/download/"):
            self.send_response(302)
            self.send_header("Location", "https://api.media.atlassian.com/file/abc/binary?token=x")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        body = b"never"
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def test_16_3_2_r2_cloud_attachment_redirect_is_never_followed(settings):
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Media)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"  # the cloud driver adds /wiki
    local = settings.model_copy(update={"allowed_internal_hosts": ["127.0.0.1"]})
    spec = SourceSpec(id="c", kind="confluence", deployment="cloud", config={"base_url": base})
    driver = ConfluenceDriver(
        spec, {"email": "s@example.test", "api_token": "dummy-not-secret"}, None, local
    )
    driver._http._gaps = {"read": 0, "download": 0}
    item = ItemRef(external_id="123", title="p")
    att = AttachmentRef(
        name="a.pdf", size=3, modified_at=None, ref="/download/attachments/123/a.pdf"
    )

    async def go():
        async with driver.fetch_attachment(item, att) as chunks:
            return b"".join([c async for c in chunks])

    try:
        with pytest.raises(SourceError) as error:
            asyncio.run(go())
        assert error.value.code == "egress_too_many_redirects"
        assert all(p.startswith("/wiki/") for p in _Media.seen)
    finally:
        server.shutdown()
        server.server_close()
