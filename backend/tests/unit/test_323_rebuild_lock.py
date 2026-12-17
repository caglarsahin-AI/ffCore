"""FOLLOWUP-323 without a database: which rebuild record holds the lock of its knowledge base,
and the console measures "no sign of life" the same way."""

import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from ffcore.knowledge import reindex_status

NOW = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
KNOWLEDGE_TS = Path(__file__).resolve().parents[3] / "frontend" / "lib" / "knowledge.ts"


def record(status, seconds_ago=0):
    return {"status": status, "updated_at": (NOW - timedelta(seconds=seconds_ago)).isoformat()}


@pytest.mark.parametrize(
    ("current", "holds"),
    [
        (None, False),
        (record("queued"), True),
        (record("running"), True),
        (record("running", reindex_status.STALE_S - 1), True),
        (record("running", reindex_status.STALE_S), False),
        (record("queued", reindex_status.STALE_S + 60), False),
        (record("completed"), False),
        (record("failed"), False),
        (record("cancelled"), False),
    ],
)
def test_323_which_record_holds_the_lock(current, holds):
    assert reindex_status.holds_lock(current, NOW) is holds


def test_323_the_console_uses_the_same_measure():
    """`reindexStale` (frontend/lib/knowledge.ts) and the API agree on a stale record: the
    button opens when the API would take the request."""
    found = re.search(r"REINDEX_STALE_MS = (\d+) \* 60_000;", KNOWLEDGE_TS.read_text("utf-8"))
    assert found is not None
    assert int(found.group(1)) * 60 == reindex_status.STALE_S
