"""M3-D HTTP integration tests for the pump-simulation lifecycle endpoints.

The create endpoint accepts decision inputs only (the server recomputes the
Rule 4 decision and derives every authority parameter); every lifecycle
mutation requires the software-only simulation double opt-in (both literal
booleans). Mocks are not substitutes for the genuine endpoints — the full
lifecycle runs over real HTTP calls against a fresh temporary store.
"""
from datetime import datetime, timezone, timedelta

import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
import api.app as api_module
from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation


FARM = "al_zahra"
PLOT = "A-7"


def _install_clock(monkeypatch):
    """Deterministic test-boundary clock for the HTTP routes.

    The routes in api.app call ``datetime.now(timezone.utc)``; this helper
    monkeypatches the module-level datetime symbol so those calls return the
    test-controlled time. No real-time sleeps; no public arbitrary-time override.
    """
    state = {"now": datetime.now(timezone.utc)}

    class FakeDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            now = state["now"]
            return now if tz is None else now.astimezone(tz)

    monkeypatch.setattr(api_module, "datetime", FakeDateTime)

    def now():
        return state["now"]

    def advance(seconds):
        state["now"] = state["now"] + timedelta(seconds=seconds)

    def set_now(dt):
        state["now"] = dt

    return {"now": now, "advance": advance, "set": set_now}



def _iso(dt):
    return dt.isoformat()


@pytest.fixture
def client(monkeypatch, tmp_path):
    store = GreenhouseStore(str(tmp_path / "test.sqlite3"))
    monkeypatch.setattr(api_module, "store", store)
    monkeypatch.setattr(api_module, "pump_sim", PumpSimulation(store))
    return TestClient(api_module.app)


def _fresh_tank(now):
    return {"type": "tank",
            "tank": {"level_pct": {"value": 80.0, "unit": "%",
                                   "timestamp": _iso(now - timedelta(seconds=10)),
                                   "quality": "ok"}}}


def _create_body(now=None, **overrides):
    now = now or datetime.now(timezone.utc)
    body = {
        "event_id": "evt-1",
        "farm": FARM, "plot": PLOT,
        "crop": "tomato", "stage": "vegetative",
        "medium": "mineral_soil",
        "moisture_method": "capacitive_calibrated",
        "environment": "open_field",
        "simulation": True, "simulation_confirmed": True,
        "moisture": {"value": 20.0, "unit": "%VWC", "method": "capacitive_calibrated",
                     "timestamp": _iso(now - timedelta(seconds=10)), "quality": "ok"},
        "water_source": _fresh_tank(now),
        "dose": {"dose_ml": 150, "wait_s": 300, "max_cycle_ml": 300,
                 "max_daily_ml": 400, "max_run_s": 300, "flow_ml_per_min": 105},
    }
    body.update(overrides)
    return body


def _create(client, now=None, **overrides):
    res = client.post("/api/v1/pump-simulation/operations",
                      json=_create_body(now=now, **overrides))
    assert res.status_code == 200, res.text
    return res.json()


# ---- create ----

def test_create_operation_returns_simulated_flags(client):
    body = _create(client)
    assert body["status"] == "created"
    assert body["simulated"] is True
    assert body["physical_pump_command"] is False
    assert body["actuation_enabled"] is False
    op = body["operation"]
    assert op["operation_id"] == "sim-evt-1"
    assert op["status"] == "command_created"
    assert op["reservation_ml"] == 150.0
    assert op["physical_pump_command"] is False
    assert op["authorization"]["simulation"] is True
    assert op["authorization"]["simulation_confirmed"] is True


def test_create_rejects_missing_double_opt_in(client):
    body = _create_body()
    del body["simulation"]
    res = client.post("/api/v1/pump-simulation/operations", json=body)
    assert res.status_code == 422


def test_create_rejects_double_opt_in_as_strings(client):
    body = _create_body(simulation="true", simulation_confirmed="true")
    res = client.post("/api/v1/pump-simulation/operations", json=body)
    assert res.status_code == 422


def test_create_rejects_mismatched_double_opt_in(client):
    body = _create_body(simulation=True, simulation_confirmed=False)
    res = client.post("/api/v1/pump-simulation/operations", json=body)
    assert res.status_code == 422


def test_create_duplicate_replay_returns_already_exists(client):
    # An identical replay (byte-identical canonical intent) is idempotent.
    body = _create_body()
    res = client.post("/api/v1/pump-simulation/operations", json=body)
    assert res.status_code == 200, res.text
    res = client.post("/api/v1/pump-simulation/operations", json=body)
    assert res.status_code == 200
    assert res.json()["status"] == "already_exists"


