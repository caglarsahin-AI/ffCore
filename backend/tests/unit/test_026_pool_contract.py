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

R-339-0004: never more converter processes alive than the documents converted at once (the
memory WORKER_MEM_LIMIT is sized for), also while a new value replaces the pool and when two
runs share it; close() returns at once (the file that changed the value does not wait); a
process already reaped gets no second signal.

R-339-0005: a process started for a file's second try or its text-layer read is stopped when
that try raises (NIT-1: it belongs to no list, the budget would count one too few); a dead
converter's process group gets its kill before the leader is reaped (MINOR-1: children it
started do not outlive it).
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
    # The fields the environment would give: the test runs with and without .env.test.
    return Settings(
        deploy_profile="llmaas",
        offline=False,
        service_token=SERVICE_TOKEN,
        obo_jwt_secret=OBO_SECRET,
        **{**SETTINGS_03A, **over},
    )


class FakeProcess:
    def __init__(self):
        self.alive = True
        self.pid = id(self)

    def is_alive(self):
        return self.alive


class FakeWorker:
    """The converter process: started and stopped, nothing loaded. `live`/`peak`: how many are
    alive at once (each would hold its models: the memory the limit is sized for)."""

    started: list["FakeWorker"] = []
    live = peak = 0
    counting = threading.Lock()

    def __init__(self, target, name, limits):
        self.limits, self.stopped, self.files = limits, False, 0
        self.process = FakeProcess()
        with FakeWorker.counting:
            FakeWorker.started.append(self)
            FakeWorker.live += 1
            FakeWorker.peak = max(FakeWorker.peak, FakeWorker.live)

    def stop(self):
        with FakeWorker.counting:
            if not self.stopped:
                FakeWorker.live -= 1
            self.stopped = True
            self.process.alive = False

    def kill(self):
        self.stop()


@pytest.fixture
def fake_workers(monkeypatch):
    from ffcore.knowledge.convert import workers

    FakeWorker.started = []
    FakeWorker.live = FakeWorker.peak = 0
    monkeypatch.setattr(workers, "_Worker", FakeWorker)
    return workers


def _pool(workers, size=2):
    return workers.PersistentPool(timeout=60, name="t026", target="x:y", size=size)


# --- 2. closed: busy files finish, no process for a closed pool -------------------------------


