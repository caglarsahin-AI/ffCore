"""OIDC sign-in (17-2): authorization code + PKCE against one identity provider.

- Discovery and JWKS come through SafeOutboundClient (egress policy, mandatory timeout); PyJWT's
  own fetcher (urllib) is not used because it would bypass the policy. The discovery document
  is cached per process for OIDC_DISCOVERY_TTL_S; a failed refresh is 503, never the stale copy.
  An unknown `kid` refreshes the key set once per token.
- `state`, `nonce` and the PKCE verifier live in Redis for 10 minutes under the hash of the
  state, bound to the browser by the hash of a random value in the `ffcore_oidc` cookie
  (SameSite=Lax, path /api/v1/auth/oidc); the callback takes them with GETDEL (single use).
- The id_token: signature by JWKS, `alg` in an allow list (none and HS* refused), `iss`, `aud`
  (+ `azp` with several audiences), `exp`, `iat` (30 s leeway), `nonce`.
- The provider's tokens (access, refresh, id) are never stored, logged or returned.
- airgap: an issuer outside ALLOWED_INTERNAL_HOSTS with OFFLINE=true is `oidc_issuer_external`:
  sign-in answers 503 identity_provider_misconfigured, the backend keeps serving (the local
  superadmin is the recovery path).
"""

import base64
import hashlib
import json
import secrets
import time
from dataclasses import dataclass
from typing import Annotated, Any
from urllib.parse import parse_qsl, quote_plus, urlencode, urlsplit, urlunsplit

import jwt
from fastapi import Depends

from ffcore.core.config import Settings, get_settings
from ffcore.core.egress import EgressError, EgressPolicy, EgressTimeout, SafeOutboundClient
from ffcore.core.ldap_auth import DirectoryUser, ProbeResult, ProviderUnavailable

