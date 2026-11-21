"""Rule 2 (comprehensive): profile-driven multi-crop suitability assessment.

This module is the authoritative crop Rule 2 for every profile-supported crop.
The team builtin rule2_crop_suitability.py remains frozen as the pinned trusted
artifact; this comprehensive engine serves all 18 catalog crops and integrates:
  - soil criteria: pH, EC (mS/cm), soil moisture (%VWC), soil temperature (°C)
  - greenhouse air observations when supplied and stage/period are explicitly
    selected: air temperature, RH, CO2, DLI (per stage/daypart when configured)
  - open-field external weather when supplied: crop-specific optimal/stress bands

Verified vs provisional weather evidence (P1-1):
  * A fresh, timestamp-checked, unit-verified, provenance-identifiable reading
    is scored and reported with weather_scored=true.
  * A raw legacy numeric payload (no timestamp/status) is evaluated ONLY as a
    provisional advisory evaluation, honestly labeled weather_provisional=true.
    It is EXCLUDED from the authoritative evaluated subset: it does not
    contribute to the final_index numerator, partial_score, completeness,
    coverage, status, ranking or recommendation eligibility. It remains visible
    in criteria as an explanation and is treated as missing/unverified for
    scoring.
  * Ambiguous-°C, stale, future-dated, invalid, missing and provider-failure
    weather is never scored; it is reported insufficient_data.

Kept honest:
  * missing/stale/quality-failed/method-incompatible readings are NEVER scored
  * unsupported crops/environments/media are excluded with a reason
  * all thresholds are research-backed estimates; nothing here is a planting
    clearance, an agronomic certification, a probability of success, or a
    seasonal forecast.
"""
from __future__ import annotations
import math
from typing import Any

from rules.greenhouse_observations import inspect_observation, OBSERVATION_UNITS

OPEN_FIELD_WEIGHTS = {
    "ph": 0.30, "ec": 0.22, "soil_moisture": 0.20, "soil_temperature": 0.08,
    "weather_temperature": 0.20,
}
GREENHOUSE_WEIGHTS = {
    "ph": 0.22, "ec": 0.20, "soil_moisture": 0.13, "soil_temperature": 0.05,
    "air_temperature": 0.22, "air_humidity": 0.05, "co2_ppm": 0.08, "dli_mol": 0.07,
}
SCORE_BY_STATUS = {"suitable_per_available": 1.0, "needs_adjustment": 0.5}

def _weather_piecewise_score(value, opt_lo, opt_hi, stress_min, stress_max):
    """Piecewise-linear score in [0,1] over the crop-specific declared
    optimal/stress bands (profile-driven, deterministic).

    1.0 inside [opt_lo, opt_hi]. Below opt_lo: linear from 1.0 at opt_lo down
    to 0.0 at stress_min (or 0.5 when stress_min is not declared). Above
    opt_hi: linear from 1.0 at opt_hi down to 0.0 at stress_max (or 0.5 when
    stress_max is not declared). Outside the stress anchor: 0.0.
    """
    if opt_lo is None or opt_hi is None:
        return None
    v = float(value)
    if not math.isfinite(v):
        return None
    if opt_lo <= v <= opt_hi:
        return 1.0
    if v < opt_lo:
        if stress_min is not None and v < stress_min:
            return 0.0
        if (stress_min is not None and opt_lo > stress_min):
            return round((v - stress_min) / (opt_lo - stress_min), 4)
        return 0.5
    if stress_max is not None and v > stress_max:
        return 0.0
    if (stress_max is not None and stress_max > opt_hi):
        return round((stress_max - v) / (stress_max - opt_hi), 4)
    return 0.5


def _band_criterion_score(status, value, metric):
    """Binary band-based score (transparent): suitable -> 1.0, needs_adjustment -> 0.5.

    Used for soil and greenhouse criteria whose profiles declare only a band
    (no stress anchors). Continuous interpolation is NOT invented.
    """
    if status == "suitable_per_available":
        return 1.0
    if status == "needs_adjustment":
        return 0.5
    return None


def _classify_field(field, *, presence, applicability, reason, provenance=None):
    """One classified field record. `applicability` is one of:
    scored | contextual_modifier | optional_missing | required_missing |
    invalid_or_stale | redundant_correlated | not_applicable | research_unsupported
    """
    return {
        "field": field,
        "presence": presence,
        "applicability": applicability,
        "reason": reason,
        "provenance": provenance,
    }

def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    out = float(value)
    return out if math.isfinite(out) else None


def _normalize_ec(value: float, source_unit: str | None, target: str | None) -> tuple[float | None, str | None]:
    if source_unit is None or target is None or source_unit == target:
        return value, None
    if target == "mS/cm" and source_unit in ("µS/cm", "uS/cm", "μS/cm"):
        return value * 0.001, None
    if target in ("µS/cm", "uS/cm", "μS/cm") and source_unit == "mS/cm":
        return value * 1000.0, None
    return None, f"unit_mismatch:{source_unit}->{target}"


def _normalize_moisture_unit(value: float, source_unit: str | None, target: str | None) -> tuple[float | None, str | None]:
    if source_unit is None or target is None or source_unit == target:
        return value, None
    t = str(target).lower(); s = str(source_unit).lower()
    if t == "%vwc" and s in ("m3/m3", "m³/m³", "cm3/cm3", "cm³/cm³", "fraction"):
        return value * 100.0, None
    if t == "%vwc" and s in ("%", "percent", "pct", "%vwc"):
        return value, None
    if t in ("%", "percent", "pct") and s in ("%vwc", "%", "percent", "pct"):
        return value, None
    if t == "fraction" and s == "%vwc":
        return value / 100.0, None
    return None, f"unit_mismatch:{source_unit}->{target}"


