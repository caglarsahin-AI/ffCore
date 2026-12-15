"""16-5: a schedule every few minutes, and a refused sign-in stops the schedule.

The tick runs on an injected clock in the past (`at`), so other sources of the shared database,
whose runs started on the real clock, are not due in it. Sources other tests left on this clock can
be: a test looks only at its own source's runs and log line. `stamp` moves a source's finished runs
to that clock. A refused sign-in is the engine's own failure path: the driver cannot be built, or
its count fails, with `source_auth_failed`.
"""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

import pytest

from ffcore.sources import engine, scheduler
from ffcore.sources.base import SourceError
from tests.integration import sources_support
from tests.integration.sources_support import (
    RecordingQueue,
    create_fs_source,
    drain,
    runs,
    sources_url,
    sync,
    write_tree,
)

src_world = sources_support.src_world

EVERY_5 = {"kind": "minutes", "every": 5}
# A Friday, more than 31 days before these tests were written; the tick runs at second 15.
T0 = datetime(2026, 10, 16, 10, 0, 15, tzinfo=UTC)

INVALID = [
    ({"kind": "minutes", "every": 7}, "schedule.every: every must be 5, 10, 15 or 30"),
    ({"kind": "minutes", "every": "15"}, "schedule.every: every must be 5, 10, 15 or 30"),
    ({"kind": "minutes"}, "schedule: minutes takes"),
    ({"kind": "minutes", "every": 5, "minute": 0}, "schedule: minutes takes"),
    ({"kind": "hourly", "minute": 0, "every": 5}, "schedule: hourly takes"),
]


def at(minutes=0, **more):
    return T0 + timedelta(minutes=minutes, **more)


def tick(w, now):
    queue = RecordingQueue()
    result = asyncio.run(scheduler.tick(now=now, settings=w["settings"], sync_queue=queue))
    return result, queue


def started(w, source, now):
    """The runs this tick opened for `source`, put on the sync queue for `drain`."""
    _, queue = tick(w, now)
    mine = {r["id"] for r in runs(w, source["id"])}
    jobs = [job for job in queue.jobs if job[1] in mine]
    w["sync_queue"].jobs.extend(jobs)
    return jobs


def stamp(pg, source, when):
    """The source's runs that started on the real clock started at `when`, in the same order."""
    rows = pg.execute(
        "SELECT id FROM sync_runs WHERE data_source_id = %s AND started_at > %s"
        " ORDER BY started_at",
        (source["id"], at(days=10)),
    ).fetchall()
    for n, (run_id,) in enumerate(rows):
        pg.execute(
            "UPDATE sync_runs SET started_at = %s WHERE id = %s",
            (when + timedelta(milliseconds=n), run_id),
        )


def synced_source(w, pg, schedule=EVERY_5, key="paylasim"):
    """A source whose first full run a person started at T0."""
    write_tree(w["root"], {"a.md": "# A\n\nmetin"})
    source = create_fs_source(w, key=key, schedule=schedule)
    sync(w, source["id"])
    drain(w)
    stamp(pg, source, at())
    return source


def read(w, source):
    response = w["admin"].get(sources_url(w, f"/{source['id']}"))
    assert response.status_code == 200, response.text
    return response.json()


def refusing(monkeypatch, code):
    def make_driver(source, settings, http=None):
        raise SourceError(code, "the source refused the request")

    monkeypatch.setattr(engine, "make_driver", make_driver)


def stopped_source(w, pg, monkeypatch, schedule=EVERY_5, when=None):
    """A synced source whose scheduled run at `when` was refused at sign-in."""
    when = when or at(5)
    source = synced_source(w, pg, schedule)
    with monkeypatch.context() as patched:
        refusing(patched, "source_auth_failed")
        assert len(started(w, source, when)) == 1
        assert drain(w) == [{"status": "failed", "error": "source_auth_failed"}]
    stamp(pg, source, when)
    return source


def test_16_5_schedule_round_trip(src_world):
    w = src_world
    created = create_fs_source(w, key="dakika", schedule={"kind": "minutes", "every": 15})
    stored = {k: v for k, v in created["schedule"].items() if v is not None}
    assert stored == {"kind": "minutes", "every": 15}
    changed = w["admin"].patch(sources_url(w, f"/{created['id']}"), json={"schedule": EVERY_5})
    assert changed.status_code == 200, changed.text
    assert read(w, created)["schedule"]["every"] == 5
    daily = w["admin"].patch(
        sources_url(w, f"/{created['id']}"), json={"schedule": {"kind": "daily", "at": "02:00"}}
    )
    assert daily.status_code == 200 and daily.json()["schedule"].get("every") is None


