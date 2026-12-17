"""FOLLOWUP-339 on a real database: the installation_settings table and its round trip, the
console's PUT/DELETE of the converter's thread count, who may change it, the audit rows (old and
new value, nothing else), and the ingest worker reading the value a file is converted with."""

import asyncio

import pytest

from ffcore.core.installation_settings import CONVERT_THREADS_MAX
from tests.integration.conftest import audit_rows

API = "/api/v1"
URL = f"{API}/installation"
THREADS = f"{URL}/conversion/threads"


@pytest.fixture
def environment(app, app_settings):
    """CONVERT_THREADS=4 for the API; no service the Installation page would wait for."""
    from ffcore.core.config import get_settings

    unset = dict.fromkeys(
        ("litellm_url", "redis_url", "langfuse_host", "langfuse_public_key", "langfuse_secret_key")
    )
    settings = app_settings.model_copy(
        update={"convert_threads": 4, "vector_backend": "pgvector", **unset}
    )
    app.dependency_overrides[get_settings] = lambda: settings
    yield settings
    app.dependency_overrides.pop(get_settings, None)


@pytest.fixture
def clean(pg):
    pg.execute("DELETE FROM installation_settings")
    yield
    pg.execute("DELETE FROM installation_settings")


@pytest.fixture
def writer(make_user, client_factory):
    _, email = make_user(superadmin="edit")
    return client_factory(email)


def _conversion(client):
    response = client.get(URL)
    assert response.status_code == 200, response.text
    return response.json()["conversion"]


def test_339_migration_round_trip(scratch_db):
    db = scratch_db
    heads = [line for line in db.run("heads").splitlines() if line.strip()]
    assert len(heads) == 1 and heads[0].startswith("339_0001")
    assert "installation_settings" in db.tables()
    db.alembic("downgrade", "10_0003")
    assert "installation_settings" not in db.tables()
    db.alembic("upgrade", "heads")
    assert "installation_settings" in db.tables()


def test_339_console_value_wins_and_reset_returns_to_environment(
    writer, environment, clean, pg
):
    before = _conversion(writer)
    assert (before["threads"], before["threads_source"], before["threads_environment"]) == (
        4,
        "environment",
        4,
    )
    assert before["threads_max"] == CONVERT_THREADS_MAX

    saved = writer.put(THREADS, json={"threads": 6})
    assert saved.status_code == 200, saved.text
    assert saved.json() == {"threads": 6, "source": "console", "environment": 4}
    now = _conversion(writer)
    assert (now["threads"], now["threads_source"]) == (6, "console")
    assert now["cpu_limit_seconds"] == environment.convert_timeout_seconds * 6 * 1.2

    reset = writer.delete(THREADS)
    assert reset.status_code == 200, reset.text
    assert reset.json() == {"threads": 4, "source": "environment", "environment": 4}
    assert _conversion(writer)["threads_source"] == "environment"
    assert pg.execute("SELECT count(*) FROM installation_settings").fetchone()[0] == 0


def test_339_every_change_is_audited_with_old_and_new_value_only(
    writer, environment, clean, pg
):
    writer.put(THREADS, json={"threads": 6})
    writer.put(THREADS, json={"threads": 8})
    writer.delete(THREADS)
    rows = pg.execute(
        "SELECT action, outcome, before, after, resource_type FROM audit_events"
        " WHERE resource_type = 'installation_setting' ORDER BY ts DESC LIMIT 3"
    ).fetchall()[::-1]
    assert [(r[0], r[1]) for r in rows] == [
        ("set_convert_threads", "success"),
        ("set_convert_threads", "success"),
        ("reset_convert_threads", "success"),
    ]
    values = [(r[2]["threads"], r[2]["source"], r[3]["threads"], r[3]["source"]) for r in rows]
    assert values == [
        (4, "environment", 6, "console"),
        (6, "console", 8, "console"),
        (8, "console", 4, "environment"),
    ]
    for _, _, before, after, _ in rows:
        assert set(before) == set(after) == {"threads", "source", "environment"}


@pytest.mark.parametrize("body", [{"threads": 0}, {"threads": CONVERT_THREADS_MAX + 1},
                                  {"threads": "6"}, {}, {"threads": 6, "x": 1}])
def test_339_out_of_bounds_is_refused(writer, environment, clean, pg, body):
    response = writer.put(THREADS, json=body)
    assert response.status_code == 422, response.text
    assert pg.execute("SELECT count(*) FROM installation_settings").fetchone()[0] == 0


def test_339_above_the_cores_is_saved_with_a_warning(writer, environment, clean):
    """The sum over the cores is said on the page, never refused."""
    response = writer.put(THREADS, json={"threads": CONVERT_THREADS_MAX})
    assert response.status_code == 200, response.text
    conversion = _conversion(writer)
    assert conversion["over_cores"] is (conversion["threads_total"] > conversion["cores"])
    assert conversion["threads"] == CONVERT_THREADS_MAX


def test_339_only_a_writing_superadmin(make_user, make_project, client_factory, environment,
                                       clean, pg):
    project = make_project()
    reader_id, reader = make_user(superadmin="read")
    admin_id, admin = make_user(memberships={project: ("admin", "edit")})
    for email in (reader, admin):
        client = client_factory(email)
        assert client.get(URL).status_code == 200  # the page is still theirs to read
        assert client.put(THREADS, json={"threads": 6}).status_code == 403
        assert client.delete(THREADS).status_code == 403
    assert client_factory().put(THREADS, json={"threads": 6}).status_code == 401
    assert pg.execute("SELECT count(*) FROM installation_settings").fetchone()[0] == 0
    done = {row[0] for row in audit_rows(pg, "set_convert_threads", outcome="success")}
    assert not done & {str(reader_id), str(admin_id)}


def test_339_worker_reads_the_saved_value_for_the_next_file(
    writer, environment, clean, database_url
):
    from ffcore.core import db
    from ffcore.knowledge import ingest

    async def go():
        db.configure(database_url, pooled=False)
        try:
            async with db.session_scope() as session:
                used = await ingest.file_settings(session, environment, ingest.convert_bounded)
            return used.convert_threads, used.convert_cpu_limit_effective
        finally:
            db.reset()

    def read():
        return go()

    assert asyncio.run(read())[0] == 4
    writer.put(THREADS, json={"threads": 6})
    threads, cpu = asyncio.run(read())
    assert threads == 6 and cpu == environment.convert_timeout_seconds * 6 * 1.2
