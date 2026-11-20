"""Rule 2: profile-driven crop suitability assessment and ranking.

Only profile-supported criteria are evaluated. Measurements are normalized to
profile units before comparison; unknown/incompatible inputs remain unknown.
"""
from __future__ import annotations
import math
from rules.greenhouse_observations import inspect_observation, OBSERVATION_UNITS


def _convert_value(value: float, source_unit: str | None, target_unit: str | None) -> tuple[float, str | None]:
    """Convert only explicitly supported, dimensionally equivalent units."""
    if not source_unit or not target_unit or source_unit == target_unit:
        return float(value), None
    conversions = {
        ("µS/cm", "mS/cm"): 0.001, ("uS/cm", "mS/cm"): 0.001,
        ("μS/cm", "mS/cm"): 0.001, ("mS/cm", "µS/cm"): 1000.0,
        ("mS/cm", "uS/cm"): 1000.0, ("mS/cm", "μS/cm"): 1000.0,
    }
    factor = conversions.get((source_unit, target_unit))
    if factor is None:
        return float(value), f"unit_mismatch:{source_unit}->{target_unit}"
    return float(value) * factor, None


def _criterion(value: float | None, spec: dict, method: str | None, medium: str | None,
               *, source_unit: str | None = None, invalid_reason: str | None = None) -> dict:
    if invalid_reason:
        return {"status": "insufficient_data", "reason": "measurement_invalid", "detail": invalid_reason}
    if value is None:
        return {"status": "insufficient_data", "reason": "measurement_missing"}
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        return {"status": "insufficient_data", "reason": "measurement_not_finite_numeric"}
    if not isinstance(spec, dict):
        return {"status": "insufficient_data", "reason": "profile_requirement_missing"}
    allowed_methods = spec.get("methods")
    if allowed_methods and method not in allowed_methods:
        return {"status": "insufficient_data", "reason": "measurement_method_not_applicable", "accepted_methods": allowed_methods}
    allowed_media = spec.get("media")
    if allowed_media and medium not in allowed_media:
        return {"status": "insufficient_data", "reason": "growing_medium_not_applicable", "accepted_media": allowed_media}
    target_unit = spec.get("unit")
    if target_unit and not source_unit:
        return {"status": "insufficient_data", "reason": "measurement_unit_missing", "required_unit": target_unit}
    normalized, unit_error = _convert_value(float(value), source_unit, target_unit)
    if unit_error:
        return {"status": "insufficient_data", "reason": "measurement_unit_mismatch", "detail": unit_error,
                "source_unit": source_unit, "required_unit": target_unit}
    lo, hi = spec.get("min"), spec.get("max")
    if lo is not None and normalized < float(lo):
        return {"status": "needs_adjustment", "direction": "below", "value": normalized,
                "unit": target_unit or source_unit, "target": [lo, hi] if hi is not None else lo}
    if hi is not None and normalized > float(hi):
        return {"status": "needs_adjustment", "direction": "above", "value": normalized,
                "unit": target_unit or source_unit, "target": [lo, hi] if lo is not None else hi}
    if lo is None and hi is None:
        return {"status": "insufficient_data", "reason": "profile_threshold_missing"}
    return {"status": "suitable_per_available", "value": normalized, "unit": target_unit or source_unit,
            "target": [lo, hi] if lo is not None and hi is not None else (lo if lo is not None else hi)}


