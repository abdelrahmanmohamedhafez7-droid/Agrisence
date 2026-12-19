"""GC-G02 CP02/CP03 — the worker executes real domain services, truthfully.

The point of these controls is that the scheduler is not a job echo: an irrigation job
produces the accepted Rule 4 advisory (including its simulation-only approval block), a
camera job records a genuine capture request and reports the missing consumer, and a
blocked dependency does not stop the other families.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from tests.g02 import _support

from services.g02 import handlers
from services.g02.runtime import Worker, WorkerConfig
from services.g02.store import SchedulerStore

NOW = datetime(2026, 5, 1, 12, 0, tzinfo=timezone.utc)


def _stamp(moment: datetime) -> str:
    return moment.isoformat().replace("+00:00", "Z")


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


def _worker(store, *, families=(), binding_reader=None, dispatcher=None,
            sensor_reader=None):
    # GC-G02 S03 / CP04: readings are sensor authority, so a control supplies them through
    # the accepted reader seam instead of the job payload.
    return Worker(WorkerConfig(root=store.root, environment="broker", worker_id="worker-1",
                               families=families),
                  store=store, clock=lambda: NOW, binding_reader=binding_reader,
                  sensor_reader=sensor_reader if sensor_reader is not None
                  else _support.sensor_reader(now=NOW),
                  dispatcher=dispatcher)


#: GC-G02 S03 / CP04: the occurrence names the sensor node it reads and carries no
#: reading, no tank unit and no safety tunable. The fixture readings arrive through the
#: reader seam (``_worker(..., sensor_reader=...)``), which is the accepted instrument.
IRRIGATION = {
    "crop": "tomato", "stage": "vegetative", "medium": "mineral_soil",
    "method": "capacitive_calibrated", "environment": "open_field",
    "dose": {"dose_ml": 150, "wait_s": 300, "max_cycle_ml": 300, "max_daily_ml": 400,
             "max_run_s": 300, "flow_ml_per_min": 105},
    "state": {"daily_used_ml": 0, "cycle_used_ml": 0, "irrigating": False},
}


def test_an_irrigation_job_produces_the_accepted_advisory_and_never_actuates(store):
    created = store.enqueue(job_family="soil.irrigation.advisory", payload=IRRIGATION,
                            idempotency_key="irr-1", **store.grant, farm="f1", plot="p1", now=NOW)
    summary = _worker(store).run_once()
    assert summary["completed"] == 1 and summary["blocked"] == 0
    job = store.job(created["job"]["job_id"])
    assert job["state"] == "completed"
    assert job["outcome_code"] == "RULE4_IRRIGATE_RECOMMENDED"
    detail = job["outcome_detail"] or ""
    assert '"pump_on": false' in detail
    assert '"automatic_actuation": false' in detail
    receipt = store.receipt_for("irr-1")
    assert receipt["effect_kind"] == "rule4_advisory"
    assert receipt["detail"]["details"]["decision"] == "irrigate_recommended"
    # an advisory is a recommendation, not a delivery: no pump state is created here
    assert receipt["detail"]["details"]["pump_on"] is False


def test_missing_inputs_are_blocked_precisely_and_do_not_stop_other_jobs(store):
    store.enqueue(job_family="soil.irrigation.advisory", payload={"crop": "tomato"},
                  idempotency_key="irr-bad", **store.grant, now=NOW)
    store.enqueue(job_family="soil.irrigation.advisory", payload=IRRIGATION,
                  idempotency_key="irr-good", **store.grant, now=NOW)
    summary = _worker(store, families=("soil.irrigation.advisory",)).run_once()
    assert summary["completed"] == 1 and summary["blocked"] == 1
    states = {job["idempotency_key"]: (job["state"], job["outcome_code"])
              for job in store.jobs()}
    assert states["irr-bad"] == ("blocked", "INPUTS_INCOMPLETE")
    assert states["irr-good"][0] == "completed"


def test_an_undeclared_family_is_blocked_rather_than_faked(store):
    """S02: climate is a real handler now, so the control uses a family nobody declares."""
    store.enqueue(job_family="fertigation.dosing.advisory", payload={},
                  idempotency_key="dose-1", **store.grant, now=NOW)
    summary = _worker(store).run_once()
    assert summary["blocked"] == 1
    job = store.jobs()[0]
    assert job["state"] == "blocked"
    # an undeclared family declares no permission either: deny by default, precisely
    assert job["outcome_code"] == "PERMISSION_NOT_DECLARED"
    assert handlers.handler_for("fertigation.dosing.advisory") is None
    assert handlers.handler_for("climate.ventilation.advisory") is handlers.climate_vent_advisory


def test_the_camera_dependency_is_absent_and_does_not_block_irrigation(store):
    store.enqueue(job_family="camera.capture.request",
                  payload={"scope": {"farm": "f1", "plot": "p1"}},
                  idempotency_key="cam-1", **store.grant, farm="f1", plot="p1", now=NOW)
    store.enqueue(job_family="soil.irrigation.advisory", payload=IRRIGATION,
                  idempotency_key="irr-2", **store.grant, farm="f1", plot="p1", now=NOW)
    summary = _worker(store).run_once()
    assert summary["blocked"] == 1 and summary["completed"] == 1
    camera = store.camera_requests()
    assert len(camera) == 1
    assert camera[0]["consumer_state"] == "UNAVAILABLE"
    assert camera[0]["state"] == "pending_consumer"
    assert camera[0]["capture_identity"] != camera[0]["inference_identity"]
    camera_job = [job for job in store.jobs()
                  if job["job_family"] == "camera.capture.request"][0]
    assert camera_job["outcome_code"] == "CAMERA_CONSUMER_UNAVAILABLE"


def test_a_module_name_is_not_a_camera_consumer_and_cannot_mint_an_effect(store,
                                                                        monkeypatch):
    """S02 treated "this name imports" as "G03 is installed". ``json`` imports.

    GC-G02 S03 / CP05 replaced that with the pinned-interface check: an arbitrary importable
    module is refused by name, the request stays durably pending, and nothing downstream is
    fabricated — no receipt, no image, no inference result.
    """
    monkeypatch.setenv("AGRISENSE_G03_CAMERA_CONSUMER", "json")
    store.enqueue(job_family="camera.capture.request",
                  payload={"scope": {"farm": "f1", "plot": "p1"}},
                  idempotency_key="cam-2", **store.grant, farm="f1", plot="p1", now=NOW)
    summary = _worker(store).run_once()
    assert summary["blocked"] == 1 and summary["completed"] == 0
    job = store.jobs()[0]
    assert job["state"] == "blocked"
    assert job["outcome_code"] == "CAMERA_CONSUMER_UNAVAILABLE"
    request = store.camera_requests()[0]
    assert request["state"] == "pending_consumer"
    assert request["consumer_state"] == "UNAVAILABLE"
    assert request["detail"]["consumer_report"]["module_refused"] == \
        "CONSUMER_MODULE_REFUSED"
    assert store.receipt_for("cam-2") is None            # pending is not an effect


def test_device_scoped_work_is_refused_when_its_binding_is_revoked(store):
    payload = dict(IRRIGATION)
    store.enqueue(job_family="soil.irrigation.advisory", payload=payload,
                  idempotency_key="irr-revoked", **store.grant, farm="f1", plot="p1", now=NOW)
    # the job names no device, so the device reader is not consulted: nothing to re-derive
    assert _worker(store, binding_reader=lambda node: None).run_once()["completed"] == 1

    store.enqueue(job_family="monitoring.projection",
                  payload={"node_id": "node-1"}, idempotency_key="mon-revoked", **store.grant,
                  farm="f1", plot="p1", now=NOW)
    summary = _worker(store, families=("monitoring.projection",),
                      binding_reader=lambda node: None).run_once()
    assert summary["blocked"] == 1
    job = store.job([j for j in store.jobs()
                     if j["idempotency_key"] == "mon-revoked"][0]["job_id"])
    # S02: the device dimension is one of several, and its own refusal is named
    assert job["outcome_code"] == "DEVICE_NOT_BOUND"


def test_a_live_binding_lets_the_monitoring_job_reach_the_worker(store, tmp_path):
    """With authority intact, the job reaches the accepted F02-C worker.

    The allocation here is not an F02 sandbox, so the projection refuses — and that
    refusal is reported as a precise blocked/failed outcome rather than a success.
    """
    store.enqueue(job_family="monitoring.projection",
                  payload={"node_id": "node-1"}, idempotency_key="mon-live", **store.grant,
                  farm="f1", plot="p1", now=NOW)
    summary = _worker(store, families=("monitoring.projection",),
                      binding_reader=lambda node: {"farm": "f1", "plot": "p1"}).run_once()
    assert summary["completed"] == 0
    job = store.jobs()[0]
    assert job["state"] in ("blocked", "retry_wait")
    assert job["outcome_code"] in ("PROJECTION_REFUSED", None)
    if job["state"] == "blocked":
        # the accepted worker reports the real reason: no F02 sandbox here
        assert "DATABASE_UNAVAILABLE" in (job["outcome_detail"] or "")


def test_scope_reassignment_is_refused_before_execution(store):
    store.enqueue(job_family="monitoring.projection", payload={"node_id": "node-1"},
                  idempotency_key="mon-moved", **store.grant, farm="f1", plot="p1", now=NOW)
    summary = _worker(store, families=("monitoring.projection",),
                      binding_reader=lambda node: {"farm": "f2", "plot": "p9"}).run_once()
    assert summary["blocked"] == 1
    assert store.jobs()[0]["outcome_code"] == "SCOPE_REASSIGNED"


def test_a_deferred_owner_is_not_a_successful_cycle(store, monkeypatch):
    from iot import f02c_worker

    monkeypatch.setattr(f02c_worker, "evaluate_once",
                        lambda **kwargs: {"outcome": "refused",
                                          "reason": "OWNERSHIP: runtime ownership is held"})
    store.enqueue(job_family="monitoring.projection", payload={},
                  idempotency_key="mon-busy", **store.grant, now=NOW)
    summary = _worker(store, families=("monitoring.projection",)).run_once()
    assert summary["deferred"] == 1 and summary["completed"] == 0
    job = store.jobs()[0]
    assert job["state"] == "retry_wait" and job["last_error_kind"] == "OWNER_BUSY"
    health = store.worker_health("worker-1")[0]
    assert health["state"] == "degraded"
    assert "no successful domain result" in (health["degraded_reason"] or "")


def test_a_worker_cycle_reports_health_and_last_cycle(store):
    store.enqueue(job_family="soil.irrigation.advisory", payload=IRRIGATION,
                  idempotency_key="irr-3", **store.grant, now=NOW)
    _worker(store).run_once()
    health = store.worker_health("worker-1")[0]
    assert health["state"] == "healthy"
    assert health["cycles"] == 1 and health["jobs_completed"] == 1
    assert health["last_cycle_at_utc"] and health["last_success_at_utc"]
    assert health["families"] == []


def test_a_regressed_clock_is_visible_in_the_store(store):
    """A scheduler must not accept an instant before what it has already durably seen."""
    later = NOW + timedelta(hours=1)
    store.enqueue(job_family="camera.capture.request", payload={"scope": {}},
                  idempotency_key="clock-1", **store.grant, available_at=later, now=later)
    assert store.claim("worker-1", now=NOW) is None       # not due yet, not "overdue"
    assert store.claim("worker-1", now=later) is not None
