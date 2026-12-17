"""FOLLOWUP-323: one rebuild at a time per knowledge base, and a rebuild can be cancelled.

A second request while a rebuild of the same knowledge base is queued or running is 409
`reindex_running`; another knowledge base rebuilds meanwhile. A record that shows no sign of life
for `reindex_status.STALE_S` does not hold the lock. A cancel ends a queued rebuild at once and a
running one after its current document; the record says `cancelled`.

Real app, database and worker function; fake models and queue (as test_10_5).
"""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from ffcore import cli
from ffcore.knowledge import ingest, jobs, reindex_status
from tests.integration import test_04a_api as kb_api
from tests.integration import test_10_5_documents_and_rebuild as rebuilds
from tests.integration.test_04a_api import create_kb, kb_url
from tests.integration.test_10_5_documents_and_rebuild import Redis, rebuild, state

queue = kb_api.queue
settings = kb_api.settings
world = kb_api.world
filled = rebuilds.filled
work = rebuilds.work


def post_rebuild(world, kb, client="admin", **body):
    body = {"layer": "gold", "full": True, **body}
    return world[client].post(f"{kb_url(world, kb['id'])}/reindex", json=body)


def cancel(world, kb, client="admin"):
    return world[client].post(f"{kb_url(world, kb['id'])}/reindex/cancel")


def age(pg, kb, seconds):
    """The record's last sign of life `seconds` ago."""
    at = (datetime.now(UTC) - timedelta(seconds=seconds)).isoformat()
    pg.execute(
        "UPDATE knowledge_bases SET last_reindex = jsonb_set(last_reindex, '{updated_at}',"
        " to_jsonb(%s::text)) WHERE id = %s",
        (at, kb["id"]),
    )


def documents(pg, kb):
    rows = pg.execute(
        "SELECT d.filename, d.status, count(c.id) FROM documents d"
        " LEFT JOIN chunks c ON c.document_id = d.id WHERE d.kb_id = %s"
        " GROUP BY d.filename, d.status ORDER BY d.filename",
        (kb["id"],),
    ).fetchall()
    return {name: (status, chunks) for name, status, chunks in rows}


# --- the lock --------------------------------------------------------------------------------


def test_323_a_second_rebuild_of_a_queued_one_is_refused(world, filled):
    first = rebuild(world, filled)
    again = post_rebuild(world, filled, full=False)
    assert again.status_code == 409, again.text
    assert again.json()["error"]["code"] == "reindex_running"
    assert (state(world, filled)["job_id"], state(world, filled)["full"]) == (first, True)


def test_323_a_second_rebuild_of_a_running_one_is_refused(world, filled, work, monkeypatch):
    first, answers, real = rebuild(world, filled), [], ingest._gold

    async def gold(document_id, **kwargs):
        if not answers:
            answers.append(await asyncio.to_thread(post_rebuild, world, filled))
        return await real(document_id, **kwargs)

    monkeypatch.setattr(ingest, "_gold", gold)
    work(filled, first)
    assert answers[0].status_code == 409 and answers[0].json()["error"]["code"] == "reindex_running"
    ended = state(world, filled)
    assert (ended["job_id"], ended["status"]) == (first, "completed")
    # Ended: the next one may start.
    assert post_rebuild(world, filled).status_code == 202


def test_323_other_knowledge_bases_rebuild_meanwhile(world, filled):
    rebuild(world, filled)
    other = create_kb(world, key="other")
    assert post_rebuild(world, other).status_code == 202
    assert state(world, other)["status"] == "queued"


def test_323_a_record_without_a_sign_of_life_does_not_hold_the_lock(world, filled, pg):
    old = rebuild(world, filled)
    age(pg, filled, reindex_status.STALE_S - 30)
    assert post_rebuild(world, filled).status_code == 409
    age(pg, filled, reindex_status.STALE_S + 1)
    new = rebuild(world, filled, full=False)
    assert new != old and state(world, filled)["job_id"] == new


def test_323_an_overtaken_rebuild_stops_without_work(world, filled, work, pg, monkeypatch):
    """The job of a stale request that was overtaken does nothing when it starts; the newer one
    is the only one that works on the knowledge base."""
    old = rebuild(world, filled)
    enqueued = datetime.now(UTC)
    age(pg, filled, reindex_status.STALE_S + 1)
    new = rebuild(world, filled, full=False)
    touched, real = [], ingest._gold

    async def gold(document_id, **kwargs):
        touched.append(document_id)
        return await real(document_id, **kwargs)

    monkeypatch.setattr(ingest, "_gold", gold)
    done = work(filled, old, enqueued=enqueued - timedelta(seconds=1))
    assert done["status"] == "superseded" and touched == []
    assert (state(world, filled)["job_id"], state(world, filled)["status"]) == (new, "queued")


def test_323_two_requests_at_once_one_passes(world, filled):
    """The check and the record are one transaction under the row lock: the second request
    waits for the first and then sees its record."""
    kb_id = uuid.UUID(filled["id"])

    async def claim(hold: asyncio.Event | None, release: asyncio.Event | None, job_id: str):
        async with ingest.db.session_scope() as session:
            await reindex_status.claim(session, kb_id)
            await reindex_status.queued(session, kb_id, job_id, "gold", True, None, 3)
            if hold is not None:
                hold.set()
                await release.wait()
            await session.commit()

    async def race():
        hold, release = asyncio.Event(), asyncio.Event()
        first = asyncio.create_task(claim(hold, release, "first"))
        await asyncio.wait_for(hold.wait(), 30)  # no endless wait when the claim fails
        second = asyncio.create_task(claim(None, None, "second"))
        await asyncio.sleep(0.5)
        assert not second.done()  # it waits on the row lock
        release.set()
        await first
        with pytest.raises(reindex_status.ReindexRunning) as refused:
            await second
        return refused.value.code

    assert asyncio.run(race()) == "reindex_running"
    assert state(world, filled)["job_id"] == "first"


