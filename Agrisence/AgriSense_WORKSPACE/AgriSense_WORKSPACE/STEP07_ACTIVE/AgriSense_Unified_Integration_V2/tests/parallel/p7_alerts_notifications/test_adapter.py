"""Isolated CP01 tests for the pure P7 evidence adapter seam."""
from __future__ import annotations

import ast
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.parallel.p7_alerts_notifications.adapter import (  # noqa: E402
    DeliveryState,
    EvidenceError,
    EvidenceScope,
    NotificationCandidate,
    PolicyUnavailable,
    ScopeUnavailable,
    SourceEvidence,
    build_notification_candidate,
    classify_delivery_state,
    project_interaction_intent,
    request_indicator_intent,
    request_resolution,
)


class AdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.scope = EvidenceScope(
            tenant_id="tenant-test",
            farm_id="farm-test",
            plot_id="plot-test",
            crop_id="crop-test",
            device_id="device-test",
        )

    def evidence(
        self,
        *,
        source_family: str = "f02c.liveness",
        source_record_id: str = "receipt-test-1",
        source_event_id: str = "event-test-1",
        source_state: str = "OFFLINE",
        scope: EvidenceScope | None = None,
    ) -> SourceEvidence:
        return SourceEvidence(
            scope=scope or self.scope,
            source_family=source_family,
            source_record_id=source_record_id,
            source_event_id=source_event_id,
            source_state=source_state,
        )

    def test_candidate_key_matches_contract_vector(self):
        evidence = self.evidence()
        candidate = build_notification_candidate(evidence)
        self.assertEqual(
            candidate.candidate_id,
            "p7e-6539968eacb44c4fdba2b5345be9259a2ad024e2f0630a66856d7dc524cbeda2",
        )

    def test_exact_replay_produces_equal_deterministic_candidate(self):
        evidence = self.evidence()
        self.assertEqual(
            build_notification_candidate(evidence),
            build_notification_candidate(evidence),
        )

    def test_conflicting_same_identity_has_same_key_but_distinct_fingerprint(self):
        original = build_notification_candidate(self.evidence(source_state="OFFLINE"))
        conflict = build_notification_candidate(self.evidence(source_state="ONLINE"))
        self.assertEqual(original.candidate_id, conflict.candidate_id)
        self.assertNotEqual(original.evidence_sha256, conflict.evidence_sha256)
        self.assertEqual(original.source_state, "OFFLINE")
        self.assertEqual(conflict.source_state, "ONLINE")

    def test_distinct_source_events_are_not_ordered_or_erased_by_the_adapter(self):
        # No source clock/order rule is invented here. Separate immutable event identities
        # remain separate candidates; a durable owner must decide ordering and state.
        first = build_notification_candidate(self.evidence(source_event_id="event-older"))
        second = build_notification_candidate(self.evidence(source_event_id="event-newer"))
        self.assertNotEqual(first.candidate_id, second.candidate_id)
        self.assertEqual((first.source_event_id, second.source_event_id),
                         ("event-older", "event-newer"))

    def test_offline_liveness_is_not_promoted_to_stopped(self):
        candidate = build_notification_candidate(self.evidence(source_state="OFFLINE"))
        self.assertEqual(candidate.source_state, "OFFLINE")
        self.assertFalse(hasattr(candidate, "physical_state"))
        self.assertFalse(candidate.dispatch_permitted)

    def test_unknown_liveness_remains_unknown_and_unclassified(self):
        candidate = build_notification_candidate(self.evidence(source_state="UNKNOWN"))
        self.assertEqual(candidate.source_state, "UNKNOWN")
        self.assertEqual(candidate.classification_status, "UNCLASSIFIED_POLICY_UNAPPROVED")
        self.assertNotEqual(candidate.source_state, "ONLINE")

    def test_unknown_and_unavailable_freshness_are_not_normal(self):
        for state in ("UNKNOWN", "UNAVAILABLE"):
            with self.subTest(state=state):
                candidate = build_notification_candidate(self.evidence(
                    source_family="f02c.freshness", source_state=state))
                self.assertEqual(candidate.source_state, state)
                self.assertNotEqual(candidate.source_state, "FRESH")
                self.assertFalse(candidate.dispatch_permitted)

    def test_f02c_vocabulary_rejects_unapproved_normal_alias(self):
        with self.assertRaises(EvidenceError):
            self.evidence(source_family="f02c.liveness", source_state="NORMAL")
        with self.assertRaises(EvidenceError):
            self.evidence(source_family="f02c.freshness", source_state="NORMAL")

    def test_each_scope_dimension_is_required_and_unverified(self):
        complete = {
            "tenant_id": "tenant-test",
            "farm_id": "farm-test",
            "plot_id": "plot-test",
            "crop_id": "crop-test",
            "device_id": "device-test",
        }
        for dimension in complete:
            incomplete = dict(complete)
            incomplete[dimension] = ""
            with self.subTest(dimension=dimension):
                with self.assertRaises(ScopeUnavailable):
                    EvidenceScope(**incomplete)
        candidate = build_notification_candidate(self.evidence())
        self.assertEqual(candidate.scope_authority, "UNVERIFIED_CALLER_ASSERTION")
        self.assertFalse(candidate.dispatch_permitted)

    def test_ack_read_and_mute_are_inert_interaction_intents(self):
        candidate = build_notification_candidate(self.evidence(
            source_family="f03.command", source_state="acknowledged"))
        for action in ("acknowledge", "read", "mute"):
            with self.subTest(action=action):
                intent = project_interaction_intent(candidate, action)
                self.assertEqual(intent.candidate_id, candidate.candidate_id)
                self.assertFalse(intent.lifecycle_changed)
                self.assertFalse(intent.resolution_effect)
                self.assertEqual(intent.persistence_status, "NOT_IMPLEMENTED")
                self.assertEqual(candidate.resolution_status,
                                 "UNAVAILABLE_APPROVED_RECOVERY_CONTRACT")

    def test_interaction_rejects_resolution_and_malformed_actions(self):
        candidate = build_notification_candidate(self.evidence())
        for action in ("resolve", ["mute"], None):
            with self.subTest(action=repr(action)):
                with self.assertRaises(EvidenceError):
                    project_interaction_intent(candidate, action)

    def test_acknowledged_command_is_not_resolution_evidence(self):
        candidate = build_notification_candidate(self.evidence(
            source_family="f03.command", source_state="acknowledged"))
        self.assertEqual(candidate.source_state, "acknowledged")
        self.assertEqual(candidate.resolution_status,
                         "UNAVAILABLE_APPROVED_RECOVERY_CONTRACT")
        with self.assertRaises(PolicyUnavailable):
            request_resolution(candidate)

    def test_command_ack_is_not_measured_flow(self):
        candidate = build_notification_candidate(self.evidence(
            source_family="f03.command", source_state="acknowledged"))
        self.assertEqual(candidate.source_state, "acknowledged")
        self.assertFalse(hasattr(candidate, "delivered_ml"))
        self.assertFalse(hasattr(candidate, "flow_ml_per_min"))
        self.assertFalse(candidate.dispatch_permitted)

    def test_resolution_fails_closed_without_approved_recovery_contract(self):
        candidate = build_notification_candidate(self.evidence())
        with self.assertRaisesRegex(PolicyUnavailable, "approved recovery-evidence contract"):
            request_resolution(candidate)

    def test_upload_evidence_is_not_inference_or_diagnosis(self):
        candidate = build_notification_candidate(self.evidence(
            source_family="f01.image_upload", source_state="uploaded"))
        self.assertEqual(candidate.source_family, "f01.image_upload")
        self.assertEqual(candidate.source_state, "uploaded")
        self.assertEqual(candidate.classification_status, "UNCLASSIFIED_POLICY_UNAPPROVED")
        self.assertFalse(hasattr(candidate, "diagnosis"))
        self.assertFalse(hasattr(candidate, "inference"))

    def test_synthetic_camera_source_stays_unclassified(self):
        candidate = build_notification_candidate(self.evidence(
            source_family="f04.camera_simulation", source_state="frame_available"))
        self.assertEqual(candidate.source_family, "f04.camera_simulation")
        self.assertEqual(candidate.classification_status, "UNCLASSIFIED_POLICY_UNAPPROVED")
        self.assertFalse(candidate.dispatch_permitted)

    def test_indicator_colour_is_unavailable_until_p4_reconciliation(self):
        candidate_evidence = (self.evidence(),)
        with self.assertRaisesRegex(PolicyUnavailable, "P4/G04 requirements remain proposed"):
            request_indicator_intent(node_id="node-test", evidence=candidate_evidence)
        with self.assertRaises(ScopeUnavailable):
            request_indicator_intent(node_id="", evidence=candidate_evidence)

    def test_delivery_evidence_stages_remain_distinct(self):
        stages = (
            "not_attempted",
            "queued",
            "provider_accepted",
            "delivered",
            "provider_error",
            "unknown",
        )
        projected = tuple(classify_delivery_state(stage) for stage in stages)
        self.assertEqual(tuple(stage.value for stage in projected), stages)
        self.assertEqual(len(set(projected)), len(stages))

    def test_provider_error_is_not_delivery(self):
        self.assertEqual(classify_delivery_state("provider_error"), DeliveryState.PROVIDER_ERROR)
        self.assertNotEqual(classify_delivery_state("provider_error"), DeliveryState.DELIVERED)

    def test_unrecognized_delivery_claim_is_unknown_not_delivered(self):
        self.assertEqual(classify_delivery_state("success"), DeliveryState.UNKNOWN)
        self.assertEqual(classify_delivery_state(None), DeliveryState.UNKNOWN)

    def test_bad_optional_candidate_does_not_mutate_an_independent_candidate(self):
        independent = build_notification_candidate(self.evidence(source_event_id="independent"))
        before = independent
        with self.assertRaises(EvidenceError):
            self.evidence(source_event_id="bad", source_state="")
        self.assertEqual(independent, before)

    def test_adapter_imports_no_io_provider_or_production_route(self):
        source_path = ROOT / "scripts/parallel/p7_alerts_notifications/adapter.py"
        tree = ast.parse(source_path.read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imported.add(node.module or "")
        self.assertEqual(imported, {
            "__future__", "hashlib", "json", "dataclasses", "enum", "iot.f02c_contracts"
        })
        forbidden = {"sqlite3", "requests", "httpx", "fastapi", "iot.f03_outbox",
                     "api.app", "api.routes"}
        self.assertTrue(imported.isdisjoint(forbidden))


if __name__ == "__main__":
    unittest.main(verbosity=2)
