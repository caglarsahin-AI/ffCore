"""Ingest: raw → silver → gold for one document (brief 04 pipeline steps 1-9, D1-D3, D5).

Adapted from PayCore `ingest/sync.py` (run_silver/run_gold: Kapı 0-2, attachments with
`Ek: <file>` breadcrumbs, `_reuse_vectors`, `flag_truncated`) for the Postgres model:
  raw    data/storage/raw/{project}/{kb}/{source}/{document}/original.<ext>  (never user paths)
  silver data/storage/silver/{project}/{kb}/{source}/{document}.md + YAML frontmatter
  gold   chunks (text + vector) in Postgres and the selected vector store
Every elimination is a gate status with a reason; nothing is dropped silently (ARCH-06).
The worker never loads the embedding model: it asks the API (`POST /internal/embed`, C10).
"""

import asyncio
import atexit
import contextlib
import functools
import hashlib
import itertools
import logging
import re
import threading
import time
import uuid
from collections import Counter
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, BinaryIO, Protocol

import yaml
from sqlalchemy import and_, delete, func, literal, or_, select, tuple_, update

from ffcore.core import db, installation_settings
from ffcore.core.config import CONVERT_CPU_LIMIT_FACTOR, Settings, get_settings
from ffcore.knowledge import (
    ahead,
    gates,
    ingest_mask,
    jobs,
    ner_store,
    raw_staging,
    scope,
    step_timing,
)
from ffcore.knowledge.chunking import (
    BREADCRUMB_SEPARATOR,
    ChunkingError,
    ChunkMemo,
    ChunkSettings,
    chunk_markdown,
)
from ffcore.knowledge.convert import pipeline as convert_pipeline
from ffcore.knowledge.convert.types import CONVERTED, ERROR, TIMEOUT, ConversionResult
from ffcore.knowledge.convert.workers import Limits, PersistentPool, PoolClosed, ProcessBudget
from ffcore.knowledge.embed import Embeddings, get_embedder, token_counter
from ffcore.knowledge.embed_group import (
    EmbeddingPaused,
    GroupEmbedClient,
    Later,
    Outcome,
    SliceClock,
    Window,
    settle,
)
from ffcore.knowledge.mail_clean import MAIL_METHODS, Cleaned, MailCleaner
from ffcore.knowledge.normalize import clean_markdown, normalizer_config_id, storable
from ffcore.knowledge.store import NewChunk, PgKnowledgeStore, sparse_to_json, text_hash
from ffcore.knowledge.vectorstore.base import VectorRecord, VectorStore, VectorStoreError
from ffcore.models.knowledge import Attachment, Chunk, Document, KnowledgeBase
from ffcore.models.sources import SourceItem

log = logging.getLogger("ffcore.knowledge.ingest")

UPLOAD_SOURCE = "upload"
_EXT = re.compile(r"^[a-z0-9]{1,10}$")


# --- embedding clients: the API embeds in process, the worker asks the API ---


class EmbedClient(Protocol):
    model: str

    async def embed(self, texts: list[str]) -> Embeddings: ...


class LocalEmbedClient:
    """In the API process (and tests): the process-wide embedder behind its model lock."""

    def __init__(self, settings: Settings, embedder=None):
        self._embedder = embedder or get_embedder(settings)
        self.model = self._embedder.model

    async def embed(self, texts: list[str]) -> Embeddings:
        return await asyncio.to_thread(self._embedder.encode, texts)


class HttpEmbedClient:
    """In the ingest worker: POST /internal/embed with the service token (SafeOutboundClient)."""

    def __init__(self, settings: Settings):
        self._settings = settings
        self.model = settings.embed_model

    async def embed(self, texts: list[str]) -> Embeddings:
        from ffcore.core.auth import service_authorization
        from ffcore.core.egress import EgressTimeout, SafeOutboundClient

        timeout = EgressTimeout(connect=5, read=600, total=900)
        async with SafeOutboundClient(timeout=timeout, settings=self._settings) as client:
            response = await client.request(
                "POST",
                f"{self._settings.internal_api_url.rstrip('/')}/internal/embed",
                headers=service_authorization(self._settings),
                json={"texts": texts},
            )
        if response.status_code != 200:
            raise RuntimeError(f"internal embed failed: {response.status_code}")
        body = response.json()
        if body["model"] != self.model:
            raise RuntimeError(f"API embeds with {body['model']}, worker expects {self.model}")
        sparse = [{int(k): v for k, v in w.items()} for w in body["sparse"]]
        return Embeddings(body["dense"], sparse, body["truncated"])


# --- conversion: in a bounded worker process (timeout kill) or inline ---

Converter = Callable[[Path, str, Settings], ConversionResult]


_pools: dict[tuple[int, int, Limits, int, int], PersistentPool] = {}
# R-339-0001: files converted in parallel threads (320b) read and replace `_pools` one at a time;
# without it two threads with a new value each make a process and one is left an orphan.
_pools_lock = threading.Lock()
# R-339-0002: when each pool key's values were last read (file_settings), in reading order. A
# file whose value was read before a newer one does not replace the newer pool: no 4-6-4 flip.
_reads = itertools.count(1)
_read_at: dict[tuple[int, int, Limits, int, int], int] = {}
# 320b: how many converter processes this process may hold: the largest `parallel_documents` a
# run asked for. It is part of the pool key: a larger value makes a new pool that replaces the
# smaller one; it never shrinks (each process keeps its loaded models).
_converter_size = 1
# R-339-0004: the processes alive across the pools, old and new, stay within _converter_size.
_budget = ProcessBudget(1)


def want_converters(width: int) -> None:
    """A run converts up to `width` documents at once. The size is part of the pool key
    (R-339-0003): the next file's `_pool_for` makes the larger pool and closes the smaller one
    after its files."""
    global _converter_size
    with _pools_lock:
        _converter_size = max(_converter_size, min(max(width, 1), ahead.MAX_PARALLEL_DOCUMENTS))


def converter_size() -> int:
    return _converter_size


def close_pools() -> None:
    """Stop the long-lived converter processes (registered at exit: they are not daemons, so
    an exiting interpreter would otherwise wait for them forever)."""
    with _pools_lock:
        pools = list(_pools.values())
        _pools.clear()
    for pool in pools:
        pool.close()


atexit.register(close_pools)


def _pool_for(settings: Settings) -> PersistentPool:
    """This process's converter pool for these values; the one place a pool is made or replaced.

    FOLLOWUP-339: the thread count can change between files (the console value), and with it the
    CPU limit. A pool for other values is taken out and closed: a file it is still converting
    finishes with the value it started with, and its process is stopped then; the idle ones at
    once. The dictionary is read and changed under `_pools_lock`; the close runs outside it
    (R-339-0001) and does not wait (R-339-0004). The new pool's processes load the models again
    (about a minute, once per change) and, with `_budget`, never outnumber `_converter_size`
    together with the old pool's files in flight. The documents at once (320b) are in the key.
    """
    key = _pool_key(settings)
    timeout, start_timeout, limits, layout_timeout, size = key
    with _pools_lock:
        _budget.raise_to(size)
        pool = _pools.get(key)
        replaced = []
        newer = [k for k in _pools if _read_at.get(k, 0) > _read_at.get(key, 0)]
        if pool is None and newer:
            # Read before the value in use now: the newer value wins, this file converts with it.
            log.info("convert_pool_kept threads=%s newer=%s", limits.threads, newer[0][2].threads)
            return _pools[newer[0]]
        if pool is None:
            replaced = [_pools.pop(k) for k in [k for k in _pools if k != key]]
            pool = _pools[key] = PersistentPool(
                timeout=timeout,
                name="ingest",
                target=convert_pipeline.CONVERT_TARGET,
                limits=limits,
                start_timeout=start_timeout,
                layout_timeout=layout_timeout,
                size=size,
                budget=_budget,
            )
    for old in replaced:
        log.info("convert_pool_replaced threads=%s", settings.convert_threads)
        old.close()
    return pool


def _pool_key(settings: Settings) -> tuple[int, int, Limits, int, int]:
    limits = Limits(
        settings.convert_memory_limit_mb,
        settings.convert_cpu_limit_effective,
        threads=settings.convert_threads,
    )
    return (
        settings.convert_timeout_seconds,
        settings.convert_worker_start_timeout_seconds,
        limits,
        settings.convert_layout_timeout_seconds,
        _converter_size,  # 320b: documents converted at once (R-339-0003)
    )


def _note_read(settings: Settings) -> None:
    with _pools_lock:
        _read_at[_pool_key(settings)] = next(_reads)


def convert_bounded(path: Path, filename: str, settings: Settings) -> ConversionResult:
    """Convert in this process's long-lived worker (timeout kill, models loaded once).

    A pool another file's newer value closed between `_pool_for` and `convert` refuses
    (PoolClosed): the current pool is asked for once more. Closed again, the file fails with
    convert_pool_closed; no endless retry (R-339-0002)."""
    try:
        return _pool_for(settings).convert(path)
    except PoolClosed:
        log.info("convert_pool_closed retry=1 threads=%s", settings.convert_threads)
    try:
        return _pool_for(settings).convert(path)
    except PoolClosed as exc:
        # NIT-1 (R-339-0003): the document fails with the code, like any other conversion error.
        log.error("convert_pool_closed retry=2 threads=%s", settings.convert_threads)
        return ConversionResult(
            "", "worker", status=ERROR, warnings=[str(exc)], error_code=exc.code
        )


