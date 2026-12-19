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
import secrets
import threading
import time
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

#: An issued grant is only valid inside the process that issued it, and only while it is the *same*
#: object. This sentinel is the issuance identity: it is never exported, so a caller cannot mint one.
_ISSUER = object()
#: Grants this process has issued and not yet consumed or abandoned.
_ISSUED: dict[str, "MaintenanceGrant"] = {}
_ISSUE_LOCK = threading.Lock()
_CONSUME_LOCK = threading.Lock()

#: An issued capability expires on its own. A grant that waited is not a grant that still counts.
GRANT_TTL_S = 900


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
    """One single-use, operation-bound offline maintenance admission.

    GC-G06-S01 R1 (Central reproduction): a *directly constructed* ``MaintenanceGrant`` used to pass
    ``require_operational``. A capability that a caller can build is not a capability, so issuance is
    now an identity, not a shape:

    * the constructor is internal to :func:`offline_maintenance`; a caller-built instance is
      **unissued** and refuses;
    * the grant must still find its own issuance row in the audit ledger, so a copied instance in a
      fresh process refuses as well;
    * the isolation context (switch on, non-production deployment) is re-checked at **consumption**,
      not only at issuance, so a grant cannot outlive the environment it was issued in;
    * it expires;
    * consumption is atomic and single-use: the ledger row is written under a lock and a second
      consumption of the same grant is refused, including after abandonment.
    """

    def __init__(self, *, operation: str, target: str, reason: str, audit_path: Path,
                 issuer=None) -> None:
        self.operation = operation
        self.target = target
        self.reason = reason
        self.audit_path = audit_path
        self.grant_id = f"mnt-{uuid.uuid4().hex[:16]}"
        #: a secret that only the issued object knows; it travels into the ledger row so a
        #: reconstructed instance cannot claim an issuance it never received
        self.nonce = f"nonce-{secrets.token_hex(16)}"
        self.issued_utc = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self.expires_epoch = time.time() + GRANT_TTL_S
        self._issued = issuer is _ISSUER
        self._used = False

    # -- use ---------------------------------------------------------------- #
    def _ledger_rows(self) -> list[dict]:
        try:
            lines = self.audit_path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        rows = []
        for line in lines:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get("grant_id") == self.grant_id:
                rows.append(row)
        return rows

    def _require_issued(self, rows: list[dict]) -> None:
        """Identity first: nothing constructed by a caller is a capability, in any environment."""
        if not self._issued:
            raise OperationalAuthorityError(
                "MAINTENANCE_GRANT_UNISSUED",
                "this object was not issued by offline_maintenance(); a caller-constructed grant is "
                "not a capability")
        issuance = [row for row in rows if row.get("event", "issued") == "issued"]
        if not issuance:
            raise OperationalAuthorityError(
                "MAINTENANCE_GRANT_UNISSUED",
                "this grant has no issuance record in the maintenance ledger")
        row = issuance[0]
        if row.get("nonce") != self.nonce:
            raise OperationalAuthorityError(
                "MAINTENANCE_GRANT_UNISSUED",
                "the issuance record does not belong to this grant instance")
        if (row.get("operation"), row.get("target")) != (self.operation, self.target):
            raise OperationalAuthorityError(
                "MAINTENANCE_GRANT_MISMATCH",
                "the issued grant is bound to a different operation or target")
        if _ISSUED.get(self.grant_id) is not self:
            # the ledger knows this grant, but this process no longer holds it open: it was
            # consumed or closed unused, and neither state is revocable
            events = {row.get("event") for row in rows}
            if "consumed" in events:
                raise OperationalAuthorityError("MAINTENANCE_GRANT_REUSED",
                                                "this grant was already consumed")
            if "abandoned" in events:
                raise OperationalAuthorityError(
                    "MAINTENANCE_GRANT_ABANDONED",
                    "this grant was closed unused; it cannot be revived")
            raise OperationalAuthorityError(
                "MAINTENANCE_GRANT_UNISSUED",
                "no issuance of this grant is registered in this process")

    def validate(self, *, operation: str, target: str) -> dict:
        """Consume this grant for exactly one operation on exactly one target, or refuse.

        Order is deliberate: identity, then isolation, then currency, then binding, then atomic
        single use. A caller can never reach the environment checks with something that was not
        issued, and can never spend one grant twice.
        """
        if self._used:
            raise OperationalAuthorityError("MAINTENANCE_GRANT_REUSED",
                                            "an offline maintenance grant is single-use")
        rows = self._ledger_rows()
        self._require_issued(rows)
        # the environment must still be the one the capability was issued in
        _require_isolation()
        if time.time() > self.expires_epoch:
            raise OperationalAuthorityError(
                "MAINTENANCE_GRANT_EXPIRED",
                "the offline maintenance grant expired before it was used")
        if operation != self.operation or target != self.target:
            raise OperationalAuthorityError(
                "MAINTENANCE_GRANT_MISMATCH",
                f"the grant is for {self.operation}:{self.target}, not {operation}:{target}")
        with _CONSUME_LOCK:
            # atomic single-use: re-check under the lock, then record the consumption
            again = {row.get("event") for row in self._ledger_rows()}
            if again & {"consumed", "abandoned"}:
                raise OperationalAuthorityError("MAINTENANCE_GRANT_REUSED",
                                                "this grant was consumed concurrently")
            _append_audit_row(self.audit_path, {
                "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "event": "consumed", "grant_id": self.grant_id, "nonce": self.nonce,
                "operation": operation, "target": target, "mode": MODE_MAINTENANCE})
            self._used = True
            _ISSUED.pop(self.grant_id, None)
        return {"mode": MODE_MAINTENANCE, "grant_id": self.grant_id,
                "operation": operation, "target": target, "reason": self.reason,
                "issued_utc": self.issued_utc}

    def describe(self) -> dict:
        return {"mode": MODE_MAINTENANCE, "grant_id": self.grant_id,
                "operation": self.operation, "target": self.target,
                "reason": self.reason, "issued_utc": self.issued_utc,
                "issued": self._issued, "used": self._used,
                "expires_epoch": self.expires_epoch}


