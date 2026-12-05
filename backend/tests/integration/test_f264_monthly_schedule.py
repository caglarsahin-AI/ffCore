"""FOLLOWUP-264: a monthly schedule over the API. A valid one is stored and read back on create
and on change; a bad one is `422 schedule_invalid` with the field first, like the other kinds."""

import pytest

from tests.integration import sources_support
from tests.integration.sources_support import create_fs_source, sources_url

src_world = sources_support.src_world

MONTHLY = {"kind": "monthly", "day": 28, "at": "03:15"}

INVALID = [
    ({"kind": "monthly", "day": 0, "at": "02:00"}, "schedule.day: day must be 1-28"),
    ({"kind": "monthly", "day": 29, "at": "02:00"}, "schedule.day: day must be 1-28"),
    ({"kind": "monthly", "at": "02:00"}, "schedule: monthly takes"),
    ({"kind": "monthly", "day": 5}, "schedule: monthly takes"),
    ({"kind": "weekly", "weekday": 1, "day": 5, "at": "02:00"}, "schedule: weekly takes"),
]


def test_f264_monthly_schedule_round_trip(src_world):
    w = src_world
    created = create_fs_source(w, key="aylik", schedule=MONTHLY)
    stored = {k: v for k, v in created["schedule"].items() if v is not None}
    assert stored == MONTHLY
    read = w["admin"].get(sources_url(w, f"/{created['id']}"))
    assert read.status_code == 200 and read.json()["schedule"]["day"] == 28
    changed = w["admin"].patch(
        sources_url(w, f"/{created['id']}"),
        json={"schedule": {"kind": "monthly", "day": 1, "at": "00:00"}},
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["schedule"]["day"] == 1
    assert changed.json()["schedule"]["kind"] == "monthly"
    weekly = w["admin"].patch(
        sources_url(w, f"/{created['id']}"),
        json={"schedule": {"kind": "weekly", "weekday": 2, "at": "04:00"}},
    )
    assert weekly.status_code == 200, weekly.text
    assert weekly.json()["schedule"].get("day") is None


@pytest.mark.parametrize(("schedule", "starts"), INVALID)
def test_f264_invalid_monthly_is_coded_on_create_and_change(src_world, schedule, starts):
    w = src_world
    body = {
        "key": "aylik",
        "name": "aylik",
        "kb_id": w["kb"],
        "kind": "fs",
        "config": {"root": "paylasim"},
        "schedule": schedule,
    }
    created = w["super"].post(sources_url(w), json=body)
    assert created.status_code == 422, created.text
    error = created.json()["error"]
    assert error["code"] == "schedule_invalid", error
    assert error["message"].startswith(starts), error
    source = create_fs_source(w, key="aylik-ok", schedule={"kind": "manual"})
    changed = w["admin"].patch(sources_url(w, f"/{source['id']}"), json={"schedule": schedule})
    assert changed.status_code == 422, changed.text
    assert changed.json()["error"]["code"] == "schedule_invalid", changed.text
    assert changed.json()["error"]["message"].startswith(starts), changed.text
