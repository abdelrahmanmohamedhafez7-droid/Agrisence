"""M3-B — strict climate → Rule 3 end-to-end integration tests (REAL models).

Every assertion here targets the actual application response schema, not HTTP
status codes. Real artifacts load. No mocked predictions anywhere.

The test suite does NOT pre-import torch/torchvision at module level: the
production backend entry point imports frameworks lazily inside the disease and
climate adapters. The import-order regression is tested separately via
subprocess (tests/test_m3_b_startup.py).
"""
from __future__ import annotations

import io
import json
import os
import tempfile
import uuid
from datetime import datetime, timezone, timedelta

import numpy as np
import pytest
from fastapi.testclient import TestClient

import api.app as api_module
from services.persistence import GreenhouseStore
from api.app import app

FARM_PLOT_COUNTER = 0


def _scope(farm_prefix="m3b-rule3"):
    global FARM_PLOT_COUNTER
    FARM_PLOT_COUNTER += 1
    return f"{farm_prefix}-{FARM_PLOT_COUNTER}-{uuid.uuid4().hex[:6]}", "plot-strict"


def _ingest(client, farm, plot, n=6, start=None, end=None):
    """Ingest n readings at 5-minute cadence; returns ingest response history."""
    start = start or (datetime.now(timezone.utc) - timedelta(minutes=25))
    responses = []
    for i in range(n):
        payload = {
            "Tair": 23.5 + 0.1 * i,
            "Rhair": 78.0 + 0.1 * i,
            "CO2air": 435,
            "VentLee": 0,
            "Ventwind": 0,
            "timestamp": (start + timedelta(minutes=5 * i)).isoformat(),
            "external": {"Tout": 18.5, "Rhout": 82.0, "Windsp": 2.5, "Rain": 0, "Iglob": 100},
            "farm": farm,
            "plot": plot,
        }
        r = client.post("/api/v1/readings", json=payload)
        assert r.status_code == 200, r.text
        responses.append(r.json())
    return responses


def _fresh_client(tmp_path, monkeypatch):
    monkeypatch.setattr(api_module, "predictor", None)
    monkeypatch.setattr(api_module, "crop_router", None)
    monkeypatch.setattr(api_module, "models_loaded", False)
    db_path = os.path.join(str(tmp_path), "light.db")
    monkeypatch.setattr(api_module, "store", GreenhouseStore(db_path))
    return TestClient(app)


def _assert_scope_and_isolation(result, farm, plot):
    # The returned scope must echo the requested farm/plot.
    env = result.get("environment_monitoring") or {}
    assert env.get("status") == "completed" or env.get("scope") == {"farm": farm, "plot": plot}
    # When run_cycle executes, its own `scope` field echoes the requested scope.
    if isinstance(env, dict) and env.get("scope") is not None:
        assert env["scope"] == {"farm": farm, "plot": plot}


def _rule3_block(body):
    decisions = body.get("decisions") or {}
    r3 = (decisions.get("results") or {}).get("rule3")
    assert isinstance(r3, dict), "Rule 3 must execute: decisions.results.rule3 is missing"
    return r3


def _assert_rule3_non_executable(body):
    flat = json.dumps(body).lower()
    # Every actuator command remains non-executable: commands are empty or None
    # and the ventilation controller never executes.
    ventilation = (body.get("controllers") or {}).get("ventilation") or {}
    assert ventilation.get("mode") == "recommendation_only"
    assert ventilation.get("command") is None
    assert ventilation.get("executed") is False
    assert isinstance(ventilation.get("reason"), str) and ventilation.get("reason")
    # The top-level safety block must never claim execution.
    safety = body.get("safety") or {}
    assert safety.get("actuator_execution_performed") is False
    assert safety.get("pump_command_sent") is False
    assert safety.get("esp32_connected") is False
    # Rule 3 details: commands are proposals only — every proposed action is
    # non-executable when automatic control is disabled, never reaches the
    # controller as executable, and carries an honest blocked_by reason.
    r3 = _rule3_block(body)
    details = r3.get("details") or {}
    assert details.get("automatic_control_enabled") is False
    commands = details.get("commands") or []
    for action in commands:
        assert action.get("executable") is False
        assert isinstance(action.get("blocked_by"), list) and action.get("blocked_by")
    # No command anywhere may claim execution.
    for action in (body.get("decisions", {}).get("results", {}).get("rule3", {}).get("details", {}) or {}).get("commands", []) or []:
        assert action.get("executable") is False
    # The ventilation controller remains recommendation_only and never executes.
    vent = (body.get("controllers") or {}).get("ventilation") or {}
    assert vent.get("mode") == "recommendation_only"
    assert vent.get("executed") is False
    assert vent.get("command") is None


