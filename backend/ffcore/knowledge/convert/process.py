"""What a converter process knows about itself (FOLLOWUP-337): its thread count, whether this
file may use Docling, and where it says that Docling started and finished.

The worker (workers._worker_main) sets these; in a process that is no worker (tests, CLI) Docling
is allowed, nothing is reported and the libraries keep their own thread defaults.
"""

import os
from collections.abc import Callable

DOCLING_STARTED = "docling_started"
DOCLING_FINISHED = "docling_finished"
# Every library the converters load reads one of these when it starts its thread pools: torch and
# OpenMP, MKL, OpenBLAS, numexpr, Apple Accelerate, Docling's AcceleratorOptions.
THREAD_VARIABLES = (
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
    "DOCLING_NUM_THREADS",
)

_threads: int | None = None
_docling = True
_report: Callable[[str], None] | None = None


def set_threads(count: int | None) -> None:
    """Before the converters are imported: a pool already started keeps its size."""
    global _threads
    _threads = count
    if count is None:
        return
    for name in THREAD_VARIABLES:
        os.environ[name] = str(count)


def threads() -> int | None:
    return _threads


def set_job(*, docling: bool, report: Callable[[str], None] | None) -> None:
    global _docling, _report
    _docling, _report = docling, report


def docling_allowed() -> bool:
    return _docling


def docling_started() -> None:
    if _report is not None:
        _report(DOCLING_STARTED)


def docling_finished() -> None:
    if _report is not None:
        _report(DOCLING_FINISHED)
