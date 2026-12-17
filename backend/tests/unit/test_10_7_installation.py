"""10-7 acceptance 2 and 3: what the Installation page says about versions, and that the tested
versions are the ones the compose file runs."""

import asyncio
import re
import time
from pathlib import Path

import pytest
import yaml

from ffcore.core import installation
from ffcore.core.config import Settings
from ffcore.core.egress import EgressDenied, EgressRequestFailed, EgressTimeoutError
from tests.dummy import OBO_SECRET, SERVICE_TOKEN, SETTINGS_03A

REPO = Path(__file__).resolve().parents[3]


def _settings(**over):
    return Settings(
        deploy_profile="llmaas",
        offline=False,
        service_token=SERVICE_TOKEN,
        obo_jwt_secret=OBO_SECRET,
        **{**SETTINGS_03A, **over},
    )


def _image_versions() -> dict[str, str]:
    """service → version part of its image tag, as the server itself reports it."""
    services = yaml.safe_load((REPO / "deploy" / "docker-compose.yml").read_text("utf-8"))[
        "services"
    ]
    found = {}
    for name in ("postgres", "redis", "qdrant", "litellm", "langfuse-web"):
        tag = services[name]["image"].split("@")[0].rsplit(":", 1)[1]
        found[name] = tag
    return found


def test_10_7_tested_versions_are_the_compose_versions():
    tags = _image_versions()
    extension, server = re.fullmatch(r"([\d.]+)-pg(\d+)", tags["postgres"]).groups()
    assert installation.TESTED_VERSIONS == {
        "postgres": server,
        "pgvector": extension,
        "redis": tags["redis"].removesuffix("-alpine"),
        "qdrant": tags["qdrant"].removeprefix("v"),
        "litellm": tags["litellm"].removeprefix("v").removesuffix("-stable"),
        "langfuse": tags["langfuse-web"],
    }


def test_10_7_compose_tells_the_backend_its_version():
    compose = yaml.safe_load((REPO / "deploy" / "docker-compose.yml").read_text("utf-8"))
    assert compose["services"]["backend"]["environment"]["FFCORE_VERSION"].startswith(
        "${FFCORE_VERSION"
    )


@pytest.mark.parametrize(
    ("running", "tested", "state"),
    [
        ("1.11.3", "1.11.3", "same"),
        ("v1.11.3", "1.11.3", "same"),
        ("16.10", "16", "same"),  # the image tag names only the major version
        ("16", "16", "same"),
        ("160.1", "16", "different"),
        ("1.12.0", "1.11.3", "different"),
        ("1.11.30", "1.11.3", "different"),
    ],
)
def test_10_7_version_is_compared_with_the_tested_one(running, tested, state):
    row = installation.version_row("qdrant", running, tested=tested)
    assert (row.state, row.reason) == (state, None)
    assert row.running == running.removeprefix("v")


def test_10_7_ffcore_has_no_tested_version_to_compare():
    row = installation.version_row("ffcore", "0.2.6", tested=None)
    assert (row.running, row.tested, row.state) == ("0.2.6", None, "reported")


def _probe(**calls):
    async def probe():
        for error in (calls.get("error"),):
            if error is not None:
                raise error
        if calls.get("wait"):
            await asyncio.sleep(calls["wait"])
        return calls.get("answer")

    return probe


@pytest.mark.parametrize(
    ("probe", "reason"),
    [
        (_probe(error=EgressDenied("egress_host_denied", "http://qdrant:6333", "x")), "refused"),
        (_probe(error=EgressTimeoutError("egress_timeout", "http://q", "x")), "timeout"),
        (_probe(error=EgressRequestFailed("egress_failed", "http://q", "x")), "unreachable"),
        (_probe(error=RuntimeError("redis://:hunter2@redis:6379 is down")), "unreachable"),
        (_probe(answer=None), "version_not_reported"),
        (_probe(answer=""), "version_not_reported"),
        (_probe(answer={"v": 1}), "version_not_reported"),
        # Never shown as a version: it could carry an address or a credential.
        (_probe(answer="http://user:pw@host/"), "version_not_reported"),
        (_probe(answer="1" * 65), "version_not_reported"),
    ],
)
def test_10_7_a_version_that_cannot_be_read_is_unknown_with_its_reason(probe, reason):
    row = asyncio.run(installation.read_version("qdrant", probe))
    assert (row.running, row.state, row.reason) == (None, "unknown", reason)
    assert row.tested == installation.TESTED_VERSIONS["qdrant"]
    assert "hunter2" not in row.model_dump_json()


@pytest.mark.parametrize("status", [401, 403, 500, 503])
def test_10_7_an_error_answer_is_named_with_its_status(status):
    """R-107-0001 m-1: a refused or failing request is not "answered without a version"."""
    probe = _probe(error=installation.ServiceErrorStatus(status))
    row = asyncio.run(installation.read_version("litellm", probe))
    assert (row.state, row.reason, row.status_code) == ("unknown", "error_status", status)


def test_10_7_only_an_error_answer_has_a_status_code():
    row = asyncio.run(installation.read_version("litellm", _probe(answer=None)))
    assert (row.reason, row.status_code) == ("version_not_reported", None)


def test_10_7_not_configured_is_its_own_reason():
    row = asyncio.run(installation.read_version("litellm", None))
    assert (row.state, row.reason) == ("unknown", "not_configured")


def test_10_7_a_slow_service_does_not_hold_the_answer(monkeypatch):
    monkeypatch.setattr(installation, "READ_TIMEOUT_S", 0.2)
    started = time.monotonic()

    async def both():
        return await asyncio.gather(
            installation.read_version("qdrant", _probe(wait=30)),
            installation.read_version("redis", _probe(wait=30)),
        )

    rows = asyncio.run(both())
    assert time.monotonic() - started < 2
    assert {r.reason for r in rows} == {"timeout"}


class _SilentQdrant:
    name = "qdrant"

    async def _call(self, *args, **kwargs):
        await asyncio.sleep(30)


def test_10_7_a_silent_store_does_not_hold_the_readiness(monkeypatch):
    """R-107-0001 m-2: project readiness asks the store on every call; a store that never
    answers costs READ_TIMEOUT_S, not the driver's own timeout (up to 60 s)."""
    import ffcore.knowledge.jobs as jobs

    monkeypatch.setattr(installation, "READ_TIMEOUT_S", 0.2)
    monkeypatch.setattr(jobs, "get_vector_store", lambda settings: _SilentQdrant())
    started = time.monotonic()
    store = asyncio.run(installation.vector_store_state(_settings(vector_backend="qdrant")))
    assert time.monotonic() - started < 2
    assert (store.ok, store.code) == (False, "vector_store_unavailable")


def test_10_7_models_are_the_configured_ones():
    models = installation.models_out(_settings(ner_model="org/ner", ner_revision="abc123"))
    assert models.embedding.name == "BAAI/bge-m3"
    assert models.rerank.name == "BAAI/bge-reranker-v2-m3"
    assert (models.ner.name, models.ner.revision) == ("org/ner", "abc123")
    assert models.stand_ins is False
    # Compose passes an unset NER_MODEL as "".
    assert installation.models_out(_settings(ner_model="")).ner is None
    assert installation.models_out(_settings(fake_embed=True)).stand_ins is True


def test_10_7_store_settings_missing_is_said(monkeypatch):
    store = asyncio.run(installation.vector_store_state(_settings(vector_backend="qdrant")))
    assert (store.backend, store.ok, store.code) == ("qdrant", False, "vector_store_unconfigured")