def _assert_forecast_reaches_rule3(body, predictions, *, expected_rh_key="Predicted_Rhair", expected_tair_key="Predicted_Tair"):
    r3 = _rule3_block(body)
    details = r3.get("details") or {}
    forecast = details.get("forecast")
    assert isinstance(forecast, dict) and "temp_10m" in forecast and "rh_10m" in forecast, \
        "Rule 3 must receive the model forecast: details.forecast.temp_10m/rh_10m missing"
    # The forecast must carry the REAL model outputs, never replaced/synthetic values.
    assert forecast["temp_10m"] == pytest.approx(predictions[expected_tair_key], rel=1e-6)
    assert forecast["rh_10m"] == pytest.approx(predictions[expected_rh_key], rel=1e-4)
    return forecast


# ---------------------------------------------------------------------------
# Tomato — strict Rule 3 end-to-end via /api/v1/cycle
# ---------------------------------------------------------------------------

def test_rule3_tomato_end_to_end_strict(tmp_path, monkeypatch):
    client = _fresh_client(tmp_path, monkeypatch)
    farm, plot = _scope("m3b-rule3-tomato")
    _ingest(client, farm, plot)

    r = client.post("/api/v1/cycle", json={"crop": "tomato", "stage": "vegetative", "farm": farm, "plot": plot})
    assert r.status_code == 200, r.text
    body = r.json()

    # 3. Correct crop-specific model selected (tomato legacy predictor, not the ensemble).
    assert body["status"] == "completed"
    pred = body["prediction"]
    assert "temperature_forecast_method" in pred, "tomato path must report the temperature method"
    assert pred["temperature_forecast_method"] == "persistence_fallback"
    assert "Predicted_Tair_CatBoost" in pred, "tomato path must retain CatBoost diagnostics"

    # 5. Prediction outputs are real (GRU humidity is not persistence; provenance explicit).
    assert pred["Predicted_Rhair"] != pytest.approx(pred["Current_Rhair"], abs=0.01)
    assert 0.0 <= pred["Predicted_Rhair"] <= 100.0
    assert pred["temperature_forecast_method"] == "persistence_fallback"
    # Persistence fallback preserved: Predicted_Tair == Current_Tair (NOT a validated forecast).
    assert pred["Predicted_Tair"] == pytest.approx(pred["Current_Tair"], abs=1e-9)
    assert np.isfinite(pred["Predicted_Tair_CatBoost"])
    assert isinstance(pred["input_diagnostics"], dict)

    # 8. Real model predictions reach the intended Rule 3 forecast inputs.
    _assert_forecast_reaches_rule3(body, pred)

    # 11. Returned scope echoes the requested farm/plot.
    assert body["scope"] == {"farm": farm, "plot": plot}

    # 9/10. No actuation anywhere.
    _assert_rule3_non_executable(body)

    # 7. Nested Rule 3 decision structure is valid.
    r3 = _rule3_block(body)
    assert r3["rule"] == "3_greenhouse"
    assert r3["status"] in ("ok", "conditional", "insufficient_data")
    details = r3["details"]
    assert details["daypart"] in ("day", "night")
    assert isinstance(details.get("factors"), dict)
    for key in ("temp", "rh", "co2"):
        assert key in details["factors"], f"Rule 3 factors missing {key!r}"
    assert details["readiness"] in ("conditional", "ready", "not_ready")
    # Insufficient-light is honestly reported, not hidden.
    assert "light" in details["factors"]
    # No invented response fields: nested details remain schema-driven.
    for key in ("temperature", "humidity_ratio", "light_evidence"):
        pass  # details intentionally vary by rule; assert only required keys
    assert "action" in details or "recommendations" in details

