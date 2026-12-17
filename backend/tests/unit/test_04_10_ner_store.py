"""04-10: what the NER store keeps, when it asks the model again, and who never reads it."""

import asyncio
import logging
import re
from pathlib import Path

import pytest

import ffcore
from ffcore.core.config import get_settings
from ffcore.guardrails.findings import Finding
from ffcore.guardrails.recognizers import ner
from ffcore.knowledge import ingest_mask, ner_store, raw_ingest

NAME = "Ayşe Demir"
TEXT = f"Talep {NAME} tarafından açıldı."
START = TEXT.index(NAME)


class FakeNer:
    def __init__(self, model="acme/turkish-ner", revision="0123456789abcdef", error=None):
        self.model, self.revision, self.error, self.calls = model, revision, error, 0
        self.texts = []

    async def find(self, text, categories):
        self.calls += 1
        self.texts.append(text)
        if self.error is not None:
            raise self.error
        at = text.find(NAME)
        if at == -1:
            return []
        evidence = f"ner {self.model}@{self.revision[:7]} score 0.97"
        return [Finding("PERSON", at, at + len(NAME), 0.97, evidence, NAME)]


@pytest.fixture
def rows(monkeypatch):
    """The table as a dict."""
    kept = {}

    async def read(key):
        return kept.get(key)

    async def write(key, findings):
        kept[key] = findings

    monkeypatch.setattr(ner_store, "_read", read)
    monkeypatch.setattr(ner_store, "_write", write)
    return kept


def find(client, text=TEXT, categories=("PERSON",), settings=None):
    return asyncio.run(ner_store.find(client, text, categories, settings or get_settings()))


def test_04_10_the_second_time_the_model_is_not_asked(rows):
    client = FakeNer()
    first, second = find(client), find(client)
    assert client.calls == 1
    assert second == first and second[0].value == NAME
    assert list(rows.values()) == [[["PERSON", START, START + len(NAME), 0.97]]]
    nothing = "Bu metinde ad yok."
    assert find(client, nothing) == find(client, nothing) == []
    assert client.calls == 2


@pytest.mark.parametrize(
    "setting", ["STRIDE", "NER_TEXT_MAX_CHARS", "NER_WINDOW_OVERLAP_CHARS", "RESULT_VERSION"]
)
def test_04_10_another_window_asks_again(rows, monkeypatch, setting):
    client = FakeNer()
    find(client)
    monkeypatch.setattr(ner, setting, getattr(ner, setting) + 1)
    find(client)
    assert client.calls == 2


def test_04_10_another_joining_rule_or_label_map_asks_again(rows, monkeypatch):
    client = FakeNer()
    find(client)
    monkeypatch.setattr(ner, "AGGREGATION", "simple")
    find(client)
    monkeypatch.setattr(ner, "NER_LABELS", {**ner.NER_LABELS, "NAME": "PERSON"})
    find(client)
    assert client.calls == 3


def test_04_10_another_model_revision_or_category_asks_again(rows):
    find(FakeNer())
    for client, categories in (
        (FakeNer(model="acme/other"), ("PERSON",)),
        (FakeNer(revision="fedcba9876543210"), ("PERSON",)),
        (FakeNer(), ("PERSON", "LOCATION")),
    ):
        find(client, categories=categories)
        assert client.calls == 1
    same = FakeNer()
    find(same, categories=("LOCATION", "PERSON"))  # the order says nothing
    assert same.calls == 0


@pytest.mark.parametrize("library", ["transformers", "tokenizers", "torch"])
def test_04_10_a_library_upgrade_asks_again(rows, monkeypatch, library):
    """Brief decision 3 (R-0410-0001 MINOR-1): word joining and offsets may change with them."""
    client = FakeNer()
    find(client)
    installed = ner.metadata.version
    monkeypatch.setattr(
        ner.metadata, "version", lambda name: "99.0.0" if name == library else installed(name)
    )
    ner.library_versions.cache_clear()
    try:
        find(client)
    finally:
        monkeypatch.undo()
        ner.library_versions.cache_clear()
    assert client.calls == 2


