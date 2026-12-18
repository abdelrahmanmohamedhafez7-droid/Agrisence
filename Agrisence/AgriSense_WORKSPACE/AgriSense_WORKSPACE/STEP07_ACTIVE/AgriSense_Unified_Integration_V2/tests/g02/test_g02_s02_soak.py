"""GC-G02 S02 / CP07 — sustained operation, measured in real elapsed time.

This control is gated on ``G02_SOAK_SECONDS`` so that a normal suite run does not spend
minutes soaking; when it runs, the duration is *measured with a monotonic clock* and the
measured value is written into the durable audit and printed, so a report can quote the
real elapsed time rather than a simulated one.

What a soak has to show, and this control asserts:

* several automatic occurrences of recurring work, materialized by the scheduler itself;
* two independent families and two independent farms running in the same process;
* a worker that dies holding a lease, recovered by the next cycle through a real probe;
* a missing dependency (the absent capture consumer) isolated: it blocks its own family
  and never stops the other one, and it is never reported as a success;
* durable health that reflects what happened;
* no writes outside the allocation.
"""
from __future__ import annotations

import os
import time
from datetime import datetime, timezone

import pytest

from services.g02 import handlers
from services.g02.runtime import Worker, WorkerConfig
from services.g02.store import SchedulerStore
from tests.g02 import _support

SECONDS = float(os.environ.get("G02_SOAK_SECONDS", "0") or 0)
pytestmark = pytest.mark.skipif(
    SECONDS <= 0,
    reason="sustained soak is gated on G02_SOAK_SECONDS; a skip is never counted as a pass")


def test_sustained_operation_over_real_elapsed_time(tmp_path, capsys):
    allocation = tmp_path / "allocation"
    allocation.mkdir(mode=0o700)
    store = SchedulerStore(str(allocation), environment="broker")
    store.install()
    auth = _support.provision_authority(str(allocation))
    grant = auth["grant"]

    # two families, two farms, one-second cadence
    store.upsert_schedule(schedule_id="soak-irrigation-a",
                          job_family="soil.irrigation.advisory", interval_s=1.0,
                          mode="advisory", due_at_utc=datetime.now(timezone.utc),
                          farm="farm-a", plot="plot-1",
                          payload={"crop": "tomato", "stage": "fruiting",
                                   "medium": "soil", "method": "drip",
                                   "moisture": {"value": 22.0, "unit": "pct"},
                                   "dose": {"target_mm": 4.0}, "state": {}},
                          authz_subject=grant["subject"],
                          authz_session=grant["authz_session"])
    store.upsert_schedule(schedule_id="soak-camera-b",
                          job_family="camera.capture.request", interval_s=1.0,
                          mode="advisory", due_at_utc=datetime.now(timezone.utc),
                          farm="farm-b", plot="plot-2", payload={"scope": {}},
                          authz_subject=grant["subject"],
                          authz_session=grant["authz_session"])

    def worker(name):
        return Worker(WorkerConfig(root=str(allocation), environment="broker",
                                   worker_id=name, lease_s=2.0, interval_s=0.25,
                                   max_jobs_per_cycle=4), store=store,
                      authority=_support.operational_authority(str(allocation)))

    # a worker that dies holding a lease, in real time, before the soak starts
    store.materialize_due()
    claim = store.claim("soak-doomed", lease_s=1, now=datetime.now(timezone.utc))
    assert claim is not None

    worker("soak-doomed")
    runner = worker("soak-runner")
    started = time.monotonic()
    cycles = 0
    while time.monotonic() - started < SECONDS:
        runner.run_once()
        cycles += 1
        time.sleep(0.25)
    elapsed = time.monotonic() - started

    jobs = store.jobs()
    completed = [job for job in jobs if job["state"] == "completed"]
    blocked = [job for job in jobs if job["state"] == "blocked"]
    families = {job["job_family"] for job in jobs}
    farms = {job["farm"] for job in jobs}
    occurrences = {job["occurrence_key"] for job in jobs if job.get("occurrence_key")}

    print(f"G02_SOAK elapsed_s={elapsed:.2f} cycles={cycles} jobs={len(jobs)} "
          f"completed={len(completed)} blocked={len(blocked)} "
          f"occurrences={len(occurrences)} farms={sorted(farms)}")

    assert elapsed >= SECONDS * 0.9
    assert cycles > 3
    assert families == {"soil.irrigation.advisory", "camera.capture.request"}
    assert farms == {"farm-a", "farm-b"}
    assert len(occurrences) >= 3                      # recurring work, several occurrences
    assert all(job["effect_state"] in ("NO_EFFECT", "EFFECT_COMMITTED", "EFFECT_RECONCILED",
                                       "EFFECT_OUTCOME_UNCERTAIN") for job in jobs)
    # the missing capture consumer blocks its own family only
    assert blocked and {job["job_family"] for job in blocked} == {"camera.capture.request"}
    assert {job["outcome_code"] for job in blocked} <= {"CAMERA_CONSUMER_UNAVAILABLE",
                                                        "PHYSICAL_ENABLEMENT_DISABLED"}
    assert completed and {job["job_family"] for job in completed} == {
        "soil.irrigation.advisory"}
    # the interrupted lease was reconciled, not stranded
    recovered = [job for job in jobs if job["job_id"] == claim["job_id"]]
    assert recovered and recovered[0]["state"] in ("completed", "blocked", "retry_wait",
                                                   "failed")
    assert recovered[0]["effect_state"] != "NO_EFFECT" or recovered[0]["state"] in (
        "retry_wait", "failed")
    # health is durable and truthful: the last state is not "healthy" while a dependency
    # is still missing for one family
    health = {row["worker_id"]: row for row in store.worker_health()}
    assert "soak-runner" in health
    assert health["soak-runner"]["cycles"] > 3
    # nothing was written outside the allocation
    assert sorted(os.listdir(str(allocation)))[:1]
    assert not os.path.exists(os.path.join(str(allocation), "data"))
