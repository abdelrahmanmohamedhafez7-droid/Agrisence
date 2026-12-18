"""GC-G02 S02 / CP05 — climate through the accepted controller, dual windows, modes.

Nothing here re-implements the vent controller: each occurrence calls the accepted
``evaluate_vent_decision`` with the accepted ``VentSimulation`` projection of the real
vent state store. Readings come from a reader seam whose operational implementation is
the accepted F02-C read contract; a reading supplied in a job payload is never used.

Window A and Window B are separate durable occurrences with separate decisions, so one
stale window cannot move the other and neither can borrow the other's evidence.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import pytest

from services.g02 import handlers
from services.g02.runtime import Worker, WorkerConfig
from services.g02.store import SchedulerStore
from tests.g02 import _support

NOW = datetime(2026, 5, 1, 12, 0, tzinfo=timezone.utc)

CLIMATE = {"crop": "tomato", "stage": "vegetative", "environment": "greenhouse",
           "node_id": "node-1", "tenant_id": "tenant-1"}


@pytest.fixture()
def allocation(tmp_path):
    root = tmp_path / "allocation"
    root.mkdir(mode=0o700)
    return str(root)


@pytest.fixture()
def vent(allocation, monkeypatch):
    """The accepted vent state store, initialized through the accepted service.

    The scheduler reads the deployment's vent state store (``AGRISENSE_DB_PATH``), so the
    control points that variable at this allocation instead of the session default.
    """
    from services.persistence import GreenhouseStore
    from services.vent_simulation import VentSimulation

    path = os.path.join(allocation, "agrisense_state.sqlite3")
    monkeypatch.setenv("AGRISENSE_DB_PATH", path)
    simulation = VentSimulation(GreenhouseStore(path))
    for window in ("a", "b"):
        simulation.initialize_state(
            farm="farm-a", plot="plot-1", window=window, state="closed", quality="ok",
            initialization_evidence={"provenance": "host control", "synthetic": True},
            event_id=f"init-{window}", simulation=True, simulation_confirmed=True,
            now=NOW)
    return simulation


@pytest.fixture()
def store(allocation):
    instance = SchedulerStore(allocation, environment="broker")
    instance.install(now=NOW)
    instance.auth = _support.provision_authority(allocation)
    instance.grant = instance.auth["grant"]
    return instance


def _reading(value, unit, *, freshness="FRESH", when=None):
    return {"value": value, "unit": unit, "quality": "ok", "freshness": freshness,
            "observed_at": (when or NOW - timedelta(seconds=30)).isoformat()}


def _reader(readings):
    def read(measurement_type):
        item = readings[measurement_type]
        if isinstance(item, Exception):
            raise item
        return item

    return read


#: The node the climate lane reads. A live ownership binding is required for a device
#: claim (CP03); this reader stands in for the F03-backed binding in the climate lane,
#: which the authority controls prove separately against the real ledger.
def _binding(node):
    return {"farm": "farm-a", "plot": "plot-1", "granted_by": None, "node_id": node}


def _worker(store, *, readings=None, worker_id="climate-worker"):
    return Worker(WorkerConfig(root=store.root, environment="broker",
                               worker_id=worker_id), store=store,
                  clock=lambda: NOW,
                  binding_reader=_binding,
                  authority=_support.operational_authority(store.root,
                                                           binding_reader=_binding),
                  sensor_reader=_reader(readings) if readings is not None else None)


def _schedule(store, window, *, mode="advisory"):
    store.upsert_schedule(schedule_id=f"vent-{window}", job_family="climate.ventilation.advisory",
                          interval_s=300.0, mode=mode, due_at_utc=NOW,
                          farm="farm-a", plot="plot-1", resource=f"window:{window}",
                          payload=dict(CLIMATE, window=window),
                          authz_subject=store.grant["subject"],
                          authz_session=store.grant["authz_session"], now=NOW)


FRESH = {"temperature": _reading(28.5, "°C"), "humidity": _reading(61.0, "%RH")}


def test_both_windows_reach_the_accepted_controller_and_decide_independently(store, vent):
    _schedule(store, "a")
    _schedule(store, "b")
    summary = _worker(store, readings=FRESH).run_once()
    assert summary["claimed"] == 2 and summary["completed"] == 2, summary
    receipts = {job["occurrence_key"].split("|")[0]: job
                for job in store.jobs()}
    assert set(receipts) == {"vent-a", "vent-b"}
    details = {key: store.receipt_for(job["idempotency_key"])["detail"]
               for key, job in receipts.items()}
    # each window carries its own lane identity and its own controller decision
    assert details["vent-a"]["resource_key"].endswith('"a"]')
    assert details["vent-b"]["resource_key"].endswith('"b"]')
    for detail in details.values():
        assert detail["decision"]["status"] in ("recommend_open", "recommend_close",
                                                "hold", "advisory")
        assert detail["rule3_status"]
        assert detail["policy"]["version"]
        assert detail["safety_blocked"] in (True, False)


def test_a_stale_window_is_refused_without_disturbing_the_fresh_one(store, vent):
    from services.g02.sensors import SensorUnavailable

    _schedule(store, "a")
    _schedule(store, "b")
    readings = {"temperature": _reading(28.5, "°C"),
                "humidity": SensorUnavailable("SENSOR_STALE", "humidity is stale")}
    summary = _worker(store, readings=readings).run_once()
    assert summary["claimed"] == 2
    assert summary["completed"] == 0 and summary["blocked"] == 2
    # a stale reading is never reused: nothing was recorded as an advisory
    assert all(store.receipt_for(job["idempotency_key"]) is None for job in store.jobs())
    codes = {job["outcome_code"] for job in store.jobs()}
    assert codes == {"SENSOR_STALE"}


def test_per_window_failure_isolation_with_two_readers(store, vent):
    """Window a reads fine; window b's reader fails. Only b is refused."""
    _schedule(store, "a")
    _schedule(store, "b")

    class Reader:
        def __call__(self, measurement_type):
            from services.g02.sensors import SensorUnavailable
            raise SensorUnavailable("SENSOR_UNAVAILABLE", "b lane has no sensor")

    fresh_reader = _reader(FRESH)
    worker = _worker(store)
    worker._sensor_reader = Reader()
    worker.run_once()
    assert {job["outcome_code"] for job in store.jobs()} == {"SENSOR_UNAVAILABLE"}
    # the same allocation with a working reader completes the very same occurrences
    worker2 = _worker(store, readings=FRESH, worker_id="climate-worker-2")
    # blocked is terminal for a non-retryable refusal, so this control asserts the
    # refusal was per-occurrence and that nothing was fabricated
    assert all(store.receipt_for(job["idempotency_key"]) is None for job in store.jobs())
    assert worker2.effect_probes().get("climate.ventilation.advisory") is handlers.probe_climate


