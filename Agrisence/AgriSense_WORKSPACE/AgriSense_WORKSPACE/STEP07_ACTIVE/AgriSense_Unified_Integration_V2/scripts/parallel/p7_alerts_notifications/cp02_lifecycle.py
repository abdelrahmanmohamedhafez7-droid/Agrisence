"""CP02 isolated synthetic incident lifecycle with local SQLite durability.

This candidate reuses CP01's deterministic event candidate and R1's separately
supplied synthetic-scope/source-proposal seams. It is not a production route,
authority boundary, alert policy, worker, outbox, provider, or recovery service.
All lifecycle mappings in this module are versioned test fixtures and are
explicitly unapproved for production. No wall clock, delivery, or physical I/O
is used; every time is supplied as a distinct input/context value.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from types import MappingProxyType
from typing import Any, Mapping

from iot import f01_contracts
from scripts.parallel.p7_alerts_notifications.adapter import (
    EvidenceError,
    EvidenceScope,
    SourceEvidence,
    build_notification_candidate,
)
from scripts.parallel.p7_alerts_notifications.r1_seams import (
    AuthorityUnavailable,
    F02C_SOURCE_BLOB_SHA1,
    F02C_SOURCE_REF,
    ProposalClassification,
    ScopeIdentity,
    ScopeMatch,
    TrustedScopeContext,
    compare_scope_claims,
    propose_source_record,
)


EVENT_SCHEMA_VERSION = "p7-incident-event/1"
INTERACTION_SCHEMA_VERSION = "p7-incident-interaction/1"
RECOVERY_EVIDENCE_SCHEMA_VERSION = "p7-cp02-synthetic-recovery-evidence/1"
POLICY_SCHEMA_VERSION = "p7-cp02-synthetic-policy/1"
RECOVERY_POLICY_VERSION = "p7-cp02-synthetic-recovery-policy/1"
SQLITE_SCHEMA_VERSION = 1
CP02_FIXTURE_SOURCE_REF = "tests/parallel/p7_alerts_notifications/fixtures/cp02_source_inventory_v1.json"
CP02_FIXTURE_SOURCE_VERSION = "p7-cp02-fixture/1"
CP02_FIXTURE_SOURCE_BLOB_SHA1 = "28a81b8f888c24f0527f65f98f85f1bb225f03ed"
CP02_DISEASE_FIXTURE_SOURCE_REF = "tests/parallel/p7_alerts_notifications/fixtures/cp02_disease_inference_completed_v1.json"
CP02_DISEASE_FIXTURE_SOURCE_VERSION = "p7-cp02-disease-inference/1"
CP02_DISEASE_FIXTURE_SOURCE_BLOB_SHA1 = "065c6a1c66c310f3bc63d30f75820b831cc09664"
F02C_SOURCE_VERSION = f"git-blob-sha1:{F02C_SOURCE_BLOB_SHA1}"

_SCOPE_FIELDS = ("tenant_id", "farm_id", "plot_id", "crop_id", "device_id")
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:~-]{0,127}\Z", re.ASCII)
_HEX40_RE = re.compile(r"[0-9a-f]{40}\Z", re.ASCII)
_HEX64_RE = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_INTERACTIONS = frozenset(("acknowledge", "read", "mute"))


class LifecycleError(ValueError):
    """A CP02 event or lifecycle request cannot be safely represented."""


class EventRejected(LifecycleError):
    """Malformed or unsupported event envelope; no lifecycle effect was admitted."""


class EventIdentityConflict(LifecycleError):
    """A producer-owned event identity was reused with different immutable content."""


class PolicyMappingRefused(LifecycleError):
    """A missing, unknown, or mismatched mapping cannot authorize lifecycle behavior."""


class InteractionRefused(LifecycleError):
    """An unsupported interaction or target was refused without state mutation."""


class InteractionIdentityConflict(InteractionRefused):
    """An interaction ID was reused with different immutable content."""


class ActorAuthorizationRefused(InteractionRefused):
    """A synthetic actor fixture does not match the interaction claim/context."""


class LifecycleIntegrityError(RuntimeError):
    """The isolated local store cannot guarantee the CP02 schema/integrity contract."""


def _required_text(value: Any, name: str, *, limit: int = 256) -> str:
    if (not isinstance(value, str) or not value or value != value.strip()
            or "\x00" in value or len(value) > limit):
        raise EventRejected(f"{name} must be bounded nonempty text")
    return value


@dataclass(frozen=True)
class ProducerEvidence:
    """Caller-supplied producer envelope; `synthetic` is a label, not proof."""

    source_family: str
    source_ref: str
    source_version: str
    source_blob_sha1: str
    source_record_id: str
    source_event_id: str
    source_state: str
    provenance: str
    synthetic: bool

    def __post_init__(self) -> None:
        for name in (
            "source_family", "source_ref", "source_version", "source_record_id",
            "source_event_id", "source_state", "provenance",
        ):
            _required_text(getattr(self, name), name, limit=256)
        if not isinstance(self.source_blob_sha1, str) or not _HEX40_RE.fullmatch(self.source_blob_sha1):
            raise EventRejected("source_blob_sha1 must be a lowercase 40-hex identity")
        if type(self.synthetic) is not bool:
            raise EventRejected("synthetic must be an explicit boolean claim")
        if (self.provenance == "synthetic_fixture") != self.synthetic:
            raise EventRejected("synthetic provenance and marker disagree")

    def as_record(self, *, evidence_timestamp: str | None) -> dict[str, Any]:
        return {
            "source_family": self.source_family,
            "source_ref": self.source_ref,
            "source_version": self.source_version,
            "source_blob_sha1": self.source_blob_sha1,
            "source_record_id": self.source_record_id,
            "source_event_id": self.source_event_id,
            "source_state": self.source_state,
            "evidence_timestamp": evidence_timestamp,
            "provenance": self.provenance,
            "synthetic": self.synthetic,
        }


@dataclass(frozen=True)
class SyntheticSimulationContext:
    """Separate test-fixture scope and simulation time; never production authority."""

    scope_context: TrustedScopeContext
    simulation_at: str
    context_ref: str
    provenance: str = field(default="SYNTHETIC_FIXTURE_ONLY", init=False)
    production_authority: bool = field(default=False, init=False)

    def __post_init__(self) -> None:
        if not isinstance(self.scope_context, TrustedScopeContext):
            raise AuthorityUnavailable("a separately supplied synthetic scope context is required")
        if self.scope_context.provenance != "synthetic_fixture":
            raise AuthorityUnavailable("only R1 synthetic fixture scope is available in CP02")
        _required_text(self.context_ref, "simulation context_ref", limit=256)
        if self.context_ref != self.scope_context.context_ref:
            raise EventRejected("simulation and synthetic scope context references differ")
        _validated_timestamp(self.simulation_at, "trusted simulation time")


def synthetic_simulation_context(
    scope_context: TrustedScopeContext, simulation_at: str
) -> SyntheticSimulationContext:
    """Build an explicit synthetic simulation context; no implicit/system clock exists."""
    if not isinstance(scope_context, TrustedScopeContext):
        raise AuthorityUnavailable("a separately supplied R1 scope fixture is required")
    return SyntheticSimulationContext(scope_context, simulation_at, scope_context.context_ref)


@dataclass(frozen=True)
class RecoveryEvidence:
    """Versioned test-only recovery assertion, never measured physical evidence."""

    evidence_id: str
    schema_version: str
    target_incident_id: str
    target_episode_id: str
    resource_type: str
    resource_id: str
    fault_code: str
    source_event_id: str
    observed_at: str
    evidence_state: str
    policy_version: str
    provenance: str
    synthetic: bool

    def __post_init__(self) -> None:
        for name in (
            "evidence_id", "schema_version", "target_incident_id", "target_episode_id",
            "resource_type", "resource_id", "fault_code", "source_event_id",
            "observed_at", "evidence_state", "policy_version", "provenance",
        ):
            _required_text(getattr(self, name), name, limit=256)
        if type(self.synthetic) is not bool:
            raise EventRejected("recovery synthetic marker must be boolean")

    def as_payload(self) -> dict[str, Any]:
        return {
            "evidence_id": self.evidence_id,
            "schema_version": self.schema_version,
            "target_incident_id": self.target_incident_id,
            "target_episode_id": self.target_episode_id,
            "resource_type": self.resource_type,
            "resource_id": self.resource_id,
            "fault_code": self.fault_code,
            "source_event_id": self.source_event_id,
            "observed_at": self.observed_at,
            "evidence_state": self.evidence_state,
            "policy_version": self.policy_version,
            "provenance": self.provenance,
            "synthetic": self.synthetic,
        }


@dataclass(frozen=True)
class SyntheticActorAuthorization:
    """Separate simulation-only actor fixture; it is not user authentication."""

    actor_id: str
    scope_context: TrustedScopeContext
    allowed_actions: frozenset[str]
    fixture_ref: str
    authority_class: str = field(default="SYNTHETIC_FIXTURE_ONLY", init=False)
    production_authority: bool = field(default=False, init=False)

    def __post_init__(self) -> None:
        _required_text(self.actor_id, "actor_id", limit=128)
        _required_text(self.fixture_ref, "actor fixture_ref", limit=256)
        if not isinstance(self.scope_context, TrustedScopeContext):
            raise ActorAuthorizationRefused("separate synthetic actor scope is required")
        if self.scope_context.provenance != "synthetic_fixture":
            raise ActorAuthorizationRefused("production actor authority is unavailable in CP02")
        if not isinstance(self.allowed_actions, frozenset) or not self.allowed_actions <= _INTERACTIONS:
            raise ActorAuthorizationRefused("actor fixture actions are unsupported")


def synthetic_actor_authorization(
    *, actor_id: str, scope_context: TrustedScopeContext,
    allowed_actions: frozenset[str] = _INTERACTIONS, fixture_ref: str,
) -> SyntheticActorAuthorization:
    """Create an explicitly synthetic actor fixture for isolated interaction tests."""
    return SyntheticActorAuthorization(actor_id, scope_context, allowed_actions, fixture_ref)


@dataclass(frozen=True)
class SyntheticPolicyMapping:
    """One immutable test-only producer/policy mapping; never production-approved."""

    mapping_id: str
    source_family: str
    source_state: str
    effect: str
    source_synthetic: bool
    resource_type: str | None = None
    fault_code: str | None = None
    severity: str | None = None
    severity_rank: int | None = None
    recovery_max_age_seconds: int | None = None
    required_recovery_policy_version: str | None = None
    source_ref: str = CP02_FIXTURE_SOURCE_REF
    source_version: str = CP02_FIXTURE_SOURCE_VERSION
    source_blob_sha1: str = CP02_FIXTURE_SOURCE_BLOB_SHA1
    source_provenance: str = "synthetic_fixture"
    source_clock_id: str = ""
    eligible_evidence_statuses: frozenset[str] = frozenset({
        "SYNTHETIC_FIXTURE", "SOURCE_BACKED_UNVERIFIED_AUTHORITY"
    })
    policy_schema_version: str = field(default=POLICY_SCHEMA_VERSION, init=False)
    production_approved: bool = field(default=False, init=False)
    policy_classification: str = field(default="SYNTHETIC_FIXTURE_ONLY", init=False)

    def __post_init__(self) -> None:
        for name in ("mapping_id", "source_family", "source_state"):
            _required_text(getattr(self, name), name, limit=128)
        if self.effect not in {"FAULT", "RECOVERY", "OBSERVATION"}:
            raise ValueError("unsupported synthetic policy effect")
        if type(self.source_synthetic) is not bool:
            raise ValueError("source_synthetic must be boolean")
        for name in ("source_ref", "source_version", "source_provenance", "source_clock_id"):
            _required_text(getattr(self, name), name, limit=256)
        if not isinstance(self.source_blob_sha1, str) or not _HEX40_RE.fullmatch(self.source_blob_sha1):
            raise ValueError("mapping source_blob_sha1 must be a lowercase 40-hex identity")
        if (self.source_provenance == "synthetic_fixture") != self.source_synthetic:
            raise ValueError("mapping provenance and synthetic requirement disagree")
        if (not isinstance(self.eligible_evidence_statuses, frozenset)
                or not self.eligible_evidence_statuses
                or not self.eligible_evidence_statuses <= {
                    "SYNTHETIC_FIXTURE", "SOURCE_BACKED_UNVERIFIED_AUTHORITY",
                    "OFFLINE_LABEL", "UNKNOWN_UNAVAILABLE", "STALE",
                }):
            raise ValueError("mapping eligible evidence statuses must be explicit fixture vocabulary")
        if self.effect in {"FAULT", "RECOVERY"}:
            _required_text(self.resource_type, "resource_type", limit=128)
            _required_text(self.fault_code, "fault_code", limit=128)
        if self.effect == "FAULT":
            _required_text(self.severity, "synthetic severity", limit=8)
            if self.severity_rank not in (1, 2, 3):
                raise ValueError("synthetic severity rank must be 1, 2, or 3")
        if self.effect == "RECOVERY":
            if self.recovery_max_age_seconds is None or self.recovery_max_age_seconds <= 0:
                raise ValueError("recovery rules require an explicit synthetic-only age bound")
            _required_text(self.required_recovery_policy_version, "recovery policy version", limit=128)


_SYNTHETIC_MAPPINGS = MappingProxyType({
    "cp02.fixture.low_tank.v1": SyntheticPolicyMapping(
        "cp02.fixture.low_tank.v1", "fixture.water_source", "faulted", "FAULT", True,
        "water_source", "LOW_TANK", "S1", 1,
        source_clock_id="cp02-fixture-clock/water-source/1",
    ),
    "cp02.fixture.low_tank_escalated.v1": SyntheticPolicyMapping(
        "cp02.fixture.low_tank_escalated.v1", "fixture.water_source", "faulted", "FAULT", True,
        "water_source", "LOW_TANK", "S2", 2,
        source_clock_id="cp02-fixture-clock/water-source/1",
    ),
    "cp02.fixture.low_tank_recovery.v1": SyntheticPolicyMapping(
        "cp02.fixture.low_tank_recovery.v1", "fixture.water_source", "available", "RECOVERY", True,
        "water_source", "LOW_TANK", recovery_max_age_seconds=60,
        required_recovery_policy_version=RECOVERY_POLICY_VERSION,
        source_clock_id="cp02-fixture-clock/water-source/1",
    ),
    "cp02.fixture.no_flow.v1": SyntheticPolicyMapping(
        "cp02.fixture.no_flow.v1", "fixture.pump_result", "flow_fault", "FAULT", True,
        "pump", "NO_FLOW", "S1", 1,
        source_clock_id="cp02-fixture-clock/pump-result/1",
    ),
    "cp02.fixture.no_flow_escalated.v1": SyntheticPolicyMapping(
        "cp02.fixture.no_flow_escalated.v1", "fixture.pump_result", "flow_fault", "FAULT", True,
        "pump", "NO_FLOW", "S2", 2,
        source_clock_id="cp02-fixture-clock/pump-result/1",
    ),
    "cp02.fixture.no_flow_recovery.v1": SyntheticPolicyMapping(
        "cp02.fixture.no_flow_recovery.v1", "fixture.pump_result", "confirmed", "RECOVERY", True,
        "pump", "NO_FLOW", recovery_max_age_seconds=60,
        required_recovery_policy_version=RECOVERY_POLICY_VERSION,
        source_clock_id="cp02-fixture-clock/pump-result/1",
    ),
    "cp02.fixture.vent_window_unknown.v1": SyntheticPolicyMapping(
        "cp02.fixture.vent_window_unknown.v1", "fixture.ventilation_window", "unknown_window",
        "OBSERVATION", True,
        source_clock_id="cp02-fixture-clock/ventilation-window/1",
    ),
    "cp02.fixture.camera_capture_observation.v1": SyntheticPolicyMapping(
        "cp02.fixture.camera_capture_observation.v1", "fixture.camera.capture", "captured",
        "OBSERVATION", True,
        source_clock_id="cp02-fixture-clock/camera-capture/1",
    ),
    "cp02.fixture.f02c_offline_observation.v1": SyntheticPolicyMapping(
        "cp02.fixture.f02c_offline_observation.v1", "f02c.liveness", "OFFLINE",
        "OBSERVATION", False,
        source_ref=F02C_SOURCE_REF,
        source_version=F02C_SOURCE_VERSION,
        source_blob_sha1=F02C_SOURCE_BLOB_SHA1,
        source_provenance="f02c_projection",
        source_clock_id="p7-f02c-clock/liveness/1",
        eligible_evidence_statuses=frozenset({"OFFLINE_LABEL"}),
    ),
    "cp02.r1.fixture.unknown_window_fault.v1": SyntheticPolicyMapping(
        "cp02.r1.fixture.unknown_window_fault.v1", "fixture.ventilation_window", "unknown_window",
        "FAULT", True, "ventilation_window", "WINDOW_STATE_UNAVAILABLE", "S1", 1,
        source_clock_id="cp02-fixture-clock/ventilation-window/1",
        eligible_evidence_statuses=frozenset({"UNKNOWN_UNAVAILABLE"}),
    ),
    "cp02.r1.fixture.offline_device_evidence.v1": SyntheticPolicyMapping(
        "cp02.r1.fixture.offline_device_evidence.v1", "f02c.liveness", "OFFLINE",
        "FAULT", False, "device", "DEVICE_LIVENESS_UNAVAILABLE", "S1", 1,
        source_ref=F02C_SOURCE_REF,
        source_version=F02C_SOURCE_VERSION,
        source_blob_sha1=F02C_SOURCE_BLOB_SHA1,
        source_provenance="f02c_projection",
        source_clock_id="p7-f02c-clock/liveness/1",
        eligible_evidence_statuses=frozenset({"OFFLINE_LABEL"}),
    ),
    "cp02.r1.fixture.invalid_sensor_evidence.v1": SyntheticPolicyMapping(
        "cp02.r1.fixture.invalid_sensor_evidence.v1", "fixture.sensor", "invalid",
        "FAULT", True, "sensor", "SENSOR_EVIDENCE_INVALID", "S1", 1,
        source_clock_id="cp02-fixture-clock/sensor-state/1",
    ),
    "cp02.r1.fixture.stale_sensor_evidence.v1": SyntheticPolicyMapping(
        "cp02.r1.fixture.stale_sensor_evidence.v1", "fixture.sensor", "STALE",
        "FAULT", True, "sensor", "SENSOR_EVIDENCE_STALE", "S1", 1,
        source_clock_id="cp02-fixture-clock/sensor-state/1",
        eligible_evidence_statuses=frozenset({"STALE"}),
    ),
    "cp02.r1.fixture.camera_capture_failed.v1": SyntheticPolicyMapping(
        "cp02.r1.fixture.camera_capture_failed.v1", "fixture.camera.capture", "failed",
        "FAULT", True, "camera", "CAMERA_CAPTURE_UNAVAILABLE", "S1", 1,
        source_clock_id="cp02-fixture-clock/camera-capture/1",
    ),
    "cp02.r1.fixture.model_unavailable.v1": SyntheticPolicyMapping(
        "cp02.r1.fixture.model_unavailable.v1", "fixture.camera.inference", "unavailable",
        "FAULT", True, "model", "MODEL_INFERENCE_UNAVAILABLE", "S1", 1,
        source_clock_id="cp02-fixture-clock/model-inference/1",
        eligible_evidence_statuses=frozenset({"UNKNOWN_UNAVAILABLE"}),
    ),
    "cp02.r1.fixture.model_failed.v1": SyntheticPolicyMapping(
        "cp02.r1.fixture.model_failed.v1", "fixture.camera.inference", "failed",
        "FAULT", True, "model", "MODEL_INFERENCE_FAILED", "S1", 1,
        source_clock_id="cp02-fixture-clock/model-inference/1",
    ),
    "cp02.r1.fixture.optional_component_degraded.v1": SyntheticPolicyMapping(
        "cp02.r1.fixture.optional_component_degraded.v1", "fixture.optional_component", "degraded",
        "FAULT", True, "optional_component", "OPTIONAL_COMPONENT_DEGRADED", "S1", 1,
        source_clock_id="cp02-fixture-clock/optional-component/1",
    ),
    "cp02.r1.fixture.disease_completed_inference.v1": SyntheticPolicyMapping(
        "cp02.r1.fixture.disease_completed_inference.v1",
        "fixture.disease.inference.completed", "completed_with_synthetic_disease_finding",
        "FAULT", True, "disease_inference", "SYNTHETIC_DISEASE_INFERENCE_FINDING", "S1", 1,
        source_ref=CP02_DISEASE_FIXTURE_SOURCE_REF,
        source_version=CP02_DISEASE_FIXTURE_SOURCE_VERSION,
        source_blob_sha1=CP02_DISEASE_FIXTURE_SOURCE_BLOB_SHA1,
        source_provenance="synthetic_fixture",
        source_clock_id="cp02-fixture-clock/disease-inference/1",
    ),
    "cp02.r1.fixture.no_flow_unrelated_clock_escalation.v1": SyntheticPolicyMapping(
        "cp02.r1.fixture.no_flow_unrelated_clock_escalation.v1", "fixture.pump_result", "flow_fault",
        "FAULT", True, "pump", "NO_FLOW", "S2", 2,
        source_clock_id="cp02-fixture-clock/pump-result-independent/1",
    ),
    "cp02.r1.fixture.no_flow_unrelated_clock_recovery.v1": SyntheticPolicyMapping(
        "cp02.r1.fixture.no_flow_unrelated_clock_recovery.v1", "fixture.pump_result", "confirmed",
        "RECOVERY", True, "pump", "NO_FLOW", recovery_max_age_seconds=60,
        required_recovery_policy_version=RECOVERY_POLICY_VERSION,
        source_clock_id="cp02-fixture-clock/pump-result-independent/1",
    ),
})


def _validate_mapping_catalog() -> None:
    clock_sources: dict[str, tuple[str, str, str, str, str, bool]] = {}
    for mapping_id, mapping in _SYNTHETIC_MAPPINGS.items():
        if (mapping_id != mapping.mapping_id or not mapping_id.endswith(".v1")
                or mapping.production_approved is not False
                or mapping.policy_classification != "SYNTHETIC_FIXTURE_ONLY"):
            raise LifecycleIntegrityError("CP02 mapping catalog contains an unversioned/non-fixture entry")
        source_identity = (
            mapping.source_family, mapping.source_ref, mapping.source_version,
            mapping.source_blob_sha1, mapping.source_provenance, mapping.source_synthetic,
        )
        prior = clock_sources.setdefault(mapping.source_clock_id, source_identity)
        if prior != source_identity:
            raise LifecycleIntegrityError(
                "one stable source-clock identity is bound to conflicting source identities"
            )


_validate_mapping_catalog()


@dataclass(frozen=True)
class AdmissionResult:
    event_id: str
    decision: str
    incident_id: str | None
    episode_id: str | None
    status: str | None
    severity: str | None
    evidence_status: str
    policy_status: str
    duplicate: bool = False
    production_approved: bool = False


@dataclass(frozen=True)
class InteractionResult:
    interaction_id: str
    decision: str
    action: str
    incident_id: str
    episode_id: str
    lifecycle_changed: bool = False
    resolution_effect: bool = False
    authorization_status: str = "SYNTHETIC_FIXTURE_MATCH_ONLY"


@dataclass(frozen=True)
class IncidentSnapshot:
    incident_id: str
    episode_id: str
    incident_key: str
    episode: int
    status: str
    severity: str
    severity_rank: int
    scope: Mapping[str, str]
    resource_type: str
    resource_id: str
    fault_code: str
    policy_id: str
    policy_version: str
    policy_status: str
    opened_event_id: str
    opened_simulation_at: str
    latest_evidence_simulation_at: str
    latest_source_observed_at: str | None
    latest_source_family: str
    resolution_status: str
    resolved_event_id: str | None
    resolved_simulation_at: str | None
    resolution_observed_at: str | None
    production_approved: bool = False
    authority_class: str = "SYNTHETIC_FIXTURE_ONLY"


@dataclass(frozen=True)
class AuditEntry:
    audit_id: str
    event_id: str
    incident_id: str
    episode_id: str
    action: str
    simulation_at: str
    payload: Mapping[str, Any]


def _canonical_bytes(value: Any) -> bytes:
    try:
        return json.dumps(
            value, ensure_ascii=False, separators=(",", ":"), sort_keys=True,
            allow_nan=False,
        ).encode("utf-8", "strict")
    except (TypeError, ValueError, UnicodeError) as exc:
        raise EventRejected("event envelope is not representable as strict UTF-8 JSON") from exc


def _sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _git_blob_sha1(path: Path) -> str:
    data = path.read_bytes()
    return hashlib.sha1(f"blob {len(data)}\0".encode("ascii") + data).hexdigest()


def _supported_source_blob_matches(source_ref: str, expected_blob_sha1: str) -> bool:
    """Verify an exact pinned source blob from the active candidate root."""
    active_root = Path(__file__).resolve().parents[3]
    try:
        path = (active_root / source_ref).resolve(strict=True)
        if active_root not in path.parents or not path.is_file():
            return False
        return _git_blob_sha1(path) == expected_blob_sha1
    except (OSError, RuntimeError, ValueError):
        return False


def _validated_timestamp(value: Any, name: str) -> str:
    try:
        return f01_contracts._timestamp(value, name)
    except (f01_contracts.ContractRejected, TypeError) as exc:
        raise EventRejected(f"{name} must satisfy the pinned F01 timestamp contract") from exc


def _optional_observation(value: Any) -> tuple[str | None, str]:
    if value is None:
        return None, "UNAVAILABLE"
    if not isinstance(value, str):
        return str(value), "INVALID"
    try:
        return _validated_timestamp(value, "source_observed_at"), "VALID"
    except EventRejected:
        # Preserve the raw value as evidence, but never use it to order or resolve.
        return value, "INVALID"


def _instant(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def _time_consistency_status(
    *, observation: str | None, observation_status: str,
    received_at: str, processed_at: str, simulation_at: str,
) -> str:
    """Exact synthetic order: observation <= receipt <= processing <= simulation.

    This is a fixture-time comparability rule only. It is not F01 semantics,
    source-clock authority, a production tolerance, or a freshness threshold.
    """
    received = _instant(received_at)
    processed = _instant(processed_at)
    simulation = _instant(simulation_at)
    if received > processed:
        return "INVALID_RECEIPT_PROCESSING_ORDER"
    if processed > simulation:
        return "PROCESSING_AFTER_SIMULATION"
    if observation_status == "UNAVAILABLE" or observation is None:
        return "SOURCE_OBSERVATION_UNAVAILABLE"
    if observation_status != "VALID":
        return "SOURCE_OBSERVATION_INVALID"
    observed = _instant(observation)
    if observed > simulation:
        return "FUTURE_SOURCE_OBSERVATION"
    if observed > received:
        return "SOURCE_OBSERVATION_AFTER_RECEIPT"
    return "TIME_CONSISTENT"


def _time_ineligible_decision(status: str) -> str:
    if status == "FUTURE_SOURCE_OBSERVATION":
        return "FUTURE_SOURCE_OBSERVATION_PRESERVED_NO_LIFECYCLE_EFFECT"
    if status == "SOURCE_OBSERVATION_AFTER_RECEIPT":
        return "SOURCE_OBSERVATION_AFTER_RECEIPT_PRESERVED_NO_LIFECYCLE_EFFECT"
    if status == "SOURCE_OBSERVATION_UNAVAILABLE":
        return "UNAVAILABLE_SOURCE_OBSERVATION_PRESERVED_NO_LIFECYCLE_EFFECT"
    if status == "SOURCE_OBSERVATION_INVALID":
        return "INVALID_SOURCE_OBSERVATION_PRESERVED_NO_LIFECYCLE_EFFECT"
    return "INVALID_TIME_ORDER_PRESERVED_NO_LIFECYCLE_EFFECT"


def _scope_dict(identity: ScopeIdentity) -> dict[str, str]:
    return {name: getattr(identity, name) for name in _SCOPE_FIELDS}


def _producer_dict(source: ProducerEvidence) -> dict[str, Any]:
    return {
        "source_family": source.source_family,
        "source_ref": source.source_ref,
        "source_version": source.source_version,
        "source_blob_sha1": source.source_blob_sha1,
        "source_record_id": source.source_record_id,
        "source_event_id": source.source_event_id,
        "source_state": source.source_state,
        "provenance": source.provenance,
        "synthetic": source.synthetic,
    }


def _proposal_payload(proposal: Any | None) -> dict[str, Any] | None:
    if proposal is None:
        return None
    classification = proposal.classification
    return {
        "schema_version": proposal.schema_version,
        "classification": classification.value if isinstance(classification, ProposalClassification) else str(classification),
        "reason_code": proposal.reason_code,
        "source_family": proposal.source_family,
        "source_ref": proposal.source_ref,
        "source_version": proposal.source_version,
        "source_blob_sha1": proposal.source_blob_sha1,
        "source_record_id": proposal.source_record_id,
        "source_event_id": proposal.source_event_id,
        "source_state": proposal.source_state,
        "evidence_timestamp": proposal.evidence_timestamp,
        "provenance": proposal.provenance,
        "synthetic": proposal.synthetic,
        "authority_status": proposal.authority_status.value,
        "dispatch_permitted": proposal.dispatch_permitted,
        "persistence_permitted": proposal.persistence_permitted,
        "lifecycle_effect": proposal.lifecycle_effect,
    }


def _evidence_status(source: ProducerEvidence, observation: str | None, observation_status: str,
                     proposal: Any | None) -> str:
    if observation_status == "UNAVAILABLE":
        return "UNAVAILABLE"
    if observation_status == "INVALID":
        return "INVALID"
    state = source.source_state.strip().upper()
    if state in {"UNKNOWN", "UNAVAILABLE", "UNKNOWN_WINDOW", "UNKNOWN_POSITION"}:
        return "UNKNOWN_UNAVAILABLE"
    if state == "STALE":
        return "STALE"
    if state == "OFFLINE":
        return "OFFLINE_LABEL"
    if proposal is None:
        return "UNAVAILABLE"
    classification = proposal.classification
    if classification == ProposalClassification.SYNTHETIC_FIXTURE:
        return "SYNTHETIC_FIXTURE"
    if classification == ProposalClassification.RECOGNIZED_SOURCE_BACKED:
        return "SOURCE_BACKED_UNVERIFIED_AUTHORITY"
    if classification == ProposalClassification.UNKNOWN_UNAVAILABLE:
        return "UNKNOWN_UNAVAILABLE"
    if classification == ProposalClassification.UNSUPPORTED_SOURCE_VERSION:
        return "UNSUPPORTED_SOURCE_VERSION"
    return "INVALID_EVIDENCE"


def _claims_snapshot(claims: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(claims, Mapping):
        raise EventRejected("caller scope assertions must be a mapping")
    snap: dict[str, Any] = {}
    for key, value in claims.items():
        if key == "scope" and isinstance(value, Mapping):
            snap[key] = dict(value)
        else:
            snap[key] = value
    return snap


def _resolve_scope(*, caller_claims: Mapping[str, Any], simulation: SyntheticSimulationContext) -> ScopeMatch:
    if not isinstance(simulation, SyntheticSimulationContext):
        raise AuthorityUnavailable("separate synthetic simulation context is required")
    if simulation.provenance != "SYNTHETIC_FIXTURE_ONLY" or simulation.production_authority:
        raise AuthorityUnavailable("production scope authority is not implemented in CP02")
    # Keep caller claims and the independently supplied fixture context distinct.
    return compare_scope_claims(
        trusted_context=simulation.scope_context,
        claims=_claims_snapshot(caller_claims),
    )


def _resolve_consumer_scope(
    *, trusted_scope: TrustedScopeContext, caller_scope_claims: Mapping[str, Any],
) -> ScopeIdentity:
    """Validate all five read-scope dimensions at each consumer query boundary."""
    if not isinstance(trusted_scope, TrustedScopeContext):
        raise AuthorityUnavailable("separate trusted synthetic scope is required for consumer reads")
    if trusted_scope.provenance != "synthetic_fixture":
        raise AuthorityUnavailable("consumer reads only support a synthetic fixture scope")
    match = compare_scope_claims(
        trusted_context=trusted_scope,
        claims=_claims_snapshot(caller_scope_claims),
    )
    if match.authority_status != "SYNTHETIC_FIXTURE_ONLY" or match.dispatch_permitted:
        raise AuthorityUnavailable("consumer scope comparison is not a dispatch authority")
    return match.identity


def _incident_identity(scope: ScopeIdentity, mapping: SyntheticPolicyMapping,
                       resource_id: str) -> tuple[str, str, str]:
    identity = {
        "schema_version": "p7-incident-identity/1",
        "trusted_simulation_scope": _scope_dict(scope),
        "resource_type": mapping.resource_type,
        "resource_id": resource_id,
        "fault_code": mapping.fault_code,
    }
    digest = _sha256(_canonical_bytes(identity))
    return "p7ik-" + digest, "p7i-" + digest, _canonical_bytes(identity).decode("utf-8")


def _mapping_payload(mapping: SyntheticPolicyMapping | None) -> dict[str, Any] | None:
    if mapping is None:
        return None
    return {
        "mapping_id": mapping.mapping_id,
        "policy_schema_version": mapping.policy_schema_version,
        "policy_classification": mapping.policy_classification,
        "production_approved": mapping.production_approved,
        "source_family": mapping.source_family,
        "source_ref": mapping.source_ref,
        "source_version": mapping.source_version,
        "source_blob_sha1": mapping.source_blob_sha1,
        "source_provenance": mapping.source_provenance,
        "source_state": mapping.source_state,
        "source_synthetic_required": mapping.source_synthetic,
        "source_clock_id": mapping.source_clock_id,
        "eligible_evidence_statuses": sorted(mapping.eligible_evidence_statuses),
        "effect": mapping.effect,
        "resource_type": mapping.resource_type,
        "fault_code": mapping.fault_code,
        "synthetic_severity": mapping.severity,
        "synthetic_severity_rank": mapping.severity_rank,
        "recovery_max_age_seconds_synthetic_only": mapping.recovery_max_age_seconds,
        "required_recovery_policy_version": mapping.required_recovery_policy_version,
    }


def _event_decision_for_unmapped(evidence_status: str) -> str:
    if evidence_status in {"UNAVAILABLE", "UNKNOWN_UNAVAILABLE"}:
        return "UNKNOWN_UNAVAILABLE_PRESERVED_NO_LIFECYCLE_EFFECT"
    if evidence_status in {"INVALID", "INVALID_EVIDENCE"}:
        return "INVALID_EVIDENCE_PRESERVED_NO_LIFECYCLE_EFFECT"
    if evidence_status == "STALE":
        return "STALE_NOT_HEALTHY_PRESERVED_NO_LIFECYCLE_EFFECT"
    if evidence_status == "OFFLINE_LABEL":
        return "OFFLINE_LABEL_PRESERVED_NOT_PHYSICAL_FAULT"
    if evidence_status == "UNSUPPORTED_SOURCE_VERSION":
        return "UNSUPPORTED_SOURCE_VERSION_PRESERVED_NO_LIFECYCLE_EFFECT"
    return "POLICY_UNAVAILABLE_PRESERVED_NO_LIFECYCLE_EFFECT"


class IncidentStore:
    """File-backed SQLite fixture store with explicit writes and append-only evidence.

    The database path is mandatory and should point to an isolated test/simulation
    location. This implementation has no production deployment, migration, or
    storage qualification claim. Each operation opens its own connection and uses
    `BEGIN IMMEDIATE`, durable uniqueness, and explicit commit/rollback. Every
    consumer-facing read requires separately supplied synthetic scope plus matching
    five-dimension caller claims and filters inside its SQL query. No unscoped raw
    administrative/test diagnostic API is exposed; internal transaction readers
    are private and do not create production authentication or grants.
    """

    def __init__(self, database_path: str | Path, *, busy_timeout_ms: int = 5000):
        if str(database_path) == ":memory:":
            raise LifecycleIntegrityError("CP02 requires an isolated file-backed SQLite fixture")
        self.database_path = Path(database_path).expanduser().resolve()
        if self.database_path.exists() and self.database_path.is_dir():
            raise LifecycleIntegrityError("database_path must name a file")
        if not isinstance(busy_timeout_ms, int) or busy_timeout_ms < 1:
            raise LifecycleIntegrityError("busy_timeout_ms must be a positive integer")
        self.busy_timeout_ms = busy_timeout_ms
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize_schema()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            str(self.database_path), timeout=self.busy_timeout_ms / 1000.0,
            isolation_level=None,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute(f"PRAGMA busy_timeout={self.busy_timeout_ms}")
        connection.execute("PRAGMA synchronous=FULL")
        return connection

    def _initialize_schema(self) -> None:
        connection = self._connect()
        try:
            connection.execute("PRAGMA journal_mode=WAL")
            version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            if version not in (0, SQLITE_SCHEMA_VERSION):
                raise LifecycleIntegrityError(f"unsupported CP02 SQLite schema version {version}")
            # executescript commits any transaction already open, so the transaction
            # boundaries are part of the script itself and remain explicit.
            connection.executescript(
                "BEGIN IMMEDIATE;\n" + _SCHEMA_SQL
                + f"\nPRAGMA user_version={SQLITE_SCHEMA_VERSION};\nCOMMIT;"
            )
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()

    def admit_event(
        self,
        *,
        source: ProducerEvidence,
        caller_scope_claims: Mapping[str, Any],
        trusted_simulation: SyntheticSimulationContext,
        source_observed_at: str | None,
        received_at: str,
        processed_at: str,
        resource_id: str | None = None,
        mapping_id: str | None = None,
        recovery_evidence: RecoveryEvidence | None = None,
    ) -> AdmissionResult:
        """Validate, preserve, correlate, and transactionally project one event.

        Source observation, receipt, processing, and trusted simulation times are
        distinct columns and payload fields. Only the separately supplied synthetic
        simulation time participates in lifecycle order. F01 validates each instant;
        no implicit wall-clock or production freshness threshold is used.
        """
        if not isinstance(source, ProducerEvidence):
            raise EventRejected("source must be ProducerEvidence")
        claims = _claims_snapshot(caller_scope_claims)
        scope_match = _resolve_scope(caller_claims=claims, simulation=trusted_simulation)
        scope_identity = scope_match.identity
        if scope_match.authority_status != "SYNTHETIC_FIXTURE_ONLY" or scope_match.dispatch_permitted:
            raise AuthorityUnavailable("CP02 only admits an explicitly synthetic scope match")

        received = _validated_timestamp(received_at, "received_at")
        processed = _validated_timestamp(processed_at, "processed_at")
        simulation_at = _validated_timestamp(trusted_simulation.simulation_at, "simulation_at")
        observation, observation_status = _optional_observation(source_observed_at)
        time_consistency_status = _time_consistency_status(
            observation=observation,
            observation_status=observation_status,
            received_at=received,
            processed_at=processed,
            simulation_at=simulation_at,
        )

        try:
            adapter_source = SourceEvidence(
                scope=EvidenceScope(*scope_identity.as_tuple()),
                source_family=source.source_family,
                source_record_id=source.source_record_id,
                source_event_id=source.source_event_id,
                source_state=source.source_state,
            )
            candidate = build_notification_candidate(adapter_source)
        except EvidenceError as exc:
            raise EventRejected("CP01 adapter rejected source/scope evidence") from exc

        proposal = None
        if observation_status == "VALID":
            proposal = propose_source_record(source.as_record(evidence_timestamp=observation))
        evidence_status = _evidence_status(source, observation, observation_status, proposal)
        mapping = self._resolve_mapping(mapping_id, source, resource_id)
        if mapping is not None and mapping.effect in {"FAULT", "RECOVERY"}:
            _required_text(resource_id, "resource_id", limit=128)
        if mapping is None and resource_id is not None:
            _required_text(resource_id, "resource_id", limit=128)
        if mapping is not None and mapping.effect == "OBSERVATION" and resource_id is not None:
            _required_text(resource_id, "resource_id", limit=128)
        if recovery_evidence is not None and not isinstance(recovery_evidence, RecoveryEvidence):
            raise EventRejected("recovery_evidence has an unsupported type")

        event_id = candidate.candidate_id
        incident_key = incident_id = identity_json = None
        if mapping is not None and mapping.effect in {"FAULT", "RECOVERY"}:
            incident_key, incident_id, identity_json = _incident_identity(scope_identity, mapping, resource_id or "")
        policy_status = (
            "SYNTHETIC_FIXTURE_POLICY_UNAPPROVED_FOR_PRODUCTION"
            if mapping is not None else "UNAVAILABLE_NO_APPROVED_PRODUCTION_MAPPING"
        )
        producer_payload = _producer_dict(source)
        recovery_payload = recovery_evidence.as_payload() if recovery_evidence is not None else None
        base_payload = {
            "schema_version": EVENT_SCHEMA_VERSION,
            "event_identity": {
                "event_id": event_id,
                "candidate_schema": "p7-evidence-candidate/1",
                "candidate_fingerprint_sha256": candidate.evidence_sha256,
            },
            "caller_scope_assertions": claims,
            "trusted_simulation_fixture": {
                "scope_identity": _scope_dict(scope_identity),
                "scope_context_ref": trusted_simulation.scope_context.context_ref,
                "simulation_context_ref": trusted_simulation.context_ref,
                "provenance": trusted_simulation.provenance,
                "production_authority": trusted_simulation.production_authority,
            },
            "source_producer_assertion": producer_payload,
            "source_proposal": _proposal_payload(proposal),
            "source_observed_at": observation,
            "source_observation_validation": observation_status,
            "received_at": received,
            "processed_at": processed,
            "trusted_simulation_at": simulation_at,
            "resource_id_claim": resource_id,
            "synthetic_mapping": _mapping_payload(mapping),
            "source_clock_id": mapping.source_clock_id if mapping is not None else None,
            "time_consistency_status": time_consistency_status,
            "policy_status": policy_status,
            "recovery_evidence_fixture": recovery_payload,
        }
        # Receipt, processing, and trusted simulation times belong to immutable
        # admission-attempt history, not producer event identity. Thus a redelivery
        # with a later receipt is a replay, while every distinct attempt time remains
        # durably visible in event_attempt_log.
        immutable_event_payload = {
            key: value for key, value in base_payload.items()
            if key not in {"received_at", "processed_at", "trusted_simulation_at"}
        }
        content_hash = _sha256(_canonical_bytes(immutable_event_payload))

        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT * FROM event_log WHERE event_id=?", (event_id,)
            ).fetchone()
            if existing is not None:
                if existing["content_sha256"] == content_hash:
                    existing_incident = self._snapshot_for_row(connection, existing)
                    self._append_attempt(
                        connection=connection, event_id=event_id,
                        received_at=received, processed_at=processed,
                        simulation_at=simulation_at, decision="REPLAY_SUPPRESSED",
                        context_ref=trusted_simulation.context_ref,
                    )
                    connection.execute("COMMIT")
                    return AdmissionResult(
                        event_id=event_id,
                        decision="REPLAY_SUPPRESSED",
                        incident_id=existing["incident_id"],
                        episode_id=existing["episode_id"],
                        status=existing_incident.status if existing_incident else None,
                        severity=existing_incident.severity if existing_incident else None,
                        evidence_status=existing["evidence_status"],
                        policy_status=existing["policy_status"],
                        duplicate=True,
                    )
                raise EventIdentityConflict("same event identity has conflicting immutable content")

            decision = _event_decision_for_unmapped(evidence_status)
            transition: dict[str, Any] | None = None
            snapshot: IncidentSnapshot | None = None
            incident_episode_id: str | None = None
            if mapping is None:
                decision = _event_decision_for_unmapped(evidence_status)
            elif mapping.effect == "OBSERVATION":
                decision = (
                    self._non_transition_decision(evidence_status)
                    if evidence_status in {"OFFLINE_LABEL", "UNKNOWN_UNAVAILABLE", "INVALID", "INVALID_EVIDENCE", "STALE", "UNAVAILABLE"}
                    else "OBSERVATION_ONLY_NO_INCIDENT_POLICY"
                )
            elif evidence_status not in mapping.eligible_evidence_statuses:
                decision = self._non_transition_decision(evidence_status)
            elif time_consistency_status != "TIME_CONSISTENT":
                decision = _time_ineligible_decision(time_consistency_status)
            elif mapping.effect == "FAULT":
                decision, incident_episode_id, transition = self._apply_fault(
                    connection=connection,
                    event_id=event_id,
                    incident_key=incident_key,
                    incident_id=incident_id,
                    identity_json=identity_json,
                    scope_identity=scope_identity,
                    mapping=mapping,
                    resource_id=resource_id or "",
                    source=source,
                    observation=observation,
                    simulation_at=simulation_at,
                )
            elif mapping.effect == "RECOVERY":
                decision, incident_episode_id, transition = self._apply_recovery(
                    connection=connection,
                    event_id=event_id,
                    incident_key=incident_key,
                    incident_id=incident_id,
                    mapping=mapping,
                    resource_id=resource_id or "",
                    source=source,
                    observation=observation,
                    simulation_at=simulation_at,
                    recovery_evidence=recovery_evidence,
                )

            if incident_id is not None and incident_episode_id is not None:
                snapshot = self._get_incident_in_scope(
                    connection, incident_id, incident_episode_id, scope_identity,
                )
            final_payload = dict(base_payload)
            final_payload["admission"] = {
                "decision": decision,
                "incident_id": incident_id if incident_episode_id else None,
                "episode_id": incident_episode_id,
                "evidence_status": evidence_status,
                "policy_status": policy_status,
                "production_approved": False,
            }
            payload_bytes = _canonical_bytes(final_payload)
            connection.execute(
                """INSERT INTO event_log (
                    event_id, content_sha256, candidate_fingerprint_sha256, schema_version,
                    source_family, source_ref, source_version, source_blob_sha1,
                    source_record_id, source_event_id, source_state, source_synthetic,
                    source_observed_at, source_observation_validation, received_at,
                    processed_at, simulation_at, scope_json, resource_type, resource_id,
                    fault_code, mapping_id, policy_version, policy_status, evidence_status,
                    proposal_classification, decision, incident_id, episode_id,
                    payload_json, payload_sha256
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    event_id, content_hash, candidate.evidence_sha256, EVENT_SCHEMA_VERSION,
                    source.source_family, source.source_ref, source.source_version,
                    source.source_blob_sha1, source.source_record_id, source.source_event_id,
                    source.source_state, int(source.synthetic), observation, observation_status,
                    received, processed, simulation_at, _canonical_bytes(_scope_dict(scope_identity)).decode("utf-8"),
                    mapping.resource_type if mapping else None, resource_id,
                    mapping.fault_code if mapping else None, mapping.mapping_id if mapping else None,
                    mapping.policy_schema_version if mapping else None, policy_status, evidence_status,
                    proposal.classification.value if proposal else "UNAVAILABLE_SOURCE_OBSERVATION",
                    decision, incident_id if incident_episode_id else None, incident_episode_id,
                    payload_bytes.decode("utf-8"), _sha256(payload_bytes),
                ),
            )
            if transition is not None:
                self._append_audit(
                    connection=connection, event_id=event_id,
                    incident_id=incident_id or "", episode_id=incident_episode_id or "",
                    action=transition["action"], simulation_at=simulation_at,
                    payload=transition["payload"],
                )
            self._append_attempt(
                connection=connection, event_id=event_id,
                received_at=received, processed_at=processed,
                simulation_at=simulation_at, decision=decision,
                context_ref=trusted_simulation.context_ref,
            )
            connection.execute("COMMIT")
            return AdmissionResult(
                event_id=event_id,
                decision=decision,
                incident_id=incident_id if incident_episode_id else None,
                episode_id=incident_episode_id,
                status=snapshot.status if snapshot else None,
                severity=snapshot.severity if snapshot else None,
                evidence_status=evidence_status,
                policy_status=policy_status,
            )
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()

    @staticmethod
    def _resolve_mapping(mapping_id: str | None, source: ProducerEvidence,
                         resource_id: str | None) -> SyntheticPolicyMapping | None:
        if mapping_id is None:
            return None
        if not isinstance(mapping_id, str) or mapping_id not in _SYNTHETIC_MAPPINGS:
            raise PolicyMappingRefused("unknown policy mapping is refused; missing policy remains unavailable")
        mapping = _SYNTHETIC_MAPPINGS[mapping_id]
        if (source.source_family != mapping.source_family
                or source.source_ref != mapping.source_ref
                or source.source_version != mapping.source_version
                or source.source_blob_sha1 != mapping.source_blob_sha1
                or source.provenance != mapping.source_provenance
                or source.source_state != mapping.source_state
                or source.synthetic is not mapping.source_synthetic):
            raise PolicyMappingRefused(
                "producer family/ref/version/blob/provenance/state is not bound to this fixture mapping"
            )
        if not _supported_source_blob_matches(mapping.source_ref, mapping.source_blob_sha1):
            raise PolicyMappingRefused("mapping source ref/blob is not the supported repository source")
        if mapping.effect in {"FAULT", "RECOVERY"}:
            _required_text(resource_id, "resource_id", limit=128)
        return mapping

    @staticmethod
    def _non_transition_decision(evidence_status: str) -> str:
        return _event_decision_for_unmapped(evidence_status)

    @staticmethod
    def _episode_id(incident_id: str, episode: int) -> str:
        return f"{incident_id}-e{episode:06d}"

    def _apply_fault(
        self, *, connection: sqlite3.Connection, event_id: str,
        incident_key: str | None, incident_id: str | None, identity_json: str | None,
        scope_identity: ScopeIdentity, mapping: SyntheticPolicyMapping,
        resource_id: str, source: ProducerEvidence, observation: str | None,
        simulation_at: str,
    ) -> tuple[str, str | None, dict[str, Any] | None]:
        if incident_key is None or incident_id is None or identity_json is None:
            raise LifecycleIntegrityError("fault mapping has no complete incident identity")
        if observation is None:
            return "UNAVAILABLE_SOURCE_OBSERVATION_PRESERVED", None, None
        latest = connection.execute(
            "SELECT * FROM incident_projection WHERE incident_id=? ORDER BY episode DESC LIMIT 1",
            (incident_id,),
        ).fetchone()
        new_episode = 1
        if latest is not None and latest["status"] == "ACTIVE":
            order_decision = self._order_decision(
                connection=connection, current=latest,
                source_clock_id=mapping.source_clock_id,
                observation=observation, simulation_at=simulation_at,
            )
            if order_decision is not None:
                return order_decision, latest["episode_id"], None
            if mapping.severity_rank is not None and mapping.severity_rank > latest["severity_rank"]:
                connection.execute(
                    """UPDATE incident_projection SET severity=?, severity_rank=?,
                       policy_id=?, policy_version=?, latest_evidence_simulation_at=?,
                       latest_source_observed_at=?, latest_source_family=?, latest_source_ref=?,
                       latest_source_version=?, latest_event_id=?
                       WHERE incident_id=? AND episode=? AND status='ACTIVE'""",
                    (mapping.severity, mapping.severity_rank, mapping.mapping_id,
                     mapping.policy_schema_version, simulation_at, observation,
                     source.source_family, source.source_ref, source.source_version,
                     event_id, incident_id, latest["episode"]),
                )
                return "SEVERITY_ESCALATED", latest["episode_id"], {
                    "action": "SEVERITY_ESCALATED",
                    "payload": {
                        "previous_severity": latest["severity"],
                        "new_severity": mapping.severity,
                        "previous_rank": latest["severity_rank"],
                        "new_rank": mapping.severity_rank,
                        "mapping_id": mapping.mapping_id,
                        "policy_version": mapping.policy_schema_version,
                        "production_approved": False,
                    },
                }
            connection.execute(
                """UPDATE incident_projection SET latest_evidence_simulation_at=?,
                   latest_source_observed_at=?, latest_source_family=?, latest_source_ref=?,
                   latest_source_version=?, latest_event_id=?
                   WHERE incident_id=? AND episode=? AND status='ACTIVE'""",
                (simulation_at, observation, source.source_family, source.source_ref,
                 source.source_version, event_id, incident_id, latest["episode"]),
            )
            return "STORM_SUPPRESSED_CORRELATED_TO_ACTIVE_EPISODE", latest["episode_id"], None

        if latest is not None:
            # A recurrence is a new episode only after an earlier evidence-based resolution.
            resolved_simulation = latest["resolved_simulation_at"]
            resolved_observation = latest["resolution_observed_at"]
            if (latest["status"] != "RESOLVED" or resolved_simulation is None
                    or resolved_observation is None):
                return "UNAVAILABLE_PRIOR_EPISODE_STATE_FAIL_CLOSED", latest["episode_id"], None
            resolved_clock = self._source_clock_for_event(connection, latest["resolved_event_id"])
            if resolved_clock is None:
                return "SOURCE_CLOCK_ID_UNAVAILABLE_PRESERVED", latest["episode_id"], None
            if resolved_clock != mapping.source_clock_id:
                return "UNORDERED_SOURCE_CLOCK_PRESERVED", latest["episode_id"], None
            observation_cmp = _instant(observation) - _instant(resolved_observation)
            if observation_cmp.total_seconds() < 0:
                return "OUT_OF_ORDER_PRESERVED", latest["episode_id"], None
            if observation_cmp.total_seconds() == 0:
                return "ORDERING_AMBIGUOUS_PRESERVED", latest["episode_id"], None
            simulation_cmp = _instant(simulation_at) - _instant(resolved_simulation)
            if simulation_cmp.total_seconds() < 0:
                return "SIMULATION_ORDER_CONFLICT_PRESERVED", latest["episode_id"], None
            if simulation_cmp.total_seconds() == 0:
                return "ORDERING_AMBIGUOUS_PRESERVED", latest["episode_id"], None
            new_episode = latest["episode"] + 1

        episode_id = self._episode_id(incident_id, new_episode)
        action = "INCIDENT_OPENED" if new_episode == 1 else "NEW_EPISODE_OPENED"
        connection.execute(
            """INSERT INTO incident_projection (
                incident_key, incident_id, episode_id, episode, identity_json, scope_json,
                resource_type, resource_id, fault_code, status, severity, severity_rank,
                policy_id, policy_version, policy_status, opened_event_id,
                opened_simulation_at, latest_evidence_simulation_at,
                latest_source_observed_at, latest_source_family, latest_source_ref,
                latest_source_version, latest_event_id, resolution_status,
                resolved_event_id, resolved_simulation_at, resolution_observed_at,
                resolution_source_family, resolution_source_ref, resolution_source_version
            ) VALUES (?,?,?,?,?,?,?,?,?,'ACTIVE',?,?,?,?,?,?,?,?,?,?,?,?,?,'UNAVAILABLE',NULL,NULL,NULL,NULL,NULL,NULL)""",
            (incident_key, incident_id, episode_id, new_episode, identity_json,
             _canonical_bytes(_scope_dict(scope_identity)).decode("utf-8"),
             mapping.resource_type, resource_id, mapping.fault_code,
             mapping.severity, mapping.severity_rank, mapping.mapping_id,
             mapping.policy_schema_version,
             "SYNTHETIC_FIXTURE_POLICY_UNAPPROVED_FOR_PRODUCTION",
             event_id, simulation_at, simulation_at, observation, source.source_family,
             source.source_ref, source.source_version, event_id),
        )
        return ("INCIDENT_OPENED" if new_episode == 1 else "NEW_EPISODE_OPENED"), episode_id, {
            "action": action,
            "payload": {
                "incident_identity": json.loads(identity_json),
                "severity": mapping.severity,
                "severity_rank": mapping.severity_rank,
                "mapping_id": mapping.mapping_id,
                "policy_version": mapping.policy_schema_version,
                "policy_classification": mapping.policy_classification,
                "production_approved": False,
                "episode": new_episode,
            },
        }

    @staticmethod
    def _source_clock_for_event(connection: sqlite3.Connection, event_id: str | None) -> str | None:
        if not isinstance(event_id, str) or not event_id:
            return None
        row = connection.execute(
            "SELECT mapping_id FROM event_log WHERE event_id=?", (event_id,)
        ).fetchone()
        mapping = _SYNTHETIC_MAPPINGS.get(row["mapping_id"]) if row is not None else None
        return mapping.source_clock_id if mapping is not None else None

    def _order_decision(
        self, *, connection: sqlite3.Connection, current: sqlite3.Row,
        source_clock_id: str, observation: str, simulation_at: str,
    ) -> str | None:
        """Order only within the exact fixture source clock; other clocks are incomparable."""
        previous_clock = self._source_clock_for_event(connection, current["latest_event_id"])
        if previous_clock is None:
            return "SOURCE_CLOCK_ID_UNAVAILABLE_PRESERVED"
        if previous_clock != source_clock_id:
            return "UNORDERED_SOURCE_CLOCK_PRESERVED"
        previous_observation = current["latest_source_observed_at"]
        if previous_observation is None:
            return "SOURCE_OBSERVATION_ORDER_UNAVAILABLE_PRESERVED"
        observed_delta = _instant(observation) - _instant(previous_observation)
        if observed_delta.total_seconds() < 0:
            return "OUT_OF_ORDER_PRESERVED"
        if observed_delta.total_seconds() == 0:
            return "ORDERING_AMBIGUOUS_PRESERVED"

        # Simulation order is a veto after source-clock order is established; it
        # can never independently authorize escalation, recovery, or recurrence.
        previous_simulation = current["latest_evidence_simulation_at"]
        simulation_delta = _instant(simulation_at) - _instant(previous_simulation)
        if simulation_delta.total_seconds() < 0:
            return "SIMULATION_ORDER_CONFLICT_PRESERVED"
        if simulation_delta.total_seconds() == 0:
            return "ORDERING_AMBIGUOUS_PRESERVED"
        return None

    def _apply_recovery(
        self, *, connection: sqlite3.Connection, event_id: str,
        incident_key: str | None, incident_id: str | None,
        mapping: SyntheticPolicyMapping, resource_id: str,
        source: ProducerEvidence, observation: str | None, simulation_at: str,
        recovery_evidence: RecoveryEvidence | None,
    ) -> tuple[str, str | None, dict[str, Any] | None]:
        if incident_key is None or incident_id is None:
            raise LifecycleIntegrityError("recovery mapping has no complete incident identity")
        active = connection.execute(
            """SELECT * FROM incident_projection
               WHERE incident_id=? AND status='ACTIVE' ORDER BY episode DESC LIMIT 1""",
            (incident_id,),
        ).fetchone()
        if active is None:
            latest = connection.execute(
                "SELECT episode_id FROM incident_projection WHERE incident_id=? ORDER BY episode DESC LIMIT 1",
                (incident_id,),
            ).fetchone()
            return "RECOVERY_REJECTED_NO_OPEN_INCIDENT", latest["episode_id"] if latest else None, None
        if observation is None:
            return "RECOVERY_REJECTED_UNAVAILABLE_SOURCE_OBSERVATION", active["episode_id"], None
        order_decision = self._order_decision(
            connection=connection, current=active,
            source_clock_id=mapping.source_clock_id,
            observation=observation, simulation_at=simulation_at,
        )
        if order_decision is not None:
            return order_decision, active["episode_id"], None
        eligible, rejection = _recovery_is_eligible(
            recovery_evidence=recovery_evidence,
            mapping=mapping,
            active=active,
            incident_id=incident_id,
            episode_id=active["episode_id"],
            resource_id=resource_id,
            source=source,
            observation=observation,
            simulation_at=simulation_at,
        )
        if not eligible:
            return rejection, active["episode_id"], None

        connection.execute(
            """UPDATE incident_projection SET status='RESOLVED',
               latest_evidence_simulation_at=?, latest_source_observed_at=?,
               latest_source_family=?, latest_source_ref=?, latest_source_version=?,
               latest_event_id=?, resolution_status='SYNTHETIC_POLICY_EVIDENCE_ACCEPTED',
               resolved_event_id=?, resolved_simulation_at=?, resolution_observed_at=?,
               resolution_source_family=?, resolution_source_ref=?, resolution_source_version=?
               WHERE incident_id=? AND episode=? AND status='ACTIVE'""",
            (simulation_at, observation, source.source_family, source.source_ref,
             source.source_version, event_id, event_id, simulation_at, observation,
             source.source_family, source.source_ref, source.source_version,
             incident_id, active["episode"]),
        )
        return "INCIDENT_RESOLVED_BY_SYNTHETIC_EVIDENCE", active["episode_id"], {
            "action": "INCIDENT_RESOLVED",
            "payload": {
                "recovery_evidence": recovery_evidence.as_payload() if recovery_evidence else None,
                "mapping_id": mapping.mapping_id,
                "policy_version": mapping.policy_schema_version,
                "recovery_policy_version": mapping.required_recovery_policy_version,
                "policy_classification": mapping.policy_classification,
                "production_approved": False,
                "resolution_status": "SYNTHETIC_POLICY_EVIDENCE_ACCEPTED",
            },
        }

    @staticmethod
    def _append_attempt(*, connection: sqlite3.Connection, event_id: str,
                        received_at: str, processed_at: str, simulation_at: str,
                        decision: str, context_ref: str) -> None:
        attempt_payload = {
            "schema_version": "p7-incident-admission-attempt/1",
            "event_id": event_id,
            "received_at": received_at,
            "processed_at": processed_at,
            "trusted_simulation_at": simulation_at,
            "simulation_context_ref": context_ref,
            "decision": decision,
            "production_approved": False,
        }
        payload_bytes = _canonical_bytes(attempt_payload)
        attempt_id = "p7attempt-" + _sha256(_canonical_bytes([
            "p7-incident-attempt/1", event_id, received_at,
            processed_at, simulation_at, decision,
        ]))
        connection.execute(
            """INSERT OR IGNORE INTO event_attempt_log (
                attempt_id, event_id, received_at, processed_at, simulation_at,
                decision, payload_json, payload_sha256
            ) VALUES (?,?,?,?,?,?,?,?)""",
            (attempt_id, event_id, received_at, processed_at, simulation_at,
             decision, payload_bytes.decode("utf-8"), _sha256(payload_bytes)),
        )

    @staticmethod
    def _append_audit(*, connection: sqlite3.Connection, event_id: str,
                      incident_id: str, episode_id: str, action: str,
                      simulation_at: str, payload: Mapping[str, Any]) -> None:
        audit_payload = dict(payload)
        audit_payload["production_approved"] = False
        payload_bytes = _canonical_bytes(audit_payload)
        audit_id = "p7a-" + _sha256(_canonical_bytes([
            "p7-incident-audit/1", event_id, incident_id, episode_id, action,
        ]))
        connection.execute(
            """INSERT INTO lifecycle_audit (
                audit_id, event_id, incident_id, episode_id, action, simulation_at,
                payload_json, payload_sha256
            ) VALUES (?,?,?,?,?,?,?,?)""",
            (audit_id, event_id, incident_id, episode_id, action, simulation_at,
             payload_bytes.decode("utf-8"), _sha256(payload_bytes)),
        )

    def record_interaction(
        self,
        *,
        interaction_id: str,
        actor_id: str,
        actor_scope_claims: Mapping[str, Any],
        actor_authorization: SyntheticActorAuthorization,
        trusted_simulation: SyntheticSimulationContext,
        target_incident_id: str,
        target_episode_id: str,
        action: str,
        action_at: str,
        received_at: str,
        processed_at: str,
    ) -> InteractionResult:
        """Append ACK/read/mute history; these actions can never resolve an incident."""
        _required_text(interaction_id, "interaction_id", limit=128)
        _required_text(actor_id, "actor_id", limit=128)
        _required_text(target_incident_id, "target_incident_id", limit=128)
        _required_text(target_episode_id, "target_episode_id", limit=160)
        if not isinstance(action, str) or action not in _INTERACTIONS:
            raise InteractionRefused("only acknowledge, read, and mute are recorded; none resolves")
        if not isinstance(actor_authorization, SyntheticActorAuthorization):
            raise ActorAuthorizationRefused("separate synthetic actor context is required")
        if not isinstance(trusted_simulation, SyntheticSimulationContext):
            raise AuthorityUnavailable("separate synthetic simulation scope is required")
        if actor_authorization.actor_id != actor_id:
            raise ActorAuthorizationRefused("actor claim does not match the separate fixture")
        if actor_authorization.scope_context != trusted_simulation.scope_context:
            raise ActorAuthorizationRefused("actor and simulation fixture scopes differ")
        if action not in actor_authorization.allowed_actions:
            raise ActorAuthorizationRefused("action is not allowed by the synthetic actor fixture")
        if (actor_authorization.authority_class != "SYNTHETIC_FIXTURE_ONLY"
                or actor_authorization.production_authority):
            raise ActorAuthorizationRefused("production actor authority is unavailable in CP02")
        claims = _claims_snapshot(actor_scope_claims)
        scope_match = _resolve_scope(caller_claims=claims, simulation=trusted_simulation)
        if scope_match.dispatch_permitted or scope_match.authority_status != "SYNTHETIC_FIXTURE_ONLY":
            raise ActorAuthorizationRefused("interaction scope is not a synthetic fixture match")
        action_timestamp = _validated_timestamp(action_at, "interaction action_at")
        received = _validated_timestamp(received_at, "interaction received_at")
        processed = _validated_timestamp(processed_at, "interaction processed_at")
        simulation_at = _validated_timestamp(trusted_simulation.simulation_at, "interaction simulation_at")
        base_payload = {
            "schema_version": INTERACTION_SCHEMA_VERSION,
            "interaction_id": interaction_id,
            "actor_claim": actor_id,
            "actor_fixture": {
                "actor_id": actor_authorization.actor_id,
                "fixture_ref": actor_authorization.fixture_ref,
                "authority_class": actor_authorization.authority_class,
                "production_authority": actor_authorization.production_authority,
                "allowed_actions": sorted(actor_authorization.allowed_actions),
            },
            "caller_scope_assertions": claims,
            "trusted_simulation_fixture": {
                "scope_identity": _scope_dict(scope_match.identity),
                "context_ref": trusted_simulation.context_ref,
                "simulation_at": simulation_at,
                "provenance": trusted_simulation.provenance,
            },
            "target": {
                "incident_id": target_incident_id,
                "episode_id": target_episode_id,
            },
            "action": action,
            "mute_semantics": (
                "INTERACTION_HISTORY_ONLY_NO_PREFERENCE_OR_EXPIRY_CONTRACT"
                if action == "mute" else None
            ),
            "action_at": action_timestamp,
            "received_at": received,
            "processed_at": processed,
            "resolution_effect": False,
            "lifecycle_changed": False,
        }
        content_hash = _sha256(_canonical_bytes(base_payload))
        payload_bytes = _canonical_bytes({
            **base_payload,
            "authorization_status": "SYNTHETIC_FIXTURE_MATCH_ONLY",
            "decision": "INTERACTION_RECORDED",
            "production_authority": False,
        })

        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            scope_json = _canonical_bytes(_scope_dict(scope_match.identity)).decode("utf-8")
            existing = connection.execute(
                """SELECT * FROM interaction_log
                   WHERE interaction_id=? AND scope_json=?""",
                (interaction_id, scope_json),
            ).fetchone()
            if existing is not None:
                if existing["content_sha256"] == content_hash:
                    connection.execute("COMMIT")
                    return InteractionResult(
                        interaction_id=interaction_id,
                        decision="REPLAY_SUPPRESSED",
                        action=existing["action"],
                        incident_id=existing["incident_id"],
                        episode_id=existing["episode_id"],
                        authorization_status=existing["authorization_status"],
                    )
                raise InteractionIdentityConflict("same interaction ID has conflicting immutable content")
            incident = connection.execute(
                """SELECT incident_id, episode_id FROM incident_projection
                   WHERE incident_id=? AND episode_id=? AND scope_json=?""",
                (target_incident_id, target_episode_id, scope_json),
            ).fetchone()
            if incident is None:
                # Same result for an unknown ID and a known foreign ID: no target
                # existence disclosure crosses this query boundary.
                raise InteractionRefused("interaction target is unavailable")
            inserted = connection.execute(
                """INSERT OR IGNORE INTO interaction_log (
                    interaction_id, content_sha256, schema_version, actor_id, action,
                    incident_id, episode_id, scope_json, action_at, received_at,
                    processed_at, simulation_at, authorization_status,
                    lifecycle_changed, resolution_effect, decision, payload_json,
                    payload_sha256
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,0,0,'INTERACTION_RECORDED',?,?)""",
                (interaction_id, content_hash, INTERACTION_SCHEMA_VERSION, actor_id,
                 action, target_incident_id, target_episode_id,
                 _canonical_bytes(_scope_dict(scope_match.identity)).decode("utf-8"),
                 action_timestamp, received, processed, simulation_at,
                 "SYNTHETIC_FIXTURE_MATCH_ONLY", payload_bytes.decode("utf-8"),
                 _sha256(payload_bytes)),
            )
            if inserted.rowcount != 1:
                raise InteractionRefused("interaction record is unavailable in this scope")
            connection.execute("COMMIT")
            return InteractionResult(
                interaction_id=interaction_id,
                decision="INTERACTION_RECORDED",
                action=action,
                incident_id=target_incident_id,
                episode_id=target_episode_id,
            )
        except Exception:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise
        finally:
            connection.close()

    @staticmethod
    def _snapshot_for_row(connection: sqlite3.Connection, row: sqlite3.Row) -> IncidentSnapshot | None:
        if row["incident_id"] is None or row["episode_id"] is None:
            return None
        incident_row = connection.execute(
            "SELECT * FROM incident_projection WHERE incident_id=? AND episode_id=?",
            (row["incident_id"], row["episode_id"]),
        ).fetchone()
        return IncidentStore._snapshot_from_row(incident_row) if incident_row else None

    @staticmethod
    def _snapshot_from_row(row: sqlite3.Row) -> IncidentSnapshot:
        return IncidentSnapshot(
            incident_id=row["incident_id"],
            episode_id=row["episode_id"],
            incident_key=row["incident_key"],
            episode=row["episode"],
            status=row["status"],
            severity=row["severity"],
            severity_rank=row["severity_rank"],
            scope=json.loads(row["scope_json"]),
            resource_type=row["resource_type"],
            resource_id=row["resource_id"],
            fault_code=row["fault_code"],
            policy_id=row["policy_id"],
            policy_version=row["policy_version"],
            policy_status=row["policy_status"],
            opened_event_id=row["opened_event_id"],
            opened_simulation_at=row["opened_simulation_at"],
            latest_evidence_simulation_at=row["latest_evidence_simulation_at"],
            latest_source_observed_at=row["latest_source_observed_at"],
            latest_source_family=row["latest_source_family"],
            resolution_status=row["resolution_status"],
            resolved_event_id=row["resolved_event_id"],
            resolved_simulation_at=row["resolved_simulation_at"],
            resolution_observed_at=row["resolution_observed_at"],
        )

    # Consumer-facing reads require separate trusted synthetic scope and caller
    # claims. No unscoped raw diagnostic methods are exposed; transaction helpers
    # above remain underscore-prefixed and internal to this fixture store.
    @staticmethod
    def _get_incident_in_scope(
        connection: sqlite3.Connection, incident_id: str, episode_id: str,
        scope_identity: ScopeIdentity,
    ) -> IncidentSnapshot | None:
        scope_json = _canonical_bytes(_scope_dict(scope_identity)).decode("utf-8")
        row = connection.execute(
            """SELECT * FROM incident_projection
               WHERE incident_id=? AND episode_id=? AND scope_json=?""",
            (incident_id, episode_id, scope_json),
        ).fetchone()
        return IncidentStore._snapshot_from_row(row) if row is not None else None

    def get_incident(
        self, incident_id: str, episode_id: str, *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
        connection: sqlite3.Connection | None = None,
    ) -> IncidentSnapshot | None:
        """Return one incident only when its five dimensions match this trusted fixture."""
        scope_identity = _resolve_consumer_scope(
            trusted_scope=trusted_scope, caller_scope_claims=caller_scope_claims,
        )
        _required_text(incident_id, "incident_id", limit=128)
        _required_text(episode_id, "episode_id", limit=160)
        owned = connection is None
        conn = connection or self._connect()
        try:
            return self._get_incident_in_scope(
                conn, incident_id, episode_id, scope_identity,
            )
        finally:
            if owned:
                conn.close()

    def incident(
        self, incident_id: str, episode_id: str, *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
    ) -> IncidentSnapshot | None:
        """Scoped singular-query alias for get_incident."""
        return self.get_incident(
            incident_id, episode_id,
            trusted_scope=trusted_scope,
            caller_scope_claims=caller_scope_claims,
        )

    def incidents(
        self, *, trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
    ) -> tuple[IncidentSnapshot, ...]:
        """List only incidents whose persisted five-dimensional scope matches."""
        scope_identity = _resolve_consumer_scope(
            trusted_scope=trusted_scope, caller_scope_claims=caller_scope_claims,
        )
        scope_json = _canonical_bytes(_scope_dict(scope_identity)).decode("utf-8")
        connection = self._connect()
        try:
            rows = connection.execute(
                """SELECT * FROM incident_projection WHERE scope_json=?
                   ORDER BY incident_id, episode""",
                (scope_json,),
            ).fetchall()
            return tuple(self._snapshot_from_row(row) for row in rows)
        finally:
            connection.close()

    def event_record(
        self, event_id: str, *, trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
    ) -> Mapping[str, Any] | None:
        """Read one event only within the validated synthetic scope boundary."""
        scope_identity = _resolve_consumer_scope(
            trusted_scope=trusted_scope, caller_scope_claims=caller_scope_claims,
        )
        _required_text(event_id, "event_id", limit=256)
        scope_json = _canonical_bytes(_scope_dict(scope_identity)).decode("utf-8")
        connection = self._connect()
        try:
            row = connection.execute(
                "SELECT * FROM event_log WHERE event_id=? AND scope_json=?",
                (event_id, scope_json),
            ).fetchone()
            if row is None:
                return None
            record = dict(row)
            record["payload"] = json.loads(record.pop("payload_json"))
            return record
        finally:
            connection.close()

    def event_history(
        self, *, trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
    ) -> tuple[Mapping[str, Any], ...]:
        """List event evidence only from the validated five-dimensional scope."""
        scope_identity = _resolve_consumer_scope(
            trusted_scope=trusted_scope, caller_scope_claims=caller_scope_claims,
        )
        scope_json = _canonical_bytes(_scope_dict(scope_identity)).decode("utf-8")
        connection = self._connect()
        try:
            rows = connection.execute(
                "SELECT * FROM event_log WHERE scope_json=? ORDER BY rowid",
                (scope_json,),
            ).fetchall()
            records = []
            for row in rows:
                record = dict(row)
                record["payload"] = json.loads(record.pop("payload_json"))
                records.append(record)
            return tuple(records)
        finally:
            connection.close()

    def event_attempt_history(
        self, event_id: str | None = None, *, trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
    ) -> tuple[Mapping[str, Any], ...]:
        """Read replay attempts by joining each attempt to its scoped event."""
        scope_identity = _resolve_consumer_scope(
            trusted_scope=trusted_scope, caller_scope_claims=caller_scope_claims,
        )
        scope_json = _canonical_bytes(_scope_dict(scope_identity)).decode("utf-8")
        parameters: list[Any] = [scope_json]
        event_filter = ""
        if event_id is not None:
            _required_text(event_id, "event_id", limit=256)
            event_filter = " AND a.event_id=?"
            parameters.append(event_id)
        connection = self._connect()
        try:
            rows = connection.execute(
                """SELECT a.* FROM event_attempt_log AS a
                   JOIN event_log AS e ON e.event_id=a.event_id
                   WHERE e.scope_json=?""" + event_filter + " ORDER BY a.rowid",
                parameters,
            ).fetchall()
            records = []
            for row in rows:
                record = dict(row)
                record["payload"] = json.loads(record.pop("payload_json"))
                records.append(record)
            return tuple(records)
        finally:
            connection.close()

    def audit_history(
        self, incident_id: str | None = None, episode_id: str | None = None, *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
    ) -> tuple[AuditEntry, ...]:
        """List lifecycle audit entries only through their scoped incident parent."""
        scope_identity = _resolve_consumer_scope(
            trusted_scope=trusted_scope, caller_scope_claims=caller_scope_claims,
        )
        if episode_id is not None and incident_id is None:
            raise EventRejected("episode_id requires an incident_id query target")
        scope_json = _canonical_bytes(_scope_dict(scope_identity)).decode("utf-8")
        where = ["i.scope_json=?"]
        parameters: list[Any] = [scope_json]
        if incident_id is not None:
            _required_text(incident_id, "incident_id", limit=128)
            where.append("a.incident_id=?")
            parameters.append(incident_id)
        if episode_id is not None:
            _required_text(episode_id, "episode_id", limit=160)
            where.append("a.episode_id=?")
            parameters.append(episode_id)
        connection = self._connect()
        try:
            rows = connection.execute(
                """SELECT a.* FROM lifecycle_audit AS a
                   JOIN incident_projection AS i
                     ON i.incident_id=a.incident_id AND i.episode_id=a.episode_id
                   WHERE """ + " AND ".join(where) + " ORDER BY a.rowid",
                parameters,
            ).fetchall()
            return tuple(AuditEntry(
                audit_id=row["audit_id"], event_id=row["event_id"],
                incident_id=row["incident_id"], episode_id=row["episode_id"],
                action=row["action"], simulation_at=row["simulation_at"],
                payload=json.loads(row["payload_json"]),
            ) for row in rows)
        finally:
            connection.close()

    def interaction_history(
        self, incident_id: str | None = None, episode_id: str | None = None, *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
    ) -> tuple[Mapping[str, Any], ...]:
        """List ACK/read/mute interaction history only inside the validated scope."""
        scope_identity = _resolve_consumer_scope(
            trusted_scope=trusted_scope, caller_scope_claims=caller_scope_claims,
        )
        if episode_id is not None and incident_id is None:
            raise EventRejected("episode_id requires an incident_id query target")
        where = ["scope_json=?"]
        parameters: list[Any] = [
            _canonical_bytes(_scope_dict(scope_identity)).decode("utf-8")
        ]
        if incident_id is not None:
            _required_text(incident_id, "incident_id", limit=128)
            where.append("incident_id=?")
            parameters.append(incident_id)
        if episode_id is not None:
            _required_text(episode_id, "episode_id", limit=160)
            where.append("episode_id=?")
            parameters.append(episode_id)
        connection = self._connect()
        try:
            rows = connection.execute(
                "SELECT * FROM interaction_log WHERE " + " AND ".join(where) + " ORDER BY rowid",
                parameters,
            ).fetchall()
            records = []
            for row in rows:
                record = dict(row)
                record["payload"] = json.loads(record.pop("payload_json"))
                records.append(record)
            return tuple(records)
        finally:
            connection.close()

    def counts(
        self, *, trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
    ) -> Mapping[str, int]:
        """Return aggregates for one validated scope; no cross-tenant totals exist."""
        scope_identity = _resolve_consumer_scope(
            trusted_scope=trusted_scope, caller_scope_claims=caller_scope_claims,
        )
        scope_json = _canonical_bytes(_scope_dict(scope_identity)).decode("utf-8")
        connection = self._connect()
        try:
            return {
                "events": int(connection.execute(
                    "SELECT COUNT(*) FROM event_log WHERE scope_json=?", (scope_json,),
                ).fetchone()[0]),
                "attempts": int(connection.execute(
                    """SELECT COUNT(*) FROM event_attempt_log AS a
                       JOIN event_log AS e ON e.event_id=a.event_id
                       WHERE e.scope_json=?""", (scope_json,),
                ).fetchone()[0]),
                "incidents": int(connection.execute(
                    "SELECT COUNT(*) FROM incident_projection WHERE scope_json=?", (scope_json,),
                ).fetchone()[0]),
                "audit": int(connection.execute(
                    """SELECT COUNT(*) FROM lifecycle_audit AS a
                       JOIN incident_projection AS i
                         ON i.incident_id=a.incident_id AND i.episode_id=a.episode_id
                       WHERE i.scope_json=?""", (scope_json,),
                ).fetchone()[0]),
                "interactions": int(connection.execute(
                    "SELECT COUNT(*) FROM interaction_log WHERE scope_json=?", (scope_json,),
                ).fetchone()[0]),
            }
        finally:
            connection.close()


