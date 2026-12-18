"""10-5: a knowledge base with thousands of documents is read in pages (FOLLOWUP-303), and a
rebuild says in the knowledge base what it does and how it ended (FOLLOWUP-293).

Real app, database and worker function; fake models and queue.
"""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.exc import OperationalError

from ffcore import cli
from ffcore.knowledge import ingest, jobs, reindex_status
from ffcore.knowledge import worker as ingest_worker
from tests.converters import convert_without_weights
from tests.integration import test_04a_api as kb_api
from tests.integration.test_04a_api import PROSE, create_kb, kb_url, process_all, upload

queue = kb_api.queue
settings = kb_api.settings
world = kb_api.world


# --- pages -----------------------------------------------------------------------------------


def documents_url(world, kb, query=""):
    return f"{kb_url(world, kb['id'])}/documents{query}"


def add_documents(pg, world, kb, names, acl="{analyst}", status="pending", silver=None):
    ids = {}
    for name in names:
        ids[name] = str(uuid.uuid4())
        pg.execute(
            "INSERT INTO documents (id, project_id, kb_id, filename, size, sha256, raw_path,"
            " silver_path, status, acl_roles, created_by)"
            " VALUES (%s, %s, %s, %s, 1, %s, '/x', %s, %s, %s::text[], 'test')",
            (ids[name], world["project"], kb["id"], name, "a" * 64, silver, status, acl),
        )
    return ids


def test_10_5_pages_hold_every_document_once(world, pg):
    kb = create_kb(world)
    names = [f"d{i:02}.md" for i in range(45)]
    add_documents(pg, world, kb, names)
    seen = []
    for offset in (0, 20, 40):
        page = world["analyst"].get(documents_url(world, kb, f"?limit=20&offset={offset}")).json()
        assert (page["total"], page["limit"], page["offset"]) == (45, 20, offset)
        seen += [d["filename"] for d in page["data"]]
    assert seen == names
    beyond = world["analyst"].get(documents_url(world, kb, "?limit=20&offset=60")).json()
    assert beyond["data"] == [] and beyond["total"] == 45


def test_10_5_without_a_limit_the_answer_is_whole(world, pg):
    kb = create_kb(world)
    add_documents(pg, world, kb, [f"d{i:03}.md" for i in range(205)])
    page = world["analyst"].get(documents_url(world, kb)).json()
    assert len(page["data"]) == page["total"] == 205
    assert page["limit"] is None and page["offset"] == 0


@pytest.mark.parametrize("query", ["?limit=0", "?limit=201", "?limit=20&offset=-1"])
def test_10_5_a_page_outside_the_limits_is_refused(world, query):
    kb = create_kb(world)
    assert world["analyst"].get(documents_url(world, kb, query)).status_code == 422


def test_10_5_total_and_place_count_only_readable_documents(world, pg):
    kb = create_kb(world)
    add_documents(pg, world, kb, [f"a{i:02}.md" for i in range(30)], acl="{admin}")
    ids = add_documents(pg, world, kb, [f"b{i:02}.md" for i in range(25)])
    page = world["analyst"].get(documents_url(world, kb, "?limit=20")).json()
    assert page["total"] == 25 and page["data"][0]["filename"] == "b00.md"
    # The page of one document: links to it go on working.
    where = f"?limit=20&document_id={ids['b22.md']}"
    page = world["analyst"].get(documents_url(world, kb, where)).json()
    assert page["offset"] == 20 and ids["b22.md"] in [d["id"] for d in page["data"]]
    page = world["admin"].get(documents_url(world, kb, where)).json()
    assert page["offset"] == 40 and ids["b22.md"] in [d["id"] for d in page["data"]]


def test_10_5_an_unreadable_document_gives_the_page_asked_for(world, pg):
    kb = create_kb(world)
    hidden = add_documents(pg, world, kb, ["z.md"], acl="{admin}")["z.md"]
    add_documents(pg, world, kb, [f"b{i:02}.md" for i in range(25)])
    answers = [
        world["analyst"].get(documents_url(world, kb, f"?limit=20&document_id={i}")).json()
        for i in (hidden, uuid.uuid4())
    ]
    assert answers[0] == answers[1]  # a hidden document looks like one that does not exist
    assert answers[0]["offset"] == 0


# --- the scope of a rebuild ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("body", "documents"),
    [
        ({"layer": "gold", "full": False}, 2),
        ({"layer": "gold", "full": True}, 3),
        ({"layer": "silver", "full": False}, 5),
        ({"layer": "silver", "full": True}, 8),
        ({"layer": "silver", "preset": "timeout"}, 1),
    ],
)
def test_10_5_the_answer_counts_the_documents_in_scope(world, pg, body, documents):
    kb = create_kb(world)
    add_documents(pg, world, kb, ["i1.md", "i2.md"], status="indexed", silver="/s")
    add_documents(pg, world, kb, ["f1.md"], status="failed", silver="/s")
    # 04-8: it failed after its gates; `f0.md` before them, so its silver is of an older version.
    pg.execute("UPDATE documents SET gate1_status = 'ok' WHERE filename = 'f1.md'")
    add_documents(pg, world, kb, ["f0.md"], status="failed", silver="/s")
    add_documents(pg, world, kb, ["t1.md"], status="timeout")
    add_documents(pg, world, kb, ["p1.md"], status="pending")
    # 04-8 r1: a worker that died left them between two states.
    add_documents(pg, world, kb, ["g1.md"], status="gated", silver="/s")
    add_documents(pg, world, kb, ["s1.md"], status="skipped")
    answer = world["admin"].post(f"{kb_url(world, kb['id'])}/reindex", json=body)
    assert answer.status_code == 202 and answer.json()["documents"] == documents
    assert state(world, kb)["documents"] == documents


