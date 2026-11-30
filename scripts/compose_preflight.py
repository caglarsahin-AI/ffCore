"""Profile and overlay coherence check for an FFCore compose installation (package 12).

Compose cannot derive COMPOSE_PROFILES or COMPOSE_FILE from DEPLOY_PROFILE, and an overlay
file without its profile (or the reverse) either starts nothing or stops on a missing
variable that has nothing to do with the mistake (FOLLOWUP-35). This check names every
incoherent combination and the fix. It runs first in `make smoke`, and on the host before
`docker compose up`:

    python scripts/compose_preflight.py --env-file .env
    python scripts/compose_preflight.py --env-file .env --egress-list   # corporate firewall list

Pure Python, standard library only. Exit 0 and one line per check, or exit 1 and the error.
"""

from __future__ import annotations  # runs on the server's own Python 3.8+

import argparse
import os
import re
import sys
from pathlib import Path

# Profiles a compose file in this repository defines. An unknown name starts nothing, so it
# is refused instead of silently ignored.
KNOWN_PROFILES = {"qdrant", "ollama", "vllm", "egress", "tls", "tools", "test", "e2e"}
# Profiles whose services live in their own overlay file (compose interpolates ${VAR:?}
# before it drops inactive profiles, so the overlay is only added when the profile is on).
OVERLAYS = {
    "ollama": "deploy/docker-compose.ollama.yml",
    "vllm": "deploy/docker-compose.vllm.yml",
    "egress": "deploy/docker-compose.egress.yml",
    "tls": "deploy/docker-compose.tls.yml",
}
HOST = re.compile(r"^(\*\.)?([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)*[a-z0-9]([a-z0-9-]*[a-z0-9])?$")


class PreflightError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code


def _split_list(value: str) -> list[str]:
    return [item.strip() for item in (value or "").split(",") if item.strip()]


def _compose_files(value: str, separator: str | None) -> list[str]:
    value = (value or "").strip()
    if not value:
        return []
    if separator is None:
        # Compose uses the host's path separator: ';' on Windows, ':' elsewhere.
        separator = ";" if ";" in value else ":"
    paths = [Path(item.strip()).as_posix() for item in value.split(separator)]
    return [path[2:] if path.startswith("./") else path for path in paths]


def _allowlist(value: str) -> list[str]:
    hosts = _split_list(value)
    for host in hosts:
        if not HOST.match(host.lower()):
            raise PreflightError(
                "egress_allowlist_invalid",
                f"{host!r} in EGRESS_ALLOWLIST is not a host name or *.suffix "
                "(no scheme, port, path or inner wildcard)",
            )
    return hosts


def _ports(value: str) -> list[str]:
    """EGRESS_ALLOWED_PORTS (space-separated, default 443); each 1-65535."""
    port_list = (value or "443").split()
    bad = [port for port in port_list if not (port.isdigit() and 1 <= int(port) <= 65535)]
    if bad:
        raise PreflightError(
            "egress_ports_invalid",
            f"EGRESS_ALLOWED_PORTS: {' '.join(bad)} (each port 1-65535, space-separated)",
        )
    return port_list


def egress_list(value: str, ports: str = "443") -> list[str]:
    """EGRESS_ALLOWLIST x EGRESS_ALLOWED_PORTS as the corporate firewall rule list."""
    hosts = _allowlist(value)
    if not hosts:
        raise PreflightError("egress_allowlist_empty", "EGRESS_ALLOWLIST is empty")
    return [f"{host} {port}/tcp" for host in hosts for port in _ports(ports)]


LOCAL_LOGIN_VALUES = ("all", "superadmin_only", "off")
TRUE_VALUES = ("1", "true", "yes", "on")


def _host_matches(host: str, entries: list[str]) -> bool:
    for entry in entries:
        if entry.startswith("*.") and host.endswith(entry[1:]) and len(host) > len(entry) - 1:
            return True
        if host == entry:
            return True
    return False


