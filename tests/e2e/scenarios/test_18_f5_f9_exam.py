"""F5 (quality watch and regression exam, package 09) and F9 dataset automation (09-2),
plan/18 stage 5.

One agent of this module, its exam suite bound to it (the publish gate), and the suite's
dataset item saved from one of the agent's runs (F9: "a corrected answer into the dataset").
fake-llm answers "hello", so the item expects "hello" (`contains`): a deterministic exam that
proves the pipeline and the gate (version change → exam → gate, a drop flagged as `regressed`),
not answer quality (that is the real-model row, NOT_RUN). The drop: a version on `chat-fail`
(500) cannot answer.

Tests run in file order and share the module's state (`world`).
"""

import pytest

from .helpers18 import (
    code_of,
    create_agent,
    new_version,
    publish,
    start_exam,
    tag,
    template,
    wait_exam,
)

PROJECT = "hastane-a"
QUESTION = "Sözleşme sorumlusuna bilgi9695@ornek.com.tr adresinden ulaşılır mı?"
RAW_EMAIL = "bilgi9695@ornek.com.tr"


def _definition(model: str = "chat-default", prompt_suffix: str = "") -> dict:
    d = template()
    d["model"] = model
    d["knowledge"] = []  # the answer is fake-llm's own; no retrieval needed
    d["system_prompt"] += prompt_suffix
    return d


@pytest.fixture(scope="module")
def world(login):
    admin = login(PROJECT, "admin", "edit")
    pid = admin.project_id(PROJECT)
    t = tag()
    agent = create_agent(admin, pid, f"e2e-sinav-{t}", _definition())  # v1, published, no gate
    run = admin.settle(pid, admin.start_run(pid, agent["key"], QUESTION))
    assert run.detail["status"] == "completed", run.detail
    r = admin.post(
        f"/api/v1/projects/{pid}/eval-suites",
        json={
            "key": f"e2e-sinav-{t}",
            "name": f"18-kosu-3 sinav {t}",
            "agent_id": agent["id"],
            "scorers": [{"name": "contains"}],
            "pass_threshold": 1.0,
        },
    )
    assert r.status_code == 201, r.text
    return {"admin": admin, "pid": pid, "agent": agent, "run": run, "suite": r.json()}


def _from_run(api, pid, suite_id, run_id):
    return api.post(
        f"/api/v1/projects/{pid}/eval-suites/{suite_id}/items/from-run/{run_id}",
        json={"expected": {"must_contain": ["hello"]}, "style": "dogrudan", "answerable": True},
    )


def test_18_f9_3_dataset_automation(world):
    """A run's question goes into the suite's Langfuse dataset, the e-mail tokenized first."""
    w = world
    r = _from_run(w["admin"], w["pid"], w["suite"]["id"], w["run"].id)
    assert r.status_code in (200, 201), r.text
    item = r.json()
    assert item["item_id"] and item["dataset"].startswith(f"{PROJECT}."), item
    assert item["run_id"] == w["run"].id
    assert item["masking"] in ("regex", "regex+ner"), item
    assert "message" in item["masked_fields"], item
    assert RAW_EMAIL not in r.text
    w["item_id"] = item["item_id"]


def test_18_f9_3b_read_access_cannot_add_an_item(world, login):
    w = world
    reader = login(PROJECT, "admin", "read")
    r = _from_run(reader, w["pid"], w["suite"]["id"], w["run"].id)
    assert r.status_code == 403, r.text


def test_18_f9_3c_another_projects_run_is_404(world, login):
    w = world
    other = login("klinik-b", "analyst", "edit")
    opid = other.project_id("klinik-b")
    foreign = other.settle(opid, other.start_run(opid, "sozlesme-asistani", "Merhaba"))
    r = _from_run(w["admin"], w["pid"], w["suite"]["id"], foreign.id)
    assert r.status_code == 404, r.text


def test_18_f5_1_new_version_without_exam_is_gated(world):
    """Negative: a new version of a gated agent does not publish before its exam."""
    w = world
    v2 = new_version(w["admin"], w["pid"], w["agent"]["id"], _definition(prompt_suffix=" v2"))
    w["v2"] = v2
    r = publish(w["admin"], w["pid"], w["agent"]["id"], v2["version"])
    assert r.status_code == 409 and code_of(r) == "eval_gate_failed", r.text
    assert "no_exam" in r.json()["error"]["message"], r.text


