"""GC-G02 S03 / CP02 — ordering and fencing through the protected effect.

Central's S02 findings, each with the control that would fail if it regressed:

* ``monitoring_projection()`` revalidated authority before the owner-thread queue, not at
  the queued projection's boundary -> ``test_revocation_while_the_request_waits...``;
* the effect gate took a fresh read but no writer exclusion across the protected commit ->
  ``test_the_boundary_excludes_a_concurrent_completion...``;
* ``record_camera_request()`` accepted a job identity without a claim ->
  ``test_a_capture_request_cannot_be_created_outside_its_claim``;
* a stale worker resumed after a replacement claim ->
  ``test_a_replaced_worker_cannot_write_after_its_fence...``;
* long-running work keeping its lease ->
  ``test_long_running_work_renews_its_lease...``;
* lease expiry while work is queued ->
  ``test_an_expired_lease_cannot_be_used_to_write_the_effect``.

The boundary is the *same* implementation the operational gateway installs on the F02
executor (``services.g02.effects.EffectBoundary`` / ``ProjectionGuard``), driven here
against the real durable store and the real accepted G01 authority.
"""
from __future__ import annotations

import os
import threading
import time
from datetime import datetime, timedelta, timezone

import pytest

from services.g02 import handlers
from services.g02.effects import EffectBoundary, EffectOrderingRefused, ProjectionGuard
from services.g02.runtime import Worker, WorkerConfig
from services.g02.store import (LeaseExpiredRefused, SchedulerStore, StaleWorkerRefused)
from tests.g02 import _support

def _now():
    """A fresh instant: the module-level constant goes stale while tests are collected."""
    return datetime.now(timezone.utc)


@pytest.fixture()
def world(tmp_path):
    allocation = tmp_path / "allocation"
    allocation.mkdir(mode=0o700)
    store = SchedulerStore(str(allocation), environment="broker")
    store.install(now=_now())
    auth = _support.provision_authority(str(allocation))
    store.grant = auth["grant"]
    store.auth = auth
    return {"store": store, "allocation": str(allocation), "auth": auth}


def _claim_monitoring(world, *, lease_s=30.0, key="mon-effect", now=None):
    store = world["store"]
    moment = now or _now()
    enqueued = store.enqueue(job_family="monitoring.projection", payload={},
                             idempotency_key=key, **world["store"].grant,
                             farm="farm-a", plot="plot-1", now=moment)
    claim = store.claim("effect-worker", lease_s=lease_s, now=moment)
    assert claim is not None and claim["job_id"] == enqueued["job"]["job_id"]
    cycle = handlers.projection_cycle_id({**claim, "attempt_no": claim["attempt_no"]})
    return claim, cycle


class _Request:
    """The sealed fields the F02 executor passes to the boundary."""

    def __init__(self, cycle, environment="broker"):
        self.cycle_id = cycle
        self.environment = environment
        self.policy_id = None


def _request(cycle, environment="broker"):
    return _Request(cycle, environment)


def _guard(world):
    return ProjectionGuard(world["store"], environment="broker",
                           authority=_support.operational_authority(world["allocation"]))


# --------------------------------------------------------------------------- #
# authority: decided at the boundary, not when the request was made
# --------------------------------------------------------------------------- #
def test_revocation_while_the_request_waits_is_refused_at_the_boundary(world):
    claim, cycle = _claim_monitoring(world)

    # the request is made, and is valid at the moment it is made...
    assert _guard(world).open(_request(cycle)).describe()["authorization"] == "ALLOWED"

    # ...then the session is revoked while the occurrence is still leased and queued
    world["auth"]["authority"].revoke_session(world["auth"]["actor"], world["auth"]["session"])

    with pytest.raises(EffectOrderingRefused) as refused:
        _guard(world).open(_request(cycle))
    assert str(refused.value).startswith("REVOKED_BEFORE_EXECUTION")
    # nothing was written and the occurrence is still exactly where the scheduler left it
    job = world["store"].job(claim["job_id"])
    assert job["state"] == "leased" and job["effect_state"] in (None, "NO_EFFECT")
    assert world["store"].receipt_for("mon-effect") is None


