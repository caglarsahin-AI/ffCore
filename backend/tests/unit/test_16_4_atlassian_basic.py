"""16-4: a Server/Data Center source signs in with a user name and password (HTTP Basic).

For the Atlassian versions without personal access tokens (Confluence before 7.9, Jira before
8.14). A password goes only to an https address, loopback included, so a driver built with one
never reaches the in-process fake by itself: the tests build the driver with an https address
and then point the HTTP layer it made (header and options its own) at the fake's address.
"""

import asyncio
import base64
import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from pydantic import ValidationError

from ffcore.api.sources import _validate
from ffcore.core.errors import ApiError
from ffcore.core.secrets import encrypt_json
from ffcore.models.sources import DataSource
from ffcore.sources import engine
from ffcore.sources.atlassian import AtlassianHttp, AtlassianSecret, _origin, auth_header
from ffcore.sources.base import SourceError, SourceSpec
from ffcore.sources.confluence import ConfluenceDriver
from ffcore.sources.jira import JiraDriver
from tests.fakes import fake_atlassian
from tests.unit.test_16_2_drivers import collect, control, issues_state, pages_state, requests

USER = "svc-ffcore"
PASSWORD = "dummy-not-secret-Şifre-ğüıöç-16-4"
BASIC = {"username": USER, "password": PASSWORD}
HTTPS = "https://wiki.example.test"
DRIVERS = [ConfluenceDriver, JiraDriver]


def basic(username, password):
    return "Basic " + base64.b64encode(f"{username}:{password}".encode()).decode("ascii")


def spec(driver, base=HTTPS, deployment="server", **config):
    return SourceSpec(
        id="s", kind=driver.kind, deployment=deployment, config={"base_url": base, **config}
    )


def serving(handler):
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


@pytest.fixture
def fake():
    server, base = serving(fake_atlassian.Handler)
    yield base
    server.shutdown()
    server.server_close()


@pytest.fixture
def local(settings):
    return settings.model_copy(update={"allowed_internal_hosts": ["127.0.0.1"]})


def on_fake(driver_cls, base, settings, secret=BASIC, **config):
    driver = driver_cls(spec(driver_cls, **config), secret, None, settings)
    driver._http.base, driver._http._origins = base, {_origin(base)}
    driver._http._gaps = {"read": 0, "download": 0}
    return driver


async def download(driver, item, attachment):
    async with driver.fetch_attachment(item, attachment) as chunks:
        return b"".join([c async for c in chunks])


# -- criterion 1: the header, and a whole read of both products --------------------------------


def test_16_4_header_is_basic_over_the_utf8_pair():
    # Fixed value: the test does not repeat the code's own formula.
    header = auth_header("server", {"username": "svc", "password": "şifre"})
    assert header == "Basic c3ZjOsWfaWZyZQ=="
    # RFC 7617: the first colon ends the user name, so a password may contain colons.
    assert auth_header("server", {"username": "svc", "password": "a:b"}) == basic("svc", "a:b")
    assert auth_header("server", {"token": "t"}) == "Bearer t"
    assert auth_header("cloud", {"email": "a@example.test", "api_token": "t"}) == basic(
        "a@example.test", "t"
    )


def test_16_4_confluence_counts_lists_and_downloads_with_a_password(fake, local):
    control(fake, "/_state", pages_state(n_old=2, auth=[basic(USER, PASSWORD)]))
    driver = on_fake(ConfluenceDriver, fake, local, space_keys=["OPS"])

    async def go():
        tested = await driver.test_connection()
        items = await collect(driver.list_changes(None))
        page = next(i for i in items if i.external_id == "2000")
        raw = await driver.fetch_raw(page)
        (attachment,) = await collect(driver.list_attachments(page, raw))
        acl = await driver.acl(page, raw)
        content = await download(driver, page, attachment)
        await driver.aclose()
        return tested, items, acl, content

    tested, items, acl, content = asyncio.run(go())
    assert tested.reachable and tested.count == 4 == len(items)
    assert acl.groups == ("group:Yonetim", "user:kullanici1")
    assert content == b"ek metni"


