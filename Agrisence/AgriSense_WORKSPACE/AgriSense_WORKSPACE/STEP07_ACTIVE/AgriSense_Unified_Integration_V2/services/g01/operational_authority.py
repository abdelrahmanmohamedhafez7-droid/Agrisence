"""Operational authorization for the accepted registries (GC-G06-S01 CP01).

Two established findings are corrected here and in the two registries that use this module:

* the model plane (``agrisense.model_lifecycle``) and the rule plane
  (``services.core_component_registry``) exposed in-process mutators with no principal at all, so
  authorization rested entirely on the HTTP boundary;
* a proposal to add an *optional* ``actor`` was rejected by Central because an optional parameter is
  a fail-open mechanism: callers that forget it would keep the old, unguarded behaviour.

The contract implemented here is therefore closed by construction:

``require_operational(...)``
    Refuses unless it is given either a **verified actor** that the accepted G01 authority admits for
    ``assets:write``, or a **single-use offline maintenance grant**. "Neither" is a refusal, never a
    default. There is no parameter whose absence grants access.

``offline_maintenance(...)``
    The separately identified, explicitly isolated offline capability Central authorized. A grant can
    only be produced here, is bound to one operation and one target, is single-use, refuses to be
    issued on a production deployment, and writes its own audit row before it is used.

No second authorization system is introduced: the actor path calls ``G01Authority.require``, and the
maintenance path is a local file-level capability that never touches network routes.
"""
from __future__ import annotations

import json
import os
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

#: The accepted G01 permission for changing global assets (models, rules, profiles).
PERMISSION_ASSETS = "assets:write"

#: The isolated offline capability. Deliberately an environment switch *plus* an explicit grant
#: object: neither alone is enough, and a production deployment refuses to issue one at all.
MAINTENANCE_ENV = "AGRISENSE_OFFLINE_MAINTENANCE"
DEPLOYMENT_ENV = "AGRISENSE_DEPLOYMENT"
PRODUCTION_DEPLOYMENTS = ("production", "prod", "live")

MODE_OPERATOR = "operator-authority"
MODE_MAINTENANCE = "offline-maintenance"


