"""16-4 review round 1: a stored credential stays with the origin it was given for, a base URL no
client can use is refused, and a driver that cannot be built ends its run with a code."""

import asyncio
import logging
import uuid

import pytest

from ffcore.api import sources as api
from ffcore.api.sources_schemas import DataSourceUpdate
from ffcore.core.errors import ApiError
from ffcore.core.secrets import decrypt_json, encrypt_json
from ffcore.models.sources import DataSource, SyncRun
from ffcore.sources import engine
from ffcore.sources.base import SourceError
from ffcore.sources.confluence import ConfluenceConfig
from ffcore.sources.jira import JiraConfig

HTTPS = "https://wiki.example.test/ctx"
PASSWORD = "dummy-not-secret-SENTINEL-16-4-r1"
BASIC = {"username": "svc", "password": PASSWORD}
TOKEN = {"token": "dummy-not-secret-pat-r1"}
CLOUD = {"email": "a@example.test", "api_token": "dummy-not-secret-cloud-r1"}
METHODS = [("server", BASIC), ("server", TOKEN), ("cloud", CLOUD)]


def stored(settings, kind="confluence", deployment="server", secret=BASIC, base=HTTPS):
    return DataSource(
        id=uuid.uuid4(),
        kind=kind,
        deployment=deployment,
        config={"base_url": base},
        secret_encrypted=encrypt_json(secret, settings),
        name="Wiki",
        text_filter=None,
    )


@pytest.fixture
def patch(settings, monkeypatch):
    """The PATCH handler itself on one row, without a database (the API tests have one)."""

    async def nothing(*args, **kwargs):
        return None

    def run(source, **body):
        async def the_row(*args):
            return source

        async def out(session, row, settings):
            return row

        monkeypatch.setattr(api, "_source", the_row)
        monkeypatch.setattr(api, "_out", out)
        monkeypatch.setattr(api, "_require_registrar", nothing)
        return asyncio.run(
            api.update_source.__wrapped__(
                project_id=uuid.uuid4(),
                source_id=source.id,
                body=DataSourceUpdate(**body),
                request=None,
                actor=None,
                session=None,
                settings=settings,
            )
        )

    return run


# -- 1: the stored credential stays with its origin ----------------------------------------------


@pytest.mark.parametrize("kind", ["confluence", "jira"])
@pytest.mark.parametrize(("deployment", "secret"), METHODS)
@pytest.mark.parametrize(
    "moved",
    [
        "https://wiki2.example.test/ctx",
        "https://wiki.example.test.evil.test/ctx",
        "https://wiki.example.test:8443/ctx",
        "http://wiki.example.test/ctx",
    ],
)
def test_16_4_r1_a_kept_credential_does_not_follow_the_address(
    settings, patch, kind, deployment, secret, moved
):
    source = stored(settings, kind, deployment, secret)
    before = source.secret_encrypted
    mask = dict.fromkeys(secret, api.MASK)
    half = {**secret, list(secret)[-1]: api.MASK}
    for given in (None, mask, half):
        body = {"config": {"base_url": moved}, "name": "New"}
        with pytest.raises(ApiError) as error:
            patch(source, **body, **({} if given is None else {"secret": given}))
        assert (error.value.status_code, error.value.code) == (422, "secret_required")
        assert "address" in error.value.message and "again" in error.value.message
        assert not any(value in error.value.message for value in secret.values())
    assert source.config == {"base_url": HTTPS} and source.name == "Wiki"
    assert source.secret_encrypted == before


@pytest.mark.parametrize("kind", ["confluence", "jira"])
@pytest.mark.parametrize(("deployment", "secret"), METHODS)
def test_16_4_r1_the_same_origin_keeps_the_credential(settings, patch, kind, deployment, secret):
    for base in (
        "https://wiki.example.test/other",
        "https://wiki.example.test",
        "HTTPS://Wiki.Example.TEST:443/ctx/",
        " https://wiki.example.test./ctx ",
    ):
        source = stored(settings, kind, deployment, secret)
        patch(source, config={"base_url": base})
        assert source.config["base_url"] == base.strip().rstrip("/")
        assert decrypt_json(source.secret_encrypted, settings) == secret


@pytest.mark.parametrize(("deployment", "secret"), METHODS)
def test_16_4_r1_a_new_whole_credential_moves_with_the_address(settings, patch, deployment, secret):
    source = stored(settings, "confluence", deployment, secret)
    new = {name: f"new-{value}" for name, value in secret.items()}
    patch(source, config={"base_url": "https://wiki2.example.test"}, secret=new)
    assert source.config["base_url"] == "https://wiki2.example.test"
    assert decrypt_json(source.secret_encrypted, settings) == new