def test_16_4_jira_counts_lists_and_downloads_with_a_password(fake, local):
    state = issues_state()
    state["auth"] = [basic(USER, PASSWORD)]
    for issue in state["jira"]["issues"]:
        for att in issue["fields"]["attachment"]:
            att["content"] = att["content"].replace("BASE", fake)
    state["jira"]["issues"][1]["attachments_data"] = [
        {"id": "1", "filename": "log.txt", "content": "log"}
    ]
    control(fake, "/_state", state)
    driver = on_fake(JiraDriver, fake, local, jql="project = OPS")

    async def go():
        tested = await driver.test_connection()
        items = await collect(driver.list_changes(None))
        issue = next(i for i in items if i.external_id == "OPS-1")
        raw = await driver.fetch_raw(issue)
        (attachment,) = await collect(driver.list_attachments(issue, raw))
        content = await download(driver, issue, attachment)
        await driver.aclose()
        return tested, items, content

    tested, items, content = asyncio.run(go())
    assert tested.reachable and tested.count == 150 == len(items)
    assert content == b"log"


def test_16_4_spaces_around_a_password_are_kept(fake, local):
    secret = {"username": USER, "password": "  iki boşluk  "}
    clean = AtlassianSecret.model_validate(secret).model_dump(mode="json", exclude_none=True)
    assert clean == secret
    control(fake, "/_state", pages_state(n_old=1, auth=[basic(USER, "  iki boşluk  ")]))
    driver = on_fake(ConfluenceDriver, fake, local, secret=clean)
    assert asyncio.run(driver.count()) == 3
    asyncio.run(driver.aclose())


# -- criterion 2: one whole method, the right one for the deployment ---------------------------


@pytest.mark.parametrize(
    "secret",
    [
        {},
        {"username": USER},
        {"password": PASSWORD},
        {"username": USER, "password": None},
        {"username": "", "password": PASSWORD},
        {"username": "   ", "password": PASSWORD},
        {"username": USER, "password": ""},
        {"token": "t", "username": USER, "password": PASSWORD},
        {"token": "t", "username": USER},
        {"token": "t", "password": PASSWORD},
        {"token": "t", "email": "a@example.test"},
        {"token": "t", "api_token": "t"},
        {"email": "a@example.test", "password": PASSWORD},
        {"username": USER, "api_token": "t"},
        {"email": "a@example.test", "api_token": "t", "username": USER},
        {"email": "a@example.test", "api_token": "t", "username": USER, "password": PASSWORD},
        {"username": USER, "password": PASSWORD, "domain": "X"},
        {"username": "a:b", "password": PASSWORD},
        {"username": "a\nb", "password": PASSWORD},
        {"username": "a\x7fb", "password": PASSWORD},
        {"username": USER, "password": "a\r\nb"},
        {"username": USER, "password": "a\x00b"},
        {"username": USER, "password": "a\x85b"},
        {"username": USER, "password": "a\ud800b"},
        {"username": USER, "password": 12345},
    ],
)
def test_16_4_mixed_half_and_malformed_credentials_are_refused(secret):
    # The API answers every ValidationError of the secret model with 422 secret_invalid.
    with pytest.raises(ValidationError):
        AtlassianSecret.model_validate(secret)


@pytest.mark.parametrize("driver", DRIVERS)
@pytest.mark.parametrize(
    ("deployment", "secret"),
    [
        ("cloud", BASIC),
        ("cloud", {"email": "a@example.test", "api_token": "t", **BASIC}),
        ("server", {"token": "t", **BASIC}),
        ("server", {"email": "a@example.test", "api_token": "t", **BASIC}),
        ("server", {"username": USER}),
        ("server", {"password": PASSWORD}),
        ("server", {"token": "t", "username": USER}),
    ],
)
def test_16_4_no_method_is_picked_from_a_mixed_or_misplaced_secret(
    settings, driver, deployment, secret
):
    with pytest.raises(SourceError) as error:
        driver.check(deployment, {"base_url": HTTPS}, secret)
    assert error.value.code == "secret_invalid"
    with pytest.raises(SourceError) as error:
        driver(spec(driver, deployment=deployment), secret, None, settings)
    assert error.value.code == "secret_invalid"


@pytest.mark.parametrize("driver", DRIVERS)
def test_16_4_each_single_method_is_accepted(settings, driver):
    for deployment, secret in (
        ("server", {"token": "t"}),
        ("server", BASIC),
        ("cloud", {"email": "a@example.test", "api_token": "t"}),
    ):
        clean = AtlassianSecret.model_validate(secret).model_dump(mode="json", exclude_none=True)
        assert clean == secret
        driver.check(deployment, {"base_url": HTTPS}, clean)
        driver(spec(driver, deployment=deployment), clean, None, settings)


