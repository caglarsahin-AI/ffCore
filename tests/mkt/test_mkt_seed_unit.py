"""mkt-ekran seed (tests/mkt/seed.py): fictional data only, references that hold together, and
the checks that keep a second seed from changing anything. No stack needed; the live proof of
idempotency is two seeds on one stack (state/evidence/mkt-seed.log)."""

import json
import re
import sys
from datetime import date, timedelta
from decimal import Decimal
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
        [
            seed.PROJECT,
            seed.ADMIN,
            seed.USERS,
            seed.KBS,
            seed.AGENTS,
            seed.MAPPINGS,
            seed.SUITE,
            seed.MODELS,
            seed.RUNS,
            seed.BUDGET,
        ],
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
        assert changes["model"] in {m["key"] for m in seed.MODELS}
        assert {k["kb_key"] for k in changes.get("knowledge", [])} <= kb_keys
        for tool in changes.get("tools", []):
            assert tool["tool_key"] == seed.MCP["key"]
            assert set(tool["actions"]) <= operations
        for action in changes.get("approval", {}).get("actions", []):
            tool_key, name = action.split(".")
            assert tool_key == seed.MCP["key"] and seed.MCP["actions"][name] is True
    assert seed.SUITE["agent_key"] in {a["key"] for a in seed.AGENTS if not a["publish"]}
    assert all(m["model_id"].startswith("mkt-") for m in seed.MODELS)  # fake-llm scenario mode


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


# --- video v5 (mkt23): Overview, Usage and Alerts ---


def _rules():
    return json.loads((REPO / "backend/tests/fakes/mkt_tr.json").read_text(encoding="utf-8"))


def test_two_priced_models_used_by_assistants():
    assert len(seed.MODELS) == 2 and seed.MODELS[0] is seed.MODEL
    for model in seed.MODELS:
        assert not seed.pricing_differs(model["pricing"], model["pricing"])
        assert seed.quota_price(model["pricing"], 1_000_000, 0) > 0
    used = {a["definition"]["model"] for a in seed.AGENTS}
    assert used == {m["key"] for m in seed.MODELS}


def test_pricing_differs_compares_values_not_text():
    wanted = {"input_per_1m": "0.60", "output_per_1m": "2.40"}
    assert not seed.pricing_differs({"input_per_1m": "0.6000", "output_per_1m": 2.4}, wanted)
    assert seed.pricing_differs({"input_per_1m": None, "output_per_1m": None}, wanted)
    assert seed.pricing_differs({}, wanted)


def test_runs_cover_three_assistants_and_three_states():
    agents = {a["key"] for a in seed.AGENTS}
    assert {r["agent"] for r in seed.RUNS} == agents
    assert {r["status"] for r in seed.RUNS} == {"completed", "failed"}  # + the waiting payment
    rules = _rules()["rules"]
    for run in seed.RUNS:
        folded = seed.fold(run["input"])
        matched = [r["id"] for r in rules if all(k in folded for k in r["keys"])]
        # completed: the fake answers it; failed: no rule, fake-llm 500 mkt_scenario_missing.
        assert bool(matched) == (run["status"] == "completed"), (run["input"], matched)
        assert not any(r.get("tool") for r in rules if r["id"] in matched)
    draft = next(a for a in seed.AGENTS if not a["publish"])
    assert all(r["channel"] == "test" for r in seed.RUNS if r["agent"] == draft["key"])


def test_run_seen_matches_input_and_status():
    runs = [{"input": "Soru?", "status": "completed"}]
    assert seed.run_seen(runs, "Soru?", "completed")
    assert not seed.run_seen(runs, "Soru?", "failed")
    assert not seed.run_seen(runs, "Başka?", "completed")


def test_usage_plan_spreads_days_on_both_models():
    today = date(2026, 12, 6)
    rows = seed.usage_plan(today, "demo")
    days = sorted({r["date"] for r in rows})
    assert 5 <= len(days) <= 10 and days[-1] == today
    assert {r["model"] for r in rows} == {f"demo.{m['key']}" for m in seed.MODELS}
    assert len(rows) == 2 * len(days)
    for row in rows:
        assert row["requests"] > 0 and row["input_tokens"] > row["output_tokens"] > 0
        model = next(m for m in seed.MODELS if row["model"] == f"demo.{m['key']}")
        expected = seed.quota_price(model["pricing"], row["input_tokens"], row["output_tokens"])
        assert row["cost_usd"] == expected.quantize(seed.CENT_MICRO) > 0


