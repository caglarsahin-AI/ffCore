"""16-5: a schedule every few minutes, `{"kind": "minutes", "every": 5 | 10 | 15 | 30}`.

Slots are aligned to the UTC hour (`every` 15: :00, :15, :30, :45). Any other value, a missing or
an extra field is the coded `schedule_invalid` refusal; the other kinds are unchanged.
"""

from datetime import UTC, datetime

import pytest

from ffcore.sources import schedule


def ts(day, hour=0, minute=0, second=0, *, month=12, year=2026):
    return datetime(year, month, day, hour, minute, second, tzinfo=UTC)


def minutes(every):
    return schedule.Schedule(kind="minutes", every=every)


@pytest.mark.parametrize("every", [5, 10, 15, 30])
def test_16_5_minutes_is_a_kind(every):
    assert "minutes" in schedule.KINDS
    parsed = schedule.Schedule.model_validate({"kind": "minutes", "every": every})
    assert parsed.model_dump(exclude_none=True) == {"kind": "minutes", "every": every}


VALUES = "every must be 5, 10, 15 or 30"


@pytest.mark.parametrize(
    ("bad", "message"),
    [
        *[({"kind": "minutes", "every": v}, VALUES) for v in (0, 1, 4, 7, 20, 45, 60, -5)],
        *[({"kind": "minutes", "every": v}, VALUES) for v in ("15", "x", 5.0, 7.5, True, [5])],
        ({"kind": "minutes"}, "minutes takes ['every'], got none"),
        ({"kind": "minutes", "every": None}, "minutes takes ['every'], got none"),
        ({"kind": "minutes", "every": 5, "minute": 0}, "minutes takes ['every'], got"),
        ({"kind": "minutes", "every": 5, "at": "02:00"}, "minutes takes ['every'], got"),
        ({"kind": "minutes", "every": 5, "weekday": 1}, "minutes takes ['every'], got"),
        ({"kind": "minutes", "every": 5, "day": 1}, "minutes takes ['every'], got"),
        ({"kind": "manual", "every": 5}, "manual takes"),
        ({"kind": "hourly", "minute": 5, "every": 5}, "hourly takes ['minute'], got"),
        ({"kind": "daily", "at": "02:00", "every": 5}, "daily takes"),
        ({"kind": "weekly", "weekday": 1, "at": "02:00", "every": 5}, "weekly takes"),
        ({"kind": "monthly", "day": 1, "at": "02:00", "every": 5}, "monthly takes"),
    ],
)
def test_16_5_refusals_are_coded(bad, message):
    with pytest.raises(ValueError) as caught:
        schedule.Schedule.model_validate(bad)
    causes = [e["ctx"]["error"] for e in caught.value.errors() if "error" in e.get("ctx", {})]
    assert causes and isinstance(causes[0], schedule.ScheduleInvalid), caught.value
    assert causes[0].code == "schedule_invalid"
    assert causes[0].message.startswith(message), causes[0].message


@pytest.mark.parametrize(
    ("every", "now", "slot"),
    [
        (5, ts(14, 10, 4, 59), ts(14, 10, 0)),
        (5, ts(14, 10, 5), ts(14, 10, 5)),  # exactly on the slot counts
        (5, ts(14, 10, 59, 59), ts(14, 10, 55)),
        (10, ts(14, 10, 29), ts(14, 10, 20)),
        (15, ts(14, 10, 14, 59), ts(14, 10, 0)),
        (15, ts(14, 10, 15), ts(14, 10, 15)),
        (15, ts(14, 10, 44), ts(14, 10, 30)),
        (15, ts(14, 10, 45, 1), ts(14, 10, 45)),
        (30, ts(14, 10, 29, 59), ts(14, 10, 0)),
        (30, ts(14, 10, 31), ts(14, 10, 30)),
        (30, ts(14, 0, 0), ts(14, 0, 0)),  # midnight is a slot of the new day
        (5, ts(1, 0, 2, month=1, year=2027), ts(1, 0, 0, month=1, year=2027)),
    ],
)
def test_16_5_slots_are_aligned_to_the_utc_hour(every, now, slot):
    assert schedule.last_slot(minutes(every), now) == slot


def test_16_5_due_once_per_slot():
    every5 = minutes(5)
    assert schedule.due(every5, ts(14, 10, 0, 15), ts(14, 10, 5, 15))
    assert not schedule.due(every5, ts(14, 10, 0, 15), ts(14, 10, 4, 59))  # the slot is ahead
    assert not schedule.due(every5, ts(14, 10, 5, 16), ts(14, 10, 9, 15))  # already ran
    # Over the hour and over the day.
    assert not schedule.due(every5, ts(14, 10, 55, 16), ts(14, 10, 59, 15))
    assert schedule.due(every5, ts(14, 10, 55, 16), ts(14, 11, 0, 15))
    assert schedule.due(every5, ts(14, 23, 55, 16), ts(15, 0, 0, 15))
    assert schedule.due(minutes(30), ts(31, 23, 30, 5), ts(1, 0, 0, month=1, year=2027))
    # Slots missed while the worker was down: due, and not again once that one run started.
    assert schedule.due(every5, ts(14, 7, 0), ts(14, 10, 3))
    assert not schedule.due(every5, ts(14, 10, 3), ts(14, 10, 4))
    # A source that has never synced is not scheduled.
    assert not schedule.due(every5, None, ts(14, 10, 5))


def test_16_5_other_kinds_keep_their_slots():
    now = ts(14, 10, 20)  # a Monday
    expected = {
        "manual": ({}, None),
        "hourly": ({"minute": 30}, ts(14, 9, 30)),
        "daily": ({"at": "02:00"}, ts(14, 2)),
        "weekly": ({"weekday": 0, "at": "11:00"}, ts(7, 11)),
        "monthly": ({"day": 15, "at": "02:00"}, ts(15, 2, month=11)),
    }
    assert set(schedule.KINDS) == {*expected, "minutes"}
    for kind, (fields, slot) in expected.items():
        assert schedule.last_slot(schedule.Schedule(kind=kind, **fields), now) == slot, kind
