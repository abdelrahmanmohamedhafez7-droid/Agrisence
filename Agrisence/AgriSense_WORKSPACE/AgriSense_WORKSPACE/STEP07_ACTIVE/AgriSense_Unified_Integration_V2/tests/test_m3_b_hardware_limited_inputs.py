"""M3-B — Hardware-limited input acceptance tests (owner inventory).

The owner inventory (docs/M3/OWNER_HARDWARE_INVENTORY_V1.json) contains NO CO2
sensor, NO dedicated PPFD sensor, NO vent-state feedback, NO wind-speed, NO
rain gauge, and NO continuous tank percentage sensor. These tests prove that
missing physical capabilities are explicitly rejected/reported — never
silently fabricated, replaced with zero, accepted as validated, or hidden.
"""
import io
import json
from datetime import datetime, timezone, timedelta

import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
from tests import trusted_adapter_support
from PIL import Image

import api.app as api_module
from api.app import app


def _valid_reading(farm, plot, ts, **overrides):
    payload = {
        "Tair": 23.5, "Rhair": 78.0, "CO2air": 435, "VentLee": 0, "Ventwind": 0,
        "timestamp": ts.isoformat(),
        "external": {"Tout": 18.5, "Rhout": 82.0, "Windsp": 2.5, "Rain": 0, "Iglob": 100},
        "farm": farm, "plot": plot,
    }
    payload.update(overrides)
    return payload


def _client(tmp_path, monkeypatch):
    monkeypatch.setattr(api_module, "predictor", None)
    monkeypatch.setattr(api_module, "crop_router", None)
    monkeypatch.setattr(api_module, "models_loaded", False)
    return TestClient(app, headers=trusted_adapter_support.adapter_headers(monkeypatch))


def _seq(client, farm="hw-lim", plot="plot", n=6, start=None):
    start = start or (datetime.now(timezone.utc) - timedelta(minutes=30))
    for i in range(n):
        r = client.post("/api/v1/readings",
                        json=_valid_reading(farm, plot, start + timedelta(minutes=5*i)))
        assert r.status_code == 200, r.text
    return r


# ---------------------------------------------------------------------------
# Missing physical capabilities — rejected or honestly reported
# ---------------------------------------------------------------------------

