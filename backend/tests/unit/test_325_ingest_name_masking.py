"""FOLLOWUP-325 (KARARLAR 2026-12-17 "Kişi verisi kaynaklarında ad maskesi kurulum ayarıyla
kalkabilir", K-106-0060): one installation setting, `INGEST_NAME_MASKING`, decides whether the
`pii_ner` text filter looks for person names at ingest.

`false` is the default (K-106-0071: on only where patient or customer names are ingested); `true`
masks names with the NER model. `false`: wherever `pii_ner` is asked (a source's
`text_filter`, `ingest-raw --text-filter`), `pii_regex` is applied; identifiers are still masked.
The asked filter is kept (`text_filter_requested`), the label says what was applied. The backend,
the ingest worker and the sync worker must read the same value: each logs it at start-up and
publishes it in Redis; a difference is `ingest_name_masking_mismatch`.
"""

import asyncio
import importlib
import inspect
import logging
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from pydantic import ValidationError

from ffcore import main
from ffcore.core.config import Settings, get_settings
from ffcore.guardrails.findings import Finding
from ffcore.knowledge import ingest_mask, name_masking, raw_ingest
from tests.dummy import SETTINGS_03A
from tests.unit.conftest import OBO_SECRET, SERVICE_TOKEN

PROFILES = ("llmaas", "airgap")
REPO = Path(__file__).resolve().parents[3]
REGEX = f"pii_regex@{ingest_mask.PII_REGEX_VERSION}"
NER = f"pii_ner@{ingest_mask.PII_NER_VERSION}"


def _settings(profile: str = "llmaas", **extra) -> Settings:
    return Settings(
        deploy_profile=profile,
        offline=profile == "airgap",
        service_token=SERVICE_TOKEN,
        obo_jwt_secret=OBO_SECRET,
        egress_allowlist=[],
        allowed_internal_hosts=[],
        **SETTINGS_03A,
        **extra,
    )


@pytest.mark.parametrize("profile", PROFILES)
def test_325_default_is_off_in_both_profiles(profile, monkeypatch):
    """K-106-0071: names are not masked unless the installation says `true`."""
    monkeypatch.delenv("INGEST_NAME_MASKING", raising=False)
    assert _settings(profile).ingest_name_masking is False


@pytest.mark.parametrize("profile", PROFILES)
def test_325_env_true_is_read(profile, monkeypatch):
    monkeypatch.setenv("INGEST_NAME_MASKING", "true")
    assert _settings(profile).ingest_name_masking is True


@pytest.mark.parametrize("profile", PROFILES)
def test_325_env_false_is_read(profile, monkeypatch):
    monkeypatch.setenv("INGEST_NAME_MASKING", "false")
    assert _settings(profile).ingest_name_masking is False


@pytest.mark.parametrize(
    "value",
    ["", "maybe", "auto", "pii_regex", "1", "0", "yes", "no", "on", "off", "TRUE", "True", " true"],
)
def test_325_other_values_fail_loudly(value, monkeypatch):
    """No silent default: an empty or unknown value stops the start-up."""
    monkeypatch.setenv("INGEST_NAME_MASKING", value)
    with pytest.raises(ValidationError):
        _settings()


# --- the one rule: which filter is applied for an asked one ---


@pytest.mark.parametrize("asked", [None, "pii_regex", "pii_ner"])
def test_325_on_applies_what_was_asked(asked):
    assert ingest_mask.applied_filter(asked, _settings(ingest_name_masking=True)) == asked


@pytest.mark.parametrize(
    ("asked", "applied"), [(None, None), ("pii_regex", "pii_regex"), ("pii_ner", "pii_regex")]
)
def test_325_off_applies_pii_regex_for_pii_ner_only(asked, applied):
    """Never less than asked: no filter stays none, pii_regex stays pii_regex."""
    assert ingest_mask.applied_filter(asked, _settings(ingest_name_masking=False)) == applied


# --- a document's label follows the setting at its next conversion ---