ALLOWED_ALGORITHMS = ("RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "ES256", "ES384")
STATE_TTL_S = 600
LEEWAY_S = 30
# 17-2 r2 (MINOR-1): the key type each algorithm family needs; a kid of another type is refused
# before PyJWT sees it (PyJWT raises TypeError, not InvalidTokenError, for a wrong key type).
_KEY_TYPE = {"RS": "RSA", "PS": "RSA", "ES": "EC"}
STATE_COOKIE = "ffcore_oidc"
STATE_COOKIE_PATH = "/api/v1/auth/oidc"
_TIMEOUT = EgressTimeout(connect=5, read=10, total=15)


class OidcRejected(Exception):
    """A refused sign-in at the OIDC step: status and code for the caller, reason for audit."""

    def __init__(self, status: int, code: str, reason: str | None = None) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.reason = reason or code


@dataclass
class _Cached:
    document: dict
    fetched_at: float
    keys: dict | None = None


_CACHE: dict[str, _Cached] = {}


def reset_cache() -> None:
    _CACHE.clear()


def expire_cache() -> None:
    """Tests: make every cached discovery document older than its TTL."""
    for entry in _CACHE.values():
        entry.fetched_at = -1e12


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


class OidcProvider:
    provider = "oidc"

    def __init__(self, settings: Settings) -> None:
        if not settings.oidc_enabled:
            raise ValueError("OIDC is not configured (OIDC_ISSUER)")
        self.settings = settings
        self.issuer = settings.oidc_issuer.rstrip("/")

    # --- configuration state ---

    def issuer_host(self) -> str:
        return (urlsplit(self.issuer).hostname or "").lower()

    def misconfiguration(self) -> str | None:
        """A code when sign-in cannot work by configuration (shown on the status screen)."""
        policy = EgressPolicy(self.settings)
        if self.settings.offline and not policy.is_internal(self.issuer_host()):
            return "oidc_issuer_external"
        return None

    # --- provider documents ---

    async def _get_json(self, url: str) -> dict:
        try:
            async with SafeOutboundClient(timeout=_TIMEOUT, settings=self.settings) as client:
                response = await client.request("GET", url)
        except EgressError as exc:
            raise ProviderUnavailable(exc.code) from None
        if response.status_code != 200:
            raise ProviderUnavailable(f"oidc_http_{response.status_code}")
        try:
            return response.json()
        except ValueError:
            raise ProviderUnavailable("oidc_bad_document") from None

    async def discovery(self) -> dict:
        cached = _CACHE.get(self.issuer)
        if cached and time.monotonic() - cached.fetched_at < self.settings.oidc_discovery_ttl_s:
            return cached.document
        _CACHE.pop(self.issuer, None)  # a failed refresh never keeps the old document
        document = await self._get_json(f"{self.issuer}/.well-known/openid-configuration")
        if str(document.get("issuer", "")).rstrip("/") != self.issuer:
            raise ProviderUnavailable("oidc_issuer_mismatch")
        for name in ("authorization_endpoint", "token_endpoint", "jwks_uri"):
            if not isinstance(document.get(name), str):
                raise ProviderUnavailable("oidc_bad_document")
        _CACHE[self.issuer] = _Cached(document=document, fetched_at=time.monotonic())
        return document

    async def _keys(self, *, refresh: bool) -> dict:
        document = await self.discovery()
        entry = _CACHE[self.issuer]
        if entry.keys is None or refresh:
            raw = await self._get_json(document["jwks_uri"])
            keys = {}
            for item in raw.get("keys", []):
                if item.get("kid") and item.get("use", "sig") == "sig":
                    try:
                        keys[item["kid"]] = jwt.PyJWK.from_dict(item)
                    except jwt.exceptions.PyJWKError:
                        continue
            entry.keys = keys
        return entry.keys

    async def probe(self) -> ProbeResult:
        started = time.monotonic()
        try:
            refused = self.misconfiguration()
            if refused:
                raise ProviderUnavailable(refused)
            await self.discovery()
            await self._keys(refresh=True)
        except ProviderUnavailable as exc:
            return ProbeResult(False, int((time.monotonic() - started) * 1000), exc.reason)
        return ProbeResult(True, int((time.monotonic() - started) * 1000))

    # --- the flow ---

    async def start(self, redis) -> tuple[str, str]:
        """(authorization URL, browser binding value for the ffcore_oidc cookie)."""
        document = await self.discovery()
        state = secrets.token_urlsafe(32)
        nonce = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(48)
        binding = secrets.token_urlsafe(32)
        record = {"nonce": nonce, "verifier": verifier, "binding": _digest(binding)}
        await redis.set(f"ffcore:oidc:state:{_digest(state)}", json.dumps(record), ex=STATE_TTL_S)
        query = {
            "response_type": "code",
            "client_id": self.settings.oidc_client_id,
            "redirect_uri": self.settings.oidc_redirect_url,
            "scope": self.settings.oidc_scopes,
            "state": state,
            "nonce": nonce,
            "code_challenge": _b64(hashlib.sha256(verifier.encode()).digest()),
            "code_challenge_method": "S256",
        }
        return _with_query(document["authorization_endpoint"], query), binding

    async def abandon(self, redis, state: str) -> None:
        """The provider answered with an error: the state is used up (17-2 r2 MINOR-2)."""
        await redis.getdel(f"ffcore:oidc:state:{_digest(state)}")

    async def finish(self, redis, code: str, state: str, binding: str | None) -> dict:
        """The verified id_token claims for a callback, or OidcRejected/ProviderUnavailable."""
        raw = await redis.getdel(f"ffcore:oidc:state:{_digest(state)}")
        if raw is None:
            raise OidcRejected(400, "oidc_state_invalid", "oidc_state_unknown")
        record = json.loads(raw)
        if binding is None or not secrets.compare_digest(_digest(binding), record["binding"]):
            raise OidcRejected(400, "oidc_state_invalid", "oidc_state_other_browser")
        id_token = await self._exchange(code, record["verifier"])
        return await self.verify_id_token(id_token, nonce=record["nonce"])

    async def _exchange(self, code: str, verifier: str) -> str:
        document = await self.discovery()
        form = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": self.settings.oidc_redirect_url,
            "code_verifier": verifier,
            "client_id": self.settings.oidc_client_id,
        }
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        }
        if self.settings.oidc_client_secret is not None:
            # RFC 6749 2.3.1: both parts form-encoded before the Basic pair.
            secret = self.settings.oidc_client_secret.get_secret_value()
            pair = f"{quote_plus(self.settings.oidc_client_id)}:{quote_plus(secret)}"
            headers["Authorization"] = "Basic " + base64.b64encode(pair.encode()).decode()
        try:
            async with SafeOutboundClient(timeout=_TIMEOUT, settings=self.settings) as client:
                response = await client.request(
                    "POST", document["token_endpoint"], headers=headers, content=urlencode(form)
                )
        except EgressError as exc:
            raise ProviderUnavailable(exc.code) from None
        if response.status_code in (400, 401):
            # The provider refused the code (expired, reused, wrong verifier): the user's flow.
            raise OidcRejected(
                400, "oidc_code_invalid", f"oidc_token_endpoint_{response.status_code}"
            )
        if response.status_code != 200:
            raise ProviderUnavailable(f"oidc_http_{response.status_code}")
        try:
            id_token = response.json().get("id_token")
        except ValueError:
            raise ProviderUnavailable("oidc_bad_document") from None
        # access_token / refresh_token are dropped here: never stored, logged or returned.
        if not isinstance(id_token, str):
            raise OidcRejected(400, "oidc_token_invalid", "oidc_id_token_missing")
        return id_token

    async def verify_id_token(self, token: str, *, nonce: str | None) -> dict[str, Any]:
        """The one id_token verifier (also 15's widget exchange, with nonce=None)."""
        try:
            header = jwt.get_unverified_header(token)
        except jwt.exceptions.InvalidTokenError:  # DecodeError, a non-string kid, ...
            raise OidcRejected(400, "oidc_token_invalid", "oidc_token_malformed") from None
        alg = header.get("alg")
        if alg not in ALLOWED_ALGORITHMS:
            raise OidcRejected(400, "oidc_token_invalid", f"oidc_alg_refused_{alg}")
        kid = header.get("kid")
        if not isinstance(kid, str) or not kid:
            raise OidcRejected(400, "oidc_token_invalid", "oidc_kid_invalid")
        keys = await self._keys(refresh=False)
        if kid not in keys:
            keys = await self._keys(refresh=True)  # one refresh per token (key rotation)
        if kid not in keys:
            raise OidcRejected(400, "oidc_token_invalid", "oidc_kid_unknown")
        if keys[kid].key_type != _KEY_TYPE[alg[:2]]:
            raise OidcRejected(400, "oidc_token_invalid", "oidc_key_type_mismatch")
        try:
            claims = jwt.decode(
                token,
                keys[kid].key,
                algorithms=[alg],
                audience=self.settings.oidc_client_id,
                issuer=self.issuer,
                leeway=LEEWAY_S,
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
        except jwt.exceptions.ExpiredSignatureError:
            raise OidcRejected(400, "oidc_token_expired") from None
        except jwt.exceptions.InvalidAudienceError:
            raise OidcRejected(400, "oidc_audience_invalid") from None
        except jwt.exceptions.ImmatureSignatureError:
            raise OidcRejected(400, "oidc_token_invalid", "oidc_iat_future") from None
        except jwt.exceptions.InvalidIssuerError:
            raise OidcRejected(400, "oidc_token_invalid", "oidc_issuer_invalid") from None
        except jwt.exceptions.InvalidTokenError:
            raise OidcRejected(400, "oidc_token_invalid", "oidc_signature_or_claims") from None
        except (jwt.exceptions.PyJWTError, TypeError, ValueError):
            # e.g. an EC key of another curve: still a coded, audited refusal, never a 500.
            raise OidcRejected(400, "oidc_token_invalid", "oidc_key_unusable") from None
        sub = claims.get("sub")
        if not isinstance(sub, str) or not sub.strip():
            raise OidcRejected(400, "oidc_token_invalid", "oidc_sub_invalid")
        audiences = claims["aud"] if isinstance(claims["aud"], list) else [claims["aud"]]
        if len(audiences) > 1 and claims.get("azp") != self.settings.oidc_client_id:
            raise OidcRejected(400, "oidc_audience_invalid", "oidc_azp_invalid")
        if nonce is not None and not secrets.compare_digest(
            str(claims.get("nonce", "")).encode(), nonce.encode()
        ):
            raise OidcRejected(400, "oidc_nonce_mismatch")
        return claims

    def claims_to_user(self, claims: dict) -> tuple[DirectoryUser, dict]:
        """(DirectoryUser, audit flags). Groups: the OIDC_GROUPS_CLAIM list; a claim moved out
        of the token (Entra `_claim_names`) is 400 groups_claim_overflow; no claim at all is an
        empty set, flagged `groups_claim_absent` (K-17-0006 S2)."""
        name = self.settings.oidc_groups_claim
        flags: dict = {}
        if name not in claims and name in (claims.get("_claim_names") or {}):
            raise OidcRejected(400, "groups_claim_overflow")
        raw = claims.get(name)
        if raw is None:
            groups: frozenset[str] = frozenset()
            flags["groups_claim_absent"] = True
        elif isinstance(raw, list) and all(isinstance(g, str) for g in raw):
            groups = frozenset(g.strip() for g in raw if g.strip())
        else:
            raise OidcRejected(400, "oidc_token_invalid", "oidc_groups_not_a_list")
        email = claims.get("email")
        verified = claims.get("email_verified") is True
        if self.settings.oidc_require_email_verified and not verified:
            raise OidcRejected(403, "identity_email_unverified")
        if not verified:
            # Allowed for a new account only (OIDC_REQUIRE_EMAIL_VERIFIED=false); linking a
            # waiting account by email always needs a verified email (17-2 r2 MINOR-3).
            flags["email_unverified"] = True
        return (
            DirectoryUser(
                provider="oidc",
                external_id=str(claims["sub"]),
                email=email if isinstance(email, str) else None,
                full_name=claims.get("name") if isinstance(claims.get("name"), str) else None,
                groups=groups,
                active=True,
            ),
            flags,
        )


def _with_query(endpoint: str, query: dict) -> str:
    """The endpoint's own query (RFC 6749 3.1 allows one, e.g. Azure AD B2C ?p=<policy>) plus
    ours (17-2 r2 MINOR-4)."""
    parts = urlsplit(endpoint)
    merged = [*parse_qsl(parts.query, keep_blank_values=True), *query.items()]
    return urlunsplit(parts._replace(query=urlencode(merged)))


def get_oidc_provider(
    settings: Annotated[Settings, Depends(get_settings)],
) -> OidcProvider | None:
    """FastAPI dependency: the configured provider, or None when OIDC is off."""
    if not settings.oidc_enabled:
        return None
    return OidcProvider(settings)
