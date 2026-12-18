"""M2 residual weather unit/provenance edge cases — counterfactual tests.

Contract under test:
  * a generic `wind_speed` key with no declared unit never defaults to m/s
    (ambiguous generic keys fail closed); only `wind_speed_ms` may use the
    documented m/s convention and `wind_speed_kmh` the documented km/h;
  * an explicit incompatible declared precipitation unit is never silently
    treated as mm — it is dropped, never relabeled;
  * declared humidity units are validated consistently for both the current
    reading path and the forecast-entry path;
  * an hourly forecast entry that fails timestamp/horizon/unit validation
    never contributes to the exposure screen or the recorded eligibility;
  * invalid units cannot change final_index, status, ranking, or
    recommendations — at the direct engine level (rules.rule2_comprehensive)
    and at the Unified API level (POST /api/v1/workflow/evaluate).
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import api.app as api_module
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
from rules.rule2_comprehensive import evaluate_crops
from services.weather_provider import (
    _validate_hourly_forecast_entries,
    _optional_weather_fields,
    weather_subfields_validated,
)

BASE = Path(__file__).resolve().parents[1]
PROFILES = json.loads((BASE / "config" / "profiles_dynamic_draft.json").read_text(encoding="utf-8"))

NOW = datetime.now(timezone.utc)
FRESH = (NOW - timedelta(seconds=5)).isoformat()


def _soil():
    return {
        "readings": {
            "ph": {"value": 6.2, "unit": "pH", "method": "soil_water_1:2"},
            "ec": {"value": 1500, "unit": "µS/cm", "method": "saturated_paste"},
            "soil_moisture": {"value": 38.0, "unit": "%VWC", "method": "capacitance_calibrated"},
            "soil_temperature": {"value": 19.0, "unit": "°C", "method": "thermistor"},
        },
        "soil_context": {"growing_medium": "mineral_soil"},
        "completeness": "complete",
    }


def _fresh_weather(**overrides):
    w = {
        "air_temperature_c": 24.0,
        "fetched_at": FRESH,
        "timestamp": FRESH,
        "status": "fresh",
        "unit_verified": True,
        "unit_source": "explicit_key_celsius",
        "source": "request_payload",
        "provider": "request_payload",
        "provenance": {"source": "request_payload", "provider": "request_payload",
                       "fetched_at": FRESH},
    }
    w.update(overrides)
    return w


def _entry(time_delta_h, **overrides):
    e = {"time": (NOW + timedelta(hours=time_delta_h)).isoformat()}
    e.update(overrides)
    return e


def _baseline_payload(**overrides):
    payload = {
        "environment": "open_field",
        "scenario": "recommend_crop",
        "soil": {"timestamp": FRESH,
                 "measurements": {"ph": 6.2, "ec": 1800, "soil_moisture": 38,
                                  "soil_temperature": 22}},
        "growing_medium": "mineral_soil",
        "weather": _fresh_weather(),
    }
    payload.update(overrides)
    return payload


def _api_client():
    return TestClient(api_module.app)


# ---------------------------------------------------------------------------
# Layer-level unit contracts
# ---------------------------------------------------------------------------

def test_generic_wind_key_without_unit_fails_closed_not_defaulted_to_ms():
    # Generic `wind_speed` documents NOTHING — it must never default to m/s.
    result = _validate_hourly_forecast_entries(
        [_entry(1, temperature_2m=24.0, wind_speed=5.0)],
        now=NOW, horizon_hours=24)
    assert result["entries"] == []
    reasons = {d.get("reason") for d in result["dropped"]}
    assert "wind_unit_missing" in reasons


def test_generic_wind_key_with_unsupported_declared_unit_fails_closed():
    result = _validate_hourly_forecast_entries(
        [_entry(1, temperature_2m=24.0, wind_speed=5.0, wind_unit="knots")],
        now=NOW, horizon_hours=24)
    assert result["entries"] == []
    reasons = {d.get("reason") for d in result["dropped"]}
    assert "wind_unit_unsupported" in reasons


def test_named_ms_key_uses_documented_ms_convention_not_generic_default():
    result = _validate_hourly_forecast_entries(
        [_entry(1, temperature_2m=24.0, wind_speed_ms=5.0)],
        now=NOW, horizon_hours=24)
    assert len(result["entries"]) == 1
    assert result["entries"][0]["wind_speed_kmh"] == pytest.approx(18.0, abs=0.05)


def test_generic_wind_key_with_explicit_declared_unit_is_respected():
    result = _validate_hourly_forecast_entries(
        [_entry(1, temperature_2m=24.0, wind_speed=5.0, wind_unit="km/h")],
        now=NOW, horizon_hours=24)
    assert len(result["entries"]) == 1
    assert result["entries"][0]["wind_speed_kmh"] == pytest.approx(5.0, abs=0.05)


def test_precip_declared_incompatible_unit_is_never_treated_as_mm():
    result = _validate_hourly_forecast_entries(
        [_entry(1, temperature_2m=24.0, precipitation_mm=4.0, precipitation_unit="inch")],
        now=NOW, horizon_hours=24)
    assert result["entries"] == []
    reasons = {d.get("reason") for d in result["dropped"]}
    assert "precipitation_unit_unsupported" in reasons


def test_rh_declared_incompatible_unit_is_rejected_consistently():
    result = _validate_hourly_forecast_entries(
        [_entry(1, temperature_2m=24.0, relative_humidity_pct=65.0, humidity_unit="mbar")],
        now=NOW, horizon_hours=24)
    assert result["entries"] == []
    reasons = {d.get("reason") for d in result["dropped"]}
    assert "humidity_unit_unsupported" in reasons


def test_valid_declared_units_are_accepted_in_forecast_entries():
    result = _validate_hourly_forecast_entries(
        [_entry(1, temperature_2m=24.0, temperature_2m_unit="°C",
                precipitation_mm=1.5, precipitation_unit="mm",
                relative_humidity_pct=65.0, humidity_unit="%",
                wind_speed_kmh=12.0)],
        now=NOW, horizon_hours=24)
    assert len(result["entries"]) == 1
    assert result["entries"][0]["precipitation_mm"] == 1.5
    assert result["entries"][0]["relative_humidity_pct"] == 65.0
    assert result["entries"][0]["wind_speed_kmh"] == 12.0


def test_optional_weather_fields_omits_incompatible_declared_units():
    out = _optional_weather_fields({
        "relative_humidity_pct": 65.0, "humidity_unit": "mbar",
        "precipitation_mm": 1.5, "precipitation_unit": "inch",
        "wind_speed": 5.0,  # ambiguous generic key: no unit declared
    }, now=NOW)
    assert "relative_humidity_pct" not in out
    assert "precipitation_mm" not in out
    assert "wind_speed_kmh" not in out


def test_blank_and_non_string_declared_units_fail_closed():
    for bad_unit in ("", "   ", 3, True):
        out = _optional_weather_fields({
            "relative_humidity_pct": 65.0, "humidity_unit": bad_unit,
            "precipitation_mm": 1.5, "precipitation_unit": bad_unit,
        }, now=NOW)
        assert "relative_humidity_pct" not in out, bad_unit
        assert "precipitation_mm" not in out, bad_unit
        validated = weather_subfields_validated(_fresh_weather(
            relative_humidity_pct=65.0, humidity_unit=bad_unit,
            precipitation_mm=1.5, precipitation_unit=bad_unit,
        ), now=NOW)
        assert validated["relative_humidity_pct"]["eligible"] is False, bad_unit
        assert validated["precipitation_mm"]["eligible"] is False, bad_unit


def test_current_reading_subfield_validation_rejects_incompatible_units():
    # Current-reading path: same contract as the forecast path.
    reading = _fresh_weather(
        precipitation_mm=1.5, precipitation_unit="inch",
        relative_humidity_pct=65.0, humidity_unit="mbar",
    )
    validated = weather_subfields_validated(reading, now=NOW)
    assert validated["precipitation_mm"]["eligible"] is False
    assert validated["precipitation_mm"]["value"] is None
    assert validated["relative_humidity_pct"]["eligible"] is False
    assert validated["relative_humidity_pct"]["value"] is None


def test_current_reading_subfields_accept_valid_units():
    reading = _fresh_weather(
        precipitation_mm=1.5, precipitation_unit="mm",
        relative_humidity_pct=65.0, humidity_unit="%",
        wind_speed_kmh=12.0,
    )
    validated = weather_subfields_validated(reading, now=NOW)
    assert validated["precipitation_mm"]["eligible"] is True
    assert validated["precipitation_mm"]["value"] == 1.5
    assert validated["relative_humidity_pct"]["eligible"] is True
    assert validated["wind_speed_kmh"]["eligible"] is True


# ---------------------------------------------------------------------------
# Direct-engine counterfactual: invalid units == absent fields
# ---------------------------------------------------------------------------

def _engine_result(weather):
    return evaluate_crops(PROFILES, environment="open_field",
                          soil_result=_soil(), target_crop="tomato",
                          weather=weather)


def _result_signature(result):
    ranked = result.get("ranked_crops") or []
    return {
        "status": result.get("status"),
        "ranked_order": [r.get("crop_id") for r in ranked],
        "final_indexes": {r.get("crop_id"): r.get("final_index") for r in ranked},
        "recommendations": [(r.get("crop_id"), r.get("score"), r.get("final_index"), r.get("status"))
                             for r in (result.get("actual_crop_recommendations") or [])],
    }


def test_engine_invalid_units_cannot_change_final_index_status_ranking_recommendations():
    baseline = _engine_result(_fresh_weather())
    # Every optional field carries an invalid declared unit or is generic-unitless;
    # hourly entries are all rejected.
    counterfactual = _engine_result(_fresh_weather(
        wind_speed=5.0,  # ambiguous generic: no unit declared
        precipitation_mm=4.0, precipitation_unit="inch",
        relative_humidity_pct=65.0, humidity_unit="mbar",
        hourly_forecast=[
            _entry(1, temperature_2m=24.0, temperature_2m_unit="°F"),
            _entry(2, temperature_2m=26.0, precipitation_mm=2.0, precipitation_unit="inch"),
            _entry(3, temperature_2m=28.0, wind_speed=5.0),
        ],
    ))
    # 1. Outcomes identical.
    assert _result_signature(baseline) == _result_signature(counterfactual)
    # 2. Provenance honestly reports the rejection.
    top = (counterfactual.get("ranked_crops") or [None])[0]
    prov = top.get("field_provenance") if isinstance(top, dict) else {}
    assert prov.get("hourly_forecast", {}).get("applicability") == "invalid_or_stale"
    assert prov.get("forecast_exposure", {}).get("applicability") == "invalid_or_stale"
    assert prov.get("precipitation_mm", {}).get("applicability") == "invalid_or_stale"
    assert prov.get("relative_humidity_pct", {}).get("applicability") == "invalid_or_stale"
    # wind_speed is a generic key the engine never reads into evaluated inputs.
    assert prov.get("wind_speed_kmh", {}).get("applicability") == "not_applicable"
    exposure = top.get("weather_exposure") if isinstance(top, dict) else None
    if isinstance(exposure, dict):
        elig = exposure.get("subfield_eligibility") or {}
        assert elig.get("precipitation_mm", {}).get("eligible") is False
        assert elig.get("relative_humidity_pct", {}).get("eligible") is False
        assert elig.get("hourly_forecast", {}).get("eligible") is False


def test_engine_valid_forecast_is_used_and_recorded():
    valid = _fresh_weather(
        hourly_forecast=[
            _entry(1, temperature_2m=24.0, precipitation_mm=0.5, wind_speed_kmh=10.0),
            _entry(5, temperature_2m=26.0, precipitation_mm=1.5, wind_speed_kmh=12.0),
        ])
    result = _engine_result(valid)
    top = (result.get("ranked_crops") or [None])[0]
    prov = top.get("field_provenance") if isinstance(top, dict) else {}
    assert prov.get("hourly_forecast", {}).get("applicability") == "contextual_modifier"
    assert prov.get("forecast_exposure", {}).get("applicability") == "contextual_modifier"
    exposure = top.get("weather_exposure") if isinstance(top, dict) else None
    assert isinstance(exposure, dict)
    sub = exposure.get("subfield_eligibility") or {}
    assert sub.get("hourly_forecast", {}).get("eligible") is True
    features = exposure.get("forecast") or {}
    assert features.get("hours_considered") == 2
    assert features.get("precipitation_hours") == 2


def test_engine_all_forecast_entries_rejected_labels_forecast_excluded():
    all_invalid = _fresh_weather(
        hourly_forecast=[
            _entry(1, temperature_2m=24.0, temperature_2m_unit="°F"),
            _entry(2, temperature_2m=26.0, wind_speed=5.0),
            _entry(99, temperature_2m=28.0),  # beyond the 24h horizon
        ])
    result = _engine_result(all_invalid)
    top = (result.get("ranked_crops") or [None])[0]
    prov = top.get("field_provenance") if isinstance(top, dict) else {}
    assert prov.get("hourly_forecast", {}).get("applicability") == "invalid_or_stale"
    assert prov.get("forecast_exposure", {}).get("applicability") == "invalid_or_stale"


def test_engine_provisional_legacy_payload_never_yields_scoreable_forecast():
    legacy = {
        "air_temperature_c": 24.0,  # legacy explicit-Celsius key, no status
        "hourly_forecast": [_entry(2, temperature_2m=26.0)],
    }
    result = _engine_result(legacy)
    top = (result.get("ranked_crops") or [None])[0]
    prov = top.get("field_provenance") if isinstance(top, dict) else {}
    assert prov.get("hourly_forecast", {}).get("applicability") == "invalid_or_stale"
    assert prov.get("forecast_exposure", {}).get("applicability") == "invalid_or_stale"


# ---------------------------------------------------------------------------
# Unified API counterfactual: invalid units == absent fields
# ---------------------------------------------------------------------------

def test_api_invalid_units_cannot_change_outcomes():
    c = _api_client()
    payload_baseline = _baseline_payload()
    payload_counter = _baseline_payload(
        weather=_fresh_weather(
            hourly_forecast=[
                _entry(1, temperature_2m=24.0, temperature_2m_unit="°F"),
                _entry(2, temperature_2m=26.0, precipitation_mm=2.0, precipitation_unit="inch"),
                _entry(3, temperature_2m=28.0, wind_speed_ms=9.0, wind_unit="knots"),
            ],
            wind_speed=5.0,                    # ambiguous generic key
            precipitation_mm=4.0, precipitation_unit="inch",
            relative_humidity_pct=65.0, humidity_unit="mbar",
        ),
    )
    base = c.post("/api/v1/workflow/evaluate", json=payload_baseline)
    bad = c.post("/api/v1/workflow/evaluate", json=payload_counter)
    assert base.status_code == 200, base.text
    assert bad.status_code == 200, bad.text
    base_data = base.json()
    bad_data = bad.json()
    # Same overall status + recommendations.
    assert bad_data.get("status") == base_data.get("status")
    assert (bad_data.get("weather_scored") is base_data.get("weather_scored")) is True
    base_recs = base_data.get("actual_crop_recommendations") or []
    bad_recs = bad_data.get("actual_crop_recommendations") or []
    assert [(r.get("crop_id"), r.get("score"), r.get("final_index"), r.get("status")) for r in base_recs] == \
           [(r.get("crop_id"), r.get("score"), r.get("final_index"), r.get("status")) for r in bad_recs]
    # Same pre-planting ranking order + final index per crop.
    base_ranked = base_data.get("pre_planting", {}).get("results", {}).get("rule2", {}).get("ranked_crops") or []
    bad_ranked = bad_data.get("pre_planting", {}).get("results", {}).get("rule2", {}).get("ranked_crops") or []
    assert [r.get("crop_id") for r in bad_ranked] == [r.get("crop_id") for r in base_ranked]
    assert [r.get("final_index") for r in bad_ranked] == [r.get("final_index") for r in base_ranked]
    # Weather exposure: derived flag identical; invalid fields never usable.
    base_exp = base_data.get("weather_exposure") if isinstance(base_data.get("weather_exposure"), dict) else {}
    bad_exp = bad_data.get("weather_exposure") if isinstance(bad_data.get("weather_exposure"), dict) else {}
    assert bad_exp.get("derived") is base_exp.get("derived")
    bad_fields = bad_exp.get("per_field") or {}
    bad_precip = bad_fields.get("precipitation_mm")
    if bad_precip is not None:
        assert bad_precip.get("applicability") in ("invalid_or_stale", "not_applicable")
    for field in ("hourly_forecast", "forecast_exposure"):
        entry = bad_fields.get(field)
        if entry is not None:
            assert entry.get("applicability") in ("invalid_or_stale", "not_applicable")


def test_api_valid_forecast_is_presented_as_advisory_context():
    c = _api_client()
    payload = _baseline_payload(
        weather=_fresh_weather(
            precipitation_mm=0.5,
            wind_speed_kmh=10.0,
            hourly_forecast=[
                _entry(1, temperature_2m=24.0, precipitation_mm=0.5, wind_speed_kmh=10.0),
                _entry(5, temperature_2m=26.0, precipitation_mm=1.5, wind_speed_kmh=12.0),
            ],
        ),
    )
    response = c.post("/api/v1/workflow/evaluate", json=payload)
    assert response.status_code == 200, response.text
    data = response.json()
    exposure = data.get("weather_exposure")
    assert isinstance(exposure, dict)
    assert exposure.get("derived") is True
    fields = exposure.get("per_field") or {}
    assert fields.get("hourly_forecast", {}).get("applicability") == "contextual_modifier"
    assert fields.get("forecast_exposure", {}).get("applicability") == "contextual_modifier"
    assert fields.get("precipitation_mm", {}).get("applicability") == "contextual_modifier"
    assert fields.get("wind_speed_kmh", {}).get("applicability") == "contextual_modifier"


# ---------------------------------------------------------------------------
# Fix 1 — contradictory wind-speed unit declarations must never silently
# override the physical meaning of the value (named km/h key + explicit unit)
# ---------------------------------------------------------------------------

def test_named_kmh_key_rejects_conflicting_unit_declarations():
    # wind_speed_kmh documents km/h — a declaration of m/s or knots is
    # contradictory and fails closed: the field is omitted, never relabeled.
    for bad in ("m/s", "mph", "knots", "", "   ", 3, True):
        for key in ("wind_unit", "wind_speed_unit"):
            out = _optional_weather_fields({"wind_speed_kmh": 15.0, key: bad}, now=NOW)
            assert "wind_speed_kmh" not in out, (bad, key)


def test_named_kmh_key_agreement_is_accepted_without_conversion():
    # A declaration that agrees (km/h family) is recorded, value untouched.
    out = _optional_weather_fields({"wind_speed_kmh": 15.0, "wind_unit": "km/h"}, now=NOW)
    assert out.get("wind_speed_kmh") == 15.0
    # No explicit declaration at all — key-name convention documented.
    out2 = _optional_weather_fields({"wind_speed_kmh": 15.0}, now=NOW)
    assert out2.get("wind_speed_kmh") == 15.0


def test_named_ms_key_conflicting_declaration_fails_closed():
    # wind_speed_ms documents m/s — a declaration of km/h is contradictory.
    out = _optional_weather_fields({"wind_speed_ms": 5.0, "wind_unit": "km/h"}, now=NOW)
    assert "wind_speed_kmh" not in out
    out = _optional_weather_fields({"wind_speed_ms": 5.0}, now=NOW)
    assert out.get("wind_speed_kmh") == pytest.approx(18.0, abs=0.05)


def test_conflicting_declarations_cannot_pick_a_unit():
    # Two wind-unit declarations disagreeing with each other fail closed.
    for decl1, decl2 in (("km/h", "m/s"), ("m/s", "km/h"), ("knots", "mph"), ("km/h", "knots")):
        out = _optional_weather_fields({
            "wind_speed_kmh": 15.0, "wind_unit": decl1, "wind_speed_unit": decl2}, now=NOW)
        assert "wind_speed_kmh" not in out, (decl1, decl2)
        out = _optional_weather_fields({
            "wind_speed": 5.0, "wind_unit": decl1, "wind_speed_unit": decl2}, now=NOW)
        assert "wind_speed_kmh" not in out, (decl1, decl2)


def test_generic_key_requires_explicit_unit_and_supports_valid_conversion():
    out = _optional_weather_fields({"wind_speed": 5.0, "wind_unit": "m/s"}, now=NOW)
    assert out.get("wind_speed_kmh") == pytest.approx(18.0, abs=0.05)
    out = _optional_weather_fields({"wind_speed": 5.0, "wind_unit": "km/h"}, now=NOW)
    assert out.get("wind_speed_kmh") == pytest.approx(5.0, abs=0.05)
    out = _optional_weather_fields({"wind_speed": 5.0, "wind_unit": "knots"}, now=NOW)
    assert "wind_speed_kmh" not in out


def test_named_key_contradictory_declaration_fails_closed_in_subfields_and_entries():
    reading = _fresh_weather(wind_speed_kmh=15.0, wind_unit="m/s")
    assert weather_subfields_validated(reading, now=NOW)["wind_speed_kmh"]["eligible"] is False
    reading = _fresh_weather(wind_speed_kmh=65.0, wind_unit="knots")
    assert weather_subfields_validated(reading, now=NOW)["wind_speed_kmh"]["eligible"] is False
    # Named km/h key + conflicting explicit unit: entry must be dropped.
    result = _validate_hourly_forecast_entries(
        [_entry(1, temperature_2m=24.0, wind_speed_kmh=15.0, wind_unit="m/s")],
        now=NOW, horizon_hours=24)
    assert result["entries"] == []
    reasons = {d.get("reason") for d in result["dropped"]}
    assert "wind_unit_contradictory" in reasons


def test_engine_contradictory_wind_declaration_cannot_change_outcomes():
    baseline = _engine_result(_fresh_weather(wind_speed_kmh=15.0, wind_unit="km/h"))
    counterfactual = _engine_result(_fresh_weather(wind_speed_kmh=15.0, wind_unit="m/s"))
    # Baseline keeps a VALID (15 km/h, km/h-family) wind as a contextual modifier,
    # while the contradictory declaration fails closed (field omitted).
    # 1. Outcomes identical — the contradictory reading is as if wind were absent.
    assert _result_signature(baseline) == _result_signature(counterfactual)
    # 2. Provenance honestly reports the rejection.
    top = (counterfactual.get("ranked_crops") or [None])[0]
    prov = top.get("field_provenance") if isinstance(top, dict) else {}
    wind_field = prov.get("wind_speed_kmh", {})
    assert wind_field.get("applicability") == "invalid_or_stale"
    exposure = top.get("weather_exposure") if isinstance(top, dict) else None
    elig = exposure.get("subfield_eligibility") or {}
    assert elig.get("wind_speed_kmh", {}).get("eligible") is False


def test_api_contradictory_wind_declaration_cannot_change_outcomes():
    c = _api_client()
    payload_baseline = _baseline_payload(
        weather=_fresh_weather(wind_speed_kmh=15.0, wind_unit="km/h"))
    payload_counter = _baseline_payload(
        weather=_fresh_weather(wind_speed_kmh=15.0, wind_unit="m/s", wind_speed_unit="knots"))
    base = c.post("/api/v1/workflow/evaluate", json=payload_baseline)
    bad = c.post("/api/v1/workflow/evaluate", json=payload_counter)
    assert base.status_code == 200, base.text
    assert bad.status_code == 200, bad.text
    base_data = base.json()
    bad_data = bad.json()
    # Same overall status/score, recommendations, ranking, final indexes.
    assert bad_data.get("status") == base_data.get("status")
    assert (bad_data.get("weather_scored") is base_data.get("weather_scored")) is True
    base_recs = base_data.get("actual_crop_recommendations") or []
    bad_recs = bad_data.get("actual_crop_recommendations") or []
    assert [(r.get("crop_id"), r.get("score"), r.get("final_index"), r.get("status")) for r in base_recs] == \
           [(r.get("crop_id"), r.get("score"), r.get("final_index"), r.get("status")) for r in bad_recs]
    base_ranked = base_data.get("pre_planting", {}).get("results", {}).get("rule2", {}).get("ranked_crops") or []
    bad_ranked = bad_data.get("pre_planting", {}).get("results", {}).get("rule2", {}).get("ranked_crops") or []
    assert [r.get("crop_id") for r in bad_ranked] == [r.get("crop_id") for r in base_ranked]
    assert [r.get("final_index") for r in bad_ranked] == [r.get("final_index") for r in base_ranked]
    # Weather exposure derived flags: identical.
    base_exp = base_data.get("weather_exposure") if isinstance(base_data.get("weather_exposure"), dict) else {}
    bad_exp = bad_data.get("weather_exposure") if isinstance(bad_data.get("weather_exposure"), dict) else {}
    assert bad_exp.get("flags") == base_exp.get("flags")
    assert bad_exp.get("status") == base_exp.get("status")