class FakeNer:
    # 04-10: ner_store.find reads the client's model and revision; none here, so the store is
    # passed by and the model is asked directly (this test needs no database).
    model = revision = None

    async def find(self, text, categories):
        start = text.find("Ayşe Demir")
        return [] if start == -1 else [Finding("PERSON", start, start + 10, 0.97, "ner", "x")]


class NoNer:
    async def find(self, text, categories):
        raise AssertionError("name masking is off, the NER was asked")


def test_325_off_switches_a_pii_ner_document_without_the_ner(monkeypatch):
    monkeypatch.setattr(ingest_mask, "ner_client", lambda: NoNer())
    meta = {"source": "jira:PRSIM", "title": "[PERSON] talebi", "text_filter": NER}
    out = asyncio.run(ingest_mask.apply_setting(meta, _settings(ingest_name_masking=False)))
    assert out["text_filter"] == REGEX and out["text_filter_requested"] == "pii_ner"
    assert out["title"] == "[PERSON] talebi"  # masked at registration, stays masked


def test_325_on_again_masks_names_in_the_metadata(monkeypatch):
    monkeypatch.setattr(ingest_mask, "ner_client", lambda: FakeNer())
    meta = {
        "source": "jira:PRSIM",
        "title": "Ayşe Demir talebi",
        "text_filter": REGEX,
        "text_filter_requested": "pii_ner",
        "text_filter_meta_counts": {"EMAIL_ADDRESS": 1},
    }
    out = asyncio.run(ingest_mask.apply_setting(meta, _settings(ingest_name_masking=True)))
    assert out["text_filter"] == NER and out["title"] == "[PERSON] talebi"
    assert out["text_filter_meta_counts"] == {"EMAIL_ADDRESS": 1, "PERSON": 1}
    assert out["source"] == "jira:PRSIM"


@pytest.mark.parametrize("masking", [True, False])
def test_325_asked_pii_regex_is_never_switched(masking, monkeypatch):
    monkeypatch.setattr(ingest_mask, "ner_client", lambda: NoNer())
    meta = {"source": "jira:PRSIM", "title": "t", "text_filter": REGEX}
    settings = _settings(ingest_name_masking=masking)
    assert asyncio.run(ingest_mask.apply_setting(meta, settings)) == meta


def test_325_requested_key_is_never_masked():
    assert "text_filter_requested" in ingest_mask.UNMASKED_KEYS


# --- the regex mask stays: identifiers are masked, only names pass ---


def test_325_pii_regex_masks_identifiers_not_names():
    text = "Personel Ayşe Demir, iletişim destek@example.test, TCKN 10000000146."
    masked, found = asyncio.run(ingest_mask.resolve("pii_regex").mask(text))
    assert "destek@example.test" not in masked and "10000000146" not in masked
    assert "[EMAIL_ADDRESS]" in masked and "[TR_NATIONAL_ID]" in masked
    assert "Ayşe Demir" in masked  # the decision: names are not looked for when it is off
    assert found["EMAIL_ADDRESS"] == 1 and found["TR_NATIONAL_ID"] == 1


# --- visible and the same in every service ---


def test_325_announce_logs_the_value(caplog):
    caplog.set_level(logging.INFO, logger="ffcore.knowledge.name_masking")
    name_masking.announce(_settings(ingest_name_masking=True), "api")
    name_masking.announce(_settings("airgap", ingest_name_masking=False), "sync-worker")
    records = [r for r in caplog.records if r.name == "ffcore.knowledge.name_masking"]
    assert [r.levelno for r in records] == [logging.INFO, logging.WARNING]
    assert "ingest_name_masking=true service=api" in records[0].getMessage()
    assert "ingest_name_masking=false service=sync-worker" in records[1].getMessage()