def _range_status(value: float, spec: dict) -> tuple[str, dict]:
    """Evaluate value against a profile spec (range / maximum_threshold / minimum_threshold / target)."""
    interpretation = spec.get("interpretation", "range")
    lo, hi = spec.get("min"), spec.get("max")
    if interpretation == "maximum_threshold":
        if not isinstance(hi, (int, float)):
            return "insufficient_data", {"reason": "profile_threshold_missing"}
        if value > float(hi):
            return "needs_adjustment", {"direction": "above", "value": value, "target": float(hi)}
        return "suitable_per_available", {"value": value, "target": float(hi)}
    if interpretation == "minimum_threshold":
        if not isinstance(lo, (int, float)):
            return "insufficient_data", {"reason": "profile_threshold_missing"}
        if value < float(lo):
            return "needs_adjustment", {"direction": "below", "value": value, "target": float(lo)}
        return "suitable_per_available", {"value": value, "target": float(lo)}
    if interpretation == "target":
        v = spec.get("value")
        if not isinstance(v, (int, float)):
            return "insufficient_data", {"reason": "profile_threshold_missing"}
        tolerance = spec.get("tolerance")
        if isinstance(tolerance, (int, float)) and abs(value - float(v)) <= float(tolerance):
            return "suitable_per_available", {"value": value, "target": float(v)}
        return "needs_adjustment", {"direction": "above" if value > float(v) else "below",
                                     "value": value, "target": float(v)}
    # default: range
    if hi is None and lo is None:
        return "insufficient_data", {"reason": "profile_threshold_missing"}
    if lo is not None and value < float(lo):
        return "needs_adjustment", {"direction": "below", "value": value,
                                     "target": [lo, hi] if hi is not None else lo}
    if hi is not None and value > float(hi):
        return "needs_adjustment", {"direction": "above", "value": value,
                                     "target": [lo, hi] if lo is not None else hi}
    return "suitable_per_available", {"value": value,
                                      "target": [lo, hi] if lo is not None and hi is not None else (lo if lo is not None else hi)}


def _soil_reading(reading: Any) -> tuple[float | None, str | None, str | None, str | None]:
    if reading is None:
        return None, None, None, "measurement_missing"
    if isinstance(reading, dict):
        quality = reading.get("quality", "ok")
        if quality not in (None, "ok", "good"):
            return None, reading.get("unit"), reading.get("method"), f"measurement_quality_{quality}"
        return _number(reading.get("value")), reading.get("unit"), reading.get("method"), None
    return _number(reading), None, None, None


def _criterion_soil(key, spec, reading, declared_method, medium):
    if not isinstance(spec, dict):
        return None
    unit = spec.get("unit")
    value, source_unit, reading_method, issue = _soil_reading(reading)
    if issue:
        result = {"status": "insufficient_data", "reason": "measurement_missing" if issue == "measurement_missing" else "measurement_invalid",
                  "profile_status": spec.get("status", "unspecified"), "unit": unit}
        if issue != "measurement_missing":
            result["detail"] = issue
        return result
    if value is None:
        return {"status": "insufficient_data", "reason": "measurement_missing",
                "profile_status": spec.get("status", "unspecified"), "unit": unit}
    if key == "ec":
        value, unit_error = _normalize_ec(value, source_unit, unit)
    elif key == "soil_moisture":
        value, unit_error = _normalize_moisture_unit(value, source_unit, unit)
    else:
        value, unit_error = value, None
    if unit_error:
        return {"status": "insufficient_data", "reason": "measurement_unit_mismatch",
                "detail": unit_error, "profile_status": spec.get("status", "unspecified")}
    method = reading_method or declared_method
    accepted = spec.get("methods")
    if isinstance(accepted, list) and accepted:
        if method is None:
            method_status = "unverified_method"
        elif method in accepted:
            method_status = "declared"
        else:
            return {"status": "insufficient_data", "reason": "measurement_method_not_applicable",
                    "accepted_methods": accepted, "provided_method": method,
                    "profile_status": spec.get("status", "unspecified")}
    else:
        method_status = None
    allowed_media = spec.get("media")
    if isinstance(allowed_media, list) and allowed_media and medium is not None and medium not in allowed_media:
        return {"status": "insufficient_data", "reason": "growing_medium_not_applicable",
                "accepted_media": allowed_media, "provided_medium": medium,
                "profile_status": spec.get("status", "unspecified")}
    status, detail = _range_status(value, spec)
    result = {"status": status, "unit": unit or source_unit,
              "profile_status": spec.get("status", "unspecified"),
              "interpretation": spec.get("interpretation", "range"),
              "reference_ids": spec.get("reference_ids", [])}
    if key == "ec" and spec.get("interpretation") == "maximum_threshold":
        result["threshold_semantics"] = "yield_loss_onset"
        if spec.get("review_note"):
            result["review_note"] = spec.get("review_note")
    if spec.get("review_status"):
        result["review_status"] = spec.get("review_status")
    result.update(detail)
    if method_status == "unverified_method":
        result["provisional_method"] = True
        result["limitations"] = ["Measurement method not declared; value is provisional, not a verified agronomic measurement."]
    if method_status == "declared":
        result["method"] = method
    return result


def _extract_weather_temperature(weather: dict | None) -> tuple[float | None, str | None]:
    if not isinstance(weather, dict):
        return None, None
    for key in ("air_temperature_c", "air_temperature", "temperature_2m",
                "temperature", "current_temperature", "current"):
        raw = weather.get(key)
        if isinstance(raw, dict):
            raw = raw.get("air_temperature_c", raw.get("temperature_2m", raw.get("value")))
        numeric = _number(raw)
        if numeric is not None:
            return numeric, key
    return None, None


