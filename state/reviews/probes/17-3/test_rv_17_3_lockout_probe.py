"""Reviewer probe 17-3 r1, coordinator item K-17-0033/K-17-0034 (not on the branch).

E  can a superadmin lock the installation out of superadmin edit by acting on its own account?
   paths: PATCH self is_superadmin=false, PATCH self superadmin_access=read, DELETE self,
   PATCH self is_active=false; and the CSV import with a superadmin's email.
   The test database is shared, so other superadmins may exist; the probe reports what each
   call answers and what the actor can still do, and counts the live edit superadmins.
"""

import pytest

from tests.integration.conftest import PASSWORD

API = "/api/v1"


def edit_superadmins(pg):
    return pg.execute(
        "SELECT count(*) FROM users WHERE is_superadmin AND superadmin_access = 'edit'"
        " AND is_active AND deleted_at IS NULL"
    ).fetchone()[0]


def row(pg, user_id):
    return pg.execute(
        "SELECT is_superadmin, superadmin_access, is_active, deleted_at IS NOT NULL"
        " FROM users WHERE id = %s",
        (user_id,),
    ).fetchone()


@pytest.mark.parametrize(
    "name,method,body",
    [
        ("self is_superadmin=false", "PATCH", {"is_superadmin": False}),
        ("self superadmin_access=read", "PATCH", {"superadmin_access": "read"}),
        ("self is_active=false", "PATCH", {"is_active": False}),
        ("self DELETE", "DELETE", None),
    ],
)
def test_rv_e_self_lockout(name, method, body, make_user, client_factory, pg):
    user_id, email = make_user(superadmin="edit")
    client = client_factory(email)
    before = edit_superadmins(pg)
    response = client.request(method, f"{API}/users/{user_id}", json=body)
    code = response.json().get("error", {}).get("code") if response.content else None
    after_row = row(pg, user_id)
    follow = client.get(f"{API}/users")
    again = client_factory().post(f"{API}/auth/login", json={"email": email, "password": PASSWORD})
    print(
        f"RV E {name}: {response.status_code} {code} row(superadmin,access,active,deleted)={after_row}"
        f" edit_superadmins {before}->{edit_superadmins(pg)} same-session GET /users -> {follow.status_code}"
        f" new sign-in -> {again.status_code}"
    )


def test_rv_e_other_superadmin_last_edit(make_user, client_factory, pg):
    """Superadmin A (edit) demotes superadmin B (edit) and then itself: nothing stops the last one."""
    a_id, a_email = make_user(superadmin="edit")
    b_id, _ = make_user(superadmin="edit")
    a = client_factory(a_email)
    first = a.patch(f"{API}/users/{b_id}", json={"superadmin_access": "read"})
    second = a.patch(f"{API}/users/{a_id}", json={"superadmin_access": "read"})
    print(f"RV E demote other -> {first.status_code}; demote self -> {second.status_code}; row A {row(pg, a_id)}")


def test_rv_e_csv_import_superadmin(make_user, make_project, client_factory, pg):
    user_id, email = make_user(superadmin="edit")
    project = make_project()
    key = pg.execute("SELECT key FROM projects WHERE id = %s", (project,)).fetchone()[0]
    client = client_factory(email)
    csv = f"email,full_name,role,access,project_keys\n{email},Renamed,user,read,{key}\n".encode()
    applied = client.post(
        f"{API}/users/import?dry_run=false", files={"file": ("u.csv", csv, "text/csv")}
    )
    body = applied.json()
    print(f"RV E csv import own superadmin email -> {applied.status_code} rows={body.get('rows')}")
    print(f"RV E csv after row(superadmin,access,active,deleted)={row(pg, user_id)}")
    member = pg.execute(
        "SELECT role, access FROM project_members WHERE user_id = %s AND project_id = %s",
        (user_id, project),
    ).fetchone()
    print(f"RV E csv membership given to the superadmin: {member}")
    assert row(pg, user_id)[0] is True and row(pg, user_id)[2] is True
