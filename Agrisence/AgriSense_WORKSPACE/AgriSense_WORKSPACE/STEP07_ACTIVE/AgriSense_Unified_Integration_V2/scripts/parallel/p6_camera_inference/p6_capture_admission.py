"""P6 CP01-CORRECTIVE — lane-local trusted capture admission interface (P6-R04).

BOUNDARY (read this first)
--------------------------
This is a **lane-local fixture interface**, NOT deployed P5/G01/G02 authority.
It exists so the P6 upload service can state, executably, every trusted fact it
requires from the owning lanes (P5/G01 trusted principal/scope; G02 capture job
identity/lease/retry; F04/P4 device identity; P1/P6 trusted UTC clock). When the
authoritative owners publish their contracts, this module is replaced by their
owner-supplied context; the ingestion service depends only on the *shape* of
the admission interface below.

WHAT THIS MODULE ENFORCES (fail-closed)
---------------------------------------
* Explicit `ResourceScope` (tenant/farm/plot/crop) — the authoritative
  equivalent of the P4/P2 unit scope. Farm/plot strings must be canonical
  lowercase and non-empty; crop must be one of the registry's supported crops.
* Exact enrolled device identity: node_id, boot_id, binding_revision.
* Capture identity + expected job identity.
* Lease/authorization state (active + unrevoked) and authorization expiry.
* Capture expiry and trusted-context (session) expiry.
* Selected supported protocol/profile and applicable image/inference contract
  version.
* Trusted UTC clock: `TrustedClock` is injected; no wall clock is read here and
  no caller-supplied timestamp is used as authorization time.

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

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional, Tuple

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


@dataclass(frozen=True)
class TrustedClock:
    """Deterministic injected UTC clock. No wall-clock reads elsewhere."""

    utc_now: str  # explicit-offset RFC3339 string (validated via F01 semantics)

    def now(self) -> datetime:
        value = self.utc_now
        if not isinstance(value, str) or not value:
            raise AdmissionRefused("trusted clock has no UTC instant")
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise AdmissionRefused(f"trusted clock unparseable: {exc}") from exc
        if parsed.utcoffset() is None:
            raise AdmissionRefused("trusted clock must carry an explicit offset")
        return parsed.astimezone(timezone.utc)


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

    Mirrors only fields CP01/CP02 may reference. A capture job is not implied by
    an F01 `capture_request` message.
    """

    capture_id: str
    resource_scope: Tuple[str, ...] = ()
    job_id: Optional[str] = None
    lease_id: Optional[str] = None
    expires_at: Optional[str] = None


@dataclass(frozen=True)
class TrustedCaptureAdmission:
    """Owner-supplied trusted capture admission context.

    `context.authority_source` MUST be a clearly labelled fixture value in this
    lane (see `FIXTURE_CAPTURE_AUTHORITY_SOURCE`); it is never a claim of
    deployed G01/G02 authority.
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


FIXTURE_CAPTURE_AUTHORITY_SOURCE = "P6_FIXTURE_CAPTURE_AUTHORITY_NOT_DEPLOYED_G01_G02"


def check_admission(
    admission: Optional[TrustedCaptureAdmission],
    *,
    clock: TrustedClock,
    message: Optional[F01.ValidatedMessage],
) -> Tuple[bool, str, str]:
    """Fail-closed admission check. Returns (ok, reason_code, detail).

    Order matters for diagnostics; each condition maps to one reason code.
    A missing trusted owner context or binding is refused (never defaulted).
    """
    if admission is None:
        return False, "NO_TRUSTED_ADMISSION_CONTEXT", "owner capture admission context required"
    if not isinstance(admission, TrustedCaptureAdmission):
        return False, "BAD_TRUSTED_ADMISSION_TYPE", "owner capture admission context malformed"
    ctx_source = getattr(admission.context, "authority_source", None)
    if not isinstance(ctx_source, str) or not ctx_source.strip() or ctx_source == "UNSET":
        return False, "MISSING_AUTHORITY_SOURCE", (
            "trusted principal context must carry an explicit authority source"
        )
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
    return True, "OK", ""
