"""Reviewer probe 17-3 r1 (not on the branch). Copied into backend/tests/integration/ of the
git archive copy of aee8672a and run in the ffcore-rv tools container.

A  passwords the LDAP client changes or refuses (SASLprep): never 200, never 503, never an
   unauthenticated bind; what ldap3 does with each one.
B  identity endpoints for a project admin who is not superadmin: 403 (not only hidden in UI).
C  GET /identity-providers: no secret, password, bind DN or client secret value in the answer.
D  a session with must_change_password: only /auth/me, /auth/password, /auth/logout answer.
"""

# ruff: noqa: F811
import json

import pytest

from tests import ldap_fixture as fx
from tests.integration.conftest import PASSWORD, audit_rows
from tests.integration.test_17_identity import INVALID, configure, fake, login, root  # noqa: F401

API = "/api/v1"

EDGE = [
    "­",  # soft hyphen: SASLprep maps it to nothing
    "​",  # zero width space: mapped to nothing
    "­​",
    " ",
    "   ",
    " ",  # no-break space: mapped to ASCII space
    "\t",
    "pass\x00word",
    "اa",  # RandALCat + LCat mix: bidi rule
]


@pytest.mark.parametrize("password", EDGE, ids=[repr(p) for p in EDGE])
def test_rv_a_ldap3_prep(password):
    from ldap3.protocol.sasl.sasl import validate_simple_password

    try:
        prepared = validate_simple_password(password)
        print(f"RV A prep {password!r} -> {prepared!r}")
    except Exception as exc:  # noqa: BLE001
        print(f"RV A prep {password!r} -> {type(exc).__name__}")


@pytest.mark.parametrize("password", EDGE, ids=[repr(p) for p in EDGE])
def test_rv_a_login(password, configure, fake, client_factory, pg):
    errors_before = len(audit_rows(pg, "auth.login", "error"))
    response = login(client_factory(), fake.login("user-a"), password)
    denied = audit_rows(pg, "auth.login", "denied")
    reason = denied[-1][2].get("reason") if denied else None
    print(f"RV A login {password!r} -> {response.status_code} {response.json()} reason={reason}")
    assert response.status_code == 401
    assert response.json() == INVALID
    assert len(audit_rows(pg, "auth.login", "error")) == errors_before


def test_rv_b_admin_not_superadmin(configure, make_user, make_project, client_factory):
    project = make_project()
    _, email = make_user(memberships={project: ("admin", "edit")})
    client = client_factory(email)
    calls = [
        ("GET", f"{API}/identity-providers", None),
        ("POST", f"{API}/identity-providers/ldap/test", None),
        ("POST", f"{API}/identity-providers/oidc/test", None),
        ("GET", f"{API}/identity-mappings", None),
        ("GET", f"{API}/users", None),
    ]
    for method, path, body in calls:
        response = client.request(method, path, json=body)
        print(f"RV B {method} {path} -> {response.status_code} {response.json()['error']['code']}")
        assert response.status_code == 403, path
    response = client.post(
        f"{API}/users/import?dry_run=true",
        files={"file": ("u.csv", b"email,full_name\nx@example.test,X\n", "text/csv")},
    )
    print(f"RV B POST /users/import -> {response.status_code}")
    assert response.status_code == 403
    # own project's mappings stay open to the project admin
    own = client.get(f"{API}/projects/{project}/identity-mappings")
    print(f"RV B GET own project mappings -> {own.status_code}")
    assert own.status_code == 200


def test_rv_c_providers_answer_has_no_secret(configure, root):
    settings = configure()
    status = root.get(f"{API}/identity-providers")
    assert status.status_code == 200
    text = status.text
    keys = set()

    def walk(value):
        if isinstance(value, dict):
            for key, item in value.items():
                keys.add(key)
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(status.json())
    print(f"RV C keys {sorted(keys)}")
    secrets = [settings.ldap_bind_password.get_secret_value(), fx.SERVICE_PASSWORD]
    if settings.ldap_bind_dn:
        secrets.append(settings.ldap_bind_dn)
    for secret in secrets:
        assert secret not in text, secret
    for word in ("secret", "password", "bind_dn"):
        assert not any(word in key for key in keys), word
    print(f"RV C body {json.dumps(status.json())[:700]}")


def test_rv_d_flagged_session_three_endpoints(make_user, make_project, client_factory, pg):
    project = make_project()
    _, email = make_user(memberships={project: ("admin", "edit")})
    client = client_factory(email)
    pg.execute("UPDATE users SET must_change_password = true WHERE email = %s", (email,))
    me = client.get(f"{API}/auth/me")
    print(f"RV D /auth/me -> {me.status_code} must={me.json()['user'].get('must_change_password')}")
    assert me.status_code == 200
    for method, path in [
        ("GET", f"{API}/projects"),
        ("GET", f"{API}/projects/{project}/identity-mappings"),
        ("GET", f"{API}/projects/{project}/members"),
        ("GET", f"{API}/auth/providers"),
        ("POST", f"{API}/projects/{project}/identity-mappings"),
    ]:
        response = client.request(method, path, json={} if method == "POST" else None)
        code = response.json().get("error", {}).get("code") if response.content else None
        print(f"RV D {method} {path} -> {response.status_code} {code}")
    response = client.get(f"{API}/projects")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "password_change_required"
    changed = client.post(
        f"{API}/auth/password",
        json={"current_password": PASSWORD, "new_password": "a-new-password-0001"},
    )
    print(f"RV D /auth/password -> {changed.status_code}")
    assert changed.status_code in (200, 204)
    after = client.get(f"{API}/projects")
    print(f"RV D after change /projects -> {after.status_code}")
    assert after.status_code == 200