def _weather_criterion(weather: dict | None, weather_spec: dict | None):
    """Evaluate a crop-specific weather-temperature band.

    A weather dict is only evaluated when it is usable for scoring:
    fresh, unit-verified, provenance-identifiable, finite and in-range.
    Timestamp freshness alone is NEVER sufficient (M1-A). Ambiguous-°C,
    stale, future-dated, invalid, missing and provider-failure weather is
    never scored. A legacy raw numeric payload is accepted only for
    explicitly-Celsius-named keys and is labeled provisional.
    """
    from services.weather_provider import weather_scoring_eligible

    if not isinstance(weather_spec, dict):
        return None
    temp_spec = weather_spec.get("temperature_c")
    if not isinstance(temp_spec, dict):
        return {"status": "insufficient_data", "reason": "profile_requirement_missing", "profile_status": "unspecified"}
    resolved = weather if isinstance(weather, dict) else None
    resolved_status = resolved.get("status") if isinstance(resolved, dict) else None
    if resolved_status is not None and resolved_status != "fresh":
        reason = {
            "provider_failure": "weather_provider_unavailable",
            "stale": "weather_timestamp_stale",
            "missing": "weather_temperature_missing",
            "invalid": "weather_temperature_invalid",
            "unverified": "weather_timestamp_unverified",
            "future_dated": "weather_timestamp_future",
            "location_conflict": "weather_location_conflict",
            "invalid_location": "weather_location_invalid",
            "missing_location": "weather_location_missing",
        }.get(resolved_status, "weather_not_usable")
        return {"status": "insufficient_data", "reason": reason,
                "weather_provenance": resolved.get("provenance"),
                "profile_status": "unspecified"}
    eligibility = weather_scoring_eligible(resolved)
    if not eligibility.get("eligible"):
        return {"status": "insufficient_data",
                "reason": eligibility.get("reason") or "weather_not_usable",
                "weather_provenance": resolved.get("provenance") if isinstance(resolved, dict) else None,
                "profile_status": "unspecified"}
    value, source_key = _extract_weather_temperature(resolved)
    if value is None:
        return {"status": "insufficient_data", "reason": "weather_temperature_missing", "profile_status": "unspecified"}
    if not -50 <= value <= 65:
        return {"status": "insufficient_data", "reason": "weather_temperature_invalid",
                "profile_status": "unspecified"}
    # Provisional is honest: a raw legacy payload (no timestamp/status) scores
    # as a provisional advisory evaluation only. It is NEVER represented as a
    # verified, current suitability measurement.
    eligibility_provisional = bool(eligibility.get("provisional"))
    optimal = temp_spec.get("optimal"); stress_min = temp_spec.get("stress_min"); stress_max = temp_spec.get("stress_max")
    opt_lo = float(optimal[0]) if isinstance(optimal, (list, tuple)) and len(optimal) == 2 else None
    opt_hi = float(optimal[1]) if isinstance(optimal, (list, tuple)) and len(optimal) == 2 else None
    limitations = ["Single-reading weather screen (advisory). It is not a forecast, not a seasonal suitability score, and never a planting clearance."]
    provisional = {"provisional": True} if eligibility_provisional else {}

    if opt_lo is not None and opt_hi is not None and opt_lo <= value <= opt_hi:
        return {"status": "suitable_per_available", "value": round(value, 2), "unit": "°C",
                "target": [opt_lo, opt_hi], "source_key": source_key, "advisory": True,
                "profile_status": "unspecified", "limitations": limitations, **provisional}
    if opt_lo is not None and (stress_min is None or value < opt_lo):
        return {"status": "needs_adjustment", "direction": "below", "value": round(value, 2), "unit": "°C",
                "target": [opt_lo, opt_hi] if opt_hi is not None else opt_lo, "source_key": source_key,
                "advisory": True, "profile_status": "unspecified", "limitations": limitations, **provisional}
    if opt_hi is not None and (stress_max is None or value > opt_hi):
        return {"status": "needs_adjustment", "direction": "above", "value": round(value, 2), "unit": "°C",
                "target": [opt_lo, opt_hi] if opt_lo is not None else opt_hi, "source_key": source_key,
                "advisory": True, "profile_status": "unspecified", "limitations": limitations, **provisional}
    return {"status": "needs_adjustment", "direction": "above" if (opt_hi is not None and value > opt_hi) else "below",
            "value": round(value, 2), "unit": "°C", **provisional,
            "target": [opt_lo, opt_hi] if opt_lo is not None else None,
            "source_key": source_key, "advisory": True, "profile_status": "unspecified", "limitations": limitations}


def _air_criterion(obs: dict, req_air: dict, metric: str, stage: str | None, period: str | None):
    if not isinstance(req_air, dict) or not req_air:
        return None
    known_stages = set(req_air)
    known_periods = {pp for periods in req_air.values() if isinstance(periods, dict) for pp in periods}
    if stage is None:
        return {"status": "insufficient_data", "reason": "stage_period_requirement_missing",
                "profile_status": "unspecified"}
    if stage not in known_stages:
        return {"status": "insufficient_data", "reason": "unknown_stage", "profile_status": "unspecified"}
    if period is None:
        return {"status": "insufficient_data", "reason": "stage_period_requirement_missing",
                "profile_status": "unspecified"}
    if period not in known_periods:
        return {"status": "insufficient_data", "reason": "unknown_period", "profile_status": "unspecified"}
    stage_map = req_air.get(stage, {})
    if not isinstance(stage_map, dict):
        return {"status": "insufficient_data", "reason": "profile_requirement_missing", "profile_status": "unspecified"}
    period_map = stage_map.get(period, {})
    if not isinstance(period_map, dict):
        return {"status": "insufficient_data", "reason": "profile_requirement_missing", "profile_status": "unspecified"}
    profile_key = "t" if metric == "air_temperature" else "rh"
    bounds = period_map.get(profile_key)
    if not isinstance(bounds, (list, tuple)) or len(bounds) != 2:
        return {"status": "insufficient_data", "reason": "profile_requirement_missing", "profile_status": "unspecified"}
    numeric, issue = inspect_observation(metric, obs.get(metric))
    if issue and issue != "measurement_missing":
        return {"status": "insufficient_data", "reason": issue, "profile_status": "unspecified"}
    if numeric is None:
        return {"status": "insufficient_data", "reason": "measurement_missing", "profile_status": "unspecified"}
    lo, hi = float(bounds[0]), float(bounds[1])
    unit = OBSERVATION_UNITS[metric]
    if numeric < lo:
        return {"status": "needs_adjustment", "direction": "below", "value": round(numeric, 3),
                "unit": unit, "target": [lo, hi], "stage": stage, "daypart": period, "profile_status": "unspecified"}
    if numeric > hi:
        return {"status": "needs_adjustment", "direction": "above", "value": round(numeric, 3),
                "unit": unit, "target": [lo, hi], "stage": stage, "daypart": period, "profile_status": "unspecified"}
    return {"status": "suitable_per_available", "value": round(numeric, 3),
            "unit": unit, "target": [lo, hi], "stage": stage, "daypart": period, "profile_status": "unspecified"}


def _scalar_obs_criterion(obs: dict, spec: dict | None, metric: str):
    if not isinstance(spec, dict):
        return None
    lo = spec.get("min"); hi = spec.get("max")
    if not isinstance(lo, (int, float)) or not isinstance(hi, (int, float)):
        return {"status": "insufficient_data", "reason": "profile_requirement_missing", "profile_status": "unspecified"}
    numeric, issue = inspect_observation(metric, obs.get(metric))
    if issue and issue != "measurement_missing":
        return {"status": "insufficient_data", "reason": issue, "profile_status": "unspecified"}
    if numeric is None:
        return {"status": "insufficient_data", "reason": "measurement_missing", "profile_status": "unspecified"}
    lo, hi = float(lo), float(hi)
    unit = OBSERVATION_UNITS[metric]
    if numeric < lo:
        return {"status": "needs_adjustment", "direction": "below", "value": round(numeric, 3),
                "unit": unit, "target": [lo, hi], "profile_status": "unspecified"}
    if numeric > hi:
        return {"status": "needs_adjustment", "direction": "above", "value": round(numeric, 3),
                "unit": unit, "target": [lo, hi], "profile_status": "unspecified"}
    return {"status": "suitable_per_available", "value": round(numeric, 3),
            "unit": unit, "target": [lo, hi], "profile_status": "unspecified"}


