"""P6 CP02-CORRECTIVE — lane-local trusted capture admission interface (P6-R04/R08).

BOUNDARY (read this first)
--------------------------
This is a **lane-local fixture interface**, NOT deployed P5/G01/G02 authority.
It exists so the P6 upload service can state, executably, every trusted fact it
requires from the owning lanes (P5/G01 trusted principal/scope; G02 capture job
identity/lease/retry; F04/P4 device identity; trusted UTC clock). When the
authoritative owners publish their contracts, this module is replaced by their
owner-supplied context; the ingestion service depends only on the *shape* of
the admission interface below.

R08 CORRECTION — independent authoritative binding data
-------------------------------------------------------
A caller can always construct a self-consistent `TrustedCaptureAdmission`
dataclass. That alone is NOT authorization. Therefore:

* `TrustedCaptureAdmission` now carries an independent `binding` record
  (`CaptureBinding`) AND must be verified against an
  `OwnerCaptureAuthorityFixture` whose own authoritative records
  (device enrollment, capture record, lease record) are the source of truth.
* `check_admission(...)` fails closed when the authority is absent, is the
  wrong type, or when the admission is inconsistent with the authority's
  records. A non-empty `authority_source` string is never treated as proof.
* Lease renewal semantics: a lease record may name a superseding lease
  (`superseded_by`) for the same job+capture; the supersede chain is followed
  and the *effective* lease decides active/revoked/expiry. A legitimate lease
  renewal therefore does not invalidate an in-flight admission for the same
  job. A superseded chain whose effective lease is revoked/inactive/expired is
  refused.
* Device reconnect semantics: `session_id` is supplied by the owner context
  (F01 `_matching_target` deliberately does not compare session); `boot_id` +
  `binding_revision` are the enrolled boot-level identity. A reconnect with a
  new owner-supplied session is valid only when the owner context carries it.

WHAT THIS MODULE ENFORCES (fail-closed)
---------------------------------------
* Explicit `ResourceScope` (tenant/farm/plot/crop); canonical lowercase;
  crop in the registry's supported set.
* Exact enrolled device identity: node_id, boot_id, binding_revision.
* Capture identity + expected job identity + capture binding consistency.
* Lease/authorization state (active + unrevoked, following renewals) and
  authorization expiry.
* Capture expiry and trusted-context (session) expiry.
* Selected supported protocol/profile and applicable image/inference contract
  version.
* Trusted UTC clock interface: any object exposing `.now() -> datetime`.
  `TrustedClock` (fixed instant), `ManualClock` (deterministic, advancing) and
  `SystemUTCClock` (real UTC each call, operational) all implement it. No
  wall clock is read anywhere in this module except `SystemUTCClock`.

REBOOT / SESSION SEMANTICS (reconciled with P4 and F01)
-------------------------------------------------------
F01 `_matching_target` compares protocol version, deployment, node_id, boot_id
and binding_revision, and deliberately does *not* compare session_id: a
session-preserving reconnect keeps boot_id/binding_revision while session_id
changes. This interface therefore treats:
* `boot_id` + `binding_revision` as the boot-level identity that must match the
  enrolled device exactly;
* `session_id` as an independently owner-supplied *current* session that the
  message wrapper must match (a reconnect with a new session is valid only when
  the owner context carries the new current session).
F01 correlation rules are untouched.

FROZEN F01 GRAMMAR
------------------
No G01/G02 business authorization fields are added to F01 wire schemas. All
scope/job/lease/expiry data here is owner-side context, never wire.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from iot import f01_contracts as F01

#: Supported crops come from the accepted model registry (model_registry.json
#: active v1: cucumber, tomato). Hard-coded here as a closed set for the lane.
SUPPORTED_CROPS: Tuple[str, ...] = ("cucumber", "tomato")
SUPPORTED_PROTOCOLS: Tuple[str, ...] = (
    F01.PROTOCOL_VERSION,
    F01.PROTOCOL_VERSION_V2,
    F01.PROTOCOL_VERSION_V3,
)
#: Applicable image/inference contract versions this lane can admit. v2/v3
#: apply the 15 MiB metadata cap; v1 does not (frozen parser), so the
#: operational raw-byte cap is enforced independently by the service.
SUPPORTED_IMAGE_CONTRACT_VERSIONS: Tuple[str, ...] = SUPPORTED_PROTOCOLS

#: Registry crop->model version mapping (from model_registry.json active).
REGISTRY_ACTIVE_VERSIONS = {
    "cucumber": "cucumber-model-v1.0.0",
    "tomato": "tomato-model-v1.0.0-integration",
}


class AdmissionRefused(Exception):
    """Owner-provided context or binding is insufficient; admission fails closed."""


class _ClockProtocol:
    def now(self) -> datetime:  # pragma: no cover - interface only
        raise NotImplementedError


def _parse_utc(value: Optional[str], name: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise AdmissionRefused(f"{name}: explicit UTC timestamp required")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise AdmissionRefused(f"{name}: invalid timestamp") from exc
    if parsed.utcoffset() is None:
        raise AdmissionRefused(f"{name}: explicit offset required")
    return parsed.astimezone(timezone.utc)


@dataclass(frozen=True)
class TrustedClock:
    """Deterministic fixed-instant UTC clock (tests). Exposes `.now()`."""

    utc_now: str  # explicit-offset RFC3339 string (validated via F01 semantics)

    def now(self) -> datetime:
        return _parse_utc(self.utc_now, "trusted clock")


class ManualClock:
    """Deterministic advancing UTC clock for tests.

    `now()` returns the current instant; `advance(seconds)` moves it forward.
    This lets tests reproduce "authority expired between admission checks"
    without wall-clock sleeps.
    """

    def __init__(self, utc_now: str):
        self._current = _parse_utc(utc_now, "manual clock")

    def now(self) -> datetime:
        return self._current

    def advance(self, seconds: float) -> datetime:
        from datetime import timedelta

        self._current = self._current + timedelta(seconds=seconds)
        return self._current

    @property
    def current_iso(self) -> str:
        return self._current.isoformat().replace("+00:00", "Z")


class SystemUTCClock:
    """Operational UTC clock: reads real UTC on every call (not fixed instant)."""

    def now(self) -> datetime:
        return datetime.now(timezone.utc)


@dataclass(frozen=True)
class ResourceScope:
    """Authoritative resource scope (tenant/farm/plot/crop). Owner-supplied."""

    tenant_id: str
    farm_id: str
    plot_id: str
    crop: str

    def __post_init__(self) -> None:
        for name in ("tenant_id", "farm_id", "plot_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip() or value != value.strip().lower():
                raise AdmissionRefused(f"{name}: canonical non-empty lowercase string required")
        if self.crop not in SUPPORTED_CROPS:
            raise AdmissionRefused(f"crop: unsupported crop {self.crop!r}")

    def owns(self, other: "ResourceScope") -> bool:
        return self == other

    def as_tuple(self) -> Tuple[str, str, str, str]:
        return (self.tenant_id, self.farm_id, self.plot_id, self.crop)


@dataclass(frozen=True)
class LeaseState:
    """Capture-job lease/authorization state (G02-owned in future)."""

    lease_id: str
    job_id: str
    active: bool
    revoked: bool
    expires_at: Optional[str] = None


@dataclass(frozen=True)
class TrustedPrincipalContext:
    """Owner-supplied trusted scope/identity context (P5/G01/F04-owned in future).

    Opaque to the P6 seam: it compares the message wrapper claim against these
    fields but cannot create them from a message. Still NOT a certificate or
    live-session proof.
    """

    deployment: F01.Deployment
    node_id: str
    boot_id: str
    binding_revision: int
    session_id: str
    authority_source: str = "UNSET"
    capture_id: Optional[str] = None
    expires_at: Optional[str] = None


@dataclass(frozen=True)
class CaptureBinding:
    """Owner-supplied capture job binding (G02-owned in future).

    Independent authoritative binding data, NOT derived from the admission
    claims or from any wire message. Mirrors only fields CP01/CP02 may
    reference. A capture job is not implied by an F01 `capture_request` message.
    """

    capture_id: str
    resource_scope: Tuple[str, ...] = ()
    job_id: Optional[str] = None
    lease_id: Optional[str] = None
    expires_at: Optional[str] = None


@dataclass(frozen=True)
class TrustedCaptureAdmission:
    """Owner-supplied trusted capture admission context.

    `context.authority_source` MUST equal the registered fixture authority id
    in this lane (see `FIXTURE_CAPTURE_AUTHORITY_SOURCE`); it is never a claim
    of deployed G01/G02 authority. `binding` is independent authoritative
    binding data that must be consistent with the admission and with the
    verifying authority's records.
    """

    context: TrustedPrincipalContext
    scope: ResourceScope
    capture_id: str
    expected_job_id: str
    lease: LeaseState
    capture_expires_at: str
    authorization_expires_at: str
    protocol_version: str
    image_contract_version: str
    binding: Optional[CaptureBinding] = None


FIXTURE_CAPTURE_AUTHORITY_SOURCE = "P6_FIXTURE_CAPTURE_AUTHORITY_NOT_DEPLOYED_G01_G02"


# --------------------------------------------------------------------------- #
# Owner authority fixture (lane-local; R08)
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class DeviceEnrollment:
    """Authoritative device enrollment record (owner fixture)."""

    node_id: str
    boot_id: str
    binding_revision: int
    active: bool = True
    revoked: bool = False
    expires_at: Optional[str] = None


@dataclass(frozen=True)
class LeaseRecord:
    """Authoritative lease record (owner fixture; G02-owned in future).

    `superseded_by` models a legitimate lease renewal for the same job+capture;
    the supersede chain is followed so a renewal does not invalidate an
    in-flight admission, while a revoked/inactive/expired chain tail refuses.
    """

    lease_id: str
    job_id: str
    capture_id: str
    active: bool
    revoked: bool
    expires_at: Optional[str] = None
    superseded_by: Optional[str] = None


@dataclass(frozen=True)
class CaptureRecord:
    """Authoritative capture authorization record (owner fixture; G02/P5)."""

    capture_id: str
    scope: ResourceScope
    job_id: str
    lease_id: str
    capture_expires_at: str
    authorization_expires_at: str
    protocol_versions: Tuple[str, ...] = SUPPORTED_PROTOCOLS
    image_contract_versions: Tuple[str, ...] = SUPPORTED_IMAGE_CONTRACT_VERSIONS
    active: bool = True
    revoked: bool = False


class OwnerCaptureAuthorityFixture:
    """Lane-local owner-controlled authority fixture with explicit trust boundary.

    The fixture holds the *authoritative records* (deployments, device
    enrollments, capture records, leases). `verify()` compares an admission
    against these records; it does not trust fields asserted by the admission
    alone. Versioned proposal: `p6-fixture-owner-authority/1.0` (PROPOSED,
    non-deployable; replaced by P5/G01 + G02 authority contracts).
    """

    PROPOSAL_VERSION = "p6-fixture-owner-authority/1.0"

    def __init__(
        self,
        *,
        authority_id: str = FIXTURE_CAPTURE_AUTHORITY_SOURCE,
        deployments: Tuple[F01.Deployment, ...] = (),
        enrollments: Optional[Dict[Tuple[str, str, int], DeviceEnrollment]] = None,
        captures: Optional[Dict[str, CaptureRecord]] = None,
        leases: Optional[Dict[str, LeaseRecord]] = None,
    ):
        self.authority_id = authority_id
        self.deployments = tuple(deployments)
        self.enrollments = dict(enrollments or {})
        self.captures = dict(captures or {})
        self.leases = dict(leases or {})

    # -- record mutation helpers (fixture administration, not wire) -------- #
    def renew_lease(self, old_lease_id: str, new_lease: LeaseRecord) -> None:
        old = self.leases[old_lease_id]
        if old.job_id != new_lease.job_id or old.capture_id != new_lease.capture_id:
            raise AdmissionRefused("lease renewal must keep the same job and capture")
        self.leases[old_lease_id] = LeaseRecord(
            lease_id=old.lease_id, job_id=old.job_id, capture_id=old.capture_id,
            active=old.active, revoked=old.revoked, expires_at=old.expires_at,
            superseded_by=new_lease.lease_id,
        )
        self.leases[new_lease.lease_id] = new_lease

    def revoke_lease(self, lease_id: str) -> None:
        lease = self.leases[lease_id]
        self.leases[lease_id] = LeaseRecord(
            lease_id=lease.lease_id, job_id=lease.job_id, capture_id=lease.capture_id,
            active=False, revoked=True, expires_at=lease.expires_at,
            superseded_by=lease.superseded_by,
        )

    def set_enrollment(self, enrollment: DeviceEnrollment) -> None:
        self.enrollments[(enrollment.node_id, enrollment.boot_id, enrollment.binding_revision)] = enrollment

    # -- authoritative verification ---------------------------------------- #
    def effective_lease(self, lease_id: str) -> Tuple[Optional[LeaseRecord], str]:
        seen = set()
        lease = self.leases.get(lease_id)
        if lease is None:
            return None, "LEASE_NOT_AUTHORIZED"
        while lease.superseded_by:
            if lease.lease_id in seen:
                return None, "LEASE_CHAIN_INVALID"
            seen.add(lease.lease_id)
            nxt = self.leases.get(lease.superseded_by)
            if nxt is None:
                return None, "LEASE_CHAIN_INVALID"
            if nxt.job_id != lease.job_id or nxt.capture_id != lease.capture_id:
                return None, "LEASE_CHAIN_INVALID"
            lease = nxt
        return lease, "OK"

    def verify(
        self,
        admission: TrustedCaptureAdmission,
        *,
        clock,
    ) -> Tuple[bool, str, str]:
        ctx = admission.context
        if ctx.authority_source != self.authority_id:
            return False, "UNREGISTERED_AUTHORITY", (
                "context authority_source does not identify this owner authority fixture"
            )
        if ctx.deployment not in self.deployments:
            return False, "DEPLOYMENT_NOT_AUTHORIZED", "deployment not in owner authority records"

        # Device enrollment (authoritative record, not admission claim).
        enrollment = self.enrollments.get((ctx.node_id, ctx.boot_id, ctx.binding_revision))
        if enrollment is None:
            return False, "DEVICE_NOT_ENROLLED", "device/boot/binding not enrolled"
        if enrollment.revoked:
            return False, "ENROLLMENT_REVOKED", "device enrollment revoked"
        if not enrollment.active:
            return False, "ENROLLMENT_INACTIVE", "device enrollment inactive"
        try:
            now = clock.now()
            if enrollment.expires_at is not None and now >= _parse_utc(enrollment.expires_at, "enrollment.expires_at"):
                return False, "ENROLLMENT_EXPIRED", "enrollment expiry passed at trusted UTC time"
        except AdmissionRefused as exc:
            return False, "INVALID_TRUSTED_TIME", str(exc)

        # Capture authorization record (authoritative).
        record = self.captures.get(admission.capture_id)
        if record is None:
            return False, "CAPTURE_NOT_AUTHORIZED", "capture_id not in owner authority records"
        if record.revoked:
            return False, "CAPTURE_REVOKED", "capture authorization revoked"
        if not record.active:
            return False, "CAPTURE_INACTIVE", "capture authorization inactive"
        if record.scope != admission.scope:
            return False, "SCOPE_NOT_AUTHORIZED", "admission scope differs from authoritative capture scope"
        if record.job_id != admission.expected_job_id:
            return False, "JOB_NOT_AUTHORIZED", "admission job differs from authoritative capture job"
        if admission.protocol_version not in record.protocol_versions:
            return False, "PROTOCOL_NOT_AUTHORIZED", "protocol version not authorized for capture"
        if admission.image_contract_version not in record.image_contract_versions:
            return False, "IMAGE_CONTRACT_NOT_AUTHORIZED", "image contract version not authorized for capture"
        try:
            if now >= _parse_utc(record.capture_expires_at, "record.capture_expires_at"):
                return False, "CAPTURE_EXPIRED", "authoritative capture expiry passed"
            if now >= _parse_utc(record.authorization_expires_at, "record.authorization_expires_at"):
                return False, "AUTHORIZATION_EXPIRED", "authoritative authorization expiry passed"
        except AdmissionRefused as exc:
            return False, "INVALID_TRUSTED_TIME", str(exc)

        # Lease record (authoritative), following renewals.
        lease, code = self.effective_lease(admission.lease.lease_id)
        if lease is None:
            return False, code, "lease_id not in owner authority records"
        if lease.job_id != admission.expected_job_id or lease.capture_id != admission.capture_id:
            return False, "LEASE_JOB_MISMATCH", "authoritative lease does not bind this job/capture"
        if lease.revoked:
            return False, "AUTHORIZATION_REVOKED", "authoritative lease revoked"
        if not lease.active:
            return False, "LEASE_NOT_ACTIVE", "authoritative lease not active"
        try:
            if lease.expires_at is not None and now >= _parse_utc(lease.expires_at, "lease.expires_at"):
                return False, "LEASE_EXPIRED", "authoritative lease expiry passed"
        except AdmissionRefused as exc:
            return False, "INVALID_TRUSTED_TIME", str(exc)

        # Independent capture binding consistency (R08).
        binding = admission.binding
        if binding is None:
            return False, "MISSING_CAPTURE_BINDING", "independent capture binding is required"
        if binding.capture_id != admission.capture_id:
            return False, "BINDING_CAPTURE_MISMATCH", "capture binding id differs"
        if tuple(binding.resource_scope) != admission.scope.as_tuple():
            return False, "BINDING_SCOPE_MISMATCH", "capture binding scope differs"
        if binding.job_id != admission.expected_job_id:
            return False, "BINDING_JOB_MISMATCH", "capture binding job differs"
        if binding.lease_id is not None and binding.lease_id != admission.lease.lease_id:
            return False, "BINDING_LEASE_MISMATCH", "capture binding lease differs"
        if binding.expires_at is not None:
            try:
                if clock.now() >= _parse_utc(binding.expires_at, "binding.expires_at"):
                    return False, "BINDING_EXPIRED", "capture binding expiry passed"
            except AdmissionRefused as exc:
                return False, "INVALID_TRUSTED_TIME", str(exc)
        return True, "OK", ""


def default_fixture_authority() -> OwnerCaptureAuthorityFixture:
    """Default fixture authority matching the lane's standard test records."""
    scope = ResourceScope(
        tenant_id="tenant-a", farm_id="farm-1", plot_id="plot-1", crop="cucumber"
    )
    return OwnerCaptureAuthorityFixture(
        authority_id=FIXTURE_CAPTURE_AUTHORITY_SOURCE,
        deployments=(F01.Deployment("simulation", "lab-sim"),),
        enrollments={
            ("cam-1", "cb1", 1): DeviceEnrollment("cam-1", "cb1", 1, active=True, revoked=False),
        },
        captures={
            "cap-1": CaptureRecord(
                capture_id="cap-1",
                scope=scope,
                job_id="job-1",
                lease_id="lease-1",
                capture_expires_at="2026-12-14T12:10:00Z",
                authorization_expires_at="2026-12-14T13:00:00Z",
            ),
        },
        leases={
            "lease-1": LeaseRecord(
                lease_id="lease-1", job_id="job-1", capture_id="cap-1",
                active=True, revoked=False, expires_at="2026-12-14T12:30:00Z",
            ),
        },
    )


