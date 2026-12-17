"""0.2.6 combined branch: 320b's converter pool of several processes keeps 339's contract
(R-339-0003 NOT-320b and NIT-1).

1. A pool is made only in `_pool_for`, under `_pools_lock`.
2. Each process slot keeps the `closed` rule: a closed pool starts no process, also on the
   restart paths of `_convert` (a blamed file's second try, the text-layer read); a file still
   converting is not stopped by the close, its process is stopped after it.
3. The number of documents converted at once is part of the pool key.
4. `_note_read` is called for every file (file_settings before each conversion).
5. The models load outside the lock (the process starts outside `_free` and `_pools_lock`).
6. NIT-1: a second refusal is a conversion result `convert_pool_closed`, the document fails
   with that code.
"""

import re
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from ffcore.core.config import Settings
from ffcore.knowledge.convert.types import ERROR, ConversionResult
from tests.dummy import OBO_SECRET, SERVICE_TOKEN, SETTINGS_03A

BACKEND = Path(__file__).resolve().parents[2]


def _settings(**over) -> Settings:
    return Settings(
        **SETTINGS_03A,
        obo_signing_secret=OBO_SECRET,
        service_account_token=SERVICE_TOKEN,
        **over,
    )


class FakeProcess:
    def __init__(self):
        self.alive = True
        self.pid = id(self)

    def is_alive(self):
        return self.alive


class FakeWorker:
    """The converter process: started and stopped, nothing loaded."""

    started: list["FakeWorker"] = []

    def __init__(self, target, name, limits):
        self.limits, self.stopped, self.files = limits, False, 0
        self.process = FakeProcess()
        FakeWorker.started.append(self)

    def stop(self):
        self.stopped = True
        self.process.alive = False

    def kill(self):
        self.stop()


@pytest.fixture
def fake_workers(monkeypatch):
    from ffcore.knowledge.convert import workers

    FakeWorker.started = []
    monkeypatch.setattr(workers, "_Worker", FakeWorker)
    return workers


def _pool(workers, size=2):
    pool = workers.PersistentPool(timeout=60, name="t026", target="x:y")
    pool.grow(size)
    return pool


# --- 2. closed: busy files finish, no process for a closed pool -------------------------------


def test_026_close_waits_for_a_file_in_flight_and_stops_its_process_after_it(
    fake_workers, monkeypatch, tmp_path
):
    workers = fake_workers
    inside, release = threading.Event(), threading.Event()
    seen = {}

    def slow(self, worker, path):
        inside.set()
        release.wait(5)
        seen["stopped_during_file"] = worker.stopped
        return ConversionResult("x", "docling"), worker

    monkeypatch.setattr(workers.PersistentPool, "_convert", slow)
    pool = _pool(workers)
    converting = threading.Thread(target=pool.convert, args=(tmp_path / "a.pdf",))
    converting.start()
    assert inside.wait(5)
    closing = threading.Thread(target=pool.close)
    closing.start()
    time.sleep(0.2)
    assert closing.is_alive(), "close() returned while a file was still converting"
    release.set()
    converting.join(5)
    closing.join(5)
    assert seen == {"stopped_during_file": False}
    assert [w.stopped for w in FakeWorker.started] == [True]


def test_026_a_closed_pool_of_several_processes_starts_none(fake_workers, tmp_path):
    workers = fake_workers
    pool = _pool(workers, size=3)
    pool.close()
    with pytest.raises(workers.PoolClosed):
        pool.convert(tmp_path / "a.pdf")
    assert FakeWorker.started == []


def test_026_a_waiting_file_is_refused_when_the_pool_closes(fake_workers, monkeypatch, tmp_path):
    """A file waiting for a free process of a full pool is refused at close, not handed a new
    process of the closed pool afterwards."""
    workers = fake_workers
    inside, release = threading.Event(), threading.Event()

    def slow(self, worker, path):
        inside.set()
        release.wait(5)
        return ConversionResult("x", "docling"), worker

    monkeypatch.setattr(workers.PersistentPool, "_convert", slow)
    pool = _pool(workers, size=1)
    first = threading.Thread(target=pool.convert, args=(tmp_path / "a.pdf",))
    first.start()
    assert inside.wait(5)
    refused = []

    def second():
        try:
            pool.convert(tmp_path / "b.pdf")
        except workers.PoolClosed:
            refused.append(True)

    waiting = threading.Thread(target=second)
    waiting.start()
    time.sleep(0.1)
    closing = threading.Thread(target=pool.close)
    closing.start()
    time.sleep(0.1)
    release.set()
    for t in (first, waiting, closing):
        t.join(5)
    assert refused == [True]
    assert len(FakeWorker.started) == 1 and FakeWorker.started[0].stopped


def _blamed(workers, monkeypatch, error_code):
    def one(self, worker, path, timeout, layout=True, layout_from=None):
        worker.files += 1
        result = ConversionResult("", "worker", status=ERROR, error_code=error_code)
        return result, False, worker, None

    monkeypatch.setattr(workers.PersistentPool, "_one", one)