def test_323_the_command_line_keeps_the_same_rule(world, filled, queue, pg, monkeypatch):
    monkeypatch.setattr(jobs, "get_queue", lambda settings: queue)
    (key,) = pg.execute("SELECT key FROM projects WHERE id = %s", (world["project"],)).fetchone()
    first = rebuild(world, filled)
    with pytest.raises(ingest.ReindexRefused) as refused:
        asyncio.run(cli.enqueue_reindex(key, filled["key"], "gold", False))
    assert refused.value.code == "reindex_running"
    assert state(world, filled)["job_id"] == first
    assert [job for job in queue.jobs if job[0] == "reindex_job"] == [
        ("reindex_job", filled["id"], "gold", True)
    ]  # the refused one was not queued


# --- cancel ----------------------------------------------------------------------------------


def test_323_a_queued_rebuild_is_cancelled_at_once(world, filled, work, monkeypatch):
    job = rebuild(world, filled)
    answer = cancel(world, filled)
    assert answer.status_code == 200, answer.text
    assert answer.json()["status"] == "cancelled" and answer.json()["finished_at"]
    assert state(world, filled)["status"] == "cancelled"
    touched = []

    async def gold(document_id, **kwargs):
        touched.append(document_id)

    monkeypatch.setattr(ingest, "_gold", gold)
    done = work(filled, job)  # the job of the cancelled request
    assert done["status"] == "cancelled" and touched == []
    ended = state(world, filled)
    assert (ended["status"], ended["done"], ended["started_at"]) == ("cancelled", 0, None)
    # The lock is gone.
    assert post_rebuild(world, filled).status_code == 202


def test_323_a_running_rebuild_stops_after_its_document(world, filled, work, pg, monkeypatch):
    """The documents stay consistent: the one at work finishes, the ones before are rebuilt,
    the ones after keep their earlier gold layer and stay searchable."""
    before = documents(pg, filled)
    assert all(status == "indexed" and chunks > 0 for status, chunks in before.values())
    job, answers, touched, real = rebuild(world, filled), [], [], ingest._gold

    async def gold(document_id, **kwargs):
        touched.append(document_id)
        if not answers:
            answers.append(await asyncio.to_thread(cancel, world, filled))
        return await real(document_id, **kwargs)

    monkeypatch.setattr(ingest, "_gold", gold)
    done = work(filled, job)
    asked = answers[0].json()
    assert answers[0].status_code == 200
    assert (asked["status"], asked["cancel_requested"]) == ("running", True)
    assert done["status"] == "cancelled" and len(touched) == 1
    ended = state(world, filled)
    assert (ended["status"], ended["done"], ended["failed"]) == ("cancelled", 1, 0)
    assert ended["finished_at"] and ended["error"] is None
    assert documents(pg, filled) == before  # every document indexed, with its chunks
    found = world["admin"].post(
        f"{kb_url(world, filled['id'])}/search", json={"query": "bakım hizmeti", "top_k": 10}
    )
    assert found.status_code == 200 and found.json()["hits"]
    assert post_rebuild(world, filled).status_code == 202


def test_323_a_rebuild_between_two_slices_is_cancelled(world, filled, work, monkeypatch):
    monkeypatch.setattr(jobs, "SLICE_S", 0)
    job, redis = rebuild(world, filled), Redis()
    work(filled, job, redis=redis)
    assert (state(world, filled)["status"], state(world, filled)["done"]) == ("running", 1)
    assert cancel(world, filled).json()["cancel_requested"] is True
    slice_id, (_, *args) = redis.jobs.pop(0)
    done = work(filled, slice_id, *args, redis=redis)
    assert done["status"] == "cancelled" and redis.jobs == []  # no further slice
    ended = state(world, filled)
    assert (ended["status"], ended["done"]) == ("cancelled", 1)


def test_323_a_rebuild_without_a_sign_of_life_is_cancelled_at_once(world, filled, work, pg):
    """Its worker may be gone: nobody would hear the request."""
    rebuild(world, filled)
    pg.execute(
        'UPDATE knowledge_bases SET last_reindex = last_reindex || \'{"status": "running"}\''
        " WHERE id = %s",
        (filled["id"],),
    )
    age(pg, filled, reindex_status.STALE_S + 1)
    answer = cancel(world, filled).json()
    assert (answer["status"], answer["cancel_requested"]) == ("cancelled", False)


def test_323_a_finished_or_missing_rebuild_cannot_be_cancelled(world, filled, work):
    missing = cancel(world, filled)
    assert missing.status_code == 409
    assert missing.json()["error"]["code"] == "reindex_not_running"
    work(filled, rebuild(world, filled))
    finished = cancel(world, filled)
    assert finished.status_code == 409
    assert finished.json()["error"]["code"] == "reindex_not_running"
    assert state(world, filled)["status"] == "completed"


def test_323_cancel_needs_the_right_to_edit(world, filled):
    rebuild(world, filled)
    assert cancel(world, filled, client="admin_read").status_code == 403
    assert cancel(world, filled, client="stranger").status_code == 404
    assert state(world, filled)["status"] == "queued"
    assert cancel(world, filled, client="analyst").status_code == 200
