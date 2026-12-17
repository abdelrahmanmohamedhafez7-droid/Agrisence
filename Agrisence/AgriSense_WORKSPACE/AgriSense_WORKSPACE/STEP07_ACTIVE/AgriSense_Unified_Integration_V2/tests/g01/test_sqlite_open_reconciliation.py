"""S02-CP02 causal controls for the A6_INT_01 managed-SQLite-open reconciliation.

Every negative population must produce ``ok is False`` and exit 1. Observations
come from the authoritative opener performing **real** SQLite opens against
disposable databases; the tests never fabricate an authoritative observation.
"""
import os
import sqlite3

import pytest

from services.g01 import sqlite_open_reconciliation as R


def disposable_db(tmp_path, name="g01.db"):
    path = str(tmp_path / name)
    connection = sqlite3.connect(path)
    try:
        connection.execute("CREATE TABLE IF NOT EXISTS t (id INTEGER PRIMARY KEY, v TEXT)")
        connection.execute("INSERT INTO t (v) VALUES ('row')")
        connection.commit()
    finally:
        connection.close()
    return path


def kinds(verdict):
    return {error["kind"] for error in verdict.errors}


@pytest.fixture()
def ledger(tmp_path):
    return R.ManagedSqliteOpener()


# --------------------------------------------------------------------------- #
# Positive population
# --------------------------------------------------------------------------- #
def test_complete_valid_authoritative_population_passes(ledger, tmp_path):
    db = disposable_db(tmp_path)
    roots = [ledger.open(db, operation_id=f"op-{i}") for i in range(3)]
    verdict = R.reconcile_ledger(ledger, expected_root_count=3)
    assert verdict.errors == [], verdict.errors
    assert verdict.ok is True and verdict.exit_code == 0
    assert verdict.facts["observations"] == 3
    assert verdict.facts["attestations"] == 3
    assert all(o.outcome == R.OUTCOME_OPENED for o in roots)


def test_valid_approved_test_local_negative_case_passes(ledger, tmp_path):
    db = disposable_db(tmp_path)
    ledger.open(db, operation_id="op-positive")
    bad = str(tmp_path / "no-such-dir" / "missing.db")
    failed = ledger.open(bad, operation_id="op-approved-negative")
    assert failed.outcome == R.OUTCOME_FAILED
    approved = [R.ApprovedLocalCase(case_id="C1", operation_id="op-approved-negative",
                                    approved_by="GC-S02 approved negative population")]
    verdict = R.reconcile_ledger(ledger, approved=approved, expected_root_count=2)
    assert verdict.errors == [], verdict.errors
    assert verdict.ok is True
    # approved negatives stay distinct from unexplained failures
    assert verdict.facts["approved_negative_controls"] == 1
    assert failed.observation_id in verdict.facts["approved_negative_observations"]


# --------------------------------------------------------------------------- #
# Negative populations
# --------------------------------------------------------------------------- #
def test_authoritative_open_failure_fails(ledger, tmp_path):
    ledger.open(str(tmp_path / "absent-dir" / "x.db"), operation_id="op-unexplained")
    verdict = R.reconcile_ledger(ledger)
    assert "authoritative_open_failure" in kinds(verdict)
    assert verdict.ok is False and verdict.exit_code == 1


def test_unapproved_exception_fails(ledger, tmp_path):
    db = disposable_db(tmp_path)
    ledger.open(db, operation_id="op-x")
    # approval with no named approver authorises nothing
    bogus = [R.ApprovedLocalCase(case_id="C?", operation_id="op-x", approved_by="")]
    verdict = R.reconcile_ledger(ledger, approved=bogus, expected_root_count=1)
    assert "unapproved_exception" in kinds(verdict)
    assert verdict.ok is False


def test_approved_case_cannot_authorise_a_different_operation(ledger, tmp_path):
    ledger.open(str(tmp_path / "absent" / "y.db"), operation_id="op-not-approved")
    approved = [R.ApprovedLocalCase(case_id="C1", operation_id="op-something-else",
                                    approved_by="approved")]
    verdict = R.reconcile_ledger(ledger, approved=approved)
    assert "authoritative_open_failure" in kinds(verdict)
    assert verdict.ok is False