def assess_crop(crop_id: str, crop: dict, *, environment: str, soil_result: dict,
                measurement_methods: dict | None = None,
                environmental_observations: dict | None = None) -> dict:
    methods = measurement_methods or {}
    envs = crop.get("environments", {})
    env = envs.get(environment) if isinstance(envs, dict) else None
    if crop.get("metadata", {}).get("enabled", True) is not True:
        return {"crop_id": crop_id, "status": "disabled", "score": None, "criteria": {}}
    if environment not in crop.get("supported_environments", []) or not isinstance(env, dict):
        return {"crop_id": crop_id, "status": "unsupported_environment", "score": None, "criteria": {}}
    medium = soil_result.get("soil_context", {}).get("growing_medium")
    allowed_media = env.get("allowed_media", [])
    if medium is not None and allowed_media and medium not in allowed_media:
        return {"crop_id": crop_id, "display_name": crop.get("metadata", {}).get("display_name", crop_id),
                "status": "unsupported_growing_medium", "score": None, "partial_score": None,
                "coverage_pct": 0.0, "criteria": {}, "provided_medium": medium,
                "accepted_media": allowed_media}

    soil_readings = soil_result.get("readings", {})
    specs = env.get("measurements", {})
    invalid_readings = soil_result.get("invalid", {}) if isinstance(soil_result.get("invalid"), dict) else {}
    criteria = {}
    for key in ("ph", "ec"):
        reading = soil_readings.get(key)
        quality = reading.get("quality", "ok") if isinstance(reading, dict) else None
        value = reading.get("value") if isinstance(reading, dict) and quality in (None, "ok", "good") else None
        spec = specs.get(key) if isinstance(specs, dict) else None
        method = methods.get(key) or (reading.get("method") if isinstance(reading, dict) else None)
        invalid_reason = invalid_readings.get(key)
        if quality == "stale":
            invalid_reason = invalid_reason or "measurement_is_stale"
        criteria[key] = _criterion(value, spec, method, medium,
                                   source_unit=reading.get("unit") if isinstance(reading, dict) else None,
                                   invalid_reason=invalid_reason)
        if isinstance(spec, dict):
            criteria[key]["profile_status"] = spec.get("status", "unspecified")
            criteria[key]["interpretation"] = spec.get("interpretation")
            criteria[key]["reference_ids"] = spec.get("reference_ids", [])
            if spec.get("unit"):
                criteria[key]["unit"] = spec["unit"]

    # Greenhouse observations are advisory and scored only against an explicit
    # crop/stage/period target. Unknown selectors must never silently produce
    # a plausible partial environmental score.
    observations = environmental_observations or {}
    if observations:
        stage, period = observations.get("stage"), observations.get("period")
        req = env.get("environmental_requirements", {})
        air = req.get("air", {}) if isinstance(req, dict) else {}
        if not isinstance(air, dict):
            air = {}
        known_stages = set(air)
        known_periods = {
            item for periods in air.values() if isinstance(periods, dict)
            for item in periods
        }
        selector_error = None
        if stage is not None and known_stages and (
            not isinstance(stage, str) or stage not in known_stages
        ):
            selector_error = "unknown_stage"
        elif period is not None and known_periods and (
            not isinstance(period, str) or period not in known_periods
        ):
            selector_error = "unknown_period"
        stage_air = air.get(stage, {}) if isinstance(stage, str) else {}
        period_spec = stage_air.get(period, {}) if isinstance(stage_air, dict) and isinstance(period, str) else {}

        for key, obs_key, profile_key in (
            ("air_temperature", "air_temperature", "t"),
            ("air_humidity", "air_humidity", "rh"),
        ):
            if selector_error:
                criteria[key] = {"status": "insufficient_data", "reason": selector_error}
                continue
            bounds = period_spec.get(profile_key) if isinstance(period_spec, dict) else None
            if isinstance(bounds, (list, tuple)) and len(bounds) == 2:
                value, issue = inspect_observation(obs_key, observations.get(obs_key))
                if issue and issue != "measurement_missing":
                    criteria[key] = {"status": "insufficient_data", "reason": issue}
                else:
                    criteria[key] = _criterion(value, {"min": bounds[0], "max": bounds[1]}, None, None)
                criteria[key]["unit"] = OBSERVATION_UNITS[obs_key]
            else:
                criteria[key] = {"status": "insufficient_data", "reason": "stage_period_requirement_missing"}

        for key in ("co2_ppm", "dli_mol"):
            if selector_error:
                criteria[key] = {"status": "insufficient_data", "reason": selector_error}
                continue
            spec = req.get(key) if isinstance(req, dict) else None
            if isinstance(spec, dict):
                value, issue = inspect_observation(key, observations.get(key))
                if issue and issue != "measurement_missing":
                    criteria[key] = {"status": "insufficient_data", "reason": issue}
                else:
                    criteria[key] = _criterion(value, {"min": spec.get("min"), "max": spec.get("max")}, None, None)
                criteria[key]["unit"] = OBSERVATION_UNITS[key]
            else:
                criteria[key] = {"status": "insufficient_data", "reason": "profile_requirement_missing"}

    evaluated = [x for x in criteria.values() if x["status"] != "insufficient_data"]
    good = sum(x["status"] == "suitable_per_available" for x in evaluated)
    partial_score = round(100 * good / len(evaluated), 1) if evaluated else None
    unknown = sum(x["status"] == "insufficient_data" for x in criteria.values())
    coverage_pct = round(100 * len(evaluated) / len(criteria), 1) if criteria else 0.0
    adjusted = sum(x["status"] == "needs_adjustment" for x in evaluated)
    # A partial assessment must not publish a complete-looking score.
    score = partial_score if evaluated and unknown == 0 else None
    if not evaluated:
        status = "insufficient_data"
    elif unknown:
        status = "partial_assessment"
    elif adjusted:
        status = "needs_adjustment"
    else:
        status = "suitable_per_available"
    return {"crop_id": crop_id, "display_name": crop.get("metadata", {}).get("display_name", crop_id),
            "status": status, "score": score, "partial_score": partial_score,
            "score_basis": "all_configured_criteria" if score is not None else "evaluated_criteria_only; not_a_complete_score",
            "coverage_pct": coverage_pct, "criteria": criteria,
            "limitations": ["Crop thresholds marked provisional/unverified are advisory, not an agronomic guarantee.",
                            "NPK is not scored unless crop-specific validated nutrient thresholds and methods are configured."],
            "profile_data_status": crop.get("metadata", {}).get("data_status", "unspecified")}


