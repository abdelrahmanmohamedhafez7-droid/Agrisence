
"""AgriSense AI - Rule 4 Dynamic Irrigation Decision Engine.

Decision-only module. It NEVER switches a pump. The backend/ESP32 layer must
apply independent electrical, tank, flow, pressure, timeout and emergency-stop
interlocks before actuation.
"""
from __future__ import annotations

from datetime import datetime, timezone, date
from math import isfinite
from typing import Optional

from .common import (
    Reading, Result, OK, ADJUST, INSUFFICIENT,
    VWC_UNITS, check_reading, to_vwc_pct, sources_of,
    load_json, parse_timestamp,
)

DEFAULT_PROFILE_FILE = "profiles_dynamic_draft.json"
DEFAULT_TANK_MAX_AGE_S = 600
DEFAULT_MOISTURE_MAX_AGE_S = 600


def _number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and isfinite(float(value))
    )


def _load_profiles(profile_file=DEFAULT_PROFILE_FILE):
    return load_json(profile_file)


def list_irrigation_crops(environment=None, profile_file=DEFAULT_PROFILE_FILE):
    """Discover enabled crops with the requested environment from JSON."""
    data = _load_profiles(profile_file)
    found = []
    for crop_id, crop in data.get("crops", {}).items():
        if crop.get("metadata", {}).get("enabled", True) is False:
            continue
        supported = crop.get("supported_environments", [])
        if environment is None or environment in supported:
            found.append(crop_id)
    return sorted(found)


def _threshold_profile(media, method, profile_file=DEFAULT_PROFILE_FILE):
    data = _load_profiles(profile_file)
    profiles = data.get("irrigation", {}).get("threshold_profiles", {})
    candidates = []
    for key, item in profiles.items():
        if not isinstance(item, dict):
            continue
        if key.startswith("_"):
            continue
        media_ok = item.get("media") == media or key == media or key == f"example_{media}"
        if media_ok and item.get("method") == method:
            candidates.append((key, item))
    if len(candidates) == 1:
        return candidates[0][0], candidates[0][1]
    return None, None


def _stop(result, decision, reason, *, missing=None, alert=True):
    result.status = INSUFFICIENT if decision in {
        "insufficient_data", "blocked_unverified_threshold", "blocked_tank",
        "blocked_sensor", "state_invalid", "flow_fault",
    } else ADJUST
    result.missing = list(missing or [])
    result.details.update({
        "decision": decision,
        "pump_on": False,
        "irrigating_next": False,
        "alert": alert,
        "requires_external_safety_interlocks": True,
    })
    result.reasons.append(reason)
    return result


def _validate_dose_config(dose):
    required = (
        "dose_ml", "wait_s", "max_cycle_ml", "max_daily_ml",
        "max_run_s", "flow_ml_per_min",
    )
    if not isinstance(dose, dict):
        return False, "dose configuration is missing", []
    missing = [k for k in required if k not in dose]
    if missing:
        return False, "dose configuration is incomplete", missing
    if any(not _number(dose[k]) for k in required):
        return False, "dose and flow configuration must contain finite numbers", []
    if any(dose[k] <= 0 for k in (
        "dose_ml", "max_cycle_ml", "max_daily_ml", "max_run_s", "flow_ml_per_min"
    )) or dose["wait_s"] < 0:
        return False, "dose/limits/flow/run time must be positive; wait_s cannot be negative", []
    if "min_response_pct" in dose and (
        not _number(dose["min_response_pct"]) or not 0 <= dose["min_response_pct"] <= 100
    ):
        return False, "min_response_pct must be between 0 and 100", []
    return True, "", []


def _tank_state(water_level, now, max_age_s, tank_unit=None):
    if not isinstance(water_level, Reading):
        return "unknown", "tank level reading is missing"
    # This rule compares the tank level with a percentage threshold. Never
    # interpret volts, centimetres, raw ADC counts, or an unknown unit as %.
    if tank_unit != "%":
        return "unknown", "tank_unit must explicitly be '%' for percentage-based low-tank protection"
    ok, why = check_reading(
        water_level, now=now, max_age_s=max_age_s, units=["%"], lo=0, hi=100
    )
    if not ok:
        return "unknown", why
    # Tank level is expressed as percent full; threshold must be configured.
    return "ok", ""


