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

FOLLOWUP-337: a worker sets its thread count (Limits.threads) before it imports a converter, so
the CPU limit can be counted from it. On a text-layer PDF the worker says when its layout read
(Docling, then pymupdf4llm) starts and finishes; the layout read gets `layout_timeout` seconds from
the file's start, both tools together. Stopped there (that time, the CPU limit or the file's
timeout), the PDF's text layer is read in a new worker, in
what is left of the file's `timeout`, the new worker's start included; the result says so in its
warnings. A file that never started a layout read (a scan, a PDF over pdf.LAYOUT_MAX_PAGES, any
other format) has no such second read.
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

from ffcore.knowledge.convert import process
from ffcore.knowledge.convert.types import ERROR, TIMEOUT, ConversionResult

log = logging.getLogger("ffcore.knowledge.convert")

Target = Callable[[Path, float], ConversionResult]
OnStart = Callable[[Path], None]
OnResult = Callable[[Path, ConversionResult, float], None]


@dataclass(frozen=True)
class Limits:
    memory_mb: int | None = None
    cpu_seconds: int | None = None
    threads: int | None = None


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
# Why a layout read was stopped (FOLLOWUP-337): only these give the PDF its text-layer read.
LAYOUT_STOPS = frozenset({"convert_layout_timeout", "convert_cpu_limit", "convert_timeout"})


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
    # Before the imports: the libraries size their thread pools when they load (FOLLOWUP-337).
    process.set_threads(limits.threads)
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
        path, deadline, layout = job
        process.set_job(layout=layout, report=lambda *stage: conn.send(stage))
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

    def kill_group(self) -> None:
        """SIGKILL to the process group (setsid in `_worker_main`), children a converter started
        included. Only before the leader is reaped: alive or a zombie, its pid is still its own
        (R-339-0005 MINOR-1)."""
        pid = self.process.pid
        if pid is not None and hasattr(os, "killpg"):
            with contextlib.suppress(OSError):
                os.killpg(pid, getattr(signal, "SIGKILL", signal.SIGTERM))

    def kill(self) -> None:
        if self.process.exitcode is not None:
            # Already reaped (stop() joined it): its pid may be another process's by now.
            self.conn.close()
            return
        self.kill_group()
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
        layout_timeout: float | None = None,
    ):
        self.size = max(1, size)
        self.timeout = timeout
        self.name = name
        self.target = target
        self.limits = limits
        self.start_timeout = start_timeout
        # None: the layout read has the file's whole time and nothing is read a second time.
        self.layout_timeout = layout_timeout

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
        result, crowded, worker, step = self._one(worker, path, self.timeout)
        if step is not None and result.error_code in LAYOUT_STOPS and self.layout_timeout:
            return self._text_layer(path, result, step, started)
        blamed = result.status == ERROR and (crowded or result.error_code in PROCESS_FAILURES)
        if blamed and not fresh:
            self._replaced(worker, result)
            worker = self._spawn()
            # Both tries share the file's time, the layout time too (R-337-0001 MAJOR-1).
            left = max(self.timeout - (time.monotonic() - started), 1.0)
            first = result
            result, crowded, worker, step = self._owned(
                worker, lambda w: self._one(w, path, left, layout_from=started)
            )
            if step is not None and result.error_code in LAYOUT_STOPS and self.layout_timeout:
                earlier = [f"first try: {w}" for w in first.warnings]
                return self._text_layer(path, result, step, started, earlier)
            if result.status == TIMEOUT:
                # Why the first try failed says more than that the rest of the time was short.
                notes = [f"second try: {w}" for w in result.warnings]
                result = replace(first, warnings=[*first.warnings, *notes])
        if crowded:
            self._replaced(worker, result)
            worker = None
        return result, worker

    def _text_layer(
        self,
        path: Path,
        stopped: ConversionResult,
        step: str,
        started: float,
        earlier: list[str] | None = None,
    ):
        """The PDF's text layer in a new worker, in what is left of the file's time. `earlier`:
        what an earlier try of the file said, kept after the note."""
        seconds = (
            f" after {int(self.layout_timeout)} s"
            if stopped.error_code == "convert_layout_timeout"
            else ""
        )
        note = f"layout stopped: {stopped.error_code} in {step}{seconds}; read from the text layer"
        log.warning(
            "convert_layout_stopped path=%s pool=%s step=%s code=%s",
            path,
            self.name,
            step,
            stopped.error_code,
        )

        def left() -> float:
            return self.timeout - (time.monotonic() - started)

        notes = [note, *(earlier or [])]

        def timed_out() -> ConversionResult:
            return ConversionResult(
                "",
                "timeout",
                status=TIMEOUT,
                warnings=[*notes, f"exceeded {int(self.timeout)} s"],
                error_code="convert_timeout",
            )

        if left() <= 0:
            return timed_out(), None
        worker = self._spawn()
        # Its start has its own limit and its own code (R-337-0001 MINOR-3), within the file's time.
        try:
            ready = self._owned(
                worker, lambda w: w.wait_ready(min(self.start_timeout, max(left(), 0.0)))
            )
        except (EOFError, OSError) as exc:
            result = self._died(worker, path, exc)
            return replace(result, warnings=[*notes, *result.warnings]), None
        if not ready or left() <= 0:
            if left() > 0:
                result = self._start_timeout(worker, path)
                return replace(result, warnings=[*notes, *result.warnings]), None
            worker.kill()
            return timed_out(), None
        result, crowded, worker, _ = self._owned(
            worker, lambda w: self._one(w, path, left(), layout=False)
        )
        result = replace(result, warnings=[*notes, *result.warnings])
        if crowded:
            self._replaced(worker, result)
            worker = None
        return result, worker

    def _spawn(self) -> _Worker:
        """A new process for a file's second try or its text-layer read."""
        return _Worker(self.target, f"{self.name}-worker", self.limits)

    @staticmethod
    def _owned(worker: _Worker, step):
        """`step(worker)` for a process `_spawn` started: it is in no list of the pool, so an
        error other than the pipe's (EOFError, OSError: the caller's `_died`) stops it here
        instead of leaving it alive outside the budget (R-339-0005 NIT-1)."""
        try:
            return step(worker)
        except (EOFError, OSError):
            raise
        except BaseException:
            worker.kill()
            raise

    def _replaced(self, worker: _Worker | None, result: ConversionResult) -> None:
        log.warning(
            "convert_worker_replaced pool=%s after=%s", self.name, result.error_code or "full"
        )
        if worker is not None:
            worker.stop()

    def _one(
        self,
        worker: _Worker,
        path: Path,
        timeout: float,
        layout: bool = True,
        layout_from: float | None = None,
    ):
        """(result, crowded, worker for the next file, the layout step the file was in or None).
        The layout time counts from `layout_from` (the file's start, on a second try), else from
        when the file is sent."""
        worker.files += 1
        step: str | None = None
        try:
            if not worker.wait_ready(self.start_timeout):
                return self._start_timeout(worker, path), False, None, None
            sent = time.monotonic()
            end = sent + timeout
            layout_start = sent if layout_from is None else layout_from
            layout_end = layout_start + self.layout_timeout if self.layout_timeout else end
            worker.conn.send((str(path), time.time() + timeout, layout))
            while True:
                until = min(end, layout_end) if step is not None else end
                if not worker.conn.poll(max(until - time.monotonic(), 0.0)):
                    break
                message = worker.conn.recv()
                if message[0] == process.LAYOUT_STARTED:
                    step = message[1]
                elif message[0] == process.LAYOUT_FINISHED:
                    step = None
                else:
                    return *message, worker, None
        except (EOFError, OSError) as exc:
            return self._died(worker, path, exc), False, None, step
        worker.kill()
        if step is not None and layout_end < end:
            log.warning(
                "convert_layout_timeout path=%s pool=%s step=%s seconds=%s",
                path,
                self.name,
                step,
                self.layout_timeout,
            )
            result = ConversionResult(
                "",
                "timeout",
                status=TIMEOUT,
                warnings=[f"{step} exceeded the layout time {int(self.layout_timeout)} s"],
                error_code="convert_layout_timeout",
            )
            return result, False, None, step
        log.warning("convert_timeout path=%s pool=%s seconds=%s", path, self.name, timeout)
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
            step,
        )

    def _died(self, worker: _Worker, path: Path, exc: BaseException) -> ConversionResult:
        """A worker whose pipe closed: killed by its CPU limit, or dead for another reason."""
        worker.kill_group()  # before join reaps the leader (R-339-0005 MINOR-1)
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
        return ConversionResult("", "worker", status=ERROR, warnings=[message], error_code=code)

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


