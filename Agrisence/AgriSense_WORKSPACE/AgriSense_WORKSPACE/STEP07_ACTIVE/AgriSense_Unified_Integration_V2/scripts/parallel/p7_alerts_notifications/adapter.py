"""CP01-only P7 evidence-to-notification adapter seam.

This is deliberately a pure, non-dispatchable boundary. It preserves source evidence and
scope, creates a deterministic candidate identity, and refuses to invent alert policy,
resolution, indicator colour, authority, persistence, or delivery. It is not a route, worker,
outbox, registry, notification provider, or production alert implementation.

The adapter accepts already validated source facts. It does not parse or rewrite F01 raw JSON;
F01 callers must retain the strict validator and raw-wire semantics at their existing boundary.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from enum import Enum

from iot.f02c_contracts import FRESHNESS_STATES, LIVENESS_STATES


class EvidenceError(ValueError):
    """An evidence envelope cannot be safely represented by this seam."""


class ScopeUnavailable(EvidenceError):
    """One or more required scope dimensions are absent or blank."""


class PolicyUnavailable(RuntimeError):
    """An unapproved G04 policy or evidence contract is required for this operation."""


@dataclass(frozen=True)
class EvidenceScope:
    """Caller-supplied scope labels; carrying them is not an authorization check."""

    tenant_id: str
    farm_id: str
    plot_id: str
    crop_id: str
    device_id: str

    def __post_init__(self) -> None:
        for name in ("tenant_id", "farm_id", "plot_id", "crop_id", "device_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ScopeUnavailable(f"scope dimension {name!r} is missing or blank")

    def as_identity_tuple(self) -> tuple[str, str, str, str, str]:
        return (self.tenant_id, self.farm_id, self.plot_id, self.crop_id, self.device_id)


@dataclass(frozen=True)
class SourceEvidence:
    """An immutable, caller-asserted source fact; no event or threshold is synthesized."""

    scope: EvidenceScope
    source_family: str
    source_record_id: str
    source_event_id: str
    source_state: str

    def __post_init__(self) -> None:
        if not isinstance(self.scope, EvidenceScope):
            raise EvidenceError("scope must be an EvidenceScope")
        for name in ("source_family", "source_record_id", "source_event_id", "source_state"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise EvidenceError(f"{name} must be nonempty text")
        # Reuse F02-C's existing bounded vocabulary without promoting its thresholds or
        # status to production. Other source families remain opaque and uninterpreted.
        if self.source_family == "f02c.liveness" and self.source_state not in LIVENESS_STATES:
            raise EvidenceError("f02c.liveness state is outside the existing F02-C vocabulary")
        if self.source_family == "f02c.freshness" and self.source_state not in FRESHNESS_STATES:
            raise EvidenceError("f02c.freshness state is outside the existing F02-C vocabulary")


class DeliveryState(str, Enum):
    """Distinct evidence labels; the adapter never advances one stage into another."""

    NOT_ATTEMPTED = "not_attempted"
    QUEUED = "queued"
    PROVIDER_ACCEPTED = "provider_accepted"
    DELIVERED = "delivered"
    PROVIDER_ERROR = "provider_error"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class NotificationCandidate:
    """Non-dispatchable evidence candidate, not an accepted alert or notification."""

    candidate_id: str
    evidence_sha256: str
    scope: EvidenceScope
    source_family: str
    source_record_id: str
    source_event_id: str
    source_state: str
    scope_authority: str = "UNVERIFIED_CALLER_ASSERTION"
    classification_status: str = "UNCLASSIFIED_POLICY_UNAPPROVED"
    resolution_status: str = "UNAVAILABLE_APPROVED_RECOVERY_CONTRACT"
    delivery_state: str = DeliveryState.NOT_ATTEMPTED.value
    dispatch_permitted: bool = False


@dataclass(frozen=True)
class InteractionIntent:
    """An inert action proposal that cannot alter candidate lifecycle or resolve it."""

    candidate_id: str
    action: str
    persistence_status: str = "NOT_IMPLEMENTED"
    authorization_status: str = "NOT_EVALUATED"
    lifecycle_changed: bool = False
    resolution_effect: bool = False


_INTERACTIONS = frozenset(("acknowledge", "read", "mute"))


def _canonical_bytes(value: object) -> bytes:
    """Encode only this adapter's identity record; this is not F01/JCS wire canonicalization."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")


