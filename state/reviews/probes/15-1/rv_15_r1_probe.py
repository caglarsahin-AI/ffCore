"""Reviewer probe 15-1 r1 (stackless): intranet token, widget session token, widget scope.

Run inside backend/ (tools image, --network none). Prints one line per case: T <case> <result>.
No secret: dummy keys from tests.dummy and literal dummy strings only.
"""

import time
import uuid
from datetime import UTC, datetime

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from ffcore.channels import scope
from ffcore.core import auth
from ffcore.core.config import Settings
from tests.dummy import OBO_SECRET, SERVICE_TOKEN, SETTINGS_03A

S = Settings(
    deploy_profile="llmaas",
    offline=False,
    service_token=SERVICE_TOKEN,
    obo_jwt_secret=OBO_SECRET,
    **SETTINGS_03A,
)
CH = str(uuid.uuid4())
KEY = "dummy-not-secret-channel-signing-key-0123456789"
NOW = int(time.time())


def claims(**o):
    c = {
        "iss": CH,
        "aud": auth.WIDGET_INTRANET_AUDIENCE,
        "sub": "u-1",
        "email": "ayse@example.test",
        "iat": NOW,
        "exp": NOW + 120,
        "jti": uuid.uuid4().hex,
    }
    c.update(o)
    return {k: v for k, v in c.items() if v is not None}


def check(name, token, key=KEY, at=None):
    try:
        r = auth.verify_widget_intranet_token(
            token, key, CH, now=datetime.fromtimestamp(at, UTC) if at else None
        )
        print(f"T {name} ACCEPT ttl={r.ttl_s}")
    except auth.WidgetTokenRefused as e:
        print(f"T {name} REFUSED {e.reason}")


def hs(c, key=KEY, alg="HS256", headers=None):
    return jwt.encode(c, key, algorithm=alg, headers=headers)


rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
check("valid", hs(claims()))
check("alg_none", jwt.encode(claims(), None, algorithm="none"))
check("hs384_same_key", hs(claims(), alg="HS384"))
check("hs512_same_key", hs(claims(), alg="HS512"))
check("rs256", jwt.encode(claims(), rsa_key, algorithm="RS256"))
def _b64(raw: bytes) -> str:
    import base64

    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def hs_raw_header(c, header):
    import hashlib
    import hmac
    import json

    signing = _b64(json.dumps(header).encode()) + "." + _b64(json.dumps(c).encode())
    sig = hmac.new(KEY.encode(), signing.encode(), hashlib.sha256).digest()
    return signing + "." + _b64(sig)


check("header_alg_lowercase_hs256", hs_raw_header(claims(), {"alg": "hs256", "typ": "JWT"}))
check("header_raw_HS256_ok", hs_raw_header(claims(), {"alg": "HS256", "typ": "JWT"}))
check("wrong_key", hs(claims(), key="other-dummy-key-0123456789-0123456789"))
check("secret_key_signed", hs(claims(), key=S.secret_key.get_secret_value()))
check("iss_other_channel", hs(claims(iss=str(uuid.uuid4()))))
check("aud_session", hs(claims(aud=auth.WIDGET_SESSION_AUDIENCE)))
check("aud_list_with_widget", hs(claims(aud=[auth.WIDGET_INTRANET_AUDIENCE, "x"])))
check("lifetime_300", hs(claims(exp=NOW + 300)))
check("lifetime_301", hs(claims(exp=NOW + 301)))
check("exp_le_iat", hs(claims(exp=NOW)))
check("expired_skew_29", hs(claims(iat=NOW - 149, exp=NOW - 29)))
check("expired_skew_30", hs(claims(iat=NOW - 150, exp=NOW - 30)))
check("iat_future_30", hs(claims(iat=NOW + 30, exp=NOW + 100)))
check("iat_future_31", hs(claims(iat=NOW + 31, exp=NOW + 100)))
check("iat_string", hs(claims(iat=str(NOW))))
check("iat_float", hs(claims(iat=NOW + 0.5)))
check("no_jti", hs(claims(jti=None)))
check("empty_jti", hs(claims(jti=" ")))
check("jti_201", hs(claims(jti="j" * 201)))
check("jti_int", hs(claims(jti=12345)))
check("no_email", hs(claims(email=None)))
check("email_no_at", hs(claims(email="ayse")))
check("no_sub", hs(claims(sub=None)))
check("no_iss", hs(claims(iss=None)))
check("garbage", "not.a.token")

