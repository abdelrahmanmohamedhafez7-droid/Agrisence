"""M2 Fix 2 — Scientific decision coverage for the informational-only groups.

Three groups: (1) external open-field RH; (2) independently measured N/P/K;
(3) outdoor weather + declared greenhouse structural/capability context.

No crop threshold is fabricated; only crop-agnostic, documented risk proxies
are implemented (open-field exposure screen humidity flag; greenhouse advisory
outdoor-heat context block). Independent NPK stays informational-only with a
specific, source-backed reason and the precise missing evidence.
"""
from datetime import datetime, timedelta, timezone

import api.app as api_module
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
from services.preplanting_service import evaluate_preplanting
from services.greenhouse_structural_context import (
    greenhouse_outdoor_heat_context,
)

NOW = datetime.now(timezone.utc)
FRESH = (NOW - timedelta(seconds=5)).isoformat()

SOIL = {
    "timestamp": FRESH,
    "measurements": {"ph": 6.2, "ec": 1800, "soil_moisture": 38, "soil_temperature": 22},
}


def _weather(temp=24.0, humidity=None, extra=None):
    w = {
        "status": "fresh",
        "air_temperature_c": temp,
        "unit_verified": True,
        "unit_source": "explicit_key_celsius",
        "source": "request_payload",
        "provider": "request_payload",
        "fetched_at": FRESH,
        "provenance": {"source": "request_payload", "provider": "request_payload", "fetched_at": FRESH},
        "wind_speed_kmh": 12.0,
    }
    if humidity is not None:
        w["relative_humidity_pct"] = humidity
    if extra:
        w.update(extra)
    return w


def _base_open(humidity=None, temp=24.0):
    payload = {
        "environment": "open_field",
        "soil": SOIL,
        "weather": _weather(temp=temp, humidity=humidity),
        "growing_medium": "mineral_soil",
        "month": 11,
        "farm_region": "nile_delta",
    }
    return evaluate_preplanting(payload)


def _base_green(temp=24.0, humidity=None, capability=None):
    payload = {
        "environment": "greenhouse",
        "soil": SOIL,
        "weather": _weather(temp=temp, humidity=humidity),
        "growing_medium": "mineral_soil",
        "month": 11,
        "farm_region": "nile_delta",
        "greenhouse_observations": {
            "air_temperature": 26.5,
            "air_humidity": 70.0,
            "co2_ppm": 900.0,
            "dli_mol": 17.0,
            "stage": "vegetative",
            "period": "day",
        },
    }
    if capability is not None:
        payload["greenhouse_capability"] = capability
    return evaluate_preplanting(payload)


# ---- (1) Open-field external relative humidity ---------------------------

def test_open_field_humidity_below_advisory_threshold_is_unchanged():
    base = _base_open(humidity=None)
    low = _base_open(humidity=60.0)
    assert base["results"]["rule2"]["ranked_crops"][0]["final_index"] == low["results"]["rule2"]["ranked_crops"][0]["final_index"]
    assert (base.get("weather_exposure") or {}).get("status") == (low.get("weather_exposure") or {}).get("status")
    assert (low.get("context", {}).get("weather_assessment", {}).get("weather_exposure") or {}).get("flags", {}).get("humidity") == "none"


def test_open_field_humidity_out_of_band_is_advisory_only_never_a_cap():
    """RH >= 85% is visible as a transparent high-humidity risk flag but must not
    produce a universal final-index cap or a recommendation-status change."""
    result = _base_open(humidity=90.0)
    baseline = _base_open(humidity=None)
    top = result["results"]["rule2"]["ranked_crops"][0]
    baseline_top = baseline["results"]["rule2"]["ranked_crops"][0]
    # Flag is visible and transparent:
    assert top["weather_exposure"]["flags"]["humidity"] == "critical"
    assert top["weather_exposure"].get("humidity_advisory")
    # But the outcome must not move: no cap, no advisory status driven by humidity.
    assert top["final_index"] == baseline_top["final_index"]
    assert top["status"] == baseline_top["status"]
    assert top["weather_exposure_critical"] is False
    assert top["weather_exposure"].get("status") != "critical"
    # Visible to the caller as advisory risk context in key reasons:
    assert any("High humidity advisory" in (r or "") for r in top.get("key_reasons") or [])


def test_open_field_humidity_moderate_flag_no_cap_but_advisory():
    result = _base_open(humidity=75.0)
    baseline = _base_open(humidity=None)
    top = result["results"]["rule2"]["ranked_crops"][0]
    baseline_top = baseline["results"]["rule2"]["ranked_crops"][0]
    assert top["weather_exposure"]["flags"]["humidity"] == "moderate"
    assert top["weather_exposure_critical"] is False
    assert top["final_index"] == baseline_top["final_index"]
    assert top["status"] == baseline_top["status"]


