"""G01 scope enforcement bound to the real FastAPI application.

This is not a test double: :func:`install` wires a genuine HTTP dependency into
``api.app``, and the routes it guards refuse unauthenticated requests for real.

Rules enforced here
-------------------
* Identity comes only from a verified server-side session resolved by
  :class:`services.g01.identity.G01Authority`. No header, query parameter or
  body field is ever treated as identity or as a tenant selector.
* Deny by default: an unconfigured authority is a 503 (fail closed), an absent
  or invalid token is a 401, and an insufficient role is a 403.
* Resource-level authorization: a farm/plot named in a request body is checked
  against the actor's membership, never trusted as scope.
* Every decision is appended to the immutable hash-chained audit log.
"""
from __future__ import annotations

import os

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from services.g01.identity import (
    AuthenticationFailed,
    AuthorizationDenied,
    G01Authority,
    IdentityError,
    VerifiedActor,
)

_AUTHORITY: G01Authority | None = None


def allocate_authority_path() -> str:
    """The authorized authority allocation, or a refusal (GC-S09 §3L, GC-S10 §3).

    The application boundary must not silently initialize an arbitrary database.
    A configured path is honoured only when it is a **provisioned G01 allocation**:
    a private (0700), owned, canonical directory whose marker names this database,
    and a database file that is regular, owned, private and not a symlink. An
    existing configured database that this build never allocated is refused — that
    is Central's D04 defect, and also why a restored artifact cannot become live by
    pointing ``AGRISENCE_G01_DB`` at it.
    """
    from services.g01.identity import allocation_provenance, provision_allocation

    configured = os.environ.get("AGRISENCE_G01_DB")
    if configured:
        path = os.path.abspath(configured)
        if os.path.islink(path):
            raise IdentityError("a symlinked authority database path is refused")
        if os.path.exists(path):
            # provenance is required, never granted: an existing foreign database
            # is not adopted merely because it was configured.
            allocation_provenance(path)
            return path
        provision_allocation(path)
        return path
    from config.settings import BASE_DIR
    default = os.path.join(str(BASE_DIR), "data", "g01_authority.sqlite")
    if not os.path.exists(default):
        raise IdentityError(
            "no configured G01 authority database; refusing to create one implicitly")
    allocation_provenance(default)
    return default


def authority() -> G01Authority:
    """The process authority. Creating it never creates a principal."""
    global _AUTHORITY
    if _AUTHORITY is None:
        path = allocate_authority_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        _AUTHORITY = G01Authority(path)
    return _AUTHORITY


def reset_authority() -> None:
    """Test/host support only: drop the cached handle, not the database."""
    global _AUTHORITY
    _AUTHORITY = None


def _bearer(authorization: str | None) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="a bearer session token is required")
    return authorization.split(" ", 1)[1].strip()


def current_actor(request: Request,
                  authorization: str | None = Header(default=None)) -> VerifiedActor:
    """Resolve the caller to a verified actor — or refuse the request."""
    token = _bearer(authorization)
    try:
        actor = authority().resolve_session(token)
    except AuthenticationFailed as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    request.state.g01_actor = actor
    return actor


def require(permission: str, *, farm: str | None = None, plot: str | None = None):
    """Build a dependency that enforces one permission (deny by default)."""

    def dependency(actor: VerifiedActor = Depends(current_actor)) -> VerifiedActor:
        try:
            authority().require(actor, permission, farm=farm, plot=plot)
        except AuthorizationDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        return actor

    return dependency


def require_any(permission: str):
    """A dependency proving the permission is held *somewhere*, nothing more.

    Used for operations whose real scope is a resource resolved by the handler
    from the database; the handler binds the actor to that resource's own scope.
    """

    def dependency(actor: VerifiedActor = Depends(current_actor)) -> VerifiedActor:
        try:
            return authority().require_any(actor, permission)
        except AuthorizationDenied as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    return dependency


def require_farm(actor: VerifiedActor, permission: str, farm: str | None,
                 plot: str | None = None) -> VerifiedActor:
    """Check a body-declared farm/plot against membership (never trusted)."""
    if farm is None:
        raise HTTPException(status_code=422,
                            detail="this operation requires an explicit farm scope")
    try:
        authority().require(actor, permission, farm=farm, plot=plot)
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return actor


