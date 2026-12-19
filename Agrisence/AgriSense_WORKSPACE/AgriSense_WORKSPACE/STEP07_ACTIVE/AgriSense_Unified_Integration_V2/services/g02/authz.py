"""Execution-time authorization for scheduled work.

An enqueue-time claim is not an execution-time authority. Between the moment a job was
accepted and the moment it runs, a device binding can be revoked, a session can end or
a member's role can be replaced — and the job must not then produce a protected effect
on the strength of the earlier state.

This module adds **no identity authority of its own**: no service role, no long-lived
bearer token, no second device registry. It composes the accepted G01 sources:

* ``services.g01.identity.G01Authority`` — session, account and membership revalidation
  (``require``), including the authoritative-audit trail;
* ``services.g01.device_authority.binding_for`` — the live ownership binding of a device
  node.

S02 correction (Central, CP03). S01 checked a device claim and *returned* — so a job that
named a device skipped the membership check entirely, and a job with no reader configured
was allowed by default. Both are closed here:

* every dimension is evaluated, and a denial in any dimension denies the job;
* a job with no recorded grant is refused, never assumed authorized;
* a missing authority configuration refuses protected work (fail **closed**);
* the payload is a *claim*, never authority: a payload scope that contradicts the
  server-derived job scope is a denial, not a shortcut;
* the decision is re-derived at execution and again at the protected-effect boundary.
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, field


class EffectRefused(RuntimeError):
    """The protected-effect boundary refused: no effect may be produced."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


#: family -> mode -> the accepted G01 permission the work needs.
#:
#: ``automate`` demands a write permission; ``monitor``/``advisory`` demand the matching
#: read permission. This is *not* how modes create authority — modes never create
#: authority — it is how they raise the requirement.
FAMILY_PERMISSION: dict[str, dict[str, str]] = {
    "monitoring.projection": {"monitor": "crops:read", "advisory": "crops:read",
                              "automate": "crops:write"},
    "soil.irrigation.advisory": {"monitor": "irrigation:read", "advisory": "irrigation:read",
                                 "automate": "irrigation:write"},
    "climate.ventilation.advisory": {"monitor": "vent:simulate", "advisory": "vent:simulate",
                                     "automate": "vent:simulate"},
    "camera.capture.request": {"monitor": "device:manage", "advisory": "device:manage",
                               "automate": "device:manage"},
    # CP04: the soil/nutrition assessment reads laboratory evidence for a crop; producing
    # it is a write activity (it becomes part of the crop record), reading it is not.
    "soil.nutrition.assessment": {"monitor": "crops:read", "advisory": "crops:read",
                                  "automate": "crops:write"},
}

DEFAULT_MODE = "advisory"

#: family -> the scope class of its durable EFFECT, not of the row that requested it.
#:
#: GC-G02-S03-R2. ``monitoring.projection`` evaluates every simulation node in the
#: environment (``project_once_on_lease`` takes no scope), so its effect is allocation-wide
#: even when the occurrence names a farm. The declaration lives here because *authority*
#: has to know it: an allocation-wide effect needs authority held at allocation scope.
#: ``services.g02.effects`` imports it from here, so there is exactly one declaration.
EFFECT_SCOPE_CLASS = {"monitoring.projection": "allocation_wide"}
DEFAULT_EFFECT_SCOPE_CLASS = "farm_scoped"


def effect_scope_class(family: str | None) -> str:
    """The scope class of this family's durable effect."""
    return EFFECT_SCOPE_CLASS.get(family or "", DEFAULT_EFFECT_SCOPE_CLASS)

#: Every dimension this boundary checks. A dimension that is not evaluated is a hole.
DIMENSIONS = ("configuration", "grant", "session", "membership", "scope", "device")


@dataclass(frozen=True)
class Authorization:
    allowed: bool
    code: str = "ALLOWED"
    detail: str = ""
    subject: str | None = None
    session: str | None = None
    permission: str | None = None
    mode: str | None = None
    dimensions: dict = field(default_factory=dict)
    identity: dict = field(default_factory=dict)
    #: The scope the decision was actually taken for, as an authoritative fact rather than
    #: an inference from the job row (GC-G02-S03-R2). ``class`` is ``allocation_wide`` when
    #: the principal holds the permission through the explicit ``*`` membership, and
    #: ``farm_scoped`` otherwise; ``farm``/``plot`` are the scope the authority was read at.
    scope: dict = field(default_factory=dict)