def build_notification_candidate(evidence: SourceEvidence) -> NotificationCandidate:
    """Wrap exact source identity/state in an unclassified, non-dispatchable candidate.

    The deterministic key uses scope and producer-owned source identity only. It deliberately
    excludes source state so that a conflicting replay cannot masquerade as a new event; the
    separate fingerprint exposes that conflict to a future durable owner. This pure function
    does not deduplicate, order, persist, clear, or replace candidates.
    """
    if not isinstance(evidence, SourceEvidence):
        raise EvidenceError("evidence must be a SourceEvidence instance")
    identity = [
        "p7-evidence-candidate/1",
        *evidence.scope.as_identity_tuple(),
        evidence.source_family,
        evidence.source_record_id,
        evidence.source_event_id,
    ]
    identity_bytes = _canonical_bytes(identity)
    digest = hashlib.sha256(identity_bytes).hexdigest()
    payload = {
        "scope": {
            "tenant_id": evidence.scope.tenant_id,
            "farm_id": evidence.scope.farm_id,
            "plot_id": evidence.scope.plot_id,
            "crop_id": evidence.scope.crop_id,
            "device_id": evidence.scope.device_id,
        },
        "source_family": evidence.source_family,
        "source_record_id": evidence.source_record_id,
        "source_event_id": evidence.source_event_id,
        "source_state": evidence.source_state,
    }
    evidence_sha256 = hashlib.sha256(_canonical_bytes(payload)).hexdigest()
    return NotificationCandidate(
        candidate_id="p7e-" + digest,
        evidence_sha256=evidence_sha256,
        scope=evidence.scope,
        source_family=evidence.source_family,
        source_record_id=evidence.source_record_id,
        source_event_id=evidence.source_event_id,
        source_state=evidence.source_state,
    )


def project_interaction_intent(candidate: NotificationCandidate, action: str) -> InteractionIntent:
    """Represent ACK/read/mute intent without persistence, authority, or lifecycle effects."""
    if not isinstance(candidate, NotificationCandidate):
        raise EvidenceError("candidate must be a NotificationCandidate")
    if not isinstance(action, str) or action not in _INTERACTIONS:
        raise EvidenceError("only acknowledge, read, and mute interaction intents are supported")
    return InteractionIntent(candidate_id=candidate.candidate_id, action=action)


def request_resolution(candidate: NotificationCandidate) -> None:
    """Fail closed: CP01 has no approved recovery-evidence contract or resolution policy."""
    if not isinstance(candidate, NotificationCandidate):
        raise EvidenceError("candidate must be a NotificationCandidate")
    raise PolicyUnavailable(
        "alert resolution is unavailable until an approved recovery-evidence contract and "
        "policy exist; ACK/read/mute are not resolution evidence"
    )


def request_indicator_intent(*, node_id: str, evidence: tuple[SourceEvidence, ...]) -> None:
    """Fail closed until P4/G04 per-node evidence and timing policy is independently reconciled."""
    if not isinstance(node_id, str) or not node_id.strip():
        raise ScopeUnavailable("node_id is required for any per-node indicator intent")
    if not isinstance(evidence, tuple) or not all(isinstance(item, SourceEvidence) for item in evidence):
        raise EvidenceError("indicator evidence must be an immutable tuple of SourceEvidence")
    raise PolicyUnavailable(
        "indicator colour is unavailable: P4/G04 requirements remain proposed; the approved "
        "per-node evidence inventory, durable upload receipt, and timing policy are unresolved"
    )


def classify_delivery_state(value: str | DeliveryState | None) -> DeliveryState:
    """Preserve exact known delivery evidence; unknown values never imply delivery."""
    if isinstance(value, DeliveryState):
        return value
    if not isinstance(value, str):
        return DeliveryState.UNKNOWN
    try:
        return DeliveryState(value)
    except ValueError:
        return DeliveryState.UNKNOWN