def test_18_f5_2_passing_exam_opens_the_gate(world):
    w = world
    exam = start_exam(w["admin"], w["pid"], w["suite"]["id"], w["v2"]["id"])
    done = wait_exam(w["admin"], w["pid"], exam["id"])
    assert done["status"] == "completed", done
    assert done["summary"]["passed"] and done["summary"]["complete"], done["summary"]
    w["exam_v2"] = done["id"]
    r = publish(w["admin"], w["pid"], w["agent"]["id"], w["v2"]["version"])
    assert r.status_code == 200, r.text
    versions = w["admin"].get(f"/api/v1/projects/{w['pid']}/agents/{w['agent']['id']}/versions")
    row = next(v for v in versions.json()["items"] if v["version"] == w["v2"]["version"])
    assert row["eval_run_id"] == done["id"], row


def test_18_f5_3_edit_after_the_exam_makes_it_stale(world):
    """Negative: the exam examined the definition as it was; an edit afterwards closes the gate."""
    w = world
    api, pid, agent_id = w["admin"], w["pid"], w["agent"]["id"]
    v3 = new_version(api, pid, agent_id, _definition(prompt_suffix=" v3"))
    done = wait_exam(api, pid, start_exam(api, pid, w["suite"]["id"], v3["id"])["id"])
    assert done["status"] == "completed" and done["summary"]["passed"], done
    r = api.http.put(
        f"/api/v1/projects/{pid}/agents/{agent_id}/versions/{v3['version']}",
        json={"definition": _definition(prompt_suffix=" v3 edited")},
    )
    assert r.status_code == 200, r.text
    r = publish(api, pid, agent_id, v3["version"])
    assert r.status_code == 409 and code_of(r) == "eval_gate_failed", r.text
    assert "stale_exam" in r.json()["error"]["message"], r.text


def test_18_f5_4_drop_is_flagged_and_gated(world):
    """The regression: a version that cannot answer fails its exam, the gate stays closed, and
    the comparison with the passing exam names the item `regressed`."""
    w = world
    api, pid, agent_id = w["admin"], w["pid"], w["agent"]["id"]
    v4 = new_version(api, pid, agent_id, _definition(model="chat-fail"))
    done = wait_exam(api, pid, start_exam(api, pid, w["suite"]["id"], v4["id"])["id"])
    assert done["status"] == "completed", done
    assert done["summary"]["passed"] is False, done["summary"]
    r = publish(api, pid, agent_id, v4["version"])
    assert r.status_code == 409 and code_of(r) == "eval_gate_failed", r.text
    cmp = api.get(
        f"/api/v1/projects/{pid}/eval-runs/compare", params={"a": w["exam_v2"], "b": done["id"]}
    )
    assert cmp.status_code == 200, cmp.text
    body = cmp.json()
    assert [i["change"] for i in body["items"]] == ["regressed"], body["items"]
    assert body["summary"]["pass_rate"]["delta"] < 0, body["summary"]["pass_rate"]
    assert body["worst"] and body["worst"][0]["change"] == "regressed", body["worst"]


def test_18_f5_5_forcing_the_gate_is_an_admins_with_a_reason(world, login):
    """Negative: an analyst cannot force past the gate; an admin cannot without a reason."""
    w = world
    pid, agent_id = w["pid"], w["agent"]["id"]
    versions = w["admin"].get(f"/api/v1/projects/{pid}/agents/{agent_id}/versions").json()
    last = max(v["version"] for v in versions["items"])
    analyst = login(PROJECT, "analyst", "edit")
    r = publish(analyst, pid, agent_id, last, force=True, force_reason="18-kosu-3")
    assert r.status_code == 403 and code_of(r) == "force_requires_admin", r.text
    r = publish(w["admin"], pid, agent_id, last, force=True)
    assert r.status_code == 422 and code_of(r) == "force_reason_required", r.text


def test_18_f5_6_exam_quality_with_a_real_model():
    pytest.skip("NOT_RUN: gerçek model gerekir (sınav skoru fake-llm 'hello' ile anlamsız)")
