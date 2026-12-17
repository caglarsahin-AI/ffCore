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


def test_339_console_value_wins_and_reset_returns_to_environment(writer, environment, clean, pg):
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


def test_339_every_change_is_audited_with_old_and_new_value_only(writer, environment, clean, pg):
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


@pytest.mark.parametrize(
    "body",
    [
        {"threads": 0},
        {"threads": CONVERT_THREADS_MAX + 1},
        {"threads": "6"},
        {},
        {"threads": 6, "x": 1},
    ],
)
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


def test_339_only_a_writing_superadmin(
    make_user, make_project, client_factory, environment, clean, pg
):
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


def test_339_worker_reads_the_saved_value_for_the_next_file(writer, environment, clean):
    """The app fixture's engine (unpooled, so usable from another event loop) is the worker's."""
    from ffcore.core import db
    from ffcore.knowledge import ingest

    async def read():
        async with db.session_scope() as session:
            used = await ingest.file_settings(session, environment, ingest.convert_bounded)
        return used.convert_threads, used.convert_cpu_limit_effective

    assert asyncio.run(read())[0] == 4
    writer.put(THREADS, json={"threads": 6})
    threads, cpu = asyncio.run(read())
    assert threads == 6 and cpu == environment.convert_timeout_seconds * 6 * 1.2


# --- R-339-0001: a stored value changed by hand ------------------------------------------------


def _break(pg, raw: str) -> None:
    pg.execute(
        "INSERT INTO installation_settings (key, value, updated_by) VALUES"
        " ('convert_threads', %s::jsonb, 'sql') ON CONFLICT (key) DO UPDATE SET value = %s::jsonb",
        (raw, raw),
    )


@pytest.mark.parametrize("raw", ["0", "65", '"6"'])
def test_339_page_stays_up_and_says_the_invalid_value(writer, environment, clean, pg, raw):
    _break(pg, raw)
    conversion = _conversion(writer)
    assert conversion["threads_source"] == "invalid"
    assert conversion["threads_error"] == "installation_setting_invalid"
    assert conversion["threads_stored"] == raw
    assert conversion["threads_environment"] == 4


@pytest.mark.parametrize(("raw", "before"), [("0", 0), ("65", 65), ('"6"', "6")])
def test_339_put_repairs_an_invalid_value(writer, environment, clean, pg, raw, before):
    _break(pg, raw)
    saved = writer.put(THREADS, json={"threads": 6})
    assert saved.status_code == 200, saved.text
    assert _conversion(writer)["threads_source"] == "console"
    audited = pg.execute(
        "SELECT outcome, before, after FROM audit_events WHERE action = 'set_convert_threads'"
        " ORDER BY ts DESC LIMIT 1"
    ).fetchone()
    assert audited[0] == "success"
    assert audited[1] == {"threads": before, "source": "console", "environment": 4}
    assert audited[2]["threads"] == 6


def test_339_delete_repairs_an_invalid_value(writer, environment, clean, pg):
    _break(pg, "0")
    reset = writer.delete(THREADS)
    assert reset.status_code == 200, reset.text
    assert reset.json() == {"threads": 4, "source": "environment", "environment": 4}
    assert pg.execute("SELECT count(*) FROM installation_settings").fetchone()[0] == 0
    audited = pg.execute(
        "SELECT outcome, before FROM audit_events WHERE action = 'reset_convert_threads'"
        " ORDER BY ts DESC LIMIT 1"
    ).fetchone()
    assert audited == ("success", {"threads": 0, "source": "console", "environment": 4})


def test_339_invalid_value_fails_the_document_with_its_code(
    writer, environment, clean, pg, make_project, tmp_path
):
    """MINOR-2: the document ends `failed` with the code, committed; not left as it was."""
    from ffcore.core import db
    from ffcore.knowledge import ingest
    from ffcore.knowledge.vectorstore.pgvector import PgVectorStore
    from tests.integration.test_04a_ingest import make_kb

    settings = environment.model_copy(
        update={"fake_embed": True, "knowledge_storage_dir": str(tmp_path / "storage")}
    )
    kb_id = make_kb(pg, make_project())

    async def go():
        async with db.session_scope() as session:
            document, _ = await ingest.register_upload(
                session,
                kb_id,
                filename="a.md",
                data=b"# Madde\n\nMetin.",
                acl_roles=["analyst"],
                acl_users=[],
                created_by="test",
                settings=settings,
            )
            await session.commit()
            document_id = document.id
        _break(pg, "0")
        return await ingest.ingest_document(
            document_id,
            settings=settings,
            store=PgVectorStore(),
            embed_client=ingest.LocalEmbedClient(settings, None),
            convert=ingest.convert_bounded,
        )

    report = asyncio.run(go())
    assert report.status == "failed"
    assert report.failure.code == "installation_setting_invalid"
    status, error = pg.execute(
        "SELECT status, error FROM documents WHERE id = %s", (report.document_id,)
    ).fetchone()
    assert status == "failed" and error.startswith("installation_setting_invalid: ")
