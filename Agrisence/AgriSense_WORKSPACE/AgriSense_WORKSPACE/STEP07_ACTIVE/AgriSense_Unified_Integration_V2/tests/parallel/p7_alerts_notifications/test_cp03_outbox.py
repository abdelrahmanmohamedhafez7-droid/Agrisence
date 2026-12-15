"""CP03 C01-C32 controls for the isolated synthetic notification outbox."""
from __future__ import annotations

from dataclasses import replace
import json
import multiprocessing
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from scripts.parallel.p7_alerts_notifications.cp03_outbox import (
    DEFAULT_LEASE_SECONDS,
    MAX_ATTEMPTS,
    MAX_CLAIM_BATCH,
    RETRY_BACKOFF_SECONDS,
    FaultInjectedError,
    HandoffIntegrityError,
    IncidentTransition,
    NotificationOutbox,
    ProviderOutcomeConflict,
    RecipientConflict,
    RecipientError,
    SchemaCompatibilityError,
    ScopeAuthorizationError,
    StaleLeaseError,
    TransitionConflict,
    make_transition_from_cp02_audit,
    synthetic_outbox_authorization,
)
from scripts.parallel.p7_alerts_notifications.cp02_lifecycle import AuditEntry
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


def scope_claims(suffix: str = "a") -> dict[str, str]:
    return {
        "tenant_id": f"tenant-fixture-{suffix}",
        "farm_id": f"farm-fixture-{suffix}",
        "plot_id": f"plot-fixture-{suffix}",
        "crop_id": f"crop-fixture-{suffix}",
        "device_id": f"device-fixture-{suffix}",
    }


def make_context(claims: dict[str, str], label: str = "fixture-scope"):
    return synthetic_scope_context(ScopeIdentity.from_mapping(claims), context_ref=label)


def make_transition(
    *,
    transition_id: str = "p7a-fixture-transition-01",
    source_event_id: str = "event-fixture-01",
    incident_id: str = "p7i-fixture-incident-01",
    episode_id: str = "p7i-fixture-incident-01-e000001",
    action: str = "INCIDENT_OPENED",
    occurred_at: str = BASE,
    claims: dict[str, str] | None = None,
    status: str = "ACTIVE",
    severity: str = "S2",
) -> IncidentTransition:
    scope = ScopeIdentity.from_mapping(claims or scope_claims())
    return IncidentTransition(
        transition_id=transition_id,
        source_event_id=source_event_id,
        incident_id=incident_id,
        episode_id=episode_id,
        action=action,
        occurred_at=occurred_at,
        scope_identity=scope,
        status=status,
        severity=severity,
    )


def _child_handoff(database_path, claims, transition_values, barrier, result_queue):
    try:
        barrier.wait(timeout=20)
        trusted = make_context(claims, "fixture-scope-child")
        store = NotificationOutbox(database_path, initialized_at=BASE)
        transition = IncidentTransition(**transition_values)
        result = store.handoff_transition(
            transition, trusted_scope=trusted, caller_scope_claims=claims, now=ts(1),
        )
        result_queue.put({"disposition": result.disposition, "created": result.created})
    except BaseException as exc:
        result_queue.put({"error": f"{type(exc).__name__}: {exc}"})


def _child_claim(database_path, claims, worker_id, limit, barrier, result_queue):
    try:
        barrier.wait(timeout=20)
        trusted = make_context(claims, "fixture-scope-worker")
        store = NotificationOutbox(database_path, initialized_at=BASE)
        claims_out = store.claim_due(
            worker_id, trusted_scope=trusted, caller_scope_claims=claims,
            now=ts(2), limit=limit,
        )
        result_queue.put({
            "worker": worker_id,
            "notifications": [claim.notification_id for claim in claims_out],
            "attempts": [claim.attempt_id for claim in claims_out],
        })
    except BaseException as exc:
        result_queue.put({"error": f"{type(exc).__name__}: {exc}"})


