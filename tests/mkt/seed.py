"""Fictional seed for the marketing screenshots (mkt-ekran, K-MKT-0001).

One project `demo` ("Örnek Holding") with fictional people, Turkish documents, three assistants,
a payment waiting for its approval, a memory item, an exam gate and two directory mappings.
Every name here is made up; nothing belongs to a real person, organisation or PayCore.

Only the product's public API (/api/v1) and its documented CLI, through the 13b seed's own
client (tests/e2e/scenarios/seed.py): a 409 means "already there" and the resource is looked up
by key. A second seed changes nothing and reports `created 0, uploaded 0, runs 0`.

Run in the tools container of the mkt stack, from the repository root (docs/onyuz.md):
    MKT_PASSWORD=... python -m tests.mkt.seed      (make seed-mkt)
MKT_PASSWORD (every seeded account, the superadmin included) comes from the shell, never a file.
The stack needs fake-llm (`test` profile), FAKE_EMBED=1, the NER weights (memory) and
`erp.ornek.local` in ALLOWED_INTERNAL_HOSTS (the payments server's address).
"""

import copy
import os
import sys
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
MODEL = {"key": "genel-sohbet", "display_name": "Genel sohbet modeli", "model_id": "mkt-tr"}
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
            "model": MODEL["key"],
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
PAYMENT_QUESTION = "F-2026-0412 faturası için Örnek Lojistik A.Ş.'ye 12.400 € ödeme yap."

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


def seed_model(admin: Client, pid: str) -> None:
    provider = admin.create(
        "/providers",
        {
            **PROVIDER,
            "driver": "openai_compatible",
            "domains": ["model"],
            "config": {"base_url": FAKE_LLM_BASE, "api_key": "dummy-not-secret-e2e"},
            "project_ids": [pid],
        },
        lambda: admin.find("/providers", PROVIDER["key"]),
    )
    ensure(
        admin,
        f"/projects/{pid}/models",
        {
            **MODEL,
            "provider_id": provider["id"],
            "category": "llm",
            "upstream_api": "chat",
            "capabilities": {"tool_calls": True},
        },
    )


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


def seed_knowledge(admin: Client, pid: str) -> None:
    base = f"/projects/{pid}/knowledge-bases"
    for kb in KBS:
        body = {"key": kb["key"], "name": kb["name"], "chunk_size": kb["chunk_size"]}
        admin.create(base, body, lambda k=kb["key"]: admin.find(base, k))
        seed_kb(admin, pid, kb["key"], [(DOCS / name, [], date) for name, date in kb["files"]])


def seed_payments_tool(admin: Client, pid: str) -> None:
    base = f"/projects/{pid}/mcp-servers"
    server = admin.create(
        base,
        {
            "key": MCP["key"],
            "name": MCP["name"],
            "source_kind": "openapi",
            "upstream_base_url": UPSTREAM,
            "upstream_auth": {"type": "none"},
            "spec": (HERE / "odeme-openapi.yaml").read_text(encoding="utf-8"),
        },
        lambda: admin.find(base, MCP["key"]),
    )
    if server["status"] != "active":
        admin.call(
            "PATCH",
            f"{base}/{server['id']}",
            json={"exposed_operations": list(MCP["actions"]), "status": "active"},
        )
    tools = f"/projects/{pid}/tools"
    r = admin.call("POST", f"{base}/{server['id']}/tools", ok=(200, 201, 409))
    if r.status_code == 409:
        tool = admin.find(tools, MCP["key"])
        if tool is None:
            raise SeedError(f"{base}/{server['id']}/tools: 409 but no tool {MCP['key']}")
    else:
        admin.created += 1
        tool = r.json()
    tool = admin.call("POST", f"{tools}/{tool['id']}/discover").json()
    if tool["status"] != "discovered":
        raise SeedError(f"discover {MCP['key']}: {tool['status']} {tool.get('last_error_code')}")
    for action, needs_approval in MCP["actions"].items():
        admin.call(
            "PATCH",
            f"{tools}/{tool['id']}/actions/{action}",
            json={"enabled": True, "needs_approval": needs_approval},
        )


def seed_agents(admin: Client, pid: str) -> dict[str, str]:
    base = f"/projects/{pid}/agents"
    ids = {}
    for spec in AGENTS:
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


def seed_exam_gate(admin: Client, pid: str, agent_ids: dict[str, str]) -> None:
    """A suite that gates the draft assistant, with no exam yet: its publish is refused."""
    base = f"/projects/{pid}/eval-suites"
    admin.create(
        base,
        {
            "key": SUITE["key"],
            "name": SUITE["name"],
            "agent_id": agent_ids[SUITE["agent_key"]],
            "scorers": [{"name": "contains"}],
            "pass_threshold": 0.8,
        },
        lambda: admin.find(base, SUITE["key"], items="items"),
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


def seed_waiting_payment(admin: Client, asker: Client, pid: str) -> int:
    """The finance assistant's payment run, stopped for an analyst's approval; one only."""
    approvals = f"/projects/{pid}/approvals"
    if pending_payment(admin.call("GET", approvals, params={"status": "pending"}).json()["data"]):
        return 0
    r = asker.http.post(
        f"/projects/{pid}/agents/finans-asistani/runs",
        json={"input": PAYMENT_QUESTION, "variables": {}, "channel": "chat"},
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


def main() -> int:
    password = env("MKT_PASSWORD")
    admin = ensure_superadmin(password)
    seed_prompts()
    pid = admin.create("/projects", PROJECT, lambda: admin.find("/projects", PROJECT["key"]))["id"]
    seed_people(admin, pid, password)
    asker = Client(ASKER, password)
    seed_model(admin, pid)
    seed_guardrails(admin, pid)
    seed_knowledge(admin, pid)
    seed_payments_tool(admin, pid)
    agent_ids = seed_agents(admin, pid)
    seed_exam_gate(admin, pid, agent_ids)
    seed_mappings(admin, pid)
    seed_memory(admin, asker, pid, agent_ids)
    runs = seed_waiting_payment(admin, asker, pid)
    print(
        f"seeded mkt: project {PROJECT['key']}; created {admin.created + asker.created}, "
        f"uploaded {admin.uploads}, runs {runs}"
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SeedError as exc:
        print(f"seed failed: {exc}", file=sys.stderr)
        sys.exit(1)