def test_16_4_r1_a_stored_address_that_does_not_parse_can_be_corrected(settings, patch):
    """No origin to compare: the credential is asked for again, not an unhandled error."""
    source = stored(settings, base="https://wiki.example.test:abc")
    with pytest.raises(ApiError) as error:
        patch(source, config={"base_url": HTTPS})
    assert error.value.code == "secret_required"
    patch(source, config={"base_url": HTTPS}, secret=BASIC)
    assert source.config["base_url"] == HTTPS


# -- 3: an address no client can use -------------------------------------------------------------

BAD_URLS = [
    "https://wiki.example.test:99999",
    "https://wiki.example.test:abc",
    "https://wiki.example.test:-1",
    "https://wiki.example.test:0",
    "https://wiki .example.test",
    "https://wiki.example.test/a b",
    "https://wiki.example.test/a\tb",
    "https://wiki.exa\nmple.test",
    "https://wiki.example.test/a\x00b",
    "https://wiki.example.test/a\u00a0b",
    "https://wiki.example.test/a\u200bb",
    "https://[::1",
    "https://wiki..example.test",
]


@pytest.mark.parametrize("model", [ConfluenceConfig, JiraConfig])
@pytest.mark.parametrize("base", BAD_URLS)
def test_16_4_r1_a_bad_address_is_config_invalid(settings, model, base):
    with pytest.raises(ValueError):
        model(base_url=base)
    kind = "confluence" if model is ConfluenceConfig else "jira"
    with pytest.raises(ApiError) as error:
        api._validate(kind, "server", {"base_url": base}, TOKEN, settings)
    assert (error.value.status_code, error.value.code) == (422, "config_invalid")


@pytest.mark.parametrize(
    "base",
    [
        "https://wiki.example.test:8443/ctx",
        "http://10.0.0.5:8090",
        "https://[2001:db8::1]:8443",
        "https://wiki.örnek.test",
        "https://wiki_dev.example.test",
        "https://wiki.example.test/%20ctx",
    ],
)
def test_16_4_r1_usual_addresses_are_still_accepted(base):
    assert ConfluenceConfig(base_url=base).base_url == base
    assert ConfluenceConfig(base_url=f" {base}/ ").base_url == base


# -- 3: a driver that cannot be built ------------------------------------------------------------


@pytest.mark.parametrize(
    "base", ["https://wiki.example.test:99999", "https://wiki.example.test:abc"]
)
@pytest.mark.parametrize("kind", ["confluence", "jira"])
def test_16_4_r1_a_stored_bad_address_is_a_coded_refusal(settings, kind, base):
    with pytest.raises(SourceError) as error:
        engine.make_driver(stored(settings, kind, base=base), settings)
    assert error.value.code == "config_invalid"


def test_16_4_r1_an_unreadable_credential_is_a_coded_refusal(settings, monkeypatch):
    source = stored(settings)
    source.secret_encrypted = b"not a fernet token"
    with pytest.raises(SourceError) as error:
        engine.make_driver(source, settings)
    assert error.value.code == "driver_failed" and "SecretDecryptError" in error.value.detail
    # The connection test answers it, as every other SourceError of make_driver.

    async def the_row(*args):
        return source

    monkeypatch.setattr(api, "_source", the_row)
    answer = asyncio.run(
        api.test_source(
            project_id=uuid.uuid4(),
            source_id=uuid.uuid4(),
            actor=None,
            session=None,
            settings=settings,
        )
    )
    assert answer.reachable is False and answer.error_code == "driver_failed"


def test_16_4_r1_any_failure_to_build_a_driver_ends_the_run(settings, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    source = stored(settings)
    finished = []

    async def begin(run_id, layer):
        return SyncRun(id=run_id, empty=False, mode="full", layer="raw"), source

    async def alive(source):
        return True

    async def finish(run_id, stats, *, status, error=None, **kwargs):
        finished.append((run_id, status, error))

    class Broken:
        def __init__(self, *args):
            raise RuntimeError(f"connect with {PASSWORD}")

    monkeypatch.setattr(engine, "_begin", begin)
    monkeypatch.setattr(engine, "_kb_alive", alive)
    monkeypatch.setattr(engine, "_finish", finish)
    monkeypatch.setattr(engine.registry, "driver_for", lambda *args: Broken)
    run_id = uuid.uuid4()
    result = asyncio.run(engine.run_raw(run_id, settings=settings, store=None, ingest_queue=None))
    assert result == {"status": "failed", "error": "driver_failed"}
    assert finished == [(run_id, "failed", "driver_failed")]
    assert "RuntimeError" in caplog.text and PASSWORD not in caplog.text
    with pytest.raises(SourceError) as error:
        engine.make_driver(source, settings)
    assert PASSWORD not in f"{error.value!r}" and error.value.__suppress_context__