def test_an_expired_lease_cannot_be_used_to_write_the_effect(world):
    store = world["store"]
    moment = _now()
    claim, cycle = _claim_monitoring(world, lease_s=1.0, now=moment)
    later = moment + timedelta(seconds=5)
    guard = ProjectionGuard(store, environment="broker",
                            authority=_support.operational_authority(world["allocation"]),
                            clock=lambda: later)
    with pytest.raises(StaleWorkerRefused) as refused:
        guard.open(_request(cycle))
    assert "expired" in str(refused.value)
    assert store.receipt_for("mon-effect") is None


# --------------------------------------------------------------------------- #
# exclusion: a reclaim cannot be ordered between the last read and the effect
# --------------------------------------------------------------------------- #
def test_the_boundary_excludes_a_concurrent_completion_while_it_is_open(world):
    store = world["store"]
    claim, cycle = _claim_monitoring(world)
    boundary = _guard(world).open(_request(cycle))
    observed: dict = {}

    def try_complete():
        started = time.monotonic()
        try:
            store.complete(claim, outcome_code="SHOULD_NOT_INTERLEAVE",
                           effect_kind="f02c_projection",
                           now=_now() + timedelta(seconds=1))
            observed["result"] = "completed"
        except Exception as exc:                              # noqa: BLE001 - the point
            observed["result"] = f"{type(exc).__name__}: {exc}"
        observed["finished_at"] = time.monotonic()
        observed["elapsed_s"] = observed["finished_at"] - started

    worker = threading.Thread(target=try_complete, name="competing-completion")
    worker.start()
    time.sleep(1.5)
    # the competing writer is still waiting: the boundary owns the store's write lock
    assert worker.is_alive(), observed
    assert store.job(claim["job_id"])["state"] == "leased"
    boundary.close()
    closed_at = time.monotonic()
    worker.join(timeout=10)
    assert not worker.is_alive()
    # whatever the competitor did, it did it only after the boundary closed: no completion
    # was ordered between the boundary's last read and its protected commit
    assert observed["finished_at"] >= closed_at, observed
    assert observed["elapsed_s"] >= 1.5, observed


def test_a_replaced_worker_cannot_write_after_its_fence_is_bumped(world):
    store = world["store"]
    moment = _now()
    claim, cycle = _claim_monitoring(world, lease_s=1.0, now=moment)
    later = moment + timedelta(seconds=5)
    # expiry is resolved by evidence, never by a blind re-claim
    store.reconcile_expired(now=later, probes=dict(handlers.EFFECT_PROBES))
    replacement = store.claim("effect-worker-2", lease_s=30, now=later)
    assert replacement is not None and replacement["fence"] != claim["fence"]
    with pytest.raises((StaleWorkerRefused, LeaseExpiredRefused)):
        store.complete(claim, outcome_code="STALE_EFFECT", effect_kind="f02c_projection",
                       now=later + timedelta(seconds=1))
    # the stale worker's boundary cannot be opened either: the durable claim is the authority
    guard = ProjectionGuard(store, environment="broker",
                            authority=_support.operational_authority(world["allocation"]),
                            clock=lambda: later + timedelta(seconds=1))
    with pytest.raises((EffectOrderingRefused, StaleWorkerRefused)) as refused:
        guard.open(_request(cycle))
    assert "replacement claim owns it" in str(refused.value)
    assert store.receipt_for("mon-effect") is None


