"""Small helpers of the 18-kosu-3 scenario tests (public API only, like conftest.Api)."""

import copy
import json
import time
import uuid

import pytest

from .conftest import SAMPLES

EXAM_TERMINAL = {"completed", "failed", "cancelled"}
INDEX_TERMINAL = {"indexed", "skipped", "failed", "timeout"}


def tag() -> str:
    return uuid.uuid4().hex[:6]


def code_of(response) -> str | None:
    try:
        return response.json()["error"]["code"]
    except (ValueError, KeyError, TypeError):
        return None


def template(key: str = "sozlesme-asistani") -> dict:
    """An agent definition from the 13a templates (data/samples/agents), deep-copied."""
    data = json.loads((SAMPLES / "agents" / f"{key}.json").read_text(encoding="utf-8"))
    return copy.deepcopy(data["definition"])


def create_agent(api, pid: str, key: str, definition: dict, publish: bool = True) -> dict:
    """A new native agent with `definition` as version 1, published unless told not to."""
    base = f"/api/v1/projects/{pid}/agents"
    r = api.post(
        base,
        json={"key": key, "name": key, "description": "18-kosu-3", "model": definition["model"]},
    )
    assert r.status_code == 201, r.text
    agent = r.json()
    put_version(api, pid, agent["id"], agent["latest_version"], definition)
    if publish:
        r = api.post(f"{base}/{agent['id']}/publish", json={"version": agent["latest_version"]})
        assert r.status_code == 200, r.text
    return agent


def put_version(api, pid: str, agent_id: str, version: int, definition: dict) -> dict:
    r = api.http.put(
        f"/api/v1/projects/{pid}/agents/{agent_id}/versions/{version}",
        json={"definition": definition},
    )
    assert r.status_code == 200, r.text
    return r.json()


def new_version(api, pid: str, agent_id: str, definition: dict) -> dict:
    """A new draft (POST versions) whose definition is then replaced."""
    r = api.post(f"/api/v1/projects/{pid}/agents/{agent_id}/versions", json={})
    assert r.status_code == 201, r.text
    return put_version(api, pid, agent_id, r.json()["version"], definition)


def publish(api, pid: str, agent_id: str, version: int, **extra):
    return api.post(
        f"/api/v1/projects/{pid}/agents/{agent_id}/publish", json={"version": version, **extra}
    )


def wait_exam(api, pid: str, eval_run_id: str, timeout_s: float = 600) -> dict:
    deadline = time.monotonic() + timeout_s
    while True:
        r = api.get(f"/api/v1/projects/{pid}/eval-runs/{eval_run_id}")
        assert r.status_code == 200, r.text
        exam = r.json()
        if exam["status"] in EXAM_TERMINAL:
            return exam
        if time.monotonic() > deadline:
            pytest.fail(f"exam {eval_run_id} still {exam['status']} after {timeout_s} s")
        time.sleep(3)


def start_exam(api, pid: str, suite_id: str, version_id: str, wait_s: float = 90) -> dict:
    """POST …/run; a dataset item written a moment ago may not be readable in Langfuse yet
    (docs/evaluation.md "Langfuse notes"), so a refusal is retried for `wait_s`, then fails with
    its body."""
    deadline = time.monotonic() + wait_s
    url = f"/api/v1/projects/{pid}/eval-suites/{suite_id}/run"
    while True:
        r = api.post(url, params={"agent_version_id": version_id})
        if r.status_code in (200, 201, 202):
            return r.json()
        if time.monotonic() > deadline:
            pytest.fail(f"exam start: {r.status_code} {r.text[:300]}")
        time.sleep(5)


def upload(api, pid: str, kb_id: str, name: str, data: bytes, acl_open: bool = True):
    form = {"acl_open": "true"} if acl_open else {"acl_roles": ["admin"]}
    return api.post(
        f"/api/v1/projects/{pid}/knowledge-bases/{kb_id}/documents",
        files={"files": (name, data)},
        data=form,
    )


def wait_document(api, pid: str, kb_id: str, doc_id: str, timeout_s: float = 600) -> dict:
    deadline = time.monotonic() + timeout_s
    while True:
        r = api.get(f"/api/v1/projects/{pid}/knowledge-bases/{kb_id}/documents/{doc_id}")
        assert r.status_code == 200, r.text
        doc = r.json()
        if doc["status"] in INDEX_TERMINAL:
            return doc
        if time.monotonic() > deadline:
            pytest.fail(f"document {doc_id} still {doc['status']} after {timeout_s} s")
        time.sleep(3)


def create_kb(api, pid: str, key: str) -> dict:
    r = api.post(f"/api/v1/projects/{pid}/knowledge-bases", json={"key": key, "name": key})
    assert r.status_code == 201, r.text
    return r.json()


def search(api, pid: str, kb_id: str, query: str, top_k: int = 20) -> list[dict]:
    r = api.post(
        f"/api/v1/projects/{pid}/knowledge-bases/{kb_id}/search",
        json={"query": query, "top_k": top_k},
    )
    assert r.status_code == 200, r.text
    return r.json()["hits"]


def sources_of(run) -> list[dict]:
    found = [e["data"]["sources"] for e in run.events if e["event"] == "sources"]
    return found[0] if found else []
