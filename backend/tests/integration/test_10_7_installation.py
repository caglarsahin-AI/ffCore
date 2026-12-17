"""10-7 acceptance 1, 2, 4 and 5: the store in use and its state, versions read from the running
services, who may read them, nothing secret in the answer, and the project readiness check."""

import json
import os
import uuid

import pytest

from ffcore.core import installation

API = "/api/v1"
URL = f"{API}/installation"
DOWN = "http://127.0.0.1:9"  # nothing listens there
QDRANT = os.environ.get("QDRANT_URL") or "http://qdrant:6333"
needs_qdrant = pytest.mark.skipif(
    os.environ.get("RUN_QDRANT_TESTS") != "1", reason="RUN_QDRANT_TESTS=1 starts Qdrant"
)


@pytest.fixture
def configure(app, app_settings):
    from ffcore.core.config import get_settings

    def apply(**over):
        hosts = ["127.0.0.1", "qdrant", "litellm", "langfuse-web"]
        settings = app_settings.model_copy(update={"allowed_internal_hosts": hosts, **over})
        app.dependency_overrides[get_settings] = lambda: settings
        return settings

    return apply


@pytest.fixture
def superadmin(make_user, client_factory):
    _, email = make_user(superadmin="read")
    return client_factory(email)


def _rows(body):
    return {row["component"]: row for row in body["components"]}


def test_10_7_pgvector_installation(superadmin, configure):
    configure(vector_backend="pgvector", ffcore_version="9.9.9")
    response = superadmin.get(URL)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["vector_store"] == {"backend": "pgvector", "ok": True, "code": None}
    rows = _rows(body)
    assert "qdrant" not in rows  # the store that is not used is not listed
    assert (rows["ffcore"]["running"], rows["ffcore"]["state"]) == ("9.9.9", "reported")
    for name in ("postgres", "pgvector"):
        assert rows[name]["state"] == "same", rows[name]
        assert rows[name]["tested"] == installation.TESTED_VERSIONS[name]
    for name in ("litellm", "langfuse", "redis"):
        assert (rows[name]["running"], rows[name]["reason"]) == (None, "not_configured")


@needs_qdrant
def test_10_7_qdrant_installation(superadmin, configure):
    configure(vector_backend="qdrant", qdrant_url=QDRANT)
    body = superadmin.get(URL).json()
    assert body["vector_store"] == {"backend": "qdrant", "ok": True, "code": None}
    row = _rows(body)["qdrant"]
    assert (row["running"], row["state"]) == (installation.TESTED_VERSIONS["qdrant"], "same")
    assert "pgvector" not in _rows(body)


def test_10_7_store_down_is_said_and_the_rest_is_still_there(superadmin, configure):
    configure(vector_backend="qdrant", qdrant_url=DOWN)
    response = superadmin.get(URL)
    assert response.status_code == 200
    body = response.json()
    assert body["vector_store"] == {
        "backend": "qdrant",
        "ok": False,
        "code": "vector_store_unavailable",
    }
    rows = _rows(body)
    assert (rows["qdrant"]["state"], rows["qdrant"]["reason"]) == ("unknown", "unreachable")
    assert rows["postgres"]["state"] == "same"


def test_10_7_redis_and_gateway_versions(superadmin, configure):
    redis_url = os.environ.get("REDIS_URL")
    if not redis_url:
        pytest.skip("REDIS_URL is not set")
    from pydantic import SecretStr

    configure(redis_url=SecretStr(redis_url))
    row = _rows(superadmin.get(URL).json())["redis"]
    assert (row["running"], row["state"]) == (installation.TESTED_VERSIONS["redis"], "same")


def test_10_7_a_different_version_is_a_warning_not_a_failure(superadmin, configure, monkeypatch):
    configure(vector_backend="pgvector")
    monkeypatch.setitem(installation.TESTED_VERSIONS, "postgres", "15")
    body = superadmin.get(URL).json()
    assert _rows(body)["postgres"]["state"] == "different"
    assert body["vector_store"]["ok"] is True
    readyz = superadmin.get("/readyz").json()
    assert set(readyz) == {"status", "checks"}
    assert set(readyz["checks"][0]) == {"name", "status", "code", "detail"}


def test_10_7_who_may_read_it(make_user, make_project, client_factory, configure, pg):
    configure()
    project, other = make_project(), make_project()
    assert client_factory().get(URL).status_code == 401
    for role in ("user", "analyst", "developer"):
        _, email = make_user(memberships={project: (role, "edit")})
        refused = client_factory(email).get(URL)
        assert (refused.status_code, refused.json()["error"]["code"]) == (403, "insufficient_role")
    _, nobody = make_user()
    assert client_factory(nobody).get(URL).status_code == 403
    # An administrator of one project, read access, a smaller role elsewhere: the console's rule.
    _, admin = make_user(memberships={project: ("admin", "read"), other: ("analyst", "read")})
    assert client_factory(admin).get(URL).status_code == 200
    # Administrator of a deleted project only: no longer an administrator.
    pg.execute("UPDATE projects SET deleted_at = now() WHERE id = %s", (project,))
    assert client_factory(admin).get(URL).status_code == 403
    denied = pg.execute(
        "SELECT count(*) FROM audit_events WHERE action = 'get_installation' AND outcome = 'denied'"
    ).fetchone()[0]
    assert denied >= 5


def test_10_7_service_and_impersonation_are_refused(
    make_user, client_factory, app_settings, configure
):
    from ffcore.core.auth import OBO_HEADER, service_authorization, sign_on_behalf_of

    configure()
    user_id, _ = make_user(superadmin="edit")
    service = service_authorization(app_settings)
    assert client_factory().get(URL, headers=service).status_code == 403
    token = sign_on_behalf_of(
        user_id=str(user_id),
        project_id=str(uuid.uuid4()),
        audience=app_settings.obo_audience,
        settings=app_settings,
    )
    acting = client_factory().get(URL, headers={**service, OBO_HEADER: token})
    assert acting.status_code == 403


def test_10_7_no_address_and_no_secret_in_the_answer(superadmin, configure):
    from pydantic import SecretStr

    marks = ["dummy-host", "dummy-secret"]
    configure(
        vector_backend="qdrant",
        qdrant_url="http://dummy-host-q:6333",
        qdrant_api_key=SecretStr("dummy-secret-q"),
        litellm_url="http://dummy-host-l:4000",
        litellm_master_key=SecretStr("dummy-secret-l"),
        langfuse_host="http://dummy-host-f:3000",
        redis_url=SecretStr("redis://:dummy-secret-r@dummy-host-r:6379/0"),
    )
    text = superadmin.get(URL).text
    assert json.loads(text)["vector_store"]["ok"] is False
    for mark in [*marks, "http", "://", "127.0.0.1", "postgres:5432"]:
        assert mark not in text, mark


def _vector_check(client, project):
    body = client.get(f"{API}/projects/{project}/readiness").json()
    return {c["key"]: c for c in body["checks"]}["vector_provider"]


def test_10_7_project_readiness_asks_the_real_store(superadmin, configure, make_project):
    project = make_project()  # no provider is assigned to it
    configure(vector_backend="pgvector")
    assert _vector_check(superadmin, project)["ok"] is True
    configure(vector_backend="qdrant", qdrant_url=DOWN)
    down = _vector_check(superadmin, project)
    assert down["ok"] is False
    assert "installation" in down["detail"]