# -- criterion 3: a password only over https ---------------------------------------------------


@pytest.mark.parametrize("driver", DRIVERS)
@pytest.mark.parametrize(
    "base", ["http://wiki.example.test", "HTTP://wiki.example.test", "http://127.0.0.1:8090"]
)
def test_16_4_password_over_http_is_refused_at_check_and_at_the_run(settings, driver, base):
    with pytest.raises(SourceError) as error:
        driver.check("server", {"base_url": base}, BASIC)
    assert error.value.code == "secret_invalid" and "https" in error.value.detail
    with pytest.raises(SourceError) as error:
        driver(spec(driver, base=base), BASIC, None, settings)
    assert error.value.code == "secret_invalid"
    # A stored row whose address became http by another road: the run's own factory refuses.
    source = DataSource(
        kind=driver.kind,
        deployment="server",
        config={"base_url": base},
        secret_encrypted=encrypt_json(BASIC, settings),
    )
    with pytest.raises(SourceError) as error:
        engine.make_driver(source, settings)
    assert error.value.code == "secret_invalid"
    # A token over http behaves as before.
    driver.check("server", {"base_url": base}, {"token": "t"})
    driver(spec(driver, base=base), {"token": "t"}, None, settings)


@pytest.mark.parametrize("driver", DRIVERS)
def test_16_4_https_is_accepted_in_any_case_and_a_missing_address_is_not(driver):
    driver.check("server", {"base_url": "HTTPS://wiki.example.test/ctx"}, BASIC)
    with pytest.raises(SourceError):
        driver.check("server", {}, BASIC)


@pytest.mark.parametrize("kind", ["confluence", "jira"])
def test_16_4_the_api_rule_answers_secret_invalid_without_the_value(settings, kind):
    """What create and PATCH both call (PATCH with the stored password and the new address)."""
    _, config, secret = _validate(kind, "server", {"base_url": HTTPS}, BASIC, settings)
    assert config["base_url"] == HTTPS and secret == BASIC
    for base, refused in (
        ("http://wiki.example.test", BASIC),
        (HTTPS, {**BASIC, "token": "t"}),
        (HTTPS, {"password": PASSWORD}),
        (HTTPS, {"username": USER, "password": PASSWORD + "\n"}),
    ):
        with pytest.raises(ApiError) as error:
            _validate(kind, "server", {"base_url": base}, refused, settings)
        assert (error.value.status_code, error.value.code) == (422, "secret_invalid")
        assert PASSWORD not in f"{error.value!r} {vars(error.value)}"


# -- criterion 4: the password is nowhere but in the header ------------------------------------


def test_16_4_password_never_reaches_errors_logs_or_repr(fake, local, caplog):
    caplog.set_level(logging.DEBUG)
    sentinel = "dummy-not-secret-SENTINEL-16-4"
    forms = (sentinel, basic(USER, sentinel).removeprefix("Basic "))
    seen = []
    model = AtlassianSecret(username=USER, password=sentinel)
    seen += [repr(model), str(model)]
    for bad in (
        {"username": USER, "password": sentinel, "token": "t"},
        {"username": USER, "password": sentinel + "\n"},
        {"username": f"{sentinel}:x", "password": "p"},
        {"password": sentinel},
    ):
        with pytest.raises(ValidationError) as refused:
            AtlassianSecret.model_validate(bad)
        # The API builds its answer from `loc` and `msg`.
        seen += [str(refused.value), repr(refused.value)]
        seen += [f"{e['loc']} {e['msg']}" for e in refused.value.errors()]
    secret = {"username": USER, "password": sentinel}
    for driver in DRIVERS:
        for deployment, base in (("server", "http://wiki.example.test"), ("cloud", HTTPS)):
            with pytest.raises(SourceError) as error:
                driver(spec(driver, base=base, deployment=deployment), secret, None, local)
            seen += [str(error.value), repr(error.value), error.value.detail]
    control(fake, "/_state", pages_state(n_old=1, auth=[basic(USER, "another")]))
    driver = on_fake(ConfluenceDriver, fake, local, secret=secret)
    result = asyncio.run(driver.test_connection())
    assert not result.reachable and result.error_code == "source_auth_failed"
    seen += [repr(result), repr(driver), repr(driver._http)]
    asyncio.run(driver.aclose())
    seen += [caplog.text, *(repr(record.__dict__) for record in caplog.records)]
    for text in seen:
        assert not any(form in text for form in forms), "the password leaked"


