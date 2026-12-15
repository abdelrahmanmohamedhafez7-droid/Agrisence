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
        required_components=("camera", "inference", "lifecycle", "outbox", "network"),
        component_states=None,
        observed_at: str | None = None,
        fresh_until: str | None = None,
        liveness_state="ONLINE",
        freshness_state="FRESH",
        network_available=True,
        inhibited=False,
        clock_trusted=True,
    ) -> HealthSnapshot:
        states = component_states or {name: "HEALTHY" for name in required_components}
        return HealthSnapshot(
            node_id=self.identity.device_id,
            scope_identity=self.identity,
            snapshot_id="health-fixture-cp04-01",
            observed_at=observed_at or now,
            fresh_until=fresh_until or shift_utc(now, 30),
            required_components=tuple(required_components),
            component_states=states,
            liveness_state=liveness_state,
            freshness_state=freshness_state,
            network_available=network_available,
            inhibited=inhibited,
            clock_trusted=clock_trusted,
        )

    def _evaluate(self, now: str, *, incidents=(), health=None, **kwargs):
        kwargs.setdefault("lifecycle_available", True)
        kwargs.setdefault("outbox_available", True)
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
        bytes_sha256: str = "a" * 64,
    ) -> tuple[CaptureDescriptorFixture, P6ReceiptFixture]:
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
        receipt = P6ReceiptFixture(
            **common,
            receipt_id=f"receipt-fixture-cp04-{suffix}",
            observed_at=cp03_ts(observed_seconds),
        )
        return descriptor, receipt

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

    def _cp03_delivery(self, snapshot, *, confirmed: bool, grant: bool = True, suffix="a"):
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
        outbox.authorize_synthetic_dispatch(
            claim, trusted_scope=self.trusted, caller_scope_claims=self.claims,
            authorized_at=claim.claimed_at,
        )
        receipt = outbox.record_provider_outcome(
            claim, "accepted", trusted_scope=self.trusted,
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
        return outbox, recipient, view, receipts, confirmations, receipt, confirmation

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
        stale = self._health(now, fresh_until=now)
        unknown = self._health(now, liveness_state="UNKNOWN", freshness_state="UNKNOWN")
        inhibited = self._health(now, inhibited=True)
        offline = self._health(now, network_available=False)
        for snapshot in (missing, stale, unknown, inhibited, offline):
            with self.subTest(snapshot=snapshot.snapshot_id, states=dict(snapshot.component_states)):
                result = self._evaluate(now, health=snapshot)
                self.assertEqual(result.indicator_state, "RED_UNAVAILABLE")
                self.assertFalse(result.audible_intent)

    def test_02_active_cp02_s1_s2_candidate_map_and_unknown_rank_fail_closed(self):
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
        self.assertEqual(result_unmapped.indicator_state, "RED_UNAVAILABLE")
        self.assertEqual(result_unmapped.reason_code, "LIFECYCLE_SEVERITY_OR_STATE_UNMAPPED")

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
        outbox, recipient, view, receipts, confirmations, _receipt, _confirmation = self._cp03_delivery(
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
            receipts=receipts, confirmations=confirmations,
        )
        self.assertEqual(intent.indicator_state, "GREEN_HEALTHY")
        self.assertIsNone(intent.notice_token)

    def test_08_cp03_confirmation_stays_separate_from_p6_synthetic_receipt_notice(self):
        resolved = self._resolve_incident(self._open_incident("confirmed-notice"))
        outbox, recipient, view, receipts, confirmations, receipt, confirmation = self._cp03_delivery(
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

        # CP03's separate synthetic recipient confirmation is not a P4 camera
        # receipt and cannot create a yellow indicator by implication.
        cp03_only = self._evaluate(
            cp03_ts(5), incidents=(resolved,), notifications=(view,),
            receipts=receipts, confirmations=confirmations,
        )
        self.assertEqual(cp03_only.indicator_state, "GREEN_HEALTHY")
        self.assertIsNone(cp03_only.notice_token)

        descriptor, p6_receipt = self._p6_receipt_fixture("confirmed-notice")
        intent = self._evaluate(
            cp03_ts(5), incidents=(resolved,), notifications=(view,),
            receipts=receipts, confirmations=confirmations,
            capture_descriptors=(descriptor,), p6_receipts=(p6_receipt,),
        )
        self.assertEqual(intent.indicator_state, "YELLOW_NOTICE")
        self.assertEqual(intent.reason_code, "P6_SYNTHETIC_RECEIPT_FIXTURE")
        self.assertEqual(intent.notice_started_at, cp03_ts(4))
        self.assertEqual(intent.notice_until, cp03_ts(4 + YELLOW_DURATION_SECONDS))
        self.assertFalse(intent.audible_intent)
        self.assertFalse(intent.production_approved)
        expired = self._evaluate(
            intent.notice_until, incidents=(resolved,), notifications=(view,),
            receipts=receipts, confirmations=confirmations,
            capture_descriptors=(descriptor,), p6_receipts=(p6_receipt,),
        )
        self.assertEqual(expired.indicator_state, "GREEN_HEALTHY")
        self.assertEqual(expired.reason_code, "SYNTHETIC_NOTICE_EXPIRED")
        self.assertEqual(expired.notice_token, intent.notice_token)
        repeated = self._evaluate(
            shift_utc(intent.notice_until, 1), incidents=(resolved,), notifications=(view,),
            receipts=receipts, confirmations=confirmations,
            capture_descriptors=(descriptor,), p6_receipts=(p6_receipt,),
        )
        self.assertEqual(repeated.indicator_state, "GREEN_HEALTHY")
        self.assertEqual(repeated.notice_token, intent.notice_token)

    def test_09_cp03_confirmation_hash_scope_and_delivered_guard_fail_closed(self):
        resolved = self._resolve_incident(self._open_incident("confirmation-tamper"))
        outbox, _recipient, view, receipts, confirmations, _receipt, _confirmation = self._cp03_delivery(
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
            receipts=receipts, confirmations=(),
        )
        self.assertEqual(unsafe.indicator_state, "RED_UNAVAILABLE")
        self.assertEqual(unsafe.reason_code, "CP03_CONFIRMATION_CONTEXT_INCOMPATIBLE")
        self.assertFalse(unsafe.audible_intent)

    def test_10_recipient_read_requires_cp03_active_grant_and_has_nondisclosing_refusal(self):
        resolved = self._resolve_incident(self._open_incident("recipient-read"))
        outbox, recipient, _view, _receipts, _confirmations, _receipt, _confirmation = self._cp03_delivery(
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
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 1)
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
            caller_scope_claims=self.claims,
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

        descriptor, receipt = self._p6_receipt_fixture("separation")
        capture_only = self._evaluate(
            now, capture_descriptors=(descriptor,), p6_receipts=(),
        )
        self.assertEqual(capture_only.indicator_state, "GREEN_HEALTHY")
        self.assertIsNone(capture_only.notice_token)

        mismatched = replace(receipt, bytes_sha256="b" * 64)
        invalid = self._evaluate(
            now, capture_descriptors=(descriptor,), p6_receipts=(mismatched,),
        )
        self.assertEqual(invalid.indicator_state, "RED_UNAVAILABLE")
        self.assertEqual(invalid.reason_code, "P4_RECEIPT_FIXTURE_CONTEXT_INCOMPATIBLE")
        missing_descriptor = self._evaluate(
            now, p6_receipts=(receipt,),
        )
        self.assertEqual(missing_descriptor.indicator_state, "RED_UNAVAILABLE")

        critical = self._open_incident("receipt-priority", escalated=True)
        critical_result = self._evaluate(
            now, incidents=(critical,), capture_descriptors=(descriptor,), p6_receipts=(receipt,),
        )
        self.assertEqual(critical_result.indicator_state, "RED_CRITICAL")
        self.assertTrue(critical_result.audible_intent)
        self.assertIsNone(critical_result.notice_token)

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


if __name__ == "__main__":
    unittest.main()
