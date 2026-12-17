"""FOLLOWUP-331: QdrantStore deletes a document's points in that document's collection only.

Against a real Qdrant (compose profile `qdrant`, RUN_QDRANT_TESTS=1), like test_04a_qdrant.
"""

import random
import uuid

import pytest

from ffcore.knowledge import removal
from ffcore.knowledge.vectorstore.base import VectorFilters, VectorQuery, VectorRecord
from ffcore.knowledge.vectorstore.qdrant import QdrantStore
from tests.dummy import EMBED_DIM
from tests.integration.test_04a_qdrant import random_unit, run, settings

pytestmark = pytest.mark.vectorstore


def _record(kb_id, document_id, vector):
    return VectorRecord(
        chunk_id=uuid.uuid4(),
        kb_id=kb_id,
        document_id=document_id,
        dense=vector,
        sparse=None,
        acl_roles=(),
        acl_users=(),
        page=None,
        section_path=None,
        metadata={},
    )


def _ids(store, kb_id, vector):
    return {h.chunk_id for h in run(store.search(kb_id, VectorQuery(vector), VectorFilters(), 10))}


def test_331_delete_in_kb_removes_the_document_and_nothing_else():
    rng = random.Random(331)
    store = QdrantStore(settings())
    kb_a, kb_b = uuid.uuid4(), uuid.uuid4()
    document, neighbour = uuid.uuid4(), uuid.uuid4()
    vector = random_unit(rng)
    gone = _record(kb_a, document, vector)
    kept_a = _record(kb_a, neighbour, random_unit(rng))
    # The same document id in another collection is not something ingest writes; it shows that
    # the delete does not reach past the collection it was given.
    kept_b = _record(kb_b, document, vector)
    try:
        for kb_id in (kb_a, kb_b):
            run(store.ensure_collection(kb_id, EMBED_DIM))
        run(store.upsert([gone, kept_a, kept_b]))
        run(store.delete_document_in_kb(kb_a, document))
        assert _ids(store, kb_a, vector) == {kept_a.chunk_id}
        assert _ids(store, kb_b, vector) == {kept_b.chunk_id}
        # removal.remove_vectors takes (kb_id, document_id) pairs and deletes the same way.
        run(removal.remove_vectors(store, [(kb_b, document)]))
        assert _ids(store, kb_b, vector) == set()
    finally:
        for kb_id in (kb_a, kb_b):
            run(store.drop_collection(kb_id))


def test_331_delete_in_kb_without_a_collection_is_nothing_to_delete():
    run(QdrantStore(settings()).delete_document_in_kb(uuid.uuid4(), uuid.uuid4()))
