"""Fake OIDC provider for tests (package 17-2). Never part of an installation.

Standard library HTTP server plus PyJWT and cryptography (both in the backend image). A fresh
RSA key is made at every start, so no key ever lands in the repository. Endpoints:

- GET  /.well-known/openid-configuration   discovery
- GET  /jwks                               the public key(s)
- GET  /authorize                          no screen: 302 back to redirect_uri with code + state
- POST /token                              code -> id_token (+ dummy access/refresh tokens),
                                           checks the PKCE verifier and the redirect_uri
- POST /_test/mode                         test hook: {"mode": ..., "user": {...}}
- POST /_test/rotate                       test hook: a new signing key (new kid)
- GET  /_test/counters                     discovery, jwks and token request counts

Modes change the next id_token: ok, wrong_aud, expired, future_iat, alg_none, hs256,
wrong_nonce, groups_overflow, unknown_kid, email_unverified, no_groups, wrong_iss, alg_mismatch
(an RSA kid under an ES256 header, 17-2 r2), authorize_query (the authorization endpoint
carries its own query, as Azure AD B2C's ?p=<policy>). All values
are synthetic (example.test).

Run in-process: `start(port=0)` returns (server, base_url); as a compose service:
`python fake_oidc.py` (listens on 0.0.0.0:9998, issuer from FAKE_OIDC_ISSUER).
"""

import base64
import hashlib
import json
import os
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

CLIENT_ID = "ffcore-test"
DEFAULT_USER = {
    "sub": "fake-oidc-user-0001",
    "email": "oidc-user@example.test",
    "email_verified": True,
    "name": "OIDC Test User",
    "groups": ["ffcore-chat"],
}


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


