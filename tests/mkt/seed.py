"""Fictional seed for the marketing screenshots (mkt-ekran, K-MKT-0001).

One project `demo` ("Örnek Holding") with fictional people, Turkish documents, three assistants,
a payment waiting for its approval, a memory item, an exam gate and two directory mappings; for
the video's Overview, Usage and Alerts screens (mkt23) two priced models, runs on all three
assistants (completed, waiting for approval, failed), eight days of usage and a monthly budget
whose alert is open.
MKT_LOCALE=en (mkt24) seeds the English cut instead: the same keys, documents and numbers, with
English names, questions and payments API on the screens the English video shows (Overview,
Usage, the agent wizard's Tools tab). One language per stack: a fresh stack for each.
Every name here is made up; nothing belongs to a real person, organisation or PayCore.

Only the product's public API (/api/v1) and its documented CLI, through the 13b seed's own
client (tests/e2e/scenarios/seed.py): a 409 means "already there" and the resource is looked up
by key. One exception: the past days of usage go straight into `usage_daily` (see seed_usage).
A second seed changes nothing and reports `created 0, uploaded 0, runs 0`.

Run in the tools container of the mkt stack, from the repository root (docs/onyuz.md):
    MKT_PASSWORD=... [MKT_LOCALE=en] python -m tests.mkt.seed      (make seed-mkt)
MKT_PASSWORD (every seeded account, the superadmin included) comes from the shell, never a file.
The stack needs fake-llm (`test` profile), FAKE_EMBED=1, the NER weights (memory) and
`erp.ornek.local` in ALLOWED_INTERNAL_HOSTS (the payments server's address).
"""

import copy
import os
import sys
import time
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from tests.e2e.scenarios.seed import (
    Client,
    LoginRefused,
    SeedError,
    cli,
    seed_kb,
    seed_prompts,
)

HERE = Path(__file__).resolve().parent
DOCS = HERE / "belgeler"
FAKE_LLM_BASE = "http://fake-llm:9999/v1"
# The e2e container of the screenshot run serves the payments upstream under this name, its
# container name (`run --name erp.ornek.local`, frontend/tests/mkt, like 10c-3's fake Superset);
# a fictional ERP address because the monitoring screen shows it. Creation only checks it.
UPSTREAM = "http://erp.ornek.local/api"