def check_admission(
    admission: Optional[TrustedCaptureAdmission],
    *,
    clock,
    message: Optional[F01.ValidatedMessage],
    authority: Optional[OwnerCaptureAuthorityFixture] = None,
) -> Tuple[bool, str, str]:
    """Fail-closed admission check. Returns (ok, reason_code, detail).

    Order matters for diagnostics; each condition maps to one reason code.
    A missing trusted owner context, binding or authority is refused (never
    defaulted). When `authority` is supplied, its independent records are the
    source of truth and the admission must be consistent with them.
    """
    if admission is None:
        return False, "NO_TRUSTED_ADMISSION_CONTEXT", "owner capture admission context required"
    if not isinstance(admission, TrustedCaptureAdmission):
        return False, "BAD_TRUSTED_ADMISSION_TYPE", "owner capture admission context malformed"
    if authority is None or not isinstance(authority, OwnerCaptureAuthorityFixture):
        return False, "NO_TRUSTED_AUTHORITY", "owner capture authority fixture required"
    ctx_source = getattr(admission.context, "authority_source", None)
    if not isinstance(ctx_source, str) or not ctx_source.strip() or ctx_source == "UNSET":
        return False, "MISSING_AUTHORITY_SOURCE", (
            "trusted principal context must carry an explicit authority source"
        )
    if admission.binding is None:
        return False, "MISSING_CAPTURE_BINDING", "independent capture binding is required"
    if not admission.lease.lease_id or not admission.lease.job_id:
        return False, "INVALID_LEASE", "lease_id and job_id are required"
    if admission.lease.revoked:
        return False, "AUTHORIZATION_REVOKED", "lease authorization revoked"
    if not admission.lease.active:
        return False, "LEASE_NOT_ACTIVE", "lease is not active"
    if admission.expected_job_id != admission.lease.job_id:
        return False, "JOB_MISMATCH", "expected job id does not match lease job id"
    if admission.protocol_version not in SUPPORTED_PROTOCOLS:
        return False, "UNSUPPORTED_PROTOCOL_VERSION", "selected protocol version unsupported"
    if admission.image_contract_version not in SUPPORTED_IMAGE_CONTRACT_VERSIONS:
        return False, "UNSUPPORTED_IMAGE_CONTRACT_VERSION", "image contract version unsupported"

    # Consistency between admission claims and independent binding data.
    b = admission.binding
    if b.capture_id != admission.capture_id:
        return False, "BINDING_CAPTURE_MISMATCH", "capture binding id differs"
    if tuple(b.resource_scope) != admission.scope.as_tuple():
        return False, "BINDING_SCOPE_MISMATCH", "capture binding scope differs"
    if b.job_id != admission.expected_job_id:
        return False, "BINDING_JOB_MISMATCH", "capture binding job differs"
    if b.lease_id is not None and b.lease_id != admission.lease.lease_id:
        return False, "BINDING_LEASE_MISMATCH", "capture binding lease differs"

    # Trusted UTC checks (never caller-supplied message timestamps).
    try:
        now = clock.now()
        capture_exp = _parse_utc(admission.capture_expires_at, "capture_expires_at")
        auth_exp = _parse_utc(admission.authorization_expires_at, "authorization_expires_at")
        lease_exp = (
            _parse_utc(admission.lease.expires_at, "lease.expires_at")
            if admission.lease.expires_at is not None
            else None
        )
        context_exp = (
            _parse_utc(admission.context.expires_at, "context.expires_at")
            if admission.context.expires_at is not None
            else None
        )
    except AdmissionRefused as exc:
        return False, "INVALID_TRUSTED_TIME", str(exc)

    if now >= capture_exp:
        return False, "CAPTURE_EXPIRED", "capture expiry passed at trusted UTC time"
    if now >= auth_exp:
        return False, "AUTHORIZATION_EXPIRED", "authorization expiry passed at trusted UTC time"
    if lease_exp is not None and now >= lease_exp:
        return False, "LEASE_EXPIRED", "lease expiry passed at trusted UTC time"
    if context_exp is not None and now >= context_exp:
        return False, "CONTEXT_EXPIRED", "trusted context expiry passed at trusted UTC time"

    if message is None:
        return False, "NO_MESSAGE", "validated message required"

    # Context-claim match (wrapper). Deployment/node/boot/binding/session/capture.
    ctx = admission.context
    if message.deployment != ctx.deployment:
        return False, "DEPLOYMENT_MISMATCH", "deployment claim mismatch"
    if message.node_id != ctx.node_id:
        return False, "NODE_MISMATCH", "node_id claim mismatch"
    if message.boot_id != ctx.boot_id:
        return False, "BOOT_MISMATCH", "boot_id claim mismatch"
    if message.binding_revision != ctx.binding_revision:
        return False, "BINDING_MISMATCH", "binding_revision claim mismatch"
    if message.session_id != ctx.session_id:
        return False, "SESSION_MISMATCH", "session_id claim mismatch"
    if message.protocol_version != admission.protocol_version:
        return False, "PROTOCOL_SELECTION_MISMATCH", "message protocol version != admission selection"
    body = message.body
    if getattr(body, "capture_id", None) != admission.capture_id:
        return False, "CAPTURE_MISMATCH", "message capture_id != admission capture_id"

    # Authoritative owner records check (independent of caller-constructed
    # admission fields). This is the R08 requirement: consistency against
    # authoritative binding data, not a self-consistent dataclass.
    return authority.verify(admission, clock=clock)