def _oidc(env: dict) -> list[str]:
    """17-2: OIDC settings. airgap with an issuer outside ALLOWED_INTERNAL_HOSTS is an error
    here (the backend still starts and answers 503 so the local superadmin can get in); llmaas
    with an issuer outside EGRESS_ALLOWLIST is a warning (calls would be refused)."""
    issuer = env.get("OIDC_ISSUER", "")
    if not issuer:
        return []
    missing = [n for n in ("OIDC_CLIENT_ID", "OIDC_REDIRECT_URL") if not env.get(n)]
    if missing:
        raise PreflightError(
            "oidc_incomplete", f"OIDC_ISSUER is set but {', '.join(missing)} is empty"
        )
    scheme, _, rest = issuer.partition("://")
    host = rest.split("/", 1)[0].split(":", 1)[0].lower()
    internal = [
        h.strip().lower() for h in env.get("ALLOWED_INTERNAL_HOSTS", "").split(",") if h.strip()
    ]
    if scheme.lower() == "http":
        allowed = env.get("OIDC_ALLOW_HTTP", "").lower() in TRUE_VALUES
        if not (allowed and host in internal):
            raise PreflightError(
                "oidc_issuer_http",
                "OIDC_ISSUER must be https; http only for a host in ALLOWED_INTERNAL_HOSTS with "
                "OIDC_ALLOW_HTTP=true (a test provider)",
            )
    elif scheme.lower() != "https" or not host:
        raise PreflightError("oidc_issuer_invalid", "OIDC_ISSUER must be https://host[/path]")
    redirect = env["OIDC_REDIRECT_URL"]
    r_scheme, _, r_rest = redirect.partition("://")
    origin = f"{r_scheme.lower()}://{r_rest.split('/', 1)[0].lower()}"
    origins = [o.strip().lower().rstrip("/") for o in env.get("CONSOLE_ORIGINS", "").split(",")]
    if origin not in origins:
        raise PreflightError(
            "oidc_redirect_origin",
            f"OIDC_REDIRECT_URL origin {origin} is not in CONSOLE_ORIGINS (the callback page "
            "posts the code to the API from the console origin)",
        )
    lines = []
    if env.get("DEPLOY_PROFILE") == "airgap" and host not in internal:
        raise PreflightError(
            "oidc_issuer_external",
            f"airgap: the OIDC issuer {host} is not in ALLOWED_INTERNAL_HOSTS; an airgap "
            "installation can only use an identity provider inside the network",
        )
    allowlist = [h.strip().lower() for h in env.get("EGRESS_ALLOWLIST", "").split(",") if h.strip()]
    if (
        env.get("DEPLOY_PROFILE") == "llmaas"
        and host not in internal
        and not _host_matches(host, allowlist)
    ):
        lines.append(
            f"warning: oidc_issuer_not_allowlisted: {host} is not in EGRESS_ALLOWLIST; sign-in "
            "would answer 503"
        )
    lines.append(f"identity: oidc ({host}), redirect {origin}")
    return lines


def _identity(env: dict) -> list[str]:
    """17: directory sign-in settings. The backend refuses the same mistakes at start-up; here
    they surface before anything starts, with the fix."""
    local_login = env.get("LOCAL_LOGIN", "") or "all"
    if local_login not in LOCAL_LOGIN_VALUES:
        raise PreflightError(
            "local_login_invalid",
            f"LOCAL_LOGIN={local_login}; use one of {', '.join(LOCAL_LOGIN_VALUES)}",
        )
    lines = _oidc(env)
    url = env.get("LDAP_URL", "")
    if not url:
        if not lines:
            return [f"identity: local accounts only (LOCAL_LOGIN={local_login})"]
        return lines
    scheme = url.split("://", 1)[0].lower() if "://" in url else ""
    if scheme not in ("ldaps", "ldap"):
        raise PreflightError("ldap_url_invalid", "LDAP_URL must be ldaps://host[:port]")
    if scheme == "ldap":
        if env.get("LDAP_ALLOW_PLAINTEXT", "").lower() not in TRUE_VALUES:
            raise PreflightError(
                "ldap_plaintext_forbidden",
                "LDAP_URL is ldap:// (passwords cross the network in clear text); use ldaps:// "
                "or, for a test directory only, LDAP_ALLOW_PLAINTEXT=true",
            )
        lines.append("warning: LDAP_URL is plaintext ldap:// (LDAP_ALLOW_PLAINTEXT=true)")
    missing = [
        name
        for name in ("LDAP_BIND_DN", "LDAP_BIND_PASSWORD", "LDAP_USER_BASE")
        if not env.get(name)
    ]
    if missing:
        raise PreflightError(
            "ldap_incomplete", f"LDAP_URL is set but {', '.join(missing)} is empty"
        )
    lines.append(f"identity: ldap ({scheme}), LOCAL_LOGIN={local_login}")
    if local_login == "all":
        lines.append(
            "note: LOCAL_LOGIN=all with a directory; superadmin_only keeps local passwords to "
            "the recovery account (docs/kimlik.md)"
        )
    return lines


