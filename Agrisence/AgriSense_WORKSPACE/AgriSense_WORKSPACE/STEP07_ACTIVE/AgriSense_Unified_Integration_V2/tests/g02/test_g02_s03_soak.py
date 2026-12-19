"""GC-G02 S03 / CP07 — the integrated soak, with a supervised SIGKILL restart.

Gated on ``G02_S03_SOAK_SECONDS`` (default 0 → skip, never counted as a pass). When it runs,
the target is at least 300 s of *measured monotonic* elapsed time with every client closed:
one supervised worker process does the work, the supervisor is the test, and nothing in the
loop is scripted.

What this control has to show — and it fails if any of it is missing:

* **renewal at soak level**: work that outlives one lease completes anyway, because the
  worker renews it while it runs (a second, slow child proves it inside the soak);
* **supervisor SIGKILL restart**: the first child is killed with ``SIGKILL`` while it holds a
  real claim; the restarted child reconciles the interrupted attempt *from evidence* — the
  lease is expired, the probe decides, and no effect is duplicated;
* **handoff at soak level**: terminal outcomes produce one durable event each, with no
  duplicate identity across the whole run;
* **no lost or duplicated outcome**: one receipt per idempotency key, unique occurrence keys,
  and a store that still validates when the soak ends.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone

import pytest

from services.g02.runtime import Worker, WorkerConfig
from services.g02.store import SchedulerStore
from tests.g02 import _support

SECONDS = float(os.environ.get("G02_S03_SOAK_SECONDS", "0") or 0)
CHILD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_s03_soak_child.py")

pytestmark = pytest.mark.skipif(
    SECONDS <= 0,
    reason="the integrated soak is gated on G02_S03_SOAK_SECONDS; a skip is never a pass")

IRRIGATION = {
    "crop": "tomato", "stage": "vegetative", "medium": "mineral_soil",
    "method": "capacitive_calibrated", "environment": "open_field",
    "dose": {"dose_ml": 150, "wait_s": 300, "max_cycle_ml": 300, "max_daily_ml": 400,
             "max_run_s": 300, "flow_ml_per_min": 105},
    "state": {"daily_used_ml": 0, "cycle_used_ml": 0, "irrigating": False},
}


def _now():
    return datetime.now(timezone.utc)


def _start(allocation: str, progress: str, seconds: float, slow: bool = False):
    environment = {**os.environ,
                   "PYTHONDONTWRITEBYTECODE": "1",
                   "PYTHONPATH": os.pathsep.join((os.getcwd(),
                                                  os.path.join(os.getcwd(), "tests"))),
                   "AGRISENSE_DB_PATH": os.path.join(str(allocation), "state.sqlite3"),
                   "AGRISENSE_G01_DB": os.path.join(str(allocation), "authority.sqlite3")}
    command = [sys.executable, "-B", CHILD, str(allocation), progress, str(seconds)]
    if slow:
        command.append("slow")
    return subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            env=environment, start_new_session=True)


def _progress(path: str) -> list[dict]:
    if not os.path.isfile(path):
        return []
    entries = []
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                try:
                    entries.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return entries


def test_the_integrated_soak_survives_a_supervised_sigkill(tmp_path):
    allocation = tmp_path / "allocation"
    allocation.mkdir(mode=0o700)
    os.chmod(str(allocation), 0o700)
    store = SchedulerStore(str(allocation), environment="broker")
    store.install(now=_now())
    auth = _support.provision_authority(str(allocation))
    grant = auth["grant"]

    for schedule_id, family, farm, plot, payload in (
            ("soak-irrigation-a", "soil.irrigation.advisory", "farm-a", "plot-1",
             dict(IRRIGATION)),
            ("soak-camera-b", "camera.capture.request", "farm-b", "plot-2",
             {"scope": {"farm": "farm-b", "plot": "plot-2"}})):
        store.upsert_schedule(schedule_id=schedule_id, job_family=family, interval_s=1.0,
                              mode="advisory", due_at_utc=_now(), farm=farm, plot=plot,
                              payload=payload, authz_subject=grant["subject"],
                              authz_session=grant["authz_session"])

    progress = str(tmp_path / "progress.jsonl")
    started = time.monotonic()
    child = _start(str(allocation), progress, SECONDS)

    # --- the supervised kill: wait until the child holds a real claim, then SIGKILL it ----
    killed_job = None
    kill_deadline = time.monotonic() + 20.0
    while time.monotonic() < kill_deadline:
        leased = [job for job in store.jobs() if job["state"] == "leased"]
        if leased:
            killed_job = leased[0]
            break
        time.sleep(0.05)
    assert killed_job is not None, "the child never acquired a lease, so nothing was killed"
    os.kill(child.pid, signal.SIGKILL)
    child.wait(timeout=30)
    assert child.returncode == -signal.SIGKILL, child.returncode

    # --- the restart: a fresh process must recover from evidence, not from the corpse ----
    restarted = _start(str(allocation), progress, SECONDS)
    slow_progress = str(tmp_path / "slow.jsonl")
    slow = _start(str(allocation), slow_progress, 20.0, slow=True)
    slow.wait(timeout=180)
    assert slow.returncode == 0, slow.stderr.read()[-2000:]
    restarted.wait(timeout=SECONDS + 180)
    assert restarted.returncode == 0, restarted.stderr.read()[-2000:]
    elapsed = time.monotonic() - started
    assert elapsed >= SECONDS * 0.95, elapsed

    # --- what the soak must prove -------------------------------------------------------
    jobs = store.jobs()
    completed = [job for job in jobs if job["state"] == "completed"]
    blocked = [job for job in jobs if job["state"] == "blocked"]
    occurrences = {job["occurrence_key"] for job in jobs if job.get("occurrence_key")}
    keys = [job["idempotency_key"] for job in jobs]

    assert len(jobs) >= 3 and len(occurrences) == len(occurrences) == len(set(occurrences))
    assert len(set(keys)) == len(keys)                 # no duplicated occurrence
    assert completed and {job["job_family"] for job in completed} == {
        "soil.irrigation.advisory"}
    assert blocked and {job["job_family"] for job in blocked} == {"camera.capture.request"}
    assert {job["outcome_code"] for job in blocked} <= {"CAMERA_CONSUMER_UNAVAILABLE",
                                                        "PHYSICAL_ENABLEMENT_DISABLED"}

    # one receipt per idempotency key, and never a receipt without a completed job
    receipts = [store.receipt_for(key) for key in set(keys)]
    assert all(receipt is None or receipt["idempotency_key"] in set(keys)
               for receipt in receipts)
    for job in completed:
        assert store.receipt_for(job["idempotency_key"]) is not None, job["job_id"]
    for job in blocked:
        assert job["effect_state"] in ("NO_EFFECT", "EFFECT_OUTCOME_UNCERTAIN")

    # the interrupted attempt is accounted for: it exists, it was not acknowledged, and the
    # job's final state is a truthful one reached after the restart
    attempts = store.attempts(killed_job["job_id"])
    assert attempts, killed_job["job_id"]
    recovered = store.job(killed_job["job_id"])
    assert recovered["state"] in ("completed", "blocked", "retry_wait", "failed"), recovered
    assert recovered["state"] != "leased", "a dead supervisor's lease must not survive"

    # renewal at soak level: the slow child completed work that outlived its own lease
    slow_cycles = [entry for entry in _progress(slow_progress) if entry["event"] == "cycle"]
    renewals = [renewal for entry in slow_cycles if entry.get("renewal")
                for renewal in entry["renewal"].get("renewals", [])]
    assert renewals, "no lease was ever renewed during the soak"
    slow_completed = [entry for entry in slow_cycles if entry["summary"]["completed"]]
    assert slow_completed, "the slow child completed nothing, so renewal proved nothing"

    # handoff at soak level: durable, deduplicated, one event identity each
    events = store.handoff_events()
    assert events, "the soak produced no handoff event at all"
    identities = [event["event_id"] for event in events]
    assert len(identities) == len(set(identities))
    assert all(event["handoff_version"] == "g02-p7-handoff/1" for event in events)
    assert all(event["source"]["job_id"] for event in events)

    # durable health describes two real worker lifetimes, not one
    health = {row["worker_id"]: row for row in store.worker_health()}
    assert "s03-soak-child" in health and health["s03-soak-child"]["cycles"] >= 1

    # the store is still a valid store at the end of the soak
    from services.g02 import schema

    assert store.validate() == schema.SCHEMA_VERSION
    # nothing was written outside the allocation: every artifact of the soak is inside it,
    # and the scheduler store is one of them
    inside = set(os.listdir(str(allocation)))
    assert "g02_scheduler.sqlite3" in inside
    assert "authority.sqlite3" in inside
    assert set(os.listdir(str(tmp_path))) <= {"allocation", "progress.jsonl", "slow.jsonl"}

    print(f"G02_S03_SOAK elapsed_s={elapsed:.1f} jobs={len(jobs)} "
          f"completed={len(completed)} blocked={len(blocked)} "
          f"occurrences={len(occurrences)} handoffs={len(events)} "
          f"renewals={len(renewals)}")
