"""Reviewer probe 16-3-2 r1 (not on the branch); copied into backend/tests/integration/.

A  schedule refusals over the API: which code does POST/PATCH answer for a bad schedule? The
   console maps `schedule_invalid` to the schedule field; docs/veri-kaynaklari.md lists the code.
B  (unit file test_rv_16_3_2_unit_probe.py)
C  acl-groups: a project admin of another project, with the source's id, gets 404; a developer
   of the project 403; the answer carries no secret and no item content.
"""

import pytest

from tests.integration import sources_support
from tests.integration.sources_support import create_fs_source, sources_url

src_world = sources_support.src_world


@pytest.mark.parametrize(
    "schedule",
    [
        {"kind": "daily", "at": "25:00"},
        {"kind": "daily", "at": "2am"},
        {"kind": "yearly"},
        {"kind": "hourly"},
        {"kind": "hourly", "minute": 75},
        {"kind": "daily", "at": "02:00", "weekday": 1},
    ],
)
def test_rv_a_schedule_refusal_code(src_world, schedule):
    w = src_world
    body = {
        "key": "rv-sched",
        "name": "rv-sched",
        "kb_id": w["kb"],
        "kind": "fs",
        "config": {"root": "paylasim"},
        "schedule": schedule,
    }
    created = w["super"].post(sources_url(w), json=body)
    error = created.json().get("error", {})
    print(f"RV A POST schedule={schedule} -> {created.status_code} {error.get('code')} | {error.get('message', '')[:160]}")
    source = create_fs_source(w, schedule={"kind": "manual"})
    changed = w["super"].patch(sources_url(w, f"/{source['id']}"), json={"schedule": schedule})
    error = changed.json().get("error", {})
    print(f"RV A PATCH schedule={schedule} -> {changed.status_code} {error.get('code')}")
    assert created.status_code == 422


def test_rv_c_acl_groups_scope(src_world):
    w = src_world
    source = create_fs_source(w, schedule={"kind": "manual"})
    url = sources_url(w, f"/{source['id']}/acl-groups")
    answers = {}
    for name in [k for k in ("super", "admin", "developer", "analyst") if k in w]:
        response = w[name].get(url)
        answers[name] = (response.status_code, (response.json().get("error") or {}).get("code"))
    print(f"RV C acl-groups by role: {answers} keys={sorted(k for k in w if not k.startswith('_'))}")
    body = w["super"].get(url).json()
    print(f"RV C body keys={sorted(body)} first={body.get('data', [])[:1]}")
