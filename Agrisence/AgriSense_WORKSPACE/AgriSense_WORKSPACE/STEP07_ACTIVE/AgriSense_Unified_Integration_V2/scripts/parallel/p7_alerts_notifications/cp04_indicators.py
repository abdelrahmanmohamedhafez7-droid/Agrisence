"""CP04 synthetic indicator, audible-mute, and DTO contract candidates.

This module emits inert logical intents only. It owns no GPIO, hardware pin,
provider, route, scheduler, production identity, or physical-state authority.
All clocks are injected UTC fixture instants; durable local state is isolated,
versioned, and create-new-only. Downstream P2/P4/P6 vocabulary is referenced
only as a proposed seam until its owners/Central adopt an exact contract.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
import re
from pathlib import Path
import sqlite3
from types import MappingProxyType
from typing import Any, Mapping, Sequence
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import rfc8785

from iot.f02c_contracts import FRESHNESS_STATES, LIVENESS_STATES
from scripts.parallel.p7_alerts_notifications.cp02_lifecycle import (
    IncidentSnapshot,
    IncidentStore,
)
from scripts.parallel.p7_alerts_notifications.cp03_outbox import (
    DELIVERY_CONFIRMATION_SCHEMA_VERSION,
    DELIVERY_CONFIRMATION_SOURCE,
    RECEIPT_SCHEMA_VERSION,
    DeliveryConfirmationRecord,
    NotificationOutbox,
    NotificationView,
    MAX_READ_LIMIT,
    OutboxError,
    ReceiptRecord,
    RecipientError,
    ScopeAuthorizationError as CP03ScopeAuthorizationError,
    SyntheticRecipientContext,
)
from scripts.parallel.p7_alerts_notifications.r1_seams import (
    ScopeIdentity,
    ScopeMismatch,
    TrustedScopeContext,
)


CP04_POLICY_VERSION = "p7-cp04-synthetic-indicator-policy/2"
CP04_HEALTH_POLICY_VERSION = "p7-cp04-synthetic-required-health/2"
CP04_SEVERITY_MAP_VERSION = "p7-cp04-cp02-indicator-severity-map/1"
CP04_P2_DTO_VERSION = "p2-g04-proposed/1.0.0"
CP04_P2_MAPPING_VERSION = "p7-cp04-p2-synthetic-mapping/1"
CP04_ADOPTION_VERSION = "p7-cp04-adoption-assessment/1"
CP04_CAPTURE_DESCRIPTOR_FIXTURE_VERSION = "p7-cp04-capture-descriptor-fixture/1"
CP04_UPLOAD_ATTEMPT_FIXTURE_VERSION = "p7-cp04-upload-attempt-fixture/1"
CP04_P6_RECEIPT_FIXTURE_VERSION = "p7-cp04-p6-receipt-fixture/2"
CP04_SCHEMA_VERSION = 2
CP04_APPLICATION_ID = 0x50374334  # ASCII-ish "P7C4" marker, not an owner identifier.
CP04_P6_RECEIPT_FIXTURE_STATE = "SYNTHETIC_DURABLE_RECEIPT_FIXTURE"
YELLOW_DURATION_SECONDS = 2
MAX_SYNTHETIC_AUDIBLE_MUTE_SECONDS = 86_400

P2_CONTRACTS = MappingProxyType({
    "alerts_list": "G04-ALERTS-LIST-V1",
    "alerts_ack": "G04-ALERTS-ACK-V1",
    "alerts_resolve": "G04-ALERTS-RESOLVE-V1",
    "notification_preferences": "G04-NOTIF-PREFS-V1",
})
P2_ALERT_FIELDS = frozenset({
    "alert_id", "severity", "status", "category", "title", "detail",
    "detail_text", "created_at_utc", "updated_at_utc", "acknowledged_at_utc",
    "resolved_at_utc", "farm_id", "unit_id", "crop_session_id", "window_id",
    "resolution_code",
})
P2_ALERT_SEVERITIES = frozenset({"CRITICAL", "HIGH", "MEDIUM", "LOW"})
P2_ALERT_STATUSES = frozenset({"OPEN", "ACKNOWLEDGED", "RESOLVED"})
P2_ALERT_CATEGORIES = frozenset({
    "IRRIGATION", "VENTILATION", "CLIMATE", "DISEASE", "DEVICE", "SECURITY", "SYSTEM",
})
P2_RESOLUTION_CODES = frozenset({
    "FIXED", "FALSE_ALARM", "NOT_ACTIONABLE", "DUPLICATE", "EXPIRED",
})
P2_PREFERENCE_CHANNELS = frozenset({"PUSH", "SMS", "EMAIL"})
# These are explicitly local synthetic candidates, not approved P2/CP02/F05 crosswalks.
CP02_TO_P2_SEVERITY_CANDIDATE = MappingProxyType({"S1": "MEDIUM", "S2": "HIGH"})
CP02_TO_P4_INDICATOR_CANDIDATE = MappingProxyType({
    "S1": "RED_UNAVAILABLE",
    "S2": "RED_CRITICAL",
})
CP03_TO_CANDIDATE_NOTIFICATION_STATES = MappingProxyType({
    "PENDING": "QUEUED",
    "RETRY_WAIT": "QUEUED",
    "LEASED": "QUEUED",
    "PROVIDER_ACCEPTED": "PROVIDER_ACCEPTED",
    # Evidence is revalidated before this can become CONFIRMED.
    "DELIVERED": "CONFIRMATION_REQUIRED",
    "FAILED": "FAILED",
    "UNKNOWN": "UNKNOWN",
    "SUPPRESSED": "SUPPRESSED",
})

_INDICATOR_STATES = frozenset({
    "RED_CRITICAL", "RED_UNAVAILABLE", "YELLOW_NOTICE", "GREEN_HEALTHY",
})
_COMPONENT_STATES = frozenset({"HEALTHY", "DEGRADED", "UNAVAILABLE", "UNKNOWN"})
_MUTE_REASONS = frozenset({"FIXTURE_AUDIBLE_QUIET_PERIOD", "FIXTURE_AUDIBLE_USER_REQUEST"})
_SCOPE_FIELDS = ("tenant_id", "farm_id", "plot_id", "crop_id", "device_id")
_SCOPE_PREFIXES = {
    "tenant_id": "tenant-fixture-",
    "farm_id": "farm-fixture-",
    "plot_id": "plot-fixture-",
    "crop_id": "crop-fixture-",
    "device_id": "device-fixture-",
}
_HEX64 = re.compile(r"^[0-9a-f]{64}$", re.ASCII)
_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$", re.ASCII)
_CP03_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,159}$", re.ASCII)
_CP03_DESTINATION = re.compile(r"^synthetic-destination:[A-Za-z0-9][A-Za-z0-9._:-]{0,95}$", re.ASCII)
_CP03_CHANNELS = frozenset({"synthetic_in_app", "synthetic_push", "synthetic_email", "synthetic_sms"})
# P4 proposal vocabulary is copied only into local synthetic evidence. These are
# not approved P6/F01 wire states or a production upload state machine.
_CP04_PROPOSED_UPLOAD_ATTEMPT_OUTCOMES = frozenset({
    "RESERVED_BEFORE_HANDOFF", "POSSIBLY_HANDED_OFF", "HANDED_OFF",
    "INDETERMINATE", "DEFINITELY_REFUSED", "DEFINITELY_NOT_HANDED_OFF",
})
_CP04_RECEIPT_ELIGIBLE_ATTEMPT_OUTCOMES = frozenset({"HANDED_OFF", "INDETERMINATE"})
_P2_ALERT_ID = re.compile(r"^alt-[a-z0-9][a-z0-9-]{2,60}$", re.ASCII)
_P2_FARM_ID = re.compile(r"^farm-[a-z0-9][a-z0-9-]{2,60}$", re.ASCII)
_P2_UNIT_ID = re.compile(r"^unit-[a-z0-9][a-z0-9-]{2,60}$", re.ASCII)
_P2_CROP_SESSION_ID = re.compile(r"^cs-[a-z0-9][a-z0-9-]{2,60}$", re.ASCII)
_UTC_PATTERN = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z$", re.ASCII
)


class CP04Error(ValueError):
    """A CP04 synthetic candidate input is malformed or outside its boundary."""


class ScopeRefused(CP04Error):
    """A scope claim does not match its separately supplied synthetic context."""


class StoreSchemaError(CP04Error):
    """The isolated CP04 database is unknown, altered, or not reopenable."""


class ClockRefused(CP04Error):
    """Invalid or regressing injected time permanently fails this store closed."""


class EvidenceRefused(CP04Error):
    """A source snapshot cannot safely support an indicator or DTO projection."""


class MuteRefused(CP04Error):
    """A separately authorized synthetic audible-mute request was refused."""


class MuteConflict(MuteRefused):
    """A mute request identity was replayed with different immutable content."""


class P2ProjectionRefused(CP04Error):
    """The proposed P2 DTO cannot represent the source without inventing semantics."""


class RecipientReadUnavailable(CP04Error):
    """A recipient notification read is unavailable without disclosing why."""


@dataclass(frozen=True)
class RequiredHealthPolicy:
    """Separately versioned synthetic policy for the exact required health set.

    The policy is deliberately independent from a health snapshot: a snapshot
    cannot declare fewer requirements and thereby make itself green. The
    fixture policy remains a candidate, not an owner-approved production list.
    """

    policy_id: str
    node_id: str
    scope_identity: ScopeIdentity
    required_components: tuple[str, ...]
    optional_components: tuple[str, ...] = ()
    version: str = CP04_HEALTH_POLICY_VERSION
    provenance: str = "synthetic_fixture"
    production_approved: bool = False

    def __post_init__(self) -> None:
        _required_identifier(self.policy_id, "required health policy ID")
        _required_identifier(self.node_id, "required health policy node ID")
        if type(self.scope_identity) is not ScopeIdentity or self.node_id != self.scope_identity.device_id:
            raise EvidenceRefused("required health policy must bind the exact synthetic node scope")
        if (not isinstance(self.required_components, tuple) or not self.required_components
                or any(not isinstance(item, str) or not _IDENTIFIER.fullmatch(item)
                       for item in self.required_components)
                or len(set(self.required_components)) != len(self.required_components)):
            raise EvidenceRefused("required health policy component set is malformed")
        if (not isinstance(self.optional_components, tuple)
                or any(not isinstance(item, str) or not _IDENTIFIER.fullmatch(item)
                       for item in self.optional_components)
                or len(set(self.optional_components)) != len(self.optional_components)
                or set(self.required_components).intersection(self.optional_components)):
            raise EvidenceRefused("optional health policy component set is malformed")
        if (self.version != CP04_HEALTH_POLICY_VERSION
                or self.provenance != "synthetic_fixture" or self.production_approved is not False):
            raise EvidenceRefused("required health policy must remain synthetic and version-pinned")

    @property
    def fingerprint_sha256(self) -> str:
        return _sha256(_canonical_bytes({
            "schema": self.version,
            "policy_id": self.policy_id,
            "node_id": self.node_id,
            "scope": _scope_payload(self.scope_identity),
            "required_components": sorted(self.required_components),
            "optional_components": sorted(self.optional_components),
            "provenance": self.provenance,
            "production_approved": self.production_approved,
        }))


@dataclass(frozen=True)
class HealthSnapshot:
    """A synthetic health observation that binds to a separate policy fixture.

    ``fresh_until`` is supplied by the fixture and is not calculated from an
    unapproved production freshness threshold. The component inventory and all
    booleans are caller-visible synthetic facts, not physical health evidence.
    """

    node_id: str
    scope_identity: ScopeIdentity
    snapshot_id: str
    observed_at: str
    fresh_until: str
    required_components: tuple[str, ...]
    component_states: Mapping[str, str]
    liveness_state: str
    freshness_state: str
    network_available: bool | None
    inhibited: bool | None
    clock_trusted: bool
    policy_version: str = CP04_HEALTH_POLICY_VERSION
    policy_id: str = ""
    policy_sha256: str = ""
    provenance: str = "synthetic_fixture"
    production_approved: bool = False

    def __post_init__(self) -> None:
        _required_identifier(self.node_id, "node_id")
        _required_identifier(self.snapshot_id, "snapshot_id")
        if not isinstance(self.scope_identity, ScopeIdentity):
            raise EvidenceRefused("a five-dimensional synthetic scope is required")
        _parse_utc(self.observed_at, "health observed_at")
        _parse_utc(self.fresh_until, "health fresh_until")
        if (not isinstance(self.required_components, tuple) or not self.required_components
                or any(not isinstance(item, str) or not _IDENTIFIER.fullmatch(item)
                       for item in self.required_components)
                or len(set(self.required_components)) != len(self.required_components)):
            raise EvidenceRefused("required-health component inventory is malformed")
        if not isinstance(self.component_states, Mapping):
            raise EvidenceRefused("component health evidence must be a mapping")
        states = dict(self.component_states)
        if any(not isinstance(key, str) or not _IDENTIFIER.fullmatch(key) for key in states):
            raise EvidenceRefused("component health identity is malformed")
        if any(not isinstance(value, str) or value not in _COMPONENT_STATES for value in states.values()):
            raise EvidenceRefused("component health state is outside the synthetic vocabulary")
        object.__setattr__(self, "component_states", MappingProxyType(states))
        if self.liveness_state not in LIVENESS_STATES:
            raise EvidenceRefused("liveness state is outside the pinned F02-C vocabulary")
        if self.freshness_state not in FRESHNESS_STATES:
            raise EvidenceRefused("freshness state is outside the pinned F02-C vocabulary")
        if self.network_available is not None and type(self.network_available) is not bool:
            raise EvidenceRefused("network availability must be explicit boolean or unknown")
        if self.inhibited is not None and type(self.inhibited) is not bool:
            raise EvidenceRefused("inhibit state must be explicit boolean or unknown")
        if (type(self.clock_trusted) is not bool
                or self.policy_version != CP04_HEALTH_POLICY_VERSION
                or not isinstance(self.policy_id, str) or not _IDENTIFIER.fullmatch(self.policy_id)
                or not isinstance(self.policy_sha256, str) or not _HEX64.fullmatch(self.policy_sha256)):
            raise EvidenceRefused("health fixture policy binding or clock marker is unsupported")
        if self.provenance != "synthetic_fixture" or self.production_approved is not False:
            raise EvidenceRefused("only explicitly synthetic, non-production health fixtures are accepted")


@dataclass(frozen=True)
class AudibleMuteAuthorization:
    """Separate fixture grant for muting audible intent only; not CP02 ACK/mute."""

    principal_id: str
    node_id: str
    scope_identity: ScopeIdentity
    allowed_actions: frozenset[str]
    grant_id: str
    provenance: str = "synthetic_fixture"
    production_authority: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.principal_id, str) or not _FIXTURE_PRINCIPAL.fullmatch(self.principal_id):
            raise MuteRefused("synthetic audible-mute principal reference is malformed")
        _required_identifier(self.node_id, "node_id")
        _required_identifier(self.grant_id, "grant_id")
        if not isinstance(self.scope_identity, ScopeIdentity):
            raise MuteRefused("separate synthetic mute scope is required")
        if self.allowed_actions != frozenset({"audible_mute.set"}):
            raise MuteRefused("grant must authorize only the exact audible-mute action")
        if self.provenance != "synthetic_fixture" or self.production_authority is not False:
            raise MuteRefused("production audible-mute authority is unavailable in CP04")


_FIXTURE_PRINCIPAL = re.compile(r"^principal-fixture-[A-Za-z0-9][A-Za-z0-9._:-]{0,95}$", re.ASCII)


@dataclass(frozen=True)
class IndicatorIntent:
    """One inert logical indicator/buzzer intent; it never drives hardware."""

    node_id: str
    scope_sha256: str
    indicator_state: str
    audible_intent: bool
    reason_code: str
    evaluated_at: str
    notice_started_at: str | None
    notice_until: str | None
    notice_token: str | None
    mute_active: bool
    incident_ids: tuple[str, ...]
    severity_labels: tuple[str, ...]
    policy_version: str = CP04_POLICY_VERSION
    provenance: str = "synthetic_fixture"
    synthetic: bool = True
    production_approved: bool = False
    hardware_output_enabled: bool = False
    dispatch_permitted: bool = False

    def __post_init__(self) -> None:
        _required_identifier(self.node_id, "node_id")
        if not isinstance(self.scope_sha256, str) or not _HEX64.fullmatch(self.scope_sha256):
            raise EvidenceRefused("indicator scope digest is malformed")
        if self.indicator_state not in _INDICATOR_STATES:
            raise EvidenceRefused("indicator state is outside the versioned P4 proposal vocabulary")
        if type(self.audible_intent) is not bool or type(self.mute_active) is not bool:
            raise EvidenceRefused("logical audible intent and mute status must be booleans")
        if self.audible_intent != (self.indicator_state == "RED_CRITICAL" and not self.mute_active):
            raise EvidenceRefused("buzzer intent must follow the candidate critical-only/mute-only rule")
        if self.hardware_output_enabled or self.dispatch_permitted or self.production_approved:
            raise EvidenceRefused("CP04 logical intents are non-dispatchable and non-production")
        if (self.provenance != "synthetic_fixture" or self.synthetic is not True
                or self.policy_version != CP04_POLICY_VERSION):
            raise EvidenceRefused("indicator intent must remain explicitly synthetic and versioned")
        if not isinstance(self.reason_code, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]*", self.reason_code):
            raise EvidenceRefused("indicator reason code is malformed")
        evaluated = _parse_utc(self.evaluated_at, "evaluated_at")
        if (self.notice_started_at is None) != (self.notice_until is None):
            raise EvidenceRefused("notice timing must be absent or complete")
        if (self.notice_token is None) != (self.notice_started_at is None):
            raise EvidenceRefused("notice identity and timing must be bound together")
        if self.notice_token is not None and (not isinstance(self.notice_token, str)
                                              or not _HEX64.fullmatch(self.notice_token)):
            raise EvidenceRefused("notice token is malformed")
        if self.notice_started_at is not None:
            started = _parse_utc(self.notice_started_at, "notice_started_at")
            until = _parse_utc(self.notice_until, "notice_until")
            if until - started != timedelta(seconds=YELLOW_DURATION_SECONDS):
                raise EvidenceRefused("synthetic notice duration differs from the versioned two-second bound")
            if self.indicator_state == "YELLOW_NOTICE" and not started <= evaluated < until:
                raise EvidenceRefused("yellow indicator intent is outside the confirmed notice window")
        elif self.indicator_state == "YELLOW_NOTICE":
            raise EvidenceRefused("yellow indicator intent requires correlated notice evidence")
        if (not isinstance(self.incident_ids, tuple)
                or any(not isinstance(item, str) or not item for item in self.incident_ids)
                or tuple(sorted(set(self.incident_ids))) != self.incident_ids):
            raise EvidenceRefused("indicator incident identities must be a sorted unique tuple")
        if (not isinstance(self.severity_labels, tuple)
                or any(item not in {"S1", "S2"} for item in self.severity_labels)
                or tuple(sorted(set(self.severity_labels))) != self.severity_labels):
            raise EvidenceRefused("indicator severity labels must be a sorted unique supported tuple")

    def as_dict(self) -> dict[str, Any]:
        """Stable logical-intent shape for tests and future adoption review."""
        return {
            "schema_version": CP04_POLICY_VERSION,
            "node_id": self.node_id,
            "scope_sha256": self.scope_sha256,
            "indicator_state": self.indicator_state,
            "audible_intent": self.audible_intent,
            "reason_code": self.reason_code,
            "evaluated_at": self.evaluated_at,
            "notice_started_at": self.notice_started_at,
            "notice_until": self.notice_until,
            "notice_token": self.notice_token,
            "mute_active": self.mute_active,
            "incident_ids": list(self.incident_ids),
            "severity_labels": list(self.severity_labels),
            "provenance": self.provenance,
            "synthetic": self.synthetic,
            "production_approved": self.production_approved,
            "hardware_output_enabled": self.hardware_output_enabled,
            "dispatch_permitted": self.dispatch_permitted,
        }


@dataclass(frozen=True)
class P2ScopeBinding:
    """Explicit synthetic resource binding; P7 scope IDs are not P2 unit IDs."""

    scope_identity: ScopeIdentity
    farm_id: str
    unit_id: str
    environment: str
    timezone: str
    scope_level: str = "UNIT"
    crop_session_id: str | None = None
    window_id: str | None = None
    mapping_version: str = CP04_P2_MAPPING_VERSION
    provenance: str = "synthetic_fixture"
    production_approved: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.scope_identity, ScopeIdentity):
            raise P2ProjectionRefused("an explicit five-dimensional synthetic binding is required")
        if self.farm_id != self.scope_identity.farm_id or not _P2_FARM_ID.fullmatch(self.farm_id):
            raise P2ProjectionRefused("P2 farm binding does not match the scoped CP02 source")
        if not _P2_UNIT_ID.fullmatch(self.unit_id):
            raise P2ProjectionRefused("P2 unit ID requires an explicit proposed resource binding")
        if not isinstance(self.environment, str) or self.environment not in {"open_field", "greenhouse"}:
            raise P2ProjectionRefused("P2 environment is outside its proposed vocabulary")
        try:
            ZoneInfo(self.timezone)
        except (ZoneInfoNotFoundError, TypeError) as exc:
            raise P2ProjectionRefused("P2 timezone is not a recognized IANA identifier") from exc
        if not isinstance(self.scope_level, str) or self.scope_level not in {"UNIT", "WINDOW"}:
            raise P2ProjectionRefused("the synthetic P2 binding must be UNIT or WINDOW scoped")
        if self.crop_session_id is not None and (
            not isinstance(self.crop_session_id, str)
            or not _P2_CROP_SESSION_ID.fullmatch(self.crop_session_id)
        ):
            raise P2ProjectionRefused("P2 crop-session ID is malformed")
        if self.window_id is not None and (
            not isinstance(self.window_id, str) or self.window_id not in {"a", "b"}
        ):
            raise P2ProjectionRefused("P2 window ID is outside the proposed enum")
        if (self.scope_level == "WINDOW") != (self.window_id is not None):
            raise P2ProjectionRefused("WINDOW scope requires exactly one explicit proposed window binding")
        if self.mapping_version != CP04_P2_MAPPING_VERSION:
            raise P2ProjectionRefused("P2 mapping version is not the pinned synthetic proposal")
        if self.provenance != "synthetic_fixture" or self.production_approved is not False:
            raise P2ProjectionRefused("P2 mapping is proposal-only and cannot claim production authority")

    def as_scope_dto(self) -> dict[str, Any]:
        return {
            "scope_level": self.scope_level,
            "farm_id": self.farm_id,
            "unit_id": self.unit_id,
            "environment": self.environment,
            "timezone": self.timezone,
            "window_id": self.window_id,
        }


@dataclass(frozen=True)
class NotificationDeliveryProjection:
    """CP03 transport stage kept separate from alert/read/ACK/mute/resolution DTOs."""

    notification_id: str
    state: str
    source_outbox_state: str
    provider_outcome: str | None
    delivery_confirmed: bool
    provenance: str = "synthetic_fixture"
    production_approved: bool = False
    real_device_receipt_claimed: bool = False
    alert_status_effect: bool = False
    confirmation_id: str | None = None
    confirmation_sha256: str | None = None

    def __post_init__(self) -> None:
        _required_identifier(self.notification_id, "notification_id")
        allowed_states = {
            "QUEUED", "PROVIDER_ACCEPTED", "CONFIRMATION_REQUIRED", "CONFIRMED",
            "FAILED", "UNKNOWN", "SUPPRESSED",
        }
        if self.state not in allowed_states:
            raise EvidenceRefused("notification projection state is unsupported")
        if (not isinstance(self.source_outbox_state, str)
                or self.source_outbox_state not in CP03_TO_CANDIDATE_NOTIFICATION_STATES):
            raise EvidenceRefused("CP03 source state is outside the pinned outbox vocabulary")
        if (self.provider_outcome is not None
                and (not isinstance(self.provider_outcome, str)
                     or self.provider_outcome not in {
                         "accepted", "retryable_failure", "permanent_failure", "unknown",
                     })):
            raise EvidenceRefused("CP03 provider outcome is unsupported")
        allowed_by_source = {
            "PENDING": {"QUEUED", "UNKNOWN"},
            "RETRY_WAIT": {"QUEUED", "UNKNOWN"},
            "LEASED": {"QUEUED", "UNKNOWN"},
            "PROVIDER_ACCEPTED": {"PROVIDER_ACCEPTED", "UNKNOWN"},
            "DELIVERED": {"CONFIRMED", "UNKNOWN"},
            "FAILED": {"FAILED", "UNKNOWN"},
            "UNKNOWN": {"UNKNOWN"},
            "SUPPRESSED": {"SUPPRESSED", "UNKNOWN"},
        }
        if self.state not in allowed_by_source[self.source_outbox_state]:
            raise EvidenceRefused("CP03 candidate state contradicts its source outbox state")
        if self.state in {"PROVIDER_ACCEPTED", "CONFIRMED"} and self.provider_outcome != "accepted":
            raise EvidenceRefused("provider acceptance/confirmation requires the accepted outcome")
        if self.state == "FAILED" and self.provider_outcome not in {"retryable_failure", "permanent_failure"}:
            raise EvidenceRefused("FAILED projection requires a terminal synthetic failure result")
        if self.state == "QUEUED" and self.provider_outcome not in {None, "retryable_failure"}:
            raise EvidenceRefused("QUEUED projection has an inconsistent prior provider outcome")
        if self.state == "SUPPRESSED" and self.provider_outcome is not None:
            raise EvidenceRefused("SUPPRESSED projection cannot carry a provider outcome")
        if type(self.delivery_confirmed) is not bool:
            raise EvidenceRefused("delivery confirmation marker must be explicit")
        if self.delivery_confirmed != (self.state == "CONFIRMED"):
            raise EvidenceRefused("only a validated CP03 confirmation can set CONFIRMED")
        if self.state == "CONFIRMED":
            if (not isinstance(self.confirmation_id, str)
                    or not _CP03_IDENTIFIER.fullmatch(self.confirmation_id)
                    or not isinstance(self.confirmation_sha256, str)
                    or not _HEX64.fullmatch(self.confirmation_sha256)
                    or self.provider_outcome != "accepted"):
                raise EvidenceRefused("CONFIRMED requires exact synthetic confirmation evidence")
        elif self.confirmation_id is not None or self.confirmation_sha256 is not None:
            raise EvidenceRefused("confirmation evidence must remain absent for unconfirmed states")
        if self.provenance != "synthetic_fixture" or self.production_approved is not False:
            raise EvidenceRefused("notification projection is synthetic and non-production only")
        if self.real_device_receipt_claimed or self.alert_status_effect:
            raise EvidenceRefused("CP03 transport cannot claim physical delivery or change alert lifecycle")

    def as_dict(self) -> dict[str, Any]:
        return {
            "notification_id": self.notification_id,
            "state": self.state,
            "source_outbox_state": self.source_outbox_state,
            "provider_outcome": self.provider_outcome,
            "delivery_confirmed": self.delivery_confirmed,
            "provenance": self.provenance,
            "production_approved": self.production_approved,
            "real_device_receipt_claimed": self.real_device_receipt_claimed,
            "alert_status_effect": self.alert_status_effect,
            "confirmation_id": self.confirmation_id,
            "confirmation_sha256": self.confirmation_sha256,
        }


@dataclass(frozen=True)
class CaptureDescriptorFixture:
    """Synthetic descriptor used only to correlate a separate receipt fixture.

    A capture descriptor is never itself proof of transfer, persistence, or
    durable receipt; it cannot create a yellow notice without an independent
    ``P6ReceiptFixture`` object.
    """

    capture_id: str
    node_id: str
    scope_identity: ScopeIdentity
    bytes_sha256: str
    byte_length: int
    media_type: str
    resource_id: str
    captured_at: str
    schema_version: str = CP04_CAPTURE_DESCRIPTOR_FIXTURE_VERSION
    provenance: str = "synthetic_fixture"
    synthetic: bool = True
    production_approved: bool = False

    def __post_init__(self) -> None:
        _required_identifier(self.capture_id, "capture_id")
        _required_identifier(self.node_id, "node_id")
        _required_identifier(self.resource_id, "resource_id")
        if type(self.scope_identity) is not ScopeIdentity or self.node_id != self.scope_identity.device_id:
            raise EvidenceRefused("capture descriptor fixture requires the exact synthetic node scope")
        if not isinstance(self.bytes_sha256, str) or not _HEX64.fullmatch(self.bytes_sha256):
            raise EvidenceRefused("capture descriptor fixture digest is malformed")
        if type(self.byte_length) is not int or not 1 <= self.byte_length <= 256:
            raise EvidenceRefused("capture descriptor fixture length is outside the inert P4 test bound")
        if not isinstance(self.media_type, str) or self.media_type != "image/jpeg":
            raise EvidenceRefused("capture descriptor fixture media label is unsupported")
        _parse_utc(self.captured_at, "capture descriptor fixture time")
        if (self.schema_version != CP04_CAPTURE_DESCRIPTOR_FIXTURE_VERSION
                or self.provenance != "synthetic_fixture" or self.synthetic is not True
                or self.production_approved is not False):
            raise EvidenceRefused("capture descriptor fixture must remain versioned and synthetic")

    @property
    def fingerprint_sha256(self) -> str:
        """Content identity for the complete descriptor, including all five scope fields."""
        return _sha256(_canonical_bytes({
            "schema_version": self.schema_version,
            "capture_id": self.capture_id,
            "node_id": self.node_id,
            "scope": _scope_payload(self.scope_identity),
            "bytes_sha256": self.bytes_sha256,
            "byte_length": self.byte_length,
            "media_type": self.media_type,
            "resource_id": self.resource_id,
            "captured_at": self.captured_at,
            "provenance": self.provenance,
            "synthetic": self.synthetic,
            "production_approved": self.production_approved,
        }))


@dataclass(frozen=True)
class UploadAttemptEvidenceFixture:
    """Versioned synthetic attempt history for one exact capture descriptor.

    The six outcome labels reproduce P4 proposal vocabulary only. They are not
    approved P6/F01 wire states. Only a separate P6ReceiptFixture, paired with
    retained HANDED_OFF or INDETERMINATE evidence, can support this bounded
    candidate's yellow notice.
    """

    attempt_id: str
    capture_id: str
    node_id: str
    scope_identity: ScopeIdentity
    descriptor_fingerprint_sha256: str
    outcome: str
    started_at: str
    completed_at: str
    schema_version: str = CP04_UPLOAD_ATTEMPT_FIXTURE_VERSION
    provenance: str = "synthetic_fixture"
    synthetic: bool = True
    production_approved: bool = False

    def __post_init__(self) -> None:
        _required_identifier(self.attempt_id, "upload attempt ID")
        _required_identifier(self.capture_id, "upload attempt capture ID")
        _required_identifier(self.node_id, "upload attempt node ID")
        if type(self.scope_identity) is not ScopeIdentity or self.node_id != self.scope_identity.device_id:
            raise EvidenceRefused("upload attempt fixture requires the complete synthetic node scope")
        if (not isinstance(self.descriptor_fingerprint_sha256, str)
                or not _HEX64.fullmatch(self.descriptor_fingerprint_sha256)):
            raise EvidenceRefused("upload attempt descriptor fingerprint is malformed")
        if (not isinstance(self.outcome, str)
                or self.outcome not in _CP04_PROPOSED_UPLOAD_ATTEMPT_OUTCOMES):
            raise EvidenceRefused("upload attempt outcome is outside the local proposal vocabulary")
        _parse_utc(self.started_at, "upload attempt started_at")
        _parse_utc(self.completed_at, "upload attempt completed_at")
        if (self.schema_version != CP04_UPLOAD_ATTEMPT_FIXTURE_VERSION
                or self.provenance != "synthetic_fixture" or self.synthetic is not True
                or self.production_approved is not False):
            raise EvidenceRefused("upload attempt fixture must remain versioned and explicitly synthetic")

    @property
    def evidence_material(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "attempt_id": self.attempt_id,
            "capture_id": self.capture_id,
            "node_id": self.node_id,
            "scope": _scope_payload(self.scope_identity),
            "descriptor_fingerprint_sha256": self.descriptor_fingerprint_sha256,
            "outcome": self.outcome,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "provenance": self.provenance,
            "synthetic": self.synthetic,
            "production_approved": self.production_approved,
        }

    @property
    def evidence_sha256(self) -> str:
        return _sha256(_canonical_bytes(self.evidence_material))


@dataclass(frozen=True)
class P6ReceiptFixture:
    """Explicit local fixture for an unavailable authoritative P6 receipt contract.

    The fixture marker and field set are CP04-local test vocabulary, not a
    claim about P6/G03's wire schema or result authority. The version-2 fixture
    binds one separate receipt to a retained upload attempt; neither a handoff
    label nor a CP03 provider result is promoted into this receipt.
    """

    receipt_id: str
    attempt_id: str
    capture_id: str
    node_id: str
    scope_identity: ScopeIdentity
    bytes_sha256: str
    byte_length: int
    media_type: str
    resource_id: str
    observed_at: str
    fixture_state: str = CP04_P6_RECEIPT_FIXTURE_STATE
    schema_version: str = CP04_P6_RECEIPT_FIXTURE_VERSION
    provenance: str = "synthetic_fixture"
    synthetic: bool = True
    production_approved: bool = False

    def __post_init__(self) -> None:
        _required_identifier(self.receipt_id, "receipt_id")
        _required_identifier(self.attempt_id, "receipt upload attempt ID")
        _required_identifier(self.capture_id, "capture_id")
        _required_identifier(self.node_id, "node_id")
        _required_identifier(self.resource_id, "resource_id")
        if type(self.scope_identity) is not ScopeIdentity or self.node_id != self.scope_identity.device_id:
            raise EvidenceRefused("P6 receipt fixture requires the exact synthetic node scope")
        if not isinstance(self.bytes_sha256, str) or not _HEX64.fullmatch(self.bytes_sha256):
            raise EvidenceRefused("P6 receipt fixture digest is malformed")
        if type(self.byte_length) is not int or not 1 <= self.byte_length <= 256:
            raise EvidenceRefused("P6 receipt fixture length is outside the inert P4 test bound")
        if not isinstance(self.media_type, str) or self.media_type != "image/jpeg":
            raise EvidenceRefused("P6 receipt fixture media label is unsupported")
        _parse_utc(self.observed_at, "P6 receipt fixture observed_at")
        if (self.fixture_state != CP04_P6_RECEIPT_FIXTURE_STATE
                or self.schema_version != CP04_P6_RECEIPT_FIXTURE_VERSION
                or self.provenance != "synthetic_fixture" or self.synthetic is not True
                or self.production_approved is not False):
            raise EvidenceRefused("P6 receipt fixture must remain explicitly synthetic and non-production")


def _required_identifier(value: Any, name: str) -> str:
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise CP04Error(f"{name} is malformed")
    return value


def _parse_utc(value: str, name: str) -> datetime:
    if not isinstance(value, str) or not _UTC_PATTERN.fullmatch(value):
        raise EvidenceRefused(f"{name} must be a canonical UTC instant with a Z suffix")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise EvidenceRefused(f"{name} is not a valid UTC instant") from exc
    if parsed.utcoffset() != timedelta(0):
        raise EvidenceRefused(f"{name} must be UTC")
    return parsed.astimezone(timezone.utc)


def _format_utc(value: datetime) -> str:
    normalized = value.astimezone(timezone.utc)
    spec = "microseconds" if normalized.microsecond else "seconds"
    return normalized.isoformat(timespec=spec).replace("+00:00", "Z")


def _canonical_bytes(value: Any) -> bytes:
    try:
        encoded = rfc8785.dumps(value)
        if not isinstance(encoded, bytes):
            raise TypeError("RFC 8785 encoder did not return bytes")
        return encoded
    except (TypeError, ValueError, UnicodeError, OverflowError) as exc:
        raise EvidenceRefused("CP04 candidate value is not strict RFC 8785 JSON") from exc


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _scope_payload(identity: ScopeIdentity) -> dict[str, str]:
    return {name: getattr(identity, name) for name in _SCOPE_FIELDS}


def _scope_text(identity: ScopeIdentity) -> str:
    return _canonical_bytes(_scope_payload(identity)).decode("utf-8")


def _validated_scope(
    trusted_scope: TrustedScopeContext,
    caller_scope_claims: Mapping[str, Any],
) -> ScopeIdentity:
    if (type(trusted_scope) is not TrustedScopeContext
            or trusted_scope.provenance != "synthetic_fixture"
            or type(trusted_scope.identity) is not ScopeIdentity):
        raise ScopeRefused("separate synthetic scope is unavailable")
    try:
        claims = ScopeIdentity.from_mapping(caller_scope_claims)
    except (TypeError, ValueError) as exc:
        raise ScopeRefused("caller scope is unavailable in this synthetic context") from exc
    if claims != trusted_scope.identity:
        raise ScopeRefused("caller scope is unavailable in this synthetic context")
    for dimension, prefix in _SCOPE_PREFIXES.items():
        value = getattr(claims, dimension)
        if not value.startswith(prefix) or value == prefix:
            raise ScopeRefused("only bounded five-dimensional fixture identities are supported")
    return trusted_scope.identity


# Exact, versioned local schema; there is deliberately no data-adoption/migration path.
_DDL = (
    """CREATE TABLE cp04_meta (
        singleton INTEGER PRIMARY KEY CHECK (singleton=1),
        schema_version INTEGER NOT NULL,
        policy_version TEXT NOT NULL,
        initialized_at TEXT NOT NULL,
        clock_high_water TEXT NOT NULL,
        clock_fault INTEGER NOT NULL CHECK (clock_fault IN (0,1)),
        ddl_sha256 TEXT NOT NULL
    )""",
    """CREATE TABLE cp04_indicator_projection (
        scope_json TEXT NOT NULL,
        node_id TEXT NOT NULL,
        indicator_state TEXT NOT NULL CHECK (indicator_state IN
            ('RED_CRITICAL','RED_UNAVAILABLE','YELLOW_NOTICE','GREEN_HEALTHY')),
        reason_code TEXT NOT NULL,
        evaluated_at TEXT NOT NULL,
        incident_ids_json TEXT NOT NULL,
        severity_labels_json TEXT NOT NULL,
        health_snapshot_id TEXT,
        health_policy_id TEXT,
        health_policy_sha256 TEXT,
        health_fresh_until TEXT,
        notice_token TEXT,
        notice_started_at TEXT,
        notice_until TEXT,
        version INTEGER NOT NULL CHECK (version >= 1),
        PRIMARY KEY (scope_json,node_id),
        CHECK ((notice_token IS NULL AND notice_started_at IS NULL AND notice_until IS NULL)
            OR (notice_token IS NOT NULL AND notice_started_at IS NOT NULL AND notice_until IS NOT NULL))
    )""",
    """CREATE TABLE cp04_notice_receipt (
        scope_json TEXT NOT NULL,
        node_id TEXT NOT NULL,
        notice_token TEXT NOT NULL,
        capture_id TEXT NOT NULL,
        receipt_id TEXT NOT NULL,
        bytes_sha256 TEXT NOT NULL,
        fixture_sha256 TEXT NOT NULL,
        observed_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        PRIMARY KEY (scope_json,node_id,notice_token),
        UNIQUE (scope_json,node_id,capture_id,receipt_id)
    )""",
    """CREATE TABLE cp04_audible_mute (
        scope_json TEXT NOT NULL,
        node_id TEXT NOT NULL,
        mute_id TEXT NOT NULL,
        principal_id TEXT NOT NULL,
        grant_id TEXT NOT NULL,
        reason_code TEXT NOT NULL CHECK (reason_code IN
            ('FIXTURE_AUDIBLE_QUIET_PERIOD','FIXTURE_AUDIBLE_USER_REQUEST')),
        issued_at TEXT NOT NULL,
        muted_until TEXT NOT NULL,
        version INTEGER NOT NULL CHECK (version >= 1),
        PRIMARY KEY (scope_json,node_id)
    )""",
    """CREATE TABLE cp04_critical_latch (
        scope_json TEXT NOT NULL,
        node_id TEXT NOT NULL,
        incident_id TEXT NOT NULL,
        episode_id TEXT NOT NULL,
        severity TEXT NOT NULL CHECK (severity='S2'),
        fault_code TEXT NOT NULL,
        resource_id TEXT NOT NULL,
        opened_event_id TEXT NOT NULL,
        opened_at TEXT NOT NULL,
        state TEXT NOT NULL CHECK (state IN ('ACTIVE','RECOVERED')),
        resolution_event_id TEXT,
        resolved_at TEXT,
        resolution_observed_at TEXT,
        PRIMARY KEY (scope_json,node_id,incident_id,episode_id),
        CHECK ((state='ACTIVE' AND resolution_event_id IS NULL AND resolved_at IS NULL
                 AND resolution_observed_at IS NULL)
            OR (state='RECOVERED' AND resolution_event_id IS NOT NULL AND resolved_at IS NOT NULL
                 AND resolution_observed_at IS NOT NULL))
    )""",
    """CREATE TRIGGER cp04_critical_latch_recovery_guard BEFORE UPDATE ON cp04_critical_latch
       WHEN OLD.state!='ACTIVE' OR NEW.state!='RECOVERED'
         OR NEW.scope_json!=OLD.scope_json OR NEW.node_id!=OLD.node_id
         OR NEW.incident_id!=OLD.incident_id OR NEW.episode_id!=OLD.episode_id
         OR NEW.severity!=OLD.severity OR NEW.fault_code!=OLD.fault_code
         OR NEW.resource_id!=OLD.resource_id OR NEW.opened_event_id!=OLD.opened_event_id
         OR NEW.opened_at!=OLD.opened_at
         OR NEW.resolution_event_id IS NULL OR NEW.resolved_at IS NULL
         OR NEW.resolution_observed_at IS NULL
       BEGIN SELECT RAISE(ABORT,'critical latch only clears by a complete same-episode recovery'); END""",
    """CREATE TRIGGER cp04_critical_latch_no_delete BEFORE DELETE ON cp04_critical_latch
       BEGIN SELECT RAISE(ABORT,'critical latch history is retained'); END""",
    """CREATE TABLE cp04_audit (
        audit_seq INTEGER PRIMARY KEY AUTOINCREMENT,
        audit_id TEXT NOT NULL UNIQUE,
        scope_json TEXT NOT NULL,
        node_id TEXT NOT NULL,
        actor_id TEXT NOT NULL,
        action TEXT NOT NULL,
        occurred_at TEXT NOT NULL,
        details_json TEXT NOT NULL,
        details_sha256 TEXT NOT NULL
    )""",
    """CREATE TRIGGER cp04_notice_no_update BEFORE UPDATE ON cp04_notice_receipt
       BEGIN SELECT RAISE(ABORT,'CP04 notice evidence is append-only'); END""",
    """CREATE TRIGGER cp04_notice_no_delete BEFORE DELETE ON cp04_notice_receipt
       BEGIN SELECT RAISE(ABORT,'CP04 notice evidence is append-only'); END""",
    """CREATE TRIGGER cp04_audit_no_update BEFORE UPDATE ON cp04_audit
       BEGIN SELECT RAISE(ABORT,'CP04 audit is append-only'); END""",
    """CREATE TRIGGER cp04_audit_no_delete BEFORE DELETE ON cp04_audit
       BEGIN SELECT RAISE(ABORT,'CP04 audit is append-only'); END""",
)
_DDL_HASH = _sha256(_canonical_bytes(list(_DDL)))
_EXPECTED_OBJECTS = {
    ("table" if sql.startswith("CREATE TABLE") else "trigger", sql.split()[2].split("(")[0]): re.sub(
        r"\s+", " ", sql.strip().rstrip(";").casefold()
    )
    for sql in _DDL
}


def _is_healthy_snapshot(
    snapshot: HealthSnapshot | None,
    *, policy: RequiredHealthPolicy | None,
    node_id: str,
    identity: ScopeIdentity,
    now: datetime,
) -> tuple[bool, str]:
    if type(snapshot) is not HealthSnapshot:
        return False, "HEALTH_CONTEXT_MISSING"
    if type(policy) is not RequiredHealthPolicy:
        return False, "HEALTH_REQUIRED_POLICY_MISSING"
    if (policy.node_id != node_id or policy.scope_identity != identity
            or policy.provenance != "synthetic_fixture" or policy.production_approved is not False):
        return False, "HEALTH_REQUIRED_POLICY_SCOPE_INVALID"
    if (snapshot.node_id != node_id or snapshot.scope_identity != identity
            or snapshot.provenance != "synthetic_fixture" or snapshot.production_approved is not False):
        return False, "HEALTH_SCOPE_OR_PROVENANCE_INVALID"
    if (snapshot.policy_version != policy.version or snapshot.policy_id != policy.policy_id
            or snapshot.policy_sha256 != policy.fingerprint_sha256
            or snapshot.required_components != policy.required_components):
        return False, "HEALTH_REQUIRED_POLICY_BINDING_MISMATCH"
    allowed_components = set(policy.required_components).union(policy.optional_components)
    if (not set(policy.required_components).issubset(snapshot.component_states)
            or set(snapshot.component_states).difference(allowed_components)):
        return False, "HEALTH_COMPONENT_SET_INCOMPLETE"
    if any(snapshot.component_states[name] != "HEALTHY" for name in policy.required_components):
        return False, "HEALTH_REQUIRED_COMPONENT_NOT_HEALTHY"
    if (snapshot.liveness_state != "ONLINE" or snapshot.freshness_state != "FRESH"
            or snapshot.network_available is not True or snapshot.inhibited is not False
            or snapshot.clock_trusted is not True):
        return False, "HEALTH_UNKNOWN_STALE_OR_INHIBITED"
    try:
        observed = _parse_utc(snapshot.observed_at, "health observed_at")
        fresh_until = _parse_utc(snapshot.fresh_until, "health fresh_until")
    except EvidenceRefused:
        return False, "HEALTH_TIME_INVALID"
    if observed > now or fresh_until <= observed:
        return False, "HEALTH_TIME_INVALID"
    if now >= fresh_until:
        return False, "HEALTH_CONTEXT_STALE"
    return True, "HEALTH_COMPLETE_FRESH_SYNTHETIC"


def _inspect_incidents(
    incidents: Sequence[IncidentSnapshot], *, identity: ScopeIdentity, now: datetime,
) -> tuple[str | None, tuple[str, ...], tuple[str, ...], str | None, bool]:
    if not isinstance(incidents, (tuple, list)):
        return "RED_UNAVAILABLE", (), (), "LIFECYCLE_SNAPSHOT_INVALID", False
    active: list[IncidentSnapshot] = []
    all_ids: list[str] = []
    severities: list[str] = []
    for snapshot in incidents:
        if (type(snapshot) is not IncidentSnapshot
                or not isinstance(snapshot.incident_id, str)
                or not _IDENTIFIER.fullmatch(snapshot.incident_id)
                or not isinstance(snapshot.episode_id, str)
                or not _IDENTIFIER.fullmatch(snapshot.episode_id)
                or not all(isinstance(value, str) and _IDENTIFIER.fullmatch(value)
                           for value in (snapshot.opened_event_id, snapshot.resource_type,
                                         snapshot.resource_id, snapshot.fault_code,
                                         snapshot.policy_id, snapshot.latest_source_family))
                or not isinstance(snapshot.policy_version, str) or not snapshot.policy_version):
            return "RED_UNAVAILABLE", (), (), "LIFECYCLE_SNAPSHOT_INVALID", False
        if not isinstance(snapshot.scope, Mapping) or dict(snapshot.scope) != _scope_payload(identity):
            return "RED_UNAVAILABLE", (), (), "LIFECYCLE_SCOPE_MISMATCH", False
        if snapshot.production_approved is not False or snapshot.authority_class != "SYNTHETIC_FIXTURE_ONLY":
            return "RED_UNAVAILABLE", (), (), "LIFECYCLE_PROVENANCE_INVALID", False
        try:
            opened = _parse_utc(snapshot.opened_simulation_at, "incident opened time")
            latest = _parse_utc(snapshot.latest_evidence_simulation_at, "incident latest evidence time")
        except EvidenceRefused:
            return "RED_UNAVAILABLE", (), (), "LIFECYCLE_TIME_INVALID", False
        if opened > now or latest > now or latest < opened:
            return "RED_UNAVAILABLE", (), (), "LIFECYCLE_TIME_INCONSISTENT", False
        if snapshot.status == "ACTIVE":
            if (type(snapshot.severity_rank) is not int or snapshot.severity_rank not in (1, 2)
                    or snapshot.severity not in {"S1", "S2"}
                    or (snapshot.severity == "S1") != (snapshot.severity_rank == 1)
                    or snapshot.resolution_status != "UNAVAILABLE"
                    or snapshot.resolved_event_id is not None
                    or snapshot.resolved_simulation_at is not None
                    or snapshot.resolution_observed_at is not None):
                return "RED_UNAVAILABLE", (), (), "LIFECYCLE_SEVERITY_OR_STATE_UNMAPPED", False
            active.append(snapshot)
            all_ids.append(snapshot.incident_id)
            severities.append(snapshot.severity)
        elif snapshot.status == "RESOLVED":
            if (snapshot.resolution_status != "SYNTHETIC_POLICY_EVIDENCE_ACCEPTED"
                    or type(snapshot.severity_rank) is not int
                    or snapshot.severity_rank not in (1, 2)
                    or snapshot.severity not in {"S1", "S2"}
                    or (snapshot.severity == "S1") != (snapshot.severity_rank == 1)
                    or not isinstance(snapshot.resolved_event_id, str)
                    or not _IDENTIFIER.fullmatch(snapshot.resolved_event_id)
                    or snapshot.resolved_simulation_at is None
                    or snapshot.resolution_observed_at is None):
                return "RED_UNAVAILABLE", (), (), "RESOLUTION_EVIDENCE_INCOMPLETE", False
            try:
                resolved_at = _parse_utc(snapshot.resolved_simulation_at, "resolved simulation time")
                resolved_observed = _parse_utc(snapshot.resolution_observed_at, "resolution observed time")
            except EvidenceRefused:
                return "RED_UNAVAILABLE", (), (), "LIFECYCLE_TIME_INVALID", False
            if resolved_at > now or resolved_observed > now or resolved_at < opened or latest < resolved_at:
                return "RED_UNAVAILABLE", (), (), "LIFECYCLE_TIME_INCONSISTENT", False
        else:
            return "RED_UNAVAILABLE", (), (), "LIFECYCLE_STATUS_UNMAPPED", False
    if len({item.incident_id for item in active}) != len(active):
        return "RED_UNAVAILABLE", (), (), "LIFECYCLE_DUPLICATE_ACTIVE_EPISODE", False
    if active:
        active_ids = tuple(sorted(item.incident_id for item in active))
        active_severities = tuple(sorted({item.severity for item in active}))
        # This local S1/S2-to-P4 mapping is synthetic-only, not an approved crosswalk.
        if any(CP02_TO_P4_INDICATOR_CANDIDATE[item.severity] == "RED_CRITICAL" for item in active):
            return "RED_CRITICAL", active_ids, active_severities, "ACTIVE_CP02_S2", True
        return "RED_UNAVAILABLE", active_ids, active_severities, "ACTIVE_CP02_S1", True
    return None, (), (), None, True


def _inspect_p6_receipt_fixtures(
    capture_descriptors: Sequence[CaptureDescriptorFixture],
    upload_attempts: Sequence[UploadAttemptEvidenceFixture],
    receipts: Sequence[P6ReceiptFixture],
    *, identity: ScopeIdentity, node_id: str, now: datetime,
) -> tuple[list[dict[str, str]], bool]:
    """Require a correlated synthetic attempt and a distinct receipt fixture."""
    if (not isinstance(capture_descriptors, (tuple, list))
            or not isinstance(upload_attempts, (tuple, list))
            or not isinstance(receipts, (tuple, list))):
        return [], True
    descriptors: dict[str, CaptureDescriptorFixture] = {}
    descriptor_fingerprints: dict[str, str] = {}
    corrupted = False
    for descriptor in capture_descriptors:
        if (type(descriptor) is not CaptureDescriptorFixture
                or not isinstance(descriptor.capture_id, str)
                or not _CP03_IDENTIFIER.fullmatch(descriptor.capture_id)
                or descriptor.capture_id in descriptors
                or not isinstance(descriptor.node_id, str)
                or descriptor.node_id != node_id
                or type(descriptor.scope_identity) is not ScopeIdentity
                or descriptor.scope_identity != identity
                or not isinstance(descriptor.bytes_sha256, str)
                or not _HEX64.fullmatch(descriptor.bytes_sha256)
                or type(descriptor.byte_length) is not int
                or not 1 <= descriptor.byte_length <= 256
                or descriptor.media_type != "image/jpeg"
                or not isinstance(descriptor.resource_id, str)
                or not _IDENTIFIER.fullmatch(descriptor.resource_id)
                or descriptor.schema_version != CP04_CAPTURE_DESCRIPTOR_FIXTURE_VERSION
                or descriptor.provenance != "synthetic_fixture"
                or descriptor.synthetic is not True
                or descriptor.production_approved is not False):
            corrupted = True
            continue
        try:
            captured_at = _parse_utc(descriptor.captured_at, "capture descriptor fixture time")
            descriptor_fingerprint = descriptor.fingerprint_sha256
        except (EvidenceRefused, TypeError, ValueError):
            corrupted = True
            continue
        if captured_at > now:
            corrupted = True
            continue
        descriptors[descriptor.capture_id] = descriptor
        descriptor_fingerprints[descriptor.capture_id] = descriptor_fingerprint

    attempts_by_id: dict[str, UploadAttemptEvidenceFixture] = {}
    for attempt in upload_attempts:
        if (type(attempt) is not UploadAttemptEvidenceFixture
                or not isinstance(attempt.attempt_id, str)
                or not _CP03_IDENTIFIER.fullmatch(attempt.attempt_id)
                or attempt.attempt_id in attempts_by_id
                or not isinstance(attempt.capture_id, str)
                or not _CP03_IDENTIFIER.fullmatch(attempt.capture_id)
                or not isinstance(attempt.node_id, str)
                or attempt.node_id != node_id
                or type(attempt.scope_identity) is not ScopeIdentity
                or attempt.scope_identity != identity
                or not isinstance(attempt.descriptor_fingerprint_sha256, str)
                or not _HEX64.fullmatch(attempt.descriptor_fingerprint_sha256)
                or not isinstance(attempt.outcome, str)
                or attempt.outcome not in _CP04_PROPOSED_UPLOAD_ATTEMPT_OUTCOMES
                or attempt.schema_version != CP04_UPLOAD_ATTEMPT_FIXTURE_VERSION
                or attempt.provenance != "synthetic_fixture"
                or attempt.synthetic is not True
                or attempt.production_approved is not False):
            corrupted = True
            continue
        descriptor = descriptors.get(attempt.capture_id)
        if (descriptor is None
                or attempt.descriptor_fingerprint_sha256
                != descriptor_fingerprints.get(attempt.capture_id)):
            corrupted = True
            continue
        try:
            captured_at = _parse_utc(descriptor.captured_at, "capture descriptor fixture time")
            started_at = _parse_utc(attempt.started_at, "upload attempt started_at")
            completed_at = _parse_utc(attempt.completed_at, "upload attempt completed_at")
            attempt.evidence_sha256
        except (EvidenceRefused, TypeError, ValueError):
            corrupted = True
            continue
        if (started_at < captured_at or completed_at < started_at or completed_at > now):
            corrupted = True
            continue
        attempts_by_id[attempt.attempt_id] = attempt

    seen_receipts: set[str] = set()
    seen_attempt_receipts: set[str] = set()
    candidates: list[dict[str, str]] = []
    for receipt in receipts:
        if (type(receipt) is not P6ReceiptFixture
                or not isinstance(receipt.receipt_id, str)
                or not _CP03_IDENTIFIER.fullmatch(receipt.receipt_id)
                or receipt.receipt_id in seen_receipts
                or not isinstance(receipt.attempt_id, str)
                or not _CP03_IDENTIFIER.fullmatch(receipt.attempt_id)
                or not isinstance(receipt.capture_id, str)
                or not _CP03_IDENTIFIER.fullmatch(receipt.capture_id)
                or not isinstance(receipt.node_id, str)
                or receipt.node_id != node_id
                or type(receipt.scope_identity) is not ScopeIdentity
                or receipt.scope_identity != identity
                or not isinstance(receipt.bytes_sha256, str)
                or not _HEX64.fullmatch(receipt.bytes_sha256)
                or type(receipt.byte_length) is not int
                or not 1 <= receipt.byte_length <= 256
                or receipt.media_type != "image/jpeg"
                or not isinstance(receipt.resource_id, str)
                or not _IDENTIFIER.fullmatch(receipt.resource_id)
                or receipt.fixture_state != CP04_P6_RECEIPT_FIXTURE_STATE
                or receipt.schema_version != CP04_P6_RECEIPT_FIXTURE_VERSION
                or receipt.provenance != "synthetic_fixture"
                or receipt.synthetic is not True
                or receipt.production_approved is not False):
            corrupted = True
            continue
        seen_receipts.add(receipt.receipt_id)
        if receipt.attempt_id in seen_attempt_receipts:
            corrupted = True
            continue
        descriptor = descriptors.get(receipt.capture_id)
        attempt = attempts_by_id.get(receipt.attempt_id)
        if descriptor is None or attempt is None:
            corrupted = True
            continue
        if (attempt.capture_id != receipt.capture_id
                or attempt.node_id != receipt.node_id
                or attempt.scope_identity != receipt.scope_identity
                or attempt.descriptor_fingerprint_sha256
                != descriptor_fingerprints.get(receipt.capture_id)):
            corrupted = True
            continue
        try:
            captured_at = _parse_utc(descriptor.captured_at, "capture descriptor fixture time")
            started_at = _parse_utc(attempt.started_at, "upload attempt started_at")
            completed_at = _parse_utc(attempt.completed_at, "upload attempt completed_at")
            observed_at = _parse_utc(receipt.observed_at, "P6 receipt fixture observed_at")
            attempt_sha256 = attempt.evidence_sha256
        except (EvidenceRefused, TypeError, ValueError):
            corrupted = True
            continue
        if (receipt.scope_identity != descriptor.scope_identity
                or receipt.node_id != descriptor.node_id
                or receipt.bytes_sha256 != descriptor.bytes_sha256
                or receipt.byte_length != descriptor.byte_length
                or receipt.media_type != descriptor.media_type
                or receipt.resource_id != descriptor.resource_id
                or started_at < captured_at or completed_at < started_at
                or observed_at < completed_at or observed_at > now):
            corrupted = True
            continue
        # Keep the P4 proposal's two eligible historical outcomes, while never
        # treating any proposal label alone as a durable receipt or a P6 wire enum.
        if attempt.outcome not in _CP04_RECEIPT_ELIGIBLE_ATTEMPT_OUTCOMES:
            corrupted = True
            continue
        seen_attempt_receipts.add(receipt.attempt_id)
        receipt_material = {
            "schema_version": CP04_P6_RECEIPT_FIXTURE_VERSION,
            "fixture_state": CP04_P6_RECEIPT_FIXTURE_STATE,
            "receipt_id": receipt.receipt_id,
            "attempt_id": receipt.attempt_id,
            "upload_attempt_evidence_sha256": attempt_sha256,
            "upload_attempt_evidence": attempt.evidence_material,
            "capture_id": receipt.capture_id,
            "descriptor_fingerprint_sha256": descriptor_fingerprints[receipt.capture_id],
            "node_id": receipt.node_id,
            "scope": _scope_payload(identity),
            "bytes_sha256": receipt.bytes_sha256,
            "byte_length": receipt.byte_length,
            "media_type": receipt.media_type,
            "resource_id": receipt.resource_id,
            "captured_at": descriptor.captured_at,
            "observed_at": receipt.observed_at,
            "provenance": "synthetic_fixture",
            "synthetic": True,
            "production_approved": False,
        }
        fixture_sha256 = _sha256(_canonical_bytes(receipt_material))
        notice_token = _sha256(_canonical_bytes([
            "p7-cp04-p6-receipt-notice/2", _scope_text(identity), node_id,
            receipt.capture_id, receipt.attempt_id, attempt_sha256,
            descriptor_fingerprints[receipt.capture_id], receipt.receipt_id,
            receipt.bytes_sha256, fixture_sha256, receipt.observed_at,
        ]))
        candidates.append({
            "notice_token": notice_token,
            "capture_id": receipt.capture_id,
            "receipt_id": receipt.receipt_id,
            "bytes_sha256": receipt.bytes_sha256,
            "fixture_sha256": fixture_sha256,
            "observed_at": receipt.observed_at,
            "expires_at": _format_utc(observed_at + timedelta(seconds=YELLOW_DURATION_SECONDS)),
        })
    candidates.sort(key=lambda item: (item["observed_at"], item["capture_id"], item["receipt_id"]))
    return candidates, corrupted


def _cp03_receipt_integrity(receipt: ReceiptRecord) -> bool:
    if (receipt.schema_version != RECEIPT_SCHEMA_VERSION
            or receipt.provider != "synthetic-provider/1"
            or receipt.synthetic is not True or receipt.delivery_confirmed is not False
            or not isinstance(receipt.destination_ref, str)
            or _CP03_DESTINATION.fullmatch(receipt.destination_ref) is None
            or not isinstance(receipt.scope_sha256, str)
            or _HEX64.fullmatch(receipt.scope_sha256) is None
            or not isinstance(receipt.receipt_sha256, str)
            or _HEX64.fullmatch(receipt.receipt_sha256) is None
            or not all(isinstance(value, str) and _CP03_IDENTIFIER.fullmatch(value)
                       for value in (receipt.receipt_id, receipt.attempt_id, receipt.notification_id))
            or not isinstance(receipt.outcome, str)
            or receipt.outcome not in {"accepted", "retryable_failure", "permanent_failure", "unknown"}):
        return False
    material = {
        "schema": RECEIPT_SCHEMA_VERSION,
        "attempt_id": receipt.attempt_id,
        "notification_id": receipt.notification_id,
        "destination_ref": receipt.destination_ref,
        "scope_sha256": receipt.scope_sha256,
        "outcome": receipt.outcome,
        "reported_at": receipt.reported_at,
        "provider": "synthetic-provider/1",
        "synthetic": True,
        "delivery_confirmed": False,
    }
    try:
        _parse_utc(receipt.reported_at, "CP03 receipt reported_at")
        expected_id = "p7rcpt-" + _sha256(_canonical_bytes(material))
        payload = dict(material, receipt_id=receipt.receipt_id)
        digest_matches = _sha256(_canonical_bytes(payload)) == receipt.receipt_sha256
    except (EvidenceRefused, TypeError, ValueError):
        return False
    return receipt.receipt_id == expected_id and digest_matches


def _cp03_confirmation_integrity(confirmation: DeliveryConfirmationRecord) -> bool:
    if (not all(isinstance(value, str) and _CP03_IDENTIFIER.fullmatch(value)
                for value in (confirmation.evidence_id, confirmation.notification_id,
                              confirmation.attempt_id, confirmation.prior_receipt_id))
            or not isinstance(confirmation.destination_ref, str)
            or _CP03_DESTINATION.fullmatch(confirmation.destination_ref) is None
            or not isinstance(confirmation.channel, str)
            or confirmation.channel not in _CP03_CHANNELS
            or not isinstance(confirmation.scope_sha256, str)
            or _HEX64.fullmatch(confirmation.scope_sha256) is None
            or not isinstance(confirmation.prior_receipt_sha256, str)
            or _HEX64.fullmatch(confirmation.prior_receipt_sha256) is None
            or not isinstance(confirmation.evidence_sha256, str)
            or _HEX64.fullmatch(confirmation.evidence_sha256) is None
            or confirmation.prior_provider_state != "PROVIDER_ACCEPTED"):
        return False
    payload = {
        "schema_version": confirmation.schema_version,
        "evidence_id": confirmation.evidence_id,
        "notification_id": confirmation.notification_id,
        "attempt_id": confirmation.attempt_id,
        "destination_ref": confirmation.destination_ref,
        "channel": confirmation.channel,
        "scope_sha256": confirmation.scope_sha256,
        "prior_receipt_id": confirmation.prior_receipt_id,
        "prior_receipt_sha256": confirmation.prior_receipt_sha256,
        "prior_provider_state": confirmation.prior_provider_state,
        "observed_at": confirmation.observed_at,
        "eligibility": "ELIGIBLE_SYNTHETIC_FIXTURE",
        "evidence_source": DELIVERY_CONFIRMATION_SOURCE,
        "synthetic": True,
        "provenance": "synthetic_fixture",
    }
    evidence_material = [
        DELIVERY_CONFIRMATION_SCHEMA_VERSION, DELIVERY_CONFIRMATION_SOURCE,
        confirmation.notification_id, confirmation.attempt_id,
        confirmation.destination_ref, confirmation.channel,
        confirmation.scope_sha256, confirmation.prior_receipt_id,
        confirmation.prior_receipt_sha256, "PROVIDER_ACCEPTED",
        confirmation.observed_at,
    ]
    try:
        _parse_utc(confirmation.observed_at, "CP03 confirmation observed_at")
        expected_id = "p7dce-" + _sha256(_canonical_bytes(evidence_material))
        digest_matches = _sha256(_canonical_bytes(payload)) == confirmation.evidence_sha256
    except (EvidenceRefused, TypeError, ValueError):
        return False
    return (
        confirmation.schema_version == DELIVERY_CONFIRMATION_SCHEMA_VERSION
        and confirmation.evidence_id == expected_id
        and digest_matches
    )


def _inspect_cp03_confirmation_context(
    notifications: Sequence[NotificationView],
    receipts: Sequence[ReceiptRecord],
    confirmations: Sequence[DeliveryConfirmationRecord],
    attempts: Sequence[Mapping[str, Any]] | None,
    *, incidents: Sequence[IncidentSnapshot], identity: ScopeIdentity, now: datetime,
) -> bool:
    """Validate CP03 transport facts without treating them as P4/P6 receipts."""
    if (not all(isinstance(items, (tuple, list)) for items in (notifications, receipts, confirmations))
            or (attempts is not None and not isinstance(attempts, (tuple, list)))
            or (attempts is None and bool(notifications or receipts or confirmations))
            or not isinstance(incidents, (tuple, list))
            or any(type(item) is not IncidentSnapshot for item in incidents)):
        return True
    attempts = () if attempts is None else attempts
    views: dict[str, NotificationView] = {}
    receipts_by_id: dict[str, ReceiptRecord] = {}
    attempts_by_id: dict[str, Mapping[str, Any]] = {}
    confirmations_by_notification: dict[str, list[DeliveryConfirmationRecord]] = {}
    corrupted = False
    for view in notifications:
        if (type(view) is not NotificationView
                or not isinstance(view.notification_id, str)
                or _CP03_IDENTIFIER.fullmatch(view.notification_id) is None
                or view.notification_id in views
                or not isinstance(view.state, str)
                or view.state not in CP03_TO_CANDIDATE_NOTIFICATION_STATES
                or not isinstance(view.channel, str)
                or view.channel not in _CP03_CHANNELS):
            corrupted = True
            continue
        try:
            if _parse_utc(view.created_at, "CP03 notification created_at") > now:
                corrupted = True
                continue
            if view.next_attempt_at is not None:
                _parse_utc(view.next_attempt_at, "CP03 notification next_attempt_at")
        except EvidenceRefused:
            corrupted = True
            continue
        views[view.notification_id] = view
    for attempt in attempts:
        if (not isinstance(attempt, Mapping)
                or not all(isinstance(attempt.get(key), str)
                           and _CP03_IDENTIFIER.fullmatch(attempt[key]) is not None
                           for key in ("attempt_id", "notification_id"))
                or attempt["attempt_id"] in attempts_by_id
                or attempt["notification_id"] not in views):
            corrupted = True
            continue
        outcome = attempt.get("outcome")
        receipt_id = attempt.get("receipt_id")
        completed_at = attempt.get("completed_at")
        dispatch_at = attempt.get("dispatch_authorized_at")
        try:
            claimed_at = _parse_utc(attempt.get("claimed_at"), "CP03 attempt claimed_at")
            lease_until = _parse_utc(attempt.get("lease_until"), "CP03 attempt lease_until")
            if dispatch_at is not None:
                dispatch_at = _parse_utc(dispatch_at, "CP03 attempt dispatch time")
            if completed_at is not None:
                completed_at = _parse_utc(completed_at, "CP03 attempt completion time")
        except (EvidenceRefused, TypeError):
            corrupted = True
            continue
        closure_class = attempt.get("closure_class")
        if (lease_until <= claimed_at or claimed_at > now
                or (dispatch_at is not None and (
                    not claimed_at <= dispatch_at < lease_until or dispatch_at > now
                ))
                or (completed_at is not None and completed_at > now)):
            corrupted = True
            continue
        if closure_class is None:
            if outcome is not None or receipt_id is not None or completed_at is not None:
                corrupted = True
                continue
        elif closure_class == "cancelled_pre_dispatch":
            # CP03 may close a pre-dispatch attempt after lease expiry or at a
            # later suppression/revocation point; this remains no-send evidence.
            if (outcome is not None or receipt_id is not None or completed_at is None
                    or dispatch_at is not None or not claimed_at <= completed_at):
                corrupted = True
                continue
        elif closure_class == "uncertain_post_dispatch":
            # Suppression can linearize before or after lease expiry. Once a
            # dispatch was authorized, a missing provider result stays unknown.
            if (outcome != "unknown" or receipt_id is not None or completed_at is None
                    or dispatch_at is None or completed_at < dispatch_at):
                corrupted = True
                continue
        elif closure_class == "provider_result":
            if (outcome not in {"accepted", "retryable_failure", "permanent_failure", "unknown"}
                    or not isinstance(receipt_id, str)
                    or _CP03_IDENTIFIER.fullmatch(receipt_id) is None
                    or completed_at is None or dispatch_at is None
                    or not dispatch_at <= completed_at < lease_until):
                corrupted = True
                continue
        else:
            corrupted = True
            continue
        attempts_by_id[attempt["attempt_id"]] = attempt
    for receipt in receipts:
        if (type(receipt) is not ReceiptRecord
                or not isinstance(receipt.receipt_id, str)
                or _CP03_IDENTIFIER.fullmatch(receipt.receipt_id) is None
                or receipt.receipt_id in receipts_by_id
                or not isinstance(receipt.attempt_id, str)
                or receipt.attempt_id not in attempts_by_id
                or not _cp03_receipt_integrity(receipt)
                or receipt.scope_sha256 != _sha256(_scope_text(identity).encode("utf-8"))):
            corrupted = True
            continue
        attempt = attempts_by_id[receipt.attempt_id]
        try:
            reported_at = _parse_utc(receipt.reported_at, "CP03 receipt reported_at")
            claimed_at = _parse_utc(attempt["claimed_at"], "CP03 attempt claimed_at")
            lease_until = _parse_utc(attempt["lease_until"], "CP03 attempt lease_until")
            dispatch_at = _parse_utc(attempt["dispatch_authorized_at"], "CP03 attempt dispatch time")
            completed_at = _parse_utc(attempt["completed_at"], "CP03 attempt completion time")
        except (EvidenceRefused, TypeError):
            corrupted = True
            continue
        if (attempt.get("closure_class") != "provider_result"
                or attempt["notification_id"] != receipt.notification_id
                or attempt["outcome"] != receipt.outcome
                or attempt["receipt_id"] != receipt.receipt_id
                or attempt["completed_at"] != receipt.reported_at
                or not claimed_at <= dispatch_at <= reported_at < lease_until
                or reported_at > now or completed_at != reported_at):
            corrupted = True
            continue
        receipts_by_id[receipt.receipt_id] = receipt
    receipt_attempt_ids = [item.attempt_id for item in receipts_by_id.values()]
    if len(receipt_attempt_ids) != len(set(receipt_attempt_ids)):
        corrupted = True
    for attempt in attempts_by_id.values():
        if (attempt.get("closure_class") == "provider_result"
                and attempt.get("receipt_id") not in receipts_by_id):
            corrupted = True
    for notification_id, view in views.items():
        if view.last_outcome is not None and view.last_outcome not in {
                "accepted", "retryable_failure", "permanent_failure", "unknown"}:
            corrupted = True
            continue
        related = [item for item in receipts_by_id.values()
                   if item.notification_id == notification_id]
        if related and view.last_outcome is None:
            corrupted = True
            continue
        if view.last_outcome is not None and related:
            latest_time = max(_parse_utc(item.reported_at, "CP03 receipt reported_at") for item in related)
            latest_outcomes = {item.outcome for item in related
                               if _parse_utc(item.reported_at, "CP03 receipt reported_at") == latest_time}
            if view.last_outcome not in latest_outcomes:
                corrupted = True
        elif view.last_outcome in {"accepted", "retryable_failure", "permanent_failure"}:
            corrupted = True
        elif view.last_outcome == "unknown" and not any(
                item.get("notification_id") == notification_id
                and item.get("closure_class") == "uncertain_post_dispatch"
                for item in attempts_by_id.values()):
            corrupted = True
        allowed_states = {
            "accepted": {"PROVIDER_ACCEPTED", "DELIVERED", "SUPPRESSED"},
            "retryable_failure": {"RETRY_WAIT", "LEASED", "FAILED", "SUPPRESSED"},
            "permanent_failure": {"FAILED", "SUPPRESSED"},
            "unknown": {"UNKNOWN", "SUPPRESSED"},
        }
        if (view.last_outcome is not None
                and view.state not in allowed_states[view.last_outcome]):
            corrupted = True
        if view.state in {"PROVIDER_ACCEPTED", "DELIVERED"} and view.last_outcome != "accepted":
            corrupted = True
    for confirmation in confirmations:
        if (type(confirmation) is not DeliveryConfirmationRecord
                or not isinstance(confirmation.notification_id, str)
                or _CP03_IDENTIFIER.fullmatch(confirmation.notification_id) is None):
            corrupted = True
            continue
        confirmations_by_notification.setdefault(confirmation.notification_id, []).append(confirmation)

    if any(not isinstance(item.incident_id, str) or not isinstance(item.episode_id, str)
           for item in incidents):
        return True
    source_incidents = {(item.incident_id, item.episode_id) for item in incidents}
    for notification_id, matches in confirmations_by_notification.items():
        view = views.get(notification_id)
        if view is None or len(matches) != 1 or view.state != "DELIVERED":
            corrupted = True
            continue
        confirmation = matches[0]
        receipt = receipts_by_id.get(confirmation.prior_receipt_id)
        if receipt is None:
            corrupted = True
            continue
        related_receipts = [item for item in receipts_by_id.values()
                            if item.notification_id == notification_id]
        try:
            observed_at = _parse_utc(confirmation.observed_at, "CP03 confirmation observed_at")
            reported_at = _parse_utc(receipt.reported_at, "CP03 receipt reported_at")
            latest_receipt = max(
                related_receipts,
                key=lambda item: (_parse_utc(item.reported_at, "CP03 receipt reported_at"), item.receipt_id),
                default=None,
            )
        except EvidenceRefused:
            corrupted = True
            continue
        # CP03's attempt ID is distinct from its notification ID. Check each immutable
        # relation and both RFC 8785 hashes; no provider acceptance alone satisfies this seam.
        binding_ok = (
            confirmation.notification_id == view.notification_id
            and confirmation.attempt_id == receipt.attempt_id
            and confirmation.notification_id == receipt.notification_id
            and confirmation.channel == view.channel
            and confirmation.destination_ref == receipt.destination_ref
            and confirmation.scope_sha256 == receipt.scope_sha256
            and confirmation.scope_sha256 == _sha256(_scope_text(identity).encode("utf-8"))
            and confirmation.prior_receipt_id == receipt.receipt_id
            and confirmation.prior_receipt_sha256 == receipt.receipt_sha256
            and confirmation.prior_provider_state == "PROVIDER_ACCEPTED"
            and receipt.outcome == "accepted"
            and latest_receipt is not None
            and latest_receipt.receipt_id == receipt.receipt_id
            and all(_cp03_receipt_integrity(item)
                    and item.scope_sha256 == _sha256(_scope_text(identity).encode("utf-8"))
                    for item in related_receipts)
            and _cp03_confirmation_integrity(confirmation)
            and view.last_outcome == "accepted"
            and view.state == "DELIVERED"
            and (view.incident_id, view.episode_id) in source_incidents
            and reported_at <= observed_at <= now
        )
        if not binding_ok:
            corrupted = True
            continue
    # A CP03 row claiming DELIVERED without its separate confirmation is incompatible.
    for notification_id, view in views.items():
        if view.state == "DELIVERED" and notification_id not in confirmations_by_notification:
            corrupted = True
    return corrupted


class IndicatorStore:
    """Create-new-only local SQLite state for per-node synthetic logical intents."""

    def __init__(self, path: str | Path, *, initialized_at: str):
        self.path = Path(path)
        initial = _format_utc(_parse_utc(initialized_at, "initialized_at"))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            connection = sqlite3.connect(self.path, timeout=5.0, isolation_level=None)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA synchronous=FULL")
            existing_objects = connection.execute(
                "SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"
            ).fetchall()
            if not existing_objects:
                app_id = int(connection.execute("PRAGMA application_id").fetchone()[0])
                user_version = int(connection.execute("PRAGMA user_version").fetchone()[0])
                if app_id != 0 or user_version != 0:
                    raise StoreSchemaError("unrecognized empty CP04 database markers; no repair is attempted")
                mode = connection.execute("PRAGMA journal_mode=WAL").fetchone()[0]
                if str(mode).lower() != "wal":
                    raise StoreSchemaError("CP04 isolated store requires WAL mode")
                self._initialize(connection, initial)
            else:
                self._validate_schema(connection)
        except (sqlite3.Error, OSError) as exc:
            if isinstance(exc, StoreSchemaError):
                raise
            raise StoreSchemaError("CP04 isolated store is unavailable or incompatible") from exc
        finally:
            try:
                connection.close()
            except (UnboundLocalError, sqlite3.Error):
                pass

    @staticmethod
    def _normalize_sql(sql: str) -> str:
        return re.sub(r"\s+", " ", sql.strip().rstrip(";").casefold())

    @classmethod
    def _validate_schema(cls, connection: sqlite3.Connection) -> None:
        mode = connection.execute("PRAGMA journal_mode").fetchone()[0]
        if str(mode).lower() != "wal":
            raise StoreSchemaError("CP04 isolated store journal mode is not WAL")
        app_id = int(connection.execute("PRAGMA application_id").fetchone()[0])
        user_version = int(connection.execute("PRAGMA user_version").fetchone()[0])
        if app_id != CP04_APPLICATION_ID or user_version != CP04_SCHEMA_VERSION:
            raise StoreSchemaError("CP04 database marker/version is not recognized")
        actual_rows = connection.execute(
            "SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name"
        ).fetchall()
        actual = {(row["type"], row["name"]): cls._normalize_sql(row["sql"] or "") for row in actual_rows}
        if actual != _EXPECTED_OBJECTS:
            raise StoreSchemaError("CP04 database schema differs from the exact versioned candidate")
        meta = connection.execute("SELECT * FROM cp04_meta WHERE singleton=1").fetchone()
        if (meta is None or meta["schema_version"] != CP04_SCHEMA_VERSION
                or meta["policy_version"] != CP04_POLICY_VERSION
                or meta["ddl_sha256"] != _DDL_HASH):
            raise StoreSchemaError("CP04 schema metadata is missing or incompatible")
        if int(connection.execute("PRAGMA foreign_keys").fetchone()[0]) != 1:
            raise StoreSchemaError("CP04 foreign-key enforcement is unavailable")
        if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise StoreSchemaError("CP04 SQLite integrity check failed")
        if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise StoreSchemaError("CP04 SQLite foreign-key check failed")

    @staticmethod
    def _initialize(connection: sqlite3.Connection, initialized_at: str) -> None:
        if (int(connection.execute("PRAGMA application_id").fetchone()[0]) != 0
                or int(connection.execute("PRAGMA user_version").fetchone()[0]) != 0):
            raise StoreSchemaError("unrecognized empty CP04 database markers; no repair is attempted")
        connection.execute("BEGIN IMMEDIATE")
        try:
            for statement in _DDL:
                connection.execute(statement)
            connection.execute(f"PRAGMA application_id={CP04_APPLICATION_ID}")
            connection.execute(f"PRAGMA user_version={CP04_SCHEMA_VERSION}")
            connection.execute(
                """INSERT INTO cp04_meta(singleton,schema_version,policy_version,
                   initialized_at,clock_high_water,clock_fault,ddl_sha256)
                   VALUES(1,?,?,?,?,0,?)""",
                (CP04_SCHEMA_VERSION, CP04_POLICY_VERSION, initialized_at, initialized_at, _DDL_HASH),
            )
            connection.execute("COMMIT")
        except BaseException:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise

    def close(self) -> None:
        """Connections are per-operation; this method is an explicit lifecycle marker."""
        return None

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=5.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA synchronous=FULL")
        return connection

    @staticmethod
    def _latch_clock_fault(connection: sqlite3.Connection) -> None:
        connection.execute("BEGIN IMMEDIATE")
        try:
            connection.execute("UPDATE cp04_meta SET clock_fault=1 WHERE singleton=1")
            connection.execute("COMMIT")
        except BaseException:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise

    @staticmethod
    def _advance_clock(connection: sqlite3.Connection, now: str) -> datetime:
        try:
            parsed = _parse_utc(now, "injected now")
        except EvidenceRefused as exc:
            IndicatorStore._latch_clock_fault(connection)
            raise ClockRefused("invalid injected time permanently failed this CP04 store closed") from exc
        text = _format_utc(parsed)
        connection.execute("BEGIN IMMEDIATE")
        try:
            meta = connection.execute("SELECT clock_high_water,clock_fault FROM cp04_meta WHERE singleton=1").fetchone()
            if meta is None or meta["clock_fault"]:
                connection.execute("ROLLBACK")
                raise ClockRefused("CP04 synthetic clock is latched unavailable")
            try:
                high_water = _parse_utc(meta["clock_high_water"], "stored clock high-water")
            except EvidenceRefused as exc:
                connection.execute("UPDATE cp04_meta SET clock_fault=1 WHERE singleton=1")
                connection.execute("COMMIT")
                raise ClockRefused("corrupt synthetic clock high-water permanently failed this CP04 store closed") from exc
            if parsed < high_water:
                connection.execute("UPDATE cp04_meta SET clock_fault=1 WHERE singleton=1")
                connection.execute("COMMIT")
                raise ClockRefused("backward injected time permanently failed this CP04 store closed")
            if parsed > high_water:
                connection.execute(
                    "UPDATE cp04_meta SET clock_high_water=? WHERE singleton=1", (text,),
                )
            connection.execute("COMMIT")
            return parsed
        except BaseException:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            raise

    @staticmethod
    def _put_audit(
        connection: sqlite3.Connection, *, scope_json: str, node_id: str,
        actor_id: str, action: str, occurred_at: str, details: Mapping[str, Any],
    ) -> None:
        details_text = _canonical_bytes(dict(details)).decode("utf-8")
        digest = _sha256(details_text.encode("utf-8"))
        audit_id = "p7c04aud-" + _sha256(_canonical_bytes([
            scope_json, node_id, actor_id, action, occurred_at, digest,
        ]))
        connection.execute(
            """INSERT OR IGNORE INTO cp04_audit(
               audit_id,scope_json,node_id,actor_id,action,occurred_at,details_json,details_sha256
               ) VALUES(?,?,?,?,?,?,?,?)""",
            (audit_id, scope_json, node_id, actor_id, action, occurred_at, details_text, digest),
        )

    @staticmethod
    def _current_mute(
        connection: sqlite3.Connection, *, scope_json: str, node_id: str, now: datetime,
    ) -> tuple[bool, str | None]:
        row = connection.execute(
            "SELECT issued_at,muted_until,mute_id FROM cp04_audible_mute WHERE scope_json=? AND node_id=?",
            (scope_json, node_id),
        ).fetchone()
        if row is None:
            return False, None
        try:
            issued = _parse_utc(row["issued_at"], "stored audible mute issue time")
            until = _parse_utc(row["muted_until"], "stored audible mute expiry")
        except EvidenceRefused as exc:
            raise StoreSchemaError("stored audible mute time is corrupt") from exc
        if until <= issued:
            raise StoreSchemaError("stored audible mute interval is not finite and forward")
        active = issued <= now < until
        return active, row["mute_id"] if active else None

    @staticmethod
    def _apply_audible_mute(state: str, mute_active: bool) -> tuple[str, bool]:
        """Mute suppresses only buzzer intent; the indicator state is immutable here."""
        return state, state == "RED_CRITICAL" and not mute_active

    @staticmethod
    def _refresh_critical_latches(
        connection: sqlite3.Connection,
        *, scope_json: str,
        node_id: str,
        incidents: Sequence[IncidentSnapshot],
        lifecycle_available: bool,
        source_valid: bool,
        now: str,
    ) -> tuple[tuple[str, ...], bool]:
        """Retain CP02 S2 faults until the same episode carries accepted recovery."""
        active_current: set[tuple[str, str]] = set()
        integrity_fault = False
        if lifecycle_available and source_valid:
            for snapshot in incidents:
                if type(snapshot) is not IncidentSnapshot or snapshot.severity != "S2":
                    continue
                key = (snapshot.incident_id, snapshot.episode_id)
                row = connection.execute(
                    """SELECT * FROM cp04_critical_latch
                       WHERE scope_json=? AND node_id=? AND incident_id=? AND episode_id=?""",
                    (scope_json, node_id, *key),
                ).fetchone()
                immutable_match = row is None or (
                    row["severity"] == snapshot.severity
                    and row["fault_code"] == snapshot.fault_code
                    and row["resource_id"] == snapshot.resource_id
                    and row["opened_event_id"] == snapshot.opened_event_id
                    and row["opened_at"] == snapshot.opened_simulation_at
                )
                if not immutable_match:
                    integrity_fault = True
                    continue
                if snapshot.status == "ACTIVE":
                    active_current.add(key)
                    if row is None:
                        connection.execute(
                            """INSERT INTO cp04_critical_latch(
                               scope_json,node_id,incident_id,episode_id,severity,fault_code,
                               resource_id,opened_event_id,opened_at,state,resolution_event_id,
                               resolved_at,resolution_observed_at)
                               VALUES(?,?,?,?,?,?,?,?,?,'ACTIVE',NULL,NULL,NULL)""",
                            (scope_json, node_id, snapshot.incident_id, snapshot.episode_id,
                             snapshot.severity, snapshot.fault_code, snapshot.resource_id,
                             snapshot.opened_event_id, snapshot.opened_simulation_at),
                        )
                        IndicatorStore._put_audit(
                            connection, scope_json=scope_json, node_id=node_id,
                            actor_id="system-fixture-worker", action="CRITICAL_FAULT_LATCHED",
                            occurred_at=now,
                            details={"incident_id": snapshot.incident_id,
                                     "episode_id": snapshot.episode_id,
                                     "fault_code": snapshot.fault_code,
                                     "severity": "S2", "source": "CP02_SYNTHETIC_CANDIDATE",
                                     "retained_until_same_episode_recovery": True},
                        )
                    elif row["state"] != "ACTIVE":
                        integrity_fault = True
                elif snapshot.status == "RESOLVED" and row is not None:
                    resolution = (
                        snapshot.resolution_status == "SYNTHETIC_POLICY_EVIDENCE_ACCEPTED"
                        and isinstance(snapshot.resolved_event_id, str)
                        and _IDENTIFIER.fullmatch(snapshot.resolved_event_id) is not None
                        and isinstance(snapshot.resolved_simulation_at, str)
                        and isinstance(snapshot.resolution_observed_at, str)
                    )
                    if not resolution:
                        integrity_fault = True
                        continue
                    if row["state"] == "ACTIVE":
                        connection.execute(
                            """UPDATE cp04_critical_latch SET state='RECOVERED',
                               resolution_event_id=?,resolved_at=?,resolution_observed_at=?
                               WHERE scope_json=? AND node_id=? AND incident_id=? AND episode_id=?
                               AND state='ACTIVE'""",
                            (snapshot.resolved_event_id, snapshot.resolved_simulation_at,
                             snapshot.resolution_observed_at, scope_json, node_id, *key),
                        )
                        IndicatorStore._put_audit(
                            connection, scope_json=scope_json, node_id=node_id,
                            actor_id="system-fixture-worker", action="CRITICAL_FAULT_RECOVERED",
                            occurred_at=now,
                            details={"incident_id": snapshot.incident_id,
                                     "episode_id": snapshot.episode_id,
                                     "resolution_event_id": snapshot.resolved_event_id,
                                     "resolved_at": snapshot.resolved_simulation_at,
                                     "resolution_observed_at": snapshot.resolution_observed_at,
                                     "source": "CP02_SYNTHETIC_CANDIDATE",
                                     "same_episode_recovery_required": True},
                        )
                    elif (row["resolution_event_id"] != snapshot.resolved_event_id
                          or row["resolved_at"] != snapshot.resolved_simulation_at
                          or row["resolution_observed_at"] != snapshot.resolution_observed_at):
                        integrity_fault = True

        rows = connection.execute(
            """SELECT incident_id,episode_id FROM cp04_critical_latch
               WHERE scope_json=? AND node_id=? AND state='ACTIVE'
               ORDER BY incident_id,episode_id""",
            (scope_json, node_id),
        ).fetchall()
        active = tuple((row["incident_id"], row["episode_id"]) for row in rows)
        for incident_id, episode_id in active:
            if (incident_id, episode_id) not in active_current:
                IndicatorStore._put_audit(
                    connection, scope_json=scope_json, node_id=node_id,
                    actor_id="system-fixture-worker", action="CRITICAL_FAULT_RETAINED",
                    occurred_at=now,
                    details={"incident_id": incident_id, "episode_id": episode_id,
                             "source_context_valid": bool(lifecycle_available and source_valid),
                             "lifecycle_absence_is_not_recovery": True},
                )
        return active, integrity_fault

    def set_audible_mute(
        self,
        node_id: str,
        *,
        mute_id: str,
        muted_until: str,
        reason_code: str,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
        authorization: AudibleMuteAuthorization,
        now: str,
    ) -> int:
        identity = _validated_scope(trusted_scope, caller_scope_claims)
        _required_identifier(node_id, "node_id")
        if node_id != identity.device_id:
            raise MuteRefused("audible-mute target is unavailable in this scope")
        if (type(authorization) is not AudibleMuteAuthorization
                or authorization.scope_identity != identity or authorization.node_id != node_id
                or "audible_mute.set" not in authorization.allowed_actions):
            raise MuteRefused("separate scoped audible-mute authorization is unavailable")
        if not isinstance(mute_id, str) or not re.fullmatch(r"^mute-fixture-[A-Za-z0-9][A-Za-z0-9._:-]{0,95}$", mute_id):
            raise MuteRefused("audible-mute identity is malformed")
        if not isinstance(reason_code, str) or reason_code not in _MUTE_REASONS:
            raise MuteRefused("audible-mute reason is outside the synthetic vocabulary")
        connection = self._connect()
        try:
            current = self._advance_clock(connection, now)
            until = _parse_utc(muted_until, "muted_until")
            duration = (until - current).total_seconds()
            if duration <= 0 or duration > MAX_SYNTHETIC_AUDIBLE_MUTE_SECONDS:
                raise MuteRefused("audible mute must have a finite future expiry within the synthetic bound")
            scope_json = _scope_text(identity)
            issued = _format_utc(current)
            until_text = _format_utc(until)
            connection.execute("BEGIN IMMEDIATE")
            try:
                history = connection.execute(
                    """SELECT actor_id,occurred_at,details_json FROM cp04_audit
                       WHERE scope_json=? AND node_id=? AND action='AUDIBLE_MUTE_SET'
                       ORDER BY audit_seq""",
                    (scope_json, node_id),
                ).fetchall()
                for row in history:
                    details = json.loads(row["details_json"])
                    if details.get("mute_id") != mute_id:
                        continue
                    same = (
                        row["actor_id"] == authorization.principal_id
                        and row["occurred_at"] == issued
                        and details.get("grant_id") == authorization.grant_id
                        and details.get("reason_code") == reason_code
                        and details.get("muted_until") == until_text
                    )
                    if not same:
                        raise MuteConflict("audible-mute ID was replayed with conflicting content")
                    connection.execute("COMMIT")
                    return int(details["version"])
                existing = connection.execute(
                    "SELECT * FROM cp04_audible_mute WHERE scope_json=? AND node_id=?",
                    (scope_json, node_id),
                ).fetchone()
                version = int(existing["version"]) + 1 if existing else 1
                connection.execute(
                    """INSERT INTO cp04_audible_mute(
                       scope_json,node_id,mute_id,principal_id,grant_id,reason_code,
                       issued_at,muted_until,version) VALUES(?,?,?,?,?,?,?,?,?)
                       ON CONFLICT(scope_json,node_id) DO UPDATE SET
                       mute_id=excluded.mute_id,principal_id=excluded.principal_id,
                       grant_id=excluded.grant_id,reason_code=excluded.reason_code,
                       issued_at=excluded.issued_at,muted_until=excluded.muted_until,
                       version=excluded.version""",
                    (scope_json, node_id, mute_id, authorization.principal_id,
                     authorization.grant_id, reason_code, issued, until_text, version),
                )
                self._put_audit(
                    connection, scope_json=scope_json, node_id=node_id,
                    actor_id=authorization.principal_id, action="AUDIBLE_MUTE_SET",
                    occurred_at=issued,
                    details={"mute_id": mute_id, "grant_id": authorization.grant_id,
                             "muted_until": until_text, "reason_code": reason_code,
                             "version": version, "lifecycle_changed": False,
                             "resolution_effect": False, "notification_suppression": False},
                )
                connection.execute("COMMIT")
                return version
            except BaseException:
                if connection.in_transaction:
                    connection.execute("ROLLBACK")
                raise
        finally:
            connection.close()

    def evaluate(
        self,
        node_id: str,
        *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
        now: str,
        health_snapshot: HealthSnapshot | None,
        incidents: Sequence[IncidentSnapshot],
        required_health_policy: RequiredHealthPolicy | None = None,
        notifications: Sequence[NotificationView] = (),
        receipts: Sequence[ReceiptRecord] = (),
        confirmations: Sequence[DeliveryConfirmationRecord] = (),
        attempts: Sequence[Mapping[str, Any]] | None = None,
        capture_descriptors: Sequence[CaptureDescriptorFixture] = (),
        upload_attempts: Sequence[UploadAttemptEvidenceFixture] = (),
        p6_receipts: Sequence[P6ReceiptFixture] = (),
        lifecycle_available: bool = False,
        outbox_available: bool = False,
    ) -> IndicatorIntent:
        identity = _validated_scope(trusted_scope, caller_scope_claims)
        _required_identifier(node_id, "node_id")
        if node_id != identity.device_id:
            raise ScopeRefused("per-node indicator is unavailable in this scope")
        connection = self._connect()
        try:
            now_dt = self._advance_clock(connection, now)
            now_text = _format_utc(now_dt)
            scope_json = _scope_text(identity)
            if type(lifecycle_available) is not bool or type(outbox_available) is not bool:
                raise EvidenceRefused("worker availability flags must be explicit booleans")
            source_valid = False
            if not lifecycle_available:
                base_state, incident_ids, severity_labels, reason = (
                    "RED_UNAVAILABLE", (), (), "LIFECYCLE_CONTEXT_UNAVAILABLE"
                )
            else:
                base_state, incident_ids, severity_labels, reason, source_valid = _inspect_incidents(
                    incidents, identity=identity, now=now_dt,
                )
            health_ok, health_reason = _is_healthy_snapshot(
                health_snapshot, policy=required_health_policy,
                node_id=node_id, identity=identity, now=now_dt,
            )
            if base_state is None:
                if not health_ok:
                    base_state, reason = "RED_UNAVAILABLE", health_reason
                else:
                    base_state, reason = "GREEN_HEALTHY", "HEALTH_COMPLETE_FRESH_SYNTHETIC"
            if not outbox_available and base_state != "RED_CRITICAL":
                base_state, reason = "RED_UNAVAILABLE", "CP03_OUTBOX_CONTEXT_UNAVAILABLE"
            p6_candidates, p6_corrupt = _inspect_p6_receipt_fixtures(
                capture_descriptors, upload_attempts, p6_receipts,
                identity=identity, node_id=node_id, now=now_dt,
            )
            cp03_rows_supplied = bool(notifications or receipts or confirmations or attempts)
            if outbox_available and lifecycle_available and source_valid:
                outbox_corrupt = _inspect_cp03_confirmation_context(
                    notifications, receipts, confirmations, attempts,
                    incidents=incidents, identity=identity, now=now_dt,
                )
            else:
                outbox_corrupt = cp03_rows_supplied
            if outbox_corrupt and base_state not in {"RED_CRITICAL", "RED_UNAVAILABLE"}:
                base_state, reason = "RED_UNAVAILABLE", "CP03_CONFIRMATION_CONTEXT_INCOMPATIBLE"
            if p6_corrupt and base_state not in {"RED_CRITICAL", "RED_UNAVAILABLE"}:
                base_state, reason = "RED_UNAVAILABLE", "P4_RECEIPT_FIXTURE_CONTEXT_INCOMPATIBLE"
            connection.execute("BEGIN IMMEDIATE")
            try:
                existing = connection.execute(
                    "SELECT * FROM cp04_indicator_projection WHERE scope_json=? AND node_id=?",
                    (scope_json, node_id),
                ).fetchone()
                active_latches, latch_integrity_fault = self._refresh_critical_latches(
                    connection, scope_json=scope_json, node_id=node_id,
                    incidents=incidents, lifecycle_available=lifecycle_available,
                    source_valid=source_valid, now=now_text,
                )
                if active_latches:
                    incident_ids = tuple(sorted(set(incident_ids).union(
                        incident_id for incident_id, _episode_id in active_latches
                    )))
                    severity_labels = tuple(sorted(set(severity_labels).union({"S2"})))
                    if not (base_state == "RED_CRITICAL" and reason == "ACTIVE_CP02_S2"):
                        reason = "RETAINED_CP02_CRITICAL_FAULT"
                    base_state = "RED_CRITICAL"
                elif latch_integrity_fault and base_state not in {"RED_CRITICAL", "RED_UNAVAILABLE"}:
                    base_state, reason = "RED_UNAVAILABLE", "CRITICAL_LATCH_INTEGRITY_INVALID"
                current_notice: dict[str, str] | None = None
                if existing is not None and existing["notice_token"] is not None:
                    current_notice = {
                        "notice_token": existing["notice_token"],
                        "observed_at": existing["notice_started_at"],
                        "expires_at": existing["notice_until"],
                    }
                p6_persistence_conflict = False
                for candidate in p6_candidates:
                    prior = connection.execute(
                        """SELECT notice_token,bytes_sha256,fixture_sha256,observed_at,expires_at
                           FROM cp04_notice_receipt
                           WHERE scope_json=? AND node_id=? AND capture_id=? AND receipt_id=?""",
                        (scope_json, node_id, candidate["capture_id"], candidate["receipt_id"]),
                    ).fetchone()
                    if prior is not None:
                        same = (
                            prior["notice_token"] == candidate["notice_token"]
                            and prior["bytes_sha256"] == candidate["bytes_sha256"]
                            and prior["fixture_sha256"] == candidate["fixture_sha256"]
                            and prior["observed_at"] == candidate["observed_at"]
                            and prior["expires_at"] == candidate["expires_at"]
                        )
                        if not same:
                            p6_persistence_conflict = True
                            continue
                        # Exact durable replay is idempotent. A receipt previously
                        # consumed or suppressed by a red state cannot re-arm yellow.
                        continue
                    cursor = connection.execute(
                        """INSERT OR IGNORE INTO cp04_notice_receipt(
                           scope_json,node_id,notice_token,capture_id,receipt_id,bytes_sha256,
                           fixture_sha256,observed_at,expires_at
                           ) VALUES(?,?,?,?,?,?,?,?,?)""",
                        (scope_json, node_id, candidate["notice_token"], candidate["capture_id"],
                         candidate["receipt_id"], candidate["bytes_sha256"], candidate["fixture_sha256"],
                         candidate["observed_at"], candidate["expires_at"]),
                    )
                    if cursor.rowcount != 1:
                        p6_persistence_conflict = True
                        continue
                    if current_notice is None or candidate["observed_at"] >= current_notice["observed_at"]:
                        current_notice = {
                            "notice_token": candidate["notice_token"],
                            "observed_at": candidate["observed_at"],
                            "expires_at": candidate["expires_at"],
                        }
                if p6_persistence_conflict and base_state != "RED_CRITICAL":
                    base_state, reason = "RED_UNAVAILABLE", "P4_RECEIPT_FIXTURE_REPLAY_CONFLICT"
                notice_active = False
                if base_state not in {"RED_CRITICAL", "RED_UNAVAILABLE"} and current_notice is not None:
                    started = _parse_utc(current_notice["observed_at"], "stored notice start")
                    expires = _parse_utc(current_notice["expires_at"], "stored notice expiry")
                    if expires - started != timedelta(seconds=YELLOW_DURATION_SECONDS):
                        raise StoreSchemaError("stored synthetic notice duration differs from the fixed two-second proposal")
                    notice_active = started <= now_dt < expires
                    if notice_active:
                        base_state, reason = "YELLOW_NOTICE", "P6_SYNTHETIC_RECEIPT_FIXTURE"
                    else:
                        reason = "SYNTHETIC_NOTICE_EXPIRED"
                elif base_state in {"RED_CRITICAL", "RED_UNAVAILABLE"}:
                    # P4's proposed fault path clears yellow; seen receipts remain durable,
                    # so a replay cannot re-arm a notice when the red condition clears.
                    current_notice = None
                mute_active, _mute_id = self._current_mute(
                    connection, scope_json=scope_json, node_id=node_id, now=now_dt,
                )
                indicator_state, audible_intent = self._apply_audible_mute(base_state, mute_active)
                version = int(existing["version"]) + 1 if existing else 1
                health_id = health_snapshot.snapshot_id if type(health_snapshot) is HealthSnapshot else None
                policy_id = (required_health_policy.policy_id
                             if type(required_health_policy) is RequiredHealthPolicy else None)
                policy_sha256 = (required_health_policy.fingerprint_sha256
                                 if type(required_health_policy) is RequiredHealthPolicy else None)
                health_fresh_until = (
                    health_snapshot.fresh_until
                    if health_ok and type(health_snapshot) is HealthSnapshot else None
                )
                notice_token = current_notice["notice_token"] if current_notice else None
                notice_started = current_notice["observed_at"] if current_notice else None
                notice_until = current_notice["expires_at"] if current_notice else None
                connection.execute(
                    """INSERT INTO cp04_indicator_projection(
                       scope_json,node_id,indicator_state,reason_code,evaluated_at,
                       incident_ids_json,severity_labels_json,health_snapshot_id,
                       health_policy_id,health_policy_sha256,health_fresh_until,
                       notice_token,notice_started_at,notice_until,version)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                       ON CONFLICT(scope_json,node_id) DO UPDATE SET
                       indicator_state=excluded.indicator_state,reason_code=excluded.reason_code,
                       evaluated_at=excluded.evaluated_at,incident_ids_json=excluded.incident_ids_json,
                       severity_labels_json=excluded.severity_labels_json,
                       health_snapshot_id=excluded.health_snapshot_id,
                       health_policy_id=excluded.health_policy_id,
                       health_policy_sha256=excluded.health_policy_sha256,
                       health_fresh_until=excluded.health_fresh_until,
                       notice_token=excluded.notice_token,
                       notice_started_at=excluded.notice_started_at,notice_until=excluded.notice_until,
                       version=excluded.version""",
                    (scope_json, node_id, indicator_state, reason or "NO_REASON", now_text,
                     _canonical_bytes(list(incident_ids)).decode("utf-8"),
                     _canonical_bytes(list(severity_labels)).decode("utf-8"), health_id,
                     policy_id, policy_sha256, health_fresh_until,
                     notice_token, notice_started, notice_until, version),
                )
                self._put_audit(
                    connection, scope_json=scope_json, node_id=node_id,
                    actor_id="system-fixture-worker", action="INDICATOR_INTENT_RECORDED",
                    occurred_at=now_text,
                    details={"indicator_state": indicator_state,
                             "reason_code": reason or "NO_REASON",
                             "health_snapshot_id": health_id,
                             "health_policy_id": policy_id,
                             "health_policy_sha256": policy_sha256,
                             "health_fresh_until": health_fresh_until,
                             "critical_latch_count": len(active_latches),
                             "notice_token": notice_token,
                             "notice_started_at": notice_started,
                             "notice_until": notice_until,
                             "audible_intent": audible_intent,
                             "mute_active": mute_active,
                             "hardware_output_enabled": False,
                             "dispatch_permitted": False},
                )
                connection.execute("COMMIT")
            except BaseException:
                if connection.in_transaction:
                    connection.execute("ROLLBACK")
                raise
            return IndicatorIntent(
                node_id=node_id,
                scope_sha256=_sha256(scope_json.encode("utf-8")),
                indicator_state=indicator_state,
                audible_intent=audible_intent,
                reason_code=reason or "NO_REASON",
                evaluated_at=now_text,
                notice_started_at=notice_started,
                notice_until=notice_until,
                notice_token=notice_token,
                mute_active=mute_active,
                incident_ids=incident_ids,
                severity_labels=severity_labels,
            )
        finally:
            connection.close()

    def evaluate_from_candidates(
        self,
        node_id: str,
        *,
        cp02_store: IncidentStore,
        cp03_outbox: NotificationOutbox,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
        now: str,
        health_snapshot: HealthSnapshot | None,
        required_health_policy: RequiredHealthPolicy | None,
        capture_descriptors: Sequence[CaptureDescriptorFixture] = (),
        upload_attempts: Sequence[UploadAttemptEvidenceFixture] = (),
        p6_receipts: Sequence[P6ReceiptFixture] = (),
    ) -> IndicatorIntent:
        """Read the actual scoped CP02/CP03 candidates, then evaluate inert intent.

        This remains local-file candidate composition: it adds no cross-database
        transaction, production service graph, recipient authority, or dispatch.
        A failed candidate read becomes unavailable rather than an empty/healthy
        substitute.
        """
        incidents: tuple[IncidentSnapshot, ...] = ()
        lifecycle_available = False
        if type(cp02_store) is IncidentStore:
            try:
                lifecycle_counts = cp02_store.counts(
                    trusted_scope=trusted_scope, caller_scope_claims=caller_scope_claims,
                )
                incident_count = lifecycle_counts.get("incidents") if isinstance(lifecycle_counts, Mapping) else None
                # CP02's current incident list API is not paged. Use its scoped
                # aggregate to avoid materializing a ceiling-sized result, then
                # reject count/read drift instead of calling it a complete snapshot.
                if type(incident_count) is int and 0 <= incident_count < MAX_READ_LIMIT:
                    incidents = cp02_store.incidents(
                        trusted_scope=trusted_scope, caller_scope_claims=caller_scope_claims,
                    )
                    lifecycle_available = (
                        len(incidents) == incident_count and len(incidents) < MAX_READ_LIMIT
                    )
            except Exception:
                incidents = ()

        notifications: tuple[NotificationView, ...] = ()
        receipts: tuple[ReceiptRecord, ...] = ()
        confirmations: tuple[DeliveryConfirmationRecord, ...] = ()
        attempts: tuple[Mapping[str, Any], ...] = ()
        outbox_available = False
        if type(cp03_outbox) is NotificationOutbox:
            try:
                outbox_counts = cp03_outbox.counts(
                    trusted_scope=trusted_scope, caller_scope_claims=caller_scope_claims,
                )
                count_keys = ("notifications", "receipts", "confirmations", "attempts")
                expected_counts = tuple(
                    outbox_counts.get(key) if isinstance(outbox_counts, Mapping) else None
                    for key in count_keys
                )
                # CP03 notification/receipt list reads are SQL-limited; its
                # confirmation/attempt-history APIs are currently unpaged.
                # Scoped counts keep all four candidates below the shared read
                # ceiling before materialization. Separate API reads are not a
                # cross-method transaction, so any count/read drift fails closed.
                if all(type(count) is int and 0 <= count < MAX_READ_LIMIT
                       for count in expected_counts):
                    notifications = cp03_outbox.inspect_notifications(
                        trusted_scope=trusted_scope, caller_scope_claims=caller_scope_claims,
                        limit=MAX_READ_LIMIT,
                    )
                    receipts = cp03_outbox.inspect_receipts(
                        trusted_scope=trusted_scope, caller_scope_claims=caller_scope_claims,
                        limit=MAX_READ_LIMIT,
                    )
                    confirmations = cp03_outbox.inspect_confirmations(
                        trusted_scope=trusted_scope, caller_scope_claims=caller_scope_claims,
                    )
                    attempts = cp03_outbox.attempt_history(
                        trusted_scope=trusted_scope, caller_scope_claims=caller_scope_claims,
                    )
                    outbox_available = all(
                        len(rows) == expected_count
                        for rows, expected_count in zip(
                            (notifications, receipts, confirmations, attempts), expected_counts,
                        )
                    )
            except Exception:
                notifications, receipts, confirmations, attempts = (), (), (), ()

        return self.evaluate(
            node_id, trusted_scope=trusted_scope, caller_scope_claims=caller_scope_claims,
            now=now, health_snapshot=health_snapshot, incidents=incidents,
            required_health_policy=required_health_policy,
            notifications=notifications, receipts=receipts, confirmations=confirmations,
            attempts=attempts,
            capture_descriptors=capture_descriptors, upload_attempts=upload_attempts,
            p6_receipts=p6_receipts,
            lifecycle_available=lifecycle_available, outbox_available=outbox_available,
        )

    def read_projection(
        self,
        node_id: str,
        *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
        now: str,
    ) -> IndicatorIntent | None:
        """Read at an explicit monotonic fixture time and expire stale intent safely."""
        identity = _validated_scope(trusted_scope, caller_scope_claims)
        _required_identifier(node_id, "node_id")
        if node_id != identity.device_id:
            raise ScopeRefused("per-node indicator is unavailable in this scope")
        scope_json = _scope_text(identity)
        scope_digest = _sha256(scope_json.encode("utf-8"))
        connection = self._connect()
        try:
            try:
                now_dt = self._advance_clock(connection, now)
                now_text = _format_utc(now_dt)
            except ClockRefused:
                meta = connection.execute(
                    "SELECT clock_high_water FROM cp04_meta WHERE singleton=1",
                ).fetchone()
                if meta is None:
                    raise StoreSchemaError("CP04 clock metadata is unavailable")
                latches = connection.execute(
                    """SELECT incident_id FROM cp04_critical_latch
                       WHERE scope_json=? AND node_id=? AND state='ACTIVE'
                       ORDER BY incident_id,episode_id""",
                    (scope_json, node_id),
                ).fetchall()
                critical_latched = bool(latches)
                return IndicatorIntent(
                    node_id=node_id, scope_sha256=scope_digest,
                    indicator_state="RED_CRITICAL" if critical_latched else "RED_UNAVAILABLE",
                    audible_intent=critical_latched,
                    reason_code="CLOCK_INVALID_FAIL_CLOSED",
                    evaluated_at=meta["clock_high_water"], notice_started_at=None,
                    notice_until=None, notice_token=None, mute_active=False,
                    incident_ids=tuple(sorted({row["incident_id"] for row in latches})),
                    severity_labels=("S2",) if critical_latched else (),
                )
            row = connection.execute(
                "SELECT * FROM cp04_indicator_projection WHERE scope_json=? AND node_id=?",
                (scope_json, node_id),
            ).fetchone()
            latch_rows = connection.execute(
                """SELECT incident_id,episode_id FROM cp04_critical_latch
                   WHERE scope_json=? AND node_id=? AND state='ACTIVE'
                   ORDER BY incident_id,episode_id""",
                (scope_json, node_id),
            ).fetchall()
            latch_ids = tuple(sorted({item["incident_id"] for item in latch_rows}))
            if row is None and not latch_rows:
                return None
            mute_active, _ = self._current_mute(
                connection, scope_json=scope_json, node_id=node_id, now=now_dt,
            )
            if row is None:
                return IndicatorIntent(
                    node_id=node_id, scope_sha256=scope_digest,
                    indicator_state="RED_CRITICAL",
                    audible_intent=not mute_active,
                    reason_code="RETAINED_CP02_CRITICAL_FAULT",
                    evaluated_at=now_text, notice_started_at=None,
                    notice_until=None, notice_token=None, mute_active=mute_active,
                    incident_ids=latch_ids, severity_labels=("S2",),
                )
            state = row["indicator_state"]
            reason = row["reason_code"]
            incident_ids = tuple(json.loads(row["incident_ids_json"]))
            severity_labels = tuple(json.loads(row["severity_labels_json"]))
            notice_started = row["notice_started_at"]
            notice_until = row["notice_until"]
            notice_token = row["notice_token"]
            fresh_until_text = row["health_fresh_until"]
            policy_id = row["health_policy_id"]
            policy_sha256 = row["health_policy_sha256"]
            if (policy_id is None) != (policy_sha256 is None):
                raise StoreSchemaError("stored required-health policy binding is incomplete")
            if policy_id is not None and (
                    not _IDENTIFIER.fullmatch(policy_id)
                    or not isinstance(policy_sha256, str)
                    or not _HEX64.fullmatch(policy_sha256)):
                raise StoreSchemaError("stored required-health policy binding is malformed")
            if latch_rows:
                state = "RED_CRITICAL"
                reason = "RETAINED_CP02_CRITICAL_FAULT"
                incident_ids = tuple(sorted(set(incident_ids).union(latch_ids)))
                severity_labels = tuple(sorted(set(severity_labels).union({"S2"})))
                notice_started = notice_until = notice_token = None
            elif state in {"GREEN_HEALTHY", "YELLOW_NOTICE"}:
                if policy_id is None:
                    state, reason = "RED_UNAVAILABLE", "HEALTH_POLICY_BINDING_MISSING"
                elif fresh_until_text is None:
                    state, reason = "RED_UNAVAILABLE", "HEALTH_FRESHNESS_HORIZON_MISSING"
                else:
                    fresh_until = _parse_utc(fresh_until_text, "stored health fresh_until")
                    if now_dt >= fresh_until:
                        state, reason = "RED_UNAVAILABLE", "HEALTH_CONTEXT_STALE"
            if state == "YELLOW_NOTICE":
                if notice_started is None or notice_until is None or notice_token is None:
                    state, reason = "RED_UNAVAILABLE", "NOTICE_TIMING_CONTEXT_INVALID"
                else:
                    started = _parse_utc(notice_started, "stored notice start")
                    expires = _parse_utc(notice_until, "stored notice expiry")
                    if expires - started != timedelta(seconds=YELLOW_DURATION_SECONDS):
                        raise StoreSchemaError("stored synthetic notice duration is invalid")
                    if not started <= now_dt < expires:
                        state, reason = "GREEN_HEALTHY", "SYNTHETIC_NOTICE_EXPIRED"
                        if fresh_until_text is None or now_dt >= _parse_utc(
                                fresh_until_text, "stored health fresh_until"):
                            state, reason = "RED_UNAVAILABLE", "HEALTH_CONTEXT_STALE"
            effective_state, audible = self._apply_audible_mute(state, mute_active)
            return IndicatorIntent(
                node_id=node_id, scope_sha256=scope_digest,
                indicator_state=effective_state, audible_intent=audible,
                reason_code=reason, evaluated_at=now_text,
                notice_started_at=notice_started, notice_until=notice_until,
                notice_token=notice_token, mute_active=mute_active,
                incident_ids=incident_ids, severity_labels=severity_labels,
            )
        finally:
            connection.close()

    def audit_history(
        self,
        *, trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
        node_id: str | None = None,
    ) -> tuple[Mapping[str, Any], ...]:
        identity = _validated_scope(trusted_scope, caller_scope_claims)
        scope_json = _scope_text(identity)
        query = "SELECT * FROM cp04_audit WHERE scope_json=?"
        values: list[Any] = [scope_json]
        if node_id is not None:
            if node_id != identity.device_id:
                raise ScopeRefused("per-node audit is unavailable in this scope")
            query += " AND node_id=?"
            values.append(node_id)
        query += " ORDER BY audit_seq"
        connection = self._connect()
        try:
            records = []
            for row in connection.execute(query, values).fetchall():
                payload = json.loads(row["details_json"])
                if (_canonical_bytes(payload).decode("utf-8") != row["details_json"]
                        or _sha256(row["details_json"].encode("utf-8")) != row["details_sha256"]):
                    raise StoreSchemaError("CP04 scoped audit digest does not match")
                records.append({
                    "audit_id": row["audit_id"], "node_id": row["node_id"],
                    "actor_id": row["actor_id"], "action": row["action"],
                    "occurred_at": row["occurred_at"], "details": payload,
                })
            return tuple(records)
        finally:
            connection.close()


def validate_p2_ack_request(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Validate the exact proposed ACK body; this is not a route or API handler."""
    if not isinstance(payload, Mapping) or set(payload) != {"note"}:
        raise P2ProjectionRefused("P2 ACK request requires exactly the nullable note field")
    note = payload["note"]
    if note is not None and (not isinstance(note, str) or len(note) > 200):
        raise P2ProjectionRefused("P2 ACK note must be null or at most 200 characters")
    return {"note": note}


