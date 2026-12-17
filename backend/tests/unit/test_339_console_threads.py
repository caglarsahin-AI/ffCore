"""FOLLOWUP-339: the converter's thread count set in the console for the whole installation.

One rule: a value saved in the console wins, else CONVERT_THREADS. The CPU limit follows the
value in effect unless CONVERT_CPU_LIMIT_SECONDS is set (337's rule, one place). The ingest
worker reads the value before every file; a new value gives a new converter process, the old one
is closed after its file. No database: sessions here are stand-ins."""

import asyncio
import logging
import math
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from ffcore.core import installation, installation_settings
from ffcore.core.config import Settings
from ffcore.core.installation_settings import CONVERT_THREADS_MAX, Threads
from ffcore.knowledge.convert.workers import Limits
from tests.dummy import OBO_SECRET, SERVICE_TOKEN, SETTINGS_03A

BACKEND = Path(__file__).resolve().parents[2]


def _settings(**over) -> Settings:
    return Settings(
        deploy_profile="llmaas",
        offline=False,
        service_token=SERVICE_TOKEN,
        obo_jwt_secret=OBO_SECRET,
        **{**SETTINGS_03A, **over},
    )


class Session:
    """Answers `get(InstallationSetting, key)` with a row holding `value`, or None."""

    def __init__(self, value=None, *, fails: Exception | None = None):
        self.value, self.fails, self.asked = value, fails, []

    async def get(self, model, key):
        self.asked.append((model.__tablename__, key))
        if self.fails is not None:
            raise self.fails
        if self.value is None:
            return None
        return SimpleNamespace(key=key, value=self.value)


# --- the rule ----------------------------------------------------------------------------------


def test_339_console_value_wins_over_the_environment():
    settings = _settings(convert_threads=4)
    threads = asyncio.run(installation_settings.convert_threads(Session(6), settings))
    assert threads == Threads(value=6, source="console", environment=4)


def test_339_without_a_console_value_the_environment_counts():
    settings = _settings(convert_threads=4)
    session = Session(None)
    threads = asyncio.run(installation_settings.convert_threads(session, settings))
    assert threads == Threads(value=4, source="environment", environment=4)
    assert session.asked == [("installation_settings", "convert_threads")]


@pytest.mark.parametrize("stored", [0, CONVERT_THREADS_MAX + 1, "6", 2.5, True, None.__class__])
def test_339_a_stored_value_out_of_bounds_fails_loudly(stored):
    """A row changed by hand is no reason to guess: the file fails, the log says why."""
    settings = _settings()
    if stored is None.__class__:
        stored = {"value": 6}
    with pytest.raises(installation_settings.InstallationSettingInvalid) as caught:
        asyncio.run(installation_settings.convert_threads(Session(stored), settings))
    assert "installation_setting_invalid" in str(caught.value)


def test_339_bounds_are_one_to_the_named_maximum():
    assert CONVERT_THREADS_MAX == 64
    for good in (1, 6, CONVERT_THREADS_MAX):
        assert installation_settings.ConvertThreadsIn(threads=good).threads == good
    for bad in (0, -1, CONVERT_THREADS_MAX + 1, "six", 2.5, None):
        with pytest.raises(ValidationError):
            installation_settings.ConvertThreadsIn(threads=bad)
    with pytest.raises(ValidationError):
        installation_settings.ConvertThreadsIn(threads=4, other=1)


# --- the CPU limit follows (337's rule, one place) ---------------------------------------------


def test_339_cpu_limit_is_computed_from_the_value_in_effect():
    settings = _settings(convert_threads=4, convert_timeout_seconds=600)
    applied = installation_settings.applied(settings, Threads(8, "console", 4))
    assert applied.convert_threads == 8
    assert applied.convert_cpu_limit_effective == math.ceil(600 * 8 * 1.2)
    assert applied.convert_cpu_limit_source == "computed"
    assert settings.convert_threads == 4  # the cached settings are not changed


def test_339_an_explicit_cpu_limit_stays():
    settings = _settings(convert_threads=4, convert_cpu_limit_seconds=3600)
    applied = installation_settings.applied(settings, Threads(8, "console", 4))
    assert (applied.convert_cpu_limit_effective, applied.convert_cpu_limit_source) == (
        3600,
        "explicit",
    )


