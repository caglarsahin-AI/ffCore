"""10-6: the counters of a running run are for whoever watches; writing them never stops it."""

import asyncio
from types import SimpleNamespace

from ffcore.sources import engine


def test_10_6_a_failed_write_does_not_stop_the_run(monkeypatch, caplog):
    def away():
        raise OSError("database away")

    monkeypatch.setattr(engine.db, "session_scope", away)
    shown = engine._Shown("run-1")
    asyncio.run(shown.start(engine.Stats(), 3))
    monkeypatch.setattr(engine, "PROGRESS_EVERY_S", 0)
    asyncio.run(shown(engine.Stats(listed=1)))
    assert [r.message for r in caplog.records] == [
        "source_progress_not_written run=run-1 error=OSError"
    ] * 2


def test_10_6_the_counters_are_written_every_few_seconds(monkeypatch):
    clock, writes = [100.0], []
    monkeypatch.setattr(engine, "time", SimpleNamespace(monotonic=lambda: clock[0]))

    async def write(self, values):
        writes.append(values["listed"])

    monkeypatch.setattr(engine._Shown, "_write", write)
    shown = engine._Shown("run-1")
    for n in range(1, 12):
        clock[0] += 1
        asyncio.run(shown(engine.Stats(listed=n)))
    assert writes == [5, 10]
