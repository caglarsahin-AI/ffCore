"""17-2: the OIDC id_token verifier and claim rules against the fake provider (in process, on
127.0.0.1, no Redis), the OIDC settings and the preflight checks."""

import asyncio
import importlib.util
import time
import uuid
from pathlib import Path

import jwt
import pytest

from ffcore.core.config import Settings
from tests import oidc_fixture as ox
from tests.dummy import OBO_SECRET, SERVICE_TOKEN, SETTINGS_03A


def base_settings(**changes) -> Settings:
    values = {
        "deploy_profile": "llmaas",
        "offline": False,
        "service_token": SERVICE_TOKEN,
        "obo_jwt_secret": OBO_SECRET,
        **SETTINGS_03A,
    }
    return Settings(**{**values, **changes})


@pytest.fixture
def fake():
    from ffcore.core import oidc_auth

    provider = ox.FakeProvider()
    oidc_auth.reset_cache()
    yield provider
    provider.stop()
    oidc_auth.reset_cache()


@pytest.fixture
def oidc(fake):
    from ffcore.core.oidc_auth import OidcProvider

    return OidcProvider(ox.oidc_settings(base_settings(), fake))


def run(coro):
    return asyncio.run(coro)


def rejected(coro):
    from ffcore.core.oidc_auth import OidcRejected

    with pytest.raises(OidcRejected) as caught:
        run(coro)
    return caught.value


def test_17_2_verify_good_token(fake, oidc):
    claims = run(oidc.verify_id_token(fake.token("n1"), nonce="n1"))
    assert claims["sub"] == "fake-oidc-user-0001" and claims["groups"] == ["ffcore-chat"]


@pytest.mark.parametrize(
    ("mode", "code"),
    [
        ("wrong_aud", "oidc_audience_invalid"),
        ("expired", "oidc_token_expired"),
        ("future_iat", "oidc_token_invalid"),
        ("alg_none", "oidc_token_invalid"),
        ("hs256", "oidc_token_invalid"),
        ("wrong_iss", "oidc_token_invalid"),
        ("wrong_nonce", "oidc_nonce_mismatch"),
    ],
)
def test_17_2_token_rejections(fake, oidc, mode, code):
    fake.mode(mode)
    error = rejected(oidc.verify_id_token(fake.token("n1"), nonce="n1"))
    assert error.status == 400 and error.code == code


def test_17_2_platform_tokens_are_never_accepted_as_id_tokens(fake, oidc):
    """C2 exception (K-17-0017): oidc_auth decodes only the provider's id_token. The platform's
    own tokens (session cookie, on-behalf-of) are refused, even when forged with the provider's
    issuer, the client as audience and the right nonce, because they are HS256 with platform keys."""
    from ffcore.core import auth

    settings = oidc.settings
    now = int(time.time())
    forged = {
        "iss": fake.issuer,
        "aud": ox.CLIENT_ID,
        "sub": "fake-oidc-user-0001",
        "nonce": "n1",
        "iat": now,
        "exp": now + 300,
    }
    tokens = [
        auth.issue_session_token(str(uuid.uuid4()), 0, settings),
        auth.sign_on_behalf_of(
            user_id="u", project_id="p", audience=ox.CLIENT_ID, settings=settings
        ),
        jwt.encode(forged, settings.secret_key.get_secret_value(), algorithm="HS256"),
        jwt.encode(forged, settings.obo_jwt_secret.get_secret_value(), algorithm="HS256"),
    ]
    for token in tokens:
        error = rejected(oidc.verify_id_token(token, nonce="n1"))
        assert error.status == 400 and error.code == "oidc_token_invalid"


def test_17_2_azp_checked_with_several_audiences(fake, oidc):
    now = int(time.time())
    claims = {
        "iss": fake.issuer,
        "sub": "s",
        "aud": [ox.CLIENT_ID, "other"],
        "azp": "other",
        "iat": now,
        "exp": now + 300,
    }
    token = jwt.encode(claims, fake.state.key, algorithm="RS256", headers={"kid": fake.state.kid})
    error = rejected(oidc.verify_id_token(token, nonce=None))
    assert error.code == "oidc_audience_invalid"
    claims["azp"] = ox.CLIENT_ID
    token = jwt.encode(claims, fake.state.key, algorithm="RS256", headers={"kid": fake.state.kid})
    assert run(oidc.verify_id_token(token, nonce=None))["sub"] == "s"


def test_17_2_unknown_kid_refreshes_jwks_once(fake, oidc):
    run(oidc.verify_id_token(fake.token("n1"), nonce="n1"))
    before = fake.counters()["jwks"]
    fake.rotate()  # the provider signs with a key the cache does not know
    claims = run(oidc.verify_id_token(fake.token("n1"), nonce="n1"))
    assert claims["sub"] and fake.counters()["jwks"] == before + 1
    fake.mode("unknown_kid")
    error = rejected(oidc.verify_id_token(fake.token("n1"), nonce="n1"))
    assert error.code == "oidc_token_invalid"
    assert fake.counters()["jwks"] == before + 2  # one refresh per token, no loop


def test_17_2_discovery_cached_then_expired_refresh_failure_is_503(fake):
    from ffcore.core import oidc_auth
    from ffcore.core.ldap_auth import ProviderUnavailable

    settings = ox.oidc_settings(base_settings(), fake)
    provider = oidc_auth.OidcProvider(settings)
    run(provider.discovery())
    run(provider.discovery())
    assert fake.counters()["discovery"] == 1
    oidc_auth.expire_cache()
    fake.stop()
    with pytest.raises(ProviderUnavailable):
        run(provider.discovery())  # never the stale document


