"""19 şart 4: the PayCore server health checklist, before the first `up` and before each
measurement window. The user runs it on the server against the `.env` they filled in:

    python3 scripts/m3_preflight.py --env-file /path/to/.env

It prints `OK <KEY>` or `FAIL <KEY> (<reason>)` and nothing else: no value, ever, not even a
masked one. Exit 1 if any check fails. The values are the M3 contract (plan/19): airgap, no egress,
the built-in egress PII guardrail on (never turned off for latency: an A/B decision instead),
test hooks off, retention dry-run and no audit DROP, Jira write gate closed, model weights
offline, and every secret present and not a placeholder (secrets are made on the server by the
user; this package ships none).
"""

from __future__ import annotations  # runs on the server's own Python 3.8+

import argparse
import ipaddress
import re
import sys
from pathlib import Path

# key -> (accepted values, reason when not), "" allowed only where listed. None: key may be
# absent (the compose default is the safe one).
EXPECTED: dict[str, tuple[set[str], bool]] = {
    "DEPLOY_PROFILE": ({"airgap"}, False),
    "OFFLINE": ({"true"}, False),
    "VECTOR_BACKEND": ({"qdrant"}, False),
    "INFERENCE_BACKEND": ({"ollama"}, False),
    "EGRESS_ALLOWLIST": ({""}, True),
    "GUARDRAIL_EGRESS_ENABLED": ({"true"}, False),
    # 08 tam 1b: must be set; true needs NER_MODEL/NER_REVISION and the weights on the server.
    "GUARDRAIL_EGRESS_NER": ({"true", "false"}, False),
    "FFCORE_TEST_HOOKS": ({"0"}, True),
    "RETENTION_DRY_RUN": ({"true"}, True),
    "RETENTION_AUDIT_DROP_ENABLED": ({"false"}, True),
    "JIRA_SUGGESTIONS_ENABLED": ({"false"}, True),
    "HF_HUB_OFFLINE": ({"1"}, False),
    "TRANSFORMERS_OFFLINE": ({"1"}, False),
}
PRESENT = ("OLLAMA_CONTEXT_LENGTH",)
SECRETS = (
    "SERVICE_TOKEN",
    "OBO_JWT_SECRET",
    "SECRET_KEY",
    "FERNET_KEY",
    "LITELLM_MASTER_KEY",
    "LITELLM_INTERNAL_KEY",
    "LITELLM_SALT_KEY",
    "POSTGRES_PASSWORD",
    "REDIS_PASSWORD",
    "AGENT_DEMO_DB_PASSWORD",
)
# On the PayCore server one .env serves both stacks: PayCore owns POSTGRES_*, so FFCore's database,
# Redis and LiteLLM secrets are FFCORE_* there, plus the Langfuse project keys FFCore uses in
# PayCore's Langfuse (paycoreLLM compose.ffcore.yml). The M3 flags compose.ffcore.yml fixes
# itself may be absent from that .env; present, they must still hold the M3 value.
STACK_RENAMES = {
    "paycore": {
        "POSTGRES_PASSWORD": "FFCORE_POSTGRES_PASSWORD",
        "REDIS_PASSWORD": "FFCORE_REDIS_PASSWORD",
        "LITELLM_MASTER_KEY": "FFCORE_LITELLM_MASTER_KEY",
        "LITELLM_INTERNAL_KEY": "FFCORE_LITELLM_INTERNAL_KEY",
        "LITELLM_SALT_KEY": "FFCORE_LITELLM_SALT_KEY",
    }
}
STACK_SECRETS = {"paycore": ("FFCORE_LANGFUSE_PUBLIC_KEY", "FFCORE_LANGFUSE_SECRET_KEY")}
STACK_FIXED = {
    "paycore": {
        "OFFLINE",
        "EGRESS_ALLOWLIST",
        "FFCORE_TEST_HOOKS",
        "RETENTION_DRY_RUN",
        "RETENTION_AUDIT_DROP_ENABLED",
        "TRANSFORMERS_OFFLINE",
    }
}
PLACEHOLDERS = ("change_me", "changeme", "dummy", "example", "placeholder", "secret", "xxx")


def read_env(path: Path) -> dict[str, str]:
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        name = re.sub(r"^export\s+", "", key.strip())
        values[name] = value.strip().strip("'\"")
    return values


# Hosts exempt from the OFFLINE and private-address egress checks (EgressPolicy.check_host): the
# M3 list is fixed (r1 MINOR-2). FFCore's .env.example list; on the PayCore server
# compose.ffcore.yml sets it itself. Absent means no exemption (safe); present, it must be the
# same set, never a wider one. FOLLOWUP-261: `--extra-internal-hosts` names exact host names the
# list may also hold (16-2 Atlassian Data Center); the output gives their count, never a name.
INTERNAL_HOSTS = {
    "ffcore": {"litellm", "langfuse-web", "mcp-search", "mcp-sql"},
    "paycore": {
        "litellm",
        "langfuse-web",
        "mcp-search",
        "mcp-sql",
        "ffcore-qdrant",
        "ollama",
    },
}