# --------------------------------------------------------------------------- #
# the camera request is created under a claim, or not at all
# --------------------------------------------------------------------------- #
def test_a_capture_request_cannot_be_created_outside_its_claim(world):
    store = world["store"]
    moment = _now()
    enqueued = store.enqueue(job_family="camera.capture.request", payload={"scope": {}},
                             idempotency_key="cam-effect", **store.grant,
                             farm="farm-a", plot="plot-1", now=moment)
    job_id = enqueued["job"]["job_id"]
    with pytest.raises(StaleWorkerRefused):
        store.record_camera_request(job_id=job_id, capture_identity="capture:x",
                                    inference_identity=None, state="pending_consumer",
                                    consumer_state="UNAVAILABLE", now=moment)
    assert store.camera_requests() == []

    claim = store.claim("effect-worker", lease_s=1, now=moment)
    with pytest.raises((StaleWorkerRefused, LeaseExpiredRefused)):
        store.record_camera_request(job_id=job_id, claim=claim,
                                    capture_identity="capture:x",
                                    inference_identity=None, state="pending_consumer",
                                    consumer_state="UNAVAILABLE",
                                    now=moment + timedelta(seconds=5))
    assert store.camera_requests() == []

    store.reconcile_expired(now=moment + timedelta(seconds=5),
                            probes=dict(handlers.EFFECT_PROBES))
    fresh = store.claim("effect-worker-2", lease_s=30, now=moment + timedelta(seconds=5))
    record = store.record_camera_request(job_id=fresh["job_id"], claim=fresh,
                                         capture_identity="capture:x",
                                         inference_identity="inference:x",
                                         state="pending_consumer",
                                         consumer_state="UNAVAILABLE",
                                         now=moment + timedelta(seconds=6))
    assert record["consumer_state"] == "UNAVAILABLE"
    assert len(store.camera_requests()) == 1


# --------------------------------------------------------------------------- #
# long-running work keeps its lease, and expiry is still expiry
# --------------------------------------------------------------------------- #
def test_long_running_work_renews_its_lease_and_is_never_reclaimed(world):
    store = world["store"]
    store.enqueue(job_family="soil.irrigation.advisory",
                  payload={"crop": "tomato", "stage": "fruiting", "medium": "soil",
                           "method": "drip",
                           "dose": {"target_mm": 4.0}, "state": {}},
                  idempotency_key="long-1", **store.grant, farm="farm-a", plot="plot-1",
                  now=_now())

    slow = handlers.HANDLERS["soil.irrigation.advisory"]

    def slow_handler(job, context):
        time.sleep(1.6)                       # longer than the 0.5 s lease, by 3x
        return slow(job, context)

    handlers.HANDLERS["soil.irrigation.advisory"] = slow_handler
    try:
        worker = Worker(WorkerConfig(root=store.root, environment="broker",
                                     worker_id="long-worker", lease_s=0.5),
                        store=store, authority=_support.operational_authority(store.root),
                        sensor_reader=_support.sensor_reader())
        summary = worker.run_once()
    finally:
        handlers.HANDLERS["soil.irrigation.advisory"] = slow

    assert summary["completed"] == 1, summary
    renewal = worker.last_renewal
    assert renewal and renewal["failures"] == [], renewal
    assert len(renewal["renewals"]) >= 2, renewal
    job = store.jobs()[0]
    assert job["state"] == "completed" and job["attempt_count"] == 1
    assert store.receipt_for("long-1") is not None


# --------------------------------------------------------------------------- #
# a real process death after the domain commit, and the reconciliation that follows
# --------------------------------------------------------------------------- #
_CRASH_CHILD = "tests/g02/_s03_crash_child.py"


def _install_projection(root):
    from iot.f02_managed_database import ManagedSimulation

    with ManagedSimulation(root, environment="broker") as lease:
        lease.install_f02c_extension()


@pytest.fixture()
def crash_world(tmp_path):
    """A real F02-C sandbox plus a scheduler allocation that composes its authority."""
    import tests.f04_lifecycle_support as L

    f02_root = L.provision(tmp_path, name="f02")
    L.open_session(f02_root)
    _install_projection(f02_root)

    allocation = tmp_path / "allocation"
    allocation.mkdir(mode=0o700)
    store = SchedulerStore(str(allocation), environment="broker", effect_root=f02_root)
    store.install(now=_now())
    auth = _support.provision_authority(str(allocation))
    job = store.enqueue(job_family="monitoring.projection", payload={},
                        idempotency_key="crash-effect", **auth["grant"],
                        farm="farm-a", plot="plot-1", now=_now())
    return {"store": store, "allocation": str(allocation), "f02_root": str(f02_root),
            "job_id": job["job"]["job_id"], "auth": auth}


