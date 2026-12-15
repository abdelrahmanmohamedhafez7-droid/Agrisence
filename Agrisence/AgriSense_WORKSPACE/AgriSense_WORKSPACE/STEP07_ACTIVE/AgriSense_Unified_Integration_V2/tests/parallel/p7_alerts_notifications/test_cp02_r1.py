"""Directive 06 CP02-R1 finite-correction controls; synthetic fixture only."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest

from scripts.parallel.p7_alerts_notifications.cp02_lifecycle import (
    CP02_DISEASE_FIXTURE_SOURCE_BLOB_SHA1,
    CP02_DISEASE_FIXTURE_SOURCE_REF,
    CP02_DISEASE_FIXTURE_SOURCE_VERSION,
    CP02_FIXTURE_SOURCE_BLOB_SHA1,
    CP02_FIXTURE_SOURCE_REF,
    CP02_FIXTURE_SOURCE_VERSION,
    F02C_SOURCE_BLOB_SHA1,
    F02C_SOURCE_REF,
    ActorAuthorizationRefused,
    AuthorityUnavailable,
    EventRejected,
    IncidentStore,
    InteractionRefused,
    PolicyMappingRefused,
    ProducerEvidence,
    RECOVERY_EVIDENCE_SCHEMA_VERSION,
    RECOVERY_POLICY_VERSION,
    RecoveryEvidence,
    ScopeIdentity,
    synthetic_actor_authorization,
    synthetic_simulation_context,
)
from scripts.parallel.p7_alerts_notifications.r1_seams import (
    ScopeMismatch,
    TrustedScopeContext,
    synthetic_scope_context,
)


BASE = datetime(2026, 12, 14, 10, 0, 0, tzinfo=timezone.utc)
_UNSET = object()
SCOPE_FIELDS = ("tenant_id", "farm_id", "plot_id", "crop_id", "device_id")


def clock(seconds: int) -> str:
    return (BASE + timedelta(seconds=seconds)).isoformat(timespec="seconds").replace("+00:00", "Z")


def fixture_scope(suffix: str = "a") -> dict[str, str]:
    return {
        "tenant_id": f"tenant-fixture-{suffix}",
        "farm_id": f"farm-fixture-{suffix}",
        "plot_id": f"plot-fixture-{suffix}",
        "crop_id": f"crop-fixture-{suffix}",
        "device_id": f"device-fixture-{suffix}",
    }


class CP02R1FiniteCorrectionTests(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory(prefix="p7-cp02-r1-")
        self.addCleanup(self._temp.cleanup)
        self.database_path = Path(self._temp.name) / "r1.sqlite3"
        self.store = IncidentStore(self.database_path)
        self.claims = fixture_scope("a")
        self.scope_identity = ScopeIdentity.from_mapping(self.claims)
        self.scope_context = synthetic_scope_context(
            self.scope_identity, context_ref="fixture-scope-r1-a"
        )

    def _source(
        self, event_id: str, *, family: str = "fixture.pump_result",
        state: str = "flow_fault", source_ref: str = CP02_FIXTURE_SOURCE_REF,
        source_version: str = CP02_FIXTURE_SOURCE_VERSION,
        source_blob_sha1: str = CP02_FIXTURE_SOURCE_BLOB_SHA1,
        provenance: str = "synthetic_fixture", synthetic: bool = True,
    ) -> ProducerEvidence:
        if family.startswith("f02c."):
            source_ref = F02C_SOURCE_REF
            source_version = f"git-blob-sha1:{F02C_SOURCE_BLOB_SHA1}"
            source_blob_sha1 = F02C_SOURCE_BLOB_SHA1
            provenance = "f02c_projection"
            synthetic = False
        return ProducerEvidence(
            source_family=family,
            source_ref=source_ref,
            source_version=source_version,
            source_blob_sha1=source_blob_sha1,
            source_record_id=f"record-{event_id}",
            source_event_id=event_id,
            source_state=state,
            provenance=provenance,
            synthetic=synthetic,
        )

    def _kwargs(
        self, event_id: str, *, mapping_id: str | None,
        source: ProducerEvidence | None = None, resource_id: str | None = "pump-r1",
        observed_at: str | None | object = _UNSET,
        received_at: str | None = None, processed_at: str | None = None,
        simulation_seconds: int = 3, scope_claims=None, scope_context=None,
        recovery_evidence: RecoveryEvidence | None = None,
    ) -> dict:
        sim = clock(simulation_seconds)
        return {
            "source": source or self._source(event_id),
            "caller_scope_claims": dict(scope_claims or self.claims),
            "trusted_simulation": synthetic_simulation_context(
                scope_context or self.scope_context, sim,
            ),
            "source_observed_at": (
                clock(simulation_seconds - 3) if observed_at is _UNSET else observed_at
            ),
            "received_at": received_at or clock(simulation_seconds - 2),
            "processed_at": processed_at or clock(simulation_seconds - 1),
            "resource_id": resource_id,
            "mapping_id": mapping_id,
            "recovery_evidence": recovery_evidence,
        }

    def _admit(self, event_id: str, *, mapping_id: str | None,
               source: ProducerEvidence | None = None, resource_id: str | None = "pump-r1",
               observed_at: str | None | object = _UNSET,
               received_at: str | None = None, processed_at: str | None = None,
               simulation_seconds: int = 3, recovery_evidence=None,
               store: IncidentStore | None = None):
        return (store or self.store).admit_event(**self._kwargs(
            event_id, mapping_id=mapping_id, source=source, resource_id=resource_id,
            observed_at=observed_at, received_at=received_at, processed_at=processed_at,
            simulation_seconds=simulation_seconds, recovery_evidence=recovery_evidence,
        ))

    def _read_kwargs(self, *, claims=None, context=None):
        return {
            "trusted_scope": context or self.scope_context,
            "caller_scope_claims": dict(claims or self.claims),
        }

    def _record(self, event_id: str, *, claims=None, context=None, store=None):
        return (store or self.store).event_record(
            event_id, **self._read_kwargs(claims=claims, context=context)
        )

    def _snapshot(self, incident_id: str, episode_id: str, *, claims=None, context=None, store=None):
        return (store or self.store).get_incident(
            incident_id, episode_id,
            **self._read_kwargs(claims=claims, context=context),
        )

    def _recovery(self, event_id: str, opened, *, observed_at: str, simulation_seconds: int,
                  mapping_id: str = "cp02.fixture.no_flow_recovery.v1"):
        source = self._source(event_id, state="confirmed")
        evidence = RecoveryEvidence(
            evidence_id=f"recovery-{event_id}",
            schema_version=RECOVERY_EVIDENCE_SCHEMA_VERSION,
            target_incident_id=opened.incident_id,
            target_episode_id=opened.episode_id,
            resource_type="pump",
            resource_id="pump-r1",
            fault_code="NO_FLOW",
            source_event_id=event_id,
            observed_at=observed_at,
            evidence_state="clear",
            policy_version=RECOVERY_POLICY_VERSION,
            provenance="synthetic_fixture",
            synthetic=True,
        )
        return self._admit(
            event_id, mapping_id=mapping_id, source=source, resource_id="pump-r1",
            observed_at=observed_at, simulation_seconds=simulation_seconds,
            recovery_evidence=evidence,
        )

    def test_R1_01_versioned_fixture_mappings_cover_degradation_families(self):
        # Preserve the earlier observation-only assertions: these labels remain
        # distinct from the separately versioned synthetic lifecycle mappings.
        old_observations = (
            (
                "r1-observation-unknown-window", "fixture.ventilation_window", "unknown_window",
                "cp02.fixture.vent_window_unknown.v1", None,
            ),
            (
                "r1-observation-offline", "f02c.liveness", "OFFLINE",
                "cp02.fixture.f02c_offline_observation.v1", None,
            ),
            (
                "r1-observation-camera-receipt", "fixture.camera.capture", "captured",
                "cp02.fixture.camera_capture_observation.v1", None,
            ),
        )
        observed = []
        for index, (event_id, family, state, mapping_id, resource_id) in enumerate(old_observations):
            source = self._source(event_id, family=family, state=state)
            result = self._admit(
                event_id, mapping_id=mapping_id, source=source, resource_id=resource_id,
                simulation_seconds=3 + index,
            )
            observed.append((result, self._record(result.event_id)))
        missing_inference = self._admit(
            "r1-observation-missing-model", mapping_id=None,
            source=self._source("r1-observation-missing-model",
                                family="fixture.camera.inference", state="unavailable"),
            resource_id=None, simulation_seconds=7, observed_at=None,
        )
        self.assertEqual(observed[0][0].decision,
                         "UNKNOWN_UNAVAILABLE_PRESERVED_NO_LIFECYCLE_EFFECT")
        self.assertEqual(observed[1][0].decision,
                         "OFFLINE_LABEL_PRESERVED_NOT_PHYSICAL_FAULT")
        self.assertEqual(observed[2][0].decision, "OBSERVATION_ONLY_NO_INCIDENT_POLICY")
        self.assertEqual(missing_inference.incident_id, None)
        self.assertEqual(self.store.counts(**self._read_kwargs())["incidents"], 0)
        with self.assertRaises(PolicyMappingRefused):
            self._admit(
                "r1-missing-inference-cannot-be-disease",
                mapping_id="cp02.r1.fixture.disease_completed_inference.v1",
                source=self._source("r1-missing-inference-cannot-be-disease",
                                    family="fixture.camera.inference", state="unavailable"),
                resource_id="disease-unavailable-r1", simulation_seconds=8,
            )
        with self.assertRaises(PolicyMappingRefused):
            self._admit(
                "r1-camera-receipt-cannot-be-disease",
                mapping_id="cp02.r1.fixture.disease_completed_inference.v1",
                source=self._source("r1-camera-receipt-cannot-be-disease",
                                    family="fixture.camera.capture", state="captured"),
                resource_id="disease-camera-receipt-r1", simulation_seconds=9,
            )

        cases = (
            ("unknown-window-fault", "fixture.ventilation_window", "unknown_window",
             "cp02.r1.fixture.unknown_window_fault.v1", "vent-window-r1",
             "WINDOW_STATE_UNAVAILABLE", "UNKNOWN_UNAVAILABLE"),
            ("offline-device-fault", "f02c.liveness", "OFFLINE",
             "cp02.r1.fixture.offline_device_evidence.v1", "device-r1",
             "DEVICE_LIVENESS_UNAVAILABLE", "OFFLINE_LABEL"),
            ("invalid-sensor-fault", "fixture.sensor", "invalid",
             "cp02.r1.fixture.invalid_sensor_evidence.v1", "sensor-invalid-r1",
             "SENSOR_EVIDENCE_INVALID", "SYNTHETIC_FIXTURE"),
            ("stale-sensor-fault", "fixture.sensor", "STALE",
             "cp02.r1.fixture.stale_sensor_evidence.v1", "sensor-stale-r1",
             "SENSOR_EVIDENCE_STALE", "STALE"),
            ("camera-failure-fault", "fixture.camera.capture", "failed",
             "cp02.r1.fixture.camera_capture_failed.v1", "camera-r1",
             "CAMERA_CAPTURE_UNAVAILABLE", "SYNTHETIC_FIXTURE"),
            ("model-unavailable-fault", "fixture.camera.inference", "unavailable",
             "cp02.r1.fixture.model_unavailable.v1", "model-r1",
             "MODEL_INFERENCE_UNAVAILABLE", "UNKNOWN_UNAVAILABLE"),
            ("model-failed-fault", "fixture.camera.inference", "failed",
             "cp02.r1.fixture.model_failed.v1", "model-failed-r1",
             "MODEL_INFERENCE_FAILED", "SYNTHETIC_FIXTURE"),
            ("optional-component-degraded", "fixture.optional_component", "degraded",
             "cp02.r1.fixture.optional_component_degraded.v1", "optional-r1",
             "OPTIONAL_COMPONENT_DEGRADED", "SYNTHETIC_FIXTURE"),
        )
        results = []
        for index, (event_id, family, state, mapping_id, resource_id, fault_code, status) in enumerate(cases):
            result = self._admit(
                event_id, mapping_id=mapping_id,
                source=self._source(event_id, family=family, state=state),
                resource_id=resource_id, simulation_seconds=10 + index * 10,
            )
            record = self._record(result.event_id)
            results.append((result, record, fault_code, status))

        disease_id = "r1-completed-synthetic-disease-inference"
        disease_source = self._source(
            disease_id, family="fixture.disease.inference.completed",
            state="completed_with_synthetic_disease_finding",
            source_ref=CP02_DISEASE_FIXTURE_SOURCE_REF,
            source_version=CP02_DISEASE_FIXTURE_SOURCE_VERSION,
            source_blob_sha1=CP02_DISEASE_FIXTURE_SOURCE_BLOB_SHA1,
        )
        disease = self._admit(
            disease_id, mapping_id="cp02.r1.fixture.disease_completed_inference.v1",
            source=disease_source, resource_id="disease-inference-r1",
            simulation_seconds=100,
        )
        disease_record = self._record(disease.event_id)
        results.append((disease, disease_record,
                        "SYNTHETIC_DISEASE_INFERENCE_FINDING", "SYNTHETIC_FIXTURE"))

        self.assertEqual(len(results), 9)
        self.assertTrue(all(result.decision == "INCIDENT_OPENED" for result, *_ in results))
        self.assertEqual(len({result.incident_id for result, *_ in results}), len(results))
        for result, record, expected_fault, expected_status in results:
            with self.subTest(mapping=record["mapping_id"]):
                self.assertEqual(record["fault_code"], expected_fault)
                self.assertEqual(record["evidence_status"], expected_status)
                mapping = record["payload"]["synthetic_mapping"]
                self.assertTrue(mapping["mapping_id"].endswith(".v1"))
                self.assertFalse(mapping["production_approved"])
                self.assertEqual(mapping["policy_classification"], "SYNTHETIC_FIXTURE_ONLY")
                self.assertFalse(record["payload"]["admission"]["production_approved"])

        # Receipt of a camera image remains observation-only. Disease evidence is a
        # distinct completed synthetic inference contract, not a camera receipt.
        camera_record = observed[2][1]
        self.assertIsNone(camera_record["incident_id"])
        self.assertEqual(camera_record["payload"]["synthetic_mapping"]["effect"], "OBSERVATION")
        self.assertEqual(disease_record["source_family"], "fixture.disease.inference.completed")
        self.assertEqual(disease_record["source_state"], "completed_with_synthetic_disease_finding")
        disease_fixture = json.loads((Path(__file__).parent / "fixtures" /
                                      "cp02_disease_inference_completed_v1.json").read_text())
        self.assertEqual(disease_fixture["inference_status"], "completed")
        self.assertFalse(disease_fixture["clinical_diagnosis"])
        self.assertFalse(disease_fixture["missing_or_inconclusive_is_disease"])
        self.assertFalse(disease_fixture["production_approved"])
        self.assertEqual(self.store.counts(**self._read_kwargs())["incidents"], 9)

    def test_R1_02_mappings_bind_source_ref_version_blob_and_provenance(self):
        base = self._source("r1-source-binding", family="fixture.camera.capture", state="failed")
        mismatches = (
            replace(base, source_ref="tests/unsupported/producer.json"),
            replace(base, source_version="p7-cp02-fixture/999"),
            replace(base, source_blob_sha1="f" * 40),
            replace(base, source_state="captured"),
            replace(base, source_family="fixture.camera.inference"),
            replace(base, provenance="source_projection", synthetic=False),
        )
        for index, source in enumerate(mismatches):
            with self.subTest(mismatch=index):
                with self.assertRaises(PolicyMappingRefused):
                    self._admit(
                        f"r1-source-binding-{index}",
                        mapping_id="cp02.r1.fixture.camera_capture_failed.v1",
                        source=source, resource_id=f"camera-binding-{index}",
                    )

    def test_R1_02_unrelated_clocks_are_unordered_but_valid_newer_clock_can_resolve_and_recur(self):
        first_source = self._source("r1-clock-open", state="flow_fault")
        opened = self._admit(
            "r1-clock-open", mapping_id="cp02.fixture.no_flow.v1",
            source=first_source, resource_id="pump-r1", simulation_seconds=3,
            observed_at=clock(0),
        )
        self.assertEqual(opened.decision, "INCIDENT_OPENED")

        # The source event identity changes, while the mapping supplies the same
        # stable clock identity; producer event IDs never stand in for that clock.
        same_clock = self._admit(
            "r1-clock-distinct-event", mapping_id="cp02.fixture.no_flow.v1",
            source=self._source("r1-clock-distinct-event", state="flow_fault"),
            resource_id="pump-r1", simulation_seconds=8, observed_at=clock(5),
        )
        same_clock_record = self._record(same_clock.event_id)
        first_record = self._record(opened.event_id)
        self.assertEqual(same_clock.decision,
                         "STORM_SUPPRESSED_CORRELATED_TO_ACTIVE_EPISODE")
        self.assertNotEqual(
            same_clock_record["payload"]["source_producer_assertion"]["source_event_id"],
            same_clock_record["payload"]["source_clock_id"],
        )
        self.assertEqual(same_clock_record["payload"]["source_clock_id"],
                         "cp02-fixture-clock/pump-result/1")
        self.assertEqual(first_record["payload"]["source_clock_id"],
                         same_clock_record["payload"]["source_clock_id"])
        self.assertNotEqual(
            first_record["payload"]["source_producer_assertion"]["source_event_id"],
            same_clock_record["payload"]["source_producer_assertion"]["source_event_id"],
        )

        unrelated_fault = self._admit(
            "r1-unrelated-clock-escalation",
            mapping_id="cp02.r1.fixture.no_flow_unrelated_clock_escalation.v1",
            source=self._source("r1-unrelated-clock-escalation", state="flow_fault"),
            resource_id="pump-r1", simulation_seconds=13, observed_at=clock(10),
        )
        self.assertEqual(unrelated_fault.decision, "UNORDERED_SOURCE_CLOCK_PRESERVED")
        self.assertEqual(self._snapshot(opened.incident_id, opened.episode_id).severity, "S1")

        valid_escalation = self._admit(
            "r1-valid-same-clock-escalation", mapping_id="cp02.fixture.no_flow_escalated.v1",
            source=self._source("r1-valid-same-clock-escalation", state="flow_fault"),
            resource_id="pump-r1", simulation_seconds=15, observed_at=clock(12),
        )
        self.assertEqual(valid_escalation.decision, "SEVERITY_ESCALATED")

        unrelated_recovery = self._recovery(
            "r1-unrelated-clock-recovery", opened, observed_at=clock(20),
            simulation_seconds=23,
            mapping_id="cp02.r1.fixture.no_flow_unrelated_clock_recovery.v1",
        )
        self.assertEqual(unrelated_recovery.decision, "UNORDERED_SOURCE_CLOCK_PRESERVED")
        self.assertEqual(self._snapshot(opened.incident_id, opened.episode_id).status, "ACTIVE")
        self.assertIsNotNone(self._record(unrelated_fault.event_id))
        self.assertIsNotNone(self._record(unrelated_recovery.event_id))

        # A later simulation time with an equal source observation is ambiguous
        # within the clock and cannot escalate or clear.
        old_same_clock = self._admit(
            "r1-old-source-observation-later-simulation",
            mapping_id="cp02.fixture.no_flow_escalated.v1",
            source=self._source("r1-old-source-observation-later-simulation",
                                state="flow_fault"),
            resource_id="pump-r1", simulation_seconds=30, observed_at=clock(12),
        )
        self.assertEqual(old_same_clock.decision, "ORDERING_AMBIGUOUS_PRESERVED")
        self.assertEqual(self._snapshot(opened.incident_id, opened.episode_id).severity, "S2")

        valid_recovery = self._recovery(
            "r1-valid-newer-recovery", opened, observed_at=clock(33), simulation_seconds=36,
        )
        self.assertEqual(valid_recovery.decision, "INCIDENT_RESOLVED_BY_SYNTHETIC_EVIDENCE")
        recurrence = self._admit(
            "r1-valid-newer-recurrence", mapping_id="cp02.fixture.no_flow.v1",
            source=self._source("r1-valid-newer-recurrence", state="flow_fault"),
            resource_id="pump-r1", simulation_seconds=41, observed_at=clock(38),
        )
        self.assertEqual(recurrence.decision, "NEW_EPISODE_OPENED")
        self.assertNotEqual(recurrence.episode_id, opened.episode_id)
        self.assertEqual(self.store.counts(**self._read_kwargs())["incidents"], 2)

    def test_R1_03_fixture_time_consistency_gates_open_escalate_and_recovery(self):
        future_open = self._admit(
            "r1-future-open", mapping_id="cp02.fixture.no_flow.v1",
            source=self._source("r1-future-open", state="flow_fault"),
            resource_id="pump-r1", observed_at=clock(20),
            received_at=clock(1), processed_at=clock(2), simulation_seconds=3,
        )
        self.assertEqual(
            future_open.decision,
            "FUTURE_SOURCE_OBSERVATION_PRESERVED_NO_LIFECYCLE_EFFECT",
        )
        future_record = self._record(future_open.event_id)
        self.assertEqual(future_record["source_observed_at"], clock(20))
        self.assertEqual(future_record["received_at"], clock(1))
        self.assertEqual(future_record["processed_at"], clock(2))
        self.assertEqual(future_record["simulation_at"], clock(3))
        self.assertEqual(future_record["payload"]["time_consistency_status"],
                         "FUTURE_SOURCE_OBSERVATION")

        opened = self._admit(
            "r1-time-valid-open", mapping_id="cp02.fixture.no_flow.v1",
            source=self._source("r1-time-valid-open", state="flow_fault"),
            resource_id="pump-r1", observed_at=clock(7), received_at=clock(8),
            processed_at=clock(9), simulation_seconds=10,
        )
        self.assertEqual(opened.decision, "INCIDENT_OPENED")
        self.assertEqual(self._snapshot(opened.incident_id, opened.episode_id).severity, "S1")

        future_escalation = self._admit(
            "r1-future-escalation", mapping_id="cp02.fixture.no_flow_escalated.v1",
            source=self._source("r1-future-escalation", state="flow_fault"),
            resource_id="pump-r1", observed_at=clock(20), received_at=clock(12),
            processed_at=clock(13), simulation_seconds=14,
        )
        self.assertEqual(future_escalation.decision,
                         "FUTURE_SOURCE_OBSERVATION_PRESERVED_NO_LIFECYCLE_EFFECT")
        self.assertEqual(self._snapshot(opened.incident_id, opened.episode_id).severity, "S1")

        after_receipt = self._admit(
            "r1-after-receipt-observation", mapping_id="cp02.fixture.no_flow_escalated.v1",
            source=self._source("r1-after-receipt-observation", state="flow_fault"),
            resource_id="pump-r1", observed_at=clock(16), received_at=clock(14),
            processed_at=clock(15), simulation_seconds=18,
        )
        self.assertEqual(after_receipt.decision,
                         "SOURCE_OBSERVATION_AFTER_RECEIPT_PRESERVED_NO_LIFECYCLE_EFFECT")

        invalid_order = self._admit(
            "r1-invalid-receipt-processing-order",
            mapping_id="cp02.fixture.no_flow_escalated.v1",
            source=self._source("r1-invalid-receipt-processing-order", state="flow_fault"),
            resource_id="pump-r1", observed_at=clock(19), received_at=clock(21),
            processed_at=clock(20), simulation_seconds=22,
        )
        self.assertEqual(invalid_order.decision,
                         "INVALID_TIME_ORDER_PRESERVED_NO_LIFECYCLE_EFFECT")
        self.assertEqual(self._snapshot(opened.incident_id, opened.episode_id).severity, "S1")

        future_recovery = self._recovery(
            "r1-future-recovery", opened, observed_at=clock(40), simulation_seconds=30,
        )
        self.assertEqual(future_recovery.decision,
                         "FUTURE_SOURCE_OBSERVATION_PRESERVED_NO_LIFECYCLE_EFFECT")
        self.assertEqual(self._snapshot(opened.incident_id, opened.episode_id).status, "ACTIVE")

        valid_recovery = self._recovery(
            "r1-time-valid-recovery", opened, observed_at=clock(25), simulation_seconds=28,
        )
        self.assertEqual(valid_recovery.decision, "INCIDENT_RESOLVED_BY_SYNTHETIC_EVIDENCE")
        future_recurrence = self._admit(
            "r1-future-recurrence", mapping_id="cp02.fixture.no_flow.v1",
            source=self._source("r1-future-recurrence", state="flow_fault"),
            resource_id="pump-r1", observed_at=clock(50), received_at=clock(31),
            processed_at=clock(32), simulation_seconds=33,
        )
        self.assertEqual(future_recurrence.decision,
                         "FUTURE_SOURCE_OBSERVATION_PRESERVED_NO_LIFECYCLE_EFFECT")
        self.assertEqual(self.store.counts(**self._read_kwargs())["incidents"], 1)

    def test_R1_03_invalid_and_unavailable_source_timing_never_authorizes_state(self):
        invalid = self._admit(
            "r1-invalid-source-time", mapping_id="cp02.fixture.no_flow.v1",
            source=self._source("r1-invalid-source-time", state="flow_fault"),
            resource_id="pump-r1", observed_at="not-an-f01-timestamp",
            received_at=clock(1), processed_at=clock(2), simulation_seconds=3,
        )
        unavailable = self._admit(
            "r1-unavailable-source-time", mapping_id="cp02.fixture.no_flow.v1",
            source=self._source("r1-unavailable-source-time", state="flow_fault"),
            resource_id="pump-r1", observed_at=None,
            received_at=clock(4), processed_at=clock(5), simulation_seconds=6,
        )
        self.assertEqual(invalid.evidence_status, "INVALID")
        self.assertEqual(invalid.decision, "INVALID_EVIDENCE_PRESERVED_NO_LIFECYCLE_EFFECT")
        self.assertEqual(unavailable.evidence_status, "UNAVAILABLE")
        self.assertEqual(unavailable.decision,
                         "UNKNOWN_UNAVAILABLE_PRESERVED_NO_LIFECYCLE_EFFECT")
        self.assertEqual(self.store.counts(**self._read_kwargs())["incidents"], 0)
        self.assertEqual(self._record(invalid.event_id)["source_observation_validation"], "INVALID")
        self.assertEqual(self._record(unavailable.event_id)["source_observation_validation"],
                         "UNAVAILABLE")

        # F01 requires an explicit, known offset and returns the original valid
        # lexical timestamp; CP02 retains that behavior without normalizing it.
        offset_timestamp = (BASE + timedelta(seconds=10)).isoformat(timespec="seconds")
        offset_event = self._admit(
            "r1-f01-offset-timestamp", mapping_id="cp02.fixture.no_flow.v1",
            source=self._source("r1-f01-offset-timestamp", state="flow_fault"),
            resource_id="pump-offset", observed_at=offset_timestamp,
            received_at=clock(11), processed_at=clock(12), simulation_seconds=13,
        )
        self.assertEqual(offset_event.decision, "INCIDENT_OPENED")
        self.assertEqual(self._record(offset_event.event_id)["source_observed_at"],
                         offset_timestamp)
        unknown_offset = (BASE + timedelta(seconds=20)).isoformat(timespec="seconds")[:-6] + "-00:00"
        invalid_offset = self._admit(
            "r1-f01-unknown-offset", mapping_id="cp02.fixture.no_flow.v1",
            source=self._source("r1-f01-unknown-offset", state="flow_fault"),
            resource_id="pump-unknown-offset", observed_at=unknown_offset,
            received_at=clock(21), processed_at=clock(22), simulation_seconds=23,
        )
        self.assertEqual(invalid_offset.evidence_status, "INVALID")
        self.assertEqual(self._record(invalid_offset.event_id)["source_observed_at"], unknown_offset)
        self.assertEqual(self.store.counts(**self._read_kwargs())["incidents"], 1)

    def test_R1_04_consumer_reads_and_aggregates_are_isolated_between_two_tenants(self):
        claims_a = fixture_scope("a")
        claims_b = fixture_scope("b")
        context_a = synthetic_scope_context(
            ScopeIdentity.from_mapping(claims_a), context_ref="fixture-scope-r1-tenant-a"
        )
        context_b = synthetic_scope_context(
            ScopeIdentity.from_mapping(claims_b), context_ref="fixture-scope-r1-tenant-b"
        )
        kwargs_a = self._kwargs(
            "r1-tenant-a-event", mapping_id="cp02.fixture.no_flow.v1",
            source=self._source("r1-tenant-a-event", state="flow_fault"),
            resource_id="pump-shared-label", simulation_seconds=3,
            scope_claims=claims_a, scope_context=context_a,
        )
        kwargs_b = self._kwargs(
            "r1-tenant-b-event", mapping_id="cp02.fixture.no_flow.v1",
            source=self._source("r1-tenant-b-event", state="flow_fault"),
            resource_id="pump-shared-label", simulation_seconds=3,
            scope_claims=claims_b, scope_context=context_b,
        )
        admitted_a = self.store.admit_event(**kwargs_a)
        admitted_b = self.store.admit_event(**kwargs_b)
        self.assertEqual(self.store.admit_event(**kwargs_a).decision, "REPLAY_SUPPRESSED")
        self.assertEqual(self.store.admit_event(**kwargs_b).decision, "REPLAY_SUPPRESSED")

        for label, claims, context, admitted in (
            ("a", claims_a, context_a, admitted_a),
            ("b", claims_b, context_b, admitted_b),
        ):
            auth = synthetic_actor_authorization(
                actor_id=f"operator-{label}", scope_context=context,
                allowed_actions=frozenset({"read"}), fixture_ref=f"actor-{label}",
            )
            for interaction_id in (f"r1-tenant-{label}-read", "r1-tenant-scoped-shared-id"):
                self.store.record_interaction(
                    interaction_id=interaction_id,
                    actor_id=f"operator-{label}", actor_scope_claims=claims,
                    actor_authorization=auth,
                    trusted_simulation=synthetic_simulation_context(context, clock(10)),
                    target_incident_id=admitted.incident_id,
                    target_episode_id=admitted.episode_id,
                    action="read", action_at=clock(8), received_at=clock(9),
                    processed_at=clock(10),
                )

        actor_a = synthetic_actor_authorization(
            actor_id="operator-a", scope_context=context_a,
            allowed_actions=frozenset({"read"}), fixture_ref="actor-a",
        )
        target_errors = []
        for target_id, target_episode, interaction_id in (
            (admitted_b.incident_id, admitted_b.episode_id, "r1-foreign-target"),
            ("unknown-incident-id", "unknown-episode-id", "r1-unknown-target"),
        ):
            with self.assertRaises(InteractionRefused) as caught:
                self.store.record_interaction(
                    interaction_id=interaction_id, actor_id="operator-a",
                    actor_scope_claims=claims_a, actor_authorization=actor_a,
                    trusted_simulation=synthetic_simulation_context(context_a, clock(13)),
                    target_incident_id=target_id, target_episode_id=target_episode,
                    action="read", action_at=clock(11), received_at=clock(12),
                    processed_at=clock(13),
                )
            target_errors.append(str(caught.exception))
        self.assertEqual(target_errors[0], target_errors[1])

        read_a = self._read_kwargs(claims=claims_a, context=context_a)
        read_b = self._read_kwargs(claims=claims_b, context=context_b)
        self.assertIsNotNone(self.store.get_incident(admitted_a.incident_id, admitted_a.episode_id, **read_a))
        self.assertIsNone(self.store.get_incident(admitted_b.incident_id, admitted_b.episode_id, **read_a))
        self.assertIsNone(self.store.incident(admitted_b.incident_id, admitted_b.episode_id, **read_a))
        self.assertIsNotNone(self.store.get_incident(admitted_b.incident_id, admitted_b.episode_id, **read_b))
        self.assertIsNone(self.store.get_incident(admitted_a.incident_id, admitted_a.episode_id, **read_b))

        self.assertEqual([item["event_id"] for item in self.store.event_history(**read_a)],
                         [admitted_a.event_id])
        self.assertEqual([item["event_id"] for item in self.store.event_history(**read_b)],
                         [admitted_b.event_id])
        self.assertIsNone(self.store.event_record(admitted_b.event_id, **read_a))
        self.assertIsNone(self.store.event_record(admitted_a.event_id, **read_b))
        self.assertEqual(self.store.event_attempt_history(admitted_b.event_id, **read_a), ())
        self.assertEqual(self.store.event_attempt_history(admitted_a.event_id, **read_b), ())
        self.assertEqual({row["event_id"] for row in self.store.event_attempt_history(**read_a)},
                         {admitted_a.event_id})
        self.assertEqual({row["event_id"] for row in self.store.event_attempt_history(**read_b)},
                         {admitted_b.event_id})
        self.assertEqual(self.store.audit_history(admitted_b.incident_id, **read_a), ())
        self.assertEqual(self.store.audit_history(admitted_a.incident_id, **read_b), ())
        self.assertEqual(self.store.interaction_history(admitted_b.incident_id, **read_a), ())
        self.assertEqual(self.store.interaction_history(admitted_a.incident_id, **read_b), ())
        self.assertEqual(len(self.store.audit_history(admitted_a.incident_id, **read_a)), 1)
        self.assertEqual(len(self.store.audit_history(admitted_b.incident_id, **read_b)), 1)
        self.assertEqual(len(self.store.interaction_history(admitted_a.incident_id, **read_a)), 2)
        self.assertEqual(len(self.store.interaction_history(admitted_b.incident_id, **read_b)), 2)
        expected = {"events": 1, "attempts": 2, "incidents": 1, "audit": 1, "interactions": 2}
        self.assertEqual(self.store.counts(**read_a), expected)
        self.assertEqual(self.store.counts(**read_b), expected)
        self.assertEqual(len(self.store.incidents(**read_a)), 1)
        self.assertEqual(len(self.store.incidents(**read_b)), 1)

    def test_R1_04_every_read_boundary_requires_all_five_scope_dimensions(self):
        opened_a = self._admit(
            "r1-read-boundary-a", mapping_id="cp02.fixture.no_flow.v1",
            source=self._source("r1-read-boundary-a", state="flow_fault"),
            resource_id="pump-a", simulation_seconds=3,
        )
        claims_b = fixture_scope("b")
        context_b = synthetic_scope_context(
            ScopeIdentity.from_mapping(claims_b), context_ref="fixture-scope-read-b"
        )
        scoped_b = self._kwargs(
            "r1-read-boundary-b", mapping_id="cp02.fixture.no_flow.v1",
            source=self._source("r1-read-boundary-b", state="flow_fault"),
            resource_id="pump-b", simulation_seconds=4,
            scope_claims=claims_b, scope_context=context_b,
        )
        opened_b = self.store.admit_event(**scoped_b)
        b_kwargs = self._read_kwargs(claims=claims_b, context=context_b)

        calls = (
            ("get_incident", lambda read: self.store.get_incident(
                opened_b.incident_id, opened_b.episode_id, **read)),
            ("incident", lambda read: self.store.incident(
                opened_b.incident_id, opened_b.episode_id, **read)),
            ("incidents", lambda read: self.store.incidents(**read)),
            ("event_record", lambda read: self.store.event_record(opened_b.event_id, **read)),
            ("event_history", lambda read: self.store.event_history(**read)),
            ("event_attempt_history", lambda read: self.store.event_attempt_history(**read)),
            ("audit_history", lambda read: self.store.audit_history(opened_b.incident_id, **read)),
            ("interaction_history", lambda read: self.store.interaction_history(opened_b.incident_id, **read)),
            ("counts", lambda read: self.store.counts(**read)),
        )
        self.assertIsNotNone(self.store.get_incident(opened_a.incident_id, opened_a.episode_id,
                                                     **self._read_kwargs()))
        for name, invoke in calls:
            with self.subTest(boundary=name, missing_context=True):
                with self.assertRaises(TypeError):
                    invoke({})
            with self.subTest(boundary=name, wrong_context=True):
                wrong = dict(self.claims)
                wrong["tenant_id"] = "tenant-forged"
                with self.assertRaises(ScopeMismatch):
                    invoke(self._read_kwargs(claims=wrong))
            for dimension in SCOPE_FIELDS:
                wrong = dict(self.claims)
                wrong[dimension] = f"foreign-{dimension}"
                with self.subTest(boundary=name, dimension=dimension):
                    with self.assertRaises(ScopeMismatch):
                        invoke(self._read_kwargs(claims=wrong))

        unverified = TrustedScopeContext(self.scope_identity, "unverified", "unverified-read")
        with self.assertRaises(AuthorityUnavailable):
            self.store.counts(trusted_scope=unverified, caller_scope_claims=self.claims)
        self.assertEqual(self.store.incidents(**b_kwargs)[0].incident_id, opened_b.incident_id)


if __name__ == "__main__":
    unittest.main()