def test_026_the_second_try_of_a_blamed_file_starts_no_process_on_a_closed_pool(
    fake_workers, monkeypatch, tmp_path
):
    """`_convert`'s restart path: the old process is replaced only while the pool is open."""
    workers = fake_workers
    _blamed(workers, monkeypatch, "worker_died")
    pool = _pool(workers)
    used = FakeWorker("x:y", "t026-worker", pool.limits)
    used.files = 3  # not fresh: a failure is the process's, it would be replaced
    pool.closed = True
    with pytest.raises(workers.PoolClosed):
        pool._convert(used, tmp_path / "a.pdf")
    assert FakeWorker.started == [used], "a process was started for a closed pool"


def test_026_the_text_layer_read_starts_no_process_on_a_closed_pool(fake_workers, tmp_path):
    workers = fake_workers
    pool = workers.PersistentPool(timeout=60, name="t026", target="x:y", layout_timeout=10)
    pool.closed = True
    stopped = ConversionResult("", "timeout", status="timeout", error_code="convert_timeout")
    with pytest.raises(workers.PoolClosed):
        pool._text_layer(tmp_path / "a.pdf", stopped, "layout", time.monotonic())
    assert FakeWorker.started == []


# --- 3. the number of documents at once is part of the pool key -------------------------------


@pytest.fixture
def ingest_pools(monkeypatch, fake_workers):
    from ffcore.knowledge import ingest

    monkeypatch.setattr(ingest, "_pools", {})
    monkeypatch.setattr(ingest, "_read_at", {})
    monkeypatch.setattr(ingest, "_converter_size", 1)
    return ingest


def test_026_the_documents_at_once_are_in_the_pool_key(ingest_pools):
    ingest = ingest_pools
    settings = _settings(convert_threads=4)
    one = ingest._pool_for(settings)
    assert one.size == 1
    ingest.want_converters(3)
    three = ingest._pool_for(settings)
    assert three is not one and three.size == 3 and one.closed
    assert ingest._pool_key(settings)[-1] == 3
    assert list(ingest._pools.values()) == [three]


def test_026_pools_are_made_and_sized_only_in_pool_for():
    source = (BACKEND / "ffcore" / "knowledge" / "ingest.py").read_text("utf-8")
    assert source.count("PersistentPool(") == 1
    assert ".grow(" not in source, "a pool's size changes outside _pool_for and its key"
    body = source[source.index("def _pool_for(") :]
    body = body[: body.index("\ndef ")]
    made = body.index("PersistentPool(")
    assert body.rfind("with _pools_lock:", 0, made) != -1


# --- 4. every file is read before it converts --------------------------------------------------


def test_026_every_bounded_conversion_reads_the_file_settings_first():
    for name in ("ingest.py", "ahead.py"):
        source = (BACKEND / "ffcore" / "knowledge" / name).read_text("utf-8")
        calls = re.findall(r"to_thread\(\s*convert\s*,\s*\w+\s*,\s*[\w.]+\s*,\s*(\w+)\)", source)
        assert set(calls) <= {"used"}, (name, calls)
    source = (BACKEND / "ffcore" / "knowledge" / "ingest.py").read_text("utf-8")
    body = source[source.index("async def file_settings(") :]
    assert "_note_read(used)" in body[: body.index("\ndef ")]


# --- 5. the models load outside the locks ------------------------------------------------------


def test_026_a_process_starts_outside_the_pool_locks(fake_workers, monkeypatch, tmp_path):
    from ffcore.knowledge import ingest

    workers = fake_workers
    held = []

    class Watching(FakeWorker):
        def __init__(self, *args):
            held.append((ingest._pools_lock.locked(), pool._free._is_owned()))
            super().__init__(*args)

    monkeypatch.setattr(workers, "_Worker", Watching)
    monkeypatch.setattr(
        workers.PersistentPool, "_convert", lambda self, w, path: (ConversionResult("x", "d"), w)
    )
    pool = _pool(workers)
    pool.convert(tmp_path / "a.pdf")
    assert held == [(False, False)]


# --- 6. NIT-1: a second refusal is a result with a code ---------------------------------------


def test_026_closed_twice_is_a_conversion_result_convert_pool_closed(monkeypatch, tmp_path):
    from ffcore.knowledge import ingest
    from ffcore.knowledge.convert import workers

    class Closed:
        def convert(self, path):
            raise workers.PoolClosed("ingest")

    handed = [Closed(), Closed(), Closed()]
    monkeypatch.setattr(ingest, "_pool_for", lambda settings: handed.pop(0))
    result = ingest.convert_bounded(tmp_path / "a.pdf", "a.pdf", _settings())
    assert len(handed) == 1, "tried more or less than twice"
    assert (result.status, result.error_code) == (ERROR, "convert_pool_closed")
    assert result.warnings

    document = SimpleNamespace(id="d", status=None, error=None)
    report = ingest._conversion_failed(document, "failed", result)
    assert document.status == "failed" and document.error.startswith("convert_pool_closed")
    assert report.failure.code == "convert_pool_closed"