def _state_valid(state, now):
    if not isinstance(state, dict):
        return False, "irrigation state must be a dictionary"
    for key in ("daily_used_ml", "cycle_used_ml"):
        value = state.get(key, 0)
        if not _number(value) or value < 0:
            return False, f"{key} must be a finite non-negative number"
    if not isinstance(state.get("irrigating", False), bool):
        return False, "irrigating must be boolean"
    last_time = state.get("last_dose_time")
    if last_time is not None:
        if not isinstance(last_time, datetime) or last_time.tzinfo is None or last_time.utcoffset() is None:
            return False, "last_dose_time must be timezone-aware"
        if now is not None and last_time > now:
            return False, "last_dose_time is in the future"
        if not _number(state.get("last_dose_ml")) or state["last_dose_ml"] <= 0:
            return False, "last_dose_ml must be a finite positive number when last_dose_time is set"
    return True, ""



def _flow_feedback_check(expected_ml, actual_flow_ml, tolerance_pct):
    if not _number(expected_ml) or expected_ml <= 0:
        return "fault", "Expected flow volume must be finite and positive."

    if actual_flow_ml is None:
        return "not_available", "No actual flow-volume feedback was supplied."

    if not _number(actual_flow_ml) or actual_flow_ml < 0:
        return "fault", "Actual flow volume is invalid."

    if not _number(tolerance_pct) or not 0 <= tolerance_pct <= 100:
        return "fault", "Flow tolerance must be between 0 and 100 percent."

    lower = expected_ml * (1 - tolerance_pct / 100)
    upper = expected_ml * (1 + tolerance_pct / 100)

    # Small epsilon prevents floating-point boundary errors.
    epsilon = max(1e-9, abs(expected_ml) * 1e-12)

    if actual_flow_ml < lower - epsilon or actual_flow_ml > upper + epsilon:
        return "fault", (
            f"Delivered volume {actual_flow_ml:.1f} ml is outside the permitted "
            f"range {lower:.1f}–{upper:.1f} ml."
        )

    return "ok", "Delivered volume is within the configured tolerance."


