"""17-2 acceptance: OIDC sign-in (authorization code + PKCE) against the fake provider in
process: full flow with JIT and group mapping, one-time state bound to the browser, token
refusals audited, provider down 503, airgap external issuer, egress allowlist, no IdP token
stored or logged, provider test, linking, the resolver for 15."""

import asyncio
import uuid

import pytest

from tests import oidc_fixture as ox
from tests.integration.conftest import audit_rows

API = "/api/v1"


@pytest.fixture
def fake():
    from ffcore.core import oidc_auth

    provider = ox.FakeProvider()
    oidc_auth.reset_cache()
    yield provider
    provider.stop()
    oidc_auth.reset_cache()


@pytest.fixture
def configure(app, app_settings, fake):
    from ffcore.core.config import get_settings

    def apply(**changes):
        settings = ox.oidc_settings(app_settings, fake, **changes)
        app.dependency_overrides[get_settings] = lambda: settings
        return settings

    apply()
    return apply


@pytest.fixture
def person(fake):
    """A fresh identity at the provider (the integration database is shared)."""
    tag = uuid.uuid4().hex[:8]
    user = {
        "sub": f"sub-{tag}",
        "email": f"oidc-{tag}@example.test",
        "name": f"OIDC {tag}",
        "groups": [f"grp-{tag}"],
    }
    fake.mode("ok", **user)
    return user


@pytest.fixture
def root(make_user, client_factory):
    _, email = make_user(superadmin="edit")
    return client_factory(email)


def begin(client):
    response = client.get(f"{API}/auth/oidc/start", follow_redirects=False)
    assert response.status_code == 302, response.text
    return response.headers["location"]


def finish(client, query):
    return client.post(
        f"{API}/auth/oidc/callback", json={"code": query["code"], "state": query["state"]}
    )


def sign_in(client):
    return finish(client, ox.authorize(begin(client)))


def user_row(pg, sub):
    return pg.execute(
        "SELECT id, auth_source, external_id, password_hash, is_active, email FROM users"
        " WHERE auth_source = 'oidc' AND external_id = %s AND deleted_at IS NULL",
        (sub,),
    ).fetchone()


# --- the flow ---


def test_17_2_oidc_full_flow_provisions_user(
    configure, fake, person, root, make_project, client_factory, pg
):
    project = make_project()
    mapped = root.post(
        f"{API}/projects/{project}/identity-mappings",
        json={"provider": "oidc", "external_group": person["groups"][0], "role": "user"},
    )
    assert mapped.status_code == 201, mapped.text
    client = client_factory()
    location = begin(client)
    assert "code_challenge_method=S256" in location and "nonce=" in location
    assert f"redirect_uri={ox.REDIRECT.replace(':', '%3A').replace('/', '%2F')}" in location
    response = finish(client, ox.authorize(location))
    assert response.status_code == 200, response.text
    me = response.json()
    assert me["user"]["auth_source"] == "oidc" and me["role"] == "user"
    row = user_row(pg, person["sub"])
    assert row[1] == "oidc" and row[3] is None and row[5] == person["email"]
    assert client.get(f"{API}/auth/me").status_code == 200  # the platform's own cookie
    assert client.get(f"{API}/projects/{project}/chat/agents").status_code == 200
    assert audit_rows(pg, "auth.login", "success")[-1][2]["source"] == "oidc"
    providers = client_factory().get(f"{API}/auth/providers").json()
    assert providers["oidc"] is True


