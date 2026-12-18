"""FOLLOWUP-325 (KARARLAR 2026-12-17, K-106-0060): `INGEST_NAME_MASKING=false` applies
`pii_regex` wherever `pii_ner` is asked, in every source (PRSIM and Confluence included).

- A source keeps its registered `text_filter` (`pii_ner`); the API also gives
  `effective_text_filter`. The document label says what was applied (`pii_regex@<n>`) and the
  asked filter stays in `text_filter_requested`.
- Nothing is downloaded again: a document written under `pii_ner` is converted with `pii_regex`
  at its next silver run; turned on again, the next silver run masks names again, metadata too.
- ingest-raw asks no NER and does not refuse those records as `text_filter_mismatch`; a reindex
  does not refuse them as `prsim_requires_ner`. The customer-data stop of ingest-raw stays.
- The three services publish their value; `/readyz` says `ingest_name_masking_mismatch` when
  they differ.

With `true` (the test stacks say it in .env.test; the product default is `false`, K-106-0071) the
263, 08t, 19 and 16 tests run unchanged.
"""

import asyncio
import json
import uuid
from pathlib import Path

import pytest
import redis

from ffcore.guardrails.findings import Finding
from ffcore.knowledge import ingest, ingest_mask, name_masking, raw_ingest
from ffcore.knowledge.jobs import get_vector_store
from tests.converters import convert_without_weights
from tests.integration import sources_support
from tests.integration import test_04a_readyz as r04a
from tests.integration.sources_support import (
    create_fs_source,
    document_text,
    drain,
    sources_url,
    sync,
    write_tree,
)
from tests.integration.test_04a_api import create_kb, queue, settings, world
from tests.integration.test_04a_readyz import _checks
from tests.integration.test_08t_21_text_filter_mismatch import _run
from tests.integration.test_19_ingest_raw import PRSIM_BODY, _rows

src_world = sources_support.src_world
ready_app = r04a.ready_app
__all__ = ["queue", "ready_app", "settings", "world"]  # fixtures used by name below
NAME = "Ayşe Demir"
EMAIL = "destek@example.test"
REGEX = f"pii_regex@{ingest_mask.PII_REGEX_VERSION}"
NER = f"pii_ner@{ingest_mask.PII_NER_VERSION}"


class FakeNer:
    model, revision = "acme/turkish-ner", "0123456789abcdef"

    async def find(self, text, categories):
        out, start = [], text.find(NAME)
        while start != -1:
            out.append(Finding("PERSON", start, start + len(NAME), 0.97, "ner", NAME))
            start = text.find(NAME, start + 1)
        return out


class NoNer:
    async def find(self, text, categories):
        raise AssertionError("name masking is off, the NER was asked")


@pytest.fixture
def fake_ner(monkeypatch):
    monkeypatch.setattr(ingest_mask, "ner_client", lambda: FakeNer())


def _no_ner(monkeypatch):
    monkeypatch.setattr(ingest_mask, "ner_client", lambda: NoNer())


def _texts(pg, kb_id):
    rows = pg.execute(
        "SELECT silver_path, metadata FROM documents WHERE kb_id = %s AND deleted_at IS NULL",
        (kb_id,),
    ).fetchall()
    chunks = " ".join(
        r[0] for r in pg.execute("SELECT text FROM chunks WHERE kb_id = %s", (kb_id,))
    )
    return rows, chunks


def _assert_regex(pg, kb_id):
    rows, chunks = _texts(pg, kb_id)
    assert len(rows) == 1
    silver_path, meta = rows[0]
    silver = Path(silver_path).read_text(encoding="utf-8")
    assert meta["text_filter"] == REGEX and meta["text_filter_requested"] == "pii_ner"
    assert EMAIL not in chunks and EMAIL not in silver and "[EMAIL_ADDRESS]" in chunks
    assert NAME in chunks and "[PERSON]" not in chunks  # names are not looked for: the decision
    return meta


def _assert_ner(pg, kb_id):
    rows, chunks = _texts(pg, kb_id)
    assert len(rows) == 1 and rows[0][1]["text_filter"] == NER
    assert NAME not in chunks and "[PERSON]" in chunks and EMAIL not in chunks
    return rows[0][1]


# --- sources (API + engine) ---