@pytest.mark.parametrize(("schedule", "starts"), INVALID)
def test_16_5_invalid_is_coded_on_create_and_change(src_world, schedule, starts):
    w = src_world
    body = {
        "key": "dakika",
        "name": "dakika",
        "kb_id": w["kb"],
        "kind": "fs",
        "config": {"root": "paylasim"},
        "schedule": schedule,
    }
    source = create_fs_source(w, key="dakika-ok", schedule={"kind": "manual"})
    for response in (
        w["super"].post(sources_url(w), json=body),
        w["admin"].patch(sources_url(w, f"/{source['id']}"), json={"schedule": schedule}),
    ):
        assert response.status_code == 422, response.text
        error = response.json()["error"]
        assert error["code"] == "schedule_invalid", error
        assert error["message"].startswith(starts), error


def test_16_5_tick_opens_one_run_per_slot(src_world, pg):
    w = src_world
    source = synced_source(w, pg)
    never = create_fs_source(w, key="hic", schedule=EVERY_5)
    assert started(w, source, at(4)) == []  # 10:04, the next slot is 10:05
    assert len(started(w, source, at(5))) == 1
    # The run is queued, then running: no second one, not even at the next slots.
    assert started(w, source, at(6)) == []
    pg.execute(
        "UPDATE sync_runs SET status = 'running', started_at = %s"
        " WHERE data_source_id = %s AND status = 'queued'",
        (at(5), source["id"]),
    )
    assert started(w, source, at(10)) == []
    pg.execute(
        "UPDATE sync_runs SET status = 'queued', started_at = NULL"
        " WHERE data_source_id = %s AND status = 'running'",
        (source["id"],),
    )
    (raw,) = drain(w)
    assert raw["status"] == "completed"
    stamp(pg, source, at(5))
    assert started(w, source, at(9)) == []
    # Slots missed while the worker was down (10:10 ... 12:00): one run.
    assert len(started(w, source, at(120))) == 1
    drain(w)
    stamp(pg, source, at(120))
    assert started(w, source, at(121)) == []
    scheduled = [r for r in runs(w, source["id"]) if r["trigger"] == "schedule"]
    assert [(r["layer"], r["mode"]) for r in scheduled] == [("raw", "delta")] * 2
    assert runs(w, never["id"]) == []  # never synced: its first run is a person's


@pytest.mark.parametrize(
    ("schedule", "slot", "next_slot"),
    [
        (EVERY_5, at(5), timedelta(minutes=5)),
        ({"kind": "hourly", "minute": 30}, at(30), timedelta(hours=1)),
        ({"kind": "daily", "at": "02:00"}, at(16 * 60), timedelta(days=1)),
        ({"kind": "weekly", "weekday": 5, "at": "02:00"}, at(16 * 60), timedelta(days=7)),
        ({"kind": "monthly", "day": 17, "at": "02:00"}, at(16 * 60), timedelta(days=31)),
    ],
    ids=lambda v: v["kind"] if isinstance(v, dict) else "",
)
def test_16_5_refused_sign_in_stops_every_schedule(
    src_world, pg, monkeypatch, caplog, schedule, slot, next_slot
):
    w = src_world
    source = stopped_source(w, pg, monkeypatch, schedule, slot)
    count = len(runs(w, source["id"]))
    caplog.set_level(logging.WARNING, logger=scheduler.log.name)
    # The state is the run rows' alone: each tick reads it again, whatever worker runs it.
    for later in (timedelta(hours=1), timedelta(days=1), timedelta(days=7), timedelta(days=31)):
        caplog.clear()
        result, _ = tick(w, slot + later)
        assert len(runs(w, source["id"])) == count  # no run, queued or not
        # The tick reports the stop when it would have started a run: from the next slot on.
        due = later >= next_slot
        assert (source["id"] in result["stopped"]) is due
        lines = [r.getMessage() for r in caplog.records if "source_schedule_stopped" in r.msg]
        mine = [line for line in lines if source["id"] in line]
        assert len(mine) == due and all("source_auth_failed" in line for line in mine)
        # The screen says it all the time.
        assert read(w, source)["schedule_stopped"] == "source_auth_failed"
    listed = w["admin"].get(sources_url(w)).json()["data"]
    assert [s["schedule_stopped"] for s in listed] == ["source_auth_failed"]