def test_missing_authoritative_attestation_fails(ledger, tmp_path):
    db = disposable_db(tmp_path)
    obs = ledger.open(db, operation_id="op-att")
    ledger.attestations = [a for a in ledger.attestations
                           if a.observation_id != obs.observation_id]
    verdict = R.reconcile_ledger(ledger, expected_root_count=1)
    assert "missing_attestation" in kinds(verdict)
    assert verdict.ok is False


def test_duplicate_observation_fails(ledger, tmp_path):
    db = disposable_db(tmp_path)
    obs = ledger.open(db, operation_id="op-dup")
    ledger.observations.append(obs)
    verdict = R.reconcile_ledger(ledger, expected_root_count=1)
    assert "duplicate_observation" in kinds(verdict)
    assert verdict.ok is False


def test_duplicate_attestation_fails(ledger, tmp_path):
    db = disposable_db(tmp_path)
    ledger.open(db, operation_id="op-dup-att")
    ledger.attestations.append(ledger.attestations[0])
    verdict = R.reconcile_ledger(ledger, expected_root_count=1)
    assert "duplicate_attestation" in kinds(verdict)
    assert verdict.ok is False


def test_contradictory_outcome_fails(ledger, tmp_path):
    db = disposable_db(tmp_path)
    ledger.open(db, operation_id="op-shared")
    ledger.open(str(tmp_path / "absent" / "z.db"), operation_id="op-shared")
    approved = [R.ApprovedLocalCase(case_id="C1", operation_id="op-shared",
                                    approved_by="approved")]
    verdict = R.reconcile_ledger(ledger, approved=approved, expected_root_count=2)
    assert "contradictory_outcome" in kinds(verdict)
    assert verdict.ok is False


def test_unmatched_observation_attestation_fails(ledger, tmp_path):
    db = disposable_db(tmp_path)
    ledger.open(db, operation_id="op-a")
    ledger.attestations.append(R.OpenAttestation(
        attestation_id="att-ghost", observation_id="obs-ghost",
        process_id=os.getpid(), issuer=R.ATTESTATION_ISSUER, outcome=R.OUTCOME_OPENED))
    verdict = R.reconcile_ledger(ledger, expected_root_count=1)
    assert "unmatched_attestation" in kinds(verdict)
    assert verdict.ok is False


def test_malformed_record_fails(ledger, tmp_path):
    db = disposable_db(tmp_path)
    ledger.open(db, operation_id="op-ok")
    ledger.observations.append({"not": "an observation"})
    verdict = R.reconcile_ledger(ledger, expected_root_count=1)
    assert "malformed_record" in kinds(verdict)
    assert verdict.ok is False


def test_wrong_process_attribution_fails(ledger, tmp_path):
    db = disposable_db(tmp_path)
    obs = ledger.open(db, operation_id="op-pid")
    ledger.attestations = [R.OpenAttestation(
        attestation_id=a.attestation_id, observation_id=a.observation_id,
        process_id=os.getpid() + 4242, issuer=a.issuer, outcome=a.outcome)
        for a in ledger.attestations]
    verdict = R.reconcile_ledger(ledger, expected_root_count=1)
    assert "wrong_process_attribution" in kinds(verdict)
    assert verdict.ok is False
    assert obs.observation_id


def test_parent_child_population_loss_fails(ledger, tmp_path):
    db = disposable_db(tmp_path)
    parent = ledger.open(db, operation_id="op-parent")
    ledger.open(db, operation_id="op-parent", role=R.ROLE_CHILD,
                parent_observation_id=parent.observation_id)
    # a child whose parent is not in the reconciled population
    orphan = R.OpenObservation(
        observation_id="obs-orphan", operation_id="op-parent", outcome=R.OUTCOME_OPENED,
        process_id=os.getpid(), producer=R.AUTHORITATIVE_PRODUCER,
        database_token="db-x", sequence=99, parent_observation_id="obs-missing",
        role=R.ROLE_CHILD, quality="ok")
    ledger.observations.append(orphan)
    verdict = R.reconcile_ledger(ledger, expected_root_count=1)
    assert "orphan_child" in kinds(verdict)
    assert "population_loss" in kinds(verdict)
    assert verdict.ok is False