def _recovery_is_eligible(
    *, recovery_evidence: RecoveryEvidence | None,
    mapping: SyntheticPolicyMapping,
    active: sqlite3.Row,
    incident_id: str,
    episode_id: str,
    resource_id: str,
    source: ProducerEvidence,
    observation: str,
    simulation_at: str,
) -> tuple[bool, str]:
    """Fail-closed evidence gate; all required recovery fields are fixture-only."""
    if recovery_evidence is None:
        return False, "RECOVERY_REJECTED_MISSING_EVIDENCE"
    evidence = recovery_evidence
    if evidence.schema_version != RECOVERY_EVIDENCE_SCHEMA_VERSION:
        return False, "RECOVERY_REJECTED_UNSUPPORTED_EVIDENCE_VERSION"
    if (not evidence.synthetic or evidence.provenance != "synthetic_fixture"
            or mapping.policy_classification != "SYNTHETIC_FIXTURE_ONLY"
            or mapping.production_approved):
        return False, "RECOVERY_REJECTED_UNVERIFIED_OR_UNAPPROVED_EVIDENCE"
    if (mapping.required_recovery_policy_version != RECOVERY_POLICY_VERSION
            or evidence.policy_version != mapping.required_recovery_policy_version):
        return False, "RECOVERY_REJECTED_POLICY_VERSION_MISMATCH"
    if (evidence.target_incident_id != incident_id
            or evidence.target_episode_id != episode_id
            or evidence.resource_type != mapping.resource_type
            or evidence.resource_id != resource_id
            or evidence.fault_code != mapping.fault_code):
        return False, "RECOVERY_REJECTED_TARGET_SCOPE_OR_RESOURCE_MISMATCH"
    if (evidence.source_event_id != source.source_event_id
            or evidence.observed_at != observation
            or evidence.evidence_state != "clear"):
        return False, "RECOVERY_REJECTED_EVIDENCE_ID_OR_STATE_MISMATCH"
    try:
        evidence_at = _validated_timestamp(evidence.observed_at, "recovery observed_at")
    except EventRejected:
        return False, "RECOVERY_REJECTED_INVALID_OBSERVATION_TIME"
    if evidence_at != observation:
        return False, "RECOVERY_REJECTED_OBSERVATION_MISMATCH"
    try:
        age_seconds = (_instant(simulation_at) - _instant(evidence_at)).total_seconds()
    except (ValueError, OverflowError):
        return False, "RECOVERY_REJECTED_AMBIGUOUS_TIME"
    # This limit exists only in the versioned synthetic test mapping. It is not a
    # production freshness threshold and is not applied to unmapped source evidence.
    if age_seconds < 0 or age_seconds > int(mapping.recovery_max_age_seconds or 0):
        return False, "RECOVERY_REJECTED_STALE_OR_FUTURE_SYNTHETIC_EVIDENCE"
    # The caller has already established the same stable source-clock identity,
    # strictly newer source-observation time, and forward simulation order. A
    # later simulation timestamp alone cannot satisfy this recovery gate.
    return True, "RECOVERY_ELIGIBLE_SYNTHETIC_FIXTURE_ONLY"