# --- the state of a rebuild ------------------------------------------------------------------


class Redis:
    def __init__(self):
        self.jobs = []

    async def enqueue_job(self, function, *args, _job_id=None, _queue_name=None):
        self.jobs.append((_job_id, args))
        return object()


def state(world, kb):
    return world["admin"].get(kb_url(world, kb["id"])).json()["last_reindex"]


def rebuild(world, kb, **body):
    body = {"layer": "gold", "full": True, **body}
    answer = world["admin"].post(f"{kb_url(world, kb['id'])}/reindex", json=body)
    assert answer.status_code == 202, answer.text
    return answer.json()["job_id"]


@pytest.fixture
def work(settings, monkeypatch):
    monkeypatch.setattr(ingest_worker, "get_settings", lambda: settings)
    monkeypatch.setattr(ingest, "HttpEmbedClient", ingest.LocalEmbedClient)
    monkeypatch.setattr(reindex_status, "PROGRESS_S", 0)

    def run(kb, job_id, *args, enqueued=None, redis=None):
        ctx = {"redis": redis or Redis(), "job_id": job_id}
        ctx["enqueue_time"] = enqueued or datetime.now(UTC)
        args = args or ("gold", True)
        return asyncio.run(ingest_worker.reindex_job(ctx, kb["id"], *args))

    return run


@pytest.fixture
def filled(world, settings, queue):
    kb = create_kb(world)
    for name in ("a.md", "b.md", "c.md"):
        upload(world, world["analyst"], kb["id"], name, f"{name} {PROSE * 8}")
    process_all(settings, queue)
    return kb


def test_10_5_a_rebuild_is_queued_runs_and_ends(world, filled, work, monkeypatch):
    before = world["admin"].get(kb_url(world, filled["id"])).json()
    assert before["last_reindex"] is None
    job = rebuild(world, filled)
    queued = state(world, filled)
    assert (queued["job_id"], queued["status"]) == (job, "queued")
    assert (queued["layer"], queued["full"], queued["preset"]) == ("gold", True, None)
    assert (queued["documents"], queued["done"], queued["failed"]) == (3, 0, 0)
    assert queued["started_at"] is None and queued["finished_at"] is None

    during, real = [], ingest._gold

    async def gold(document_id, **kwargs):
        async with ingest.db.session_scope() as session:
            kb = await session.get(ingest.KnowledgeBase, uuid.UUID(filled["id"]))
            during.append((kb.last_reindex["status"], kb.last_reindex["done"]))
        return await real(document_id, **kwargs)

    monkeypatch.setattr(ingest, "_gold", gold)
    work(filled, job)
    assert during == [("running", 0), ("running", 1), ("running", 2)]
    ended = state(world, filled)
    assert (ended["status"], ended["done"], ended["failed"]) == ("completed", 3, 0)
    assert ended["requested_at"] == queued["requested_at"]
    assert ended["requested_at"] <= ended["started_at"] <= ended["finished_at"]
    after = world["admin"].get(kb_url(world, filled["id"])).json()
    assert after["updated_at"] == before["updated_at"]  # nobody edited the knowledge base


def test_10_5_r1_the_counts_are_for_the_project_admin(world, filled, work):
    """R-025-0001 MAJOR-2: they cover documents the caller may not read (K-04a-0017)."""
    work(filled, rebuild(world, filled))
    assert (state(world, filled)["documents"], state(world, filled)["done"]) == (3, 3)
    one = world["analyst"].get(kb_url(world, filled["id"])).json()["last_reindex"]
    listed = world["analyst"].get(kb_url(world)).json()["data"]
    for seen in (one, next(kb for kb in listed if kb["id"] == filled["id"])["last_reindex"]):
        assert seen["status"] == "completed"
        assert (seen["documents"], seen["done"], seen["failed"]) == (None, None, None)


def test_10_5_the_counters_go_on_over_the_slices(world, filled, work, monkeypatch):
    monkeypatch.setattr(jobs, "SLICE_S", 0)
    job, redis = rebuild(world, filled), Redis()
    work(filled, job, redis=redis)
    assert (state(world, filled)["status"], state(world, filled)["done"]) == ("running", 1)
    while redis.jobs:
        slice_id, (_, *args) = redis.jobs.pop(0)
        work(filled, slice_id, *args, redis=redis)
    assert (state(world, filled)["status"], state(world, filled)["done"]) == ("completed", 3)