def permission_for(family: str, mode: str | None) -> str | None:
    modes = FAMILY_PERMISSION.get(family)
    if not modes:
        return None
    return modes.get(mode or DEFAULT_MODE)


def job_identity(job: dict) -> dict:
    """The immutable identity authority is bound to — derived, never supplied."""
    payload = job.get("payload") or {}
    identity = {
        "job_id": job.get("job_id"),
        "family": job.get("job_family"),
        "farm": job.get("farm"),
        "plot": job.get("plot"),
        "resource": job.get("resource"),
        "occurrence": job.get("occurrence_key"),
        "mode": job.get("mode"),
        "device": payload.get("node_id") or payload.get("binding_node")
        or payload.get("device_id"),
        "subject": job.get("subject"),
    }
    material = "|".join(str(identity[key]) for key in
                        ("job_id", "family", "farm", "plot", "resource", "occurrence",
                         "device", "subject"))
    identity["digest"] = hashlib.sha256(material.encode("utf-8")).hexdigest()[:32]
    return identity


def _denial(code: str, detail: str, *, dimensions: dict, subject=None, session=None,
            permission=None, mode=None, identity=None,
            scope=None) -> Authorization:
    return Authorization(False, code, detail, subject=subject, session=session,
                         permission=permission, mode=mode, dimensions=dimensions,
                         identity=identity or {}, scope=scope or {})