def assess_crop(crop_id: str, crop: dict, *, environment: str, soil_result: dict,
                measurement_methods: dict | None = None,
                environmental_observations: dict | None = None,
                weather: dict | None = None,
                stage: str | None = None,
                period: str | None = None,
                context: dict | None = None) -> dict:
    methods = measurement_methods or {}
    envs = crop.get("environments", {}) if isinstance(crop.get("environments"), dict) else {}
    env = envs.get(environment) if isinstance(envs, dict) else None
    meta = crop.get("metadata", {}) if isinstance(crop.get("metadata"), dict) else {}
    base = {"crop_id": crop_id,
            "display_name": meta.get("display_name", crop_id),
            "scientific_name": meta.get("scientific_name"),
            "category": meta.get("category"),
            "lifecycle": meta.get("lifecycle"),
            "planting_season": meta.get("planting_season"),
            "environment": environment,
            "profile_data_status": meta.get("data_status", "unspecified")}
    if meta.get("enabled", True) is not True:
        return {**base, "status": "disabled", "eligible": False, "score": None,
                "partial_score": None, "final_index": None, "coverage_pct": 0.0,
                "coverage": {"applicable": 0, "evaluated": 0, "missing": [], "excluded": []},
                "criteria": {}, "limitations": [meta.get("data_status", "unverified")],
                "key_reasons": [], "rank": None, "excluded_reason": "crop_disabled"}
    if environment not in crop.get("supported_environments", []) or not isinstance(env, dict):
        return {**base, "status": "unsupported_environment", "eligible": False,
                "score": None, "partial_score": None, "final_index": None,
                "coverage_pct": 0.0, "coverage": {"applicable": 0, "evaluated": 0, "missing": [], "excluded": []},
                "criteria": {}, "limitations": [], "key_reasons": [], "rank": None,
                "excluded_reason": "unsupported_environment"}
    medium = soil_result.get("soil_context", {}).get("growing_medium") if isinstance(soil_result, dict) else None
    allowed_media = env.get("allowed_media", [])
    if medium is not None and allowed_media and medium not in allowed_media:
        return {**base, "status": "unsupported_growing_medium", "eligible": False,
                "score": None, "partial_score": None, "final_index": None,
                "coverage_pct": 0.0, "coverage": {"applicable": 0, "evaluated": 0, "missing": [], "excluded": []},
                "criteria": {}, "limitations": [], "key_reasons": [], "rank": None,
                "provided_medium": medium, "accepted_media": allowed_media,
                "excluded_reason": "growing_medium_not_applicable"}

    soil_readings = soil_result.get("readings", {}) if isinstance(soil_result, dict) else {}
    invalid_readings = soil_result.get("invalid", {}) if isinstance(soil_result, dict) else {}
    specs = env.get("measurements", {}) if isinstance(env, dict) else {}
    criteria: dict[str, dict] = {}

    # --- soil criteria ---
    for key in ("ph", "ec", "soil_moisture", "soil_temperature"):
        spec = specs.get(key) if isinstance(specs, dict) else None
        if not isinstance(spec, dict):
            continue
        declared = methods.get(key)
        invalid_reason = invalid_readings.get(key) if isinstance(invalid_readings, dict) else None
        if isinstance(invalid_reason, (str, int)) and str(invalid_reason).strip():
            criteria[key] = {"status": "insufficient_data", "reason": "measurement_invalid",
                             "detail": str(invalid_reason),
                             "profile_status": spec.get("status", "unspecified"),
                             "unit": spec.get("unit")}
            continue
        reading = soil_readings.get(key)
        result = _criterion_soil(key, spec, reading, declared, medium)
        if result is not None:
            criteria[key] = result

    # --- greenhouse air criteria (observations required) ---
    if environment == "greenhouse":
        req = env.get("environmental_requirements", {}) if isinstance(env, dict) else {}
        if isinstance(req, dict) and req:
            req_air = req.get("air", {}) if isinstance(req.get("air"), dict) else {}
            spec_co2 = req.get("co2_ppm") if isinstance(req.get("co2_ppm"), dict) else None
            spec_dli = req.get("dli_mol") if isinstance(req.get("dli_mol"), dict) else None
            observations = environmental_observations if isinstance(environmental_observations, dict) else None
            stage_eff = stage or (observations or {}).get("stage") if observations else stage
            period_eff = period or (observations or {}).get("period") if observations else period
            if observations is not None:
                if isinstance(req_air, dict) and req_air:
                    at = _air_criterion(observations, req_air, "air_temperature", stage_eff, period_eff)
                    ah = _air_criterion(observations, req_air, "air_humidity", stage_eff, period_eff)
                    if at is not None:
                        criteria["air_temperature"] = at
                    if ah is not None:
                        criteria["air_humidity"] = ah
                if spec_co2 is not None:
                    criteria["co2_ppm"] = _scalar_obs_criterion(observations, spec_co2, "co2_ppm")
                if spec_dli is not None:
                    criteria["dli_mol"] = _scalar_obs_criterion(observations, spec_dli, "dli_mol")
            else:
                # Explicit missing representation: every air, CO2 and DLI criterion
                # declared by the profile must appear in the criteria set as
                # insufficient_data with a reason. They are never silently omitted
                # from scoring, and the assessment can never claim a complete score.
                if isinstance(req_air, dict) and req_air:
                    for metric in ("air_temperature", "air_humidity"):
                        criteria[metric] = {
                            "status": "insufficient_data",
                            "reason": "environmental_observations_missing",
                            "profile_status": "unspecified",
                            "missing_observations": True,
                        }
                if spec_co2 is not None:
                    criteria["co2_ppm"] = {
                        "status": "insufficient_data",
                        "reason": "environmental_observations_missing",
                        "profile_status": "unspecified",
                        "missing_observations": True,
                    }
                if spec_dli is not None:
                    criteria["dli_mol"] = {
                        "status": "insufficient_data",
                        "reason": "environmental_observations_missing",
                        "profile_status": "unspecified",
                        "missing_observations": True,
                    }

    # --- open-field weather criterion ---
    weather_criterion = None
    if environment == "open_field":
        weather_spec = env.get("weather") if isinstance(env, dict) else None
        weather_criterion = _weather_criterion(weather, weather_spec)
        if weather_criterion is not None:
            criteria["weather_temperature"] = weather_criterion

    # --- transparent continuous scores (profile-driven; never fabricated) ---
    _weather_anchors = None
    if environment == "open_field":
        _weather_spec = env.get("weather") if isinstance(env, dict) else None
        _temp_spec = _weather_spec.get("temperature_c") if isinstance(_weather_spec, dict) else None
        if isinstance(_temp_spec, dict):
            _opt = _temp_spec.get("optimal")
            _opt_lo = float(_opt[0]) if isinstance(_opt, (list, tuple)) and len(_opt) == 2 else None
            _opt_hi = float(_opt[1]) if isinstance(_opt, (list, tuple)) and len(_opt) == 2 else None
            _stress_min = _temp_spec.get("stress_min")
            _stress_max = _temp_spec.get("stress_max")
            if _opt_lo is not None and _opt_hi is not None:
                _weather_anchors = (_opt_lo, _opt_hi,
                                    float(_stress_min) if isinstance(_stress_min, (int, float)) else None,
                                    float(_stress_max) if isinstance(_stress_max, (int, float)) else None)
    for _k, _v in list(criteria.items()):
        if not isinstance(_v, dict):
            continue
        if _v.get("status") == "insufficient_data":
            _v["criterion_score"] = None
            continue
        if _k == "weather_temperature" and _v.get("provisional"):
            # Legacy raw payload: advisory only, never a verified score.
            _v["criterion_score"] = None
            _v["score_basis"] = "advisory_excluded_from_authoritative_score"
            continue
        if _k == "weather_temperature" and _weather_anchors is not None:
            _v["criterion_score"] = _weather_piecewise_score(
                float(_v["value"]) if isinstance(_v.get("value"), (int, float)) and not isinstance(_v.get("value"), bool) else float("nan"),
                *_weather_anchors)
            _v["score_basis"] = "piecewise_linear_declared_band"
            _v["score_anchors"] = {"opt_lo": _weather_anchors[0], "opt_hi": _weather_anchors[1],
                                   "stress_min": _weather_anchors[2], "stress_max": _weather_anchors[3]}
        else:
            _v["criterion_score"] = _band_criterion_score(_v.get("status"), _v.get("value"), _k)
            _v["score_basis"] = "binary_band_map"

    # --- scoring ---
    weights = OPEN_FIELD_WEIGHTS if environment == "open_field" else GREENHOUSE_WEIGHTS
    applicable = dict(criteria)
    # Provisional weather (raw legacy payload) is explanation-only. It is
    # excluded from the authoritative evaluated subset so it cannot move the
    # final index, coverage, completeness or ranking. It is treated as
    # unverified/missing for primary-score completeness and coverage, and is
    # never silently treated as suitable.
    weather_criterion_provisional = bool(isinstance(weather_criterion, dict) and weather_criterion.get("provisional"))
    evaluated = {
        k: v for k, v in applicable.items()
        if v.get("status") in SCORE_BY_STATUS
        and not (k == "weather_temperature" and weather_criterion_provisional)
    }
    missing = [k for k in applicable if k not in evaluated]

    total_weight = sum(weights.get(k, 0.0) for k in applicable)
    weighted_evaluated = sum(weights.get(k, 0.0) * (v.get("criterion_score") if v.get("criterion_score") is not None else SCORE_BY_STATUS.get(v.get("status"), 0.0)) for k, v in evaluated.items())
    final_index = round(100 * weighted_evaluated / total_weight, 1) if total_weight else None
    good = sum(1 for v in evaluated.values() if v.get("status") == "suitable_per_available")
    partial_score = round(100 * good / len(evaluated), 1) if evaluated else None
    missing_count = len(missing)
    score_complete = None
    if evaluated and missing_count == 0 and total_weight:
        score_complete = final_index
    coverage = round(100.0 * len(evaluated) / len(applicable), 1) if applicable else 0.0
    has_adjustment = any(v.get("status") == "needs_adjustment" for v in evaluated.values())
    if not evaluated:
        status = "insufficient_data"
    elif missing_count:
        status = "partial_assessment"
    elif has_adjustment:
        status = "needs_adjustment"
    else:
        status = "suitable_per_available"

    key_reasons: list[str] = []
    for k, v in evaluated.items():
        if v.get("status") == "needs_adjustment":
            key_reasons.append(
                f"{k} outside target: {v.get('direction', 'unspecified')} ({v.get('value')} {v.get('unit')}, target {v.get('target')})")
    if not evaluated:
        key_reasons.append("No usable criteria: all applicable criteria are missing or incompatible.")
    elif missing_count:
        key_reasons.append(f"{len(evaluated)}/{len(applicable)} applicable criteria evaluated; {missing_count} criterion/criteria missing.")
    elif has_adjustment:
        key_reasons.append("Criteria outside target range; adjust before planting.")
    else:
        key_reasons.append("All applicable criteria are within target ranges (advisory, not a planting permit).")

    limitations = [
        "Criteria are research-backed advisory estimates; they are not an agronomic guarantee or planting permit.",
    ]
    if meta.get("data_status"):
        limitations.append(f"profile data status: {meta.get('data_status')}")
    if any(v.get("provisional_method") for v in evaluated.values()):
        limitations.append("One or more measurements used undeclared methods; treat the crop score as provisional.")
    if environment == "open_field" and weather_criterion is not None:
        limitations.append("Weather snapshot is advisory; it is not a forecast or a seasonal suitability assessment.")
    if weather_criterion_provisional:
        limitations.append(
            "Weather evidence is provisional and unverified (no timestamp/provenance); "
            "it is NOT a verified current suitability measurement and is NOT counted in "
            "weather_scored."
        )
    if environment == "greenhouse":
        limitations.append("External weather is advisory for greenhouse crops; internal sensor readings remain authoritative.")

    weather_provenance = (weather or {}).get("provenance") if isinstance(weather, dict) else None

    # --- season / region active (contextual) factors ---
    season_region = _season_region_block(meta, context)
    for advisory in season_region.get("advisories", []):
        key_reasons.append(advisory)

    # --- transparent field-level provenance and classifications ---
    field_provenance = _classify_fields(
        environment=environment, soil_result=soil_result, criteria=criteria,
        weather=weather, weather_criterion=weather_criterion,
        profile=specs, meta=meta, season_region=season_region,
        environmental_observations=environmental_observations,
        stage=stage, period=period, context=context)

    return {**base,
            "weather_provenance": weather_provenance,
            "season_region": season_region,
            "field_provenance": field_provenance,
            "field_provenance_summary": _field_provenance_summary(field_provenance) if field_provenance else None,
            "status": status,
            "eligible": True,
            "score": score_complete,
            "partial_score": partial_score,
            "final_index": final_index,
            "score_basis": "coverage-adjusted weighted mean" if final_index is not None else "no_usable_criteria",
            "coverage_pct": coverage,
            "coverage": {"applicable": len(applicable), "evaluated": len(evaluated), "missing": missing, "excluded": []},
            "criteria": criteria,
            "weather_scored": environment == "open_field" and weather_criterion is not None and not weather_criterion_provisional and weather_criterion.get("status") in SCORE_BY_STATUS,
            "weather_provisional": bool(weather_criterion_provisional) if environment == "open_field" else False,
            "limitations": limitations,
            "key_reasons": key_reasons,
            "reason": key_reasons[0] if key_reasons else None,
            "rank": None,
            "rank_basis": "coverage-adjusted weighted mean over applicable criteria (0..100); not a probability of success"}