def test_missing_co2air_is_rejected_not_fabricated(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    ts = datetime.now(timezone.utc) - timedelta(minutes=5)
    payload = _valid_reading("hw-lim-co2", "plot-co2", ts)
    del payload["CO2air"]
    r = client.post("/api/v1/readings", json=payload)
    assert r.status_code == 422, r.text
    detail = r.json().get("detail", "")
    assert "CO2air" in detail or "Missing required" in detail


def test_missing_iglob_is_rejected_not_fabricated(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    ts = datetime.now(timezone.utc) - timedelta(minutes=5)
    payload = _valid_reading("hw-lim-iglob", "plot-iglob", ts)
    del payload["external"]["Iglob"]
    r = client.post("/api/v1/readings", json=payload)
    assert r.status_code == 422, r.text
    assert "Iglob" in r.json().get("detail", "") or "Missing" in r.json().get("detail", "")


def test_missing_ventLee_is_rejected_not_fabricated(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    ts = datetime.now(timezone.utc) - timedelta(minutes=5)
    payload = _valid_reading("hw-lim-ventLee", "plot-ventLee", ts)
    del payload["VentLee"]
    r = client.post("/api/v1/readings", json=payload)
    assert r.status_code == 422, r.text
    assert "VentLee" in r.json().get("detail", "") or "Missing" in r.json().get("detail", "")


def test_missing_ventwind_is_rejected_not_fabricated(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    ts = datetime.now(timezone.utc) - timedelta(minutes=5)
    payload = _valid_reading("hw-lim-ventwind", "plot-ventwind", ts)
    del payload["Ventwind"]
    r = client.post("/api/v1/readings", json=payload)
    assert r.status_code == 422, r.text
    assert "Ventwind" in r.json().get("detail", "") or "Missing" in r.json().get("detail", "")


def test_missing_outdoor_weather_features_is_rejected(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    ts = datetime.now(timezone.utc) - timedelta(minutes=5)
    payload = _valid_reading("hw-lim-weather", "plot-weather", ts)
    del payload["external"]["Tout"]
    del payload["external"]["Rhout"]
    del payload["external"]["Windsp"]
    del payload["external"]["Rain"]
    r = client.post("/api/v1/readings", json=payload)
    assert r.status_code == 422, r.text


def test_lux_instead_of_iglob_rejected(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    ts = datetime.now(timezone.utc) - timedelta(minutes=5)
    payload = _valid_reading("hw-lim-lux", "plot-lux", ts)
    # BH1750 lux cannot substitute for Iglob (W/m²)
    payload["external"]["Iglob"] = {"value": 5000.0, "unit": "lux", "timestamp": ts.isoformat(), "quality": "ok"}
    r = client.post("/api/v1/readings", json=payload)
    assert r.status_code == 422, r.text
    detail = r.json().get("detail", "")
    assert "unit" in detail.lower() or "expected" in detail.lower() or "Iglob" in detail


def test_unsupported_co2_gas_sensor_unit_rejected(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    ts = datetime.now(timezone.utc) - timedelta(minutes=5)
    payload = _valid_reading("hw-lim-mq135", "plot-mq135", ts)
    # MQ-135 raw voltage cannot substitute for CO2air (ppm)
    payload["CO2air"] = {"value": 1.8, "unit": "V", "timestamp": ts.isoformat(), "quality": "ok"}
    r = client.post("/api/v1/readings", json=payload)
    assert r.status_code == 422, r.text


def test_stale_structured_measurement_rejected(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    ts = datetime.now(timezone.utc) - timedelta(minutes=5)
    payload = _valid_reading("hw-lim-stale", "plot-stale", ts)
    # Old envelope timestamp far from reading reference -> rejected
    payload["CO2air"] = {"value": 435.0, "unit": "ppm", "timestamp": (ts - timedelta(hours=10)).isoformat(), "quality": "ok"}
    r = client.post("/api/v1/readings", json=payload)
    assert r.status_code == 422, r.text


def test_invalid_quality_measurement_rejected(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    ts = datetime.now(timezone.utc) - timedelta(minutes=5)
    payload = _valid_reading("hw-lim-quality", "plot-quality", ts)
    payload["CO2air"] = {"value": 435.0, "unit": "ppm", "timestamp": ts.isoformat(), "quality": "stale"}
    r = client.post("/api/v1/readings", json=payload)
    assert r.status_code == 422, r.text


# ---------------------------------------------------------------------------
# Independent Rule 4 + disease monitoring stay usable (no climate history)
# ---------------------------------------------------------------------------

def test_disease_monitor_works_when_climate_unavailable(tmp_path, monkeypatch):
    """An honest partial-monitoring response is returned when climate can't
    be constructed; disease inference still runs (separate scope)."""
    client = _client(tmp_path, monkeypatch)
    # No readings ingested — climate stays unavailable.
    # A contentful frame: a uniform one is refused by the reviewed input-safety guard before
    # inference, which is a different control from the one this test is about.
    img = Image.new("RGB", (1400, 900), (34, 120, 40))
    pixels = []
    for y in range(900):
        for x in range(1400):
            shift = (x * 110) // 1399
            ripple = 22 if ((x // 40) + (y // 40)) % 2 else -15
            pixels.append((max(0, min(255, 34 + shift + ripple)),
                           max(0, min(255, 120 + shift // 2)),
                           max(0, min(255, 40 + ripple))))
    img.putdata(pixels)
    buf = io.BytesIO(); img.save(buf, format="JPEG"); img_bytes = buf.getvalue()
    req = {"environment": "greenhouse", "scenario": "monitor_existing_crop",
           "crop": "tomato", "stage": "vegetative",
           "farm": "hw-lim-disease", "plot": "plot-disease"}
    r = client.post("/api/v1/workflow/monitor",
                    files={"file": ("leaf.jpg", img_bytes, "image/jpeg")},
                    data={"request_json": json.dumps(req)})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "monitoring_with_disease_result"
    assert "climate_model" in json.dumps(body) or "climate_model_missing_history" in json.dumps(body)
    assert body["disease_monitoring"]["prediction"]["crop_type"] == "tomato"


def test_missing_buffer_workflow_skips_climate_and_reports_awaiting(tmp_path, monkeypatch):
    """Workflow run_climate_cycle must honestly report awaiting state."""
    client = _client(tmp_path, monkeypatch)
    req = {"environment": "greenhouse", "scenario": "monitor_existing_crop",
           "crop": "tomato", "stage": "vegetative",
           "farm": "hw-lim-await", "plot": "plot-await",
           "run_climate_cycle": True}
    r = client.post("/api/v1/workflow/evaluate", json=req)
    assert r.status_code == 200, r.text
    body = r.json()
    env = body["environment_monitoring"]
    assert env["status"] == "awaiting_six_cadenced_readings"
    assert env["prediction_performed"] is False
    assert "climate_model_missing_history" in body["skipped_components"]
    assert "team_climate_model" not in body["executed_components"]


def test_persistence_fallback_policy_preserved(tmp_path, monkeypatch):
    """Tomato climate still reports its explicit persistence-fallback policy."""
    client = _client(tmp_path, monkeypatch)
    farm, plot = "hw-lim-policy", "plot-policy"
    _seq(client, farm, plot, 6)
    r = client.post("/api/v1/cycle",
                    json={"crop": "tomato", "stage": "vegetative", "farm": farm, "plot": plot})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["prediction"]["temperature_forecast_method"] == "persistence_fallback"
    assert body["prediction"]["Predicted_Tair"] == pytest.approx(body["prediction"]["Current_Tair"], abs=1e-9)


# ---------------------------------------------------------------------------
# Rule 4 independence with mandatory climate measurements unavailable —
# structured execution and safety fields (not JSON string searches)
# ---------------------------------------------------------------------------

def test_rule4_independent_of_missing_climate_with_structured_safety_fields(tmp_path, monkeypatch):
    """Rule 4 must still evaluate with explicit simulation + safety fields even
    when climate measurements are entirely unavailable in the request context."""
    client = _client(tmp_path, monkeypatch)
    req = {
        "environment": "greenhouse",
        "scenario": "monitor_existing_crop",
        "crop": "tomato",
        "stage": "vegetative",
        "farm": "hw-lim-rule4-struct",
        "plot": "plot-struct",
        "run_climate_cycle": True,  # climate cycle requested but buffer never ready
        "irrigation": {
            "medium": "coco",
            "moisture_method": "vwc_pct",
            "simulation": True,
            "simulation_confirmed": True,
            "moisture": {"value": 30.0, "unit": "vwc_pct", "timestamp": "2026-06-01T10:00:00+00:00"},
            "water_level": {"value": 60.0, "unit": "%", "timestamp": "2026-06-01T10:00:00+00:00"},
            "dose": {"dose_ml": 50.0, "wait_s": 300, "max_cycle_ml": 300,
                     "max_daily_ml": 400, "max_run_s": 30, "flow_ml_per_min": 105},
            "tank_unit": "%",
            "low_tank_pct": 5.0,
        },
    }
    r = client.post("/api/v1/workflow/evaluate", json=req)
    assert r.status_code == 200, r.text
    body = r.json()

    # Climate path honestly skipped (no buffer).
    assert "climate_model_missing_history" in body.get("skipped_components", [])

    # Rule 4 still evaluates independently.
    rule4 = body.get("rule4_independent") or {}
    assert rule4.get("evaluated") is True, rule4
    assert rule4.get("independent_of_climate_model") is True

    # Structured safety/execution fields — exact, not string search.
    assert rule4.get("pump_command_sent") is False
    assert rule4.get("simulated") is True
    assert rule4.get("simulation_requested") is True
    assert rule4.get("evaluated") is True
    assert rule4.get("farm") == "hw-lim-rule4-struct"
    assert rule4.get("plot") == "plot-struct"
    # Nested simulation contract: honest, declarative, never actuation.
    details = rule4.get("details") or {}
    assert details.get("requires_external_safety_interlocks") is True
    assert details.get("pump_on") is False
    assert details.get("simulated") is True
    assert details.get("simulation") == "software_only_simulation"
    assert details.get("approval_status") == "provisional_unverified_not_for_production"
    assert "production" in details.get("approval_note", "").lower() or "never" in details.get("approval_note", "").lower()

    # Safety-block-level: no actuator execution claimed anywhere.
    assert body.get("safety", {}).get("actuator_execution_performed") is False
    assert body.get("safety", {}).get("pump_command_sent") is False