def authorize(job: dict, *, authority=None, binding_reader=None, scope_reader=None,
              reader_unavailable_code: str = "AUTHORITY_CONFIGURATION_MISSING",
              connection=None) -> Authorization:
    """Re-derive execution authority for one job, across every dimension.

    Nothing here is a snapshot: ``authority.require`` re-reads the session, the account
    and the memberships from authoritative state on every call, so a revocation that
    lands before this call is observed. The caller invokes this again at the effect
    boundary, which is what closes the check-to-use window.
    """
    payload = job.get("payload") or {}
    family = job.get("job_family")
    mode = job.get("mode") or DEFAULT_MODE
    permission = permission_for(family, mode)
    subject = job.get("subject") or (payload.get("subject") if isinstance(payload, dict)
                                     else None)
    session = job.get("authz_session")
    identity = job_identity(job)
    dimensions: dict[str, str] = {}

    def verdict(code: str, detail: str, *, decision_scope=None) -> Authorization:
        dimensions.setdefault("configuration", "checked")
        return _denial(code, detail, dimensions=dimensions, subject=subject,
                       session=session, permission=permission, mode=mode, identity=identity,
                       scope=decision_scope)

    # 1. configuration — an unconfigured authority refuses protected work
    if authority is None:
        return verdict(reader_unavailable_code,
                       "no accepted G01 authority is composed into this worker; "
                       "protected scheduled work is refused rather than assumed allowed")
    dimensions["configuration"] = "present"

    # 2. the family must declare what it needs; an unknown family is refused outright
    if permission is None:
        return verdict("PERMISSION_NOT_DECLARED",
                       f"no accepted G01 permission is declared for family {family!r} "
                       f"in mode {mode!r}")

    # 3. grant identity — durable, recorded when the job was accepted
    if not subject or not session:
        return verdict("AUTHORITY_NOT_RECORDED",
                       "the job carries no accepted subject/session grant; a job without "
                       "recorded authority cannot acquire it at execution time")
    dimensions["grant"] = "recorded"

    # 4. session + 5. membership — one authoritative revalidation, checked together
    actor_cls = None
    try:
        from services.g01.identity import AuthorizationDenied, IdentityError, VerifiedActor
        actor_cls = VerifiedActor
    except Exception as exc:                                  # noqa: BLE001 - fail closed
        return verdict("AUTHORITY_UNAVAILABLE",
                       f"the accepted G01 identity module is unavailable: {exc}")
    actor = actor_cls(user_id=subject, session_id=session, domain="human")
    try:
        if connection is not None and hasattr(authority, "revalidate"):
            # the caller holds the authority store's writer exclusion; the revalidation is
            # a read on that excluded connection (see G01Authority.revalidate)
            fresh = authority.revalidate(actor, permission, connection=connection,
                                         farm=job.get("farm"), plot=job.get("plot"))
        else:
            fresh = authority.require(actor, permission, farm=job.get("farm"),
                                      plot=job.get("plot"))
    except Exception as exc:                                  # noqa: BLE001 - fail closed
        name = type(exc).__name__
        message = str(exc)
        if name == "AuthorizationDenied":
            if "revoked" in message:
                return verdict("REVOKED_BEFORE_EXECUTION",
                               f"the session or membership was revoked: {message}")
            if "expired" in message:
                return verdict("SESSION_EXPIRED", f"the session expired: {message}")
            if "membership" in message:
                return verdict("MEMBERSHIP_NOT_HELD", f"membership no longer covers the "
                                                     f"job scope: {message}")
            return verdict("AUTHORITY_DENIED", message)
        return verdict("AUTHORITY_UNAVAILABLE", f"{name}: {message}")
    dimensions["session"] = "valid"
    dimensions["membership"] = "held"
    memberships = tuple(getattr(fresh, "memberships", ()) or ())

    # 5b. allocation-scope correspondence (GC-G02-S03-R2). A job that names no farm is an
    # allocation-wide occurrence, and an allocation-wide act needs the permission held AT
    # allocation scope -- through the explicit ``*`` membership -- not merely held on some
    # farm by a principal whose role happens to be Owner. Farm-only authority is never
    # widened; that is the difference between "may act on farm-a" and "may act on the
    # allocation".
    needs_allocation = (effect_scope_class(family) == "allocation_wide"
                        or not job.get("farm"))
    decision_scope = {"class": "allocation_wide" if needs_allocation else "farm_scoped",
                      "farm": job.get("farm"), "plot": job.get("plot")}
    if needs_allocation:
        try:
            from services.g01.identity import holds_allocation_wide
        except Exception as exc:                                  # noqa: BLE001 - fail closed
            return verdict("AUTHORITY_UNAVAILABLE",
                           f"the accepted G01 identity module is unavailable: {exc}")
        if not holds_allocation_wide(memberships, permission):
            dimensions["scope"] = "allocation_scope_not_held"
            return verdict(
                "ALLOCATION_SCOPE_NOT_HELD",
                f"{permission} at allocation scope is not held by {subject!r}: the effect "
                f"reaches every node in the environment, so farm-scoped authority cannot "
                f"authorize it",
                decision_scope=decision_scope)
        dimensions["allocation_scope"] = "held"

    # 6. scope — the payload may not widen, narrow or redirect the job's scope
    declared_farm = payload.get("farm") if isinstance(payload, dict) else None
    declared_plot = payload.get("plot") if isinstance(payload, dict) else None
    if declared_farm is not None and declared_farm != job.get("farm"):
        return verdict("PAYLOAD_SCOPE_CONFLICT",
                       f"the payload declares farm {declared_farm!r} but the job's "
                       f"server-derived scope is {job.get('farm')!r}")
    if declared_plot is not None and declared_plot != job.get("plot"):
        return verdict("PAYLOAD_SCOPE_CONFLICT",
                       f"the payload declares plot {declared_plot!r} but the job's "
                       f"server-derived scope is {job.get('plot')!r}")
    if scope_reader is not None:
        try:
            if not scope_reader(job.get("farm"), job.get("plot")):
                return verdict("SCOPE_NOT_AUTHORIZED",
                               f"scope {job.get('farm')!r}/{job.get('plot')!r} is no "
                               f"longer authorized")
        except Exception as exc:                              # noqa: BLE001 - fail closed
            return verdict("AUTHORITY_UNAVAILABLE", f"{type(exc).__name__}: {exc}")
    dimensions["scope"] = "authorized"

    # 7. device — a claim, proven against the live ownership binding, not the payload
    node = identity.get("device")
    if node:
        if binding_reader is None:
            return verdict("BINDING_READER_UNAVAILABLE",
                           f"the job names device {node!r} but no accepted G01 binding "
                           f"reader is composed into this worker")
        try:
            binding = binding_reader(node)
        except Exception as exc:                              # noqa: BLE001 - fail closed
            return verdict("AUTHORITY_UNAVAILABLE", f"{type(exc).__name__}: {exc}")
        if not binding:
            return verdict("DEVICE_NOT_BOUND",
                           f"the G01 ownership binding for {node!r} is no longer live")
        bound_farm = binding.get("farm") if isinstance(binding, dict) else None
        bound_plot = binding.get("plot") if isinstance(binding, dict) else None
        job_farm, job_plot = job.get("farm"), job.get("plot")
        if bound_farm is not None and job_farm is not None and bound_farm not in ("*",
                                                                                  job_farm):
            return verdict("SCOPE_REASSIGNED",
                           f"the device is bound to {bound_farm!r}, not {job_farm!r}")
        if bound_plot is not None and job_plot is not None and bound_plot != job_plot:
            return verdict("SCOPE_REASSIGNED",
                           f"the device is bound to plot {bound_plot!r}, not {job_plot!r}")
        granted_by = binding.get("granted_by") if isinstance(binding, dict) else None
        if granted_by and granted_by != subject and "*" not in {
                farm for (farm, _plot, _role) in memberships}:
            # The binding must belong to the job's own grant holder or to a scope the
            # grant covers; anything else is a cross-tenant claim wearing a label.
            return verdict("DEVICE_NOT_HELD_BY_SUBJECT",
                           f"the device binding belongs to {granted_by!r}, not {subject!r}")
        dimensions["device"] = "bound"

    allowed = Authorization(True, "ALLOWED", "", subject=subject, session=session,
                            permission=permission, mode=mode, dimensions=dict(dimensions),
                            identity=identity, scope=decision_scope)
    return allowed


