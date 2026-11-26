"""17 identity screens' scenarios, black box through the API (state/pr/17.md "Test senaryoları
(18-koşu-3 …)"): the rows the package tests prove only below the API surface, or only in the
UI. Numbers are the scenario numbers there (#2, #10, #14, #18, #26). The UI-only rows are in
frontend/tests/e2e/test_18_17_keyboard_states.spec.ts; the rest is mapped in
state/pr/18-kosu-3.md.

Accounts made here are fresh (`e2e-18k3-<tag>@example.test`, synthetic) and stay; the seed does
not touch them.
"""

import io
from datetime import UTC, datetime

import httpx
import pytest

from .conftest import BACKEND_URL, Api
from .helpers18 import code_of, tag

PROJECT = "hastane-a"


def _login(email: str, password: str) -> httpx.Response:
    with httpx.Client(base_url=BACKEND_URL, timeout=30) as http:
        return http.post("/api/v1/auth/login", json={"email": email, "password": password})


def _user(superadmin, password: str, **extra) -> dict:
    email = f"e2e-18k3-{tag()}@example.test"
    r = superadmin.post(
        "/api/v1/users", json={"email": email, "full_name": "E2E 18k3", "password": password}
    )
    assert r.status_code == 201, r.text
    user = r.json()
    if extra:
        r = superadmin.http.patch(f"/api/v1/users/{user['id']}", json=extra)
        assert r.status_code == 200, r.text
    return user


def _member(superadmin, pid: str, user_id: str, role: str, access: str = "edit") -> None:
    r = superadmin.post(
        f"/api/v1/projects/{pid}/members", json={"user_id": user_id, "role": role, "access": access}
    )
    assert r.status_code == 201, r.text


def test_18_id2_1_three_refusals_one_answer(superadmin, password, seed):
    """#2: wrong password, unknown e-mail and a turned-off account (wrong password) give the
    same 401 body; the reason is only in the audit rows."""
    since = datetime.now(UTC).isoformat()
    member = seed["projects"][0]["members"][0]["email"]
    off = _user(superadmin, password, is_active=False)
    answers = [
        _login(member, password + "-wrong"),
        _login(f"e2e-18k3-nobody-{tag()}@example.test", password),
        _login(off["email"], password + "-wrong"),
    ]
    assert [a.status_code for a in answers] == [401, 401, 401], [a.text for a in answers]
    bodies = {(a.json()["error"]["code"], a.json()["error"]["message"]) for a in answers}
    assert len(bodies) == 1 and next(iter(bodies))[0] == "invalid_credentials", bodies
    rows = superadmin.get(
        "/api/v1/audit", params={"action": "auth.login", "outcome": "denied", "since": since}
    ).json()["data"]
    reasons = {row["after"]["reason"] for row in rows}
    assert len(reasons) >= 2, rows  # told apart in the audit, never in the answer
    assert all(member not in str(row) for row in rows), "a failed login stored the e-mail"


def test_18_id2_2_turned_off_account_with_its_password(superadmin, password):
    """#2 as documented (docs/kimlik.md): only after a correct password a turned-off account
    learns it is off (403 user_inactive). The scenario text says "the same text"; the docs and
    the code say this; recorded in state/pr/18-kosu-3.md."""
    off = _user(superadmin, password, is_active=False)
    r = _login(off["email"], password)
    assert r.status_code == 403 and code_of(r) == "user_inactive", r.text


def test_18_id10_temporary_password_holds_every_other_call(superadmin, password):
    """#10 (negative, API): until the temporary password is changed, every call but me /
    password / logout answers 403 password_change_required; the screen's redirect is not the
    guard."""
    email = f"e2e-18k3-import-{tag()}@example.test"
    csv = f"email,full_name,role,access,project_keys\n{email},E2E Import,analyst,edit,{PROJECT}\n"
    r = superadmin.post(
        "/api/v1/users/import",
        params={"dry_run": "false"},
        files={"file": ("users.csv", io.BytesIO(csv.encode("utf-8")), "text/csv")},
    )
    assert r.status_code == 200, r.text
    (row,) = [x for x in r.json()["rows"] if x["email"] == email]
    temporary = row["temporary_password"]
    assert row["action"] == "create" and temporary, row
    fresh = Api(email, temporary)
    assert fresh.me["user"]["must_change_password"] is True, fresh.me
    held = fresh.get("/api/v1/projects")
    assert held.status_code == 403 and code_of(held) == "password_change_required", held.text
    same = fresh.post(
        "/api/v1/auth/password", json={"current_password": temporary, "new_password": temporary}
    )
    assert same.status_code == 400 and code_of(same) == "password_unchanged", same.text
    changed = fresh.post(
        "/api/v1/auth/password",
        json={"current_password": temporary, "new_password": password + "-18k3"},
    )
    assert changed.status_code in (200, 204), changed.text
    cookie = changed.cookies.get("ffcore_session")
    if cookie:
        fresh.http.headers["cookie"] = f"ffcore_session={cookie}"
    assert fresh.get("/api/v1/projects").status_code == 200


def test_18_id14_turning_off_ends_open_sessions(superadmin, password):
    """#14: a turned-off account's open session stops at once (token_version); turned on, it
    signs in again. Your own account cannot be turned off (r2, K-17-0034 A: the scenario text
    predates it)."""
    user = _user(superadmin, password)
    session = Api(user["email"], password)
    assert session.get("/api/v1/auth/me").status_code == 200
    r = superadmin.http.patch(f"/api/v1/users/{user['id']}", json={"is_active": False})
    assert r.status_code == 200, r.text
    assert session.get("/api/v1/auth/me").status_code == 401
    r = superadmin.http.patch(f"/api/v1/users/{user['id']}", json={"is_active": True})
    assert r.status_code == 200, r.text
    assert _login(user["email"], password).status_code == 200
    own = superadmin.me["user"]["id"]
    r = superadmin.http.patch(f"/api/v1/users/{own}", json={"is_active": False})
    assert r.status_code == 409 and code_of(r) == "last_superadmin_protected", r.text
    assert superadmin.get("/api/v1/auth/me").status_code == 200


def test_18_id18_users_api_is_the_superadmins(login):
    """#18 (negative): a project admin gets 403 on the users API, not an empty list."""
    admin = login(PROJECT, "admin", "edit")
    r = admin.get("/api/v1/users")
    assert r.status_code == 403, r.text
    r = admin.post(
        "/api/v1/users",
        json={"email": f"e2e-18k3-{tag()}@example.test", "full_name": "x", "password": "x" * 16},
    )
    assert r.status_code == 403, r.text


def test_18_id26_user_role_has_no_console_api(superadmin, password):
    """#26 (negative): a `user` member reaches the chat, never the console API (403)."""
    user = _user(superadmin, password)
    pid = superadmin.project_id(PROJECT)
    _member(superadmin, pid, user["id"], "user", "read")
    member = Api(user["email"], password)
    for path in (
        f"/api/v1/projects/{pid}/knowledge-bases",
        f"/api/v1/projects/{pid}/tools",
        f"/api/v1/projects/{pid}/quotas",
    ):
        r = member.get(path)
        assert r.status_code == 403, (path, r.text)


@pytest.mark.parametrize(
    "row",
    ["#4 LOCAL_LOGIN=off e2e (a stack of its own)", "#5 a real directory (PENDING_ENV)"],
)
def test_18_id_nr_other_configurations(row):
    pytest.skip(f"NOT_RUN: {row}; package tests cover the API (state/pr/18-kosu-3.md)")