def _hosts(value: str) -> set[str]:
    return {h.strip() for h in value.split(",") if h.strip()}


# The compose services of the stack (deploy/docker-compose.yml; a test keeps them equal). An
# extra host never names one: the exemption would open the stack's own stores (postgres, redis)
# to any tool that takes a URL (R-022-5).
STACK_SERVICES = frozenset(
    {
        "agent-worker",
        "agent-worker-bg",
        "backend",
        "channel-listener",
        "e2e",
        "fake-llm",
        "fake-oidc",
        "frontend",
        "langfuse-clickhouse",
        "langfuse-minio",
        "langfuse-postgres",
        "langfuse-redis",
        "langfuse-web",
        "langfuse-worker",
        "litellm",
        "mcp-search",
        "mcp-sql",
        "migrate",
        "postgres",
        "qdrant",
        "redis",
        "sync-worker",
        "ticket-desk",
        "tools",
        "worker",
    }
)

_LABEL = re.compile(r"[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?")


def _exact_name(host: str) -> bool:
    # A DNS name with at least one dot, each label RFC 1123; an IP address is not a name.
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        pass
    labels = host.split(".")
    return len(labels) > 1 and len(host) <= 253 and all(_LABEL.fullmatch(x) for x in labels)


def _extra_refused(host: str, stack: str) -> str | None:
    if host in INTERNAL_HOSTS[stack]:
        return "extra host already in the M3 list"
    if host.lower() in STACK_SERVICES:
        return "extra host is a stack service"
    if not _exact_name(host):
        return "extra host not an exact name"
    return None


def _internal_hosts(env: dict[str, str], stack: str, extra: list[str]) -> tuple[bool, str]:
    for host in extra:
        refused = _extra_refused(host, stack)
        if refused:
            return False, refused
    if "ALLOWED_INTERNAL_HOSTS" not in env:
        if extra:
            return False, "extra hosts named, ALLOWED_INTERNAL_HOSTS absent"
        return True, "absent, no exemption"
    same = _hosts(env["ALLOWED_INTERNAL_HOSTS"]) == INTERNAL_HOSTS[stack] | set(extra)
    if not same:
        return False, "not the M3 value"
    if not extra:
        return True, ""
    count = len(set(extra))
    return True, f"{count} extra host{'' if count == 1 else 's'} named"


def check(
    env: dict[str, str], stack: str = "ffcore", extra_hosts: list[str] | None = None
) -> list[tuple[str, bool, str]]:
    renames = STACK_RENAMES.get(stack, {})
    fixed = STACK_FIXED.get(stack, set())
    out = []
    for key, (accepted, may_be_absent) in EXPECTED.items():
        may_be_absent = may_be_absent or key in fixed
        if key not in env:
            out.append(
                (key, may_be_absent, "absent, compose default" if may_be_absent else "missing")
            )
        else:
            ok = env[key].strip().lower() in accepted
            out.append((key, ok, "" if ok else "not the M3 value"))
    ok, why = _internal_hosts(env, stack, list(extra_hosts or []))
    out.append(("ALLOWED_INTERNAL_HOSTS", ok, why))
    for key in PRESENT:
        out.append((key, bool(env.get(key)), "" if env.get(key) else "missing"))
    for key in [*(renames.get(k, k) for k in SECRETS), *STACK_SECRETS.get(stack, ())]:
        value = env.get(key, "")
        if not value:
            out.append((key, False, "missing"))
        elif any(p in value.lower() for p in PLACEHOLDERS) or len(value) < 16:
            out.append((key, False, "placeholder"))
        else:
            out.append((key, True, ""))
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--env-file", required=True, type=Path)
    parser.add_argument(
        "--stack",
        choices=("ffcore", "paycore"),
        default="ffcore",
        help="paycore: the shared PayCore server .env (FFCORE_POSTGRES_* names)",
    )
    parser.add_argument(
        "--extra-internal-hosts",
        default=None,
        help="comma-separated exact host names ALLOWED_INTERNAL_HOSTS may also hold "
        "(Confluence/Jira Data Center, 16-2); no CIDR, no wildcard",
    )
    args = parser.parse_args(argv)
    extra = None
    if args.extra_internal_hosts is not None:
        extra = [h.strip() for h in args.extra_internal_hosts.split(",")]
    verdicts = check(read_env(args.env_file), args.stack, extra)
    for key, ok, why in verdicts:
        print(f"OK {key}" + (f" ({why})" if why else "") if ok else f"FAIL {key} ({why})")
    failed = sum(1 for _, ok, _ in verdicts if not ok)
    print(f"m3 preflight: {'FAIL' if failed else 'OK'} ({failed} failed)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
