"""Caller identity: `resolve_actor()` is the single verification point (CONTRACTS C2).

03b provides the internal service account (`SERVICE_TOKEN`) and `X-On-Behalf-Of` tokens.
03a (user session) and 03c (API keys) add credential resolvers through
`register_credential_resolver`; the verification rules below stay in this one function.
"""

import hmac
import uuid
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

import jwt
from fastapi import Depends, Request

from ffcore.core.config import Settings, get_settings
from ffcore.core.errors import ApiError

OBO_HEADER = "X-On-Behalf-Of"
OBO_MAX_LIFETIME_S = 300
OBO_ALGORITHM = "HS256"
_REQUIRED_CLAIMS = ("sub", "project_id", "aud", "exp", "iat")

ActorType = Literal["user", "api_key", "system"]


@dataclass(frozen=True)
class Actor:
    actor_type: ActorType
    actor_id: str
    project_id: str | None = None
    # True when a service account acts for this user through X-On-Behalf-Of.
    via_service: bool = False
    scopes: frozenset[str] = field(default_factory=frozenset)
    # (03c) The role an API key's own searches run under (B7). None for every other actor: a
    # user (also one reached through impersonate) is checked by project membership.
    acl_role: str | None = None
    # (03c) The API key that impersonated this user; audit trail only, never an authority.
    via_key_id: str | None = None
    # (15) The widget channel whose session token this user came with; its calls are limited
    # to that channel's chat (channels/scope.py) and its runs carry channel=widget.
    channel_id: str | None = None

    @property
    def may_impersonate(self) -> bool:
        # The service account, or (03c) an API key with the `impersonate` scope.
        return (self.actor_type == "system" and self.actor_id == "service") or (
            self.actor_type == "api_key" and "impersonate" in self.scopes
        )


SERVICE_ACTOR = Actor(actor_type="system", actor_id="service")

CredentialResolver = Callable[[Request, Settings], Awaitable[Actor | None]]


@dataclass(frozen=True)
class OnBehalfOfClaims:
    sub: str
    project_id: str
    aud: str
    iat: int
    exp: int
    jti: str


class OnBehalfOfError(ApiError):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        error_type = "authentication_error" if status_code == 401 else "permission_error"
        super().__init__(status_code, error_type, code, message)


def _bearer(request: Request) -> str | None:
    scheme, _, value = request.headers.get("authorization", "").partition(" ")
    return value.strip() if scheme.lower() == "bearer" and value.strip() else None


async def _service_token_resolver(request: Request, settings: Settings) -> Actor | None:
    token = _bearer(request)
    if token is None:
        return None
    expected = settings.service_token.get_secret_value()
    if hmac.compare_digest(token.encode(), expected.encode()):
        return SERVICE_ACTOR
    return None


_resolvers: list[CredentialResolver] = [_service_token_resolver]


def register_credential_resolver(resolver: CredentialResolver) -> None:
    if resolver not in _resolvers:
        _resolvers.append(resolver)


def unregister_credential_resolver(resolver: CredentialResolver) -> None:
    if resolver is not _service_token_resolver and resolver in _resolvers:
        _resolvers.remove(resolver)


def service_authorization(settings: Settings) -> dict[str, str]:
    """Header an internal service sends to authenticate as the service account (04a worker →
    POST /internal/embed). Kept here so the token is read in this module only (C2)."""
    return {"Authorization": f"Bearer {settings.service_token.get_secret_value()}"}


