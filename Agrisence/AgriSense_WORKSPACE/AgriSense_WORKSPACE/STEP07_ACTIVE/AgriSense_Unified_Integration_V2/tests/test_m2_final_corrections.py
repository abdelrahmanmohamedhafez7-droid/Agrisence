"""M2 Final Independent Acceptance Corrections — honest-method declarations,
greenhouse structural context, farm-location path resolution, caller-side
exposure-block provenance, and legacy exposure-call honesty.

These tests document the M2 final correction contracts (P0-3 profile-side
method honesty, P1-1/P1-2/P1-3 wiring and caller-side evidence) rather than
loosening any code path to make tests pass.
"""
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from rules.rule2_comprehensive import evaluate_crops
from services.preplanting_service import evaluate_preplanting
from services.greenhouse_structural_context import (
    validate_greenhouse_capability, greenhouse_structural_context_block,
)

BASE = Path(__file__).resolve().parents[1]
PROFILES = json.loads((BASE / "config" / "profiles_dynamic_draft.json").read_text(encoding="utf-8"))


def _soil(moisture_reading):
    return {
        "readings": {
            "ph": {"value": 6.2, "unit": "pH", "method": "soil_water_1:2"},
            "ec": {"value": 1500, "unit": "µS/cm", "method": "saturated_paste"},
            "soil_moisture": moisture_reading,
            "soil_temperature": {"value": 19.0, "unit": "°C", "method": "thermistor"},
        },
        "soil_context": {"growing_medium": "mineral_soil"},
        "completeness": "complete",
    }


# ---------------------------------------------------------------------------
# P0-3: profile-side moisture-method honesty
# ---------------------------------------------------------------------------

def test_profile_soil_moisture_methods_are_method_honest():
    """The catalog never presents tensiometer as an acceptable method for a
    volumetric (%VWC) criterion; the tensiometer is documented as matric-potential."""
    blocks = 0
    for crop_id, crop in PROFILES["crops"].items():
        for env_name, env in (crop.get("environments") or {}).items():
            crit = (env.get("measurements") or {}).get("soil_moisture")
            if not isinstance(crit, dict):
                continue
            blocks += 1
            methods = crit.get("methods") or []
            assert "tensiometer" not in methods, (crop_id, env_name)
            assert "capacitance_calibrated" in methods
            assert "gravimetric" in methods
            # Honest documentation is required, not optional.
            assert crit.get("calibration_requirement")
            assert crit.get("methods_matric_potential") == ["tensiometer"]
            assert crit.get("methods_gravimetric_evidence_required")
            assert crit.get("methods_capacitance_calibration_required")
            assert crit.get("honesty")
    assert blocks >= 20


def test_tensiometer_against_vwc_profile_refuses_honestly():
    r = evaluate_crops(PROFILES, environment="open_field",
                        soil_result=_soil({"value": 45.0, "unit": "cbar", "method": "tensiometer"}),
                        target_crop="tomato")
    crit = r["ranked_crops"][0]["criteria"]["soil_moisture"]
    assert crit["status"] == "insufficient_data"
    assert crit.get("method_compatibility") not in ("verified_comparable",)
    assert not crit.get("provisional_method")


def test_capacitance_calibrated_is_verified_comparable():
    r = evaluate_crops(PROFILES, environment="open_field",
                        soil_result=_soil({"value": 38.0, "unit": "%VWC",
                                            "method": "capacitance_calibrated"}),
                        target_crop="tomato")
    crit = r["ranked_crops"][0]["criteria"]["soil_moisture"]
    assert crit["method_compatibility"] == "verified_comparable"
    assert not crit.get("provisional_method")


def test_capacitance_generic_is_screening_only_never_verified():
    r = evaluate_crops(PROFILES, environment="open_field",
                        soil_result=_soil({"value": 38.0, "unit": "%VWC",
                                            "method": "capacitance_generic"}),
                        target_crop="tomato")
    crit = r["ranked_crops"][0]["criteria"]["soil_moisture"]
    assert crit["provisional_method"] is True
    assert crit["method_compatibility"] == "provisional_non_comparable"


def test_gravimetric_with_full_evidence_is_verified_with_conversion_record():
    r = evaluate_crops(PROFILES, environment="open_field",
                        soil_result=_soil({
                            "value": 25.0, "unit": "percent", "method": "gravimetric",
                            "bulk_density_kg_m3": 1300.0, "conversion_documented": True}),
                        target_crop="tomato")
    crit = r["ranked_crops"][0]["criteria"]["soil_moisture"]
    assert crit["status"] == "suitable_per_available"
    assert crit["method_compatibility"] == "verified_comparable"
    conv = crit.get("verified_gravimetric_conversion")
    assert isinstance(conv, dict)
    assert conv["bulk_density_kg_m3"] == 1300.0
    assert conv["source_unit"] == "percent"


