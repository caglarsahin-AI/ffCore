"""17-2 r2 (K-17-0021, review R-17-0012): the verifier never raises an uncoded error (key type
against the header's algorithm family, non-ASCII nonce), an empty `sub` is refused, an
authorization endpoint with its own query keeps it, and the email rule for linking."""

# ruff: noqa: F811
import base64
import json
from urllib.parse import parse_qs, urlsplit

import pytest

from tests import oidc_fixture as ox
from tests.unit.test_17_2_oidc import base_settings, fake, oidc, rejected, run  # noqa: F401


class _Redis:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    async def set(self, key, value, ex=None):
        self.values[key] = value

    async def getdel(self, key):
        return self.values.pop(key, None)


def _with_header(token: str, header: dict) -> str:
    encoded = base64.urlsafe_b64encode(json.dumps(header).encode()).rstrip(b"=").decode()
    return encoded + token[token.index(".") :]


@pytest.mark.parametrize("alg", ["ES256", "ES384"])
def test_17_2_r2_key_type_must_match_algorithm_family(fake, oidc, alg):
    kid = jwt_header(fake.token("n1"))["kid"]
    token = _with_header(fake.token("n1"), {"alg": alg, "kid": kid, "typ": "JWT"})
    error = rejected(oidc.verify_id_token(token, nonce="n1"))
    assert error.status == 400 and error.code == "oidc_token_invalid"


def test_17_2_r2_fake_alg_mismatch_mode_is_refused(fake, oidc):
    fake.mode("alg_mismatch")
    error = rejected(oidc.verify_id_token(fake.token("n1"), nonce="n1"))
    assert error.code == "oidc_token_invalid"


@pytest.mark.parametrize("kid", [["a", "b"], {"k": 1}, 7])
def test_17_2_r2_kid_that_is_not_a_string_is_refused(fake, oidc, kid):
    token = _with_header(fake.token("n1"), {"alg": "RS256", "kid": kid, "typ": "JWT"})
    error = rejected(oidc.verify_id_token(token, nonce="n1"))
    assert error.code == "oidc_token_invalid"


@pytest.mark.parametrize("token_nonce", ["ğüşİ-non-ascii", "n1-ğ"])
def test_17_2_r2_non_ascii_nonce_is_a_mismatch_not_a_crash(fake, oidc, token_nonce):
    fake.mode("ok", nonce=token_nonce)
    error = rejected(oidc.verify_id_token(fake.token("n1"), nonce="n1"))
    assert error.code == "oidc_nonce_mismatch"
    # and a non-ASCII nonce we issued ourselves still matches itself
    fake.mode("ok", nonce="ğ-nonce")
    assert run(oidc.verify_id_token(fake.token("x"), nonce="ğ-nonce"))["nonce"] == "ğ-nonce"


@pytest.mark.parametrize("sub", ["", "   ", "\t"])
def test_17_2_r2_empty_sub_is_refused(fake, oidc, sub):
    fake.mode("ok", sub=sub)
    error = rejected(oidc.verify_id_token(fake.token("n1"), nonce="n1"))
    assert error.status == 400 and error.code == "oidc_token_invalid"


def test_17_2_r2_authorization_endpoint_query_is_kept(fake, oidc):
    fake.mode("authorize_query")
    url, _ = run(oidc.start(_Redis()))
    assert url.count("?") == 1, url
    query = parse_qs(urlsplit(url).query)
    assert query["p"] == ["b2c_1_signin"]
    assert query["response_type"] == ["code"] and query["code_challenge_method"] == ["S256"]


def test_17_2_r2_unverified_email_is_flagged(fake):
    from ffcore.core.oidc_auth import OidcProvider

    settings = ox.oidc_settings(base_settings(), fake, oidc_require_email_verified=False)
    provider = OidcProvider(settings)
    fake.mode("email_unverified")
    found, flags = provider.claims_to_user(
        run(provider.verify_id_token(fake.token("n1"), nonce="n1"))
    )
    assert flags["email_unverified"] is True and found.email
    fake.mode("ok")
    _, verified = provider.claims_to_user(
        run(provider.verify_id_token(fake.token("n1"), nonce="n1"))
    )
    assert "email_unverified" not in verified


def jwt_header(token: str) -> dict:
    import jwt

    return jwt.get_unverified_header(token)
