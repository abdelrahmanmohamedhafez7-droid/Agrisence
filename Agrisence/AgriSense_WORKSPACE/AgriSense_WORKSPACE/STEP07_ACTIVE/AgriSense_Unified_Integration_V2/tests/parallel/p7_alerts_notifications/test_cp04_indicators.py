"""CP04 synthetic indicator and cross-lane contract controls.

All scope, time, health, incident, recipient, provider, and confirmation facts
are explicit fixtures. These tests exercise inert logical intent and proposed
DTO projections only; they never configure hardware or call a P2 route.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from scripts.parallel.p7_alerts_notifications.cp02_lifecycle import (
    CP02_FIXTURE_SOURCE_BLOB_SHA1,
    CP02_FIXTURE_SOURCE_REF,
    CP02_FIXTURE_SOURCE_VERSION,
    IncidentStore,
    ProducerEvidence,
    RECOVERY_EVIDENCE_SCHEMA_VERSION,
    RECOVERY_POLICY_VERSION,
    RecoveryEvidence,
    synthetic_actor_authorization,
    synthetic_simulation_context,
)
from scripts.parallel.p7_alerts_notifications.cp03_outbox import (
    IncidentTransition,
    NotificationOutbox,
    MAX_READ_LIMIT,
    make_synthetic_delivery_confirmation,
    synthetic_outbox_authorization,
    synthetic_recipient_context,
)
from scripts.parallel.p7_alerts_notifications.cp04_indicators import (
    CP02_TO_P2_SEVERITY_CANDIDATE,
    CP02_TO_P4_INDICATOR_CANDIDATE,
    CP03_TO_CANDIDATE_NOTIFICATION_STATES,
    MAX_SYNTHETIC_AUDIBLE_MUTE_SECONDS,
    CaptureDescriptorFixture,
    YELLOW_DURATION_SECONDS,
    AudibleMuteAuthorization,
    ClockRefused,
    HealthSnapshot,
    IndicatorStore,
    MuteConflict,
    MuteRefused,
    NotificationDeliveryProjection,
    P2ScopeBinding,
    P6ReceiptFixture,
    RequiredHealthPolicy,
    UploadAttemptEvidenceFixture,
    EvidenceRefused,
    P2ProjectionRefused,
    RecipientReadUnavailable,
    ScopeRefused,
    StoreSchemaError,
    assess_cp04_adoption,
    project_cp02_alert_to_p2,
    project_cp03_notification_state,
    read_recipient_notification_projections,
    validate_p2_ack_request,
    validate_p2_alert_item,
    validate_p2_preferences_request,
    validate_p2_resolve_request,
)
from scripts.parallel.p7_alerts_notifications.r1_seams import (
    ScopeIdentity,
    synthetic_scope_context,
)


CP02_BASE = datetime(2026, 12, 14, 10, 0, 0, tzinfo=timezone.utc)
CP03_BASE_TEXT = "2026-12-15T10:00:00Z"
CP03_BASE = datetime.strptime(CP03_BASE_TEXT, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def cp02_ts(seconds: int) -> str:
    return (CP02_BASE + timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")


def cp03_ts(seconds: int) -> str:
    return (CP03_BASE + timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")


def shift_utc(value: str, seconds: int) -> str:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return (parsed + timedelta(seconds=seconds)).isoformat(timespec="seconds").replace("+00:00", "Z")


def fixture_scope(suffix: str = "a") -> dict[str, str]:
    return {
        "tenant_id": f"tenant-fixture-{suffix}",
        "farm_id": f"farm-fixture-{suffix}",
        "plot_id": f"plot-fixture-{suffix}",
        "crop_id": f"crop-fixture-{suffix}",
        "device_id": f"device-fixture-{suffix}",
    }


class CP04IndicatorAndCrossLaneTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="p7-cp04-indicators-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.claims = fixture_scope()
        self.identity = ScopeIdentity.from_mapping(self.claims)
        self.trusted = synthetic_scope_context(self.identity, context_ref="fixture-scope-cp04")
        self.cp02 = IncidentStore(self.root / "incidents.sqlite3")
        self.indicators = IndicatorStore(
            self.root / "indicators.sqlite3", initialized_at=CP03_BASE_TEXT,
        )
        self.health_policy = RequiredHealthPolicy(
            policy_id="health-policy-fixture-cp04-standard",
            node_id=self.identity.device_id,
            scope_identity=self.identity,
            required_components=("camera", "inference", "lifecycle", "network", "outbox"),
            optional_components=("diagnostics",),
        )

    def _producer(self, event_id: str, *, state: str, family: str = "fixture.pump_result"):
        return ProducerEvidence(
            source_family=family,
            source_ref=CP02_FIXTURE_SOURCE_REF,
            source_version=CP02_FIXTURE_SOURCE_VERSION,
            source_blob_sha1=CP02_FIXTURE_SOURCE_BLOB_SHA1,
            source_record_id="record-pump-fixture-cp04",
            source_event_id=event_id,
            source_state=state,
            provenance="synthetic_fixture",
            synthetic=True,
        )

    def _open_incident(self, label: str = "cp04-open", *, escalated: bool = False):
        opened_event = f"event-{label}-open"
        resource_id = f"pump-{label}"
        result = self.cp02.admit_event(
            source=self._producer(opened_event, state="flow_fault"),
            caller_scope_claims=self.claims,
            trusted_simulation=synthetic_simulation_context(self.trusted, cp02_ts(3)),
            source_observed_at=cp02_ts(0), received_at=cp02_ts(1),
            processed_at=cp02_ts(2), resource_id=resource_id,
            mapping_id="cp02.fixture.no_flow.v1",
        )
        if result.decision != "INCIDENT_OPENED":
            raise AssertionError(f"CP02 fixture failed to open an incident: {result.decision}")
        if escalated:
            event_id = f"event-{label}-escalated"
            escalation = self.cp02.admit_event(
                source=self._producer(event_id, state="flow_fault"),
                caller_scope_claims=self.claims,
                trusted_simulation=synthetic_simulation_context(self.trusted, cp02_ts(8)),
                source_observed_at=cp02_ts(5), received_at=cp02_ts(6),
                processed_at=cp02_ts(7), resource_id=resource_id,
                mapping_id="cp02.fixture.no_flow_escalated.v1",
            )
            if escalation.decision != "SEVERITY_ESCALATED":
                raise AssertionError(f"CP02 fixture failed to escalate: {escalation.decision}")
        snapshot = self.cp02.get_incident(
            result.incident_id, result.episode_id, trusted_scope=self.trusted,
            caller_scope_claims=self.claims,
        )
        self.assertIsNotNone(snapshot)
        return snapshot

    def _resolve_incident(self, snapshot, *, label: str = "cp04-resolve"):
        event_id = f"event-{label}-recovery"
        evidence = RecoveryEvidence(
            evidence_id=f"recovery-evidence-{label}",
            schema_version=RECOVERY_EVIDENCE_SCHEMA_VERSION,
            target_incident_id=snapshot.incident_id,
            target_episode_id=snapshot.episode_id,
            resource_type="pump",
            resource_id=snapshot.resource_id,
            fault_code="NO_FLOW",
            source_event_id=event_id,
            observed_at=cp02_ts(10),
            evidence_state="clear",
            policy_version=RECOVERY_POLICY_VERSION,
            provenance="synthetic_fixture",
            synthetic=True,
        )
        result = self.cp02.admit_event(
            source=self._producer(event_id, state="confirmed"),
            caller_scope_claims=self.claims,
            trusted_simulation=synthetic_simulation_context(self.trusted, cp02_ts(13)),
            source_observed_at=cp02_ts(10), received_at=cp02_ts(11),
            processed_at=cp02_ts(12), resource_id=snapshot.resource_id,
            mapping_id="cp02.fixture.no_flow_recovery.v1",
            recovery_evidence=evidence,
        )
        if result.decision != "INCIDENT_RESOLVED_BY_SYNTHETIC_EVIDENCE":
            raise AssertionError(f"CP02 fixture failed to resolve: {result.decision}")
        return self.cp02.get_incident(
            snapshot.incident_id, snapshot.episode_id,
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )

    def _health(
        self,
        now: str,
        *,
        required_components=None,
        component_states=None,
        observed_at: str | None = None,
        fresh_until: str | None = None,
        liveness_state="ONLINE",
        freshness_state="FRESH",
        network_available=True,
        inhibited=False,
        clock_trusted=True,
        policy: RequiredHealthPolicy | None = None,
    ) -> HealthSnapshot:
        selected_policy = policy or self.health_policy
        required = tuple(required_components or selected_policy.required_components)
        states = ({name: "HEALTHY" for name in required}
                  if component_states is None else component_states)
        return HealthSnapshot(
            node_id=self.identity.device_id,
            scope_identity=self.identity,
            snapshot_id="health-fixture-cp04-01",
            observed_at=observed_at or now,
            fresh_until=fresh_until or shift_utc(now, 30),
            required_components=required,
            component_states=states,
            liveness_state=liveness_state,
            freshness_state=freshness_state,
            network_available=network_available,
            inhibited=inhibited,
            clock_trusted=clock_trusted,
            policy_version=selected_policy.version,
            policy_id=selected_policy.policy_id,
            policy_sha256=selected_policy.fingerprint_sha256,
        )

    def _evaluate(self, now: str, *, incidents=(), health=None, **kwargs):
        kwargs.setdefault("lifecycle_available", True)
        kwargs.setdefault("outbox_available", True)
        kwargs.setdefault("required_health_policy", self.health_policy)
        return self.indicators.evaluate(
            self.identity.device_id,
            trusted_scope=self.trusted,
            caller_scope_claims=self.claims,
            now=now,
            health_snapshot=health if health is not None else self._health(now),
            incidents=incidents,
            **kwargs,
        )

    def _p2_binding(self) -> P2ScopeBinding:
        return P2ScopeBinding(
            scope_identity=self.identity,
            farm_id=self.identity.farm_id,
            unit_id="unit-fixture-cp04-a",
            environment="greenhouse",
            timezone="Africa/Cairo",
            crop_session_id="cs-fixture-tomato",
        )

    def _p6_receipt_fixture(
        self, suffix: str, *, captured_seconds: int = 3, observed_seconds: int = 4,
        bytes_sha256: str = "a" * 64, outcome: str = "HANDED_OFF",
    ) -> tuple[CaptureDescriptorFixture, UploadAttemptEvidenceFixture, P6ReceiptFixture]:
        capture_id = f"capture-fixture-cp04-{suffix}"
        common = {
            "capture_id": capture_id,
            "node_id": self.identity.device_id,
            "scope_identity": self.identity,
            "bytes_sha256": bytes_sha256,
            "byte_length": 35,
            "media_type": "image/jpeg",
            "resource_id": "camera-fixture-main",
        }
        descriptor = CaptureDescriptorFixture(
            **common, captured_at=cp03_ts(captured_seconds),
        )
        upload_attempt = UploadAttemptEvidenceFixture(
            attempt_id=f"attempt-fixture-cp04-{suffix}",
            capture_id=capture_id,
            node_id=self.identity.device_id,
            scope_identity=self.identity,
            descriptor_fingerprint_sha256=descriptor.fingerprint_sha256,
            outcome=outcome,
            started_at=cp03_ts(captured_seconds),
            completed_at=cp03_ts(captured_seconds + 1),
        )
        receipt = P6ReceiptFixture(
            **common,
            receipt_id=f"receipt-fixture-cp04-{suffix}",
            attempt_id=upload_attempt.attempt_id,
            observed_at=cp03_ts(observed_seconds),
        )
        return descriptor, upload_attempt, receipt

    def _record_interaction(self, snapshot, *, action: str, seconds: int):
        actor_id = "operator-fixture-cp04"
        authorization = synthetic_actor_authorization(
            actor_id=actor_id,
            scope_context=self.trusted,
            allowed_actions=frozenset({"acknowledge", "read", "mute"}),
            fixture_ref="fixture-actor-cp04",
        )
        return self.cp02.record_interaction(
            interaction_id=f"interaction-{action}-cp04-{seconds}",
            actor_id=actor_id,
            actor_scope_claims=self.claims,
            actor_authorization=authorization,
            trusted_simulation=synthetic_simulation_context(self.trusted, cp02_ts(seconds)),
            target_incident_id=snapshot.incident_id,
            target_episode_id=snapshot.episode_id,
            action=action,
            action_at=cp02_ts(seconds - 2),
            received_at=cp02_ts(seconds - 1),
            processed_at=cp02_ts(seconds),
        )

    def _cp03_delivery(
        self, snapshot, *, confirmed: bool, grant: bool = True, suffix="a",
        outcome: str = "accepted", close_at: str | None = None,
        dispatch_before_close: bool = False,
    ):
        outbox = NotificationOutbox(self.root / f"outbox-{suffix}.sqlite3", initialized_at=CP03_BASE_TEXT)
        recipient_id = f"recipient-fixture-{suffix}"
        principal_id = f"principal-fixture-admin-{suffix}"
        authorization = synthetic_outbox_authorization(principal_id, self.trusted)
        outbox.register_recipient(
            recipient_id, f"synthetic-destination:fixture-{suffix}", ("synthetic_push",),
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
            authorization=authorization, now=cp03_ts(0),
        )
        outbox.authorize_recipient(
            recipient_id, f"grant-fixture-{suffix}",
            ("receive_notification", "read_notifications") if grant else ("receive_notification",),
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
            authorization=authorization, now=cp03_ts(0),
        )
        resolved = snapshot.status == "RESOLVED"
        transition = IncidentTransition(
            transition_id=f"p7a-fixture-cp04-{suffix}-transition",
            source_event_id=snapshot.resolved_event_id if resolved else snapshot.opened_event_id,
            incident_id=snapshot.incident_id,
            episode_id=snapshot.episode_id,
            action="INCIDENT_RESOLVED" if resolved else "INCIDENT_OPENED",
            occurred_at=snapshot.resolved_simulation_at if resolved else snapshot.opened_simulation_at,
            scope_identity=self.identity,
            status="RESOLVED" if resolved else "ACTIVE",
            severity=snapshot.severity,
        )
        outbox.handoff_transition(
            transition, trusted_scope=self.trusted,
            caller_scope_claims=self.claims, now=cp03_ts(1),
        )
        claims = outbox.claim_due(
            f"worker-fixture-{suffix}", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, now=cp03_ts(2), limit=5,
        )
        if len(claims) != 1:
            raise AssertionError(f"expected one fixture outbox claim, got {len(claims)}")
        claim = claims[0]
        receipt = None
        if close_at is not None:
            if dispatch_before_close:
                outbox.authorize_synthetic_dispatch(
                    claim, trusted_scope=self.trusted, caller_scope_claims=self.claims,
                    authorized_at=claim.claimed_at,
                )
            outbox.revoke_recipient(
                recipient_id, trusted_scope=self.trusted, caller_scope_claims=self.claims,
                authorization=authorization, now=close_at,
            )
        else:
            outbox.authorize_synthetic_dispatch(
                claim, trusted_scope=self.trusted, caller_scope_claims=self.claims,
                authorized_at=claim.claimed_at,
            )
            receipt = outbox.record_provider_outcome(
                claim, outcome, trusted_scope=self.trusted,
                caller_scope_claims=self.claims, reported_at=cp03_ts(3),
            )
        confirmation = None
        if confirmed:
            evidence = make_synthetic_delivery_confirmation(
                claim, receipt, observed_at=cp03_ts(4),
            )
            confirmation = outbox.confirm_synthetic_delivery(
                claim, evidence, trusted_scope=self.trusted,
                caller_scope_claims=self.claims,
            )
        recipient = synthetic_recipient_context(principal_id, recipient_id, self.trusted)
        views = outbox.read_recipient_notifications(
            recipient, trusted_scope=self.trusted, caller_scope_claims=self.claims,
        ) if grant else outbox.inspect_notifications(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )
        view = views[0]
        receipts = outbox.read_recipient_receipts(
            recipient, trusted_scope=self.trusted,
            caller_scope_claims=self.claims, notification_id=view.notification_id,
        ) if grant else outbox.inspect_receipts(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
            notification_id=view.notification_id,
        )
        confirmations = outbox.inspect_confirmations(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
            notification_id=view.notification_id,
        ) if confirmed else ()
        attempts = outbox.attempt_history(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
            notification_id=view.notification_id,
        )
        return outbox, recipient, view, receipts, confirmations, attempts, receipt, confirmation

    def test_01_green_requires_complete_fresh_scoped_health_and_inert_output(self):
        now = cp03_ts(0)
        healthy = self._evaluate(now)
        self.assertEqual(healthy.indicator_state, "GREEN_HEALTHY")
        self.assertFalse(healthy.audible_intent)
        self.assertFalse(healthy.hardware_output_enabled)
        self.assertFalse(healthy.dispatch_permitted)
        self.assertFalse(healthy.production_approved)
        self.assertEqual(healthy.provenance, "synthetic_fixture")

        missing = self._health(
            now, required_components=("camera", "inference", "lifecycle"),
            component_states={"camera": "HEALTHY", "inference": "HEALTHY"},
        )
        future = self._health(
            now, observed_at=cp03_ts(1), fresh_until=cp03_ts(31),
        )
        stale = self._health(now, fresh_until=now)
        unknown = self._health(now, liveness_state="UNKNOWN", freshness_state="UNKNOWN")
        inhibited = self._health(now, inhibited=True)
        offline = self._health(now, network_available=False)
        for snapshot in (missing, future, stale, unknown, inhibited, offline):
            with self.subTest(snapshot=snapshot.snapshot_id, states=dict(snapshot.component_states)):
                result = self._evaluate(now, health=snapshot)
                self.assertEqual(result.indicator_state, "RED_UNAVAILABLE")
                self.assertFalse(result.audible_intent)

    def test_02_active_cp02_s1_s2_candidate_map_and_retained_fault_priority(self):
        s1 = self._open_incident("indicator-s1")
        result_s1 = self._evaluate(cp03_ts(0), incidents=(s1,))
        self.assertEqual(result_s1.indicator_state, CP02_TO_P4_INDICATOR_CANDIDATE["S1"])
        self.assertEqual(result_s1.severity_labels, ("S1",))

        s2 = self._open_incident("indicator-s2", escalated=True)
        result_s2 = self._evaluate(cp03_ts(0), incidents=(s2,))
        self.assertEqual(result_s2.indicator_state, CP02_TO_P4_INDICATOR_CANDIDATE["S2"])
        self.assertTrue(result_s2.audible_intent)

        unmapped = replace(s2, severity="S3", severity_rank=3)
        result_unmapped = self._evaluate(cp03_ts(0), incidents=(unmapped,))
        self.assertEqual(result_unmapped.indicator_state, "RED_CRITICAL")
        self.assertEqual(result_unmapped.reason_code, "RETAINED_CP02_CRITICAL_FAULT")

    def test_03_scope_claims_are_never_authority_and_all_five_dimensions_are_checked(self):
        for dimension in self.claims:
            changed = dict(self.claims)
            changed[dimension] = fixture_scope("b")[dimension]
            with self.subTest(dimension=dimension), self.assertRaises(ScopeRefused):
                self.indicators.evaluate(
                    self.identity.device_id, trusted_scope=self.trusted,
                    caller_scope_claims=changed, now=cp03_ts(0),
                    health_snapshot=self._health(cp03_ts(0)), incidents=(),
                )
        non_fixture = ScopeIdentity(
            tenant_id="tenant-production-like", farm_id="farm-production-like",
            plot_id="plot-production-like", crop_id="crop-production-like",
            device_id="device-production-like",
        )
        non_fixture_context = synthetic_scope_context(non_fixture, context_ref="not-production-authority")
        with self.assertRaises(ScopeRefused):
            self.indicators.evaluate(
                non_fixture.device_id, trusted_scope=non_fixture_context,
                caller_scope_claims={name: getattr(non_fixture, name) for name in self.claims},
                now=cp03_ts(0), health_snapshot=None, incidents=(),
            )

    def test_04_audible_mute_is_separately_authorized_expiring_and_buzzer_only(self):
        snapshot = self._open_incident("mute-s2", escalated=True)
        initial = self._evaluate(cp03_ts(0), incidents=(snapshot,))
        self.assertEqual(initial.indicator_state, "RED_CRITICAL")
        self.assertTrue(initial.audible_intent)
        authorization = AudibleMuteAuthorization(
            principal_id="principal-fixture-user-cp04",
            node_id=self.identity.device_id,
            scope_identity=self.identity,
            allowed_actions=frozenset({"audible_mute.set"}),
            grant_id="grant-fixture-audible-mute",
        )
        mute_until = cp03_ts(11)
        version = self.indicators.set_audible_mute(
            self.identity.device_id,
            mute_id="mute-fixture-cp04-01",
            muted_until=mute_until,
            reason_code="FIXTURE_AUDIBLE_USER_REQUEST",
            trusted_scope=self.trusted,
            caller_scope_claims=self.claims,
            authorization=authorization,
            now=cp03_ts(1),
        )
        self.assertEqual(version, 1)
        self.assertEqual(self.indicators.set_audible_mute(
            self.identity.device_id,
            mute_id="mute-fixture-cp04-01",
            muted_until=mute_until,
            reason_code="FIXTURE_AUDIBLE_USER_REQUEST",
            trusted_scope=self.trusted,
            caller_scope_claims=self.claims,
            authorization=authorization,
            now=cp03_ts(1),
        ), 1)
        with self.assertRaises(MuteConflict):
            self.indicators.set_audible_mute(
                self.identity.device_id,
                mute_id="mute-fixture-cp04-01",
                muted_until=mute_until,
                reason_code="FIXTURE_AUDIBLE_QUIET_PERIOD",
                trusted_scope=self.trusted,
                caller_scope_claims=self.claims,
                authorization=authorization,
                now=cp03_ts(1),
            )
        muted = self._evaluate(cp03_ts(2), incidents=(snapshot,))
        self.assertEqual(muted.indicator_state, "RED_CRITICAL")
        self.assertTrue(muted.mute_active)
        self.assertFalse(muted.audible_intent)
        still_active = self.cp02.get_incident(
            snapshot.incident_id, snapshot.episode_id,
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )
        self.assertEqual(still_active.status, "ACTIVE")
        self.assertEqual(still_active.episode_id, snapshot.episode_id)
        expired = self._evaluate(mute_until, incidents=(snapshot,))
        self.assertEqual(expired.indicator_state, "RED_CRITICAL")
        self.assertFalse(expired.mute_active)
        self.assertTrue(expired.audible_intent)
        audit = self.indicators.audit_history(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
            node_id=self.identity.device_id,
        )
        mute_entries = [item for item in audit if item["action"] == "AUDIBLE_MUTE_SET"]
        self.assertEqual(len(mute_entries), 1)
        self.assertFalse(mute_entries[0]["details"]["lifecycle_changed"])
        self.assertFalse(mute_entries[0]["details"]["resolution_effect"])
        self.assertFalse(mute_entries[0]["details"]["notification_suppression"])
        self.assertEqual(MAX_SYNTHETIC_AUDIBLE_MUTE_SECONDS, 86_400)
        self.assertEqual(self._p2_binding().farm_id, self.identity.farm_id)

    def test_05_cp02_to_p2_projection_keeps_ack_distinct_and_refuses_unmapped_resolution(self):
        snapshot = self._open_incident("p2-contract")
        binding = self._p2_binding()
        item = project_cp02_alert_to_p2(
            self.cp02, snapshot.incident_id, snapshot.episode_id,
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
            binding=binding, now=cp03_ts(0),
        )
        self.assertEqual(item["severity"], CP02_TO_P2_SEVERITY_CANDIDATE["S1"])
        self.assertEqual(item["status"], "OPEN")
        self.assertIsNone(item["acknowledged_at_utc"])
        self.assertIsNone(item["resolved_at_utc"])
        self.assertEqual(set(item), {
            "alert_id", "severity", "status", "category", "title", "detail",
            "detail_text", "created_at_utc", "updated_at_utc", "acknowledged_at_utc",
            "resolved_at_utc", "farm_id", "unit_id", "crop_session_id", "window_id",
            "resolution_code",
        })
        self.assertEqual(validate_p2_alert_item(item), item)

        self._record_interaction(snapshot, action="read", seconds=8)
        self._record_interaction(snapshot, action="mute", seconds=9)
        still_open = project_cp02_alert_to_p2(
            self.cp02, snapshot.incident_id, snapshot.episode_id,
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
            binding=binding, now=cp03_ts(0),
        )
        self.assertEqual(still_open["status"], "OPEN")
        self._record_interaction(snapshot, action="acknowledge", seconds=10)
        acknowledged = project_cp02_alert_to_p2(
            self.cp02, snapshot.incident_id, snapshot.episode_id,
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
            binding=binding, now=cp03_ts(0),
        )
        self.assertEqual(acknowledged["status"], "ACKNOWLEDGED")
        self.assertEqual(acknowledged["acknowledged_at_utc"], cp02_ts(8))
        self.assertIsNone(acknowledged["resolved_at_utc"])
        self.assertIsNone(acknowledged["resolution_code"])

        resolved = self._resolve_incident(snapshot)
        self.assertEqual(resolved.status, "RESOLVED")
        with self.assertRaisesRegex(P2ProjectionRefused, "resolution_code mapping"):
            project_cp02_alert_to_p2(
                self.cp02, snapshot.incident_id, snapshot.episode_id,
                trusted_scope=self.trusted, caller_scope_claims=self.claims,
                binding=binding, now=cp03_ts(1),
            )

    def test_06_p2_proposed_request_validators_enforce_exact_bodies_and_replacement_preferences(self):
        self.assertEqual(validate_p2_ack_request({"note": None}), {"note": None})
        with self.assertRaises(P2ProjectionRefused):
            validate_p2_ack_request({})
        with self.assertRaises(P2ProjectionRefused):
            validate_p2_ack_request({"note": "x", "resolution_code": "FIXED"})
        self.assertEqual(
            validate_p2_resolve_request({"resolution_code": "FIXED", "note": "done"}),
            {"resolution_code": "FIXED", "note": "done"},
        )
        with self.assertRaises(P2ProjectionRefused):
            validate_p2_resolve_request({"resolution_code": "ACKNOWLEDGED", "note": None})
        prefs = {
            "preferences": [
                {"channel": "PUSH", "enabled": True, "minimum_severity": "HIGH"},
                {"channel": "SMS", "enabled": False, "minimum_severity": "MEDIUM"},
            ],
        }
        self.assertEqual(validate_p2_preferences_request(prefs), prefs)
        with self.assertRaises(P2ProjectionRefused):
            validate_p2_preferences_request({"preferences": prefs["preferences"] * 2})
        duplicate = {"preferences": [prefs["preferences"][0], prefs["preferences"][0]]}
        with self.assertRaises(P2ProjectionRefused):
            validate_p2_preferences_request(duplicate)

    def test_07_cp03_provider_acceptance_is_not_confirmation_or_p4_yellow_notice(self):
        resolved = self._resolve_incident(self._open_incident("provider-only"))
        outbox, recipient, view, receipts, confirmations, attempts, _receipt, _confirmation = self._cp03_delivery(
            resolved, confirmed=False, suffix="provider-only",
        )
        self.assertEqual(view.state, "PROVIDER_ACCEPTED")
        self.assertEqual(len(receipts), 1)
        self.assertEqual(confirmations, ())
        projections = read_recipient_notification_projections(
            outbox, recipient, trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )
        self.assertEqual(len(projections), 1)
        self.assertEqual(projections[0].state, "PROVIDER_ACCEPTED")
        self.assertFalse(projections[0].delivery_confirmed)
        self.assertFalse(projections[0].real_device_receipt_claimed)
        self.assertFalse(projections[0].alert_status_effect)
        intent = self._evaluate(
            cp03_ts(5), incidents=(resolved,), notifications=(view,),
            receipts=receipts, confirmations=confirmations, attempts=attempts,
        )
        self.assertEqual(intent.indicator_state, "GREEN_HEALTHY")
        self.assertIsNone(intent.notice_token)

    def test_08_cp03_confirmation_stays_separate_from_p6_synthetic_receipt_notice(self):
        resolved = self._resolve_incident(self._open_incident("confirmed-notice"))
        outbox, recipient, view, receipts, confirmations, attempts, receipt, confirmation = self._cp03_delivery(
            resolved, confirmed=True, suffix="confirmed-notice",
        )
        self.assertEqual(view.state, "DELIVERED")
        self.assertEqual(len(confirmations), 1)
        projections = read_recipient_notification_projections(
            outbox, recipient, trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )
        self.assertEqual(projections[0].state, "CONFIRMED")
        self.assertTrue(projections[0].delivery_confirmed)
        self.assertEqual(projections[0].confirmation_id, confirmation.evidence_id)
        self.assertFalse(projections[0].real_device_receipt_claimed)
        self.assertFalse(projections[0].alert_status_effect)
        self.assertFalse(receipt.delivery_confirmed)

        # `inference=HEALTHY` is component availability, not a model result;
        # neither that status nor CP03 delivery confirmation is a P6 receipt.
        inference_health = self._health(cp03_ts(5))
        self.assertEqual(inference_health.component_states["inference"], "HEALTHY")
        cp03_only = self._evaluate(
            cp03_ts(5), incidents=(resolved,), health=inference_health,
            notifications=(view,), receipts=receipts,
            confirmations=confirmations, attempts=attempts,
        )
        self.assertEqual(cp03_only.indicator_state, "GREEN_HEALTHY")
        self.assertIsNone(cp03_only.notice_token)

        descriptor, upload_attempt, p6_receipt = self._p6_receipt_fixture("confirmed-notice")
        intent = self._evaluate(
            cp03_ts(5), incidents=(resolved,), notifications=(view,),
            receipts=receipts, confirmations=confirmations, attempts=attempts,
            capture_descriptors=(descriptor,), upload_attempts=(upload_attempt,),
            p6_receipts=(p6_receipt,),
        )
        self.assertEqual(intent.indicator_state, "YELLOW_NOTICE")
        self.assertEqual(intent.reason_code, "P6_SYNTHETIC_RECEIPT_FIXTURE")
        self.assertEqual(YELLOW_DURATION_SECONDS, 2)
        self.assertEqual(intent.notice_started_at, cp03_ts(4))
        self.assertEqual(intent.notice_until, cp03_ts(4 + YELLOW_DURATION_SECONDS))
        self.assertFalse(intent.audible_intent)
        self.assertFalse(intent.production_approved)
        expired = self._evaluate(
            intent.notice_until, incidents=(resolved,), notifications=(view,),
            receipts=receipts, confirmations=confirmations, attempts=attempts,
            capture_descriptors=(descriptor,), upload_attempts=(upload_attempt,),
            p6_receipts=(p6_receipt,),
        )
        self.assertEqual(expired.indicator_state, "GREEN_HEALTHY")
        self.assertEqual(expired.reason_code, "SYNTHETIC_NOTICE_EXPIRED")
        self.assertEqual(expired.notice_token, intent.notice_token)
        repeated = self._evaluate(
            shift_utc(intent.notice_until, 1), incidents=(resolved,), notifications=(view,),
            receipts=receipts, confirmations=confirmations, attempts=attempts,
            capture_descriptors=(descriptor,), upload_attempts=(upload_attempt,),
            p6_receipts=(p6_receipt,),
        )
        self.assertEqual(repeated.indicator_state, "GREEN_HEALTHY")
        self.assertEqual(repeated.notice_token, intent.notice_token)

    def test_09_cp03_confirmation_hash_scope_and_delivered_guard_fail_closed(self):
        resolved = self._resolve_incident(self._open_incident("confirmation-tamper"))
        outbox, _recipient, view, receipts, confirmations, attempts, _receipt, _confirmation = self._cp03_delivery(
            resolved, confirmed=True, suffix="confirmation-tamper",
        )
        expected_scope = __import__("hashlib").sha256(
            __import__("rfc8785").dumps(self.claims)
        ).hexdigest()
        valid = project_cp03_notification_state(
            view, expected_scope_sha256=expected_scope,
            receipts=receipts, confirmations=confirmations,
        )
        self.assertEqual(valid.state, "CONFIRMED")
        tampered = replace(receipts[0], receipt_sha256="0" * 64)
        invalid = project_cp03_notification_state(
            view, expected_scope_sha256=expected_scope,
            receipts=(tampered,), confirmations=confirmations,
        )
        self.assertEqual(invalid.state, "UNKNOWN")
        wrong_scope = project_cp03_notification_state(
            view, expected_scope_sha256="f" * 64,
            receipts=receipts, confirmations=confirmations,
        )
        self.assertEqual(wrong_scope.state, "UNKNOWN")
        delivered_without_confirmation = replace(view, state="DELIVERED")
        unsafe = self._evaluate(
            cp03_ts(5), incidents=(resolved,), notifications=(delivered_without_confirmation,),
            receipts=receipts, confirmations=(), attempts=attempts,
        )
        self.assertEqual(unsafe.indicator_state, "RED_UNAVAILABLE")
        self.assertEqual(unsafe.reason_code, "CP03_CONFIRMATION_CONTEXT_INCOMPATIBLE")
        self.assertFalse(unsafe.audible_intent)

    def test_10_recipient_read_requires_cp03_active_grant_and_has_nondisclosing_refusal(self):
        resolved = self._resolve_incident(self._open_incident("recipient-read"))
        outbox, recipient, _view, _receipts, _confirmations, _attempts, _receipt, _confirmation = self._cp03_delivery(
            resolved, confirmed=True, grant=False, suffix="recipient-read",
        )
        with self.assertRaises(RecipientReadUnavailable):
            read_recipient_notification_projections(
                outbox, recipient, trusted_scope=self.trusted,
                caller_scope_claims=self.claims,
            )
        denied = synthetic_recipient_context(
            "principal-fixture-other", "recipient-fixture-recipient-read", self.trusted,
        )
        with self.assertRaises(RecipientReadUnavailable):
            read_recipient_notification_projections(
                outbox, denied, trusted_scope=self.trusted,
                caller_scope_claims=self.claims,
            )

    def test_11_store_schema_is_exact_and_unknown_database_is_not_repaired(self):
        path = self.root / "indicators.sqlite3"
        reopened = IndicatorStore(path, initialized_at=CP03_BASE_TEXT)
        self.assertIsInstance(reopened, IndicatorStore)
        with sqlite3.connect(path) as connection:
            self.assertEqual(connection.execute("PRAGMA application_id").fetchone()[0], 0x50374334)
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 2)
            self.assertEqual(connection.execute("PRAGMA journal_mode").fetchone()[0].lower(), "wal")

        unknown = self.root / "unknown.sqlite3"
        with sqlite3.connect(unknown) as connection:
            connection.execute("CREATE TABLE foreign_data(value TEXT)")
            connection.execute("INSERT INTO foreign_data VALUES('preserve-me')")
            connection.commit()
            before_mode = connection.execute("PRAGMA journal_mode").fetchone()[0]
            before_app_id = connection.execute("PRAGMA application_id").fetchone()[0]
        with self.assertRaises(StoreSchemaError):
            IndicatorStore(unknown, initialized_at=CP03_BASE_TEXT)
        with sqlite3.connect(unknown) as connection:
            self.assertEqual(connection.execute("SELECT value FROM foreign_data").fetchone()[0], "preserve-me")
            self.assertEqual(connection.execute("PRAGMA journal_mode").fetchone()[0], before_mode)
            self.assertEqual(connection.execute("PRAGMA application_id").fetchone()[0], before_app_id)

    def test_12_monotonic_fixture_clock_latches_and_projection_fails_closed(self):
        self._evaluate(cp03_ts(2))
        with self.assertRaises(ClockRefused):
            self._evaluate(cp03_ts(1))
        readback = self.indicators.read_projection(
            self.identity.device_id,
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
            now=cp03_ts(3),
        )
        self.assertEqual(readback.indicator_state, "RED_UNAVAILABLE")
        self.assertEqual(readback.reason_code, "CLOCK_INVALID_FAIL_CLOSED")
        with self.assertRaises(ClockRefused):
            self._evaluate(cp03_ts(3))

        invalid_path = self.root / "invalid-clock.sqlite3"
        invalid_store = IndicatorStore(invalid_path, initialized_at=CP03_BASE_TEXT)
        with self.assertRaises(ClockRefused):
            invalid_store.evaluate(
                self.identity.device_id, trusted_scope=self.trusted,
                caller_scope_claims=self.claims, now="not-a-time",
                health_snapshot=None, incidents=(),
            )
        faulted = invalid_store.read_projection(
            self.identity.device_id, trusted_scope=self.trusted,
            caller_scope_claims=self.claims, now=cp03_ts(1),
        )
        self.assertEqual(faulted.reason_code, "CLOCK_INVALID_FAIL_CLOSED")

    def test_13_p6_receipt_fixtures_are_independent_correlated_and_fault_preempted(self):
        now = cp03_ts(5)
        missing_context = self.indicators.evaluate(
            self.identity.device_id, trusted_scope=self.trusted,
            caller_scope_claims=self.claims, now=now,
            health_snapshot=self._health(now), incidents=(),
        )
        self.assertEqual(missing_context.indicator_state, "RED_UNAVAILABLE")
        self.assertFalse(missing_context.audible_intent)

        descriptor, upload_attempt, receipt = self._p6_receipt_fixture("separation")
        capture_only = self._evaluate(
            now, capture_descriptors=(descriptor,), p6_receipts=(),
        )
        self.assertEqual(capture_only.indicator_state, "GREEN_HEALTHY")
        self.assertIsNone(capture_only.notice_token)

        mismatched = replace(receipt, bytes_sha256="b" * 64)
        invalid = self._evaluate(
            now, capture_descriptors=(descriptor,), upload_attempts=(upload_attempt,),
            p6_receipts=(mismatched,),
        )
        self.assertEqual(invalid.indicator_state, "RED_UNAVAILABLE")
        self.assertEqual(invalid.reason_code, "P4_RECEIPT_FIXTURE_CONTEXT_INCOMPATIBLE")
        missing_descriptor = self._evaluate(
            now, upload_attempts=(upload_attempt,), p6_receipts=(receipt,),
        )
        self.assertEqual(missing_descriptor.indicator_state, "RED_UNAVAILABLE")

        critical = self._open_incident("receipt-priority", escalated=True)
        critical_result = self._evaluate(
            now, incidents=(critical,), capture_descriptors=(descriptor,),
            upload_attempts=(upload_attempt,), p6_receipts=(receipt,),
        )
        self.assertEqual(critical_result.indicator_state, "RED_CRITICAL")
        self.assertTrue(critical_result.audible_intent)
        self.assertIsNone(critical_result.notice_token)

    def test_15_required_health_policy_is_independent_and_optional_components_do_not_block(self):
        now = cp03_ts(0)
        snapshot = self._health(now)
        alternate = RequiredHealthPolicy(
            policy_id="health-policy-fixture-cp04-alternate",
            node_id=self.identity.device_id,
            scope_identity=self.identity,
            required_components=("camera",),
            optional_components=("inference", "lifecycle", "network", "outbox"),
        )
        mismatch = self._evaluate(
            now, health=snapshot, required_health_policy=alternate,
        )
        self.assertEqual(mismatch.indicator_state, "RED_UNAVAILABLE")
        self.assertEqual(mismatch.reason_code, "HEALTH_REQUIRED_POLICY_BINDING_MISMATCH")

        optional_policy = RequiredHealthPolicy(
            policy_id="health-policy-fixture-cp04-optional-camera",
            node_id=self.identity.device_id,
            scope_identity=self.identity,
            required_components=("lifecycle", "network", "outbox"),
            optional_components=("camera", "inference"),
        )
        optional_snapshot = self._health(
            now, policy=optional_policy,
            component_states={
                "lifecycle": "HEALTHY", "network": "HEALTHY", "outbox": "HEALTHY",
                "camera": "UNAVAILABLE", "inference": "UNKNOWN",
            },
        )
        optional_result = self._evaluate(
            now, health=optional_snapshot, required_health_policy=optional_policy,
        )
        self.assertEqual(optional_result.indicator_state, "GREEN_HEALTHY")
        incomplete = self._health(
            now, policy=optional_policy,
            component_states={"lifecycle": "HEALTHY", "camera": "UNAVAILABLE"},
        )
        incomplete_result = self._evaluate(
            now, health=incomplete, required_health_policy=optional_policy,
        )
        self.assertEqual(incomplete_result.indicator_state, "RED_UNAVAILABLE")
        self.assertEqual(incomplete_result.reason_code, "HEALTH_COMPONENT_SET_INCOMPLETE")
        self.assertEqual(optional_policy.version, self.health_policy.version)
        self.assertNotEqual(optional_policy.fingerprint_sha256, self.health_policy.fingerprint_sha256)

        active = self._open_incident("optional-camera-inference-degradation", escalated=True)
        outbox = NotificationOutbox(
            self.root / "optional-degradation-outbox.sqlite3",
            initialized_at=CP03_BASE_TEXT,
        )
        independent_domain = self.indicators.evaluate_from_candidates(
            self.identity.device_id, cp02_store=self.cp02, cp03_outbox=outbox,
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
            now=now, health_snapshot=optional_snapshot,
            required_health_policy=optional_policy,
        )
        self.assertEqual(independent_domain.indicator_state, "RED_CRITICAL")
        self.assertEqual(independent_domain.incident_ids, (active.incident_id,))
        self.assertEqual(independent_domain.severity_labels, ("S2",))
        self.assertTrue(independent_domain.audible_intent)

    def test_16_critical_fault_latches_across_missing_context_and_restart_until_cp02_recovery(self):
        active = self._open_incident("critical-retained", escalated=True)
        initial = self._evaluate(cp03_ts(0), incidents=(active,))
        self.assertEqual(initial.indicator_state, "RED_CRITICAL")
        self.assertEqual(initial.incident_ids, (active.incident_id,))

        self.indicators = IndicatorStore(
            self.root / "indicators.sqlite3", initialized_at=CP03_BASE_TEXT,
        )
        unavailable = self.indicators.evaluate(
            self.identity.device_id, trusted_scope=self.trusted,
            caller_scope_claims=self.claims, now=cp03_ts(1),
            health_snapshot=None, incidents=(), required_health_policy=self.health_policy,
            lifecycle_available=False, outbox_available=False,
        )
        self.assertEqual(unavailable.indicator_state, "RED_CRITICAL")
        self.assertEqual(unavailable.reason_code, "RETAINED_CP02_CRITICAL_FAULT")
        self.assertEqual(unavailable.incident_ids, (active.incident_id,))
        self.assertTrue(unavailable.audible_intent)

        empty_snapshot = self._evaluate(cp03_ts(2), incidents=())
        self.assertEqual(empty_snapshot.indicator_state, "RED_CRITICAL")
        self.assertEqual(empty_snapshot.incident_ids, (active.incident_id,))

        resolved = self._resolve_incident(active, label="critical-retained-recovery")
        recovered = self._evaluate(cp03_ts(3), incidents=(resolved,))
        self.assertEqual(recovered.indicator_state, "GREEN_HEALTHY")
        self.assertEqual(recovered.incident_ids, ())
        actions = {record["action"] for record in self.indicators.audit_history(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
            node_id=self.identity.device_id,
        )}
        self.assertTrue({
            "CRITICAL_FAULT_LATCHED", "CRITICAL_FAULT_RETAINED", "CRITICAL_FAULT_RECOVERED",
        }.issubset(actions))

    def test_17_ack_and_invalid_recovery_cannot_clear_a_retained_critical_fault(self):
        active = self._open_incident("critical-no-false-clear", escalated=True)
        self._evaluate(cp03_ts(0), incidents=(active,))
        self._record_interaction(active, action="acknowledge", seconds=10)
        after_ack = self._evaluate(cp03_ts(1), incidents=(self.cp02.get_incident(
            active.incident_id, active.episode_id,
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        ),))
        self.assertEqual(after_ack.indicator_state, "RED_CRITICAL")

        resolved = self._resolve_incident(active, label="critical-no-false-clear")
        forged = replace(resolved, resolution_status="UNAVAILABLE")
        after_forged_recovery = self._evaluate(cp03_ts(2), incidents=(forged,))
        self.assertEqual(after_forged_recovery.indicator_state, "RED_CRITICAL")
        self.assertEqual(after_forged_recovery.reason_code, "RETAINED_CP02_CRITICAL_FAULT")
        self.assertTrue(after_forged_recovery.audible_intent)

    def test_18_p6_receipt_causality_requires_matching_descriptor_and_ordered_time(self):
        now = cp03_ts(5)
        descriptor, upload_attempt, receipt = self._p6_receipt_fixture("causal")
        early = replace(receipt, observed_at=shift_utc(descriptor.captured_at, -1))
        early_result = self._evaluate(
            now, capture_descriptors=(descriptor,), upload_attempts=(upload_attempt,),
            p6_receipts=(early,),
        )
        self.assertEqual(early_result.indicator_state, "RED_UNAVAILABLE")
        self.assertEqual(early_result.reason_code, "P4_RECEIPT_FIXTURE_CONTEXT_INCOMPATIBLE")
        future = replace(receipt, observed_at=shift_utc(now, 1))
        future_result = self._evaluate(
            now, capture_descriptors=(descriptor,), upload_attempts=(upload_attempt,),
            p6_receipts=(future,),
        )
        self.assertEqual(future_result.indicator_state, "RED_UNAVAILABLE")
        self.assertIsNone(future_result.notice_token)
        mismatched_descriptor = replace(descriptor, byte_length=descriptor.byte_length + 1)
        mismatch_result = self._evaluate(
            now, capture_descriptors=(mismatched_descriptor,),
            upload_attempts=(upload_attempt,), p6_receipts=(receipt,),
        )
        self.assertEqual(mismatch_result.indicator_state, "RED_UNAVAILABLE")
        self.assertEqual(mismatch_result.reason_code, "P4_RECEIPT_FIXTURE_CONTEXT_INCOMPATIBLE")

    def test_19_receipt_consumed_while_critical_cannot_rearm_yellow_on_replay(self):
        active = self._open_incident("critical-receipt-replay", escalated=True)
        descriptor, upload_attempt, receipt = self._p6_receipt_fixture("critical-replay")
        critical = self._evaluate(
            cp03_ts(4), incidents=(active,), capture_descriptors=(descriptor,),
            upload_attempts=(upload_attempt,), p6_receipts=(receipt,),
        )
        self.assertEqual(critical.indicator_state, "RED_CRITICAL")
        self.assertIsNone(critical.notice_token)
        resolved = self._resolve_incident(active, label="critical-receipt-replay")
        replayed = self._evaluate(
            cp03_ts(5), incidents=(resolved,), capture_descriptors=(descriptor,),
            upload_attempts=(upload_attempt,), p6_receipts=(receipt,),
        )
        self.assertEqual(replayed.indicator_state, "GREEN_HEALTHY")
        self.assertIsNone(replayed.notice_token)
        with sqlite3.connect(self.root / "indicators.sqlite3") as connection:
            self.assertEqual(connection.execute(
                "SELECT COUNT(*) FROM cp04_notice_receipt WHERE capture_id=? AND receipt_id=?",
                (descriptor.capture_id, receipt.receipt_id),
            ).fetchone()[0], 1)

    def test_20_projection_read_expires_yellow_and_health_after_restart(self):
        descriptor, upload_attempt, receipt = self._p6_receipt_fixture("read-expiry")
        yellow = self._evaluate(
            cp03_ts(4), capture_descriptors=(descriptor,),
            upload_attempts=(upload_attempt,), p6_receipts=(receipt,),
        )
        self.assertEqual(yellow.indicator_state, "YELLOW_NOTICE")
        self.indicators = IndicatorStore(
            self.root / "indicators.sqlite3", initialized_at=CP03_BASE_TEXT,
        )
        expired_notice = self.indicators.read_projection(
            self.identity.device_id, trusted_scope=self.trusted,
            caller_scope_claims=self.claims, now=yellow.notice_until,
        )
        self.assertEqual(expired_notice.indicator_state, "GREEN_HEALTHY")
        self.assertEqual(expired_notice.reason_code, "SYNTHETIC_NOTICE_EXPIRED")
        self.assertEqual(expired_notice.notice_token, yellow.notice_token)
        expired_health = self.indicators.read_projection(
            self.identity.device_id, trusted_scope=self.trusted,
            caller_scope_claims=self.claims,
            now=shift_utc(expired_notice.evaluated_at, 31),
        )
        self.assertEqual(expired_health.indicator_state, "RED_UNAVAILABLE")
        self.assertEqual(expired_health.reason_code, "HEALTH_CONTEXT_STALE")
        self.assertFalse(expired_health.audible_intent)
        rolled_back_notice = self.indicators.read_projection(
            self.identity.device_id, trusted_scope=self.trusted,
            caller_scope_claims=self.claims,
            now=shift_utc(yellow.notice_until, -1),
        )
        self.assertEqual(rolled_back_notice.indicator_state, "RED_UNAVAILABLE")
        self.assertEqual(rolled_back_notice.reason_code, "CLOCK_INVALID_FAIL_CLOSED")
        self.assertIsNone(rolled_back_notice.notice_token)

    def test_21_backward_time_on_restart_latches_projection_unavailable(self):
        self._evaluate(cp03_ts(2))
        self.indicators = IndicatorStore(
            self.root / "indicators.sqlite3", initialized_at=CP03_BASE_TEXT,
        )
        refused = self.indicators.read_projection(
            self.identity.device_id, trusted_scope=self.trusted,
            caller_scope_claims=self.claims, now=cp03_ts(1),
        )
        self.assertEqual(refused.indicator_state, "RED_UNAVAILABLE")
        self.assertEqual(refused.reason_code, "CLOCK_INVALID_FAIL_CLOSED")
        later = self.indicators.read_projection(
            self.identity.device_id, trusted_scope=self.trusted,
            caller_scope_claims=self.claims, now=cp03_ts(3),
        )
        self.assertEqual(later.indicator_state, "RED_UNAVAILABLE")
        self.assertEqual(later.reason_code, "CLOCK_INVALID_FAIL_CLOSED")

    def test_22_evaluator_consumes_actual_scoped_cp02_and_cp03_candidates(self):
        active = self._open_incident("candidate-consumption", escalated=True)
        outbox, _recipient, _view, _receipts, _confirmations, _attempts, _receipt, _confirmation = self._cp03_delivery(
            active, confirmed=False, suffix="candidate-consumption",
        )
        intent = self.indicators.evaluate_from_candidates(
            self.identity.device_id, cp02_store=self.cp02, cp03_outbox=outbox,
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
            now=cp03_ts(5), health_snapshot=self._health(cp03_ts(5)),
            required_health_policy=self.health_policy,
        )
        self.assertEqual(intent.indicator_state, "RED_CRITICAL")
        self.assertEqual(intent.severity_labels, ("S2",))
        self.assertTrue(intent.audible_intent)
        self.assertIsNone(intent.notice_token)
        self.assertFalse(intent.dispatch_permitted)

    def test_23_cp03_provider_receipt_must_match_dispatch_attempt_time_fences(self):
        resolved = self._resolve_incident(self._open_incident("attempt-causality"))
        _outbox, _recipient, view, receipts, confirmations, attempts, _receipt, _confirmation = self._cp03_delivery(
            resolved, confirmed=True, suffix="attempt-causality",
        )
        forged_attempts = [dict(item) for item in attempts]
        forged_attempts[0]["dispatch_authorized_at"] = cp03_ts(4)
        result = self._evaluate(
            cp03_ts(5), incidents=(resolved,), notifications=(view,),
            receipts=receipts, confirmations=confirmations, attempts=forged_attempts,
        )
        self.assertEqual(result.indicator_state, "RED_UNAVAILABLE")
        self.assertEqual(result.reason_code, "CP03_CONFIRMATION_CONTEXT_INCOMPATIBLE")
        self.assertFalse(result.audible_intent)

    def test_24_schema_v1_is_not_repaired_and_critical_latch_is_retained(self):
        legacy = self.root / "legacy-v1.sqlite3"
        with sqlite3.connect(legacy) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA application_id=1345798964")
            connection.execute("PRAGMA user_version=1")
            connection.execute("""CREATE TABLE cp04_meta (
                singleton INTEGER PRIMARY KEY CHECK (singleton=1),
                schema_version INTEGER NOT NULL,
                policy_version TEXT NOT NULL,
                initialized_at TEXT NOT NULL,
                clock_high_water TEXT NOT NULL,
                clock_fault INTEGER NOT NULL CHECK (clock_fault IN (0,1)),
                ddl_sha256 TEXT NOT NULL
            )""")
            connection.execute(
                "INSERT INTO cp04_meta VALUES(1,1,?,?,?,0,?)",
                ("p7-cp04-synthetic-indicator-policy/1", CP03_BASE_TEXT,
                 CP03_BASE_TEXT, "0" * 64),
            )
            connection.commit()
            legacy_meta_sql = connection.execute(
                "SELECT sql FROM sqlite_master WHERE name='cp04_meta'",
            ).fetchone()[0]
            legacy_meta_row = connection.execute("SELECT * FROM cp04_meta").fetchone()
        with self.assertRaises(StoreSchemaError):
            IndicatorStore(legacy, initialized_at=CP03_BASE_TEXT)
        with sqlite3.connect(legacy) as connection:
            self.assertEqual(connection.execute("PRAGMA application_id").fetchone()[0], 1345798964)
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 1)
            self.assertEqual(connection.execute(
                "SELECT sql FROM sqlite_master WHERE name='cp04_meta'",
            ).fetchone()[0], legacy_meta_sql)
            self.assertEqual(connection.execute("SELECT * FROM cp04_meta").fetchone(), legacy_meta_row)
            self.assertEqual(connection.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE name='cp04_critical_latch'",
            ).fetchone()[0], 0)

        active = self._open_incident("latch-immutable", escalated=True)
        self._evaluate(cp03_ts(0), incidents=(active,))
        with sqlite3.connect(self.root / "indicators.sqlite3") as connection:
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("DELETE FROM cp04_critical_latch")
                connection.commit()
            connection.rollback()
        retained = self._evaluate(cp03_ts(1), incidents=())
        self.assertEqual(retained.indicator_state, "RED_CRITICAL")

    def test_14_adoption_assessment_keeps_all_external_gates_false(self):
        assessment = assess_cp04_adoption()
        self.assertEqual(assessment["disposition"], "PROPOSED_NOT_ADOPTED")
        self.assertFalse(assessment["production_approved"])
        self.assertFalse(assessment["central_integration"])
        self.assertFalse(assessment["physical_qualification"])
        self.assertFalse(assessment["live_provider_or_route"])
        self.assertFalse(assessment["p2_routes_invoked"])
        self.assertFalse(assessment["p6_receipt_contract_available"])
        self.assertTrue(assessment["cp03_confirmation_is_synthetic_only"])
        self.assertTrue(any("P6" in item and "no receipt is inferred" in item for item in assessment["blockers"]))
        self.assertTrue(any("Independent Central review" in item for item in assessment["blockers"]))
        self.assertEqual(CP03_TO_CANDIDATE_NOTIFICATION_STATES["DELIVERED"], "CONFIRMATION_REQUIRED")
        self.assertEqual(CP02_TO_P2_SEVERITY_CANDIDATE["S2"], "HIGH")

    def test_25_candidate_source_read_failures_never_substitute_empty_healthy_context(self):
        now = cp03_ts(5)
        empty_outbox = NotificationOutbox(
            self.root / "candidate-read-failure-empty-outbox.sqlite3",
            initialized_at=CP03_BASE_TEXT,
        )
        with patch.object(self.cp02, "incidents", side_effect=OSError("fixture CP02 read failure")):
            lifecycle_unavailable = self.indicators.evaluate_from_candidates(
                self.identity.device_id, cp02_store=self.cp02, cp03_outbox=empty_outbox,
                trusted_scope=self.trusted, caller_scope_claims=self.claims,
                now=now, health_snapshot=self._health(now),
                required_health_policy=self.health_policy,
            )
        self.assertEqual(lifecycle_unavailable.indicator_state, "RED_UNAVAILABLE")
        self.assertEqual(lifecycle_unavailable.reason_code, "LIFECYCLE_CONTEXT_UNAVAILABLE")

        resolved = self._resolve_incident(self._open_incident("candidate-outbox-read-failure"))
        outbox, _recipient, _view, _receipts, _confirmations, _attempts, _receipt, _confirmation = self._cp03_delivery(
            resolved, confirmed=False, suffix="candidate-outbox-read-failure",
        )
        with patch.object(outbox, "inspect_receipts", side_effect=OSError("fixture CP03 read failure")):
            outbox_unavailable = self.indicators.evaluate_from_candidates(
                self.identity.device_id, cp02_store=self.cp02, cp03_outbox=outbox,
                trusted_scope=self.trusted, caller_scope_claims=self.claims,
                now=now, health_snapshot=self._health(now),
                required_health_policy=self.health_policy,
            )
        self.assertEqual(outbox_unavailable.indicator_state, "RED_UNAVAILABLE")
        self.assertEqual(outbox_unavailable.reason_code, "CP03_OUTBOX_CONTEXT_UNAVAILABLE")
        self.assertFalse(outbox_unavailable.audible_intent)

    def test_26_candidate_ceiling_rejects_cp02_and_each_cp03_history_category(self):
        now = cp03_ts(5)
        empty_outbox = NotificationOutbox(
            self.root / "candidate-ceiling-outbox.sqlite3", initialized_at=CP03_BASE_TEXT,
        )
        active = self._open_incident("candidate-ceiling-cp02")
        with patch.object(self.cp02, "counts", return_value={"incidents": MAX_READ_LIMIT}), \
                patch.object(self.cp02, "incidents") as incident_read:
            lifecycle_over_limit = self.indicators.evaluate_from_candidates(
                self.identity.device_id, cp02_store=self.cp02, cp03_outbox=empty_outbox,
                trusted_scope=self.trusted, caller_scope_claims=self.claims,
                now=now, health_snapshot=self._health(now),
                required_health_policy=self.health_policy,
            )
            incident_read.assert_not_called()
        self.assertEqual(lifecycle_over_limit.indicator_state, "RED_UNAVAILABLE")
        self.assertEqual(lifecycle_over_limit.reason_code, "LIFECYCLE_CONTEXT_UNAVAILABLE")

        with patch.object(self.cp02, "incidents", return_value=(active,) * MAX_READ_LIMIT):
            lifecycle_drift = self.indicators.evaluate_from_candidates(
                self.identity.device_id, cp02_store=self.cp02, cp03_outbox=empty_outbox,
                trusted_scope=self.trusted, caller_scope_claims=self.claims,
                now=now, health_snapshot=self._health(now),
                required_health_policy=self.health_policy,
            )
        self.assertEqual(lifecycle_drift.indicator_state, "RED_UNAVAILABLE")
        self.assertEqual(lifecycle_drift.reason_code, "LIFECYCLE_CONTEXT_UNAVAILABLE")

        read_cases = (
            ("inspect_notifications", "notification read ceiling"),
            ("inspect_receipts", "receipt read ceiling"),
            ("inspect_confirmations", "confirmation history ceiling"),
            ("attempt_history", "attempt history ceiling"),
        )
        for over_limit_key, label in zip(
                ("notifications", "receipts", "confirmations", "attempts"),
                ("notification count preflight", "receipt count preflight",
                 "confirmation count preflight", "attempt count preflight")):
            with self.subTest(count_key=over_limit_key, label=label):
                counts = {"notifications": 0, "receipts": 0, "confirmations": 0, "attempts": 0}
                counts[over_limit_key] = MAX_READ_LIMIT
                with patch.object(empty_outbox, "counts", return_value=counts), \
                        patch.object(empty_outbox, "inspect_notifications") as read_notifications, \
                        patch.object(empty_outbox, "inspect_receipts") as read_receipts, \
                        patch.object(empty_outbox, "inspect_confirmations") as read_confirmations, \
                        patch.object(empty_outbox, "attempt_history") as read_attempts:
                    result = self.indicators.evaluate_from_candidates(
                        self.identity.device_id, cp02_store=self.cp02, cp03_outbox=empty_outbox,
                        trusted_scope=self.trusted, caller_scope_claims=self.claims,
                        now=now, health_snapshot=self._health(now),
                        required_health_policy=self.health_policy,
                    )
                    for read in (read_notifications, read_receipts, read_confirmations, read_attempts):
                        read.assert_not_called()
                self.assertEqual(result.indicator_state, "RED_UNAVAILABLE")
                self.assertEqual(result.reason_code, "CP03_OUTBOX_CONTEXT_UNAVAILABLE")

        for method_name, label in read_cases:
            with self.subTest(method=method_name, label=label):
                with patch.object(
                        empty_outbox, method_name,
                        return_value=(None,) * MAX_READ_LIMIT):
                    result = self.indicators.evaluate_from_candidates(
                        self.identity.device_id, cp02_store=self.cp02, cp03_outbox=empty_outbox,
                        trusted_scope=self.trusted, caller_scope_claims=self.claims,
                        now=now, health_snapshot=self._health(now),
                        required_health_policy=self.health_policy,
                    )
                self.assertEqual(result.indicator_state, "RED_UNAVAILABLE")
                self.assertEqual(result.reason_code, "CP03_OUTBOX_CONTEXT_UNAVAILABLE")
                self.assertFalse(result.audible_intent)

    def test_27_unmapped_lifecycle_severity_without_prior_latch_fails_closed(self):
        ordinary = self._open_incident("unmapped-rank-without-latch")
        unmapped = replace(ordinary, severity="S3", severity_rank=3)
        result = self._evaluate(cp03_ts(0), incidents=(unmapped,))
        self.assertEqual(result.indicator_state, "RED_UNAVAILABLE")
        self.assertEqual(result.reason_code, "LIFECYCLE_SEVERITY_OR_STATE_UNMAPPED")
        self.assertFalse(result.audible_intent)

    def test_28_clock_rollback_does_not_demote_an_unresolved_critical_latch(self):
        active = self._open_incident("clock-rollback-retained-critical", escalated=True)
        initial = self._evaluate(cp03_ts(2), incidents=(active,))
        self.assertEqual(initial.indicator_state, "RED_CRITICAL")

        self.indicators = IndicatorStore(
            self.root / "indicators.sqlite3", initialized_at=CP03_BASE_TEXT,
        )
        rollback = self.indicators.read_projection(
            self.identity.device_id, trusted_scope=self.trusted,
            caller_scope_claims=self.claims, now=cp03_ts(1),
        )
        self.assertEqual(rollback.indicator_state, "RED_CRITICAL")
        self.assertEqual(rollback.reason_code, "CLOCK_INVALID_FAIL_CLOSED")
        self.assertEqual(rollback.incident_ids, (active.incident_id,))
        self.assertEqual(rollback.severity_labels, ("S2",))
        self.assertTrue(rollback.audible_intent)
        self.assertFalse(rollback.mute_active)

        later = self.indicators.read_projection(
            self.identity.device_id, trusted_scope=self.trusted,
            caller_scope_claims=self.claims, now=cp03_ts(3),
        )
        self.assertEqual(later.indicator_state, "RED_CRITICAL")
        self.assertEqual(later.reason_code, "CLOCK_INVALID_FAIL_CLOSED")
        self.assertEqual(later.incident_ids, (active.incident_id,))
        self.assertTrue(later.audible_intent)

    def test_29_cp03_unknown_provider_result_is_valid_but_not_a_p6_notice(self):
        resolved = self._resolve_incident(self._open_incident("unknown-provider-result"))
        _outbox, _recipient, view, receipts, confirmations, attempts, _receipt, _confirmation = self._cp03_delivery(
            resolved, confirmed=False, outcome="unknown", suffix="unknown-provider-result",
        )
        self.assertEqual(view.state, "UNKNOWN")
        self.assertEqual(view.last_outcome, "unknown")
        self.assertEqual(len(receipts), 1)
        self.assertEqual(receipts[0].outcome, "unknown")
        self.assertEqual(confirmations, ())
        result = self._evaluate(
            cp03_ts(5), incidents=(resolved,), notifications=(view,),
            receipts=receipts, confirmations=confirmations, attempts=attempts,
        )
        self.assertEqual(result.indicator_state, "GREEN_HEALTHY")
        self.assertIsNone(result.notice_token)

    def test_30_cp03_expired_cancellation_and_post_dispatch_uncertainty_are_valid_history(self):
        resolved_pre = self._resolve_incident(
            self._open_incident("expired-pre-dispatch"), label="expired-pre-dispatch",
        )
        _outbox_pre, _recipient_pre, view_pre, receipts_pre, confirmations_pre, attempts_pre, _r, _c = self._cp03_delivery(
            resolved_pre, confirmed=False, grant=False, suffix="expired-pre-dispatch",
            close_at=cp03_ts(40),
        )
        self.assertEqual(view_pre.state, "SUPPRESSED")
        self.assertEqual(receipts_pre, ())
        self.assertEqual(confirmations_pre, ())
        self.assertEqual(attempts_pre[0]["closure_class"], "cancelled_pre_dispatch")
        self.assertGreater(attempts_pre[0]["completed_at"], attempts_pre[0]["lease_until"])
        pre_dispatch = self._evaluate(
            cp03_ts(41), incidents=(resolved_pre,), notifications=(view_pre,),
            receipts=receipts_pre, confirmations=confirmations_pre, attempts=attempts_pre,
        )
        self.assertEqual(pre_dispatch.indicator_state, "GREEN_HEALTHY")
        self.assertIsNone(pre_dispatch.notice_token)

        resolved_post = self._resolve_incident(
            self._open_incident("early-post-dispatch-close"), label="early-post-dispatch-close",
        )
        _outbox_post, _recipient_post, view_post, receipts_post, confirmations_post, attempts_post, _r, _c = self._cp03_delivery(
            resolved_post, confirmed=False, grant=False, suffix="early-post-dispatch-close",
            close_at=cp03_ts(3), dispatch_before_close=True,
        )
        self.assertEqual(view_post.state, "SUPPRESSED")
        self.assertEqual(view_post.last_outcome, "unknown")
        self.assertEqual(receipts_post, ())
        self.assertEqual(confirmations_post, ())
        self.assertEqual(attempts_post[0]["closure_class"], "uncertain_post_dispatch")
        self.assertLess(attempts_post[0]["completed_at"], attempts_post[0]["lease_until"])
        post_dispatch = self._evaluate(
            cp03_ts(44), incidents=(resolved_post,), notifications=(view_post,),
            receipts=receipts_post, confirmations=confirmations_post, attempts=attempts_post,
        )
        self.assertEqual(post_dispatch.indicator_state, "GREEN_HEALTHY")
        self.assertIsNone(post_dispatch.notice_token)

    def test_31_candidate_composition_accepts_complete_scoped_cp02_cp03_reads(self):
        resolved = self._resolve_incident(
            self._open_incident("candidate-composition-green"),
            label="candidate-composition-green",
        )
        outbox, _recipient, _view, _receipts, confirmations, _attempts, _receipt, _confirmation = self._cp03_delivery(
            resolved, confirmed=True, suffix="candidate-composition-green",
        )
        self.assertEqual(len(confirmations), 1)
        now = cp03_ts(5)
        result = self.indicators.evaluate_from_candidates(
            self.identity.device_id, cp02_store=self.cp02, cp03_outbox=outbox,
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
            now=now, health_snapshot=self._health(now),
            required_health_policy=self.health_policy,
        )
        self.assertEqual(result.indicator_state, "GREEN_HEALTHY")
        self.assertEqual(result.reason_code, "HEALTH_COMPLETE_FRESH_SYNTHETIC")
        self.assertIsNone(result.notice_token)
        self.assertFalse(result.audible_intent)
        self.assertFalse(result.dispatch_permitted)
        self.assertFalse(result.production_approved)

    def test_32_upload_attempt_control_a_is_versioned_explicitly_synthetic_evidence(self):
        descriptor, upload_attempt, receipt = self._p6_receipt_fixture("control-a")
        self.assertEqual(upload_attempt.schema_version, "p7-cp04-upload-attempt-fixture/1")
        self.assertEqual(upload_attempt.provenance, "synthetic_fixture")
        self.assertTrue(upload_attempt.synthetic)
        self.assertFalse(upload_attempt.production_approved)
        self.assertEqual(upload_attempt.descriptor_fingerprint_sha256, descriptor.fingerprint_sha256)
        self.assertRegex(upload_attempt.evidence_sha256, r"^[0-9a-f]{64}$")
        self.assertEqual(receipt.schema_version, "p7-cp04-p6-receipt-fixture/2")
        self.assertEqual(receipt.attempt_id, upload_attempt.attempt_id)
        with self.assertRaises(EvidenceRefused):
            replace(upload_attempt, schema_version="unversioned-proposal")
        with self.assertRaises(EvidenceRefused):
            replace(upload_attempt, production_approved=True)
        with self.assertRaises(EvidenceRefused):
            replace(upload_attempt, outcome="accepted")
        with self.assertRaises(EvidenceRefused):
            replace(receipt, schema_version="p7-cp04-p6-receipt-fixture/1")

    def test_33_upload_attempt_control_b_binds_exact_attempt_and_capture_identity(self):
        now = cp03_ts(5)
        descriptor, upload_attempt, receipt = self._p6_receipt_fixture("control-b")
        valid = self._evaluate(
            now, capture_descriptors=(descriptor,), upload_attempts=(upload_attempt,),
            p6_receipts=(receipt,),
        )
        self.assertEqual(valid.indicator_state, "YELLOW_NOTICE")
        self.assertEqual(receipt.attempt_id, upload_attempt.attempt_id)
        self.assertEqual(receipt.capture_id, upload_attempt.capture_id)

        missing_attempt = replace(receipt, attempt_id="attempt-fixture-cp04-missing")
        missing_result = self._evaluate(
            now, capture_descriptors=(descriptor,), upload_attempts=(upload_attempt,),
            p6_receipts=(missing_attempt,),
        )
        self.assertEqual(missing_result.indicator_state, "RED_UNAVAILABLE")
        wrong_capture = replace(upload_attempt, capture_id="capture-fixture-cp04-other")
        capture_result = self._evaluate(
            now, capture_descriptors=(descriptor,), upload_attempts=(wrong_capture,),
            p6_receipts=(receipt,),
        )
        self.assertEqual(capture_result.indicator_state, "RED_UNAVAILABLE")

    def test_34_upload_attempt_control_c_binds_all_five_scope_dimensions(self):
        now = cp03_ts(5)
        descriptor, upload_attempt, receipt = self._p6_receipt_fixture("control-c")
        for dimension in self.claims:
            changed = dict(self.claims)
            changed[dimension] = fixture_scope("other")[dimension]
            foreign_identity = ScopeIdentity.from_mapping(changed)
            foreign_attempt = replace(
                upload_attempt, node_id=foreign_identity.device_id,
                scope_identity=foreign_identity,
            )
            with self.subTest(dimension=dimension):
                result = self._evaluate(
                    now, capture_descriptors=(descriptor,), upload_attempts=(foreign_attempt,),
                    p6_receipts=(receipt,),
                )
                self.assertEqual(result.indicator_state, "RED_UNAVAILABLE")
                self.assertEqual(result.reason_code, "P4_RECEIPT_FIXTURE_CONTEXT_INCOMPATIBLE")

    def test_35_upload_attempt_control_d_binds_exact_descriptor_fingerprint(self):
        now = cp03_ts(5)
        descriptor, upload_attempt, receipt = self._p6_receipt_fixture("control-d")
        variants = (
            replace(descriptor, bytes_sha256="b" * 64),
            replace(descriptor, byte_length=descriptor.byte_length + 1),
            replace(descriptor, resource_id="camera-fixture-secondary"),
        )
        for index, changed_descriptor in enumerate(variants):
            with self.subTest(descriptor_variant=index):
                result = self._evaluate(
                    now, capture_descriptors=(changed_descriptor,),
                    upload_attempts=(upload_attempt,), p6_receipts=(receipt,),
                )
                self.assertEqual(result.indicator_state, "RED_UNAVAILABLE")
                self.assertEqual(result.reason_code, "P4_RECEIPT_FIXTURE_CONTEXT_INCOMPATIBLE")
        wrong_attempt_fingerprint = replace(
            upload_attempt, descriptor_fingerprint_sha256="0" * 64,
        )
        result = self._evaluate(
            now, capture_descriptors=(descriptor,),
            upload_attempts=(wrong_attempt_fingerprint,), p6_receipts=(receipt,),
        )
        self.assertEqual(result.indicator_state, "RED_UNAVAILABLE")

    def test_36_upload_attempt_control_e_only_handed_off_or_indeterminate_is_receipt_eligible(self):
        now = cp03_ts(5)
        for outcome in ("HANDED_OFF", "INDETERMINATE"):
            descriptor, upload_attempt, receipt = self._p6_receipt_fixture(
                f"control-e-eligible-{outcome.lower()}", outcome=outcome,
            )
            result = self._evaluate(
                now, capture_descriptors=(descriptor,), upload_attempts=(upload_attempt,),
                p6_receipts=(receipt,),
            )
            self.assertEqual(result.indicator_state, "YELLOW_NOTICE")

        for outcome in (
            "RESERVED_BEFORE_HANDOFF", "POSSIBLY_HANDED_OFF",
            "DEFINITELY_REFUSED", "DEFINITELY_NOT_HANDED_OFF",
        ):
            descriptor, upload_attempt, receipt = self._p6_receipt_fixture(
                f"control-e-ineligible-{outcome.lower()}", outcome=outcome,
            )
            result = self._evaluate(
                now, capture_descriptors=(descriptor,), upload_attempts=(upload_attempt,),
                p6_receipts=(receipt,),
            )
            self.assertEqual(result.indicator_state, "RED_UNAVAILABLE")
            self.assertEqual(result.reason_code, "P4_RECEIPT_FIXTURE_CONTEXT_INCOMPATIBLE")

    def test_37_upload_attempt_control_f_enforces_capture_attempt_receipt_time_order(self):
        now = cp03_ts(5)
        descriptor, upload_attempt, receipt = self._p6_receipt_fixture("control-f")
        cases = (
            (replace(upload_attempt, started_at=shift_utc(descriptor.captured_at, -1)), receipt),
            (replace(upload_attempt, completed_at=shift_utc(upload_attempt.started_at, -1)), receipt),
            (replace(upload_attempt, completed_at=shift_utc(now, 1)), receipt),
            (upload_attempt, replace(receipt, observed_at=shift_utc(upload_attempt.completed_at, -1))),
            (upload_attempt, replace(receipt, observed_at=shift_utc(now, 1))),
        )
        for index, (changed_attempt, changed_receipt) in enumerate(cases):
            with self.subTest(time_order_case=index):
                result = self._evaluate(
                    now, capture_descriptors=(descriptor,), upload_attempts=(changed_attempt,),
                    p6_receipts=(changed_receipt,),
                )
                self.assertEqual(result.indicator_state, "RED_UNAVAILABLE")
                self.assertEqual(result.reason_code, "P4_RECEIPT_FIXTURE_CONTEXT_INCOMPATIBLE")

    def test_38_upload_attempt_control_g_alone_never_substitutes_for_a_durable_receipt(self):
        now = cp03_ts(5)
        for outcome in ("HANDED_OFF", "INDETERMINATE"):
            descriptor, upload_attempt, _receipt = self._p6_receipt_fixture(
                f"control-g-{outcome.lower()}", outcome=outcome,
            )
            with self.subTest(outcome=outcome):
                result = self._evaluate(
                    now, capture_descriptors=(descriptor,), upload_attempts=(upload_attempt,),
                    p6_receipts=(),
                )
                self.assertEqual(result.indicator_state, "GREEN_HEALTHY")
                self.assertIsNone(result.notice_token)

        descriptor, upload_attempt, receipt = self._p6_receipt_fixture("control-g-missing-history")
        missing_history = self._evaluate(
            now, capture_descriptors=(descriptor,), upload_attempts=(),
            p6_receipts=(receipt,),
        )
        self.assertEqual(missing_history.indicator_state, "RED_UNAVAILABLE")
        self.assertEqual(missing_history.reason_code, "P4_RECEIPT_FIXTURE_CONTEXT_INCOMPATIBLE")
        self.assertEqual(upload_attempt.capture_id, receipt.capture_id)

    def test_39_upload_attempt_control_h_exact_replay_is_idempotent_and_conflict_fails_closed(self):
        now = cp03_ts(5)
        descriptor, upload_attempt, receipt = self._p6_receipt_fixture("control-h")
        first = self._evaluate(
            now, capture_descriptors=(descriptor,), upload_attempts=(upload_attempt,),
            p6_receipts=(receipt,),
        )
        replay = self._evaluate(
            now, capture_descriptors=(descriptor,), upload_attempts=(upload_attempt,),
            p6_receipts=(receipt,),
        )
        self.assertEqual(first.indicator_state, "YELLOW_NOTICE")
        self.assertEqual(replay.indicator_state, "YELLOW_NOTICE")
        self.assertEqual(first.notice_token, replay.notice_token)

        changed_attempt = replace(upload_attempt, outcome="INDETERMINATE")
        conflict = self._evaluate(
            now, capture_descriptors=(descriptor,), upload_attempts=(changed_attempt,),
            p6_receipts=(receipt,),
        )
        self.assertEqual(conflict.indicator_state, "RED_UNAVAILABLE")
        self.assertEqual(conflict.reason_code, "P4_RECEIPT_FIXTURE_REPLAY_CONFLICT")

    def test_40_audible_mute_refuses_untrusted_scope_and_foreign_node(self):
        authorization = AudibleMuteAuthorization(
            principal_id="principal-fixture-user-cp04",
            node_id=self.identity.device_id,
            scope_identity=self.identity,
            allowed_actions=frozenset({"audible_mute.set"}),
            grant_id="grant-fixture-mute-refusal",
        )
        request = {
            "mute_id": "mute-fixture-cp04-refusal",
            "muted_until": cp03_ts(5),
            "reason_code": "FIXTURE_AUDIBLE_USER_REQUEST",
            "trusted_scope": self.trusted,
            "caller_scope_claims": self.claims,
            "now": cp03_ts(1),
        }
        with self.assertRaises(MuteRefused):
            self.indicators.set_audible_mute(
                self.identity.device_id, authorization=None, **request,
            )

        foreign_claims = dict(self.claims)
        foreign_claims["farm_id"] = fixture_scope("b")["farm_id"]
        with self.assertRaises(ScopeRefused):
            self.indicators.set_audible_mute(
                self.identity.device_id, authorization=authorization,
                **{**request, "caller_scope_claims": foreign_claims},
            )

        foreign_node = fixture_scope("b")["device_id"]
        foreign_authorization = AudibleMuteAuthorization(
            principal_id="principal-fixture-user-cp04",
            node_id=foreign_node,
            scope_identity=self.identity,
            allowed_actions=frozenset({"audible_mute.set"}),
            grant_id="grant-fixture-mute-foreign-node",
        )
        with self.assertRaises(MuteRefused):
            self.indicators.set_audible_mute(
                foreign_node,
                authorization=foreign_authorization,
                **{**request, "mute_id": "mute-fixture-cp04-foreign-node"},
            )
        audit = self.indicators.audit_history(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
            node_id=self.identity.device_id,
        )
        self.assertFalse(any(item["action"] == "AUDIBLE_MUTE_SET" for item in audit))

    def test_41_per_node_indicator_and_critical_latch_are_scope_isolated(self):
        active_a = self._open_incident("two-node-isolation-a", escalated=True)
        red_a = self._evaluate(cp03_ts(0), incidents=(active_a,))
        self.assertEqual(red_a.indicator_state, "RED_CRITICAL")
        self.assertEqual(red_a.incident_ids, (active_a.incident_id,))

        claims_b = fixture_scope("b")
        identity_b = ScopeIdentity.from_mapping(claims_b)
        trusted_b = synthetic_scope_context(identity_b, context_ref="fixture-scope-cp04-node-b")
        policy_b = RequiredHealthPolicy(
            policy_id="health-policy-fixture-cp04-node-b",
            node_id=identity_b.device_id,
            scope_identity=identity_b,
            required_components=self.health_policy.required_components,
            optional_components=self.health_policy.optional_components,
        )
        now_b = cp03_ts(1)
        health_b = HealthSnapshot(
            node_id=identity_b.device_id,
            scope_identity=identity_b,
            snapshot_id="health-fixture-cp04-node-b",
            observed_at=now_b,
            fresh_until=shift_utc(now_b, 30),
            required_components=policy_b.required_components,
            component_states={name: "HEALTHY" for name in policy_b.required_components},
            liveness_state="ONLINE",
            freshness_state="FRESH",
            network_available=True,
            inhibited=False,
            clock_trusted=True,
            policy_version=policy_b.version,
            policy_id=policy_b.policy_id,
            policy_sha256=policy_b.fingerprint_sha256,
        )
        green_b = self.indicators.evaluate(
            identity_b.device_id,
            trusted_scope=trusted_b,
            caller_scope_claims=claims_b,
            now=now_b,
            health_snapshot=health_b,
            required_health_policy=policy_b,
            incidents=(),
            lifecycle_available=True,
            outbox_available=True,
        )
        self.assertEqual(green_b.indicator_state, "GREEN_HEALTHY")
        self.assertFalse(green_b.audible_intent)
        self.assertEqual(green_b.incident_ids, ())
        self.assertNotEqual(green_b.scope_sha256, red_a.scope_sha256)

        projection_a = self.indicators.read_projection(
            self.identity.device_id, trusted_scope=self.trusted,
            caller_scope_claims=self.claims, now=cp03_ts(2),
        )
        projection_b = self.indicators.read_projection(
            identity_b.device_id, trusted_scope=trusted_b,
            caller_scope_claims=claims_b, now=cp03_ts(3),
        )
        self.assertEqual(projection_a.indicator_state, "RED_CRITICAL")
        self.assertEqual(projection_a.incident_ids, (active_a.incident_id,))
        self.assertEqual(projection_b.indicator_state, "GREEN_HEALTHY")
        self.assertEqual(projection_b.incident_ids, ())

    def test_42_cp03_provider_failure_does_not_change_cp02_incident_truth(self):
        active = self._open_incident("provider-failure-domain-truth", escalated=True)
        outbox, _recipient, view, receipts, _confirmations, _attempts, _receipt, _confirmation = self._cp03_delivery(
            active, confirmed=False, suffix="provider-failure-domain-truth",
            outcome="permanent_failure",
        )
        self.assertEqual(view.state, "FAILED")
        self.assertEqual(len(receipts), 1)
        self.assertEqual(receipts[0].outcome, "permanent_failure")
        self.assertFalse(receipts[0].delivery_confirmed)
        before = self.cp02.get_incident(
            active.incident_id, active.episode_id,
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )
        self.assertEqual(before.status, "ACTIVE")

        intent = self.indicators.evaluate_from_candidates(
            self.identity.device_id,
            cp02_store=self.cp02,
            cp03_outbox=outbox,
            trusted_scope=self.trusted,
            caller_scope_claims=self.claims,
            now=cp03_ts(5),
            health_snapshot=self._health(cp03_ts(5)),
            required_health_policy=self.health_policy,
        )
        after = self.cp02.get_incident(
            active.incident_id, active.episode_id,
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )
        self.assertEqual(intent.indicator_state, "RED_CRITICAL")
        self.assertEqual(intent.incident_ids, (active.incident_id,))
        self.assertEqual(intent.severity_labels, ("S2",))
        self.assertTrue(intent.audible_intent)
        self.assertIsNone(intent.notice_token)
        self.assertEqual(after.status, "ACTIVE")
        self.assertEqual(after.episode_id, active.episode_id)
        self.assertIsNone(after.resolved_event_id)

    def test_43_foreign_scope_p6_receipt_is_refused_without_yellow(self):
        descriptor, upload_attempt, receipt = self._p6_receipt_fixture("foreign-receipt")
        foreign_identity = ScopeIdentity.from_mapping(fixture_scope("other"))
        foreign_receipt = replace(
            receipt, node_id=foreign_identity.device_id,
            scope_identity=foreign_identity,
        )
        result = self._evaluate(
            cp03_ts(5), capture_descriptors=(descriptor,),
            upload_attempts=(upload_attempt,), p6_receipts=(foreign_receipt,),
        )
        self.assertEqual(result.indicator_state, "RED_UNAVAILABLE")
        self.assertEqual(result.reason_code, "P4_RECEIPT_FIXTURE_CONTEXT_INCOMPATIBLE")
        self.assertIsNone(result.notice_token)

    def test_44_missing_or_invalid_retained_projection_fails_closed(self):
        active = self._open_incident("retained-projection-missing", escalated=True)
        initial = self._evaluate(cp03_ts(0), incidents=(active,))
        self.assertEqual(initial.indicator_state, "RED_CRITICAL")
        with sqlite3.connect(self.root / "indicators.sqlite3") as connection:
            connection.execute(
                "DELETE FROM cp04_indicator_projection WHERE node_id=?",
                (self.identity.device_id,),
            )
            connection.commit()
        missing = self.indicators.read_projection(
            self.identity.device_id, trusted_scope=self.trusted,
            caller_scope_claims=self.claims, now=cp03_ts(1),
        )
        self.assertEqual(missing.indicator_state, "RED_CRITICAL")
        self.assertEqual(missing.reason_code, "RETAINED_CP02_CRITICAL_FAULT")
        self.assertEqual(missing.incident_ids, (active.incident_id,))
        self.assertTrue(missing.audible_intent)

        invalid_path = self.root / "invalid-retained-projection.sqlite3"
        invalid_store = IndicatorStore(invalid_path, initialized_at=CP03_BASE_TEXT)
        now = cp03_ts(0)
        valid = invalid_store.evaluate(
            self.identity.device_id, trusted_scope=self.trusted,
            caller_scope_claims=self.claims, now=now,
            health_snapshot=self._health(now),
            required_health_policy=self.health_policy,
            incidents=(), lifecycle_available=True, outbox_available=True,
        )
        self.assertEqual(valid.indicator_state, "GREEN_HEALTHY")
        with sqlite3.connect(invalid_path) as connection:
            connection.execute(
                "UPDATE cp04_indicator_projection SET health_policy_id=NULL WHERE node_id=?",
                (self.identity.device_id,),
            )
            connection.commit()
        with self.assertRaises(StoreSchemaError):
            invalid_store.read_projection(
                self.identity.device_id, trusted_scope=self.trusted,
                caller_scope_claims=self.claims, now=cp03_ts(1),
            )


if __name__ == "__main__":
    unittest.main()