def test_gravimetric_without_evidence_is_refused():
    for reading in (
        {"value": 25.0, "unit": "percent", "method": "gravimetric"},
        {"value": 25.0, "unit": "percent", "method": "gravimetric",
         "bulk_density_kg_m3": 1300.0},
        {"value": 25.0, "unit": "percent", "method": "gravimetric",
         "conversion_documented": True},
    ):
        r = evaluate_crops(PROFILES, environment="open_field",
                            soil_result=_soil(reading), target_crop="tomato")
        crit = r["ranked_crops"][0]["criteria"]["soil_moisture"]
        assert crit["status"] == "insufficient_data"
        assert crit.get("method_compatibility") != "verified_comparable"
        assert crit.get("verified_gravimetric_conversion") is None


# ---------------------------------------------------------------------------
# P1-2: greenhouse structural/capability context validation
# ---------------------------------------------------------------------------

def test_structural_context_validates_known_fields():
    out = validate_greenhouse_capability({"ventilation_type": "ridge_vent",
                                          "heat_load_kw": 12.5,
                                          "wind_shield_installed": True})
    assert out == {"ventilation_type": "ridge_vent",
                   "heat_load_kw": 12.5, "wind_shield_installed": True}


def test_structural_context_rejects_unknown_fields():
    with pytest.raises(ValueError, match="Unknown greenhouse_capability"):
        validate_greenhouse_capability({"heat_pump": True})


def test_structural_context_rejects_string_boolean():
    with pytest.raises(ValueError, match="boolean"):
        validate_greenhouse_capability({"wind_shield_installed": "true"})


def test_structural_context_rejects_unknown_field_for_open_field_service():
    with pytest.raises(ValueError, match="greenhouse environments only"):
        evaluate_preplanting({
            "environment": "open_field",
            "soil": {"measurements": {"ph": 6.2, "ec": 1800, "soil_moisture": 38,
                                       "soil_temperature": 22},
                     "timestamp": datetime.now(timezone.utc).isoformat()},
            "target_crop": "tomato",
            "growing_medium": "mineral_soil",
            "greenhouse_capability": {"heat_load_kw": 12.0},
        })


def test_structural_context_block_is_honest_advisory():
    block = greenhouse_structural_context_block({"ventilation_type": "ridge_vent"})
    assert block["status"] == "advisory_contextual_only"
    assert block["advisory_only"] is True
    assert block["indoor_authoritative"] is True
    assert block["capability_received"] is True
    assert set(block["capability_declared_fields"]) == {"ventilation_type"}
    for item in block["items"]:
        assert item["status"] == "informational_only"


def test_greenhouse_service_returns_structural_context_as_advisory():
    result = evaluate_preplanting({
        "environment": "greenhouse",
        "soil": {"measurements": {"ph": 6.0, "ec": 1800, "soil_moisture": 38,
                                  "soil_temperature": 22},
                 "timestamp": datetime.now(timezone.utc).isoformat()},
        "greenhouse_observations": {"air_temperature": 27, "air_humidity": 70, "co2_ppm": 800,
                                    "dli_mol": 18, "stage": "vegetative", "period": "day"},
        "greenhouse_capability": {"ventilation_type": "ridge_vent", "heat_load_kw": 12.5},
        "target_crop": "tomato",
        "growing_medium": "mineral_soil",
    })
    ctx = result["context"]
    block = ctx["greenhouse_structural_context"]
    assert isinstance(block, dict)
    assert block["status"] == "advisory_contextual_only"
    assert block["indoor_authoritative"] is True
    assert set(block["capability_declared_fields"]) == {"ventilation_type", "heat_load_kw"}


# ---------------------------------------------------------------------------
# P1-1: farm/region resolution uses the configured farm-locations path
# ---------------------------------------------------------------------------

def test_season_context_uses_configured_farm_locations_file(monkeypatch, tmp_path):
    config = tmp_path / "farm_locations.json"
    config.write_text(json.dumps({
        "farms": {
            "farm_one": {"latitude": 29.97, "longitude": 31.13,
                         "region": "nile_delta", "timezone": "Africa/Cairo"}
        }
    }))
    monkeypatch.setenv("AGRISENCE_FARM_LOCATIONS", str(config))
    result = evaluate_preplanting({
        "environment": "open_field",
        "soil": {"measurements": {"ph": 6.2, "ec": 1800, "soil_moisture": 38,
                                  "soil_temperature": 22},
                 "timestamp": datetime.now(timezone.utc).isoformat()},
        "target_crop": "tomato",
        "growing_medium": "mineral_soil",
        "farm": "farm_one",
    })
    season = result["context"]["season_region"]
    assert season["farm_region"] == "nile_delta"
    assert season["farm_region_source"] == "trusted_farm_config"
    assert season["farm_region_trusted"] is True
    assert season["month_source"] == "trusted_farm_timezone"


