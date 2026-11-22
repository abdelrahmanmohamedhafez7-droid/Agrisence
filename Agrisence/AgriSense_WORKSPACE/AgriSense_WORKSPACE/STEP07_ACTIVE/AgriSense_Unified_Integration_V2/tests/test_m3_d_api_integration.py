"""M3-D HTTP integration tests for the pump-simulation lifecycle endpoints."""
from datetime import datetime, timezone
import os
import tempfile

import pytest
from fastapi.testclient import TestClient

import api.app as api_module
from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation


@pytest.fixture
def client(monkeypatch, tmp_path):
    store = GreenhouseStore(str(tmp_path / "test.sqlite3"))
    monkeypatch.setattr(api_module, "store", store)
    monkeypatch.setattr(api_module, "pump_sim", PumpSimulation(store))
    return TestClient(api_module.app)


def _create_body(**overrides):
    body = {
        "event_id": "evt-1",
        "farm": "al_zahra", "plot": "A-7",
        "crop": "tomato", "medium": "mineral_soil",
        "moisture_method": "capacitive_calibrated",
        "environment": "open_field",
        "proposed_dose_ml": 150,
        "estimated_run_s": 85.7,
        "nominal_flow_ml_per_min": 105,
        "max_daily_ml": 400,
        "max_cycle_ml": 300,
        "max_run_s": 300,
        "payload": {"note": "test fixture"},
    }
    body.update(overrides)
    return body


def _create(client, **overrides):
    res = client.post("/api/v1/pump-simulation/operations", json=_create_body(**overrides))
    assert res.status_code == 200, res.text
    return res.json()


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


def test_create_duplicate_replay_returns_already_exists(client):
    _create(client)
    res = client.post("/api/v1/pump-simulation/operations", json=_create_body())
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


def test_create_conflicting_event_id_returns_409(client):
    _create(client)
    res = client.post("/api/v1/pump-simulation/operations",
                      json=_create_body(proposed_dose_ml=250))
    assert res.status_code == 409


def test_full_lifecycle_over_http(client):
    body = _create(client)
    op_id = body["operation"]["operation_id"]

    r_ack = client.post(f"/api/v1/pump-simulation/operations/{op_id}/transitions",
                        json={"event_id": "evt-2", "event_type": "acknowledge",
                              "expected_version": 1})
    assert r_ack.status_code == 200
    assert r_ack.json()["operation"]["status"] == "command_acknowledged"

    r_start = client.post(f"/api/v1/pump-simulation/operations/{op_id}/transitions",
                          json={"event_id": "evt-3", "event_type": "start",
                                "expected_version": 2})
    assert r_start.json()["operation"]["simulated_pump_running"] is True

    r_stop = client.post(f"/api/v1/pump-simulation/operations/{op_id}/transitions",
                         json={"event_id": "evt-4", "event_type": "stop",
                               "expected_version": 3})
    assert r_stop.json()["operation"]["status"] == "awaiting_confirmation"

    r_conf = client.post(f"/api/v1/pump-simulation/operations/{op_id}/transitions",
                         json={"event_id": "evt-5", "event_type": "confirm",
                               "expected_version": 4,
                               "evidence": {"delivered_ml": 145.0,
                                            "timestamp": datetime.now(timezone.utc).isoformat(),
                                            "calibration_provenance": "synthetic_fixture",
                                            "synthetic": True}})
    assert r_conf.status_code == 200
    assert r_conf.json()["operation"]["status"] == "confirmed"
    assert r_conf.json()["operation"]["delivered_ml"] == 145.0

    r_get = client.get(f"/api/v1/pump-simulation/operations/{op_id}")
    assert r_get.status_code == 200
    assert r_get.json()["operation"]["status"] == "confirmed"
    assert len(r_get.json()["operation"]["events"]) == 5


def test_stale_expected_version_returns_409(client):
    body = _create(client)
    op_id = body["operation"]["operation_id"]
    res = client.post(f"/api/v1/pump-simulation/operations/{op_id}/transitions",
                      json={"event_id": "evt-9", "event_type": "acknowledge",
                            "expected_version": 99})
    assert res.status_code == 409


def test_invalid_transition_returns_422(client):
    body = _create(client)
    op_id = body["operation"]["operation_id"]
    res = client.post(f"/api/v1/pump-simulation/operations/{op_id}/transitions",
                      json={"event_id": "evt-8", "event_type": "confirm",
                            "expected_version": 1})
    assert res.status_code == 422


def test_unknown_operation_returns_404(client):
    res = client.get("/api/v1/pump-simulation/operations/sim-nonexistent")
    assert res.status_code == 404


def test_accounting_endpoint(client):
    _create(client)
    res = client.get("/api/v1/pump-simulation/accounting",
                     params={"crop": "tomato", "medium": "mineral_soil",
                             "moisture_method": "capacitive_calibrated",
                             "environment": "open_field",
                             "farm": "al_zahra", "plot": "A-7"})
    assert res.status_code == 200
    body = res.json()
    assert body["simulated"] is True
    assert body["actuation_enabled"] is False
    accounting = body["accounting"]
    assert accounting["intended_reserved_ml"] == 150.0
    assert accounting["non_terminal_operations"] == 1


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
                            "expected_version": 1, "evidence": {}})
    assert res.status_code == 422
