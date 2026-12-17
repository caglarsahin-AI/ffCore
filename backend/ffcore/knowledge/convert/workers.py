"""Convert workers that can be stopped: one process each, killed when a file runs out of time.

Adapted from PayCore `convert/workers.BoundedPool` (brief 04 D2, step 5): a thread cannot be
stopped from outside, so every file converts in a long-lived worker process (models load once
per worker, not per file) with a deadline. Past it the worker's whole process group is killed,
the file is recorded as `timeout` (not retried by a plain run) and a fresh worker takes the
next file. Workers never touch the database; the parent records every result.

Each worker also runs under resource limits (review r1 MAJOR-5): RLIMIT_AS bounds its address
space (a MemoryError is `convert_memory_limit`) and RLIMIT_CPU bounds each file's CPU seconds
(SIGXCPU kills the worker: `convert_cpu_limit`). The timeout alone does not stop a file from
taking all memory before it runs out.

04-9: the address space belongs to the process, not to the file, and the converters' libraries
keep what they mapped. So a worker that ran out of it, or is close to it, is replaced, and a file
that failed for that reason, or with the process, in a worker that had converted files before is
tried once more in a fresh one. What fails there is the file's own fault.
"""

import contextlib
import importlib
import logging
import multiprocessing
import os
import queue
import signal
import sys
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from multiprocessing.connection import Connection
from pathlib import Path

from ffcore.knowledge.convert.types import ERROR, TIMEOUT, ConversionResult

log = logging.getLogger("ffcore.knowledge.convert")

Target = Callable[[Path, float], ConversionResult]
OnStart = Callable[[Path], None]
OnResult = Callable[[Path, ConversionResult, float], None]


@dataclass(frozen=True)
class Limits:
    memory_mb: int | None = None
    cpu_seconds: int | None = None


NO_LIMITS = Limits()

# The one message a worker sends before its first file (FOLLOWUP-97): a file's time starts only
# after it, so spawning and importing never count against the file's timeout. Models load
# lazily in the converters, so the first document's model load still counts (K-04aWR-0002 A).
READY = "ready"
# A worker with this share of its address space taken is replaced after its file (04-9). After a
# failed file half is enough: a converter may report a failed allocation under its own code, and
# the space it asked for does not show afterwards.
CROWDED_SHARE = 0.9
CROWDED_SHARE_AFTER_ERROR = 0.5
# The process may be to blame, not the file. A timeout or the CPU limit is the file's own.
PROCESS_FAILURES = frozenset({"convert_memory_limit", "worker_died"})
# Spawn + imports, bounded on its own: the default is wide, a slow start is not a slow file.
DEFAULT_START_TIMEOUT = 60.0


def _apply_memory_limit(limits: Limits) -> None:
    if limits.memory_mb is None:
        return
    import resource

    size = limits.memory_mb * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (size, size))


def _crowded(limits: Limits, result: ConversionResult) -> bool:
    if limits.memory_mb is None:
        return False
    if result.error_code == "convert_memory_limit":
        return True
    import resource

    share = CROWDED_SHARE_AFTER_ERROR if result.status == ERROR else CROWDED_SHARE
    pages = int(Path("/proc/self/statm").read_text().split()[0])
    return pages * resource.getpagesize() >= limits.memory_mb * 1024 * 1024 * share


def _apply_cpu_budget(limits: Limits) -> None:
    """The CPU limit is per process; a long-lived worker gets `cpu_seconds` more per file."""
    if limits.cpu_seconds is None:
        return
    import resource

    used = resource.getrusage(resource.RUSAGE_SELF)
    spent = int(used.ru_utime + used.ru_stime)
    resource.setrlimit(resource.RLIMIT_CPU, (spent + limits.cpu_seconds, resource.RLIM_INFINITY))


def _resolve(target: str) -> Target:
    module, _, name = target.partition(":")
    return getattr(importlib.import_module(module), name)


def _worker_main(target: str, conn: Connection, limits: Limits = NO_LIMITS) -> None:
    if hasattr(os, "setsid"):
        # Own process group: a kill also takes children a converter started.
        with contextlib.suppress(OSError):
            os.setsid()
    fn = _resolve(target)
    # After the imports: the limit is for the files, measured on a worker with its models.
    _apply_memory_limit(limits)
    conn.send(READY)
    while True:
        try:
            job = conn.recv()
        except EOFError:
            return
        if job is None:
            return
        path, deadline = job
        _apply_cpu_budget(limits)
        try:
            result = fn(Path(path), deadline)
        except MemoryError:
            result = ConversionResult(
                "",
                "worker",
                status=ERROR,
                warnings=[f"memory limit {limits.memory_mb} MB"],
                error_code="convert_memory_limit",
            )
        except Exception as exc:  # noqa: BLE001 - the file's error, the worker lives on
            result = ConversionResult(
                "", "worker", status=ERROR, warnings=[str(exc)[:500]], error_code="convert_failed"
            )
        conn.send((result, _crowded(limits, result)))


