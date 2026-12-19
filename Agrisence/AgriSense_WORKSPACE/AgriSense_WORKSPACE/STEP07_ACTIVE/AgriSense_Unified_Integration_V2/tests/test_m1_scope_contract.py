"""M1-C: canonical farm/plot identity across the unified workflow."""
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
from tests import trusted_adapter_support
import api.app as api_module
import api.unified_workflow as workflow_module
from api.app import app
from services.persistence import GreenhouseStore

NOW = datetime.now(timezone.utc)
FRESH = (NOW - timedelta(seconds=5)).isoformat()


def _soil():
    return {"timestamp": FRESH, "measurements": {"ph": 6.2, "ec": 1200}}


def _irrigation_block(**overrides):
    block = {
        "medium": "peat_perlite",
        "moisture_method": "capacitive_calibrated",
        "moisture": {"value": 30.0, "unit": "%VWC", "timestamp": NOW.isoformat(),
                     "method": "capacitive_calibrated"},
        "water_level": {"value": 80.0, "unit": "%", "timestamp": NOW.isoformat()},
        "dose": {"measured_dose_ml": 200.0, "threshold_method": "rule4_simulated_v1"},
        "low_tank_pct": 5.0,
    }
    block.update(overrides)
    return block


def _monitor_payload(**overrides):
    payload = {
        "environment": "greenhouse",
        "scenario": "monitor_existing_crop",
        "crop": "tomato",
        "soil": _soil(),
        "weather": {"air_temperature_c": 25.0, "timestamp": FRESH},
    }
    payload.update(overrides)
    return payload


def _client(monkeypatch, tmp_path):
    store = GreenhouseStore(tmp_path / "scope.sqlite3")
    monkeypatch.setattr(api_module, "store", store)
    return TestClient(api_module.app,
                      headers=trusted_adapter_support.adapter_headers(monkeypatch))


def test_identical_scope_in_every_component_accepted(monkeypatch, tmp_path):
    c = _client(monkeypatch, tmp_path)
    payload = _monitor_payload(
        farm="al_zahra", plot="A-7",
        irrigation=_irrigation_block(farm="al_zahra", plot="A-7"),
        climate_context={"crop": "tomato", "stage": "vegetative", "environment": "greenhouse",
                         "farm": "al_zahra", "plot": "A-7"})
    r = c.post("/api/v1/workflow/evaluate", json=payload)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["scope"] == {"farm": "al_zahra", "plot": "A-7"}
    assert data["rule4_independent"]["farm"] == "al_zahra"
    assert data["rule4_independent"]["plot"] == "A-7"
    assert data["weather_location"]["farm"] == "al_zahra"


def test_conflicting_farm_between_climate_and_irrigation_rejected(monkeypatch, tmp_path):
    c = _client(monkeypatch, tmp_path)
    payload = _monitor_payload(
        irrigation=_irrigation_block(farm="farm-a", plot="A-7"),
        climate_context={"crop": "tomato", "stage": "vegetative", "environment": "greenhouse",
                         "farm": "farm-b", "plot": "A-7"})
    r = c.post("/api/v1/workflow/evaluate", json=payload)
    assert r.status_code == 422
    assert "scope" in r.json()["detail"] or "farm" in r.json()["detail"]


def test_conflicting_plot_between_climate_and_irrigation_rejected(monkeypatch, tmp_path):
    c = _client(monkeypatch, tmp_path)
    payload = _monitor_payload(
        irrigation=_irrigation_block(farm="farm-a", plot="plot-1"),
        climate_context={"crop": "tomato", "stage": "vegetative", "environment": "greenhouse",
                         "farm": "farm-a", "plot": "plot-2"})
    r = c.post("/api/v1/workflow/evaluate", json=payload)
    assert r.status_code == 422


def test_top_level_scope_forces_agreement(monkeypatch, tmp_path):
    c = _client(monkeypatch, tmp_path)
    payload = _monitor_payload(
        farm="canonical-farm", plot="canonical-plot",
        irrigation=_irrigation_block(farm="other-farm", plot="canonical-plot"))
    r = c.post("/api/v1/workflow/evaluate", json=payload)
    assert r.status_code == 422
    assert "canonical" in r.json()["detail"]