# -- criterion 5: a refused sign-in is asked once ----------------------------------------------


class _Refusing(BaseHTTPRequestHandler):
    """Answers every request with `status` (the first ones with `first`, then `status`)."""

    status = 401
    first: list = []
    seen: list = []

    def log_message(self, *args):
        return

    def do_GET(self):  # noqa: N802
        type(self).seen.append(self.headers.get("Authorization"))
        body = json.dumps({"message": "no"}).encode()
        self.send_response(type(self).first.pop(0) if type(self).first else type(self).status)
        self.send_header("WWW-Authenticate", 'Basic realm="x"')
        self.send_header("Retry-After", "0")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture
def refusing():
    _Refusing.status, _Refusing.first, _Refusing.seen = 401, [], []
    server, base = serving(_Refusing)
    yield base
    server.shutdown()
    server.server_close()


async def read_stream(http, **options):
    async with http.stream("/download/x", **options) as chunks:
        return b"".join([c async for c in chunks])


async def code_of(call):
    """The call's SourceError code, or None when it succeeds."""
    try:
        await call
    except SourceError as exc:
        return exc.code
    return None


@pytest.mark.parametrize("driver", DRIVERS)
@pytest.mark.parametrize("status", [401, 403])
def test_16_4_a_refused_password_is_sent_once(local, refusing, driver, status):
    _Refusing.status = status
    source = on_fake(driver, refusing, local)
    result = asyncio.run(source.test_connection())
    assert result.error_code == "source_auth_failed"
    assert _Refusing.seen == [basic(USER, PASSWORD)]  # once, and no other method after it
    asyncio.run(source.aclose())
    _Refusing.seen = []
    source = on_fake(driver, refusing, local)
    assert asyncio.run(code_of(read_stream(source._http))) == "attachment_download_failed"
    assert _Refusing.seen == [basic(USER, PASSWORD)]
    asyncio.run(source.aclose())


# -- after a 401 nothing more is sent with the credential (the password changed during a run) ----


def test_16_4_items_after_a_401_do_not_ask_again(fake, local):
    """The listing was read; then the password changes and every page would ask by itself."""
    control(fake, "/_state", pages_state(n_old=20, auth=[basic(USER, PASSWORD)]))
    driver = on_fake(ConfluenceDriver, fake, local)

    async def go():
        items = await collect(driver.list_changes(None))
        control(fake, "/_state", pages_state(n_old=20, auth=[basic(USER, "another")]))
        codes = [await code_of(driver.acl(item, None)) for item in items]
        codes.append(await code_of(driver.count()))
        codes.append(await code_of(read_stream(driver._http)))
        await driver.aclose()
        return codes

    codes = asyncio.run(go())
    assert len(codes) == 24 and set(codes) == {"source_auth_failed"}
    assert len(requests(fake)) == 1


@pytest.mark.parametrize(
    ("deployment", "secret"),
    [("server", {"token": "t"}), ("cloud", {"email": "a@example.test", "api_token": "t"})],
)
@pytest.mark.parametrize("driver", DRIVERS)
def test_16_4_a_token_is_asked_again_after_a_401(local, refusing, driver, deployment, secret):
    """Nothing gets locked: one attachment that always answers 401 must not stop the source."""
    source = on_fake(driver, refusing, local, secret=secret, deployment=deployment)

    async def go():
        codes = [await code_of(read_stream(source._http)) for _ in range(2)]
        codes += [await code_of(source.count()) for _ in range(2)]
        await source.aclose()
        return codes

    assert asyncio.run(go()) == ["attachment_download_failed"] * 2 + ["source_auth_failed"] * 2
    assert len(_Refusing.seen) == 4


@pytest.mark.parametrize("driver", DRIVERS)
def test_16_4_a_401_to_a_download_stops_the_rest_too(local, refusing, driver):
    source = on_fake(driver, refusing, local)

    async def go():
        codes = [await code_of(read_stream(source._http)) for _ in range(3)]
        codes.append(await code_of(source.count()))
        await source.aclose()
        return codes

    # The first keeps the download's own code; the others were never sent.
    assert asyncio.run(go()) == ["attachment_download_failed", *["source_auth_failed"] * 3]
    assert len(_Refusing.seen) == 1


