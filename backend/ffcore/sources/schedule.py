"""When a source syncs on its own (K-16-0002 S2-A: fixed choices, no cron string).

`schedule` is one of:
- `{"kind": "manual"}`: only "Sync now", the CLI or the API (the default);
- `{"kind": "minutes", "every": 5 | 10 | 15 | 30}` (16-5; aligned to the UTC hour: `every` 15 is
  :00, :15, :30, :45);
- `{"kind": "hourly", "minute": 0-59}`;
- `{"kind": "daily", "at": "HH:MM"}`;
- `{"kind": "weekly", "weekday": 0-6 (Monday 0), "at": "HH:MM"}`;
- `{"kind": "monthly", "day": 1-28, "at": "HH:MM"}` (FOLLOWUP-264; 29-31 are not offered because
  not every month has them).
Times are UTC (the screen says so). A scheduled run is a raw delta run, then silver and gold for
what changed; a full run (and so a safe delete) is always started explicitly. The sync worker's
minute tick asks `due()` for every active source; a source whose slot passed while the worker was
down runs once at the next tick, never once per missed slot. A source that has never synced is
not scheduled: its first (full) run is started by a person (plan/16: the first full sync runs
uninterrupted before users see the source), so a new source does not start pulling at once.
"""

from datetime import datetime, timedelta
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

KINDS = ("manual", "minutes", "hourly", "daily", "weekly", "monthly")
Every = Literal[5, 10, 15, 30]


class ScheduleInvalid(ValueError):
    """A coded schedule refusal: the API answers `422 schedule_invalid` with the field
    (`core/errors._coded`), not the generic `validation_error` (16-3-2 r2, R-16-0029 MINOR-2)."""

    code = "schedule_invalid"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def _out_of_range(value, top: int, bottom: int = 0) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and not bottom <= value <= top


class Schedule(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: str = "manual"
    minute: int | None = Field(default=None, ge=0, le=59)
    at: str | None = None
    weekday: int | None = Field(default=None, ge=0, le=6)
    day: int | None = Field(default=None, ge=1, le=28)
    every: Every | None = None

    @field_validator("kind")
    @classmethod
    def _kind(cls, value: str) -> str:
        if value not in KINDS:
            raise ScheduleInvalid(f"kind must be one of {', '.join(KINDS)}")
        return value

    # Before the `ge`/`le` bounds (kept for the OpenAPI schema): an out-of-range number is the
    # coded refusal, not the generic bound error; a non-number still fails the type check.
    @field_validator("minute", mode="before")
    @classmethod
    def _minute(cls, value):
        if _out_of_range(value, 59):
            raise ScheduleInvalid("minute must be 0-59")
        return value

    @field_validator("weekday", mode="before")
    @classmethod
    def _weekday(cls, value):
        if _out_of_range(value, 6):
            raise ScheduleInvalid("weekday must be 0-6 (Monday 0)")
        return value

    @field_validator("day", mode="before")
    @classmethod
    def _day(cls, value):
        if _out_of_range(value, 28, bottom=1):
            raise ScheduleInvalid("day must be 1-28")
        return value

    @field_validator("every", mode="before")
    @classmethod
    def _every(cls, value):
        if value is not None and (type(value) is not int or value not in get_args(Every)):
            raise ScheduleInvalid("every must be 5, 10, 15 or 30")
        return value

    @field_validator("at")
    @classmethod
    def _at(cls, value: str | None) -> str | None:
        if value is None:
            return value
        hour, sep, minute = value.partition(":")
        if (
            not sep
            or not (hour.isdigit() and minute.isdigit())
            or len(minute) != 2
            or not (0 <= int(hour) <= 23 and 0 <= int(minute) <= 59)
        ):
            raise ScheduleInvalid("at must be HH:MM (UTC)")
        return f"{int(hour):02d}:{minute}"

    @model_validator(mode="after")
    def _fields(self) -> "Schedule":
        needs = {
            "manual": set(),
            "minutes": {"every"},
            "hourly": {"minute"},
            "daily": {"at"},
            "weekly": {"at", "weekday"},
            "monthly": {"at", "day"},
        }[self.kind]
        given = {
            name
            for name in ("minute", "at", "weekday", "day", "every")
            if getattr(self, name) is not None
        }
        if given != needs:
            raise ScheduleInvalid(
                f"{self.kind} takes {sorted(needs) or 'no fields'}, got {sorted(given) or 'none'}"
            )
        return self


def last_slot(schedule: Schedule, now: datetime) -> datetime | None:
    """The latest slot at or before `now` (UTC), or None for manual."""
    if schedule.kind == "manual":
        return None
    if schedule.kind == "minutes":
        return now.replace(minute=now.minute - now.minute % schedule.every, second=0, microsecond=0)
    if schedule.kind == "hourly":
        slot = now.replace(minute=schedule.minute, second=0, microsecond=0)
        return slot if slot <= now else slot - timedelta(hours=1)
    hour, minute = (int(x) for x in schedule.at.split(":"))
    slot = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if schedule.kind == "daily":
        return slot if slot <= now else slot - timedelta(days=1)
    if schedule.kind == "monthly":
        # Day 28 at most: the same day exists in last month too.
        slot = slot.replace(day=schedule.day)
        if slot <= now:
            return slot
        if slot.month == 1:
            return slot.replace(year=slot.year - 1, month=12)
        return slot.replace(month=slot.month - 1)
    slot -= timedelta(days=(slot.weekday() - schedule.weekday) % 7)
    return slot if slot <= now else slot - timedelta(days=7)


def due(schedule: Schedule, last_started: datetime | None, now: datetime) -> bool:
    """A scheduled run is due when the latest slot passed after the last run started."""
    slot = last_slot(schedule, now)
    if slot is None:
        return False
    return last_started is not None and last_started < slot
