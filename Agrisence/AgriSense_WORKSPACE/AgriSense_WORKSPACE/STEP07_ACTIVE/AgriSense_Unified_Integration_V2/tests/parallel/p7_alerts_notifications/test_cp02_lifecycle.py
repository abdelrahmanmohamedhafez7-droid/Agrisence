"""CP02 C01-C20 controls for an isolated synthetic-only incident lifecycle."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import multiprocessing
from pathlib import Path
import sqlite3
import tempfile
import unittest

_UNSET = object()

from scripts.parallel.p7_alerts_notifications.cp02_lifecycle import (
    AuthorityUnavailable,
    EVENT_SCHEMA_VERSION,
    RECOVERY_EVIDENCE_SCHEMA_VERSION,
    RECOVERY_POLICY_VERSION,
    ActorAuthorizationRefused,
    CP02_FIXTURE_SOURCE_BLOB_SHA1,
    CP02_FIXTURE_SOURCE_REF,
    EventIdentityConflict,
    IncidentStore,
    InteractionIdentityConflict,
    InteractionRefused,
    PolicyMappingRefused,
    ProducerEvidence,
    RecoveryEvidence,
    ScopeIdentity,
    synthetic_actor_authorization,
    synthetic_simulation_context,
)
from scripts.parallel.p7_alerts_notifications.r1_seams import (
    F02C_SOURCE_BLOB_SHA1,
    ScopeMismatch,
    synthetic_scope_context,
)


BASE = datetime(2026, 12, 14, 10, 0, 0, tzinfo=timezone.utc)
SYNTHETIC_BLOB = CP02_FIXTURE_SOURCE_BLOB_SHA1


def clock(seconds: int) -> str:
    return (BASE + timedelta(seconds=seconds)).isoformat(timespec="seconds").replace("+00:00", "Z")


def fixture_scope() -> dict[str, str]:
    return {
        "tenant_id": "tenant-fixture-a",
        "farm_id": "farm-fixture-a",
        "plot_id": "plot-fixture-east",
        "crop_id": "crop-fixture-tomato",
        "device_id": "device-fixture-pump-1",
    }


def _cross_process_admit(database_path: str, start_gate, result_queue) -> None:
    """Spawn target: two processes submit one identical source event to one file."""
    try:
        start_gate.wait(timeout=10)
        claims = fixture_scope()
        identity = ScopeIdentity.from_mapping(claims)
        trusted = synthetic_scope_context(identity, context_ref="fixture-scope-main")
        simulation = synthetic_simulation_context(trusted, clock(3))
        source = ProducerEvidence(
            source_family="fixture.pump_result",
            source_ref=CP02_FIXTURE_SOURCE_REF,
            source_version="p7-cp02-fixture/1",
            source_blob_sha1=SYNTHETIC_BLOB,
            source_record_id="record-pump-main",
            source_event_id="cross-process-duplicate-01",
            source_state="flow_fault",
            provenance="synthetic_fixture",
            synthetic=True,
        )
        store = IncidentStore(database_path)
        result = store.admit_event(
            source=source,
            caller_scope_claims=claims,
            trusted_simulation=simulation,
            source_observed_at=clock(0),
            received_at=clock(1),
            processed_at=clock(2),
            resource_id="pump-main",
            mapping_id="cp02.fixture.no_flow.v1",
        )
        result_queue.put({"decision": result.decision, "event_id": result.event_id})
    except BaseException as exc:  # serialize child errors for a deterministic assertion
        result_queue.put({"error": f"{type(exc).__name__}: {exc}"})


class CP02LifecycleControlTests(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory(prefix="p7-cp02-lifecycle-")
        self.addCleanup(self._temp.cleanup)
        self.database_path = Path(self._temp.name) / "incidents.sqlite3"
        self.store = IncidentStore(self.database_path)
        self.claims = fixture_scope()
        self.scope_identity = ScopeIdentity.from_mapping(self.claims)
        self.scope_context = synthetic_scope_context(
            self.scope_identity, context_ref="fixture-scope-main"
        )

    def _scope_read_kwargs(self):
        return {
            "trusted_scope": self.scope_context,
            "caller_scope_claims": self.claims,
        }

    def _get_incident(self, incident_id, episode_id, *, store=None):
        return (store or self.store).get_incident(
            incident_id, episode_id, **self._scope_read_kwargs()
        )

    def _incidents(self, *, store=None):
        return (store or self.store).incidents(**self._scope_read_kwargs())

    def _event_record(self, event_id, *, store=None):
        return (store or self.store).event_record(
            event_id, **self._scope_read_kwargs()
        )

    def _event_attempt_history(self, event_id=None, *, store=None):
        return (store or self.store).event_attempt_history(
            event_id, **self._scope_read_kwargs()
        )

    def _audit_history(self, incident_id=None, episode_id=None, *, store=None):
        return (store or self.store).audit_history(
            incident_id, episode_id, **self._scope_read_kwargs()
        )

    def _interaction_history(self, incident_id=None, episode_id=None, *, store=None):
        return (store or self.store).interaction_history(
            incident_id, episode_id, **self._scope_read_kwargs()
        )

    def _counts(self, *, store=None):
        return (store or self.store).counts(**self._scope_read_kwargs())

    def _source(
        self,
        event_id: str,
        *,
        family: str = "fixture.pump_result",
        state: str = "flow_fault",
        resource_id: str = "pump-main",
        synthetic: bool = True,
    ) -> ProducerEvidence:
        if family.startswith("f02c."):
            return ProducerEvidence(
                source_family=family,
                source_ref="iot/f02c_contracts.py",
                source_version=f"git-blob-sha1:{F02C_SOURCE_BLOB_SHA1}",
                source_blob_sha1=F02C_SOURCE_BLOB_SHA1,
                source_record_id=f"record-{resource_id}",
                source_event_id=event_id,
                source_state=state,
                provenance="f02c_projection",
                synthetic=False,
            )
        return ProducerEvidence(
            source_family=family,
            source_ref=CP02_FIXTURE_SOURCE_REF,
            source_version="p7-cp02-fixture/1",
            source_blob_sha1=SYNTHETIC_BLOB,
            source_record_id=f"record-{resource_id}",
            source_event_id=event_id,
            source_state=state,
            provenance="synthetic_fixture" if synthetic else "source_projection",
            synthetic=synthetic,
        )

    def _event_kwargs(
        self,
        event_id: str,
        *,
        mapping_id: str | None = "cp02.fixture.no_flow.v1",
        source: ProducerEvidence | None = None,
        resource_id: str | None = "pump-main",
        scope_claims: dict[str, str] | None = None,
        observation_at: str | None | object = _UNSET,
        simulation_seconds: int = 3,
        received_at: str | None = None,
        processed_at: str | None = None,
        recovery_evidence: RecoveryEvidence | None = None,
    ) -> dict:
        claims = dict(scope_claims or self.claims)
        source = source or self._source(event_id, resource_id=resource_id or "none")
        observation = clock(simulation_seconds - 3) if observation_at is _UNSET else observation_at
        return {
            "source": source,
            "caller_scope_claims": claims,
            "trusted_simulation": synthetic_simulation_context(
                synthetic_scope_context(
                    ScopeIdentity.from_mapping(self.claims),
                    context_ref="fixture-scope-main",
                ),
                clock(simulation_seconds),
            ),
            "source_observed_at": observation,
            "received_at": received_at or clock(simulation_seconds - 2),
            "processed_at": processed_at or clock(simulation_seconds - 1),
            "resource_id": resource_id,
            "mapping_id": mapping_id,
            "recovery_evidence": recovery_evidence,
        }

    def _fault(self, event_id: str, *, mapping_id: str = "cp02.fixture.no_flow.v1",
               resource_id: str = "pump-main", simulation_seconds: int = 3,
               observation_at: str | None | object = _UNSET, store: IncidentStore | None = None):
        return (store or self.store).admit_event(**self._event_kwargs(
            event_id, mapping_id=mapping_id, resource_id=resource_id,
            simulation_seconds=simulation_seconds, observation_at=observation_at,
        ))

    def _recovery_evidence(self, *, event_id: str, opened, resource_type: str = "pump",
                           resource_id: str = "pump-main", fault_code: str = "NO_FLOW",
                           episode_id: str | None = None, observed_at: str | None = None,
                           schema_version: str = RECOVERY_EVIDENCE_SCHEMA_VERSION,
                           policy_version: str = RECOVERY_POLICY_VERSION,
                           synthetic: bool = True, provenance: str = "synthetic_fixture"):
        return RecoveryEvidence(
            evidence_id=f"recovery-evidence-{event_id}",
            schema_version=schema_version,
            target_incident_id=opened.incident_id,
            target_episode_id=episode_id or opened.episode_id,
            resource_type=resource_type,
            resource_id=resource_id,
            fault_code=fault_code,
            source_event_id=event_id,
            observed_at=observed_at or clock(10),
            evidence_state="clear",
            policy_version=policy_version,
            provenance=provenance,
            synthetic=synthetic,
        )

    def _valid_recovery(self, opened, event_id: str = "recovery-01", *,
                        simulation_seconds: int = 13, observation_at: str | None = None,
                        **evidence_overrides):
        observed = observation_at or clock(simulation_seconds - 3)
        evidence = self._recovery_evidence(
            event_id=event_id, opened=opened, observed_at=observed, **evidence_overrides
        )
        source = self._source(event_id, family="fixture.pump_result", state="confirmed")
        return self.store.admit_event(**self._event_kwargs(
            event_id,
            mapping_id="cp02.fixture.no_flow_recovery.v1",
            source=source,
            resource_id="pump-main",
            observation_at=observed,
            simulation_seconds=simulation_seconds,
            recovery_evidence=evidence,
        ))

    def _interaction(self, *, interaction_id: str, action: str,
                     incident_id: str, episode_id: str,
                     simulation_seconds: int = 10, actor_id: str = "operator-fixture-1",
                     claims: dict[str, str] | None = None,
                     trusted_scope=None, authorization=None):
        context = trusted_scope or synthetic_scope_context(
            ScopeIdentity.from_mapping(self.claims), context_ref="fixture-scope-main"
        )
        auth = authorization or synthetic_actor_authorization(
            actor_id="operator-fixture-1",
            scope_context=context,
            allowed_actions=frozenset({"acknowledge", "read", "mute"}),
            fixture_ref="fixture-actor-01",
        )
        sim = synthetic_simulation_context(context, clock(simulation_seconds))
        return self.store.record_interaction(
            interaction_id=interaction_id,
            actor_id=actor_id,
            actor_scope_claims=dict(claims or self.claims),
            actor_authorization=auth,
            trusted_simulation=sim,
            target_incident_id=incident_id,
            target_episode_id=episode_id,
            action=action,
            action_at=clock(simulation_seconds - 2),
            received_at=clock(simulation_seconds - 1),
            processed_at=clock(simulation_seconds),
        )

    def test_C01_low_tank_and_no_flow_have_distinct_scoped_incidents(self):
        low_tank = self.store.admit_event(**self._event_kwargs(
            "low-tank-01", mapping_id="cp02.fixture.low_tank.v1",
            source=self._source("low-tank-01", family="fixture.water_source",
                                state="faulted", resource_id="tank-main"),
            resource_id="tank-main", simulation_seconds=3,
        ))
        no_flow = self._fault("no-flow-01", resource_id="pump-main", simulation_seconds=4)
        self.assertEqual(low_tank.decision, "INCIDENT_OPENED")
        self.assertEqual(no_flow.decision, "INCIDENT_OPENED")
        self.assertNotEqual(low_tank.incident_id, no_flow.incident_id)
        low_snapshot = self._get_incident(low_tank.incident_id, low_tank.episode_id)
        flow_snapshot = self._get_incident(no_flow.incident_id, no_flow.episode_id)
        self.assertEqual((low_snapshot.resource_type, low_snapshot.fault_code), ("water_source", "LOW_TANK"))
        self.assertEqual((flow_snapshot.resource_type, flow_snapshot.fault_code), ("pump", "NO_FLOW"))
        self.assertEqual(low_snapshot.authority_class, "SYNTHETIC_FIXTURE_ONLY")
        self.assertFalse(low_snapshot.production_approved)

    def test_C02_unknown_window_and_offline_are_distinct_nonphysical_evidence(self):
        offline_source = self._source(
            "offline-01", family="f02c.liveness", state="OFFLINE", resource_id="pump-main"
        )
        offline = self.store.admit_event(**self._event_kwargs(
            "offline-01", mapping_id="cp02.fixture.f02c_offline_observation.v1",
            source=offline_source, resource_id=None, simulation_seconds=3,
        ))
        unknown_window_source = self._source(
            "window-unknown-01", family="fixture.ventilation_window",
            state="unknown_window", resource_id="vent-window-unknown",
        )
        window = self.store.admit_event(**self._event_kwargs(
            "window-unknown-01", mapping_id="cp02.fixture.vent_window_unknown.v1",
            source=unknown_window_source, resource_id=None, simulation_seconds=4,
        ))
        self.assertEqual(offline.decision, "OFFLINE_LABEL_PRESERVED_NOT_PHYSICAL_FAULT")
        self.assertEqual(offline.evidence_status, "OFFLINE_LABEL")
        self.assertEqual(window.decision, "UNKNOWN_UNAVAILABLE_PRESERVED_NO_LIFECYCLE_EFFECT")
        self.assertEqual(window.evidence_status, "UNKNOWN_UNAVAILABLE")
        self.assertEqual(self._event_record(offline.event_id)["source_state"], "OFFLINE")
        self.assertEqual(self._event_record(window.event_id)["source_state"], "unknown_window")
        self.assertEqual(self._counts()["incidents"], 0)

    def test_C03_invalid_and_stale_sensor_evidence_never_becomes_healthy(self):
        stale = self.store.admit_event(**self._event_kwargs(
            "stale-01", mapping_id=None,
            source=self._source("stale-01", family="f02c.freshness", state="STALE"),
            resource_id=None, simulation_seconds=3,
        ))
        invalid = self.store.admit_event(**self._event_kwargs(
            "invalid-time-01", mapping_id=None,
            source=self._source("invalid-time-01", family="fixture.sensor", state="fresh"),
            resource_id=None, observation_at="not-a-timestamp", simulation_seconds=4,
        ))
        self.assertEqual(stale.evidence_status, "STALE")
        self.assertEqual(stale.decision, "STALE_NOT_HEALTHY_PRESERVED_NO_LIFECYCLE_EFFECT")
        self.assertEqual(invalid.evidence_status, "INVALID")
        self.assertEqual(invalid.decision, "INVALID_EVIDENCE_PRESERVED_NO_LIFECYCLE_EFFECT")
        self.assertEqual(self._event_record(stale.event_id)["source_state"], "STALE")
        self.assertEqual(self._event_record(invalid.event_id)["source_observation_validation"], "INVALID")
        self.assertEqual(self._counts()["incidents"], 0)

    def test_C04_camera_receipt_is_not_inference_or_disease_and_optional_failure_isolated(self):
        capture = self.store.admit_event(**self._event_kwargs(
            "camera-capture-01",
            mapping_id="cp02.fixture.camera_capture_observation.v1",
            source=self._source("camera-capture-01", family="fixture.camera.capture",
                                state="captured", resource_id="camera-1"),
            resource_id=None, simulation_seconds=3,
        ))
        inference_unavailable = self.store.admit_event(**self._event_kwargs(
            "camera-inference-missing-01", mapping_id=None,
            source=self._source("camera-inference-missing-01", family="fixture.camera.inference",
                                state="unavailable", resource_id="camera-1"),
            resource_id=None, observation_at=None, simulation_seconds=4,
        ))
        pump = self._fault("pump-independent-01", simulation_seconds=5)
        self.assertEqual(capture.decision, "OBSERVATION_ONLY_NO_INCIDENT_POLICY")
        self.assertEqual(inference_unavailable.evidence_status, "UNAVAILABLE")
        self.assertEqual(inference_unavailable.incident_id, None)
        self.assertEqual(pump.decision, "INCIDENT_OPENED")
        self.assertEqual(len(self._incidents()), 1)
        self.assertEqual(self._event_record(capture.event_id)["source_state"], "captured")
        self.assertFalse(self._event_record(capture.event_id)["payload"]["admission"]["production_approved"])

    def test_C05_exact_replay_is_suppressed_without_new_event_or_audit(self):
        kwargs = self._event_kwargs("replay-01", simulation_seconds=3)
        first = self.store.admit_event(**kwargs)
        before = self._counts()
        replay = self.store.admit_event(**kwargs)
        later_attempt = dict(kwargs)
        later_attempt["trusted_simulation"] = synthetic_simulation_context(
            self.scope_context, clock(63)
        )
        later_attempt["received_at"] = clock(61)
        later_attempt["processed_at"] = clock(62)
        later_replay = self.store.admit_event(**later_attempt)
        after = self._counts()
        self.assertEqual(first.decision, "INCIDENT_OPENED")
        self.assertEqual(replay.decision, "REPLAY_SUPPRESSED")
        self.assertEqual(later_replay.decision, "REPLAY_SUPPRESSED")
        self.assertTrue(replay.duplicate)
        self.assertEqual(after["events"], before["events"])
        self.assertEqual(after["incidents"], before["incidents"])
        self.assertEqual(after["audit"], before["audit"])
        self.assertEqual(after["attempts"], before["attempts"] + 2)
        attempts = self._event_attempt_history(first.event_id)
        self.assertEqual(len(attempts), 3)
        self.assertEqual({item["received_at"] for item in attempts}, {clock(1), clock(61)})
        original_event = self._event_record(first.event_id)
        self.assertEqual(original_event["schema_version"], EVENT_SCHEMA_VERSION)
        self.assertEqual(original_event["source_observed_at"], clock(0))
        self.assertEqual(original_event["received_at"], clock(1))
        self.assertEqual(original_event["processed_at"], clock(2))
        self.assertEqual(original_event["simulation_at"], clock(3))
        self.assertEqual(after["interactions"], 0)

    def test_C06_same_event_id_with_conflicting_payload_is_refused_atomically(self):
        first = self.store.admit_event(**self._event_kwargs("conflict-01", simulation_seconds=3))
        before = self._counts()
        changed_source = self._source("conflict-01", state="failed")
        conflicting = self._event_kwargs(
            "conflict-01", mapping_id=None, source=changed_source,
            resource_id="pump-main", simulation_seconds=3,
        )
        with self.assertRaises(EventIdentityConflict):
            self.store.admit_event(**conflicting)
        self.assertEqual(self._counts(), before)
        self.assertEqual(self._get_incident(first.incident_id, first.episode_id).status, "ACTIVE")

    def test_C07_duplicate_storm_correlates_to_one_episode_and_one_open_audit(self):
        first = self._fault("storm-000", simulation_seconds=3)
        results = [
            self._fault(f"storm-{i:03d}", simulation_seconds=i * 5 + 3)
            for i in range(1, 100)
        ]
        self.assertEqual(first.decision, "INCIDENT_OPENED")
        self.assertTrue(all(r.decision == "STORM_SUPPRESSED_CORRELATED_TO_ACTIVE_EPISODE" for r in results))
        self.assertEqual(len(self._incidents()), 1)
        self.assertEqual(self._counts()["events"], 100)
        self.assertEqual(self._counts()["audit"], 1)
        self.assertTrue(all(r.incident_id == first.incident_id for r in results))

    def test_C08_out_of_order_fault_and_recovery_are_preserved_without_state_rollback(self):
        opened = self._fault("ordered-fault-01", simulation_seconds=3)
        stale_fault = self._fault(
            "ordered-fault-old-01", simulation_seconds=2, observation_at=clock(-2)
        )
        stale_recovery_source = self._source(
            "ordered-recovery-old-01", state="confirmed"
        )
        stale_recovery = self.store.admit_event(**self._event_kwargs(
            "ordered-recovery-old-01", mapping_id="cp02.fixture.no_flow_recovery.v1",
            source=stale_recovery_source, resource_id="pump-main",
            observation_at=clock(-1), simulation_seconds=1,
            recovery_evidence=None,
        ))
        snapshot = self._get_incident(opened.incident_id, opened.episode_id)
        self.assertEqual(stale_fault.decision, "OUT_OF_ORDER_PRESERVED")
        self.assertEqual(stale_recovery.decision, "OUT_OF_ORDER_PRESERVED")
        self.assertEqual(snapshot.status, "ACTIVE")
        self.assertEqual(snapshot.severity, "S1")
        self.assertEqual(self._counts()["events"], 3)

    def test_C09_severity_escalation_is_monotonic_and_audited(self):
        opened = self._fault("severity-low-01", simulation_seconds=3)
        escalated = self._fault(
            "severity-high-01", mapping_id="cp02.fixture.no_flow_escalated.v1",
            simulation_seconds=8,
        )
        lower = self._fault("severity-lower-later-01", simulation_seconds=13)
        snapshot = self._get_incident(opened.incident_id, opened.episode_id)
        actions = [entry.action for entry in self._audit_history(opened.incident_id)]
        self.assertEqual(escalated.decision, "SEVERITY_ESCALATED")
        self.assertEqual(lower.decision, "STORM_SUPPRESSED_CORRELATED_TO_ACTIVE_EPISODE")
        self.assertEqual((snapshot.severity, snapshot.severity_rank), ("S2", 2))
        self.assertEqual(actions, ["INCIDENT_OPENED", "SEVERITY_ESCALATED"])
        self.assertTrue(all(not entry.payload.get("production_approved", True)
                            for entry in self._audit_history(opened.incident_id)))

    def test_C10_valid_versioned_recovery_evidence_resolves_only_in_synthetic_fixture(self):
        opened = self._fault("valid-recovery-fault-01", simulation_seconds=3)
        result = self._valid_recovery(opened, "valid-recovery-01", simulation_seconds=13)
        snapshot = self._get_incident(opened.incident_id, opened.episode_id)
        recovery_record = self._event_record(result.event_id)
        self.assertEqual(result.decision, "INCIDENT_RESOLVED_BY_SYNTHETIC_EVIDENCE")
        self.assertEqual(snapshot.status, "RESOLVED")
        self.assertEqual(snapshot.resolution_status, "SYNTHETIC_POLICY_EVIDENCE_ACCEPTED")
        self.assertEqual(recovery_record["payload"]["recovery_evidence_fixture"]["schema_version"],
                         RECOVERY_EVIDENCE_SCHEMA_VERSION)
        self.assertFalse(snapshot.production_approved)
        self.assertEqual(self._audit_history(opened.incident_id)[-1].action, "INCIDENT_RESOLVED")

    def test_C11_missing_stale_or_mismatched_recovery_cannot_clear(self):
        opened = self._fault("guard-fault-01", simulation_seconds=3)
        missing_source = self._source("guard-recovery-missing", state="confirmed")
        missing = self.store.admit_event(**self._event_kwargs(
            "guard-recovery-missing", mapping_id="cp02.fixture.no_flow_recovery.v1",
            source=missing_source, resource_id="pump-main", simulation_seconds=8,
            recovery_evidence=None,
        ))
        stale_event_id = "guard-recovery-stale"
        stale_observed = clock(61)
        stale_evidence = self._recovery_evidence(
            event_id=stale_event_id, opened=opened, observed_at=stale_observed,
        )
        stale = self.store.admit_event(**self._event_kwargs(
            stale_event_id, mapping_id="cp02.fixture.no_flow_recovery.v1",
            source=self._source(stale_event_id, state="confirmed"), resource_id="pump-main",
            observation_at=stale_observed, simulation_seconds=122,
            recovery_evidence=stale_evidence,
        ))
        mismatch_id = "guard-recovery-target-mismatch"
        mismatch_observed = clock(10)
        mismatch_evidence = self._recovery_evidence(
            event_id=mismatch_id, opened=opened, observed_at=mismatch_observed,
            episode_id=opened.episode_id + "-foreign",
        )
        mismatch = self.store.admit_event(**self._event_kwargs(
            mismatch_id, mapping_id="cp02.fixture.no_flow_recovery.v1",
            source=self._source(mismatch_id, state="confirmed"), resource_id="pump-main",
            observation_at=mismatch_observed, simulation_seconds=13,
            recovery_evidence=mismatch_evidence,
        ))
        snapshot = self._get_incident(opened.incident_id, opened.episode_id)
        self.assertEqual(missing.decision, "RECOVERY_REJECTED_MISSING_EVIDENCE")
        self.assertEqual(stale.decision, "RECOVERY_REJECTED_STALE_OR_FUTURE_SYNTHETIC_EVIDENCE")
        self.assertEqual(mismatch.decision, "RECOVERY_REJECTED_TARGET_SCOPE_OR_RESOURCE_MISMATCH")
        self.assertEqual(snapshot.status, "ACTIVE")
        self.assertIsNone(snapshot.resolved_event_id)
        self.assertEqual(self._counts()["events"], 4)

    def test_C12_ack_read_mute_are_append_only_history_not_resolution(self):
        opened = self._fault("interaction-fault-01", simulation_seconds=3)
        interactions = [
            self._interaction(
                interaction_id=f"interaction-{action}", action=action,
                incident_id=opened.incident_id, episode_id=opened.episode_id,
                simulation_seconds=10 + index,
            )
            for index, action in enumerate(("acknowledge", "read", "mute"))
        ]
        self.assertEqual([item.decision for item in interactions], ["INTERACTION_RECORDED"] * 3)
        history = self._interaction_history(opened.incident_id, opened.episode_id)
        self.assertEqual([item["action"] for item in history], ["acknowledge", "read", "mute"])
        self.assertTrue(all(item["resolution_effect"] == 0 and item["lifecycle_changed"] == 0
                            for item in history))
        self.assertEqual(
            history[-1]["payload"]["mute_semantics"],
            "INTERACTION_HISTORY_ONLY_NO_PREFERENCE_OR_EXPIRY_CONTRACT",
        )
        self.assertEqual(self._get_incident(opened.incident_id, opened.episode_id).status, "ACTIVE")
        with self.assertRaises(InteractionRefused):
            self._interaction(
                interaction_id="interaction-resolve-forbidden", action="resolve",
                incident_id=opened.incident_id, episode_id=opened.episode_id,
            )
        dedup_kwargs = {
            "interaction_id": "interaction-idempotent-01",
            "action": "read",
            "incident_id": opened.incident_id,
            "episode_id": opened.episode_id,
            "simulation_seconds": 20,
        }
        self.assertEqual(self._interaction(**dedup_kwargs).decision, "INTERACTION_RECORDED")
        self.assertEqual(self._interaction(**dedup_kwargs).decision, "REPLAY_SUPPRESSED")
        with self.assertRaises(InteractionIdentityConflict):
            self._interaction(**{**dedup_kwargs, "action": "mute"})
        self.assertEqual(self._counts()["interactions"], 4)

    def test_C13_tenant_resource_and_actor_scope_isolation_fail_closed(self):
        first = self._fault("isolation-pump-1", resource_id="pump-main", simulation_seconds=3)
        separate_resource = self._fault(
            "isolation-pump-2", resource_id="pump-secondary", simulation_seconds=4
        )
        self.assertNotEqual(first.incident_id, separate_resource.incident_id)
        foreign = dict(self.claims)
        foreign["tenant_id"] = "tenant-fixture-foreign"
        with self.assertRaises(ScopeMismatch):
            self.store.admit_event(**self._event_kwargs(
                "foreign-tenant-event", scope_claims=foreign, simulation_seconds=5,
            ))
        actor_context = synthetic_scope_context(
            ScopeIdentity.from_mapping(self.claims), context_ref="fixture-scope-main"
        )
        with self.assertRaises(ActorAuthorizationRefused):
            self._interaction(
                interaction_id="foreign-actor-claim", action="acknowledge",
                incident_id=first.incident_id, episode_id=first.episode_id,
                actor_id="foreign-actor", trusted_scope=actor_context,
            )
        self.assertEqual(self._counts()["events"], 2)
        self.assertEqual(self._counts()["attempts"], 2)
        self.assertEqual(self._counts()["interactions"], 0)
        self.assertEqual(self._counts()["attempts"], 2)

    def test_C14_restart_preserves_incident_identity_and_event_replay_state(self):
        kwargs = self._event_kwargs("restart-stable-01", simulation_seconds=3)
        first = self.store.admit_event(**kwargs)
        before = self._audit_history(first.incident_id, first.episode_id)
        restarted = IncidentStore(self.database_path)
        replay = restarted.admit_event(**kwargs)
        after = self._audit_history(first.incident_id, first.episode_id, store=restarted)
        snapshot = self._get_incident(first.incident_id, first.episode_id, store=restarted)
        self.assertEqual(replay.decision, "REPLAY_SUPPRESSED")
        self.assertEqual(replay.event_id, first.event_id)
        self.assertEqual(snapshot.incident_id, first.incident_id)
        self.assertEqual(snapshot.episode_id, first.episode_id)
        self.assertEqual(before, after)
        self.assertEqual(self._counts(store=restarted)["incidents"], 1)

    def test_C15_separate_process_duplicate_admission_is_durable_and_idempotent(self):
        context = multiprocessing.get_context("spawn")
        gate = context.Event()
        results = context.Queue()
        workers = [
            context.Process(target=_cross_process_admit,
                            args=(str(self.database_path), gate, results))
            for _ in range(2)
        ]
        for process in workers:
            process.start()
        gate.set()
        outcomes = []
        for _ in workers:
            outcomes.append(results.get(timeout=20))
        for process in workers:
            process.join(timeout=20)
            self.assertEqual(process.exitcode, 0)
        self.assertFalse(any("error" in item for item in outcomes), outcomes)
        self.assertEqual(sorted(item["decision"] for item in outcomes),
                         ["INCIDENT_OPENED", "REPLAY_SUPPRESSED"])
        self.assertEqual(self._counts(), {"events": 1, "attempts": 2, "incidents": 1, "audit": 1, "interactions": 0})

    def test_C16_lifecycle_write_rolls_back_atomically_on_audit_failure(self):
        kwargs = self._event_kwargs("rollback-atomic-01", simulation_seconds=3)
        connection = sqlite3.connect(self.database_path)
        try:
            connection.execute("""CREATE TRIGGER test_abort_incident_audit
                BEFORE INSERT ON lifecycle_audit WHEN NEW.action='INCIDENT_OPENED'
                BEGIN SELECT RAISE(ABORT, 'injected audit failure'); END""")
            connection.commit()
        finally:
            connection.close()
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.admit_event(**kwargs)
        self.assertEqual(self._counts(), {"events": 0, "attempts": 0, "incidents": 0, "audit": 0, "interactions": 0})
        connection = sqlite3.connect(self.database_path)
        try:
            connection.execute("DROP TRIGGER test_abort_incident_audit")
            connection.commit()
        finally:
            connection.close()
        retried = self.store.admit_event(**kwargs)
        self.assertEqual(retried.decision, "INCIDENT_OPENED")
        self.assertEqual(self._counts()["events"], 1)
        self._interaction(
            interaction_id="rollback-immutable-interaction", action="read",
            incident_id=retried.incident_id, episode_id=retried.episode_id,
            simulation_seconds=10,
        )
        stable_counts = self._counts()
        connection = sqlite3.connect(self.database_path)
        try:
            immutable_attempts = (
                ("UPDATE event_log SET decision='MUTATED' WHERE event_id=?", (retried.event_id,)),
                ("DELETE FROM event_attempt_log WHERE event_id=?", (retried.event_id,)),
                ("UPDATE lifecycle_audit SET action='MUTATED' WHERE event_id=?", (retried.event_id,)),
                ("DELETE FROM interaction_log WHERE interaction_id=?", ("rollback-immutable-interaction",)),
            )
            for statement, parameters in immutable_attempts:
                with self.subTest(statement=statement.split()[0:2]):
                    with self.assertRaises(sqlite3.IntegrityError):
                        connection.execute(statement, parameters)
                    connection.rollback()
        finally:
            connection.close()
        self.assertEqual(self._counts(), stable_counts)

    def test_C17_recurrence_creates_new_episode_only_after_evidence_resolution(self):
        opened = self._fault("recurrence-initial-01", simulation_seconds=3)
        before_resolution = self._fault("recurrence-before-clear-01", simulation_seconds=8)
        self.assertEqual(before_resolution.episode_id, opened.episode_id)
        self.assertEqual(before_resolution.decision, "STORM_SUPPRESSED_CORRELATED_TO_ACTIVE_EPISODE")
        resolved = self._valid_recovery(opened, "recurrence-recovery-01", simulation_seconds=18)
        self.assertEqual(resolved.decision, "INCIDENT_RESOLVED_BY_SYNTHETIC_EVIDENCE")
        recurrence = self._fault("recurrence-after-clear-01", simulation_seconds=28)
        self.assertEqual(recurrence.decision, "NEW_EPISODE_OPENED")
        self.assertEqual(recurrence.incident_id, opened.incident_id)
        self.assertNotEqual(recurrence.episode_id, opened.episode_id)
        self.assertEqual(recurrence.episode_id, f"{opened.incident_id}-e000002")
        self.assertEqual(self._counts()["incidents"], 2)

    def test_C18_unknown_policy_and_missing_context_fail_closed(self):
        with self.assertRaises(PolicyMappingRefused):
            self.store.admit_event(**self._event_kwargs(
                "unknown-policy-01", mapping_id="production.low_tank.policy",
            ))
        with self.assertRaises(AuthorityUnavailable):
            kwargs = self._event_kwargs("missing-context-01")
            kwargs["trusted_simulation"] = None
            self.store.admit_event(**kwargs)
        unmapped = self.store.admit_event(**self._event_kwargs(
            "unmapped-source-01", mapping_id=None,
        ))
        self.assertEqual(unmapped.decision, "POLICY_UNAVAILABLE_PRESERVED_NO_LIFECYCLE_EFFECT")
        self.assertEqual(unmapped.policy_status, "UNAVAILABLE_NO_APPROVED_PRODUCTION_MAPPING")
        self.assertFalse(unmapped.production_approved)
        self.assertEqual(self._counts()["incidents"], 0)
        self.assertEqual(self._counts()["events"], 1)

    def test_C19_optional_camera_failure_does_not_change_independent_fault_lifecycle(self):
        opened = self._fault("optional-independent-fault-01", simulation_seconds=3)
        camera = self.store.admit_event(**self._event_kwargs(
            "optional-camera-invalid-01", mapping_id=None,
            source=self._source("optional-camera-invalid-01", family="fixture.camera.capture",
                                state="captured", resource_id="camera-1"),
            resource_id=None, observation_at="invalid-camera-time", simulation_seconds=4,
        ))
        snapshot = self._get_incident(opened.incident_id, opened.episode_id)
        self.assertEqual(camera.evidence_status, "INVALID")
        self.assertEqual(camera.incident_id, None)
        self.assertEqual(snapshot.status, "ACTIVE")
        self.assertEqual(snapshot.severity, "S1")
        self.assertEqual(self._counts()["incidents"], 1)

    def test_C20_dedup_false_clear_and_trusted_scope_guards_hold_together(self):
        kwargs = self._event_kwargs("causal-baseline-fault-01", simulation_seconds=3)
        opened = self.store.admit_event(**kwargs)
        replay = self.store.admit_event(**kwargs)
        self.assertEqual(replay.decision, "REPLAY_SUPPRESSED")
        missing_recovery = self.store.admit_event(**self._event_kwargs(
            "causal-baseline-recovery-01", mapping_id="cp02.fixture.no_flow_recovery.v1",
            source=self._source("causal-baseline-recovery-01", state="confirmed"),
            resource_id="pump-main", simulation_seconds=8, recovery_evidence=None,
        ))
        self.assertEqual(missing_recovery.decision, "RECOVERY_REJECTED_MISSING_EVIDENCE")
        self.assertEqual(self._get_incident(opened.incident_id, opened.episode_id).status, "ACTIVE")
        foreign = dict(self.claims)
        foreign["device_id"] = "device-fixture-foreign"
        with self.assertRaises(ScopeMismatch):
            self.store.admit_event(**self._event_kwargs(
                "causal-baseline-foreign-01", scope_claims=foreign, simulation_seconds=9,
            ))
        self.assertEqual(self._counts(), {"events": 2, "attempts": 3, "incidents": 1, "audit": 1, "interactions": 0})


if __name__ == "__main__":
    unittest.main()
