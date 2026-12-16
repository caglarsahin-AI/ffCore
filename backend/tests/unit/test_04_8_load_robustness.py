"""04-8 without a database: characters Postgres cannot store leave the text, a run stops after
five infrastructure errors in a row (also across slices), and one document does not end a
rebuild. The same rules against Postgres: tests/integration/test_04_8_load_robustness.py."""

import asyncio
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from ffcore.knowledge import ingest
from ffcore.knowledge.normalize import clean_markdown, normalizer_config_id, storable
from ffcore.knowledge.vectorstore import qdrant
from ffcore.knowledge.vectorstore.base import VectorRecord, VectorStoreError
from ffcore.sources import engine
from ffcore.sources.base import ItemRef, SourceError
from tests.unit import test_16_6_slices
from tests.unit.test_16_6_slices import documents, layer, rest

world = test_16_6_slices.world
REPO = Path(__file__).resolve().parents[3]
EIGHT = [f"b{n}" for n in range(8)]


def down():
    return VectorStoreError("vector_store_unavailable", "Qdrant: connection_refused")


# --- characters that cannot be stored --------------------------------------------------------


def test_04_8_nul_and_lone_surrogates_leave_every_string():
    value = {
        "title": "Öde\x00me",
        "n": 3,
        "parts": ["a\ud83d", {"k\x00": "\udfffb"}],
        "good": "satır\nsekme\t😀",
    }
    assert storable(value) == {
        "title": "Ödeme",
        "n": 3,
        "parts": ["a", {"k": "b"}],
        "good": "satır\nsekme\t😀",
    }


def test_04_8_silver_and_a_query_meet_without_them():
    text = "Ödeme\x00 kaydı\ud83d\n\n```\nkod\x00\n```"
    assert clean_markdown(text) == "Ödeme kaydı\n\n```\nkod\n```"
    # A form that never reached the database: the documents that exist need no new silver.
    assert normalizer_config_id(SimpleNamespace(text_normalize_tr=False)) == "format-v1"


def test_04_8_the_raw_run_stores_a_clean_title(monkeypatch):
    seen = []

    async def inner(ctx, item):
        seen.append(item.title)

    monkeypatch.setattr(engine, "_raw_item_inner", inner)
    ctx = SimpleNamespace(stats=engine.Stats(), seen=set(), tombstones=[], refused=set())
    asyncio.run(engine._raw_item(ctx, ItemRef(external_id="a", title="Baş\x00lık\udc00")))
    assert seen == ["Başlık"]


# --- a source's silver run -------------------------------------------------------------------


def eight(w, monkeypatch, fails):
    """Eight items; `fails` maps an item to the error it ends with."""

    async def items(source_id, full, after):
        return [
            SimpleNamespace(id=name, external_id=name)
            for name in EIGHT
            if after is None or name > after
        ]

    async def item(row, *args):
        w.seen.append(row.external_id)
        if row.external_id in fails:
            raise fails[row.external_id]
        return True

    monkeypatch.setattr(engine, "_silver_items", items)
    monkeypatch.setattr(engine, "_silver_item", item)


@pytest.mark.parametrize("slice_s", [600, 0.0])
def test_04_8_silver_stops_after_five_infrastructure_errors_in_a_row(world, monkeypatch, slice_s):
    w = world
    eight(w, monkeypatch, {name: down() for name in EIGHT})
    asyncio.run(layer(w, slice_s))
    rest(w)
    assert w.seen == EIGHT[:5]
    assert (w.run.status, w.run.error) == ("failed", "vector_store_unavailable")
    assert (w.run.listed, w.run.added, w.run.updated) == (5, 0, 0)
    assert [e.get("external_id") for e in w.run.errors] == [*EIGHT[:5], None]


def test_04_8_one_success_starts_the_count_again(world, monkeypatch):
    w = world
    eight(w, monkeypatch, {name: down() for name in EIGHT if name != "b4"})
    asyncio.run(layer(w, 600))
    assert w.seen == EIGHT and (w.run.status, w.run.added) == ("completed", 1)
    assert len(w.run.errors) == 7


def test_04_8_the_embedding_service_counts_and_a_bad_file_does_not(world, monkeypatch):
    w = world
    bad = SourceError("docling_failed", "broken")
    eight(w, monkeypatch, {name: bad for name in EIGHT})
    asyncio.run(layer(w, 600))
    assert w.seen == EIGHT and w.run.status == "completed"

    failed = ingest.DocumentFailed("embedding_failed", infrastructure=True)
    assert ingest.failure(failed) == ("embedding_failed", True)
    assert ingest.failure(ingest.EmbeddingFailed("EgressError")) == ("embedding_failed", True)
    assert ingest.failure(down()) == ("vector_store_unavailable", True)
    assert ingest.failure(RuntimeError("content")) == ("ingest_failed", False)