async def file_settings(session, settings: Settings, convert: Converter) -> Settings:
    """The settings one file is converted with (FOLLOWUP-339): the thread count in effect, read
    right before the conversion, so a value saved in the console counts from the next file.

    Only the bounded converter has a thread count to set; convert_inline and test converters run
    in this process and read nothing. A value that cannot be read fails the file loudly: the
    environment's value is not used instead, it is not what the administrator chose. An invalid
    stored value (installation_setting_invalid) is logged with its reason; the callers record
    it on the document or attachment. A database that does not answer is raised as it is."""
    if convert is not convert_bounded:
        return settings
    try:
        threads = await installation_settings.convert_threads(session, settings)
    except installation_settings.InstallationSettingInvalid as exc:
        log.error("%s", exc)
        raise
    except Exception as exc:
        log.error("convert_threads_unreadable error=%s", type(exc).__name__)
        raise
    log.info("convert_threads value=%s source=%s", threads.value, threads.source)
    used = installation_settings.applied(settings, threads)
    _note_read(used)
    return used


def log_convert_settings(settings: Settings) -> None:
    """The converter values in effect, at the ingest worker's start (FOLLOWUP-337)."""
    log.info(
        "convert_settings convert_threads=%s convert_cpu_limit_seconds=%s source=%s "
        "convert_timeout_seconds=%s convert_layout_timeout_seconds=%s",
        settings.convert_threads,
        settings.convert_cpu_limit_effective,
        settings.convert_cpu_limit_source,
        settings.convert_timeout_seconds,
        settings.convert_layout_timeout_seconds,
    )
    computed = settings.convert_cpu_limit_computed
    if settings.convert_cpu_limit_effective < computed:
        log.warning(
            "convert_cpu_limit_below_computed explicit=%s computed=%s timeout=%s threads=%s "
            "factor=%s",
            settings.convert_cpu_limit_effective,
            computed,
            settings.convert_timeout_seconds,
            settings.convert_threads,
            CONVERT_CPU_LIMIT_FACTOR,
        )


def convert_inline(path: Path, filename: str, settings: Settings) -> ConversionResult:
    """Same converters in this process, without the kill guarantee: tests and CLI only."""
    return convert_pipeline.convert_one(path, time.time() + settings.convert_timeout_seconds)


# --- storage layout ---


def _root(settings: Settings) -> Path:
    return Path(settings.knowledge_storage_dir)


def raw_dir(settings: Settings, document: Document, source: str = UPLOAD_SOURCE) -> Path:
    return (
        _root(settings)
        / "raw"
        / str(document.project_id)
        / str(document.kb_id)
        / source
        / str(document.id)
    )


def silver_path(settings: Settings, document: Document, source: str = UPLOAD_SOURCE) -> Path:
    return (
        _root(settings)
        / "silver"
        / str(document.project_id)
        / str(document.kb_id)
        / source
        / f"{document.id}.md"
    )


def _raw_name(filename: str) -> str:
    # The stored name is ours; only a sane extension survives from the user's name, so the
    # router can still see it.
    ext = scope.extension(filename)
    return f"original.{ext}" if _EXT.match(ext) else "original"


# --- failures (04-8) ---

# An attachment not started because its document's attachments used up jobs.ATTACHMENTS_S.
ATTACHMENT_BUDGET = "attachment_budget"
INSTALLATION_SETTING_INVALID = installation_settings.INVALID

# A run stops after this many documents in a row that failed because of the vector store or the
# embedding service: the next ones would only fail the same way (BUG-299).
MAX_INFRASTRUCTURE_ERRORS = 5

# 327 (R-327-0001 MAJOR-2): a document whose silver was made but whose gold was still waiting for
# its embedding group when those errors stopped the run. It is `failed` with this code, counted,
# and taken again by the next run.
RUN_STOPPED = "run_stopped"


async def stopped_before_gold(document_id: uuid.UUID) -> None:
    """The row of a document the run gave up before its gold."""
    await _set_status(
        document_id,
        "failed",
        f"{RUN_STOPPED}: {MAX_INFRASTRUCTURE_ERRORS} errors in a row stopped the run before gold",
    )


# 347: a document between silver and a whole gold. A carried one (`EmbeddingPaused`) is in one of
# these until a later slice finishes it; search does not see it.
HALF_DONE = ("gated", "chunking", "embedding")


async def give_up_carried(session, document_ids) -> list[uuid.UUID]:
    """347: a run ended, or another took its place, while these documents waited for the rest of
    their vectors: `failed` with `RUN_STOPPED`, so none stays half done unsaid. One that another
    job finished or took meanwhile is left alone. Returns the ones marked; the caller commits."""
    if not document_ids:
        return []
    marked = await session.scalars(
        update(Document)
        .where(Document.id.in_(list(document_ids)), Document.status.in_(HALF_DONE))
        .values(
            status="failed",
            error=f"{RUN_STOPPED}: the run ended before the document had all its vectors",
        )
        .returning(Document.id)
        .execution_options(synchronize_session=False)
    )
    found = list(marked.all())
    for document_id in found:
        log.error("ingest document=%s code=%s", document_id, RUN_STOPPED)
    return found


async def half_done(document_id: uuid.UUID) -> tuple[bool, str]:
    """Whether gold can go on from the document's silver, and its status."""
    async with db.session_scope() as session:
        document = await session.get(Document, document_id)
        going_on = document.status in HALF_DONE and document.silver_path is not None
        return going_on and document.deleted_at is None, document.status


class EmbeddingFailed(RuntimeError):
    """The embedding call failed; its message is the type of the error, which is the cause."""

    code = "embedding_failed"


class DocumentFailed(Exception):
    """A document that ended `failed` or `timeout`, for the run that counts it. Its own row holds
    the message. `infrastructure`: not the document's fault, the next run should take it again."""

    def __init__(self, code: str, *, infrastructure: bool) -> None:
        super().__init__(code)
        self.code = code
        self.infrastructure = infrastructure


def failure(exc: Exception) -> tuple[str, bool]:
    """The code of what stopped one document, and whether the infrastructure was the reason."""
    if isinstance(exc, DocumentFailed):
        return exc.code, exc.infrastructure
    if isinstance(exc, VectorStoreError | EmbeddingFailed):
        # A request the store refuses is about the document, not about the store (04-8 r1).
        return exc.code, exc.code != "vector_store_rejected"
    return "ingest_failed", False


@dataclass
class IngestReport:
    document_id: uuid.UUID
    status: str
    reused: int = 0
    embedded: int = 0
    # 04-8: why a `failed` or `timeout` document ended so.
    failure: DocumentFailed | None = None

    def checked(self) -> "IngestReport":
        """This report, or its failure raised."""
        if self.failure is not None:
            raise self.failure
        return self


STAGE_CHUNK_BYTES = 1024 * 1024


@dataclass(frozen=True)
class StagedUpload:
    """One uploaded file streamed to disk: hash and size of every byte; `path` is None when
    the file passed Kapı 0's size limit (nothing of it is kept)."""

    sha256: str
    size: int
    path: Path | None


def stage_upload(source: BinaryIO, filename: str, settings: Settings) -> StagedUpload:
    """Copy an upload in 1 MiB pieces (review r1 MAJOR-5): memory stays bounded and bytes
    past the size limit are hashed and counted, never written."""
    limit = scope.max_bytes(filename)
    staging = Path(settings.knowledge_storage_dir) / "staging"
    staging.mkdir(parents=True, exist_ok=True)
    path = staging / uuid.uuid4().hex
    digest, size = hashlib.sha256(), 0
    with path.open("wb") as out:
        while chunk := source.read(STAGE_CHUNK_BYTES):
            digest.update(chunk)
            size += len(chunk)
            if size <= limit:
                out.write(chunk)
    if size > limit:
        path.unlink()
        return StagedUpload(digest.hexdigest(), size, None)
    return StagedUpload(digest.hexdigest(), size, path)


async def register_upload(
    session,
    kb_id: uuid.UUID,
    *,
    filename: str,
    data: bytes | None = None,
    staged: StagedUpload | None = None,
    acl_roles: list[str],
    acl_users: list[uuid.UUID],
    created_by: str,
    settings: Settings,
    vector_store: VectorStore | None = None,
):
    """Pipeline step 1 for a manual upload: sha256, version, Kapı 0 (scope, size), raw file.

    The content is `data` (tests, small inputs) or a `staged` file (the API). Kapı 0 runs before
    the raw write: a refused file is recorded with its reason and never stored (r1 MAJOR-5).

    An ACL change of an existing document is pushed to `vector_store` before this returns,
    also when the bytes are unchanged and nothing is re-indexed (review r1 MAJOR-1). A store
    failure raises: the caller's transaction (and the ACL change) is rolled back, fail-loud.
    """
    try:
        return await _register(
            session,
            kb_id,
            filename,
            data,
            staged,
            acl_roles,
            acl_users,
            created_by,
            settings,
            vector_store,
        )
    finally:
        if staged is not None and staged.path is not None:
            staged.path.unlink(missing_ok=True)


async def _register(
    session,
    kb_id,
    filename,
    data,
    staged,
    acl_roles,
    acl_users,
    created_by,
    settings,
    vector_store,
):
    kb = await session.get(KnowledgeBase, kb_id)
    if data is not None:
        sha, size = hashlib.sha256(data).hexdigest(), len(data)
    else:
        sha, size = staged.sha256, staged.size
    previous = (
        await session.execute(
            select(Document.id, Document.acl_roles, Document.acl_users).where(
                Document.kb_id == kb_id,
                Document.filename == filename,
                Document.deleted_at.is_(None),
            )
        )
    ).first()
    document, outcome = await PgKnowledgeStore(session).register_upload(
        kb,
        filename=filename,
        sha256=sha,
        size=size,
        raw_path="",
        acl_roles=acl_roles,
        acl_users=acl_users,
        created_by=created_by,
    )
    if outcome != "unchanged":
        status, reason = scope.gate0_upload(filename, size)
        document.gate0_status, document.gate0_reason = status, reason
        document.status = "skipped" if status == "skipped" else "pending"
        if status != "skipped":
            target = raw_dir(settings, document) / _raw_name(filename)
            target.parent.mkdir(parents=True, exist_ok=True)
            if data is not None:
                target.write_bytes(data)
            else:
                staged.path.replace(target)
            document.raw_path = str(target)
    await session.flush()
    if previous is not None and vector_store is not None:
        before = (sorted(previous.acl_roles), sorted(map(str, previous.acl_users)))
        after = (sorted(acl_roles), sorted(map(str, acl_users)))
        if before != after:
            await vector_store.update_acl(kb_id, document.id, acl_roles, acl_users)
    # Server-side timestamps expire on flush; load them now, not lazily in sync code later.
    await session.refresh(document)
    return document, outcome


