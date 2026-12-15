"""CP03 isolated, synthetic-only SQLite notification outbox candidate.

This module is deliberately not connected to a route, scheduler, production
principal registry, external provider, or CP02 database transaction. All scope,
clock, recipient, worker, and provider-result inputs are explicitly supplied.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
import re
import sqlite3
from pathlib import Path
from typing import Any, Iterator

import rfc8785

from scripts.parallel.p7_alerts_notifications.cp02_lifecycle import (
    AuditEntry,
    IncidentSnapshot,
    IncidentStore,
)
from scripts.parallel.p7_alerts_notifications.r1_seams import (
    ScopeIdentity,
    ScopeMismatch,
    TrustedScopeContext,
    compare_scope_claims,
)


OUTBOX_SCHEMA_VERSION = 2
OUTBOX_APPLICATION_ID = 0x50374333  # ASCII-ish "P7C3"; candidate-local only.
OUTBOX_POLICY_VERSION = "p7-cp03-synthetic-outbox-policy/2"
RETRY_POLICY_VERSION = "p7-cp03-synthetic-retry/1"
RECEIPT_SCHEMA_VERSION = "p7-cp03-synthetic-provider-receipt/1"
HANDOFF_SCHEMA_VERSION = "p7-cp03-transition-handoff/1"
ATTEMPT_SCHEMA_VERSION = "p7-cp03-delivery-attempt/1"
DELIVERY_CONFIRMATION_SCHEMA_VERSION = "p7-cp03-synthetic-delivery-confirmation/1"
DELIVERY_CONFIRMATION_SOURCE = "synthetic-fixture/recipient-visibility/1"
SYNTHETIC_CLOCK_SEMANTICS = (
    "All operation times are caller-supplied canonical UTC fixture instants; no wall clock is read. "
    "A provider result must be at or after its attempt claim and dispatch-authorization instants, "
    "and strictly before that attempt's lease_until fence."
)
MAX_ATTEMPTS = 4
RETRY_BACKOFF_SECONDS = (5, 10, 20)
DEFAULT_LEASE_SECONDS = 30
MAX_CLAIM_BATCH = 50
MAX_READ_LIMIT = 500
SUPPORTED_CHANNELS = frozenset({
    "synthetic_in_app", "synthetic_push", "synthetic_email", "synthetic_sms",
})
TRANSITION_ACTIONS = frozenset({
    "INCIDENT_OPENED", "NEW_EPISODE_OPENED", "SEVERITY_ESCALATED", "INCIDENT_RESOLVED",
})
TRANSITION_STATUSES = frozenset({"ACTIVE", "RESOLVED"})
TRANSITION_SEVERITIES = frozenset({"S1", "S2", "UNKNOWN", "UNAVAILABLE"})
AUTHORIZATION_PERMISSIONS = frozenset({"receive_notification", "read_notifications"})
AUTHORIZATION_ACTIONS = frozenset({
    "recipient.register", "recipient.authorize", "recipient.revoke",
    "preferences.update", "mute.update",
})
MUTE_REASON_CODES = frozenset({"FIXTURE_QUIET_PERIOD", "FIXTURE_USER_MUTE"})
PROVIDER_OUTCOMES = frozenset({
    "accepted", "retryable_failure", "permanent_failure", "unknown",
})
OPEN_NOTIFICATION_STATES = ("PENDING", "RETRY_WAIT", "LEASED")

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,159}$", re.ASCII)
_RECIPIENT_RE = re.compile(r"^recipient-fixture-[A-Za-z0-9][A-Za-z0-9._:-]{0,95}$", re.ASCII)
_PRINCIPAL_RE = re.compile(r"^principal-fixture-[A-Za-z0-9][A-Za-z0-9._:-]{0,95}$", re.ASCII)
_WORKER_RE = re.compile(r"^worker-fixture-[A-Za-z0-9][A-Za-z0-9._:-]{0,95}$", re.ASCII)
_DESTINATION_RE = re.compile(r"^synthetic-destination:[A-Za-z0-9][A-Za-z0-9._:-]{0,95}$", re.ASCII)
_UTC_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$", re.ASCII)
_SCOPE_PREFIX = {
    "tenant_id": "tenant-fixture-",
    "farm_id": "farm-fixture-",
    "plot_id": "plot-fixture-",
    "crop_id": "crop-fixture-",
    "device_id": "device-fixture-",
}


class OutboxError(ValueError):
    """Base refusal for this isolated candidate."""


class SchemaCompatibilityError(OutboxError):
    """The file is not an exact supported CP03 candidate schema."""


class ScopeAuthorizationError(OutboxError):
    """Separate synthetic scope or caller-claim comparison failed."""


class RecipientError(OutboxError):
    """A scoped synthetic recipient or its grant is invalid or unavailable."""


class RecipientConflict(RecipientError):
    """A stable scoped recipient/grant identity was reused with changed content."""


class TransitionConflict(OutboxError):
    """A stable scoped source transition identity has different immutable content."""


class HandoffIntegrityError(OutboxError):
    """A persisted transition handoff or its recipient manifest is inconsistent."""


class StaleLeaseError(OutboxError):
    """A worker claim is expired, superseded, or otherwise unfenced."""


class ProviderOutcomeConflict(OutboxError):
    """One synthetic attempt was given incompatible outcomes or receipts."""


class DeliveryConfirmationRefused(OutboxError):
    """Synthetic delivery confirmation is missing, ineligible, or incorrectly bound."""


class DeliveryConfirmationConflict(DeliveryConfirmationRefused):
    """A stable synthetic confirmation identity was replayed with different content."""


class FaultInjectedError(RuntimeError):
    """A named CP03 test-only transaction fault point was reached."""


@dataclass(frozen=True)
class SyntheticOutboxAuthorization:
    """Caller-supplied synthetic fixture grant; not a production principal."""

    principal_id: str
    scope_identity: ScopeIdentity
    permitted_actions: tuple[str, ...]
    provenance: str = "synthetic_fixture"

    def __post_init__(self) -> None:
        if not isinstance(self.principal_id, str) or not _PRINCIPAL_RE.fullmatch(self.principal_id):
            raise ScopeAuthorizationError("synthetic principal reference is malformed")
        _validate_synthetic_identity(self.scope_identity)
        if self.provenance != "synthetic_fixture":
            raise ScopeAuthorizationError("only synthetic fixture authorization is supported")
        if (not self.permitted_actions
                or len(set(self.permitted_actions)) != len(self.permitted_actions)
                or not set(self.permitted_actions) <= AUTHORIZATION_ACTIONS):
            raise ScopeAuthorizationError("synthetic authorization action set is unsupported")


def synthetic_outbox_authorization(
    principal_id: str,
    trusted_scope: TrustedScopeContext,
    *,
    permitted_actions: Sequence[str] = tuple(sorted(AUTHORIZATION_ACTIONS)),
) -> SyntheticOutboxAuthorization:
    """Build an explicitly synthetic actor grant tied to a separate fixture scope."""
    if not isinstance(trusted_scope, TrustedScopeContext) or trusted_scope.provenance != "synthetic_fixture":
        raise ScopeAuthorizationError("a separately supplied synthetic scope is required")
    return SyntheticOutboxAuthorization(
        principal_id=principal_id,
        scope_identity=trusted_scope.identity,
        permitted_actions=tuple(sorted(set(permitted_actions))),
    )


@dataclass(frozen=True)
class SyntheticRecipientContext:
    """Explicit synthetic recipient binding; the active read grant is checked per query."""

    principal_id: str
    recipient_id: str
    scope_identity: ScopeIdentity
    provenance: str = "synthetic_fixture"

    def __post_init__(self) -> None:
        if not isinstance(self.principal_id, str) or not _PRINCIPAL_RE.fullmatch(self.principal_id):
            raise RecipientError("synthetic recipient principal is malformed")
        if not isinstance(self.recipient_id, str) or not _RECIPIENT_RE.fullmatch(self.recipient_id):
            raise RecipientError("synthetic recipient binding is malformed")
        _validate_synthetic_identity(self.scope_identity)
        if self.provenance != "synthetic_fixture":
            raise RecipientError("recipient context must be explicitly synthetic")


def synthetic_recipient_context(
    principal_id: str,
    recipient_id: str,
    trusted_scope: TrustedScopeContext,
) -> SyntheticRecipientContext:
    """Create a synthetic read context bound to one recipient and five-dimensional scope."""
    if not isinstance(trusted_scope, TrustedScopeContext) or trusted_scope.provenance != "synthetic_fixture":
        raise RecipientError("separate synthetic scope is required for recipient reads")
    return SyntheticRecipientContext(principal_id, recipient_id, trusted_scope.identity)


@dataclass(frozen=True)
class IncidentTransition:
    """Minimal immutable source transition; it intentionally has no message/body field."""

    transition_id: str
    source_event_id: str
    incident_id: str
    episode_id: str
    action: str
    occurred_at: str
    scope_identity: ScopeIdentity
    status: str
    severity: str
    synthetic: bool = True
    provenance: str = "synthetic_fixture"

    def __post_init__(self) -> None:
        for name in ("transition_id", "source_event_id", "incident_id", "episode_id"):
            _identifier(getattr(self, name), name)
        if self.action not in TRANSITION_ACTIONS:
            raise OutboxError("transition action is not in the versioned synthetic allowlist")
        _utc(self.occurred_at, "occurred_at")
        _validate_synthetic_identity(self.scope_identity)
        if self.status not in TRANSITION_STATUSES or self.severity not in TRANSITION_SEVERITIES:
            raise OutboxError("transition status or severity is not a supported synthetic label")
        expected_status = "RESOLVED" if self.action == "INCIDENT_RESOLVED" else "ACTIVE"
        if self.status != expected_status:
            raise OutboxError("transition action contradicts its source lifecycle status")
        if self.synthetic is not True or self.provenance != "synthetic_fixture":
            raise OutboxError("only explicitly synthetic fixture transitions are accepted")


@dataclass(frozen=True)
class RecipientResult:
    recipient_id: str
    scope_sha256: str
    status: str
    created: bool


@dataclass(frozen=True)
class HandoffResult:
    transition_id: str
    scope_sha256: str
    disposition: str
    created: bool
    replayed: bool
    reconciled: bool
    notification_count: int
    pending_count: int
    suppressed_count: int
    content_sha256: str


@dataclass(frozen=True)
class NotificationClaim:
    notification_id: str
    transition_id: str
    recipient_id: str
    channel: str
    destination_ref: str
    scope_sha256: str
    worker_id: str
    attempt_id: str
    attempt_no: int
    lease_generation: int
    lease_token: str
    lease_until: str
    claimed_at: str


@dataclass(frozen=True)
class ReceiptRecord:
    receipt_id: str
    schema_version: str
    attempt_id: str
    notification_id: str
    destination_ref: str
    scope_sha256: str
    outcome: str
    reported_at: str
    provider: str
    receipt_sha256: str
    synthetic: bool = True
    delivery_confirmed: bool = False


@dataclass(frozen=True)
class SyntheticDeliveryConfirmation:
    """Versioned, caller-supplied eligible fixture evidence; never a device/FCM receipt."""

    evidence_id: str
    schema_version: str
    notification_id: str
    attempt_id: str
    destination_ref: str
    channel: str
    scope_sha256: str
    prior_receipt_id: str
    prior_receipt_sha256: str
    prior_provider_state: str
    observed_at: str
    eligibility: str = "ELIGIBLE_SYNTHETIC_FIXTURE"
    evidence_source: str = DELIVERY_CONFIRMATION_SOURCE
    synthetic: bool = True
    provenance: str = "synthetic_fixture"

    def __post_init__(self) -> None:
        for name in ("evidence_id", "notification_id", "attempt_id", "prior_receipt_id"):
            _identifier(getattr(self, name), name)
        if self.schema_version != DELIVERY_CONFIRMATION_SCHEMA_VERSION:
            raise DeliveryConfirmationRefused("synthetic confirmation schema version is unsupported")
        _validate_destination(self.destination_ref)
        if self.channel not in SUPPORTED_CHANNELS:
            raise DeliveryConfirmationRefused("synthetic confirmation channel is unsupported")
        if any(not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value)
               for value in (self.scope_sha256, self.prior_receipt_sha256)):
            raise DeliveryConfirmationRefused("synthetic confirmation digest is malformed")
        _utc(self.observed_at, "confirmation observed_at")
        if (self.prior_provider_state != "PROVIDER_ACCEPTED"
                or self.eligibility != "ELIGIBLE_SYNTHETIC_FIXTURE"
                or self.evidence_source != DELIVERY_CONFIRMATION_SOURCE
                or self.synthetic is not True or self.provenance != "synthetic_fixture"):
            raise DeliveryConfirmationRefused("confirmation is not eligible synthetic fixture evidence")


@dataclass(frozen=True)
class DeliveryConfirmationRecord:
    evidence_id: str
    schema_version: str
    notification_id: str
    attempt_id: str
    destination_ref: str
    channel: str
    scope_sha256: str
    prior_receipt_id: str
    prior_receipt_sha256: str
    prior_provider_state: str
    observed_at: str
    evidence_sha256: str


@dataclass(frozen=True)
class NotificationView:
    notification_id: str
    transition_id: str
    incident_id: str
    episode_id: str
    recipient_id: str
    channel: str
    state: str
    suppression_reason: str | None
    created_at: str
    next_attempt_at: str | None
    attempt_count: int
    lease_generation: int
    last_outcome: str | None


_DDL = (
    """CREATE TABLE outbox_meta (
        singleton INTEGER PRIMARY KEY CHECK (singleton=1),
        schema_version INTEGER NOT NULL,
        policy_version TEXT NOT NULL,
        retry_policy_version TEXT NOT NULL,
        initialized_at TEXT NOT NULL
    )""",
    """CREATE TABLE recipient (
        scope_json TEXT NOT NULL,
        recipient_id TEXT NOT NULL,
        destination_ref TEXT NOT NULL,
        channels_json TEXT NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('ACTIVE','REVOKED')),
        registered_at TEXT NOT NULL,
        revoked_at TEXT,
        version INTEGER NOT NULL CHECK (version >= 1),
        PRIMARY KEY (scope_json, recipient_id),
        CHECK (substr(destination_ref,1,22)='synthetic-destination:')
    )""",
    """CREATE TABLE recipient_authorization (
        scope_json TEXT NOT NULL,
        authorization_id TEXT NOT NULL,
        recipient_id TEXT NOT NULL,
        principal_id TEXT NOT NULL,
        permissions_json TEXT NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('ACTIVE','REVOKED')),
        granted_at TEXT NOT NULL,
        revoked_at TEXT,
        version INTEGER NOT NULL CHECK (version >= 1),
        PRIMARY KEY (scope_json, authorization_id),
        UNIQUE (scope_json, authorization_id, recipient_id),
        FOREIGN KEY (scope_json, recipient_id)
            REFERENCES recipient(scope_json, recipient_id)
    )""",
    """CREATE TABLE recipient_preferences (
        scope_json TEXT NOT NULL,
        recipient_id TEXT NOT NULL,
        enabled INTEGER NOT NULL CHECK (enabled IN (0,1)),
        channels_json TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        version INTEGER NOT NULL CHECK (version >= 1),
        PRIMARY KEY (scope_json, recipient_id),
        FOREIGN KEY (scope_json, recipient_id)
            REFERENCES recipient(scope_json, recipient_id)
    )""",
    """CREATE TABLE synthetic_mute (
        scope_json TEXT NOT NULL,
        recipient_id TEXT NOT NULL,
        muted_until TEXT NOT NULL,
        reason_code TEXT NOT NULL CHECK (reason_code IN ('FIXTURE_QUIET_PERIOD','FIXTURE_USER_MUTE')),
        updated_at TEXT NOT NULL,
        version INTEGER NOT NULL CHECK (version >= 1),
        PRIMARY KEY (scope_json, recipient_id),
        FOREIGN KEY (scope_json, recipient_id)
            REFERENCES recipient(scope_json, recipient_id)
    )""",
    """CREATE TABLE transition_handoff (
        scope_json TEXT NOT NULL,
        transition_id TEXT NOT NULL,
        source_event_id TEXT NOT NULL,
        incident_id TEXT NOT NULL,
        episode_id TEXT NOT NULL,
        action TEXT NOT NULL,
        occurred_at TEXT NOT NULL,
        source_status TEXT NOT NULL,
        severity TEXT NOT NULL,
        payload_json TEXT NOT NULL,
        content_sha256 TEXT NOT NULL,
        recipient_manifest_json TEXT NOT NULL,
        recipient_manifest_sha256 TEXT NOT NULL,
        notification_count INTEGER NOT NULL CHECK (notification_count >= 0),
        created_at TEXT NOT NULL,
        PRIMARY KEY (scope_json, transition_id)
    )""",
    """CREATE TABLE handoff_attempt (
        attempt_seq INTEGER PRIMARY KEY AUTOINCREMENT,
        scope_json TEXT NOT NULL,
        transition_id TEXT NOT NULL,
        attempted_at TEXT NOT NULL,
        disposition TEXT NOT NULL CHECK (disposition IN ('CREATED','REPLAY_SUPPRESSED','RECONCILED','CONFLICT')),
        attempted_content_sha256 TEXT NOT NULL,
        notification_count INTEGER NOT NULL CHECK (notification_count >= 0)
    )""",
    """CREATE TABLE notification (
        notification_id TEXT PRIMARY KEY,
        scope_json TEXT NOT NULL,
        transition_id TEXT NOT NULL,
        recipient_id TEXT NOT NULL,
        destination_ref TEXT NOT NULL,
        channel TEXT NOT NULL,
        state TEXT NOT NULL CHECK (state IN ('PENDING','LEASED','RETRY_WAIT','PROVIDER_ACCEPTED','DELIVERED','FAILED','UNKNOWN','SUPPRESSED')),
        suppression_reason TEXT,
        created_at TEXT NOT NULL,
        next_attempt_at TEXT,
        attempt_count INTEGER NOT NULL CHECK (attempt_count >= 0),
        lease_generation INTEGER NOT NULL CHECK (lease_generation >= 0),
        lease_owner TEXT,
        lease_until TEXT,
        current_attempt_id TEXT,
        last_outcome TEXT,
        updated_at TEXT NOT NULL,
        UNIQUE (scope_json, transition_id, recipient_id, channel),
        FOREIGN KEY (scope_json, transition_id)
            REFERENCES transition_handoff(scope_json, transition_id),
        FOREIGN KEY (scope_json, recipient_id)
            REFERENCES recipient(scope_json, recipient_id),
        CHECK (substr(destination_ref,1,22)='synthetic-destination:'),
        CHECK (channel IN ('synthetic_in_app','synthetic_push','synthetic_email','synthetic_sms'))
    )""",
    "CREATE INDEX notification_due_idx ON notification(scope_json,state,next_attempt_at,created_at,notification_id)",
    """CREATE TABLE delivery_attempt (
        attempt_id TEXT PRIMARY KEY,
        notification_id TEXT NOT NULL,
        scope_json TEXT NOT NULL,
        attempt_no INTEGER NOT NULL CHECK (attempt_no >= 1),
        lease_generation INTEGER NOT NULL CHECK (lease_generation >= 1),
        worker_id TEXT NOT NULL,
        lease_token_sha256 TEXT NOT NULL,
        claimed_at TEXT NOT NULL,
        lease_until TEXT NOT NULL,
        dispatch_authorized_at TEXT,
        completed_at TEXT,
        outcome TEXT CHECK (outcome IS NULL OR outcome IN ('accepted','retryable_failure','permanent_failure','unknown')),
        closure_class TEXT CHECK (closure_class IS NULL OR closure_class IN ('provider_result','cancelled_pre_dispatch','uncertain_post_dispatch')),
        close_reason TEXT,
        receipt_id TEXT,
        UNIQUE (notification_id, lease_generation),
        FOREIGN KEY (notification_id) REFERENCES notification(notification_id)
    )""",
    """CREATE TABLE provider_receipt (
        receipt_id TEXT PRIMARY KEY,
        attempt_id TEXT NOT NULL UNIQUE,
        notification_id TEXT NOT NULL,
        scope_json TEXT NOT NULL,
        destination_ref TEXT NOT NULL,
        outcome TEXT NOT NULL CHECK (outcome IN ('accepted','retryable_failure','permanent_failure','unknown')),
        reported_at TEXT NOT NULL,
        receipt_json TEXT NOT NULL,
        receipt_sha256 TEXT NOT NULL,
        FOREIGN KEY (attempt_id) REFERENCES delivery_attempt(attempt_id),
        FOREIGN KEY (notification_id) REFERENCES notification(notification_id),
        CHECK (substr(destination_ref,1,22)='synthetic-destination:')
    )""",
    """CREATE TABLE delivery_confirmation (
        confirmation_seq INTEGER PRIMARY KEY AUTOINCREMENT,
        evidence_id TEXT NOT NULL,
        schema_version TEXT NOT NULL,
        notification_id TEXT NOT NULL,
        attempt_id TEXT NOT NULL UNIQUE,
        scope_json TEXT NOT NULL,
        destination_ref TEXT NOT NULL,
        channel TEXT NOT NULL,
        prior_receipt_id TEXT NOT NULL,
        prior_receipt_sha256 TEXT NOT NULL,
        prior_provider_state TEXT NOT NULL CHECK (prior_provider_state='PROVIDER_ACCEPTED'),
        observed_at TEXT NOT NULL,
        evidence_json TEXT NOT NULL,
        evidence_sha256 TEXT NOT NULL,
        UNIQUE (scope_json,evidence_id),
        FOREIGN KEY (attempt_id) REFERENCES delivery_attempt(attempt_id),
        FOREIGN KEY (notification_id) REFERENCES notification(notification_id),
        CHECK (substr(destination_ref,1,22)='synthetic-destination:')
    )""",
    """CREATE TABLE outbox_audit (
        audit_seq INTEGER PRIMARY KEY AUTOINCREMENT,
        scope_json TEXT NOT NULL,
        actor_id TEXT NOT NULL,
        action TEXT NOT NULL,
        object_type TEXT NOT NULL,
        object_id TEXT NOT NULL,
        occurred_at TEXT NOT NULL,
        details_json TEXT NOT NULL,
        details_sha256 TEXT NOT NULL
    )""",
    "CREATE TRIGGER outbox_meta_no_update BEFORE UPDATE ON outbox_meta BEGIN SELECT RAISE(ABORT,'outbox metadata is immutable'); END",
    "CREATE TRIGGER outbox_meta_no_delete BEFORE DELETE ON outbox_meta BEGIN SELECT RAISE(ABORT,'outbox metadata is immutable'); END",
    "CREATE TRIGGER handoff_no_update BEFORE UPDATE ON transition_handoff BEGIN SELECT RAISE(ABORT,'handoff is immutable'); END",
    "CREATE TRIGGER handoff_no_delete BEFORE DELETE ON transition_handoff BEGIN SELECT RAISE(ABORT,'handoff is immutable'); END",
    "CREATE TRIGGER handoff_attempt_no_update BEFORE UPDATE ON handoff_attempt BEGIN SELECT RAISE(ABORT,'handoff attempt is immutable'); END",
    "CREATE TRIGGER handoff_attempt_no_delete BEFORE DELETE ON handoff_attempt BEGIN SELECT RAISE(ABORT,'handoff attempt is immutable'); END",
    "CREATE TRIGGER outbox_audit_no_update BEFORE UPDATE ON outbox_audit BEGIN SELECT RAISE(ABORT,'outbox audit is immutable'); END",
    "CREATE TRIGGER outbox_audit_no_delete BEFORE DELETE ON outbox_audit BEGIN SELECT RAISE(ABORT,'outbox audit is immutable'); END",
    "CREATE TRIGGER provider_receipt_no_update BEFORE UPDATE ON provider_receipt BEGIN SELECT RAISE(ABORT,'provider receipt is immutable'); END",
    "CREATE TRIGGER provider_receipt_no_delete BEFORE DELETE ON provider_receipt BEGIN SELECT RAISE(ABORT,'provider receipt is immutable'); END",
    """CREATE TRIGGER recipient_identity_immutable
        BEFORE UPDATE ON recipient
        WHEN OLD.scope_json IS NOT NEW.scope_json OR OLD.recipient_id IS NOT NEW.recipient_id
          OR OLD.destination_ref IS NOT NEW.destination_ref OR OLD.channels_json IS NOT NEW.channels_json
          OR OLD.registered_at IS NOT NEW.registered_at
        BEGIN SELECT RAISE(ABORT,'recipient identity is immutable'); END""",
    """CREATE TRIGGER recipient_authorization_identity_immutable
        BEFORE UPDATE ON recipient_authorization
        WHEN OLD.scope_json IS NOT NEW.scope_json OR OLD.authorization_id IS NOT NEW.authorization_id
          OR OLD.recipient_id IS NOT NEW.recipient_id OR OLD.principal_id IS NOT NEW.principal_id
          OR OLD.permissions_json IS NOT NEW.permissions_json OR OLD.granted_at IS NOT NEW.granted_at
        BEGIN SELECT RAISE(ABORT,'recipient authorization identity is immutable'); END""",
    """CREATE TRIGGER preference_identity_immutable
        BEFORE UPDATE ON recipient_preferences
        WHEN OLD.scope_json IS NOT NEW.scope_json OR OLD.recipient_id IS NOT NEW.recipient_id
        BEGIN SELECT RAISE(ABORT,'preference identity is immutable'); END""",
    """CREATE TRIGGER notification_identity_immutable
        BEFORE UPDATE ON notification
        WHEN OLD.notification_id IS NOT NEW.notification_id OR OLD.scope_json IS NOT NEW.scope_json
          OR OLD.transition_id IS NOT NEW.transition_id OR OLD.recipient_id IS NOT NEW.recipient_id
          OR OLD.destination_ref IS NOT NEW.destination_ref OR OLD.channel IS NOT NEW.channel
          OR OLD.created_at IS NOT NEW.created_at
        BEGIN SELECT RAISE(ABORT,'notification identity is immutable'); END""",
    """CREATE TRIGGER delivery_attempt_identity_immutable
        BEFORE UPDATE ON delivery_attempt
        WHEN OLD.attempt_id IS NOT NEW.attempt_id OR OLD.notification_id IS NOT NEW.notification_id
          OR OLD.scope_json IS NOT NEW.scope_json OR OLD.attempt_no IS NOT NEW.attempt_no
          OR OLD.lease_generation IS NOT NEW.lease_generation OR OLD.worker_id IS NOT NEW.worker_id
          OR OLD.lease_token_sha256 IS NOT NEW.lease_token_sha256 OR OLD.claimed_at IS NOT NEW.claimed_at
          OR OLD.lease_until IS NOT NEW.lease_until
        BEGIN SELECT RAISE(ABORT,'attempt identity is immutable'); END""",
    """CREATE TRIGGER delivery_attempt_completed_immutable
        BEFORE UPDATE ON delivery_attempt
        WHEN OLD.completed_at IS NOT NULL
        BEGIN SELECT RAISE(ABORT,'completed attempt is immutable'); END""",
    """CREATE TRIGGER delivery_attempt_dispatch_authorization_immutable
        BEFORE UPDATE ON delivery_attempt
        WHEN OLD.dispatch_authorized_at IS NOT NULL
         AND OLD.dispatch_authorized_at IS NOT NEW.dispatch_authorized_at
        BEGIN SELECT RAISE(ABORT,'dispatch authorization is immutable'); END""",
    "CREATE TRIGGER delivery_confirmation_no_update BEFORE UPDATE ON delivery_confirmation BEGIN SELECT RAISE(ABORT,'delivery confirmation is immutable'); END",
    "CREATE TRIGGER delivery_confirmation_no_delete BEFORE DELETE ON delivery_confirmation BEGIN SELECT RAISE(ABORT,'delivery confirmation is immutable'); END",
    """CREATE TRIGGER notification_delivery_confirmation_required
        BEFORE UPDATE OF state ON notification
        WHEN NEW.state='DELIVERED' AND NOT EXISTS (
            SELECT 1 FROM delivery_confirmation AS c
            WHERE c.notification_id=NEW.notification_id AND c.scope_json=NEW.scope_json
        )
        BEGIN SELECT RAISE(ABORT,'DELIVERED requires eligible synthetic confirmation evidence'); END""",
    """CREATE TRIGGER notification_delivered_state_immutable
        BEFORE UPDATE OF state ON notification
        WHEN OLD.state='DELIVERED' AND NEW.state<>'DELIVERED'
        BEGIN SELECT RAISE(ABORT,'confirmed delivery state is preserved'); END""",
    """CREATE TRIGGER synthetic_mute_identity_immutable
        BEFORE UPDATE ON synthetic_mute
        WHEN OLD.scope_json IS NOT NEW.scope_json OR OLD.recipient_id IS NOT NEW.recipient_id
        BEGIN SELECT RAISE(ABORT,'mute identity is immutable'); END""",
)


def _ddl_identity(sql: str) -> str:
    return re.sub(r"\s+", " ", sql.strip()).lower()


_EXPECTED_OBJECTS: dict[tuple[str, str], str] = {}
for _statement in _DDL:
    _match = re.match(r"\s*CREATE\s+(TABLE|INDEX|TRIGGER)\s+(?:IF\s+NOT\s+EXISTS\s+)?([A-Za-z_][A-Za-z0-9_]*)", _statement, re.I)
    if _match is None:
        raise RuntimeError("CP03 schema declaration is malformed")
    _kind = _match.group(1).lower()
    _name = _match.group(2)
    _EXPECTED_OBJECTS[(_kind, _name)] = _ddl_identity(_statement)


def _identifier(value: object, label: str) -> str:
    if not isinstance(value, str) or not _ID_RE.fullmatch(value) or value != value.strip():
        raise OutboxError(f"{label} is missing or malformed")
    return value


def _utc(value: object, label: str) -> str:
    if not isinstance(value, str) or not _UTC_RE.fullmatch(value):
        raise OutboxError(f"{label} must be an explicit canonical UTC timestamp ending in Z")
    try:
        parsed = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise OutboxError(f"{label} is not a valid UTC timestamp") from exc
    if parsed.strftime("%Y-%m-%dT%H:%M:%SZ") != value:
        raise OutboxError(f"{label} is not canonical UTC")
    return value


def _plus_seconds(value: str, seconds: int) -> str:
    parsed = datetime.strptime(_utc(value, "timestamp"), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    return (parsed + timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _canonical(value: Any) -> bytes:
    try:
        return rfc8785.dumps(value)
    except (TypeError, ValueError) as exc:
        raise OutboxError("candidate payload cannot be serialized as RFC 8785 JSON") from exc


def _canonical_text(value: Any) -> str:
    return _canonical(value).decode("utf-8")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _digest(value: Any) -> str:
    return _sha256(_canonical(value))


def _confirmation_evidence_id(
    *, notification_id: str, attempt_id: str, destination_ref: str,
    channel: str, scope_sha256: str, prior_receipt_id: str,
    prior_receipt_sha256: str, prior_provider_state: str, observed_at: str,
) -> str:
    return "p7dce-" + _digest([
        DELIVERY_CONFIRMATION_SCHEMA_VERSION, DELIVERY_CONFIRMATION_SOURCE,
        notification_id, attempt_id, destination_ref, channel, scope_sha256,
        prior_receipt_id, prior_receipt_sha256, prior_provider_state, observed_at,
    ])


def make_synthetic_delivery_confirmation(
    claim: NotificationClaim,
    receipt: ReceiptRecord,
    *,
    observed_at: str,
) -> SyntheticDeliveryConfirmation:
    """Build one deterministic eligible fixture confirmation bound to an accepted receipt."""
    if (not isinstance(claim, NotificationClaim) or not isinstance(receipt, ReceiptRecord)
            or receipt.outcome != "accepted" or receipt.synthetic is not True
            or receipt.delivery_confirmed is not False
            or receipt.notification_id != claim.notification_id
            or receipt.attempt_id != claim.attempt_id
            or receipt.destination_ref != claim.destination_ref
            or receipt.scope_sha256 != claim.scope_sha256):
        raise DeliveryConfirmationRefused("only the matching accepted synthetic receipt can seed confirmation evidence")
    timestamp = _utc(observed_at, "confirmation observed_at")
    evidence_id = _confirmation_evidence_id(
        notification_id=claim.notification_id, attempt_id=claim.attempt_id,
        destination_ref=claim.destination_ref, channel=claim.channel,
        scope_sha256=claim.scope_sha256, prior_receipt_id=receipt.receipt_id,
        prior_receipt_sha256=receipt.receipt_sha256,
        prior_provider_state="PROVIDER_ACCEPTED", observed_at=timestamp,
    )
    return SyntheticDeliveryConfirmation(
        evidence_id=evidence_id,
        schema_version=DELIVERY_CONFIRMATION_SCHEMA_VERSION,
        notification_id=claim.notification_id,
        attempt_id=claim.attempt_id,
        destination_ref=claim.destination_ref,
        channel=claim.channel,
        scope_sha256=claim.scope_sha256,
        prior_receipt_id=receipt.receipt_id,
        prior_receipt_sha256=receipt.receipt_sha256,
        prior_provider_state="PROVIDER_ACCEPTED",
        observed_at=timestamp,
    )


def _scope_dict(identity: ScopeIdentity) -> dict[str, str]:
    return {
        "tenant_id": identity.tenant_id,
        "farm_id": identity.farm_id,
        "plot_id": identity.plot_id,
        "crop_id": identity.crop_id,
        "device_id": identity.device_id,
    }


def _validate_synthetic_identity(identity: object) -> ScopeIdentity:
    if not isinstance(identity, ScopeIdentity):
        raise ScopeAuthorizationError("five-dimensional synthetic scope is required")
    for dimension, prefix in _SCOPE_PREFIX.items():
        value = getattr(identity, dimension)
        if not value.startswith(prefix) or value == prefix:
            raise ScopeAuthorizationError("scope must use bounded synthetic fixture identifiers")
    return identity


def _validated_scope(
    trusted_scope: TrustedScopeContext,
    caller_scope_claims: Mapping[str, Any],
) -> ScopeIdentity:
    if not isinstance(trusted_scope, TrustedScopeContext) or trusted_scope.provenance != "synthetic_fixture":
        raise ScopeAuthorizationError("separately supplied synthetic trusted scope is required")
    _validate_synthetic_identity(trusted_scope.identity)
    try:
        match = compare_scope_claims(trusted_context=trusted_scope, claims=caller_scope_claims)
    except ScopeMismatch:
        raise
    except (TypeError, ValueError) as exc:
        raise ScopeAuthorizationError("caller scope claims do not match the separate fixture scope") from exc
    return _validate_synthetic_identity(match.identity)


def _scope_text(identity: ScopeIdentity) -> str:
    return _canonical_text(_scope_dict(identity))


def _scope_hash(scope_json: str) -> str:
    return _sha256(scope_json.encode("utf-8"))


def _authorize_actor(
    authorization: SyntheticOutboxAuthorization,
    identity: ScopeIdentity,
    action: str,
) -> str:
    if not isinstance(authorization, SyntheticOutboxAuthorization):
        raise ScopeAuthorizationError("separately supplied synthetic actor authorization is required")
    if authorization.provenance != "synthetic_fixture" or authorization.scope_identity != identity:
        raise ScopeAuthorizationError("synthetic actor authorization scope does not match")
    if action not in authorization.permitted_actions:
        raise ScopeAuthorizationError("synthetic actor is not authorized for this candidate operation")
    return authorization.principal_id


def _validate_channels(channels: Sequence[str]) -> tuple[str, ...]:
    if isinstance(channels, (str, bytes)):
        raise RecipientError("channels must be an explicit sequence")
    selected = tuple(sorted(set(channels)))
    if not selected or not set(selected) <= SUPPORTED_CHANNELS:
        raise RecipientError("one or more synthetic-only channels are unsupported")
    return selected


def _validate_destination(destination_ref: object) -> str:
    if not isinstance(destination_ref, str) or not _DESTINATION_RE.fullmatch(destination_ref):
        raise RecipientError("destination must be an opaque synthetic reference, never a live address")
    return destination_ref


def _safe_scope_hash(scope_json: str) -> str:
    parsed = json.loads(scope_json)
    if _canonical_text(parsed) != scope_json:
        raise HandoffIntegrityError("stored scope identity is not canonical")
    return _scope_hash(scope_json)


def _attempt_id(notification_id: str, generation: int, worker_id: str, now: str) -> str:
    return "p7att-" + _digest([ATTEMPT_SCHEMA_VERSION, notification_id, generation, worker_id, now])


def _lease_token(notification_id: str, generation: int, worker_id: str, now: str) -> str:
    return _digest(["p7-cp03-lease-fence/1", notification_id, generation, worker_id, now])


def _notification_id(scope_json: str, transition_id: str, recipient_id: str, channel: str) -> str:
    return "p7n-" + _digest(["p7-cp03-notification/1", scope_json, transition_id, recipient_id, channel])


def _transition_payload(transition: IncidentTransition) -> dict[str, Any]:
    return {
        "schema": HANDOFF_SCHEMA_VERSION,
        "transition_id": transition.transition_id,
        "source_event_id": transition.source_event_id,
        "incident_id": transition.incident_id,
        "episode_id": transition.episode_id,
        "action": transition.action,
        "occurred_at": transition.occurred_at,
        "scope": _scope_dict(transition.scope_identity),
        "status": transition.status,
        "severity": transition.severity,
        "source_classification": "SYNTHETIC_FIXTURE_ONLY",
        "production_approved": False,
    }


@contextmanager
def _write_transaction(connection: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    connection.execute("BEGIN IMMEDIATE")
    try:
        yield connection
        connection.execute("COMMIT")
    except BaseException:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        raise


class NotificationOutbox:
    """Reusable file-backed outbox for disposable synthetic candidate databases."""

    def __init__(self, database_path: str | Path, *, initialized_at: str):
        if str(database_path) in {"", ":memory:"} or "mode=memory" in str(database_path):
            raise SchemaCompatibilityError("CP03 durability requires an explicit disposable file path")
        self.database_path = Path(database_path).expanduser().resolve()
        if self.database_path.exists() and self.database_path.is_dir():
            raise SchemaCompatibilityError("database path must name a file")
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        _utc(initialized_at, "initialized_at")
        self._bootstrap(initialized_at)

    def _raw_connection(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            str(self.database_path), timeout=10.0, isolation_level=None,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=10000")
        connection.execute("PRAGMA synchronous=FULL")
        return connection

    @staticmethod
    def _user_objects(connection: sqlite3.Connection) -> dict[tuple[str, str], str]:
        rows = connection.execute(
            "SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name"
        ).fetchall()
        return {(row["type"].lower(), row["name"]): row["sql"] or "" for row in rows}

    def _bootstrap(self, initialized_at: str) -> None:
        connection = self._raw_connection()
        try:
            initial_objects = self._user_objects(connection)
            new_database = not initial_objects
            if new_database:
                if (int(connection.execute("PRAGMA application_id").fetchone()[0]) != 0
                        or int(connection.execute("PRAGMA user_version").fetchone()[0]) != 0):
                    raise SchemaCompatibilityError("empty database has an unexpected application or schema marker")
                mode = connection.execute("PRAGMA journal_mode=WAL").fetchone()[0]
                if str(mode).lower() != "wal":
                    raise SchemaCompatibilityError("WAL mode could not be established for the disposable candidate")
            else:
                self._verify_schema(connection, require_wal=True)

            with _write_transaction(connection):
                objects = self._user_objects(connection)
                if not objects:
                    if (int(connection.execute("PRAGMA application_id").fetchone()[0]) != 0
                            or int(connection.execute("PRAGMA user_version").fetchone()[0]) != 0):
                        raise SchemaCompatibilityError("empty database markers changed during initialization")
                    for statement in _DDL:
                        connection.execute(statement)
                    connection.execute(
                        """INSERT INTO outbox_meta(singleton,schema_version,policy_version,retry_policy_version,initialized_at)
                           VALUES(1,?,?,?,?)""",
                        (OUTBOX_SCHEMA_VERSION, OUTBOX_POLICY_VERSION, RETRY_POLICY_VERSION, initialized_at),
                    )
                    connection.execute(f"PRAGMA application_id={OUTBOX_APPLICATION_ID}")
                    connection.execute(f"PRAGMA user_version={OUTBOX_SCHEMA_VERSION}")
                    self._verify_schema(connection, require_wal=True)
                else:
                    self._verify_schema(connection, require_wal=True)
            self._verify_schema(connection, require_wal=True)
        finally:
            connection.close()

    def _verify_schema(self, connection: sqlite3.Connection, *, require_wal: bool) -> None:
        if int(connection.execute("PRAGMA application_id").fetchone()[0]) != OUTBOX_APPLICATION_ID:
            raise SchemaCompatibilityError("database application identity is not the CP03 candidate")
        if int(connection.execute("PRAGMA user_version").fetchone()[0]) != OUTBOX_SCHEMA_VERSION:
            raise SchemaCompatibilityError("database schema version is unsupported; no automatic migration is performed")
        if require_wal and str(connection.execute("PRAGMA journal_mode").fetchone()[0]).lower() != "wal":
            raise SchemaCompatibilityError("candidate database journal mode is incompatible")
        if int(connection.execute("PRAGMA foreign_keys").fetchone()[0]) != 1:
            raise SchemaCompatibilityError("SQLite foreign-key enforcement is required")
        if int(connection.execute("PRAGMA synchronous").fetchone()[0]) != 2:
            raise SchemaCompatibilityError("SQLite FULL synchronous mode is required")

        actual = self._user_objects(connection)
        expected_keys = set(_EXPECTED_OBJECTS)
        if set(actual) != expected_keys:
            raise SchemaCompatibilityError("database has missing or unexpected schema objects")
        for key, expected_sql in _EXPECTED_OBJECTS.items():
            if _ddl_identity(actual[key]) != expected_sql:
                raise SchemaCompatibilityError(f"database schema object {key[1]} is structurally incompatible")
        metadata = connection.execute("SELECT * FROM outbox_meta WHERE singleton=1").fetchall()
        if len(metadata) != 1:
            raise SchemaCompatibilityError("candidate metadata row is missing or duplicated")
        meta = metadata[0]
        if (meta["schema_version"] != OUTBOX_SCHEMA_VERSION
                or meta["policy_version"] != OUTBOX_POLICY_VERSION
                or meta["retry_policy_version"] != RETRY_POLICY_VERSION):
            raise SchemaCompatibilityError("candidate schema or synthetic policy marker is unsupported")
        _utc(meta["initialized_at"], "stored initialized_at")
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise SchemaCompatibilityError("SQLite integrity check did not pass")
        if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise SchemaCompatibilityError("candidate database contains a foreign-key violation")

    def _connect(self) -> sqlite3.Connection:
        connection = self._raw_connection()
        try:
            self._verify_schema(connection, require_wal=True)
            return connection
        except BaseException:
            connection.close()
            raise

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = self._connect()
        try:
            yield connection
        finally:
            connection.close()

    @staticmethod
    def _audit(
        connection: sqlite3.Connection,
        *,
        scope_json: str,
        actor_id: str,
        action: str,
        object_type: str,
        object_id: str,
        occurred_at: str,
        details: Mapping[str, Any],
    ) -> str:
        details_json = _canonical_text(dict(details))
        cursor = connection.execute(
            """INSERT INTO outbox_audit(
                scope_json,actor_id,action,object_type,object_id,occurred_at,details_json,details_sha256
            ) VALUES(?,?,?,?,?,?,?,?)""",
            (scope_json, actor_id, action, object_type, object_id, occurred_at,
             details_json, _sha256(details_json.encode("utf-8"))),
        )
        return f"aud-{int(cursor.lastrowid):012d}"

    @staticmethod
    def _fault(fault_at: str | None, expected: str) -> None:
        if fault_at == expected:
            raise FaultInjectedError(f"CP03 test-only transaction fault: {expected}")

    @staticmethod
    def _active_receive_grant(
        connection: sqlite3.Connection, scope_json: str, recipient_id: str,
    ) -> bool:
        rows = connection.execute(
            """SELECT permissions_json FROM recipient_authorization
               WHERE scope_json=? AND recipient_id=? AND status='ACTIVE'""",
            (scope_json, recipient_id),
        ).fetchall()
        return any("receive_notification" in json.loads(row["permissions_json"]) for row in rows)

    @staticmethod
    def _append_handoff_attempt(
        connection: sqlite3.Connection,
        *, scope_json: str, transition_id: str, now: str, disposition: str,
        content_sha256: str, notification_count: int,
    ) -> None:
        connection.execute(
            """INSERT INTO handoff_attempt(
                scope_json,transition_id,attempted_at,disposition,attempted_content_sha256,notification_count
            ) VALUES(?,?,?,?,?,?)""",
            (scope_json, transition_id, now, disposition, content_sha256, notification_count),
        )

    def _verify_handoff(self, connection: sqlite3.Connection, handoff: sqlite3.Row) -> tuple[int, int]:
        try:
            payload = json.loads(handoff["payload_json"])
            manifest = json.loads(handoff["recipient_manifest_json"])
        except (TypeError, json.JSONDecodeError) as exc:
            raise HandoffIntegrityError("stored handoff JSON is invalid") from exc
        payload_bytes = _canonical(payload)
        manifest_bytes = _canonical(manifest)
        if (payload_bytes.decode("utf-8") != handoff["payload_json"]
                or _sha256(payload_bytes) != handoff["content_sha256"]):
            raise HandoffIntegrityError("stored source transition content digest does not match")
        if (manifest_bytes.decode("utf-8") != handoff["recipient_manifest_json"]
                or _sha256(manifest_bytes) != handoff["recipient_manifest_sha256"]):
            raise HandoffIntegrityError("stored recipient manifest digest does not match")
        if payload.get("scope") != json.loads(handoff["scope_json"]):
            raise HandoffIntegrityError("stored handoff scope does not match its database partition")
        if (payload.get("transition_id") != handoff["transition_id"]
                or payload.get("source_event_id") != handoff["source_event_id"]
                or payload.get("incident_id") != handoff["incident_id"]
                or payload.get("episode_id") != handoff["episode_id"]):
            raise HandoffIntegrityError("stored transition identity columns disagree with the immutable payload")
        rows = connection.execute(
            """SELECT notification_id,recipient_id,channel,destination_ref
               FROM notification WHERE scope_json=? AND transition_id=?
               ORDER BY recipient_id,channel""",
            (handoff["scope_json"], handoff["transition_id"]),
        ).fetchall()
        actual_manifest = [
            {
                "notification_id": row["notification_id"],
                "recipient_id": row["recipient_id"],
                "channel": row["channel"],
                "destination_sha256": _sha256(row["destination_ref"].encode("utf-8")),
            }
            for row in rows
        ]
        if (_canonical(actual_manifest) != manifest_bytes
                or len(rows) != int(handoff["notification_count"])):
            raise HandoffIntegrityError("durable notification rows disagree with the transition recipient manifest")
        pending = connection.execute(
            """SELECT COUNT(*) FROM notification
               WHERE scope_json=? AND transition_id=? AND state='PENDING'""",
            (handoff["scope_json"], handoff["transition_id"]),
        ).fetchone()[0]
        suppressed = connection.execute(
            """SELECT COUNT(*) FROM notification
               WHERE scope_json=? AND transition_id=? AND state='SUPPRESSED'""",
            (handoff["scope_json"], handoff["transition_id"]),
        ).fetchone()[0]
        return int(pending), int(suppressed)

    def register_recipient(
        self,
        recipient_id: str,
        destination_ref: str,
        channels: Sequence[str],
        *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
        authorization: SyntheticOutboxAuthorization,
        now: str,
    ) -> RecipientResult:
        identity = _validated_scope(trusted_scope, caller_scope_claims)
        actor = _authorize_actor(authorization, identity, "recipient.register")
        if not isinstance(recipient_id, str) or not _RECIPIENT_RE.fullmatch(recipient_id):
            raise RecipientError("recipient identifier must be a synthetic fixture reference")
        destination = _validate_destination(destination_ref)
        selected_channels = _validate_channels(channels)
        timestamp = _utc(now, "now")
        scope_json = _scope_text(identity)
        created = False
        with self._connection() as connection:
            with _write_transaction(connection):
                existing = connection.execute(
                    "SELECT * FROM recipient WHERE scope_json=? AND recipient_id=?",
                    (scope_json, recipient_id),
                ).fetchone()
                channels_json = _canonical_text(list(selected_channels))
                if existing is not None:
                    if (existing["destination_ref"] != destination
                            or existing["channels_json"] != channels_json
                            or existing["status"] != "ACTIVE"):
                        raise RecipientConflict("scoped recipient identity already exists with different content")
                    self._audit(
                        connection, scope_json=scope_json, actor_id=actor,
                        action="RECIPIENT_REGISTRATION_REPLAYED", object_type="recipient",
                        object_id=recipient_id, occurred_at=timestamp,
                        details={"channels": list(selected_channels), "destination_sha256": _sha256(destination.encode())},
                    )
                else:
                    connection.execute(
                        """INSERT INTO recipient(
                            scope_json,recipient_id,destination_ref,channels_json,status,registered_at,revoked_at,version
                        ) VALUES(?,?,?,?,'ACTIVE',?,NULL,1)""",
                        (scope_json, recipient_id, destination, channels_json, timestamp),
                    )
                    connection.execute(
                        """INSERT INTO recipient_preferences(
                            scope_json,recipient_id,enabled,channels_json,updated_at,version
                        ) VALUES(?,?,1,?,?,1)""",
                        (scope_json, recipient_id, channels_json, timestamp),
                    )
                    self._audit(
                        connection, scope_json=scope_json, actor_id=actor,
                        action="RECIPIENT_REGISTERED", object_type="recipient",
                        object_id=recipient_id, occurred_at=timestamp,
                        details={"channels": list(selected_channels), "destination_sha256": _sha256(destination.encode())},
                    )
                    created = True
        return RecipientResult(recipient_id, _scope_hash(scope_json), "ACTIVE", created)

    def authorize_recipient(
        self,
        recipient_id: str,
        authorization_id: str,
        permissions: Sequence[str],
        *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
        authorization: SyntheticOutboxAuthorization,
        principal_id: str | None = None,
        now: str,
    ) -> bool:
        identity = _validated_scope(trusted_scope, caller_scope_claims)
        actor = _authorize_actor(authorization, identity, "recipient.authorize")
        grantee = principal_id if principal_id is not None else actor
        if not isinstance(grantee, str) or not _PRINCIPAL_RE.fullmatch(grantee):
            raise RecipientError("synthetic authorization grantee principal is malformed")
        if not isinstance(recipient_id, str) or not _RECIPIENT_RE.fullmatch(recipient_id):
            raise RecipientError("recipient identifier must be a synthetic fixture reference")
        _identifier(authorization_id, "authorization_id")
        selected = tuple(sorted(set(permissions)))
        if not selected or not set(selected) <= AUTHORIZATION_PERMISSIONS:
            raise RecipientError("recipient permission set is unsupported")
        timestamp = _utc(now, "now")
        scope_json = _scope_text(identity)
        permissions_json = _canonical_text(list(selected))
        created = False
        with self._connection() as connection:
            with _write_transaction(connection):
                recipient = connection.execute(
                    "SELECT status FROM recipient WHERE scope_json=? AND recipient_id=?",
                    (scope_json, recipient_id),
                ).fetchone()
                if recipient is None or recipient["status"] != "ACTIVE":
                    raise RecipientError("recipient is unavailable in this synthetic scope")
                existing = connection.execute(
                    "SELECT * FROM recipient_authorization WHERE scope_json=? AND authorization_id=?",
                    (scope_json, authorization_id),
                ).fetchone()
                if existing is not None:
                    if (existing["recipient_id"] != recipient_id
                            or existing["principal_id"] != grantee
                            or existing["permissions_json"] != permissions_json
                            or existing["status"] != "ACTIVE"):
                        raise RecipientConflict("scoped authorization identity already exists with different content")
                    self._audit(
                        connection, scope_json=scope_json, actor_id=actor,
                        action="RECIPIENT_AUTHORIZATION_REPLAYED", object_type="authorization",
                        object_id=authorization_id, occurred_at=timestamp,
                        details={"recipient_id": recipient_id, "principal_id": grantee,
                                 "permissions": list(selected)},
                    )
                else:
                    connection.execute(
                        """INSERT INTO recipient_authorization(
                            scope_json,authorization_id,recipient_id,principal_id,permissions_json,status,
                            granted_at,revoked_at,version
                        ) VALUES(?,?,?,?,?,'ACTIVE',?,NULL,1)""",
                        (scope_json, authorization_id, recipient_id, grantee, permissions_json, timestamp),
                    )
                    self._audit(
                        connection, scope_json=scope_json, actor_id=actor,
                        action="RECIPIENT_AUTHORIZED", object_type="authorization",
                        object_id=authorization_id, occurred_at=timestamp,
                        details={"recipient_id": recipient_id, "principal_id": grantee,
                                 "permissions": list(selected)},
                    )
                    created = True
        return created

    def _close_leased_attempt(
        self,
        connection: sqlite3.Connection,
        notification: sqlite3.Row,
        *,
        now: str,
        reason: str,
        actor_id: str,
    ) -> tuple[str, str | None] | None:
        """Close one open attempt at the suppression/revocation linearization point."""
        attempt_id = notification["current_attempt_id"]
        if attempt_id is None:
            raise HandoffIntegrityError("leased notification has no current attempt to close")
        attempt = connection.execute(
            "SELECT * FROM delivery_attempt WHERE attempt_id=? AND notification_id=?",
            (attempt_id, notification["notification_id"]),
        ).fetchone()
        if attempt is None:
            raise HandoffIntegrityError("leased notification references a missing attempt")
        if attempt["completed_at"] is not None:
            return None
        if now < attempt["claimed_at"]:
            raise OutboxError("suppression time precedes the open attempt claim")
        authorized_at = attempt["dispatch_authorized_at"]
        if authorized_at is not None and now < authorized_at:
            raise OutboxError("suppression time precedes the dispatch-authorization linearization")
        if authorized_at is None:
            closure_class = "cancelled_pre_dispatch"
            outcome = None
            audit_action = "ATTEMPT_CANCELLED_BEFORE_DISPATCH"
        else:
            closure_class = "uncertain_post_dispatch"
            outcome = "unknown"
            audit_action = "ATTEMPT_MARKED_UNCERTAIN_AFTER_DISPATCH"
        connection.execute(
            """UPDATE delivery_attempt SET completed_at=?,outcome=?,closure_class=?,close_reason=?
               WHERE attempt_id=? AND completed_at IS NULL""",
            (now, outcome, closure_class, reason, attempt_id),
        )
        self._audit(
            connection, scope_json=notification["scope_json"], actor_id=actor_id,
            action=audit_action, object_type="attempt", object_id=attempt_id,
            occurred_at=now,
            details={
                "notification_id": notification["notification_id"],
                "reason": reason,
                "closure_class": closure_class,
                "dispatch_authorized_at": authorized_at,
                "provider_result_known": False,
            },
        )
        return closure_class, outcome

    def _suppress_open_notifications(
        self,
        connection: sqlite3.Connection,
        *, scope_json: str, recipient_id: str, now: str, reason: str,
        channels: Sequence[str] | None = None,
    ) -> int:
        query = """SELECT * FROM notification
                   WHERE scope_json=? AND recipient_id=? AND state IN ('PENDING','RETRY_WAIT','LEASED')"""
        parameters: list[Any] = [scope_json, recipient_id]
        if channels is not None:
            if not channels:
                return 0
            marks = ",".join("?" for _ in channels)
            query += f" AND channel NOT IN ({marks})"
            parameters.extend(channels)
        rows = connection.execute(query + " ORDER BY notification_id", parameters).fetchall()
        for row in rows:
            closure = None
            if row["state"] == "LEASED":
                closure = self._close_leased_attempt(
                    connection, row, now=now, reason=reason,
                    actor_id="system-fixture-suppression",
                )
            last_outcome = row["last_outcome"]
            if closure is not None and closure[0] == "uncertain_post_dispatch":
                last_outcome = "unknown"
            connection.execute(
                """UPDATE notification SET state='SUPPRESSED',suppression_reason=?,updated_at=?,
                   lease_generation=lease_generation+1,lease_owner=NULL,lease_until=NULL,current_attempt_id=NULL,
                   next_attempt_at=NULL,last_outcome=? WHERE notification_id=?""",
                (reason, now, last_outcome, row["notification_id"]),
            )
        return len(rows)

    def revoke_authorization(
        self,
        recipient_id: str,
        authorization_id: str,
        *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
        authorization: SyntheticOutboxAuthorization,
        now: str,
    ) -> bool:
        identity = _validated_scope(trusted_scope, caller_scope_claims)
        actor = _authorize_actor(authorization, identity, "recipient.revoke")
        timestamp = _utc(now, "now")
        scope_json = _scope_text(identity)
        _identifier(authorization_id, "authorization_id")
        changed = False
        with self._connection() as connection:
            with _write_transaction(connection):
                row = connection.execute(
                    """SELECT * FROM recipient_authorization
                       WHERE scope_json=? AND authorization_id=? AND recipient_id=?""",
                    (scope_json, authorization_id, recipient_id),
                ).fetchone()
                if row is None:
                    raise RecipientError("authorization is unavailable in this synthetic scope")
                if row["status"] == "ACTIVE":
                    if timestamp < row["granted_at"]:
                        raise OutboxError("revocation time precedes the grant time")
                    connection.execute(
                        """UPDATE recipient_authorization SET status='REVOKED',revoked_at=?,version=version+1
                           WHERE scope_json=? AND authorization_id=?""",
                        (timestamp, scope_json, authorization_id),
                    )
                    changed = True
                suppressed = 0
                if not self._active_receive_grant(connection, scope_json, recipient_id):
                    suppressed = self._suppress_open_notifications(
                        connection, scope_json=scope_json, recipient_id=recipient_id,
                        now=timestamp, reason="RECIPIENT_AUTHORIZATION_REVOKED",
                    )
                self._audit(
                    connection, scope_json=scope_json, actor_id=actor,
                    action="RECIPIENT_AUTHORIZATION_REVOKED" if changed else "RECIPIENT_AUTHORIZATION_ALREADY_REVOKED",
                    object_type="authorization", object_id=authorization_id, occurred_at=timestamp,
                    details={"recipient_id": recipient_id, "suppressed_open_notifications": suppressed},
                )
        return changed

    def revoke_recipient(
        self,
        recipient_id: str,
        *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
        authorization: SyntheticOutboxAuthorization,
        now: str,
    ) -> bool:
        identity = _validated_scope(trusted_scope, caller_scope_claims)
        actor = _authorize_actor(authorization, identity, "recipient.revoke")
        timestamp = _utc(now, "now")
        scope_json = _scope_text(identity)
        with self._connection() as connection:
            with _write_transaction(connection):
                row = connection.execute(
                    "SELECT * FROM recipient WHERE scope_json=? AND recipient_id=?",
                    (scope_json, recipient_id),
                ).fetchone()
                if row is None:
                    raise RecipientError("recipient is unavailable in this synthetic scope")
                changed = row["status"] == "ACTIVE"
                if changed:
                    if timestamp < row["registered_at"]:
                        raise OutboxError("revocation time precedes recipient registration")
                    connection.execute(
                        """UPDATE recipient SET status='REVOKED',revoked_at=?,version=version+1
                           WHERE scope_json=? AND recipient_id=?""",
                        (timestamp, scope_json, recipient_id),
                    )
                    connection.execute(
                        """UPDATE recipient_authorization SET status='REVOKED',revoked_at=?,version=version+1
                           WHERE scope_json=? AND recipient_id=? AND status='ACTIVE'""",
                        (timestamp, scope_json, recipient_id),
                    )
                suppressed = self._suppress_open_notifications(
                    connection, scope_json=scope_json, recipient_id=recipient_id,
                    now=timestamp, reason="RECIPIENT_REVOKED",
                ) if changed else 0
                self._audit(
                    connection, scope_json=scope_json, actor_id=actor,
                    action="RECIPIENT_REVOKED" if changed else "RECIPIENT_ALREADY_REVOKED",
                    object_type="recipient", object_id=recipient_id, occurred_at=timestamp,
                    details={"suppressed_open_notifications": suppressed},
                )
        return changed

    def set_preferences(
        self,
        recipient_id: str,
        *,
        enabled: bool,
        channels: Sequence[str],
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
        authorization: SyntheticOutboxAuthorization,
        now: str,
    ) -> int:
        identity = _validated_scope(trusted_scope, caller_scope_claims)
        actor = _authorize_actor(authorization, identity, "preferences.update")
        if not isinstance(enabled, bool):
            raise RecipientError("synthetic preference enabled flag must be boolean")
        selected_channels = _validate_channels(channels)
        timestamp = _utc(now, "now")
        scope_json = _scope_text(identity)
        channels_json = _canonical_text(list(selected_channels))
        with self._connection() as connection:
            with _write_transaction(connection):
                recipient = connection.execute(
                    "SELECT * FROM recipient WHERE scope_json=? AND recipient_id=?",
                    (scope_json, recipient_id),
                ).fetchone()
                if recipient is None or recipient["status"] != "ACTIVE":
                    raise RecipientError("recipient is unavailable in this synthetic scope")
                registered_channels = set(json.loads(recipient["channels_json"]))
                if not set(selected_channels) <= registered_channels:
                    raise RecipientError("preferences may select only registered synthetic channels")
                previous = connection.execute(
                    "SELECT * FROM recipient_preferences WHERE scope_json=? AND recipient_id=?",
                    (scope_json, recipient_id),
                ).fetchone()
                if previous is not None and timestamp < previous["updated_at"]:
                    raise OutboxError("preference update time moved backwards")
                version = int(previous["version"]) + 1 if previous else 1
                connection.execute(
                    """INSERT INTO recipient_preferences(scope_json,recipient_id,enabled,channels_json,updated_at,version)
                       VALUES(?,?,?,?,?,?) ON CONFLICT(scope_json,recipient_id) DO UPDATE SET
                       enabled=excluded.enabled,channels_json=excluded.channels_json,
                       updated_at=excluded.updated_at,version=excluded.version""",
                    (scope_json, recipient_id, int(enabled), channels_json, timestamp, version),
                )
                suppressed = 0
                if not enabled:
                    suppressed = self._suppress_open_notifications(
                        connection, scope_json=scope_json, recipient_id=recipient_id,
                        now=timestamp, reason="PREFERENCES_DISABLED",
                    )
                else:
                    suppressed = self._suppress_open_notifications(
                        connection, scope_json=scope_json, recipient_id=recipient_id,
                        now=timestamp, reason="CHANNEL_NOT_ENABLED", channels=selected_channels,
                    )
                self._audit(
                    connection, scope_json=scope_json, actor_id=actor,
                    action="PREFERENCES_UPDATED", object_type="recipient",
                    object_id=recipient_id, occurred_at=timestamp,
                    details={"enabled": enabled, "channels": list(selected_channels),
                             "version": version, "suppressed_open_notifications": suppressed},
                )
        return version

    def set_synthetic_mute(
        self,
        recipient_id: str,
        *,
        muted_until: str,
        reason_code: str,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
        authorization: SyntheticOutboxAuthorization,
        now: str,
    ) -> int:
        identity = _validated_scope(trusted_scope, caller_scope_claims)
        actor = _authorize_actor(authorization, identity, "mute.update")
        timestamp = _utc(now, "now")
        until = _utc(muted_until, "muted_until")
        if until <= timestamp or reason_code not in MUTE_REASON_CODES:
            raise RecipientError("synthetic mute window or reason is unsupported")
        scope_json = _scope_text(identity)
        with self._connection() as connection:
            with _write_transaction(connection):
                recipient = connection.execute(
                    "SELECT status FROM recipient WHERE scope_json=? AND recipient_id=?",
                    (scope_json, recipient_id),
                ).fetchone()
                if recipient is None or recipient["status"] != "ACTIVE":
                    raise RecipientError("recipient is unavailable in this synthetic scope")
                previous = connection.execute(
                    "SELECT * FROM synthetic_mute WHERE scope_json=? AND recipient_id=?",
                    (scope_json, recipient_id),
                ).fetchone()
                if previous is not None and timestamp < previous["updated_at"]:
                    raise OutboxError("mute update time moved backwards")
                version = int(previous["version"]) + 1 if previous else 1
                connection.execute(
                    """INSERT INTO synthetic_mute(scope_json,recipient_id,muted_until,reason_code,updated_at,version)
                       VALUES(?,?,?,?,?,?) ON CONFLICT(scope_json,recipient_id) DO UPDATE SET
                       muted_until=excluded.muted_until,reason_code=excluded.reason_code,
                       updated_at=excluded.updated_at,version=excluded.version""",
                    (scope_json, recipient_id, until, reason_code, timestamp, version),
                )
                suppressed = self._suppress_open_notifications(
                    connection, scope_json=scope_json, recipient_id=recipient_id,
                    now=timestamp, reason="SYNTHETIC_MUTED",
                )
                self._audit(
                    connection, scope_json=scope_json, actor_id=actor,
                    action="SYNTHETIC_MUTE_SET", object_type="recipient",
                    object_id=recipient_id, occurred_at=timestamp,
                    details={"muted_until": until, "reason_code": reason_code,
                             "version": version, "suppressed_open_notifications": suppressed},
                )
        return version

    def clear_synthetic_mute(
        self,
        recipient_id: str,
        *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
        authorization: SyntheticOutboxAuthorization,
        now: str,
    ) -> bool:
        identity = _validated_scope(trusted_scope, caller_scope_claims)
        actor = _authorize_actor(authorization, identity, "mute.update")
        timestamp = _utc(now, "now")
        scope_json = _scope_text(identity)
        with self._connection() as connection:
            with _write_transaction(connection):
                row = connection.execute(
                    "SELECT * FROM synthetic_mute WHERE scope_json=? AND recipient_id=?",
                    (scope_json, recipient_id),
                ).fetchone()
                if row is None:
                    changed = False
                else:
                    if timestamp < row["updated_at"]:
                        raise OutboxError("mute update time moved backwards")
                    connection.execute(
                        "DELETE FROM synthetic_mute WHERE scope_json=? AND recipient_id=?",
                        (scope_json, recipient_id),
                    )
                    changed = True
                self._audit(
                    connection, scope_json=scope_json, actor_id=actor,
                    action="SYNTHETIC_MUTE_CLEARED" if changed else "SYNTHETIC_MUTE_ALREADY_CLEAR",
                    object_type="recipient", object_id=recipient_id, occurred_at=timestamp,
                    details={"changed": changed},
                )
        return changed

    def handoff_transition(
        self,
        transition: IncidentTransition,
        *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
        now: str,
        fault_at: str | None = None,
    ) -> HandoffResult:
        return self._handoff_transition(
            transition, trusted_scope=trusted_scope, caller_scope_claims=caller_scope_claims,
            now=now, reconcile=False, fault_at=fault_at,
        )

    def reconcile_transition(
        self,
        transition: IncidentTransition,
        *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
        now: str,
    ) -> HandoffResult:
        """Replay a scoped CP02 audit-derived transition and verify the durable handoff manifest."""
        return self._handoff_transition(
            transition, trusted_scope=trusted_scope, caller_scope_claims=caller_scope_claims,
            now=now, reconcile=True, fault_at=None,
        )

    def handoff_cp02_audit(
        self,
        source_store: IncidentStore,
        audit_id: str,
        *,
        incident_id: str,
        episode_id: str,
        source_trusted_scope: TrustedScopeContext,
        source_scope_claims: Mapping[str, Any],
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
        now: str,
        reconcile: bool = False,
        fault_at: str | None = None,
    ) -> HandoffResult:
        """Derive one handoff only from CP02's scoped audit/event/snapshot consumer API.

        The CP02 and CP03 stores commit independently. This method makes no
        cross-database atomicity claim; a caller can retry the same audit identity
        and reconcile the durable CP03 intent after interruption or restart.
        """
        if type(source_store) is not IncidentStore:
            raise OutboxError("source handoff requires the concrete CP02 scoped consumer store")
        _identifier(audit_id, "audit_id")
        _identifier(incident_id, "incident_id")
        _identifier(episode_id, "episode_id")
        source_identity = _validated_scope(source_trusted_scope, source_scope_claims)
        outbox_identity = _validated_scope(trusted_scope, caller_scope_claims)
        if source_identity != outbox_identity:
            raise ScopeAuthorizationError("CP02 source and CP03 outbox scopes differ")

        source_kwargs = {
            "trusted_scope": source_trusted_scope,
            "caller_scope_claims": source_scope_claims,
        }
        audit_rows = source_store.audit_history(incident_id, episode_id, **source_kwargs)
        matches = [row for row in audit_rows if row.audit_id == audit_id]
        if len(matches) != 1 or not isinstance(matches[0], AuditEntry):
            raise OutboxError("source transition is unavailable in scoped CP02 audit history")
        audit = matches[0]
        if (audit.incident_id != incident_id or audit.episode_id != episode_id
                or audit.action not in TRANSITION_ACTIONS):
            raise OutboxError("scoped CP02 audit identity or action is contradictory")
        _utc(audit.simulation_at, "CP02 audit simulation_at")
        if not isinstance(audit.payload, Mapping) or audit.payload.get("production_approved") is not False:
            raise OutboxError("CP02 audit is not explicitly synthetic and non-production")

        event = source_store.event_record(audit.event_id, **source_kwargs)
        snapshot = source_store.get_incident(incident_id, episode_id, **source_kwargs)
        if not isinstance(event, Mapping) or not isinstance(snapshot, IncidentSnapshot):
            raise OutboxError("source event or incident is unavailable through the scoped CP02 consumer API")
        try:
            persisted_scope = json.loads(event["scope_json"])
            payload = event["payload"]
            source_assertion = payload["source_producer_assertion"]
            admission = payload["admission"]
            mapping = payload["synthetic_mapping"]
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise OutboxError("scoped CP02 event evidence is incomplete") from exc
        if not all(isinstance(value, Mapping) for value in (payload, source_assertion, admission, mapping)):
            raise OutboxError("scoped CP02 event evidence has an invalid record shape")
        if (event.get("event_id") != audit.event_id
                or event.get("incident_id") != incident_id
                or event.get("episode_id") != episode_id
                or persisted_scope != _scope_dict(source_identity)
                or dict(snapshot.scope) != _scope_dict(source_identity)
                or snapshot.incident_id != incident_id or snapshot.episode_id != episode_id
                or admission.get("incident_id") != incident_id
                or admission.get("episode_id") != episode_id
                or admission.get("decision") != event.get("decision")
                or admission.get("production_approved") is not False
                or event.get("source_synthetic") != 1
                or source_assertion.get("source_event_id") != event.get("source_event_id")
                or source_assertion.get("synthetic") is not True
                or source_assertion.get("provenance") != "synthetic_fixture"
                or mapping.get("policy_classification") != "SYNTHETIC_FIXTURE_ONLY"
                or mapping.get("production_approved") is not False
                or payload.get("policy_status") != "SYNTHETIC_FIXTURE_POLICY_UNAPPROVED_FOR_PRODUCTION"
                or event.get("proposal_classification") != "synthetic_fixture"):
            raise OutboxError("CP02 event, audit, lifecycle projection, or scope binding is contradictory")

        expected_decision = {
            "INCIDENT_OPENED": "INCIDENT_OPENED",
            "NEW_EPISODE_OPENED": "NEW_EPISODE_OPENED",
            "SEVERITY_ESCALATED": "SEVERITY_ESCALATED",
            "INCIDENT_RESOLVED": "INCIDENT_RESOLVED_BY_SYNTHETIC_EVIDENCE",
        }[audit.action]
        if event.get("decision") != expected_decision:
            raise OutboxError("CP02 audit action contradicts its immutable source event decision")

        if audit.action in {"INCIDENT_OPENED", "NEW_EPISODE_OPENED"}:
            severity = audit.payload.get("severity")
            expected_episode = 1 if audit.action == "INCIDENT_OPENED" else snapshot.episode
            if (mapping.get("effect") != "FAULT"
                    or audit.payload.get("episode") != expected_episode
                    or snapshot.opened_event_id != audit.event_id
                    or mapping.get("synthetic_severity") != severity
                    or audit.payload.get("severity_rank") != mapping.get("synthetic_severity_rank")):
                raise OutboxError("CP02 opening audit severity, episode, or action is contradictory")
            status = "ACTIVE"
        elif audit.action == "SEVERITY_ESCALATED":
            severity = audit.payload.get("new_severity")
            new_rank = audit.payload.get("new_rank")
            if (mapping.get("effect") != "FAULT"
                    or mapping.get("synthetic_severity") != severity
                    or not isinstance(new_rank, int) or isinstance(new_rank, bool)
                    or new_rank != mapping.get("synthetic_severity_rank")
                    or snapshot.severity_rank < new_rank):
                raise OutboxError("CP02 escalation audit severity or action is contradictory")
            status = "ACTIVE"
        else:
            severity = snapshot.severity
            if (mapping.get("effect") != "RECOVERY"
                    or snapshot.resolved_event_id != audit.event_id
                    or snapshot.resolution_status != "SYNTHETIC_POLICY_EVIDENCE_ACCEPTED"
                    or audit.payload.get("resolution_status") != "SYNTHETIC_POLICY_EVIDENCE_ACCEPTED"):
                raise OutboxError("CP02 recovery audit status or action is contradictory")
            status = "RESOLVED"
        if severity not in TRANSITION_SEVERITIES:
            raise OutboxError("CP02 historical transition severity is unavailable or unsupported")

        transition = make_transition_from_cp02_audit(
            audit, scope_identity=source_identity, status=status, severity=severity,
        )
        if reconcile:
            return self.reconcile_transition(
                transition, trusted_scope=trusted_scope,
                caller_scope_claims=caller_scope_claims, now=now,
            )
        return self.handoff_transition(
            transition, trusted_scope=trusted_scope,
            caller_scope_claims=caller_scope_claims, now=now, fault_at=fault_at,
        )

    def _handoff_transition(
        self,
        transition: IncidentTransition,
        *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
        now: str,
        reconcile: bool,
        fault_at: str | None,
    ) -> HandoffResult:
        if not isinstance(transition, IncidentTransition):
            raise OutboxError("a versioned synthetic incident transition is required")
        identity = _validated_scope(trusted_scope, caller_scope_claims)
        if transition.scope_identity != identity:
            raise ScopeAuthorizationError("source transition scope differs from separate trusted fixture scope")
        timestamp = _utc(now, "now")
        if timestamp < transition.occurred_at:
            raise OutboxError("handoff receipt time precedes the source transition")
        allowed_faults = {None, "after_handoff_row", "after_first_notification", "before_handoff_commit"}
        if fault_at not in allowed_faults:
            raise OutboxError("unknown test-only rollback fault point")
        scope_json = _scope_text(identity)
        payload = _transition_payload(transition)
        payload_json = _canonical_text(payload)
        content_sha = _sha256(payload_json.encode("utf-8"))
        conflict = False
        result: HandoffResult | None = None
        with self._connection() as connection:
            with _write_transaction(connection):
                existing = connection.execute(
                    "SELECT * FROM transition_handoff WHERE scope_json=? AND transition_id=?",
                    (scope_json, transition.transition_id),
                ).fetchone()
                if existing is not None:
                    pending, suppressed = self._verify_handoff(connection, existing)
                    if (existing["content_sha256"] != content_sha
                            or existing["payload_json"] != payload_json):
                        self._append_handoff_attempt(
                            connection, scope_json=scope_json, transition_id=transition.transition_id,
                            now=timestamp, disposition="CONFLICT", content_sha256=content_sha,
                            notification_count=0,
                        )
                        self._audit(
                            connection, scope_json=scope_json, actor_id="system-fixture-handoff",
                            action="HANDOFF_CONFLICT", object_type="transition",
                            object_id=transition.transition_id, occurred_at=timestamp,
                            details={"attempted_content_sha256": content_sha,
                                     "stored_content_sha256": existing["content_sha256"]},
                        )
                        conflict = True
                    else:
                        disposition = "RECONCILED" if reconcile else "REPLAY_SUPPRESSED"
                        self._append_handoff_attempt(
                            connection, scope_json=scope_json, transition_id=transition.transition_id,
                            now=timestamp, disposition=disposition, content_sha256=content_sha,
                            notification_count=int(existing["notification_count"]),
                        )
                        self._audit(
                            connection, scope_json=scope_json, actor_id="system-fixture-handoff",
                            action="HANDOFF_RECONCILED" if reconcile else "HANDOFF_REPLAY_SUPPRESSED",
                            object_type="transition", object_id=transition.transition_id,
                            occurred_at=timestamp,
                            details={"content_sha256": content_sha,
                                     "notification_count": int(existing["notification_count"]),
                                     "pending_count": pending, "suppressed_count": suppressed},
                        )
                        result = HandoffResult(
                            transition.transition_id, _scope_hash(scope_json), disposition,
                            False, True, reconcile, int(existing["notification_count"]),
                            pending, suppressed, content_sha,
                        )
                else:
                    recipients = connection.execute(
                        """SELECT r.recipient_id,r.destination_ref,r.channels_json,p.enabled,p.channels_json AS pref_channels,
                                  m.muted_until
                           FROM recipient AS r
                           JOIN recipient_preferences AS p
                             ON p.scope_json=r.scope_json AND p.recipient_id=r.recipient_id
                           LEFT JOIN synthetic_mute AS m
                             ON m.scope_json=r.scope_json AND m.recipient_id=r.recipient_id
                           WHERE r.scope_json=? AND r.status='ACTIVE'
                           ORDER BY r.recipient_id""",
                        (scope_json,),
                    ).fetchall()
                    plans: list[dict[str, Any]] = []
                    for recipient in recipients:
                        recipient_id = recipient["recipient_id"]
                        if not self._active_receive_grant(connection, scope_json, recipient_id):
                            continue
                        registered_channels = json.loads(recipient["channels_json"])
                        preference_channels = set(json.loads(recipient["pref_channels"]))
                        muted = recipient["muted_until"] is not None and recipient["muted_until"] > timestamp
                        for channel in registered_channels:
                            reason = None
                            if not recipient["enabled"]:
                                reason = "PREFERENCES_DISABLED"
                            elif channel not in preference_channels:
                                reason = "CHANNEL_NOT_ENABLED"
                            elif muted:
                                reason = "SYNTHETIC_MUTED"
                            state = "SUPPRESSED" if reason else "PENDING"
                            notification_id = _notification_id(scope_json, transition.transition_id,
                                                               recipient_id, channel)
                            plans.append({
                                "notification_id": notification_id,
                                "recipient_id": recipient_id,
                                "destination_ref": recipient["destination_ref"],
                                "channel": channel,
                                "state": state,
                                "reason": reason,
                            })
                    plans.sort(key=lambda item: (item["recipient_id"], item["channel"]))
                    manifest = [
                        {
                            "notification_id": plan["notification_id"],
                            "recipient_id": plan["recipient_id"],
                            "channel": plan["channel"],
                            "destination_sha256": _sha256(plan["destination_ref"].encode("utf-8")),
                        }
                        for plan in plans
                    ]
                    manifest_json = _canonical_text(manifest)
                    manifest_sha = _sha256(manifest_json.encode("utf-8"))
                    connection.execute(
                        """INSERT INTO transition_handoff(
                            scope_json,transition_id,source_event_id,incident_id,episode_id,action,
                            occurred_at,source_status,severity,payload_json,content_sha256,
                            recipient_manifest_json,recipient_manifest_sha256,notification_count,created_at
                        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (scope_json, transition.transition_id, transition.source_event_id,
                         transition.incident_id, transition.episode_id, transition.action,
                         transition.occurred_at, transition.status, transition.severity,
                         payload_json, content_sha, manifest_json, manifest_sha, len(plans), timestamp),
                    )
                    self._fault(fault_at, "after_handoff_row")
                    pending = 0
                    suppressed = 0
                    for index, plan in enumerate(plans):
                        connection.execute(
                            """INSERT INTO notification(
                                notification_id,scope_json,transition_id,recipient_id,destination_ref,channel,
                                state,suppression_reason,created_at,next_attempt_at,attempt_count,lease_generation,
                                lease_owner,lease_until,current_attempt_id,last_outcome,updated_at
                            ) VALUES(?,?,?,?,?,?,?,?,?,?,0,0,NULL,NULL,NULL,NULL,?)""",
                            (plan["notification_id"], scope_json, transition.transition_id,
                             plan["recipient_id"], plan["destination_ref"], plan["channel"],
                             plan["state"], plan["reason"], timestamp,
                             timestamp if plan["state"] == "PENDING" else None, timestamp),
                        )
                        if plan["state"] == "PENDING":
                            pending += 1
                        else:
                            suppressed += 1
                        if index == 0:
                            self._fault(fault_at, "after_first_notification")
                    self._append_handoff_attempt(
                        connection, scope_json=scope_json, transition_id=transition.transition_id,
                        now=timestamp, disposition="CREATED", content_sha256=content_sha,
                        notification_count=len(plans),
                    )
                    self._audit(
                        connection, scope_json=scope_json, actor_id="system-fixture-handoff",
                        action="TRANSITION_HANDED_OFF", object_type="transition",
                        object_id=transition.transition_id, occurred_at=timestamp,
                        details={"content_sha256": content_sha, "notification_count": len(plans),
                                 "pending_count": pending, "suppressed_count": suppressed,
                                 "manifest_sha256": manifest_sha},
                    )
                    self._fault(fault_at, "before_handoff_commit")
                    result = HandoffResult(
                        transition.transition_id, _scope_hash(scope_json), "CREATED",
                        True, False, False, len(plans), pending, suppressed, content_sha,
                    )
        if conflict:
            raise TransitionConflict("transition identity conflicts with immutable scoped handoff content")
        if result is None:
            raise RuntimeError("CP03 handoff transaction completed without a result")
        return result

    def _suppress_ineligible_claim(
        self,
        connection: sqlite3.Connection,
        notification: sqlite3.Row,
        *, now: str, reason: str,
    ) -> None:
        connection.execute(
            """UPDATE notification SET state='SUPPRESSED',suppression_reason=?,updated_at=?,
               lease_generation=lease_generation+1,lease_owner=NULL,lease_until=NULL,current_attempt_id=NULL,
               next_attempt_at=NULL WHERE notification_id=?""",
            (reason, now, notification["notification_id"]),
        )

    def claim_due(
        self,
        worker_id: str,
        *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
        now: str,
        limit: int = 10,
        lease_seconds: int = DEFAULT_LEASE_SECONDS,
    ) -> tuple[NotificationClaim, ...]:
        identity = _validated_scope(trusted_scope, caller_scope_claims)
        if not isinstance(worker_id, str) or not _WORKER_RE.fullmatch(worker_id):
            raise OutboxError("worker must use a synthetic fixture identifier")
        timestamp = _utc(now, "now")
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= MAX_CLAIM_BATCH:
            raise OutboxError("claim limit is outside the versioned synthetic bound")
        if not isinstance(lease_seconds, int) or isinstance(lease_seconds, bool) or not 1 <= lease_seconds <= 300:
            raise OutboxError("lease duration is outside the versioned synthetic bound")
        lease_until = _plus_seconds(timestamp, lease_seconds)
        scope_json = _scope_text(identity)
        claims: list[NotificationClaim] = []
        with self._connection() as connection:
            with _write_transaction(connection):
                rows = connection.execute(
                    """SELECT n.* FROM notification AS n
                       WHERE n.scope_json=? AND (
                         (n.state IN ('PENDING','RETRY_WAIT') AND n.next_attempt_at<=?) OR
                         (n.state='LEASED' AND n.lease_until<=?)
                       )
                       ORDER BY n.created_at,n.notification_id LIMIT ?""",
                    (scope_json, timestamp, timestamp, limit),
                ).fetchall()
                for row in rows:
                    if row["state"] == "LEASED":
                        prior = connection.execute(
                            "SELECT * FROM delivery_attempt WHERE attempt_id=?",
                            (row["current_attempt_id"],),
                        ).fetchone()
                        if prior is None or prior["completed_at"] is not None:
                            raise HandoffIntegrityError("expired lease has no open durable attempt")
                        was_dispatch_authorized = prior["dispatch_authorized_at"] is not None
                        closure = self._close_leased_attempt(
                            connection, row, now=timestamp,
                            reason=("LEASE_EXPIRED_AFTER_DISPATCH_AUTHORIZATION"
                                    if was_dispatch_authorized else "LEASE_EXPIRED_BEFORE_DISPATCH"),
                            actor_id="system-fixture-lease-reaper",
                        )
                        if closure is not None and closure[0] == "uncertain_post_dispatch":
                            connection.execute(
                                """UPDATE notification SET state='UNKNOWN',suppression_reason='LEASE_EXPIRED_UNCERTAIN',
                                   lease_owner=NULL,lease_until=NULL,current_attempt_id=NULL,next_attempt_at=NULL,
                                   last_outcome='unknown',updated_at=? WHERE notification_id=?""",
                                (timestamp, row["notification_id"]),
                            )
                            continue
                    recipient = connection.execute(
                        """SELECT r.status,p.enabled,p.channels_json,m.muted_until
                           FROM recipient AS r
                           JOIN recipient_preferences AS p
                             ON p.scope_json=r.scope_json AND p.recipient_id=r.recipient_id
                           LEFT JOIN synthetic_mute AS m
                             ON m.scope_json=r.scope_json AND m.recipient_id=r.recipient_id
                           WHERE r.scope_json=? AND r.recipient_id=?""",
                        (scope_json, row["recipient_id"]),
                    ).fetchone()
                    reason = None
                    if recipient is None or recipient["status"] != "ACTIVE":
                        reason = "RECIPIENT_REVOKED"
                    elif not self._active_receive_grant(connection, scope_json, row["recipient_id"]):
                        reason = "RECIPIENT_AUTHORIZATION_REVOKED"
                    elif not recipient["enabled"]:
                        reason = "PREFERENCES_DISABLED"
                    elif row["channel"] not in json.loads(recipient["channels_json"]):
                        reason = "CHANNEL_NOT_ENABLED"
                    elif recipient["muted_until"] is not None and recipient["muted_until"] > timestamp:
                        reason = "SYNTHETIC_MUTED"
                    if reason:
                        self._suppress_ineligible_claim(connection, row, now=timestamp, reason=reason)
                        continue
                    attempt_no = int(row["attempt_count"]) + 1
                    if attempt_no > MAX_ATTEMPTS:
                        connection.execute(
                            """UPDATE notification SET state='FAILED',suppression_reason='MAX_ATTEMPTS',
                               lease_owner=NULL,lease_until=NULL,current_attempt_id=NULL,next_attempt_at=NULL,
                               updated_at=? WHERE notification_id=?""",
                            (timestamp, row["notification_id"]),
                        )
                        continue
                    generation = int(row["lease_generation"]) + 1
                    attempt_id = _attempt_id(row["notification_id"], generation, worker_id, timestamp)
                    token = _lease_token(row["notification_id"], generation, worker_id, timestamp)
                    token_hash = _sha256(token.encode("ascii"))
                    connection.execute(
                        """INSERT INTO delivery_attempt(
                            attempt_id,notification_id,scope_json,attempt_no,lease_generation,worker_id,
                            lease_token_sha256,claimed_at,lease_until,completed_at,outcome,receipt_id
                        ) VALUES(?,?,?,?,?,?,?,?,?,NULL,NULL,NULL)""",
                        (attempt_id, row["notification_id"], scope_json, attempt_no, generation,
                         worker_id, token_hash, timestamp, lease_until),
                    )
                    connection.execute(
                        """UPDATE notification SET state='LEASED',suppression_reason=NULL,
                           attempt_count=?,lease_generation=?,lease_owner=?,lease_until=?,current_attempt_id=?,
                           next_attempt_at=NULL,updated_at=? WHERE notification_id=?""",
                        (attempt_no, generation, worker_id, lease_until, attempt_id,
                         timestamp, row["notification_id"]),
                    )
                    self._audit(
                        connection, scope_json=scope_json, actor_id=worker_id,
                        action="WORKER_CLAIMED", object_type="notification",
                        object_id=row["notification_id"], occurred_at=timestamp,
                        details={"attempt_id": attempt_id, "attempt_no": attempt_no,
                                 "lease_generation": generation, "lease_until": lease_until},
                    )
                    claims.append(NotificationClaim(
                        row["notification_id"], row["transition_id"], row["recipient_id"],
                        row["channel"], row["destination_ref"], _scope_hash(scope_json),
                        worker_id, attempt_id, attempt_no, generation, token, lease_until, timestamp,
                    ))
        return tuple(claims)

    @staticmethod
    def _verify_claim_attempt(
        connection: sqlite3.Connection,
        claim: NotificationClaim,
        scope_json: str,
    ) -> tuple[sqlite3.Row, sqlite3.Row]:
        attempt = connection.execute(
            "SELECT * FROM delivery_attempt WHERE attempt_id=? AND notification_id=? AND scope_json=?",
            (claim.attempt_id, claim.notification_id, scope_json),
        ).fetchone()
        notification = connection.execute(
            "SELECT * FROM notification WHERE notification_id=? AND scope_json=?",
            (claim.notification_id, scope_json),
        ).fetchone()
        if attempt is None or notification is None:
            raise StaleLeaseError("worker claim is not present in this scope")
        expected_token_hash = _sha256(claim.lease_token.encode("ascii", "strict"))
        if (attempt["worker_id"] != claim.worker_id
                or attempt["attempt_no"] != claim.attempt_no
                or attempt["lease_generation"] != claim.lease_generation
                or attempt["lease_token_sha256"] != expected_token_hash
                or attempt["lease_until"] != claim.lease_until
                or attempt["claimed_at"] != claim.claimed_at
                or notification["destination_ref"] != claim.destination_ref
                or notification["channel"] != claim.channel
                or notification["recipient_id"] != claim.recipient_id
                or notification["transition_id"] != claim.transition_id
                or claim.scope_sha256 != _scope_hash(scope_json)):
            raise StaleLeaseError("worker claim binding does not match the durable attempt")
        return attempt, notification

    def authorize_synthetic_dispatch(
        self,
        claim: NotificationClaim,
        *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
        authorized_at: str,
    ) -> str:
        """Record the synthetic dispatch linearization point; this method sends nothing."""
        identity = _validated_scope(trusted_scope, caller_scope_claims)
        if not isinstance(claim, NotificationClaim):
            raise StaleLeaseError("a durable synthetic worker claim is required")
        timestamp = _utc(authorized_at, "authorized_at")
        scope_json = _scope_text(identity)
        refusal: str | None = None
        with self._connection() as connection:
            with _write_transaction(connection):
                attempt, notification = self._verify_claim_attempt(connection, claim, scope_json)
                previous = attempt["dispatch_authorized_at"]
                if previous is not None:
                    if previous == timestamp:
                        return previous
                    raise ProviderOutcomeConflict("attempt dispatch authorization is immutable")
                if (attempt["completed_at"] is not None
                        or notification["state"] != "LEASED"
                        or notification["current_attempt_id"] != claim.attempt_id
                        or notification["lease_generation"] != claim.lease_generation
                        or notification["lease_owner"] != claim.worker_id
                        or notification["lease_until"] != claim.lease_until
                        or timestamp < attempt["claimed_at"]
                        or timestamp >= attempt["lease_until"]):
                    raise StaleLeaseError("dispatch authorization is outside the live claim's time fence")
                recipient = connection.execute(
                    """SELECT r.status,p.enabled,p.channels_json,m.muted_until
                       FROM recipient AS r
                       JOIN recipient_preferences AS p
                         ON p.scope_json=r.scope_json AND p.recipient_id=r.recipient_id
                       LEFT JOIN synthetic_mute AS m
                         ON m.scope_json=r.scope_json AND m.recipient_id=r.recipient_id
                       WHERE r.scope_json=? AND r.recipient_id=?""",
                    (scope_json, claim.recipient_id),
                ).fetchone()
                if recipient is None or recipient["status"] != "ACTIVE":
                    refusal = "RECIPIENT_REVOKED"
                elif not self._active_receive_grant(connection, scope_json, claim.recipient_id):
                    refusal = "RECIPIENT_AUTHORIZATION_REVOKED"
                elif not recipient["enabled"]:
                    refusal = "PREFERENCES_DISABLED"
                elif claim.channel not in json.loads(recipient["channels_json"]):
                    refusal = "CHANNEL_NOT_ENABLED"
                elif recipient["muted_until"] is not None and recipient["muted_until"] > timestamp:
                    refusal = "SYNTHETIC_MUTED"
                if refusal is not None:
                    self._suppress_open_notifications(
                        connection, scope_json=scope_json, recipient_id=claim.recipient_id,
                        now=timestamp, reason=refusal,
                    )
                else:
                    connection.execute(
                        "UPDATE delivery_attempt SET dispatch_authorized_at=? WHERE attempt_id=?",
                        (timestamp, claim.attempt_id),
                    )
                    self._audit(
                        connection, scope_json=scope_json, actor_id=claim.worker_id,
                        action="SYNTHETIC_DISPATCH_AUTHORIZED", object_type="attempt",
                        object_id=claim.attempt_id, occurred_at=timestamp,
                        details={"notification_id": claim.notification_id,
                                 "lease_generation": claim.lease_generation,
                                 "dispatch_linearization": "SYNTHETIC_PRE_EXTERNAL_IO_ONLY",
                                 "external_dispatch_performed": False},
                    )
        if refusal is not None:
            raise StaleLeaseError(f"synthetic dispatch refused before linearization: {refusal}")
        return timestamp

    @staticmethod
    def _receipt_from_row(row: sqlite3.Row) -> ReceiptRecord:
        try:
            payload = json.loads(row["receipt_json"])
            encoded = _canonical(payload)
        except (TypeError, json.JSONDecodeError) as exc:
            raise HandoffIntegrityError("synthetic provider receipt JSON is invalid") from exc
        if (not isinstance(payload, Mapping)
                or encoded.decode("utf-8") != row["receipt_json"]
                or _sha256(encoded) != row["receipt_sha256"]):
            raise HandoffIntegrityError("synthetic provider receipt digest or payload shape does not match")
        expected = {
            "receipt_id": row["receipt_id"],
            "attempt_id": row["attempt_id"],
            "notification_id": row["notification_id"],
            "destination_ref": row["destination_ref"],
            "scope_sha256": _scope_hash(row["scope_json"]),
            "outcome": row["outcome"],
            "reported_at": row["reported_at"],
        }
        if (any(payload.get(key) != value for key, value in expected.items())
                or payload.get("schema") != RECEIPT_SCHEMA_VERSION
                or payload.get("provider") != "synthetic-provider/1"
                or payload.get("synthetic") is not True
                or payload.get("delivery_confirmed") is not False):
            raise HandoffIntegrityError("synthetic receipt attempt, destination, scope, or provider-state binding is inconsistent")
        return ReceiptRecord(
            row["receipt_id"], payload["schema"], row["attempt_id"], row["notification_id"],
            row["destination_ref"], _scope_hash(row["scope_json"]), row["outcome"],
            row["reported_at"], payload["provider"], row["receipt_sha256"],
            bool(payload["synthetic"]), bool(payload["delivery_confirmed"]),
        )

    def record_provider_outcome(
        self,
        claim: NotificationClaim,
        outcome: str,
        *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
        reported_at: str,
    ) -> ReceiptRecord:
        identity = _validated_scope(trusted_scope, caller_scope_claims)
        if not isinstance(claim, NotificationClaim) or outcome not in PROVIDER_OUTCOMES:
            raise ProviderOutcomeConflict("synthetic provider outcome or claim is unsupported")
        timestamp = _utc(reported_at, "reported_at")
        scope_json = _scope_text(identity)
        receipt: ReceiptRecord | None = None
        with self._connection() as connection:
            with _write_transaction(connection):
                attempt, notification = self._verify_claim_attempt(connection, claim, scope_json)
                existing = connection.execute(
                    "SELECT * FROM provider_receipt WHERE attempt_id=?",
                    (claim.attempt_id,),
                ).fetchone()
                if existing is not None:
                    old_receipt = self._receipt_from_row(existing)
                    if old_receipt.outcome == outcome and old_receipt.reported_at == timestamp:
                        return old_receipt
                    raise ProviderOutcomeConflict("attempt already has a different immutable synthetic receipt")
                if (attempt["completed_at"] is not None or notification["state"] != "LEASED"
                        or notification["current_attempt_id"] != claim.attempt_id
                        or notification["lease_generation"] != claim.lease_generation
                        or notification["lease_owner"] != claim.worker_id
                        or notification["lease_until"] != claim.lease_until
                        or timestamp < attempt["claimed_at"]
                        or attempt["dispatch_authorized_at"] is None
                        or timestamp < attempt["dispatch_authorized_at"]
                        or timestamp >= claim.lease_until):
                    raise StaleLeaseError("synthetic result is outside the claim/dispatch/lease time fence")
                receipt_material = {
                    "schema": RECEIPT_SCHEMA_VERSION,
                    "attempt_id": claim.attempt_id,
                    "notification_id": claim.notification_id,
                    "destination_ref": notification["destination_ref"],
                    "scope_sha256": _scope_hash(scope_json),
                    "outcome": outcome,
                    "reported_at": timestamp,
                    "provider": "synthetic-provider/1",
                    "synthetic": True,
                    "delivery_confirmed": False,
                }
                receipt_id = "p7rcpt-" + _digest(receipt_material)
                receipt_payload = dict(receipt_material, receipt_id=receipt_id)
                receipt_json = _canonical_text(receipt_payload)
                receipt_sha = _sha256(receipt_json.encode("utf-8"))
                connection.execute(
                    """INSERT INTO provider_receipt(
                        receipt_id,attempt_id,notification_id,scope_json,destination_ref,outcome,
                        reported_at,receipt_json,receipt_sha256
                    ) VALUES(?,?,?,?,?,?,?,?,?)""",
                    (receipt_id, claim.attempt_id, claim.notification_id, scope_json,
                     notification["destination_ref"], outcome, timestamp, receipt_json, receipt_sha),
                )
                connection.execute(
                    """UPDATE delivery_attempt SET completed_at=?,outcome=?,closure_class='provider_result',
                       close_reason=?,receipt_id=? WHERE attempt_id=?""",
                    (timestamp, outcome, f"PROVIDER_RESULT_{outcome.upper()}", receipt_id, claim.attempt_id),
                )
                if outcome == "accepted":
                    state = "PROVIDER_ACCEPTED"
                    reason = None
                    next_attempt = None
                elif outcome == "retryable_failure":
                    if claim.attempt_no < MAX_ATTEMPTS:
                        state = "RETRY_WAIT"
                        reason = "RETRYABLE_SYNTHETIC_FAILURE"
                        delay = RETRY_BACKOFF_SECONDS[claim.attempt_no - 1]
                        next_attempt = _plus_seconds(timestamp, delay)
                    else:
                        state = "FAILED"
                        reason = "MAX_ATTEMPTS_EXHAUSTED"
                        next_attempt = None
                elif outcome == "permanent_failure":
                    state = "FAILED"
                    reason = "PERMANENT_SYNTHETIC_FAILURE"
                    next_attempt = None
                else:
                    state = "UNKNOWN"
                    reason = "SYNTHETIC_PROVIDER_OUTCOME_UNKNOWN"
                    next_attempt = None
                connection.execute(
                    """UPDATE notification SET state=?,suppression_reason=?,next_attempt_at=?,
                       lease_owner=NULL,lease_until=NULL,current_attempt_id=NULL,last_outcome=?,updated_at=?
                       WHERE notification_id=?""",
                    (state, reason, next_attempt, outcome, timestamp, claim.notification_id),
                )
                self._audit(
                    connection, scope_json=scope_json, actor_id=claim.worker_id,
                    action="SYNTHETIC_PROVIDER_OUTCOME_RECORDED", object_type="attempt",
                    object_id=claim.attempt_id, occurred_at=timestamp,
                    details={"notification_id": claim.notification_id, "outcome": outcome,
                             "receipt_id": receipt_id, "receipt_sha256": receipt_sha,
                             "notification_state": state, "delivery_confirmed": False},
                )
                receipt_row = connection.execute(
                    "SELECT * FROM provider_receipt WHERE receipt_id=?", (receipt_id,),
                ).fetchone()
                receipt = self._receipt_from_row(receipt_row)
        if receipt is None:
            raise RuntimeError("CP03 provider result transaction completed without a receipt")
        return receipt

    @staticmethod
    def _confirmation_payload(evidence: SyntheticDeliveryConfirmation) -> dict[str, Any]:
        return {
            "schema_version": evidence.schema_version,
            "evidence_id": evidence.evidence_id,
            "notification_id": evidence.notification_id,
            "attempt_id": evidence.attempt_id,
            "destination_ref": evidence.destination_ref,
            "channel": evidence.channel,
            "scope_sha256": evidence.scope_sha256,
            "prior_receipt_id": evidence.prior_receipt_id,
            "prior_receipt_sha256": evidence.prior_receipt_sha256,
            "prior_provider_state": evidence.prior_provider_state,
            "observed_at": evidence.observed_at,
            "eligibility": evidence.eligibility,
            "evidence_source": evidence.evidence_source,
            "synthetic": evidence.synthetic,
            "provenance": evidence.provenance,
        }

    @staticmethod
    def _confirmation_from_row(row: sqlite3.Row) -> DeliveryConfirmationRecord:
        try:
            evidence = json.loads(row["evidence_json"])
            encoded = _canonical(evidence)
        except (TypeError, json.JSONDecodeError) as exc:
            raise HandoffIntegrityError("stored synthetic delivery confirmation JSON is invalid") from exc
        if (not isinstance(evidence, Mapping)
                or encoded.decode("utf-8") != row["evidence_json"]
                or _sha256(encoded) != row["evidence_sha256"]):
            raise HandoffIntegrityError("stored synthetic delivery confirmation digest or payload shape does not match")
        expected = {
            "schema_version": row["schema_version"],
            "evidence_id": row["evidence_id"],
            "notification_id": row["notification_id"],
            "attempt_id": row["attempt_id"],
            "destination_ref": row["destination_ref"],
            "channel": row["channel"],
            "scope_sha256": _scope_hash(row["scope_json"]),
            "prior_receipt_id": row["prior_receipt_id"],
            "prior_receipt_sha256": row["prior_receipt_sha256"],
            "prior_provider_state": row["prior_provider_state"],
            "observed_at": row["observed_at"],
            "eligibility": "ELIGIBLE_SYNTHETIC_FIXTURE",
            "evidence_source": DELIVERY_CONFIRMATION_SOURCE,
            "synthetic": True,
            "provenance": "synthetic_fixture",
        }
        expected_id = _confirmation_evidence_id(
            notification_id=row["notification_id"], attempt_id=row["attempt_id"],
            destination_ref=row["destination_ref"], channel=row["channel"],
            scope_sha256=_scope_hash(row["scope_json"]),
            prior_receipt_id=row["prior_receipt_id"],
            prior_receipt_sha256=row["prior_receipt_sha256"],
            prior_provider_state=row["prior_provider_state"], observed_at=row["observed_at"],
        )
        if (any(evidence.get(key) != value for key, value in expected.items())
                or row["schema_version"] != DELIVERY_CONFIRMATION_SCHEMA_VERSION
                or row["evidence_id"] != expected_id):
            raise HandoffIntegrityError("confirmation content differs from its durable attempt and receipt binding")
        return DeliveryConfirmationRecord(
            row["evidence_id"], row["schema_version"], row["notification_id"],
            row["attempt_id"], row["destination_ref"], row["channel"],
            _scope_hash(row["scope_json"]), row["prior_receipt_id"],
            row["prior_receipt_sha256"], row["prior_provider_state"],
            row["observed_at"], row["evidence_sha256"],
        )

    def confirm_synthetic_delivery(
        self,
        claim: NotificationClaim,
        evidence: SyntheticDeliveryConfirmation,
        *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
    ) -> DeliveryConfirmationRecord:
        """Record eligible synthetic receipt-visibility evidence after provider acceptance.

        `DELIVERED` means only that this isolated fixture accepted matching,
        versioned synthetic confirmation evidence. It is not a real device receipt,
        read/open event, FCM result, or production delivery assertion.
        """
        identity = _validated_scope(trusted_scope, caller_scope_claims)
        if not isinstance(claim, NotificationClaim) or not isinstance(evidence, SyntheticDeliveryConfirmation):
            raise DeliveryConfirmationRefused("claim and versioned synthetic confirmation evidence are required")
        scope_json = _scope_text(identity)
        payload = self._confirmation_payload(evidence)
        evidence_json = _canonical_text(payload)
        evidence_sha = _sha256(evidence_json.encode("utf-8"))
        record: DeliveryConfirmationRecord | None = None
        with self._connection() as connection:
            with _write_transaction(connection):
                attempt, notification = self._verify_claim_attempt(connection, claim, scope_json)
                receipt_row = connection.execute(
                    "SELECT * FROM provider_receipt WHERE attempt_id=? AND notification_id=? AND scope_json=?",
                    (claim.attempt_id, claim.notification_id, scope_json),
                ).fetchone()
                if receipt_row is None:
                    raise DeliveryConfirmationRefused("confirmation requires a durable scoped provider acknowledgement")
                receipt = self._receipt_from_row(receipt_row)
                binding = {
                    "notification_id": claim.notification_id,
                    "attempt_id": claim.attempt_id,
                    "destination_ref": claim.destination_ref,
                    "channel": claim.channel,
                    "scope_sha256": _scope_hash(scope_json),
                    "prior_receipt_id": receipt.receipt_id,
                    "prior_receipt_sha256": receipt.receipt_sha256,
                    "prior_provider_state": "PROVIDER_ACCEPTED",
                }
                if any(getattr(evidence, key) != value for key, value in binding.items()):
                    raise DeliveryConfirmationRefused("confirmation evidence is foreign or conflicts with its prior provider state")
                expected_evidence_id = _confirmation_evidence_id(
                    notification_id=evidence.notification_id,
                    attempt_id=evidence.attempt_id,
                    destination_ref=evidence.destination_ref,
                    channel=evidence.channel,
                    scope_sha256=evidence.scope_sha256,
                    prior_receipt_id=evidence.prior_receipt_id,
                    prior_receipt_sha256=evidence.prior_receipt_sha256,
                    prior_provider_state=evidence.prior_provider_state,
                    observed_at=evidence.observed_at,
                )
                if evidence.evidence_id != expected_evidence_id:
                    raise DeliveryConfirmationRefused("synthetic confirmation evidence identity is not bound to its content")
                existing = connection.execute(
                    "SELECT * FROM delivery_confirmation WHERE attempt_id=?",
                    (claim.attempt_id,),
                ).fetchone()
                if existing is not None:
                    old = self._confirmation_from_row(existing)
                    if old.evidence_sha256 == evidence_sha and existing["evidence_json"] == evidence_json:
                        return old
                    raise DeliveryConfirmationConflict("attempt already has different immutable confirmation evidence")
                same_id = connection.execute(
                    "SELECT * FROM delivery_confirmation WHERE scope_json=? AND evidence_id=?",
                    (scope_json, evidence.evidence_id),
                ).fetchone()
                if same_id is not None:
                    raise DeliveryConfirmationConflict("confirmation evidence identity is already bound to another attempt")
                if (receipt.outcome != "accepted"
                        or attempt["outcome"] != "accepted"
                        or attempt["closure_class"] != "provider_result"
                        or notification["state"] != "PROVIDER_ACCEPTED"
                        or notification["last_outcome"] != "accepted"):
                    raise DeliveryConfirmationRefused("only the prior accepted provider state is eligible for confirmation")
                if evidence.observed_at < receipt.reported_at:
                    raise DeliveryConfirmationRefused("confirmation evidence predates its provider acknowledgement")
                connection.execute(
                    """INSERT INTO delivery_confirmation(
                        evidence_id,schema_version,notification_id,attempt_id,scope_json,
                        destination_ref,channel,prior_receipt_id,prior_receipt_sha256,
                        prior_provider_state,observed_at,evidence_json,evidence_sha256
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (evidence.evidence_id, evidence.schema_version, claim.notification_id,
                     claim.attempt_id, scope_json, evidence.destination_ref, evidence.channel,
                     evidence.prior_receipt_id, evidence.prior_receipt_sha256,
                     evidence.prior_provider_state, evidence.observed_at, evidence_json, evidence_sha),
                )
                connection.execute(
                    """UPDATE notification SET state='DELIVERED',suppression_reason=NULL,
                       next_attempt_at=NULL,updated_at=? WHERE notification_id=?""",
                    (evidence.observed_at, claim.notification_id),
                )
                self._audit(
                    connection, scope_json=scope_json, actor_id="system-fixture-confirmation",
                    action="SYNTHETIC_DELIVERY_CONFIRMED", object_type="notification",
                    object_id=claim.notification_id, occurred_at=evidence.observed_at,
                    details={"attempt_id": claim.attempt_id,
                             "evidence_id": evidence.evidence_id,
                             "evidence_sha256": evidence_sha,
                             "prior_receipt_id": receipt.receipt_id,
                             "source": DELIVERY_CONFIRMATION_SOURCE,
                             "synthetic_only": True,
                             "real_device_receipt_claimed": False},
                )
                saved = connection.execute(
                    "SELECT * FROM delivery_confirmation WHERE attempt_id=?", (claim.attempt_id,),
                ).fetchone()
                record = self._confirmation_from_row(saved)
        if record is None:
            raise RuntimeError("synthetic confirmation transaction completed without a record")
        return record

    def inspect_confirmations(
        self,
        *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
        notification_id: str | None = None,
    ) -> tuple[DeliveryConfirmationRecord, ...]:
        """Internal scoped fixture inspection only; not a recipient-facing read."""
        identity = _validated_scope(trusted_scope, caller_scope_claims)
        scope_json = _scope_text(identity)
        query = "SELECT * FROM delivery_confirmation WHERE scope_json=?"
        parameters: list[Any] = [scope_json]
        if notification_id is not None:
            _identifier(notification_id, "notification_id")
            query += " AND notification_id=?"
            parameters.append(notification_id)
        query += " ORDER BY confirmation_seq"
        with self._connection() as connection:
            rows = connection.execute(query, parameters).fetchall()
            return tuple(self._confirmation_from_row(row) for row in rows)

    def attempt_history(
        self,
        *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
        notification_id: str | None = None,
    ) -> tuple[Mapping[str, Any], ...]:
        """Internal scoped fixture inspection of claim, dispatch, and closure history."""
        identity = _validated_scope(trusted_scope, caller_scope_claims)
        scope_json = _scope_text(identity)
        query = "SELECT * FROM delivery_attempt WHERE scope_json=?"
        parameters: list[Any] = [scope_json]
        if notification_id is not None:
            _identifier(notification_id, "notification_id")
            query += " AND notification_id=?"
            parameters.append(notification_id)
        query += " ORDER BY claimed_at,attempt_no,attempt_id"
        with self._connection() as connection:
            rows = connection.execute(query, parameters).fetchall()
            return tuple({
                "attempt_id": row["attempt_id"],
                "notification_id": row["notification_id"],
                "attempt_no": int(row["attempt_no"]),
                "lease_generation": int(row["lease_generation"]),
                "worker_id": row["worker_id"],
                "claimed_at": row["claimed_at"],
                "lease_until": row["lease_until"],
                "dispatch_authorized_at": row["dispatch_authorized_at"],
                "completed_at": row["completed_at"],
                "outcome": row["outcome"],
                "closure_class": row["closure_class"],
                "close_reason": row["close_reason"],
                "receipt_id": row["receipt_id"],
            } for row in rows)

    def inspect_notifications(
        self,
        *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
        recipient_id: str | None = None,
        limit: int = MAX_READ_LIMIT,
    ) -> tuple[NotificationView, ...]:
        """Internal scoped fixture inspection; use recipient reads for user access."""
        identity = _validated_scope(trusted_scope, caller_scope_claims)
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= MAX_READ_LIMIT:
            raise OutboxError("consumer read limit is outside the bounded range")
        scope_json = _scope_text(identity)
        query = """SELECT n.*,h.incident_id,h.episode_id FROM notification AS n
                   JOIN transition_handoff AS h
                     ON h.scope_json=n.scope_json AND h.transition_id=n.transition_id
                   WHERE n.scope_json=?"""
        parameters: list[Any] = [scope_json]
        if recipient_id is not None:
            _identifier(recipient_id, "recipient_id")
            query += " AND n.recipient_id=?"
            parameters.append(recipient_id)
        query += " ORDER BY n.created_at,n.notification_id LIMIT ?"
        parameters.append(limit)
        with self._connection() as connection:
            rows = connection.execute(query, parameters).fetchall()
            return tuple(NotificationView(
                row["notification_id"], row["transition_id"], row["incident_id"],
                row["episode_id"], row["recipient_id"], row["channel"], row["state"],
                row["suppression_reason"], row["created_at"], row["next_attempt_at"],
                int(row["attempt_count"]), int(row["lease_generation"]), row["last_outcome"],
            ) for row in rows)

    def inspect_notification(
        self,
        notification_id: str,
        *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
    ) -> NotificationView | None:
        """Internal scoped fixture lookup, separate from authorized recipient reads."""
        _identifier(notification_id, "notification_id")
        rows = self.inspect_notifications(
            trusted_scope=trusted_scope, caller_scope_claims=caller_scope_claims,
            limit=MAX_READ_LIMIT,
        )
        return next((item for item in rows if item.notification_id == notification_id), None)

    def inspect_receipts(
        self,
        *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
        notification_id: str | None = None,
        limit: int = MAX_READ_LIMIT,
    ) -> tuple[ReceiptRecord, ...]:
        """Internal scoped fixture receipt inspection; never a recipient-facing read."""
        identity = _validated_scope(trusted_scope, caller_scope_claims)
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= MAX_READ_LIMIT:
            raise OutboxError("receipt read limit is outside the bounded range")
        scope_json = _scope_text(identity)
        query = "SELECT * FROM provider_receipt WHERE scope_json=?"
        parameters: list[Any] = [scope_json]
        if notification_id is not None:
            _identifier(notification_id, "notification_id")
            query += " AND notification_id=?"
            parameters.append(notification_id)
        query += " ORDER BY reported_at,receipt_id LIMIT ?"
        parameters.append(limit)
        with self._connection() as connection:
            rows = connection.execute(query, parameters).fetchall()
            return tuple(self._receipt_from_row(row) for row in rows)

    @staticmethod
    def _require_recipient_read_grant(
        connection: sqlite3.Connection,
        *,
        scope_json: str,
        recipient_context: SyntheticRecipientContext,
    ) -> None:
        rows = connection.execute(
            """SELECT ra.permissions_json FROM recipient AS r
               JOIN recipient_authorization AS ra
                 ON ra.scope_json=r.scope_json AND ra.recipient_id=r.recipient_id
               WHERE r.scope_json=? AND r.recipient_id=? AND r.status='ACTIVE'
                 AND ra.principal_id=? AND ra.status='ACTIVE'""",
            (scope_json, recipient_context.recipient_id, recipient_context.principal_id),
        ).fetchall()
        if not any("read_notifications" in json.loads(row["permissions_json"]) for row in rows):
            raise RecipientError("recipient read authorization is unavailable")

    @staticmethod
    def _validated_recipient_scope(
        recipient_context: SyntheticRecipientContext,
        *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
    ) -> tuple[ScopeIdentity, str]:
        if not isinstance(recipient_context, SyntheticRecipientContext):
            raise RecipientError("separately supplied synthetic principal and recipient context is required")
        identity = _validated_scope(trusted_scope, caller_scope_claims)
        if recipient_context.scope_identity != identity:
            raise ScopeAuthorizationError("recipient context is not bound to the complete trusted scope")
        return identity, _scope_text(identity)

    def read_recipient_notifications(
        self,
        recipient_context: SyntheticRecipientContext,
        *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
        limit: int = MAX_READ_LIMIT,
    ) -> tuple[NotificationView, ...]:
        """Read only the explicitly bound recipient's notifications under an active grant."""
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= MAX_READ_LIMIT:
            raise OutboxError("recipient read limit is outside the bounded range")
        _, scope_json = self._validated_recipient_scope(
            recipient_context, trusted_scope=trusted_scope,
            caller_scope_claims=caller_scope_claims,
        )
        with self._connection() as connection:
            connection.execute("BEGIN")
            try:
                self._require_recipient_read_grant(
                    connection, scope_json=scope_json, recipient_context=recipient_context,
                )
                rows = connection.execute(
                    """SELECT n.*,h.incident_id,h.episode_id FROM notification AS n
                       JOIN transition_handoff AS h
                         ON h.scope_json=n.scope_json AND h.transition_id=n.transition_id
                       WHERE n.scope_json=? AND n.recipient_id=?
                       ORDER BY n.created_at,n.notification_id LIMIT ?""",
                    (scope_json, recipient_context.recipient_id, limit),
                ).fetchall()
                result = tuple(NotificationView(
                    row["notification_id"], row["transition_id"], row["incident_id"],
                    row["episode_id"], row["recipient_id"], row["channel"], row["state"],
                    row["suppression_reason"], row["created_at"], row["next_attempt_at"],
                    int(row["attempt_count"]), int(row["lease_generation"]), row["last_outcome"],
                ) for row in rows)
                connection.execute("COMMIT")
                return result
            except BaseException:
                if connection.in_transaction:
                    connection.execute("ROLLBACK")
                raise

    def read_recipient_notification(
        self,
        notification_id: str,
        recipient_context: SyntheticRecipientContext,
        *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
    ) -> NotificationView | None:
        """Read one item only if scope and recipient binding both match; unknown is `None`."""
        _identifier(notification_id, "notification_id")
        _, scope_json = self._validated_recipient_scope(
            recipient_context, trusted_scope=trusted_scope,
            caller_scope_claims=caller_scope_claims,
        )
        with self._connection() as connection:
            connection.execute("BEGIN")
            try:
                self._require_recipient_read_grant(
                    connection, scope_json=scope_json, recipient_context=recipient_context,
                )
                row = connection.execute(
                    """SELECT n.*,h.incident_id,h.episode_id FROM notification AS n
                       JOIN transition_handoff AS h
                         ON h.scope_json=n.scope_json AND h.transition_id=n.transition_id
                       WHERE n.scope_json=? AND n.recipient_id=? AND n.notification_id=?""",
                    (scope_json, recipient_context.recipient_id, notification_id),
                ).fetchone()
                result = None if row is None else NotificationView(
                    row["notification_id"], row["transition_id"], row["incident_id"],
                    row["episode_id"], row["recipient_id"], row["channel"], row["state"],
                    row["suppression_reason"], row["created_at"], row["next_attempt_at"],
                    int(row["attempt_count"]), int(row["lease_generation"]), row["last_outcome"],
                )
                connection.execute("COMMIT")
                return result
            except BaseException:
                if connection.in_transaction:
                    connection.execute("ROLLBACK")
                raise

    def read_recipient_receipts(
        self,
        recipient_context: SyntheticRecipientContext,
        *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
        notification_id: str | None = None,
        limit: int = MAX_READ_LIMIT,
    ) -> tuple[ReceiptRecord, ...]:
        """Read provider acknowledgements only for the explicitly granted recipient."""
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= MAX_READ_LIMIT:
            raise OutboxError("recipient receipt-read limit is outside the bounded range")
        _, scope_json = self._validated_recipient_scope(
            recipient_context, trusted_scope=trusted_scope,
            caller_scope_claims=caller_scope_claims,
        )
        query = """SELECT p.* FROM provider_receipt AS p
                   JOIN notification AS n
                     ON n.scope_json=p.scope_json AND n.notification_id=p.notification_id
                   WHERE p.scope_json=? AND n.recipient_id=?"""
        parameters: list[Any] = [scope_json, recipient_context.recipient_id]
        if notification_id is not None:
            _identifier(notification_id, "notification_id")
            query += " AND p.notification_id=?"
            parameters.append(notification_id)
        query += " ORDER BY p.reported_at,p.receipt_id LIMIT ?"
        parameters.append(limit)
        with self._connection() as connection:
            connection.execute("BEGIN")
            try:
                self._require_recipient_read_grant(
                    connection, scope_json=scope_json, recipient_context=recipient_context,
                )
                rows = connection.execute(query, parameters).fetchall()
                result = tuple(self._receipt_from_row(row) for row in rows)
                connection.execute("COMMIT")
                return result
            except BaseException:
                if connection.in_transaction:
                    connection.execute("ROLLBACK")
                raise

    def audit_history(
        self,
        *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
        limit: int = MAX_READ_LIMIT,
    ) -> tuple[Mapping[str, Any], ...]:
        identity = _validated_scope(trusted_scope, caller_scope_claims)
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= MAX_READ_LIMIT:
            raise OutboxError("audit read limit is outside the bounded range")
        scope_json = _scope_text(identity)
        with self._connection() as connection:
            rows = connection.execute(
                """SELECT * FROM outbox_audit WHERE scope_json=?
                   ORDER BY audit_seq LIMIT ?""",
                (scope_json, limit),
            ).fetchall()
            records = []
            for row in rows:
                details = json.loads(row["details_json"])
                if _canonical_text(details) != row["details_json"] or _sha256(row["details_json"].encode()) != row["details_sha256"]:
                    raise HandoffIntegrityError("scoped audit payload digest does not match")
                records.append({
                    "audit_id": f"aud-{int(row['audit_seq']):012d}",
                    "actor_id": row["actor_id"], "action": row["action"],
                    "object_type": row["object_type"], "object_id": row["object_id"],
                    "occurred_at": row["occurred_at"], "details": details,
                })
            return tuple(records)

    def handoff_attempt_history(
        self,
        *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
        transition_id: str | None = None,
    ) -> tuple[Mapping[str, Any], ...]:
        identity = _validated_scope(trusted_scope, caller_scope_claims)
        scope_json = _scope_text(identity)
        query = "SELECT * FROM handoff_attempt WHERE scope_json=?"
        parameters: list[Any] = [scope_json]
        if transition_id is not None:
            _identifier(transition_id, "transition_id")
            query += " AND transition_id=?"
            parameters.append(transition_id)
        query += " ORDER BY attempt_seq"
        with self._connection() as connection:
            rows = connection.execute(query, parameters).fetchall()
            return tuple({
                "attempt_id": f"hfa-{int(row['attempt_seq']):012d}",
                "transition_id": row["transition_id"], "attempted_at": row["attempted_at"],
                "disposition": row["disposition"],
                "attempted_content_sha256": row["attempted_content_sha256"],
                "notification_count": int(row["notification_count"]),
            } for row in rows)

    def counts(
        self,
        *,
        trusted_scope: TrustedScopeContext,
        caller_scope_claims: Mapping[str, Any],
    ) -> Mapping[str, int]:
        identity = _validated_scope(trusted_scope, caller_scope_claims)
        scope_json = _scope_text(identity)
        with self._connection() as connection:
            def count(query: str, params: tuple[Any, ...] = (scope_json,)) -> int:
                return int(connection.execute(query, params).fetchone()[0])
            return {
                "recipients": count("SELECT COUNT(*) FROM recipient WHERE scope_json=?"),
                "authorizations": count("SELECT COUNT(*) FROM recipient_authorization WHERE scope_json=?"),
                "handoffs": count("SELECT COUNT(*) FROM transition_handoff WHERE scope_json=?"),
                "handoff_attempts": count("SELECT COUNT(*) FROM handoff_attempt WHERE scope_json=?"),
                "notifications": count("SELECT COUNT(*) FROM notification WHERE scope_json=?"),
                "attempts": count("SELECT COUNT(*) FROM delivery_attempt WHERE scope_json=?"),
                "receipts": count("SELECT COUNT(*) FROM provider_receipt WHERE scope_json=?"),
                "confirmations": count("SELECT COUNT(*) FROM delivery_confirmation WHERE scope_json=?"),
                "audit": count("SELECT COUNT(*) FROM outbox_audit WHERE scope_json=?"),
            }


def make_transition_from_cp02_audit(
    audit: Mapping[str, Any],
    *,
    scope_identity: ScopeIdentity,
    status: str,
    severity: str,
) -> IncidentTransition:
    """Map one already scope-filtered CP02 audit record without opening its database.

    The caller must obtain `audit` through CP02's scoped audit-history API and
    separately supply `scope_identity` from the trusted synthetic context. This
    pure mapper does not prove source authority or cross-database atomicity.
    """
    if isinstance(audit, Mapping):
        value = audit.get
    else:
        value = lambda key: getattr(audit, key, None)
    required = ("audit_id", "event_id", "incident_id", "episode_id", "action", "simulation_at")
    if any(not isinstance(value(key), str) for key in required):
        raise OutboxError("scoped CP02 audit record is incomplete")
    return IncidentTransition(
        transition_id=value("audit_id"),
        source_event_id=value("event_id"),
        incident_id=value("incident_id"),
        episode_id=value("episode_id"),
        action=value("action"),
        occurred_at=value("simulation_at"),
        scope_identity=_validate_synthetic_identity(scope_identity),
        status=status,
        severity=severity,
        synthetic=True,
        provenance="synthetic_fixture",
    )