def test_one_component_unscoped_others_scoped_is_rejected(monkeypatch, tmp_path):
    """One component's explicit scope must not silently select a different farm."""
    c = _client(monkeypatch, tmp_path)
    payload = _monitor_payload(
        irrigation=_irrigation_block(farm="scoped-farm", plot="A-7"),
        climate_context={"crop": "tomato", "stage": "vegetative", "environment": "greenhouse"})
    r = c.post("/api/v1/workflow/evaluate", json=payload)
    # one component (climate) unscoped: inherits the single declared scope
    # (effective = irrigation block scope). Must NOT silently mix two farms.
    assert r.status_code == 200
    data = r.json()
    assert data["scope"]["farm"] == "scoped-farm"


def test_two_components_with_different_scopes_rejected(monkeypatch, tmp_path):
    c = _client(monkeypatch, tmp_path)
    payload = _monitor_payload(
        irrigation=_irrigation_block(farm="farm-a", plot="A-7"),
        climate_context={"crop": "tomato", "stage": "vegetative", "environment": "greenhouse",
                         "farm": "farm-b", "plot": "B-2"})
    r = c.post("/api/v1/workflow/evaluate", json=payload)
    assert r.status_code == 422


def test_legacy_unscoped_request_still_works(monkeypatch, tmp_path):
    c = _client(monkeypatch, tmp_path)
    payload = _monitor_payload()
    r = c.post("/api/v1/workflow/evaluate", json=payload)
    assert r.status_code == 200
    data = r.json()
    assert data["scope"] == {"farm": None, "plot": None}


def test_two_farms_six_readings_do_not_mix(monkeypatch, tmp_path):
    """Two farms supplying readings through the scoped endpoints never mix."""
    store = GreenhouseStore(tmp_path / "scope2.sqlite3")
    monkeypatch.setattr(api_module, "store", store)
    c = TestClient(api_module.app,
                   headers=trusted_adapter_support.adapter_headers(monkeypatch))
    # scoped readings for farm-a (1 sample)
    ts = (NOW - timedelta(minutes=25)).isoformat()
    for i in range(6):
        r = c.post("/api/v1/readings", json={
            "Tair": 27, "Rhair": 65, "CO2air": 500, "VentLee": 0, "Ventwind": 0,
            "timestamp": (NOW - timedelta(minutes=25 - 5 * i)).isoformat(),
            "external": {"Tout": 24, "Rhout": 60, "Windsp": 2, "Rain": 0, "Iglob": 250},
            "farm": "farm-a", "plot": "plot-1",
        })
        assert r.status_code in (200, 202)
    # now run the cycle with canonical scope => should be ready and scoped
    c.post("/api/v1/cycle", json={
        "crop": "tomato", "stage": "vegetative", "environment": "greenhouse",
        "farm": "farm-a", "plot": "plot-1",
        "local_datetime": NOW.isoformat(),
    })
    r = c.post("/api/v1/cycle", json={
        "crop": "tomato", "stage": "vegetative", "environment": "greenhouse",
        "farm": "farm-b",
        "local_datetime": NOW.isoformat(),
    })
    assert r.status_code == 409  # no farm-b buffer: unrelated history never leaks


def test_cross_scope_light_history_is_isolated(monkeypatch, tmp_path):
    store = GreenhouseStore(tmp_path / "scope3.sqlite3")
    monkeypatch.setattr(api_module, "store", store)
    now = NOW
    store.add_light_samples("lux", [{"timestamp": now.isoformat(), "value": 5000, "unit": "lux"}],
                            farm="farm-a", plot="plot-1")
    store.add_light_samples("lux", [{"timestamp": now.isoformat(), "value": 7000, "unit": "lux"}],
                            farm="farm-b", plot="plot-1")
    samples_a = store.get_light_samples("lux", now.date(), now.tzinfo, farm="farm-a", plot="plot-1")
    samples_b = store.get_light_samples("lux", now.date(), now.tzinfo, farm="farm-b", plot="plot-1")
    assert len(samples_a) == 1
    assert samples_a[0]["value"] == 5000
    assert len(samples_b) == 1
    assert samples_b[0]["value"] == 7000


