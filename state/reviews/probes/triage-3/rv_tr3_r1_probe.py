"""Reviewer probe triage-3 r1 (stackless): TRUSTED_PROXIES middleware and validator (252),
setting-path exemption (253), losing-hit residue (251), kb_id metadata exemption (248).

Run inside backend/ (tools image, --network none). One line per case. No secret: literal dummy
strings only.
"""

import asyncio
import json

import httpx
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

from ffcore.core.config import Settings
from ffcore.core.proxies import TrustedProxyHeaders
from ffcore.guardrails.rules import ENTROPY_MIN_CHARS, find_api_tokens, find_secrets
from ffcore.knowledge import ingest_mask
from tests.dummy import OBO_SECRET, SERVICE_TOKEN, SETTINGS_03A


def mk(**o):
    return Settings(
        deploy_profile="llmaas",
        offline=False,
        service_token=SERVICE_TOKEN,
        obo_jwt_secret=OBO_SECRET,
        **{**SETTINGS_03A, **o},
    )


print(f"I ENTROPY_MIN_CHARS={ENTROPY_MIN_CHARS}")

# --- 252 validator ---
for raw in [
    "",
    " , ",
    "172.18.0.9",
    "172.18.0.9, 10.0.1.0/24",
    "*",
    "tls-proxy",
    "10.0.0.1/8",
    "::1",
    "fd00::/8",
    "172.18.0.9/32",
    "0.0.0.0/0",
]:
    try:
        print(f"V {raw!r} -> {mk(trusted_proxies=raw).trusted_proxies}")
    except Exception as e:  # noqa: BLE001
        print(f"V {raw!r} -> REFUSED {type(e).__name__}: {str(e).splitlines()[-1][:120]}")


# --- 252 middleware: what the app sees as client host / scheme ---
async def who(request):
    return JSONResponse({"host": request.client.host if request.client else None,
                         "scheme": request.url.scheme})


inner = Starlette(routes=[Route("/who", who)])
CURRENT = {"s": mk()}
app = TrustedProxyHeaders(inner, settings=lambda: CURRENT["s"])


async def call(peer, headers):
    t = httpx.ASGITransport(app=app, client=(peer, 40000))
    async with httpx.AsyncClient(transport=t, base_url="http://backend:8000") as c:
        r = await c.get("/who", headers=headers)
        return r.json()


PROXY = "172.18.0.9"
NEXT = "172.18.0.5"
cases = [
    ("empty", [], PROXY, {"X-Forwarded-For": "203.0.113.7", "X-Forwarded-Proto": "https"}),
    ("trusted_single", [PROXY], PROXY, {"X-Forwarded-For": "203.0.113.7", "X-Forwarded-Proto": "https"}),
    ("trusted_spoof_left", [PROXY], PROXY, {"X-Forwarded-For": "1.1.1.1, 203.0.113.7"}),
    ("trusted_spoof_proxyip", [PROXY], PROXY, {"X-Forwarded-For": f"203.0.113.7, {PROXY}"}),
    ("trusted_no_header", [PROXY], PROXY, {}),
    ("trusted_garbage_header", [PROXY], PROXY, {"X-Forwarded-For": "not-an-ip"}),
    ("trusted_empty_header", [PROXY], PROXY, {"X-Forwarded-For": ""}),
    ("untrusted_peer_spoof", [PROXY], NEXT, {"X-Forwarded-For": "203.0.113.7", "X-Forwarded-Proto": "https"}),
    ("cidr_trusted", ["172.18.0.0/16"], NEXT, {"X-Forwarded-For": "203.0.113.7"}),
    ("chain_two_trusted", [PROXY, "10.0.0.2"], PROXY, {"X-Forwarded-For": "203.0.113.7, 10.0.0.2"}),
    ("loopback_not_implicit", [], "127.0.0.1", {"X-Forwarded-For": "203.0.113.7"}),
    ("ipv6_peer_trusted", ["fd00::/8"], "fd00::9", {"X-Forwarded-For": "2001:db8::1"}),
]
for name, proxies, peer, headers in cases:
    CURRENT["s"] = mk(trusted_proxies=",".join(proxies))
    print(f"M {name} peer={peer} -> {json.dumps(asyncio.run(call(peer, headers)))}")

# list change applies on next request
CURRENT["s"] = mk(trusted_proxies=PROXY)
a = asyncio.run(call(PROXY, {"X-Forwarded-For": "203.0.113.7"}))["host"]
CURRENT["s"] = mk(trusted_proxies="")
b = asyncio.run(call(PROXY, {"X-Forwarded-For": "203.0.113.7"}))["host"]
print(f"M rebuild_on_change trusted={a} then_empty={b}")


# --- 253 setting-path exemption ---
def cats(text):
    return [(f.category, f.value) for f in find_secrets(text)], [f.category for f in find_api_tokens(text)]


R23 = "xK9mQ2vL8pR4tZ7wqAikkhy"  # 23 chars, random-looking
R20 = "Zq8Lm3Vx9Tr2Wp7Ks4Nb"  # 20 chars
R16 = "Zq8Lm3Vx9Tr2Wp7K"
for label, text in [
    ("bare_r23", R23),
    ("bare_r20", R20),
    ("bare_r16", R16),
    ("token_eq_r20", f"token={R20}"),
    ("file_r23_seg", f"KEY_FILE=/{R23}"),
    ("file_r20_seg", f"KEY_FILE=/{R20}"),
    ("file_r16_seg", f"KEY_FILE=/{R16}"),
    ("file_split_long", f"BACKUP_DIR=/{R23}/{R20}/{R16}"),
    ("path_eq_inside", f"KEY_FILE=/run/x={R20}"),
    ("path_then_space_token", f"KEY_FILE=/run/db {R20}"),
    ("relative", f"KEY_FILE=run/{R20}"),
    ("lower_name", f"key_file=/{R20}"),
    ("name_only_suffix_FILEX", f"KEY_FILEX=/{R20}"),
    ("yaml_colon", f"  TLS_CERT_PATH: /{R20}"),
    ("vendor_sk_in_path", "OPENAI_KEY_FILE=/sk-proj-AbCdEfGhIjKlMnOpQrStUvWx"),
    ("vendor_ghp_in_path", "GH_TOKEN_FILE=/ghp_AbCdEfGhIjKlMnOpQrStUvWxYz0123456789"),
    ("json_path", '{"DB_PASSWORD_FILE": "/run/secrets/db"}'),
]:
    print(f"P {label} -> {cats(text)}")

# --- 251 residue ---
for label, text in [
    ("embedded", "x AbCdEfGhIjKl_pwd=Zx9qW3eR7tY8uI y"),
    ("env_name_left", "DB_PASSWORD=Zx9qW3eR7tY8uI"),
    ("right_residue", "password=Zx9qW3eR7tY8uI;Qm7Rt2Lp9Xw4"),
    ("token_after_keyword_upper", "AKZXQWERTYUIOPAS_pwd=Zx9qW3eR7tY8uI"),
]:
    print(f"O {label} -> {[(f.category, f.value) for f in find_secrets(text)]}")

# --- 248 kb_id ---
print(f"K UNMASKED_KEYS={sorted(ingest_mask.UNMASKED_KEYS)}")