def _append_audit_row(audit_path: Path, row: dict) -> None:
    try:
        audit_path.parent.mkdir(parents=True, exist_ok=True)
        with audit_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")
    except OSError as exc:
        raise OperationalAuthorityError(
            "MAINTENANCE_AUDIT_UNAVAILABLE",
            f"the offline capability cannot write its audit row: {exc}") from exc


def _require_isolation() -> str:
    """The offline capability exists only in an explicitly isolated, non-production process."""
    if os.environ.get(MAINTENANCE_ENV, "").strip() not in ("1", "true", "TRUE", "yes"):
        raise OperationalAuthorityError(
            "MAINTENANCE_NOT_ENABLED",
            f"offline maintenance requires {MAINTENANCE_ENV}=1 in the offline process")
    deployment = os.environ.get(DEPLOYMENT_ENV, "").strip().lower()
    if deployment in PRODUCTION_DEPLOYMENTS:
        raise OperationalAuthorityError(
            "MAINTENANCE_REFUSED_ON_PRODUCTION",
            f"{DEPLOYMENT_ENV}={deployment}: the offline capability is not available here")
    return deployment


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
    deployment = _require_isolation()
    if not isinstance(reason, str) or len(reason.strip()) < 8:
        raise OperationalAuthorityError(
            "MAINTENANCE_REASON_REQUIRED",
            "an offline maintenance grant must declare why it exists")
    audit_path = _audit_root() / "data" / "offline_maintenance_audit.jsonl"
    grant = MaintenanceGrant(operation=operation, target=target, reason=reason.strip(),
                             audit_path=audit_path, issuer=_ISSUER)
    _append_audit_row(audit_path, {
        "timestamp_utc": grant.issued_utc, "event": "issued", "grant_id": grant.grant_id,
        "nonce": grant.nonce, "operation": operation, "target": target,
        "reason": grant.reason, "mode": MODE_MAINTENANCE,
        "deployment": deployment or "unspecified",
        "expires_epoch": grant.expires_epoch})
    with _ISSUE_LOCK:
        _ISSUED[grant.grant_id] = grant
    try:
        yield grant
    finally:
        with _ISSUE_LOCK:
            still_open = _ISSUED.pop(grant.grant_id, None) is not None
        if still_open and not grant._used:
            # an unused grant is recorded, so a capability that was opened and abandoned is visible
            try:
                _append_audit_row(audit_path, {
                    "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "event": "abandoned", "grant_id": grant.grant_id, "nonce": grant.nonce,
                    "operation": operation, "target": target, "mode": MODE_MAINTENANCE})
            except OperationalAuthorityError:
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
        # the grant validates *and consumes* itself here: authorization and single-use are one act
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
           "MODE_MAINTENANCE", "GRANT_TTL_S", "OperationalAuthorityError", "MaintenanceGrant",
           "offline_maintenance", "require_operational", "stamp"]