class CP03OutboxControlTests(unittest.TestCase):
    def setUp(self):
        self._temporary = tempfile.TemporaryDirectory(prefix="p7-cp03-outbox-")
        self.addCleanup(self._temporary.cleanup)
        self.database_path = Path(self._temporary.name) / "candidate.sqlite3"
        self.claims = scope_claims("a")
        self.trusted = make_context(self.claims, "fixture-scope-a")
        self.identity = ScopeIdentity.from_mapping(self.claims)
        self.authority = synthetic_outbox_authorization("principal-fixture-admin-a", self.trusted)
        self.store = NotificationOutbox(self.database_path, initialized_at=BASE)

    def _register(self, recipient_id="recipient-fixture-a", *, channels=("synthetic_push",), grant=True,
                  destination="synthetic-destination:fixture-a", trusted=None, claims=None, authority=None):
        trusted = trusted or self.trusted
        claims = claims or self.claims
        authority = authority or self.authority
        self.store.register_recipient(
            recipient_id, destination, channels, trusted_scope=trusted,
            caller_scope_claims=claims, authorization=authority, now=ts(0),
        )
        if grant:
            self.store.authorize_recipient(
                recipient_id, f"grant-fixture-{recipient_id.split('-')[-1]}",
                ("receive_notification", "read_notifications"), trusted_scope=trusted,
                caller_scope_claims=claims, authorization=authority, now=ts(0),
            )
        return recipient_id

    def _handoff(self, transition=None, *, now=None, trusted=None, claims=None, fault_at=None):
        return self.store.handoff_transition(
            transition or make_transition(claims=claims or self.claims),
            trusted_scope=trusted or self.trusted,
            caller_scope_claims=claims or self.claims,
            now=now or ts(1), fault_at=fault_at,
        )

    def _notifications(self, trusted=None, claims=None):
        return self.store.inspect_notifications(
            trusted_scope=trusted or self.trusted,
            caller_scope_claims=claims or self.claims,
        )

    def _one_claim(self, *, now=None, worker="worker-fixture-one", lease_seconds=DEFAULT_LEASE_SECONDS,
                   trusted=None, claims=None):
        result = self.store.claim_due(
            worker, trusted_scope=trusted or self.trusted,
            caller_scope_claims=claims or self.claims, now=now or ts(2),
            limit=10, lease_seconds=lease_seconds,
        )
        self.assertTrue(result, "expected at least one due synthetic notification")
        return result[0]

    def _scoped_counts(self, trusted=None, claims=None):
        return self.store.counts(
            trusted_scope=trusted or self.trusted,
            caller_scope_claims=claims or self.claims,
        )

    def _record_provider_outcome(self, claim, outcome, *, reported_at,
                                 trusted_scope=None, caller_scope_claims=None):
        trusted_scope = trusted_scope or self.trusted
        caller_scope_claims = caller_scope_claims or self.claims
        self.store.authorize_synthetic_dispatch(
            claim, trusted_scope=trusted_scope, caller_scope_claims=caller_scope_claims,
            authorized_at=claim.claimed_at,
        )
        return self.store.record_provider_outcome(
            claim, outcome, trusted_scope=trusted_scope,
            caller_scope_claims=caller_scope_claims, reported_at=reported_at,
        )

    def test_C01_fresh_schema_is_versioned_and_reopens_without_migration(self):
        counts = self._scoped_counts()
        self.assertEqual(counts["recipients"], 0)
        self.assertEqual(counts["handoffs"], 0)
        self.store = NotificationOutbox(self.database_path, initialized_at=ts(4))
        with sqlite3.connect(self.database_path) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 2)
            self.assertEqual(connection.execute("PRAGMA application_id").fetchone()[0], 0x50374333)
            self.assertEqual(connection.execute("PRAGMA journal_mode").fetchone()[0].lower(), "wal")
            self.assertEqual(connection.execute("SELECT policy_version FROM outbox_meta").fetchone()[0],
                             "p7-cp03-synthetic-outbox-policy/2")

    def test_C02_unknown_schema_version_fails_closed_without_repair(self):
        with sqlite3.connect(self.database_path) as connection:
            connection.execute("PRAGMA user_version=99")
        with self.assertRaises(SchemaCompatibilityError):
            NotificationOutbox(self.database_path, initialized_at=ts(3))
        with sqlite3.connect(self.database_path) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 99)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM outbox_meta").fetchone()[0], 1)

    def test_C03_all_five_scope_claims_are_compared_and_reads_are_partitioned(self):
        self._register()
        self._handoff()
        foreign_claims = scope_claims("b")
        foreign_context = make_context(foreign_claims, "fixture-scope-b")
        self.assertEqual(len(self._notifications()), 1)
        with self.assertRaises(ScopeMismatch):
            self.store.inspect_notifications(
                trusted_scope=self.trusted, caller_scope_claims=foreign_claims,
            )
        self.assertEqual(self.store.inspect_notifications(
            trusted_scope=foreign_context, caller_scope_claims=foreign_claims,
        ), ())
        for dimension in self.claims:
            changed = dict(self.claims)
            changed[dimension] = scope_claims("b")[dimension]
            with self.subTest(dimension=dimension), self.assertRaises(ScopeMismatch):
                self.store.counts(trusted_scope=self.trusted, caller_scope_claims=changed)

    def test_C04_transition_scope_cannot_replace_the_separate_trusted_scope(self):
        transition = make_transition(claims=scope_claims("b"))
        with self.assertRaises(ScopeAuthorizationError):
            self._handoff(transition)
        self.assertEqual(self._scoped_counts()["handoffs"], 0)

    def test_C05_destination_rejects_live_address_and_registration_requires_actor_authority(self):
        with self.assertRaises(RecipientError):
            self._register(destination="farmer@example.invalid")
        restricted = synthetic_outbox_authorization(
            "principal-fixture-reader", self.trusted,
            permitted_actions=("recipient.authorize",),
        )
        with self.assertRaises(ScopeAuthorizationError):
            self.store.register_recipient(
                "recipient-fixture-noauth", "synthetic-destination:fixture-noauth",
                ("synthetic_push",), trusted_scope=self.trusted,
                caller_scope_claims=self.claims, authorization=restricted, now=ts(0),
            )
        self.assertEqual(self._scoped_counts()["recipients"], 0)

    def test_C06_same_recipient_key_isolated_by_complete_scope(self):
        recipient_id = "recipient-fixture-shared"
        self._register(recipient_id, destination="synthetic-destination:fixture-a")
        claims_b = scope_claims("b")
        trusted_b = make_context(claims_b, "fixture-scope-b")
        authority_b = synthetic_outbox_authorization("principal-fixture-admin-b", trusted_b)
        self._register(
            recipient_id, destination="synthetic-destination:fixture-b",
            trusted=trusted_b, claims=claims_b, authority=authority_b,
        )
        self.assertEqual(self._scoped_counts()["recipients"], 1)
        self.assertEqual(self._scoped_counts(trusted_b, claims_b)["recipients"], 1)
        with sqlite3.connect(self.database_path) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM recipient").fetchone()[0], 2)

    def test_C07_unregistered_authorization_cannot_create_deliverable_notifications(self):
        recipient_id = self._register(grant=False)
        result = self._handoff()
        self.assertEqual(result.notification_count, 0)
        self.assertEqual(self.store.claim_due(
            "worker-fixture-no-grant", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, now=ts(2),
        ), ())
        self.store.authorize_recipient(
            recipient_id, "grant-fixture-late", ("receive_notification",),
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
            authorization=self.authority, now=ts(3),
        )
        later = make_transition(transition_id="p7a-fixture-transition-02", source_event_id="event-fixture-02")
        self.assertEqual(self._handoff(later, now=ts(4)).notification_count, 1)

    def test_C08_revoking_authorization_suppresses_pending_notification(self):
        self._register()
        self._handoff()
        changed = self.store.revoke_authorization(
            "recipient-fixture-a", "grant-fixture-a", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, authorization=self.authority, now=ts(2),
        )
        self.assertTrue(changed)
        notification = self._notifications()[0]
        self.assertEqual(notification.state, "SUPPRESSED")
        self.assertEqual(notification.suppression_reason, "RECIPIENT_AUTHORIZATION_REVOKED")
        self.assertEqual(self.store.claim_due(
            "worker-fixture-revoked", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, now=ts(3),
        ), ())

    def test_C09_recipient_revocation_fences_an_active_worker_claim(self):
        self._register()
        self._handoff()
        claim = self._one_claim()
        self.store.revoke_recipient(
            "recipient-fixture-a", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, authorization=self.authority, now=ts(3),
        )
        with self.assertRaises(StaleLeaseError):
            self._record_provider_outcome(
                claim, "accepted", trusted_scope=self.trusted,
                caller_scope_claims=self.claims, reported_at=ts(4),
            )
        self.assertEqual(self._notifications()[0].state, "SUPPRESSED")

    def test_C10_disabled_preferences_suppress_without_erasing_the_transition(self):
        self._register()
        version = self.store.set_preferences(
            "recipient-fixture-a", enabled=False, channels=("synthetic_push",),
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
            authorization=self.authority, now=ts(1),
        )
        self.assertEqual(version, 2)
        result = self._handoff(now=ts(2))
        self.assertEqual((result.pending_count, result.suppressed_count), (0, 1))
        notification = self._notifications()[0]
        self.assertEqual(notification.state, "SUPPRESSED")
        self.assertEqual(notification.suppression_reason, "PREFERENCES_DISABLED")
        self.assertEqual(self._scoped_counts()["handoffs"], 1)

    def test_C11_synthetic_mute_is_separate_from_lifecycle_interaction_history(self):
        self._register()
        self.store.set_synthetic_mute(
            "recipient-fixture-a", muted_until=ts(60), reason_code="FIXTURE_USER_MUTE",
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
            authorization=self.authority, now=ts(1),
        )
        result = self._handoff(now=ts(2))
        self.assertEqual(result.suppressed_count, 1)
        self.assertEqual(self._notifications()[0].suppression_reason, "SYNTHETIC_MUTED")
        self.assertTrue(self.store.clear_synthetic_mute(
            "recipient-fixture-a", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, authorization=self.authority, now=ts(3),
        ))
        self.assertEqual(self._notifications()[0].state, "SUPPRESSED")
        actions = [item["action"] for item in self.store.audit_history(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )]
        self.assertIn("SYNTHETIC_MUTE_SET", actions)
        self.assertIn("SYNTHETIC_MUTE_CLEARED", actions)
        self.assertFalse(any("interaction" in action.lower() for action in actions))

    def test_C12_handoff_uses_minimal_transition_metadata_and_scoped_cp02_mapper(self):
        self._register()
        audit = AuditEntry(
            audit_id="p7a-fixture-transition-cp02",
            event_id="event-fixture-cp02",
            incident_id="p7i-fixture-cp02",
            episode_id="p7i-fixture-cp02-e000001",
            action="INCIDENT_OPENED",
            simulation_at=BASE,
            payload={"severity": "S2"},
        )
        mapped = make_transition_from_cp02_audit(
            audit, scope_identity=self.identity, status="ACTIVE", severity="S2",
        )
        result = self._handoff(mapped, now=ts(1))
        self.assertEqual(result.disposition, "CREATED")
        self.assertEqual(result.notification_count, 1)
        with sqlite3.connect(self.database_path) as connection:
            payload = connection.execute("SELECT payload_json FROM transition_handoff").fetchone()[0]
        self.assertIn("SYNTHETIC_FIXTURE_ONLY", payload)
        self.assertNotIn("message", payload.lower())
        self.assertNotIn("private", payload.lower())
        self.assertNotIn("body", payload.lower())
        self.assertEqual(self._notifications()[0].state, "PENDING")

    def test_C13_exact_replay_and_reconciliation_are_durable_and_deduplicated(self):
        self._register()
        transition = make_transition()
        first = self._handoff(transition)
        replay = self._handoff(transition, now=ts(2))
        reconciled = self.store.reconcile_transition(
            transition, trusted_scope=self.trusted, caller_scope_claims=self.claims, now=ts(3),
        )
        self.assertTrue(first.created)
        self.assertTrue(replay.replayed)
        self.assertEqual(replay.disposition, "REPLAY_SUPPRESSED")
        self.assertTrue(reconciled.reconciled)
        self.assertEqual(reconciled.disposition, "RECONCILED")
        self.assertEqual(self._scoped_counts()["handoffs"], 1)
        self.assertEqual(self._scoped_counts()["notifications"], 1)
        self.assertEqual(self._scoped_counts()["handoff_attempts"], 3)

    def test_C14_conflicting_source_content_is_refused_and_audited(self):
        self._register()
        original = make_transition()
        self._handoff(original)
        conflicting = replace(original, severity="S1")
        with self.assertRaises(TransitionConflict):
            self._handoff(conflicting, now=ts(2))
        history = self.store.handoff_attempt_history(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
            transition_id=original.transition_id,
        )
        self.assertEqual([row["disposition"] for row in history], ["CREATED", "CONFLICT"])
        self.assertEqual(self._scoped_counts()["notifications"], 1)

    def test_C15_restart_reconciliation_recovers_handoff_without_cross_database_claim(self):
        self._register()
        transition = make_transition()
        self._handoff(transition)
        self.store = NotificationOutbox(self.database_path, initialized_at=ts(9))
        replay = self.store.reconcile_transition(
            transition, trusted_scope=self.trusted, caller_scope_claims=self.claims, now=ts(10),
        )
        self.assertEqual(replay.disposition, "RECONCILED")
        self.assertEqual(self._scoped_counts()["handoffs"], 1)
        self.assertEqual(self._scoped_counts()["notifications"], 1)
        self.assertEqual(replay.pending_count, 1)

    def test_C16_fault_after_notification_insert_rolls_back_entire_handoff(self):
        self._register()
        before = dict(self._scoped_counts())
        with self.assertRaises(FaultInjectedError):
            self._handoff(fault_at="after_first_notification")
        self.store = NotificationOutbox(self.database_path, initialized_at=ts(5))
        after = dict(self._scoped_counts())
        self.assertEqual(after["handoffs"], before["handoffs"])
        self.assertEqual(after["notifications"], before["notifications"])
        self.assertEqual(after["handoff_attempts"], before["handoff_attempts"])
        self.assertEqual(after["audit"], before["audit"])

    def test_C17_new_subprocess_reopens_and_reads_durable_candidate_state(self):
        self._register()
        self._handoff()
        child_code = r'''import json,sys
from scripts.parallel.p7_alerts_notifications.cp03_outbox import NotificationOutbox
from scripts.parallel.p7_alerts_notifications.r1_seams import ScopeIdentity,synthetic_scope_context
path=sys.argv[1]; claims=json.loads(sys.argv[2]); identity=ScopeIdentity.from_mapping(claims)
trusted=synthetic_scope_context(identity,context_ref="fixture-scope-restart")
store=NotificationOutbox(path,initialized_at="2026-12-15T10:00:09Z")
print(json.dumps({"counts":store.counts(trusted_scope=trusted,caller_scope_claims=claims),
                  "states":[row.state for row in store.inspect_notifications(trusted_scope=trusted,caller_scope_claims=claims)]},sort_keys=True))'''
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
        completed = subprocess.run(
            [sys.executable, "-c", child_code, str(self.database_path), json.dumps(self.claims)],
            cwd=ROOT, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual(result["counts"]["notifications"], 1)
        self.assertEqual(result["states"], ["PENDING"])

    def test_C18_two_processes_reconcile_one_transition_to_one_durable_handoff(self):
        self._register()
        transition = make_transition()
        values = {
            "transition_id": transition.transition_id,
            "source_event_id": transition.source_event_id,
            "incident_id": transition.incident_id,
            "episode_id": transition.episode_id,
            "action": transition.action,
            "occurred_at": transition.occurred_at,
            "scope_identity": transition.scope_identity,
            "status": transition.status,
            "severity": transition.severity,
            "synthetic": transition.synthetic,
            "provenance": transition.provenance,
        }
        context = multiprocessing.get_context("spawn")
        barrier = context.Barrier(2)
        result_queue = context.Queue()
        workers = [context.Process(
            target=_child_handoff,
            args=(str(self.database_path), self.claims, values, barrier, result_queue),
        ) for _ in range(2)]
        for process in workers:
            process.start()
        for process in workers:
            process.join(30)
        self.assertTrue(all(process.exitcode == 0 for process in workers),
                        [process.exitcode for process in workers])
        results = [result_queue.get(timeout=5) for _ in workers]
        self.assertFalse(any("error" in result for result in results), results)
        self.assertEqual(sorted(result["disposition"] for result in results),
                         ["CREATED", "REPLAY_SUPPRESSED"])
        self.assertEqual(self._scoped_counts()["handoffs"], 1)
        self.assertEqual(self._scoped_counts()["notifications"], 1)

    def test_C19_parallel_workers_claim_distinct_due_notifications_atomically(self):
        self._register(channels=("synthetic_in_app", "synthetic_push", "synthetic_email", "synthetic_sms"))
        result = self._handoff()
        self.assertEqual(result.notification_count, 4)
        context = multiprocessing.get_context("spawn")
        barrier = context.Barrier(2)
        result_queue = context.Queue()
        workers = [context.Process(
            target=_child_claim,
            args=(str(self.database_path), self.claims, f"worker-fixture-{n}", 2, barrier, result_queue),
        ) for n in (1, 2)]
        for process in workers:
            process.start()
        for process in workers:
            process.join(30)
        self.assertTrue(all(process.exitcode == 0 for process in workers),
                        [process.exitcode for process in workers])
        results = [result_queue.get(timeout=5) for _ in workers]
        self.assertFalse(any("error" in result for result in results), results)
        claimed_notifications = [item for result in results for item in result["notifications"]]
        claimed_attempts = [item for result in results for item in result["attempts"]]
        self.assertEqual(len(claimed_notifications), 4)
        self.assertEqual(len(set(claimed_notifications)), 4)
        self.assertEqual(len(set(claimed_attempts)), 4)
        self.assertEqual(self._scoped_counts()["attempts"], 4)

    def test_C20_claim_token_is_a_fencing_capability_not_a_plain_identifier(self):
        self._register()
        self._handoff()
        claim = self._one_claim()
        forged = replace(claim, lease_token="0" * 64)
        with self.assertRaises(StaleLeaseError):
            self._record_provider_outcome(
                forged, "accepted", trusted_scope=self.trusted,
                caller_scope_claims=self.claims, reported_at=ts(3),
            )
        self.assertEqual(self._notifications()[0].state, "LEASED")

    def test_C21_expired_lease_is_reclaimed_with_higher_fence_and_stale_worker_rejected(self):
        self._register()
        self._handoff()
        first = self._one_claim(now=ts(2), lease_seconds=5)
        second = self._one_claim(now=ts(7), worker="worker-fixture-two")
        self.assertEqual(second.lease_generation, first.lease_generation + 1)
        self.assertNotEqual(second.attempt_id, first.attempt_id)
        with self.assertRaises(StaleLeaseError):
            self._record_provider_outcome(
                first, "accepted", trusted_scope=self.trusted,
                caller_scope_claims=self.claims, reported_at=ts(8),
            )
        receipt = self._record_provider_outcome(
            second, "accepted", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, reported_at=ts(8),
        )
        self.assertEqual(receipt.outcome, "accepted")
        self.assertEqual(self._scoped_counts()["attempts"], 2)

    def test_C22_worker_time_and_batch_limits_are_explicit_and_bounded(self):
        with self.assertRaises(ValueError):
            self.store.claim_due(
                "worker-fixture-bounds", trusted_scope=self.trusted,
                caller_scope_claims=self.claims, now="not-a-clock",
            )
        with self.assertRaises(ValueError):
            self.store.claim_due(
                "worker-fixture-bounds", trusted_scope=self.trusted,
                caller_scope_claims=self.claims, now=ts(1), limit=MAX_CLAIM_BATCH + 1,
            )
        with self.assertRaises(ValueError):
            self.store.claim_due(
                "worker-fixture-bounds", trusted_scope=self.trusted,
                caller_scope_claims=self.claims, now=ts(1), lease_seconds=301,
            )
        self.assertEqual(self._scoped_counts()["attempts"], 0)

    def test_C23_synthetic_provider_acceptance_is_not_delivery_confirmation(self):
        self._register()
        self._handoff()
        claim = self._one_claim()
        receipt = self._record_provider_outcome(
            claim, "accepted", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, reported_at=ts(3),
        )
        self.assertEqual(receipt.outcome, "accepted")
        self.assertFalse(receipt.delivery_confirmed)
        self.assertEqual(self._notifications()[0].state, "PROVIDER_ACCEPTED")
        self.assertNotIn("DELIVERED", {item.state for item in self._notifications()})

    def test_C24_receipt_binds_exact_attempt_notification_destination_and_scope(self):
        self._register(destination="synthetic-destination:receipt-bound-a")
        self._handoff()
        claim = self._one_claim()
        receipt = self._record_provider_outcome(
            claim, "accepted", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, reported_at=ts(3),
        )
        self.assertEqual(receipt.attempt_id, claim.attempt_id)
        self.assertEqual(receipt.notification_id, claim.notification_id)
        self.assertEqual(receipt.destination_ref, claim.destination_ref)
        self.assertEqual(receipt.scope_sha256, claim.scope_sha256)
        self.assertEqual(receipt.provider, "synthetic-provider/1")
        self.assertTrue(receipt.synthetic)
        stored = self.store.inspect_receipts(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )
        self.assertEqual(stored, (receipt,))

    def test_C25_exact_provider_result_replay_is_idempotent_and_conflict_is_refused(self):
        self._register()
        self._handoff()
        claim = self._one_claim()
        first = self._record_provider_outcome(
            claim, "accepted", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, reported_at=ts(3),
        )
        replay = self._record_provider_outcome(
            claim, "accepted", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, reported_at=ts(3),
        )
        self.assertEqual(replay, first)
        with self.assertRaises(ProviderOutcomeConflict):
            self._record_provider_outcome(
                claim, "unknown", trusted_scope=self.trusted,
                caller_scope_claims=self.claims, reported_at=ts(3),
            )
        self.assertEqual(self._scoped_counts()["receipts"], 1)

    def test_C26_retry_schedule_is_versioned_deterministic_and_not_jittered(self):
        self._register()
        self._handoff()
        first = self._one_claim(now=ts(2))
        self._record_provider_outcome(
            first, "retryable_failure", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, reported_at=ts(3),
        )
        notification = self._notifications()[0]
        self.assertEqual(notification.state, "RETRY_WAIT")
        self.assertEqual(notification.next_attempt_at, ts(3 + RETRY_BACKOFF_SECONDS[0]))
        self.assertEqual(self.store.claim_due(
            "worker-fixture-early", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, now=ts(7),
        ), ())
        second = self._one_claim(now=ts(8), worker="worker-fixture-retry")
        self.assertEqual(second.attempt_no, 2)
        self.assertEqual(RETRY_BACKOFF_SECONDS, (5, 10, 20))

    def test_C27_permanent_and_exhausted_retry_failures_are_terminal(self):
        self._register(channels=("synthetic_push", "synthetic_email"))
        self._handoff()
        claims = self.store.claim_due(
            "worker-fixture-first", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, now=ts(2), limit=2,
        )
        by_channel = {claim.channel: claim for claim in claims}
        self._record_provider_outcome(
            by_channel["synthetic_email"], "permanent_failure", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, reported_at=ts(3),
        )
        retry_claim = by_channel["synthetic_push"]
        time_now = 3
        for attempt_number in range(1, MAX_ATTEMPTS + 1):
            outcome_time = time_now
            self._record_provider_outcome(
                retry_claim, "retryable_failure", trusted_scope=self.trusted,
                caller_scope_claims=self.claims, reported_at=ts(outcome_time),
            )
            if attempt_number < MAX_ATTEMPTS:
                time_now = outcome_time + RETRY_BACKOFF_SECONDS[attempt_number - 1]
                next_claims = self.store.claim_due(
                    f"worker-fixture-r{attempt_number}", trusted_scope=self.trusted,
                    caller_scope_claims=self.claims, now=ts(time_now), limit=10,
                )
                retry_claim = next(
                    claim for claim in next_claims if claim.channel == "synthetic_push"
                )
                time_now += 1
        states = {row.channel: row.state for row in self._notifications()}
        self.assertEqual(states["synthetic_email"], "FAILED")
        self.assertEqual(states["synthetic_push"], "FAILED")
        self.assertEqual(self._scoped_counts()["attempts"], MAX_ATTEMPTS + 1)
        self.assertEqual(self.store.claim_due(
            "worker-fixture-terminal", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, now=ts(100),
        ), ())

    def test_C28_unknown_provider_result_is_terminal_uncertainty_not_automatic_retry(self):
        self._register()
        self._handoff()
        claim = self._one_claim()
        receipt = self._record_provider_outcome(
            claim, "unknown", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, reported_at=ts(3),
        )
        self.assertEqual(receipt.outcome, "unknown")
        self.assertEqual(self._notifications()[0].state, "UNKNOWN")
        self.assertEqual(self.store.claim_due(
            "worker-fixture-unknown", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, now=ts(60),
        ), ())

    def test_C29_notification_receipt_and_aggregate_reads_are_scope_filtered(self):
        self._register()
        transition_a = make_transition()
        self._handoff(transition_a)
        claim_a = self._one_claim()
        self._record_provider_outcome(
            claim_a, "accepted", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, reported_at=ts(3),
        )
        claims_b = scope_claims("b")
        trusted_b = make_context(claims_b, "fixture-scope-b")
        authority_b = synthetic_outbox_authorization("principal-fixture-admin-b", trusted_b)
        self._register("recipient-fixture-b", trusted=trusted_b, claims=claims_b,
                       authority=authority_b, destination="synthetic-destination:fixture-b")
        transition_b = make_transition(
            transition_id="p7a-fixture-transition-b", source_event_id="event-fixture-b",
            incident_id="p7i-fixture-incident-b", episode_id="p7i-fixture-incident-b-e000001",
            claims=claims_b,
        )
        self._handoff(transition_b, trusted=trusted_b, claims=claims_b, now=ts(4))
        self.assertEqual(len(self._notifications()), 1)
        self.assertEqual(len(self._notifications(trusted_b, claims_b)), 1)
        self.assertIsNone(self.store.inspect_notification(
            self._notifications(trusted_b, claims_b)[0].notification_id,
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        ))
        self.assertEqual(len(self.store.inspect_receipts(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )), 1)
        self.assertEqual(self.store.inspect_receipts(
            trusted_scope=trusted_b, caller_scope_claims=claims_b,
        ), ())
        self.assertEqual(self._scoped_counts()["notifications"], 1)
        self.assertEqual(self._scoped_counts(trusted_b, claims_b)["notifications"], 1)

    def test_C30_audit_and_receipt_rows_are_append_only_and_redacted(self):
        self._register()
        self._handoff()
        claim = self._one_claim()
        self._record_provider_outcome(
            claim, "accepted", trusted_scope=self.trusted,
            caller_scope_claims=self.claims, reported_at=ts(3),
        )
        audit = self.store.audit_history(
            trusted_scope=self.trusted, caller_scope_claims=self.claims,
        )
        self.assertTrue(audit)
        serialized = json.dumps(audit, sort_keys=True)
        self.assertNotIn("farmer@example", serialized)
        self.assertNotIn("private_message", serialized)
        with sqlite3.connect(self.database_path) as connection:
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("UPDATE outbox_audit SET action='MUTATED' WHERE audit_seq=1")
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("DELETE FROM provider_receipt")
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("UPDATE provider_receipt SET outcome='unknown'")

    def test_C31_unexpected_schema_object_is_refused_without_silent_repair(self):
        with sqlite3.connect(self.database_path) as connection:
            connection.execute("CREATE TABLE unexpected_candidate_object(value TEXT)")
        with self.assertRaises(SchemaCompatibilityError):
            NotificationOutbox(self.database_path, initialized_at=ts(7))
        with sqlite3.connect(self.database_path) as connection:
            self.assertIsNotNone(connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='unexpected_candidate_object'"
            ).fetchone())

    def test_C32_immutable_transition_and_notification_identity_guards_hold(self):
        self._register()
        self._handoff()
        with sqlite3.connect(self.database_path) as connection:
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("UPDATE transition_handoff SET action='INCIDENT_RESOLVED'")
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("UPDATE notification SET destination_ref='synthetic-destination:changed'")
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("UPDATE recipient SET destination_ref='synthetic-destination:changed'")
            self.assertEqual(connection.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertIsNone(connection.execute("PRAGMA foreign_key_check").fetchone())


if __name__ == "__main__":
    unittest.main()
