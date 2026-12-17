"""FOLLOWUP-323: one rebuild at a time per knowledge base, and a rebuild can be cancelled.

A second request while a rebuild of the same knowledge base is queued or running is 409
`reindex_running`; another knowledge base rebuilds meanwhile. A rebuild whose slice waits in the
queue holds the lock for `WAITING_ABANDON_AFTER` (as a data source run), one at work until arq has
stopped its slice for sure (`RUNNING_ABANDON_AFTER`; R-323-0001 MAJOR-1). A cancel ends a waiting
rebuild at once and a running one after its current document; the record says `cancelled`.

Real app, database and worker function; fake models and queue (as test_10_5).
"""

import asyncio
import json
import logging
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from ffcore import cli
from ffcore.knowledge import ingest, jobs, reindex_status
from tests.integration import test_04a_api as kb_api
from tests.integration import test_10_5_documents_and_rebuild as rebuilds
from tests.integration.conftest import audit_rows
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


RUNNING = reindex_status.RUNNING_ABANDON_AFTER.total_seconds()
WAITING = reindex_status.WAITING_ABANDON_AFTER.total_seconds()


def age(pg, kb, seconds):
    """The record's last sign of life `seconds` ago."""
    at = (datetime.now(UTC) - timedelta(seconds=seconds)).isoformat()
    pg.execute(
        "UPDATE knowledge_bases SET last_reindex = jsonb_set(last_reindex, '{updated_at}',"
        " to_jsonb(%s::text)) WHERE id = %s",
        (at, kb["id"]),
    )