# --------------------------------------------------------------------------- #
# Governed identity routes
# --------------------------------------------------------------------------- #
router = APIRouter(prefix="/api/v1/g01", tags=["G01 Identity"])


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=512)


class EnrollIn(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=12, max_length=512)
    farm: str = Field(min_length=1, max_length=64)
    plot: str | None = Field(default=None, max_length=64)
    role: str = Field(pattern="^(OWNER|OPERATOR|VIEWER)$")


class MembershipIn(BaseModel):
    """GC-S17 CP03: an EXISTING user given a membership on the Owner's authority."""

    user_id: str = Field(min_length=1, max_length=128)
    farm: str = Field(min_length=1, max_length=64)
    plot: str | None = Field(default=None, max_length=64)
    role: str = Field(pattern="^(OWNER|OPERATOR|VIEWER)$")


class MembershipRoleIn(BaseModel):
    role: str = Field(pattern="^(OWNER|OPERATOR|VIEWER)$")


class DeviceIn(BaseModel):
    label: str = Field(min_length=1, max_length=128)


@router.post("/sessions")
def login(payload: LoginIn) -> dict:
    """Authenticate a human principal and open a revocable server-side session."""
    try:
        token = authority().authenticate(payload.username, payload.password)
    except AuthenticationFailed as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    return {"session_token": token, "token_type": "bearer",
            "audience": "human", "actuation_enabled": False}


@router.get("/me")
def me(actor: VerifiedActor = Depends(current_actor)) -> dict:
    return {"user_id": actor.user_id, "session_id": actor.session_id,
            "roles": sorted(actor.roles),
            "memberships": [{"farm": f, "plot": p, "role": r}
                            for (f, p, r) in actor.memberships]}


@router.delete("/sessions/current")
def logout(actor: VerifiedActor = Depends(current_actor)) -> dict:
    try:
        authority().revoke_session(actor, actor.session_id, reason="logout")
    except IdentityError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"status": "revoked", "session_id": actor.session_id}


@router.get("/me/capabilities")
def my_capabilities(actor: VerifiedActor = Depends(current_actor)) -> dict:
    """What this account may do, per scope, from the authority's own matrix (UX-CP02-A)."""
    return authority().capabilities(actor)


class PasswordChangeIn(BaseModel):
    """UX-CP02-A: the caller's own password change. Both values are secrets; neither is logged."""

    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=512)
    new_password: str = Field(min_length=12, max_length=512)


@router.post("/me/password")
def change_password(payload: PasswordChangeIn,
                    actor: VerifiedActor = Depends(current_actor)) -> dict:
    """Change the authenticated human's password, on G01's own authority.

    Authorization is the identity relationship itself: a session may only change the
    credential of the user it belongs to. There is no user id in the request, so there is
    no way to name someone else's account, and every other session of this user ends with
    the change (see `G01Authority.change_password`).
    """
    try:
        return authority().change_password(actor,
                                           current_password=payload.current_password,
                                           new_password=payload.new_password)
    except AuthenticationFailed as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except IdentityError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _identity_http_error(exc: IdentityError) -> HTTPException:
    """Domain refusal → the status a caller can act on.

    A stale revision is a conflict the caller can resolve by re-reading (409). Everything
    else the domain refuses here is a malformed or unknown entity (422) — and because
    authorization runs before any of these checks, an actor who may not touch a farm learns
    nothing about whether it exists.
    """
    message = str(exc)
    if "CONFLICT_REVISION" in message:
        return HTTPException(status_code=409, detail=message)
    if "no membership covering" in message or "may not" in message:
        # The domain authorizes per farm, and its refusal is uniform: an actor who may not
        # write farm-b learns exactly what an actor who may not write farm-a learns.
        return HTTPException(status_code=403, detail="this farm is not in the caller's scope")
    return HTTPException(status_code=422, detail=message)


