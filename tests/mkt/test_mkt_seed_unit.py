"""mkt-ekran seed (tests/mkt/seed.py): fictional data only, references that hold together, and
the checks that keep a second seed from changing anything. No stack needed; the live proof of
idempotency is two seeds on one stack (state/evidence/mkt-seed.log)."""

import json
import re
import sys
from pathlib import Path

import yaml

from tests.mkt import seed

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
FORBIDDEN = ("paycore", "hastane", "hasta ", "e2e")
IBAN = re.compile(r"\bTR\d{2}[ \d]{10,}", re.IGNORECASE)


def _texts() -> dict[str, str]:
    files = sorted((HERE / "belgeler").glob("*.md")) + [
        HERE / "odeme-openapi.yaml",
        REPO / "backend" / "tests" / "fakes" / "mkt_tr.json",
    ]
    texts = {p.name: p.read_text(encoding="utf-8") for p in files}
    texts["seed constants"] = json.dumps(
        [seed.PROJECT, seed.ADMIN, seed.USERS, seed.KBS, seed.AGENTS, seed.MAPPINGS, seed.SUITE],
        ensure_ascii=False,
    )
    return texts


def test_fictional_only():
    for name, text in _texts().items():
        low = text.lower()
        for word in FORBIDDEN:
            assert word not in low, f"{name} contains {word!r}"
        assert not IBAN.search(text), f"{name} contains an IBAN-like number"
    emails = [seed.ADMIN["email"], *(u["email"] for u in seed.USERS)]
    assert all(e.endswith("@example.com") for e in emails)
    assert len(set(emails)) == len(emails)


def test_documents_say_they_are_fictional():
    for path in sorted((HERE / "belgeler").glob("*.md")):
        assert "Kurgusal örnek belge" in path.read_text(encoding="utf-8"), path.name


def test_references_hold_together():
    kb_keys = {kb["key"] for kb in seed.KBS}
    for kb in seed.KBS:
        for name, _date in kb["files"]:
            assert (HERE / "belgeler" / name).is_file(), name
    spec = yaml.safe_load((HERE / "odeme-openapi.yaml").read_text(encoding="utf-8"))
    operations = {op["operationId"] for item in spec["paths"].values() for op in item.values()}
    assert set(seed.MCP["actions"]) == operations
    for agent in seed.AGENTS:
        changes = agent["definition"]
        assert changes["model"] == seed.MODEL["key"]
        assert {k["kb_key"] for k in changes.get("knowledge", [])} <= kb_keys
        for tool in changes.get("tools", []):
            assert tool["tool_key"] == seed.MCP["key"]
            assert set(tool["actions"]) <= operations
        for action in changes.get("approval", {}).get("actions", []):
            tool_key, name = action.split(".")
            assert tool_key == seed.MCP["key"] and seed.MCP["actions"][name] is True
    assert seed.SUITE["agent_key"] in {a["key"] for a in seed.AGENTS if not a["publish"]}
    assert seed.MODEL["model_id"].startswith("mkt-")  # fake-llm scenario mode


def test_upstream_has_a_fictional_name():
    # K-MKT-0005 (2): the monitoring screen shows the server's address, so no test-stack name.
    host = seed.UPSTREAM.split("//")[1].split("/")[0]
    assert host == "erp.ornek.local"  # e2e container name of the screenshot run (docs/onyuz.md)
    assert "ffcore" not in seed.UPSTREAM and "e2e" not in seed.UPSTREAM


def test_memory_is_off_for_the_hr_assistant_only():
    # K-MKT-0005 (3): the HR chat shows no memory line; the finance chat keeps it (14-chat-used).
    assert seed.MEMORY_OFF_AGENTS == ["ik-asistani"]
    assert set(seed.MEMORY_OFF_AGENTS) <= {a["key"] for a in seed.AGENTS}
    assert "finans-asistani" not in seed.MEMORY_OFF_AGENTS


def test_agent_memory_off_is_kept_when_already_off():
    off = {"enabled": False, "source": "agent"}
    assert seed.agent_memory_off(off)
    assert not seed.agent_memory_off({"enabled": False, "source": "project"})  # inherited
    assert not seed.agent_memory_off({"enabled": True, "source": "agent"})