# --- the worker reads it before every file -----------------------------------------------------


def test_339_ingest_reads_the_value_before_a_bounded_conversion(caplog):
    from ffcore.knowledge import ingest

    settings = _settings(convert_threads=4)
    session = Session(6)
    with caplog.at_level(logging.INFO, logger="ffcore.knowledge"):
        used = asyncio.run(ingest.file_settings(session, settings, ingest.convert_bounded))
    assert used.convert_threads == 6
    assert session.asked == [("installation_settings", "convert_threads")]
    assert any("convert_threads value=6 source=console" in r.getMessage() for r in caplog.records)


def test_339_an_inline_converter_reads_nothing():
    """convert_inline and test converters run in this process: no thread count to set."""
    from ffcore.knowledge import ingest

    settings = _settings(convert_threads=4)
    session = Session(6)
    used = asyncio.run(ingest.file_settings(session, settings, ingest.convert_inline))
    assert used is settings and session.asked == []


def test_339_unreadable_value_fails_the_file_never_the_environment(caplog):
    from ffcore.knowledge import ingest

    settings = _settings(convert_threads=4)
    session = Session(fails=ConnectionError("database down"))
    with caplog.at_level(logging.ERROR, logger="ffcore.knowledge"), pytest.raises(ConnectionError):
        asyncio.run(ingest.file_settings(session, settings, ingest.convert_bounded))
    assert any("convert_threads_unreadable" in r.getMessage() for r in caplog.records)


def test_339_both_conversion_sites_take_the_file_settings():
    """The document and each attachment: the value is read right before the conversion."""
    source = (BACKEND / "ffcore" / "knowledge" / "ingest.py").read_text("utf-8")
    calls = re.findall(r"await asyncio\.to_thread\(\s*convert,", source)
    reads = re.findall(r"await file_settings\(session, settings, convert\)", source)
    assert len(calls) == 2 and len(reads) == 2


# --- a new value: a new converter process, the old one closed after its file -------------------


def _fresh_budget(monkeypatch, ingest):
    """R-339-0004: one process budget per test, so a test's processes never hold the next's."""
    from ffcore.knowledge.convert import workers

    if hasattr(workers, "ProcessBudget"):
        monkeypatch.setattr(ingest, "_budget", workers.ProcessBudget(), raising=False)


class FakePool:
    made: list["FakePool"] = []

    def __init__(self, **kwargs):
        self.kwargs, self.closed, self.files = kwargs, False, 0
        FakePool.made.append(self)

    def convert(self, path):
        assert not self.closed
        self.files += 1
        return "converted"

    def close(self):
        self.closed = True


@pytest.fixture
def pools(monkeypatch):
    from ffcore.knowledge import ingest

    FakePool.made = []
    monkeypatch.setattr(ingest, "PersistentPool", FakePool)
    monkeypatch.setattr(ingest, "_pools", {})
    monkeypatch.setattr(ingest, "_read_at", {})
    _fresh_budget(monkeypatch, ingest)
    return ingest


def test_339_same_value_keeps_the_process(pools, tmp_path):
    settings = _settings(convert_threads=4)
    for _ in range(3):
        pools.convert_bounded(tmp_path / "a.pdf", "a.pdf", settings)
    assert len(FakePool.made) == 1 and FakePool.made[0].files == 3


def test_339_new_value_replaces_the_process(pools, tmp_path):
    first = _settings(convert_threads=4)
    pools.convert_bounded(tmp_path / "a.pdf", "a.pdf", first)
    second = installation_settings.applied(first, Threads(6, "console", 4))
    pools.convert_bounded(tmp_path / "b.pdf", "b.pdf", second)
    old, new = FakePool.made
    assert old.closed and not new.closed
    assert new.kwargs["limits"] == Limits(
        first.convert_memory_limit_mb, math.ceil(600 * 6 * 1.2), threads=6
    )
    assert list(pools._pools.values()) == [new]