def evaluate_crops(profile_data: dict, *, environment: str, soil_result: dict,
                   target_crop: str | None = None, measurement_methods: dict | None = None,
                   environmental_observations: dict | None = None,
                   weather: dict | None = None,
                   stage: str | None = None,
                   period: str | None = None,
                   context: dict | None = None) -> dict:
    crops = profile_data.get("crops", {})
    if not isinstance(crops, dict):
        raise ValueError("profiles.crops must be an object")
    if target_crop and target_crop not in crops:
        raise ValueError(f"Unknown target crop '{target_crop}'")
    candidates = [target_crop] if target_crop else list(crops)
    assessments = []
    excluded = []
    for cid in candidates:
        crop = crops.get(cid)
        if not isinstance(crop, dict):
            continue
        result = assess_crop(
            cid, crop, environment=environment, soil_result=soil_result,
            measurement_methods=measurement_methods,
            environmental_observations=environmental_observations if environment == "greenhouse" else None,
            weather=weather if environment == "open_field" else None,
            stage=stage, period=period, context=context)
        if result.get("eligible"):
            assessments.append(result)
        else:
            excluded.append(result)

    def _sort_key(item):
        index = item.get("final_index")
        if index is None:
            index = -1.0
        coverage = item.get("coverage_pct") or 0.0
        has_score = item.get("score") is not None
        return (not has_score, -index, -coverage, item["crop_id"])

    assessments.sort(key=_sort_key)
    for rank, item in enumerate(assessments, 1):
        item["rank"] = rank

    has_complete = any(a.get("score") is not None for a in assessments)
    has_partial = any(a.get("partial_score") is not None for a in assessments)
    overall_status = "evaluated" if has_complete else ("partial_assessment" if has_partial else "insufficient_data")
    recommended = [a for a in assessments if a.get("score") is not None and a["status"] in ("suitable_per_available", "needs_adjustment")]
    actual_recommendations = [
        {"crop_id": a["crop_id"], "display_name": a["display_name"], "category": a.get("category"),
         "lifecycle": a.get("lifecycle"), "rank": a["rank"], "score": a["score"],
         "final_index": a["final_index"], "coverage_pct": a["coverage_pct"],
         "status": a["status"], "key_reasons": a.get("key_reasons") or [],
         "limitations": a.get("limitations") or []}
        for a in recommended[:5]]
    if not actual_recommendations:
        # For target_crop assessments, recommend the selected crop as partial
        # rather than fabricating a complete recommendation.
        recommended = [a for a in assessments if a.get("partial_score") is not None][:1]
        actual_recommendations = [
            {"crop_id": a["crop_id"], "display_name": a["display_name"], "category": a.get("category"),
             "lifecycle": a.get("lifecycle"), "rank": a["rank"], "score": a.get("score"),
             "final_index": a.get("final_index"), "coverage_pct": a.get("coverage_pct"),
             "status": a.get("status"), "key_reasons": a.get("key_reasons") or [],
             "limitations": (a.get("limitations") or []) + ["Incomplete assessment; not a planting permit."]}
            for a in recommended]

    mode = "target_crop_assessment" if target_crop else "crop_discovery"
    weather_scored = environment == "open_field" and weather is not None and any(
        a.get("weather_scored") for a in assessments)
    weather_provisional = environment == "open_field" and weather is not None and any(
        a.get("weather_provisional") for a in assessments)
    weather_provenance = (weather or {}).get("provenance") if isinstance(weather, dict) else None
    return {"rule": "rule2_crop_suitability", "mode": mode, "environment": environment,
            "target_crop": target_crop, "status": overall_status,
            "ranked_crops": assessments, "excluded": excluded,
            "actual_crop_recommendations": actual_recommendations,
            "weather_scored": weather_scored,
            "weather_provisional": weather_provisional,
            "weather_provenance": weather_provenance,
            "scoring_policy": {
                "basis": "coverage-adjusted weighted mean over applicable criteria (0..100); not a probability of success",
                "weights": (OPEN_FIELD_WEIGHTS if environment == "open_field" else GREENHOUSE_WEIGHTS),
                "status_to_score": SCORE_BY_STATUS,
                "score_semantics": {
                    "score": "coverage-adjusted complete-score only when no applicable criterion is missing",
                    "final_index": "coverage-adjusted weighted mean over evaluated criteria (0..100); advisory",
                    "partial_score": "mean across evaluated criteria only; not a complete score"},
                "excluded_reason_policy": "missing/stale/quality-failed/incompatible-method criteria are excluded from scoring but never silently treated as suitable; provisional (raw legacy, timestamp-less) weather is excluded from the authoritative score entirely",
                "advisory_only": True,
            },
            "decision_policy": "Only configured criteria are compared. A null complete score with partial_score indicates incomplete coverage; provisional profiles are not authoritative agronomic advice.",
            "limitations": [
                "Advisory decision support; not a planting permit or agronomic certification.",
                "Thresholds are research-backed estimates pending local validation.",
            ]}


