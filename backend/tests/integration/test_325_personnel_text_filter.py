"""FOLLOWUP-325 (KARARLAR 2026-12-17): `PERSONNEL_TEXT_FILTER=pii_regex` takes personnel-data
sources (PRSIM, `prsim*` folders) without name recognition, for the whole installation.

- A personnel-data source is registered and synced without `pii_ner`; its records are masked
  with `pii_regex` (identifiers masked, names not), never left unmasked.
- A source already synced under `pii_ner` switches without a new download and without a PATCH
  (`text_filter_locked` is not in the way): its documents are converted again with `pii_regex`
  at the next silver run or rebuild, and their label says so.
- reindex and ingest-raw no longer refuse personnel data (`prsim_requires_ner`,
  `text_filter_mismatch`) under the setting; the customer-data stop of ingest-raw stays.

The default (`pii_ner`) is today's behaviour: the 263, 08t and 19 tests run unchanged.
"""

import asyncio
import uuid
from pathlib import Path

import pytest

from ffcore.guardrails.findings import Finding
from ffcore.knowledge import ingest, ingest_mask, raw_ingest
from ffcore.knowledge.jobs import get_vector_store
from tests.converters import convert_without_weights
from tests.integration import sources_support
from tests.integration.sources_support import (
    create_fs_source,
    document_text,
    drain,
    sources_url,
    sync,
    write_tree,
)
from tests.integration.test_04a_api import create_kb, kb_url, queue, settings, world
from tests.integration.test_08t_21_text_filter_mismatch import _run
from tests.integration.test_19_ingest_raw import PRSIM_BODY, _prsim_tree, _rows

src_world = sources_support.src_world
__all__ = ["queue", "settings", "world"]  # fixtures used by name below
NAME = "Ayşe Demir"
EMAIL = "destek@example.test"
REGEX_LABEL = f"pii_regex@{ingest_mask.PII_REGEX_VERSION}"
NER_LABEL = f"pii_ner@{ingest_mask.PII_NER_VERSION}"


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
        raise AssertionError("the pii_regex setting asked the NER")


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


def _prsim_root(w):
    (w["base"] / "prsim").mkdir(exist_ok=True)
    write_tree(
        w["base"] / "prsim",
        {"ozluk.md": document_text("Özlük", f"Personel {NAME}, iletişim {EMAIL}.")},
    )


def _prsim_on_path(w):
    """A `prsim/` folder under an ordinary root: only the engine's path rule sees it."""
    write_tree(w["root"], {"prsim/ozluk.md": document_text("Özlük", f"Personel {NAME}, {EMAIL}.")})


def _assert_regex_masked(pg, kb_id):
    rows, chunks = _texts(pg, kb_id)
    assert len(rows) == 1
    silver_path, meta = rows[0]
    silver = Path(silver_path).read_text(encoding="utf-8")
    assert meta["text_filter"] == REGEX_LABEL
    assert EMAIL not in chunks and EMAIL not in silver and "[EMAIL_ADDRESS]" in chunks
    assert NAME in chunks and "[PERSON]" not in chunks  # names are not masked: the decision
    return meta


# --- sources (API + engine) ---


@pytest.mark.parametrize("key", ["prsim", "ik"])  # "ik": only the root says personnel data
@pytest.mark.parametrize("text_filter", [None, "pii_regex", "pii_ner"])
def test_325_prsim_source_accepted_and_regex_masked(src_world, pg, monkeypatch, text_filter, key):
    w = src_world
    w["settings"].personnel_text_filter = "pii_regex"
    _no_ner(monkeypatch)
    _prsim_root(w)
    source = create_fs_source(w, key=key, root="prsim", text_filter=text_filter)
    assert source["text_filter"] == text_filter  # the source keeps what was asked
    sync(w, source["id"])
    raw, *_ = drain(w)
    assert raw["errors"] == [] and raw["added"] == 1
    _assert_regex_masked(pg, w["kb"])


def test_325_prsim_folder_on_the_path_without_a_filter_is_regex_masked(src_world, pg, monkeypatch):
    """A personnel-data item of a source with no filter is never indexed unmasked."""
    w = src_world
    w["settings"].personnel_text_filter = "pii_regex"
    _no_ner(monkeypatch)
    _prsim_on_path(w)
    source = create_fs_source(w)
    assert source["text_filter"] is None
    sync(w, source["id"])
    raw, *_ = drain(w)
    assert raw["errors"] == [] and raw["added"] == 1
    _assert_regex_masked(pg, w["kb"])


