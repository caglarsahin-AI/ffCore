"""FOLLOWUP-331: the outbound TLS context is built once per process and reused; the egress checks
are not cached.

Building an SSLContext loads the whole CA bundle (httpcore2 on Linux), about 58 ms of CPU, and
SafeOutboundClient did it for every client, even for http:// targets. The context is now shared
while its inputs are the same: OUTBOUND_CA_FILE (the path and the file on disk) and the system
trust file. Everything else still runs per request: the host rules, the DNS answer and the address
check at connect time, every redirect hop, the certificate check in the TLS handshake.
Local servers on 127.0.0.1 only; nothing leaves the machine.
"""

import os
import shutil
import ssl
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from uuid import uuid4

import anyio
import httpcore2
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from ffcore.core import egress
from ffcore.core.egress import (
    EgressDenied,
    EgressRequestFailed,
    EgressTimeout,
    SafeOutboundClient,
)
from ffcore.knowledge.vectorstore import qdrant
from ffcore.knowledge.vectorstore.base import VectorStore, VectorStoreError
from ffcore.knowledge.vectorstore.pgvector import PgVectorStore
from tests.unit.test_260_outbound_ca import _cert, _name, _pem

HOST = "confluence.corp.test"
OTHER_HOST = "wiki.corp.test"
TIMEOUT = EgressTimeout(connect=2, read=2, total=5)
PUBLIC_IP = "93.184.216.34"


