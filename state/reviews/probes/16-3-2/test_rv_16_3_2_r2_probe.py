"""Reviewer probe 16-3-2 r2 (not on the branch); copied into backend/tests/integration/.

A2 schedule edges r2's `mode="before"` range check does not see: a number given as a string or
   a float (pydantic lax mode turns it into an int, then the kept `ge`/`le` bound answers), a
   negative minute, an out-of-range weekday, a bool. Which code and message does the API answer?
A3 the field prefix the console reads (`schedule.at:` / `schedule.minute:`) on PATCH by admin.
"""

import pytest

from tests.integration import sources_support
from tests.integration.sources_support import create_fs_source, sources_url

src_world = sources_support.src_world

EDGES = [
    {"kind": "hourly", "minute": "75"},
    {"kind": "hourly", "minute": 75.0},
    {"kind": "hourly", "minute": -1},
    {"kind": "hourly", "minute": True},
    {"kind": "hourly", "minute": "x"},
    {"kind": "weekly", "weekday": 7, "at": "02:00"},
    {"kind": "weekly", "weekday": "9", "at": "02:00"},
    {"kind": "weekly", "at": "02:00"},
    {"kind": "daily", "at": "02:60"},
    {"kind": "daily", "at": "-1:00"},
    {"kind": "daily", "at": 200},
    {"kind": "hourly", "minute": 5, "extra": 1},
]


@pytest.mark.parametrize("schedule", EDGES)
def test_rv_a2_schedule_edges(src_world, schedule):
    w = src_world
    body = {
        "key": "rv-sched2",
        "name": "rv-sched2",
        "kb_id": w["kb"],
        "kind": "fs",
        "config": {"root": "paylasim"},
        "schedule": schedule,
    }
    created = w["super"].post(sources_url(w), json=body)
    error = created.json().get("error", {})
    print(f"RV A2 POST {schedule} -> {created.status_code} {error.get('code')} | {error.get('message', '')[:160]}")
    source = create_fs_source(w, key="rv-sched2-ok", schedule={"kind": "manual"})
    changed = w["admin"].patch(sources_url(w, f"/{source['id']}"), json={"schedule": schedule})
    error = changed.json().get("error", {})
    print(f"RV A3 PATCH {schedule} -> {changed.status_code} {error.get('code')} | {error.get('message', '')[:160]}")
    assert created.status_code == 422
    assert changed.status_code == 422
