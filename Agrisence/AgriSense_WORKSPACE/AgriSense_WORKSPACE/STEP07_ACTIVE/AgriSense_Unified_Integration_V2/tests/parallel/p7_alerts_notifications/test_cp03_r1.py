"""Directive 09 finite CP03-R1 causal controls."""
from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from scripts.parallel.p7_alerts_notifications.cp02_lifecycle import (
    CP02_FIXTURE_SOURCE_BLOB_SHA1,
    CP02_FIXTURE_SOURCE_REF,
    RECOVERY_EVIDENCE_SCHEMA_VERSION,
    RECOVERY_POLICY_VERSION,
    AuditEntry,
    IncidentStore,
    ProducerEvidence,
    RecoveryEvidence,
    synthetic_actor_authorization,
    synthetic_simulation_context,
)
from scripts.parallel.p7_alerts_notifications.cp03_outbox import (
    DELIVERY_CONFIRMATION_SCHEMA_VERSION,
    MAX_ATTEMPTS,
    RETRY_BACKOFF_SECONDS,
    DeliveryConfirmationConflict,
    DeliveryConfirmationRefused,
    FaultInjectedError,
    HandoffIntegrityError,
    IncidentTransition,
    NotificationOutbox,
    OutboxError,
    ProviderOutcomeConflict,
    RecipientConflict,
    RecipientError,
    ScopeAuthorizationError,
    StaleLeaseError,
    SyntheticDeliveryConfirmation,
    make_synthetic_delivery_confirmation,
    make_transition_from_cp02_audit,
    synthetic_outbox_authorization,
    synthetic_recipient_context,
)
from scripts.parallel.p7_alerts_notifications.r1_seams import (
    ScopeIdentity,
    ScopeMismatch,
    synthetic_scope_context,
)


BASE = "2026-12-15T10:00:00Z"
ROOT = Path(__file__).resolve().parents[3]


