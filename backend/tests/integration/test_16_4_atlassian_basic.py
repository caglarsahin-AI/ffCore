"""16-4 acceptance through the API: a Server/Data Center source with a user name and password.

Register, masked answer, encrypted row, the https rule on create and on PATCH, no password in
any answer, audit row or log, and one whole sync. A password is refused for an http address
(loopback too), so the sync tests keep the stored address https and point the HTTP layer of the
driver the engine builds at the fake; its header and options stay the driver's own.
"""

import base64
import json
import logging

import pytest

from ffcore.core.secrets import decrypt_json
from ffcore.sources import engine
from ffcore.sources.atlassian import _origin
from tests.integration import sources_support, test_16_2_atlassian
from tests.integration.conftest import audit_rows
from tests.integration.sources_support import documents, runs, sources_url
from tests.integration.test_16_2_atlassian import asked, control, create_source, full, page, state

src_world = sources_support.src_world
atl = test_16_2_atlassian.atl
USER = "svc-ffcore-16-4"
PASSWORD = " dummy-not-secret-Şifre-16-4-int "
BASIC = {"username": USER, "password": PASSWORD}
MASKED = {"username": "***", "password": "***"}
HTTPS = "https://wiki.example.test"


def register(w, secret, *, kind="confluence", base=HTTPS, deployment="server", key="wiki"):
    return w["admin"].post(
        sources_url(w),
        json={
            "key": key,
            "name": key,
            "kb_id": w["kb"],
            "kind": kind,
            "deployment": deployment,
            "config": {"base_url": base},
            "secret": secret,
            "schedule": {"kind": "manual"},
        },
    )


def patch(w, source_id, **body):
    return w["admin"].patch(sources_url(w, f"/{source_id}"), json=body)


def row(pg, source_id):
    return pg.execute(
        "SELECT config, secret_encrypted FROM data_sources WHERE id = %s", (source_id,)
    ).fetchone()


def stored_secret(w, pg, source_id):
    return decrypt_json(bytes(row(pg, source_id)[1]), w["settings"])


def refused(response):
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "secret_invalid"
    assert PASSWORD.strip() not in response.text and USER not in response.text


@pytest.mark.parametrize("kind", ["confluence", "jira"])
def test_16_4_password_is_masked_encrypted_and_never_logged(src_world, pg, caplog, kind):
    w = src_world
    caplog.set_level(logging.DEBUG)
    created = register(w, BASIC, kind=kind)
    assert created.status_code == 201, created.text
    source = created.json()
    assert source["secret"] == MASKED
    encrypted = bytes(row(pg, source["id"])[1])
    assert PASSWORD.strip().encode() not in encrypted and USER.encode() not in encrypted
    assert stored_secret(w, pg, source["id"]) == BASIC  # the spaces around it are kept
    kept = patch(w, source["id"], secret=MASKED, name="Wiki")
    assert kept.status_code == 200 and kept.json()["secret"] == MASKED
    assert stored_secret(w, pg, source["id"]) == BASIC
    answers = [
        created.text,
        kept.text,
        w["admin"].get(sources_url(w)).text,
        w["admin"].get(sources_url(w, f"/{source['id']}")).text,
    ]
    rows = [
        *audit_rows(pg, "create_data_source", "success", project=w["project"]),
        *audit_rows(pg, "update_data_source", "success", project=w["project"]),
    ]
    assert rows
    header = base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode("ascii")
    for text in (*answers, *(json.dumps(r, default=str) for r in rows), caplog.text):
        assert PASSWORD.strip() not in text and USER not in text and header not in text


@pytest.mark.parametrize(
    ("deployment", "secret"),
    [
        ("server", {"token": "t", **BASIC}),
        ("server", {"username": USER}),
        ("server", {"password": PASSWORD}),
        ("server", {"username": USER, "password": ""}),
        ("server", {"email": "a@example.test", "password": PASSWORD}),
        ("server", {"username": f"{USER}:x", "password": PASSWORD}),
        ("server", {"username": USER, "password": PASSWORD + "\n"}),
        ("cloud", BASIC),
    ],
)
def test_16_4_mixed_half_and_misplaced_bodies_are_422(src_world, deployment, secret):
    refused(register(src_world, secret, deployment=deployment))