def test_16_5_only_a_completed_raw_run_by_a_person_ends_the_stop(src_world, pg, monkeypatch):
    w = src_world
    source = stopped_source(w, pg, monkeypatch)
    url = sources_url(w, f"/{source['id']}")

    def still_stopped(minute):
        stamp(pg, source, at(minute))
        assert started(w, source, at(minute + 5)) == []
        assert read(w, source)["schedule_stopped"] == "source_auth_failed"

    # Silver and gold never ask the source: they say nothing about the credentials.
    for n, layer in enumerate(("silver", "gold")):
        sync(w, source["id"], layer=layer)
        assert drain(w)[0]["status"] == "completed"
        assert read(w, source)["last_error"] is None
        still_stopped(10 + 10 * n)
    # A person's raw run that does not complete: another failure, a refusal, a cancelled run.
    for n, code in enumerate(("source_unavailable", "source_auth_failed")):
        with monkeypatch.context() as patched:
            refusing(patched, code)
            sync(w, source["id"], mode="delta")
            assert drain(w) == [{"status": "failed", "error": code}]
        still_stopped(30 + 10 * n)
    run = sync(w, source["id"], mode="delta")
    w["sync_queue"].jobs.clear()
    assert w["admin"].post(f"{url}/runs/{run['id']}/cancel").json()["status"] == "cancelled"
    still_stopped(50)
    # Saving new settings is not a sign-in either.
    assert w["admin"].patch(url, json={"name": "Yeni ad"}).status_code == 200
    still_stopped(60)
    # The person's run completes: the schedule goes on at the next slot.
    sync(w, source["id"], mode="delta")
    assert drain(w)[0]["status"] == "completed"
    stamp(pg, source, at(70))
    assert read(w, source)["schedule_stopped"] is None
    assert started(w, source, at(71)) == []
    assert len(started(w, source, at(75))) == 1


def test_16_5_an_emptying_run_does_not_end_the_stop(src_world, pg, monkeypatch):
    """It is a completed raw run a person started, but it never signs in at the source."""
    w = src_world
    source = stopped_source(w, pg, monkeypatch)
    url = sources_url(w, f"/{source['id']}")
    assert w["admin"].patch(url, json={"status": "paused"}).json()["schedule_stopped"] is None
    assert w["admin"].post(f"{url}/empty").status_code == 202
    assert drain(w)[0]["status"] == "completed"
    stamp(pg, source, at(10))
    resumed = w["admin"].patch(url, json={"status": "active"})
    assert resumed.json()["schedule_stopped"] == "source_auth_failed"
    assert started(w, source, at(15)) == []
    manual = w["admin"].patch(url, json={"schedule": {"kind": "manual"}})
    assert manual.json()["schedule_stopped"] is None  # nothing is scheduled, nothing stopped


@pytest.mark.parametrize("code", ["source_unavailable", "rate_limited", "count_failed"])
def test_16_5_another_failure_does_not_stop_the_schedule(src_world, pg, monkeypatch, code):
    w = src_world
    source = synced_source(w, pg)
    refusing(monkeypatch, code)
    for minute in (5, 10, 15):
        assert len(started(w, source, at(minute))) == 1
        assert drain(w) == [{"status": "failed", "error": code}]
        stamp(pg, source, at(minute))
        assert read(w, source)["schedule_stopped"] is None


def test_16_5_a_refusal_older_than_a_completed_scheduled_run_is_over(src_world, pg, monkeypatch):
    """Runs from before 16-5: the password was corrected and the schedule itself read the source
    again. That source must not stop at the upgrade."""
    w = src_world
    source = stopped_source(w, pg, monkeypatch)
    sync(w, source["id"], mode="delta")
    drain(w)
    stamp(pg, source, at(10))
    pg.execute(
        "UPDATE sync_runs SET trigger = 'schedule', requested_by = 'system:schedule'"
        " WHERE data_source_id = %s AND started_at = %s",
        (source["id"], at(10)),
    )
    assert read(w, source)["schedule_stopped"] is None
    assert len(started(w, source, at(15))) == 1