# --- a rebuild -------------------------------------------------------------------------------


@pytest.fixture
def statuses(monkeypatch):
    seen = []

    async def set_status(document_id, status, error):
        seen.append((document_id, status, error))

    monkeypatch.setattr(ingest, "_set_status", set_status)
    return seen


def test_04_8_a_rebuild_goes_on_after_an_unexpected_error(statuses):
    rows = documents(3)

    async def one(document_id):
        if document_id == rows[1][0]:
            raise ValueError("the text of a customer")
        return SimpleNamespace(reused=1, embedded=2)

    report = asyncio.run(ingest._reindex_slice(rows, one, None, None))
    assert (report.documents, report.failed, report.reused, report.embedded) == (3, 1, 2, 4)
    assert report.errors == {rows[1][0]: "ingest_failed"}
    assert statuses == [(rows[1][0], "failed", "ingest_failed: ValueError")]


def test_04_8_a_rebuild_ends_when_the_database_is_away(monkeypatch):
    async def away(*args):
        raise ConnectionError("refused")

    async def one(document_id):
        raise ConnectionError("refused")

    monkeypatch.setattr(ingest, "_set_status", away)
    with pytest.raises(ConnectionError):
        asyncio.run(ingest._reindex_slice(documents(3), one, None, None))


def rebuild(rows, one, slice_s):
    """Every slice of a rebuild, like the worker: the position alone goes from one to the next."""
    done, position = 0, None
    while True:
        report = asyncio.run(ingest._reindex_slice(rows[done:], one, position, slice_s))
        done, position = done + report.documents, report.position
        if position is None:
            return done


@pytest.mark.parametrize("slice_s", [None, 0])
def test_04_8_a_rebuild_stops_after_five_infrastructure_errors_in_a_row(statuses, slice_s):
    rows, seen = documents(8), []

    async def one(document_id):
        seen.append(document_id)
        raise down()

    with pytest.raises(ingest.ReindexStopped) as stopped:
        rebuild(rows, one, slice_s)
    assert stopped.value.code == "vector_store_unavailable"
    assert "vector_store_unavailable" in str(stopped.value)
    assert seen == [row[0] for row in rows[:5]] == [s[0] for s in statuses]


@pytest.mark.parametrize("slice_s", [None, 0])
def test_04_8_a_success_in_between_keeps_the_rebuild_going(statuses, slice_s):
    rows = documents(8)

    async def one(document_id):
        if document_id == rows[4][0]:
            return SimpleNamespace(reused=0, embedded=0)
        raise down()

    assert rebuild(rows, one, slice_s) == 8 and len(statuses) == 7


# --- Qdrant's open files ---------------------------------------------------------------------


def test_04_8_qdrant_may_open_enough_files():
    compose = yaml.safe_load((REPO / "deploy" / "docker-compose.yml").read_text("utf-8"))
    limit = compose["services"]["qdrant"]["ulimits"]["nofile"]
    assert limit == {"soft": 65536, "hard": 65536}


@pytest.mark.parametrize(("mode", "opened"), [("full", 1), ("delta", 0)])
def test_04_8_r1_a_full_run_opens_its_items_before_the_first_slice_only(world, mode, opened):
    world.run.mode = mode
    assert asyncio.run(layer(world))["status"] == "running"
    rest(world)
    assert (world.run.status, world.opened) == ("completed", opened)


@pytest.mark.parametrize(
    ("status", "broken", "code"),
    [
        (413, "PUT", "vector_store_rejected"),
        (500, "PUT", "vector_store_error"),
        # No document in this request: an address or a proxy that is wrong, for every document.
        (400, "GET", "vector_store_error"),
        (400, "POST", "vector_store_error"),
    ],
)
def test_04_8_r2_only_a_refused_write_of_points_is_about_the_document(
    monkeypatch, status, broken, code
):
    class Client:
        def __init__(self, **_):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def request(self, method, url, **_):
            body = {"result": {"collections": [{"name": "kb_x"}]}}
            good = SimpleNamespace(status_code=200, content=b"{}", json=lambda: body)
            return SimpleNamespace(status_code=status) if method == broken else good

    monkeypatch.setattr(qdrant, "SafeOutboundClient", Client)
    store = qdrant.QdrantStore(
        SimpleNamespace(qdrant_url="http://qdrant:6333", qdrant_api_key=None)
    )
    record = VectorRecord(
        chunk_id=uuid.uuid4(),
        kb_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        dense=[0.1],
        sparse=None,
        acl_roles=(),
        acl_users=(),
        page=None,
        section_path=None,
        metadata={},
    )

    async def publish():
        await store.delete_by_document(record.document_id)
        await store.upsert([record])

    with pytest.raises(VectorStoreError) as error:
        asyncio.run(publish())
    assert error.value.code == code
    assert ingest.failure(error.value) == (code, code == "vector_store_error")
