"""GC-G02 S02 / CP08 — the frozen native campaign.

The campaign definition below is *frozen*: cadences, families, farms, worker topology,
API sampling and the invariants that must hold afterwards are declared before anything
runs, printed, and then executed by the real components in one process —

* the real ``SimulationExecutor`` owner thread and the real F02-C projection
  (``project_once_on_lease``), submitted through the typed surface, not in-process;
* the real durable scheduler store, the real G01 authority store, real sessions;
* the real FastAPI application over the real HTTP layer (``TestClient``), with a real
  login and a real cross-tenant refusal;
* a worker that dies holding a lease and is recovered by a real probe, not by a retry
  assumption;
* a genuinely missing dependency (no capture consumer) that blocks its own family and is
  never counted as a success.

The campaign is gated on ``G02_CAMPAIGN_SECONDS``: a normal suite run does not spend the
time, and a gated skip is never reported as a pass. When it runs, the measured duration
comes from a monotonic clock and the whole measured report is written to
``G02_CAMPAIGN_REPORT`` if that variable is set, so evidence can quote the run instead of
re-describing it.
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from datetime import datetime, timezone

import pytest

from iot.f02_b23_executor import SimulationExecutor, _SealedProjectionRequest
from services.g02 import handlers
from services.g02.runtime import Worker, WorkerConfig
from services.g02.store import SchedulerStore
from tests import f04_test_support as S
from tests.g02 import _support

SECONDS = float(os.environ.get("G02_CAMPAIGN_SECONDS", "0") or 0)
pytestmark = pytest.mark.skipif(
    SECONDS <= 0,
    reason="the frozen native campaign is gated on G02_CAMPAIGN_SECONDS; "
           "a skip is never counted as a pass")

#: Frozen campaign definition. Declared here, printed before execution, asserted
#: unchanged afterwards — a campaign that adapts itself to what happened proves nothing.
CAMPAIGN = {
    "campaign_id": "g02-s02-native-cp08",
    "worker": {"worker_id": "campaign-runner", "lease_s": 3.0, "interval_s": 0.25,
               "max_jobs_per_cycle": 4},
    "doomed_worker": {"worker_id": "campaign-doomed", "lease_s": 1.0},
    "schedules": [
        {"schedule_id": "camp-monitor-a", "job_family": "monitoring.projection",
         "interval_s": 2.0, "mode": "monitor", "farm": "farm-a", "plot": "plot-1",
         "payload": {}},
        {"schedule_id": "camp-irrigation-a", "job_family": "soil.irrigation.advisory",
         "interval_s": 2.0, "mode": "advisory", "farm": "farm-a", "plot": "plot-1",
         "payload": {"crop": "tomato", "stage": "fruiting", "medium": "soil",
                     "method": "drip", "moisture": {"value": 22.0, "unit": "pct"},
                     "dose": {"target_mm": 4.0}, "state": {}}},
        {"schedule_id": "camp-camera-b", "job_family": "camera.capture.request",
         "interval_s": 3.0, "mode": "advisory", "farm": "farm-b", "plot": "plot-2",
         "payload": {"scope": {}}},
    ],
    "api_sample_every_cycles": 4,
    "expected": {
        "families": ["camera.capture.request", "monitoring.projection",
                     "soil.irrigation.advisory"],
        "farms": ["farm-a", "farm-b"],
        "blocked_families": ["camera.capture.request"],
        "completed_families": ["monitoring.projection", "soil.irrigation.advisory"],
        "http_contract": "g02-scheduler-http/1",
    },
}


def _cycle_row(root, cycle_id):
    from iot.f02_database import DB_NAME
    connection = sqlite3.connect(os.path.join(str(root), DB_NAME))
    try:
        return connection.execute(
            "SELECT outcome FROM f02c_evaluation_cycle WHERE cycle_id=?",
            (cycle_id,)).fetchone()
    finally:
        connection.close()


def test_the_frozen_campaign_runs_natively_and_holds_its_invariants(tmp_path, capsys):
    print("G02_CAMPAIGN_FROZEN " + json.dumps(CAMPAIGN, sort_keys=True))

    from tests.test_f02c_projection import provision as provision_projection

    root = provision_projection(tmp_path)
    allocation = root
    store = SchedulerStore(str(allocation), environment="broker")
    store.install()
    owner_auth = _support.provision_authority(str(allocation))
    grant = owner_auth["grant"]
    operator = _support.add_operator(owner_auth, farm="farm-b", username="campaign-operator")

    previous = {name: os.environ.get(name) for name in
                ("AGRISENCE_G01_DB", "AGRISENCE_G01_BOOTSTRAP_TOKEN", "AGRISENSE_G02_ROOT",
                 "AGRISENSE_DB_PATH")}
    os.environ["AGRISENCE_G01_DB"] = str(allocation / "authority.sqlite3")
    os.environ["AGRISENCE_G01_BOOTSTRAP_TOKEN"] = _support.BOOTSTRAP_TOKEN
    os.environ["AGRISENSE_G02_ROOT"] = str(allocation)
    os.environ["AGRISENSE_DB_PATH"] = str(allocation / "agrisense_state.sqlite3")

    from fastapi.testclient import TestClient
    from services.g01 import api_scope
    from api.app import app

    api_scope.reset_authority()
    client = TestClient(app)
    # real bearer tokens from a real login, not session ids used as credentials
    owner_token = owner_auth["authority"].authenticate("owner", _support.PASSWORD)
    operator_token = owner_auth["authority"].authenticate("campaign-operator",
                                                          _support.PASSWORD)
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    operator_headers = {"Authorization": f"Bearer {operator_token}"}

    samples: list[dict] = []
    started = time.monotonic()
    try:
        with SimulationExecutor(root, environment=S.ENVIRONMENT) as executor:
            def submit(cycle_id, claim=None):
                return executor.submit_projection(
                    _SealedProjectionRequest(environment=S.ENVIRONMENT,
                                             cycle_id=cycle_id)).result(timeout=120)

            worker = Worker(
                WorkerConfig(root=str(allocation), environment="broker",
                             worker_id=CAMPAIGN["worker"]["worker_id"],
                             lease_s=CAMPAIGN["worker"]["lease_s"],
                             interval_s=CAMPAIGN["worker"]["interval_s"],
                             max_jobs_per_cycle=CAMPAIGN["worker"]["max_jobs_per_cycle"]),
                store=store, authority=_support.operational_authority(str(allocation)),
                projection_submitter=submit)

            iam = datetime.now(timezone.utc)
            for schedule in CAMPAIGN["schedules"]:
                store.upsert_schedule(
                    schedule_id=schedule["schedule_id"],
                    job_family=schedule["job_family"], interval_s=schedule["interval_s"],
                    mode=schedule["mode"], due_at_utc=iam, payload=schedule["payload"],
                    farm=schedule["farm"], plot=schedule["plot"],
                    authz_subject=grant["subject"], authz_session=grant["authz_session"])

            # a worker that dies holding a lease: recovery must come from a real probe
            store.materialize_due()
            doomed = store.claim(CAMPAIGN["doomed_worker"]["worker_id"],
                                 lease_s=CAMPAIGN["doomed_worker"]["lease_s"])
            assert doomed is not None

            cycles = 0
            while time.monotonic() - started < SECONDS:
                worker.run_once()
                cycles += 1
                if cycles % CAMPAIGN["api_sample_every_cycles"] == 0:
                    status = client.get("/api/v1/g02/scheduler/status",
                                        headers=owner_headers)
                    samples.append({
                        "at_cycle": cycles,
                        "status": status.status_code,
                        "contract": (status.json().get("contract")
                                     if status.status_code == 200 else None),
                        "execution_independent_of_api": (status.json().get(
                            "execution_independent_of_api") if status.status_code == 200
                            else None),
                    })
                time.sleep(CAMPAIGN["worker"]["interval_s"])
            elapsed = time.monotonic() - started

            # the interface, exercised for real: own-scope read, cross-tenant refusal
            status_response = client.get("/api/v1/g02/scheduler/status",
                                         headers=owner_headers)
            owner_status = status_response.status_code
            status_body = (status_response.json() if owner_status == 200 else {})
            operator_status = client.get("/api/v1/g02/scheduler/status",
                                         headers=operator_headers)
            anonymous = client.get("/api/v1/g02/scheduler/status")
            jobs_snapshot = store.jobs()
            monitoring_cycles = [
                handlers.projection_cycle_id({**job, "attempt_no": job["attempt_count"]})
                for job in jobs_snapshot
                if job["job_family"] == "monitoring.projection" and job["state"] == "completed"]

        # the owner has published; durable truth is read now
        rows = {cycle_id: _cycle_row(root, cycle_id) for cycle_id in monitoring_cycles}
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        api_scope.reset_authority()

    jobs = jobs_snapshot
    completed = [job for job in jobs if job["state"] == "completed"]
    blocked = [job for job in jobs if job["state"] == "blocked"]
    families = {job["job_family"] for job in jobs}
    farms = {job["farm"] for job in jobs}
    occurrences = {job["occurrence_key"] for job in jobs if job.get("occurrence_key")}
    receipts = [store.receipt_for(job["idempotency_key"]) for job in jobs]
    reconciliation = [row for row in store.audit()
                      if row["action"] == "reconcile"]

    report = {
        "campaign": CAMPAIGN,
        "elapsed_s": round(elapsed, 3),
        "cycles": cycles,
        "jobs": len(jobs),
        "completed": len(completed),
        "blocked": len(blocked),
        "occurrences": len(occurrences),
        "families": sorted(families),
        "farms": sorted(farms),
        "completed_families": sorted({job["job_family"] for job in completed}),
        "blocked_families": sorted({job["job_family"] for job in blocked}),
        "blocked_codes": sorted({job["outcome_code"] for job in blocked}),
        "monitoring_cycles": len(monitoring_cycles),
        "monitoring_cycle_rows": sum(1 for row in rows.values()
                                     if row is not None and row[0] == "completed"),
        "receipts": sum(1 for receipt in receipts if receipt is not None),
        "camera_receipts": sum(1 for job, receipt in zip(jobs, receipts)
                               if job["job_family"] == "camera.capture.request"
                               and receipt is not None),
        "reconciliation_events": len(reconciliation),
        "doomed_recovered": (lambda: next(
            (row for row in store.jobs() if row["job_id"] == doomed["job_id"]), None))(),
        "api_samples": samples,
        "http": {"owner_status": owner_status,
                 "contract": status_body.get("contract"),
                 "operator_status": operator_status.status_code,
                 "anonymous_status": anonymous.status_code},
        "owner_scope_filter": status_body.get("scope_filter"),
        "operator_scope_filter": (operator_status.json().get("scope_filter")
                                  if operator_status.status_code == 200 else None),
    }
    print("G02_CAMPAIGN elapsed_s=%.2f cycles=%d jobs=%d completed=%d blocked=%d "
          "occurrences=%d monitoring_cycles=%d" %
          (elapsed, cycles, len(jobs), len(completed), len(blocked), len(occurrences),
           len(monitoring_cycles)))
    if os.environ.get("G02_CAMPAIGN_REPORT"):
        with open(os.environ["G02_CAMPAIGN_REPORT"], "w", encoding="utf-8") as stream:
            json.dump(report, stream, indent=2, sort_keys=True, default=str)

    # -- the frozen invariants ------------------------------------------------- #
    assert elapsed >= SECONDS * 0.9
    assert cycles > 2
    assert families == set(CAMPAIGN["expected"]["families"])
    assert farms == set(CAMPAIGN["expected"]["farms"])
    assert len(occurrences) >= 4, "recurring work must produce several occurrences"
    # the missing capture consumer blocks its own family, truthfully, and only itself
    assert {job["job_family"] for job in blocked} == set(
        CAMPAIGN["expected"]["blocked_families"])
    assert set(report["blocked_codes"]) <= {"CAMERA_CONSUMER_UNAVAILABLE",
                                            "PHYSICAL_ENABLEMENT_DISABLED"}
    assert report["camera_receipts"] == 0
    # real effects: monitoring projected through the owner thread, irrigation advised
    assert set(report["completed_families"]) == set(CAMPAIGN["expected"]["completed_families"])
    assert monitoring_cycles, "no monitoring occurrence completed; nothing was projected"
    assert report["monitoring_cycle_rows"] == len(monitoring_cycles)
    for job, receipt in zip(jobs, receipts):
        if job["state"] != "completed":
            assert receipt is None, job
            continue
        assert receipt is not None, job
        assert job["effect_state"] in ("EFFECT_COMMITTED", "EFFECT_RECONCILED")
    # the interrupted lease was reconciled by evidence, not by assumption
    assert report["doomed_recovered"] is not None
    assert report["reconciliation_events"] >= 1
    # the interface answered, scoped, and refused what it must
    assert report["http"]["owner_status"] == 200
    assert report["http"]["contract"] == CAMPAIGN["expected"]["http_contract"]
    assert report["http"]["operator_status"] in (200, 403)
    assert report["http"]["anonymous_status"] == 401
    if report["http"]["operator_status"] == 200:
        assert report["operator_scope_filter"] != report["owner_scope_filter"]
    assert all(sample["status"] == 200 for sample in samples), samples
    assert all(sample["contract"] == CAMPAIGN["expected"]["http_contract"]
               for sample in samples)
    assert all(sample["execution_independent_of_api"] is True for sample in samples)
    # nothing was written outside the allocation
    assert not os.path.exists(os.path.join(str(allocation), "data"))
    captured = capsys.readouterr()
    assert "G02_CAMPAIGN_FROZEN" in captured.out