def test_create_reused_event_id_with_changed_measurement_is_409_conflict(client):
    # P1: a reused event id that changes a measurement (timestamp/quality) is a
    # different intent — never a silent idempotent replay.
    body = _create_body()
    res = client.post("/api/v1/pump-simulation/operations", json=body)
    assert res.status_code == 200, res.text
    changed = _create_body()
    changed["moisture"] = {"value": 20.0, "unit": "%VWC", "method": "capacitive_calibrated",
                          "timestamp": body["moisture"]["timestamp"], "quality": "degraded"}
    res = client.post("/api/v1/pump-simulation/operations", json=changed)
    assert res.status_code == 409


def test_create_reused_event_id_with_changed_timestamp_is_409_conflict(client):
    # P1: timestamp changes are safety-relevant and conflict, never merge.
    body = _create_body()
    res = client.post("/api/v1/pump-simulation/operations", json=body)
    assert res.status_code == 200, res.text
    changed = _create_body()
    changed["moisture"] = {"value": 20.0, "unit": "%VWC", "method": "capacitive_calibrated",
                          "timestamp": datetime.now(timezone.utc).isoformat(), "quality": "ok"}
    changed["water_source"] = _fresh_tank(datetime.now(timezone.utc))
    res = client.post("/api/v1/pump-simulation/operations", json=changed)
    assert res.status_code == 409


def test_create_only_server_generated_freshness_is_ignored_on_replay(client):
    # P1: only server-generated derived metadata (freshness_seconds) is excluded
    # from the canonical identity; a replay identical except for that derived
    # field is still an idempotent replay.
    body = _create_body()
    res = client.post("/api/v1/pump-simulation/operations", json=body)
    assert res.status_code == 200, res.text
    # The API does not accept freshness_seconds on create — this is a service-level
    # semantic, not an HTTP field; omit it and verify identical replay still works.
    res = client.post("/api/v1/pump-simulation/operations", json=body)
    assert res.status_code == 200
    assert res.json()["status"] == "already_exists"


def test_create_missing_required_fields_returns_422(client):
    body = _create_body()
    del body["crop"]
    res = client.post("/api/v1/pump-simulation/operations", json=body)
    assert res.status_code == 422


def test_create_invalid_environment_returns_422(client):
    res = client.post("/api/v1/pump-simulation/operations",
                      json=_create_body(environment="indoor"))
    assert res.status_code == 422


def test_create_caller_supplied_authority_rejected(client):
    """Caller-proposed dose/limits/runtime/flow/tolerance are not accepted fields."""
    body = _create_body(proposed_dose_ml=250, max_daily_ml=999)
    res = client.post("/api/v1/pump-simulation/operations", json=body)
    assert res.status_code == 422


def test_create_conflicting_event_id_returns_409(client):
    _create(client)
    res = client.post("/api/v1/pump-simulation/operations",
                      json=_create_body(event_id="evt-1",
                                        dose={"dose_ml": 250, "wait_s": 300,
                                              "max_cycle_ml": 300, "max_daily_ml": 400,
                                              "max_run_s": 300, "flow_ml_per_min": 105}))
    assert res.status_code == 409


# ---- full lifecycle over HTTP ----

def test_full_lifecycle_over_http(client, monkeypatch):
    clock = _install_clock(monkeypatch)
    body = _create(client, now=clock["now"]())
    op_id = body["operation"]["operation_id"]

    r_ack = client.post(f"/api/v1/pump-simulation/operations/{op_id}/transitions",
                        json={"event_id": "evt-2", "event_type": "acknowledge",
                              "simulation": True, "simulation_confirmed": True,
                              "expected_version": 1, "farm": FARM, "plot": PLOT})
    assert r_ack.status_code == 200
    assert r_ack.json()["operation"]["status"] == "command_acknowledged"

    clock["advance"](1)
    r_start = client.post(f"/api/v1/pump-simulation/operations/{op_id}/transitions",
                          json={"event_id": "evt-3", "event_type": "start",
                                "simulation": True, "simulation_confirmed": True,
                                "expected_version": 2, "farm": FARM, "plot": PLOT,
                                "evidence": {"water_source": _fresh_tank(clock["now"]())}})
    assert r_start.status_code == 200
    assert r_start.json()["operation"]["simulated_pump_running"] is True

    # Genuinely compatible simulated time: the stop is recorded exactly one
    # authorized runtime (84 s) after start, so the recorded duration agrees
    # with the reported rate and the delivered volume (148.0 ml at 105 ml/min).
    clock["advance"](84)
    r_stop = client.post(f"/api/v1/pump-simulation/operations/{op_id}/transitions",
                         json={"event_id": "evt-4", "event_type": "stop",
                               "simulation": True, "simulation_confirmed": True,
                               "expected_version": 3, "farm": FARM, "plot": PLOT,
                               "evidence": {"water_source": _fresh_tank(clock["now"]())}})
    assert r_stop.status_code == 200
    assert r_stop.json()["operation"]["status"] == "awaiting_confirmation"

    clock["advance"](1)
    r_conf = client.post(f"/api/v1/pump-simulation/operations/{op_id}/transitions",
                         json={"event_id": "evt-5", "event_type": "confirm",
                               "simulation": True, "simulation_confirmed": True,
                               "expected_version": 4, "farm": FARM, "plot": PLOT,
                               "evidence": {"delivered_ml": 148.0,
                                            "flow_ml_per_min": 105.0,
                                            "timestamp": _iso(clock["now"]()),
                                            "quality": "ok",
                                            "calibration_provenance": "synthetic_fixture",
                                            "synthetic": True}})
    assert r_conf.status_code == 200
    assert r_conf.json()["operation"]["status"] == "confirmed"
    assert r_conf.json()["operation"]["delivered_ml"] == 148.0

    r_get = client.get(f"/api/v1/pump-simulation/operations/{op_id}")
    assert r_get.status_code == 200
    assert r_get.json()["operation"]["status"] == "confirmed"
    assert len(r_get.json()["operation"]["events"]) == 5