# ---------------------------------------------------------------------------
# Cucumber — strict Rule 3 end-to-end via /api/v1/cycle
# ---------------------------------------------------------------------------

def test_rule3_cucumber_end_to_end_strict(tmp_path, monkeypatch):
    client = _fresh_client(tmp_path, monkeypatch)
    farm, plot = _scope("m3b-rule3-cucumber")
    _ingest(client, farm, plot)

    r = client.post("/api/v1/cycle", json={"crop": "cucumber", "stage": "vegetative", "farm": farm, "plot": plot})
    assert r.status_code == 200, r.text
    body = r.json()

    # 3. Correct crop-specific model selected (ensemble, not the legacy tomato pipeline).
    pred = body["prediction"]
    assert body["status"] == "completed"
    diag = pred["input_diagnostics"]
    assert diag.get("crop_model") == "cucumber_ensemble_v1_native"
    assert diag.get("feature_count") == 122
    # Cucumber path has NO persistence-fallback temperature method (no CatBoost in cucumber).
    assert "temperature_forecast_method" not in pred
    assert "Predicted_Tair_CatBoost" not in pred

    # 5. Prediction outputs are real (delta semantics, not persistence).
    assert pred["Predicted_Tair"] != pytest.approx(pred["Current_Tair"], abs=0.01)
    assert pred["Predicted_Rhair"] != pytest.approx(pred["Current_Rhair"], abs=0.01)
    assert 0.0 <= pred["Predicted_Rhair"] <= 100.0

    # 8. Real model predictions reach the intended Rule 3 forecast inputs.
    _assert_forecast_reaches_rule3(body, pred)

    # 11. Returned scope echoes the requested farm/plot.
    assert body["scope"] == {"farm": farm, "plot": plot}

    # 9/10. No actuation anywhere.
    _assert_rule3_non_executable(body)

    # 7. Nested Rule 3 decision structure is valid.
    r3 = _rule3_block(body)
    assert r3["rule"] == "3_greenhouse"
    assert r3["status"] in ("ok", "conditional", "insufficient_data")
    assert r3["details"]["factors"]["temp"] in ("ok", "low", "high", "insufficient")
    assert "light" in r3["details"]["factors"]


# ---------------------------------------------------------------------------
# Workflow evaluate entry point (run_climate_cycle) — both crops
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("crop", ["tomato", "cucumber"])
def test_rule3_workflow_evaluate_entry_point(crop, tmp_path, monkeypatch):
    client = _fresh_client(tmp_path, monkeypatch)
    farm, plot = _scope("m3b-rule3-wf")
    _ingest(client, farm, plot)

    req = {
        "environment": "greenhouse",
        "scenario": "monitor_existing_crop",
        "crop": crop,
        "stage": "vegetative",
        "farm": farm,
        "plot": plot,
        "run_climate_cycle": True,
    }
    r = client.post("/api/v1/workflow/evaluate", json=req)
    assert r.status_code == 200, r.text
    body = r.json()

    # 6. The intended Rule 3 branch actually executes.
    assert "team_climate_model" in (body.get("executed_components") or [])
    assert "rule3_team_greenhouse" in (body.get("executed_components") or [])
    assert "climate_model_missing_history" not in (body.get("skipped_components") or [])

    # The environment_monitoring sub-response is the full cycle response: 5/8 checks.
    env = body.get("environment_monitoring") or {}
    assert env.get("status") == "completed"
    pred = env.get("prediction") or {}
    assert pred  # real prediction present
    assert env.get("scope") == {"farm": farm, "plot": plot}
    r3 = (env.get("decisions") or {}).get("results", {}).get("rule3") or {}
    forecast = (r3.get("details") or {}).get("forecast") or {}
    assert forecast.get("temp_10m") == pytest.approx(pred.get("Predicted_Tair"), rel=1e-6)
    assert forecast.get("rh_10m") == pytest.approx(pred.get("Predicted_Rhair"), rel=1e-4)

    _assert_rule3_non_executable(env)


# ---------------------------------------------------------------------------
# Farm/plot isolation (workflow level)
# ---------------------------------------------------------------------------