# --------------------------------------------------------------------------- #
# P6-R08 — authoritative SCOPE derivation for scoped reads / final commit
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class AuthorizedScope:
    """Scope obtained from owner authority records for a capture id, never the
    caller. `check_read_authorization` returns this together with the capture
    record so the service can serve bytes only for the authority's own scope."""

    capture_id: str
    scope: ResourceScope
    job_id: str
    lease_id: str


def check_read_authorization(
    admission: Optional[TrustedCaptureAdmission],
    *,
    clock,
    authority: Optional[OwnerCaptureAuthorityFixture],
) -> Tuple[bool, str, str, Optional[AuthorizedScope]]:
    """Authorize a scoped read from owner authority records (P6-R08).

    Unlike `check_admission`, this does NOT look at any wire message; it answers
    only "may this trusted principal read this capture's bytes right now, and
    under exactly which scope?". The scope comes from the authority's capture
    record (never from the caller). Returns (ok, code, detail, AuthorizedScope).
    """
    if admission is None or not isinstance(admission, TrustedCaptureAdmission):
        return False, "NO_TRUSTED_ADMISSION_CONTEXT", "owner capture admission context required", None
    if authority is None or not isinstance(authority, OwnerCaptureAuthorityFixture):
        return False, "NO_TRUSTED_AUTHORITY", "owner capture authority fixture required", None
    if not admission.capture_id:
        return False, "CAPTURE_MISMATCH", "capture_id required for scoped read", None
    ok, code, detail = authority.verify(admission, clock=clock)
    if not ok:
        return False, code, detail, None
    record = authority.captures.get(admission.capture_id)
    if record is None:  # pragma: no cover - verify() already ensured presence
        return False, "CAPTURE_NOT_AUTHORIZED", "capture_id not in owner authority records", None
    return True, "OK", "", AuthorizedScope(
        capture_id=record.capture_id, scope=record.scope, job_id=record.job_id,
        lease_id=record.lease_id,
    )


