"""GC-G02 CP03 — causal concurrency, fencing and restart controls.

No control here sleeps to create an interleaving. Races are made with barriers, and
"the worker died" is a real killed process, not a flag.
"""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import textwrap
import threading
from datetime import datetime, timedelta, timezone

import pytest

from tests.g02 import _support

from services.g02.runtime import Worker, WorkerConfig
from services.g02.store import SchedulerStore, StaleWorkerRefused

NOW = datetime(2026, 5, 1, 12, 0, tzinfo=timezone.utc)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture()
def store(tmp_path):
    allocation = tmp_path / "allocation"
    allocation.mkdir(mode=0o700)
    instance = SchedulerStore(str(allocation), environment="broker")
    instance.install(now=NOW)
    instance.root = str(allocation)
    instance.auth = _support.provision_authority(instance.root)
    instance.grant = instance.auth["grant"]
    return instance


def test_two_workers_racing_for_one_job_never_both_win(store):
    store.enqueue(job_family="camera.capture.request", payload={"scope": {}},
                  idempotency_key="race-1", **store.grant, now=NOW)
    barrier = threading.Barrier(2)
    results: dict[str, dict | None] = {}

    def race(worker_id):
        barrier.wait(10)
        results[worker_id] = store.claim(worker_id, lease_s=30, now=NOW)

    threads = [threading.Thread(target=race, args=(name,))
               for name in ("worker-a", "worker-b")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
    claimed = [value for value in results.values() if value is not None]
    assert len(claimed) == 1, results
    assert store.job(claimed[0]["job_id"])["lease_owner"] in ("worker-a", "worker-b")


def test_concurrent_distinct_scopes_are_all_claimed_once(store):
    for index in range(6):
        store.enqueue(job_family="camera.capture.request",
                      payload={"scope": {"plot": f"p{index}"}},
                      idempotency_key=f"scope-{index}", farm="f1", plot=f"p{index}",
                      now=NOW)
    barrier = threading.Barrier(3)
    claimed: list[str] = []
    lock = threading.Lock()

    def work(worker_id):
        barrier.wait(10)
        while True:
            claim = store.claim(worker_id, lease_s=30, now=NOW)
            if claim is None:
                return
            with lock:
                claimed.append(claim["job_id"])

    threads = [threading.Thread(target=work, args=(f"worker-{i}",)) for i in range(3)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert len(claimed) == 6 and len(set(claimed)) == 6


def test_family_filters_keep_job_families_independent(store):
    store.enqueue(job_family="camera.capture.request", payload={"scope": {}},
                  idempotency_key="fam-cam", **store.grant, now=NOW)
    store.enqueue(job_family="soil.irrigation.advisory", payload={},
                  idempotency_key="fam-irr", **store.grant, now=NOW)
    claim = store.claim("worker-irrigation", families=("soil.irrigation.advisory",),
                        lease_s=30, now=NOW)
    assert claim["job_family"] == "soil.irrigation.advisory"
    assert store.claim("worker-irrigation", families=("soil.irrigation.advisory",),
                       lease_s=30, now=NOW) is None
    assert store.job([job for job in store.jobs()
                      if job["idempotency_key"] == "fam-cam"][0]["job_id"])["state"] == "pending"


WORKER_SCRIPT = textwrap.dedent(
    """
    import json, sys, time
    from datetime import datetime, timezone
    from services.g02.store import SchedulerStore
    root, worker_id, lease = sys.argv[1], sys.argv[2], float(sys.argv[3])
    store = SchedulerStore(root, environment="broker")
    claim = store.claim(worker_id, lease_s=lease,
                        now=datetime.now(timezone.utc))
    print(json.dumps({"claimed": bool(claim), "job_id": claim["job_id"] if claim else None}),
          flush=True)
    # hold the lease and do nothing: this process is about to be killed
    time.sleep(120)
    """
)


def test_a_worker_killed_after_claim_is_recovered_not_lost(store):
    store.enqueue(job_family="camera.capture.request", payload={"scope": {}},
                  idempotency_key="kill-1", **store.grant, now=NOW)
    process = subprocess.Popen([sys.executable, "-c", WORKER_SCRIPT, store.root,
                                "worker-killed", "1"], cwd=ROOT,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                               env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
                                    "PYTHONPATH": os.pathsep.join(
                                        [ROOT, os.environ.get("PYTHONPATH", "")])})
    try:
        line = process.stdout.readline()
        assert '"claimed": true' in line, (line, process.stderr.read()[:2000])
    finally:
        process.kill()
        process.wait(20)
    job = store.jobs()[0]
    assert job["state"] == "leased" and job["lease_owner"] == "worker-killed"

    # The killed worker used the real clock, so recovery is evaluated against the real
    # clock too: a test-owned instant must not be used to fabricate an expiry.
    after_death = datetime.now(timezone.utc) + timedelta(seconds=5)
    # The killed worker produced no camera request, and the declared camera probe is what
    # proves that; without a probe the same lease would have to stay UNCERTAIN.
    from services.g02.handlers import EFFECT_PROBES
    report = store.reconcile_expired(now=after_death,
                                     probes={k: v for k, v in EFFECT_PROBES.items()})
    assert report["recovered"][0]["code"] == "LEASE_EXPIRED_NO_EFFECT"
    assert store.job(job["job_id"])["state"] == "retry_wait"

    worker = Worker(WorkerConfig(root=store.root, environment="broker",
                                 worker_id="worker-recovery"),
                    store=store, clock=lambda: after_death + timedelta(seconds=5))
    summary = worker.run_once()
    assert summary["claimed"] == 1
    assert store.job(job["job_id"])["state"] == "blocked"      # camera consumer absent
    assert store.job(job["job_id"])["attempt_count"] == 2


def test_a_worker_killed_after_the_real_effect_is_reconciled_not_rerun(store):
    """The mirror control: the domain effect exists, so the occurrence is never re-executed."""
    store.enqueue(job_family="camera.capture.request", payload={"scope": {}},
                  idempotency_key="kill-2", **store.grant, now=NOW)
    claim = store.claim("worker-effect", lease_s=10, now=NOW)
    store.record_camera_request(job_id=claim["job_id"], claim=claim,
                                capture_identity="capture:kill-2",
                                inference_identity="inference:kill-2",
                                state="pending_consumer", consumer_state="UNAVAILABLE",
                                now=NOW)
    from services.g02.handlers import EFFECT_PROBES
    report = store.reconcile_expired(now=NOW + timedelta(seconds=11),
                                     probes=dict(EFFECT_PROBES))
    assert report["recovered"][0]["code"] == "RECONCILED_AFTER_EFFECT"
    assert report["recovered"][0]["effect_state"] == "EFFECT_COMMITTED"
    job = store.job(claim["job_id"])
    assert job["state"] == "completed" and job["effect_state"] == "EFFECT_COMMITTED"
    assert store.claim("worker-other", lease_s=30, now=NOW + timedelta(seconds=12)) is None
    assert store.attempts(claim["job_id"])[0]["outcome"] == "reconciled_after_effect"
    # and reconciliation is repeatable without inventing a second effect
    again = store.reconcile_expired(now=NOW + timedelta(seconds=60), probes=dict(EFFECT_PROBES))
    assert again["count"] == 0
    assert len([c for c in store.jobs()]) == 1


def test_an_effect_recorded_before_the_acknowledgement_is_never_duplicated(store):
    """Exactly-once *acknowledgement* is atomic; the effect itself is idempotent.

    A dispatcher that records the effect and then "dies" leaves a completed job with
    exactly one receipt, and reconciliation finds nothing to redo.
    """
    store.enqueue(job_family="camera.capture.request", payload={"scope": {}},
                  idempotency_key="ack-1", **store.grant, now=NOW)

    def completes_then_crashes(claim):
        store.complete(claim, outcome_code="EFFECT_DURABLE", effect_kind="test_effect",
                       now=NOW)
        raise RuntimeError("worker died after the effect")

    worker = Worker(WorkerConfig(root=store.root, environment="broker",
                                 worker_id="worker-ack"),
                    store=store, clock=lambda: NOW, dispatcher=completes_then_crashes)
    with pytest.raises(RuntimeError):
        worker.run_once()
    job = store.jobs()[0]
    assert job["state"] == "completed"
    assert store.receipt_for("ack-1")["effect_kind"] == "test_effect"
    store.reconcile_expired(now=NOW + timedelta(hours=1))
    assert store.job(job["job_id"])["state"] == "completed"
    assert store.claim("worker-other", lease_s=30,
                       now=NOW + timedelta(hours=1)) is None


def test_a_fenced_worker_cannot_renew_or_complete(store):
    store.enqueue(job_family="camera.capture.request", payload={"scope": {}},
                  idempotency_key="fence-1", **store.grant, now=NOW)
    stale = store.claim("worker-a", lease_s=1, now=NOW)
    store.reconcile_expired(now=NOW + timedelta(seconds=2))
    store.claim("worker-b", lease_s=30, now=NOW + timedelta(seconds=3))
    with pytest.raises(StaleWorkerRefused):
        store.renew(stale, lease_s=30, now=NOW + timedelta(seconds=4))
    with pytest.raises(StaleWorkerRefused):
        store.complete(stale, outcome_code="NOPE", effect_kind="none",
                       now=NOW + timedelta(seconds=4))


def test_restart_across_a_scheduled_boundary_keeps_the_definition(store):
    store.upsert_schedule(schedule_id="sched-monitor", job_family="monitoring.projection",
                          interval_s=60.0, mode="monitor", due_at_utc=NOW, now=NOW)
    due = store.due_schedules(now=NOW)
    assert [item["schedule_id"] for item in due] == ["sched-monitor"]
    store.advance_schedule("sched-monitor", next_due=NOW + timedelta(seconds=60), now=NOW)
    fresh = SchedulerStore(str(store.root), environment="broker")
    assert fresh.due_schedules(now=NOW + timedelta(seconds=30)) == []
    assert [item["schedule_id"] for item in
            fresh.due_schedules(now=NOW + timedelta(seconds=60))] == ["sched-monitor"]