def _frontmatter(document: Document, kb: KnowledgeBase, convert_engine: str, breadcrumb: str):
    return {
        "document_id": str(document.id),
        "kb": kb.key,
        "breadcrumb": breadcrumb,
        "filename": document.filename,
        "acl_roles": list(document.acl_roles),
        "acl_users": [str(u) for u in document.acl_users],
        "gate0": [document.gate0_status, document.gate0_reason],
        "gate1": [document.gate1_status, document.gate1_reason],
        "gate2": [document.gate2_status, document.gate2_reason],
        "converter": convert_engine,
        "normalizer_config_id": document.normalizer_config_id,
    }


def _write_silver(path: Path, front: dict, body: str, raw_text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    header = yaml.safe_dump(front, allow_unicode=True, sort_keys=False)
    path.write_bytes(f"---\n{header}---\n\n{body}\n".encode())
    # text_raw: the converter's output before normalization, so a normalizer change re-runs
    # from here without converting again (brief D3). After it, the attachment texts the mail
    # cleaning changed, as they were before it (04-7). Masked as converted, before the cleaning: a
    # number broken by double spaces or tags is masked in the silver text only.
    path.with_suffix(".raw.md").write_bytes(raw_text.encode())


def remove_silver(silver_paths: list[str | None]) -> int:
    """FOLLOWUP-133: a deleted document's silver file and its text_raw go with it; raw stays
    (D3, the runbook removes raw). Returns the files removed; a missing file is not an error
    (a document that never reached silver has none)."""
    removed = 0
    for value in silver_paths:
        if not value:
            continue
        path = Path(value)
        for target in (path, path.with_suffix(".raw.md")):
            if target.exists():
                target.unlink()
                removed += 1
    return removed


def read_silver(path: Path) -> str:
    text = path.read_bytes().decode("utf-8")
    if text.startswith("---\n"):
        text = text.split("\n---\n", 1)[1]
    return text.strip()


def document_text_hash(body: str, attachments: list[tuple[str, str]]) -> str:
    """What makes two documents copies (Kapı 1 `duplicate_of`): the body and, when there are any,
    the texts of the usable attachments (04-6); their names and order are not content. Without an
    attachment it is the body's hash, as before."""
    if not attachments:
        return text_hash(body)
    parts = [text_hash(body), *sorted(text_hash(text) for _, text in attachments)]
    return text_hash("\n".join(parts))


async def _stored_attachments(session, document: Document) -> list[str]:
    """The attachment names of a document that is processed again without its caller naming them
    (a knowledge base reindex, a preset; FOLLOWUP-281), in the order of the first ingest, so that
    `Ek <n>` stays the same attachment. Asked in this order: the data source item that owns the
    raw directory, the staging meta beside the raw file (`ingest-raw`), the rows of the last
    conversion in this directory. An upload has none of them."""
    raw = Path(document.raw_path)
    item = await session.scalar(
        select(SourceItem).where(
            SourceItem.document_id == document.id, SourceItem.raw_path.is_not(None)
        )
    )
    if item is not None and raw.is_relative_to(Path(item.raw_path).parent):
        return list((item.acl_source or {}).get("attachments", []))
    listed = await asyncio.to_thread(raw_staging.listed_attachments, raw)
    if listed is not None:
        return listed
    rows = (await PgKnowledgeStore(session).attachments([document.id])).get(document.id, [])
    return [Path(r.raw_path).name for r in rows if Path(r.raw_path).parent == raw.parent]


def _without_mail_noise(
    mails: MailCleaner,
    text: str,
    quality: Callable[[str], gates.Verdict],
    *,
    is_mail: bool,
    searched: Callable[..., list[str]] | None = None,
) -> str | None:
    """04-7: the text without repeated quotes, signatures and notices; None when the record holds
    all of it already. Runs on masked text and before the gates. A short answer that the gate
    accepts only with its quotes keeps them, and a text the gate refuses anyway is left alone and
    takes no copy away. `searched` gives the chunks of a text that gold will search: the cleaning
    is taken back where a message that was searched would not be any more (r1)."""
    if quality(text)[0] == "skipped":
        return text

    def clean(cleaner: MailCleaner) -> Cleaned:
        return cleaner.mail(text) if is_mail else cleaner.record(text)

    def loses_content(done: Cleaned) -> bool:
        if not done.repeated and quality(done.text)[0] == "skipped":
            return True
        if searched is None or done.text == text:
            return False
        return mails.loses(done, searched(text), [] if done.repeated else searched(done.text))

    done = clean(mails)
    if loses_content(done):
        done = clean(MailCleaner())  # knows no other text of the record: the quotes stay
        if loses_content(done):
            done = Cleaned(text, Counter(), kept=done.kept)
    mails.keep(
        done,
        usable=lambda message: gates.text_quality(message, title=None)[0] == "ok",
        searched=searched and (lambda t: searched(t, good=True)),
    )
    return None if done.repeated else done.text


def _searched_texts(
    kb: KnowledgeBase,
    document: Document,
    text: str,
    count,
    *,
    attachment: str | None = None,
    good: bool = False,
    memo: ChunkMemo | None = None,
) -> list[str]:
    """The chunks of the document's body or of one attachment that are searched, cut as gold cuts
    them; `good`: without the ones that are searched with a flag. A text that cannot be chunked
    has none; gold then fails the document loudly. `memo`: the document's cuts so far (330)."""
    silver = text if attachment is None else f"# Ek: {attachment}\n\n{text}"
    try:
        chunks = _chunks_for(kb, document, silver, count, memo)
    except ChunkingError:
        return []
    return [
        c.text
        for c in chunks
        if c.chunk_status == gates.OK or (c.chunk_status == gates.FLAGGED and not good)
    ]


async def _attachment_texts(
    session,
    document: Document,
    names: list[str],
    raw: Path,
    settings,
    convert: Converter,
    text_filter: Callable[[str], Awaitable[str]] | None = None,
    personnel_data: bool = False,
    mails: MailCleaner | None = None,
    originals: list[tuple[str, str]] | None = None,
    searched: Callable[..., list[str]] | None = None,
) -> list[tuple[str, str]]:
    """Convert the document's attachments; data dumps and low quality are recorded, not used.

    The shown name (attachment row, silver heading, chunk breadcrumb) is inside the personnel-data
    boundary (r1 MAJOR-4): `Ek <n>` in a personnel-data source, otherwise the name through the
    text filter with `_`/`-` read as spaces. Gate 0 and the converter see the real file name;
    `raw_path` is the real file. The rows replace those of the previous conversion (04-6). A file
    gone from raw is a row `file_missing`, not an error: one lost file does not stop the rest, and
    the log gets the document and the number, never the name (FOLLOWUP-289). The attachments of
    one document share `jobs.ATTACHMENTS_S` (16-6 r1): the ones not started by then are rows with
    `attachment_budget` (FOLLOWUP-337: not `timeout`, they never ran), and the document is
    finished without them.
    `mails` takes the mail noise away (04-7); `originals` gets every usable text, masked, as it
    was before that."""
    await session.execute(delete(Attachment).where(Attachment.document_id == document.id))
    texts, end = [], time.monotonic() + jobs.ATTACHMENTS_S
    for n, name in enumerate(names, 1):
        path = raw / name
        if personnel_data:
            shown = f"Ek {n}"
        elif text_filter is not None:
            shown = await text_filter(re.sub(r"[_-]+", " ", name))
        else:
            shown = name
        missing = not path.is_file()
        attachment = Attachment(
            id=uuid.uuid4(),
            document_id=document.id,
            filename=shown,
            size=0 if missing else path.stat().st_size,
            raw_path=str(path),
        )
        session.add(attachment)
        if missing:
            attachment.gate0_status, attachment.gate0_reason = "skipped", "file_missing"
            log.error("attachment document=%s n=%d code=file_missing", document.id, n)
            continue
        attachment.gate0_status, attachment.gate0_reason = scope.gate0_upload(name, attachment.size)
        if attachment.gate0_status == "skipped":
            continue
        started = time.monotonic()
        if started >= end:
            attachment.gate2_status, attachment.gate2_reason = "skipped", ATTACHMENT_BUDGET
            log.error("attachment document=%s n=%d code=%s", document.id, n, ATTACHMENT_BUDGET)
            continue
        try:
            used = await file_settings(session, settings, convert)
        except installation_settings.InstallationSettingInvalid:
            attachment.gate2_status, attachment.gate2_reason = (
                "skipped",
                INSTALLATION_SETTING_INVALID,
            )
            continue
        # In a thread: the job limit, a cancel and the worker's shutdown are heard meanwhile.
        with step_timing.step("convert"):
            result = await asyncio.to_thread(convert, path, name, used)
        attachment.convert_engine = result.method
        attachment.convert_seconds = round(time.monotonic() - started, 3)
        if result.status != CONVERTED:
            # 04-9: why it failed; `error` alone hid that the converter was out of memory.
            reason = result.status if result.status != ERROR else result.error_code or ERROR
            attachment.gate2_status, attachment.gate2_reason = "skipped", reason
            log.warning("attachment document=%s n=%d code=%s", document.id, n, reason)
            continue
        text = clean_markdown(result.text_md, turkish=settings.text_normalize_tr)
        if text_filter is not None:
            text = await text_filter(text)
        dump = gates.data_dump(text)
        if dump:
            attachment.gate2_status, attachment.gate2_reason = "skipped", f"data_dump:{dump}"
            continue
        verdict = gates.text_quality(text, title=shown)
        attachment.gate2_status, attachment.gate2_reason = verdict
        if verdict[0] == "skipped":
            continue
        if originals is not None:
            originals.append((shown, text))
        if mails is not None:
            cleaned = await asyncio.to_thread(
                _without_mail_noise,
                mails,
                text,
                lambda t, title=shown: gates.text_quality(t, title=title),
                is_mail=result.method in MAIL_METHODS,
                searched=searched and functools.partial(searched, attachment=shown),
            )
            if cleaned is None:
                attachment.gate2_status = "skipped"
                attachment.gate2_reason = "duplicate_in_document"
                continue
            if cleaned != text:
                text = cleaned
                verdict = gates.text_quality(text, title=shown)
                attachment.gate2_status, attachment.gate2_reason = verdict
        texts.append((shown, text))
    await session.flush()
    return texts


class _CountingFilter:
    """A named text filter with its per-category counts for this document (counts only)."""

    def __init__(self, name: str) -> None:
        self.filter = ingest_mask.resolve(name)
        self.counts: Counter = Counter()

    async def __call__(self, text: str) -> str:
        with step_timing.step("mask"):
            masked, found = await self.filter.mask(text)
        self.counts.update(found)
        return masked


def _text_filter(document: Document) -> _CountingFilter | None:
    """The filter the document was registered with (`<name>@<version>`, 19); a reindex from raw
    applies the same one. An unknown name fails the document loudly, never passes unmasked."""
    label = (document.meta or {}).get("text_filter")
    if label is None:
        return None
    return _CountingFilter(str(label).split("@", 1)[0])


def _fail(
    document: Document, status: str, code: str, error: str, *, infrastructure: bool = False
) -> IngestReport:
    """The caller commits. No gate result of an earlier conversion stays: full gold reads it as
    "the silver file is this version's" (BUG-302). The file and its path stay until the document
    is converted again or deleted."""
    document.status, document.error = status, storable(error)[:1000]
    for gate in ("gate1", "gate2"):
        setattr(document, f"{gate}_status", None)
        setattr(document, f"{gate}_reason", None)
    failed = DocumentFailed(code, infrastructure=infrastructure)
    return IngestReport(document.id, status, failure=failed)


def _conversion_failed(document: Document, status: str, result: ConversionResult) -> IngestReport:
    code = result.error_code or result.status
    return _fail(document, status, code, f"{code}: {(result.warnings or [result.status])[0]}")


async def ingest_document(
    document_id: uuid.UUID,
    *,
    settings: Settings,
    store: VectorStore,
    embed_client: EmbedClient,
    convert: Converter = convert_bounded,
    attachments: list[str] | None = None,
    gold: bool = True,
    resume: bool = False,
) -> IngestReport | None:
    """raw → silver → gold for one document. `attachments`: file names next to the raw file, in
    order; None (a reindex, a queued job) takes the ones the document already has (04-6).
    `gold=False` (327, additive): None when silver is done and gold is still to be made, by the
    caller (`ingest_in_group`); a report when the document ended before gold.
    `resume` (347, additive): the job after one whose embedding was paused. Gold goes on from the
    silver there is; a document another job took meanwhile is left to that job."""
    own = None if step_timing.current() else step_timing.start(settings, document_id)
    try:
        with step_timing.active(own):
            if resume:
                going_on, status = await half_done(document_id)
                if not going_on:
                    return IngestReport(document_id, status)
                return await _gold(
                    document_id, settings=settings, store=store, embed_client=embed_client
                )
            report = await _to_silver(
                document_id,
                settings=settings,
                store=store,
                embed_client=embed_client,
                convert=convert,
                attachments=attachments,
            )
            if report is not None or not gold:
                return report
            if (clock := getattr(embed_client, "clock", None)) is not None:
                clock.progressed = True  # 347: the next job goes on from this silver
            return await _gold(
                document_id, settings=settings, store=store, embed_client=embed_client
            )
    finally:
        step_timing.emit(own)


async def _to_silver(
    document_id: uuid.UUID,
    *,
    settings: Settings,
    store: VectorStore,
    embed_client: EmbedClient,
    convert: Converter,
    attachments: list[str] | None,
) -> IngestReport | None:
    """raw → silver; None when the document goes on to gold."""
    async with db.session_scope() as session:
        document = await session.get(Document, document_id, with_for_update=True)
        kb = await session.get(KnowledgeBase, document.kb_id)
        # Before the conversion: a document that fails shows its title and breadcrumb as well.
        if (document.meta or {}).get("text_filter"):
            document.meta = ingest_mask.refresh_metadata(document.meta)
            # 325: the label follows INGEST_NAME_MASKING from this conversion on.
            document.meta = await ingest_mask.apply_setting(document.meta, settings)
        # A connector's breadcrumb (C6 metadata) wins over the file name (16, 19: D5). It is part
        # of every chunk, so the mail cleaning needs it too.
        breadcrumb = (document.meta or {}).get("breadcrumb") or document.filename
        breadcrumb = f"{kb.name}{BREADCRUMB_SEPARATOR}{breadcrumb}"
        document.breadcrumb = breadcrumb
        if document.gate0_status == "skipped":
            document.status = "skipped"
            await session.commit()
            return IngestReport(document_id, "skipped")
        raw = Path(document.raw_path)
        document.status, document.error = "converting", None
        started = time.monotonic()
        try:
            used = await file_settings(session, settings, convert)
        except installation_settings.InstallationSettingInvalid as exc:
            # A configuration error, the same for every file: not the document's fault.
            report = _fail(
                document, "failed", INSTALLATION_SETTING_INVALID, str(exc), infrastructure=True
            )
            await session.commit()
            return report
        with step_timing.step("convert"):
            result = await asyncio.to_thread(convert, raw, document.filename, used)
        document.convert_engine = result.method
        document.convert_seconds = round(time.monotonic() - started, 3)
        document.page_count = result.page_count
        if result.status == TIMEOUT:
            report = _conversion_failed(document, "timeout", result)
            await session.commit()
            return report
        if result.status.startswith("skipped_") and result.status != "skipped_empty":
            # Format refused by content sniffing (e.g. a zip under another name): Kapı 0.
            document.gate0_status = "skipped"
            document.gate0_reason = result.status.removeprefix("skipped_")
            document.status = "skipped"
            await session.commit()
            return IngestReport(document_id, "skipped")
        if result.status not in (CONVERTED, "skipped_empty"):
            report = _conversion_failed(document, "failed", result)
            await session.commit()
            return report

        text_md, masking = storable(result.text_md), _text_filter(document)
        if masking is not None:
            # 19: raw stays byte for byte; silver (and text_raw beside it) is masked before it
            # is written, so gold and the model only ever see the masked text (K-M3S-0003).
            text_md = await masking(text_md)
        body = clean_markdown(text_md, turkish=settings.text_normalize_tr)
        if masking is not None:
            body = await masking(body)
        mails, originals, original_body = MailCleaner(), [], body

        # 330: the mail cleaning asks for the same texts again; each is cut once per document.
        # Made on the first question, as the counter was before (a text without mail asks none).
        memos: list[ChunkMemo] = []

        def searched(text: str, **which) -> list[str]:
            if not memos:
                count = token_counter(settings)
                memos.append(
                    ChunkMemo(ChunkSettings.from_kb(kb.chunk_size, kb.chunk_overlap, count))
                )
            memo = memos[0]
            count = memo.settings.count
            return _searched_texts(kb, document, text, count, memo=memo, **which)

        # In a thread, like the conversion. The first text of the record cannot repeat another one.
        body = (
            await asyncio.to_thread(
                _without_mail_noise,
                mails,
                body,
                lambda t: gates.document_quality(
                    t, title=document.filename, has_attachment_text=False
                ),
                is_mail=result.method in MAIL_METHODS,
                searched=searched,
            )
            or body
        )
        source = (document.meta or {}).get("source")
        if attachments is None:
            try:
                attachments = await _stored_attachments(session, document)
            except raw_staging.StagingError as exc:
                report = _fail(document, "failed", exc.code, str(exc))
                await session.commit()
                return report
        extra = await _attachment_texts(
            session,
            document,
            attachments,
            raw.parent,
            settings,
            convert,
            masking,
            # The staging rule (source or path), r2 MINOR-r2-1; filename is the tree relpath.
            personnel_data=raw_staging.personnel_data(str(source or ""), document.filename),
            mails=mails,
            originals=originals,
            searched=searched,
        )
        # Counts only, and only this run's: what was removed is in `.raw.md`.
        document.meta = {k: v for k, v in document.meta.items() if k != "mail_clean_counts"}
        if mails.counts:
            document.meta = {**document.meta, "mail_clean_counts": dict(mails.counts)}
        if masking is not None:
            document.meta = {**document.meta, "text_filter_counts": dict(masking.counts)}
        document.normalizer_config_id = normalizer_config_id(settings)
        # Before the mail cleaning: whether a document is a copy does not depend on it (r1).
        document.text_hash = document_text_hash(original_body, originals)
        store_ = PgKnowledgeStore(session)
        # 320b: decided in the order of the run's documents, as one at a time would.
        await ahead.my_turn()
        owner = await store_.text_hash_owner(kb.id, document.text_hash, document.id)
        document.duplicate_of = owner
        document.gate1_status, document.gate1_reason = gates.gate1(
            body,
            title=document.filename,
            duplicate_of=str(owner) if owner else None,
            has_attachment_text=bool(extra),
            allowed_languages=tuple(settings.allowed_languages),
        )
        document.status = "gated"
        # A Kapı 1 rejection is final: no Kapı 2 result of an earlier conversion stays beside it.
        document.gate2_status = document.gate2_reason = None
        if document.gate1_status != "skipped":
            document.gate2_status, document.gate2_reason = gates.document_quality(
                body, title=document.filename, has_attachment_text=bool(extra)
            )
        full_text = body + "".join(f"\n\n# Ek: {name}\n\n{text}" for name, text in extra)
        silver = silver_path(settings, document)
        changed = [item for item in originals if item not in extra]
        before = text_md + "".join(f"\n\n# Ek: {name}\n\n{text}" for name, text in changed)
        _write_silver(
            silver, _frontmatter(document, kb, result.method, breadcrumb), full_text, before
        )
        document.silver_path = str(silver)
        final = gates.combine(
            (document.gate1_status, document.gate1_reason),
            (document.gate2_status, document.gate2_reason) if document.gate2_status else None,
        )
        if final[0] == "skipped":
            # Vector store first: the pgvector driver updates chunks in its own session and would
            # wait forever on rows this transaction already deleted (review r1 MAJOR-2).
            try:
                await store.delete_document_in_kb(document.kb_id, document.id)
            except VectorStoreError as exc:
                # 04-8 r1: without the gate results, or full gold would index the refused text.
                log.error("silver document=%s removal failed: %s", document_id, exc)
                code, infrastructure = failure(exc)
                report = _fail(
                    document,
                    "failed",
                    code,
                    f"{code}: vector removal failed",
                    infrastructure=infrastructure,
                )
                await session.commit()
                return report
            await store_.replace_chunks(document, [], embed_client.model)
            document.status = "skipped"
            await session.commit()
            return IngestReport(document_id, "skipped")
        await session.commit()
    return None


def _chunks_for(
    kb: KnowledgeBase, document: Document, silver_text: str, count, memo: ChunkMemo | None = None
) -> list[NewChunk]:
    """`memo` (330): the document's cuts so far, made with the same settings and counter."""
    settings = ChunkSettings.from_kb(kb.chunk_size, kb.chunk_overlap, count)
    cut = memo.chunks if memo is not None else functools.partial(chunk_markdown, settings=settings)
    out, seen = [], set()
    # An empty body leaves the first attachment's heading at the start of the stripped text.
    if silver_text.startswith("# Ek: "):
        silver_text = f"\n\n{silver_text}"
    pieces = silver_text.split("\n\n# Ek: ")
    sections = [(document.breadcrumb, pieces[0])]
    for piece in pieces[1:]:
        name, _, text = piece.partition("\n\n")
        sections.append((f"{document.breadcrumb}{BREADCRUMB_SEPARATOR}Ek: {name}", text))
    for crumb, text in sections:
        for chunk in cut(text, breadcrumb=crumb):
            body_hash = text_hash(chunk.body)
            duplicate = "previous chunk" if body_hash in seen else None
            seen.add(body_hash)
            status, reason = gates.text_quality(chunk.body, title=None, duplicate_of=duplicate)
            if duplicate:
                reason = "duplicate_in_document"
            out.append(
                NewChunk(
                    ordinal=len(out),
                    text=chunk.text,
                    breadcrumb=chunk.breadcrumb,
                    token_count=chunk.token_count,
                    page=chunk.page,
                    section_path=chunk.section_path,
                    chunk_status=status,
                    chunk_reason=reason,
                )
            )
    return out


async def _embed(client: EmbedClient, texts: list[str]) -> Embeddings:
    try:
        with step_timing.step("embed"):
            return await client.embed(texts)
    except EmbeddingPaused:
        raise
    except Exception as exc:
        raise EmbeddingFailed(type(exc).__name__) from exc


async def gold_texts(document_id: uuid.UUID, *, settings: Settings, model: str) -> list[str]:
    """327: the texts gold will embed for this document, read only: its searchable chunks whose
    text has no reusable vector, as `_chunk_and_publish` finds them. A document whose chunks
    cannot be made gives none here: its own gold run then fails it with the reason (logged)."""
    try:
        async with db.session_scope() as session:
            document = await session.get(Document, document_id)
            kb = await session.get(KnowledgeBase, document.kb_id)
            chunks = _chunks_for(
                kb, document, read_silver(Path(document.silver_path)), token_counter(settings)
            )
            indexable = [c for c in chunks if c.chunk_status != "skipped"]
            reusable = await PgKnowledgeStore(session).reusable_embeddings(
                kb.id, [c.text_hash for c in indexable], model
            )
    except Exception as exc:
        log.info("embed_group document=%s not_ahead error=%s", document_id, type(exc).__name__)
        return []
    return [c.text for c in indexable if c.text_hash not in reusable]


async def ingest_in_group(
    document_id: uuid.UUID,
    *,
    settings: Settings,
    store: VectorStore,
    group: GroupEmbedClient,
    convert: Converter = convert_bounded,
    attachments: list[str] | None = None,
    then: Callable[[IngestReport], Awaitable] | None = None,
    resume: bool = False,
):
    """327: `ingest_document` in two halves. Silver now; when the document goes on to gold, a
    `Later` with the texts gold will embed, whose `finish` makes gold with the group's vectors.
    `then` takes the document's report (default: `IngestReport.checked`) and gives the result.
    `resume` (347): a document carried from the slice before; its silver is not made again."""

    async def done(report: IngestReport):
        return await then(report) if then is not None else report.checked()

    resumed = resume and (await half_done(document_id))[0]
    steps = step_timing.start(settings, document_id)
    try:
        with step_timing.active(steps):
            report = None
            if not resumed:
                report = await ingest_document(
                    document_id,
                    settings=settings,
                    store=store,
                    embed_client=group,
                    convert=convert,
                    attachments=attachments,
                    gold=False,
                )
    except BaseException:
        step_timing.emit(steps)
        raise
    if report is not None:
        step_timing.emit(steps)
        return await done(report)
    began = time.monotonic()
    texts = await gold_texts(document_id, settings=settings, model=group.model)
    prepared = time.monotonic() - began

    async def finish():
        try:
            with step_timing.active(steps):
                report = await _gold(
                    document_id, settings=settings, store=store, embed_client=group
                )
        finally:
            step_timing.emit(steps, group.id)
        return await done(report)

    return Later(document_id, texts, finish, prepared, fresh=not resumed)


async def _gold(
    document_id: uuid.UUID, *, settings: Settings, store: VectorStore, embed_client: EmbedClient
) -> IngestReport:
    """Silver → gold for one document. An embedding failure is written on the document and
    raised (04-8)."""
    try:
        return await _chunk_and_publish(
            document_id, settings=settings, store=store, embed_client=embed_client
        )
    except EmbeddingFailed as exc:
        await _set_status(document_id, "failed", f"{exc.code}: {exc}")
        raise


async def _chunk_and_publish(
    document_id: uuid.UUID, *, settings: Settings, store: VectorStore, embed_client: EmbedClient
) -> IngestReport:
    """Chunk the silver text, take over vectors of unchanged chunks, embed the rest (D3)."""
    async with db.session_scope() as session:
        document = await session.get(Document, document_id, with_for_update=True)
        kb = await session.get(KnowledgeBase, document.kb_id)
        document.status = "chunking"
        try:
            with step_timing.step("chunk"):
                new_chunks = _chunks_for(
                    kb, document, read_silver(Path(document.silver_path)), token_counter(settings)
                )
        except ChunkingError as exc:
            # Fail loud (review r1 MAJOR-4): no chunk over the limit, no silent cut.
            await session.rollback()
            await _set_status(document_id, "failed", str(exc)[:1000])
            log.error("gold document=%s chunking failed: %s", document_id, exc.code)
            failed = DocumentFailed(exc.code, infrastructure=False)
            return IngestReport(document_id, "failed", failure=failed)
        store_ = PgKnowledgeStore(session)
        indexable = [c for c in new_chunks if c.chunk_status != "skipped"]
        reusable = await store_.reusable_embeddings(
            kb.id, [c.text_hash for c in indexable], embed_client.model
        )
        with step_timing.step("db"):
            rows = await store_.replace_chunks(document, new_chunks, embed_client.model)
        document.status = "embedding"
        todo = [r for r in rows if r.chunk_status != "skipped" and r.text_hash not in reusable]
        vectors: dict[uuid.UUID, tuple[list[float], dict[int, float]]] = {}

        def embedded(row, dense, sparse, cut) -> None:
            vectors[row.id] = (dense, sparse)
            if cut:
                row.chunk_status, row.chunk_reason = "flagged", "embedding_truncated"

        # A reused vector brings its sparse weights (04b S2); one written before 04b has none, and
        # the Qdrant driver needs them: asked for again, never indexed half.
        bare = [
            r
            for r in rows
            if store.name == "qdrant"
            and r.chunk_status != "skipped"
            and r.text_hash in reusable
            and reusable[r.text_hash][1] is None
        ]
        size = settings.embed_batch_size
        try:
            for start in range(0, len(todo), size):
                batch = todo[start : start + size]
                result = await _embed(embed_client, [r.text for r in batch])
                for row, *values in zip(
                    batch, result.dense, result.sparse, result.truncated, strict=True
                ):
                    embedded(row, *values)
            for start in range(0, len(bare), size):
                batch = bare[start : start + size]
                result = await _embed(embed_client, [r.text for r in batch])
                for row, sparse in zip(batch, result.sparse, strict=True):
                    reusable[row.text_hash] = (reusable[row.text_hash][0], sparse)
        except EmbeddingPaused:
            # 347: no request starts any more in this slice. What the group embedded of this
            # document is kept in its rows, where the next slice finds it by text (D3); the store
            # gets nothing and the document is not `indexed`, so search does not see a half.
            held = getattr(embed_client, "held", lambda text: None)
            for row in todo:
                if row.id not in vectors and (got := held(row.text)) is not None:
                    embedded(row, *got)
            weighed = sum(1 for r in bare if reusable[r.text_hash][1] is not None)
            if not vectors and not weighed:
                await session.rollback()  # nothing new: its rows and status stay as they were
                raise EmbeddingPaused(document_id) from None
            for row in rows:
                got = vectors.get(row.id) or reusable.get(row.text_hash)
                if row.chunk_status != "skipped" and got is not None:
                    row.embedding, row.sparse = got[0], sparse_to_json(got[1])
            await session.commit()
            log.info(
                "embedding_paused document=%s stored=%d left=%d",
                document_id, len(vectors) + weighed, len(todo) - len(vectors) + len(bare) - weighed,
            )  # fmt: skip
            raise EmbeddingPaused(document_id) from None
        records = []
        for row in rows:
            if row.chunk_status == "skipped":
                continue
            if row.id in vectors:
                dense, sparse = vectors[row.id]
            else:
                dense, sparse = reusable[row.text_hash]
            row.embedding = dense
            row.sparse = sparse_to_json(sparse)
            records.append(
                VectorRecord(
                    chunk_id=row.id,
                    kb_id=kb.id,
                    document_id=document.id,
                    dense=dense,
                    sparse=sparse,
                    acl_roles=tuple(document.acl_roles),
                    acl_users=tuple(str(u) for u in document.acl_users),
                    page=row.page,
                    section_path=row.section_path,
                    metadata=dict(document.meta),
                )
            )
        reused = sum(1 for row in rows if row.chunk_status != "skipped" and row.id not in vectors)
        # Not searchable yet: search reads only `indexed` documents (review r1 MAJOR-3).
        document.status = "embedding"
        with step_timing.step("db"):
            await session.flush()
            await session.commit()
    try:
        with step_timing.step("vector"):
            await store.ensure_collection(kb.id, settings.embed_dim)
            if store.name == "qdrant":
                await store.delete_document_in_kb(kb.id, document_id)
            await store.upsert(records)
    except VectorStoreError as exc:
        # The rows stay (a retry re-publishes them idempotently); the status says what failed.
        await _set_status(document_id, "failed", f"{exc.code}: vector publication failed")
        # The message holds the request's path and the answer's status, no content.
        log.error("gold document=%s publication failed: %s %s", document_id, exc.code, exc)
        code, infrastructure = failure(exc)
        return IngestReport(
            document_id,
            "failed",
            reused=reused,
            embedded=len(vectors),
            failure=DocumentFailed(code, infrastructure=infrastructure),
        )
    await _set_status(document_id, "indexed", None)
    log.info("gold document=%s reused=%d embedded=%d", document_id, reused, len(vectors))
    return IngestReport(document_id, "indexed", reused=reused, embedded=len(vectors))


async def _set_status(document_id: uuid.UUID, status: str, error: str | None) -> None:
    with step_timing.step("db"):
        await _write_status(document_id, status, error)


async def _write_status(document_id: uuid.UUID, status: str, error: str | None) -> None:
    async with db.session_scope() as session:
        document = await session.get(Document, document_id, with_for_update=True)
        document.status, document.error = status, error
        await session.commit()


def _source_date(value: str | datetime) -> datetime:
    """A connector's source date (ISO 8601; a bare date is midnight UTC). Not a date: ValueError,
    the document is not registered with a guessed date."""
    parsed = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


async def ingest_from_raw(
    raw_path: str,
    metadata: dict,
    acl: dict,
    *,
    settings: Settings,
    store: VectorStore,
    embed_client: EmbedClient,
    convert: Converter = convert_bounded,
    text_filter: ingest_mask.TextFilterName | None = None,
) -> uuid.UUID:
    """C6 entry point for source connectors (16): content already in raw is converted and
    indexed. metadata: kb_id, filename, optional source, source_item_id, attachments (names next
    to raw_path), updated_at_source, breadcrumb; acl: roles, users. `text_filter` (19, additive):
    a named filter applied to silver and gold, never to raw; recorded as `<name>@<version>`."""
    document_id = await register_from_raw(
        raw_path, metadata, acl, text_filter=text_filter, settings=settings
    )
    await ingest_document(
        document_id,
        settings=settings,
        store=store,
        embed_client=embed_client,
        convert=convert,
        attachments=list(metadata.get("attachments", [])),
    )
    return document_id


async def register_from_raw(
    raw_path: str,
    metadata: dict,
    acl: dict,
    *,
    text_filter: ingest_mask.TextFilterName | None = None,
    settings: Settings | None = None,
) -> uuid.UUID:
    """The first half of `ingest_from_raw`: the document's row, nothing converted yet. A caller
    that needs the report of the second half calls `ingest_document` itself (04-8).
    `settings` (325, additive; the process's when not given): the filter applied is
    `ingest_mask.applied_filter(text_filter)`; the asked one is kept when they differ."""
    applied = ingest_mask.applied_filter(
        text_filter, settings if settings is not None else get_settings()
    )
    label = ingest_mask.resolve(applied).label if applied is not None else None
    path = Path(raw_path)
    async with db.session_scope() as session:
        kb = await session.get(KnowledgeBase, uuid.UUID(str(metadata["kb_id"])))
        document, _ = await PgKnowledgeStore(session).register_upload(
            kb,
            filename=metadata.get("filename", path.name),
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            size=path.stat().st_size,
            raw_path=str(path),
            acl_roles=list(acl.get("roles", [])),
            acl_users=[uuid.UUID(str(u)) for u in acl.get("users", [])],
            created_by="ingest_from_raw",
        )
        document.raw_path = str(path)
        document.source_item_id = metadata.get("source_item_id")
        document.meta = storable(
            {k: v for k, v in metadata.items() if k not in {"kb_id", "attachments", "filename"}}
        )
        if label is not None:
            # Silver frontmatter, documents.breadcrumb and search results read these fields:
            # masked before they are stored, like the body (r1 MAJOR-2).
            document.meta, meta_counts = await ingest_mask.mask_metadata(
                ingest_mask.resolve(applied), document.meta
            )
            document.meta["text_filter"] = label
            if applied != text_filter:
                document.meta[ingest_mask.REQUESTED] = text_filter
            document.meta["text_filter_meta_counts"] = dict(meta_counts)
        if metadata.get("updated_at_source") is not None:
            # The column orders search results (FOLLOWUP-101); the metadata copy stays as given.
            document.updated_at_source = _source_date(metadata["updated_at_source"])
        document.gate0_status, document.gate0_reason = scope.gate0_upload(
            document.filename, document.size
        )
        document_id = document.id
        await session.commit()
    return document_id


@dataclass
class ReindexReport:
    documents: int = 0
    reused: int = 0
    embedded: int = 0
    failed: int = 0
    # 16-6: where the next slice goes on (opaque); None when the reindex is finished.
    position: str | None = None
    # 16-6 r1: the documents given up after `jobs.ITEM_TIMEOUT_S`.
    timeouts: list[uuid.UUID] = field(default_factory=list)
    # 04-8: the other documents that failed, with their code. `failed` counts both.
    errors: dict[uuid.UUID, str] = field(default_factory=dict)
    # 347: the documents that go on in the next slice with the vectors they have; not counted yet.
    carried: list[uuid.UUID] = field(default_factory=list)


@dataclass(frozen=True)
class Position:
    """Where the next slice goes on (opaque outside): the documents created up to `until`, after
    (`created_at`, `document_id`), and before them the `carried` ones (347). Written as 0.2.6 did
    while nothing is carried."""

    until: datetime
    created_at: datetime
    document_id: uuid.UUID
    in_a_row: int = 0  # infrastructure errors since the last success (04-8)
    carried: list[uuid.UUID] = field(default_factory=list)

    def write(self) -> str:
        parts = [self.until.isoformat(), self.created_at.isoformat(), str(self.document_id)]
        if self.in_a_row or self.carried:
            parts.append(str(self.in_a_row))
        if self.carried:
            parts.append(",".join(str(c) for c in self.carried))
        return "|".join(parts)


def read_position(position: str | None) -> Position | None:
    if position is None:
        return None
    until, created_at, document_id, *more = position.split("|")
    return Position(
        datetime.fromisoformat(until),
        datetime.fromisoformat(created_at),
        uuid.UUID(document_id),
        int(more[0]) if more else 0,
        [uuid.UUID(c) for c in more[1].split(",")] if len(more) > 1 else [],
    )


class ReindexStopped(Exception):
    """A rebuild ended after `MAX_INFRASTRUCTURE_ERRORS` documents in a row failed because of the
    vector store or the embedding service (04-8). The documents not begun are untouched; those
    begun and still waiting for their embedding group are `failed` with `RUN_STOPPED`, in the
    report's errors (327). `report`: its slice."""

    def __init__(self, code: str, report: ReindexReport) -> None:
        super().__init__(f"{code}: {MAX_INFRASTRUCTURE_ERRORS} documents in a row")
        self.code = code
        self.report = report


class ReindexRefused(Exception):
    """A reindex refused before it touched any document (code, path; never content)."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code


# Targeted reconversion (pipeline step 10, PayCore D2): an explicit preset names the problem;
# only the documents it hit are read from raw again. `engine:<name>` is an exact convert_engine.
PRESETS = ("encoding", "timeout", "mhtml", "video")
_ENGINE = re.compile(r"^engine:([a-z0-9][a-z0-9_.+-]{0,39})$")


def parse_preset(preset: str) -> str:
    """The preset as given, or ReindexRefused `preset_unknown` (never a guess)."""
    if preset in PRESETS or _ENGINE.match(preset):
        return preset
    raise ReindexRefused(
        "preset_unknown",
        f"{preset!r} is not a preset; use one of {', '.join(PRESETS)} or engine:<convert_engine>",
    )


def _preset_condition(preset: str):
    if preset == "encoding":
        return Document.error.like("encoding_undecodable%")
    if preset == "timeout":
        return Document.status == "timeout"
    if preset == "video":  # 04b-2 D4: Kapı 0 refused them while no transcriber existed
        return Document.gate0_reason == "video_disabled"
    if preset == "mhtml":
        return or_(
            Document.convert_engine.like("mhtml%"), Document.mime_sniffed == "multipart/related"
        )
    return Document.convert_engine == _ENGINE.match(preset).group(1)


def _silver_scope(
    kb_id: uuid.UUID,
    full: bool,
    preset: str | None = None,
    document_ids: list[uuid.UUID] | None = None,
    unfinished: Sequence[uuid.UUID] = (),
):
    """`unfinished` (347): the documents this rebuild paused before. A slice that is run again
    takes the half done ones among them also when the preset no longer selects them."""
    statement = select(Document.id, Document.filename, Document.meta).where(
        Document.kb_id == kb_id, Document.deleted_at.is_(None)
    )
    if document_ids is not None:
        # 16 (K-16-0002 S3 b): a data source's own documents only, never the rest of the KB.
        statement = statement.where(Document.id.in_(document_ids))
    if preset is not None:
        # A preset selects by the problem, whatever the status (an mhtml page may be indexed).
        chosen = _preset_condition(parse_preset(preset))
        if unfinished:
            left = and_(
                Document.id.in_(unfinished),
                Document.status.in_(HALF_DONE),
                Document.silver_path.is_not(None),
            )
            chosen = or_(chosen, left)
        return statement.where(chosen)
    if not full:
        # The last three: a worker that died left the document between two states (04-8 r1). The
        # ingest worker does one job at a time; `ingest-raw` beside it waits for the row lock.
        states = ("failed", "timeout", "pending", "gated", "chunking", "embedding")
        statement = statement.where(Document.status.in_(states))
    return statement


async def reindex_document_count(
    kb_id: uuid.UUID,
    layer: str,
    full: bool,
    preset: str | None = None,
    unfinished: Sequence[uuid.UUID] = (),
) -> int:
    """10-5: how many documents a rebuild of the knowledge base takes, by its own selection."""
    if layer == "gold":
        scope_ = _gold_scope(kb_id, full)
    else:
        scope_ = _silver_scope(kb_id, full, preset, unfinished=unfinished)
    async with db.session_scope() as session:
        return await session.scalar(select(func.count()).select_from(scope_.subquery()))


async def check_reindex_silver(
    kb_id: uuid.UUID,
    *,
    full: bool,
    accept_personnel_data: bool = False,
    preset: str | None = None,
    document_ids: list[uuid.UUID] | None = None,
) -> int:
    """r2 NOTE-5 (KARARLAR "08 tam 1b r2 ekleri"): a personnel-data record written with
    `pii_regex` (the M3 mode, names not masked) is reconverted only with
    `--accept-personnel-data`; otherwise the whole reindex is refused before any document is
    touched (`prsim_requires_ner`). The same personnel-data rule as staging (MINOR-r2-1).

    With the flag the reindex goes on and the number of such records in scope is returned and
    logged (FOLLOWUP-172 N2: the M3 mode is visible, as ingest-raw's is)."""
    async with db.session_scope() as session:
        rows = (await session.execute(_silver_scope(kb_id, full, preset, document_ids))).all()
    personnel = 0
    for _, filename, meta in rows:
        meta = meta or {}
        label = str(meta.get("text_filter") or "")
        personnel_data = raw_staging.personnel_data(str(meta.get("source") or ""), filename)
        # 325: a record that asked pii_ner and was converted with pii_regex (INGEST_NAME_MASKING
        # false) is not the M3 mode: it is converted with what the setting applies now.
        asked_ner = ingest_mask.asked_filter(meta) == "pii_ner"
        if personnel_data and not label:
            # rv022 R-022-8: a personnel-data record without a filter label would be reconverted
            # with names unmasked; no flag opens that (the M3 mode is pii_regex, labelled).
            raise ReindexRefused(
                "prsim_requires_ner",
                f"{filename} is personnel data written without a text filter; ingest it again "
                "with pii_ner",
            )
        if label.startswith("pii_regex@") and personnel_data and not asked_ner:
            if not accept_personnel_data:
                raise ReindexRefused(
                    "prsim_requires_ner",
                    f"{filename} is personnel data written with {label} (the M3 mode); reindex "
                    "it with --accept-personnel-data or ingest it again with pii_ner",
                )
            personnel += 1
    if accept_personnel_data:
        log.warning(
            "reindex accept_personnel_data is the M3 measurement mode (pii_regex, names not "
            "masked) kb=%s records=%d",
            kb_id,
            personnel,
        )
    return personnel


def _gold_scope(kb_id: uuid.UUID, full: bool):
    return select(Document.id, Document.created_at).where(
        Document.kb_id == kb_id,
        Document.deleted_at.is_(None),
        Document.silver_path.is_not(None),
        # 347: `embedding` in a delta too. A document paused in a slice whose worker then stopped
        # is in no position yet; the same slice, run again, has to find it.
        Document.status.in_(
            ("indexed", "embedding") if not full else ("indexed", "embedding", "chunking", "failed")
        ),
        # 04-8: failed before its gates, so the silver file is of an older version.
        or_(Document.status != "failed", Document.gate1_status.is_not(None)),
    )


async def count_gold(kb_id: uuid.UUID, full: bool, document_ids: list[uuid.UUID]) -> int:
    """How many of these documents a gold run takes (10-6)."""
    scope = _gold_scope(kb_id, full).where(Document.id.in_(document_ids))
    async with db.session_scope() as session:
        return await session.scalar(select(func.count()).select_from(scope.subquery())) or 0


async def reindex_gold(
    kb_id: uuid.UUID,
    *,
    full: bool,
    settings: Settings,
    store: VectorStore,
    embed_client: EmbedClient,
    document_ids: list[uuid.UUID] | None = None,
    position: str | None = None,
    slice_s: float | None = None,
    on_progress: Callable[[ReindexReport], Awaitable[None]] | None = None,
) -> ReindexReport:
    """`make reindex LAYER=gold`: from silver only, never raw or the source (D3).
    `document_ids` (16, additive) narrows the run to a data source's documents. `slice_s` and
    `position`: see `_reindex_slice` (16-6)."""
    async with db.session_scope() as session:
        statement = _gold_scope(kb_id, full)
        if document_ids is not None:
            statement = statement.where(Document.id.in_(document_ids))
        rows = (await session.execute(_after(statement, position))).all()
    # 347: a carried document is `embedding` now, so the full scope, whatever this run takes.
    carried, gone = await _carried(_gold_scope(kb_id, True), position)
    rows = carried + [row for row in rows if row not in carried]
    clock = None if slice_s is None else SliceClock.start()
    order = {row[0]: n for n, row in enumerate(rows)}
    ids = list(order)
    # 320b: several documents may publish at once; each keeps the group it was embedded in.
    groups: dict[uuid.UUID, GroupEmbedClient] = {}
    filling = asyncio.Lock()

    async def one(document_id: uuid.UUID) -> IngestReport:
        # 347: the wait for the groups before is not this document's time.
        async with ahead.unhurried(filling):
            group = groups.pop(document_id, None)
            if group is None:
                # 327: the texts of this document and the next ones in one group call; the
                # documents are then published one by one, in order, as before. All of it is
                # within this document's time: a next document whose texts do not fit what is
                # left of the group waits for its own (R-327-0001 MINOR-1), so at most one
                # request is another's.
                group = GroupEmbedClient(embed_client, settings, clock)
                for next_id in ids[order[document_id] :]:
                    if group.full():
                        break
                    if next_id in groups:  # already in a group a document before started
                        continue
                    began = time.monotonic()
                    texts = await gold_texts(next_id, settings=settings, model=group.model)
                    if not group.fits(texts):
                        break
                    group.add(next_id, texts, time.monotonic() - began)
                    groups[next_id] = group
                groups.pop(document_id, None)
                await group.flush()
        if group.untouched(document_id):
            raise EmbeddingPaused(document_id)  # its layer stays as it was until its turn
        steps = step_timing.start(settings, document_id)
        try:
            with step_timing.active(steps):
                report = await _gold(
                    document_id, settings=settings, store=store, embed_client=group
                )
        finally:
            step_timing.emit(steps, group.id)
        return report.checked()

    # `failed`: the next full gold rebuild takes the document again.
    lanes = await document_lanes(kb_id)
    report = await _reindex_slice(
        rows,
        one,
        position,
        slice_s,
        "failed",
        on_progress,
        lanes=lanes,
        clock=clock,
        carried=[row[0] for row in carried],
        gone=gone,
    )
    log.info(
        "reindex gold kb=%s reused=%d embedded=%d failed=%d",
        kb_id, report.reused, report.embedded, report.failed,
    )  # fmt: skip
    return report


def _after(statement, position: str | None):
    """The documents a reindex still has to do, in the one order every slice uses. Documents
    created after the first slice are not part of it."""
    if (at := read_position(position)) is not None:
        statement = statement.where(
            Document.created_at <= at.until,
            tuple_(Document.created_at, Document.id)
            > tuple_(
                literal(at.created_at, Document.created_at.type),
                literal(at.document_id, Document.id.type),
            ),
        )
    return statement.order_by(Document.created_at, Document.id)


async def _carried(scope, position: str | None) -> tuple[list, int]:
    """347: the rows of the documents the slice before carried, in its order, and how many of
    them need nothing more from this run (deleted, or another job has them)."""
    at = read_position(position)
    if at is None or not at.carried:
        return [], 0
    async with db.session_scope() as session:
        rows = (await session.execute(scope.where(Document.id.in_(at.carried)))).all()
    by_id = {row[0]: row for row in rows}
    return [by_id[c] for c in at.carried if c in by_id], len(at.carried) - len(by_id)


async def _reindex_slice(
    rows,
    one,
    position: str | None,
    slice_s: float | None,
    given_up: str = "timeout",
    on_progress: Callable[[ReindexReport], Awaitable[None]] | None = None,
    group: GroupEmbedClient | None = None,
    lanes: dict[uuid.UUID, ahead.Lane] | None = None,
    *,
    clock: SliceClock | None = None,
    carried: Sequence[uuid.UUID] = (),
    gone: int = 0,
) -> ReindexReport:
    """16-6: `one` for each (id, created_at) row until `slice_s` is over (None: all of them), at
    least once. `report.position` then says where the next call goes on. A document that takes
    longer than `jobs.ITEM_TIMEOUT_S` gets the status `given_up` and the rest goes on (r1).

    04-8: an unexpected error of one document is `failed` on it and the rest goes on; when that
    cannot be written, the database is away and the error ends the job. Infrastructure errors in
    a row raise `ReindexStopped`; the position carries their number to the next slice.

    327: `one` may give a `Later` (silver done, gold waits for the `group` call): the documents
    are then counted when their gold is done, still in the order of the rows. When the errors in
    a row stop the run, those still waiting are `failed` with `RUN_STOPPED` and counted.

    320b: `lanes` gives each document its source and that source's `parallel_documents`; that
    many of them run at once (`ahead.Ahead`), counted in the order of the rows. A document not in
    it is alone. When the slice is over no more are started; the ones begun are counted first.
    When the errors in a row stop the run, the documents in flight end and are counted too: one
    waiting for its gold as `RUN_STOPPED`, one that ended as it ended (R-327-0002).

    347: a document whose vectors do not fit the slice (`EmbeddingPaused`, `clock`) is not counted
    and not an error: no more documents are started, the position goes past it and names it in
    `carried`. `carried` (the argument): the first rows, carried from the slice before; `gone` of
    them are counted without work. At most 2 x the width - 1 documents are carried."""
    report, end = ReindexReport(), None if slice_s is None else time.monotonic() + slice_s
    at = read_position(position)
    in_a_row = at.in_a_row if at is not None else 0
    resumed, report.documents, report.carried = set(carried), gone, list(carried)
    paused = False

    async def record(document_id: uuid.UUID, outcome) -> None:
        nonlocal in_a_row, paused
        result, exc = outcome.result, outcome.error
        if isinstance(exc, EmbeddingPaused):
            paused = True
            if document_id not in report.carried:
                report.carried.append(document_id)
            if on_progress is not None:
                await on_progress(report)
            return
        if document_id in report.carried:
            report.carried.remove(document_id)
        if clock is not None:
            clock.progressed = True
        report.documents += 1
        if exc is not None:
            report.failed += 1
            if outcome.expired:
                report.timeouts.append(document_id)
                error = f"item_timeout: not finished in {jobs.ITEM_TIMEOUT_S} s"
                await _set_status(document_id, given_up, error)
                log.error("reindex document=%s code=item_timeout", document_id)
            else:
                code, infrastructure = failure(exc)
                report.errors[document_id] = code
                if not isinstance(exc, DocumentFailed):  # its row says it already
                    # The type only: the message may hold content, also in the log.
                    await _set_status(document_id, "failed", f"{code}: {type(exc).__name__}")
                log.error(
                    "reindex document=%s code=%s error=%s", document_id, code, type(exc).__name__
                )
                in_a_row += infrastructure
                if infrastructure and in_a_row >= MAX_INFRASTRUCTURE_ERRORS:
                    raise ReindexStopped(code, report) from None
        else:
            in_a_row = 0
            report.reused += result.reused
            report.embedded += result.embedded
        if on_progress is not None:
            await on_progress(report)

    async def abandon(row, later) -> None:
        document_id = row[0]
        if document_id in report.carried:
            report.carried.remove(document_id)
        report.documents += 1
        report.failed += 1
        report.errors[document_id] = RUN_STOPPED
        await stopped_before_gold(document_id)
        log.error("reindex document=%s code=%s", document_id, RUN_STOPPED)
        if on_progress is not None:
            await on_progress(report)

    async def recorded(row, outcome) -> None:
        await record(row[0], outcome)

    async def stopped(row, outcome) -> None:
        """A document in flight when the run stopped, without a window: recorded as it ended."""
        if isinstance(outcome, Outcome):
            with contextlib.suppress(Exception):
                await record(row[0], outcome)

    lanes = lanes or {}

    async def started(row) -> Any:
        limit = jobs.ITEM_TIMEOUT_S
        return await settle(lambda: one(row[0]), limit if clock is None else clock.budget(limit))

    window = Window(group, recorded, abandon) if group is not None else None

    def lane(row) -> ahead.Lane:
        return lanes.get(row[0], ahead.ONE)

    runner = (
        window.runner(rows, started, lane=lane)
        if window is not None
        else ahead.Ahead(rows, started, lane=lane)
    )
    want_converters(runner.width)
    last = None

    async def after(row) -> None:
        nonlocal last
        if row[0] not in resumed:
            last = row
        over = paused or (end is not None and time.monotonic() >= end)
        if over and runner.remaining:
            runner.stop()

    async with runner:
        if window is not None:
            window.width = runner.width
            await window.take(runner, after)
        else:
            await runner.feed(recorded, after, stopped)
    if window is not None:
        await window.drain()
    if runner.stopped or report.carried:
        # Only carried documents were at work: the place among the others stays.
        document_id, created_at = last or (at.document_id, at.created_at)
        until = at.until if at is not None else rows[-1][1]
        report.position = Position(
            until, created_at, document_id, in_a_row, list(report.carried)
        ).write()
    return report


async def reindex_silver(
    kb_id: uuid.UUID,
    *,
    full: bool,
    settings: Settings,
    store: VectorStore,
    embed_client: EmbedClient,
    convert: Converter = convert_bounded,
    accept_personnel_data: bool = False,
    preset: str | None = None,
    document_ids: list[uuid.UUID] | None = None,
    position: str | None = None,
    slice_s: float | None = None,
    on_progress: Callable[[ReindexReport], Awaitable[None]] | None = None,
    unfinished: Sequence[uuid.UUID] = (),
) -> ReindexReport:
    """`make reindex LAYER=silver`: reconvert from raw (never the source); then gold. Refused
    as a whole when an M3 personnel-data record is in scope without the flag (r2 NOTE-5).
    With a preset (`make reconvert`) only the documents that problem hit are reconverted.
    `document_ids` (16, additive) narrows the run to a data source's documents. `slice_s` and
    `position`: see `_reindex_slice` (16-6); the first slice checks the whole scope.
    `unfinished`: see `_silver_scope` (347)."""
    if position is None:
        await check_reindex_silver(
            kb_id,
            full=full,
            accept_personnel_data=accept_personnel_data,
            preset=preset,
            document_ids=document_ids,
        )
    async with db.session_scope() as session:
        scope = _after(_silver_scope(kb_id, full, preset, document_ids, unfinished), position)
        found = (await session.execute(scope.add_columns(Document.created_at))).all()
        rows = [(row[0], row[-1]) for row in found]
    # 347: one that is whole by now (an upload, a slice cut after it) needs nothing more.
    open_ = _silver_scope(kb_id, True).where(Document.status.not_in(("indexed", "skipped")))
    again, gone = await _carried(open_.add_columns(Document.created_at), position)
    carried = [row[0] for row in again]
    rows = [(row[0], row[-1]) for row in again] + [r for r in rows if r[0] not in carried]
    clock = None if slice_s is None else SliceClock.start()
    group = GroupEmbedClient(embed_client, settings, clock)

    async def one(document_id: uuid.UUID):
        return await ingest_in_group(
            document_id,
            settings=settings,
            store=store,
            group=group,
            convert=convert,
            resume=document_id in carried or document_id in unfinished,
        )

    # `timeout`: `make reconvert PRESET=timeout` takes the document again.
    lanes = await document_lanes(kb_id)
    with ner_store.counting() as counts:
        try:
            return await _reindex_slice(
                rows,
                one,
                position,
                slice_s,
                "timeout",
                on_progress,
                group=group,
                lanes=lanes,
                clock=clock,
                carried=carried,
                gone=gone,
            )
        finally:
            log.info("silver_ner kb=%s stored=%d asked=%d", kb_id, counts.stored, counts.asked)


async def document_lanes(kb_id: uuid.UUID) -> dict[uuid.UUID, ahead.Lane]:
    """320b: each document of the knowledge base that comes from a data source, with that source
    and its `parallel_documents`. A document without a source is not in it (alone)."""
    from ffcore.models.sources import DataSource, SourceItem

    statement = (
        select(SourceItem.document_id, DataSource.id, DataSource.parallel_documents)
        .join(DataSource, DataSource.id == SourceItem.data_source_id)
        .where(DataSource.kb_id == kb_id, SourceItem.document_id.is_not(None))
    )
    async with db.session_scope() as session:
        found = (await session.execute(statement)).all()
    return {document_id: (source_id, width) for document_id, source_id, width in found}


async def chunk_count(session, document_id: uuid.UUID) -> int:
    return await PgKnowledgeStore(session).chunk_count(document_id)


__all__ = [
    "Chunk",
    "HttpEmbedClient",
    "IngestReport",
    "LocalEmbedClient",
    "convert_bounded",
    "convert_inline",
    "ingest_document",
    "ingest_from_raw",
    "register_upload",
    "ReindexRefused",
    "ReindexStopped",
    "check_reindex_silver",
    "reindex_gold",
    "reindex_silver",
]
