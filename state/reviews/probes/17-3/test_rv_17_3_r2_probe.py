"""Reviewer probe 17-3 r2 (not on the branch): the superadmin lockout guard over HTTP.

F1  the row lock, through the real endpoint: writers are exactly A and B. A raw transaction
    demotes A (as if B's request had already passed the guard) and keeps it open; A then asks
    over HTTP to demote B. The request must wait on the lock and, once the other transaction
    commits, answer 409 last_superadmin_protected (both passing would leave zero writers).
F2  explicit nulls: {"is_superadmin": null} / {"is_active": null} / {"superadmin_access": null}
    on the caller's own account must not strip the power past the guard.
F3  the audit row of a refused self change carries code, reason and field, outcome denied.
"""

import threading
import time

import psycopg
import pytest
from sqlalchemy.engine import make_url

from tests.integration.conftest import audit_rows

API = "/api/v1"
CODE = "last_superadmin_protected"
WRITERS = (
    "SELECT id FROM users WHERE is_superadmin AND superadmin_access = 'edit'"
    " AND is_active AND deleted_at IS NULL AND auth_source = 'local'"
)


def state(pg, user_id):
    return pg.execute(
        "SELECT is_active, is_superadmin, superadmin_access, deleted_at IS NULL FROM users WHERE id = %s",
        (user_id,),
    ).fetchone()


@pytest.fixture
def writers_off(pg):
    off = [row[0] for row in pg.execute(WRITERS).fetchall()]
    if off:
        pg.execute("UPDATE users SET is_active = false WHERE id = ANY(%s)", (off,))
    try:
        yield
    finally:
        if off:
            pg.execute("UPDATE users SET is_active = true WHERE id = ANY(%s)", (off,))


def test_rv_f1_row_lock_over_http(make_user, client_factory, pg, database_url, writers_off):
    a, a_email = make_user(superadmin="edit")
    b, _ = make_user(superadmin="edit")
    client = client_factory(a_email)  # signs in now, while A is still a writer
    plain = make_url(database_url).set(drivername="postgresql").render_as_string(hide_password=False)
    other = psycopg.connect(plain)  # not autocommit: one open transaction
    other.execute("UPDATE users SET superadmin_access = 'read' WHERE id = %s", (a,))
    result = {}

    def call():
        started = time.monotonic()
        response = client.patch(f"{API}/users/{b}", json={"superadmin_access": "read"})
        result["status"] = response.status_code
        result["body"] = response.json()
        result["waited"] = round(time.monotonic() - started, 2)

    worker = threading.Thread(target=call)
    worker.start()
    time.sleep(1.5)
    still_waiting = worker.is_alive()
    other.commit()
    other.close()
    worker.join(30)
    code = result.get("body", {}).get("error", {}).get("code")
    print(
        f"RV F1 waiting-before-commit={still_waiting} -> {result.get('status')} {code}"
        f" waited={result.get('waited')}s A={state(pg, a)} B={state(pg, b)}"
        f" writers-left={len(pg.execute(WRITERS).fetchall())}"
    )
    assert still_waiting
    assert result["status"] == 409 and code == CODE
    assert state(pg, b)[2] == "edit"


@pytest.mark.parametrize("field", ["is_superadmin", "is_active", "superadmin_access"])
def test_rv_f2_explicit_null_on_self(field, make_user, client_factory, pg):
    me, email = make_user(superadmin="edit")
    make_user(superadmin="edit")
    client = client_factory(email)
    before = state(pg, me)
    response = client.patch(f"{API}/users/{me}", json={field: None})
    code = response.json().get("error", {}).get("code")
    print(f"RV F2 self {field}=null -> {response.status_code} {code} {before} -> {state(pg, me)}")
    assert state(pg, me)[:3] == before[:3]


def test_rv_f3_audit_of_refused_self_change(make_user, client_factory, pg):
    me, email = make_user(superadmin="edit")
    make_user(superadmin="edit")
    client = client_factory(email)
    response = client.delete(f"{API}/users/{me}")
    rows = [r for r in audit_rows(pg, "delete_user", outcome="denied") if str(r[0]) == str(me)]
    print(f"RV F3 self DELETE -> {response.status_code}; denied rows for actor={len(rows)} last={rows[-1] if rows else None}")
    assert response.status_code == 409 and rows
