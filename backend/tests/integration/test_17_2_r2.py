"""17-2 r2 (K-17-0021, review R-17-0012) through the HTTP flow: the provider's error answer
burns the state and is audited, a key/algorithm mismatch is a coded and audited 400, linking a
waiting account needs a verified email whatever OIDC_REQUIRE_EMAIL_VERIFIED says, an empty
`sub` is refused, start and callback answers are never cached."""

# ruff: noqa: F811
from tests import oidc_fixture as ox
from tests.integration.conftest import audit_rows
from tests.integration.test_17_2_oidc_flow import (  # noqa: F401
    API,
    begin,
    configure,
    fake,
    finish,
    person,
    root,
    sign_in,
    user_row,
)


def _state(location: str) -> str:
    from urllib.parse import parse_qs, urlsplit

    return parse_qs(urlsplit(location).query)["state"][0]


def test_17_2_r2_idp_error_burns_state_and_is_audited(configure, fake, person, client_factory, pg):
    client = client_factory()
    location = begin(client)
    state = _state(location)
    answer = client.post(
        f"{API}/auth/oidc/callback",
        json={"error": "access_denied", "error_description": "The user said no.", "state": state},
    )
    assert answer.status_code == 400, answer.text
    assert answer.json()["error"]["code"] == "oidc_idp_error"
    row = audit_rows(pg, "auth.login", "denied")[-1][2]
    assert row["source"] == "oidc" and row["code"] == "oidc_idp_error"
    assert row["reason"] == "access_denied"
    # the state is gone: the provider's code for it can no longer be used
    query = ox.authorize(location)
    late = finish(client, query)
    assert late.status_code == 400 and late.json()["error"]["code"] == "oidc_state_invalid"


def test_17_2_r2_callback_body_needs_code_or_error(configure, fake, client_factory):
    client = client_factory()
    state = _state(begin(client))
    for body in (
        {"state": state},
        {"state": state, "code": "c", "error": "access_denied"},
        {"state": state, "error": "x" * 65},
        {"state": state, "error": "access_denied", "error_description": "d" * 257},
    ):
        answer = client.post(f"{API}/auth/oidc/callback", json=body)
        assert answer.status_code in (400, 422), (body, answer.text)
        assert answer.status_code != 500


def test_17_2_r2_alg_mismatch_is_coded_and_audited(configure, fake, person, client_factory, pg):
    fake.mode("alg_mismatch", **person)
    answer = sign_in(client_factory())
    assert answer.status_code == 400, answer.text
    assert answer.json()["error"]["code"] == "oidc_token_invalid"
    row = audit_rows(pg, "auth.login", "denied")[-1][2]
    assert row["source"] == "oidc" and row["code"] == "oidc_token_invalid"


def test_17_2_r2_empty_sub_refused(configure, fake, person, client_factory):
    fake.mode("ok", **{**person, "sub": " "})
    answer = sign_in(client_factory())
    assert answer.status_code == 400
    assert answer.json()["error"]["code"] == "oidc_token_invalid"


def test_17_2_r2_linking_needs_verified_email_even_when_not_required(
    configure, fake, person, root, make_user, client_factory, pg
):
    configure(oidc_require_email_verified=False)
    local_id, _ = make_user(person["email"])
    linked = root.patch(f"{API}/users/{local_id}", json={"auth_source": "oidc"})
    assert linked.status_code == 200, linked.text
    fake.mode("email_unverified", **person)
    refused = sign_in(client_factory())
    assert refused.status_code == 403, refused.text
    assert refused.json()["error"]["code"] == "identity_email_unverified"
    row = audit_rows(pg, "auth.login", "denied")[-1][2]
    assert row["source"] == "oidc" and row["code"] == "identity_email_unverified"
    waiting = pg.execute("SELECT external_id FROM users WHERE id = %s", (local_id,)).fetchone()
    assert waiting[0] is None  # not bound
    fake.mode("ok", **person)
    bound = sign_in(client_factory())
    assert bound.status_code == 200 and bound.json()["user"]["id"] == str(local_id)


def test_17_2_r2_unverified_jit_allowed_only_when_configured_and_flagged(
    configure, fake, person, client_factory, pg
):
    configure(oidc_require_email_verified=False)
    fake.mode("email_unverified", **person)
    answer = sign_in(client_factory())
    assert answer.status_code == 200, answer.text
    assert audit_rows(pg, "auth.login", "success")[-1][2]["email_unverified"] is True
    assert user_row(pg, person["sub"]) is not None


def test_17_2_r2_start_and_callback_are_not_cached(configure, fake, person, client_factory):
    client = client_factory()
    started = client.get(f"{API}/auth/oidc/start", follow_redirects=False)
    assert started.status_code == 302
    assert "no-store" in started.headers.get("cache-control", "")
    done = finish(client, ox.authorize(started.headers["location"]))
    assert done.status_code == 200
    assert "no-store" in done.headers.get("cache-control", "")
    refused = client.post(f"{API}/auth/oidc/callback", json={"code": "x", "state": "nope"})
    assert refused.status_code == 400
    assert "no-store" in refused.headers.get("cache-control", "")
    invalid = client.post(f"{API}/auth/oidc/callback", json={"state": "nope"})
    assert "no-store" in invalid.headers.get("cache-control", "")
