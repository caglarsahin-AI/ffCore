"""F4 quota (plan/18 stage 5, package 03c): a blocking quota refuses a model call with a code
before anything reaches the provider; a warning quota does not; a quota on one scope leaves the
others alone. Through the facade (429 `quota_exceeded`, docs/api.md "Quotas") and a console run
(`failed` with `quota_exceeded`, docs/agentlar.md).

`tokens.max_input: 1` is the quota: every real call has more than one input token, so the
decision does not depend on timing or on what other tests have spent (no rpm window, no USD
price). Each quota is deleted again at the end of its test.
"""

import json
import uuid

import pytest

from .conftest import BACKEND_URL

PROJECT = "hastane-a"
MODEL = f"{PROJECT}.chat-default"
QUESTION = "Bir cümleyle merhaba de."


def _key(api, pid: str, name: str) -> dict:
    r = api.post(
        f"/api/v1/projects/{pid}/api-keys",
        json={"name": f"{name}-{uuid.uuid4().hex[:6]}", "scopes": ["chat_direct"]},
    )
    assert r.status_code == 201, r.text
    return r.json()


def _facade(api, raw_key: str):
    # a fresh client: the facade takes the key, never the console cookie (06b)
    import httpx

    with httpx.Client(base_url=BACKEND_URL, timeout=60) as http:
        return http.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {raw_key}"},
            json={"model": MODEL, "messages": [{"role": "user", "content": QUESTION}]},
        )


@pytest.fixture
def quota(login):
    admin = login(PROJECT, "admin", "edit")
    pid = admin.project_id(PROJECT)
    made: list[str] = []

    def _make(scope_type: str, scope_id: str | None, action: str) -> dict:
        body = {
            "scope_type": scope_type,
            "label": f"18k3 {scope_type} {action}",
            "tokens": {"max_input": 1},
            "action": action,
        }
        if scope_id is not None:
            body["scope_id"] = scope_id
        r = admin.post(f"/api/v1/projects/{pid}/quotas", json=body)
        assert r.status_code == 201, r.text
        made.append(r.json()["id"])
        return r.json()

    yield admin, pid, _make
    for quota_id in made:
        r = admin.http.delete(f"/api/v1/projects/{pid}/quotas/{quota_id}")
        assert r.status_code in (200, 204), r.text


def test_18_f4_3_quota_429(quota, fake_llm):
    """A blocking key quota: the facade answers 429 quota_exceeded and the provider sees
    nothing."""
    admin, pid, make = quota
    key = _key(admin, pid, "18k3-block")
    make("api_key", key["id"], "block")
    fake_llm.reset()
    r = _facade(admin, key["key"])
    assert r.status_code == 429, r.text
    assert r.json()["error"]["code"] == "quota_exceeded", r.text
    assert fake_llm.requests() == [], "a refused call reached the provider"


def test_18_f4_3b_warning_quota_does_not_block(quota, fake_llm):
    """Negative of the block: action `warn` lets the same call through (reported, not refused)."""
    admin, pid, make = quota
    key = _key(admin, pid, "18k3-warn")
    make("api_key", key["id"], "warn")
    fake_llm.reset()
    r = _facade(admin, key["key"])
    assert r.status_code == 200, r.text
    assert r.json()["choices"][0]["message"]["content"], r.text
    assert fake_llm.requests(), "the call did not reach the provider"


def test_18_f4_3c_key_quota_leaves_other_keys_alone(quota):
    """Negative (scope): a blocking quota on one key does not touch another key of the
    project."""
    admin, pid, make = quota
    blocked, free = _key(admin, pid, "18k3-blocked"), _key(admin, pid, "18k3-free")
    make("api_key", blocked["id"], "block")
    assert _facade(admin, blocked["key"]).status_code == 429
    r = _facade(admin, free["key"])
    assert r.status_code == 200, r.text


def test_18_f4_3d_console_run_fails_with_the_code(quota, login, fake_llm):
    """A blocking user quota ends a console run `failed` with `quota_exceeded`; no model call."""
    _, pid, make = quota
    analyst = login(PROJECT, "analyst", "edit")
    make("user", analyst.me["user"]["id"], "block")
    fake_llm.reset()
    run = analyst.settle(pid, analyst.start_run(pid, "e2e-yavas", QUESTION))
    assert run.detail["status"] == "failed", run.detail
    codes = json.dumps([run.detail, run.events], ensure_ascii=False)
    assert "quota_exceeded" in codes, codes[:600]
    assert fake_llm.requests() == [], "a refused call reached the provider"
