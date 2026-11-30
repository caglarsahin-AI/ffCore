"""triage-3 FOLLOWUP-252 against the application: with TRUSTED_PROXIES naming the proxy, the
widget `/auth/exchange` per-address bucket, the audit `ip` and an API key's `allowed_cidrs` see
the client from X-Forwarded-For; one source's garbage no longer locks every exchange behind the
proxy (R-15-0001 MINOR-1, the locking arm). Empty TRUSTED_PROXIES (the default) keeps today's
behaviour: the header is ignored and the proxy is the client. A forged header from a peer that
is not a trusted proxy is ignored.
"""

import pytest
from fastapi.testclient import TestClient

from tests.integration.conftest import CONSOLE_ORIGIN, audit_rows
from tests.integration.runs_fixtures import *  # noqa: F403 - fixtures
from tests.integration.test_03c_keys import PROBE, _create, owner, probe
from tests.integration.test_15_1_widget import _clean_counters, _exchange, _token, widget

__all__ = ["_clean_counters", "owner", "probe", "widget"]  # fixtures used by name below

PROXY = "172.18.0.9"


@pytest.fixture
def trusted(app, app_settings):
    """Run the app with TRUSTED_PROXIES set (the request dependency's settings)."""
    from ffcore.core.config import get_settings

    def apply(proxies):
        settings = app_settings.model_copy(update={"trusted_proxies": list(proxies)})
        app.dependency_overrides[get_settings] = lambda: settings
        return settings

    yield apply
    app.dependency_overrides[get_settings] = lambda: app_settings


def _peer(app, ip):
    client = TestClient(app, base_url=CONSOLE_ORIGIN, client=(ip, 50000))
    client.__enter__()
    return client


def _garbage(client, w, forwarded):
    return client.post(
        "/api/v1/auth/exchange",
        json={"channel_id": w["channel_id"], "token": "not-a-token"},
        headers={"X-Forwarded-For": forwarded},
    ).status_code


def test_tr3_252_one_source_does_not_lock_the_others(app, widget, trusted, monkeypatch):
    from ffcore.channels import kinds

    w = widget
    trusted([PROXY])
    monkeypatch.setattr(kinds, "EXCHANGE_PER_IP_PER_MIN", 2)
    (since,) = w["pg"].execute("SELECT clock_timestamp()").fetchone()
    proxy = _peer(app, PROXY)
    try:
        assert [_garbage(proxy, w, "203.0.113.7") for _ in range(3)][-1] == 429
        token = _token(w["channel_id"], w["key"], w["user_email"])
        other = proxy.post(
            "/api/v1/auth/exchange",
            json={"channel_id": w["channel_id"], "token": token},
            headers={"X-Forwarded-For": "198.51.100.4"},
        )
        assert other.status_code == 200, other.text
    finally:
        proxy.__exit__(None, None, None)
    denied = audit_rows(w["pg"], "channel.exchange", outcome="denied")
    assert denied[-1][2]["reason"] == "ip_limit"
    rows = (
        w["pg"]
        .execute(
            "SELECT DISTINCT host(ip) FROM audit_events"
            " WHERE action LIKE 'channel.exchange%%' AND ts >= %s",
            (since,),
        )
        .fetchall()
    )
    seen = {row[0] for row in rows}
    assert "203.0.113.7" in seen and PROXY not in seen, seen


def test_tr3_252_without_trusted_proxies_the_proxy_is_the_client(app, widget, monkeypatch):
    """Default (known limit, docs): behind a proxy every client shares its bucket."""
    from ffcore.channels import kinds

    w = widget
    monkeypatch.setattr(kinds, "EXCHANGE_PER_IP_PER_MIN", 2)
    proxy = _peer(app, PROXY)
    try:
        assert [_garbage(proxy, w, "203.0.113.7") for _ in range(2)] == [401, 401]
        token = _token(w["channel_id"], w["key"], w["user_email"])
        locked = _exchange(proxy, w["channel_id"], token)
        assert locked.status_code == 429
    finally:
        proxy.__exit__(None, None, None)


def test_tr3_252_allowed_cidrs_follow_the_trusted_header(app, owner, probe, trusted):
    project, client = owner
    created = _create(client, project, allowed_cidrs=["203.0.113.0/24"])
    trusted([PROXY])

    def who(peer, forwarded):
        c = _peer(app, peer)
        try:
            headers = {"Authorization": f"Bearer {created['key']}", "X-Forwarded-For": forwarded}
            return c.get(PROBE, headers=headers).status_code
        finally:
            c.__exit__(None, None, None)

    assert who(PROXY, "203.0.113.7") == 200
    assert who(PROXY, "198.51.100.4") == 403
    # A forged header from a peer that is not a trusted proxy is ignored.
    assert who("198.51.100.9", "203.0.113.7") == 403
    # A client's own entry left of the address the proxy appended is not believed.
    assert who(PROXY, "203.0.113.7, 198.51.100.4") == 403