class OperationalAuthority:
    """The composed operational authority a worker runs under.

    Composition replaces the S01 default: a worker built without readers used to allow
    scoped work. Now the worker builds *this*, and an allocation with no accepted G01
    authority refuses every protected job with ``AUTHORITY_CONFIGURATION_MISSING``.
    """

    def __init__(self, *, authority=None, binding_reader=None, scope_reader=None,
                 allocation: str | None = None, reason: str = "", opener=None):
        self.authority = authority
        self.allocation = allocation
        #: The owner-population ledger the *default* binding reader opens on. Production
        #: leaves it ``None`` and the reader makes its own declared campaign; A06 passes the
        #: joint population so the delegated open is reconciled where it is observed.
        self._opener = opener
        self._binding_reader = binding_reader or self._default_binding_reader()
        self._scope_reader = scope_reader
        self.reason = reason or ("" if authority is not None else
                                 "the allocation has no accepted G01 authority store")

    def _default_binding_reader(self):
        authority = self.authority
        if authority is None:
            return None

        def read(node_id: str):
            # The accepted binding reader, run on an observed managed connection to the
            # allocation's authority store — no second registry, no implicit database.
            from services.g01 import device_authority
            from services.g01.sqlite_open_reconciliation import ManagedSqliteOpener
            from services.g02.store import OP_BINDING_READ
            opener = self._opener or ManagedSqliteOpener(
                campaign_id="g02-authority-binding")
            with opener.managed_connection(authority.db_path,
                                           operation_id=OP_BINDING_READ,
                                           isolation_level=None,
                                           commit_on_success=False) as connection:
                return device_authority.binding_for(node_id, connection=connection)

        return read

    @classmethod
    def from_allocation(cls, root: str, *, binding_reader=None,
                        scope_reader=None, opener=None) -> "OperationalAuthority":
        """Compose from the allocation's accepted authority store.

        Absence is not an error to be swallowed: it is a configuration state that
        refuses protected work. ``AUTHORITY_DB`` is the accepted allocation convention.
        """
        path = os.path.join(str(root), AUTHORITY_DB)
        if not os.path.isfile(path):
            return cls(authority=None, allocation=str(root), binding_reader=binding_reader,
                       scope_reader=scope_reader, opener=opener,
                       reason=f"no accepted G01 authority store at {path}")
        from services.g01.identity import G01Authority
        return cls(authority=G01Authority(path), allocation=str(root),
                   binding_reader=binding_reader, scope_reader=scope_reader, opener=opener)

    # -- decisions --------------------------------------------------------- #
    def describe(self) -> dict:
        return {
            "configured": self.authority is not None,
            "allocation": self.allocation,
            "authority_db": getattr(self.authority, "db_path", None),
            "reason": self.reason,
        }

    def authorize(self, job: dict, *, connection=None) -> Authorization:
        return authorize(job, authority=self.authority,
                         binding_reader=self._binding_reader,
                         scope_reader=self._scope_reader, connection=connection)

    def effect_gate(self, job: dict):
        """The protected-effect boundary: re-derive authority, or refuse.

        The decision is re-derived *at the boundary*, not captured when the gate was
        made. A snapshot taken at the start of the cycle would leave exactly the
        check-to-use window this boundary exists to close.
        """

        def gate() -> Authorization:
            decision = self.authorize(job)
            if not decision.allowed:
                raise EffectRefused(decision.code, decision.detail)
            return decision

        return gate


#: The accepted allocation convention for the G01 authority store.
AUTHORITY_DB = "authority.sqlite3"