def _spawn_safe_sys_path() -> None:
    """OpenCV's import puts site-packages/cv2 on sys.path; a spawned child inherits sys.path and
    then resolves `typing` to cv2/typing and dies on import. Drop that entry before spawning
    (the already imported cv2 package does not need it)."""
    sys.path[:] = [p for p in sys.path if os.path.basename(p.rstrip("/\\")) != "cv2"]


class _Worker:
    def __init__(self, target: str, name: str, limits: Limits = NO_LIMITS):
        _spawn_safe_sys_path()
        ctx = multiprocessing.get_context("spawn")
        self.conn, child = ctx.Pipe()
        self.process = ctx.Process(target=_worker_main, args=(target, child, limits), name=name)
        self.process.start()
        child.close()
        self.ready = False
        self.files = 0

    def wait_ready(self, timeout: float) -> bool:
        """True once the worker said `ready`; False if it did not within `timeout`. A worker
        that dies first raises EOFError (the caller records `worker_died`)."""
        if self.ready:
            return True
        if not self.conn.poll(timeout):
            return False
        message = self.conn.recv()
        if message != READY:
            raise OSError(f"unexpected first message from worker: {message!r}")
        self.ready = True
        return True

    def kill(self) -> None:
        pid = self.process.pid
        if pid is not None and hasattr(os, "killpg"):
            with contextlib.suppress(OSError):
                os.killpg(pid, getattr(signal, "SIGKILL", signal.SIGTERM))
        with contextlib.suppress(Exception):
            self.process.kill()
        self.process.join(10)
        self.conn.close()

    def stop(self) -> None:
        with contextlib.suppress(OSError, BrokenPipeError):
            self.conn.send(None)
        self.process.join(10)
        if self.process.is_alive():
            self.kill()
        else:
            self.conn.close()