PROJECT = {
    "key": "demo",
    "name": "Örnek Holding",
    "description": "Kurgusal demo şirketi: İK, finans ve satın alma asistanları.",
}
ADMIN = {"email": "yonetici@example.com", "full_name": "Demo Yönetici"}
USERS = [
    {
        "email": "deniz.ornek@example.com",
        "full_name": "Deniz Örnek",
        "role": "analyst",
        "access": "edit",
    },
    {"email": "ece.kurgu@example.com", "full_name": "Ece Kurgu", "role": "admin", "access": "edit"},
    {
        "email": "selin.taslak@example.com",
        "full_name": "Selin Taslak",
        "role": "analyst",
        "access": "read",
    },
    {
        "email": "mert.deneme@example.com",
        "full_name": "Mert Deneme",
        "role": "user",
        "access": "read",
    },
]
# The member who asks in the chat, owns the memory item and started the waiting payment.
ASKER = USERS[0]["email"]
PROVIDER = {"key": "kurum-ici-model", "label": "Kurum içi model sunucusu"}
# Virtual prices (USD per 1M tokens), entered by hand as an airgap installation does; made up.
# High enough that a day stays under 10M tokens: the chart's axis labels fit (no 9 digits).
MODEL = {
    "key": "genel-sohbet",
    "display_name": "Genel sohbet modeli",
    "model_id": "mkt-tr",
    "pricing": {"input_per_1m": "6.00", "output_per_1m": "24.00"},
}
FAST_MODEL = {
    "key": "hizli-ozet",
    "display_name": "Hızlı özet modeli",
    "model_id": "mkt-ozet",
    "pricing": {"input_per_1m": "1.20", "output_per_1m": "4.80"},
}
MODELS = [MODEL, FAST_MODEL]
# files: (name, source date). The date is the document's own and shows on its chat card.
# `chunk_size` is the KB's chunking setting (lower token target): 100 makes each numbered
# section of the short HR documents its own chunk, so a card's path names the cited section
# (`… › 3. Uzaktan çalışma`, K-MKT-0009; measured with the product's chunker, unit test).
KBS = [
    {
        "key": "ik-politikalari",
        "name": "İK politikaları",
        "chunk_size": 100,
        "files": [
            ("izin-ve-uzaktan-calisma-politikasi.md", "2026-01-01"),
            ("yan-haklar-yonergesi.md", "2026-03-01"),
            ("seyahat-ve-harcama-yonergesi.md", "2026-02-01"),
        ],
    },
    {
        "key": "tedarikci-sozlesmeleri",
        "name": "Tedarikçi sözleşmeleri",
        "chunk_size": 400,
        "files": [("tedarikci-hizmet-sozlesmesi.md", "2026-01-15")],
    },
]
# action -> needs approval
MCP = {
    "key": "tedarikci-odemeleri",
    "name": "Tedarikçi ödemeleri",
    "actions": {"listInvoices": False, "createPayment": True},
    "spec": "odeme-openapi.yaml",
}
UNKNOWN_REPLY = "Bu bilgi belgelerde yok."
AGENTS = [
    {
        "key": "ik-asistani",
        "name": "İK asistanı",
        "description": "İzin, uzaktan çalışma ve yan haklar sorularını İK politikalarından, "
        "kaynak göstererek cevaplar.",
        "publish": True,
        "definition": {
            "model": MODEL["key"],
            "system_prompt": "Sen Örnek Holding'in İK asistanısın. Yalnızca İK politikalarına "
            "dayanarak, kaynak göstererek cevap ver.",
            # One passage: the card list shows the cited source only (K-MKT-0009).
            "knowledge": [{"kb_key": "ik-politikalari", "mode": "always", "top_k": 1}],
            "answer_rules": {"unknown_reply": UNKNOWN_REPLY},
        },
    },
    {
        "key": "finans-asistani",
        "name": "Finans asistanı",
        "description": "Tedarikçi sözleşmelerini cevaplar, ödeme talimatı hazırlar; her ödeme "
        "bir analistin onayını bekler.",
        "publish": True,
        "definition": {
            "model": MODEL["key"],
            "system_prompt": "Sen Örnek Holding'in finans asistanısın. Sözleşmelere dayanarak "
            "cevap ver; ödeme talimatını yalnızca araçla hazırla.",
            "knowledge": [{"kb_key": "tedarikci-sozlesmeleri", "mode": "always", "top_k": 5}],
            "tools": [{"tool_key": MCP["key"], "actions": list(MCP["actions"])}],
            "approval": {"actions": [f"{MCP['key']}.createPayment"], "assign_to": "analyst"},
            "answer_rules": {"unknown_reply": UNKNOWN_REPLY},
        },
    },
    {
        "key": "satin-alma-asistani",
        "name": "Satın alma asistanı",
        "description": "Satın alma talebini sözleşme koşullarıyla karşılaştırır. Kabul "
        "sınavından geçmeden yayınlanmaz.",
        "publish": False,
        "definition": {
            "model": FAST_MODEL["key"],
            "system_prompt": "Sen Örnek Holding'in satın alma asistanısın.",
            "knowledge": [{"kb_key": "tedarikci-sozlesmeleri", "mode": "always", "top_k": 5}],
            "answer_rules": {"unknown_reply": UNKNOWN_REPLY},
        },
    },
]
SUITE = {
    "key": "satin-alma-kabul",
    "name": "Satın alma asistanı kabul sınavı",
    "agent_key": "satin-alma-asistani",
}
MAPPINGS = [
    {
        "provider": "ldap",
        "external_group": "CN=Finans-Analistleri,OU=Gruplar,DC=ornek,DC=local",
        "role": "analyst",
        "access": "read",
    },
    {"provider": "oidc", "external_group": "ik-calisanlari", "role": "user", "access": "read"},
]
MEMORY_TEXT = "Tabloları TL cinsinden isterim."
# Agents with memory turned off on their own settings row: the HR chat shows sources only,
# the finance chat shows the remembered preference (14-chat-used).
MEMORY_OFF_AGENTS = ["ik-asistani"]
PAYMENT_QUESTION = "F-2026-0412 faturası için Örnek Lojistik A.Ş.'ye 12.400 $ ödeme yap."
# The Overview's newest runs, next to the waiting payment. `completed`: a fake-llm rule answers
# it; `failed`: no rule matches, so fake-llm answers 500 mkt_scenario_missing and the run fails.
# The purchasing assistant is a draft (exam gate), so its run is the builder's test run.
RUNS = [
    {
        "agent": "ik-asistani",
        "as": "asker",
        "channel": "chat",
        "input": "Yıllık izin kaç iş günü?",
        "status": "completed",
    },
    {
        "agent": "finans-asistani",
        "as": "asker",
        "channel": "chat",
        "input": "Tedarikçi sözleşmesi fesih bildirimi kaç gün önceden yapılır?",
        "status": "completed",
    },
    {
        "agent": "satin-alma-asistani",
        "as": "admin",
        "channel": "test",
        "input": "Örnek Kırtasiye'den 40 koli A4 kâğıt alımı sözleşme koşullarına uygun mu?",
        "status": "failed",
    },
]
# The project's monthly USD budget (a `warn` quota: nothing is refused) and the UI alert rule
# that fires at 80 %; the seeded usage puts the month at about 86 % (usage_plan).
BUDGET = {"label": "Aylık model bütçesi", "monthly_usd": "250", "thresholds": [80]}
USAGE_DAYS = 8
# Day weights, oldest first, and the fast model's share of a day's spend: a lived-in curve.
USAGE_WEIGHTS = (0.8, 1.1, 0.9, 1.3, 1.0, 0.6, 1.2, 1.1)
USAGE_FAST_SHARE = Decimal("0.3")
USAGE_MONTH_SHARE = Decimal("0.86")
TOKENS_PER_REQUEST = 2400
CENT_MICRO = Decimal("0.00000001")  # usage_daily.cost_usd is Numeric(18, 8)