def test_04_10_the_key_holds_the_installed_library_versions():
    libraries = ner.result_settings("m", "r", ["PERSON"])["libraries"]
    assert [name for name, _ in libraries] == ["tokenizers", "torch", "transformers"]
    assert all(version == ner.metadata.version(name) for name, version in libraries)


def test_04_10_the_key_needs_the_secret(rows):
    from pydantic import SecretStr

    settings = get_settings()
    other = settings.model_copy(update={"secret_key": SecretStr("x" * 40)})
    keys = {ner_store.key(FakeNer(), TEXT, ["PERSON"], s) for s in (settings, other)}
    assert len(keys) == 2 and {len(k) for k in keys} == {32}


BROKEN = [
    {"start": 1},
    "PERSON",
    [["PERSON", START]],
    [["PERSON", START, len(TEXT) + 1, 0.9]],
    [["PERSON", -1, 4, 0.9]],
    [["PERSON", 4, 4, 0.9]],
    [["PERSON", "0", 4, 0.9]],
    [["PERSON", True, 4, 0.9]],
    [["PERSON", 0, 4, "0.9"]],
    [["LOCATION", 0, 4, 0.9]],
    [["PERSON", 0, 8, 0.9], ["PERSON", 4, 10, 0.9]],
    [[["PERSON"], 0, 4, 0.9]],
]


@pytest.mark.parametrize("broken", BROKEN)
def test_04_10_a_broken_record_is_logged_asked_again_and_replaced(rows, caplog, broken):
    client = FakeNer()
    good = find(client)
    (key,) = rows
    kept = rows[key]
    rows[key] = broken
    with caplog.at_level(logging.ERROR, "ffcore.knowledge.ner_store"):
        assert find(client) == good
    assert client.calls == 2 and rows[key] == kept
    assert "ner_store_record_broken" in caplog.text
    assert NAME not in caplog.text


def failing(name):
    async def fail(*_):
        raise RuntimeError(f"{name} {TEXT}")

    return fail


@pytest.mark.parametrize("name", ["_read", "_write"])
def test_04_10_a_store_that_fails_does_not_stop_the_text(rows, monkeypatch, caplog, name):
    monkeypatch.setattr(ner_store, name, failing(name))
    monkeypatch.setattr(ingest_mask, "ner_client", lambda: FakeNer())
    with caplog.at_level(logging.ERROR, "ffcore.knowledge.ner_store"):
        masked, counts = asyncio.run(ingest_mask.resolve("pii_ner").mask(TEXT))
    assert masked == "Talep [PERSON] tarafından açıldı." and counts == {"PERSON": 1}
    assert f"ner_store{name}_failed" in caplog.text
    assert NAME not in caplog.text  # a database error may quote what it was given


def test_04_10_a_failed_ner_is_not_kept(rows):
    with pytest.raises(ner.NerUnavailable):
        find(FakeNer(error=ner.NerUnavailable("internal ner failed: 503")))
    assert rows == {}
    assert len(find(FakeNer())) == 1


def test_04_10_ner_switched_off_fails_also_with_a_kept_result(rows):
    settings = get_settings()
    find(FakeNer())
    off = ner.HttpNer(settings.model_copy(update={"ner_model": None, "ner_revision": None}))
    with pytest.raises(ner.NerConfigError):
        find(off)


def test_04_10_a_span_outside_the_text_is_not_kept(rows):
    class Wrong(FakeNer):
        async def find(self, text, categories):
            return [Finding("PERSON", 0, len(text) + 1, 0.9, "ner", text)]

    find(Wrong())
    assert rows == {}