def _pki(base, ca_name):
    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca = _cert(_name(ca_name), _name(ca_name), ca_key.public_key(), ca_key, ca=True)
    leaf_key = ec.generate_private_key(ec.SECP256R1())
    leaf = _cert(_name(HOST), _name(ca_name), leaf_key.public_key(), ca_key, ca=False, san=HOST)
    base.mkdir(parents=True, exist_ok=True)
    (base / "ca.pem").write_bytes(_pem(ca))
    (base / "leaf.pem").write_bytes(_pem(leaf))
    (base / "leaf.key").write_bytes(
        leaf_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    return base


@pytest.fixture(scope="module")
def pki(tmp_path_factory):
    base = tmp_path_factory.mktemp("pki331")
    return {
        "a": _pki(base / "a", "FFCore test CA 331 a"),
        "b": _pki(base / "b", "FFCore test CA 331 b"),
    }


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        port = self.server.server_address[1]
        if self.path == "/to-not-allowlisted":
            self._send(302, b"", location="http://evil.example/ok")
        elif self.path == "/to-loopback-literal":
            self._send(302, b"", location=f"http://127.0.0.1:{port}/ok")
        else:
            self._send(200, b"ok")

    def _send(self, status, body, location=None):
        self.send_response(status)
        if location:
            self.send_header("Location", location)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def _serve(server):
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


@pytest.fixture(scope="module")
def http_port():
    server = _serve(ThreadingHTTPServer(("127.0.0.1", 0), _Handler))
    yield server.server_address[1]
    server.shutdown()


@pytest.fixture(scope="module")
def https_port(pki):
    """Presents the leaf that CA "a" signed, for HOST only."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(pki["a"] / "leaf.pem", pki["a"] / "leaf.key")
    server.socket = context.wrap_socket(server.socket, server_side=True)
    _serve(server)
    yield server.server_address[1]
    server.shutdown()


@pytest.fixture(autouse=True)
def fresh_cache():
    egress.clear_ssl_context_cache()
    yield
    egress.clear_ssl_context_cache()


@pytest.fixture
def builds(monkeypatch):
    """Counts how often a context is really built (the expensive step)."""
    calls = []
    build = egress.outbound_ssl_context

    def counting(settings):
        calls.append(settings.outbound_ca_file)
        return build(settings)

    monkeypatch.setattr(egress, "outbound_ssl_context", counting)
    return calls


def _resolver(table):
    calls = []

    async def resolve(host, port):
        calls.append(host)
        answer = table[host]
        return answer.pop(0) if answer and isinstance(answer[0], list) else answer

    resolve.calls = calls
    return resolve


def _configured(settings, **overrides):
    return settings.model_copy(update=overrides)


def _client(settings, resolver, inner=None, **overrides):
    return SafeOutboundClient(
        timeout=TIMEOUT,
        settings=_configured(settings, **overrides),
        resolver=resolver,
        inner_backend=inner,
    )


async def _get(client, url):
    async with client:
        return await client.request("GET", url)


def _contexts(client):
    transport = client._transport
    found = [transport._direct._pool._ssl_context]
    if transport._proxy is not None:
        found.append(transport._proxy._pool._ssl_context)
    return found


def _chain(error):
    while error is not None:
        yield error
        error = error.__cause__ or error.__context__


def _warm(settings, http_port, **overrides):
    """One successful request, so the shared context exists before the check under test."""
    resolver = _resolver({"internal.test": ["127.0.0.1"]})
    overrides.setdefault("allowed_internal_hosts", ["internal.test"])
    client = _client(settings, resolver, **overrides)
    response = anyio.run(_get, client, f"http://internal.test:{http_port}/ok")
    assert (response.status_code, response.text) == (200, "ok")
    return egress.shared_outbound_ssl_context(_configured(settings, **overrides))


# --- the context is reused ------------------------------------------------------------------


def test_331_context_built_once_and_shared_by_every_client(settings, builds, http_port):
    resolver = _resolver({"internal.test": ["127.0.0.1"]})
    clients = [
        _client(settings, resolver, allowed_internal_hosts=["internal.test"]) for _ in range(5)
    ]
    for client in clients:
        response = anyio.run(_get, client, f"http://internal.test:{http_port}/ok")
        assert response.status_code == 200
    assert builds == [None]
    shared = egress.shared_outbound_ssl_context(settings)
    assert all(context is shared for client in clients for context in _contexts(client))


def test_331_policy_http_client_shares_the_context(settings, builds):
    async def open_client():
        async with egress.policy_http_client(timeout=TIMEOUT, settings=settings) as client:
            return client._transport._direct._pool._ssl_context

    first, second = anyio.run(open_client), anyio.run(open_client)
    assert first is second is egress.shared_outbound_ssl_context(settings)
    assert builds == [None]


def test_331_proxy_path_shares_the_context(settings, builds):
    configured = _configured(settings, egress_proxy_url="http://proxy.test:3128")
    client = SafeOutboundClient(timeout=TIMEOUT, settings=configured)
    direct, proxied = _contexts(client)
    assert direct is proxied is egress.shared_outbound_ssl_context(configured)
    assert builds == [None]


def test_331_settings_without_tls_change_reuse_the_context(settings, builds):
    # Other settings (allowlist, offline, internal hosts) are not part of the trust.
    first = egress.shared_outbound_ssl_context(settings)
    other = _configured(settings, egress_allowlist=["example.com"], offline=True)
    assert egress.shared_outbound_ssl_context(other) is first
    assert builds == [None]


def test_331_concurrent_first_use_builds_once(settings, builds):
    with ThreadPoolExecutor(max_workers=8) as pool:
        found = list(pool.map(lambda _: egress.shared_outbound_ssl_context(settings), range(32)))
    assert len({id(context) for context in found}) == 1
    assert builds == [None]


# --- the context follows the CA setting --------------------------------------------------------


def test_331_ca_setting_change_builds_a_new_context(settings, builds, pki):
    public = egress.shared_outbound_ssl_context(settings)
    with_a = _configured(settings, outbound_ca_file=str(pki["a"] / "ca.pem"))
    context_a = egress.shared_outbound_ssl_context(with_a)
    assert context_a is not public
    assert len(context_a.get_ca_certs()) == len(public.get_ca_certs()) + 1
    with_b = _configured(settings, outbound_ca_file=str(pki["b"] / "ca.pem"))
    assert egress.shared_outbound_ssl_context(with_b) not in (public, context_a)
    # Back to a setting seen before: its context is still the right one.
    assert egress.shared_outbound_ssl_context(with_a) is context_a
    assert builds == [None, str(pki["a"] / "ca.pem"), str(pki["b"] / "ca.pem")]


def test_331_ca_file_replaced_in_place_builds_a_new_context(settings, builds, pki, tmp_path):
    path = tmp_path / "corp-ca.pem"
    shutil.copyfile(pki["a"] / "ca.pem", path)
    configured = _configured(settings, outbound_ca_file=str(path))
    before = egress.shared_outbound_ssl_context(configured)
    shutil.copyfile(pki["b"] / "ca.pem", path)
    stat = path.stat()
    # Same size is likely (same key type); move the clock so mtime differs on any file system.
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
    after = egress.shared_outbound_ssl_context(configured)
    assert after is not before
    subjects = [dict(x[0] for x in c["subject"]).get("commonName") for c in after.get_ca_certs()]
    assert "FFCore test CA 331 b" in subjects and "FFCore test CA 331 a" not in subjects
    assert builds == [str(path), str(path)]


def test_331_ca_file_removed_fails_loud_not_stale(settings, pki, tmp_path):
    path = tmp_path / "corp-ca.pem"
    shutil.copyfile(pki["a"] / "ca.pem", path)
    configured = _configured(settings, outbound_ca_file=str(path))
    egress.shared_outbound_ssl_context(configured)
    path.unlink()
    with pytest.raises(OSError):
        egress.shared_outbound_ssl_context(configured)
    # The client fails the same way; no cached context stands in for a missing trust file.
    with pytest.raises(OSError):
        SafeOutboundClient(timeout=TIMEOUT, settings=configured)


def test_331_system_trust_file_change_builds_a_new_context(settings, builds, monkeypatch, tmp_path):
    trust = tmp_path / "system-ca.pem"
    trust.write_bytes(b"one")
    monkeypatch.setattr(egress, "_SYSTEM_TRUST_FILES", (str(trust),))
    first = egress.shared_outbound_ssl_context(settings)
    stat = trust.stat()
    os.utime(trust, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
    assert egress.shared_outbound_ssl_context(settings) is not first
    assert builds == [None, None]


def test_331_clear_cache_builds_again(settings, builds):
    first = egress.shared_outbound_ssl_context(settings)
    egress.clear_ssl_context_cache()
    assert egress.shared_outbound_ssl_context(settings) is not first
    assert builds == [None, None]


# --- TLS verification stays on ------------------------------------------------------------------


def test_331_shared_context_verifies_certificates_and_names(settings, pki):
    for configured in (settings, _configured(settings, outbound_ca_file=str(pki["a"] / "ca.pem"))):
        context = egress.shared_outbound_ssl_context(configured)
        assert context.verify_mode == ssl.CERT_REQUIRED
        assert context.check_hostname is True


def test_331_unknown_ca_still_refused_after_warm_cache(settings, https_port, http_port):
    context = _warm(settings, http_port)
    resolver = _resolver({HOST: ["127.0.0.1"]})
    client = _client(settings, resolver, allowed_internal_hosts=[HOST])
    assert _contexts(client)[0] is context
    with pytest.raises(EgressRequestFailed) as caught:
        anyio.run(_get, client, f"https://{HOST}:{https_port}/ok")
    assert any("CERTIFICATE_VERIFY_FAILED" in str(error) for error in _chain(caught.value))


def test_331_trusted_ca_still_checks_the_host_name(settings, pki, https_port):
    ca = str(pki["a"] / "ca.pem")
    resolver = _resolver({HOST: ["127.0.0.1"], OTHER_HOST: ["127.0.0.1"]})
    good = _client(
        settings, resolver, allowed_internal_hosts=[HOST, OTHER_HOST], outbound_ca_file=ca
    )
    response = anyio.run(_get, good, f"https://{HOST}:{https_port}/ok")
    assert (response.status_code, response.text) == (200, "ok")
    # Same cached context, a name the certificate does not carry: refused in the handshake.
    wrong = _client(
        settings, resolver, allowed_internal_hosts=[HOST, OTHER_HOST], outbound_ca_file=ca
    )
    assert _contexts(wrong)[0] is _contexts(good)[0]
    with pytest.raises(EgressRequestFailed) as caught:
        anyio.run(_get, wrong, f"https://{OTHER_HOST}:{https_port}/ok")
    assert any("CERTIFICATE_VERIFY_FAILED" in str(error) for error in _chain(caught.value))


def test_331_ca_of_another_setting_not_trusted(settings, pki, https_port):
    # The server's CA ("a") is cached for one setting; a client with CA "b" must not trust it.
    egress.shared_outbound_ssl_context(
        _configured(settings, outbound_ca_file=str(pki["a"] / "ca.pem"))
    )
    resolver = _resolver({HOST: ["127.0.0.1"]})
    client = _client(
        settings, resolver, allowed_internal_hosts=[HOST], outbound_ca_file=str(pki["b"] / "ca.pem")
    )
    with pytest.raises(EgressRequestFailed) as caught:
        anyio.run(_get, client, f"https://{HOST}:{https_port}/ok")
    assert any("CERTIFICATE_VERIFY_FAILED" in str(error) for error in _chain(caught.value))


# --- the egress checks still run per request, with the cached context -------------------------


def test_331_not_allowlisted_refused_with_cached_context(settings, http_port):
    _warm(settings, http_port)
    for url, code, overrides in (
        ("https://evil.example/x", "egress_not_allowlisted", {"egress_allowlist": ["example.com"]}),
        (
            "http://example.com/x",
            "egress_offline",
            {"offline": True, "egress_allowlist": ["example.com"]},
        ),
        ("file:///etc/passwd", "egress_invalid_url", {}),
    ):
        resolver = _resolver({})
        with pytest.raises(EgressDenied) as caught:
            anyio.run(_get, _client(settings, resolver, **overrides), url)
        assert caught.value.code == code
        assert resolver.calls == []


def test_331_private_address_refused_with_cached_context(settings, http_port):
    _warm(settings, http_port)
    for answer in (["127.0.0.1"], ["10.0.0.5"], [PUBLIC_IP, "169.254.169.254"]):
        resolver = _resolver({"api.example.com": answer})
        client = _client(settings, resolver, egress_allowlist=["api.example.com"])
        with pytest.raises(EgressDenied) as caught:
            anyio.run(_get, client, "https://api.example.com/x")
        assert caught.value.code == "egress_private_address"


class _RecordingBackend(httpcore2.AsyncNetworkBackend):
    def __init__(self):
        self.dialed = []

    async def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        self.dialed.append(host)
        raise httpcore2.ConnectError("recording backend does not dial")

    async def connect_unix_socket(self, path, timeout=None, socket_options=None):
        raise AssertionError("unix sockets are never used")

    async def sleep(self, seconds):
        await anyio.sleep(seconds)


def test_331_dns_resolved_per_request_rebinding_refused(settings, http_port):
    _warm(settings, http_port)
    rebinding = _resolver({"rebind.example.com": [[PUBLIC_IP], ["127.0.0.1"]]})
    inner = _RecordingBackend()
    first = _client(settings, rebinding, inner, egress_allowlist=["rebind.example.com"])
    with pytest.raises(EgressRequestFailed):
        anyio.run(_get, first, "https://rebind.example.com/")
    second = _client(settings, rebinding, inner, egress_allowlist=["rebind.example.com"])
    assert _contexts(second)[0] is _contexts(first)[0]
    with pytest.raises(EgressDenied) as caught:
        anyio.run(_get, second, "https://rebind.example.com/")
    assert caught.value.code == "egress_private_address"
    assert inner.dialed == [PUBLIC_IP]
    assert rebinding.calls == ["rebind.example.com", "rebind.example.com"]


def test_331_redirect_hops_checked_with_cached_context(settings, http_port):
    _warm(settings, http_port, allowed_internal_hosts=["internal.test"])
    for path in ("/to-not-allowlisted", "/to-loopback-literal"):
        resolver = _resolver({"internal.test": ["127.0.0.1"]})
        client = _client(settings, resolver, allowed_internal_hosts=["internal.test"])
        with pytest.raises(EgressDenied) as caught:
            anyio.run(_get, client, f"http://internal.test:{http_port}{path}")
        assert caught.value.code == "egress_not_allowlisted"


def test_331_redirect_limit_kept_with_cached_context(settings, http_port):
    _warm(settings, http_port, allowed_internal_hosts=["internal.test"])
    resolver = _resolver({"internal.test": ["127.0.0.1"]})
    client = SafeOutboundClient(
        timeout=TIMEOUT,
        settings=_configured(settings, allowed_internal_hosts=["internal.test"]),
        resolver=resolver,
        max_redirects=0,
    )
    with pytest.raises(EgressDenied) as caught:
        anyio.run(_get, client, f"http://internal.test:{http_port}/to-loopback-literal")
    assert caught.value.code == "egress_too_many_redirects"


# --- QdrantStore.delete_by_document: the document's collection only -----------------------------


class _QdrantClient:
    """Stands in for SafeOutboundClient in the Qdrant driver; records every request."""

    calls: list = []
    answers: dict = {}

    def __init__(self, **_):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def request(self, method, url, **kwargs):
        type(self).calls.append(
            (method, url.removeprefix("http://qdrant:6333"), kwargs.get("json"))
        )
        status = type(self).answers.get(method, 200)
        body = {"result": {"collections": [{"name": "kb_a"}, {"name": "kb_b"}, {"name": "x"}]}}
        return SimpleNamespace(status_code=status, content=b"{}", json=lambda: body)


@pytest.fixture
def qdrant_calls(monkeypatch):
    _QdrantClient.calls = []
    _QdrantClient.answers = {}
    monkeypatch.setattr(qdrant, "SafeOutboundClient", _QdrantClient)
    store = qdrant.QdrantStore(
        SimpleNamespace(qdrant_url="http://qdrant:6333", qdrant_api_key=None)
    )
    return store, _QdrantClient


def test_331_qdrant_delete_touches_only_the_document_collection(qdrant_calls):
    store, client = qdrant_calls
    kb_id, document_id = uuid4(), uuid4()
    anyio.run(store.delete_document_in_kb, kb_id, document_id)
    flt = {"must": [{"key": "document_id", "match": {"value": str(document_id)}}]}
    assert client.calls == [
        (
            "POST",
            f"/collections/{qdrant.collection_name(kb_id)}/points/delete?wait=true",
            {"filter": flt},
        )
    ]


def test_331_qdrant_delete_missing_collection_is_nothing_to_delete(qdrant_calls):
    # Before: a collection that does not exist was not listed, so nothing was deleted.
    store, client = qdrant_calls
    client.answers = {"POST": 404}
    anyio.run(store.delete_document_in_kb, uuid4(), uuid4())


@pytest.mark.parametrize(
    ("status", "code"), [(500, "vector_store_error"), (400, "vector_store_error")]
)
def test_331_qdrant_delete_error_codes_unchanged(qdrant_calls, status, code):
    store, client = qdrant_calls
    client.answers = {"POST": status}
    with pytest.raises(VectorStoreError) as kb_scoped:
        anyio.run(store.delete_document_in_kb, uuid4(), uuid4())
    with pytest.raises(VectorStoreError) as all_collections:
        anyio.run(store.delete_by_document, uuid4())
    assert kb_scoped.value.code == all_collections.value.code == code


def test_331_qdrant_delete_unavailable_code_unchanged(monkeypatch):
    class Down(_QdrantClient):
        async def request(self, method, url, **kwargs):
            raise egress.EgressRequestFailed("egress_connect_failed", "qdrant:6333", "refused")

    monkeypatch.setattr(qdrant, "SafeOutboundClient", Down)
    store = qdrant.QdrantStore(
        SimpleNamespace(qdrant_url="http://qdrant:6333", qdrant_api_key=None)
    )
    with pytest.raises(VectorStoreError) as caught:
        anyio.run(store.delete_document_in_kb, uuid4(), uuid4())
    assert caught.value.code == "vector_store_unavailable"


def test_331_delete_by_document_contract_unchanged(qdrant_calls):
    # C5's method keeps its signature and still covers every kb_ collection.
    store, client = qdrant_calls
    document_id = uuid4()
    anyio.run(store.delete_by_document, document_id)
    assert [c[1] for c in client.calls] == [
        "/collections",
        "/collections/kb_a/points/delete?wait=true",
        "/collections/kb_b/points/delete?wait=true",
    ]


def test_331_default_kb_scoped_delete_is_the_contract_delete():
    # Optional and additive to C5: a driver without its own version deletes by document.
    seen = []

    class Store(PgVectorStore):
        def __init__(self):
            pass

        async def delete_by_document(self, document_id):
            seen.append(document_id)

    assert "delete_document_in_kb" not in PgVectorStore.__dict__
    document_id = uuid4()
    anyio.run(Store().delete_document_in_kb, uuid4(), document_id)
    assert seen == [document_id]
    assert VectorStore.delete_document_in_kb is not None


def test_331_remove_vectors_deletes_in_each_documents_kb():
    from ffcore.knowledge import removal

    seen = []

    class Store:
        async def delete_document_in_kb(self, kb_id, document_id):
            seen.append((kb_id, document_id))

        async def delete_by_document(self, document_id):
            raise AssertionError("the kb-scoped delete is used")

    pairs = [(uuid4(), uuid4()), (uuid4(), uuid4())]
    anyio.run(removal.remove_vectors, Store(), pairs)
    assert seen == pairs
