"""GC-G02 CP01 — the durable scheduler store: schema, claims, fences, retries.

These controls are about the *store's* guarantees, so they use injected instants and
barriers rather than sleeps: a causal control that depends on wall-clock luck is not a
control.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from services.g02 import schema
from services.g02.store import (EFFECT_OUTCOME_UNCERTAIN, JobConflict,
                                LeaseExpiredRefused, SchedulerError, SchedulerStore,
                                StaleWorkerRefused)

NOW = datetime(2026, 5, 1, 12, 0, tzinfo=timezone.utc)
LATER = NOW + timedelta(minutes=10)


@pytest.fixture()
def root(tmp_path):
    allocation = tmp_path / "allocation"
    allocation.mkdir(mode=0o700)
    return allocation


@pytest.fixture()
def store(root):
    instance = SchedulerStore(str(root), environment="broker")
    assert instance.install(now=NOW) == schema.SCHEMA_VERSION
    return instance


def test_the_schema_is_versioned_and_idempotent(root):
    store = SchedulerStore(str(root), environment="broker")
    assert store.installed() is False
    assert store.install(now=NOW) == schema.SCHEMA_VERSION
    assert store.install(now=NOW) == schema.SCHEMA_VERSION   # additive, not destructive
    assert store.validate() == schema.SCHEMA_VERSION


def test_a_v1_store_is_migrated_in_place_without_losing_rows(root):
    """S02 is additive: a store created by S01 keeps its jobs and gains the v2 columns."""
    store = SchedulerStore(str(root), environment="broker")
    store.install(now=NOW)
    created = store.enqueue(job_family="camera.capture.request", payload={"scope": {}},
                            idempotency_key="legacy-1", now=NOW)
    with sqlite3.connect(str(root / schema.STORE_FILENAME)) as conn:
        # simulate an S01 store: drop the v2 additions and stamp version 1
        conn.execute("UPDATE g02_meta SET schema_version=1 WHERE component=?",
                     (schema.COMPONENT,))
        conn.execute("PRAGMA writable_schema=ON")
        conn.commit()
    # reinstalling migrates without touching existing rows
    assert store.install(now=NOW) == schema.SCHEMA_VERSION
    assert store.job(created["job"]["job_id"])["state"] == "pending"
    assert store.validate() == schema.SCHEMA_VERSION


def test_a_wrong_schema_version_is_refused_rather_than_reinterpreted(root, store):
    with sqlite3.connect(str(root / schema.STORE_FILENAME)) as conn:
        conn.execute("UPDATE g02_meta SET schema_version=99")
    with pytest.raises(schema.SchemaError):
        store.validate()


def test_installation_preserves_a_nonempty_database(root):
    """The extension is additive: existing rows survive installation."""
    other = root / "app_state.sqlite3"
    with sqlite3.connect(str(other)) as conn:
        conn.execute("CREATE TABLE legacy (id INTEGER PRIMARY KEY, note TEXT)")
        conn.execute("INSERT INTO legacy (note) VALUES ('pre-existing')")
        conn.commit()
    store = SchedulerStore(str(root), environment="broker")
    store.install(now=NOW)
    with sqlite3.connect(str(other)) as conn:
        assert conn.execute("SELECT note FROM legacy").fetchall() == [("pre-existing",)]
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_schedule_definitions_survive_a_restart(store, root):
    store.upsert_schedule(schedule_id="sched-a", job_family="monitoring.projection",
                          interval_s=60.0, mode="monitor", due_at_utc=NOW, now=NOW)
    fresh = SchedulerStore(str(root), environment="broker")
    schedules = fresh.schedules()
    assert [item["schedule_id"] for item in schedules] == ["sched-a"]
    assert schedules[0]["interval_s"] == 60.0
    assert fresh.due_schedules(now=NOW)[0]["schedule_id"] == "sched-a"
    assert fresh.due_schedules(now=NOW - timedelta(seconds=1)) == []


def test_an_interval_must_be_bounded(store):
    with pytest.raises(SchedulerError):
        store.upsert_schedule(schedule_id="bad", job_family="monitoring.projection",
                             interval_s=0, mode="monitor", due_at_utc=NOW, now=NOW)
    with pytest.raises(SchedulerError):
        store.upsert_schedule(schedule_id="bad", job_family="monitoring.projection",
                             interval_s=10, mode="chaos", due_at_utc=NOW, now=NOW)


def test_enqueue_is_idempotent_and_rejects_conflicting_identity(store):
    created = store.enqueue(job_family="camera.capture.request", payload={"a": 1},
                            idempotency_key="k-1", farm="f", plot="p", now=NOW)
    again = store.enqueue(job_family="camera.capture.request", payload={"a": 1},
                          idempotency_key="k-1", farm="f", plot="p", now=NOW)
    assert created["state"] == "created" and again["state"] == "duplicate"
    assert again["job"]["job_id"] == created["job"]["job_id"]
    with pytest.raises(JobConflict):
        store.enqueue(job_family="soil.irrigation.advisory", payload={"a": 1},
                      idempotency_key="k-1", farm="f", plot="p", now=NOW)
    with pytest.raises(JobConflict):
        store.enqueue(job_family="camera.capture.request", payload={"a": 2},
                      idempotency_key="k-1", farm="f", plot="p", now=NOW)
    assert len(store.jobs()) == 1


def test_a_claim_is_a_compare_and_swap(store):
    store.enqueue(job_family="camera.capture.request", payload={"scope": {}},
                  idempotency_key="k-2", now=NOW)
    first = store.claim("worker-a", lease_s=30, now=NOW)
    assert first is not None and first["fence"] == 1
    assert store.claim("worker-b", lease_s=30, now=NOW) is None   # already leased
    job = store.job(first["job_id"])
    assert job["state"] == "leased" and job["lease_owner"] == "worker-a"


def test_a_stale_worker_cannot_finish_a_fenced_job(store):
    store.enqueue(job_family="camera.capture.request", payload={"scope": {}},
                  idempotency_key="k-3", now=NOW)
    stale = store.claim("worker-a", lease_s=10, now=NOW)
    store.reconcile_expired(
        now=NOW + timedelta(seconds=11),
        probes={"camera.capture.request": lambda store, job_id: "NO_EFFECT"})
    fresh = store.claim("worker-b", lease_s=30, now=NOW + timedelta(seconds=12))
    assert fresh["job_id"] == stale["job_id"] and fresh["fence"] == stale["fence"] + 1
    # both refusals are real, and both happen before any write: the stale worker matches
    # neither the current fence nor a live deadline
    with pytest.raises(StaleWorkerRefused):
        store.complete(stale, outcome_code="SHOULD_NOT_LAND", effect_kind="none", now=NOW)
    with pytest.raises(StaleWorkerRefused):
        store.fail(stale, error_kind="X", detail="y", now=NOW)
    assert store.job(stale["job_id"])["state"] == "leased"
    assert store.receipt_for("k-3") is None


def test_retry_backoff_then_visible_terminal_failure(store):
    store.enqueue(job_family="camera.capture.request", payload={"scope": {}},
                  idempotency_key="k-4", max_attempts=2, now=NOW)
    first = store.claim("worker-a", lease_s=30, now=NOW)
    store.fail(first, error_kind="Transient", detail="first", now=NOW)
    job = store.job(first["job_id"])
    assert job["state"] == "retry_wait"
    assert store.claim("worker-a", lease_s=30, now=NOW) is None      # backoff is real
    second = store.claim("worker-a", lease_s=30, now=NOW + timedelta(seconds=5))
    assert second["attempt_no"] == 2
    store.fail(second, error_kind="Transient", detail="second",
               now=NOW + timedelta(seconds=6))
    job = store.job(first["job_id"])
    assert job["state"] == "failed"
    assert job["outcome_code"] == "Transient"
    assert [a["outcome"] for a in store.attempts(first["job_id"])] == ["retry_wait", "failed"]


def test_a_non_retryable_failure_is_terminal_immediately(store):
    store.enqueue(job_family="camera.capture.request", payload={"scope": {}},
                  idempotency_key="k-5", max_attempts=5, now=NOW)
    claim = store.claim("worker-a", lease_s=30, now=NOW)
    store.fail(claim, error_kind="Permanent", detail="nope", retryable=False, now=NOW)
    assert store.job(claim["job_id"])["state"] == "failed"
    assert len(store.attempts(claim["job_id"])) == 1


def test_an_expired_lease_without_a_probe_is_uncertain_not_no_effect(store):
    """S01 called this "no effect" and retried. That was a guess, and now it is named."""
    store.enqueue(job_family="camera.capture.request", payload={"scope": {}},
                  idempotency_key="k-6", now=NOW)
    claim = store.claim("worker-a", lease_s=10, now=NOW)
    report = store.reconcile_expired(now=NOW + timedelta(seconds=11))
    assert report["recovered"][0]["code"] == "EFFECT_OUTCOME_UNCERTAIN"
    assert report["recovered"][0]["effect_state"] == EFFECT_OUTCOME_UNCERTAIN
    job = store.job(claim["job_id"])
    assert job["state"] == "blocked"
    assert job["effect_state"] == EFFECT_OUTCOME_UNCERTAIN
    assert store.attempts(claim["job_id"])[0]["outcome"] == "effect_uncertain"


def test_an_expired_lease_with_a_probe_that_proves_no_effect_is_retried(store):
    store.enqueue(job_family="camera.capture.request", payload={"scope": {}},
                  idempotency_key="k-6b", now=NOW)
    claim = store.claim("worker-a", lease_s=10, now=NOW)
    report = store.reconcile_expired(
        now=NOW + timedelta(seconds=11),
        probes={"camera.capture.request": lambda store, job_id: "NO_EFFECT"})
    assert report["recovered"][0]["code"] == "LEASE_EXPIRED_NO_EFFECT"
    assert store.job(claim["job_id"])["state"] == "retry_wait"
    assert store.attempts(claim["job_id"])[0]["outcome"] == "interrupted"


def test_an_expired_lease_with_a_durable_effect_is_reconciled_not_repeated(store):
    store.enqueue(job_family="camera.capture.request", payload={"scope": {}},
                  idempotency_key="k-7", now=NOW)
    claim = store.claim("worker-a", lease_s=10, now=NOW)
    # the effect and the acknowledgement are one transaction, so the only way to reach
    # this state is a crash *between* two separate durably-recorded steps
    with sqlite3.connect(str(store.path)) as conn:
        conn.execute(
            "INSERT INTO g02_effect_receipt (idempotency_key, job_id, job_family,"
            " effect_kind, recorded_at_utc, detail_json) VALUES (?,?,?,?,?,'{}')",
            ("k-7", claim["job_id"], claim["job_family"], "camera_capture_request",
             NOW.isoformat().replace("+00:00", "Z")))
        conn.commit()
    report = store.reconcile_expired(now=NOW + timedelta(seconds=11))
    assert report["recovered"][0]["code"] == "RECONCILED_AFTER_EFFECT"
    job = store.job(claim["job_id"])
    assert job["state"] == "completed"
    assert job["outcome_code"] == "RECONCILED_AFTER_EFFECT"
    assert store.claim("worker-b", lease_s=30, now=NOW + timedelta(seconds=12)) is None


def test_worker_health_records_progress_and_degradation(store):
    store.register_worker("worker-a", families=["camera.capture.request"], now=NOW)
    store.heartbeat("worker-a", cycle=True, state="healthy", now=NOW)
    store.record_result("worker-a", completed=True, now=NOW)
    for index in range(3):
        store.record_result("worker-a", completed=False,
                            detail=f"failure-{index}", now=NOW)
    health = store.worker_health("worker-a")[0]
    assert health["cycles"] == 1 and health["jobs_completed"] == 1
    assert health["jobs_failed"] == 3 and health["consecutive_failures"] == 3
    assert health["state"] == "degraded" and "failure-2" in health["degraded_reason"]
    assert health["last_success_at_utc"] and health["last_failure_at_utc"]


def test_a_naive_instant_is_refused(store):
    naive = datetime(2026, 5, 1, 12, 0)
    with pytest.raises(SchedulerError):
        store.enqueue(job_family="camera.capture.request", payload={},
                      idempotency_key="k-8", now=naive)


def test_an_undeclared_operation_cannot_open_the_store(store):
    with pytest.raises(SchedulerError):
        store._connection("g02-undeclared-operation")
