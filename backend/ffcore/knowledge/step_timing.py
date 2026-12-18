"""326: how long each step of one document's ingest took, behind `INGEST_STEP_TIMING`.

Off (the default) nothing is measured: `step` only finds no document at work. On, every document
gets one log line when it is done, in milliseconds per step:

    ingest_steps document=<id> convert_ms= mask_ms= chunk_ms= embed_ms= db_ms= vector_ms= group=

Ids and numbers only, never a file name, a title or text. `embed_ms` is the document's own calls
into the embedding service; a cross-document group call (327) is not divided among its documents
by their number of chunks: it has its own line (`ingest_embed_group`) with the group's id, its
time and the documents in it, and each of these documents names the group in `group=`.
"""

import logging
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from ffcore.core.config import Settings

log = logging.getLogger("ffcore.knowledge.ingest")

STEPS = ("convert", "mask", "chunk", "embed", "db", "vector")


class Steps:
    """The milliseconds of one document, step by step."""

    def __init__(self, document_id: uuid.UUID) -> None:
        self.document_id = document_id
        self.ms = dict.fromkeys(STEPS, 0.0)


_current: ContextVar[Steps | None] = ContextVar("ingest_steps", default=None)


def start(settings: Settings, document_id: uuid.UUID) -> Steps | None:
    """A new measurement for the document, or None when the setting is off."""
    # getattr: stand-in settings of older tests have no such field (off for them).
    return Steps(document_id) if getattr(settings, "ingest_step_timing", False) else None


def current() -> Steps | None:
    return _current.get()


@contextmanager
def active(steps: Steps | None) -> Iterator[None]:
    """The steps inside count for `steps` (nothing when None). A thread started with
    `asyncio.to_thread` inside sees it as well."""
    if steps is None:
        yield
        return
    token = _current.set(steps)
    try:
        yield
    finally:
        _current.reset(token)


@contextmanager
def step(name: str) -> Iterator[None]:
    steps = _current.get()
    if steps is None:
        yield
        return
    began = time.perf_counter()
    try:
        yield
    finally:
        steps.ms[name] += (time.perf_counter() - began) * 1000


def emit(steps: Steps | None, group: str | None = None) -> None:
    """The document's line; nothing when the setting is off."""
    if steps is None:
        return
    parts = " ".join(f"{name}_ms={round(steps.ms[name])}" for name in STEPS)
    log.info("ingest_steps document=%s %s group=%s", steps.document_id, parts, group or "-")


def emit_group(
    settings: Settings,
    group: str,
    *,
    texts: int,
    requests: int,
    failed: int,
    embed_ms: float,
    prepare_ms: float,
    documents: list[uuid.UUID],
) -> None:
    """A group call's line (327): its own time, never divided among its documents."""
    if not getattr(settings, "ingest_step_timing", False):
        return
    log.info(
        "ingest_embed_group group=%s texts=%d requests=%d failed=%d embed_ms=%d prepare_ms=%d"
        " documents=%s",
        group, texts, requests, failed, round(embed_ms), round(prepare_ms),
        ",".join(str(d) for d in documents),
    )  # fmt: skip