# Cross-use of the three HS256 tokens.
sess = auth.issue_widget_session_token("11111111-1111-1111-1111-111111111111", 0, CH, str(uuid.uuid4()), S)
print("T widget_session_as_console_session", auth.verify_session_token(sess, S))
console = auth.issue_session_token("11111111-1111-1111-1111-111111111111", 0, S)
print("T console_session_as_widget_session", auth.verify_widget_session_token(console, S))
print("T intranet_as_widget_session", auth.verify_widget_session_token(hs(claims()), S))
obo = auth.sign_on_behalf_of(user_id="u", project_id="p", audience=S.obo_audience, settings=S)
print("T obo_as_widget_session", auth.verify_widget_session_token(obo, S))
check("widget_session_as_intranet", sess)
print("T widget_session_roundtrip", auth.verify_widget_session_token(sess, S) is not None)
tv_str = jwt.encode(
    {**jwt.decode(sess, options={"verify_signature": False}), "tv": "0"},
    S.secret_key.get_secret_value(),
    algorithm="HS256",
)
print("T widget_session_tv_string", auth.verify_widget_session_token(tv_str, S))

# Scope: what a widget session for project P, agent 'help' may call.
P = str(uuid.uuid4())
OTHER_P = str(uuid.uuid4())
R = str(uuid.uuid4())  # any run id: not bound to the channel, agent or channel=widget
A = str(uuid.uuid4())  # any approval id
C = str(uuid.uuid4())  # any conversation id
base = f"/api/v1/projects/{P}"
cases = [
    ("POST", f"{base}/agents/help/runs"),
    ("POST", f"{base}/agents/other-agent/runs"),
    ("GET", f"{base}/runs/{R}"),
    ("GET", f"{base}/runs/{R}/events"),
    ("GET", f"{base}/runs/{R}/stream"),
    ("GET", f"{base}/runs/{R}/sources/{uuid.uuid4()}"),
    ("POST", f"{base}/runs/{R}/resume"),
    ("POST", f"{base}/runs/{R}/cancel"),
    ("POST", f"{base}/runs/{R}/feedback"),
    ("GET", f"{base}/conversations/{C}/messages"),
    ("POST", f"{base}/approvals/{A}/approve"),
    ("POST", f"{base}/approvals/{A}/reject"),
    ("GET", f"{base}/approvals/{A}"),
    ("GET", f"{base}/runs"),
    ("GET", f"{base}/conversations"),
    ("DELETE", f"{base}/conversations/{C}"),
    ("GET", f"/api/v1/projects/{OTHER_P}/runs/{R}"),
    ("GET", f"{base}/runs/{R}/"),
    ("HEAD", f"{base}/runs/{R}"),
    ("GET", f"{base}/runs/{R}/../../channels"),
    ("POST", f"{base}/agents/help/runs/"),
    ("GET", "/api/v1/auth/me"),
    ("GET", f"{base}/channels"),
]
for method, path in cases:
    ok = scope.allowed(method, path, project_id=P, agent_key="help")
    m = getattr(scope, "match", None)
    tag = ""
    if m is not None and ok:
        found = m(method, path, project_id=P, agent_key="help")
        rid = {R: "<R>", A: "<A>", C: "<C>"}.get(found.resource_id, found.resource_id)
        tag = f" rule={found.rule} id={rid}"
    print(f"S {method} {path.replace(P, '<P>').replace(OTHER_P, '<OTHER_P>').replace(R, '<R>').replace(A, '<A>').replace(C, '<C>')} {'ALLOW' if ok else 'deny'}{tag}")