def validate_admission_at_commit_boundary(
    admission: Optional[TrustedCaptureAdmission],
    *,
    clock,
    authority: Optional[OwnerCaptureAuthorityFixture],
) -> Tuple[bool, str, str]:
    """Final admission revalidation at the receipt commit boundary (P6-R08/R09).

    Runs inside the ReceiptStore `BEGIN IMMEDIATE` transaction immediately
    before the INSERT; does not need a wire message. Re-checks authority,
    enrollment, capture record, lease chain, expiries and binding against the
    trusted clock — so an authority that expired, was revoked, or whose binding
    changed between the entry admission check and the commit is refused and the
    receipt is NOT written.
    """
    if admission is None or not isinstance(admission, TrustedCaptureAdmission):
        return False, "NO_TRUSTED_ADMISSION_CONTEXT", "owner capture admission context required"
    if authority is None or not isinstance(authority, OwnerCaptureAuthorityFixture):
        return False, "NO_TRUSTED_AUTHORITY", "owner capture authority fixture required"
    if admission.binding is None:
        return False, "MISSING_CAPTURE_BINDING", "independent capture binding is required"
    return authority.verify(admission, clock=clock)

# --------------------------------------------------------------------------- #
# P6-R11 (Directive 05) — SEPARATE inference-worker authorization proposal
# --------------------------------------------------------------------------- #
#: Versioned proposal identity for the lane-local inference grant fixture.
INFERENCE_GRANT_PROPOSAL_VERSION = "p6-inference-grant-proposal/1.0"
FIXTURE_INFERENCE_AUTHORITY_SOURCE = "P6_FIXTURE_INFERENCE_GRANT_AUTHORITY_NOT_DEPLOYED_G02"
GRANT_OPERATION_INFER = "infer"
GRANT_OPERATION_READ_RESULT = "read_result"
GRANT_OPERATION_READ_IMAGE = "read_image"
GRANT_OPERATIONS: Tuple[str, ...] = (
    GRANT_OPERATION_INFER, GRANT_OPERATION_READ_RESULT, GRANT_OPERATION_READ_IMAGE,
)