_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS incident_projection (
    incident_key TEXT NOT NULL,
    incident_id TEXT NOT NULL,
    episode_id TEXT NOT NULL UNIQUE,
    episode INTEGER NOT NULL CHECK (episode > 0),
    identity_json TEXT NOT NULL,
    scope_json TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT NOT NULL,
    fault_code TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('ACTIVE','RESOLVED')),
    severity TEXT NOT NULL,
    severity_rank INTEGER NOT NULL CHECK (severity_rank BETWEEN 1 AND 3),
    policy_id TEXT NOT NULL,
    policy_version TEXT NOT NULL,
    policy_status TEXT NOT NULL,
    opened_event_id TEXT NOT NULL,
    opened_simulation_at TEXT NOT NULL,
    latest_evidence_simulation_at TEXT NOT NULL,
    latest_source_observed_at TEXT,
    latest_source_family TEXT NOT NULL,
    latest_source_ref TEXT NOT NULL,
    latest_source_version TEXT NOT NULL,
    latest_event_id TEXT NOT NULL,
    resolution_status TEXT NOT NULL,
    resolved_event_id TEXT,
    resolved_simulation_at TEXT,
    resolution_observed_at TEXT,
    resolution_source_family TEXT,
    resolution_source_ref TEXT,
    resolution_source_version TEXT,
    PRIMARY KEY (incident_id, episode),
    UNIQUE (incident_id, episode_id),
    UNIQUE (incident_key, episode)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_episode_per_incident
    ON incident_projection(incident_id) WHERE status='ACTIVE';
