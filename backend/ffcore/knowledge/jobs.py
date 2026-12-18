"""Ingest queue (C10 queue name `ingest`, one library: arq) and the vector store selection.

The API enqueues; the worker (`arq ffcore.knowledge.worker.WorkerSettings`) converts, gates,
chunks and asks the API for embeddings. The queue is a dependency so tests can record jobs.
"""

from datetime import timedelta
from typing import Protocol

from ffcore.core.config import Settings
from ffcore.knowledge.vectorstore.base import VectorStore

INGEST_QUEUE = "ingest"

# The ingest worker runs one job at a time (16-6, BUG-288). A silver or gold run and a reindex
# work for SLICE_S, then put the rest back at the end of the queue: an upload waits minutes, not
# hours, and no run meets the job limit. An item gets ITEM_TIMEOUT_S of its own, so a slice and
# its last item stay under the limit together.
INGEST_JOB_TIMEOUT_S = 3600
SLICE_S = 300
ITEM_TIMEOUT_S = 3000
# 347: no embedding request starts after this many seconds of a slice; a document that still needs
# vectors then goes on in the next slice (`embed_group.SliceClock`). Twice the slice: the group of
# ordinary documents in flight at its end is still embedded. A request may take 900 s.
EMBED_STOP_S = 2 * SLICE_S
# A slice that waits in the queue between two others is alive as long as its message: arq keeps
# one for 24 hours and then drops it (16-6 r1). Data source runs and rebuilds wait alike.
WAITING_ABANDON_AFTER = timedelta(hours=25)
# No attachment of a document is started after this; with the page and the last attachment at
# their full conversion limit the document is still finished inside ITEM_TIMEOUT_S.
ATTACHMENTS_S = 1200


class JobQueue(Protocol):
    async def enqueue(self, function: str, *args) -> str: ...


class ArqQueue:
    def __init__(self, settings: Settings):
        if settings.redis_url is None:
            raise RuntimeError("REDIS_URL is not set; the ingest queue needs Redis")
        self._dsn = settings.redis_url.get_secret_value()
        self._queue_name = settings.arq_queue_ingest
        self._pool = None

    async def enqueue(self, function: str, *args) -> str:
        from arq import create_pool
        from arq.connections import RedisSettings

        if self._pool is None:
            self._pool = await create_pool(RedisSettings.from_dsn(self._dsn))
        job = await self._pool.enqueue_job(function, *args, _queue_name=self._queue_name)
        if job is None:
            raise RuntimeError(f"job {function} was not enqueued")
        return job.job_id


_queue: JobQueue | None = None


def get_queue(settings: Settings) -> JobQueue:
    global _queue
    if _queue is None:
        _queue = ArqQueue(settings)
    return _queue


def get_vector_store(settings: Settings) -> VectorStore:
    """VECTOR_BACKEND decides, nothing else (ARCH-10): no automatic choice, no fallback."""
    if settings.vector_backend == "qdrant":
        from ffcore.knowledge.vectorstore.qdrant import QdrantStore

        return QdrantStore(settings)
    from ffcore.knowledge.vectorstore.pgvector import PgVectorStore

    return PgVectorStore()