def sign_on_behalf_of(
    *,
    user_id: str,
    project_id: str,
    audience: str | Sequence[str],
    settings: Settings,
    now: datetime | None = None,
    ttl_s: int = OBO_MAX_LIFETIME_S,
) -> str:
    """Sign a fresh token for one call; callers re-sign on every tool/service call (C3).

    `audience` may be a list (05a, K-05a-0002 S3): a forward_user tool call carries
    [<tool_key>, obo_audience], so the tool it was cut for and the backend behind it accept
    it, and any other tool refuses it (audience_mismatch)."""
    if not 0 < ttl_s <= OBO_MAX_LIFETIME_S:
        raise ValueError(f"on-behalf-of lifetime must be 1..{OBO_MAX_LIFETIME_S} s")
    if isinstance(audience, str):
        if not audience:
            raise ValueError("on-behalf-of audience is required")
    else:
        audience = list(audience)
        if not audience or not all(isinstance(a, str) and a for a in audience):
            raise ValueError("on-behalf-of audience is required")
    issued = now or datetime.now(UTC)
    claims = {
        "sub": user_id,
        "project_id": project_id,
        "aud": audience,
        "iat": int(issued.timestamp()),
        "exp": int((issued + timedelta(seconds=ttl_s)).timestamp()),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(claims, settings.obo_jwt_secret.get_secret_value(), algorithm=OBO_ALGORITHM)


def unverified_on_behalf_of_claims(token: str) -> dict:
    """The claims of an on-behalf-of token WITHOUT verifying it (05a, K-05a-0002 S3).

    For FFCore's own MCP services, which hold no signing key and relay the token unchanged to
    the backend: they read `aud`, `exp` and `project_id` to refuse a token cut for another tool
    early and to build the backend URL. Never an authentication decision: the backend verifies
    the same token in resolve_actor. Kept in this module so that all token handling is here (C2).
    """
    try:
        return jwt.decode(token, options={"verify_signature": False})
    except jwt.PyJWTError:
        raise OnBehalfOfError(401, "invalid_token", "Token is invalid.") from None


def verify_on_behalf_of(
    token: str, *, audience: str, settings: Settings, now: datetime | None = None
) -> OnBehalfOfClaims:
    """Verify signature, audience, required claims and the 5-minute lifetime.

    Expired, malformed or over-long tokens are 401; a valid token for another audience is 403.
    """
    try:
        claims = jwt.decode(
            token,
            settings.obo_jwt_secret.get_secret_value(),
            algorithms=[OBO_ALGORITHM],
            audience=audience,
            # Time checks run below against an injectable clock; PyJWT checks the rest.
            options={
                "require": list(_REQUIRED_CLAIMS),
                "verify_exp": False,
                "verify_iat": False,
                "verify_nbf": False,
            },
        )
    except jwt.InvalidAudienceError:
        raise OnBehalfOfError(403, "audience_mismatch", "Token audience mismatch.") from None
    except jwt.MissingRequiredClaimError:
        raise OnBehalfOfError(401, "invalid_token", "Token is missing a required claim.") from None
    except jwt.PyJWTError:
        raise OnBehalfOfError(401, "invalid_token", "Token is invalid.") from None

    try:
        iat, exp = int(claims["iat"]), int(claims["exp"])
    except (TypeError, ValueError):
        raise OnBehalfOfError(401, "invalid_token", "Token times are invalid.") from None
    if not isinstance(claims["sub"], str) or not isinstance(claims["project_id"], str):
        raise OnBehalfOfError(401, "invalid_token", "Token subject is invalid.")
    if exp - iat > OBO_MAX_LIFETIME_S or exp <= iat:
        raise OnBehalfOfError(401, "token_lifetime_exceeded", "Token lifetime exceeds 5 minutes.")
    current = int((now or datetime.now(UTC)).timestamp())
    if current >= exp:
        raise OnBehalfOfError(401, "token_expired", "Token has expired.")
    if iat > current + 30:
        raise OnBehalfOfError(401, "invalid_token", "Token is issued in the future.")
    return OnBehalfOfClaims(
        sub=claims["sub"],
        project_id=claims["project_id"],
        aud=audience,
        iat=iat,
        exp=exp,
        jti=str(claims.get("jti", "")),
    )


# --- Console session tokens (03a); the cookie and resolver are in core/session.py ---

SESSION_AUDIENCE = "ffcore-session"


@dataclass(frozen=True)
class SessionClaims:
    user_id: str
    token_version: int


def issue_session_token(
    user_id: str, token_version: int, settings: Settings, now: datetime | None = None
) -> str:
    """HS256 with SECRET_KEY (not the OBO key); `tv` is the user's token_version."""
    issued = now or datetime.now(UTC)
    claims = {
        "sub": user_id,
        "tv": token_version,
        "aud": SESSION_AUDIENCE,
        "iat": int(issued.timestamp()),
        "exp": int((issued + timedelta(seconds=settings.session_ttl_s)).timestamp()),
    }
    return jwt.encode(claims, settings.secret_key.get_secret_value(), algorithm=OBO_ALGORITHM)


def verify_session_token(token: str, settings: Settings) -> SessionClaims | None:
    """None for any invalid, expired or foreign token: the caller is then unauthenticated."""
    try:
        claims = jwt.decode(
            token,
            settings.secret_key.get_secret_value(),
            algorithms=[OBO_ALGORITHM],
            audience=SESSION_AUDIENCE,
            options={"require": ["sub", "tv", "aud", "iat", "exp"]},
        )
    except jwt.PyJWTError:
        return None
    if not isinstance(claims["sub"], str) or not isinstance(claims["tv"], int):
        return None
    return SessionClaims(user_id=claims["sub"], token_version=claims["tv"])


# --- Widget tokens (15, K-15-0003 S2/S6 A): kept here so C2's single decode point holds ---

WIDGET_INTRANET_AUDIENCE = "ffcore-widget"
WIDGET_INTRANET_MAX_LIFETIME_S = 300
WIDGET_SESSION_AUDIENCE = "ffcore-widget-session"
WIDGET_SESSION_TTL_S = 900
_WIDGET_CLOCK_SKEW_S = 30


class WidgetTokenRefused(Exception):
    """A refused intranet token; `reason` goes to the audit row, never to the response."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class WidgetIntranetClaims:
    email: str
    sub: str | None
    jti: str
    ttl_s: int  # seconds until `exp`: the replay key lives exactly that long


@dataclass(frozen=True)
class WidgetSessionClaims:
    user_id: str
    token_version: int
    channel_id: str
    project_id: str


def verify_widget_intranet_token(
    token: str, key: str, channel_id: str, now: datetime | None = None
) -> WidgetIntranetClaims:
    """The kurum's intranet token for one widget channel: HS256 with the channel's own key,
    `iss` = channel id, `aud` = ffcore-widget, `exp - iat` at most 300 s, `email` and `jti`.
    Any other algorithm (none, RS*, HS384/512) is refused before the signature is checked."""
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError:
        raise WidgetTokenRefused("widget_token_malformed") from None
    if header.get("alg") != OBO_ALGORITHM:
        raise WidgetTokenRefused("widget_token_alg_refused")
    try:
        claims = jwt.decode(
            token,
            key,
            algorithms=[OBO_ALGORITHM],
            audience=WIDGET_INTRANET_AUDIENCE,
            issuer=channel_id,
            options={
                "require": ["iss", "aud", "iat", "exp", "jti"],
                "verify_exp": False,
                "verify_iat": False,
            },
        )
    except jwt.InvalidAudienceError:
        raise WidgetTokenRefused("widget_token_audience") from None
    except jwt.InvalidIssuerError:
        raise WidgetTokenRefused("widget_token_issuer") from None
    except jwt.MissingRequiredClaimError:
        raise WidgetTokenRefused("widget_token_claims") from None
    except jwt.InvalidSignatureError:
        raise WidgetTokenRefused("widget_token_signature") from None
    except jwt.PyJWTError:
        raise WidgetTokenRefused("widget_token_malformed") from None
    try:
        iat, exp = int(claims["iat"]), int(claims["exp"])
    except (TypeError, ValueError):
        raise WidgetTokenRefused("widget_token_claims") from None
    if exp <= iat or exp - iat > WIDGET_INTRANET_MAX_LIFETIME_S:
        raise WidgetTokenRefused("widget_token_lifetime")
    current = int((now or datetime.now(UTC)).timestamp())
    if current >= exp + _WIDGET_CLOCK_SKEW_S:
        raise WidgetTokenRefused("widget_token_expired")
    if iat > current + _WIDGET_CLOCK_SKEW_S:
        raise WidgetTokenRefused("widget_token_iat_future")
    email, jti, sub = claims.get("email"), claims["jti"], claims.get("sub")
    if not isinstance(email, str) or "@" not in email or not email.strip():
        raise WidgetTokenRefused("widget_token_email")
    if not isinstance(jti, str) or not jti.strip() or len(jti) > 200:
        raise WidgetTokenRefused("widget_token_claims")
    return WidgetIntranetClaims(
        email=email.strip(),
        sub=sub if isinstance(sub, str) else None,
        jti=jti,
        ttl_s=max(exp + _WIDGET_CLOCK_SKEW_S - current, 1),
    )


def issue_widget_session_token(
    user_id: str,
    token_version: int,
    channel_id: str,
    project_id: str,
    settings: Settings,
    now: datetime | None = None,
) -> str:
    """The widget's own bearer (HS256 SECRET_KEY, its own audience): never a console session."""
    issued = now or datetime.now(UTC)
    claims = {
        "sub": user_id,
        "tv": token_version,
        "cid": channel_id,
        "pid": project_id,
        "aud": WIDGET_SESSION_AUDIENCE,
        "iat": int(issued.timestamp()),
        "exp": int((issued + timedelta(seconds=WIDGET_SESSION_TTL_S)).timestamp()),
    }
    return jwt.encode(claims, settings.secret_key.get_secret_value(), algorithm=OBO_ALGORITHM)


def verify_widget_session_token(token: str, settings: Settings) -> WidgetSessionClaims | None:
    """None for any invalid, expired or foreign token (the caller is then unauthenticated)."""
    try:
        claims = jwt.decode(
            token,
            settings.secret_key.get_secret_value(),
            algorithms=[OBO_ALGORITHM],
            audience=WIDGET_SESSION_AUDIENCE,
            options={"require": ["sub", "tv", "cid", "pid", "aud", "iat", "exp"]},
        )
    except jwt.PyJWTError:
        return None
    values = (claims["sub"], claims["cid"], claims["pid"])
    if not all(isinstance(v, str) for v in values) or not isinstance(claims["tv"], int):
        return None
    return WidgetSessionClaims(
        user_id=claims["sub"],
        token_version=claims["tv"],
        channel_id=claims["cid"],
        project_id=claims["pid"],
    )


async def _audit_impersonation_denied(
    request: Request, actor: Actor | None, detail: dict | None = None, *, settings=None
) -> None:
    from ffcore.core.audit import record_impersonation_denied

    await record_impersonation_denied(request, actor, detail, settings=settings)


def _impersonation_denied() -> ApiError:
    # No project name or id in the body (K-03c-0006); the reason is in the audit row.
    return ApiError(
        403, "permission_error", "impersonation_denied", "This credential may not act for a user."
    )


async def resolve_actor(
    request: Request, settings: Annotated[Settings, Depends(get_settings)]
) -> Actor:
    actor: Actor | None = None
    for resolver in list(_resolvers):
        actor = await resolver(request, settings)
        if actor is not None:
            break

    obo_token = request.headers.get(OBO_HEADER)
    if obo_token:
        key = actor if actor is not None and actor.actor_type == "api_key" else None
        if key is not None and not key.may_impersonate:
            # (03c, K-03c-0006) An API key fails loud; the service and session paths below
            # keep "ignored + audited".
            await _audit_impersonation_denied(
                request, key, {"reason": "scope_missing"}, settings=settings
            )
            raise _impersonation_denied()
        if actor is not None and actor.may_impersonate:
            claims = verify_on_behalf_of(
                obo_token, audience=settings.obo_audience, settings=settings
            )
            if key is not None and claims.project_id != key.project_id:
                # A key acts only inside its own project; the service account is not bound.
                await _audit_impersonation_denied(
                    request,
                    key,
                    {"reason": "obo_project_scope", "token_project_id": claims.project_id},
                    settings=settings,
                )
                raise _impersonation_denied()
            actor = Actor(
                actor_type="user",
                actor_id=claims.sub,
                project_id=claims.project_id,
                via_service=True,
                via_key_id=key.actor_id if key is not None else None,
            )
        else:
            # Ignored, not silently: a rejected impersonation is an audit event (R2.5), at most
            # one per caller, address and minute (FOLLOWUP-125).
            await _audit_impersonation_denied(request, actor, settings=settings)

    if actor is None:
        raise ApiError(401, "authentication_error", "unauthenticated", "Authentication required.")
    request.state.actor = actor
    return actor


# --- Authorization (03a): role and access mode, checked after resolve_actor ---

# Ascending: user < analyst < developer < admin (brief 03 R2.4).
ROLE_ORDER = ("user", "analyst", "developer", "admin")


@dataclass(frozen=True)
class Grant:
    role: str
    access: str
    is_superadmin: bool


class RoleRequirement:
    """FastAPI dependency: the caller holds at least `min_role`; with `write=True` also `edit`.

    `scope="project"` reads `project_id` from the path; `scope="tenant"` needs a superadmin;
    `scope="anywhere"` (10-7) takes the highest role over the caller's projects, as the console
    menu does.
    A denial is written to the audit trail (detached) before the 403. The `write` attribute is
    what the CI scan looks for on every mutation route (brief 03 acceptance).
    """

    def __init__(
        self, min_role: str, *, write: bool, scope: Literal["project", "tenant", "anywhere"]
    ):
        if min_role not in ROLE_ORDER:
            raise ValueError(f"unknown role {min_role!r}")
        self.min_role = min_role
        self.write = write
        self.scope = scope

    async def __call__(self, request: Request, actor: Annotated[Actor, Depends(resolve_actor)]):
        project_id = request.path_params.get("project_id") if self.scope == "project" else None
        return await authorize(request, actor, project_id, self)


async def authorize(
    request: Request, actor: Actor, project_id: str | None, need: RoleRequirement
) -> Actor:
    """The check behind RoleRequirement, for routes whose project comes from elsewhere (query)."""
    if need.scope == "anywhere":
        grant, code = await _highest_grant(actor)
    else:
        grant, code = await _grant(actor, project_id)
    if grant is not None and code is None:
        if ROLE_ORDER.index(grant.role) < ROLE_ORDER.index(need.min_role):
            code = "insufficient_role"
        elif need.write and grant.access != "edit":
            code = "read_only_access"
    if code in HIDDEN_PROJECT:
        # A project the caller cannot see answers exactly like a missing one (FOLLOWUP-103,
        # decision A): same status, same body. The real reason stays in the audit row.
        error = ApiError(404, "not_found_error", "project_not_found", "Project not found.")
        await _audit_denied(
            request, actor, project_id, "project_not_found", need, error, reason=code
        )
        raise error
    if code is not None:
        message = {
            "read_only_access": "Your access mode is read-only.",
            "obo_project_scope": "A call on behalf of a user is limited to the token's project.",
        }.get(code, "Your role does not allow this.")
        error = ApiError(403, "permission_error", code, message)
        await _audit_denied(request, actor, project_id, code, need, error)
        raise error
    request.state.grant = grant
    # replace(): every other field (scopes, 03c acl_role and via_key_id) stays as resolved.
    return replace(actor, project_id=str(project_id) if project_id else actor.project_id)


def require_role(min_role: str, *, write: bool = False) -> RoleRequirement:
    """Project-scoped check (brief: require_role(project_id, min_role, write))."""
    return RoleRequirement(min_role, write=write, scope="project")


def require_superadmin(*, write: bool = False) -> RoleRequirement:
    """Tenant-level check (users, providers, catalog, unscoped audit)."""
    return RoleRequirement("admin", write=write, scope="tenant")


def require_role_anywhere(min_role: str) -> RoleRequirement:
    """Installation-level reads (10-7): the role in at least one project, or a superadmin."""
    return RoleRequirement(min_role, write=False, scope="anywhere")


# Internal reasons for "this project does not exist for you"; both answer 404 project_not_found.
HIDDEN_PROJECT = ("no_project", "not_member")


async def _grant(actor: Actor, project_id: str | None) -> tuple[Grant | None, str | None]:
    """The caller's role and access for the project (or tenant). (grant, None) or (None, code).

    `no_project` and `not_member` are internal reasons, never sent to the caller (HIDDEN_PROJECT).
    """
    from sqlalchemy import select

    from ffcore.core import db
    from ffcore.models.identity import Project, ProjectMember, User

    if actor.actor_type != "user":
        return None, "insufficient_role"
    try:
        user_id = uuid.UUID(actor.actor_id)
        project_uuid = uuid.UUID(project_id) if project_id else None
    except ValueError:
        return None, "insufficient_role" if project_id is None else "no_project"
    # The project in an X-On-Behalf-Of token bounds the whole call (K-03a-0007, decision A):
    # no tenant administration and no other project, whatever the user may do in the console.
    if actor.via_service and (project_uuid is None or actor.project_id != str(project_uuid)):
        return None, "obo_project_scope"

    async with db.session_scope() as session:
        user = await session.scalar(
            select(User).where(User.id == user_id, User.deleted_at.is_(None), User.is_active)
        )
        if user is None:
            return None, "insufficient_role"
        if project_uuid is not None:
            live = await session.scalar(
                select(Project.id).where(Project.id == project_uuid, Project.deleted_at.is_(None))
            )
            if live is None:
                return None, "no_project"
        # Superadmin rights belong to the console session; under OBO only membership counts.
        if user.is_superadmin and not actor.via_service:
            return Grant("admin", user.superadmin_access or "read", True), None
        if project_uuid is None:
            return None, "insufficient_role"
        member = await session.scalar(
            select(ProjectMember).where(
                ProjectMember.project_id == project_uuid, ProjectMember.user_id == user_id
            )
        )
    if member is None:
        return None, "not_member"
    return Grant(member.role, member.access, False), None


async def _highest_grant(actor: Actor) -> tuple[Grant | None, str | None]:
    """A superadmin, or the membership with the highest role (GET /auth/me's rule)."""
    from sqlalchemy import select

    from ffcore.core import db
    from ffcore.models.identity import Project, ProjectMember, User

    grant, code = await _grant(actor, None)
    if grant is not None or code != "insufficient_role" or actor.actor_type != "user":
        return grant, code
    async with db.session_scope() as session:
        members = (
            await session.scalars(
                select(ProjectMember)
                .join(Project, Project.id == ProjectMember.project_id)
                .join(User, User.id == ProjectMember.user_id)
                .where(
                    ProjectMember.user_id == uuid.UUID(actor.actor_id),
                    Project.deleted_at.is_(None),
                    User.deleted_at.is_(None),
                    User.is_active,
                )
            )
        ).all()
    if not members:
        return None, "insufficient_role"
    top = max(members, key=lambda m: ROLE_ORDER.index(m.role))
    return Grant(top.role, top.access, False), None


async def project_grant(actor: Actor, project_id: str) -> tuple[Grant | None, str | None]:
    """The user's role and access in a project, for a caller with no console request (15-2: a
    chat channel's approval button, decided through 07's own rules). (grant, None) or
    (None, code); the internal codes `no_project` / `not_member` are the caller's to map.

    Superadmin rights belong to the console session, so outside it only membership counts:
    the same rule as an X-On-Behalf-Of call bounded to this project (K-03a-0007)."""
    bounded = Actor(
        actor_type=actor.actor_type,
        actor_id=actor.actor_id,
        project_id=project_id,
        via_service=True,
    )
    return await _grant(bounded, project_id)


async def _audit_denied(
    request: Request,
    actor: Actor,
    project_id: str | None,
    code: str,
    need: RoleRequirement,
    error: ApiError,
    *,
    reason: str | None = None,
) -> None:
    """One `denied` row per refusal (FOLLOWUP-203, decision A). Inside an @audited endpoint
    the decorator writes it, about its own resource, with this reason merged in (`error`
    carries it there); a refusal before the endpoint (the route's RoleRequirement) has no
    decorator and gets this `route` row."""
    from ffcore.core.audit import AuditEntry, request_context, write_event_detached

    route = request.scope.get("route")
    after = {
        "method": request.method,
        "path": getattr(route, "path", request.url.path),
        "code": code,
        "min_role": need.min_role,
        "write": need.write,
    }
    if reason is not None:
        after["reason"] = reason
    if getattr(request.state, "audited_endpoint", False):
        error.audit_detail = after
        return
    request_id, ip = request_context(request)
    try:
        valid_project = str(uuid.UUID(project_id)) if project_id else None
    except ValueError:
        valid_project = None
    await write_event_detached(
        AuditEntry(
            action=getattr(route, "name", request.url.path),
            resource_type="route",
            outcome="denied",
            actor_type=actor.actor_type,
            actor_id=actor.actor_id,
            project_id=valid_project,
            after=after,
            request_id=request_id,
            ip=ip,
            via_key_id=actor.via_key_id,
        )
    )