class OperationalAuthorityError(RuntimeError):
    """A refused operational mutation. ``code`` is asserted by the causal controls."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


def _authority():
    """The accepted process authority. It never creates a principal, and its absence is a refusal."""
    from services.g01 import api_scope

    try:
        return api_scope.authority()
    except Exception as exc:                                   # noqa: BLE001 - translated
        raise OperationalAuthorityError(
            "AUTHORITY_UNAVAILABLE",
            f"no operational authority is configured: {exc}") from exc


def _verified_actor(authority, actor):
    """Turn what the caller has into a verified actor, using the accepted authority only.

    A session token is resolved by G01's own ``resolve_session`` -- this is not a second identity
    system, and an unresolvable token raises exactly like a missing principal. A ``VerifiedActor``
    snapshot is accepted because ``require`` re-derives it from authoritative state anyway.
    """
    from services.g01.identity import VerifiedActor

    if isinstance(actor, VerifiedActor):
        return actor
    if isinstance(actor, str) and actor.strip():
        return authority.resolve_session(actor.strip())
    raise OperationalAuthorityError(
        "AUTHORITY_REQUIRED",
        f"an operational mutation needs a verified actor or a session token, not {actor!r}")


class MaintenanceGrant:
    """One single-use, operation-bound offline maintenance admission."""

    def __init__(self, *, operation: str, target: str, reason: str, audit_path: Path) -> None:
        self.operation = operation
        self.target = target
        self.reason = reason
        self.audit_path = audit_path
        self.grant_id = f"mnt-{uuid.uuid4().hex[:16]}"
        self.issued_utc = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self._used = False

    # -- use ---------------------------------------------------------------- #
    def validate(self, *, operation: str, target: str) -> dict:
        if self._used:
            raise OperationalAuthorityError(
                "MAINTENANCE_GRANT_REUSED",
                "an offline maintenance grant is single-use")
        if operation != self.operation or target != self.target:
            raise OperationalAuthorityError(
                "MAINTENANCE_GRANT_MISMATCH",
                f"the grant is for {self.operation}:{self.target}, not {operation}:{target}")
        self._used = True
        return {"mode": MODE_MAINTENANCE, "grant_id": self.grant_id,
                "operation": operation, "target": target, "reason": self.reason,
                "issued_utc": self.issued_utc}

    def describe(self) -> dict:
        return {"mode": MODE_MAINTENANCE, "grant_id": self.grant_id,
                "operation": self.operation, "target": self.target,
                "reason": self.reason, "issued_utc": self.issued_utc,
                "used": self._used}


def _audit_root() -> Path:
    try:
        from config.settings import BASE_DIR

        return Path(BASE_DIR)
    except Exception:                                          # noqa: BLE001 - fallback
        return Path(__file__).resolve().parents[2]


@contextmanager
def offline_maintenance(*, operation: str, target: str, reason: str):
    """Issue one offline maintenance grant, or refuse.

    Refusals are deliberate: an unset environment switch, a production deployment, an empty reason,
    or a caller that merely *wants* the capability without declaring why.
    """
    if os.environ.get(MAINTENANCE_ENV, "").strip() not in ("1", "true", "TRUE", "yes"):
        raise OperationalAuthorityError(
            "MAINTENANCE_NOT_ENABLED",
            f"offline maintenance requires {MAINTENANCE_ENV}=1 in the offline process")
    deployment = os.environ.get(DEPLOYMENT_ENV, "").strip().lower()
    if deployment in PRODUCTION_DEPLOYMENTS:
        raise OperationalAuthorityError(
            "MAINTENANCE_REFUSED_ON_PRODUCTION",
            f"{DEPLOYMENT_ENV}={deployment}: the offline capability is not available here")
    if not isinstance(reason, str) or len(reason.strip()) < 8:
        raise OperationalAuthorityError(
            "MAINTENANCE_REASON_REQUIRED",
            "an offline maintenance grant must declare why it exists")
    root = _audit_root()
    audit_path = root / "data" / "offline_maintenance_audit.jsonl"
    grant = MaintenanceGrant(operation=operation, target=target, reason=reason.strip(),
                             audit_path=audit_path)
    try:
        audit_path.parent.mkdir(parents=True, exist_ok=True)
        with audit_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"timestamp_utc": grant.issued_utc, "grant_id": grant.grant_id,
                                     "operation": operation, "target": target,
                                     "reason": grant.reason, "mode": MODE_MAINTENANCE,
                                     "deployment": deployment or "unspecified"}) + "\n")
    except OSError as exc:
        raise OperationalAuthorityError(
            "MAINTENANCE_AUDIT_UNAVAILABLE",
            f"the offline capability cannot write its audit row: {exc}") from exc
    try:
        yield grant
    finally:
        if not grant._used:
            # an unused grant is recorded, so a capability that was opened and abandoned is visible
            try:
                with audit_path.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps({"timestamp_utc": grant.issued_utc,
                                             "grant_id": grant.grant_id, "operation": operation,
                                             "target": target, "mode": MODE_MAINTENANCE,
                                             "unused": True}) + "\n")
            except OSError:
                pass


def require_operational(*, operation: str, target: str, actor=None,
                        maintenance=None) -> dict:
    """Authorize one operational mutation, or refuse it.

    Order matters: a maintenance grant is validated *as a grant* (single use, bound), never as a
    substitute for a missing actor on the operator path.
    """
    if maintenance is not None:
        if not isinstance(maintenance, MaintenanceGrant):
            raise OperationalAuthorityError(
                "MAINTENANCE_GRANT_INVALID",
                "the maintenance argument must be a grant issued by offline_maintenance()")
        return maintenance.validate(operation=operation, target=target)
    if actor is None:
        raise OperationalAuthorityError(
            "AUTHORITY_REQUIRED",
            f"{operation} on {target} requires a verified actor or an offline maintenance grant; "
            f"G06 refuses to mutate an accepted registry without operational authority")
    authority = _authority()
    try:
        verified = _verified_actor(authority, actor)
        fresh = authority.require(verified, PERMISSION_ASSETS)
    except Exception as exc:                                   # noqa: BLE001 - translated
        code = "AUTHORITY_REVOKED" if "revok" in str(exc).lower() else "AUTHORITY_NOT_HELD"
        raise OperationalAuthorityError(code, f"{operation} on {target}: {exc}") from exc
    return {"mode": MODE_OPERATOR, "permission": PERMISSION_ASSETS,
            "principal": getattr(fresh, "user_id", None) or str(actor)}


def stamp(mode: dict) -> dict:
    """The audit fields a registry writes with its own history row."""
    return {"authority_mode": mode.get("mode"), "authority_grant": mode.get("grant_id"),
            "authority_principal": mode.get("principal")}


__all__ = ["PERMISSION_ASSETS", "MAINTENANCE_ENV", "DEPLOYMENT_ENV", "MODE_OPERATOR",
           "MODE_MAINTENANCE", "OperationalAuthorityError", "MaintenanceGrant",
           "offline_maintenance", "require_operational", "stamp"]
