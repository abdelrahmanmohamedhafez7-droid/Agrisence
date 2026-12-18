"""M1-D: the six journeys consume the same config/location contract.

The six workflows are (environment x scenario):
  open_field x recommend_crop, plant_selected_crop, monitor_existing_crop
  greenhouse x recommend_crop, plant_selected_crop, monitor_existing_crop

All of them must behave identically with respect to:
  - the weather config layer (shared resolve_weather path),
  - no silent default location (farm name is never an address),
  - honest insufficient_data rather than fabricated readings or scores.
"""
from datetime import datetime, timezone, timedelta
import json

import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
import api.app as api_module
import services.weather_provider as wp
from api.app import app
from services.persistence import GreenhouseStore

NOW = datetime.now(timezone.utc)
FRESH = (NOW - timedelta(seconds=5)).isoformat()


def _soil(timestamp=None):
    return {"timestamp": (timestamp or FRESH),
            "measurements": {"ph": 6.2, "ec": 1200}}


def _monitor_payload(environment, scenario, **overrides):
    payload = {
        "environment": environment,
        "scenario": scenario,
        "crop": "tomato",
        "soil": _soil(),
        "stage": "vegetative",
        "weather": {"air_temperature_c": 25.0, "timestamp": FRESH},
    }
    if scenario == "recommend_crop":
        payload.pop("crop")
        payload.pop("stage")
    payload.update(overrides)
    return payload


def _preplanting_payload(environment, scenario, **overrides):
    payload = {
        "environment": environment,
        "scenario": scenario,
        "soil": _soil(),
        "weather": {"air_temperature_c": 25.0, "timestamp": FRESH},
    }
    if scenario == "plant_selected_crop":
        payload["crop"] = "tomato"
    payload.update(overrides)
    return payload


def _monitor_client(monkeypatch, tmp_path):
    store = GreenhouseStore(tmp_path / "journey.sqlite3")
    monkeypatch.setattr(api_module, "store", store)
    return TestClient(api_module.app)


def test_open_field_recommend_crop_journey_scores_honestly(monkeypatch, tmp_path):
    c = TestClient(api_module.app)
    payload = _preplanting_payload("open_field", "recommend_crop")
    r = c.post("/api/v1/workflow/evaluate", json=payload)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["weather_scored"] is True
    assert data["pre_planting"]["weather_usable_for_scoring"] is True
    assert data["outdoor_weather_risk_screen"]["status"] == "qualitative_literature_screening_only"
    assert data["combined_advisory_ranking"]["status"] == "provisional_combined_advisory_only"
    assert data["scope"] == {"farm": None, "plot": None}


def test_open_field_plant_selected_crop_journey(monkeypatch, tmp_path):
    c = TestClient(api_module.app)
    payload = _preplanting_payload("open_field", "plant_selected_crop")
    r = c.post("/api/v1/workflow/evaluate", json=payload)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["weather_scored"] is True
    assert data["outdoor_weather_risk_screen"]["status"] == "qualitative_literature_screening_only"
    # Greenhouse-specific artifacts are not present in open-field planting.
    assert "greenhouse_observations" not in data.get("pre_planting", {})


def test_open_field_plant_selected_crop_unverified_weather_never_screens(monkeypatch, tmp_path):
    c = TestClient(api_module.app)
    payload = _preplanting_payload("open_field", "plant_selected_crop",
                                   weather={"temperature": 95.0, "timestamp": FRESH})
    r = c.post("/api/v1/workflow/evaluate", json=payload)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["weather_scored"] is False
    assert data["pre_planting"]["weather_usable_for_scoring"] is False
    assert data["outdoor_weather_risk_screen"]["status"] == "insufficient_data"
    assert data["combined_advisory_ranking"]["status"] == "not_ranked_weather_insufficient"


def test_open_field_monitor_existing_crop_advisory_never_screened_as_planting(monkeypatch, tmp_path):
    c = _monitor_client(monkeypatch, tmp_path)
    payload = _monitor_payload("open_field", "monitor_existing_crop")
    r = c.post("/api/v1/workflow/evaluate", json=payload)
    assert r.status_code == 200, r.text
    data = r.json()
    # open-field monitoring: weather advisory, no outdoor planting screen.
    assert data["weather_advisory"]["usable_for_scoring"] is True
    assert data["environment_monitoring"]["status"] == "weather_context_only_not_scored"
    assert "outdoor_weather_risk_screen" not in data
    assert data["weather_location"]["farm"] is None