@pytest.mark.parametrize("key", ["prsim", "ik"])
def test_325_existing_pii_ner_source_switches_at_the_next_silver_run(
    src_world, pg, monkeypatch, fake_ner, key
):
    w = src_world
    _prsim_root(w)
    source = create_fs_source(w, key=key, root="prsim", text_filter="pii_ner")
    sync(w, source["id"])
    drain(w)
    rows, chunks = _texts(pg, w["kb"])
    assert rows[0][1]["text_filter"] == NER_LABEL and NAME not in chunks
    raw_before = pg.execute(
        "SELECT raw_path, sha256, id FROM documents WHERE kb_id = %s", (w["kb"],)
    ).fetchall()
    url = sources_url(w, f"/{source['id']}")
    assert w["super"].get(url).json()["text_filter_locked"] is True

    w["settings"].personnel_text_filter = "pii_regex"
    _no_ner(monkeypatch)
    sync(w, source["id"], layer="silver", mode="full")
    (silver, *_) = drain(w)
    assert silver["errors"] == [], silver
    meta = _assert_regex_masked(pg, w["kb"])
    assert NAME not in str(meta.get("title"))  # metadata masked at registration stays masked
    # No new download, no new version: the same document, its raw file as it was.
    assert (
        pg.execute(
            "SELECT raw_path, sha256, id FROM documents WHERE kb_id = %s", (w["kb"],)
        ).fetchall()
        == raw_before
    )
    # The source row is not touched: nothing to unlock, the setting decides.
    assert w["super"].get(url).json()["text_filter"] == "pii_ner"


def test_325_silver_takes_personnel_data_when_the_filter_is_gone(src_world, pg, monkeypatch):
    """The 263 R-022-8 case under the setting: the silver run masks with pii_regex."""
    w = src_world
    w["settings"].personnel_text_filter = "pii_regex"
    _no_ner(monkeypatch)
    _prsim_on_path(w)
    source = create_fs_source(w, text_filter="pii_ner")
    sync(w, source["id"])
    pg.execute("UPDATE data_sources SET text_filter = NULL WHERE id = %s", (source["id"],))
    drain(w)
    _assert_regex_masked(pg, w["kb"])


def test_325_reindex_takes_unlabelled_personnel_data_with_pii_regex(src_world, pg, monkeypatch):
    w = src_world
    w["settings"].personnel_text_filter = "pii_regex"
    _no_ner(monkeypatch)
    _prsim_on_path(w)
    source = create_fs_source(w, text_filter="pii_ner")
    sync(w, source["id"])
    drain(w)
    pg.execute(
        "UPDATE documents SET metadata = metadata - 'text_filter' WHERE kb_id = %s", (w["kb"],)
    )
    kb = uuid.UUID(w["kb"])
    assert asyncio.run(ingest.check_reindex_silver(kb, full=True, settings=w["settings"])) == 0
    settings = w["settings"]
    asyncio.run(
        ingest.reindex_silver(
            kb,
            full=True,
            settings=settings,
            store=get_vector_store(settings),
            embed_client=ingest.LocalEmbedClient(settings),
            convert=convert_without_weights,
        )
    )
    _assert_regex_masked(pg, w["kb"])


# --- ingest-raw and reindex (PRSIM tree) ---


def _regex(settings):
    return settings.model_copy(update={"personnel_text_filter": "pii_regex"})


def test_325_ingest_raw_prsim_with_the_setting(world, pg, settings, tmp_path, monkeypatch):
    _no_ner(monkeypatch)
    kb = create_kb(world, key="prsim-325")
    tree = _prsim_tree(tmp_path, PRSIM_BODY + f"\nTalep sahibi {NAME}.\n")
    report = _run(
        _regex(settings), pg, world, kb["key"], tree, sources=["jira:PRSIM"], text_filter="pii_ner"
    )
    assert report.rejected == {} and report.statuses == {"indexed": 1}, report.lines()
    ((status, _, meta),) = _rows(pg, kb["id"]).values()
    assert status == "indexed" and meta["text_filter"] == REGEX_LABEL
    _, chunks = _texts(pg, kb["id"])
    assert NAME in chunks and "destek@example.test" not in chunks