def test_17_2_oidc_state_is_one_time_and_bound_to_the_browser(
    configure, fake, person, client_factory, pg
):
    client = client_factory()
    query = ox.authorize(begin(client))
    assert finish(client, query).status_code == 200
    replay = finish(client, query)
    assert replay.status_code == 400
    assert replay.json()["error"]["code"] == "oidc_state_invalid"
    # a state started in one browser cannot be finished in another (login CSRF)
    other = ox.authorize(begin(client_factory()))
    stranger = finish(client_factory(), other)
    assert stranger.status_code == 400
    assert stranger.json()["error"]["code"] == "oidc_state_invalid"
    bogus = client.post(f"{API}/auth/oidc/callback", json={"code": "x", "state": "nope"})
    assert bogus.status_code == 400
    reasons = [r[2]["reason"] for r in audit_rows(pg, "auth.login", "denied")[-3:]]
    assert all(r.startswith("oidc_state") for r in reasons), reasons


@pytest.mark.parametrize(
    ("mode", "code"),
    [
        ("wrong_aud", "oidc_audience_invalid"),
        ("expired", "oidc_token_expired"),
        ("alg_none", "oidc_token_invalid"),
        ("hs256", "oidc_token_invalid"),
        ("wrong_nonce", "oidc_nonce_mismatch"),
        ("groups_overflow", "groups_claim_overflow"),
    ],
)
def test_17_2_oidc_token_rejections(mode, code, configure, fake, person, client_factory, pg):
    fake.mode(mode, **person)
    response = sign_in(client_factory())
    assert response.status_code == 400, response.text
    assert response.json()["error"]["code"] == code
    row = audit_rows(pg, "auth.login", "denied")[-1][2]
    assert row["source"] == "oidc" and row["code"] == code
    assert user_row(pg, person["sub"]) is None


def test_17_2_oidc_email_unverified_refused(configure, fake, person, client_factory):
    fake.mode("email_unverified", **person)
    response = sign_in(client_factory())
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "identity_email_unverified"


def test_17_2_oidc_groups_absent_enters_without_project(
    configure, fake, person, client_factory, pg
):
    fake.mode("no_groups", **person)
    response = sign_in(client_factory())
    assert response.status_code == 200
    assert response.json()["memberships"] == []
    assert audit_rows(pg, "auth.login", "success")[-1][2]["groups_claim_absent"] is True


def test_17_2_oidc_provider_down_503(configure, fake, client_factory):
    fake.stop()
    response = client_factory().get(f"{API}/auth/oidc/start", follow_redirects=False)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "identity_provider_unavailable"


def test_17_2_oidc_airgap_external_issuer(configure, client_factory, root):
    configure(
        deploy_profile="airgap",
        offline=True,
        oidc_issuer="https://login.example.test/realm",
        oidc_allow_http=False,
    )
    response = client_factory().get(f"{API}/auth/oidc/start", follow_redirects=False)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "identity_provider_misconfigured"
    assert client_factory().get(f"{API}/auth/providers").json()["oidc"] is False
    status = root.get(f"{API}/identity-providers").json()
    oidc = next(p for p in status["providers"] if p["provider"] == "oidc")
    assert oidc["code"] == "oidc_issuer_external" and oidc["issuer_host"] == "login.example.test"
    assert root.get(f"{API}/auth/me").status_code == 200  # the backend still serves


def test_17_2_oidc_llmaas_not_allowlisted(configure, client_factory, pg):
    configure(oidc_issuer="https://login.example.test/realm", oidc_allow_http=False)
    response = client_factory().get(f"{API}/auth/oidc/start", follow_redirects=False)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "identity_provider_unavailable"


DECOY_HASH = "$argon2id$v=19$m=65536,t=3,p=4$eyJdecoy$x"


@pytest.fixture
def decoy_user(pg):
    """FOLLOWUP-248: another user whose argon2 hash happens to hold `eyJ` (base64 salt and hash:
    about 1 in 4,000 hashes; the shared database holds hundreds). Not this sign-in's row."""
    user_id = uuid.uuid4()
    pg.execute(
        "INSERT INTO users (id, email, password_hash, full_name, is_active, is_superadmin)"
        " VALUES (%s, %s, %s, 'Decoy', true, false)",
        (user_id, f"decoy-{user_id.hex[:8]}@example.test", DECOY_HASH),
    )
    yield user_id
    pg.execute("DELETE FROM users WHERE id = %s", (user_id,))


