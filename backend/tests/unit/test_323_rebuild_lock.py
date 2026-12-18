"""FOLLOWUP-323 without a database: which rebuild record holds the lock of its knowledge base.

R-323-0001 MAJOR-1: the lock waits as long as a data source run does. A rebuild whose slice waits
in the ingest queue (`waiting`, or still `queued`) holds it for `WAITING_ABANDON_AFTER`; one at
work holds it until arq has stopped its slice for sure (`INGEST_JOB_TIMEOUT_S` and a margin).
"""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from ffcore.knowledge import jobs, reindex_status
from ffcore.sources import scheduler

NOW = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
RUNNING = reindex_status.RUNNING_ABANDON_AFTER.total_seconds()
WAITING = jobs.WAITING_ABANDON_AFTER.total_seconds()


def record(status, seconds_ago=0, **over):
    at = (NOW - timedelta(seconds=seconds_ago)).isoformat()
    return {"status": status, "updated_at": at, **over}


def running(seconds_ago):
    return record("running", seconds_ago)


@pytest.mark.parametrize(
    ("current", "holds"),
    [
        (None, False),
        (record("queued"), True),
        (record("running"), True),
        (record("running", RUNNING - 1), True),
        (record("running", RUNNING), False),
        (record("queued", RUNNING + 60), True),
        (record("queued", WAITING - 1), True),
        (record("queued", WAITING), False),
        (record("running", RUNNING + 60, waiting=True), True),
        (record("running", WAITING, waiting=True), False),
        (record("completed"), False),
        (record("failed"), False),
        (record("cancelled"), False),
    ],
)
def test_323_which_record_holds_the_lock(current, holds):
    assert reindex_status.holds_lock(current, NOW) is holds


# R-323-0001's three red tests, with the right claim.


def test_r323_next_slice_waits_behind_two_other_slices():
    """The rest of a rebuild waits at the end of the ingest queue behind two other slices."""
    waits = record("running", 2 * (jobs.SLICE_S + 60), waiting=True)
    assert reindex_status.holds_lock(waits, NOW)


def test_r323_one_long_document():
    """One document converts for 15 minutes: no write in between, the slice is still at work."""
    assert reindex_status.holds_lock(running(15 * 60), NOW)


def test_r323_same_patience_as_a_data_source_run():
    """At work: until arq has stopped the slice for sure. Waiting: as long as a data source run's
    slice may wait in the same queue (the same constant)."""
    assert reindex_status.RUNNING_ABANDON_AFTER > timedelta(seconds=jobs.INGEST_JOB_TIMEOUT_S)
    assert reindex_status.WAITING_ABANDON_AFTER is jobs.WAITING_ABANDON_AFTER


def test_r323_r2_the_waiting_limit_belongs_to_the_queue():
    """R-323-0002 NIT-1: the life of a message in the ingest queue is the queue's own constant;
    the data source scheduler takes it from there, the knowledge layer does not import it."""
    assert scheduler.WAITING_ABANDON_AFTER is jobs.WAITING_ABANDON_AFTER
    assert "ffcore.sources" not in open(reindex_status.__file__, encoding="utf-8").read()


def test_r323_r2_shutdown_marks_the_slice_waiting(monkeypatch):
    """R-323-0002 MINOR-1: a worker that shuts down puts the slice back in the queue; the record
    says so, and the lock is kept as long as for any waiting slice."""
    written = []

    async def write(self, **changes):
        written.append(changes)

    monkeypatch.setattr(reindex_status.Tracker, "write", write)
    tracker = reindex_status.Tracker(uuid.uuid4(), "job-1")
    asyncio.run(tracker.stopped(asyncio.CancelledError()))  # shutdown, long before the timeout
    assert written and written[-1].get("waiting") is True
    assert "status" not in written[-1]  # still running: arq runs the job again


def test_r323_r2_a_shutdown_that_cannot_be_written_is_logged(monkeypatch, caplog):
    async def write(self, **changes):
        raise OSError("database gone")

    monkeypatch.setattr(reindex_status.Tracker, "write", write)
    tracker = reindex_status.Tracker(uuid.uuid4(), "job-1")
    asyncio.run(tracker.stopped(asyncio.CancelledError()))
    assert "reindex_status_not_written" in caplog.text