def test_usage_plan_crosses_the_budget_threshold_on_any_day():
    budget = Decimal(seed.BUDGET["monthly_usd"])
    (threshold,) = seed.BUDGET["thresholds"]
    day = date(2026, 1, 1)
    while day.year == 2026:
        rows = seed.usage_plan(day, "demo")
        month = sum(r["cost_usd"] for r in rows if r["date"].month == day.month)
        assert threshold <= month / budget * 100 < 100, day
        assert seed.usage_plan(day, "demo") == rows  # same rows every time (idempotent seed)
        day += timedelta(days=1)


def test_open_budget_alert_is_found():
    alert = {"kind": "budget_threshold", "acked_at": None}
    assert seed.open_budget_alert([alert])
    assert not seed.open_budget_alert([{**alert, "acked_at": "2026-12-06T08:00:00Z"}])
    assert not seed.open_budget_alert([{**alert, "kind": "service_down"}])


# --- mkt24: English cut (MKT_LOCALE=en), payment in dollars in both languages ---

TURKISH_LETTERS = re.compile("[çğıİöşüÇĞÖŞÜ]")


def _all_rules():
    """Both scenario files, Turkish first, as the fake loads them (first match wins)."""
    fakes = REPO / "backend/tests/fakes"
    files = [fakes / "mkt_tr.json", fakes / "mkt_en.json"]
    return [r for f in files for r in json.loads(f.read_text(encoding="utf-8"))["rules"]]


def _first_rule(question: str):
    folded = seed.fold(question)
    return next((r for r in _all_rules() if all(k in folded for k in r["keys"])), None)


def test_locale_comes_from_the_environment():
    assert seed.locale_from_env({}) == "tr"
    assert seed.locale_from_env({"MKT_LOCALE": "en"}) == "en"
    try:
        seed.locale_from_env({"MKT_LOCALE": "de"})
    except seed.SeedError as exc:
        assert "MKT_LOCALE" in str(exc)
    else:
        raise AssertionError("an unknown locale must fail")


def test_turkish_content_is_the_module_default():
    tr = seed.content("tr")
    assert tr["AGENTS"] == seed.AGENTS and tr["RUNS"] == seed.RUNS and tr["MCP"] == seed.MCP
    assert tr["PAYMENT_QUESTION"] == seed.PAYMENT_QUESTION and tr["PROJECT"] == seed.PROJECT


def test_locales_keep_the_same_keys_and_shape():
    tr, en = seed.content("tr"), seed.content("en")
    assert [a["key"] for a in en["AGENTS"]] == [a["key"] for a in tr["AGENTS"]]
    assert [kb["key"] for kb in en["KBS"]] == [kb["key"] for kb in tr["KBS"]]
    for kb_en, kb_tr in zip(en["KBS"], tr["KBS"], strict=True):
        assert kb_en["chunk_size"] == kb_tr["chunk_size"]
        # The English copy of the cited document, with the Turkish one's source date.
        assert {d for _, d in kb_en["files"]} <= {d for _, d in kb_tr["files"]}
        assert all(name.startswith("en/") for name, _ in kb_en["files"])
    assert [m["key"] for m in en["MODELS"]] == [m["key"] for m in tr["MODELS"]]
    assert en["PROJECT"]["key"] == tr["PROJECT"]["key"]
    strip = ("agent", "as", "channel", "status")
    assert [{k: r[k] for k in strip} for r in en["RUNS"]] == [
        {k: r[k] for k in strip} for r in tr["RUNS"]
    ]


def test_english_screens_show_english_text():
    en = seed.content("en")
    shown = [
        en["PROJECT"]["name"],
        en["PROJECT"]["description"],
        en["MCP"]["name"],
        en["MCP"]["key"],
        en["SUITE"]["name"],
        en["BUDGET"]["label"],
        en["PROVIDER"]["label"],
        en["PAYMENT_QUESTION"],
        *(kb["name"] for kb in en["KBS"]),
        *(m["display_name"] for m in en["MODELS"]),
        *(a[f] for a in en["AGENTS"] for f in ("name", "description")),
        *(a["definition"]["system_prompt"] for a in en["AGENTS"]),
        *(r["input"] for r in en["RUNS"]),
    ]
    for text in shown:
        assert not TURKISH_LETTERS.search(text), text
    spec = (HERE / en["MCP"]["spec"]).read_text(encoding="utf-8")
    assert not TURKISH_LETTERS.search(spec)


