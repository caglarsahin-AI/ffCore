# ruff: noqa: F811 (the fixtures imported from test_17_identity are used as parameters)
"""17-3 r2 (R-17-0019 MAJOR-1, K-17-0034 A): the installation always keeps one active local
superadmin that can write. A superadmin cannot turn off, demote, downgrade to read or delete
their own account, and no change may leave zero active local edit superadmins: 409
`last_superadmin_protected`, audited as denied with the reason. CSV import and identity_sync
never touch a superadmin's state."""

import asyncio
import io
import uuid

import pytest

from tests.integration.conftest import audit_rows
from tests.integration.test_17_identity import (  # noqa: F401 (fixtures)
    API,
    configure,
    fake,
    root,
)

CODE = "last_superadmin_protected"


def _me(pg, client):
    me = client.get(f"{API}/auth/me")
    assert me.status_code == 200, me.text
    return me.json()["user"]["id"]


def _refused(response):
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == CODE


def _last_denied(pg, action):
    rows = audit_rows(pg, action, outcome="denied")
    assert rows, action
    return rows[-1][2]


def _state(pg, user_id):
    return pg.execute(
        "SELECT is_active, is_superadmin, superadmin_access, deleted_at IS NULL, token_version"
        " FROM users WHERE id = %s",
        (user_id,),
    ).fetchone()


@pytest.fixture
def only_writer(pg, root):
    """The integration database is shared: other tests leave active edit superadmins. For a
    'last writer' case they are turned off for the test and turned back on afterwards."""
    me = _me(pg, root)
    others = [
        row[0]
        for row in pg.execute(
            "SELECT id FROM users WHERE is_superadmin AND superadmin_access = 'edit'"
            " AND is_active AND deleted_at IS NULL AND auth_source = 'local' AND id <> %s",
            (me,),
        ).fetchall()
    ]
    if others:
        pg.execute("UPDATE users SET is_active = false WHERE id = ANY(%s)", (others,))
    try:
        yield me
    finally:
        if others:
            pg.execute("UPDATE users SET is_active = true WHERE id = ANY(%s)", (others,))


# --- a superadmin's own account ---


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"is_active": False}, "is_active"),
        ({"is_superadmin": False}, "is_superadmin"),
        ({"superadmin_access": "read"}, "superadmin_access"),
    ],
)
def test_17_3_r2_self_change_refused(configure, root, make_user, pg, body, field):
    configure(ldap=False)
    make_user(superadmin="edit")  # another writer exists: the self rule alone refuses
    me = _me(pg, root)
    before = _state(pg, me)
    refused = root.patch(f"{API}/users/{me}", json=body)
    _refused(refused)
    assert _state(pg, me) == before  # nothing changed, no session ended
    after = _last_denied(pg, "update_user")
    assert after["code"] == CODE and after["reason"] == "self" and after["field"] == field


def test_17_3_r2_self_delete_refused(configure, root, make_user, pg):
    configure(ldap=False)
    make_user(superadmin="edit")
    me = _me(pg, root)
    refused = root.delete(f"{API}/users/{me}")
    _refused(refused)
    assert _state(pg, me)[3] is True
    after = _last_denied(pg, "delete_user")
    assert after["code"] == CODE and after["reason"] == "self"


def test_17_3_r2_self_harmless_changes_pass(configure, root, pg):
    """The rule is about losing the account's power, not about editing it."""
    configure(ldap=False)
    me = _me(pg, root)
    renamed = root.patch(f"{API}/users/{me}", json={"full_name": "Renamed Admin"})
    assert renamed.status_code == 200, renamed.text
    same = root.patch(f"{API}/users/{me}", json={"is_active": True, "superadmin_access": "edit"})
    assert same.status_code == 200, same.text


# --- another superadmin: allowed while a writer stays ---


def test_17_3_r2_other_superadmin_can_be_turned_off(configure, root, make_user, pg):
    configure(ldap=False)
    other, _ = make_user(superadmin="edit")
    response = root.patch(f"{API}/users/{other}", json={"is_active": False})
    assert response.status_code == 200, response.text
    assert root.patch(f"{API}/users/{other}", json={"is_active": True}).status_code == 200


def test_17_3_r2_read_superadmin_is_not_a_writer(configure, root, make_user, pg, only_writer):
    """A read-only superadmin does not keep the installation writable: with the caller the
    only writer, the read one can be turned off, the caller still cannot leave."""
    configure(ldap=False)
    reader, _ = make_user(superadmin="read")
    assert root.patch(f"{API}/users/{reader}", json={"is_active": False}).status_code == 200
    refused = root.patch(f"{API}/users/{only_writer}", json={"superadmin_access": "read"})
    _refused(refused)


# --- CSV import and identity_sync never touch a superadmin ---