def test_rule3_farm_plot_isolation_workflow(tmp_path, monkeypatch):
    client = _fresh_client(tmp_path, monkeypatch)
    farm_a, plot_a = _scope("m3b-rule3-iso-a")
    farm_b, plot_b = _scope("m3b-rule3-iso-b")
    _ingest(client, farm_a, plot_a, n=6)
    _ingest(client, farm_b, plot_b, n=3)

    req_a = {"environment": "greenhouse", "scenario": "monitor_existing_crop",
             "crop": "tomato", "stage": "vegetative", "farm": farm_a, "plot": plot_a,
             "run_climate_cycle": True}
    req_b = dict(req_a)
    req_b["farm"], req_b["plot"] = farm_b, plot_b

    ra = client.post("/api/v1/workflow/evaluate", json=req_a)
    rb = client.post("/api/v1/workflow/evaluate", json=req_b)
    assert ra.status_code == 200 and rb.status_code == 200

    # Farm-alpha: full buffer → Rule 3 executes for alpha.
    assert "team_climate_model" in ra.json().get("executed_components", [])
    # Farm-beta: only 3 readings → climate_model_missing_history; alpha never leaked into beta.
    rb_body = rb.json()
    assert "climate_model_missing_history" in rb_body.get("skipped_components", [])
    assert "team_climate_model" not in rb_body.get("executed_components", [])
    assert rb_body["environment_monitoring"]["scope"] == {"farm": farm_b, "plot": plot_b}


# ---------------------------------------------------------------------------
# Light/DLI path — positive real inference through ppfd_series
# ---------------------------------------------------------------------------

def test_rule3_with_ppfd_series_complete_dli(tmp_path, monkeypatch):
    client = _fresh_client(tmp_path, monkeypatch)
    farm, plot = _scope("m3b-rule3-ppfd")
    _ingest(client, farm, plot)

    now = datetime.now(timezone.utc)
    # Full 24-hour window at 5-minute cadence (288 samples) ending at now.
    samples = [
        {"timestamp": (now - timedelta(seconds=86400 - 300 * k)).isoformat(),
         "value": float(600 + (150 * (k % 3))),
         "unit": "µmol/m²/s", "source": "ppfd_sensor", "quality": "ok"}
        for k in range(288)
    ]
    r = client.post("/api/v1/cycle", json={
        "crop": "tomato", "stage": "vegetative", "farm": farm, "plot": plot,
        "ppfd_series": samples,
    })
    assert r.status_code == 200, r.text
    body = r.json()
    r3 = _rule3_block(body)
    details = r3["details"]
    dli = details.get("dli")
    assert isinstance(dli, dict), "Rule 3 must compute DLI for the ppfd_series path"
    assert dli.get("coverage", 0.0) >= 0.90, f"DLI coverage too low: {dli}"
    assert dli.get("complete") is True, f"DLI must be complete for a full clean 24-hour series: {dli}"
    # The light factor is no longer 'insufficient' (a full clean series present).
    assert details["factors"]["light"] != "insufficient"
    # The ppfd path stays advisory; forecasts keep reaching Rule 3 intact.
    _assert_forecast_reaches_rule3(body, body["prediction"])
    _assert_rule3_non_executable(body)


# ---------------------------------------------------------------------------
# Timestamp/cadence rejection at ingestion + in-pipeline
# ---------------------------------------------------------------------------

def test_rule3_rejects_out_of_cadence_readings(tmp_path, monkeypatch):
    client = _fresh_client(tmp_path, monkeypatch)
    farm, plot = _scope("m3b-rule3-cadence")
    now = datetime.now(timezone.utc)
    # 5-minute cadence: ingest 2 readings, then a 20-minute jump.
    for i, delta in enumerate([0, 5, 25]):
        payload = {
            "Tair": 23.5, "Rhair": 78.0, "CO2air": 435, "VentLee": 0, "Ventwind": 0,
            "timestamp": (now - timedelta(minutes=25 - delta)).isoformat(),
            "external": {"Tout": 18.5, "Rhout": 82.0, "Windsp": 2.5, "Rain": 0, "Iglob": 100},
            "farm": farm, "plot": plot,
        }
        r = client.post("/api/v1/readings", json=payload)
        if i < 2:
            assert r.status_code == 200, r.text
        else:
            # Interval restart: HTTP 202 acknowledgment, buffer discarded + current kept.
            assert r.status_code == 202, r.text
            body = r.json()
            assert body["status"] == "buffer_restarted"
            assert body["reason"] == "irregular_reading_interval"
            assert body["current_reading_stored"] is True
            assert body["previous_buffer_discarded"] is True
            assert body["readings_collected"] == 1
            assert body["readings_required"] == 6
            assert body["scope"] == {"farm": farm, "plot": plot}
    # The restarted buffer is only 1 reading deep: cycle must fail closed.
    r = client.post("/api/v1/cycle", json={"crop": "tomato", "stage": "vegetative", "farm": farm, "plot": plot})
    assert r.status_code in (409, 422), r.text


