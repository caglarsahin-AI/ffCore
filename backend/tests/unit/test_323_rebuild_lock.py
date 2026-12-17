"""FOLLOWUP-323 without a database: which rebuild record holds the lock of its knowledge base.

R-323-0001 MAJOR-1: the lock waits as long as a data source run does. A rebuild whose slice waits
in the ingest queue (`waiting`, or still `queued`) holds it for `WAITING_ABANDON_AFTER`; one at
work holds it until arq has stopped its slice for sure (`INGEST_JOB_TIMEOUT_S` and a margin).
"""

from datetime import UTC, datetime, timedelta

import pytest

from ffcore.knowledge import jobs, reindex_status
from ffcore.sources import scheduler

NOW = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
RUNNING = reindex_status.RUNNING_ABANDON_AFTER.total_seconds()
WAITING = scheduler.WAITING_ABANDON_AFTER.total_seconds()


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
    assert reindex_status.WAITING_ABANDON_AFTER is scheduler.WAITING_ABANDON_AFTER