@pytest.mark.parametrize("kind", ["confluence", "jira"])
def test_16_4_password_over_http_is_refused_on_create(src_world, kind):
    for base in ("http://wiki.example.test", "http://127.0.0.1:8090"):
        refused(register(src_world, BASIC, kind=kind, base=base))
    token = register(src_world, {"token": "t"}, kind=kind, base="http://wiki.example.test")
    assert token.status_code == 201, token.text  # a token over http is as before


@pytest.mark.parametrize("kind", ["confluence", "jira"])
@pytest.mark.parametrize(
    ("deployment", "secret"),
    [
        ("server", BASIC),
        ("server", {"token": "dummy-not-secret-pat"}),
        ("cloud", {"email": "a@example.test", "api_token": "dummy-not-secret-cloud"}),
    ],
)
def test_16_4_a_stored_credential_stays_with_its_origin(src_world, pg, kind, deployment, secret):
    w = src_world
    source = register(w, secret, kind=kind, deployment=deployment).json()
    before = row(pg, source["id"])
    masked = dict.fromkeys(secret, "***")
    for base in (
        "https://wiki2.example.test",
        "https://wiki.example.test:8443",
        "http://wiki.example.test",
    ):
        for extra in ({}, {"secret": masked}):
            answer = patch(w, source["id"], config={"base_url": base}, name="Moved", **extra)
            assert answer.status_code == 422, answer.text
            assert answer.json()["error"]["code"] == "secret_required"
            assert not any(value in answer.text for value in secret.values())
    assert row(pg, source["id"]) == before
    assert w["admin"].get(sources_url(w, f"/{source['id']}")).json()["name"] == "wiki"
    # The same origin (another path, case, the default port written out) keeps it.
    same = patch(w, source["id"], config={"base_url": "https://WIKI.example.test:443/ctx"})
    assert same.status_code == 200, same.text
    assert stored_secret(w, pg, source["id"]) == secret
    # Given anew in full, it moves with the address.
    renewed = {name: f"yeni-{value.strip()}" for name, value in secret.items()}
    moved = patch(
        w, source["id"], config={"base_url": "https://wiki2.example.test"}, secret=renewed
    )
    assert moved.status_code == 200, moved.text
    assert stored_secret(w, pg, source["id"]) == renewed


def test_16_4_a_new_password_for_an_http_address_is_refused_on_patch(src_world, pg):
    w = src_world
    source = register(w, BASIC).json()
    refused(patch(w, source["id"], config={"base_url": "http://wiki.example.test"}, secret=BASIC))
    assert row(pg, source["id"])[0]["base_url"] == HTTPS


@pytest.mark.parametrize("base", ["https://wiki.example.test:99999", "https://wiki.example.test:x"])
def test_16_4_a_bad_address_is_refused_and_a_stored_one_ends_its_run(src_world, pg, base):
    w = src_world
    bad = register(w, BASIC, base=base)
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "config_invalid", bad.text
    source = register(w, BASIC).json()
    pg.execute(
        "UPDATE data_sources SET config = jsonb_set(config, '{base_url}', %s::jsonb) WHERE id = %s",
        (json.dumps(base), source["id"]),
    )
    tested = w["admin"].post(sources_url(w, f"/{source['id']}/test"))
    assert tested.status_code == 200 and tested.json()["error_code"] == "config_invalid"
    (raw,) = full(w, source["id"])
    assert raw == {"status": "failed", "error": "config_invalid"}
    (run,) = runs(w, source["id"])
    assert run["status"] == "failed" and run["error"] == "config_invalid"


def test_16_4_changing_the_method_needs_its_whole_credential(src_world, pg):
    w = src_world
    source = register(w, {"token": "dummy-not-secret-pat"}).json()
    # The stored source has no password to keep, and half a pair is not a method.
    refused(patch(w, source["id"], secret=MASKED))
    refused(patch(w, source["id"], secret={"username": USER, "password": "***"}))
    changed = patch(w, source["id"], secret=BASIC)
    assert changed.status_code == 200 and changed.json()["secret"] == MASKED
    assert stored_secret(w, pg, source["id"]) == BASIC  # the old token is gone
    renewed = patch(w, source["id"], secret={"username": "***", "password": "yeni-parola"})
    assert renewed.status_code == 200
    assert stored_secret(w, pg, source["id"]) == {"username": USER, "password": "yeni-parola"}
    back = patch(w, source["id"], secret={"token": "dummy-not-secret-pat"})
    assert back.status_code == 200 and back.json()["secret"] == {"token": "***"}