def test_325_ingest_raw_default_still_refuses_prsim_without_ner(world, pg, settings, tmp_path):
    kb = create_kb(world, key="prsim-325-default")
    tree = _prsim_tree(tmp_path, PRSIM_BODY)
    with pytest.raises(Exception) as refused:
        _run(settings, pg, world, kb["key"], tree, sources=["jira:PRSIM"], text_filter="pii_regex")
    assert getattr(refused.value, "code", None) == "prsim_requires_ner"


def test_325_existing_pii_ner_record_no_mismatch_then_reindexed(
    world, pg, settings, tmp_path, monkeypatch, fake_ner
):
    kb = create_kb(world, key="prsim-325-switch")
    tree = _prsim_tree(tmp_path, PRSIM_BODY + f"\nTalep sahibi {NAME}.\n")
    first = _run(
        settings, pg, world, kb["key"], tree, sources=["jira:PRSIM"], text_filter="pii_ner"
    )
    assert first.statuses == {"indexed": 1}, first.lines()
    ((_, _, meta),) = _rows(pg, kb["id"]).values()
    assert meta["text_filter"] == NER_LABEL

    _no_ner(monkeypatch)
    regex = _regex(settings)
    again = _run(regex, pg, world, kb["key"], tree, sources=["jira:PRSIM"], text_filter="pii_ner")
    assert again.text_filter_mismatch == 0 and again.outcomes == {"unchanged": 1}, again.lines()

    assert (
        asyncio.run(ingest.check_reindex_silver(uuid.UUID(kb["id"]), full=True, settings=regex))
        == 0
    )
    asyncio.run(
        ingest.reindex_silver(
            uuid.UUID(kb["id"]),
            full=True,
            settings=regex,
            store=get_vector_store(regex),
            embed_client=ingest.LocalEmbedClient(regex),
            convert=convert_without_weights,
        )
    )
    ((status, _, meta),) = _rows(pg, kb["id"]).values()
    assert status == "indexed" and meta["text_filter"] == REGEX_LABEL
    _, chunks = _texts(pg, kb["id"])
    assert NAME in chunks and "destek@example.test" not in chunks


def _failing(path, filename, s):
    raise RuntimeError("conversion failed in the test")


def test_325_reindex_m3_record_without_flag_under_the_setting(
    world, pg, settings, queue, tmp_path, app
):
    """The 08t_30 case: refused by default (that test), taken under the setting, the API too."""
    from ffcore.core.config import get_settings

    kb = create_kb(world, key="prsim-325-m3")
    tree = _prsim_tree(tmp_path, PRSIM_BODY)
    m3 = _run(
        settings,
        pg,
        world,
        kb["key"],
        tree,
        sources=["jira:PRSIM"],
        text_filter="pii_regex",
        accept=True,
        convert=_failing,
    )
    assert m3.statuses == {"failed": 1}, m3.lines()
    kb_id = uuid.UUID(kb["id"])
    with pytest.raises(ingest.ReindexRefused):
        asyncio.run(ingest.check_reindex_silver(kb_id, full=False, settings=settings))
    regex = _regex(settings)
    assert asyncio.run(ingest.check_reindex_silver(kb_id, full=False, settings=regex)) == 0
    app.dependency_overrides[get_settings] = lambda: regex
    response = world["analyst"].post(
        f"{kb_url(world, kb['id'])}/reindex", json={"layer": "silver", "full": False}
    )
    assert response.status_code == 202, response.text


def test_325_customer_data_still_stops_ingest_raw(world, pg, settings, tmp_path, monkeypatch):
    _no_ner(monkeypatch)
    kb = create_kb(world, key="prsim-325-customer")
    iban = "TR33 0006 1005 1978 6457 8413 26"
    tree = _prsim_tree(tmp_path, PRSIM_BODY + f"\nIBAN {iban}\n")
    with pytest.raises(raw_ingest.RawIngestError) as stopped:
        _run(
            _regex(settings),
            pg,
            world,
            kb["key"],
            tree,
            sources=["jira:PRSIM"],
            text_filter="pii_ner",
        )
    assert stopped.value.code == "customer_data_suspected"
    assert _rows(pg, kb["id"]) == {}