def test_17_2_claims_to_user(fake, oidc):
    claims = run(oidc.verify_id_token(fake.token("n1"), nonce="n1"))
    user, flags = oidc.claims_to_user(claims)
    assert user.provider == "oidc" and user.external_id == "fake-oidc-user-0001"
    assert user.email == "oidc-user@example.test" and user.groups == {"ffcore-chat"}
    assert flags == {}


def test_17_2_groups_overflow_and_absent(fake, oidc):
    fake.mode("groups_overflow")
    claims = run(oidc.verify_id_token(fake.token("n1"), nonce="n1"))
    with pytest.raises(Exception) as caught:
        oidc.claims_to_user(claims)
    assert getattr(caught.value, "code", None) == "groups_claim_overflow"
    fake.mode("no_groups")
    claims = run(oidc.verify_id_token(fake.token("n1"), nonce="n1"))
    user, flags = oidc.claims_to_user(claims)
    assert user.groups == frozenset() and flags == {"groups_claim_absent": True}


def test_17_2_email_verified_rule(fake):
    from ffcore.core.oidc_auth import OidcProvider, OidcRejected

    fake.mode("email_unverified")
    strict = OidcProvider(ox.oidc_settings(base_settings(), fake))
    claims = run(strict.verify_id_token(fake.token("n1"), nonce="n1"))
    with pytest.raises(OidcRejected) as caught:
        strict.claims_to_user(claims)
    assert caught.value.status == 403 and caught.value.code == "identity_email_unverified"
    entra = OidcProvider(ox.oidc_settings(base_settings(), fake, oidc_require_email_verified=False))
    user, _ = entra.claims_to_user(claims)
    assert user.email == "oidc-user@example.test"


def test_17_2_airgap_external_issuer_is_misconfigured():
    from ffcore.core.oidc_auth import OidcProvider

    settings = base_settings(
        deploy_profile="airgap",
        offline=True,
        oidc_issuer="https://login.example.test/realm",
        oidc_client_id="ffcore",
        oidc_redirect_url="https://console.example.test/login/callback",
        console_origins=["https://console.example.test"],
    )
    assert OidcProvider(settings).misconfiguration() == "oidc_issuer_external"
    internal = settings.model_copy(update={"allowed_internal_hosts": ["login.example.test"]})
    assert OidcProvider(internal).misconfiguration() is None


# --- settings ---

GOOD = {
    "oidc_issuer": "https://login.example.test/realm",
    "oidc_client_id": "ffcore",
    "oidc_redirect_url": "https://console.example.test/login/callback",
    "console_origins": ["https://console.example.test"],
}


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"oidc_client_id": None}, "oidc_incomplete"),
        ({"oidc_redirect_url": None}, "oidc_incomplete"),
        ({"oidc_redirect_url": "https://elsewhere.example.test/cb"}, "oidc_redirect_origin"),
        ({"oidc_issuer": "http://login.example.test/realm"}, "oidc_issuer_http"),
        ({"oidc_scopes": "profile email"}, "oidc_scopes_invalid"),
    ],
)
def test_17_2_settings_refuse(changes, code):
    with pytest.raises(ValueError) as caught:
        base_settings(**{**GOOD, **changes})
    assert code in str(caught.value)


def test_17_2_settings_http_only_internal_and_explicit():
    with pytest.raises(ValueError):
        base_settings(
            **{**GOOD, "oidc_issuer": "http://idp.internal/realm", "oidc_allow_http": True}
        )
    ok = base_settings(
        **{**GOOD, "oidc_issuer": "http://idp.internal/realm", "oidc_allow_http": True},
        allowed_internal_hosts=["idp.internal"],
    )
    assert ok.oidc_enabled
    plain = base_settings()
    assert not plain.oidc_enabled and plain.oidc_require_email_verified
    assert plain.oidc_scopes == "openid profile email groups"


# --- preflight ---

REPO = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location(
    "compose_preflight_172", REPO / "scripts" / "compose_preflight.py"
)
preflight = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preflight)

BASE = {
    "DEPLOY_PROFILE": "llmaas",
    "INFERENCE_BACKEND": "ollama",
    "COMPOSE_PROFILES": "",
    "COMPOSE_FILE": "",
    "APP_DB_USER": "ffcore_app",
    "APP_DB_PASSWORD": "dummy-not-secret",
    "CONSOLE_ORIGINS": "https://console.example.test",
    "OIDC_ISSUER": "https://login.example.test/realm",
    "OIDC_CLIENT_ID": "ffcore",
    "OIDC_REDIRECT_URL": "https://console.example.test/login/callback",
}


def code_of(**changes):
    with pytest.raises(preflight.PreflightError) as caught:
        preflight.check({**BASE, **changes})
    return caught.value.code


def test_17_2_preflight_oidc():
    lines = preflight.check({**BASE, "EGRESS_ALLOWLIST": "login.example.test"})
    assert any(line.startswith("identity: oidc") for line in lines)
    assert not any("oidc_issuer_not_allowlisted" in line for line in lines)
    warned = preflight.check(BASE)
    assert any("oidc_issuer_not_allowlisted" in line for line in warned)
    assert code_of(OIDC_REDIRECT_URL="https://other.example.test/cb") == "oidc_redirect_origin"
    assert code_of(OIDC_CLIENT_ID="") == "oidc_incomplete"
    assert code_of(DEPLOY_PROFILE="airgap") == "oidc_issuer_external"
    internal = preflight.check(
        {**BASE, "DEPLOY_PROFILE": "airgap", "ALLOWED_INTERNAL_HOSTS": "login.example.test"}
    )
    assert any(line.startswith("identity: oidc") for line in internal)
    assert code_of(OIDC_ISSUER="http://login.example.test/realm") == "oidc_issuer_http"