class FarmIn(BaseModel):
    """UX-CP02-B: a farm's own record. `*` is refused by the domain, not by this schema."""

    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=1, max_length=120)
    timezone_name: str = Field(default="UTC", max_length=64)
    expected_revision: int | None = Field(default=None, ge=0)
    characteristics: dict | None = None


class PlotIn(BaseModel):
    """UX-CP02-B: a plot, and — for a greenhouse — the structure the grower declares."""

    model_config = ConfigDict(extra="forbid")

    label: str = Field(default="", max_length=120)
    environment: str = Field(max_length=16)
    expected_revision: int | None = Field(default=None, ge=0)
    characteristics: dict | None = None


@router.get("/farms")
def list_farms(actor: VerifiedActor = Depends(current_actor)) -> dict:
    """The farms this account may see, described only as far as the farm's record goes."""
    return authority().farms(actor)


@router.put("/farms/{farm_id}")
def put_farm(farm_id: str, payload: FarmIn,
             actor: VerifiedActor = Depends(current_actor)) -> dict:
    """Create or edit a farm's record (owner-only; describing a farm grants nothing)."""
    try:
        return authority().upsert_farm(actor, farm_id=farm_id, label=payload.label,
                                       timezone_name=payload.timezone_name,
                                       expected_revision=payload.expected_revision,
                                       characteristics=payload.characteristics)
    except IdentityError as exc:
        raise _identity_http_error(exc) from exc
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.put("/farms/{farm_id}/plots/{plot_id}")
def put_plot(farm_id: str, plot_id: str, payload: PlotIn,
             actor: VerifiedActor = Depends(current_actor)) -> dict:
    """Create or edit a plot, including a greenhouse's declared structure."""
    try:
        return authority().upsert_plot(actor, farm_id=farm_id, plot_id=plot_id,
                                       label=payload.label,
                                       environment=payload.environment,
                                       characteristics=payload.characteristics,
                                       expected_revision=payload.expected_revision)
    except IdentityError as exc:
        raise _identity_http_error(exc) from exc
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/users")
def enroll(payload: EnrollIn,
           actor: VerifiedActor = Depends(require("identity:enroll", farm="*"))) -> dict:
    try:
        user_id = authority().enroll_user(actor, username=payload.username,
                                          password=payload.password, farm=payload.farm,
                                          plot=payload.plot, role=payload.role)
    except IdentityError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"user_id": user_id, "role": payload.role, "farm": payload.farm}


@router.get("/users")
def list_team(farm: str | None = None, plot: str | None = None,
              actor: VerifiedActor = Depends(current_actor)) -> dict:
    """The people who may act in one scope. Read on the scope's own authority.

    UX-CP05-A: the account-creation screen needs to show what it created. The scope is a
    query parameter, the authority checks it, and no verifier or session is ever returned.
    """
    try:
        rows = authority().team(actor, farm=farm, plot=plot)
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except IdentityError as exc:
        raise _identity_http_error(exc) from exc
    return {"count": len(rows), "scope": {"farm": farm, "plot": plot},
            "memberships": rows}


@router.post("/memberships")
def assign_membership(payload: MembershipIn,
                      actor: VerifiedActor = Depends(require("membership:manage",
                                                             farm="*"))) -> dict:
    """Grant an existing user a membership. The scope is checked, never trusted."""
    try:
        return authority().assign_membership(actor, user_id=payload.user_id,
                                             farm=payload.farm, plot=payload.plot,
                                             role=payload.role)
    except IdentityError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/memberships/{membership_id}/role")
def change_membership_role(membership_id: str, payload: MembershipRoleIn,
                           actor: VerifiedActor = Depends(require("membership:manage",
                                                                  farm="*"))) -> dict:
    """Change a live membership's role, recording the previous role in the audit log."""
    try:
        return authority().change_membership_role(actor, membership_id,
                                                  role=payload.role)
    except IdentityError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/memberships/{membership_id}/revoke")
def revoke_membership(membership_id: str, reason: str = "revoked",
                      actor: VerifiedActor = Depends(require("membership:manage",
                                                             farm="*"))) -> dict:
    try:
        authority().revoke_membership(actor, membership_id, reason=reason)
    except IdentityError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"membership_id": membership_id, "revoked": True}


