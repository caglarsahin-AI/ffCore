"""FOLLOWUP-331 R-331-0001 MINOR-1, without a database: each of the four callers of the kb-scoped
delete hands the store the document's own KB. A wrong KB would only miss (Qdrant answers 404 for
a collection without the document) and leave the vectors behind, so a recording store pins it."""

import asyncio
import uuid
from contextlib import asynccontextmanager
from types import SimpleNamespace

from ffcore.api import knowledge as knowledge_api
from ffcore.knowledge import ingest
from ffcore.sources import engine
from tests.unit.test_16_6_r1 import blocking


class Recorder:
    """A vector store that keeps every kb-scoped delete it is asked for."""

    name = "qdrant"

    def __init__(self, session=None):
        self.deleted: list[tuple[uuid.UUID, uuid.UUID]] = []

    async def delete_document_in_kb(self, kb_id, document_id):
        self.deleted.append((kb_id, document_id))

    async def delete_by_document(self, document_id):
        raise AssertionError("callers delete in the document's KB only")

    async def ensure_collection(self, *args):
        return None

    async def upsert(self, records):
        return None

    # The PgKnowledgeStore side of ingest.
    async def text_hash_owner(self, *args):
        return None

    async def replace_chunks(self, *args):
        return []

    async def reusable_embeddings(self, *args):
        return {}


def a_document(path="page.md"):
    return SimpleNamespace(
        id=uuid.uuid4(),
        kb_id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        raw_path=str(path),
        filename="page.md",
        silver_path="silver.md",
        meta={},
        acl_roles=[],
        acl_users=[],
        gate0_status="ok",
        gate0_reason=None,
        gate2_status=None,
        gate2_reason=None,
    )


def rows_of(document):
    """A session that serves the document and its KB (and takes every write)."""

    class Rows:
        async def get(self, model, key, with_for_update=False):
            if model is ingest.Document:
                return document
            return SimpleNamespace(id=key, name="KB", chunk_strategy=None)

        async def execute(self, statement):
            return None

        async def flush(self):
            return None

        async def commit(self):
            return None

    @asynccontextmanager
    async def scope():
        yield Rows()

    return scope


def test_331_silver_skip_deletes_in_the_documents_kb(monkeypatch, tmp_path):
    page = tmp_path / "page.md"
    page.write_text("x", "utf-8")
    document = a_document(page)
    store = Recorder()
    monkeypatch.setattr(ingest.db, "session_scope", rows_of(document))
    monkeypatch.setattr(ingest, "PgKnowledgeStore", Recorder)
    monkeypatch.setattr(ingest.gates, "gate1", lambda *a, **k: ("skipped", "empty"))
    monkeypatch.setattr(ingest, "_frontmatter", lambda *a: "")
    monkeypatch.setattr(ingest, "normalizer_config_id", lambda settings: "format-v1")
    settings = SimpleNamespace(
        text_normalize_tr=False,
        allowed_languages=("tr",),
        knowledge_storage_dir=str(tmp_path / "storage"),
    )
    report = asyncio.run(
        ingest.ingest_document(
            document.id,
            settings=settings,
            store=store,
            embed_client=SimpleNamespace(model="m"),
            convert=blocking(0),
            attachments=[],
        )
    )
    assert report.status == "skipped"
    assert store.deleted == [(document.kb_id, document.id)]


def test_331_gold_publish_deletes_in_the_documents_kb(monkeypatch):
    document = a_document()
    store = Recorder()
    monkeypatch.setattr(ingest.db, "session_scope", rows_of(document))
    monkeypatch.setattr(ingest, "PgKnowledgeStore", Recorder)
    monkeypatch.setattr(ingest, "read_silver", lambda path: "")
    monkeypatch.setattr(ingest, "token_counter", lambda settings: None)
    monkeypatch.setattr(ingest, "_chunks_for", lambda *a: [])
    settings = SimpleNamespace(embed_batch_size=8, embed_dim=4)
    report = asyncio.run(
        ingest._chunk_and_publish(
            document.id, settings=settings, store=store, embed_client=SimpleNamespace(model="m")
        )
    )
    assert report.status == "indexed"
    assert store.deleted == [(document.kb_id, document.id)]


def test_331_api_delete_deletes_in_the_documents_kb(monkeypatch):
    document = a_document()
    store = Recorder()
    removed = []

    async def managed(*args):
        return document

    async def nothing(*args):
        return None

    async def rows(session, document_ids):
        removed.append(document_ids)

    monkeypatch.setattr(knowledge_api, "_managed_document", managed)
    monkeypatch.setattr(knowledge_api, "_refuse_source_document", nothing)
    monkeypatch.setattr(knowledge_api.jobs, "get_vector_store", lambda settings: store)
    monkeypatch.setattr(knowledge_api.removal, "remove_rows", rows)
    # The path's KB differs on purpose: the pair must be the stored document's own.
    asyncio.run(
        knowledge_api.delete_document.__wrapped__(
            project_id=document.project_id,
            kb_id=uuid.uuid4(),
            document_id=document.id,
            request=None,
            actor=None,
            session=None,
            settings=None,
            resource_id=document.id,
        )
    )
    assert store.deleted == [(document.kb_id, document.id)]
    assert removed == [[document.id]]


def test_331_prune_deletes_each_document_in_its_own_kb(monkeypatch):
    kb_a, kb_b = uuid.uuid4(), uuid.uuid4()
    docs = [uuid.uuid4(), uuid.uuid4(), uuid.uuid4()]
    owners = {docs[0]: kb_a, docs[1]: kb_b, docs[2]: kb_a}
    items = [SimpleNamespace(id=uuid.uuid4(), document_id=d, raw_path=None) for d in docs]
    items.append(SimpleNamespace(id=uuid.uuid4(), document_id=None, raw_path=None))
    store = Recorder()

    class Result(list):
        def all(self):
            return list(self)

    class Session:
        def __init__(self):
            self.scalar_answers = [Result(items), Result()]

        async def scalars(self, statement):
            return self.scalar_answers.pop(0)

        async def execute(self, statement):
            # Rows in another order than asked: the pairing follows the ids, not positions.
            return Result(reversed(list(owners.items())))

        async def commit(self):
            return None

    @asynccontextmanager
    async def scope():
        yield Session()

    async def nothing(*args):
        return None

    monkeypatch.setattr(engine.db, "session_scope", scope)
    monkeypatch.setattr(engine, "_release", nothing)
    monkeypatch.setattr(engine.removal, "remove_rows", nothing)
    deleted = asyncio.run(engine.prune_items(uuid.uuid4(), store, [i.id for i in items]))
    assert deleted == len(items)
    assert store.deleted == [(owners[d], d) for d in docs]