@pytest.mark.parametrize("root", ["paylasim", "prsim"])  # an ordinary and a personnel folder
def test_325_off_pii_ner_source_is_regex_masked(src_world, pg, monkeypatch, root):
    w = src_world
    w["settings"].ingest_name_masking = False
    _no_ner(monkeypatch)
    (w["base"] / root).mkdir(exist_ok=True)
    write_tree(w["base"] / root, {"ozluk.md": document_text("Özlük", f"{NAME}, {EMAIL}.")})
    source = create_fs_source(w, key=root, root=root, text_filter="pii_ner")
    # The registered filter stays what was asked; the API says what is applied.
    assert source["text_filter"] == "pii_ner" and source["effective_text_filter"] == "pii_regex"
    sync(w, source["id"])
    raw, *_ = drain(w)
    assert raw["errors"] == [] and raw["added"] == 1
    _assert_regex(pg, w["kb"])


def test_325_off_does_not_open_personnel_data_to_other_filters(src_world, monkeypatch):
    """The registration rule is on the registered value: a PRSIM folder still needs pii_ner."""
    w = src_world
    w["settings"].ingest_name_masking = False
    (w["base"] / "prsim").mkdir()
    for text_filter in (None, "pii_regex"):
        refused = w["super"].post(
            sources_url(w),
            json={
                "key": f"prsim-{text_filter or 'none'}".replace("_", "-"),
                "name": "PRSIM",
                "kb_id": w["kb"],
                "kind": "fs",
                "config": {"root": "prsim"},
                "text_filter": text_filter,
            },
        )
        assert refused.status_code == 422, refused.text
        assert refused.json()["error"]["code"] == "prsim_requires_ner"


@pytest.mark.parametrize(("asked", "effective"), [(None, None), ("pii_regex", "pii_regex")])
def test_325_effective_text_filter_follows_the_asked_one(src_world, asked, effective):
    w = src_world
    w["settings"].ingest_name_masking = False
    source = create_fs_source(w, text_filter=asked) if asked else create_fs_source(w)
    assert source["effective_text_filter"] == effective
    got = w["admin"].get(sources_url(w, f"/{source['id']}")).json()
    assert got["effective_text_filter"] == effective


def test_325_on_effective_text_filter_is_pii_ner(src_world):
    w = src_world
    source = create_fs_source(w, text_filter="pii_ner")
    assert source["effective_text_filter"] == "pii_ner"


def test_325_existing_source_switches_at_the_next_silver_run_and_back(
    src_world, pg, monkeypatch, fake_ner
):
    w = src_world
    write_tree(w["root"], {"izin.md": document_text("İzin", f"Sorumlu {NAME}, {EMAIL}.")})
    source = create_fs_source(w, text_filter="pii_ner")
    sync(w, source["id"])
    drain(w)
    _assert_ner(pg, w["kb"])
    before = pg.execute(
        "SELECT id, raw_path, sha256, version FROM documents WHERE kb_id = %s", (w["kb"],)
    ).fetchall()
    url = sources_url(w, f"/{source['id']}")
    assert w["super"].get(url).json()["text_filter_locked"] is True

    # Off: the next silver run with all documents converts with pii_regex; no download.
    w["settings"].ingest_name_masking = False
    _no_ner(monkeypatch)
    sync(w, source["id"], layer="silver", mode="full")
    (silver, *_) = drain(w)
    assert silver["errors"] == [], silver
    _assert_regex(pg, w["kb"])
    same = "SELECT id, raw_path, sha256, version FROM documents WHERE kb_id = %s"
    assert pg.execute(same, (w["kb"],)).fetchall() == before  # same document, same raw
    got = w["super"].get(url).json()
    assert (got["text_filter"], got["effective_text_filter"]) == ("pii_ner", "pii_regex")

    # On again: names are masked again at the next silver run.
    w["settings"].ingest_name_masking = True
    monkeypatch.setattr(ingest_mask, "ner_client", lambda: FakeNer())
    sync(w, source["id"], layer="silver", mode="full")
    (silver, *_) = drain(w)
    assert silver["errors"] == [], silver
    meta = _assert_ner(pg, w["kb"])
    assert meta["text_filter_requested"] == "pii_ner"


# --- ingest-raw and reindex ---


SERVICES = ("api", "ingest-worker", "sync-worker")


@pytest.fixture(autouse=True)
def _published_values(app_settings):
    """Each test starts with no published value (R-325-0001 MINOR-1: a `false` run stops while
    another service says `true`). What the stack's services published before is written back
    afterwards (R-325-0002 NIT-2): later files see the same values as without this one."""
    client = redis.Redis.from_url(app_settings.redis_url.get_secret_value())
    before = client.hgetall(name_masking.KEY)
    client.delete(name_masking.KEY)
    try:
        yield
    finally:
        client.delete(name_masking.KEY)
        if before:
            client.hset(name_masking.KEY, mapping=before)
        client.close()