LOCALES = ("tr", "en")
# mkt24: the English cut's text, laid over the Turkish values above by content("en"). Keys,
# prices and run states stay; the memory item stays Turkish (no English shot shows it). Each KB
# gets the English copy of the document its runs cite (belgeler/en): an English question finds
# nothing in a Turkish document, and a documents-only agent then answers its unknown_reply
# without a model call, so no run would reach fake-llm (the purchasing run would not fail).
# The MCP key is on the wizard's Tools tab, so it is English too.
EN = {
    "PROJECT": {
        "name": "Example Holding",
        "description": "Fictional demo company: HR, finance and purchasing assistants.",
    },
    "PROVIDER": {"label": "In-house model server"},
    "MODELS": {"genel-sohbet": "General chat model", "hizli-ozet": "Fast summary model"},
    "KBS": {"ik-politikalari": "HR policies", "tedarikci-sozlesmeleri": "Supplier contracts"},
    "KB_FILES": {
        "ik-politikalari": [("en/hr-leave-policy.md", "2026-01-01")],
        "tedarikci-sozlesmeleri": [("en/supplier-agreement.md", "2026-01-15")],
    },
    "MCP": {
        "key": "supplier-payments",
        "name": "Supplier payments",
        "spec": "odeme-openapi-en.yaml",
    },
    "UNKNOWN_REPLY": "This information is not in the documents.",
    "AGENTS": {
        "ik-asistani": {
            "name": "HR assistant",
            "description": "Answers leave, remote work and benefits questions from the HR "
            "policies, citing its sources.",
            "system_prompt": "You are the HR assistant of Example Holding. Answer only from the "
            "HR policies and cite your sources.",
        },
        "finans-asistani": {
            "name": "Finance assistant",
            "description": "Answers questions on supplier contracts and prepares payment orders; "
            "every payment waits for an analyst's approval.",
            "system_prompt": "You are the finance assistant of Example Holding. Answer from the "
            "contracts; prepare payment orders only with the tool.",
        },
        "satin-alma-asistani": {
            "name": "Purchasing assistant",
            "description": "Compares a purchase request with the contract terms. Not published "
            "until it passes its acceptance exam.",
            "system_prompt": "You are the purchasing assistant of Example Holding.",
        },
    },
    "SUITE": {"name": "Purchasing assistant acceptance exam"},
    "BUDGET": {"label": "Monthly model budget"},
    "PAYMENT_QUESTION": "Pay $12,400 to Example Logistics Inc. for invoice F-2026-0412.",
    # RUNS' inputs, in RUNS' order: the same agents, channels and expected states.
    "RUNS": [
        "How many working days of annual leave do I get?",
        "How many days' notice is needed to terminate the supplier contract?",
        "Does buying 40 boxes of A4 paper from Example Stationery meet the contract terms?",
    ],
}