def _chunking():
    """The product's own chunker (stdlib only), read from backend/ without installing it."""
    sys.path.insert(0, str(REPO / "backend"))
    try:
        from ffcore.knowledge import chunking
    finally:
        sys.path.pop(0)
    return chunking


def test_remote_work_is_its_own_chunk():
    # K-MKT-0009 (1): the HR card's path shows the cited section, `… › 3. Uzaktan çalışma`.
    # The ingest chunks Markdown with the KB's chunk_size (FAKE_EMBED=1: the estimate counter).
    chunking = _chunking()
    kb = next(k for k in seed.KBS if k["key"] == "ik-politikalari")
    name = "izin-ve-uzaktan-calisma-politikasi.md"
    text = (HERE / "belgeler" / name).read_text(encoding="utf-8")
    settings = chunking.ChunkSettings.from_kb(kb["chunk_size"])
    chunks = chunking.chunk_markdown(text, breadcrumb=f"{kb['name']} › {name}", settings=settings)
    remote = [c for c in chunks if c.section_path == "3. Uzaktan çalışma"]
    assert len(remote) == 1, [c.section_path for c in chunks]
    assert "iki gün" in remote[0].body
    assert all("iki gün" not in c.body for c in chunks if c is not remote[0])
    assert all(chunking.approx_tokens(c.body) >= 20 for c in chunks)  # Kapı 2 min_chunk_tokens


def test_hr_assistant_cites_one_source_with_a_date():
    # K-MKT-0009 (2, 3): one card (the cited chunk only) and the card shows the document date.
    hr = next(a for a in seed.AGENTS if a["key"] == "ik-asistani")
    assert [k["top_k"] for k in hr["definition"]["knowledge"]] == [1]
    for kb in seed.KBS:
        for entry in kb["files"]:
            assert isinstance(entry, tuple) and len(entry) == 2, entry  # (file name, source date)
            assert re.fullmatch(r"20\d\d-\d\d-\d\d", entry[1]), entry


def test_payment_question_matches_the_fake_rule():
    rules = json.loads((REPO / "backend/tests/fakes/mkt_tr.json").read_text(encoding="utf-8"))
    rule = next(r for r in rules["rules"] if r["id"] == "odeme")
    folded = seed.fold(seed.PAYMENT_QUESTION)
    assert all(k in folded for k in rule["keys"])


def test_pending_payment_is_found_once():
    pending = {"status": "pending", "action": "tedarikci-odemeleri__createPayment"}
    assert seed.pending_payment([pending])
    assert not seed.pending_payment([{**pending, "status": "approved"}])
    assert not seed.pending_payment([{**pending, "action": "tedarikci-odemeleri__listInvoices"}])
    assert not seed.pending_payment([])


def test_known_memory_matches_the_text_only():
    items = [{"text": "Tabloları TL cinsinden isterim."}]
    assert seed.known_memory(items, "Tabloları TL cinsinden isterim.")
    assert not seed.known_memory(items, "Tabloları dolar cinsinden isterim.")
    assert not seed.known_memory([], "Tabloları TL cinsinden isterim.")


def test_stored_defaults_are_not_a_change():
    wanted = {"model": "m", "knowledge": [{"kb_key": "k", "top_k": 5}]}
    stored = {
        "model": "m",
        "limits": {},
        "knowledge": [{"kb_key": "k", "top_k": 5, "min_score": None}],
    }
    assert seed.covers(stored, wanted)
    assert not seed.covers({**stored, "model": "x"}, wanted)
    assert not seed.covers({**stored, "knowledge": []}, wanted)
    assert not seed.covers({"model": "m"}, wanted)


def test_definition_keeps_the_draft_defaults():
    draft = {"model": "x", "limits": {"max_turns": 10}, "answer_rules": {"cite_sources": True}}
    merged = seed.merge_definition(draft, {"model": "y", "answer_rules": {"unknown_reply": "Yok."}})
    assert merged["model"] == "y" and merged["limits"] == {"max_turns": 10}
    assert merged["answer_rules"] == {"cite_sources": True, "unknown_reply": "Yok."}
    assert draft["answer_rules"] == {"cite_sources": True}  # the draft itself is not changed