def test_each_locale_holds_together_with_the_fake():
    for locale in seed.LOCALES:
        c = seed.content(locale)
        spec = yaml.safe_load((HERE / c["MCP"]["spec"]).read_text(encoding="utf-8"))
        ops = {op["operationId"] for item in spec["paths"].values() for op in item.values()}
        assert set(c["MCP"]["actions"]) == ops, locale
        finance = next(a for a in c["AGENTS"] if a["key"] == "finans-asistani")
        assert finance["definition"]["tools"][0]["tool_key"] == c["MCP"]["key"]
        assert finance["definition"]["approval"]["actions"] == [f"{c['MCP']['key']}.createPayment"]
        for run in c["RUNS"]:
            rule = _first_rule(run["input"])
            assert (rule is not None) == (run["status"] == "completed"), (locale, run["input"])
            assert rule is None or "tool" not in rule
        payment = _first_rule(c["PAYMENT_QUESTION"])
        assert payment is not None and payment["tool"] == "createPayment", locale
        props = spec["paths"]["/payments"]["post"]["requestBody"]["content"]["application/json"]
        assert set(payment["arguments"]["body"]) <= set(props["schema"]["properties"]), locale


def test_payment_is_in_dollars_in_both_languages():
    for locale in seed.LOCALES:
        question = seed.content(locale)["PAYMENT_QUESTION"]
        assert "$" in question and "€" not in question and "EUR" not in question, question
        rule = _first_rule(question)
        assert "USD" in rule["arguments"]["body"].values()
        assert "$" in rule["after_tool"] and "€" not in rule["after_tool"]
    for rule in _all_rules():
        assert "€" not in json.dumps(rule, ensure_ascii=False), rule["id"]


def test_english_documents_are_fictional_english_and_found():
    # An English question must find its English document, or the agent answers its
    # unknown_reply without a model call and the seeded runs never reach fake-llm.
    chunking = _chunking()
    en = seed.content("en")
    for kb in en["KBS"]:
        for name, _date in kb["files"]:
            text = (HERE / "belgeler" / name).read_text(encoding="utf-8")
            assert "Fictional sample document" in text, name
            assert not TURKISH_LETTERS.search(text) and "€" not in text, name
            settings = chunking.ChunkSettings.from_kb(kb["chunk_size"])
            chunks = chunking.chunk_markdown(text, breadcrumb=kb["name"], settings=settings)
            assert all(chunking.approx_tokens(c.body) >= 20 for c in chunks), name
    hr = (HERE / "belgeler/en/hr-leave-policy.md").read_text(encoding="utf-8")
    assert "14 working days" in hr and "20 working days" in hr
    contract = (HERE / "belgeler/en/supplier-agreement.md").read_text(encoding="utf-8")
    assert "60 days' written notice" in contract and "contract" in contract


def test_no_euro_left_in_the_documents():
    for path in sorted((HERE / "belgeler").rglob("*.md")):
        assert "€" not in path.read_text(encoding="utf-8"), path.name


def test_document_names_are_not_taken_for_secrets():
    # Kapı 0 refuses an upload whose name the API-token rule matches (`name_secret`, BUG-246);
    # `leave-and-remote-work-policy.md` was one (mkt24 note), so every seeded name is checked.
    sys.path.insert(0, str(REPO / "backend"))
    try:
        from ffcore.guardrails.rules import find_api_tokens
    finally:
        sys.path.pop(0)
    for locale in seed.LOCALES:
        for kb in seed.content(locale)["KBS"]:
            for name, _date in kb["files"]:
                assert not find_api_tokens(Path(name).name), name


def test_english_questions_land_on_their_rule_with_their_sources():
    # The model sees the question with the retrieved sources in the same user message, so the
    # English documents' own words must not pull a question onto another rule (mkt24: the
    # contract's "terminate" took the payment question to the termination answer).
    en = seed.content("en")
    kbs = {kb["key"]: kb for kb in en["KBS"]}

    def sources(agent_key: str) -> str:
        agent = next(a for a in en["AGENTS"] if a["key"] == agent_key)
        names = [n for k in agent["definition"]["knowledge"] for n, _ in kbs[k["kb_key"]]["files"]]
        return " ".join((HERE / "belgeler" / n).read_text(encoding="utf-8") for n in names)

    asked = [("finans-asistani", en["PAYMENT_QUESTION"], "en-payment")]
    wanted = {"en-annual-leave", "en-termination", None}
    ids = ["en-annual-leave", "en-termination", None]
    asked += [(r["agent"], r["input"], i) for r, i in zip(en["RUNS"], ids, strict=True)]
    assert {i for _, _, i in asked} - {"en-payment"} == wanted
    for agent_key, question, rule_id in asked:
        rule = _first_rule(f"{sources(agent_key)} {question}")
        assert (rule and rule["id"]) == rule_id, (question, rule and rule["id"])
