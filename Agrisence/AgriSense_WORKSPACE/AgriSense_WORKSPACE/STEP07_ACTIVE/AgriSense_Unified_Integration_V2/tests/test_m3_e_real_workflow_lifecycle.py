"""CP05-3: real climate artifacts and the public simulated vent lifecycle.

All measurements are explicitly synthetic test evidence. Time is frozen at the
server boundary; no prediction, controller, rule, or operation is mocked.
"""
import json
import math
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
from tests import trusted_adapter_support
import api.app as api_module
from services.persistence import GreenhouseStore
from services.vent_simulation import VentSimulation
from test_m3_e_vent_fault_assessment import _snapshot

FARM = "cp05-farm"
NOW = datetime(2026, 4, 10, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def env(tmp_path, monkeypatch):
    clock = {"now": NOW - timedelta(minutes=35)}
    # The readings buffer has its own future-input check. Freeze that check as
    # well as the API clock, without replacing parsing or cadence validation.
    import data_collection.data_buffer as buffer_module
    class _ClockMeta(type):
        def __instancecheck__(cls, value):
            return isinstance(value, datetime)
    class _ClockDateTime(datetime, metaclass=_ClockMeta):
        @classmethod
        def now(cls, tz=None):
            current = clock["now"]
            return current.astimezone(tz) if tz else current.replace(tzinfo=None)
    monkeypatch.setattr(buffer_module, "datetime", _ClockDateTime)
    store = GreenhouseStore(tmp_path / "http.sqlite3")
    monkeypatch.setattr(api_module, "_now_utc", lambda: clock["now"])
    monkeypatch.setattr(api_module, "store", store)
    monkeypatch.setattr(api_module, "vent_sim", VentSimulation(store))
    monkeypatch.setattr(api_module, "predictor", None)
    monkeypatch.setattr(api_module, "crop_router", None)
    monkeypatch.setattr(api_module, "models_loaded", False)
    api_module._clear_all_buffers()
    with TestClient(api_module.app,
                    headers=trusted_adapter_support.adapter_headers(monkeypatch)) as client:
        yield SimpleNamespace(client=client, store=store, clock=clock, monkeypatch=monkeypatch)
    api_module._clear_all_buffers()


def _post(env, path, payload):
    r = env.client.post(path, json=payload)
    assert r.status_code == 200, r.text
    return r.json()


def _readings(env, plot, temp=30.5, rh=70.0, tout=25.0, rhout=55.0):
    env.clock["now"] = NOW
    for i in range(6):
        timestamp = NOW - timedelta(minutes=5 * (5 - i))
        payload = {"farm": FARM, "plot": plot, "timestamp": timestamp.isoformat(),
                   "Tair": temp, "Rhair": rh, "CO2air": 500, "VentLee": 0, "Ventwind": 0,
                   "external": {"Tout": tout, "Rhout": rhout, "Windsp": 2.0, "Rain": 0, "Iglob": 100}}
        result = _post(env, "/api/v1/readings", payload)
        assert result["readings_collected"] == i + 1
        assert result["status"] == ("ready" if i == 5 else "collecting")


def _measurement(value, unit, timestamp):
    return {"value": value, "unit": unit, "timestamp": timestamp.isoformat(),
            "quality": "ok", "source": "synthetic_fixture"}


def _safety(env, plot, window=None, temp=30.5, rh=70.0, tout=25.0, rhout=55.0):
    now = env.clock["now"]
    evidence = {"air_t": _measurement(temp, "°C", now), "air_rh": _measurement(rh, "%RH", now),
        "outside_t": _measurement(tout, "°C", now), "outside_rh": _measurement(rhout, "%RH", now),
        "weather_safety": {"provenance": "synthetic_fixture", "hazard_state": "clear", "quality": "ok",
            "timestamp": now.isoformat(), "scope": {"farm": FARM, "plot": plot},
            "wind_speed_m_s": 2.0, "rain_mm": 0.0}}
    if window:
        evidence["window"] = window
    return evidence


def _init(env, plot, window):
    out = _post(env, "/api/v1/vent-simulation/initialize", {"event_id": f"init-{plot}-{window}",
        "farm": FARM, "plot": plot, "window": window, "state": "closed", "quality": "ok",
        "initialization_evidence": {"provenance": "synthetic_fixture", "synthetic": True},
        "simulation": True, "simulation_confirmed": True})
    assert out["state"]["reported_state"] == "closed"
    assert out["actuation_enabled"] is False


def _workflow(env, crop, plot, safety):
    body = _post(env, "/api/v1/workflow/evaluate", {"environment": "greenhouse",
        "scenario": "monitor_existing_crop", "crop": crop, "stage": "vegetative",
        "farm": FARM, "plot": plot, "run_climate_cycle": True,
        "climate_context": {"ventilation_safety": safety}})
    assert body["environment_monitoring"]["status"] == "completed"
    assert body["ventilation"] == body["environment_monitoring"]["controllers"]["ventilation"]
    assert body["safety"]["actuator_execution_performed"] is False
    assert body["ventilation"]["physical_vent_command"] is False
    return body


@pytest.mark.parametrize("order", [("tomato", "cucumber"), ("cucumber", "tomato")])
def test_sequential_real_models_are_initialized_and_isolated(env, order):
    for crop in ("tomato", "cucumber"):
        _init(env, crop, "a")
        _init(env, crop, "b")
    for crop in ("tomato", "cucumber"):
        _readings(env, crop, temp=30.5 if crop == "tomato" else 31.5)
    env.clock["now"] = NOW
    before = _snapshot(env.store)
    predictions = {}
    for crop in order:
        temp = 30.5 if crop == "tomato" else 31.5
        body = _workflow(env, crop, crop, _safety(env, crop, temp=temp))
        cycle = body["environment_monitoring"]
        pred = cycle["prediction"]
        predictions[crop] = pred
        assert pred["Current_Tair"] == pytest.approx(temp)
        assert math.isfinite(pred["Predicted_Tair"]) and math.isfinite(pred["Predicted_Rhair"])
        if crop == "tomato":
            assert pred["temperature_forecast_method"] == "persistence_fallback"
            assert math.isfinite(pred["Predicted_Tair_CatBoost"])
            assert pred["Predicted_Rhair"] != pytest.approx(pred["Current_Rhair"])
        else:
            assert pred["input_diagnostics"]["crop_model"] == "cucumber_ensemble_v1_native"
            assert pred["Predicted_Tair"] != pytest.approx(pred["Current_Tair"])
        rule = cycle["decisions"]["results"]["rule3"]
        assert rule["details"]["forecast"]["temp_10m"] == pytest.approx(pred["Predicted_Tair"])
        assert body["ventilation"]["source_decision"] == rule
        assert body["ventilation"]["windows"]["a"]["decision"]["scope"]["plot"] == crop
        assert body["ventilation"]["windows"]["b"]["decision"]["scope"]["plot"] == crop
        print("TRACE", json.dumps({"order": order, "crop": crop, "current_t": pred["Current_Tair"],
              "current_rh": pred["Current_Rhair"], "pred_t": pred["Predicted_Tair"],
              "pred_rh": pred["Predicted_Rhair"], "catboost_t": pred.get("Predicted_Tair_CatBoost"),
              "rule3_temp": rule["details"]["factors"]["temp"]}))
    tomato_pipeline = api_module.predictor
    cucumber_pipeline = api_module.crop_router.get_pipeline("cucumber")
    assert tomato_pipeline.is_loaded is True and cucumber_pipeline.is_loaded is True
    assert tomato_pipeline is not cucumber_pipeline
    first = order[0]
    repeated = _workflow(env, first, first, _safety(
        env, first, temp=30.5 if first == "tomato" else 31.5))
    assert repeated["environment_monitoring"]["prediction"] == predictions[first]
    assert api_module.predictor is tomato_pipeline
    assert api_module.crop_router.get_pipeline("cucumber") is cucumber_pipeline
    assert set(env.client.get("/api/v1/health").json()["loaded_crop_models"]) == {"tomato", "cucumber"}
    assert _snapshot(env.store) == before


def test_cucumber_only_health_does_not_claim_tomato_loaded(env):
    _init(env, "cucumber", "a")
    _readings(env, "cucumber")
    env.clock["now"] = NOW
    _workflow(env, "cucumber", "cucumber", _safety(env, "cucumber", "a"))
    health = env.client.get("/api/v1/health").json()
    assert "cucumber" in health["loaded_crop_models"]
    assert "tomato" not in health["loaded_crop_models"]


def _operation_body(crop, plot, window, evidence, event_id, **extra):
    return {"event_id": event_id, "farm": FARM, "plot": plot, "window": window,
            "crop": crop, "stage": "vegetative", "environment": "greenhouse",
            **{k: v for k, v in evidence.items() if k != "window"},
            "simulation": True, "simulation_confirmed": True, **extra}


def _state(env, plot, window):
    result = env.client.get("/api/v1/vent-simulation/state",
                            params={"farm": FARM, "plot": plot, "window": window})
    assert result.status_code == 200, result.text
    assert result.json()["actuation_enabled"] is False
    return result.json()["state"]


def _transition(env, plot, window, oid, event, version, evidence=None, reported=None):
    payload = {"event_id": f"{oid}-{event}", "event_type": event, "expected_version": version,
               "farm": FARM, "plot": plot, "window": window,
               "simulation": True, "simulation_confirmed": True}
    if evidence:
        payload.update({k: v for k, v in evidence.items() if k != "window"})
    if reported:
        payload.update(reported_state=reported, reported_quality="ok",
                       evidence_timestamp=env.clock["now"].isoformat(), provenance="synthetic_fixture")
    result = _post(env, f"/api/v1/vent-simulation/operations/{oid}/transitions", payload)
    assert result["actuation_enabled"] is False
    return result


def _complete(env, plot, window, op, evidence, target):
    oid = op["operation_id"]
    assert _transition(env, plot, window, oid, "acknowledge", 1)["status"] == "acknowledged"
    if target == "open":
        unsafe = dict(evidence)
        unsafe["weather_safety"] = {**evidence["weather_safety"], "hazard_state": "adverse"}
        before = _snapshot(env.store)
        denied = env.client.post(f"/api/v1/vent-simulation/operations/{oid}/transitions", json={
            "event_id": f"{oid}-unsafe-start", "event_type": "movement_start", "expected_version": 2,
            "farm": FARM, "plot": plot, "window": window, "simulation": True,
            "simulation_confirmed": True, **{k: v for k, v in unsafe.items() if k != "window"}})
        assert denied.status_code == 422, denied.text
        assert "safety revalidation failed" in denied.json()["detail"]
        assert _snapshot(env.store) == before
    assert _transition(env, plot, window, oid, "movement_start", 2, evidence=evidence)["status"] == "moving"
    assert _transition(env, plot, window, oid, "result_pending", 3)["status"] == "result_pending"
    assert _transition(env, plot, window, oid, "confirm", 4, reported=target)["status"] == "confirmed"
    result = env.client.get(f"/api/v1/vent-simulation/operations/{oid}",
                            params={"farm": FARM, "plot": plot, "window": window})
    assert result.status_code == 200, result.text
    assert result.json()["operation"]["status"] == "confirmed"


def _append_reading(env, plot, timestamp, temp, tout):
    env.clock["now"] = timestamp
    result = _post(env, "/api/v1/readings", {"farm": FARM, "plot": plot,
        "timestamp": timestamp.isoformat(), "Tair": temp, "Rhair": 70.0,
        "CO2air": 500, "VentLee": 0, "Ventwind": 0,
        "external": {"Tout": tout, "Rhout": 55.0, "Windsp": 2.0, "Rain": 0, "Iglob": 100}})
    assert result["status"] == "ready" and result["readings_collected"] == 6


@pytest.mark.parametrize("crop", ["tomato", "cucumber"])
def test_real_workflow_manual_precedence_open_and_recovery_close(env, crop):
    plot = f"{crop}-lifecycle"
    _init(env, plot, "a")
    _init(env, plot, "b")
    _readings(env, plot)
    env.clock["now"] = NOW
    evidence = _safety(env, plot, "a")
    before = _snapshot(env.store)
    body = _workflow(env, crop, plot, evidence)
    vent = body["ventilation"]
    assert vent["decision"]["authorized_movement"]["to"] == "open"
    assert _snapshot(env.store) == before

    # An adverse measured weather input must not produce or create movement.
    bad = _safety(env, plot, "a")
    bad["weather_safety"]["hazard_state"] = "adverse"
    unsafe = _workflow(env, crop, plot, bad)["ventilation"]
    assert unsafe["decision"]["authorized_movement"] is None
    rejected = env.client.post("/api/v1/vent-simulation/operations",
        json=_operation_body(crop, plot, "a", bad, f"{crop}-unsafe"))
    assert rejected.status_code == 422, rejected.text
    assert _snapshot(env.store) == before

    # Automatic creation loses to an active, explicitly recorded manual override.
    override = _post(env, "/api/v1/vent-simulation/overrides", {
        "event_id": f"{crop}-override", "farm": FARM, "plot": plot, "window": "a",
        "requested_position": "closed", "operator": "test-operator", "reason": "simulation test",
        "duration_s": 600, "simulation": True, "simulation_confirmed": True})["override"]
    group = _workflow(env, crop, plot, _safety(env, plot))["ventilation"]
    assert group["windows"]["a"]["state"]["manual_override"]["override_id"] == override["override_id"]
    assert group["windows"]["b"]["state"]["manual_override"] is None
    rejected = env.client.post("/api/v1/vent-simulation/operations",
        json=_operation_body(crop, plot, "a", evidence, f"{crop}-auto-blocked"))
    assert rejected.status_code == 409, rejected.text
    assert "under manual override" in rejected.json()["detail"]
    _post(env, f"/api/v1/vent-simulation/overrides/{override['override_id']}/release", {
        "event_id": f"{crop}-release", "farm": FARM, "plot": plot, "window": "a",
        "expected_version": 1, "simulation": True, "simulation_confirmed": True})

    op_response = _post(env, "/api/v1/vent-simulation/operations",
        _operation_body(crop, plot, "a", evidence, f"{crop}-open"))
    assert op_response["actuation_enabled"] is False
    op = op_response["operation"]
    assert op["desired_state"] == "open" and op["status"] == "awaiting_ack"
    _complete(env, plot, "a", op, evidence, "open")
    assert _state(env, plot, "a")["reported_state"] == "open"
    assert _state(env, plot, "b")["reported_state"] == "closed"
    # Restart the simulation service on a newly opened store, preserving state.
    restarted = GreenhouseStore(env.store.db_path)
    env.monkeypatch.setattr(api_module, "vent_sim", VentSimulation(restarted))
    assert _state(env, plot, "a")["reported_state"] == "open"
    assert _state(env, plot, "b")["reported_state"] == "closed"

    # New cadenced evidence clears demand after the open dwell; forecast remains advisory.
    _append_reading(env, plot, NOW + timedelta(minutes=5), 25.5, 22.0)
    _append_reading(env, plot, NOW + timedelta(minutes=10), 25.5, 22.0)
    env.clock["now"] = NOW + timedelta(minutes=10)
    cool = _safety(env, plot, "a", temp=25.5, tout=22.0)
    before = _snapshot(env.store)
    response = _workflow(env, crop, plot, cool)
    close = response["ventilation"]["decision"]
    assert close["status"] == "recommend_close", close
    assert close["authorized_movement"]["to"] == "closed"
    assert _snapshot(env.store) == before
    op2 = _post(env, "/api/v1/vent-simulation/operations",
        _operation_body(crop, plot, "a", cool, f"{crop}-close"))["operation"]
    assert op2["desired_state"] == "closed"
    _complete(env, plot, "a", op2, cool, "closed")
    assert _state(env, plot, "a")["reported_state"] == "closed"
    assert _state(env, plot, "b")["reported_state"] == "closed"
    # Window B has its own override authority and can be moved manually only
    # through a separate, explicitly opted-in simulated operation.
    b_override = _post(env, "/api/v1/vent-simulation/overrides", {
        "event_id": f"{crop}-manual-b", "farm": FARM, "plot": plot, "window": "b",
        "requested_position": "open", "operator": "test-operator", "reason": "simulation test",
        "duration_s": 600, "simulation": True, "simulation_confirmed": True})["override"]
    cool_b = _safety(env, plot, "b", temp=25.5, tout=22.0)
    bad_b = _safety(env, plot, "b", temp=25.5, tout=22.0)
    bad_b["weather_safety"]["hazard_state"] = "adverse"
    before_manual = _snapshot(env.store)
    denied = env.client.post("/api/v1/vent-simulation/operations", json=_operation_body(
        crop, plot, "b", bad_b, f"{crop}-manual-unsafe", manual_override_id=b_override["override_id"]))
    assert denied.status_code == 422, denied.text
    assert _snapshot(env.store) == before_manual
    manual = _post(env, "/api/v1/vent-simulation/operations", _operation_body(
        crop, plot, "b", cool_b, f"{crop}-manual-open", manual_override_id=b_override["override_id"]))["operation"]
    assert manual["manual"] is True and manual["override_id"] == b_override["override_id"]
    assert manual["desired_state"] == "open"
    _complete(env, plot, "b", manual, cool_b, "open")
    assert _state(env, plot, "a")["reported_state"] == "closed"
    assert _state(env, plot, "b")["reported_state"] == "open"
    group = _workflow(env, crop, plot, _safety(env, plot, temp=25.5, tout=22.0))["ventilation"]
    assert group["windows"]["a"]["state"]["reported_state"] == "closed"
    assert group["windows"]["b"]["state"]["reported_state"] == "open"
    assert group["windows"]["b"]["state"]["manual_override"]["override_id"] == b_override["override_id"]

    pred = response["environment_monitoring"]["prediction"]
    print("RECOVERY", json.dumps({"crop": crop, "pred_t": pred["Predicted_Tair"],
          "pred_rh": pred["Predicted_Rhair"], "decision": close["status"],
          "after_recovery": {"a": "closed", "b": "closed"},
          "after_manual": {"a": "closed", "b": "open"}}))