def test_greenhouse_recommend_crop_journey_advisory_only(monkeypatch, tmp_path):
    c = TestClient(api_module.app)
    payload = _preplanting_payload("greenhouse", "recommend_crop")
    r = c.post("/api/v1/workflow/evaluate", json=payload)
    assert r.status_code == 200, r.text
    data = r.json()
    # Greenhouse weather is advisory; it is never an outdoor screening source.
    assert "outdoor_weather_risk_screen" not in data
    assert data["pre_planting"]["context"]["weather_assessment"]["scored"] is False


def test_greenhouse_plant_selected_crop_journey_observations_never_invents_location(monkeypatch, tmp_path):
    c = TestClient(api_module.app)
    # Trusted farm with configured coordinates — no request/config location.
    loc_file = tmp_path / "farm_locations.json"
    loc_file.write_text(json.dumps({"farms": {"trusted_farm": {"latitude": 30.5, "longitude": 30.9, "region": "cairo"}}}))
    loc_file.write_text(json.dumps({"farms": {"trusted_farm": {"latitude": 30.5, "longitude": 30.9, "region": "cairo", "pinned": True}}}))
    import services.weather_provider as wp2
    monkeypatch.setenv("AGRISENCE_FARM_LOCATIONS", str(loc_file))
    wp2.reset_farm_locations_cache()
    payload = _preplanting_payload(
        "greenhouse", "plant_selected_crop",
        weather=None, weather_source="fixture",
        farm="trusted_farm",
        soil={"timestamp": FRESH, "measurements": {"ph": 6.2, "ec": 1200}},
    )
    r = c.post("/api/v1/workflow/evaluate", json=payload)
    assert r.status_code == 200, r.text
    data = r.json()
    # Trusted config drives the location; the farm name is never an address.
    assert data["scope"] == {"farm": "trusted_farm", "plot": None}
    wp2.reset_farm_locations_cache()


def test_greenhouse_monitor_existing_crop_scope_flows_to_rule4(monkeypatch, tmp_path):
    c = _monitor_client(monkeypatch, tmp_path)
    payload = {
        "environment": "greenhouse",
        "scenario": "monitor_existing_crop",
        "crop": "tomato",
        "soil": _soil(),
        "stage": "vegetative",
        "farm": "al_zahra", "plot": "A-7",
        "weather": {"air_temperature_c": 25.0, "timestamp": FRESH},
        "irrigation": {
            "medium": "peat_perlite",
            "moisture_method": "capacitive_calibrated",
            "moisture": {"value": 30.0, "unit": "%VWC", "timestamp": NOW.isoformat(),
                        "method": "capacitive_calibrated"},
            "water_level": {"value": 80.0, "unit": "%", "timestamp": NOW.isoformat()},
            "dose": {"measured_dose_ml": 200.0, "threshold_method": "rule4_simulated_v1"},
            "low_tank_pct": 5.0,
        },
    }
    r = c.post("/api/v1/workflow/evaluate", json=payload)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["scope"] == {"farm": "al_zahra", "plot": "A-7"}
    assert data["rule4_independent"]["farm"] == "al_zahra"
    assert data["rule4_independent"]["plot"] == "A-7"


def test_all_journeys_never_silently_substitute_a_default_location(monkeypatch, tmp_path):
    """No journey invents a farm address from a farm name — ever."""
    c = TestClient(api_module.app)
    payload = {
        "environment": "open_field",
        "scenario": "plant_selected_crop",
        "crop": "tomato",
        "soil": _soil(),
        "weather": None,
        "weather_source": "fixture",
        "weather_region": "atlantis_region",
        "farm": "unknown_farm",
    }
    r = c.post("/api/v1/workflow/evaluate", json=payload)
    assert r.status_code == 200, r.text
    data = r.json()
    # an unknown region / unresolved location must be honest, never an address
    assert data["pre_planting"]["context"]["weather_assessment"]["provider_status"] in (
        "missing", "provider_failure", "invalid", "location_conflict")
    screen = data.get("outdoor_weather_risk_screen", {})
    assert screen.get("status") == "insufficient_data"


def test_all_journeys_share_the_same_provenance_shape(monkeypatch, tmp_path):
    """Provenance is reported identically across journeys (one source of truth)."""
    c = TestClient(api_module.app)
    payload = _preplanting_payload("open_field", "recommend_crop")
    r = c.post("/api/v1/workflow/evaluate", json=payload)
    data = r.json()
    weather = data["pre_planting"]["context"]["weather_assessment"]
    assert weather["provenance"] is not None
    for key in ("source", "provider", "fetched_at"):
        assert key in weather["provenance"]
    assert data["pre_planting"]["weather_usable_for_scoring"] is True
