"""FOLLOWUP-260: outbound https to a host whose certificate a corporate CA signed.

A local https server on 127.0.0.1 presents a leaf certificate signed by a throwaway CA made in
the test (nothing leaves the machine). Without OUTBOUND_CA_FILE the call fails on the
certificate check; with it the call succeeds, and the public trust (the image's system
store) is kept, not replaced. A path that is not a file stops the settings, like LDAP_CA_FILE.
"""

import datetime
import ssl
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import anyio
import httpx2
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from ffcore.core import egress
from ffcore.core.config import Settings
from ffcore.core.egress import EgressRequestFailed, EgressTimeout, SafeOutboundClient
from tests.dummy import SETTINGS_03A
from tests.unit.conftest import OBO_SECRET, SERVICE_TOKEN

HOST = "confluence.corp.test"
CA_NAME = "FFCore test corporate CA 260"
TIMEOUT = EgressTimeout(connect=2, read=2, total=5)


def _name(common_name):
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)])


def _cert(subject, issuer, public_key, signing_key, *, ca, san=None):
    now = datetime.datetime.now(datetime.UTC)
    builder = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(public_key)
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True)
    )
    if ca:
        builder = builder.add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
    if san:
        builder = builder.add_extension(
            x509.SubjectAlternativeName([x509.DNSName(san)]), critical=False
        )
    return builder.sign(signing_key, hashes.SHA256())


def _pem(cert):
    return cert.public_bytes(serialization.Encoding.PEM)


@pytest.fixture(scope="module")
def corp_pki(tmp_path_factory):
    base = tmp_path_factory.mktemp("pki260")
    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca = _cert(_name(CA_NAME), _name(CA_NAME), ca_key.public_key(), ca_key, ca=True)
    leaf_key = ec.generate_private_key(ec.SECP256R1())
    leaf = _cert(_name(HOST), _name(CA_NAME), leaf_key.public_key(), ca_key, ca=False, san=HOST)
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


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        body = b"ok"
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture(scope="module")
def https_port(corp_pki):
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(corp_pki / "leaf.pem", corp_pki / "leaf.key")
    server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address[1]
    server.shutdown()


async def _resolve(host, port):
    assert host == HOST
    return ["127.0.0.1"]


async def _get(client, url):
    async with client:
        return await client.request("GET", url)


def _client(settings, **overrides):
    configured = settings.model_copy(update={"allowed_internal_hosts": [HOST], **overrides})
    return SafeOutboundClient(timeout=TIMEOUT, settings=configured, resolver=_resolve)


def _chain(error):
    while error is not None:
        yield error
        error = error.__cause__ or error.__context__


def test_260_corporate_ca_unknown_without_the_setting(settings, https_port):
    with pytest.raises(EgressRequestFailed) as caught:
        anyio.run(_get, _client(settings), f"https://{HOST}:{https_port}/rest/api/space")
    # The failure is the certificate check, not an address refusal or a connection error.
    assert any("CERTIFICATE_VERIFY_FAILED" in str(error) for error in _chain(caught.value))


def test_260_corporate_ca_trusted_with_outbound_ca_file(settings, corp_pki, https_port):
    client = _client(settings, outbound_ca_file=str(corp_pki / "ca.pem"))
    response = anyio.run(_get, client, f"https://{HOST}:{https_port}/rest/api/space")
    assert (response.status_code, response.text) == (200, "ok")


def test_260_policy_http_client_trusts_it_too(settings, corp_pki, https_port):
    # The MCP SDK path (policy_http_client) shares the transport and so the trust.
    configured = settings.model_copy(
        update={"allowed_internal_hosts": [HOST], "outbound_ca_file": str(corp_pki / "ca.pem")}
    )

    async def call():
        async with egress.policy_http_client(
            timeout=TIMEOUT, settings=configured, resolver=_resolve
        ) as client:
            return await client.get(f"https://{HOST}:{https_port}/x")

    assert anyio.run(call).status_code == 200