def greenhouse_irrigation_decision(
    crop: str,
    stage: str,
    medium: str,
    moisture: Optional[Reading],
    water_level: Optional[Reading],
    dose: dict,
    state: dict,
    *,
    method: str,
    now=None,
    profile_file=DEFAULT_PROFILE_FILE,
    max_age_s=DEFAULT_MOISTURE_MAX_AGE_S,
    tank_max_age_s=DEFAULT_TANK_MAX_AGE_S,
    tank_unit=None,
    low_tank_pct=5.0,
    actual_flow_ml=None,
    flow_tolerance_pct=15.0,
    require_flow_feedback=False,
):
    """Make one greenhouse/substrate irrigation decision.

    Moisture thresholds are selected dynamically by (medium, method) from
    profiles JSON. A threshold profile must be verified. Dose/flow settings
    are supplied by the backend and are not guessed by this rule.

    `state` must be persisted by the backend and include daily/cycle usage,
    last dose time, previous moisture, and optionally `irrigating`.
    This function is pure decision logic: pump_on is always False.
    """
    now = now or datetime.now(timezone.utc)
    result = Result(rule="4_irrigation_greenhouse", status=OK)

    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        return _stop(result, "insufficient_data", "now must be timezone-aware", missing=["now"])

    # Crop existence/environment is dynamic. Moisture threshold itself is
    # media/method-specific, not hard-coded by crop name.
    if crop not in list_irrigation_crops("greenhouse", profile_file):
        return _stop(result, "insufficient_data", f"Crop {crop!r} has no enabled greenhouse profile.", missing=["crop"])
    if not isinstance(stage, str) or not stage.strip():
        return _stop(result, "insufficient_data", "A crop growth stage is required.", missing=["stage"])
    crop_data = _load_profiles(profile_file).get("crops", {}).get(crop, {})
    greenhouse_env = crop_data.get("environments", {}).get("greenhouse", {})
    configured_stages = greenhouse_env.get("environmental_requirements", {}).get("air", {})
    if configured_stages and stage not in configured_stages:
        return _stop(result, "insufficient_data", f"Stage {stage!r} is not configured for crop {crop!r}.", missing=["stage_profile"])
    if not isinstance(medium, str) or not medium.strip():
        return _stop(result, "insufficient_data", "Growing medium is required.", missing=["medium"])
    if not isinstance(method, str) or not method.strip():
        return _stop(result, "insufficient_data", "Moisture measurement method is required.", missing=["method"])

    key, threshold = _threshold_profile(medium, method, profile_file)
    if threshold is None:
        return _stop(
            result, "insufficient_data",
            f"No irrigation threshold profile exists for medium={medium!r}, method={method!r}.",
            missing=["verified_moisture_threshold"],
        )
    result.details["threshold_profile_id"] = key
    result.details["threshold_status"] = threshold.get("status", "unverified")

    if threshold.get("unit") != "%VWC":
        return _stop(
            result, "insufficient_data",
            "Irrigation threshold unit must be explicitly '%VWC'; thresholds cannot be compared across moisture units.",
            missing=["threshold_unit"],
        )

    if threshold.get("status") != "verified" or threshold.get("verified") is not True:
        return _stop(
            result, "blocked_unverified_threshold",
            "Moisture threshold is not verified for this medium and measurement method; irrigation is blocked.",
            missing=["verified_moisture_threshold"],
        )

    start = threshold.get("start")
    stop = threshold.get("stop")
    target = threshold.get("target", stop)
    if not all(_number(x) for x in (start, stop, target)) or not (0 <= start < target <= stop <= 100):
        return _stop(result, "insufficient_data", "Thresholds must satisfy 0 <= start < target <= stop <= 100.")

    ok, reason, missing = _validate_dose_config(dose)
    if not ok:
        return _stop(result, "insufficient_data", reason, missing=missing or ["dose_config"])

    valid_state, state_reason = _state_valid(state, now)
    if not valid_state:
        return _stop(result, "state_invalid", state_reason, missing=["state"])

    # Check moisture first. The measurement method and VWC unit must match.
    if not isinstance(moisture, Reading):
        return _stop(result, "blocked_sensor", "Soil moisture reading is missing.", missing=["moisture"])
    ok, why = check_reading(
        moisture, now=now, max_age_s=max_age_s, units=VWC_UNITS,
        methods=[method], lo=0, hi=100,
    )
    if not ok:
        return _stop(result, "blocked_sensor", f"Soil moisture reading rejected: {why}", missing=["moisture"])

    # A post-dose moisture response must use a reading captured strictly
    # after the previous irrigation dose. Older or simultaneous readings
    # cannot be used as evidence that the soil responded to that dose.
    last_dose_time = state.get("last_dose_time")
    if last_dose_time is not None:
        try:
            moisture_time = parse_timestamp(moisture.timestamp)
            previous_dose_time = parse_timestamp(last_dose_time)

            if moisture_time <= previous_dose_time:
                return _stop(
                    result,
                    "blocked_sensor",
                    "Soil moisture reading must be newer than the previous irrigation dose.",
                    missing=["post_dose_moisture"],
                )
        except (TypeError, ValueError) as exc:
            return _stop(
                result,
                "blocked_sensor",
                f"Invalid moisture or dose timestamp: {exc}",
                missing=["post_dose_moisture"],
            )

    try:
        vwc = float(to_vwc_pct(moisture.value, moisture.unit))
    except (TypeError, ValueError):
        return _stop(result, "blocked_sensor", "Soil moisture unit conversion failed.", missing=["moisture"])
    if not _number(vwc) or not 0 <= vwc <= 100:
        return _stop(result, "blocked_sensor", "Converted VWC is outside 0–100%.", missing=["moisture"])

    tank, tank_reason = _tank_state(water_level, now, tank_max_age_s, tank_unit)
    result.details["tank_state"] = tank
    if tank != "ok":
        return _stop(result, "blocked_tank", f"Tank status is unknown: {tank_reason}; pumping is blocked.", missing=["water_level"])
    if not _number(low_tank_pct) or not 0 <= low_tank_pct < 100:
        return _stop(result, "insufficient_data", "low_tank_pct must be between 0 and 100.")
    if float(water_level.value) <= low_tank_pct:
        return _stop(result, "blocked_tank", f"Tank level {water_level.value}% is at/below the {low_tank_pct}% minimum.")

    result.data_sources = sources_of(moisture, water_level)
    result.details.update({
        "crop": crop, "stage": stage, "medium": medium, "method": method,
        "moisture_vwc_pct": round(vwc, 2),
        "thresholds_pct_vwc": {"start": start, "target": target, "stop": stop},
        "pump_on": False,
        "requires_external_safety_interlocks": True,
        "automatic_actuation": False,
    })

    # Feedback is evaluated only after a previous dose. If required and absent,
    # stop for inspection instead of assuming water was delivered.
    last_time = state.get("last_dose_time")
    last_dose = state.get("last_dose_ml", 0)
    if last_time is not None:
        elapsed = (now - last_time).total_seconds()
        wait_s = dose["wait_s"]
        if elapsed < wait_s:
            result.details.update(decision="waiting", wait_remaining_s=round(wait_s-elapsed, 1), irrigating_next=bool(state.get("irrigating")))
            result.reasons.append("Allow the previous dose to distribute before remeasuring.")
            return result
        if require_flow_feedback or actual_flow_ml is not None:
            flow_state, flow_message = _flow_feedback_check(last_dose, actual_flow_ml, flow_tolerance_pct)
            result.details["flow_feedback"] = flow_state
            if flow_state != "ok":
                return _stop(result, "flow_fault", flow_message, missing=["flow_feedback"])
        prev = state.get("prev_moisture_vwc_pct")
        min_response = dose.get("min_response_pct", 0.5)
        if not _number(prev) or not 0 <= prev <= 100 or not _number(min_response) or min_response < 0:
            return _stop(result, "state_invalid", "Previous moisture or minimum response state is invalid.", missing=["previous_moisture"])
        if vwc <= prev + min_response:
            return _stop(result, "flow_fault", "Moisture did not increase plausibly after the last dose; inspect flow, leaks and sensor.", missing=["moisture_response"])

    if vwc >= stop:
        result.details.update(decision="stop_target_reached", irrigating_next=False)
        result.reasons.append(f"Moisture is {vwc:.1f}% VWC, at/above stop threshold {stop:.1f}%.")
        return result

    irrigating = state.get("irrigating", False)

    # Hysteresis: start below the lower limit, continue only until the target
    # is reached. `stop` is the independent high-moisture safety ceiling.
    if irrigating and vwc >= target:
        result.details.update(decision="target_reached", irrigating_next=False)
        result.reasons.append(f"Moisture reached target {target:.1f}% VWC; stop the irrigation cycle.")
        return result

    if vwc >= start and not irrigating:
        result.details.update(decision="no_action", irrigating_next=False)
        result.reasons.append(f"Moisture is above the start threshold ({start:.1f}% VWC); no irrigation is recommended.")
        return result

    daily_used = float(state.get("daily_used_ml", 0))
    cycle_used = float(state.get("cycle_used_ml", 0))
    daily_left = max(0.0, dose["max_daily_ml"] - daily_used)
    cycle_left = max(0.0, dose["max_cycle_ml"] - cycle_used)
    amount = min(float(dose["dose_ml"]), daily_left, cycle_left)
    if amount <= 0:
        return _stop(result, "limit_reached", "Daily or cycle irrigation volume limit has been reached.")

    run_s = amount / float(dose["flow_ml_per_min"]) * 60
    if run_s > dose["max_run_s"]:
        run_s = float(dose["max_run_s"])
        amount = run_s / 60 * float(dose["flow_ml_per_min"])
    if amount <= 0 or run_s <= 0:
        return _stop(result, "limit_reached", "No permitted irrigation volume remains.")

    result.status = ADJUST
    result.details.update({
        "decision": "irrigate_recommended",
        "dose_ml": round(amount, 1),
        "estimated_run_s": round(run_s, 1),
        "wait_s": dose["wait_s"],
        "irrigating_next": True,
        "pump_on": False,
    })
    result.reasons.append(
        f"Moisture {vwc:.1f}% VWC is below start threshold {start:.1f}%. "
        f"Recommended dose is {amount:.1f} ml (estimated {run_s:.1f} s), "
        "subject to independent controller safety checks."
    )
    return result