@router.post("/devices")
def register_device(payload: DeviceIn,
                    actor: VerifiedActor = Depends(require("device:manage", farm="*"))) -> dict:
    try:
        device_id, token = authority().register_device(actor, label=payload.label)
    except IdentityError as exc:
        # fail closed: no device credential is issuable from the application while
        # the authority is unbound from the F02/F04 lifecycle
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    # the plaintext device token is returned exactly once and never stored
    return {"device_id": device_id, "device_token": token, "domain": "device"}


class DeviceBindingIn(BaseModel):
    node_id: str = Field(min_length=1, max_length=128)
    farm: str = Field(min_length=1, max_length=64)
    plot: str | None = Field(default=None, max_length=64)
    authority_revision: int | None = None


@router.post("/devices/bindings")
def bind_device(payload: DeviceBindingIn,
                actor: VerifiedActor = Depends(require("device:manage", farm="*"))) -> dict:
    """Bind an existing device identity to a farm/plot (ownership only, no issuance)."""
    from services.g01 import device_authority

    try:
        return device_authority.grant_binding(actor, node_id=payload.node_id,
                                              farm=payload.farm, plot=payload.plot,
                                              authority_revision=payload.authority_revision)
    except device_authority.DeviceAuthorityRefused as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except IdentityError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/devices/bindings/{binding_id}/revoke")
def unbind_device(binding_id: str, reason: str = "revoked",
                  actor: VerifiedActor = Depends(require("device:manage", farm="*"))) -> dict:
    from services.g01 import device_authority

    try:
        return device_authority.revoke_binding(actor, binding_id, reason=reason)
    except device_authority.DeviceAuthorityRefused as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except IdentityError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


class CropSessionIn(BaseModel):
    farm: str = Field(min_length=1, max_length=64)
    plot: str | None = Field(default=None, max_length=64)
    crop: str = Field(min_length=1, max_length=96)


@router.post("/crops/sessions")
def create_crop_session(payload: CropSessionIn,
                        actor: VerifiedActor = Depends(require_any("crops:write"))) -> dict:
    """Persist a crop session inside the caller's authoritative scope."""
    try:
        return authority().create_crop_session(actor, farm=payload.farm,
                                               plot=payload.plot, crop=payload.crop)
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except IdentityError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/crops/sessions")
def list_crop_sessions(actor: VerifiedActor = Depends(require_any("crops:read"))) -> dict:
    sessions = authority().crop_sessions(actor)
    return {"count": len(sessions), "crop_sessions": sessions}


@router.get("/crops/sessions/{crop_session_id}")
def read_crop_session(crop_session_id: str,
                      actor: VerifiedActor = Depends(require_any("crops:read"))) -> dict:
    try:
        return authority().crop_session(actor, crop_session_id)
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except IdentityError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/crops/sessions/{crop_session_id}/close")
def close_crop_session(crop_session_id: str, reason: str = "ended",
                       actor: VerifiedActor = Depends(require_any("crops:write"))) -> dict:
    try:
        return authority().close_crop_session(actor, crop_session_id, reason=reason)
    except AuthorizationDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except IdentityError as exc:
        status_code = 404 if "unknown" in str(exc) else 409
        raise HTTPException(status_code=status_code, detail=str(exc)) from exc


@router.get("/audit")
def audit(actor: VerifiedActor = Depends(require("audit:read", farm="*"))) -> dict:
    authority_obj = authority()
    return {"chain_valid": authority_obj.verify_audit_chain(),
            "entries": authority_obj.audit_trail()}


def install(app) -> None:
    """Attach the governed identity routes to the application.

    The route objects are registered directly so that installation is
    deterministic and idempotent regardless of when it runs.
    """
    existing = set()
    for route in app.router.routes:
        path = getattr(route, "path", None)
        methods = getattr(route, "methods", None)
        if path and methods:
            existing.add((path, frozenset(methods)))
    for route in router.routes:
        key = (route.path, frozenset(route.methods or ()))
        if key in existing:
            continue
        app.router.routes.append(route)
        existing.add(key)
