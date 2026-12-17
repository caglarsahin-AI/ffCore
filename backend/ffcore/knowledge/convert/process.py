"""What a converter process knows about itself (FOLLOWUP-337): its thread count, whether this
file may have a layout read, and where it says that a layout read started and finished.

A layout read is Docling or pymupdf4llm on a PDF with a text layer: the slow, model-driven part.
The worker (workers._worker_main) sets these; in a process that is no worker (tests, CLI) the
layout read is allowed, nothing is reported and the libraries keep their own thread defaults.
"""

import os
from collections.abc import Callable

LAYOUT_STARTED = "layout_started"
LAYOUT_FINISHED = "layout_finished"
# Every library the converters load reads one of these when it starts its thread pools: torch and
# OpenMP, MKL, OpenBLAS, numexpr, Apple Accelerate, Docling's AcceleratorOptions. onnxruntime
# (pymupdf4llm's layout model) reads none of them: see _size_onnxruntime.
THREAD_VARIABLES = (
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
    "DOCLING_NUM_THREADS",
)

_threads: int | None = None
_layout = True
_report: Callable[..., None] | None = None


def set_threads(count: int | None) -> None:
    """Before the converters are imported: a pool already started keeps its size."""
    global _threads
    _threads = count
    if count is None:
        return
    for name in THREAD_VARIABLES:
        os.environ[name] = str(count)
    _size_onnxruntime(count)


def _size_onnxruntime(count: int) -> None:
    """onnxruntime sizes a session's pool by the machine's cores unless its options say otherwise
    (measured: pymupdf4llm used about four cores with OMP_NUM_THREADS=2). In a converter process
    every session that did not choose a size gets `count`."""
    try:
        import onnxruntime as ort
    except ImportError:
        return
    session = ort.InferenceSession
    if getattr(session, "_ffcore_threads", None) is not None:
        session._ffcore_threads = count
        return
    original = session.__init__

    def __init__(self, path_or_bytes, sess_options=None, *args, **kwargs):
        options = sess_options if sess_options is not None else ort.SessionOptions()
        if options.intra_op_num_threads == 0:
            options.intra_op_num_threads = session._ffcore_threads
        original(self, path_or_bytes, options, *args, **kwargs)

    session.__init__ = __init__
    session._ffcore_threads = count


def threads() -> int | None:
    return _threads


def set_job(*, layout: bool, report: Callable[..., None] | None) -> None:
    global _layout, _report
    _layout, _report = layout, report


def layout_allowed() -> bool:
    return _layout


def layout_started(step: str) -> None:
    """`step`: docling or pymupdf4llm, named in the warning when the read is stopped."""
    if _report is not None:
        _report(LAYOUT_STARTED, step)


def layout_finished() -> None:
    if _report is not None:
        _report(LAYOUT_FINISHED)