def _off(settings):
    """`false` here and in every service, as an installation set to `false` says."""
    client = redis.Redis.from_url(settings.redis_url.get_secret_value())
    try:
        client.hset(name_masking.KEY, mapping=dict.fromkeys(SERVICES, "false"))
    finally:
        client.close()
    return settings.model_copy(update={"ingest_name_masking": False})


def _tree(tmp_path, body, *, source="jira:PRSIM", title="PRSIM-1"):
    space = source.split(":", 1)[1]
    path = tmp_path / "raw" / "jira" / space / "PRSIM-1" / "PRSIM-1.md"
    path.parent.mkdir(parents=True)
    path.write_text(body, encoding="utf-8")
    meta = {"source": source, "source_item_id": f"{source}-1", "title": title}
    Path(f"{path}.meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return tmp_path / "raw"


def _reindex(settings, kb):
    return asyncio.run(
        ingest.reindex_silver(
            uuid.UUID(str(kb["id"])),
            full=True,
            settings=settings,
            store=get_vector_store(settings),
            embed_client=ingest.LocalEmbedClient(settings),
            convert=convert_without_weights,
        )
    )


@pytest.mark.parametrize("source", ["jira:PRSIM", "confluence:OCR"])
def test_325_ingest_raw_off_asks_no_ner(world, pg, settings, tmp_path, monkeypatch, source):
    _no_ner(monkeypatch)
    kb = create_kb(world, key=f"off-{source.split(':')[1].lower()}")
    tree = _tree(tmp_path, PRSIM_BODY + f"\nTalep sahibi {NAME}.\n", source=source)
    report = _run(
        _off(settings), pg, world, kb["key"], tree, sources=[source], text_filter="pii_ner"
    )
    assert report.rejected == {} and report.statuses == {"indexed": 1}, report.lines()
    assert report.manifest()["text_filter"] == REGEX  # the manifest says what was applied
    ((status, _, meta),) = _rows(pg, kb["id"]).values()
    assert status == "indexed" and meta["text_filter"] == REGEX
    assert meta["text_filter_requested"] == "pii_ner"
    _, chunks = _texts(pg, kb["id"])
    assert NAME in chunks and EMAIL not in chunks


def test_325_ingest_raw_existing_pii_ner_record_then_reindex_and_back(
    world, pg, settings, tmp_path, monkeypatch, fake_ner
):
    kb = create_kb(world, key="off-switch")
    tree = _tree(tmp_path, PRSIM_BODY + f"\nTalep sahibi {NAME}.\n", title=f"{NAME} talebi")
    first = _run(
        settings, pg, world, kb["key"], tree, sources=["jira:PRSIM"], text_filter="pii_ner"
    )
    assert first.statuses == {"indexed": 1}, first.lines()
    ((_, _, meta),) = _rows(pg, kb["id"]).values()
    assert meta["text_filter"] == NER and NAME not in meta["title"]

    _no_ner(monkeypatch)
    off = _off(settings)
    again = _run(off, pg, world, kb["key"], tree, sources=["jira:PRSIM"], text_filter="pii_ner")
    assert again.text_filter_mismatch == 0 and again.outcomes == {"unchanged": 1}, again.lines()
    assert asyncio.run(ingest.check_reindex_silver(uuid.UUID(kb["id"]), full=True)) == 0
    _reindex(off, kb)
    ((status, _, meta),) = _rows(pg, kb["id"]).values()
    assert status == "indexed" and meta["text_filter"] == REGEX
    _, chunks = _texts(pg, kb["id"])
    assert NAME in chunks and EMAIL not in chunks
    # Converted under pii_regex but asked pii_ner: no prsim_requires_ner, with the default too.
    assert asyncio.run(ingest.check_reindex_silver(uuid.UUID(kb["id"]), full=True)) == 0

    # R-325-0001 MINOR-2b: back on, ingest-raw converts the same bytes again (`names_due`)
    # instead of counting them unchanged; the names leave the chunks.
    monkeypatch.setattr(ingest_mask, "ner_client", lambda: FakeNer())
    back = _run(settings, pg, world, kb["key"], tree, sources=["jira:PRSIM"], text_filter="pii_ner")
    assert back.text_filter_mismatch == 0 and back.outcomes == {"retried": 1}, back.lines()
    ((status, _, meta),) = _rows(pg, kb["id"]).values()
    assert status == "indexed" and meta["text_filter"] == NER and NAME not in meta["title"]
    _, chunks = _texts(pg, kb["id"])
    assert NAME not in chunks and EMAIL not in chunks
    again = _run(
        settings, pg, world, kb["key"], tree, sources=["jira:PRSIM"], text_filter="pii_ner"
    )
    assert again.outcomes == {"unchanged": 1}, again.lines()

    _reindex(settings, kb)
    ((status, _, meta),) = _rows(pg, kb["id"]).values()
    assert status == "indexed" and meta["text_filter"] == NER
    _, chunks = _texts(pg, kb["id"])
    assert NAME not in chunks


def test_325_ingest_raw_off_registers_metadata_with_pii_regex(
    world, pg, settings, tmp_path, monkeypatch, fake_ner
):
    """Off, then on: the title registered with regex only gets its names masked at reindex."""
    kb = create_kb(world, key="off-title")
    tree = _tree(tmp_path, PRSIM_BODY, title=f"{NAME} talebi")
    _no_ner(monkeypatch)
    _run(_off(settings), pg, world, kb["key"], tree, sources=["jira:PRSIM"], text_filter="pii_ner")
    ((_, _, meta),) = _rows(pg, kb["id"]).values()
    assert NAME in meta["title"] and meta["text_filter"] == REGEX
    monkeypatch.setattr(ingest_mask, "ner_client", lambda: FakeNer())
    _reindex(settings, kb)
    ((_, _, meta),) = _rows(pg, kb["id"]).values()
    assert NAME not in meta["title"] and meta["text_filter"] == NER


def test_325_customer_data_still_stops_ingest_raw(world, pg, settings, tmp_path, monkeypatch):
    _no_ner(monkeypatch)
    kb = create_kb(world, key="off-customer")
    tree = _tree(tmp_path, PRSIM_BODY + "\nIBAN TR33 0006 1005 1978 6457 8413 26\n")
    with pytest.raises(raw_ingest.RawIngestError) as stopped:
        _run(
            _off(settings),
            pg,
            world,
            kb["key"],
            tree,
            sources=["jira:PRSIM"],
            text_filter="pii_ner",
        )
    assert stopped.value.code == "customer_data_suspected"
    assert _rows(pg, kb["id"]) == {}


# --- the same value in every service ---


@pytest.fixture
def masking_hash(app_settings):
    client = redis.Redis.from_url(app_settings.redis_url.get_secret_value())
    client.delete(name_masking.KEY)
    yield client
    client.delete(name_masking.KEY)
    client.close()


def test_325_readyz_says_when_services_differ(client_factory, ready_app, masking_hash):
    asyncio.run(name_masking.publish(ready_app["settings"], "api"))
    masking_hash.hset(name_masking.KEY, "ingest-worker", "true")
    ok = _checks(client_factory().get("/readyz"))["ingest_name_masking"]
    assert ok["status"] == "ok" and ok["detail"] == "api=true, ingest-worker=true"

    masking_hash.hset(name_masking.KEY, "sync-worker", "false")
    response = client_factory().get("/readyz")
    assert response.status_code == 503
    check = _checks(response)["ingest_name_masking"]
    assert check["status"] == "failed" and check["code"] == "ingest_name_masking_mismatch"
    assert check["detail"] == "api=true, ingest-worker=true, sync-worker=false"


def test_325_run_warns_with_the_code(app_settings, masking_hash, caplog):
    caplog.set_level("ERROR", logger="ffcore.knowledge.name_masking")
    masking_hash.hset(name_masking.KEY, mapping={"api": "true", "sync-worker": "false"})
    asyncio.run(name_masking.warn_if_mismatch(app_settings, "ingest-raw"))
    messages = [r.getMessage() for r in caplog.records]
    assert any("ingest_name_masking_mismatch" in m and "sync-worker=false" in m for m in messages)


def test_325_ingest_raw_off_stops_while_another_service_masks(
    world, pg, settings, tmp_path, monkeypatch
):
    """R-325-0001 MINOR-1: names would enter here while the API masks them: refused before any
    work, with the code; nothing is registered."""
    kb = create_kb(world, key="off-stop")
    tree = _tree(tmp_path, PRSIM_BODY + f"\nTalep sahibi {NAME}.\n")
    _no_ner(monkeypatch)
    off = _off(settings)
    client = redis.Redis.from_url(settings.redis_url.get_secret_value())
    try:
        client.hset(name_masking.KEY, "api", "true")
    finally:
        client.close()
    with pytest.raises(raw_ingest.RawIngestError) as stopped:
        _run(off, pg, world, kb["key"], tree, sources=["jira:PRSIM"], text_filter="pii_ner")
    assert stopped.value.code == "ingest_name_masking_mismatch"
    assert _rows(pg, kb["id"]) == {}