@dataclass(frozen=True)
class InferenceGrant:
    """Owner-controlled authorization for an inference OPERATION (P6-R11).

    Deliberately SEPARATE from the upload-layer `LeaseState` / capture
    authorization:

    * The upload lease authorizes the capture->upload operation. It may expire
      or be revoked while the committed durable receipt remains historical
      evidence.
    * An inference grant authorizes an independent worker to process (or a
      consumer to read the result/image of) a COMMITTED durable receipt for a
      specific crop/model contract.

    Binding fields are immutable facts of the durable receipt (resource scope,
    capture id, original capture job id, receipt id, canonical protected object
    identity, approved crop + model version, deterministic inference job id).
    Lifecycle fields (status, expiry, revocation, ownership) decide whether the
    operation is authorized *right now*.

    Lane-local owner fixture (NOT deployed G02 authority); the owning lane
    replaces it with the canonical G02 inference-grant contract.
    """

    grant_id: str
    scope: ResourceScope
    capture_id: str
    capture_job_id: str
    receipt_id: str
    protected_object_key: str
    crop: str
    model_version: str
    inference_job_id: str
    authorized_operation: str = GRANT_OPERATION_INFER
    authorized_worker_role: str = "inference-worker"
    status: str = "active"                 # active | revoked | expired
    issued_at_utc: Optional[str] = None
    expires_at_utc: Optional[str] = None
    revoked: bool = False
    owner_id: str = ""
    proposal_version: str = INFERENCE_GRANT_PROPOSAL_VERSION
    bytes_sha256: Optional[str] = None
    byte_length: Optional[int] = None