def _csv(text):
    return {"file": ("users.csv", io.BytesIO(text.encode()), "text/csv")}


def test_17_3_r2_csv_has_no_state_columns(configure, root):
    configure(ldap=False)
    header = "email,full_name,role,access,project_keys,active,is_superadmin\n"
    row = f"x-{uuid.uuid4().hex[:6]}@example.test,X,user,read,,false,true\n"
    refused = root.post(f"{API}/users/import?dry_run=false", files=_csv(header + row))
    assert refused.status_code == 422
    assert refused.json()["error"]["code"] == "import_header_invalid"


def test_17_3_r2_csv_row_for_a_superadmin_keeps_its_state(configure, root, make_user, pg):
    configure(ldap=False)
    admin, email = make_user(superadmin="edit")
    before = _state(pg, admin)
    body = f"email,full_name,role,access,project_keys\n{email},Renamed By CSV,user,read,\n"
    applied = root.post(f"{API}/users/import?dry_run=false", files=_csv(body))
    assert applied.status_code == 200, applied.text
    assert applied.json()["rows"][0]["action"] == "update"
    assert _state(pg, admin)[:3] == before[:3]  # active, superadmin, access unchanged


def test_17_3_r2_identity_sync_never_reads_local_accounts(configure, fake, make_user, pg):
    """Superadmins are local (`superadmin_must_be_local`); the sync lists ldap and oidc
    accounts only, so a superadmin unknown to the directory stays active."""
    from ffcore.core import db
    from ffcore.core.identity import run_identity_sync

    settings = configure()
    admin, _ = make_user(superadmin="edit")

    async def go():
        async with db.session_scope() as session:
            return await run_identity_sync(session, settings, fake.directory(settings))

    asyncio.run(go())
    state = _state(pg, admin)
    assert state[0] is True and state[1] is True


# --- the last writer and two demotions at the same time (the guard itself) ---


@pytest.fixture
def writers_off(pg):
    """Turns off every active local edit superadmin other tests left, and back on afterwards;
    the test then creates exactly the writers it needs."""
    off = [
        row[0]
        for row in pg.execute(
            "SELECT id FROM users WHERE is_superadmin AND superadmin_access = 'edit'"
            " AND is_active AND deleted_at IS NULL AND auth_source = 'local'"
        ).fetchall()
    ]
    if off:
        pg.execute("UPDATE users SET is_active = false WHERE id = ANY(%s)", (off,))
    try:
        yield
    finally:
        if off:
            pg.execute("UPDATE users SET is_active = true WHERE id = ANY(%s)", (off,))


def _demote(target_id, actor_id, *, hold=0.0):
    """One demotion in its own session, through the guard update_user calls."""
    from ffcore.api.users import _guard_superadmin
    from ffcore.core import db
    from ffcore.core.auth import Actor
    from ffcore.models.identity import User

    async def go():
        async with db.session_scope() as session:
            target = await session.get(User, target_id)
            actor = Actor(actor_type="system", actor_id=str(actor_id))
            await _guard_superadmin(session, actor, target, "superadmin_access")
            target.superadmin_access = "read"
            await session.flush()
            await asyncio.sleep(hold)  # keeps the row locks while the other one starts
            await session.commit()

    return go


def test_17_3_r2_last_writer_refused_whoever_asks(configure, make_user, pg, writers_off):
    """A caller that is not the target (a future path, a script) still cannot remove the last
    writer: reason last_edit_superadmin."""
    from ffcore.core.errors import ApiError

    configure(ldap=False)  # the app fixture points ffcore.core.db at the test database
    only, _ = make_user(superadmin="edit")
    with pytest.raises(ApiError) as refused:
        asyncio.run(_demote(only, uuid.uuid4())())
    assert refused.value.code == CODE
    assert refused.value.audit_detail["reason"] == "last_edit_superadmin"
    assert _state(pg, only)[2] == "edit"


def test_17_3_r2_two_demotions_at_once_one_refused(configure, make_user, pg, writers_off):
    """A demotes B while B demotes A: the writers' rows are locked, so the second guard sees the
    first demotion and refuses (both passing would leave zero writers)."""
    from ffcore.core.errors import ApiError

    configure(ldap=False)
    a, _ = make_user(superadmin="edit")
    b, _ = make_user(superadmin="edit")

    async def both():
        return await asyncio.gather(
            _demote(b, a, hold=0.5)(), _demote(a, b)(), return_exceptions=True
        )

    results = asyncio.run(both())
    refused = [r for r in results if isinstance(r, ApiError)]
    assert len(refused) == 1, results
    assert refused[0].code == CODE
    assert not [r for r in results if isinstance(r, Exception) and not isinstance(r, ApiError)]
    access = sorted([_state(pg, a)[2], _state(pg, b)[2]])
    assert access == ["edit", "read"]