def test_339_pool_renewal_has_one_entry_point(pools):
    """320b grows the pool: it builds on `_pool_for`, the one place a pool is made or replaced."""
    source = (BACKEND / "ffcore" / "knowledge" / "ingest.py").read_text("utf-8")
    assert source.count("PersistentPool(") == 1
    assert "def _pool_for(" in source


# --- Installation page -------------------------------------------------------------------------


def test_339_installation_says_value_source_and_environment():
    settings = _settings(convert_threads=4)
    out = installation.conversion_out(settings, cores=4, threads=Threads(6, "console", 4))
    body = out.model_dump()
    assert body["threads"] == 6
    assert body["threads_source"] == "console"
    assert body["threads_environment"] == 4
    assert body["threads_max"] == CONVERT_THREADS_MAX
    assert body["cpu_limit_seconds"] == math.ceil(600 * 6 * 1.2)
    # A warning, never a refusal: the sum above the cores is only said.
    assert (body["threads_total"], body["cores"], body["over_cores"]) == (6, 4, True)


def test_339_installation_without_console_value_says_environment():
    out = installation.conversion_out(_settings(convert_threads=4), cores=8)
    assert (out.threads, out.threads_source, out.threads_environment) == (4, "environment", 4)


# --- API surface -------------------------------------------------------------------------------


def _route(path, method):
    from ffcore.api import installation as api

    for route in api.router.routes:
        if route.path == path and method in route.methods:
            return route
    raise AssertionError(f"no {method} {path}")


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
def test_339_only_a_writing_superadmin_changes_it(method):
    route = _route("/installation/conversion/threads", method)
    requirements = [d.call for d in route.dependant.dependencies if hasattr(d.call, "min_role")] + [
        sub.call
        for d in route.dependant.dependencies
        for sub in d.dependencies
        if hasattr(sub.call, "min_role")
    ]
    assert requirements, "no role requirement"
    assert all(r.scope == "tenant" and r.write for r in requirements)


def test_339_migration_adds_the_table_above_the_branch_head():
    text = (BACKEND / "alembic" / "versions" / "339_0001_installation_settings.py").read_text(
        "utf-8"
    )
    assert re.search(r'^revision = "339_0001"', text, re.M)
    assert re.search(r'^down_revision = "320b_0001"', text, re.M)  # 0.2.6 chain
    assert "def downgrade" in text and 'drop_table("installation_settings")' in text


# --- R-339-0001: a stored value changed by hand ------------------------------------------------


@pytest.mark.parametrize(
    ("stored", "shown"), [(0, "0"), (CONVERT_THREADS_MAX + 1, "65"), ("6", '"6"')]
)
def test_339_page_says_an_invalid_stored_value_instead_of_failing(stored, shown):
    """MAJOR-1: the Installation page stays up; the section says the stored value is refused."""
    settings = _settings(convert_threads=4)
    threads = asyncio.run(installation_settings.convert_threads_shown(Session(stored), settings))
    assert threads == Threads(value=4, source="invalid", environment=4, stored=shown)
    body = installation.conversion_out(settings, cores=8, threads=threads).model_dump()
    assert (body["threads_source"], body["threads_stored"]) == ("invalid", shown)
    assert body["threads_error"] == "installation_setting_invalid"


def test_339_page_with_a_valid_value_has_no_error():
    settings = _settings(convert_threads=4)
    threads = asyncio.run(installation_settings.convert_threads_shown(Session(6), settings))
    assert threads == Threads(value=6, source="console", environment=4)
    body = installation.conversion_out(settings, cores=8, threads=threads).model_dump()
    assert body["threads_stored"] is None and body["threads_error"] is None


@pytest.mark.parametrize(
    ("stored", "before"),
    [
        (0, {"threads": 0, "source": "console", "environment": 4}),
        ("6", {"threads": "6", "source": "console", "environment": 4}),
        (None, {"threads": 4, "source": "environment", "environment": 4}),
    ],
)
def test_339_audit_before_reads_the_raw_value(stored, before):
    """MAJOR-1: PUT and DELETE load their before state unvalidated, so they can repair a row."""
    from ffcore.api import installation as api

    settings = _settings(convert_threads=4)
    assert asyncio.run(api._threads_before(session=Session(stored), settings=settings)) == before