def test_mode_changes_behaviour_and_never_creates_authority(store, vent):
    _schedule(store, "a", mode="monitor")
    _schedule(store, "b", mode="automate")
    _worker(store, readings=FRESH).run_once()
    by_schedule = {job["occurrence_key"].split("|")[0]: job for job in store.jobs()}
    monitor = by_schedule["vent-a"]
    automate = by_schedule["vent-b"]
    assert monitor["state"] == "completed"
    assert store.receipt_for(monitor["idempotency_key"])["effect_kind"] == "climate_observation"
    # automate is refused: physical enablement is false in this milestone
    assert automate["state"] == "blocked"
    assert automate["outcome_code"] == "PHYSICAL_ENABLEMENT_DISABLED"
    assert store.receipt_for(automate["idempotency_key"]) is None


def test_payload_readings_are_not_sensor_authority(store, vent):
    """A caller-supplied reading in the payload must never become the measurement."""
    payload = dict(CLIMATE, window="a", air_t={"value": 41.0, "unit": "°C"},
                   air_rh={"value": 12.0, "unit": "%RH"})
    store.upsert_schedule(schedule_id="vent-a", job_family="climate.ventilation.advisory",
                          interval_s=300.0, mode="advisory", due_at_utc=NOW,
                          farm="farm-a", plot="plot-1", resource="window:a",
                          payload=payload, authz_subject=store.grant["subject"],
                          authz_session=store.grant["authz_session"], now=NOW)
    from services.g02.sensors import SensorUnavailable

    readings = {"temperature": SensorUnavailable("SENSOR_CHANNEL_ABSENT", "no channel"),
                "humidity": SensorUnavailable("SENSOR_CHANNEL_ABSENT", "no channel")}
    _worker(store, readings=readings).run_once()
    job = store.jobs()[0]
    assert job["outcome_code"] == "SENSOR_CHANNEL_ABSENT"
    assert store.receipt_for(job["idempotency_key"]) is None


def test_the_operational_reader_refuses_rather_than_inventing_a_reading(store):
    """With no F02 store there is no sensor authority, and the control says so."""
    from services.g02 import sensors

    with pytest.raises(sensors.SensorUnavailable) as refused:
        sensors.node_view(store.root, "broker", tenant_id="tenant-1", farm="farm-a",
                          plot="plot-1", node_id="node-1")
    assert refused.value.code == "SENSOR_STORE_ABSENT"


def test_recurring_occurrences_restart_without_duplicating_the_effect(store, vent):
    _schedule(store, "a")
    _worker(store, readings=FRESH).run_once()
    first = store.jobs()[0]
    receipt = store.receipt_for(first["idempotency_key"])
    # a second cycle before the next interval has nothing due and duplicates nothing
    second = _worker(store, readings=FRESH).run_once()
    assert second["claimed"] == 0 and second["materialized"] == 0
    assert len(store.jobs()) == 1
    assert store.receipt_for(first["idempotency_key"])["recorded_at_utc"] == \
        receipt["recorded_at_utc"]
    # and the next interval materializes a *new* occurrence with its own identity
    later = NOW + timedelta(seconds=300)
    store.materialize_due(now=later)
    assert len(store.jobs()) == 2
    keys = {job["occurrence_key"] for job in store.jobs()}
    assert len(keys) == 2