class PoolClosed(RuntimeError):
    """convert() on a pool that was closed meanwhile (R-339-0002): no process is started for it,
    the caller asks for the current pool instead."""

    code = "convert_pool_closed"

    def __init__(self, name: str) -> None:
        super().__init__(f"{self.code}: converter pool {name} was closed; use the current pool")


class ProcessBudget:
    """How many converter processes may be alive at once, across this process's pools
    (R-339-0004): each holds its models, and WORKER_MEM_LIMIT is sized for this many. A pool takes
    a place before it starts a process and gives it back when that process ends; a pool that
    replaces another waits for the old pool's files in flight instead of adding to them."""

    def __init__(self, limit: int = 1):
        self.limit, self.used = max(1, limit), 0
        self._changed = threading.Condition()

    def raise_to(self, limit: int) -> None:
        with self._changed:
            self.limit = max(self.limit, limit)
            self._changed.notify_all()

    def take(self, give_up: Callable[[], bool]) -> bool:
        """A place for one more process; False when `give_up()` says so while waiting."""
        with self._changed:
            while self.used >= self.limit:
                if give_up():
                    return False
                self._changed.wait(0.2)
            self.used += 1
            return True

    def give_back(self) -> None:
        with self._changed:
            self.used -= 1
            self._changed.notify_all()