def locale_from_env(environ=os.environ) -> str:
    locale = environ.get("MKT_LOCALE") or "tr"
    if locale not in LOCALES:
        raise SeedError(f"MKT_LOCALE={locale!r}: one of {', '.join(LOCALES)}")
    return locale


def content(locale: str) -> dict:
    """What the seed writes in `locale`: the Turkish module values, or EN laid over them."""
    c = copy.deepcopy(
        {
            "PROJECT": PROJECT,
            "PROVIDER": PROVIDER,
            "MODELS": MODELS,
            "KBS": KBS,
            "MCP": MCP,
            "AGENTS": AGENTS,
            "SUITE": SUITE,
            "BUDGET": BUDGET,
            "PAYMENT_QUESTION": PAYMENT_QUESTION,
            "RUNS": RUNS,
        }
    )
    if locale == "tr":
        return c
    if locale != "en":
        raise SeedError(f"no seed content for locale {locale!r}")
    for key in ("PROJECT", "PROVIDER", "MCP", "SUITE", "BUDGET"):
        c[key].update(EN[key])
    for model in c["MODELS"]:
        model["display_name"] = EN["MODELS"][model["key"]]
    for kb in c["KBS"]:
        kb["name"] = EN["KBS"][kb["key"]]
        kb["files"] = EN["KB_FILES"][kb["key"]]
    for agent in c["AGENTS"]:
        text = EN["AGENTS"][agent["key"]]
        agent["name"], agent["description"] = text["name"], text["description"]
        definition = agent["definition"]
        definition["system_prompt"] = text["system_prompt"]
        definition["answer_rules"]["unknown_reply"] = EN["UNKNOWN_REPLY"]
        for tool in definition.get("tools", []):
            tool["tool_key"] = c["MCP"]["key"]
        if "approval" in definition:
            definition["approval"]["actions"] = [f"{c['MCP']['key']}.createPayment"]
    c["PAYMENT_QUESTION"] = EN["PAYMENT_QUESTION"]
    for run, text in zip(c["RUNS"], EN["RUNS"], strict=True):
        run["input"] = text
    return c


_FOLD = str.maketrans("ıçğöşü", "icgosu")


def fold(text: str) -> str:
    """The fake's question folding (backend/tests/fakes/fake_openai.py `_fold`)."""
    return text.replace("İ", "i").replace("I", "ı").lower().translate(_FOLD)


def pending_payment(approvals: list[dict]) -> bool:
    return any(
        a["status"] == "pending" and a["action"].endswith("__createPayment") for a in approvals
    )


def agent_memory_off(settings: dict) -> bool:
    """The agent's own settings row already turns memory off (not inherited from the project)."""
    return settings["source"] == "agent" and not settings["enabled"]


def known_memory(items: list[dict], text: str) -> bool:
    return any(item["text"] == text for item in items)


def quota_price(pricing: dict, input_tokens: int, output_tokens: int) -> Decimal:
    """The product's price of a call (services/quota.py `price`): USD per 1M tokens."""
    rates = Decimal(str(pricing["input_per_1m"])), Decimal(str(pricing["output_per_1m"]))
    return (rates[0] * input_tokens + rates[1] * output_tokens) / 1_000_000


def pricing_differs(stored: dict, wanted: dict) -> bool:
    """Compared as numbers: the API may answer "0.6000" for "0.60"."""
    for key, value in wanted.items():
        if stored.get(key) is None or Decimal(str(stored[key])) != Decimal(str(value)):
            return True
    return False


def run_seen(runs: list[dict], text: str, status: str) -> bool:
    return any(r["input"] == text and r["status"] == status for r in runs)


def open_budget_alert(alerts: list[dict]) -> bool:
    return any(a["kind"] == "budget_threshold" and a["acked_at"] is None for a in alerts)