def check(env: dict) -> list[str]:
    deploy = env.get("DEPLOY_PROFILE", "")
    backend = env.get("INFERENCE_BACKEND", "")
    profiles = _split_list(env.get("COMPOSE_PROFILES", ""))
    files = _compose_files(env.get("COMPOSE_FILE", ""), env.get("COMPOSE_PATH_SEPARATOR"))
    lines = [f"DEPLOY_PROFILE={deploy} INFERENCE_BACKEND={backend}"]

    unknown = [name for name in profiles if name not in KNOWN_PROFILES]
    if unknown:
        raise PreflightError(
            "unknown_profile",
            f"COMPOSE_PROFILES names {', '.join(unknown)}; "
            f"known: {', '.join(sorted(KNOWN_PROFILES))}",
        )

    for profile, overlay in OVERLAYS.items():
        # Matched by the end of the path: relative and absolute COMPOSE_FILE entries both count.
        added = any(path == overlay or path.endswith("/" + overlay) for path in files)
        active = profile in profiles
        if active and not added:
            raise PreflightError(
                "profile_overlay_mismatch",
                f"profile {profile} is in COMPOSE_PROFILES but {overlay} is not in COMPOSE_FILE; "
                f"add it (COMPOSE_FILE=compose.yaml:{overlay}) or drop the profile",
            )
        if added and not active:
            raise PreflightError(
                "profile_overlay_mismatch",
                f"{overlay} is in COMPOSE_FILE but profile {profile} is not in COMPOSE_PROFILES; "
                f"add {profile} to COMPOSE_PROFILES or remove the file",
            )

    if "ollama" in profiles:
        if deploy != "airgap" or backend != "ollama":
            raise PreflightError(
                "profile_backend_mismatch",
                "the ollama profile needs DEPLOY_PROFILE=airgap and INFERENCE_BACKEND=ollama",
            )
        if not env.get("OLLAMA_CONTEXT_LENGTH"):
            raise PreflightError(
                "ollama_context_length_missing",
                "OLLAMA_CONTEXT_LENGTH is empty (Ollama's default 4096 truncates prompts silently)",
            )
        context = env["OLLAMA_CONTEXT_LENGTH"]
        lines.append(f"ollama: compose service, OLLAMA_CONTEXT_LENGTH={context}")
    elif deploy == "airgap" and backend == "ollama":
        lines.append("ollama: external (profile inactive; the address is the ollama provider's)")

    if "vllm" in profiles:
        if deploy != "airgap" or backend != "vllm":
            raise PreflightError(
                "profile_backend_mismatch",
                "the vllm profile needs DEPLOY_PROFILE=airgap and INFERENCE_BACKEND=vllm",
            )
        # FOLLOWUP-243: vLLM refuses requests with tools unless it runs with a tool-call parser.
        if not env.get("VLLM_TOOL_CALL_PARSER"):
            raise PreflightError(
                "vllm_tool_call_parser_missing",
                "VLLM_TOOL_CALL_PARSER is empty (the model family's tool-call parser, e.g. hermes"
                " for Qwen; without it tool calls, approvals and ask_user fail)",
            )
        parser = env["VLLM_TOOL_CALL_PARSER"]
        lines.append(
            f"vllm: compose service (GPU), serves SEED_VLLM_MODEL, VLLM_TOOL_CALL_PARSER={parser}"
        )

    # 12-2 (FOLLOWUP-46): the application's database user. llmaas refuses the owner (DDL
    # rights in the application); airgap (the PayCore M3 server predates the role) says so.
    app_user, app_password = env.get("APP_DB_USER", ""), env.get("APP_DB_PASSWORD", "")
    # Review 12-2 r1 MAJOR-2: compose fills the user and the password apart, so half a pair
    # connects as a role initdb never created (or as the owner with the wrong password).
    if bool(app_user) != bool(app_password):
        if app_user:
            effect = (
                f"the application would connect as {app_user}, which initdb does not create "
                "without APP_DB_PASSWORD"
            )
        else:
            effect = "the application would connect as the owner with the role's password"
        raise PreflightError(
            "db_role_incomplete",
            f"APP_DB_USER and APP_DB_PASSWORD go together (both set or both empty): {effect}",
        )
    if app_user and app_user != "ffcore_app":
        raise PreflightError(
            "db_role_invalid", f"APP_DB_USER must be ffcore_app or empty, not {app_user!r}"
        )
    if app_user and app_password:
        lines.append("database: application connects as ffcore_app")
    elif deploy == "llmaas":
        raise PreflightError(
            "db_role_owner",
            "APP_DB_USER/APP_DB_PASSWORD are empty: the application would connect as the owner "
            "(with DDL); set APP_DB_USER=ffcore_app and APP_DB_PASSWORD together "
            "(docs/kurulum.md, database role)",
        )
    else:
        lines.append("database: application connects as the owner (APP_DB_PASSWORD empty)")

    lines.extend(_identity(env))

    if "egress" in profiles:
        if deploy != "llmaas":
            raise PreflightError(
                "egress_requires_llmaas",
                "the egress profile is for llmaas; airgap has no way out (OFFLINE=true)",
            )
        hosts = _allowlist(env.get("EGRESS_ALLOWLIST", ""))
        if not hosts:
            raise PreflightError(
                "egress_allowlist_empty",
                "the egress profile is on but EGRESS_ALLOWLIST is empty; the proxy would refuse "
                "every provider (docs/kurulum.md, egress)",
            )
        ports = _ports(env.get("EGRESS_ALLOWED_PORTS", ""))
        if "tls" not in profiles:
            raise PreflightError(
                "egress_requires_tls",
                "the egress profile makes the app network internal, where published ports do not "
                "reach the host; add the tls profile (the reverse proxy is the way in)",
            )
        lines.append(
            f"egress: forward proxy, {len(hosts)} hosts in EGRESS_ALLOWLIST, "
            f"ports {' '.join(ports)}"
        )
    if "tls" in profiles:
        lines.append("tls: reverse proxy (internal 8443, public Teams path 9443)")
    return lines


def read_env_file(path: Path) -> dict:
    values = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        elif " #" in value:
            # Compose reads " #" in an unquoted value as the start of a comment.
            value = value.split(" #", 1)[0].rstrip()
        values[key.strip()] = value
    return values


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--env-file", type=Path, help="read the settings from this file")
    parser.add_argument(
        "--egress-list", action="store_true", help="print EGRESS_ALLOWLIST as firewall rules"
    )
    args = parser.parse_args(argv)
    env = read_env_file(args.env_file) if args.env_file else dict(os.environ)
    try:
        if args.egress_list:
            allowlist, ports = env.get("EGRESS_ALLOWLIST", ""), env.get("EGRESS_ALLOWED_PORTS", "")
            lines = egress_list(allowlist, ports)
        else:
            lines = check(env)
    except PreflightError as exc:
        print(f"FAIL  preflight {exc}")
        return 1
    for line in lines:
        print(line if args.egress_list else f"ok    {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