def _run_child(crash_world):
    import subprocess
    import sys

    completed = subprocess.run(
        [sys.executable, "-B", _CRASH_CHILD, crash_world["allocation"],
         crash_world["f02_root"], crash_world["job_id"]],
        capture_output=True, text=True, timeout=180,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": os.getcwd() +
             os.pathsep + os.path.join(os.getcwd(), "tests")})
    return completed


def _cycle_rows(f02_root, cycle_id):
    import sqlite3

    from iot.f02_database import DB_NAME

    with sqlite3.connect(os.path.join(f02_root, DB_NAME)) as conn:
        return conn.execute("SELECT outcome FROM f02c_evaluation_cycle WHERE cycle_id=?",
                            (cycle_id,)).fetchall()


def test_a_process_killed_after_the_domain_commit_is_reconciled_from_evidence(crash_world):
    store = crash_world["store"]
    result = _run_child(crash_world)
    assert result.returncode == 9, (result.returncode, result.stdout[-2000:],
                                    result.stderr[-2000:])

    # the domain effect is durable and the acknowledgement is not
    attempt = store.attempts(crash_world["job_id"])[-1]
    cycle = handlers.projection_cycle_id({"job_id": crash_world["job_id"],
                                          "attempt_no": attempt["attempt_no"]})
    rows = _cycle_rows(crash_world["f02_root"], cycle)
    assert len(rows) == 1 and rows[0][0], rows
    job = store.job(crash_world["job_id"])
    assert job["state"] == "leased", job["state"]
    assert store.receipt_for("crash-effect") is None
    assert attempt["outcome"] in ("claimed", "executing"), attempt   # never acknowledged

    later = datetime.now(timezone.utc) + timedelta(seconds=5)
    report = store.reconcile_expired(now=later, probes=dict(handlers.EFFECT_PROBES))
    assert report["recovered"][0]["code"] == "RECONCILED_AFTER_EFFECT", report
    assert report["recovered"][0]["effect_state"] == "EFFECT_COMMITTED"

    job = store.job(crash_world["job_id"])
    assert job["state"] == "completed" and job["effect_state"] == "EFFECT_COMMITTED"
    assert store.attempts(crash_world["job_id"])[-1]["outcome"] == "reconciled_after_effect"
    # reconciliation records what it *proved*; it does not invent the acknowledgement the
    # dead process never wrote, and no receipt is fabricated on its behalf
    assert store.receipt_for("crash-effect") is None

    # exactly one durable projection: reconciliation proved the effect instead of re-running it
    assert len(_cycle_rows(crash_world["f02_root"], cycle)) == 1
    worker = Worker(WorkerConfig(root=store.root, environment="broker",
                                 worker_id="after-crash"), store=store,
                    authority=_support.operational_authority(crash_world["allocation"]))
    assert worker.run_once()["claimed"] == 0
    assert len(_cycle_rows(crash_world["f02_root"], cycle)) == 1


def test_reconciliation_cannot_probe_a_missing_effect_while_a_boundary_is_open(world):
    """Central's third hole: the probe must not race a stale op that can still commit."""
    store = world["store"]
    claim, cycle = _claim_monitoring(world, lease_s=5.0, key="race-effect")
    boundary = _guard(world).open(_request(cycle))
    observed: dict = {}

    def probe():
        try:
            observed["report"] = store.reconcile_expired(
                now=_now() + timedelta(seconds=30), probes=dict(handlers.EFFECT_PROBES))
        except Exception as exc:                              # noqa: BLE001 - the point
            observed["error"] = f"{type(exc).__name__}: {exc}"

    thread = threading.Thread(target=probe, name="racing-reconciler")
    thread.start()
    time.sleep(1.0)
    # the probe cannot decide "no effect" while the protected commit may still land
    assert thread.is_alive(), observed
    assert store.job(claim["job_id"])["state"] == "leased"
    boundary.close()
    thread.join(timeout=15)
    assert not thread.is_alive()
    # after the window closed, the outcome is decided on durable evidence, not assumed
    if "report" in observed:
        report = observed["report"]
        assert report["count"] in (0, 1)
        job = store.job(claim["job_id"])
        assert not (job["state"] == "completed" and job["effect_state"] == "EFFECT_COMMITTED"
                    and store.receipt_for("race-effect") is None)
    else:
        assert "locked" in observed.get("error", "")