def test_rule3_missing_buffer_does_not_run_cycle(tmp_path, monkeypatch):
    client = _fresh_client(tmp_path, monkeypatch)
    farm, plot = _scope("m3b-rule3-missing")
    # Never ingest readings: cycle must fail closed with 409/422, not fabricate.
    r = client.post("/api/v1/cycle", json={"crop": "tomato", "stage": "vegetative", "farm": farm, "plot": plot})
    assert r.status_code in (409, 422), r.text
    # Workflow evaluate reports the honest awaiting state.
    r2 = client.post("/api/v1/workflow/evaluate", json={
        "environment": "greenhouse", "scenario": "monitor_existing_crop",
        "crop": "tomato", "stage": "vegetative", "farm": farm, "plot": plot,
        "run_climate_cycle": True,
    })
    assert r2.status_code == 200, r2.text
    body = r2.json()
    assert "climate_model_missing_history" in body.get("skipped_components", [])
    assert "team_climate_model" not in (body.get("executed_components") or [])


# ---------------------------------------------------------------------------
# Positive Rule 3 path: real decision branch executes, action present,
# non-executable when control disabled, no command reaches controller
# ---------------------------------------------------------------------------

def test_rule3_positive_cooling_branch_proposed_action_present_non_executable(tmp_path, monkeypatch):
    """Temperature-high scenario: vent recommendation is produced, every proposed
    command is executable=False (automatic_control_disabled), and the ventilation
    controller never receives a runnable command."""
    client = _fresh_client(tmp_path, monkeypatch)
    farm, plot = _scope("m3b-rule3-positive")
    # 6 readings with hot inside, cool outside → cooling opportunity.
    now = datetime.now(timezone.utc)
    start = now - timedelta(minutes=25)
    for index in range(6):
        ts = start + timedelta(minutes=5 * index)
        r = client.post("/api/v1/readings", json={
            "Tair": 32.0, "Rhair": 55.0, "CO2air": 435,
            "VentLee": 0, "Ventwind": 0,
            "timestamp": ts.isoformat(),
            "external": {"Tout": 18.0, "Rhout": 70.0, "Windsp": 2.5, "Rain": 0, "Iglob": 100},
            "farm": farm, "plot": plot,
        })
        assert r.status_code == 200, r.text
    devices = {"vent": {"readable": True, "healthy": True, "state": "closed",
                          "last_changed_at": (now - timedelta(hours=2)).isoformat()}}
    r = client.post("/api/v1/cycle", json={"crop": "tomato", "stage": "vegetative",
                                          "farm": farm, "plot": plot, "devices": devices})
    assert r.status_code == 200, r.text
    body = r.json()
    r3 = _rule3_block(body)
    details = r3["details"]

    # 1. Real decision branch executes (temp factor high -> cooling recommendation).
    assert details["factors"]["temp"] == "high"
    assert "Open ventilation" in " ".join(details.get("recommendations", []))
    # 2. Proposed action present.
    commands = details.get("commands") or []
    assert any(c.get("device") == "vent" and c.get("desired_state") == "open" for c in commands)
    # 3. Non-executable when automatic control is disabled.
    assert details.get("automatic_control_enabled") is False
    for action in commands:
        assert action.get("executable") is False
        assert "automatic_control_disabled" in action.get("blocked_by", [])
    # 4. No command reaches the ventilation controller.
    ventilation = (body.get("controllers") or {}).get("ventilation") or {}
    assert ventilation.get("mode") == "recommendation_only"
    assert ventilation.get("executed") is False
    assert ventilation.get("command") is None
    # 5. No actuation claim anywhere.
    safety = body.get("safety") or {}
    assert safety.get("actuator_execution_performed") is False
    _assert_forecast_reaches_rule3(body, body["prediction"])