def test_339_invalid_value_message_names_a_working_recovery():
    with pytest.raises(installation_settings.InstallationSettingInvalid) as caught:
        asyncio.run(installation_settings.convert_threads(Session(0), _settings()))
    message = str(caught.value)
    assert message.startswith("installation_setting_invalid: ")
    assert "Installation page" in message and "/installation/conversion/threads" in message
    assert "delete the row" not in message


def test_339_invalid_value_logs_its_own_code(caplog):
    """NIT-2: an invalid value is not an unreadable one; the log says which, with the reason."""
    from ffcore.knowledge import ingest

    with (
        caplog.at_level(logging.ERROR, logger="ffcore.knowledge"),
        pytest.raises(installation_settings.InstallationSettingInvalid),
    ):
        asyncio.run(ingest.file_settings(Session(0), _settings(), ingest.convert_bounded))
    messages = [r.getMessage() for r in caplog.records]
    assert any(m.startswith("installation_setting_invalid") and "is 0" in m for m in messages)
    assert not any("convert_threads_unreadable" in m for m in messages)


def test_339_both_conversions_get_the_settings_read_for_the_file():
    """MINOR-1 (mutant M9): what file_settings returned is what the converter gets."""
    source = (BACKEND / "ffcore" / "knowledge" / "ingest.py").read_text("utf-8")
    calls = re.findall(r"await asyncio\.to_thread\(\s*convert,\s*\w+,\s*[\w.]+,\s*(\w+)\)", source)
    assert calls == ["used", "used"]


def test_339_invalid_value_fails_the_attachment_with_its_code():
    """MINOR-2: an attachment is skipped with the code, the way a failed conversion is."""
    source = (BACKEND / "ffcore" / "knowledge" / "ingest.py").read_text("utf-8")
    assert re.search(
        r"except installation_settings\.InstallationSettingInvalid:\s*attachment\.gate2_status,"
        r"\s*attachment\.gate2_reason\s*=\s*\(?\s*\"skipped\",\s*INSTALLATION_SETTING_INVALID",
        source,
    )


# --- R-339-0001 MINOR-3: one pool, also when files run in parallel ----------------------------


class SlowPool(FakePool):
    """Slow to make and to close, so threads meet inside _pool_for."""

    def __init__(self, **kwargs):
        import time

        time.sleep(0.05)
        super().__init__(**kwargs)

    def close(self):
        import time

        time.sleep(0.2)
        super().close()


