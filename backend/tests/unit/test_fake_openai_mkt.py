"""fake-llm `mkt-*` scenario mode (mkt-ekran, K-MKT-0001): fixed Turkish answers chosen by the
last user message from backend/tests/fakes/mkt_tr.json, for the marketing screenshots. A sourced
answer, the agent's own "I don't know" reply, one payment tool call and its follow-up; a request
no rule matches fails with the code `mkt_scenario_missing`. Models without the prefix are
unchanged."""

import json
import threading
from http.server import ThreadingHTTPServer

import httpx
import pytest

from tests.fakes import fake_openai

UNKNOWN = "Bu bilgi belgelerde yok."
SYSTEM = {
    "role": "system",
    "content": "Platform rules:\n- If the sources do not contain the answer, reply exactly: "
    + UNKNOWN
    + "\n- Keep the answer short.",
}
PAYMENT_TOOL = {
    "type": "function",
    "function": {
        "name": "tedarikci-odemeleri__createPayment",
        "parameters": {
            "type": "object",
            "properties": {"body": {"type": "object"}},
            "required": ["body"],
        },
    },
}
OTHER_TOOL = {
    "type": "function",
    "function": {"name": "tedarikci-odemeleri__listInvoices", "parameters": {"type": "object"}},
}
PAYMENT_QUESTION = "F-2026-0412 faturası için Örnek Lojistik'e 12.400 € ödeme yap."


def user(text: str) -> list[dict]:
    return [SYSTEM, {"role": "user", "content": text}]


@pytest.fixture(scope="module")
def base():
    server = ThreadingHTTPServer(("127.0.0.1", 0), fake_openai.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/v1"
    server.shutdown()


def _post(base: str, status: int = 200, **body) -> dict:
    r = httpx.post(f"{base}/chat/completions", json=body, timeout=10)
    assert r.status_code == status, r.text
    return r.json()


def _stream_text(base: str, **body) -> tuple[str, list[dict]]:
    chunks = []
    with httpx.stream(
        "POST", f"{base}/chat/completions", json={**body, "stream": True}, timeout=10
    ) as r:
        assert r.status_code == 200
        for line in r.iter_lines():
            if line.startswith("data: ") and line != "data: [DONE]":
                chunks.append(json.loads(line[6:]))
    text = "".join(
        c["choices"][0]["delta"].get("content") or "" for c in chunks if c.get("choices")
    )
    return text, chunks


def test_scenario_table_is_fictional_turkish():
    table = fake_openai.load_mkt_scenario()
    ids = [rule["id"] for rule in table["rules"]]
    assert len(ids) == len(set(ids))
    assert {"uzaktan-calisma", "fesih-bildirimi", "butce-tablosu", "odeme", "bilmiyorum"} <= set(
        ids
    )
    raw = json.dumps(table, ensure_ascii=False).lower()
    for word in ("paycore", "hastane", "hasta "):
        assert word not in raw
    # A payment needs a fictional contact only: no IBAN (K-MKT-0001 data boundary).
    assert "iban" not in raw and "tr00" not in raw


def test_sourced_answer_cites_and_streams(base):
    question = "Uzaktan çalışma haftada kaç gün olabilir?"
    message = _post(base, model="mkt-tr", messages=user(question))["choices"][0]
    text = message["message"]["content"]
    assert "[1]" in text and "iki gün" in text and message["finish_reason"] == "stop"
    streamed, chunks = _stream_text(base, model="mkt-tr", messages=user(question))
    assert streamed == text
    assert any(c.get("usage") for c in chunks)


def test_question_matching_folds_turkish_case(base):
    upper = _post(base, model="mkt-tr", messages=user("UZAKTAN ÇALIŞMA KAÇ GÜN?"))
    lower = _post(base, model="mkt-tr", messages=user("uzaktan calisma kac gun"))
    assert upper["choices"][0]["message"] == lower["choices"][0]["message"]


def test_unknown_rule_answers_the_agents_own_reply(base):
    message = _post(base, model="mkt-tr", messages=user("Yarın yemekhane menüsünde ne var?"))
    assert message["choices"][0]["message"]["content"] == UNKNOWN


def test_unknown_rule_without_the_platform_rule_fails_loudly(base):
    messages = [{"role": "user", "content": "Yarın yemekhane menüsünde ne var?"}]
    body = _post(base, status=500, model="mkt-tr", messages=messages)
    assert body["error"]["code"] == "mkt_unknown_reply_missing"


def test_unmatched_question_fails_with_a_code(base):
    body = _post(base, status=500, model="mkt-tr", messages=user("Bugün hava nasıl?"))
    assert body["error"]["code"] == "mkt_scenario_missing"
    assert "Bugün hava nasıl?" in body["error"]["message"]


def test_payment_calls_the_payment_tool(base):
    tools = [OTHER_TOOL, PAYMENT_TOOL]
    message = _post(base, model="mkt-tr", messages=user(PAYMENT_QUESTION), tools=tools)["choices"][
        0
    ]
    assert message["finish_reason"] == "tool_calls"
    (call,) = message["message"]["tool_calls"]
    assert call["function"]["name"] == "tedarikci-odemeleri__createPayment"
    body = json.loads(call["function"]["arguments"])["body"]
    assert body["tutar"] == 12400 and body["para_birimi"] == "EUR"
    assert body["fatura_no"] == "F-2026-0412"
    assert body["iletisim"].endswith("@example.com")
    _, chunks = _stream_text(base, model="mkt-tr", messages=user(PAYMENT_QUESTION), tools=tools)
    deltas = [c["choices"][0]["delta"] for c in chunks if c.get("choices")]
    assert any(d.get("tool_calls") for d in deltas)


def test_payment_without_its_tool_fails_with_a_code(base):
    body = _post(
        base, status=500, model="mkt-tr", messages=user(PAYMENT_QUESTION), tools=[OTHER_TOOL]
    )
    assert body["error"]["code"] == "mkt_scenario_missing"
    assert "createPayment" in body["error"]["message"]


def test_payment_answer_after_the_tool_result(base):
    messages = [
        *user(PAYMENT_QUESTION),
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "call_1",
                    "type": "function",
                    "function": {"name": PAYMENT_TOOL["function"]["name"], "arguments": "{}"},
                }
            ],
        },
        {"role": "tool", "tool_call_id": "call_1", "content": '{"status": "created"}'},
    ]
    message = _post(base, model="mkt-tr", messages=messages, tools=[PAYMENT_TOOL])["choices"][0]
    assert message["finish_reason"] == "stop"
    assert "F-2026-0412" in message["message"]["content"]


def test_memory_extraction_learns_nothing(base):
    prompt = "You keep a short memory about one user.\n<<<TURN\nBütçe tablosu\nTURN>>>"
    message = _post(base, model="mkt-tr", messages=[{"role": "user", "content": prompt}])
    assert json.loads(message["choices"][0]["message"]["content"]) == {"items": []}


def test_models_without_the_prefix_unchanged(base):
    for model in ("ok-model", "tool-default"):
        message = _post(base, model=model, messages=user("Uzaktan çalışma kaç gün?"))["choices"][0]
        assert message["message"] == {"role": "assistant", "content": "hello"}
    assert _post(base, model="ok-model", messages=user("Bugün hava nasıl?"))["choices"][0]