def test_season_context_unreadable_config_is_honest_unverified(monkeypatch, tmp_path):
    config = tmp_path / "does_not_exist.json"
    monkeypatch.setenv("AGRISENCE_FARM_LOCATIONS", str(config))
    result = evaluate_preplanting({
        "environment": "open_field",
        "soil": {"measurements": {"ph": 6.2, "ec": 1800, "soil_moisture": 38,
                                  "soil_temperature": 22},
                 "timestamp": datetime.now(timezone.utc).isoformat()},
        "target_crop": "tomato",
        "growing_medium": "mineral_soil",
        "farm": "farm_one",
        "farm_region": "nile_delta",
    })
    season = result["context"]["season_region"]
    # Caller-declared region is honestly unverified — never silently trusted.
    assert season["farm_region"] == "nile_delta"
    assert season["farm_region_source"] == "caller_declared_unverified"
    assert season["farm_region_trusted"] is False


# ---------------------------------------------------------------------------
# P1-2: caller-side exposure-block provenance (honest record)
# ---------------------------------------------------------------------------

def test_caller_side_exposure_block_record_is_honest():
    """When weather is stale, the exposure block is excluded and the caller-side
    record must say so — never present excluded exposure as derived."""
    stale = {"air_temperature_c": 27.5,
             "timestamp": (datetime.now(timezone.utc) - timedelta(hours=48)).isoformat()}
    result = evaluate_preplanting({
        "environment": "open_field",
        "soil": {"measurements": {"ph": 6.2, "ec": 1800, "soil_moisture": 38,
                                  "soil_temperature": 22},
                 "timestamp": datetime.now(timezone.utc).isoformat()},
        "target_crop": "tomato",
        "growing_medium": "mineral_soil",
        "weather": stale,
    })
    exposure_record = (result.get("context", {}).get("weather_assessment", {}) or {}).get("weather_exposure")
    assert isinstance(exposure_record, dict)
    assert exposure_record["derived"] is False
    assert exposure_record["status"] is None
    assert "excluded" in (exposure_record["reason"] or "").lower()


def test_caller_side_exposure_block_derived_when_fresh():
    fresh = {"air_temperature_c": 24.0,
             "precipitation_mm": 2.0,
             "wind_speed_kmh": 10.0,
             "timestamp": datetime.now(timezone.utc).isoformat(),
             "fetched_at": datetime.now(timezone.utc).isoformat(),
             "status": "fresh",
             "unit_verified": True,
             "unit_source": "explicit_key_celsius",
             "source": "request_payload",
             "provider": "request_payload",
             "provenance": {"source": "request_payload", "provider": "request_payload",
                            "fetched_at": datetime.now(timezone.utc).isoformat()},
             "hourly_forecast": [
                 {"time": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
                  "temperature_2m": 24.0, "precipitation_mm": 0.0, "wind_speed_kmh": 10.0},
                 {"time": (datetime.now(timezone.utc) + timedelta(hours=5)).isoformat(),
                  "temperature_2m": 26.0, "precipitation_mm": 2.0, "wind_speed_kmh": 12.0},
             ]}
    result = evaluate_preplanting({
        "environment": "open_field",
        "soil": {"measurements": {"ph": 6.2, "ec": 1800, "soil_moisture": 38,
                                  "soil_temperature": 22},
                 "timestamp": datetime.now(timezone.utc).isoformat()},
        "target_crop": "tomato",
        "growing_medium": "mineral_soil",
        "weather": fresh,
    })
    exposure_record = (result.get("context", {}).get("weather_assessment", {}) or {}).get("weather_exposure")
    assert isinstance(exposure_record, dict)
    assert exposure_record["derived"] is True
    assert exposure_record["per_field"]["hourly_forecast"]["applicability"] == "contextual_modifier"
    assert exposure_record["per_field"]["precipitation_mm"]["applicability"] == "contextual_modifier"


# ---------------------------------------------------------------------------
# Legacy call site honesty: hourly forecast never labelled usable when the
# reading is ineligible (the exposure gate is never bypassed).
# ---------------------------------------------------------------------------

def test_ineligible_weather_hourly_forecast_is_never_contextual_modifier():
    stale = {"air_temperature_c": 27.5,
             "fetched_at": (datetime.now(timezone.utc) - timedelta(hours=6)).isoformat(),
             "timestamp": (datetime.now(timezone.utc) - timedelta(hours=6)).isoformat(),
             "hourly_forecast": [
                 {"time": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(),
                  "temperature_2m": 24.0},
                 {"time": (datetime.now(timezone.utc) + timedelta(hours=5)).isoformat(),
                  "temperature_2m": 26.0},
             ]}
    r = evaluate_crops(PROFILES, environment="open_field",
                       soil_result=_soil({"value": 38.0, "unit": "%VWC",
                                           "method": "capacitance_calibrated"}),
                       target_crop="tomato", weather=stale)
    prov = r["ranked_crops"][0]["field_provenance"]
    hf = prov.get("hourly_forecast")
    assert hf is not None
    assert hf["applicability"] == "invalid_or_stale"
    assert prov["forecast_exposure"]["applicability"] == "invalid_or_stale"
    assert prov["weather_exposure"]["applicability"] == "not_applicable"
