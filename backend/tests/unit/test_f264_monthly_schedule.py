"""FOLLOWUP-264: a monthly schedule, `{"kind": "monthly", "day": 1-28, "at": "HH:MM"}` (UTC).

Days 29-31 are not offered (not every month has them); a day outside 1-28 is the coded
`schedule_invalid` refusal. The last slot is this month's (day, at) if it has passed, otherwise
last month's, across the year boundary too.
"""

from datetime import UTC, datetime

import pytest

from ffcore.sources import schedule


def ts(year, month, day, hour=0, minute=0):
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


def test_f264_monthly_is_a_kind():
    assert "monthly" in schedule.KINDS
    monthly = schedule.Schedule(kind="monthly", day=28, at="3:05")
    assert (monthly.kind, monthly.day, monthly.at) == ("monthly", 28, "03:05")
    assert schedule.Schedule.model_validate({"kind": "monthly", "day": 1, "at": "00:00"}).day == 1


@pytest.mark.parametrize(
    ("bad", "message"),
    [
        ({"kind": "monthly", "day": 0, "at": "02:00"}, "day must be 1-28"),
        ({"kind": "monthly", "day": 29, "at": "02:00"}, "day must be 1-28"),
        ({"kind": "monthly", "day": -1, "at": "02:00"}, "day must be 1-28"),
        ({"kind": "monthly", "at": "02:00"}, "monthly takes ['at', 'day'], got ['at']"),
        ({"kind": "monthly", "day": 5}, "monthly takes ['at', 'day'], got ['day']"),
        ({"kind": "monthly", "day": 5, "at": "02:00", "weekday": 1}, "monthly takes"),
        ({"kind": "weekly", "weekday": 1, "day": 5, "at": "02:00"}, "weekly takes"),
        ({"kind": "daily", "day": 5, "at": "02:00"}, "daily takes"),
        ({"kind": "hourly", "minute": 5, "day": 5}, "hourly takes"),
        ({"kind": "manual", "day": 5}, "manual takes"),
    ],
)
def test_f264_monthly_refusals_are_coded(bad, message):
    with pytest.raises(ValueError) as caught:
        schedule.Schedule.model_validate(bad)
    causes = [e["ctx"]["error"] for e in caught.value.errors() if "error" in e.get("ctx", {})]
    assert causes and isinstance(causes[0], schedule.ScheduleInvalid), caught.value
    assert causes[0].code == "schedule_invalid"
    assert causes[0].message.startswith(message), causes[0].message


def test_f264_monthly_last_slot():
    monthly = schedule.Schedule(kind="monthly", day=15, at="02:30")
    # This month's slot has passed: it is the last slot (exactly on it counts).
    assert schedule.last_slot(monthly, ts(2026, 11, 20, 9)) == ts(2026, 11, 15, 2, 30)
    assert schedule.last_slot(monthly, ts(2026, 11, 15, 2, 30)) == ts(2026, 11, 15, 2, 30)
    # This month's slot is still ahead: last month's, same day.
    assert schedule.last_slot(monthly, ts(2026, 11, 15, 2, 29)) == ts(2026, 10, 15, 2, 30)
    assert schedule.last_slot(monthly, ts(2026, 3, 1)) == ts(2026, 2, 15, 2, 30)
    # January before its slot: December of the year before.
    assert schedule.last_slot(monthly, ts(2027, 1, 10, 12)) == ts(2026, 12, 15, 2, 30)
    # Day 28 exists in February, also in a common year.
    feb = schedule.Schedule(kind="monthly", day=28, at="23:00")
    assert schedule.last_slot(feb, ts(2027, 3, 28, 22)) == ts(2027, 2, 28, 23)
    assert schedule.last_slot(feb, ts(2027, 3, 31, 23, 59)) == ts(2027, 3, 28, 23)


def test_f264_monthly_due():
    monthly = schedule.Schedule(kind="monthly", day=1, at="02:00")
    assert schedule.due(monthly, ts(2026, 11, 20), ts(2026, 12, 1, 2))  # the slot passed
    assert not schedule.due(monthly, ts(2026, 12, 1, 2, 1), ts(2026, 12, 20))  # already ran
    assert not schedule.due(monthly, ts(2026, 11, 20), ts(2026, 12, 1, 1, 59))  # slot ahead
    # Across the year: the December slot passed after a November run; a January run is not due
    # again until the January slot.
    assert schedule.due(monthly, ts(2026, 11, 5), ts(2027, 1, 1, 1))
    assert not schedule.due(monthly, ts(2026, 12, 1, 3), ts(2027, 1, 1, 1))
    assert schedule.due(monthly, ts(2026, 12, 1, 3), ts(2027, 1, 1, 2))
    # Missed months run once; a never-synced source is not scheduled.
    assert schedule.due(monthly, ts(2026, 6, 1, 3), ts(2026, 12, 20))
    assert not schedule.due(monthly, None, ts(2026, 12, 20))