def test_325_off_warns_with_its_code_and_value_only(caplog):
    """K-106-0071: with `false` the start-up says so with a code and the value, nothing more."""
    caplog.set_level(logging.INFO, logger="ffcore.knowledge.name_masking")
    name_masking.announce(_settings(ingest_name_masking=False), "ingest-worker")
    (record,) = [r for r in caplog.records if r.name == "ffcore.knowledge.name_masking"]
    assert record.levelno == logging.WARNING
    assert record.getMessage().startswith(
        f"{name_masking.OFF_CODE} ingest_name_masking=false service=ingest-worker"
    )
    assert name_masking.OFF_CODE == "ingest_name_masking_off"


def test_325_mismatch_names_each_service():
    assert name_masking.mismatch({"api": "true", "ingest-worker": "true"}) is None
    detail = name_masking.mismatch({"api": "true", "ingest-worker": "false", "sync-worker": "true"})
    assert detail == "api=true, ingest-worker=false, sync-worker=true"


def test_325_every_service_announces_and_publishes():
    """The API, both workers (their modules need Redis to import: source text) and ingest-raw."""
    assert 'name_masking.start(settings(), "api")' in inspect.getsource(main.lifespan)
    assert "name_masking.guard(" in inspect.getsource(raw_ingest.ingest_tree)
    root = Path(main.__file__).parent
    for worker, role in (
        ("knowledge/worker.py", "ingest-worker"),
        ("sources/worker.py", "sync-worker"),
    ):
        text = (root / worker).read_text(encoding="utf-8")
        startup = text[text.index("async def startup(") :]
        startup = startup[: startup.index("\n\n\n")]
        assert f'name_masking.start(settings, "{role}")' in startup, worker


# --- the setting reaches the three services and is documented ---


REQUIRED = "${INGEST_NAME_MASKING:?INGEST_NAME_MASKING is not set}"


def test_325_compose_requires_the_setting():
    """K-106-0071: compose has no default; an environment file without the line stops `up`,
    so an installation upgraded from `true` never turns names off without saying so."""
    compose = yaml.safe_load((REPO / "deploy" / "docker-compose.yml").read_text("utf-8"))
    assert compose["x-app-env"]["INGEST_NAME_MASKING"] == REQUIRED
    for name in ("backend", "worker", "sync-worker"):
        env = compose["services"][name].get("environment", {})
        assert "INGEST_NAME_MASKING" in env, f"{name} does not get the shared value"
        assert env["INGEST_NAME_MASKING"] == REQUIRED, name


def test_325_env_example_says_false_and_warns():
    text = (REPO / ".env.example").read_text("utf-8")
    assert "\nINGEST_NAME_MASKING=false\n" in text
    block = text[: text.index("\nINGEST_NAME_MASKING=false\n")]
    block = block[block.rindex("\n\n") :]
    assert "WARNING" in block and "patient" in block and "customer" in block


def test_325_test_stacks_say_true():
    """The existing integration and e2e tests expect names masked: the test stack says so."""
    text = (REPO / ".env.test").read_text("utf-8")
    assert "\nINGEST_NAME_MASKING=true\n" in text


# --- R-325-0001 MINOR-1: a process that would let names in, while another masks them, stops ---


class FakeRedis:
    def __init__(self, **published):
        self.published = {k.encode(): v.encode() for k, v in published.items()}

    async def hgetall(self, key):
        assert key == name_masking.KEY
        return self.published


def test_325_guard_stops_a_false_process_when_another_masks_names(caplog):
    redis = FakeRedis(api="true", **{"sync-worker": "true"})
    with pytest.raises(name_masking.NamesWouldEnter) as raised:
        asyncio.run(
            name_masking.guard(_settings(ingest_name_masking=False), "ingest-worker", redis)
        )
    assert raised.value.code == "ingest_name_masking_mismatch"
    assert "ingest-worker=false" in str(raised.value) and "api=true" in str(raised.value)
    assert any(name_masking.CODE in r.getMessage() for r in caplog.records)


def test_325_guard_only_logs_the_other_way(caplog):
    """A `true` process among `false` ones masks more than asked: logged, never stopped."""
    redis = FakeRedis(api="false")
    asyncio.run(name_masking.guard(_settings(ingest_name_masking=True), "ingest-worker", redis))
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert any(
        "ingest-worker=true" in r.getMessage() and name_masking.CODE in r.getMessage()
        for r in errors
    )


