"""FOLLOWUP-325 (KARARLAR 2026-12-17 "Kişi verisi kaynaklarında ad maskesi kurulum ayarıyla
kalkabilir"): one installation setting, `PERSONNEL_TEXT_FILTER`, decides the text filter of
personnel-data sources (PRSIM, `prsim*` folders).

`pii_ner` (the default) keeps today's rule: personnel data only with name recognition
(`prsim_requires_ner`). `pii_regex` takes personnel data without it: identifiers are still masked
by the regex filter, and the customer-data stop stays. The value is in the start-up log of every
process that ingests, never silent.
"""

import asyncio
import inspect
import json
import logging
from pathlib import Path

import pytest
from pydantic import ValidationError

from ffcore import main
from ffcore.core.config import Settings
from ffcore.knowledge import ingest_mask, raw_ingest, raw_staging
from tests.dummy import SETTINGS_03A
from tests.unit.conftest import OBO_SECRET, SERVICE_TOKEN

PROFILES = ("llmaas", "airgap")


def _settings(profile: str, **extra) -> Settings:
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
def test_325_default_is_pii_ner_in_both_profiles(profile):
    assert _settings(profile).personnel_text_filter == "pii_ner"


@pytest.mark.parametrize("profile", PROFILES)
def test_325_env_pii_regex_is_read(profile, monkeypatch):
    monkeypatch.setenv("PERSONNEL_TEXT_FILTER", "pii_regex")
    assert _settings(profile).personnel_text_filter == "pii_regex"


@pytest.mark.parametrize("value", ["names_off", "none", "auto", "PII_NER2"])
def test_325_unknown_value_fails_loudly(value):
    """Masking cannot be named away: only the two filters are values (no `none`, no `auto`)."""
    with pytest.raises(ValidationError):
        _settings("llmaas", personnel_text_filter=value)


def test_325_empty_value_fails_loudly(monkeypatch):
    """An empty variable is no silent default: the setting is a choice between two filters."""
    monkeypatch.setenv("PERSONNEL_TEXT_FILTER", "")
    with pytest.raises(ValidationError):
        _settings("llmaas")


# --- the one rule: which filter a personnel-data record gets ---


@pytest.mark.parametrize("requested", [None, "pii_regex", "pii_ner"])
def test_325_default_personnel_filter_is_the_requested_one(requested):
    settings = _settings("llmaas")
    assert ingest_mask.personnel_filter(requested, settings) == requested
    assert ingest_mask.personnel_allowed(requested, settings) is (requested == "pii_ner")


@pytest.mark.parametrize("requested", [None, "pii_regex", "pii_ner"])
def test_325_pii_regex_setting_wins_for_personnel_data(requested):
    settings = _settings("airgap", personnel_text_filter="pii_regex")
    assert ingest_mask.personnel_filter(requested, settings) == "pii_regex"
    assert ingest_mask.personnel_allowed(requested, settings) is True


# --- raw staging (ingest-raw): PRSIM accepted under the setting, refused by default ---


def test_325_check_sources_default_refuses_prsim():
    with pytest.raises(raw_staging.StagingError) as refused:
        raw_staging.check_sources(["jira:PRSIM"], text_filter="pii_regex")
    assert refused.value.code == "prsim_requires_ner"


def test_325_check_sources_pii_regex_setting_accepts_prsim():
    chosen = raw_staging.check_sources(
        ["jira:PRSIM"], text_filter="pii_ner", personnel_text_filter="pii_regex"
    )
    assert chosen == ["jira:PRSIM"]


def test_325_iter_staged_pii_regex_setting_accepts_prsim_folder(tmp_path):
    path = tmp_path / "jira" / "PRSIM" / "PRSIM-1.md"
    path.parent.mkdir(parents=True)
    path.write_text("Bir talep.\n", encoding="utf-8")
    meta = {"source": "jira:PRSIM", "source_item_id": "PRSIM-1"}
    Path(f"{path}.meta.json").write_text(json.dumps(meta), encoding="utf-8")
    default = list(raw_staging.iter_staged(tmp_path, ["jira:PRSIM"], text_filter="pii_ner"))
    assert all(isinstance(r, raw_staging.StagedItem) for r in default)
    setting = list(
        raw_staging.iter_staged(
            tmp_path, ["jira:PRSIM"], text_filter="pii_regex", personnel_text_filter="pii_regex"
        )
    )
    assert [r.personnel_data for r in setting] == [True]


# --- the regex mask stays: identifiers are masked, only names pass ---


def test_325_pii_regex_masks_identifiers_not_names():
    text = "Personel Ayşe Demir, iletişim destek@example.test, TCKN 10000000146."
    masked, found = asyncio.run(ingest_mask.resolve("pii_regex").mask(text))
    assert "destek@example.test" not in masked and "10000000146" not in masked
    assert "[EMAIL_ADDRESS]" in masked and "[TR_NATIONAL_ID]" in masked
    assert "Ayşe Demir" in masked  # the decision: names are not masked under pii_regex
    assert found["EMAIL_ADDRESS"] == 1 and found["TR_NATIONAL_ID"] == 1


# --- visible at start-up (fail-loud, never silent) ---


def test_325_announce_logs_the_value(caplog):
    caplog.set_level(logging.INFO, logger="ffcore.knowledge.ingest_mask")
    ingest_mask.announce_personnel_filter(_settings("llmaas"))
    ingest_mask.announce_personnel_filter(_settings("airgap", personnel_text_filter="pii_regex"))
    records = [r for r in caplog.records if r.name == "ffcore.knowledge.ingest_mask"]
    assert [r.levelno for r in records] == [logging.INFO, logging.WARNING]
    assert "personnel_text_filter=pii_ner" in records[0].getMessage()
    assert "personnel_text_filter=pii_regex" in records[1].getMessage()
    assert "PERSONNEL_TEXT_FILTER" in records[1].getMessage()


def test_325_every_ingesting_process_announces_it():
    """The API, the ingest worker, the sources worker and `ingest-raw` (the workers' modules need
    Redis to import, so their source text is read)."""
    assert "announce_personnel_filter(" in inspect.getsource(main.lifespan)
    assert "announce_personnel_filter(" in inspect.getsource(raw_ingest.ingest_tree)
    root = Path(main.__file__).parent
    for worker in ("knowledge/worker.py", "sources/worker.py"):
        text = (root / worker).read_text(encoding="utf-8")
        startup = text[text.index("async def startup(") :]
        startup = startup[: startup.index("\n\n\n")]
        assert "announce_personnel_filter(" in startup, worker


# --- the setting reaches the containers and is documented ---

REPO = Path(__file__).resolve().parents[3]


def test_325_compose_passes_the_setting_with_its_default():
    import yaml

    compose = yaml.safe_load((REPO / "deploy" / "docker-compose.yml").read_text("utf-8"))
    assert compose["x-app-env"]["PERSONNEL_TEXT_FILTER"] == "${PERSONNEL_TEXT_FILTER:-pii_ner}"


def test_325_env_example_documents_the_setting():
    text = (REPO / ".env.example").read_text("utf-8")
    assert "\nPERSONNEL_TEXT_FILTER=pii_ner\n" in text