def test_10_5_failed_documents_are_shown(world, filled, work, monkeypatch):
    async def slice_(
        rows, one, position, slice_s, given_up="timeout", on_progress=None, lanes=None, **kwargs
    ):
        report = ingest.ReindexReport(documents=3, failed=2)
        await on_progress(report)
        return report

    monkeypatch.setattr(ingest, "_reindex_slice", slice_)
    work(filled, rebuild(world, filled))
    ended = state(world, filled)
    assert (ended["status"], ended["done"], ended["failed"]) == ("completed", 3, 2)


def test_10_5_a_rebuild_that_breaks_says_so(world, filled, work, monkeypatch):
    async def breaks(
        rows, one, position, slice_s, given_up="timeout", on_progress=None, lanes=None, **kwargs
    ):
        # The stop of 04-8: an error with a code leaves the slice, with the slice's last counts.
        report = ingest.ReindexReport(documents=1)
        await on_progress(report)
        stop = ingest.VectorStoreError("vector_store_unavailable", "secret detail")
        stop.report = ingest.ReindexReport(documents=2, failed=1)
        raise stop

    monkeypatch.setattr(ingest, "_reindex_slice", breaks)
    with pytest.raises(ingest.VectorStoreError):
        work(filled, rebuild(world, filled))
    ended = state(world, filled)
    assert (ended["status"], ended["error"]) == ("failed", "vector_store_unavailable")
    assert (ended["done"], ended["failed"]) == (2, 1) and ended["finished_at"]
    assert "secret" not in str(ended)


def test_10_5_r1_a_database_error_has_a_readable_code(world, filled, work, monkeypatch):
    """R-025-0001 MINOR-3: SQLAlchemy's errors have a `code` of their own, such as `e3q8`."""

    async def breaks(*args, **kwargs):
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))

    monkeypatch.setattr(ingest, "_reindex_slice", breaks)
    with pytest.raises(OperationalError):
        work(filled, rebuild(world, filled))
    assert state(world, filled)["error"] == "database_error"


def test_10_5_an_older_rebuild_does_not_write_over_a_newer_one(world, filled, work, pg):
    old = rebuild(world, filled)
    enqueued = datetime.now(UTC)
    # FOLLOWUP-323: a newer request passes only when the older one was abandoned (its message
    # dropped from the queue).
    abandoned = reindex_status.WAITING_ABANDON_AFTER + timedelta(seconds=1)
    stale = (datetime.now(UTC) - abandoned).isoformat()
    pg.execute(
        "UPDATE knowledge_bases SET last_reindex = jsonb_set(last_reindex, '{updated_at}',"
        " to_jsonb(%s::text)) WHERE id = %s",
        (stale, filled["id"]),
    )
    new = rebuild(world, filled, full=False)
    work(filled, old, enqueued=enqueued - timedelta(seconds=1))
    assert (state(world, filled)["job_id"], state(world, filled)["status"]) == (new, "queued")
    work(filled, new, "gold", False)
    assert (state(world, filled)["job_id"], state(world, filled)["status"]) == (new, "completed")


def test_10_5_a_job_that_starts_before_its_request_is_stored(world, filled, work):
    """The API queues the job and then commits; a free worker may be faster."""
    rebuild(world, filled)
    work(filled, "fast")
    assert (state(world, filled)["job_id"], state(world, filled)["status"]) == ("fast", "completed")

    async def late():
        async with ingest.db.session_scope() as session:
            await reindex_status.queued(
                session, uuid.UUID(filled["id"]), "fast", "gold", True, None, 3
            )
            await session.commit()

    asyncio.run(late())
    assert state(world, filled)["status"] == "completed"


def test_10_5_a_rebuild_from_the_command_line_is_shown(world, filled, work, queue, pg, monkeypatch):
    monkeypatch.setattr(jobs, "get_queue", lambda settings: queue)
    (key,) = pg.execute("SELECT key FROM projects WHERE id = %s", (world["project"],)).fetchone()
    job = asyncio.run(cli.enqueue_reindex(key, filled["key"], "silver", True))
    shown = state(world, filled)
    assert (shown["job_id"], shown["layer"], shown["documents"]) == (job, "silver", 3)
    monkeypatch.setattr(
        ingest.reindex_silver,
        "__kwdefaults__",
        {**ingest.reindex_silver.__kwdefaults__, "convert": convert_without_weights},
    )
    work(filled, job, "silver", True)
    assert (state(world, filled)["status"], state(world, filled)["done"]) == ("completed", 3)


# --- the migration ---------------------------------------------------------------------------


def test_10_5_migration_round_trip(scratch_db):
    db = scratch_db

    def column():
        return db.conn.execute(
            "SELECT data_type, is_nullable FROM information_schema.columns"
            " WHERE table_name = 'knowledge_bases' AND column_name = 'last_reindex'"
        ).fetchone()

    heads = [line for line in db.run("heads").splitlines() if line.strip()]
    assert len(heads) == 1 and heads[0].startswith("339_0001")
    assert tuple(column()) == ("jsonb", "YES")
    db.alembic("downgrade", "16_0003")
    assert column() is None
    db.alembic("upgrade", "heads")
    assert column() is not None