class BoundedPool:
    """`size` worker processes; each file gets `timeout` seconds once its worker is ready, a
    fresh worker gets `start_timeout` seconds to become ready."""

    def __init__(
        self,
        size: int,
        timeout: float,
        name: str,
        target: str,
        limits: Limits = NO_LIMITS,
        start_timeout: float = DEFAULT_START_TIMEOUT,
    ):
        self.size = max(1, size)
        self.timeout = timeout
        self.name = name
        self.target = target
        self.limits = limits
        self.start_timeout = start_timeout

    def run(self, paths: Iterable[Path], on_start: OnStart, on_result: OnResult) -> None:
        jobs: queue.Queue[Path] = queue.Queue()
        for path in paths:
            jobs.put(path)
        if jobs.empty():
            return
        threads = [
            threading.Thread(target=self._dispatch, args=(jobs, on_start, on_result, i))
            for i in range(min(self.size, jobs.qsize()))
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

    def _dispatch(self, jobs, on_start: OnStart, on_result: OnResult, index: int) -> None:
        worker: _Worker | None = None
        try:
            while True:
                try:
                    path = jobs.get_nowait()
                except queue.Empty:
                    return
                if worker is None:
                    worker = _Worker(self.target, f"{self.name}-worker-{index}", self.limits)
                on_start(path)
                started = time.time()
                result, worker = self._convert(worker, path)
                on_result(path, result, time.time() - started)
        finally:
            if worker is not None:
                worker.stop()

    def _convert(self, worker: _Worker, path: Path):
        """The file's result and the worker for the next one (None: a new one is needed)."""
        fresh, started = worker.files == 0, time.monotonic()
        result, crowded, worker = self._one(worker, path, self.timeout)
        blamed = result.status == ERROR and (crowded or result.error_code in PROCESS_FAILURES)
        if blamed and not fresh:
            self._replaced(worker, result)
            worker = _Worker(self.target, f"{self.name}-worker", self.limits)
            # Both tries share the file's time; the jobs' limits count on it.
            left = max(self.timeout - (time.monotonic() - started), 1.0)
            first = result
            result, crowded, worker = self._one(worker, path, left)
            if result.status == TIMEOUT:
                # Why the first try failed says more than that the rest of the time was short.
                note = f"second try: exceeded {int(left)} s"
                result = replace(first, warnings=[*first.warnings, note])
        if crowded:
            self._replaced(worker, result)
            worker = None
        return result, worker

    def _replaced(self, worker: _Worker | None, result: ConversionResult) -> None:
        log.warning(
            "convert_worker_replaced pool=%s after=%s", self.name, result.error_code or "full"
        )
        if worker is not None:
            worker.stop()

    def _one(self, worker: _Worker, path: Path, timeout: float):
        worker.files += 1
        try:
            if not worker.wait_ready(self.start_timeout):
                return self._start_timeout(worker, path), False, None
            worker.conn.send((str(path), time.time() + timeout))
            if worker.conn.poll(timeout):
                return *worker.conn.recv(), worker
        except (EOFError, OSError) as exc:
            worker.process.join(5)
            exitcode = worker.process.exitcode
            worker.kill()
            cpu = exitcode == -getattr(signal, "SIGXCPU", -1)
            code = "convert_cpu_limit" if cpu else "worker_died"
            log.error(
                "convert_worker_died path=%s pool=%s code=%s exitcode=%s error=%s",
                path,
                self.name,
                code,
                exitcode,
                exc,
            )
            message = f"cpu limit {self.limits.cpu_seconds} s" if cpu else f"worker died: {exc}"
            return (
                ConversionResult("", "worker", status=ERROR, warnings=[message], error_code=code),
                False,
                None,
            )
        log.warning("convert_timeout path=%s pool=%s seconds=%s", path, self.name, timeout)
        worker.kill()
        return (
            ConversionResult(
                "",
                "timeout",
                status=TIMEOUT,
                warnings=[f"exceeded {int(timeout)} s"],
                error_code="convert_timeout",
            ),
            False,
            None,
        )

    def _start_timeout(self, worker: _Worker, path: Path) -> ConversionResult:
        log.error(
            "convert_worker_start_timeout path=%s pool=%s seconds=%s",
            path,
            self.name,
            self.start_timeout,
        )
        worker.kill()
        return ConversionResult(
            "",
            "worker",
            status=ERROR,
            warnings=[f"worker not ready in {int(self.start_timeout)} s"],
            error_code="convert_worker_start_timeout",
        )


class PersistentPool(BoundedPool):
    """Long-lived worker processes for the ingest worker's jobs: Docling and PaddleOCR load
    once per process, not once per document (PayCore's design; A-04a-0020 measured 66 s of a
    131 s ingest in a freshly spawned process). A timeout, a crash or a full address
    space replaces the process.

    320b: `size` processes at most (`grow`, from a data source's `parallel_documents`): a file
    takes an idle process, a new one while fewer than `size` exist, or waits. A process is started
    only when every other one is busy, and none is stopped while the pool lives: each holds its
    models (memory: `size` times a process's peak, docs/kurulum.md)."""

    def __init__(
        self,
        timeout: float,
        name: str,
        target: str,
        limits: Limits = NO_LIMITS,
        start_timeout: float = DEFAULT_START_TIMEOUT,
    ):
        super().__init__(
            size=1,
            timeout=timeout,
            name=name,
            target=target,
            limits=limits,
            start_timeout=start_timeout,
        )
        self._idle: list[_Worker] = []
        self._busy: list[_Worker] = []
        self._starting = 0
        self._free = threading.Condition()

    @property
    def _worker(self) -> _Worker | None:
        """The process of a pool of one (the tests before 320b read it)."""
        with self._free:
            workers = [*self._idle, *self._busy]
        return workers[0] if workers else None

    def grow(self, size: int) -> None:
        with self._free:
            self.size = max(self.size, size)
            self._free.notify_all()

    def pids(self) -> list[int]:
        with self._free:
            return [w.process.pid for w in (*self._idle, *self._busy)]

    def convert(self, path: Path) -> ConversionResult:
        taken = self._take()
        after: _Worker | None = None
        try:
            result, after = self._convert(taken, path)
        except BaseException:
            taken.kill()  # never left behind half way through a file
            raise
        finally:
            self._give_back(taken, after)
        return result

    def _take(self) -> _Worker:
        with self._free:
            while not self._idle and len(self._busy) + self._starting >= self.size:
                self._free.wait()
            if self._idle:
                worker = self._idle.pop()
                self._busy.append(worker)
                return worker
            self._starting += 1
        try:
            worker = _Worker(self.target, f"{self.name}-worker", self.limits)
        finally:
            with self._free:
                self._starting -= 1
                self._free.notify()
        with self._free:
            self._busy.append(worker)
        return worker

    def _give_back(self, taken: _Worker, after: _Worker | None) -> None:
        """`after` is the process for the next file: `taken`, its replacement, or None (lost)."""
        with self._free:
            if taken in self._busy:
                self._busy.remove(taken)
            if after is not None and after.process.is_alive():
                self._idle.append(after)
            self._free.notify()

    def close(self) -> None:
        with self._free:
            workers = [*self._idle, *self._busy]
            self._idle, self._busy = [], []
        for worker in workers:
            worker.stop()