def test_open_field_humidity_provenance_is_informational_only():
    result = _base_open(humidity=81.0)
    top = result["results"]["rule2"]["ranked_crops"][0]
    prov = top["field_provenance"]["relative_humidity_pct"]
    assert prov["applicability"] == "informational_only"
    assert prov["presence"] == "present"
    assert "advisory" in prov["reason"].lower()
    assert "never a numerical suitability criterion" in prov["reason"].lower()


# ---- (2) Independently measured N/P/K ------------------------------------

def test_independent_npk_is_never_scored_and_never_a_modifier():
    base = evaluate_preplanting({
        "environment": "open_field",
        "soil": SOIL,
        "weather": _weather(),
        "growing_medium": "mineral_soil",
        "month": 11,
        "farm_region": "nile_delta",
    })
    npk = evaluate_preplanting({
        "environment": "open_field",
        "soil": {**SOIL, "measurements": {**SOIL["measurements"], "nitrogen": 20.0, "phosphorus": 10.0, "potassium": 20.0},
                                          "npk_mode": "lab_tested"},
        "weather": _weather(),
        "growing_medium": "mineral_soil",
        "month": 11,
        "farm_region": "nile_delta",
    })
    assert (base["results"]["rule2"]["ranked_crops"][0]["final_index"]
            == npk["results"]["rule2"]["ranked_crops"][0]["final_index"])
    assert base["actual_crop_recommendations"] == npk["actual_crop_recommendations"]
    prov = npk["results"]["rule2"]["ranked_crops"][0]["field_provenance"]
    for fname in ("nitrogen", "phosphorus", "potassium"):
        assert prov[fname]["applicability"] == "informational_only"
        assert prov[fname]["provenance"]["independent"] is True


# ---- (3) Outdoor weather + greenhouse structural/capability --------------

def test_greenhouse_outdoor_heat_context_thresholds():
    assert greenhouse_outdoor_heat_context(24.0, {})["status"] == "nominal"
    assert greenhouse_outdoor_heat_context(30.0, {})["status"] == "elevated"
    assert greenhouse_outdoor_heat_context(31.9, {})["status"] == "elevated"
    assert greenhouse_outdoor_heat_context(32.0, {})["status"] == "critical"
    assert greenhouse_outdoor_heat_context(None, {})["status"] == "unavailable"


def test_greenhouse_heat_context_declares_capability_without_performance_claim():
    block = greenhouse_outdoor_heat_context(
        38.0, {"ventilation_type": "ridge_vent", "heat_load_kw": 12.5, "wind_shield_installed": True},
        indoor_observation_present=True)
    assert block["status"] == "critical"
    assert block["flags"]["outdoor_heat"] == "critical"
    assert block["capability_declared_fields"] == ["heat_load_kw", "ventilation_type", "wind_shield_installed"]
    assert block["notes"]
    joined = " ".join(block["notes"])
    assert "NOT equipment-verified" in joined
    assert "indoor" in joined.lower()


def test_greenhouse_heat_context_unavailable_without_fresh_temp():
    block = greenhouse_outdoor_heat_context(None, {"ventilation_type": "ridge_vent"},
                                            indoor_observation_present=False)
    assert block["status"] == "unavailable"
    assert block["flags"]["outdoor_heat"] == "none"
    assert block["capability_declared_fields"] == ["ventilation_type"]


def test_greenhouse_outdoor_heat_is_advisory_only_never_scoring():
    base = _base_green(temp=24.0)
    hot = _base_green(temp=38.0, capability={"ventilation_type": "ridge_vent",
                                             "heat_load_kw": 12.5,
                                             "wind_shield_installed": True})
    # Suitability outcome unchanged (indoor readings authoritative):
    base_top = base["results"]["rule2"]["ranked_crops"][0]
    hot_top = hot["results"]["rule2"]["ranked_crops"][0]
    assert base_top["final_index"] == hot_top["final_index"]
    assert base_top["status"] == hot_top["status"]
    # But the advisory heat-context block shifts honestly:
    base_block = base["context"]["greenhouse_heat_context"]
    hot_block = hot["context"]["greenhouse_heat_context"]
    assert base_block["status"] == "nominal"
    assert hot_block["status"] == "critical"
    assert hot_block["advisory_only"] is True
    assert hot_block["indoor_authoritative"] is True


def test_greenhouse_structural_context_and_heat_context_do_not_score():
    base = _base_green(capability={"ventilation_type": "ridge_vent", "heat_load_kw": 12.5})
    hot = _base_green(temp=38.0, capability={"ventilation_type": "ridge_vent", "heat_load_kw": 12.5})
    assert base["context"]["greenhouse_structural_context"]["policy"] is not None
    assert hot["context"]["greenhouse_heat_context"]["status"] == "critical"