def run(pg, kb, **over):
    """The record as a slice at work writes it."""
    record = json.dumps({"status": "running", "waiting": False, **over})
    pg.execute(
        "UPDATE knowledge_bases SET last_reindex = last_reindex || %s::jsonb WHERE id = %s",
        (record, kb["id"]),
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
    assert state(world, filled)["locked"] is True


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
    assert (ended["job_id"], ended["status"], ended["locked"]) == (first, "completed", False)
    # Ended: the next one may start.
    assert post_rebuild(world, filled).status_code == 202


def test_323_other_knowledge_bases_rebuild_meanwhile(world, filled):
    rebuild(world, filled)
    other = create_kb(world, key="other")
    assert post_rebuild(world, other).status_code == 202
    assert state(world, other)["status"] == "queued"


def test_323_a_queued_rebuild_keeps_the_lock_while_its_message_lives(world, filled, pg):
    """R-323-0001 MAJOR-1: the ingest queue may hold it for hours behind other slices."""
    old = rebuild(world, filled)
    age(pg, filled, RUNNING + 60)
    assert post_rebuild(world, filled).status_code == 409
    assert state(world, filled)["locked"] is True
    age(pg, filled, WAITING + 1)  # arq has dropped its message
    assert state(world, filled)["locked"] is False
    new = rebuild(world, filled, full=False)
    assert new != old and state(world, filled)["job_id"] == new


def test_323_a_running_rebuild_keeps_the_lock_until_arq_has_stopped_it(world, filled, pg):
    """One document may convert for most of an hour without a write; past the job timeout and
    its margin arq has stopped the slice, so the worker is gone."""
    old = rebuild(world, filled)
    run(pg, filled)
    age(pg, filled, RUNNING - 30)
    assert post_rebuild(world, filled).status_code == 409
    age(pg, filled, RUNNING + 1)
    assert state(world, filled)["locked"] is False
    new = rebuild(world, filled, full=False)
    assert new != old and state(world, filled)["job_id"] == new


def test_323_a_rebuild_whose_next_slice_waits_keeps_the_lock(world, filled, work, pg, monkeypatch):
    monkeypatch.setattr(jobs, "SLICE_S", 0)
    rebuild(world, filled)
    work(filled, state(world, filled)["job_id"], redis=Redis())
    (record,) = pg.execute(
        "SELECT last_reindex FROM knowledge_bases WHERE id = %s", (filled["id"],)
    ).fetchone()  # `waiting` is the record's, not the API's
    assert (record["status"], record["waiting"]) == ("running", True)
    age(pg, filled, RUNNING + 60)
    assert post_rebuild(world, filled).status_code == 409
    assert state(world, filled)["locked"] is True


def test_323_an_overtaken_rebuild_stops_without_work(world, filled, work, pg, monkeypatch, caplog):
    """The job of an abandoned request that was overtaken does nothing when it starts; the newer
    one is the only one that works on the knowledge base. Its leaving is a warning that names
    both jobs (R-323-0001 MAJOR-1, ARCH-06)."""
    old = rebuild(world, filled)
    enqueued = datetime.now(UTC)
    age(pg, filled, WAITING + 1)
    new = rebuild(world, filled, full=False)
    touched, real = [], ingest._gold

    async def gold(document_id, **kwargs):
        touched.append(document_id)
        return await real(document_id, **kwargs)

    monkeypatch.setattr(ingest, "_gold", gold)
    with caplog.at_level(logging.WARNING, logger="ffcore.knowledge.worker"):
        done = work(filled, old, enqueued=enqueued - timedelta(seconds=1))
    assert done["status"] == "superseded" and touched == []
    assert (state(world, filled)["job_id"], state(world, filled)["status"]) == (new, "queued")
    (left,) = [r for r in caplog.records if r.getMessage().startswith("reindex_superseded")]
    assert left.levelno == logging.WARNING
    assert f"job={old}" in left.getMessage() and f"by={new}" in left.getMessage()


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


def test_323_a_rebuild_between_two_slices_is_cancelled_at_once(world, filled, work, monkeypatch):
    """Its rest waits in the queue: nobody works on it, so the cancel does not wait for it."""
    monkeypatch.setattr(jobs, "SLICE_S", 0)
    job, redis = rebuild(world, filled), Redis()
    work(filled, job, redis=redis)
    assert (state(world, filled)["status"], state(world, filled)["done"]) == ("running", 1)
    answer = cancel(world, filled).json()
    assert (answer["status"], answer["cancel_requested"]) == ("cancelled", False)
    assert answer["finished_at"] and answer["locked"] is False
    slice_id, (_, *args) = redis.jobs.pop(0)
    done = work(filled, slice_id, *args, redis=redis)
    assert done["status"] == "cancelled" and redis.jobs == []  # no further slice
    ended = state(world, filled)
    assert (ended["status"], ended["done"]) == ("cancelled", 1)


def test_323_a_cancel_during_a_slice_queues_no_further_slice(world, filled, work, monkeypatch):
    """Asked while the slice's last document is at work and no progress is written in between:
    the slice's end sees it and does not queue the rest (R-323-0001 MINOR-4)."""
    monkeypatch.setattr(jobs, "SLICE_S", 0)
    monkeypatch.setattr(reindex_status, "PROGRESS_S", 10**6)
    job, redis, answers, real = rebuild(world, filled), Redis(), [], ingest._gold

    async def gold(document_id, **kwargs):
        if not answers:
            answers.append(await asyncio.to_thread(cancel, world, filled))
        return await real(document_id, **kwargs)

    monkeypatch.setattr(ingest, "_gold", gold)
    done = work(filled, job, redis=redis)
    assert answers[0].json()["cancel_requested"] is True
    assert done["status"] == "cancelled" and redis.jobs == []
    ended = state(world, filled)
    assert (ended["status"], ended["done"]) == ("cancelled", 1)


def test_323_a_first_slice_run_again_after_a_cancel_does_no_work(
    world, filled, work, pg, monkeypatch
):
    """The worker shut down after the cancel was asked; arq runs the first slice again
    (R-323-0001 MINOR-3)."""
    job = rebuild(world, filled)
    run(pg, filled, cancel_requested=True)
    touched = []

    async def gold(document_id, **kwargs):
        touched.append(document_id)

    monkeypatch.setattr(ingest, "_gold", gold)
    done = work(filled, job)
    assert done["status"] == "cancelled" and touched == []
    assert state(world, filled)["status"] == "cancelled"


def test_323_a_rebuild_without_a_sign_of_life_is_cancelled_at_once(world, filled, work, pg):
    """Arq has stopped its slice: nobody would hear the request."""
    rebuild(world, filled)
    run(pg, filled)
    age(pg, filled, RUNNING + 1)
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


def test_323_cancel_needs_the_right_to_edit(world, filled, pg):
    rebuild(world, filled)
    assert cancel(world, filled, client="admin_read").status_code == 403
    assert cancel(world, filled, client="stranger").status_code == 404
    assert state(world, filled)["status"] == "queued"
    analyst = cancel(world, filled, client="analyst")
    assert analyst.status_code == 200
    # 10-5 r1: the counts cover documents the caller may not read (R-323-0001 MINOR-2).
    hidden = analyst.json()
    assert (hidden["documents"], hidden["done"], hidden["failed"]) == (None, None, None)
    # R-323-0001 MINOR-1: the cancel is audited, the refused one too.
    project = world["project"]
    assert len(audit_rows(pg, "cancel_reindex", "success", project=project)) == 1
    assert audit_rows(pg, "cancel_reindex", "denied", project=project)