class OwnerInferenceGrantAuthorityFixture:
    """Lane-local owner-controlled inference-grant authority (P6-R11).

    Grants are stored by grant id. `verify_inference_grant` answers "may this
    operation run now?" from the authority's own records and the trusted clock.
    No wire message, caller-constructed admission or forged handoff can create
    a grant.
    """

    PROPOSAL_VERSION = INFERENCE_GRANT_PROPOSAL_VERSION

    def __init__(
        self,
        *,
        authority_id: str = FIXTURE_INFERENCE_AUTHORITY_SOURCE,
        grants: Optional[Dict[str, InferenceGrant]] = None,
    ):
        self.authority_id = authority_id
        self.grants: Dict[str, InferenceGrant] = dict(grants or {})

    # -- fixture administration (owner side, never wire) ------------------- #
    def add_grant(self, grant: InferenceGrant) -> None:
        if not isinstance(grant, InferenceGrant):
            raise AdmissionRefused("grant must be an InferenceGrant")
        if grant.grant_id in self.grants:
            raise AdmissionRefused(f"grant {grant.grant_id!r} already exists")
        self.grants[grant.grant_id] = grant

    def revoke_grant(self, grant_id: str) -> None:
        grant = self.grants.get(grant_id)
        if grant is None:
            raise AdmissionRefused(f"unknown grant {grant_id!r}")
        from dataclasses import replace

        self.grants[grant_id] = replace(grant, status="revoked", revoked=True)

    def expire_grant(self, grant_id: str) -> None:
        grant = self.grants.get(grant_id)
        if grant is None:
            raise AdmissionRefused(f"unknown grant {grant_id!r}")
        from dataclasses import replace

        self.grants[grant_id] = replace(grant, status="expired")

    def find_grant_for_job(self, inference_job_id: str,
                           operation: Optional[str] = None) -> Optional[InferenceGrant]:
        """Find the grant authorizing `inference_job_id` for `operation`.

        Prefers an ACTIVE, unrevoked grant record (a renewal adds a fresh grant
        for the same deterministic job identity); otherwise returns the first
        matching record so callers observe the specific refusal reason
        (revoked / expired / inactive).
        """
        matches = [
            grant for grant in self.grants.values()
            if grant.inference_job_id == inference_job_id and (
                operation is None or grant.authorized_operation == operation
            )
        ]
        for grant in matches:
            if grant.status == "active" and not grant.revoked:
                return grant
        return matches[0] if matches else None

    # -- authoritative verification ---------------------------------------- #
    def verify_inference_grant(
        self,
        *,
        grant_id: Optional[str],
        scope,
        capture_id: str,
        capture_job_id: str,
        receipt_id: str,
        protected_object_key: str,
        crop: str,
        model_version: str,
        inference_job_id: str,
        clock,
        authorized_operation: str = GRANT_OPERATION_INFER,
        bytes_sha256: Optional[str] = None,
        byte_length: Optional[int] = None,
    ) -> Tuple[bool, str, str]:
        """Fail-closed verification of the CURRENT inference operation.

        Every immutable binding field plus status/expiry is checked against the
        owner's stored grant record and the trusted clock.
        Returns (ok, reason_code, detail).
        """
        if not isinstance(grant_id, str) or not grant_id:
            return False, "INFERENCE_GRANT_MISSING", "no inference grant id supplied"
        if not isinstance(authorized_operation, str) or authorized_operation not in GRANT_OPERATIONS:
            return False, "INFERENCE_GRANT_OPERATION_INVALID", "unsupported inference operation"
        grant = self.grants.get(grant_id)
        if grant is None:
            return False, "INFERENCE_GRANT_NOT_FOUND", "inference grant id not in owner records"
        if grant.status == "revoked" or grant.revoked:
            return False, "INFERENCE_GRANT_REVOKED", "inference grant revoked"
        if grant.status == "expired":
            return False, "INFERENCE_GRANT_EXPIRED", "inference grant status expired"
        if grant.status != "active":
            return False, "INFERENCE_GRANT_INACTIVE", f"inference grant status {grant.status!r}"
        given_tuple = scope.as_tuple() if isinstance(scope, ResourceScope) else tuple(scope)
        grant_tuple = (grant.scope.as_tuple() if isinstance(grant.scope, ResourceScope)
                       else tuple(grant.scope))
        checks = (
            ("authorized_operation", grant.authorized_operation, authorized_operation,
             "INFERENCE_GRANT_OPERATION_MISMATCH"),
            ("scope", grant_tuple, given_tuple, "INFERENCE_GRANT_SCOPE_MISMATCH"),
            ("capture_id", grant.capture_id, capture_id, "INFERENCE_GRANT_CAPTURE_MISMATCH"),
            ("capture_job_id", grant.capture_job_id, capture_job_id,
             "INFERENCE_GRANT_CAPTURE_JOB_MISMATCH"),
            ("receipt_id", grant.receipt_id, receipt_id, "INFERENCE_GRANT_RECEIPT_MISMATCH"),
            ("protected_object_key", grant.protected_object_key, protected_object_key,
             "INFERENCE_GRANT_OBJECT_KEY_MISMATCH"),
            ("crop", grant.crop, crop, "INFERENCE_GRANT_CROP_MISMATCH"),
            ("model_version", grant.model_version, model_version,
             "INFERENCE_GRANT_MODEL_VERSION_MISMATCH"),
            ("inference_job_id", grant.inference_job_id, inference_job_id,
             "INFERENCE_GRANT_JOB_MISMATCH"),
        )
        for name, expected, given, code in checks:
            if expected != given:
                return False, code, f"inference grant {name} differs from owner record"
        if grant.bytes_sha256 is not None and grant.bytes_sha256 != bytes_sha256:
            return False, "INFERENCE_GRANT_RECEIPT_DIGEST_MISMATCH", (
                "inference grant receipt digest differs from owner record"
            )
        if grant.byte_length is not None and grant.byte_length != byte_length:
            return False, "INFERENCE_GRANT_RECEIPT_LENGTH_MISMATCH", (
                "inference grant receipt length differs from owner record"
            )
        if grant.expires_at_utc is not None:
            try:
                now = clock.now()
                exp = _parse_utc(grant.expires_at_utc, "grant.expires_at_utc")
            except AdmissionRefused as exc:
                return False, "INVALID_TRUSTED_TIME", str(exc)
            if now >= exp:
                return False, "INFERENCE_GRANT_EXPIRED", (
                    f"inference grant expired at {grant.expires_at_utc} (trusted UTC)"
                )
        return True, "OK", ""