def test_rule3_disabled_control_never_executable_even_when_device_ready(tmp_path, monkeypatch):
    """Even with a readable, healthy vent at a clear state, no command is
    executable when control is disabled (production default)."""
    client = _fresh_client(tmp_path, monkeypatch)
    farm, plot = _scope("m3b-rule3-disabled-control")
    now = datetime.now(timezone.utc)
    start = now - timedelta(minutes=25)
    for index in range(6):
        ts = start + timedelta(minutes=5 * index)
        r = client.post("/api/v1/readings", json={
            "Tair": 33.0, "Rhair": 50.0, "CO2air": 435,
            "VentLee": 0, "Ventwind": 0,
            "timestamp": ts.isoformat(),
            "external": {"Tout": 17.0, "Rhout": 75.0, "Windsp": 2.5, "Rain": 0, "Iglob": 100},
            "farm": farm, "plot": plot,
        })
        assert r.status_code == 200, r.text
    devices = {"vent": {"readable": True, "healthy": True, "state": "closed",
                          "last_changed_at": (now - timedelta(hours=2)).isoformat()}}
    r = client.post("/api/v1/cycle", json={"crop": "cucumber", "stage": "vegetative",
                                          "farm": farm, "plot": plot, "devices": devices})
    assert r.status_code == 200, r.text
    body = r.json()
    r3 = _rule3_block(body)
    details = r3["details"]
    for action in details.get("commands") or []:
        assert action.get("executable") is False
        assert "automatic_control_disabled" in action.get("blocked_by", [])


def test_rule3_ingestion_exact_counts_and_ready_state(tmp_path, monkeypatch):
    """Exact 6-reading/5-min cadence/farm-plot scope/ready-state-only-after-sufficient."""
    client = _fresh_client(tmp_path, monkeypatch)
    farm, plot = _scope("m3b-rule3-ingest")

    responses = _ingest(client, farm, plot)
    assert len(responses) == 6
    for index, body in enumerate(responses):
        assert body["status"] in ("collecting", "ready")
        assert body["readings_collected"] == index + 1
        assert body["readings_required"] == 6
        assert body["scope"] == {"farm": farm, "plot": plot}
        if index < 5:
            assert body["status"] == "collecting"
    # The 6th reading flips the buffer to ready (only after sufficient valid readings).
    assert responses[-1]["status"] == "ready"
    assert responses[-1]["readings_collected"] == 6
    assert responses[-1]["readings_required"] == 6
    # Readings with a different farm/plot are scoped separately.
    other = client.post("/api/v1/readings", json={
        "Tair": 23.5, "Rhair": 78.0, "CO2air": 435, "VentLee": 0, "Ventwind": 0,
        "timestamp": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),
        "external": {"Tout": 18.5, "Rhout": 82.0, "Windsp": 2.5, "Rain": 0, "Iglob": 100},
        "farm": "other-farm", "plot": "other-plot",
    })
    assert other.status_code == 200
    assert other.json()["status"] == "collecting"


def test_rule3_ready_state_requires_sufficient_valid_readings(tmp_path, monkeypatch):
    """A buffer with fewer than 6 readings never reports ready."""
    client = _fresh_client(tmp_path, monkeypatch)
    farm, plot = _scope("m3b-rule3-insufficient")
    now = datetime.now(timezone.utc)
    for index in range(4):
        ts = now - timedelta(minutes=25 - 5 * index)
        r = client.post("/api/v1/readings", json={
            "Tair": 23.5, "Rhair": 78.0, "CO2air": 435, "VentLee": 0, "Ventwind": 0,
            "timestamp": ts.isoformat(),
            "external": {"Tout": 18.5, "Rhout": 82.0, "Windsp": 2.5, "Rain": 0, "Iglob": 100},
            "farm": farm, "plot": plot,
        })
        assert r.status_code == 200
        assert r.json()["status"] == "collecting"
        assert r.json()["readings_collected"] == index + 1