def test_339_parallel_files_with_a_new_value_make_one_process(monkeypatch, tmp_path):
    import threading

    from ffcore.knowledge import ingest

    FakePool.made = []
    monkeypatch.setattr(ingest, "PersistentPool", SlowPool)
    monkeypatch.setattr(ingest, "_pools", {})
    monkeypatch.setattr(ingest, "_read_at", {})
    _fresh_budget(monkeypatch, ingest)
    first = _settings(convert_threads=4)
    ingest._pool_for(first)
    second = installation_settings.applied(first, Threads(6, "console", 4))
    start = threading.Barrier(4)

    def one():
        start.wait()
        ingest._pool_for(second)

    workers = [threading.Thread(target=one) for _ in range(4)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()
    old, *new = FakePool.made
    assert old.closed
    assert len(new) == 1, f"{len(new)} processes for one value: the others are orphans"
    assert list(ingest._pools.values()) == new and not new[0].closed


# --- R-339-0002 MINOR-1: a closed pool starts nothing, the value read last wins ----------------


class FakeWorker:
    """Stands in for the converter process: started and stopped, nothing loaded."""

    started: list["FakeWorker"] = []

    def __init__(self, target, name, limits):
        self.limits, self.stopped = limits, False
        # 320b's pool hands a process back only while it is alive.
        self.process = SimpleNamespace(is_alive=lambda: not self.stopped, pid=id(self))
        FakeWorker.started.append(self)

    def stop(self):
        self.stopped = True

    def kill(self):
        self.stopped = True


@pytest.fixture
def real_pools(monkeypatch):
    """The real PersistentPool and _pool_for; only the process is a stand-in."""
    from ffcore.knowledge import ingest
    from ffcore.knowledge.convert import workers

    FakeWorker.started = []
    monkeypatch.setattr(workers, "_Worker", FakeWorker)
    monkeypatch.setattr(
        workers.PersistentPool, "_convert", lambda self, worker, path: (worker.limits, worker)
    )
    monkeypatch.setattr(ingest, "_pools", {})
    monkeypatch.setattr(ingest, "_read_at", {})
    _fresh_budget(monkeypatch, ingest)
    return ingest


def _orphans(ingest):
    """Processes not stopped whose pool is no longer the one _pool_for hands out."""
    live = {id(pool._worker) for pool in ingest._pools.values()}
    return [w for w in FakeWorker.started if not w.stopped and id(w) not in live]


def _read(ingest, value):
    """What the worker does before a file: the value read (None: the environment's 4)."""
    return asyncio.run(
        ingest.file_settings(Session(value), _settings(convert_threads=4), ingest.convert_bounded)
    )


def test_339_a_closed_pool_refuses_with_a_code_and_starts_no_process(real_pools, tmp_path):
    from ffcore.knowledge.convert import workers

    pool = real_pools._pool_for(_settings(convert_threads=4))
    pool.convert(tmp_path / "a.pdf")
    pool.close()
    with pytest.raises(workers.PoolClosed) as caught:
        pool.convert(tmp_path / "b.pdf")
    assert caught.value.code == "convert_pool_closed"
    assert len(FakeWorker.started) == 1 and FakeWorker.started[0].stopped


def test_339_a_pool_closed_meanwhile_is_tried_once_more_with_the_current_one(monkeypatch, tmp_path):
    from ffcore.knowledge import ingest
    from ffcore.knowledge.convert import workers

    class Closed:
        def convert(self, path):
            raise workers.PoolClosed("ingest")

    class Open:
        def convert(self, path):
            return "converted"

    handed = [Closed(), Open()]
    monkeypatch.setattr(ingest, "_pool_for", lambda settings: handed.pop(0))
    assert ingest.convert_bounded(tmp_path / "a.pdf", "a.pdf", _settings()) == "converted"

    handed[:] = [Closed(), Closed(), Open()]
    # NIT-1 (0.2.6): closed again is the file's result with a code, not an exception.
    result = ingest.convert_bounded(tmp_path / "a.pdf", "a.pdf", _settings())
    assert result.error_code == "convert_pool_closed"
    assert len(handed) == 1, "tried more than twice"


def test_339_a_value_read_earlier_does_not_replace_a_newer_one(real_pools, tmp_path):
    older = _read(real_pools, None)  # 4, read before the value 6 was saved
    newer = _read(real_pools, 6)
    six = real_pools._pool_for(newer)
    assert real_pools._pool_for(older) is six and not six.closed
    assert real_pools.convert_bounded(tmp_path / "a.pdf", "a.pdf", older).threads == 6
    again = _read(real_pools, None)  # the console value removed: 4 is now the newest read
    four = real_pools._pool_for(again)
    assert four is not six and six.closed
    assert list(real_pools._pools.values()) == [four]


def test_339_files_in_parallel_around_a_change_neither_flip_nor_leave_orphans(real_pools, tmp_path):
    """The reviewer's probe (R-339-0002): B holds the pool for 6 while A, which read 4 before the
    save, comes to convert; B converts after A. No 4-6-4 flip, no process left behind."""
    import threading
    import time

    older, newer = _read(real_pools, None), _read(real_pools, 6)
    held = threading.Barrier(2)
    used = {}

    def a():
        held.wait()
        used["a"] = real_pools.convert_bounded(tmp_path / "a.pdf", "a.pdf", older).threads

    def b():
        pool = real_pools._pool_for(newer)
        held.wait()
        time.sleep(0.1)  # A runs meanwhile
        used["b"] = pool.convert(tmp_path / "b.pdf").threads

    workers = [threading.Thread(target=a), threading.Thread(target=b)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()
    assert used == {"a": 6, "b": 6}
    assert [w.limits.threads for w in FakeWorker.started] == [6]
    assert _orphans(real_pools) == []