def _season_region_block(meta: dict, context: dict | None) -> dict:
    """Season and region are ACTIVE contextual factors (advisory, never scored).

    Uses ONLY declared profile metadata (preferred_months / supported_regions)
    and the caller's declared context (month / farm_region). It NEVER infers
    suitability from current-day weather or from 24-hour forecasts.
    Returns: {"season": {...}, "region": {...}, "advisories": [...]}
    """
    meta = meta if isinstance(meta, dict) else {}
    context = context if isinstance(context, dict) else {}
    preferred = sorted({int(m) for m in (meta.get("preferred_months") or []) if isinstance(m, int) and 1 <= m <= 12})
    regions = meta.get("supported_regions") if isinstance(meta.get("supported_regions"), list) else []
    month = context.get("month")
    farm_region = context.get("farm_region") if isinstance(context.get("farm_region"), str) else None
    farm_region = (farm_region or "").strip().lower() or None
    season = {"status": "unknown", "preferred_months": preferred, "month": month}
    season["status"] = "in_preferred_season" if (isinstance(month, int) and month in preferred) else (
        "out_of_preferred_season" if (isinstance(month, int) and preferred) else "not_declared")
    region = {"status": "unknown", "supported_regions": regions, "farm_region": farm_region}
    region["status"] = "region_supported" if (farm_region and regions and farm_region in regions) else (
        "region_unsupported" if (farm_region and regions) else "not_declared")
    advisories = []
    if season["status"] == "out_of_preferred_season":
        advisories.append(
            f"Season advisory: current month {month} is outside the declared preferred months for this crop "
            f"({preferred}); treat suitability as advisory, not a planting clearance.")
    if region["status"] == "region_unsupported":
        advisories.append(
            f"Region advisory: farm region {farm_region!r} is not in the crop's declared supported regions "
            f"({regions}); treat as advisory.")
    return {"season": season, "region": region, "advisories": advisories,
            "season_month": month, "farm_region": farm_region}


