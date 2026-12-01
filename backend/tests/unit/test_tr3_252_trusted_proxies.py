"""triage-3 FOLLOWUP-252: behind a reverse proxy the backend saw the proxy's address, so the
widget `/auth/exchange` per-address limit, the API key `allowed_cidrs` and the audit `ip` counted
the proxy, not the client. `TRUSTED_PROXIES` (IP addresses or CIDRs, empty by default = today's
behaviour) names the proxies whose `X-Forwarded-For` is believed; uvicorn's own
ProxyHeadersMiddleware does the parsing (ARCH-09), so every reader of `request.client.host`
gets the same address. The address taken is the rightmost one no trusted proxy added. uvicorn's
implicit `127.0.0.1` trust is switched off (`--no-proxy-headers`): the setting is the only
source. A malformed entry or `*` stops the start (uvicorn would take it as a literal silently).
"""

import asyncio
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI, Request
from pydantic import ValidationError

from ffcore.core.config import Settings
from tests.dummy import SETTINGS_03A
from tests.unit.conftest import OBO_SECRET, SERVICE_TOKEN

REPO = Path(__file__).resolve().parents[3]


def _settings(**changes):
    return Settings(
        deploy_profile="llmaas",
        offline=False,
        service_token=SERVICE_TOKEN,
        obo_jwt_secret=OBO_SECRET,
        egress_allowlist=[],
        allowed_internal_hosts=[],
        **SETTINGS_03A,
        **changes,
    )


def test_tr3_252_default_is_empty():
    assert _settings().trusted_proxies == []


def test_tr3_252_addresses_and_networks_from_a_comma_list():
    settings = _settings(trusted_proxies=" 10.0.0.5, 172.18.0.0/16 ,fd00::/8")
    assert settings.trusted_proxies == ["10.0.0.5", "172.18.0.0/16", "fd00::/8"]


@pytest.mark.parametrize("value", ["*", "nginx", "10.0.0.0/33", "10.0.0.1/8", "10.0.0.5,*"])
def test_tr3_252_wildcard_names_and_malformed_entries_stop_the_start(value):
    with pytest.raises(ValidationError) as caught:
        _settings(trusted_proxies=value)
    assert "TRUSTED_PROXIES" in str(caught.value)


@pytest.mark.parametrize("value", ["0.0.0.0/0", "::/0", "10.0.0.5,0.0.0.0/0", " ::/0 "])
def test_tr3_252_every_address_network_stops_the_start(value):
    """K-TR3-0009 (r2): a `/0` network trusts every peer, so anyone could choose the address
    the audit log, the widget limit and `allowed_cidrs` see; it is refused at start."""
    with pytest.raises(ValidationError) as caught:
        _settings(trusted_proxies=value)
    message = str(caught.value)
    assert "TRUSTED_PROXIES" in message and "every address" in message, message


def _client_of(trusted, peer, forwarded=None):
    from ffcore.core.proxies import TrustedProxyHeaders

    app = FastAPI()

    @app.get("/who")
    async def who(request: Request):
        return {"host": request.client.host}

    wrapped = TrustedProxyHeaders(app, settings=lambda: _settings(trusted_proxies=trusted))
    headers = {"x-forwarded-for": forwarded} if forwarded is not None else {}

    async def call():
        transport = httpx.ASGITransport(app=wrapped, client=(peer, 40000))
        async with httpx.AsyncClient(transport=transport, base_url="http://backend") as client:
            return (await client.get("/who", headers=headers)).json()["host"]

    return asyncio.run(call())


def test_tr3_252_empty_list_ignores_the_header():
    assert _client_of("", "172.18.0.9", "203.0.113.7") == "172.18.0.9"


def test_tr3_252_trusted_proxy_gives_the_client():
    assert _client_of("172.18.0.9", "172.18.0.9", "203.0.113.7") == "203.0.113.7"
    assert _client_of("172.18.0.0/16", "172.18.0.9", "203.0.113.7") == "203.0.113.7"


def test_tr3_252_forged_left_entries_are_not_believed():
    """A client that sends its own header ends left of the address the proxy appended."""
    assert _client_of("172.18.0.9", "172.18.0.9", "10.9.9.9, 203.0.113.7") == "203.0.113.7"


def test_tr3_252_untrusted_peer_header_is_ignored():
    assert _client_of("172.18.0.9", "198.51.100.4", "10.0.0.1") == "198.51.100.4"


def test_tr3_252_the_application_wraps_itself():
    from ffcore.core.proxies import TrustedProxyHeaders
    from ffcore.main import app

    assert TrustedProxyHeaders in [m.cls for m in app.user_middleware]


def test_tr3_252_uvicorn_implicit_trust_is_off():
    dockerfile = (REPO / "backend" / "Dockerfile").read_text(encoding="utf-8")
    cmd = [line for line in dockerfile.splitlines() if line.startswith("CMD ")]
    assert cmd and '"--no-proxy-headers"' in cmd[-1]


def test_tr3_252_a_changed_list_applies_to_the_next_request():
    """The middleware follows the settings the request dependency returns (an override)."""
    from ffcore.core.proxies import TrustedProxyHeaders

    app = FastAPI()

    @app.get("/who")
    async def who(request: Request):
        return {"host": request.client.host}

    current = {"value": ""}
    wrapped = TrustedProxyHeaders(app, settings=lambda: _settings(trusted_proxies=current["value"]))

    async def call():
        transport = httpx.ASGITransport(app=wrapped, client=("172.18.0.9", 40000))
        async with httpx.AsyncClient(transport=transport, base_url="http://backend") as client:
            headers = {"x-forwarded-for": "203.0.113.7"}
            return (await client.get("/who", headers=headers)).json()["host"]

    assert asyncio.run(call()) == "172.18.0.9"
    current["value"] = "172.18.0.9"
    assert asyncio.run(call()) == "203.0.113.7"