class State:
    def __init__(self, issuer: str) -> None:
        self.issuer = issuer
        self.lock = threading.Lock()
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.kid = secrets.token_hex(8)
        self.codes: dict[str, dict] = {}
        self.mode = "ok"
        self.user = dict(DEFAULT_USER)
        self.token_requests = 0
        self.jwks_requests = 0
        self.discovery_requests = 0

    def rotate(self) -> None:
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.kid = secrets.token_hex(8)

    def jwks(self) -> dict:
        numbers = self.key.public_key().public_numbers()
        n = numbers.n.to_bytes((numbers.n.bit_length() + 7) // 8, "big")
        e = numbers.e.to_bytes((numbers.e.bit_length() + 7) // 8, "big")
        return {
            "keys": [
                {
                    "kty": "RSA",
                    "use": "sig",
                    "alg": "RS256",
                    "kid": self.kid,
                    "n": _b64(n),
                    "e": _b64(e),
                }
            ]
        }

    def id_token(self, nonce: str | None) -> str:
        now = int(time.time())
        user = dict(self.user)
        claims = {
            "iss": self.issuer,
            "aud": CLIENT_ID,
            "iat": now,
            "exp": now + 300,
            "nonce": nonce,
            **user,
        }
        mode = self.mode
        if mode == "wrong_aud":
            claims["aud"] = "someone-else"
        elif mode == "expired":
            claims["iat"], claims["exp"] = now - 900, now - 600
        elif mode == "future_iat":
            claims["iat"] = now + 600
        elif mode == "wrong_nonce":
            claims["nonce"] = "not-the-nonce"
        elif mode == "wrong_iss":
            claims["iss"] = "https://evil.example.test"
        elif mode == "groups_overflow":
            claims.pop("groups", None)
            claims["_claim_names"] = {"groups": "src1"}
            claims["_claim_sources"] = {"src1": {"endpoint": "https://graph.example.test"}}
        elif mode == "no_groups":
            claims.pop("groups", None)
        elif mode == "email_unverified":
            claims["email_verified"] = False
        if mode == "alg_none":
            return jwt.encode(claims, key=None, algorithm="none")
        if mode == "hs256":
            return jwt.encode(claims, "dummy-not-secret-hs-key-0000000000", algorithm="HS256")
        kid = "unknown-kid" if mode == "unknown_kid" else self.kid
        token = jwt.encode(claims, self.key, algorithm="RS256", headers={"kid": kid})
        if mode == "alg_mismatch":
            header = _b64(json.dumps({"alg": "ES256", "kid": kid, "typ": "JWT"}).encode())
            token = header + token[token.index(".") :]
        return token


def make_handler(state: State):
    class Handler(BaseHTTPRequestHandler):
        def _json(self, status: int, body: object) -> None:
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _form(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length).decode()
            if self.headers.get("Content-Type", "").startswith("application/json"):
                return json.loads(raw or "{}")
            return {k: v[0] for k, v in parse_qs(raw).items()}

        def do_GET(self) -> None:  # noqa: N802
            parts = urlsplit(self.path)
            if parts.path == "/_test/counters":
                return self._json(
                    200,
                    {
                        "discovery": state.discovery_requests,
                        "jwks": state.jwks_requests,
                        "token": state.token_requests,
                    },
                )
            if parts.path == "/.well-known/openid-configuration":
                with state.lock:
                    state.discovery_requests += 1
                base = state.issuer
                return self._json(
                    200,
                    {
                        "issuer": base,
                        "authorization_endpoint": f"{base}/authorize"
                        + ("?p=b2c_1_signin" if state.mode == "authorize_query" else ""),
                        "token_endpoint": f"{base}/token",
                        "jwks_uri": f"{base}/jwks",
                        "response_types_supported": ["code"],
                        "id_token_signing_alg_values_supported": ["RS256"],
                        "code_challenge_methods_supported": ["S256"],
                    },
                )
            if parts.path == "/jwks":
                with state.lock:
                    state.jwks_requests += 1
                return self._json(200, state.jwks())
            if parts.path == "/authorize":
                query = {k: v[0] for k, v in parse_qs(parts.query).items()}
                if query.get("client_id") != CLIENT_ID or query.get("response_type") != "code":
                    return self._json(400, {"error": "invalid_request"})
                if query.get("code_challenge_method") != "S256" or not query.get("code_challenge"):
                    return self._json(400, {"error": "pkce_required"})
                code = secrets.token_urlsafe(16)
                with state.lock:
                    state.codes[code] = {
                        "challenge": query["code_challenge"],
                        "redirect_uri": query.get("redirect_uri"),
                        "nonce": query.get("nonce"),
                    }
                target = (
                    query["redirect_uri"]
                    + "?"
                    + urlencode({"code": code, "state": query.get("state", "")})
                )
                self.send_response(302)
                self.send_header("Location", target)
                self.end_headers()
                return None
            return self._json(404, {"error": "not_found"})

        def do_POST(self) -> None:  # noqa: N802
            parts = urlsplit(self.path)
            body = self._form()
            if parts.path == "/_test/rotate":
                with state.lock:
                    state.rotate()
                return self._json(200, {"kid": state.kid})
            if parts.path == "/_test/mode":
                with state.lock:
                    state.mode = body.get("mode", "ok")
                    state.user = {**DEFAULT_USER, **(body.get("user") or {})}
                return self._json(200, {"mode": state.mode})
            if parts.path == "/token":
                with state.lock:
                    state.token_requests += 1
                    grant = state.codes.pop(body.get("code", ""), None)
                if grant is None or body.get("grant_type") != "authorization_code":
                    return self._json(400, {"error": "invalid_grant"})
                if body.get("redirect_uri") != grant["redirect_uri"]:
                    return self._json(400, {"error": "invalid_grant"})
                verifier = body.get("code_verifier", "")
                if _b64(hashlib.sha256(verifier.encode()).digest()) != grant["challenge"]:
                    return self._json(400, {"error": "invalid_grant"})
                return self._json(
                    200,
                    {
                        "token_type": "Bearer",
                        "expires_in": 300,
                        # Recognisable dummies: tests scan logs, audit and the database for them.
                        "access_token": "fake-oidc-access-token-" + secrets.token_hex(8),
                        "refresh_token": "fake-oidc-refresh-token-" + secrets.token_hex(8),
                        "id_token": state.id_token(grant["nonce"]),
                    },
                )
            return self._json(404, {"error": "not_found"})

        def log_message(self, *args) -> None:
            pass

    return Handler


def start(host: str = "127.0.0.1", port: int = 0, issuer: str | None = None):
    """In-process server for tests: (server, state). Stop with server.shutdown()."""
    server = ThreadingHTTPServer((host, port), None)
    base = issuer or f"http://{host}:{server.server_address[1]}"
    state = State(base)
    server.RequestHandlerClass = make_handler(state)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, state


if __name__ == "__main__":
    issuer = os.environ.get("FAKE_OIDC_ISSUER", "http://fake-oidc:9998")
    state = State(issuer)
    ThreadingHTTPServer(("0.0.0.0", 9998), make_handler(state)).serve_forever()