def _classify_fields(*, environment, soil_result, criteria, weather, weather_criterion,
                     profile, meta, season_region, environmental_observations, stage, period, context):
    """Field-level provenance and classification for the pre-planting decision.

    Every received field is tagged with ONE applicability status:
    scored | contextual_modifier | optional_missing | required_missing |
    invalid_or_stale | redundant_correlated | not_applicable | research_unsupported.
    """
    reads = soil_result.get("readings", {}) if isinstance(soil_result, dict) else {}
    invalid = soil_result.get("invalid", {}) if isinstance(soil_result, dict) else {}
    completeness = soil_result.get("completeness") if isinstance(soil_result, dict) else None
    prov = {}

    def soil_field_classification(name, spec_label):
        reading = reads.get(name)
        invalid_reason = invalid.get(name) if isinstance(invalid, dict) else None
        if isinstance(invalid_reason, (str, int)) and str(invalid_reason).strip():
            return _classify_field(name, presence="invalid", applicability="invalid_or_stale",
                                   reason=str(invalid_reason), provenance=None)
        if not isinstance(reading, dict):
            return _classify_field(name, presence="absent", applicability="required_missing",
                                   reason="Required measured field is missing from Rule1 input.", provenance=None)
        provisional = bool(reading.get("quality") == "stale")
        applicability = "scored"
        reason = "Scored against crop-specific profile band."
        if provisional:
            return _classify_field(name, presence="stale", applicability="invalid_or_stale",
                                   reason="Stale soil reading (quality=stale); never scored.",
                                   provenance={"value": reading.get("value"), "unit": reading.get("unit")})
        return _classify_field(name, presence="present", applicability=applicability, reason=reason,
                               provenance={"value": reading.get("value"), "unit": reading.get("unit")})

    prov["ph"] = soil_field_classification("ph", "ph")
    prov["ec"] = soil_field_classification("ec", "ec")
    prov["soil_moisture"] = soil_field_classification("soil_moisture", "soil_moisture")
    prov["soil_temperature"] = soil_field_classification("soil_temperature", "soil_temperature")

    # TDS/Salinity: optional, method-aware, deduplicated against EC.
    ec_present = isinstance(reads.get("ec"), dict)
    ec_scored = isinstance(criteria.get("ec"), dict) and criteria["ec"].get("status") in SCORE_BY_STATUS
    salinity = reads.get("salinity")
    tds = reads.get("tds")
    if ec_present and (isinstance(salinity, dict) or isinstance(tds, dict)):
        for aux_field, reading in (("salinity", salinity), ("tds", tds)):
            prov[aux_field] = _classify_field(
                aux_field, presence="present", applicability="redundant_correlated",
                reason="EC already encodes the salinity signal; raw salinity/tds readings are NOT scored (never double-counted).",
                provenance={"value": reading.get("value"), "unit": reading.get("unit")})
    elif ec_present and not (isinstance(salinity, dict) or isinstance(tds, dict)):
        prov["salinity"] = _classify_field("salinity", presence="absent", applicability="optional_missing",
                                           reason="Optional field absent; EC is already an EC-based salinity proxy. Never blocks scoring.")
        prov["tds"] = _classify_field("tds", presence="absent", applicability="optional_missing",
                                      reason="Optional field absent; EC is already an EC-based salinity proxy. Never blocks scoring.")
    elif isinstance(salinity, dict) or isinstance(tds, dict):
        # EC absent, auxiliary read present: no calibrated profile maps raw units to ECe.
        if isinstance(salinity, dict):
            prov["salinity"] = _classify_field("salinity", presence="present", applicability="research_unsupported",
                                               reason="Raw salinity register has no calibrated profile mapping for this environment; never scored.",
                                               provenance={"value": salinity.get("value"), "unit": salinity.get("unit")})
        else:
            prov["salinity"] = _classify_field("salinity", presence="absent", applicability="optional_missing",
                                               reason="Optional field absent.")
        if isinstance(tds, dict):
            prov["tds"] = _classify_field("tds", presence="present", applicability="research_unsupported",
                                          reason="Raw TDS register has no calibrated profile mapping for this environment; never scored. Do not convert TDS→EC without a verified factor.",
                                          provenance={"value": tds.get("value"), "unit": tds.get("unit")})
        else:
            prov["tds"] = _classify_field("tds", presence="absent", applicability="optional_missing",
                                          reason="Optional field absent.")
    else:
        prov["salinity"] = _classify_field("salinity", presence="absent", applicability="optional_missing",
                                           reason="Optional field absent; never blocks scoring.")
        prov["tds"] = _classify_field("tds", presence="absent", applicability="optional_missing",
                                      reason="Optional field absent; never blocks scoring.")

    for nutrient in ("nitrogen", "phosphorus", "potassium"):
        reading = reads.get(nutrient)
        if isinstance(reading, dict):
            prov[nutrient] = _classify_field(nutrient, presence="present", applicability="not_applicable",
                                             reason="NPK not used for suitability scoring; only Rule 1 report context. Never scored.",
                                             provenance={"value": reading.get("value"), "unit": reading.get("unit"), "method": reading.get("method"), "confidence": reading.get("confidence")})
        else:
            prov[nutrient] = _classify_field(nutrient, presence="absent", applicability="not_applicable",
                                             reason="NPK is not used for suitability scoring; no profile binding.")

    # Weather
    if environment == "open_field":
        if isinstance(weather, dict):
            status = weather.get("status")
            criterion_status = weather_criterion.get("status") if isinstance(weather_criterion, dict) else None
            is_provisional = bool(isinstance(weather_criterion, dict) and weather_criterion.get("provisional"))
            if status == "provider_failure" or status in ("stale", "unverified", "future_dated", "invalid", "missing", "invalid_location", "missing_location", "location_conflict"):
                prov["weather"] = _classify_field("weather", presence="present", applicability="invalid_or_stale",
                                                  reason=f"Weather not usable for scoring (status={status}).", provenance=None)
            elif is_provisional:
                prov["weather"] = _classify_field("weather", presence="present", applicability="contextual_modifier",
                                                  reason="Legacy raw payload (no timestamp/status) evaluated as PROVISIONAL advisory only; excluded from authoritative score.",
                                                  provenance=None)
            elif status == "fresh" and criterion_status in SCORE_BY_STATUS:
                prov["weather"] = _classify_field("weather", presence="present", applicability="scored",
                                                  reason="Fresh, unit-verified, provenance-identifiable reading.",
                                                  provenance=weather.get("provenance"))
            else:
                prov["weather"] = _classify_field("weather", presence="present", applicability="invalid_or_stale",
                                                  reason="Weather not usable for scoring; excluded from authoritative score." if criterion_status is None else f"Weather criterion not suitable (status={criterion_status}).",
                                                  provenance=None)
        else:
            prov["weather"] = _classify_field("weather", presence="absent", applicability="required_missing",
                                              reason="Open-field weather not supplied; weather criterion is unscored.", provenance=None)
    else:
        prov["weather"] = _classify_field("weather", presence="absent", applicability="not_applicable",
                                          reason="Greenhouse crops use internal readings; external weather is advisory/not internal.",
                                          provenance=None)

    # Greenhouse observations
    if environment == "greenhouse":
        observations = environmental_observations if isinstance(environmental_observations, dict) else None
        for metric in ("air_temperature", "air_humidity", "co2_ppm", "dli_mol"):
            reading = None
            if observations is not None:
                raw_obs = observations.get(metric)
                if isinstance(raw_obs, dict): reading = raw_obs
                elif isinstance(raw_obs, (int, float)) and not isinstance(raw_obs, bool):
                    reading = {"value": raw_obs, "unit": None}
            if observations is None:
                prov[metric] = _classify_field(metric, presence="absent", applicability="required_missing",
                                              reason="Greenhouse observations missing; all profile air/CO2/DLI criteria are unscored.", provenance=None)
            elif reading is None:
                prov[metric] = _classify_field(metric, presence="absent", applicability="required_missing",
                                              reason="Observation field absent; never scored.", provenance=None)
            else:
                crit = criteria.get(metric)
                status = crit.get("status") if isinstance(crit, dict) else None
                reason = "Scored against profile band."
                applicability = "scored"
                presence = "present"
                if status == "insufficient_data":
                    reason = "Criterion unscored: " + str(crit.get("reason", "unknown"))
                    applicability = "required_missing" if str(crit.get("reason", "")).startswith("measurement_missing") else "research_unsupported"
                    presence = "present"
                prov[metric] = _classify_field(metric, presence=presence, applicability=applicability, reason=reason,
                                               provenance={"value": reading.get("value"), "unit": reading.get("unit")})
        stage_eff = stage
        period_eff = period
        prov["stage"] = _classify_field("stage", presence="present" if stage_eff else "absent",
                                       applicability="contextual_modifier",
                                       reason="Selected growth stage (required for day/night air criteria)." if stage_eff else "Stage not selected; air temperature/RH criteria are unscored.",
                                       provenance={"stage": stage_eff})
        prov["period"] = _classify_field("period", presence="present" if period_eff else "absent",
                                        applicability="contextual_modifier",
                                        reason="Selected daypart (required for stage band selection)." if period_eff else "Period not selected; air temperature/RH criteria are unscored.",
                                        provenance={"period": period_eff})
    else:
        for metric in ("air_temperature", "air_humidity", "co2_ppm", "dli_mol"):
            prov[metric] = _classify_field(metric, presence="absent", applicability="not_applicable",
                                          reason="Open-field assessment; greenhouse observations not applicable.", provenance=None)
        prov["stage"] = _classify_field("stage", presence="absent", applicability="not_applicable",
                                        reason="Season stage not applicable to open-field scoring.", provenance=None)
        prov["period"] = _classify_field("period", presence="absent", applicability="not_applicable",
                                         reason="Period not applicable.", provenance=None)

    # Season / region (contextual, advisory)
    season = season_region.get("season", {})
    region = season_region.get("region", {})
    month = season.get("month")
    prov["season"] = _classify_field("season",
                                    presence="present" if month else "absent",
                                    applicability="contextual_modifier" if month else "not_applicable",
                                    reason=("In preferred season (advisory)." if season.get("status") == "in_preferred_season"
                                            else ("Out of preferred season (advisory; never a planting clearance)." if season.get("status") == "out_of_preferred_season"
                                                   else "Season month not declared; checked against declared crop months only.")),
                                    provenance={"month": month, "preferred_months": season.get("preferred_months")})
    prov["region"] = _classify_field("region",
                                    presence="present" if region.get("farm_region") else "absent",
                                    applicability="contextual_modifier" if region.get("farm_region") else "not_applicable",
                                    reason=("Farm region supported by crop (advisory)." if region.get("status") == "region_supported"
                                            else ("Farm region NOT in crop supported regions (advisory)." if region.get("status") == "region_unsupported"
                                                   else "Farm region not declared; region checked against declared supported regions only.")),
                                    provenance={"farm_region": region.get("farm_region"), "supported_regions": region.get("supported_regions")})
    prov["growing_medium"] = _classify_field(
        "growing_medium", presence="present" if (soil_result or {}).get("soil_context", {}).get("growing_medium") else "absent",
        applicability="contextual_modifier",
        reason="Medium checked against crop allowed_media at eligibility time; not a score input.",
        provenance={"growing_medium": (soil_result or {}).get("soil_context", {}).get("growing_medium")})
    prov["soil_type"] = _classify_field(
        "soil_type", presence="present" if (soil_result or {}).get("soil_context", {}).get("soil_type") else "absent",
        applicability="not_applicable",
        reason="Soil texture is descriptive context; no calibrated soil-texture thresholds in this schema.",
        provenance={"soil_type": (soil_result or {}).get("soil_context", {}).get("soil_type")})
    prov["completeness"] = _classify_field("completeness", presence="present",
                                          applicability="contextual_modifier",
                                          reason=f"Rule1 completeness = {completeness}.",
                                          provenance={"completeness": completeness})
    return prov


def _field_provenance_summary(prov):
    counts = {"scored": 0, "contextual_modifier": 0, "optional_missing": 0, "required_missing": 0,
              "invalid_or_stale": 0, "redundant_correlated": 0, "not_applicable": 0, "research_unsupported": 0}
    for entry in prov.values():
        key = entry.get("applicability")
        if key in counts:
            counts[key] += 1
    return counts