def open_field_advice(
    crop, stage, area_m2, eto_mm_day, kc, efficiency, rain_mm=0.0,
    *, effective_rain_mm=None, profile_file=DEFAULT_PROFILE_FILE,
):
    """FAO-style indicative irrigation estimate; never actuates.

    ``rain_mm`` is retained for compatibility but means EFFECTIVE rainfall
    (Pe), not raw measured rainfall. Prefer the explicit effective_rain_mm.
    """
    result = Result(rule="4_irrigation_open_field", status=OK)
    result.details.update(advisory_only=True, automatic_irrigation=False)

    if crop not in list_irrigation_crops("open_field", profile_file):
        return _stop(result, "insufficient_data", f"Crop {crop!r} has no enabled open-field profile.", missing=["crop"])
    if not isinstance(stage, str) or not stage.strip():
        return _stop(result, "insufficient_data", "A crop growth stage is required.", missing=["stage"])
    crop_data = _load_profiles(profile_file).get("crops", {}).get(crop, {})
    open_field_env = crop_data.get("environments", {}).get("open_field", {})
    configured_stages = open_field_env.get("growth_stages", {})
    if configured_stages and stage not in configured_stages:
        return _stop(result, "insufficient_data", f"Stage {stage!r} is not configured for crop {crop!r}.", missing=["stage_profile"])
    if effective_rain_mm is not None:
        if rain_mm not in (None, 0, 0.0):
            return _stop(result, "insufficient_data", "Supply either effective_rain_mm or legacy rain_mm, not both.")
        effective_rain = effective_rain_mm
    else:
        effective_rain = 0.0 if rain_mm is None else rain_mm

    values = {
        "area_m2": area_m2, "eto_mm_day": eto_mm_day,
        "kc": kc, "efficiency": efficiency, "effective_rain_mm": effective_rain,
    }
    invalid = [k for k, v in values.items() if not _number(v)]
    if invalid:
        return _stop(result, "insufficient_data", "Open-field irrigation inputs must be finite numbers.", missing=invalid)
    if area_m2 <= 0 or eto_mm_day < 0 or kc <= 0 or not 0 < efficiency <= 1 or effective_rain < 0:
        return _stop(result, "insufficient_data", "Area and Kc must be positive; ETo/effective rainfall non-negative; efficiency in (0,1].")
    etc = eto_mm_day * kc
    net_depth = max(0.0, etc - effective_rain)
    net_liters = net_depth * area_m2  # 1 mm over 1 m² = 1 litre
    gross_liters = net_liters / efficiency
    result.details.update({
        "etc_mm_day": round(etc, 2),
        "effective_rain_mm_day": round(effective_rain, 2),
        "net_irrigation_mm_day": round(net_depth, 2),
        "net_irrigation_liters_day": round(net_liters, 1),
        "gross_irrigation_liters_day": round(gross_liters, 1),
        "calculation": "ETc=ETo*Kc; net_irrigation=max(ETc-effective_rainfall,0); gross_volume=net_depth*area/efficiency",
    })
    result.reasons.append("Indicative FAO-style estimate only. Input must be effective rainfall (Pe), not raw rainfall; verify local Kc, soil-water storage, root depth and system efficiency.")
    return result


# Backwards-compatible name for callers migrating from the earlier Rule 4.
def pot_decision(moisture, th, water_level=None, dose=None, state=None, now=None,
                 max_age_s=600):
    """Legacy adapter. New integrations should call greenhouse_irrigation_decision."""
    if not isinstance(th, dict):
        th = {}
    if not isinstance(dose, dict):
        dose = {}
    return _stop(
        Result(rule="4_irrigation_legacy", status=INSUFFICIENT),
        "insufficient_data",
        "Legacy pot_decision no longer accepts inline thresholds. Migrate to "
        "greenhouse_irrigation_decision with a verified media/method profile.",
        missing=["dynamic_threshold_profile"],
    )