def test_17_2_oidc_no_tokens_stored_or_logged(
    configure, fake, person, client_factory, pg, caplog, decoy_user
):
    """Only this sign-in's rows (FOLLOWUP-248): the audit events written since it began and the
    user it created. The shared database holds other users whose random hashes may hold `eyJ`
    (`decoy_user`), and the earlier one-minute window caught the previous test's events."""
    caplog.set_level("DEBUG")
    (since,) = pg.execute("SELECT clock_timestamp()").fetchone()
    assert sign_in(client_factory()).status_code == 200
    assert user_row(pg, person["sub"]) is not None
    for marker in ("fake-oidc-access-token", "fake-oidc-refresh-token", "eyJ"):
        assert marker not in caplog.text, marker
        hits = pg.execute(
            "SELECT count(*) FROM audit_events WHERE ts >= %s"
            " AND (coalesce(before::text, '') || coalesce(after::text, '')) LIKE %s",
            (since, f"%{marker}%"),
        ).fetchone()[0]
        assert hits == 0, marker
        users = pg.execute(
            "SELECT count(*) FROM users WHERE auth_source = 'oidc' AND external_id = %s"
            " AND row_to_json(users)::text LIKE %s",
            (person["sub"], f"%{marker}%"),
        ).fetchone()[0]
        assert users == 0, marker


def test_17_2_oidc_provider_test_endpoint(configure, fake, root):
    response = root.post(f"{API}/identity-providers/oidc/test")
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True and body["provider"] == "oidc" and body["elapsed_ms"] >= 0
    fake.stop()
    from ffcore.core import oidc_auth

    oidc_auth.reset_cache()
    failed = root.post(f"{API}/identity-providers/oidc/test").json()
    assert failed["ok"] is False and failed["code"]


def test_17_2_oidc_link_and_bind(configure, fake, person, root, make_user, client_factory, pg):
    local_id, _ = make_user(person["email"])
    refused = sign_in(client_factory())
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "identity_conflict"
    linked = root.patch(f"{API}/users/{local_id}", json={"auth_source": "oidc"})
    assert linked.status_code == 200, linked.text
    bound = sign_in(client_factory())
    assert bound.status_code == 200
    assert bound.json()["user"]["id"] == str(local_id)
    assert user_row(pg, person["sub"])[0] == local_id


def test_17_2_oidc_sync_deactivated_reopens_at_sign_in(configure, fake, person, client_factory, pg):
    assert sign_in(client_factory()).status_code == 200
    pg.execute(
        "UPDATE users SET is_active = false, deactivated_by = 'identity_sync'"
        " WHERE auth_source = 'oidc' AND external_id = %s",
        (person["sub"],),
    )
    assert sign_in(client_factory()).status_code == 200
    assert user_row(pg, person["sub"])[4] is True
    pg.execute(
        "UPDATE users SET is_active = false, deactivated_by = 'admin'"
        " WHERE auth_source = 'oidc' AND external_id = %s",
        (person["sub"],),
    )
    refused = sign_in(client_factory())
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "user_inactive"


def test_17_2_resolver_and_widget_verifier(configure, fake, person, client_factory):
    from ffcore.core import db
    from ffcore.core.identity import resolve_external_identity
    from ffcore.core.oidc_auth import OidcProvider

    settings = configure()
    assert sign_in(client_factory()).status_code == 200

    async def go():
        claims = await OidcProvider(settings).verify_id_token(fake.token(None), nonce=None)
        async with db.session_scope() as session:
            return claims, await resolve_external_identity(
                session, external_id=claims["sub"], provider="oidc", settings=settings
            )

    claims, user = asyncio.run(go())
    assert claims["sub"] == person["sub"] and user is not None
    assert user.email == person["email"]