def test_population_conservation_enforced(ledger, tmp_path):
    db = disposable_db(tmp_path)
    ledger.open(db, operation_id="op-1")
    ledger.open(db, operation_id="op-2")
    verdict = R.reconcile_ledger(ledger, expected_root_count=3)
    assert "population_conservation" in kinds(verdict)
    assert verdict.ok is False


# --------------------------------------------------------------------------- #
# The observation producer cannot be the test
# --------------------------------------------------------------------------- #
def test_test_supplied_observation_is_refused_as_unauthorized_producer(ledger, tmp_path):
    db = disposable_db(tmp_path)
    ledger.open(db, operation_id="op-real")
    forged = R.OpenObservation(
        observation_id="obs-forged", operation_id="op-real", outcome=R.OUTCOME_OPENED,
        process_id=os.getpid(), producer="test", database_token="db-x", sequence=98,
        quality="ok")
    ledger.observations.append(forged)
    verdict = R.reconcile_ledger(ledger, expected_root_count=1)
    assert "unauthorized_producer" in kinds(verdict)
    assert verdict.ok is False


# --------------------------------------------------------------------------- #
# Predicate 6 — producer / logger / verifier failures propagate
# --------------------------------------------------------------------------- #
def test_producer_failure_propagates_to_verdict(ledger, tmp_path):
    db = disposable_db(tmp_path)
    ledger.open(db, operation_id="op-guard")
    guard = R.ProducerGuard()

    def producer():
        raise RuntimeError("observation ledger unavailable")

    assert guard.run("producer", producer) is None
    verdict = guard.apply(R.reconcile_ledger(ledger, expected_root_count=1))
    assert "stage_failure" in kinds(verdict)
    assert verdict.ok is False


def test_logger_failure_propagates_to_verdict(ledger, tmp_path):
    db = disposable_db(tmp_path)
    ledger.open(db, operation_id="op-guard")
    guard = R.ProducerGuard()

    def logger(_payload):
        raise OSError("log sink full")

    assert guard.run("logger", logger, {"x": 1}) is None
    verdict = guard.apply(R.reconcile_ledger(ledger, expected_root_count=1))
    assert "stage_failure" in kinds(verdict)
    assert verdict.ok is False


def test_verifier_failure_propagates_to_verdict(ledger, tmp_path):
    db = disposable_db(tmp_path)
    ledger.open(db, operation_id="op-guard")
    guard = R.ProducerGuard()

    def verifier(_v):
        raise ValueError("verifier rejected population")

    assert guard.run("verifier", verifier, None) is None
    verdict = guard.apply(R.reconcile_ledger(ledger, expected_root_count=1))
    assert "stage_failure" in kinds(verdict)
    assert verdict.ok is False


def test_error_cannot_be_silently_dropped_from_the_final_verdict(ledger, tmp_path):
    """A stage failure recorded by the guard must always reach the verdict."""
    db = disposable_db(tmp_path)
    ledger.open(db, operation_id="op-guard")
    guard = R.ProducerGuard()
    guard.run("producer", lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    clean = R.reconcile_ledger(ledger, expected_root_count=1)
    assert clean.ok is True          # the reconciliation itself is valid
    assert guard.apply(clean).ok is False   # ... but the stage failure still wins


def test_valid_population_and_no_stage_failure_is_the_only_pass(ledger, tmp_path):
    db = disposable_db(tmp_path)
    ledger.open(db, operation_id="op-1")
    guard = R.ProducerGuard()
    guard.run("producer", lambda: "ok")
    verdict = guard.apply(R.reconcile_ledger(ledger, expected_root_count=1))
    assert verdict.ok is True and verdict.exit_code == 0


def test_verdict_serialisation_agrees_with_ok(ledger, tmp_path):
    ledger.open(str(tmp_path / "absent" / "q.db"), operation_id="op-bad")
    verdict = R.reconcile_ledger(ledger)
    payload = verdict.as_json()
    assert payload["ok"] is False and payload["exit_code"] == 1
    assert payload["error_count"] == len(verdict.errors) > 0