def test_260_public_trust_is_kept_not_replaced(settings, corp_pki):
    public = egress.outbound_ssl_context(settings).get_ca_certs()
    configured = settings.model_copy(update={"outbound_ca_file": str(corp_pki / "ca.pem")})
    with_corp = egress.outbound_ssl_context(configured).get_ca_certs()
    subjects = [dict(x[0] for x in cert["subject"]).get("commonName") for cert in with_corp]
    assert CA_NAME in subjects
    assert len(with_corp) == len(public) + 1
    # The public trust is the image's system store (httpcore2 default, SSL_CERT_* not read).
    assert len(public) == len(httpx2.create_ssl_context(trust_env=False).get_ca_certs())


def test_260_missing_ca_file_stops_the_settings():
    with pytest.raises(ValueError) as caught:
        Settings(
            deploy_profile="llmaas",
            offline=False,
            service_token=SERVICE_TOKEN,
            obo_jwt_secret=OBO_SECRET,
            outbound_ca_file="/nonexistent/corp-ca.pem",
            **SETTINGS_03A,
        )
    assert "outbound_ca_file_missing" in str(caught.value)


def test_260_mcp_service_settings_read_empty_as_none(monkeypatch):
    # compose passes OUTBOUND_CA_FILE empty when unset; the MCP services read it like Settings.
    from ffcore.services.mcp_server_common import McpServiceSettings

    monkeypatch.setenv("SERVICE_TOKEN", SERVICE_TOKEN)
    monkeypatch.setenv("OFFLINE", "false")
    monkeypatch.setenv("OUTBOUND_CA_FILE", "")
    assert McpServiceSettings().outbound_ca_file is None
    monkeypatch.setenv("OUTBOUND_CA_FILE", "/nonexistent/corp-ca.pem")
    with pytest.raises(ValueError, match="outbound_ca_file_missing"):
        McpServiceSettings()


def _not_pem_files(base):
    empty = base / "empty.pem"
    empty.write_bytes(b"")
    der = base / "corp-ca.cer"
    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca = _cert(_name(CA_NAME), _name(CA_NAME), ca_key.public_key(), ca_key, ca=True)
    der.write_bytes(ca.public_bytes(serialization.Encoding.DER))
    wrong = base / "notes.txt"
    wrong.write_bytes(b"not a certificate")
    return [empty, der, wrong]


def test_260_not_pem_ca_file_stops_the_settings(tmp_path):
    # An existing file that is not a PEM bundle stops at start-up, not at each outbound call.
    for path in _not_pem_files(tmp_path):
        with pytest.raises(ValueError) as caught:
            Settings(
                deploy_profile="llmaas",
                offline=False,
                service_token=SERVICE_TOKEN,
                obo_jwt_secret=OBO_SECRET,
                outbound_ca_file=str(path),
                **SETTINGS_03A,
            )
        assert "outbound_ca_file_invalid" in str(caught.value), path.name


def test_260_mcp_service_settings_refuse_not_pem_ca_file(monkeypatch, tmp_path):
    from ffcore.services.mcp_server_common import McpServiceSettings

    monkeypatch.setenv("SERVICE_TOKEN", SERVICE_TOKEN)
    monkeypatch.setenv("OFFLINE", "false")
    for path in _not_pem_files(tmp_path):
        monkeypatch.setenv("OUTBOUND_CA_FILE", str(path))
        with pytest.raises(ValueError, match="outbound_ca_file_invalid"):
            McpServiceSettings()


def test_260_pem_ca_file_is_accepted(monkeypatch, corp_pki):
    from ffcore.services.mcp_server_common import McpServiceSettings

    path = str(corp_pki / "ca.pem")
    settings = Settings(
        deploy_profile="llmaas",
        offline=False,
        service_token=SERVICE_TOKEN,
        obo_jwt_secret=OBO_SECRET,
        outbound_ca_file=path,
        **SETTINGS_03A,
    )
    assert settings.outbound_ca_file == path
    monkeypatch.setenv("SERVICE_TOKEN", SERVICE_TOKEN)
    monkeypatch.setenv("OFFLINE", "false")
    monkeypatch.setenv("OUTBOUND_CA_FILE", path)
    assert McpServiceSettings().outbound_ca_file == path