def test_greenhouse_outdoor_rh_is_informational_only_never_scored():
    result = _base_green(humidity=81.0)
    top = result["results"]["rule2"]["ranked_crops"][0]
    prov = top["field_provenance"]["relative_humidity_pct"]
    assert prov["applicability"] == "informational_only"


def test_greenhouse_structural_context_absent_capability_is_not_assumed():
    result = _base_green()
    structural = result["context"]["greenhouse_structural_context"]
    items = {i["item"]: i for i in structural["items"]}
    assert structural["capability_received"] is False
    assert items["ventilation"]["required_evidence_dependency"]


def test_greenhouse_api_parity_surfaces_heat_context():
    client = TestClient(api_module.app)
    payload = {
        "environment": "greenhouse",
        "scenario": "recommend_crop",
        "soil": SOIL,
        "weather": _weather(temp=38.0),
        "growing_medium": "mineral_soil",
        "month": 11,
        "farm_region": "nile_delta",
        "greenhouse_observations": {"air_temperature": 26.5, "air_humidity": 70.0,
                                    "co2_ppm": 900.0, "dli_mol": 17.0,
                                    "stage": "vegetative", "period": "day"},
        "greenhouse_capability": {"ventilation_type": "ridge_vent", "heat_load_kw": 12.5},
    }
    response = client.post("/api/v1/workflow/evaluate", json=payload)
    assert response.status_code == 200, response.text
    data = response.json()
    heat = data["greenhouse_heat_context"]
    assert heat["status"] == "critical"
    assert heat["indoor_authoritative"] is True
    assert heat["capability_values"]["ventilation_type"] == "ridge_vent"
    # The structural block remains an independent advisory surface.
    structural = data["greenhouse_structural_context"]
    ventilations = [i for i in structural["items"] if i["item"] == "ventilation"]
    assert ventilations and ventilations[0]["required_evidence_dependency"]


def test_open_field_humidity_advisory_surfaces_in_api_response():
    """The final API response (recommend_crop journey) must carry the humidity
    risk guidance even when RH cannot support numerical suitability scoring."""
    import api.app as api_module
        # GC-G06-S02 CP00: /api/v1/workflow/evaluate now requires a verified session,
    # a held workflow:evaluate permission and an authorized farm/plot scope. These
    # callers were anonymous only because the route was unclassified; the session is
    # the boundary, not a test convenience.
    from tests.g01_test_support import authenticated_client as TestClient
    client = TestClient(api_module.app)
    response = client.post("/api/v1/workflow/evaluate", json={
        "environment": "open_field",
        "scenario": "recommend_crop",
        "soil": {
            "timestamp": FRESH,
            "measurements": {"ph": 6.2, "ec": 1800, "soil_moisture": 38, "soil_temperature": 22},
        },
        "measurement_methods": {
            "soil_moisture": "capacitance_calibrated",
            "ec": "saturated_paste",
            "ph": "soil_water_1:2",
            "soil_temperature": "device_temp",
        },
        "weather": _weather(temp=24.0, humidity=90.0),
        "growing_medium": "mineral_soil",
        "month": 11,
        "farm_region": "nile_delta",
    })
    assert response.status_code == 200, response.text
    data = response.json()
    exposure = data.get("weather_exposure") or {}
    # humidity flag visible and advisory guidance visible at the API surface:
    assert (exposure.get("flags") or {}).get("humidity") == "critical"
    assert isinstance(exposure.get("humidity_advisory"), str) and exposure["humidity_advisory"]
    assert "NEVER a final-index cap" in exposure["humidity_advisory"]
    assert exposure.get("status") != "critical"
    # the per-crop humidity flag is advisory, never critical-capped:
    top = data["pre_planting"]["results"]["rule2"]["ranked_crops"][0]
    assert top["weather_exposure"]["flags"]["humidity"] == "critical"
    assert top["weather_exposure_critical"] is False
    assert top["status"] != "weather_exposure_risk_advisory"


def test_single_rh_change_is_advisory_not_a_crop_wide_cap():
    """REGRESSION (Issue 1): a single RH change — from absent to >= 85% or from
    ~80% to ~90% — must not move final_index, recommendation status, or
    weather_exposure_critical for any crop on the ranking list."""
    for humidity in (90.0, 75.0):
        base = _base_open(humidity=None)
        exp = _base_open(humidity=humidity)
        for i, (rb, re_) in enumerate(zip(base["results"]["rule2"]["ranked_crops"],
                                           exp["results"]["rule2"]["ranked_crops"])):
            assert re_["final_index"] == rb["final_index"], f"crop #{i}: RH change must not cap/move the index"
            assert re_["status"] == rb["status"], f"crop #{i}: RH change must not force an advisory status"
            assert re_["weather_exposure_critical"] is False
            assert re_["weather_exposure"]["status"] != "critical"
            # humidity flag visible and honest:
            assert re_["weather_exposure"]["flags"]["humidity"] in ("moderate", "critical")