def validate_p2_resolve_request(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Validate proposed explicit resolution fields without resolving CP02 state."""
    if not isinstance(payload, Mapping) or set(payload) != {"resolution_code", "note"}:
        raise P2ProjectionRefused("P2 resolve request requires resolution_code and note")
    code, note = payload["resolution_code"], payload["note"]
    if not isinstance(code, str) or code not in P2_RESOLUTION_CODES:
        raise P2ProjectionRefused("P2 resolution code is outside the pinned proposal enum")
    if note is not None and (not isinstance(note, str) or len(note) > 200):
        raise P2ProjectionRefused("P2 resolve note must be null or at most 200 characters")
    return {"resolution_code": code, "note": note}


def validate_p2_preferences_request(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Validate the proposed full-replacement preferences body; no persistence occurs."""
    if not isinstance(payload, Mapping) or set(payload) != {"preferences"}:
        raise P2ProjectionRefused("P2 preferences require exactly one preferences array")
    preferences = payload["preferences"]
    if not isinstance(preferences, list) or not 1 <= len(preferences) <= 3:
        raise P2ProjectionRefused("P2 preferences must contain one to three channel entries")
    seen: set[str] = set()
    normalized: list[dict[str, Any]] = []
    for item in preferences:
        if not isinstance(item, Mapping) or set(item) != {"channel", "enabled", "minimum_severity"}:
            raise P2ProjectionRefused("P2 preference entry has an unknown or missing field")
        channel = item["channel"]
        minimum_severity = item["minimum_severity"]
        if (not isinstance(channel, str) or channel not in P2_PREFERENCE_CHANNELS
                or channel in seen):
            raise P2ProjectionRefused("P2 preference channels must be unique proposed values")
        if (type(item["enabled"]) is not bool or not isinstance(minimum_severity, str)
                or minimum_severity not in P2_ALERT_SEVERITIES):
            raise P2ProjectionRefused("P2 preference enablement or minimum severity is invalid")
        seen.add(channel)
        normalized.append({
            "channel": channel, "enabled": item["enabled"],
            "minimum_severity": minimum_severity,
        })
    return {"preferences": normalized}


_CP02_SEVERITY_TO_P2 = CP02_TO_P2_SEVERITY_CANDIDATE
_CP02_FAULT_CATEGORY = MappingProxyType({
    "LOW_TANK": "IRRIGATION",
    "NO_FLOW": "IRRIGATION",
    "WINDOW_STATE_UNAVAILABLE": "VENTILATION",
    "DEVICE_LIVENESS_UNAVAILABLE": "DEVICE",
    "SENSOR_EVIDENCE_INVALID": "DEVICE",
    "SENSOR_EVIDENCE_STALE": "DEVICE",
    "CAMERA_CAPTURE_UNAVAILABLE": "DEVICE",
    "MODEL_INFERENCE_UNAVAILABLE": "DEVICE",
    "MODEL_INFERENCE_FAILED": "DEVICE",
    "OPTIONAL_COMPONENT_DEGRADED": "SYSTEM",
    "SYNTHETIC_DISEASE_INFERENCE_FINDING": "DISEASE",
})


def validate_p2_alert_item(item: Mapping[str, Any]) -> dict[str, Any]:
    """Validate the pinned P2 proposed alert-item shape (no JSON-schema dependency)."""
    if not isinstance(item, Mapping) or set(item) != P2_ALERT_FIELDS:
        raise P2ProjectionRefused("P2 alert item has missing or additional fields")
    if not isinstance(item["alert_id"], str) or not _P2_ALERT_ID.fullmatch(item["alert_id"]):
        raise P2ProjectionRefused("P2 alert_id does not match the pinned proposal pattern")
    if (not isinstance(item["severity"], str) or item["severity"] not in P2_ALERT_SEVERITIES
            or not isinstance(item["status"], str) or item["status"] not in P2_ALERT_STATUSES):
        raise P2ProjectionRefused("P2 severity or status is outside the pinned enum")
    if not isinstance(item["category"], str) or item["category"] not in P2_ALERT_CATEGORIES:
        raise P2ProjectionRefused("P2 category is outside the pinned enum")
    title = item["title"]
    if not isinstance(title, Mapping) or set(title) != {"en", "ar"} or any(
        not isinstance(value, str) or not 1 <= len(value) <= 400 for value in title.values()
    ):
        raise P2ProjectionRefused("P2 title requires bounded English and Arabic text")
    detail = item["detail"]
    if (not isinstance(detail, Mapping) or set(detail) != {"state", "reason_code"}
            or not isinstance(detail["state"], str)
            or detail["state"] not in {"KNOWN", "UNKNOWN", "UNAVAILABLE", "NOT_APPLICABLE"}):
        raise P2ProjectionRefused("P2 detail state/reason object is malformed")
    if detail["state"] == "KNOWN":
        if detail["reason_code"] is not None:
            raise P2ProjectionRefused("P2 KNOWN detail requires a null reason code")
        detail_text = item["detail_text"]
        if not isinstance(detail_text, Mapping) or set(detail_text) != {"en", "ar"} or any(
            not isinstance(value, str) or not 1 <= len(value) <= 400 for value in detail_text.values()
        ):
            raise P2ProjectionRefused("P2 KNOWN detail requires bilingual detail_text")
    else:
        if (not isinstance(detail["reason_code"], str) or detail["reason_code"] not in {
                "NOT_PROVIDED_BY_SOURCE", "SOURCE_UNAVAILABLE", "NOT_YET_EVALUATED",
                "OUT_OF_SCOPE", "CONTRACT_NOT_APPROVED", "UNRECOGNIZED_VALUE", "AWAITING_EVIDENCE",
            } or item["detail_text"] is not None):
            raise P2ProjectionRefused("P2 unknown/unavailable detail requires a reason and null text")
    for field in ("created_at_utc", "updated_at_utc"):
        _parse_utc(item[field], f"P2 {field}")
    for field in ("acknowledged_at_utc", "resolved_at_utc"):
        if item[field] is not None:
            _parse_utc(item[field], f"P2 {field}")
    if not isinstance(item["farm_id"], str) or not _P2_FARM_ID.fullmatch(item["farm_id"]):
        raise P2ProjectionRefused("P2 farm_id is malformed")
    if not isinstance(item["unit_id"], str) or not _P2_UNIT_ID.fullmatch(item["unit_id"]):
        raise P2ProjectionRefused("P2 unit_id is malformed")
    if item["crop_session_id"] is not None and (
        not isinstance(item["crop_session_id"], str)
        or not _P2_CROP_SESSION_ID.fullmatch(item["crop_session_id"])
    ):
        raise P2ProjectionRefused("P2 crop_session_id is malformed")
    if item["window_id"] is not None and (
        not isinstance(item["window_id"], str) or item["window_id"] not in {"a", "b"}
    ):
        raise P2ProjectionRefused("P2 window_id is malformed")
    if item["resolution_code"] is not None and (
        not isinstance(item["resolution_code"], str)
        or item["resolution_code"] not in P2_RESOLUTION_CODES
    ):
        raise P2ProjectionRefused("P2 resolution code is outside the pinned proposal enum")
    status = item["status"]
    if status == "OPEN" and any(item[key] is not None for key in (
        "acknowledged_at_utc", "resolved_at_utc", "resolution_code",
    )):
        raise P2ProjectionRefused("P2 OPEN status cannot carry ACK or resolution fields")
    if status == "ACKNOWLEDGED" and (
        item["acknowledged_at_utc"] is None or item["resolved_at_utc"] is not None
        or item["resolution_code"] is not None
    ):
        raise P2ProjectionRefused("P2 ACKNOWLEDGED requires its timestamp and is not resolution")
    if status == "RESOLVED" and (
        item["acknowledged_at_utc"] is None or item["resolved_at_utc"] is None
        or item["resolution_code"] is None
    ):
        raise P2ProjectionRefused("P2 RESOLVED requires ACK time, resolution time, and resolution code")
    return dict(item)


def project_cp02_alert_to_p2(
    source_store: Any,
    incident_id: str,
    episode_id: str,
    *,
    trusted_scope: TrustedScopeContext,
    caller_scope_claims: Mapping[str, Any],
    binding: P2ScopeBinding,
    now: str,
) -> dict[str, Any]:
    """Read one scoped CP02 snapshot/interaction history and map it to proposed P2 DTO.

    Unknown and foreign targets use the same refusal. RESOLVED is deliberately
    blocked: CP02 synthetic recovery has no accepted P2 resolution-code mapping,
    and the proposed P2 schema additionally requires an ACK timestamp on RESOLVED.
    """
    identity = _validated_scope(trusted_scope, caller_scope_claims)
    if type(binding) is not P2ScopeBinding or binding.scope_identity != identity:
        raise P2ProjectionRefused("P2 DTO binding is unavailable in this scope")
    if type(source_store) is not IncidentStore:
        raise P2ProjectionRefused("P2 projection requires the concrete scoped CP02 consumer store")
    timestamp = _format_utc(_parse_utc(now, "P2 projection now"))
    try:
        snapshot = source_store.get_incident(
            incident_id, episode_id, trusted_scope=trusted_scope,
            caller_scope_claims=caller_scope_claims,
        )
        if type(snapshot) is not IncidentSnapshot:
            raise P2ProjectionRefused("alert is unavailable")
        interactions = source_store.interaction_history(
            incident_id, episode_id, trusted_scope=trusted_scope,
            caller_scope_claims=caller_scope_claims,
        )
    except P2ProjectionRefused:
        raise
    except Exception as exc:
        raise P2ProjectionRefused("alert is unavailable") from exc
    if (not isinstance(snapshot.scope, Mapping)
            or dict(snapshot.scope) != _scope_payload(identity)
            or snapshot.production_approved is not False
            or snapshot.authority_class != "SYNTHETIC_FIXTURE_ONLY"
            or snapshot.incident_id != incident_id or snapshot.episode_id != episode_id):
        raise P2ProjectionRefused("alert is unavailable")
    if snapshot.status == "RESOLVED":
        raise P2ProjectionRefused(
            "P2 RESOLVED projection is blocked: CP02 does not supply an approved P2 resolution_code mapping"
        )
    if snapshot.status != "ACTIVE":
        raise P2ProjectionRefused("alert is unavailable")
    if snapshot.severity not in _CP02_SEVERITY_TO_P2:
        raise P2ProjectionRefused("CP02 severity has no pinned synthetic P2 mapping")
    if snapshot.fault_code not in _CP02_FAULT_CATEGORY:
        raise P2ProjectionRefused("CP02 fault category has no pinned synthetic P2 mapping")
    opened_at = _parse_utc(snapshot.opened_simulation_at, "CP02 opened time")
    latest_at = _parse_utc(snapshot.latest_evidence_simulation_at, "CP02 latest evidence time")
    now_dt = _parse_utc(timestamp, "P2 projection now")
    if opened_at > now_dt or latest_at > now_dt or latest_at < opened_at:
        raise P2ProjectionRefused("CP02 timestamps are future or internally inconsistent")
    acknowledgement_times: list[datetime] = []
    for record in interactions:
        if not isinstance(record, Mapping):
            raise P2ProjectionRefused("CP02 interaction history is incompatible")
        if record.get("action") != "acknowledge":
            # read/mute history remains separate from ACK and resolution.
            continue
        if record.get("incident_id") != incident_id or record.get("episode_id") != episode_id:
            raise P2ProjectionRefused("CP02 interaction history is not bound to this exact incident")
        if (record.get("authorization_status") != "SYNTHETIC_FIXTURE_MATCH_ONLY"
                or record.get("lifecycle_changed") != 0
                or record.get("resolution_effect") != 0
                or record.get("decision") != "INTERACTION_RECORDED"):
            raise P2ProjectionRefused("CP02 ACK history is not a scoped non-lifecycle interaction")
        payload = record.get("payload")
        actor = payload.get("actor_fixture") if isinstance(payload, Mapping) else None
        if (not isinstance(payload, Mapping)
                or payload.get("action") != "acknowledge"
                or payload.get("target") != {"incident_id": incident_id, "episode_id": episode_id}
                or payload.get("resolution_effect") is not False
                or payload.get("lifecycle_changed") is not False
                or not isinstance(actor, Mapping)
                or actor.get("production_authority") is not False):
            raise P2ProjectionRefused("CP02 ACK history cannot carry a resolution or production-authority effect")
        action_time = _parse_utc(record.get("action_at"), "CP02 acknowledge action time")
        if action_time > now_dt or action_time < opened_at:
            raise P2ProjectionRefused("CP02 acknowledge time is outside the injected episode interval")
        acknowledgement_times.append(action_time)
    acknowledged = min(acknowledgement_times) if acknowledgement_times else None
    status = "ACKNOWLEDGED" if acknowledged is not None else "OPEN"
    updated = max([latest_at] + ([acknowledged] if acknowledged is not None else []))
    fault = snapshot.fault_code
    alert_identity = "alt-" + _sha256(_canonical_bytes([
        _scope_payload(identity), incident_id, episode_id,
    ]))[:24]
    item = {
        "alert_id": alert_identity,
        "severity": _CP02_SEVERITY_TO_P2[snapshot.severity],
        "status": status,
        "category": _CP02_FAULT_CATEGORY[fault],
        "title": {
            "en": f"Synthetic alert: {fault}",
            "ar": f"تنبيه تجريبي: {fault}",
        },
        "detail": {"state": "KNOWN", "reason_code": None},
        "detail_text": {
            "en": "Bounded CP02 synthetic lifecycle evidence; not a physical-state or delivery claim.",
            "ar": "دليل دورة حياة تجريبي محدود من CP02؛ لا يثبت حالة فعلية أو التسليم.",
        },
        "created_at_utc": _format_utc(opened_at),
        "updated_at_utc": _format_utc(updated),
        "acknowledged_at_utc": _format_utc(acknowledged) if acknowledged else None,
        "resolved_at_utc": None,
        "farm_id": binding.farm_id,
        "unit_id": binding.unit_id,
        "crop_session_id": binding.crop_session_id,
        "window_id": binding.window_id,
        "resolution_code": None,
    }
    return validate_p2_alert_item(item)


def project_cp03_notification_state(
    view: NotificationView,
    *,
    expected_scope_sha256: str,
    receipts: Sequence[ReceiptRecord] = (),
    confirmations: Sequence[DeliveryConfirmationRecord] = (),
) -> NotificationDeliveryProjection:
    """Map a scope-checked CP03 read without conflating transport and alert state.

    A DELIVERED source row becomes CONFIRMED only after its unique eligible
    confirmation and exact accepted provider receipt both revalidate under RFC
    8785 and match the independently supplied scope digest. This helper is a
    candidate DTO projection, not an auth boundary or real-device claim.
    """
    if (type(view) is not NotificationView
            or not isinstance(view.notification_id, str)
            or _CP03_IDENTIFIER.fullmatch(view.notification_id) is None
            or not isinstance(view.state, str)
            or view.state not in CP03_TO_CANDIDATE_NOTIFICATION_STATES
            or not isinstance(view.channel, str) or view.channel not in _CP03_CHANNELS
            or not isinstance(expected_scope_sha256, str)
            or _HEX64.fullmatch(expected_scope_sha256) is None
            or not isinstance(receipts, (tuple, list))
            or not isinstance(confirmations, (tuple, list))
            or any(type(item) is not ReceiptRecord for item in receipts)
            or any(type(item) is not DeliveryConfirmationRecord for item in confirmations)):
        raise EvidenceRefused("CP03 notification projection context is unavailable")
    related_receipts = [item for item in receipts if type(item) is ReceiptRecord
                        and item.notification_id == view.notification_id]
    related_confirmations = [item for item in confirmations
                             if type(item) is DeliveryConfirmationRecord
                             and item.notification_id == view.notification_id]
    for receipt in related_receipts:
        if (not _cp03_receipt_integrity(receipt)
                or receipt.scope_sha256 != expected_scope_sha256):
            return NotificationDeliveryProjection(
                view.notification_id, "UNKNOWN", view.state, None, False,
            )
    for confirmation in related_confirmations:
        if (not _cp03_confirmation_integrity(confirmation)
                or confirmation.scope_sha256 != expected_scope_sha256):
            return NotificationDeliveryProjection(
                view.notification_id, "UNKNOWN", view.state, None, False,
            )
    try:
        latest_receipt = max(
            related_receipts,
            key=lambda item: (_parse_utc(item.reported_at, "CP03 receipt reported_at"), item.receipt_id),
            default=None,
        )
    except (EvidenceRefused, TypeError, ValueError):
        return NotificationDeliveryProjection(
            view.notification_id, "UNKNOWN", view.state, None, False,
        )
    outcome = latest_receipt.outcome if latest_receipt is not None else None
    projected = "UNKNOWN"
    confirmed = False
    confirmation_id: str | None = None
    confirmation_sha256: str | None = None
    if view.state == "PENDING":
        if latest_receipt is None and view.last_outcome is None and not related_confirmations:
            projected = "QUEUED"
    elif view.state == "RETRY_WAIT":
        if (latest_receipt is not None and latest_receipt.outcome == "retryable_failure"
                and view.last_outcome == latest_receipt.outcome and not related_confirmations):
            projected = "QUEUED"
    elif view.state == "LEASED":
        if (not related_confirmations and (
                (latest_receipt is None and view.last_outcome is None)
                or (latest_receipt is not None
                    and latest_receipt.outcome == "retryable_failure"
                    and view.last_outcome == latest_receipt.outcome)
        )):
            projected = "QUEUED"
    elif view.state == "PROVIDER_ACCEPTED":
        if (view.last_outcome == "accepted" and latest_receipt is not None
                and latest_receipt.outcome == "accepted" and not related_confirmations):
            projected = "PROVIDER_ACCEPTED"
    elif view.state == "DELIVERED":
        if len(related_confirmations) == 1:
            confirmation = related_confirmations[0]
            matching = [item for item in related_receipts
                        if item.receipt_id == confirmation.prior_receipt_id]
            if (len(matching) == 1 and len(related_confirmations) == 1):
                receipt = matching[0]
                try:
                    observed = _parse_utc(confirmation.observed_at, "CP03 confirmation observed_at")
                    reported = _parse_utc(receipt.reported_at, "CP03 receipt reported_at")
                except EvidenceRefused:
                    observed = reported = None
                if (observed is not None and reported is not None and reported <= observed
                        and receipt.outcome == "accepted"
                        and latest_receipt is not None
                        and latest_receipt.receipt_id == receipt.receipt_id
                        and receipt.receipt_sha256 == confirmation.prior_receipt_sha256
                        and confirmation.notification_id == view.notification_id
                        and confirmation.attempt_id == receipt.attempt_id
                        and confirmation.destination_ref == receipt.destination_ref
                        and confirmation.channel == view.channel
                        and confirmation.prior_provider_state == "PROVIDER_ACCEPTED"
                        and view.last_outcome == "accepted"
                        and receipt.delivery_confirmed is False):
                    projected, confirmed = "CONFIRMED", True
                    confirmation_id = confirmation.evidence_id
                    confirmation_sha256 = confirmation.evidence_sha256
    elif view.state == "FAILED":
        if (latest_receipt is not None
                and latest_receipt.outcome in {"retryable_failure", "permanent_failure"}
                and view.last_outcome == latest_receipt.outcome
                and not related_confirmations):
            projected = "FAILED"
    elif view.state == "UNKNOWN":
        projected = "UNKNOWN"
    elif view.state == "SUPPRESSED":
        if not related_receipts and not related_confirmations and view.last_outcome is None:
            projected = "SUPPRESSED"
    return NotificationDeliveryProjection(
        notification_id=view.notification_id, state=projected,
        source_outbox_state=view.state, provider_outcome=outcome,
        delivery_confirmed=confirmed, confirmation_id=confirmation_id,
        confirmation_sha256=confirmation_sha256,
    )


def read_recipient_notification_projections(
    outbox: NotificationOutbox,
    recipient_context: SyntheticRecipientContext,
    *,
    trusted_scope: TrustedScopeContext,
    caller_scope_claims: Mapping[str, Any],
) -> tuple[NotificationDeliveryProjection, ...]:
    """Read only CP03-authorized recipient rows; all refusal classes are non-disclosing."""
    if type(outbox) is not NotificationOutbox or type(recipient_context) is not SyntheticRecipientContext:
        raise RecipientReadUnavailable("notification read is unavailable in this scope")
    identity = _validated_scope(trusted_scope, caller_scope_claims)
    if recipient_context.scope_identity != identity:
        raise RecipientReadUnavailable("notification read is unavailable in this scope")
    try:
        views = outbox.read_recipient_notifications(
            recipient_context, trusted_scope=trusted_scope,
            caller_scope_claims=caller_scope_claims,
        )
        expected_scope_sha256 = _sha256(_scope_text(identity).encode("utf-8"))
        result = []
        for view in views:
            receipts = outbox.read_recipient_receipts(
                recipient_context, trusted_scope=trusted_scope,
                caller_scope_claims=caller_scope_claims,
                notification_id=view.notification_id,
            )
            confirmations = outbox.inspect_confirmations(
                trusted_scope=trusted_scope, caller_scope_claims=caller_scope_claims,
                notification_id=view.notification_id,
            ) if view.state == "DELIVERED" else ()
            result.append(project_cp03_notification_state(
                view, expected_scope_sha256=expected_scope_sha256,
                receipts=receipts, confirmations=confirmations,
            ))
        return tuple(result)
    except (OutboxError, RecipientError, CP03ScopeAuthorizationError,
            ScopeMismatch, sqlite3.Error, ValueError) as exc:
        raise RecipientReadUnavailable("notification read is unavailable in this scope") from exc


def assess_cp04_adoption() -> dict[str, Any]:
    """Report dependency-gated proposal status; never self-authorize adoption."""
    return {
        "schema_version": CP04_ADOPTION_VERSION,
        "disposition": "PROPOSED_NOT_ADOPTED",
        "production_approved": False,
        "central_integration": False,
        "physical_qualification": False,
        "live_provider_or_route": False,
        "p2_routes_invoked": False,
        "p6_receipt_contract_available": False,
        "synthetic_p6_receipt_fixture_enabled": True,
        "cp03_confirmation_is_synthetic_only": True,
        "blockers": [
            "P2 G04 DTOs remain proposed/mock-only; no production route or approved severity/resource crosswalk.",
            "P4 G04/F05 and physical configuration remain pending; pin/polarity and hardware qualification are unresolved.",
            "P6 durable capture/receipt/result contract is unavailable at the inspected pin; no receipt is inferred.",
            "P5 CP04 is a proposed bounded backup/restore candidate with no Central/G01/production approval.",
            "CP04 consumes only caller-supplied synthetic F02-C health; it adds no approved freshness threshold or production authority.",
            "G02 orchestration/worker adoption and Central storage integration remain unavailable.",
            "F05/G04 and General Central shared-contract decisions remain pending.",
            "CP05 is unauthorized; CP04 acceptance requires separate Independent Central review.",
        ],
        "synthetic_policies": {
            "indicator": CP04_POLICY_VERSION,
            "required_health": CP04_HEALTH_POLICY_VERSION,
            "cp02_severity_mapping": CP04_SEVERITY_MAP_VERSION,
            "p2_dto_binding": CP04_P2_MAPPING_VERSION,
        },
    }


__all__ = [
    "CP04_ADOPTION_VERSION", "CP04_APPLICATION_ID", "CP04_HEALTH_POLICY_VERSION",
    "CP04_P2_DTO_VERSION", "CP04_P2_MAPPING_VERSION", "CP04_POLICY_VERSION",
    "CP04_SCHEMA_VERSION", "CP04_SEVERITY_MAP_VERSION", "CP03_TO_CANDIDATE_NOTIFICATION_STATES",
    "MAX_SYNTHETIC_AUDIBLE_MUTE_SECONDS", "YELLOW_DURATION_SECONDS",
    "AudibleMuteAuthorization", "ClockRefused", "CP04Error", "EvidenceRefused",
    "HealthSnapshot", "IndicatorIntent", "IndicatorStore", "MuteConflict", "MuteRefused",
    "NotificationDeliveryProjection", "P2ScopeBinding", "P2ProjectionRefused",
    "RecipientReadUnavailable", "ScopeRefused", "StoreSchemaError",
    "assess_cp04_adoption", "project_cp02_alert_to_p2", "project_cp03_notification_state",
    "read_recipient_notification_projections", "validate_p2_ack_request",
    "validate_p2_alert_item", "validate_p2_preferences_request", "validate_p2_resolve_request",
]