def usage_plan(today: date, project_key: str) -> list[dict]:
    """USAGE_DAYS of usage ending today, one row per day and model, priced with the models'
    own prices. Scaled so that this month's days add up to USAGE_MONTH_SHARE of the budget
    whatever the date, so the 80 % alert is open on the 1st as on the 28th. Same rows for the
    same day, so a second seed inserts nothing."""
    days = [today - timedelta(days=USAGE_DAYS - 1 - i) for i in range(USAGE_DAYS)]
    in_month = sum(
        Decimal(str(w))
        for d, w in zip(days, USAGE_WEIGHTS, strict=True)
        if (d.year, d.month) == (today.year, today.month)
    )
    scale = Decimal(BUDGET["monthly_usd"]) * USAGE_MONTH_SHARE / in_month
    rows = []
    for day, weight in zip(days, USAGE_WEIGHTS, strict=True):
        spend = Decimal(str(weight)) * scale
        for model, share in ((MODEL, 1 - USAGE_FAST_SHARE), (FAST_MODEL, USAGE_FAST_SHARE)):
            # output = input / 4: input tokens from the day's spend on this model.
            per_input = quota_price(model["pricing"], 4, 1) / 4
            input_tokens = int(spend * share / per_input)
            output_tokens = input_tokens // 4
            cost = quota_price(model["pricing"], input_tokens, output_tokens)
            rows.append(
                {
                    "date": day,
                    "model": f"{project_key}.{model['key']}",  # virtual model name (C1)
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                    "cost_usd": cost.quantize(CENT_MICRO),
                    "requests": max(1, input_tokens // TOKENS_PER_REQUEST),
                }
            )
    return rows


def merge_definition(draft: dict, changes: dict) -> dict:
    """The draft's definition (product defaults) with `changes`; nested dicts are merged."""
    merged = copy.deepcopy(draft)
    for key, value in changes.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = {**merged[key], **value}
        else:
            merged[key] = value
    return merged


def covers(stored, wanted) -> bool:
    """Whether `stored` already holds every value of `wanted` (the API may add defaults, such
    as `min_score: null` in a knowledge entry, which must not count as a change)."""
    if isinstance(wanted, dict):
        return isinstance(stored, dict) and all(
            k in stored and covers(stored[k], v) for k, v in wanted.items()
        )
    if isinstance(wanted, list):
        return (
            isinstance(stored, list)
            and len(stored) == len(wanted)
            and all(covers(s, w) for s, w in zip(stored, wanted, strict=True))
        )
    return stored == wanted


def env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise SeedError(f"{name} is not set (docs/onyuz.md 'Marketing screenshots')")
    return value


def ensure_superadmin(password: str) -> Client:
    """Signs in; only 401 `invalid_credentials` creates the superadmin with the CLI."""
    try:
        return Client(ADMIN["email"], password)
    except LoginRefused as exc:
        if (exc.status, exc.code) != (401, "invalid_credentials"):
            raise
    done = cli(
        "create-superadmin",
        "--email",
        ADMIN["email"],
        "--full-name",
        ADMIN["full_name"],
        "--password-stdin",
        stdin=password + "\n",
    )
    if done.returncode != 0:
        raise SeedError(f"create-superadmin: {done.stderr.strip() or done.stdout.strip()}")
    return Client(ADMIN["email"], password)


def ensure(client: Client, path: str, body: dict) -> None:
    """POST that is done when it answers 201 (counted) or 409 (already there)."""
    if client.call("POST", path, ok=(200, 201, 409), json=body).status_code != 409:
        client.created += 1


def seed_people(admin: Client, pid: str, password: str) -> None:
    me = admin.call("GET", "/auth/me").json()["user"]["id"]
    # A superadmin must be a member to run agents (run_needs_membership).
    ensure(admin, f"/projects/{pid}/members", {"user_id": me, "role": "admin", "access": "edit"})
    for user in USERS:
        row = admin.create(
            "/users",
            {"email": user["email"], "full_name": user["full_name"], "password": password},
            lambda e=user["email"]: admin.find("/users", e, field="email"),
        )
        body = {"user_id": row["id"], "role": user["role"], "access": user["access"]}
        ensure(admin, f"/projects/{pid}/members", body)


def seed_model(admin: Client, pid: str, c: dict) -> None:
    provider = admin.create(
        "/providers",
        {
            **c["PROVIDER"],
            "driver": "openai_compatible",
            "domains": ["model"],
            "config": {"base_url": FAKE_LLM_BASE, "api_key": "dummy-not-secret-e2e"},
            "project_ids": [pid],
        },
        lambda: admin.find("/providers", c["PROVIDER"]["key"]),
    )
    base = f"/projects/{pid}/models"
    for model in c["MODELS"]:
        body = {
            **model,
            "provider_id": provider["id"],
            "category": "llm",
            "upstream_api": "chat",
            "capabilities": {"tool_calls": True},
        }
        ensure(admin, base, body)
        # A stack seeded before mkt23 has the chat model without a price.
        stored = admin.find(base, model["key"])
        if stored is None:
            raise SeedError(f"{base}: no model {model['key']}")
        if pricing_differs(stored["pricing"] or {}, model["pricing"]):
            admin.call("PATCH", f"{base}/{stored['id']}", json={"pricing": model["pricing"]})
            admin.created += 1


def seed_guardrails(admin: Client, pid: str) -> None:
    """`default` policy in enforce mode with the built-in rules, so the payment's arguments are
    stored masked (the contact e-mail) before the run stops for its approval."""
    base = f"/projects/{pid}/guardrail-policies"
    current = admin.find(base, "default")
    if current is None:
        raise SeedError(f"{base}: no default policy")
    if not current["builtin"]:
        return
    body = {
        "key": "default",
        "name": "Varsayılan (uygula)",
        "mode": "enforce",
        "rules": current["rules"],
        **{k: current[k] for k in ("short_circuit", "on_error", "block_message")},
    }
    admin.call("POST", base, json=body)
    admin.created += 1


def seed_knowledge(admin: Client, pid: str, c: dict) -> None:
    base = f"/projects/{pid}/knowledge-bases"
    for kb in c["KBS"]:
        body = {"key": kb["key"], "name": kb["name"], "chunk_size": kb["chunk_size"]}
        admin.create(base, body, lambda k=kb["key"]: admin.find(base, k))
        seed_kb(admin, pid, kb["key"], [(DOCS / name, [], date) for name, date in kb["files"]])


def seed_payments_tool(admin: Client, pid: str, c: dict) -> None:
    mcp = c["MCP"]
    base = f"/projects/{pid}/mcp-servers"
    server = admin.create(
        base,
        {
            "key": mcp["key"],
            "name": mcp["name"],
            "source_kind": "openapi",
            "upstream_base_url": UPSTREAM,
            "upstream_auth": {"type": "none"},
            "spec": (HERE / mcp["spec"]).read_text(encoding="utf-8"),
        },
        lambda: admin.find(base, mcp["key"]),
    )
    if server["status"] != "active":
        admin.call(
            "PATCH",
            f"{base}/{server['id']}",
            json={"exposed_operations": list(mcp["actions"]), "status": "active"},
        )
    tools = f"/projects/{pid}/tools"
    r = admin.call("POST", f"{base}/{server['id']}/tools", ok=(200, 201, 409))
    if r.status_code == 409:
        tool = admin.find(tools, mcp["key"])
        if tool is None:
            raise SeedError(f"{base}/{server['id']}/tools: 409 but no tool {mcp['key']}")
    else:
        admin.created += 1
        tool = r.json()
    tool = admin.call("POST", f"{tools}/{tool['id']}/discover").json()
    if tool["status"] != "discovered":
        raise SeedError(f"discover {mcp['key']}: {tool['status']} {tool.get('last_error_code')}")
    for action, needs_approval in mcp["actions"].items():
        admin.call(
            "PATCH",
            f"{tools}/{tool['id']}/actions/{action}",
            json={"enabled": True, "needs_approval": needs_approval},
        )


def seed_agents(admin: Client, pid: str, c: dict) -> dict[str, str]:
    base = f"/projects/{pid}/agents"
    ids = {}
    for spec in c["AGENTS"]:
        agent = admin.create(
            base,
            {
                "key": spec["key"],
                "name": spec["name"],
                "description": spec["description"],
                "model": spec["definition"]["model"],
            },
            lambda k=spec["key"]: admin.find(base, k, items="items"),
        )
        ids[spec["key"]] = agent["id"]
        if agent["status"] == "published":
            continue  # idempotent: kept as it is
        versions = admin.call("GET", f"{base}/{agent['id']}/versions").json()["items"]
        draft = versions[0]
        if not covers(draft["definition"], spec["definition"]):
            wanted = merge_definition(draft["definition"], spec["definition"])
            admin.call(
                "PUT",
                f"{base}/{agent['id']}/versions/{draft['version']}",
                json={"definition": wanted},
            )
            admin.created += 1
        if spec["publish"]:
            admin.call("POST", f"{base}/{agent['id']}/publish", json={"version": draft["version"]})
            admin.created += 1
    return ids


def seed_exam_gate(admin: Client, pid: str, agent_ids: dict[str, str], c: dict) -> None:
    """A suite that gates the draft assistant, with no exam yet: its publish is refused."""
    suite = c["SUITE"]
    base = f"/projects/{pid}/eval-suites"
    admin.create(
        base,
        {
            "key": suite["key"],
            "name": suite["name"],
            "agent_id": agent_ids[suite["agent_key"]],
            "scorers": [{"name": "contains"}],
            "pass_threshold": 0.8,
        },
        lambda: admin.find(base, suite["key"], items="items"),
    )


def seed_mappings(admin: Client, pid: str) -> None:
    for mapping in MAPPINGS:
        ensure(admin, f"/projects/{pid}/identity-mappings", mapping)


def seed_memory(admin: Client, asker: Client, pid: str, agent_ids: dict[str, str]) -> None:
    r = admin.call(
        "PUT",
        f"/projects/{pid}/memories/settings",
        ok=(200, 422),
        json={"enabled": True, "extraction_model": MODEL["key"]},
    )
    if r.status_code == 422:
        raise SeedError(f"memory settings: {r.text[:300]} (NER weights: docs/onyuz.md)")
    for key in MEMORY_OFF_AGENTS:
        path = f"/projects/{pid}/memories/settings"
        params = {"agent_id": agent_ids[key]}
        if not agent_memory_off(admin.call("GET", path, params=params).json()):
            body = {"enabled": False, "extraction_model": MODEL["key"]}
            admin.call("PUT", path, params=params, json=body)
            admin.created += 1
    items = asker.call("GET", f"/projects/{pid}/memories").json()["items"]
    if not known_memory(items, MEMORY_TEXT):
        asker.call("POST", f"/projects/{pid}/memories", json={"text": MEMORY_TEXT})
        asker.created += 1


def seed_waiting_payment(admin: Client, asker: Client, pid: str, question: str) -> int:
    """The finance assistant's payment run, stopped for an analyst's approval; one only."""
    approvals = f"/projects/{pid}/approvals"
    if pending_payment(admin.call("GET", approvals, params={"status": "pending"}).json()["data"]):
        return 0
    r = asker.http.post(
        f"/projects/{pid}/agents/finans-asistani/runs",
        json={"input": question, "variables": {}, "channel": "chat"},
        headers={"accept": "text/event-stream"},
        timeout=300,
    )
    if r.status_code != 200:
        raise SeedError(f"payment run: {r.status_code} {r.text[:300]}")
    if not pending_payment(
        admin.call("GET", approvals, params={"status": "pending"}).json()["data"]
    ):
        raise SeedError(f"payment run did not stop for its approval: {r.text[-400:]}")
    return 1


def seed_usage(admin: Client, pid: str) -> None:
    """Eight days of usage on both models, straight into `usage_daily`.

    Test-data decision of the coordinator (mkt23): the API records usage only as calls happen,
    today, so past days cannot be made through it; the Usage and Overview screens need a week.
    Rows carry no API key and no user (a call's own row has its user), so they never meet a
    real call's row; ON CONFLICT DO NOTHING keeps a second seed from changing them. Only the
    tools container runs this (DATABASE_URL of the stack)."""
    from sqlalchemy import create_engine, text

    engine = create_engine(env("DATABASE_URL"))
    insert = text(
        "INSERT INTO usage_daily (project_id, date, model, input_tokens, output_tokens, "
        "cost_usd, requests, unpriced_requests) VALUES (:project_id, :date, :model, "
        ":input_tokens, :output_tokens, :cost_usd, :requests, 0) ON CONFLICT DO NOTHING"
    )
    try:
        with engine.begin() as conn:
            for row in usage_plan(datetime.now(UTC).date(), PROJECT["key"]):
                admin.created += conn.execute(insert, {"project_id": pid, **row}).rowcount
    finally:
        engine.dispose()


def seed_budget(admin: Client, pid: str, budget: dict) -> None:
    """A `warn` project quota with the monthly budget and a UI rule at 80 %; the worker's
    once-a-minute evaluator then opens the alert from the seeded usage. Waits for it."""
    quotas = f"/projects/{pid}/quotas"
    if admin.find(quotas, budget["label"], field="label") is None:
        body = {
            "scope_type": "project",
            "label": budget["label"],
            "budget": {"monthly_usd": budget["monthly_usd"]},
            "action": "warn",
        }
        admin.call("POST", quotas, ok=(201,), json=body)
        admin.created += 1
    rules = f"/projects/{pid}/alert-rules"
    if admin.find(rules, "budget_threshold", field="kind") is None:
        body = {
            "kind": "budget_threshold",
            "channel": "ui",
            "params": {"thresholds": budget["thresholds"]},
        }
        admin.call("POST", rules, ok=(201,), json=body)
        admin.created += 1
    alerts = f"/projects/{pid}/alerts"
    deadline = time.monotonic() + 150  # the evaluator runs once a minute (arq cron)
    while not open_budget_alert(admin.call("GET", alerts).json()["data"]):
        if time.monotonic() > deadline:
            raise SeedError("no open budget_threshold alert after 150 s: is the worker up?")
        time.sleep(5)


def agent_runs(admin: Client, pid: str, agent_id: str) -> list[dict]:
    params = {"agent_id": agent_id, "limit": 200}
    return admin.call("GET", f"/projects/{pid}/runs", params=params).json()["items"]


def seed_runs(admin: Client, asker: Client, pid: str, agent_ids: dict[str, str], c: dict) -> int:
    """RUNS, each once: a run already there with its input and status is kept."""
    made = 0
    for spec in c["RUNS"]:
        found = agent_runs(admin, pid, agent_ids[spec["agent"]])
        if run_seen(found, spec["input"], spec["status"]):
            continue
        body = {"input": spec["input"], "variables": {}, "channel": spec["channel"]}
        if spec["channel"] == "test":
            versions = f"/projects/{pid}/agents/{agent_ids[spec['agent']]}/versions"
            body["version"] = admin.call("GET", versions).json()["items"][0]["version"]
        client = admin if spec["as"] == "admin" else asker
        r = client.http.post(
            f"/projects/{pid}/agents/{spec['agent']}/runs",
            json=body,
            headers={"accept": "text/event-stream"},
            timeout=300,
        )
        if r.status_code != 200:
            raise SeedError(f"run {spec['agent']}: {r.status_code} {r.text[:300]}")
        found = agent_runs(admin, pid, agent_ids[spec["agent"]])
        if not run_seen(found, spec["input"], spec["status"]):
            raise SeedError(f"run {spec['agent']} did not end {spec['status']}: {r.text[-400:]}")
        made += 1
    return made


def main() -> int:
    password = env("MKT_PASSWORD")
    locale = locale_from_env()
    c = content(locale)
    admin = ensure_superadmin(password)
    seed_prompts()
    project = c["PROJECT"]
    pid = admin.create("/projects", project, lambda: admin.find("/projects", project["key"]))["id"]
    seed_people(admin, pid, password)
    asker = Client(ASKER, password)
    seed_model(admin, pid, c)
    seed_usage(admin, pid)
    seed_guardrails(admin, pid)
    seed_knowledge(admin, pid, c)
    seed_payments_tool(admin, pid, c)
    agent_ids = seed_agents(admin, pid, c)
    seed_exam_gate(admin, pid, agent_ids, c)
    seed_mappings(admin, pid)
    seed_memory(admin, asker, pid, agent_ids)
    runs = seed_waiting_payment(admin, asker, pid, c["PAYMENT_QUESTION"])
    runs += seed_runs(admin, asker, pid, agent_ids, c)
    seed_budget(admin, pid, c["BUDGET"])
    print(
        f"seeded mkt ({locale}): project {project['key']}; "
        f"created {admin.created + asker.created}, uploaded {admin.uploads}, runs {runs}"
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SeedError as exc:
        print(f"seed failed: {exc}", file=sys.stderr)
        sys.exit(1)