def test_026_close_returns_at_once_and_the_file_in_flight_stops_its_process_after_it(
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
    closing.join(1)
    # NIT-3 (R-339-0004): the file that changed the value does not wait for the old pool's files.
    assert not closing.is_alive(), "close() waited for a file in flight"
    assert not FakeWorker.started[0].stopped, "the process was stopped half way through a file"
    release.set()
    converting.join(5)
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
    if hasattr(workers_module(), "ProcessBudget"):
        monkeypatch.setattr(ingest, "_budget", workers_module().ProcessBudget(), raising=False)
    return ingest


def workers_module():
    from ffcore.knowledge.convert import workers

    return workers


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


# --- R-339-0004 MAJOR-1: never more processes alive than documents at once ---------------------


class Lanes:
    """Files converted in parallel threads, each held in `_convert` until released by name."""

    def __init__(self, workers, ingest, monkeypatch):
        self.ingest, self.gates, self.done = ingest, {}, {}
        self.threads: list[threading.Thread] = []
        gates = self.gates

        def held(pool, worker, path):
            gates.setdefault(path.name, threading.Event()).wait(10)
            return ConversionResult(f"{worker.limits.threads}", "docling"), worker

        monkeypatch.setattr(workers.PersistentPool, "_convert", held)

    def start(self, name, settings):
        self.ingest._note_read(settings)  # what file_settings does before each file
        self.gates.setdefault(name, threading.Event())

        def run():
            self.done[name] = self.ingest.convert_bounded(Path(name), name, settings)

        thread = threading.Thread(target=run)
        thread.start()
        self.threads.append(thread)
        time.sleep(0.1)

    def release(self, name):
        self.gates[name].set()
        time.sleep(0.1)

    def finish(self):
        for gate in self.gates.values():
            gate.set()
        for thread in self.threads:
            thread.join(10)


def _two_values():
    from ffcore.core import installation_settings
    from ffcore.core.installation_settings import Threads

    four = _settings(convert_threads=4)
    return four, installation_settings.applied(four, Threads(6, "console", 4))


def test_026_a_new_value_mid_run_keeps_live_processes_at_the_size(ingest_pools, monkeypatch):
    """The reviewer's probe: three documents at once, the value changes mid-run."""
    from ffcore.knowledge.convert import workers

    ingest = ingest_pools
    lanes = Lanes(workers, ingest, monkeypatch)
    four, six = _two_values()
    ingest.want_converters(3)
    for name in ("a1", "b1", "c1"):
        lanes.start(name, four)
    lanes.release("a1")
    lanes.start("a2", six)  # A's next file reads 6: a new pool, the old one closed
    lanes.release("b1")
    lanes.start("b2", six)
    assert FakeWorker.live <= 3
    lanes.finish()
    assert FakeWorker.peak <= 3, f"{FakeWorker.peak} processes alive, the size is 3"
    assert sorted(lanes.done) == ["a1", "a2", "b1", "b2", "c1"]
    assert all(r.status != ERROR for r in lanes.done.values())


def test_026_two_runs_sharing_the_pool_never_pass_the_size(ingest_pools, monkeypatch):
    """`sources/worker.py` max_jobs=2: two runs of three share the process's pools."""
    from ffcore.knowledge.convert import workers

    ingest = ingest_pools
    lanes = Lanes(workers, ingest, monkeypatch)
    four, six = _two_values()
    ingest.want_converters(3)
    for name in ("r1a", "r1b", "r1c"):
        lanes.start(name, four)
    for name in ("r2a", "r2b", "r2c"):  # the second run read the new value
        lanes.start(name, six)
    assert FakeWorker.live <= 3
    for name in ("r1a", "r1b", "r1c"):
        lanes.release(name)
    lanes.finish()
    assert FakeWorker.peak <= 3, f"{FakeWorker.peak} processes alive, the size is 3"
    assert len(lanes.done) == 6 and all(r.status != ERROR for r in lanes.done.values())
    assert sum(not w.stopped for w in FakeWorker.started) <= 3


def test_026_an_idle_process_of_a_closed_pool_is_stopped_at_once(fake_workers, tmp_path):
    workers = fake_workers
    pool = _pool(workers, size=2)
    idle = FakeWorker("x:y", "t026-worker", pool.limits)
    pool._idle.append(idle)
    pool.close()
    assert idle.stopped


def test_026_a_process_given_back_to_a_closed_pool_is_stopped(fake_workers, tmp_path):
    workers = fake_workers
    pool = _pool(workers, size=2)
    taken = pool._take()
    pool.closed = True
    pool._give_back(taken, taken)
    assert taken.stopped and pool._idle == []


# --- R-339-0004 NIT-1 and NIT-2 ----------------------------------------------------------------


def test_026_a_pool_has_its_size_from_the_start_and_no_grow():
    from ffcore.knowledge.convert import workers

    assert not hasattr(workers.PersistentPool, "grow")
    source = (BACKEND / "ffcore" / "knowledge" / "ingest.py").read_text("utf-8")
    assert "A pool grows when all its processes are busy" not in source


def test_026_a_reaped_process_gets_no_second_signal(monkeypatch):
    """`_replaced` stopped and reaped the process; the PoolClosed path's kill() must not send a
    group signal to its pid, which may belong to another process by now."""
    import os

    from ffcore.knowledge.convert import workers

    sent = []
    monkeypatch.setattr(os, "killpg", lambda pid, sig: sent.append(pid), raising=False)
    closed = []
    reaped = SimpleNamespace(
        process=SimpleNamespace(
            pid=4242, exitcode=0, kill=lambda: sent.append("kill"), join=lambda t=None: None
        ),
        conn=SimpleNamespace(close=lambda: closed.append(True)),
    )
    workers._Worker.kill(reaped)
    assert sent == [] and closed == [True]


# --- R-339-0005 NIT-1: the process of a second try that raises --------------------------------


def _then_raises(workers, monkeypatch, *results):
    """`_one` answers `results` in turn (a result, or an exception to raise)."""
    answers = list(results)

    def one(self, worker, path, timeout, layout=True, layout_from=None):
        worker.files += 1
        answer = answers.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return answer, False, worker, None

    monkeypatch.setattr(workers.PersistentPool, "_one", one)


def test_026_a_second_try_that_raises_stops_its_process_and_frees_its_place(
    fake_workers, monkeypatch, tmp_path
):
    workers = fake_workers
    ok = ConversionResult("text", "test")
    died = ConversionResult("", "worker", status=ERROR, error_code="worker_died")
    _then_raises(workers, monkeypatch, ok, died, ValueError("a broken message"))
    pool = _pool(workers, size=1)
    pool.convert(tmp_path / "warm.pdf")  # the process is no longer fresh: a crash gets a retry
    with pytest.raises(ValueError):
        pool.convert(tmp_path / "a.pdf")
    assert len(FakeWorker.started) == 2, "the second try started no process"
    assert FakeWorker.live == 0, "the second try's process was left alive"
    assert pool._budget.used == 0
    assert pool.pids() == []


def test_026_a_text_layer_read_that_raises_stops_its_process(fake_workers, monkeypatch, tmp_path):
    workers = fake_workers
    monkeypatch.setattr(FakeWorker, "wait_ready", lambda self, timeout: True, raising=False)
    _then_raises(workers, monkeypatch, ValueError("a broken message"))
    pool = workers.PersistentPool(timeout=60, name="t026", target="x:y", layout_timeout=10)
    stopped = ConversionResult("", "timeout", status="timeout", error_code="convert_timeout")
    with pytest.raises(ValueError):
        pool._text_layer(tmp_path / "a.pdf", stopped, "layout", time.monotonic())
    assert len(FakeWorker.started) == 1
    assert FakeWorker.live == 0, "the text-layer read's process was left alive"


# --- R-339-0005 MINOR-1: a dead converter's group --------------------------------------------


def test_026_a_dead_converter_s_group_is_killed_before_it_is_reaped(monkeypatch):
    """`_died` reaps the leader (join); its pid is safe to signal only before that, and its group
    (setsid) may hold children the converter started."""
    import os

    from ffcore.knowledge.convert import workers

    steps = []
    monkeypatch.setattr(os, "killpg", lambda pid, sig: steps.append(("killpg", pid)), raising=False)

    class Dead:
        """Its pipe closed; `exitcode` is known only once it is reaped (join)."""

        pid, exitcode = 4343, None

        def join(self, timeout=None):
            steps.append("join")
            self.exitcode = -9

        def kill(self):
            steps.append("kill")

        def is_alive(self):
            return self.exitcode is None

    dead = object.__new__(workers._Worker)
    dead.process = Dead()
    dead.conn = SimpleNamespace(close=lambda: None)
    pool = workers.PersistentPool(timeout=60, name="t026", target="x:y")
    result = pool._died(dead, Path("a.pdf"), EOFError())
    assert result.error_code == "worker_died"
    assert ("killpg", 4343) in steps, "the dead converter's group got no kill"
    assert steps.index(("killpg", 4343)) < steps.index("join"), "killed only after it was reaped"


@pytest.mark.skipif(not Path("/proc").is_dir(), reason="process states are read from /proc")
def test_026_a_child_of_a_dead_converter_does_not_outlive_it(tmp_path):
    """The real path: the converter starts a child in its group and dies; the child is gone."""
    from ffcore.knowledge.convert.workers import PersistentPool

    note = tmp_path / "child.pid"
    path = tmp_path / "a.txt"
    path.write_text(f"orphan:{note}")
    pool = PersistentPool(
        timeout=60,
        name="t026orphan",
        target="tests.unit._convert_targets_parallel:target",
        start_timeout=120,
    )
    try:
        result = pool.convert(path)
    finally:
        pool.close()
    assert result.error_code == "worker_died"
    child = int(note.read_text())
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and _running(child):
        time.sleep(0.1)
    assert not _running(child), "the converter's child outlived it"


def _running(pid: int) -> bool:
    """Alive and not a zombie (an orphan's zombie waits for pid 1 in a container)."""
    stat = Path(f"/proc/{pid}/stat")
    try:
        state = stat.read_text().rsplit(")", 1)[1].split()[0]
    except (OSError, IndexError):
        return False
    return state not in ("Z", "X")