def test_04_10_the_mask_rules_run_again_on_a_kept_result(rows, monkeypatch):
    """The store keeps what the model said; the regex findings cut it on every run."""
    client = FakeNer()
    monkeypatch.setattr(ingest_mask, "ner_client", lambda: client)
    f = ingest_mask.resolve("pii_ner")
    assert asyncio.run(f.mask(TEXT))[0] == "Talep [PERSON] tarafından açıldı."
    card = Finding("CREDIT_CARD", START + 5, START + len(NAME), 1.0, "test", "Demir")
    monkeypatch.setattr(ingest_mask, "recognize", lambda *_: [card])
    assert asyncio.run(f.mask(TEXT))[0] == "Talep [PERSON] [CREDIT_CARD] tarafından açıldı."
    assert client.calls == 1


def test_04_10_the_readiness_check_asks_the_model(rows, monkeypatch):
    client = FakeNer()
    monkeypatch.setattr(ingest_mask, "ner_client", lambda: client)
    for _ in range(2):
        asyncio.run(raw_ingest.check_ner([]))
    assert client.calls == 2 and rows == {}


def test_04_10_each_run_asks_the_model_once_also_when_every_text_is_kept(rows):
    """R-0410-0001 MINOR-2: an API on another model stops the run, kept results or not."""
    client = FakeNer()
    find(client)
    with ner_store.counting() as counts:
        find(client)
        find(client)
    assert client.texts == [TEXT, ner.READINESS_TEXT]
    assert (counts.stored, counts.asked) == (2, 0)


def test_04_10_a_model_mismatch_stops_a_run_whose_texts_are_all_kept(rows, caplog):
    find(FakeNer())
    mismatch = ner.NerUnavailable("API runs another NER", status=200, code="ner_model_mismatch")
    other = FakeNer(error=mismatch)
    with ner_store.counting(), caplog.at_level(logging.ERROR, "ffcore.knowledge.ner_store"):
        for _ in range(2):  # every text of the run, not only the first
            with pytest.raises(ner.NerUnavailable):
                find(other)
    assert other.texts == [ner.READINESS_TEXT] * 2
    assert "ner_store_check_failed code=ner_model_mismatch" in caplog.text
    assert find(other)[0].value == NAME  # outside a run: the kept result, as before


def test_04_10_a_blank_text_asks_nobody(rows, monkeypatch):
    """R-0410-0001 NIT-3: nothing to find, nothing to keep."""
    client = FakeNer()
    monkeypatch.setattr(ingest_mask, "ner_client", lambda: client)
    f = ingest_mask.resolve("pii_ner")
    for blank in ("", "  \n\t "):
        assert asyncio.run(f.mask(blank))[0] == blank
    assert client.calls == 0 and rows == {}


def test_04_10_counts_say_where_the_results_came_from(rows):
    client = FakeNer()
    with ner_store.counting() as counts:
        find(client)
        find(client)
        find(client, "Başka metin")
    assert (counts.stored, counts.asked) == (1, 2)
    find(client)  # outside: nobody counts
    assert (counts.stored, counts.asked) == (1, 2)


def test_04_10_only_the_ingest_filter_reads_the_store():
    """Decision 1: the chat, the guardrail engine and the API's NER endpoint never use it."""
    root = Path(ffcore.__file__).parent
    users = {
        path.relative_to(root).as_posix()
        for path in root.rglob("*.py")
        if re.search(r"\bner_store\b|\bNerResult\b", path.read_text(encoding="utf-8"))
    }
    assert users == {
        "models/__init__.py",
        "models/knowledge.py",
        "knowledge/ner_store.py",
        "knowledge/ingest_mask.py",  # find
        "knowledge/ingest.py",  # counting
        "sources/engine.py",  # counting
        "runtime/worker.py",  # the daily cleanup
    }


def test_04_10_the_daily_pass_cleans_also_in_a_dry_run(monkeypatch):
    from ffcore.runtime import worker
    from ffcore.services import retention_job

    done = []

    async def purge(settings):
        done.append("purge")
        raise RuntimeError("database away")

    async def execute(settings, *, dry_run, trigger, actor_id):
        done.append(("retention", dry_run))

    monkeypatch.setattr(ner_store, "purge", purge)
    monkeypatch.setattr(retention_job, "execute", execute)
    asyncio.run(worker.run_retention({}))
    assert done == ["purge", ("retention", get_settings().retention_dry_run)]