@pytest.mark.parametrize("own", [True, False])
def test_325_guard_is_quiet_when_all_agree(own, caplog):
    value = "true" if own else "false"
    asyncio.run(
        name_masking.guard(
            _settings(ingest_name_masking=own), "ingest-worker", FakeRedis(api=value)
        )
    )
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]


# --- R-325-0001 MINOR-2a: every ingest-worker job checks before any work ---


@pytest.fixture
def worker(monkeypatch):
    """The ingest worker's module; it needs a Redis address to import, never a connection."""
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:1/0")
    get_settings.cache_clear()
    yield importlib.import_module("ffcore.knowledge.worker")
    get_settings.cache_clear()


class Reached(Exception):
    """The job went past the check into its work."""


def _jobs(worker, monkeypatch):
    from ffcore.sources import engine

    async def no_wait(ctx, run_id):
        return None

    def reached(*args, **kwargs):
        raise Reached

    class Tracker:
        def __init__(self, *args, **kwargs):
            pass

        async def start(self, *args, **kwargs):
            raise Reached

        async def stopped(self, exc):
            pass

    monkeypatch.setattr(engine, "wait_for_run", no_wait)
    monkeypatch.setattr(worker.db, "session_scope", reached)
    monkeypatch.setattr(worker.reindex_status, "Tracker", Tracker)
    monkeypatch.setattr(engine, "run_layer", reached)
    ident = str(uuid.uuid4())
    return {
        "ingest_document_job": lambda ctx: worker.ingest_document_job(ctx, ident),
        "reindex_job": lambda ctx: worker.reindex_job(ctx, ident, "silver", True),
        "source_layer_job": lambda ctx: worker.source_layer_job(ctx, ident),
    }


JOBS = ("ingest_document_job", "reindex_job", "source_layer_job")


@pytest.mark.parametrize("job", JOBS)
@pytest.mark.parametrize("job_try", [1, 4])
def test_325_job_retries_before_any_work_when_names_would_enter(
    worker, monkeypatch, job, job_try, caplog
):
    from arq import Retry

    off = _settings(ingest_name_masking=False)
    monkeypatch.setattr(worker, "get_settings", lambda: off)
    run = _jobs(worker, monkeypatch)[job]
    ctx = {"redis": FakeRedis(api="true"), "job_id": "j1", "job_try": job_try}
    with pytest.raises(Retry):
        asyncio.run(run(ctx))
    assert any(name_masking.CODE in r.getMessage() for r in caplog.records)


@pytest.mark.parametrize("job", JOBS)
def test_325_job_logs_the_mismatch_and_goes_on_when_it_masks(worker, monkeypatch, job, caplog):
    on = _settings(ingest_name_masking=True)
    monkeypatch.setattr(worker, "get_settings", lambda: on)
    run = _jobs(worker, monkeypatch)[job]
    ctx = {"redis": FakeRedis(api="false"), "job_id": "j1", "job_try": 1}
    with pytest.raises(Reached):
        asyncio.run(run(ctx))
    messages = [r.getMessage() for r in caplog.records if r.levelno == logging.ERROR]
    assert any(name_masking.CODE in m and "ingest-worker=true" in m for m in messages)


# --- R-325-0002 MAJOR-1: on arq's last try the job fails with the code in its record ---


class FakeSession:
    """One row behind `db.session_scope()`."""

    def __init__(self, row):
        self.row, self.committed = row, False

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def get(self, model, ident):
        return self.row

    async def commit(self):
        self.committed = True


def _last_try(worker, monkeypatch):
    off = _settings(ingest_name_masking=False)
    monkeypatch.setattr(worker, "get_settings", lambda: off)
    return {"redis": FakeRedis(api="true"), "job_id": "j1", "job_try": 5}


