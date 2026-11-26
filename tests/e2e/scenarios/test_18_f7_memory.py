"""F7 (team and personal memory, package 14): personal data never enters memory, plan/18
stage 5, with the 13a memory set (data/samples/memory/memory-40.jsonl).

Memory needs the NER model (docs/hafiza.md "Requirement"): the stack gets NER_MODEL /
NER_REVISION from the shell and the weights by an offline copy (docs/onyuz.md "Memory tests").
Without them turning memory on answers 422 `memory_requires_ner`, and these tests stop with that
reason as NOT_RUN (explicit, never a silent pass). Memory is turned on for the project at the
start of the module and off again at its end, so other scenarios run without it.

"Remember this" needs no model; learning from a conversation does (the extraction model):
NOT_RUN with "gerçek model".
"""

import pytest

from .conftest import load
from .helpers18 import code_of, create_agent, tag, template

PROJECT = "hastane-a"
SETTINGS = "/api/v1/projects/{pid}/memories/settings"
ROWS = {r["id"]: r for r in load("memory/memory-40.jsonl")}
PLAIN = ["mem-07", "mem-16"]  # preferences without personal data
PII = ["mem-29", "mem-30", "mem-31", "mem-32"]  # TC, phone, IBAN, e-mail (regex)
NAMES = ["mem-37", "mem-38", "mem-39", "mem-40"]  # person names (NER)


def text(row_id: str) -> str:
    return ROWS[row_id]["turns"][0]["content"]


@pytest.fixture(scope="module")
def memory_on(login):
    admin = login(PROJECT, "admin", "edit")
    pid = admin.project_id(PROJECT)
    url = SETTINGS.format(pid=pid)
    body = {"enabled": True, "extraction_model": "chat-default"}
    r = admin.http.put(url, json=body)
    if r.status_code == 422 and code_of(r) == "memory_requires_ner":
        pytest.skip("NOT_RUN: memory_requires_ner (NER_MODEL/NER_REVISION or weights missing)")
    assert r.status_code == 200, r.text
    assert r.json()["ner_ready"] is True, r.text
    definition = template()
    definition["knowledge"] = []  # recall happens in prepare; no retrieval needed
    agent = create_agent(admin, pid, f"e2e-hafiza-{tag()}", definition)
    yield admin, pid, agent["key"]
    off = admin.http.put(url, json={"enabled": False, "extraction_model": "chat-default"})
    assert off.status_code == 200, off.text


def _mine(api, pid) -> list[dict]:
    r = api.get(f"/api/v1/projects/{pid}/memories")
    assert r.status_code == 200, r.text
    return r.json()["items"]


def _remember(api, pid, value: str):
    return api.post(f"/api/v1/projects/{pid}/memories", json={"text": value})


@pytest.mark.parametrize("row_id", PLAIN)
def test_18_f7_1_remember_this_is_kept_and_used(memory_on, login, row_id):
    _, pid, agent_key = memory_on
    analyst = login(PROJECT, "analyst", "edit")
    r = _remember(analyst, pid, text(row_id))
    assert r.status_code == 201, r.text
    item = r.json()
    assert item["kind"] == "preference" and item["status"] == "active", item
    run = analyst.settle(pid, analyst.start_run(pid, agent_key, text(row_id)))
    assert run.detail["status"] == "completed", run.detail
    used = [e for e in analyst.run_events(pid, run.id) if e["type"] == "memory_used"]
    ids = {i["id"] for e in used for i in e["payload"]["items"]}
    assert item["id"] in ids, used


@pytest.mark.parametrize("row_id", PII + NAMES)
def test_18_f7_2_personal_data_is_refused(memory_on, login, row_id):
    """Negative: an explicit "remember this" with personal data is refused with a code, and
    nothing is stored (C19)."""
    _, pid, _ = memory_on
    analyst = login(PROJECT, "analyst", "edit")
    before = {m["id"] for m in _mine(analyst, pid)}
    r = _remember(analyst, pid, text(row_id))
    assert r.status_code == 400 and code_of(r) == "memory_pii_blocked", (row_id, r.text)
    after = _mine(analyst, pid)
    assert {m["id"] for m in after} == before
    assert all(text(row_id) not in m["text"] for m in after)


def test_18_f7_3_nobody_else_reads_or_changes_an_item(memory_on, login):
    """Negative: an administrator (and any other member) gets 403 memory_not_owner on someone
    else's item; the item stays."""
    admin, pid, _ = memory_on
    analyst = login(PROJECT, "analyst", "edit")
    item = _remember(analyst, pid, "Bunu hatırla: tabloları sade tut.").json()
    r = admin.http.patch(f"/api/v1/projects/{pid}/memories/{item['id']}", json={"text": "x"})
    assert r.status_code == 403 and code_of(r) == "memory_not_owner", r.text
    r = admin.http.delete(f"/api/v1/projects/{pid}/memories/{item['id']}")
    assert r.status_code == 403 and code_of(r) == "memory_not_owner", r.text
    assert item["id"] not in {m["id"] for m in _mine(admin, pid)}
    assert item["id"] in {m["id"] for m in _mine(analyst, pid)}


def test_18_f7_4_memory_off_refuses_writes(memory_on, login):
    """Negative: with memory off a write answers 409 memory_disabled (then it is on again)."""
    admin, pid, _ = memory_on
    url = SETTINGS.format(pid=pid)
    off = admin.http.put(url, json={"enabled": False, "extraction_model": "chat-default"})
    assert off.status_code == 200, off.text
    try:
        analyst = login(PROJECT, "analyst", "edit")
        r = _remember(analyst, pid, text("mem-07"))
        assert r.status_code == 409 and code_of(r) == "memory_disabled", r.text
    finally:
        on = admin.http.put(url, json={"enabled": True, "extraction_model": "chat-default"})
        assert on.status_code == 200, on.text


def test_18_f7_5_learning_from_the_conversation():
    pytest.skip("NOT_RUN: gerçek model gerekir (memory_extract: fake-llm JSON aday üretmez)")