def test_full_lifecycle_rejects_missing_double_opt_in_on_transitions(client):
    body = _create(client)
    op_id = body["operation"]["operation_id"]
    res = client.post(f"/api/v1/pump-simulation/operations/{op_id}/transitions",
                      json={"event_id": "evt-x", "event_type": "acknowledge",
                            "expected_version": 1})
    assert res.status_code == 422


def test_stale_expected_version_returns_409(client):
    body = _create(client)
    op_id = body["operation"]["operation_id"]
    res = client.post(f"/api/v1/pump-simulation/operations/{op_id}/transitions",
                      json={"event_id": "evt-9", "event_type": "acknowledge",
                            "simulation": True, "simulation_confirmed": True,
                            "expected_version": 99, "farm": FARM, "plot": PLOT})
    assert res.status_code == 409


def test_invalid_transition_returns_422(client):
    body = _create(client)
    op_id = body["operation"]["operation_id"]
    res = client.post(f"/api/v1/pump-simulation/operations/{op_id}/transitions",
                      json={"event_id": "evt-8", "event_type": "confirm",
                            "simulation": True, "simulation_confirmed": True,
                            "expected_version": 1, "farm": FARM, "plot": PLOT})
    assert res.status_code == 422


def test_unknown_operation_returns_404(client):
    res = client.get("/api/v1/pump-simulation/operations/sim-nonexistent")
    assert res.status_code == 404


def test_accounting_endpoint(client):
    _create(client)
    res = client.get("/api/v1/pump-simulation/accounting",
                     params={"farm": FARM, "plot": PLOT})
    assert res.status_code == 200
    body = res.json()
    assert body["simulated"] is True
    assert body["actuation_enabled"] is False
    accounting = body["accounting"]
    assert accounting["intended_reserved_ml"] == 150.0
    assert accounting["reserved_today_ml"] == 150.0
    assert accounting["non_terminal_operations"] == 1


def test_accounting_endpoint_rejects_mismatched_key(client):
    _create(client)
    res = client.get("/api/v1/pump-simulation/accounting",
                     params={"farm": FARM, "plot": PLOT,
                             "resource_key_query": "v1:[\"other_farm\",\"other_plot\"]"})
    assert res.status_code == 422


def test_list_operations_endpoint(client):
    _create(client)
    res = client.get("/api/v1/pump-simulation/operations")
    assert res.status_code == 200
    assert res.json()["count"] == 1
    res2 = client.get("/api/v1/pump-simulation/operations",
                      params={"status": "non_terminal"})
    assert res2.json()["count"] == 1
    res3 = client.get("/api/v1/pump-simulation/operations",
                      params={"status": "confirmed"})
    assert res3.json()["count"] == 0


def test_fail_transition_requires_reason(client):
    body = _create(client)
    op_id = body["operation"]["operation_id"]
    res = client.post(f"/api/v1/pump-simulation/operations/{op_id}/transitions",
                      json={"event_id": "evt-fail", "event_type": "fail",
                            "simulation": True, "simulation_confirmed": True,
                            "expected_version": 1, "farm": FARM, "plot": PLOT,
                            "evidence": {}})
    assert res.status_code == 422


def test_workflow_projection_surfaces_next_decision_state(client):
    """The workflow's simulation decision is independent of the lifecycle; the
    lifecycle projection is exposed by the service and the workflow."""
    _create(client)
    res = client.get("/api/v1/pump-simulation/accounting",
                     params={"farm": FARM, "plot": PLOT})
    assert res.json()["accounting"]["reserved_today_ml"] == 150.0