def evaluate_crops(profile_data: dict, *, environment: str, soil_result: dict,
                   target_crop: str | None = None, measurement_methods: dict | None = None,
                   environmental_observations: dict | None = None) -> dict:
    crops = profile_data.get("crops", {})
    if not isinstance(crops, dict):
        raise ValueError("profiles.crops must be an object")
    if target_crop and target_crop not in crops:
        raise ValueError(f"Unknown target crop '{target_crop}'")
    candidates = [target_crop] if target_crop else list(crops)
    assessments = [assess_crop(cid, crops[cid], environment=environment, soil_result=soil_result,
                               measurement_methods=measurement_methods,
                               environmental_observations=environmental_observations if environment == "greenhouse" else None)
                   for cid in candidates]
    assessments = [a for a in assessments if a["status"] != "disabled" and
                   (target_crop is not None or a["status"] != "unsupported_environment")]
    ranked = sorted(assessments, key=lambda x: (x["score"] is None, -(x.get("coverage_pct") or 0),
                                                -(x.get("partial_score") or 0), x["crop_id"]))
    has_complete = any(a.get("score") is not None for a in assessments)
    has_partial = any(a.get("partial_score") is not None for a in assessments)
    overall_status = "evaluated" if has_complete else ("partial_assessment" if has_partial else "insufficient_data")
    return {"rule": "rule2_crop_suitability", "mode": "target_crop_assessment" if target_crop else "crop_discovery",
            "environment": environment, "target_crop": target_crop,
            "status": overall_status,
            "ranked_crops": ranked,
            "decision_policy": "Only configured criteria are compared. A null score with partial_score indicates incomplete coverage; provisional profiles are not authoritative agronomic advice."}
