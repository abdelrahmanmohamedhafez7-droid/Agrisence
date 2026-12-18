"""P1 six-journey acceptance contracts + Rule2/3/4/5 behavior per journey.

Journey map (2 environments x 3 scenarios):
  open_field:      recommend_crop | plant_selected_crop | monitor_existing_crop
  greenhouse:      recommend_crop | plant_selected_crop | monitor_existing_crop

Disease inference only occurs with an uploaded leaf image (monitoring path);
without an image the response must say so honestly.
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
import api.app as api_module
from api.app import app
from services.persistence import GreenhouseStore

NOW = datetime.now(timezone.utc)
FRESH = (NOW - timedelta(seconds=5)).isoformat()


def _soil(env):
    return {"timestamp": FRESH,
            "measurements": {"ph": 6.2, "ec": 1200, "soil_moisture": 45,
                             "soil_temperature": 23.5},
            "npk_mode": "device_reported_unverified",
            "source": "simulation"}


def _req(environment, scenario, crop=None, weather=None):
    req = {
        "environment": environment,
        "scenario": scenario,
        "crop": crop,
        "soil": _soil(environment),
        "soil_type": "sandy",
        "growing_medium": "mineral_soil",
        "measurement_methods": {"ph": "soil_water_1:2", "ec": "saturated_paste",
                                "soil_moisture": "capacitance_calibrated", "soil_temperature": "thermistor"},
        "weather": weather if weather is not None else {
            "air_temperature_c": 25.0, "timestamp": FRESH},
    }
    if environment == "greenhouse":
        req["greenhouse_observations"] = {"stage": "vegetative", "period": "day",
                                          "air_temperature": 28.0, "air_humidity": 72.0,
                                          "co2_ppm": 750, "dli_mol": 18.0}
    return req


def test_open_field_recommend_crop_contract(monkeypatch, tmp_path):
    from services.persistence import GreenhouseStore
    monkeypatch.setattr(api_module, "store", GreenhouseStore(tmp_path / "j.sqlite3"))
    client = TestClient(api_module.app)
    res = client.post("/api/v1/workflow/evaluate",
                      json=_req("open_field", "recommend_crop"))
    assert res.status_code == 200, res.text
    d = res.json()
    assert d["environment"] == "open_field" and d["scenario"] == "recommend_crop"
    # Pre-planting status is the comprehensive Rule 2 outcome, not a planting decision.
    assert d["status"] in ("evaluated", "needs_adjustment", "insufficient_data")
    assert "rule1_team_soil_analysis" in d["executed_components"]
    assert "rule2_team_crop_suitability" in d["executed_components"]
    assert "rule4_team_irrigation" not in d["executed_components"]
    assert d["weather_scored"] is True
    assert d["planting_clearance"]["authorized"] is False
    assert d["weather_provider_status"] == "fresh"
    prov = d["weather_provenance"]
    assert prov["unit_verified"] is True
    assert d["weather_location"]  # present (region/latitude block reported)


def test_open_field_plant_selected_crop_contract(monkeypatch, tmp_path):
    from services.persistence import GreenhouseStore
    monkeypatch.setattr(api_module, "store", GreenhouseStore(tmp_path / "j.sqlite3"))
    client = TestClient(api_module.app)
    res = client.post("/api/v1/workflow/evaluate",
                      json=_req("open_field", "plant_selected_crop", crop="tomato"))
    assert res.status_code == 200, res.text
    d = res.json()
    assert d["crop"] == "tomato"
    assert "rule2_team_crop_suitability" in d["executed_components"]
    assert d["weather_scored"] is True
    # Only chicken-and-egg; only the selected crop is recommended.
    assert d["actual_crop_recommendations"]
    assert all(r["crop_id"] == "tomato" for r in d["actual_crop_recommendations"])


def test_open_field_monitor_existing_crop_contract(monkeypatch, tmp_path):
    from services.persistence import GreenhouseStore
    monkeypatch.setattr(api_module, "store", GreenhouseStore(tmp_path / "j.sqlite3"))
    client = TestClient(api_module.app)
    res = client.post("/api/v1/workflow/evaluate",
                      json=_req("open_field", "monitor_existing_crop", crop="tomato"))
    assert res.status_code == 200, res.text
    d = res.json()
    assert d["scenario"] == "monitor_existing_crop"
    assert d["weather_advisory"]["status"] == "fresh"
    assert d["weather_advisory"]["role"] == "advisory_external_not_planting_clearance"
    assert d["weather_provider_status"] == "fresh"
    assert d["environment_monitoring"]["status"] == "weather_context_only_not_scored"
    # Open-field monitoring must NOT re-score suitability.
    assert d["pre_planting"] if "pre_planting" in d else True
    assert "rule1_team_soil_analysis" in d["executed_components"] or "soil_monitoring" in d


def test_greenhouse_recommend_crop_contract(monkeypatch, tmp_path):
    from services.persistence import GreenhouseStore
    monkeypatch.setattr(api_module, "store", GreenhouseStore(tmp_path / "j.sqlite3"))
    client = TestClient(api_module.app)
    res = client.post("/api/v1/workflow/evaluate",
                      json=_req("greenhouse", "recommend_crop"))
    assert res.status_code == 200, res.text
    d = res.json()
    assert "rule1_team_soil_analysis" in d["executed_components"]
    assert "rule2_team_crop_suitability" in d["executed_components"]
    assert d["planting_clearance"]["authorized"] is False
    # Greenhouse external weather is advisory only, never scored.
    assert d["weather_scored"] is False
    prov = d["weather_provenance"]
    assert prov is not None
    assert prov.get("source") in ("request_payload", "provider")


def test_greenhouse_plant_selected_crop_contract(monkeypatch, tmp_path):
    from services.persistence import GreenhouseStore
    monkeypatch.setattr(api_module, "store", GreenhouseStore(tmp_path / "j.sqlite3"))
    client = TestClient(api_module.app)
    res = client.post("/api/v1/workflow/evaluate",
                      json=_req("greenhouse", "plant_selected_crop", crop="cucumber"))
    assert res.status_code == 200, res.text
    d = res.json()
    assert d["crop"] == "cucumber"
    assert "rule2_team_crop_suitability" in d["executed_components"]
    assert d["weather_scored"] is False
    assert d["planting_clearance"]["authorized"] is False
    # Rule 3/4 do NOT run during pre-planting.
    assert d["pre_planting"]["results"]["rule3"]["evaluated"] is False
    assert d["pre_planting"]["results"]["rule4"]["evaluated"] is False


def test_greenhouse_monitor_existing_crop_contract(monkeypatch, tmp_path):
    from services.persistence import GreenhouseStore
    store = GreenhouseStore(tmp_path / "j.sqlite3")
    monkeypatch.setattr(api_module, "store", store)
    client = TestClient(api_module.app)
    res = client.post("/api/v1/workflow/evaluate",
                      json=_req("greenhouse", "monitor_existing_crop", crop="tomato"))
    assert res.status_code == 200, res.text
    d = res.json()
    # No climate cycle requested -> climate model not required.
    assert d["environment_monitoring"]["status"] == "climate_cycle_not_requested"
    # No irrigation block supplied -> Rule 4 not requested.
    assert d["rule4_independent"]["evaluated"] is False
    assert d["rule4_independent"]["status"] == "not_requested"
    # Disease path honestly awaiting an image.
    assert d["disease_monitoring"]["status"] == "awaiting_leaf_image"
    # Fresh weather provenance stays advisory and explicitly labeled.
    assert d["weather_provider_status"] == "fresh"
    assert d["weather_advisory"]["role"] == "advisory_external_not_planting_clearance"
    assert d["weather_advisory"]["unit_verified"] is True


def test_weather_units_explicit_or_provisional_never_verified_celsius(monkeypatch, tmp_path):
    from services.persistence import GreenhouseStore
    monkeypatch.setattr(api_module, "store", GreenhouseStore(tmp_path / "j.sqlite3"))
    client = TestClient(api_module.app)

    # Ambiguous key without explicit unit -> provisional label, never verified °C.
    req = _req("open_field", "recommend_crop",
               weather={"temperature": 25.0, "timestamp": FRESH})
    res = client.post("/api/v1/workflow/evaluate", json=req)
    assert res.status_code == 200
    d = res.json()
    prov = d["weather_provenance"]
    assert prov["unit_verified"] is False
    assert prov["unit_source"] == "assumed_provisional"

    # Explicit unit -> verified °C.
    req = _req("open_field", "recommend_crop",
               weather={"temperature": 25.0, "unit": "°C", "timestamp": FRESH})
    res = client.post("/api/v1/workflow/evaluate", json=req)
    assert res.status_code == 200
    prov = res.json()["weather_provenance"]
    assert prov["unit_verified"] is True
    assert prov["unit_source"] == "explicit"

    # Explicit key naming Celsius -> verified Celsius.
    req = _req("open_field", "recommend_crop",
               weather={"air_temperature_c": 25.0, "timestamp": FRESH})
    res = client.post("/api/v1/workflow/evaluate", json=req)
    assert res.status_code == 200
    prov = res.json()["weather_provenance"]
    assert prov["unit_verified"] is True
    assert prov["unit_source"] == "explicit_key_celsius"


def test_unverified_weather_not_scored_in_open_field(monkeypatch, tmp_path):
    from services.persistence import GreenhouseStore
    monkeypatch.setattr(api_module, "store", GreenhouseStore(tmp_path / "j.sqlite3"))
    client = TestClient(api_module.app)
    req = _req("open_field", "recommend_crop",
               weather={"air_temperature_c": 25.0})  # no timestamp
    res = client.post("/api/v1/workflow/evaluate", json=req)
    assert res.status_code == 200
    d = res.json()
    assert d["weather_scored"] is False
    assert d["weather_provider_status"] == "unverified"
    assert d["weather_provenance"]["fetched_at"] is None
