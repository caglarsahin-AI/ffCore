"""F6 (long document: answer cites the clause, package 04b), plan/18 stage 5.

A long synthetic specification (20 clauses, generated here, no real document) is indexed in a
knowledge base of its own. Clause citation is what the platform guarantees: every chunk carries
its clause in the breadcrumb (`Madde N - Title`, docs/bilgi-tabani.md "Chunking"), and the
`sources` event of a run hands that breadcrumb to the caller. The summary and the two-version
difference are not delivered (DRIFT-244, K-18K3-0001 S1 A): NOT_RUN with that reason.
"""

import pytest

from .helpers18 import (
    create_agent,
    create_kb,
    search,
    sources_of,
    tag,
    template,
    upload,
    wait_document,
)

PROJECT = "hastane-a"
CLAUSES = 20
FILLER = (
    "Yüklenici bu maddedeki yükümlülüğü sözleşme süresince eksiksiz yerine getirir; "
    "idare gerektiğinde yazılı bildirimle ek açıklama ister ve yüklenici bu açıklamayı "
    "beş iş günü içinde verir. "
)
NOT_DELIVERED = "NOT_RUN: özellik teslim edilmedi (04b brief'inde yok; DRIFT-244, K-18K3-0001)"


def token(n: int) -> str:
    return f"sartnameoge{n:02d}x"


def specification() -> str:
    parts = ["# Tıbbi cihaz bakım hizmeti teknik şartnamesi (sentetik)", ""]
    for n in range(1, CLAUSES + 1):
        parts += [f"## Madde {n} - Hizmet koşulu {n}", "", f"Bu maddenin anahtarı {token(n)}."]
        parts += [FILLER * 6, ""]
    return "\n".join(parts)


@pytest.fixture(scope="module")
def spec_kb(login):
    admin = login(PROJECT, "admin", "edit")
    pid = admin.project_id(PROJECT)
    t = tag()
    kb = create_kb(admin, pid, f"e2e-sartname-{t}")
    r = upload(admin, pid, kb["id"], "bakim-sartnamesi.md", specification().encode("utf-8"))
    assert r.status_code in (200, 201, 202), r.text
    doc_id = r.json()["data"][0]["document"]["id"]
    doc = wait_document(admin, pid, kb["id"], doc_id)
    assert doc["status"] == "indexed", doc
    definition = template()
    definition["knowledge"] = [{**definition["knowledge"][0], "kb_key": kb["key"]}]
    agent = create_agent(admin, pid, f"e2e-sartname-{t}", definition)
    return {"admin": admin, "pid": pid, "kb": kb, "doc": doc, "agent": agent}


def test_18_f6_1_every_chunk_names_its_clause(spec_kb):
    w = spec_kb
    hits = search(w["admin"], w["pid"], w["kb"]["id"], f"{token(14)} hizmet koşulu 14")
    mine = [h for h in hits if token(14) in h["text"]]
    assert mine, [h["breadcrumb"] for h in hits]
    assert all("Madde 14" in h["breadcrumb"] for h in mine), [h["breadcrumb"] for h in mine]
    for h in hits:  # a chunk without its clause cannot be cited by clause
        assert "Madde " in h["breadcrumb"], h["breadcrumb"]


def test_18_f6_2_run_sources_carry_the_clause(spec_kb):
    w = spec_kb
    api, pid = w["admin"], w["pid"]
    run = api.settle(pid, api.start_run(pid, w["agent"]["key"], f"{token(7)} ne diyor?"))
    assert run.detail["status"] == "completed", run.detail
    sources = sources_of(run)
    assert sources, "no sources event (F6: the answer cites its clause)"
    assert all(s["document_name"] == "bakim-sartnamesi.md" for s in sources), sources
    assert all("Madde " in s["breadcrumb"] for s in sources), [s["breadcrumb"] for s in sources]


def test_18_f6_3_oversized_text_is_refused_with_a_reason(spec_kb):
    """Negative: a plain text over Kapı 0's 5 MB is not indexed, and says why (no silent cut)."""
    w = spec_kb
    api, pid, kb_id = w["admin"], w["pid"], w["kb"]["id"]
    big = (FILLER * 30_000).encode("utf-8")
    assert len(big) > 5 * 1024 * 1024
    r = upload(api, pid, kb_id, "cok-uzun-sartname.txt", big)
    assert r.status_code in (200, 201, 202), r.text
    doc = wait_document(api, pid, kb_id, r.json()["data"][0]["document"]["id"])
    assert doc["status"] == "skipped", doc
    assert doc["gate0"] == {"status": "skipped", "reason": "too_large"}, doc["gate0"]


def test_18_f6_4_long_document_summary():
    pytest.skip(NOT_DELIVERED + "; özet ayrıca gerçek model ister")


def test_18_f6_5_two_version_difference():
    pytest.skip(NOT_DELIVERED)