def ts(seconds: int) -> str:
    from datetime import datetime, timedelta, timezone
    base = datetime.strptime(BASE, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    return (base + timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")


def fixture_scope(suffix: str = "a") -> dict[str, str]:
    return {
        "tenant_id": f"tenant-fixture-{suffix}",
        "farm_id": f"farm-fixture-{suffix}",
        "plot_id": f"plot-fixture-{suffix}",
        "crop_id": f"crop-fixture-{suffix}",
        "device_id": f"device-fixture-{suffix}",
    }


def make_transition(
    claims: dict[str, str], *, transition_id: str = "p7a-r1-transition-01",
    source_event_id: str = "event-r1-01", incident_id: str = "p7i-r1-incident-01",
    episode_id: str = "p7i-r1-incident-01-e000001", action: str = "INCIDENT_OPENED",
    occurred_at: str = BASE, status: str = "ACTIVE", severity: str = "S1",
) -> IncidentTransition:
    return IncidentTransition(
        transition_id=transition_id,
        source_event_id=source_event_id,
        incident_id=incident_id,
        episode_id=episode_id,
        action=action,
        occurred_at=occurred_at,
        scope_identity=ScopeIdentity.from_mapping(claims),
        status=status,
        severity=severity,
    )


class CP03R1FiniteCorrectionTests(unittest.TestCase):
    def setUp(self):
        self._temporary = tempfile.TemporaryDirectory(prefix="p7-cp03-r1-")
        self.addCleanup(self._temporary.cleanup)
        self.root = Path(self._temporary.name)
        self.claims = fixture_scope("a")
        self.identity = ScopeIdentity.from_mapping(self.claims)
        self.trusted = synthetic_scope_context(self.identity, context_ref="fixture-r1-outbox")
        self.admin = synthetic_outbox_authorization("principal-fixture-admin-a", self.trusted)
        self.outbox_path = self.root / "outbox.sqlite3"
        self.store = NotificationOutbox(self.outbox_path, initialized_at=BASE)
        self.cp02_path = self.root / "incidents.sqlite3"
        self.source_store = IncidentStore(self.cp02_path)
        self.source_trusted = synthetic_scope_context(self.identity, context_ref="fixture-r1-cp02")

    def _register(
        self, recipient_id="recipient-fixture-a", *, principal_id="principal-fixture-admin-a",
        permissions=("receive_notification", "read_notifications"), grant=True,
        destination="synthetic-destination:r1-a", channels=("synthetic_push",),
    ):
        self.store.register_recipient(
            recipient_id, destination, channels, trusted_scope=self.trusted,
            caller_scope_claims=self.claims, authorization=self.admin, now=ts(0),
        )
        if grant:
            self.store.authorize_recipient(
                recipient_id, f"grant-fixture-{recipient_id.removeprefix('recipient-fixture-')}", permissions,
                trusted_scope=self.trusted, caller_scope_claims=self.claims,
                authorization=self.admin, principal_id=principal_id, now=ts(0),
            )
        return recipient_id

    def _handoff(self, *, transition=None, now=ts(1), fault_at=None):
        return self.store.handoff_transition(
            transition or make_transition(self.claims), trusted_scope=self.trusted,
            caller_scope_claims=self.claims, now=now, fault_at=fault_at,
        )

    def _claim(self, *, now=ts(2), lease_seconds=30, worker="worker-fixture-r1"):
        claims = self.store.claim_due(
            worker, trusted_scope=self.trusted, caller_scope_claims=self.claims,
            now=now, limit=10, lease_seconds=lease_seconds,
        )
        self.assertTrue(claims, "expected a due synthetic fixture notification")
        return claims[0]

    def _authorize(self, claim, at=None):
        return self.store.authorize_synthetic_dispatch(
            claim, trusted_scope=self.trusted, caller_scope_claims=self.claims,
            authorized_at=at or claim.claimed_at,
        )

    def _provider(self, claim, outcome="accepted", reported_at=ts(3)):
        self._authorize(claim)
        return self.store.record_provider_outcome(
            claim, outcome, trusted_scope=self.trusted,
            caller_scope_claims=self.claims, reported_at=reported_at,
        )

    def _confirmation(self, claim, receipt, *, observed_at=ts(4)):
        return make_synthetic_delivery_confirmation(
            claim, receipt, observed_at=observed_at,
        )

    def _source_event_kwargs(self, event_id, *, mapping_id="cp02.fixture.no_flow.v1",
                             source_state="flow_fault", simulation_seconds=3,
                             recovery_evidence=None):
        source = ProducerEvidence(
            source_family="fixture.pump_result",
            source_ref=CP02_FIXTURE_SOURCE_REF,
            source_version="p7-cp02-fixture/1",
            source_blob_sha1=CP02_FIXTURE_SOURCE_BLOB_SHA1,
            source_record_id="record-pump-main",
            source_event_id=event_id,
            source_state=source_state,
            provenance="synthetic_fixture",
            synthetic=True,
        )
        return {
            "source": source,
            "caller_scope_claims": self.claims,
            "trusted_simulation": synthetic_simulation_context(
                self.source_trusted, ts(simulation_seconds),
            ),
            "source_observed_at": ts(simulation_seconds - 3),
            "received_at": ts(simulation_seconds - 2),
            "processed_at": ts(simulation_seconds - 1),
            "resource_id": "pump-main",
            "mapping_id": mapping_id,
            "recovery_evidence": recovery_evidence,
        }

    def _source_audit(self, incident_id, episode_id, action):
        entries = self.source_store.audit_history(
            incident_id, episode_id,
            trusted_scope=self.source_trusted, caller_scope_claims=self.claims,
        )
        rows = [entry for entry in entries if entry.action == action]
        self.assertEqual(len(rows), 1, (incident_id, episode_id, action, entries))
        return rows[0]

    def _source_handoff(self, audit, *, now, reconcile=False, fault_at=None,
                        source_store=None):
        return self.store.handoff_cp02_audit(
            source_store or self.source_store,
            audit.audit_id,
            incident_id=audit.incident_id,
            episode_id=audit.episode_id,
            source_trusted_scope=self.source_trusted,
            source_scope_claims=self.claims,
            trusted_scope=self.trusted,
            caller_scope_claims=self.claims,
            now=now,
            reconcile=reconcile,
            fault_at=fault_at,
        )

    def test_R1_01_confirmation_is_a_separate_versioned_synthetic_transition(self):
        self._register()
        self._handoff()
        claim = self._claim()
        receipt = self._provider(claim, "accepted", ts(3))
        self.assertFalse(receipt.delivery_confirmed)
        self.assertEqual(self.store.inspect_notifications(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )[0].state, "PROVIDER_ACCEPTED")
        self.assertEqual(self.store.inspect_confirmations(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        ), ())
        self.assertTrue(self.store.revoke_recipient(
            "recipient-fixture-a", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, authorization=self.admin, now=ts(4),
        ))
        self.assertEqual(self.store.inspect_notifications(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )[0].state, "PROVIDER_ACCEPTED")

        evidence = self._confirmation(claim, receipt, observed_at=ts(5))
        confirmation = self.store.confirm_synthetic_delivery(
            claim, evidence, trusted_scope=self.trusted,
            caller_scope_claims=self.claims,
        )
        replay = self.store.confirm_synthetic_delivery(
            claim, evidence, trusted_scope=self.trusted,
            caller_scope_claims=self.claims,
        )
        self.assertEqual(confirmation, replay)
        self.assertEqual(confirmation.prior_provider_state, "PROVIDER_ACCEPTED")
        self.assertEqual(self.store.inspect_notifications(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )[0].state, "DELIVERED")
        self.assertFalse(self.store.inspect_receipts(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )[0].delivery_confirmed)
        self.assertEqual(len(self.store.inspect_confirmations(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )), 1)
        audit = self.store.audit_history(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )
        confirmation_audit = next(item for item in audit if item["action"] == "SYNTHETIC_DELIVERY_CONFIRMED")
        self.assertFalse(confirmation_audit["details"]["real_device_receipt_claimed"])
        self.assertFalse(any("FCM" in json.dumps(item) for item in audit))

        self.assertEqual(self.store.inspect_notifications(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )[0].state, "DELIVERED")

    def test_R1_01_missing_forged_foreign_early_and_conflicting_confirmation_is_refused(self):
        self._register()
        self._handoff()
        claim = self._claim()
        receipt = self._provider(claim, "accepted", ts(3))
        with self.assertRaises(DeliveryConfirmationRefused):
            self.store.confirm_synthetic_delivery(
                claim, None, trusted_scope=self.trusted,
                caller_scope_claims=self.claims,
            )
        with self.assertRaises(DeliveryConfirmationRefused):
            self.store.confirm_synthetic_delivery(
                claim, replace(self._confirmation(claim, receipt), schema_version="p7-cp03-synthetic-delivery-confirmation/9"),
                trusted_scope=self.trusted, caller_scope_claims=self.claims,
            )
        wrong_scope = replace(self._confirmation(claim, receipt), scope_sha256="0" * 64)
        wrong_destination = replace(
            self._confirmation(claim, receipt), destination_ref="synthetic-destination:foreign",
        )
        wrong_attempt = replace(
            self._confirmation(claim, receipt), attempt_id="p7att-foreign-attempt",
        )
        wrong_channel = replace(
            self._confirmation(claim, receipt), channel="synthetic_email",
        )
        wrong_receipt = replace(
            self._confirmation(claim, receipt), prior_receipt_id="p7rcpt-foreign-receipt",
        )
        for evidence in (wrong_scope, wrong_destination, wrong_attempt, wrong_channel, wrong_receipt):
            with self.subTest(binding=evidence.evidence_id, destination=evidence.destination_ref,
                              channel=evidence.channel), self.assertRaises(DeliveryConfirmationRefused):
                self.store.confirm_synthetic_delivery(
                    claim, evidence, trusted_scope=self.trusted,
                    caller_scope_claims=self.claims,
                )
        with self.assertRaises(DeliveryConfirmationRefused):
            self.store.confirm_synthetic_delivery(
                claim, self._confirmation(claim, receipt, observed_at=ts(2)),
                trusted_scope=self.trusted, caller_scope_claims=self.claims,
            )
        with self.assertRaises(DeliveryConfirmationRefused):
            self.store.confirm_synthetic_delivery(
                claim, replace(self._confirmation(claim, receipt), evidence_id="p7dce-forged"),
                trusted_scope=self.trusted, caller_scope_claims=self.claims,
            )
        with self.assertRaises(DeliveryConfirmationRefused):
            replace(self._confirmation(claim, receipt), prior_provider_state="RETRY_WAIT")
        with self.assertRaises(DeliveryConfirmationRefused):
            replace(self._confirmation(claim, receipt), evidence_source="untrusted-device")

        good = self._confirmation(claim, receipt)
        self.store.confirm_synthetic_delivery(
            claim, good, trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )
        with self.assertRaises(DeliveryConfirmationConflict):
            self.store.confirm_synthetic_delivery(
                claim, self._confirmation(claim, receipt, observed_at=ts(5)),
                trusted_scope=self.trusted, caller_scope_claims=self.claims,
            )

        # Re-read validation independently binds the durable row identity to its
        # canonical evidence body, even if a malformed row is supplied directly.
        with sqlite3.connect(self.outbox_path) as connection:
            connection.row_factory = sqlite3.Row
            durable = connection.execute(
                "SELECT * FROM delivery_confirmation WHERE attempt_id=?", (claim.attempt_id,),
            ).fetchone()
        tampered = dict(durable)
        tampered["evidence_id"] = "p7dce-forged-durable-row"
        with self.assertRaises(HandoffIntegrityError):
            NotificationOutbox._confirmation_from_row(tampered)

    def test_R1_02_cp02_scoped_source_handoff_covers_lifecycle_repeats_interactions_and_recovery(self):
        self._register()
        opening_kwargs = self._source_event_kwargs("r1-source-open-01", simulation_seconds=3)
        opened = self.source_store.admit_event(**opening_kwargs)
        self.assertEqual(opened.decision, "INCIDENT_OPENED")
        opened_audit = self._source_audit(opened.incident_id, opened.episode_id, "INCIDENT_OPENED")

        # Simulate interruption after CP02 commit but before CP03 commit, then restart
        # the outbox and replay the same source audit to one logical intent.
        with self.assertRaises(FaultInjectedError):
            self._source_handoff(opened_audit, now=ts(4), fault_at="after_first_notification")
        self.store = NotificationOutbox(self.outbox_path, initialized_at=ts(5))
        first_handoff = self._source_handoff(opened_audit, now=ts(5))
        replay_handoff = self._source_handoff(opened_audit, now=ts(6), reconcile=True)
        self.assertEqual(first_handoff.disposition, "CREATED")
        self.assertEqual(replay_handoff.disposition, "RECONCILED")
        self.assertEqual(self.store.counts(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )["handoffs"], 1)
        self.assertEqual(self.store.counts(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )["notifications"], 1)

        audit_before_repeat = self.source_store.audit_history(
            opened.incident_id, opened.episode_id,
            trusted_scope=self.source_trusted, caller_scope_claims=self.claims,
        )
        replay = self.source_store.admit_event(**opening_kwargs)
        repeat = self.source_store.admit_event(**self._source_event_kwargs(
            "r1-source-repeat-01", simulation_seconds=6,
        ))
        self.assertEqual(replay.decision, "REPLAY_SUPPRESSED")
        self.assertEqual(repeat.decision, "STORM_SUPPRESSED_CORRELATED_TO_ACTIVE_EPISODE")
        self.assertEqual(self.source_store.audit_history(
            opened.incident_id, opened.episode_id,
            trusted_scope=self.source_trusted, caller_scope_claims=self.claims,
        ), audit_before_repeat)

        escalation = self.source_store.admit_event(**self._source_event_kwargs(
            "r1-source-escalation-01",
            mapping_id="cp02.fixture.no_flow_escalated.v1", simulation_seconds=8,
        ))
        self.assertEqual(escalation.decision, "SEVERITY_ESCALATED")
        escalation_audit = self._source_audit(opened.incident_id, opened.episode_id, "SEVERITY_ESCALATED")
        escalation_handoff = self._source_handoff(escalation_audit, now=ts(9))
        self.assertEqual(escalation_handoff.disposition, "CREATED")

        # CP02 interactions are read through its scoped interaction boundary and do
        # not fabricate lifecycle audits or CP03 transition notifications.
        actor = synthetic_actor_authorization(
            actor_id="operator-fixture-r1", scope_context=self.source_trusted,
            allowed_actions=frozenset({"read", "acknowledge", "mute"}),
            fixture_ref="fixture-r1-operator",
        )
        for index, action in enumerate(("read", "acknowledge"), start=1):
            self.source_store.record_interaction(
                interaction_id=f"r1-source-interaction-{index}",
                actor_id="operator-fixture-r1", actor_scope_claims=self.claims,
                actor_authorization=actor,
                trusted_simulation=synthetic_simulation_context(self.source_trusted, ts(10 + index * 3)),
                target_incident_id=opened.incident_id, target_episode_id=opened.episode_id,
                action=action, action_at=ts(10 + index * 3 - 2),
                received_at=ts(10 + index * 3 - 1), processed_at=ts(10 + index * 3),
            )
        interaction_rows = self.source_store.interaction_history(
            opened.incident_id, opened.episode_id,
            trusted_scope=self.source_trusted, caller_scope_claims=self.claims,
        )
        self.assertEqual([row["action"] for row in interaction_rows], ["read", "acknowledge"])
        self.assertEqual(self.store.counts(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )["notifications"], 2)

        recovery_event_id = "r1-source-recovery-01"
        recovery_observed = ts(13)
        recovery_evidence = RecoveryEvidence(
            evidence_id=f"recovery-evidence-{recovery_event_id}",
            schema_version=RECOVERY_EVIDENCE_SCHEMA_VERSION,
            target_incident_id=opened.incident_id,
            target_episode_id=opened.episode_id,
            resource_type="pump", resource_id="pump-main", fault_code="NO_FLOW",
            source_event_id=recovery_event_id, observed_at=recovery_observed,
            evidence_state="clear", policy_version=RECOVERY_POLICY_VERSION,
            provenance="synthetic_fixture", synthetic=True,
        )
        recovered = self.source_store.admit_event(**self._source_event_kwargs(
            recovery_event_id, mapping_id="cp02.fixture.no_flow_recovery.v1",
            source_state="confirmed", simulation_seconds=16,
            recovery_evidence=recovery_evidence,
        ))
        self.assertEqual(recovered.decision, "INCIDENT_RESOLVED_BY_SYNTHETIC_EVIDENCE")
        recovery_audit = self._source_audit(opened.incident_id, opened.episode_id, "INCIDENT_RESOLVED")
        recovery_handoff = self._source_handoff(recovery_audit, now=ts(17))
        self.assertEqual(recovery_handoff.disposition, "CREATED")

        later_episode = self.source_store.admit_event(**self._source_event_kwargs(
            "r1-source-later-episode-01", simulation_seconds=20,
        ))
        self.assertEqual(later_episode.decision, "NEW_EPISODE_OPENED")
        later_audit = self._source_audit(opened.incident_id, later_episode.episode_id, "NEW_EPISODE_OPENED")
        later_handoff = self._source_handoff(later_audit, now=ts(21))
        self.assertEqual(later_handoff.disposition, "CREATED")
        self.assertEqual(self.store.counts(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )["handoffs"], 4)
        self.assertEqual(self.store.counts(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )["notifications"], 4)

        # The old opening audit's status and severity remain historical even after
        # escalation, recovery, and a later episode of the same incident.
        historical = self._source_handoff(opened_audit, now=ts(22), reconcile=True)
        self.assertEqual(historical.disposition, "RECONCILED")
        self.assertEqual(historical.content_sha256, first_handoff.content_sha256)
        with self.assertRaises(OutboxError):
            make_transition_from_cp02_audit(
                opened_audit, scope_identity=self.identity,
                status="RESOLVED", severity="S1",
            )
        with self.assertRaises(OutboxError):
            IncidentTransition(
                transition_id="p7a-r1-contradictory-status", source_event_id=opened_audit.event_id,
                incident_id=opened.incident_id, episode_id=opened.episode_id,
                action="INCIDENT_OPENED", occurred_at=opened_audit.simulation_at,
                scope_identity=self.identity, status="RESOLVED", severity="S1",
            )

    def test_R1_02_forged_audit_capability_is_rejected_before_handoff(self):
        opened = self.source_store.admit_event(**self._source_event_kwargs(
            "r1-forged-source-open", simulation_seconds=3,
        ))
        audit = self._source_audit(opened.incident_id, opened.episode_id, "INCIDENT_OPENED")
        event = self.source_store.event_record(
            audit.event_id, trusted_scope=self.source_trusted,
            caller_scope_claims=self.claims,
        )
        snapshot = self.source_store.get_incident(
            opened.incident_id, opened.episode_id, trusted_scope=self.source_trusted,
            caller_scope_claims=self.claims,
        )
        forged = replace(audit, audit_id="p7a-forged-audit-envelope")

        class ForgedScopedStore:
            def audit_history(self, *_args, **_kwargs):
                return (forged,)

            def event_record(self, *_args, **_kwargs):
                return event

            def get_incident(self, *_args, **_kwargs):
                return snapshot

        with self.assertRaises(OutboxError):
            self._source_handoff(forged, now=ts(4), source_store=ForgedScopedStore())
        self.assertEqual(self.store.counts(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )["handoffs"], 0)

    def test_R1_03_result_time_is_bounded_by_claim_dispatch_and_lease_fences(self):
        self._register()
        self._handoff()
        claim = self._claim(now=ts(2), lease_seconds=30)
        self._authorize(claim, claim.claimed_at)
        with self.assertRaises(StaleLeaseError):
            self.store.record_provider_outcome(
                claim, "accepted", trusted_scope=self.trusted,
                caller_scope_claims=self.claims, reported_at=ts(1),
            )
        # Equality at the claim/authorization lower boundary is valid.
        receipt = self.store.record_provider_outcome(
            claim, "accepted", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, reported_at=claim.claimed_at,
        )
        self.assertEqual(receipt.reported_at, claim.claimed_at)

        self._handoff(
            transition=make_transition(
                self.claims, transition_id="p7a-r1-time-lease-boundary",
                source_event_id="event-r1-time-lease-boundary",
                incident_id="p7i-r1-lease-boundary",
                episode_id="p7i-r1-lease-boundary-e000001",
                occurred_at=ts(7),
            ), now=ts(7),
        )
        lease_claim = self._claim(now=ts(8), lease_seconds=5, worker="worker-fixture-lease-edge")
        self._authorize(lease_claim, ts(9))
        with self.assertRaises(StaleLeaseError):
            self.store.record_provider_outcome(
                lease_claim, "accepted", trusted_scope=self.trusted,
                caller_scope_claims=self.claims, reported_at=ts(8),
            )
        with self.assertRaises(StaleLeaseError):
            self.store.record_provider_outcome(
                lease_claim, "accepted", trusted_scope=self.trusted,
                caller_scope_claims=self.claims, reported_at=lease_claim.lease_until,
            )
        just_inside = self.store.record_provider_outcome(
            lease_claim, "accepted", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, reported_at=ts(12),
        )
        self.assertEqual(just_inside.reported_at, ts(12))

    def test_R1_03_retry_backoff_starts_at_result_time_and_has_no_early_claim(self):
        self._register()
        self._handoff()
        first = self._claim(now=ts(2))
        retry = self._provider(first, "retryable_failure", first.claimed_at)
        self.assertEqual(retry.reported_at, first.claimed_at)
        notification = self.store.inspect_notifications(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )[0]
        expected_due = ts(2 + RETRY_BACKOFF_SECONDS[0])
        self.assertEqual(notification.next_attempt_at, expected_due)
        self.assertEqual(self.store.claim_due(
            "worker-fixture-early-backoff", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, now=ts(6),
        ), ())
        second = self._claim(now=expected_due, worker="worker-fixture-backoff-edge")
        self.assertEqual(second.attempt_no, 2)
        self.assertEqual(RETRY_BACKOFF_SECONDS, (5, 10, 20))
        self.assertEqual(MAX_ATTEMPTS, 4)

    def test_R1_04_pre_dispatch_revocation_closes_fences_and_preserves_attempt_history(self):
        self._register()
        self._handoff()
        claim = self._claim()
        generation = claim.lease_generation
        self.assertTrue(self.store.revoke_recipient(
            "recipient-fixture-a", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, authorization=self.admin, now=ts(3),
        ))
        attempt = self.store.attempt_history(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
            notification_id=claim.notification_id,
        )[0]
        item = self.store.inspect_notification(
            claim.notification_id, trusted_scope=self.trusted,
            caller_scope_claims=self.claims,
        )
        self.assertEqual(attempt["completed_at"], ts(3))
        self.assertIsNone(attempt["dispatch_authorized_at"])
        self.assertIsNone(attempt["outcome"])
        self.assertEqual(attempt["closure_class"], "cancelled_pre_dispatch")
        self.assertEqual(attempt["close_reason"], "RECIPIENT_REVOKED")
        self.assertEqual(item.state, "SUPPRESSED")
        self.assertEqual(item.lease_generation, generation + 1)
        with self.assertRaises(StaleLeaseError):
            self._authorize(claim, ts(4))
        with self.assertRaises(StaleLeaseError):
            self.store.record_provider_outcome(
                claim, "accepted", trusted_scope=self.trusted,
                caller_scope_claims=self.claims, reported_at=ts(4),
            )
        with self.assertRaises(RecipientConflict):
            self.store.register_recipient(
                "recipient-fixture-a", "synthetic-destination:r1-a", ("synthetic_push",),
                trusted_scope=self.trusted, caller_scope_claims=self.claims,
                authorization=self.admin, now=ts(5),
            )
        self.store = NotificationOutbox(self.outbox_path, initialized_at=ts(6))
        persisted = self.store.attempt_history(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
            notification_id=claim.notification_id,
        )[0]
        self.assertEqual(persisted["close_reason"], "RECIPIENT_REVOKED")

        self._register(
            "recipient-fixture-re_registered", principal_id="principal-fixture-re_registered",
            destination="synthetic-destination:r1-reregistered",
        )
        later = self._handoff(
            transition=make_transition(
                self.claims, transition_id="p7a-r1-after-reregister",
                source_event_id="event-r1-after-reregister",
                incident_id="p7i-r1-after-reregister",
                episode_id="p7i-r1-after-reregister-e000001",
                occurred_at=ts(7),
            ), now=ts(8),
        )
        self.assertEqual(later.notification_count, 1)
        states = [row.state for row in self.store.inspect_notifications(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )]
        self.assertEqual(states.count("SUPPRESSED"), 1)
        self.assertEqual(states.count("PENDING"), 1)

    def test_R1_04_preferences_and_mute_after_dispatch_mark_uncertain_and_fence_completion(self):
        self._register()
        self._handoff()
        claim = self._claim()
        self._authorize(claim, ts(3))
        self.store.set_preferences(
            "recipient-fixture-a", enabled=False, channels=("synthetic_push",),
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
            authorization=self.admin, now=ts(4),
        )
        first = self.store.attempt_history(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
            notification_id=claim.notification_id,
        )[0]
        self.assertEqual(first["closure_class"], "uncertain_post_dispatch")
        self.assertEqual(first["close_reason"], "PREFERENCES_DISABLED")
        self.assertEqual(first["outcome"], "unknown")
        self.assertEqual(first["completed_at"], ts(4))
        self.assertEqual(self.store.inspect_notification(
            claim.notification_id, trusted_scope=self.trusted,
            caller_scope_claims=self.claims,
        ).state, "SUPPRESSED")
        with self.assertRaises(StaleLeaseError):
            self.store.record_provider_outcome(
                claim, "accepted", trusted_scope=self.trusted,
                caller_scope_claims=self.claims, reported_at=ts(5),
            )

        self.store = NotificationOutbox(self.outbox_path, initialized_at=ts(5))
        self.store.set_preferences(
            "recipient-fixture-a", enabled=True, channels=("synthetic_push",),
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
            authorization=self.admin, now=ts(6),
        )
        self._handoff(
            transition=make_transition(
                self.claims, transition_id="p7a-r1-muted-after-dispatch",
                source_event_id="event-r1-muted-after-dispatch",
                incident_id="p7i-r1-muted-after-dispatch",
                episode_id="p7i-r1-muted-after-dispatch-e000001",
                occurred_at=ts(7),
            ), now=ts(7),
        )
        muted_claim = self._claim(now=ts(8), worker="worker-fixture-muted-after-auth")
        self._authorize(muted_claim, ts(8))
        self.store.set_synthetic_mute(
            "recipient-fixture-a", muted_until=ts(60), reason_code="FIXTURE_USER_MUTE",
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
            authorization=self.admin, now=ts(9),
        )
        muted_attempt = next(row for row in self.store.attempt_history(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        ) if row["attempt_id"] == muted_claim.attempt_id)
        self.assertEqual(muted_attempt["closure_class"], "uncertain_post_dispatch")
        self.assertEqual(muted_attempt["close_reason"], "SYNTHETIC_MUTED")
        with self.assertRaises(StaleLeaseError):
            self.store.record_provider_outcome(
                muted_claim, "accepted", trusted_scope=self.trusted,
                caller_scope_claims=self.claims, reported_at=ts(10),
            )

        # An expired but pre-dispatch lease can be safely reclaimed; an expired
        # post-authorization lease is durably UNKNOWN and is never auto-retried.
        self.store.clear_synthetic_mute(
            "recipient-fixture-a", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, authorization=self.admin, now=ts(10),
        )
        self._handoff(
            transition=make_transition(
                self.claims, transition_id="p7a-r1-post-auth-expiry",
                source_event_id="event-r1-post-auth-expiry",
                incident_id="p7i-r1-post-auth-expiry",
                episode_id="p7i-r1-post-auth-expiry-e000001",
                occurred_at=ts(11),
            ), now=ts(11),
        )
        expiring = self._claim(now=ts(12), lease_seconds=5, worker="worker-fixture-post-auth-expiry")
        self._authorize(expiring, ts(13))
        self.store = NotificationOutbox(self.outbox_path, initialized_at=ts(14))
        self.assertEqual(self.store.claim_due(
            "worker-fixture-expiry-reaper", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, now=ts(17),
        ), ())
        expired_attempt = next(row for row in self.store.attempt_history(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        ) if row["attempt_id"] == expiring.attempt_id)
        self.assertEqual(expired_attempt["closure_class"], "uncertain_post_dispatch")
        self.assertEqual(expired_attempt["close_reason"], "LEASE_EXPIRED_AFTER_DISPATCH_AUTHORIZATION")
        self.assertEqual(self.store.inspect_notification(
            expiring.notification_id, trusted_scope=self.trusted,
            caller_scope_claims=self.claims,
        ).state, "UNKNOWN")
        self.assertEqual(self.store.claim_due(
            "worker-fixture-no-duplicate-retry", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, now=ts(80),
        ), ())

    def test_R1_04_retry_attempt_can_be_cancelled_before_dispatch_without_losing_history(self):
        self._register()
        self._handoff()
        first = self._claim(now=ts(2), worker="worker-fixture-first-retry")
        self._provider(first, "retryable_failure", ts(3))
        due = ts(3 + RETRY_BACKOFF_SECONDS[0])
        second = self._claim(now=due, worker="worker-fixture-second-retry")
        self.store.set_preferences(
            "recipient-fixture-a", enabled=False, channels=("synthetic_push",),
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
            authorization=self.admin, now=ts(9),
        )
        attempts = self.store.attempt_history(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
            notification_id=second.notification_id,
        )
        self.assertEqual(len(attempts), 2)
        self.assertEqual(attempts[0]["closure_class"], "provider_result")
        self.assertEqual(attempts[0]["outcome"], "retryable_failure")
        self.assertEqual(attempts[1]["closure_class"], "cancelled_pre_dispatch")
        self.assertEqual(attempts[1]["close_reason"], "PREFERENCES_DISABLED")
        self.assertIsNone(attempts[1]["outcome"])
        self.assertEqual(self.store.inspect_notification(
            second.notification_id, trusted_scope=self.trusted,
            caller_scope_claims=self.claims,
        ).state, "SUPPRESSED")

    def test_R1_05_recipient_reads_require_active_grant_scope_and_exact_recipient_binding(self):
        self._register(
            "recipient-fixture-reader-a", principal_id="principal-fixture-reader-a",
            destination="synthetic-destination:reader-a",
        )
        self._register(
            "recipient-fixture-reader-b", principal_id="principal-fixture-reader-b",
            destination="synthetic-destination:reader-b",
        )
        self._handoff()
        notifications = self.store.inspect_notifications(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )
        by_recipient = {item.recipient_id: item for item in notifications}
        read_a = synthetic_recipient_context(
            "principal-fixture-reader-a", "recipient-fixture-reader-a", self.trusted,
        )
        read_b = synthetic_recipient_context(
            "principal-fixture-reader-b", "recipient-fixture-reader-b", self.trusted,
        )
        result_a = self.store.read_recipient_notifications(
            read_a, trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )
        result_b = self.store.read_recipient_notifications(
            read_b, trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )
        self.assertEqual([item.recipient_id for item in result_a], ["recipient-fixture-reader-a"])
        self.assertEqual([item.recipient_id for item in result_b], ["recipient-fixture-reader-b"])
        self.assertIsNone(self.store.read_recipient_notification(
            by_recipient["recipient-fixture-reader-b"].notification_id,
            read_a, trusted_scope=self.trusted, caller_scope_claims=self.claims,
        ))
        self.assertIsNone(self.store.read_recipient_notification(
            "p7n-unknown-notification", read_a, trusted_scope=self.trusted,
            caller_scope_claims=self.claims,
        ))

        claimed = self.store.claim_due(
            "worker-fixture-recipient-reads", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, now=ts(2), limit=10,
        )
        for claim in claimed:
            self._authorize(claim)
            self.store.record_provider_outcome(
                claim, "accepted", trusted_scope=self.trusted,
                caller_scope_claims=self.claims, reported_at=ts(3),
            )
        receipts_a = self.store.read_recipient_receipts(
            read_a, trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )
        receipts_b = self.store.read_recipient_receipts(
            read_b, trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )
        self.assertEqual(len(receipts_a), 1)
        self.assertEqual(len(receipts_b), 1)
        self.assertEqual(receipts_a[0].notification_id, by_recipient["recipient-fixture-reader-a"].notification_id)
        self.assertEqual(receipts_b[0].notification_id, by_recipient["recipient-fixture-reader-b"].notification_id)

        wrong_scope = dict(self.claims)
        wrong_scope["device_id"] = "device-fixture-foreign"
        with self.assertRaises(ScopeMismatch):
            self.store.read_recipient_notifications(
                read_a, trusted_scope=self.trusted, caller_scope_claims=wrong_scope,
            )
        with self.assertRaises(ScopeAuthorizationError):
            foreign_trusted = synthetic_scope_context(
                ScopeIdentity.from_mapping(fixture_scope("foreign")),
                context_ref="fixture-r1-foreign",
            )
            self.store.read_recipient_notifications(
                read_a, trusted_scope=foreign_trusted,
                caller_scope_claims=fixture_scope("foreign"),
            )

        no_read_principal = "principal-fixture-no-read"
        self._register(
            "recipient-fixture-no-read", principal_id=no_read_principal,
            permissions=("receive_notification",),
            destination="synthetic-destination:no-read",
        )
        no_read = synthetic_recipient_context(
            no_read_principal, "recipient-fixture-no-read", self.trusted,
        )
        with self.assertRaises(RecipientError) as denied:
            self.store.read_recipient_notifications(
                no_read, trusted_scope=self.trusted, caller_scope_claims=self.claims,
            )
        unknown = synthetic_recipient_context(
            "principal-fixture-unknown", "recipient-fixture-unknown", self.trusted,
        )
        with self.assertRaises(RecipientError) as unknown_denied:
            self.store.read_recipient_notifications(
                unknown, trusted_scope=self.trusted, caller_scope_claims=self.claims,
            )
        self.assertEqual(str(denied.exception), str(unknown_denied.exception))

        self.assertTrue(self.store.revoke_authorization(
            "recipient-fixture-reader-a", "grant-fixture-reader-a",
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
            authorization=self.admin, now=ts(4),
        ))
        with self.assertRaises(RecipientError):
            self.store.read_recipient_notifications(
                read_a, trusted_scope=self.trusted, caller_scope_claims=self.claims,
            )
        self.assertFalse(hasattr(self.store, "list_notifications"))
        self.assertFalse(hasattr(self.store, "list_receipts"))


if __name__ == "__main__":
    unittest.main()