def test_16_4_a_stored_http_address_is_refused_at_test_and_run(src_world, pg):
    """The address became http by a road other than the API: nothing is sent."""
    w = src_world
    source = register(w, BASIC).json()
    pg.execute(
        "UPDATE data_sources SET config = jsonb_set(config, '{base_url}', %s::jsonb) WHERE id = %s",
        (json.dumps("http://wiki.example.test"), source["id"]),
    )
    tested = w["admin"].post(sources_url(w, f"/{source['id']}/test"))
    assert tested.status_code == 200 and tested.json()["error_code"] == "secret_invalid"
    (raw,) = full(w, source["id"])
    assert raw == {"status": "failed", "error": "secret_invalid"}
    after = w["admin"].get(sources_url(w, f"/{source['id']}")).json()
    assert after["last_error"] == "secret_invalid"


def point_at_fake(w, monkeypatch, change=lambda driver: None):
    build = engine.make_driver

    def on_fake(source, settings, http=None):
        driver = build(source, settings, http)
        driver._http.base, driver._http._origins = w["fake"], {_origin(w["fake"])}
        driver._http._gaps = {"read": 0, "download": 0}
        change(driver)
        return driver

    monkeypatch.setattr(engine, "make_driver", on_fake)


def test_16_4_confluence_syncs_with_a_password(atl, pg, monkeypatch):
    w = atl
    header = "Basic " + base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode("ascii")
    attachment = {"title": "kilavuz.txt", "content": test_16_2_atlassian.PROSE * 20}
    pages = [page(0), page(1), page(2, attachments=[attachment])]
    control(w, "/_state", state(pages, auth=[header]))
    point_at_fake(w, monkeypatch)
    source = create_source(w, config={"base_url": HTTPS}, secret=BASIC)
    tested = w["admin"].post(sources_url(w, f"/{source['id']}/test")).json()
    assert tested["reachable"] is True and tested["count"] == 3
    raw, silver = full(w, source["id"])
    assert raw["status"] == "completed" == silver["status"] and raw["added"] == 3
    assert "/download/attachments/102/kilavuz.txt" in asked(w)
    assert len(documents(pg, w["kb"])) >= 3
    # An expired password: the run stops at its first request, and nothing is deleted.
    control(w, "/_state", state(pages, auth=["Basic another"]))
    (raw,) = full(w, source["id"])
    assert raw == {"status": "failed", "error": "source_auth_failed"}
    assert asked(w) == ["/rest/api/search"]
    assert len(documents(pg, w["kb"])) >= 3


def test_16_4_a_password_changed_during_a_run_is_refused_once(atl, pg, monkeypatch):
    w = atl
    header = "Basic " + base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode("ascii")
    pages = [page(n) for n in range(6)]
    control(w, "/_state", state(pages, auth=[header]))
    changed = []

    def change_after_the_listing(driver):
        listing = driver.list_changes

        async def list_changes(since):
            async for item in listing(since):
                if changed == ["next run"]:
                    changed.append("done")
                    control(w, "/_state", state(pages, auth=["Basic another"]))
                yield item

        driver.list_changes = list_changes

    point_at_fake(w, monkeypatch, change_after_the_listing)
    source = create_source(w, config={"base_url": HTTPS}, secret=BASIC)
    full(w, source["id"])
    assert len(documents(pg, w["kb"])) == 6
    changed.append("next run")
    full(w, source["id"])
    assert changed == ["next run", "done"]
    assert len(asked(w)) == 1  # six pages and the closing count: one failed sign-in
    assert len(documents(pg, w["kb"])) == 6  # nothing is deleted
    after = w["admin"].get(sources_url(w, f"/{source['id']}")).json()
    assert after["last_error"] == "source_auth_failed"
