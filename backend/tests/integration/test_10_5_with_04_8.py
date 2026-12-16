"""10-5 with 04-8: the state of a rebuild shows what really failed, with the real slice."""

import pytest

from ffcore.knowledge import ingest, jobs
from ffcore.knowledge.vectorstore.base import VectorStoreError
from tests.integration import test_10_5_documents_and_rebuild as rebuilds
from tests.integration.test_04a_api import PROSE, create_kb, process_all, upload
from tests.integration.test_10_5_documents_and_rebuild import rebuild, state

queue, settings, world, work = (
    rebuilds.queue,
    rebuilds.settings,
    rebuilds.world,
    rebuilds.work,
)


@pytest.fixture
def kb(world, settings, queue):
    kb = create_kb(world)
    for n in range(7):
        upload(world, world["analyst"], kb["id"], f"d{n}.md", f"d{n} {PROSE * 8}")
    process_all(settings, queue)
    return kb


def break_publication(monkeypatch, settings, broken):
    """The publications with these numbers (from 1) fail."""
    store_class = type(jobs.get_vector_store(settings))
    publish, calls = store_class.upsert, []

    async def upsert(store, chunks):
        calls.append(1)
        if len(calls) in broken:
            raise VectorStoreError("vector_store_error", "Qdrant PUT /points: 500")
        return await publish(store, chunks)

    monkeypatch.setattr(store_class, "upsert", upsert)


def test_10_5_with_04_8_the_failed_documents_are_counted(world, kb, work, settings, monkeypatch):
    break_publication(monkeypatch, settings, {2, 5})
    work(kb, rebuild(world, kb))
    ended = state(world, kb)
    assert (ended["status"], ended["done"], ended["failed"]) == ("completed", 7, 2)
    work(kb, rebuild(world, kb))  # full gold takes them again
    ended = state(world, kb)
    assert (ended["documents"], ended["done"], ended["failed"]) == (7, 7, 0)


@pytest.mark.parametrize("slice_s", [None, 0])
def test_10_5_with_04_8_five_errors_in_a_row_end_the_rebuild(
    world, kb, work, settings, monkeypatch, slice_s
):
    """Also when every document is a slice of its own: the number goes on over the slices."""
    if slice_s is not None:
        monkeypatch.setattr(jobs, "SLICE_S", slice_s)
    break_publication(monkeypatch, settings, set(range(2, 8)))
    redis = rebuilds.Redis()
    job = rebuild(world, kb)
    with pytest.raises(ingest.ReindexStopped):
        work(kb, job, redis=redis)
        while redis.jobs:
            slice_id, (_, *args) = redis.jobs.pop(0)
            work(kb, slice_id, *args, redis=redis)
    ended = state(world, kb)
    assert (ended["status"], ended["error"]) == ("failed", "vector_store_error")
    assert (ended["documents"], ended["done"], ended["failed"]) == (7, 6, 5)