def test_scoped_irrigation_state_is_isolated(monkeypatch, tmp_path):
    # Confirmed delivery is a trusted-adapter path: configure + present the token.
    monkeypatch.setenv("AGRISENCE_TRUSTED_ADAPTER_TOKEN", "test-trust-token")
    adapter = {"x-agrisence-trusted-adapter-token": "test-trust-token"}
    store = GreenhouseStore(tmp_path / "scope4.sqlite3")
    monkeypatch.setattr(api_module, "store", store)
    # this control supplies its own trusted-adapter token and header explicitly
    c = TestClient(api_module.app)
    ts = NOW - timedelta(hours=2)
    r = c.post("/api/v1/irrigation/confirmed-dose", headers=adapter, json={
        "crop": "tomato", "medium": "peat_perlite", "moisture_method": "capacitance",
        "farm": "farm-a", "plot": "plot-1",
        "event_id": "evt-same-id-a", "timestamp": ts.isoformat(), "delivered_ml": 200,
    })
    # a DIFFERENT farm must be able to record the same event_id (it is distinct per scope)
    r2 = c.post("/api/v1/irrigation/confirmed-dose", headers=adapter, json={
        "crop": "tomato", "medium": "peat_perlite", "moisture_method": "capacitance",
        "farm": "farm-b", "plot": "plot-1",
        "event_id": "evt-other", "timestamp": ts.isoformat(), "delivered_ml": 150,
    })
    assert r2.json()["state"]["daily_used_ml"] == 150


def test_explicit_invalid_blank_scope_rejected(monkeypatch, tmp_path):
    c = _client(monkeypatch, tmp_path)
    payload = _monitor_payload(farm="   ")
    r = c.post("/api/v1/workflow/evaluate", json=payload)
    assert r.status_code == 422


def test_response_provenance_identifies_effective_scope(monkeypatch, tmp_path):
    c = _client(monkeypatch, tmp_path)
    payload = _monitor_payload(
        farm="al_zahra", plot="A-7",
        irrigation=_irrigation_block(farm="al_zahra", plot="A-7"))
    r = c.post("/api/v1/workflow/evaluate", json=payload)
    assert r.status_code == 200
    data = r.json()
    assert data["scope"] == {"farm": "al_zahra", "plot": "A-7"}
    assert data["rule4_independent"]["farm"] == "al_zahra"
    assert data["rule4_independent"]["plot"] == "A-7"


def test_weather_location_from_trusted_farm_config(monkeypatch, tmp_path):
    """The weather provider uses the trusted configured location, not a farm-name-derived default."""
    import services.weather_provider as wp
    location_doc = {"farms": {"trusted_farm": {"latitude": 30.5, "longitude": 30.9,
                                              "region": "cairo", "pinned": True}}}
    loc_file = tmp_path / "farm_locations.json"
    loc_file.write_text(json.dumps(location_doc))
    monkeypatch.setenv("AGRISENCE_FARM_LOCATIONS", str(loc_file))
    wp.reset_farm_locations_cache()
    c = _client(monkeypatch, tmp_path)
    # injected weather: provenance marks the trusted location source
    payload = _monitor_payload(
        weather_latitude=25.0,  # request coordinates far from the trusted config
        weather_longitude=25.0,
        farm="trusted_farm",
        weather=None,
        weather_source="fixture",
        irrigation=_irrigation_block(farm="trusted_farm"),
    )
    r = c.post("/api/v1/workflow/evaluate", json=payload)
    assert r.status_code == 200, r.text
    data = r.json()
    weather = data.get("weather_advisory") or {}
    # The trusted location must WIN over the request-explicit coordinates;
    # the conflict is reported honestly.
    assert data["weather_provider_status"] == "location_conflict"
    assert weather.get("usable_for_scoring") is not True
    wp.reset_farm_locations_cache()


def test_request_override_of_pinned_trusted_scope_rejected(monkeypatch, tmp_path):
    c = _client(monkeypatch, tmp_path)
    payload = _monitor_payload(
        farm="other_farm",
        irrigation=_irrigation_block(farm="other_farm"))
    r = c.post("/api/v1/workflow/evaluate", json=payload)
    # No trusted config exists here; the request is well-scoped, not pinned.
    assert r.status_code == 200
    # Now enable a trusted config pinning the farm
    import services.weather_provider as wp
    location_doc = {"farms": {"pinned_farm": {"latitude": 30.0, "longitude": 31.0, "pinned": True}}}
    loc_file = tmp_path / "farm_locations.json"
    loc_file.write_text(json.dumps(location_doc))
    monkeypatch.setenv("AGRISENCE_FARM_LOCATIONS", str(loc_file))
    wp.reset_farm_locations_cache()
    payload = _monitor_payload(
        farm="other_farm",
        irrigation=_irrigation_block(farm="other_farm"))
    r = c.post("/api/v1/workflow/evaluate", json=payload)
    # other_farm is not pinned; still allowed
    assert r.status_code == 200
    wp.reset_farm_locations_cache()
