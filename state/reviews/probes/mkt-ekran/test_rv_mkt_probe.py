"""Reviewer probe mkt-ekran r1 (not on the branch); copied into backend/tests/unit/.

P1 the fake's two hooks into product prompts are pinned by the branch tests with literals only:
   does the real `backend/prompts/memory_extract.md` start a message the fake recognises, and
   does the real `platform_rules.md`, compiled with the seed's unknown_reply, give back exactly
   that reply (no trailing text from the rule line)?
P2 every question the screenshot run and the seed ask (screens.spec.ts CHAT_QUESTIONS, seed.py
   PAYMENT_QUESTION) lands on the intended rule, in rule order (first match wins).
P3 non-mkt models: a sample of prefixes answers as before (hello / empty / tool) for a request
   that would match an mkt rule.
"""

import json
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import httpx
import pytest

from tests.fakes import fake_openai

PROMPTS = Path(__file__).resolve().parents[2] / "prompts"
UNKNOWN = "Bu bilgi belgelerde yok."
QUESTIONS = {
    "Uzaktan çalışma haftada kaç gün olabilir?": "uzaktan-calisma",
    "Yarın yemekhane menüsünde ne var?": "bilmiyorum",
    "Birim bütçelerini tablo yap.": "butce-tablosu",
    "F-2026-0412 faturası için Örnek Lojistik A.Ş.'ye 12.400 € ödeme yap.": "odeme",
}


@pytest.fixture(scope="module")
def base():
    server = ThreadingHTTPServer(("127.0.0.1", 0), fake_openai.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/v1"
    server.shutdown()


def test_rv_p1_real_prompts(base):
    memory = (PROMPTS / "memory_extract.md").read_text(encoding="utf-8")
    rules = (PROMPTS / "platform_rules.md").read_text(encoding="utf-8")
    compiled = rules.replace("{{unknown_reply}}", UNKNOWN)
    print(f"RV P1 memory prompt has marker: {fake_openai.MEMORY_PROMPT in memory}")
    found = fake_openai._UNKNOWN_RULE.search(compiled)
    print(f"RV P1 unknown rule from real platform_rules: {found.group(1).strip() if found else None!r}")
    r = httpx.post(
        f"{base}/chat/completions",
        json={
            "model": "mkt-tr",
            "messages": [
                {"role": "system", "content": compiled},
                {"role": "user", "content": "Yarın yemekhane menüsünde ne var?"},
            ],
        },
        timeout=10,
    )
    print(f"RV P1 fake answer with real rules: {r.status_code} {r.json()['choices'][0]['message']['content']!r}")
    m = httpx.post(
        f"{base}/chat/completions",
        json={"model": "mkt-tr", "messages": [{"role": "user", "content": memory + "\nBütçe"}]},
        timeout=10,
    )
    print(f"RV P1 fake answer to real memory prompt: {m.status_code} {m.text[:120]}")
    assert fake_openai.MEMORY_PROMPT in memory
    assert found and found.group(1).strip() == UNKNOWN


def test_rv_p2_questions_land_on_their_rule():
    rules = fake_openai.load_mkt_scenario()["rules"]
    seen = {}
    for question, wanted in QUESTIONS.items():
        folded = fake_openai._fold(question)
        rule = next((r for r in rules if all(k in folded for k in r["keys"])), None)
        seen[question] = rule["id"] if rule else None
    print(f"RV P2 {json.dumps(seen, ensure_ascii=False)}")
    assert seen == QUESTIONS


def test_rv_p3_other_prefixes_unchanged(base):
    out = {}
    for model in ("ok-model", "empty-x", "slow-x", "gpt-4o", "tool-x"):
        r = httpx.post(
            f"{base}/chat/completions",
            json={"model": model, "messages": [{"role": "user", "content": "Uzaktan çalışma kaç gün?"}]},
            timeout=30,
        )
        out[model] = (r.status_code, r.json()["choices"][0]["message"].get("content"))
    print(f"RV P3 {out}")
    assert out["ok-model"] == (200, "hello") and out["gpt-4o"] == (200, "hello")