@pytest.mark.parametrize("second", ["read", "download"])
def test_16_4_a_call_waiting_for_its_turn_is_not_sent_after_a_401(local, refusing, second):
    source = on_fake(ConfluenceDriver, refusing, local)
    source._http._gaps = {"read": 0.5, "download": 0.5}  # the second call waits in the pacing

    async def go():
        other = source.count() if second == "read" else read_stream(source._http)
        codes = await asyncio.gather(code_of(source.count()), code_of(other))
        await source.aclose()
        return codes

    assert asyncio.run(go()) == ["source_auth_failed"] * 2
    assert len(_Refusing.seen) == 1


def test_16_4_calls_waiting_for_a_slot_are_not_sent_after_a_401(local, refusing):
    source = on_fake(ConfluenceDriver, refusing, local)

    async def go():
        codes = await asyncio.gather(*(code_of(source.count()) for _ in range(8)))
        await source.aclose()
        return codes

    assert asyncio.run(go()) == ["source_auth_failed"] * 8
    # Without a gap both slots can be on the wire before the first answer; never a third.
    assert len(_Refusing.seen) <= 2


@pytest.mark.parametrize("kind", ["read", "download"])
def test_16_4_a_retry_wait_ends_without_a_request_after_a_401(local, refusing, kind):
    """One call is told to wait (429); meanwhile another one is refused: no second try."""
    _Refusing.first = [429]
    source = on_fake(ConfluenceDriver, refusing, local)
    waiting, refused = asyncio.Event(), asyncio.Event()

    async def sleep(seconds):
        waiting.set()
        await refused.wait()

    source._http._sleep = sleep

    async def go():
        call = source.count() if kind == "read" else read_stream(source._http)
        first = asyncio.create_task(code_of(call))
        await waiting.wait()
        second = await code_of(source.count())
        refused.set()
        codes = [await first, second]
        await source.aclose()
        return codes

    assert asyncio.run(go()) == ["source_auth_failed"] * 2
    assert len(_Refusing.seen) == 2  # the 429 and the 401


def test_16_4_a_403_is_about_one_page_and_stops_nothing(local, refusing):
    _Refusing.status = 403
    source = on_fake(ConfluenceDriver, refusing, local)

    async def go():
        codes = [await code_of(source.count()) for _ in range(2)]
        codes += [await code_of(read_stream(source._http)) for _ in range(2)]
        await source.aclose()
        return codes

    assert asyncio.run(go()) == ["source_auth_failed"] * 2 + ["attachment_download_failed"] * 2
    assert len(_Refusing.seen) == 4


def test_16_4_a_stream_without_the_credential_neither_sets_nor_obeys_the_stop(local, refusing):
    source = on_fake(ConfluenceDriver, refusing, local)

    async def go():
        codes = [
            await code_of(read_stream(source._http, authorized=False)),
            await code_of(source.count()),  # still sent: the stream's 401 was not about it
            await code_of(read_stream(source._http, authorized=False)),
            await code_of(source.count()),
        ]
        await source.aclose()
        return codes

    download, auth = "attachment_download_failed", "source_auth_failed"
    assert asyncio.run(go()) == [download, auth, download, auth]
    assert _Refusing.seen == [None, basic(USER, PASSWORD), None]


def test_16_4_the_stop_is_asked_for_by_the_driver(local, refusing):
    """SharePoint renews its token after a 401 on the same object: no stop unless asked for."""
    http = AtlassianHttp(refusing, "Bearer old", local, read_gap=0, download_gap=0)

    async def go():
        codes = [await code_of(http.get_json("/a")) for _ in range(2)]
        await http.aclose()
        return codes

    assert asyncio.run(go()) == ["source_auth_failed"] * 2 and len(_Refusing.seen) == 2


def test_16_4_wrong_password_asks_the_fake_once(fake, local):
    control(fake, "/_state", pages_state(n_old=1, auth=[basic(USER, "another")]))
    driver = on_fake(ConfluenceDriver, fake, local)
    assert asyncio.run(driver.test_connection()).error_code == "source_auth_failed"
    assert requests(fake) == ["/rest/api/search"]
    asyncio.run(driver.aclose())