def check_read_authorization_inference(
    grant_authority: Optional["OwnerInferenceGrantAuthorityFixture"],
    *,
    grant_id: Optional[str],
    inference_job_id: str,
    receipt,
    clock,
    authorized_operation: str = GRANT_OPERATION_READ_IMAGE,
    model_version: Optional[str] = None,
) -> Tuple[bool, str, str, Optional[ResourceScope]]:
    """Authorize a worker's read of a COMMITTED durable receipt's bytes (P6-R11).

    The inference grant is a SEPARATE authority from the upload lease. The
    caller supplies only the bounded `grant_id` + the deterministic
    `inference_job_id`; ALL binding material (scope, capture_id, capture job
    id, receipt id, canonical object key, crop, model version, job id) is
    compared against the *owner's* stored grant record AND the receipt row
    loaded from the trusted ReceiptStore. A forged handoff can never create
    authorization here: the receipt is passed by the worker from its own
    trusted read, and every field must equal the grant record.

    Returns (ok, code, detail, ResourceScope of the authorized read).
    """
    if grant_authority is None or not isinstance(
        grant_authority, OwnerInferenceGrantAuthorityFixture
    ):
        return False, "NO_TRUSTED_INFERENCE_AUTHORITY", (
            "owner inference grant authority fixture required"
        ), None
    if receipt is None:
        return False, "RECEIPT_NOT_FOUND", "trusted receipt row required", None
    crop = receipt.scope[3]
    effective_model_version = (
        model_version if model_version is not None else REGISTRY_ACTIVE_VERSIONS.get(crop, "")
    )
    ok, code, detail = grant_authority.verify_inference_grant(
        grant_id=grant_id,
        scope=receipt.scope,
        capture_id=receipt.capture_id,
        capture_job_id=receipt.job_id,
        receipt_id=receipt.receipt_id,
        protected_object_key=receipt.storage_object_key,
        crop=crop,
        model_version=effective_model_version,
        inference_job_id=inference_job_id,
        clock=clock,
        authorized_operation=authorized_operation,
        bytes_sha256=receipt.bytes_sha256,
        byte_length=receipt.byte_length,
    )
    if not ok:
        return False, code, detail, None
    return True, "OK", "", ResourceScope(
        tenant_id=receipt.scope[0], farm_id=receipt.scope[1],
        plot_id=receipt.scope[2], crop=crop,
    )