CREATE TABLE IF NOT EXISTS event_log (
    event_id TEXT PRIMARY KEY,
    content_sha256 TEXT NOT NULL CHECK (length(content_sha256)=64),
    candidate_fingerprint_sha256 TEXT NOT NULL CHECK (length(candidate_fingerprint_sha256)=64),
    schema_version TEXT NOT NULL,
    source_family TEXT NOT NULL,
    source_ref TEXT NOT NULL,
    source_version TEXT NOT NULL,
    source_blob_sha1 TEXT NOT NULL CHECK (length(source_blob_sha1)=40),
    source_record_id TEXT NOT NULL,
    source_event_id TEXT NOT NULL,
    source_state TEXT NOT NULL,
    source_synthetic INTEGER NOT NULL CHECK (source_synthetic IN (0,1)),
    source_observed_at TEXT,
    source_observation_validation TEXT NOT NULL,
    received_at TEXT NOT NULL,
    processed_at TEXT NOT NULL,
    simulation_at TEXT NOT NULL,
    scope_json TEXT NOT NULL,
    resource_type TEXT,
    resource_id TEXT,
    fault_code TEXT,
    mapping_id TEXT,
    policy_version TEXT,
    policy_status TEXT NOT NULL,
    evidence_status TEXT NOT NULL,
    proposal_classification TEXT NOT NULL,
    decision TEXT NOT NULL,
    incident_id TEXT,
    episode_id TEXT,
    payload_json TEXT NOT NULL,
    payload_sha256 TEXT NOT NULL CHECK (length(payload_sha256)=64),
    FOREIGN KEY (incident_id, episode_id) REFERENCES incident_projection(incident_id, episode_id)
);
CREATE TABLE IF NOT EXISTS event_attempt_log (
    attempt_id TEXT PRIMARY KEY,
    event_id TEXT NOT NULL,
    received_at TEXT NOT NULL,
    processed_at TEXT NOT NULL,
    simulation_at TEXT NOT NULL,
    decision TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    payload_sha256 TEXT NOT NULL CHECK (length(payload_sha256)=64),
    FOREIGN KEY (event_id) REFERENCES event_log(event_id)
);
CREATE TABLE IF NOT EXISTS lifecycle_audit (
    audit_id TEXT PRIMARY KEY,
    event_id TEXT NOT NULL,
    incident_id TEXT NOT NULL,
    episode_id TEXT NOT NULL,
    action TEXT NOT NULL,
    simulation_at TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    payload_sha256 TEXT NOT NULL CHECK (length(payload_sha256)=64),
    UNIQUE (event_id, action),
    FOREIGN KEY (event_id) REFERENCES event_log(event_id),
    FOREIGN KEY (incident_id, episode_id) REFERENCES incident_projection(incident_id, episode_id)
);
CREATE TABLE IF NOT EXISTS interaction_log (
    interaction_id TEXT NOT NULL,
    content_sha256 TEXT NOT NULL CHECK (length(content_sha256)=64),
    schema_version TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('acknowledge','read','mute')),
    incident_id TEXT NOT NULL,
    episode_id TEXT NOT NULL,
    scope_json TEXT NOT NULL,
    action_at TEXT NOT NULL,
    received_at TEXT NOT NULL,
    processed_at TEXT NOT NULL,
    simulation_at TEXT NOT NULL,
    authorization_status TEXT NOT NULL,
    lifecycle_changed INTEGER NOT NULL CHECK (lifecycle_changed=0),
    resolution_effect INTEGER NOT NULL CHECK (resolution_effect=0),
    decision TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    payload_sha256 TEXT NOT NULL CHECK (length(payload_sha256)=64),
    PRIMARY KEY (interaction_id, scope_json),
    FOREIGN KEY (incident_id, episode_id) REFERENCES incident_projection(incident_id, episode_id)
);
CREATE TRIGGER IF NOT EXISTS event_log_no_update
BEFORE UPDATE ON event_log BEGIN SELECT RAISE(ABORT, 'immutable event evidence'); END;
CREATE TRIGGER IF NOT EXISTS event_log_no_delete
BEFORE DELETE ON event_log BEGIN SELECT RAISE(ABORT, 'immutable event evidence'); END;
CREATE TRIGGER IF NOT EXISTS event_attempt_log_no_update
BEFORE UPDATE ON event_attempt_log BEGIN SELECT RAISE(ABORT, 'immutable event attempt history'); END;
CREATE TRIGGER IF NOT EXISTS event_attempt_log_no_delete
BEFORE DELETE ON event_attempt_log BEGIN SELECT RAISE(ABORT, 'immutable event attempt history'); END;
CREATE TRIGGER IF NOT EXISTS lifecycle_audit_no_update
BEFORE UPDATE ON lifecycle_audit BEGIN SELECT RAISE(ABORT, 'immutable lifecycle audit'); END;
CREATE TRIGGER IF NOT EXISTS lifecycle_audit_no_delete
BEFORE DELETE ON lifecycle_audit BEGIN SELECT RAISE(ABORT, 'immutable lifecycle audit'); END;
CREATE TRIGGER IF NOT EXISTS interaction_log_no_update
BEFORE UPDATE ON interaction_log BEGIN SELECT RAISE(ABORT, 'immutable interaction history'); END;
CREATE TRIGGER IF NOT EXISTS interaction_log_no_delete
BEFORE DELETE ON interaction_log BEGIN SELECT RAISE(ABORT, 'immutable interaction history'); END;
"""
