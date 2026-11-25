"""16-3-2 r2 (R-16-0029 MINOR-2 A, K-16-0066): an invalid schedule is `422 schedule_invalid` on
create and on change, with the schedule field in the message, never the generic
`validation_error` (the console puts the error under that field)."""

import pytest

from tests.integration import sources_support
from tests.integration.sources_support import create_fs_source, sources_url

src_world = sources_support.src_world

# The reviewer's six (probe A), with the field each one is about.
INVALID = [
    ({"kind": "daily", "at": "25:00"}, "schedule.at"),
    ({"kind": "daily", "at": "2am"}, "schedule.at"),
    ({"kind": "yearly"}, "schedule.kind"),
    ({"kind": "hourly"}, "schedule"),
    ({"kind": "hourly", "minute": 75}, "schedule.minute"),
    ({"kind": "daily", "at": "02:00", "weekday": 1}, "schedule"),
]


@pytest.mark.parametrize(("schedule", "where"), INVALID)
def test_16_3_2_r2_invalid_schedule_is_coded_on_create_and_change(src_world, schedule, where):
    w = src_world
    body = {
        "key": "takvim",
        "name": "takvim",
        "kb_id": w["kb"],
        "kind": "fs",
        "config": {"root": "paylasim"},
        "schedule": schedule,
    }
    created = w["super"].post(sources_url(w), json=body)
    assert created.status_code == 422, created.text
    error = created.json()["error"]
    assert error["code"] == "schedule_invalid", error
    assert error["message"].startswith(f"{where}: "), error
    source = create_fs_source(w, key="takvim-ok", schedule={"kind": "manual"})
    changed = w["admin"].patch(sources_url(w, f"/{source['id']}"), json={"schedule": schedule})
    assert changed.status_code == 422, changed.text
    assert changed.json()["error"]["code"] == "schedule_invalid", changed.text
    assert changed.json()["error"]["message"].startswith(f"{where}: "), changed.text