def test_325_names_tries_is_arqs_own_limit(worker):
    """arq never calls a job after its last try (`max tries exceeded`): the job's last call is
    the try that writes the failure."""
    from arq.worker import Worker

    assert not hasattr(worker.WorkerSettings, "max_tries")
    assert inspect.signature(Worker.__init__).parameters["max_tries"].default == 5
    assert worker.NAMES_TRIES == 5


def test_325_ingest_document_fails_with_the_code_on_the_last_try(worker, monkeypatch):
    ctx = _last_try(worker, monkeypatch)
    document = SimpleNamespace(
        id=uuid.uuid4(),
        status="queued",
        error=None,
        gate1_status=None,
        gate1_reason=None,
        gate2_status=None,
        gate2_reason=None,
    )
    session = FakeSession(document)
    monkeypatch.setattr(worker.db, "session_scope", lambda: session)
    with pytest.raises(name_masking.NamesWouldEnter):
        asyncio.run(worker.ingest_document_job(ctx, str(uuid.uuid4())))
    assert document.status == "failed"
    assert document.error.startswith(f"{name_masking.CODE}: ")
    assert "ingest-worker=false" in document.error and session.committed


@pytest.mark.parametrize("progress", [None, {"id": "j0", "slice": 1, "position": "x"}])
def test_325_reindex_fails_with_the_code_on_the_last_try(worker, monkeypatch, progress):
    ctx = _last_try(worker, monkeypatch)
    written = []

    async def write(self, **changes):
        written.append({"job_id": self.job_id, **changes})

    async def start(self, *args, **kwargs):
        raise AssertionError("started while names would enter")

    monkeypatch.setattr(worker.reindex_status.Tracker, "write", write)
    monkeypatch.setattr(worker.reindex_status.Tracker, "start", start)
    kb = str(uuid.uuid4())
    with pytest.raises(name_masking.NamesWouldEnter):
        asyncio.run(worker.reindex_job(ctx, kb, "silver", True, progress=progress))
    [record] = written
    assert record["job_id"] == (progress or {"id": "j1"})["id"]
    assert record["status"] == "failed" and record["error"] == name_masking.CODE


@pytest.mark.parametrize("status", ["queued", "running"])
def test_325_source_run_fails_with_the_code_on_the_last_try(worker, monkeypatch, status):
    from ffcore.sources import engine

    async def no_wait(ctx, run_id):
        return None

    async def no_run(*args, **kwargs):
        raise AssertionError("run started while names would enter")

    ctx = _last_try(worker, monkeypatch)
    run = SimpleNamespace(status=status, error=None, ended_at=None)
    session = FakeSession(run)
    monkeypatch.setattr(engine, "wait_for_run", no_wait)
    monkeypatch.setattr(engine, "run_layer", no_run)
    monkeypatch.setattr(worker.db, "session_scope", lambda: session)
    with pytest.raises(name_masking.NamesWouldEnter):
        asyncio.run(worker.source_layer_job(ctx, str(uuid.uuid4())))
    assert run.status == "failed" and run.error == name_masking.CODE and session.committed


def test_325_ingest_raw_stops_before_any_work_when_names_would_enter(monkeypatch, tmp_path):
    async def published(settings, redis=None):
        return {"api": "true"}

    async def no_db(*args, **kwargs):
        raise AssertionError("database opened before the check")

    monkeypatch.setattr(name_masking, "published", published)
    monkeypatch.setattr(raw_ingest, "_kb", no_db)
    monkeypatch.setattr(ingest_mask, "ner_client", lambda: NoNer())
    off = _settings(ingest_name_masking=False, redis_url="redis://127.0.0.1:1/0")
    with pytest.raises(raw_ingest.RawIngestError) as raised:
        asyncio.run(
            raw_ingest.ingest_tree(
                project_key="p",
                kb_key="k",
                raw_dir=tmp_path,
                acl_roles=["analyst"],
                sources=["jira:PRSIM"],
                limit=None,
                settings=off,
                text_filter="pii_ner",
            )
        )
    assert raised.value.code == name_masking.CODE
