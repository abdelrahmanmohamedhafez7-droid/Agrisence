"""M2-D: profile-data + engine behavior for researched crops.

Covers the M2-C engine semantics (EC yield-loss-onset semantics and
criterion scores, piecewise weather scoring, season/region contextual
advisories, per-field provenance classifications, required-vs-optional
completeness, archived-crop exclusion) against the real researched profile
file. All criteria remain advisory, never planting clearances.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

from rules.rule2_comprehensive import evaluate_crops
from services.preplanting_service import evaluate_preplanting

BASE = Path(__file__).resolve().parents[1]
NOW = datetime.now(timezone.utc)
FRESH_TS = NOW.isoformat()

DEFAULT_SOIL = {
    "readings": {
        "ph": {"value": 6.2, "unit": "pH", "method": "soil_water_1:2"},
        "ec": {"value": 2100, "unit": "µS/cm", "method": "saturated_paste"},
        "soil_moisture": {"value": 42.0, "unit": "%VWC", "method": "capacitance_calibrated"},
        "soil_temperature": {"value": 19.0, "unit": "°C", "method": "thermistor"},
    },
    "soil_context": {"growing_medium": "mineral_soil"},
    "completeness": "complete",
}


def _profiles():
    return json.loads((BASE / "config" / "profiles_dynamic_draft.json").read_text(encoding="utf-8"))


def _fresh_weather(value=24.0):
    return {
        "status": "fresh",
        "air_temperature_c": value,
        "unit_verified": True,
        "unit_source": "explicit_key_celsius",
        "source": "request_payload",
        "provider": "request_payload",
        "fetched_at": FRESH_TS,
        "provenance": {"source": "request_payload", "provider": "request_payload", "fetched_at": FRESH_TS},
    }


def _evaluate(weather, *, crop="tomato", context=None):
    return evaluate_crops(_profiles(), environment="open_field", soil_result=DEFAULT_SOIL,
                          target_crop=crop, weather=weather, context=context)


# ---------------------------------------------------------------------------
# EC threshold semantics: yield-loss onset, never a binary pass/fail
# ---------------------------------------------------------------------------

def test_ec_criterion_carries_yield_loss_onset_semantics():
    result = _evaluate(_fresh_weather(25.0))
    ec = result["ranked_crops"][0]["criteria"]["ec"]
    assert ec["threshold_semantics"] == "yield_loss_onset"
    assert "yield-loss onset" in (ec.get("review_note") or "").lower() or "onset" in (ec.get("review_note") or "").lower()
    assert ec.get("review_status") == "threshold_semantics_reviewed_unverified"


# ---------------------------------------------------------------------------
# Piecewise weather scoring between declared optimal/stress anchors
# ---------------------------------------------------------------------------

def test_weather_criterion_score_is_piecewise_linear_between_anchors():
    # Tomato open_field optimal=[18,25] (source-matched to Map My Crop; P1-A),
    # stress_min=10, stress_max=35.
    # value 25 -> inside optimal band -> 1.0
    r = _evaluate(_fresh_weather(25.0))
    c = r["ranked_crops"][0]["criteria"]["weather_temperature"]
    assert c["status"] == "suitable_per_available"
    assert c["criterion_score"] == 1.0
    assert c["score_basis"] == "piecewise_linear_declared_band"
    assert c["score_anchors"]["opt_lo"] == 18.0
    assert c["score_anchors"]["opt_hi"] == 25.0

    # value 15 -> below optimal, interpolated between stress_min (10) and opt_lo (18)
    r = _evaluate(_fresh_weather(15.0))
    c = r["ranked_crops"][0]["criteria"]["weather_temperature"]
    assert c["status"] == "needs_adjustment"
    assert c["criterion_score"] == 0.625  # (15-10)/(18-10)

    # value 5 -> below stress_min -> 0.0
    r = _evaluate(_fresh_weather(5.0))
    c = r["ranked_crops"][0]["criteria"]["weather_temperature"]
    assert c["criterion_score"] == 0.0

    # value 36 -> above stress_max (35) -> 0.0
    r = _evaluate(_fresh_weather(36.0))
    c = r["ranked_crops"][0]["criteria"]["weather_temperature"]
    assert c["criterion_score"] == 0.0


def test_weather_criterion_score_participates_in_weighted_index():
    # 25°C (inside band) vs 15°C (interpolated 0.625) -> final_index clearly lower.
    good = _evaluate(_fresh_weather(25.0))["ranked_crops"][0]
    low = _evaluate(_fresh_weather(15.0))["ranked_crops"][0]
    assert low["final_index"] < good["final_index"]


# ---------------------------------------------------------------------------
# Season / region: contextual, advisory, never scored
# ---------------------------------------------------------------------------

def test_season_region_is_advisory_not_scored_and_not_clearance():
    ctx = {"month": 7, "farm_region": "nile_delta"}
    result = _evaluate(_fresh_weather(25.0), crop="garlic", context=ctx)
    crop = result["ranked_crops"][0]
    assert crop["season_region"]["season"]["status"] == "out_of_preferred_season"
    assert crop["season_region"]["region"]["status"] == "region_supported"
    advisories = crop["season_region"]["advisories"]
    assert any("Season advisory" in a for a in advisories)
    assert not any(a.startswith("Date advisory") for a in advisories)
    # Season/region advisories never appear as a planting-clearance decision.
    assert crop["status"] in ("suitable_per_available", "needs_adjustment", "partial_assessment", "insufficient_data")


def test_season_region_not_declared_context_is_honest_not_silent():
    result = _evaluate(_fresh_weather(25.0))  # no context
    crop = result["ranked_crops"][0]
    assert crop["season_region"]["season"]["status"] == "not_declared"
    assert crop["season_region"]["region"]["status"] == "not_declared"


# ---------------------------------------------------------------------------
# Field-level provenance classifications
# ---------------------------------------------------------------------------

def test_field_provenance_classified_per_field():
    result = _evaluate(_fresh_weather(25.0))
    summary = result["ranked_crops"][0]["field_provenance_summary"]
    prov = result["ranked_crops"][0]["field_provenance"]
    # Salinity/TDS absent with EC present -> optional_missing, not required.
    assert prov["salinity"]["applicability"] == "optional_missing"
    assert prov["tds"]["applicability"] == "optional_missing"
    assert summary["required_missing"] == 0
    # NPK absent -> not_applicable (descriptive context).
    assert prov["nitrogen"]["applicability"] == "not_applicable"
    # Soil readings are scored.
    assert prov["ph"]["applicability"] == "scored"
    assert prov["ec"]["applicability"] == "scored"
    assert prov["soil_moisture"]["applicability"] == "scored"
    assert prov["soil_temperature"]["applicability"] == "scored"
    # Fresh weather scored.
    assert prov["weather"]["applicability"] == "scored"


def test_salinity_tds_redundant_when_ec_present():
    soil = {
        "readings": {
            "ph": {"value": 6.2, "unit": "pH"},
            "ec": {"value": 2100, "unit": "µS/cm", "method": "saturated_paste"},
            "salinity": {"value": 500, "unit": "sensor_unit"},
            "tds": {"value": 400, "unit": "sensor_unit"},
            "soil_moisture": {"value": 42.0, "unit": "%VWC"},
            "soil_temperature": {"value": 19.0, "unit": "°C"},
        },
        "soil_context": {"growing_medium": "mineral_soil"},
    }
    result = evaluate_crops(_profiles(), environment="open_field", soil_result=soil,
                            target_crop="tomato", weather=_fresh_weather(25.0))
    prov = result["ranked_crops"][0]["field_provenance"]
    assert prov["salinity"]["applicability"] == "redundant_correlated"
    assert prov["tds"]["applicability"] == "redundant_correlated"
    assert prov["ec"]["applicability"] == "scored"


def test_salinity_tds_research_unsupported_when_ec_absent():
    soil = {
        "readings": {
            "ph": {"value": 6.2, "unit": "pH"},
            "salinity": {"value": 500, "unit": "sensor_unit"},
            "tds": {"value": 400, "unit": "sensor_unit"},
            "soil_moisture": {"value": 42.0, "unit": "%VWC"},
            "soil_temperature": {"value": 19.0, "unit": "°C"},
        },
        "soil_context": {"growing_medium": "mineral_soil"},
    }
    result = evaluate_crops(_profiles(), environment="open_field", soil_result=soil,
                            target_crop="tomato", weather=_fresh_weather(25.0))
    prov = result["ranked_crops"][0]["field_provenance"]
    assert prov["salinity"]["applicability"] == "research_unsupported"
    assert prov["tds"]["applicability"] == "research_unsupported"


# ---------------------------------------------------------------------------
# Archived crops must be excluded (not scored)
# ---------------------------------------------------------------------------

def test_archived_legacy_crops_are_excluded_never_scored():
    for archived in ("wheat", "maize"):
        result = _evaluate(_fresh_weather(25.0), crop=archived)
        assert result["ranked_crops"] == []
        assert result["excluded"][0]["excluded_reason"] == "crop_disabled"


# ---------------------------------------------------------------------------
# Service-level completeness semantics (required vs optional)
# ---------------------------------------------------------------------------

def test_service_completeness_is_complete_when_only_optional_fields_missing():
    # ph + ec + soil_moisture + soil_temperature all present; salinity/tds/NPK absent.
    result = evaluate_preplanting({
        "environment": "open_field",
        "growing_medium": "mineral_soil",
        "soil": {"measurements": {"ph": 6.2, "ec": 2100, "soil_moisture": 42.0, "soil_temperature": 19.0}},
        "weather": _fresh_weather(25.0),
    })
    missing = result["context"]["completeness"]["optional_missing"]
    assert result["context"]["completeness"]["completeness"] == "complete"
    assert "salinity" in missing and "tds" in missing and "nitrogen" in missing


def test_service_completeness_is_partial_when_required_fields_missing():
    result = evaluate_preplanting({
        "environment": "open_field",
        "growing_medium": "mineral_soil",
        "soil": {"measurements": {"ph": 6.2}},
        "weather": _fresh_weather(25.0),
    })
    detail = result["context"]["completeness"]
    assert detail["completeness"] == "partial"
    assert "ec" in detail["required_missing"]
    assert "soil_moisture" in detail["required_missing"]
    assert "soil_temperature" in detail["required_missing"]
    assert "ph" not in detail["required_missing"]


def test_service_season_region_block_advisory_only():
    result = evaluate_preplanting({
        "environment": "open_field",
        "growing_medium": "mineral_soil",
        "soil": {"measurements": {"ph": 6.4, "ec": 1800, "soil_moisture": 38.0, "soil_temperature": 17.0}},
        "weather": _fresh_weather(22.0),
        "month": 12,
        "farm_region": "nile_delta",
        "target_crop": "garlic",
    })
    sr = result["context"]["season_region"]
    assert sr["month"] == 12
    assert sr["farm_region"] == "nile_delta"
    garlic = sr["per_crop"]["garlic"]
    assert garlic["season"]["status"] == "in_preferred_season"
    assert garlic["region"]["status"] == "region_supported"


def test_service_season_region_advisory_for_out_of_season_region():
    result = evaluate_preplanting({
        "environment": "open_field",
        "growing_medium": "mineral_soil",
        "soil": {"measurements": {"ph": 6.4, "ec": 1800, "soil_moisture": 38.0, "soil_temperature": 17.0}},
        "weather": _fresh_weather(22.0),
        "month": 6,
        "farm_region": "sinai_off",
        "target_crop": "garlic",
    })
    sr = result["context"]["season_region"]
    garlic = sr["per_crop"]["garlic"]
    assert garlic["season"]["status"] == "out_of_preferred_season"
    assert garlic["region"]["status"] == "region_unsupported"
    assert len(sr["advisories"]) == 2