class PersistentPool(BoundedPool):
    """Long-lived worker processes for the ingest worker's jobs: Docling and PaddleOCR load
    once per process, not once per document (PayCore's design; A-04a-0020 measured 66 s of a
    131 s ingest in a freshly spawned process). A timeout, a crash or a full address
    space replaces the process.

    320b: `size` processes at most (the ingest worker's documents at once, part of its pool key):
    a file takes an idle process, a new one while fewer than `size` exist, or waits. A process is
    started only when every other one is busy, and none is stopped while the pool lives: each
    holds its models (memory: `size` times a process's peak, docs/kurulum.md).

    0.2.6 (R-339-0003, R-339-0004): `closed` holds for every process slot. A closed pool starts
    no process: not for a new file, not for one waiting for a free process, not for a file's
    second try or its text-layer read (PoolClosed; the caller asks for the current pool).
    close() stops the idle processes and returns; a file in flight finishes with the values it
    started with, and its process is stopped when it is given back. `budget` (shared by the
    ingest worker's pools) keeps the processes alive across pools to its limit, also while a
    new pool replaces an old one. A process starts outside the locks: its models load without
    holding other files."""

    def __init__(
        self,
        timeout: float,
        name: str,
        target: str,
        limits: Limits = NO_LIMITS,
        start_timeout: float = DEFAULT_START_TIMEOUT,
        layout_timeout: float | None = None,
        size: int = 1,
        budget: ProcessBudget | None = None,
    ):
        super().__init__(
            size=size,
            timeout=timeout,
            name=name,
            target=target,
            limits=limits,
            start_timeout=start_timeout,
            layout_timeout=layout_timeout,
        )
        self._idle: list[_Worker] = []
        self._busy: list[_Worker] = []
        self._starting = 0
        self._free = threading.Condition()
        self.closed = False
        self._budget = budget if budget is not None else ProcessBudget(self.size)

    @property
    def _worker(self) -> _Worker | None:
        """The process of a pool of one (the tests before 320b read it)."""
        with self._free:
            workers = [*self._idle, *self._busy]
        return workers[0] if workers else None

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

    def _spawn(self) -> _Worker:
        with self._free:
            if self.closed:
                # A new process here would belong to no one: nobody closes it again.
                raise PoolClosed(self.name)
        return super()._spawn()

    def _take(self) -> _Worker:
        with self._free:
            while True:
                if self.closed:
                    # A new process here would belong to no one: nobody closes it again.
                    raise PoolClosed(self.name)
                if self._idle or len(self._busy) + self._starting < self.size:
                    break
                self._free.wait()
            if self._idle:
                worker = self._idle.pop()
                self._busy.append(worker)
                return worker
            self._starting += 1
        if not self._budget.take(lambda: self.closed):
            with self._free:
                self._starting -= 1
                self._free.notify_all()
            raise PoolClosed(self.name)
        try:
            worker = _Worker(self.target, f"{self.name}-worker", self.limits)
        except BaseException:
            self._budget.give_back()
            with self._free:
                self._starting -= 1
                self._free.notify_all()
            raise
        with self._free:
            self._starting -= 1
            self._free.notify_all()
            closed = self.closed
            if not closed:
                self._busy.append(worker)
        if closed:
            worker.kill()
            self._budget.give_back()
            raise PoolClosed(self.name)
        return worker

    def _give_back(self, taken: _Worker, after: _Worker | None) -> None:
        """`after` is the process for the next file: `taken`, its replacement, or None (lost)."""
        with self._free:
            if taken in self._busy:
                self._busy.remove(taken)
            kept = after is not None and after.process.is_alive() and not self.closed
            if kept:
                self._idle.append(after)
            self._free.notify_all()
        if not kept:
            # Lost, or back to a closed pool (R-339-0004 MAJOR-1): its place is free at once.
            if after is not None:
                after.stop()
            self._budget.give_back()

    def close(self) -> None:
        """Refuses new files and stops the idle processes; files in flight finish and stop
        theirs when they are given back (no wait here: R-339-0004 NIT-3)."""
        with self._free:
            self.closed = True
            self._free.notify_all()  # files waiting for a process are refused
            workers, self._idle = self._idle, []
        for worker in workers:
            worker.stop()
            self._budget.give_back()
