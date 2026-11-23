"""M3-E — Common software-only greenhouse vent decision controller (CP-02).

Read-only decision service. It:

- Consumes the actual server-side Rule 3 assessment (frozen team registry)
  for temperature and humidity evidence.
- Validates the effective provisional simulation policy (never production).
- Validates measurement evidence (indoor/outdoor, quality, freshness, units,
  ranges, timestamps, provenance, scope).
- Produces a structured, non-actuating decision: desired state, hold/no-action,
  proposed movement, blocked movement, reasons, targets, hysteresis, dwell and
  transition restrictions, safety and forecast status.

It never creates commands, acknowledges movement, updates reported position or
simulates completed execution. Persistence and lifecycle are CP-03.
Manual override and hazard-dependent fault policy are CP-04.

Contract notes (CP-01):
- Crop/stage/environment are NOT part of resource identity (farm/plot only);
  they are validated for eligibility and applicability before any movement
  proposal can be issued.
- Unknown reported position blocks ordinary movement authorization.
- Forecasts are early-warning only and never override measured conditions.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Mapping

from rules.common import Reading, Result, check_reading
from services.vent_contracts import (
    VENT_SIMULATION_POLICY_VERSION,
    VENT_ID,
    VENT_DESIRED_STATES,
    VENTED_REPORTED_STATES,
    VentContractError,
    default_vent_policy,
    vent_resource_key,
    scope_of,
    validate_desired_state,
    validate_reported_state,
    validate_reported_quality,
    validate_command_status,
    validate_scope,
    validate_timestamp,
    validate_policy,
)

VENT_CONTROLLER_VERSION = "1.0.0"

# --- Evidence-evidence windows (explicit; not production thresholds) -------
INDOOR_MAX_AGE_S = 600.0
OUTDOOR_MAX_AGE_S = 1800.0
FORECAST_MAX_AGE_S = 1800.0  # forecast/early-warning context only

# Inspection-grade freshness/quality checks reuse the same Rule 3 logic via
# check_reading (imported above); never re-implemented or invented.

# Forecast bounds (mirroring the frozen Rule 3 forecast contract).
_FORECAST_TEMP_LO, _FORECAST_TEMP_HI = -10.0, 60.0
_FORECAST_RH_LO, _FORECAST_RH_HI = 0.0, 100.0

# Humidity-ratio utilization constants (explicit, documented approximation
# consistent with the frozen Rule 3 logic — see service docs of the Rule 3 artifact).
_HUMIDITY_RATIO_KPA = 0.61094
_HUMIDITY_RATIO_EXP_T = 17.625
_HUMIDITY_RATIO_SIZE = 243.04
_HUMIDITY_RATIO_DEFAULT_PRESSURE_KPA = 101.325

# Optional explicit weather-safety observation contract (synthetic fixtures
# are fine; verified physical safety claims are never made).
_WEATHER_SAFETY_PROVENANCE = (
    "synthetic_fixture",
    "user_declaration",
    "provider_estimate",
    "station_observation",
)

# --- HTTP/response status names are stable and meaningful to M3-F handoff. ---
_MOVEMENT_STATUS = (
    "no_move",          # hold (current position, safe steady state)
    "recommend_open",
    "recommend_close",
)


class VentControllerError(Exception):
    """Raised on contract-level failures that must never produce a positive proposal."""


def _humidity_ratio_gkg(temp_c, rh_pct, pressure_kpa=_HUMIDITY_RATIO_DEFAULT_PRESSURE_KPA):
    """Approximate humidity ratio (g water/kg dry air) from T and RH.

    Documented approximation consistent with the frozen Rule 3 artifact —
    not a calibrated physically verified quantity.
    """
    tc = float(temp_c)
    if tc < -99.0:
        return None
    es = _HUMIDITY_RATIO_KPA * math.exp((_HUMIDITY_RATIO_EXP_T * tc) / (tc + _HUMIDITY_RATIO_SIZE))
    vapor = (float(rh_pct) / 100.0) * es
    vapor = min(vapor, pressure_kpa * 0.99)
    return 621.98 * vapor / (pressure_kpa - vapor)


def _evidence_reading(value, name):
    return value if isinstance(value, Reading) else None


def _validate_indoor_reading(reading, now, name, *, max_age_s=INDOOR_MAX_AGE_S):
    ok, why = check_reading(
        reading, now=now, max_age_s=max_age_s,
        units=["°C"] if "temp" in name else ["%RH"],
        lo=-20.0 if "temp" in name else 0.0,
        hi=60.0 if "temp" in name else 100.0,
    )
    return ok, ("ok" if ok else why)


def _validate_outdoor_reading(reading, now, name):
    ok, why = check_reading(
        reading, now=now, max_age_s=OUTDOOR_MAX_AGE_S,
        units=["°C"] if "temp" in name else ["%RH"],
        lo=-20.0 if "temp" in name else 0.0,
        hi=60.0 if "temp" in name else 100.0,
    )
    return ok, ("ok" if ok else why)


def _validate_weather_safety(weather, now):
    """Validate a synthetic/observed weather-safety context.

    Never claims physical safety. Unknown/malformed/unverified evidence is
    reported honestly as unusable, not as verified safe.
    """
    if weather is None:
        return {"provided": False, "reason": "weather safety evidence was not provided",
                "verified_safe": False}
    if not isinstance(weather, dict):
        return {"provided": True, "reason": "weather safety evidence must be an object",
                "verified_safe": False}
    provenance = weather.get("provenance", "synthetic_fixture")
    if not isinstance(provenance, str) or provenance not in _WEATHER_SAFETY_PROVENANCE:
        return {"provided": True, "reason": "weather safety provenance is unknown/invalid",
                "verified_safe": False}
    out = {"provided": True, "provenance": provenance, "rain_mm": None, "wind_speed_m_s": None,
           "verified_safe": False}
    if "wind_speed_m_s" in weather and weather.get("wind_speed_m_s") is not None:
        ws = weather.get("wind_speed_m_s")
        if isinstance(ws, bool) or not isinstance(ws, (int, float)) or not math.isfinite(float(ws)) or float(ws) < 0 or float(ws) > 200.0:
            out["reason"] = "wind_speed_m_s must be a finite number in [0, 200]"
            return out
        out["wind_speed_m_s"] = float(ws)
    if "rain_mm" in weather and weather.get("rain_mm") is not None:
        rr = weather.get("rain_mm")
        if isinstance(rr, bool) or not isinstance(rr, (int, float)) or not math.isfinite(float(rr)) or float(rr) < 0 or float(rr) > 1000.0:
            out["reason"] = "rain_mm must be a finite number in [0, 1000]"
            return out
        out["rain_mm"] = float(rr)
    ts = weather.get("timestamp")
    if ts is not None:
        try:
            parsed = validate_timestamp(ts, "weather_safety.timestamp")
            age = (now.astimezone(timezone.utc) - parsed.astimezone(timezone.utc)).total_seconds()
            if age < 0:
                out["reason"] = "weather safety evidence is in the future"
                return out
            if age > OUTDOOR_MAX_AGE_S:
                out["reason"] = "weather safety evidence is stale"
                return out
            out["age_s"] = age
        except VentContractError as exc:
            out["reason"] = f"weather safety timestamp: {exc}"
            return out
    synthetic = provenance == "synthetic_fixture"
    out["reason"] = out.get("reason") or (
        "synthetic fixture — not verified physical safety" if synthetic else "advisory; not a physical safety proof"
    )
    out["synthetic"] = synthetic
    return out


def _validate_forecast(forecast):
    """Lightweight honest forecast outcome (mirrors frozen Rule 3 contract).

    Never trusts a forecast as current evidence; reports availability honestly.
    """
    if forecast is None:
        return {"available": False, "note": "forecast was not provided", "temp_10m": None, "rh_10m": None}
    if not isinstance(forecast, dict):
        return {"available": False, "note": "forecast must be an object", "temp_10m": None, "rh_10m": None}
    t = forecast.get("temp_10m")
    r = forecast.get("rh_10m")
    problems = []
    cleaned = {}
    if t is not None:
        if isinstance(t, bool) or not isinstance(t, (int, float)) or not math.isfinite(float(t)) or not (_FORECAST_TEMP_LO <= float(t) <= _FORECAST_TEMP_HI):
            problems.append("temp_10m out of range or invalid")
        else:
            cleaned["temp_10m"] = float(t)
    if r is not None:
        if isinstance(r, bool) or not isinstance(r, (int, float)) or not math.isfinite(float(r)) or not (_FORECAST_RH_LO <= float(r) <= _FORECAST_RH_HI):
            problems.append("rh_10m out of range or invalid")
        else:
            cleaned["rh_10m"] = float(r)
    if problems:
        return {"available": False, "note": "; ".join(problems), "temp_10m": None, "rh_10m": None}
    if not cleaned:
        return {"available": False, "note": "forecast contains no usable values", "temp_10m": None, "rh_10m": None}
    cleaned["available"] = True
    cleaned["note"] = ("early warning only; never overrides measured conditions; never authorizes movement")
    return cleaned


def _validate_reported_projection(projection, now):
    """Validate the internal authoritative-state projection read by the controller.

    Never guessed. A projection with an active command blocks ordinary movement.
    """
    if projection is None:
        return None, {"reason": "reported state projection was not supplied", "blocked": True}
    if not isinstance(projection, dict):
        return None, {"reason": "reported state projection must be an object", "blocked": True}
    state = projection.get("reported_state")
    quality = projection.get("reported_quality", "unknown")
    try:
        state = validate_reported_state(state)
    except VentContractError as exc:
        return None, {"reason": str(exc), "blocked": True}
    try:
        quality = validate_reported_quality(quality)
    except VentContractError as exc:
        return None, {"reason": str(exc), "blocked": True}
    last_at = projection.get("last_transition_at")
    if last_at is not None:
        try:
            parsed = validate_timestamp(last_at, "last_transition_at")
            if parsed.astimezone(timezone.utc) > now.astimezone(timezone.utc):
                return None, {"reason": "last_transition_at is in the future", "blocked": True}
            last_at = parsed
        except VentContractError as exc:
            return None, {"reason": str(exc), "blocked": True}
    active = projection.get("active_command")
    active_identity = None
    if active is not None:
        if not isinstance(active, dict):
            return None, {"reason": "active_command must be an object", "blocked": True}
        active_identity = {
            "command_id": active.get("command_id"),
            "event_id": active.get("event_id"),
            "version": active.get("version"),
            "version_valid": True,
        }
        if active_identity["command_id"] is None or not isinstance(active_identity["command_id"], str) or not active_identity["command_id"].strip():
            return None, {"reason": "active_command.command_id must be a non-empty string", "blocked": True}
    # Unknown/uncertain quality blocks ordinary movement
    blocked_reason = None
    if state == "unknown" or quality in ("unknown", "uncertain"):
        blocked_reason = f"reported state is {state} (quality {quality}) — not safe to authorize movement"
    if active_identity is not None:
        blocked_reason = "an active simulated operation is in progress"
    return {
        "reported_state": state,
        "reported_quality": quality,
        "last_transition_at": last_at,
        "active_command": active_identity,
        "state_age_s": None,
    }, ({"reason": blocked_reason, "blocked": bool(blocked_reason)} if blocked_reason else {"reason": None, "blocked": False})


def _timestamp_age_s(last_at, now):
    if last_at is None:
        return None
    return (now.astimezone(timezone.utc) - last_at.astimezone(timezone.utc)).total_seconds()


def _validate_crop_stage(data, crop, stage, environment):
    """Eligibility and applicability of the crop/stage/environment.

    Identity is farm/plot only; eligibility is separate.
    """
    if not isinstance(crop, str) or not crop.strip():
        return None, "crop is required and must be a non-empty string"
    crop_key = crop.strip().lower()
    if environment != "greenhouse":
        return None, "vent decisions are greenhouse-only; environment must be 'greenhouse'"
    crops = (data or {}).get("crops", {})
    crop_def = crops.get(crop_key)
    if not crop_def:
        return None, f"not found: crop '{crop_key}' is not configured"
    metadata = crop_def.get("metadata", {}) or {}
    if metadata.get("enabled") is False:
        return None, f"crop '{crop_key}' is disabled"
    env_def = (crop_def.get("environments", {}) or {}).get("greenhouse")
    if env_def is None:
        # Legacy schema compatibility
        env_def = crop_def.get("greenhouse")
    if not isinstance(env_def, dict):
        return None, f"crop '{crop_key}' has no greenhouse profile"
    air = (env_def.get("environmental_requirements", {}) or {}).get("air")
    if air is None:
        air = env_def.get("air", {})
    if not isinstance(air, dict) or stage not in air:
        return None, f"crop '{crop_key}' has no air profile for stage '{stage}'"
    stage_air = air.get(stage)
    if not isinstance(stage_air, dict):
        return None, f"crop '{crop_key}' stage '{stage}' air target is malformed"
    return {"crop_key": crop_key, "crop_def": crop_def, "env_def": env_def, "air_profile": air, "stage_air": stage_air}, None


def _profile_targets_for_daypart(stage_air, local_dt, day_start=6, day_end=18):
    """Resolve the stage/daypart air target from the crop profile."""
    hour = local_dt.hour
    is_day = (day_start <= hour < day_end) if day_start < day_end else (hour >= day_start or hour < day_end)
    part = "day" if is_day else "night"
    target = (stage_air or {}).get(part)
    if not isinstance(target, dict) or "t" not in target or "rh" not in target:
        return None
    t = target["t"]
    rh = target["rh"]
    if not (isinstance(t, list) and len(t) == 2 and isinstance(rh, list) and len(rh) == 2):
        return None
    try:
        t_lo, t_hi = float(t[0]), float(t[1])
        rh_lo, rh_hi = float(rh[0]), float(rh[1])
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(t_lo) and math.isfinite(t_hi) and t_lo < t_hi):
        return None
    if not (math.isfinite(rh_lo) and math.isfinite(rh_hi) and 0 <= rh_lo < rh_hi <= 100):
        return None
    return {"daypart": part, "t": [t_lo, t_hi], "rh": [rh_lo, rh_hi]}


def _load_profile_data(profile_file=None):
    """Load profiles without touching the frozen registry — the same JSON the
    frozen Rule 3 artifact reads. Read-only; errors are honestly reported."""
    from rules.common import load_json
    from pathlib import Path
    if profile_file is not None:
        return load_json(profile_file)
    return load_json("profiles_dynamic_draft.json")


def _rule3_result(crop, stage, local_dt, air_t, air_rh, outside_t, outside_rh, forecast,
                  now, ppfd_series=None, co2=None, soil_result=None, light_conversion_info=None):
    """Invoke the actual frozen server-side Rule 3 assessment.

    Returns the assess_greenhouse result. Failures are propagated as typed
    exceptions (never silently swallowed); the decision builder maps them to
    explicit insufficient-data outcomes.
    """
    from rules.backend_adapter import assess_greenhouse
    return assess_greenhouse(
        crop, stage, local_dt,
        air_t, air_rh,
        ppfd_series=ppfd_series,
        co2=co2,
        soil_result=soil_result,
        outside_t=outside_t,
        forecast=forecast,
        devices=None,
        now=now,
        outside_rh=outside_rh,
        light_conversion_info=light_conversion_info,
    )


def build_effective_policy(crop_profile_targets, override_policy=None):
    """Compose the effective provisional policy for an active decision.

    Thresholds (open/close temperature) come from the crop/stage/daypart
    profile; timing/hysteresis/deadlines come from documented provisional
    defaults (or an explicit validated override).
    """
    base = default_vent_policy()
    if crop_profile_targets is None:
        raise VentControllerError("insufficient crop profile target for effective policy")
    t = crop_profile_targets["t"]
    open_t = float(t[1])
    close_t = float(t[0])
    if open_t <= close_t:
        raise VentControllerError("profile target ordering invalid: open <= close")
    policy = {
        **base,
        "open_temperature_c": open_t,
        "close_temperature_c": close_t,
        "hysteresis_band_c": min(base["hysteresis_band_c"], open_t - close_t),
    }
    if override_policy is not None:
        if not isinstance(override_policy, dict):
            raise VentContractError("override_policy must be an object")
        policy.update({k: v for k, v in override_policy.items()})
        # Threshold ordering in the combined policy must NOT be content-agnostic:
        # external policy must not override profile-derived targets
        policy["open_temperature_c"] = open_t
        policy["close_temperature_c"] = close_t
    out = validate_policy(policy)
    return out


def _base_decision(*, resource_key, scope, crop, stage, environment, reference_now, rule3=None):
    return {
        "schema_version": "1.0.0",
        "controller_version": VENT_CONTROLLER_VERSION,
        "resource_key": resource_key,
        "scope": {"farm": scope["farm"], "plot": scope["plot"]},
        "crop": crop,
        "stage": stage,
        "environment": environment,
        "vent_id": VENT_ID,
        "control_enabled": False,
        "simulation": True,
        "simulation_confirmed": True,
        "reference_now": reference_now.isoformat() if isinstance(reference_now, datetime) else None,
        "rule3_assessment": None,
        "rule3_status": None,
        "rule3_missing": [],
        "rule3_reasons": [],
        "rule3_targets": None,
        "rule3_factors": {},
        "rule3_forecast": None,
    }


def evaluate_vent_decision(
    *,
    crop,
    stage,
    local_dt,
    air_t,
    air_rh,
    environment="greenhouse",
    outside_t=None,
    outside_rh=None,
    forecast=None,
    weather_safety=None,
    reported_state=None,
    policy=None,
    farm=None,
    plot=None,
    reference_now=None,
    rule3_result=None,
    co2=None,
    ppfd_series=None,
    soil_result=None,
    light_conversion_info=None,
    ppfd_log="24h",
    profile_data=None,
    profile_file=None,
):
    """Read-only common vent decision.

    Parameters (all validated; nothing trusted from caller claims):
    - crop/stage/environment: eligibility context (not identity).
    - air_t/air_rh: Reading objects.
    - outside_t/outside_rh: optional Reading objects.
    - forecast: optional normalized dict (early-warning only).
    - weather_safety: optional explicit synthetic/observed context.
    - reported_state: optional internal authoritative-state projection
      ({reported_state, reported_quality, last_transition_at, active_command}).
    - policy: optional explicit effective policy override dict.
    - farm/plot: scope (legacy-unscoped allowed).
    - reference_now: injected deterministic clock; default is the real clock.
    - rule3_result: optional pre-computed frozen registry result; the
      controller invokes it when not supplied.
    """
    if reference_now is None:
        reference_now = datetime.now(timezone.utc)
    if not isinstance(reference_now, datetime) or reference_now.tzinfo is None or reference_now.utcoffset() is None:
        raise VentContractError("reference_now must be timezone-aware")

    if isinstance(local_dt, str):
        local_dt_parsed = datetime.fromisoformat(local_dt.replace("Z", "+00:00"))
    else:
        local_dt_parsed = local_dt
    if not isinstance(local_dt_parsed, datetime) or local_dt_parsed.tzinfo is None or local_dt_parsed.utcoffset() is None:
        raise VentContractError("local_dt must be a timezone-aware datetime")

    scope = validate_scope(farm, plot)
    resource_key = vent_resource_key(scope["farm"], scope["plot"])

    decision = _base_decision(resource_key=resource_key, scope=scope, crop=crop, stage=stage,
                               environment=environment, reference_now=reference_now)

    # Eligibility/applicability (never identity)
    try:
        data = profile_data
        if data is None:
            data = _load_profile_data(profile_file)
        eligibility, eligibility_error = _validate_crop_stage(data, crop, stage, environment)
    except Exception as exc:
        decision.update({"status": "blocked", "desired_state": None,
                         "desired_state_status": "unavailable",
                         "reasons": [f"profile/assessment unavailable: {exc}"],
                         "missing": ["crop_profile_load_failed"],
                         "assessment_status": "insufficient_data"})
        decision["missing"] = ["crop_profile_load_failed"]
        return decision

    if eligibility is None:
        decision.update({"status": "blocked", "desired_state": None,
                         "desired_state_status": "unavailable",
                         "reasons": [eligibility_error],
                         "missing": ["crop_or_stage"],
                         "assessment_status": "insufficient_data"})
        return decision

    missing = []
    reasons = []

    # --- Rule 3 actual server-side assessment (frozen registry) ---
    try:
        if rule3_result is None:
            rule3_result = _rule3_result(
                eligibility["crop_key"], stage, local_dt_parsed, air_t, air_rh,
                outside_t, outside_rh, forecast, reference_now,
                ppfd_series=ppfd_series, co2=co2, soil_result=soil_result,
                light_conversion_info=light_conversion_info,
            )
        if isinstance(rule3_result, Result):
            rule3_dict = rule3_result.to_dict()
        else:
            rule3_dict = rule3_result if isinstance(rule3_result, dict) else None
        if rule3_dict is None:
            raise VentControllerError("rule3_result must be a Result or dict")
        rule3_status = rule3_dict.get("status", "insufficient_data")
        rule3_details = rule3_dict.get("details") or {}
        factors = rule3_details.get("factors") or {}
        decision["rule3_status"] = rule3_status
        decision["rule3_missing"] = list(rule3_dict.get("missing", []))
        decision["rule3_reasons"] = list(rule3_dict.get("reasons", []))
        decision["rule3_factors"] = dict(factors)
        decision["rule3_targets"] = rule3_details.get("targets")
        decision["rule3_forecast"] = rule3_details.get("forecast")
        decision["rule3_assessment"] = "frozen_registry_rule3"
    except Exception as exc:
        decision.update({"status": "blocked", "desired_state": None,
                         "desired_state_status": "unavailable",
                         "reasons": [f"actual Rule 3 assessment failed: {exc}"],
                         "missing": ["rule3_assessment"],
                         "assessment_status": "insufficient_data"})
        return decision

    # --- Eligibility/applicability of daypart + target ---
    stage_air = eligibility["stage_air"]
    profile_targets = _profile_targets_for_daypart(stage_air, local_dt_parsed)
    if profile_targets is None:
        decision.update({"status": "blocked", "desired_state": None,
                         "desired_state_status": "unavailable",
                         "reasons": ["crop/stage target is missing or malformed for the daypart"],
                         "missing": ["crop_stage_daypart_target"],
                         "assessment_status": "insufficient_data"})
        return decision
    target = profile_targets

    # --- Effective policy: profile-derived thresholds + provisioned timing ---
    effective_policy = None
    try:
        effective_policy = build_effective_policy(target, override_policy=policy)
        decision["policy"] = {
            "version": effective_policy["version"],
            "provisional": True,
            "open_temperature_c": effective_policy["open_temperature_c"],
            "close_temperature_c": effective_policy["close_temperature_c"],
            "hysteresis_band_c": effective_policy["hysteresis_band_c"],
            "timing": {
                "acknowledgment_deadline_s": effective_policy["acknowledgment_deadline_s"],
                "movement_deadline_s": effective_policy["movement_deadline_s"],
                "result_deadline_s": effective_policy["result_deadline_s"],
                "min_open_dwell_s": effective_policy["min_open_dwell_s"],
                "min_closed_dwell_s": effective_policy["min_closed_dwell_s"],
                "min_transition_interval_s": effective_policy["min_transition_interval_s"],
                "anti_chatter_interval_s": effective_policy["anti_chatter_interval_s"],
            },
        }
    except VentContractError as exc:
        decision.update({"status": "blocked", "desired_state": None,
                         "desired_state_status": "unavailable",
                         "reasons": [f"effective policy invalid: {exc}"],
                         "missing": ["effective_policy"],
                         "assessment_status": "insufficient_data"})
        return decision

    # --- Measurements: indoor evidence ---
    indoor_temp_ok, indoor_temp_why = _validate_indoor_reading(air_t, reference_now, "temp")
    indoor_rh_ok, indoor_rh_why = _validate_indoor_reading(air_rh, reference_now, "rh")
    indoor_temp_value = float(air_t.value) if indoor_temp_ok else None
    indoor_rh_value = float(air_rh.value) if indoor_rh_ok else None
    if not indoor_temp_ok:
        missing.append("indoor_temperature")
        reasons.append(f"indoor temperature: {indoor_temp_why}")
    if not indoor_rh_ok:
        missing.append("indoor_humidity")
        reasons.append(f"indoor humidity: {indoor_rh_why}")

    # --- Outdoor evidence ---
    outside_temp_ok, outside_temp_why = (True, "ok"), ""
    outside_rh_ok, outside_rh_why = (True, "ok"), ""
    if outside_t is not None:
        outside_temp_ok, outside_temp_why = _validate_outdoor_reading(outside_t, reference_now, "temp")
    if outside_rh is not None:
        outside_rh_ok, outside_rh_why = _validate_outdoor_reading(outside_rh, reference_now, "rh")
    outside_t_value = float(outside_t.value) if (outside_t is not None and outside_temp_ok) else None
    outside_rh_value = float(outside_rh.value) if (outside_rh is not None and outside_rh_ok) else None
    if outside_t is not None and not outside_temp_ok:
        missing.append("outdoor_temperature")
        reasons.append(f"outdoor temperature: {outside_temp_why}")
    if outside_rh is not None and not outside_rh_ok:
        missing.append("outdoor_humidity")
        reasons.append(f"outdoor humidity: {outside_rh_why}")

    # --- Weather safety ---
    weather = _validate_weather_safety(weather_safety, reference_now)

    # --- Forecast ---
    forecast_outcome = _validate_forecast(forecast)

    # --- Reported-state projection (required for movement authorization) ---
    projection, projection_block = _validate_reported_projection(reported_state, reference_now)
    if projection_block and not projection_block["blocked"] and False:
        pass

    # --- Targets and factors from Rule 3 ---
    rule3_factors = decision["rule3_factors"]
    temp_factor = rule3_factors.get("temp")
    rh_factor = rule3_factors.get("rh")

    t_lo = target["t"][0]
    t_hi = target["t"][1]
    open_t = effective_policy["open_temperature_c"]
    close_t = effective_policy["close_temperature_c"]
    band = effective_policy["hysteresis_band_c"]

    # --- Decide active ventilation reasons ---
    # Cooling reason: indoor temp >= open threshold AND outside valid AND outside
    # sufficiently cooler (cooling delta ≥ rule-3 default 1.0°C).
    cool_delta = 1.0  # Rule 3 default min_cooling_delta_c (provisional; see docs)
    cooling_open_raw = bool(
        indoor_temp_value is not None and outside_t_value is not None
        and indoor_temp_value >= open_t
        and outside_t_value < indoor_temp_value - cool_delta
    )
    cooling_blocked_outside_hotter = bool(
        indoor_temp_value is not None and outside_t_value is not None
        and indoor_temp_value >= open_t
        and not cooling_open_raw
    )
    heat_loss_close_raw = bool(
        indoor_temp_value is not None and indoor_temp_value <= close_t
    )

    # Humidity-ratio-driven reason (outside must be both drier and compatible).
    humidity_open_raw = False
    humidity_reason = None
    if (indoor_temp_ok and indoor_rh_ok and outside_temp_ok and outside_rh_ok
        and indoor_temp_value is not None and indoor_rh_value is not None
        and outside_t_value is not None and outside_rh_value is not None):
        inside_w = _humidity_ratio_gkg(indoor_temp_value, indoor_rh_value)
        outside_w = _humidity_ratio_gkg(outside_t_value, outside_rh_value)
        delta = 0.5   # provisional min_humidity_ratio_delta_gkg (Rule 3 default)
        max_warmer = 5.0  # provisional outside-warmer limit (Rule 3 default)
        max_cooling_below_target = 2.0  # provisional cooling-below-target allowance
        inside_temp_safe = temp_factor in ("ok", "high") and indoor_temp_value >= t_lo
        avoids_overcool = outside_t_value >= t_lo - max_cooling_below_target
        not_overheat = outside_t_value <= indoor_temp_value + max_warmer
        if (inside_w is not None and outside_w is not None
                and outside_w <= inside_w - delta
                and inside_temp_safe and avoids_overcool and not_overheat):
            humidity_open_raw = True
            humidity_reason = (
                f"humidity_ratio_outside_lower: {outside_w:.2f} g/kg outside vs "
                f"{inside_w:.2f} g/kg inside (min delta {delta} g/kg)"
            )

    # --- Reasons for output, in stable order ---
    active_reasons = []
    if cooling_open_raw:
        active_reasons.append("temperature_cooling")
    if humidity_open_raw:
        active_reasons.append("humidity_dehumidification")
    if heat_loss_close_raw:
        active_reasons.append("temperature_heat_loss")

    reasons_out = list(reasons)  # real measurement problems
    if cooling_open_raw:
        reasons_out.append(
            f"temperature_high_with_cooler_outdoor: indoor {indoor_temp_value:.1f}°C >= {open_t:.1f}°C; "
            f"outside {outside_t_value:.1f}°C is sufficiently cooler (delta {cool_delta}°C)"
        )
    if cooling_blocked_outside_hotter:
        reasons_out.append(
            f"do not ventilate for cooling: indoor {indoor_temp_value:.1f}°C at/above target but "
            f"outside {outside_t_value:.1f}°C is not sufficiently cooler"
        )
    if humidity_open_raw and humidity_reason:
        reasons_out.append(humidity_reason)
    if heat_loss_close_raw and projection is not None and projection["reported_state"] == "open":
        reasons_out.append(
            f"temperature_low_heat_loss: indoor {indoor_temp_value:.1f}°C <= {close_t:.1f}°C — close for heat-loss prevention"
        )

    # --- Hysteresis: exact inclusive boundaries, deterministic by current state ---
    vent_currently_open = bool(projection and projection["reported_state"] == "open")
    vent_currently_closed = bool(projection and projection["reported_state"] == "closed")
    hysteresis_boundary = None
    hysteresis_in_band = False
    if indoor_temp_value is not None:
        open_band_floor = open_t - band
        close_band_ceiling = close_t + band
        if vent_currently_open:
            # Hold inside the band just below the open threshold; only the
            # heat-loss protective close overrides hysteresis.
            if not heat_loss_close_raw and (open_band_floor <= indoor_temp_value < open_t):
                hysteresis_in_band = True
                hysteresis_boundary = "open-band-hold"
        elif vent_currently_closed:
            # Hold inside the band just above the close threshold; do not open.
            if not cooling_open_raw and not humidity_open_raw and (close_t <= indoor_temp_value < close_band_ceiling):
                hysteresis_in_band = True
                hysteresis_boundary = "closed-band-hold"

    hysteresis_note = {"band_c": band, "in_band": hysteresis_in_band, "boundary": hysteresis_boundary}

    # --- Dwell and anti-chatter (internal projection) ---
    elapsed_s = _timestamp_age_s(projection["last_transition_at"], reference_now) if (projection and projection.get("last_transition_at") is not None) else None
    dwell_reasons = []
    if projection is not None and projection.get("active_command") is not None:
        dwell_reasons.append("active simulated operation in progress")
    if elapsed_s is not None:
        if vent_currently_open and elapsed_s < effective_policy["min_open_dwell_s"]:
            dwell_reasons.append(
                f"minimum open dwell not met (elapsed {elapsed_s:.1f}s < {effective_policy['min_open_dwell_s']:.0f}s)"
            )
        if vent_currently_closed and elapsed_s < effective_policy["min_closed_dwell_s"]:
            dwell_reasons.append(
                f"minimum closed dwell not met (elapsed {elapsed_s:.1f}s < {effective_policy['min_closed_dwell_s']:.0f}s)"
            )
        if elapsed_s < effective_policy["min_transition_interval_s"]:
            dwell_reasons.append(
                f"minimum transition interval not met (elapsed {elapsed_s:.1f}s < {effective_policy['min_transition_interval_s']:.0f}s)"
            )
        if elapsed_s < effective_policy["anti_chatter_interval_s"]:
            dwell_reasons.append(
                f"anti-chatter interval not met (elapsed {elapsed_s:.1f}s < {effective_policy['anti_chatter_interval_s']:.0f}s)"
            )

    dwell_details = {
        "min_open_dwell_s": effective_policy["min_open_dwell_s"],
        "min_closed_dwell_s": effective_policy["min_closed_dwell_s"],
        "min_transition_interval_s": effective_policy["min_transition_interval_s"],
        "anti_chatter_interval_s": effective_policy["anti_chatter_interval_s"],
        "last_transition_elapsed_s": elapsed_s,
        "blocked_reason": "; ".join(dwell_reasons) if dwell_reasons else None,
    }

    # --- Finalized status (desired-state logic) ---
    missing_evidence = list(missing)
    status = None
    desired = None
    blocked_reason = None

    # Unknown/uncertain reported state or repair-active command → block
    if projection_block and projection_block["blocked"]:
        blocked_reason = projection_block["reason"]
        status = "blocked"
        missing_evidence.append("reported_state")
        reasons_out.append(blocked_reason)
    elif not indoor_temp_ok or not indoor_rh_ok:
        status = "blocked"
        missing_evidence.append("measurements")
        reasons_out.append("missing or invalid indoor temperature/humidity evidence")
    elif dwell_reasons:
        status = "blocked"
        blocked_reason = dwell_details["blocked_reason"]
        reasons_out.append(blocked_reason)
    elif (indoor_temp_value is not None and indoor_temp_value >= open_t
          and (not outside_temp_ok or outside_t_value is None)):
        # Temperature reason is due but required outside evidence is missing or invalid.
        status = "blocked"
        blocked_reason = "outside temperature evidence is missing or invalid — cooling cannot be authorized"
        reasons_out.append(blocked_reason)
    elif humidity_open_raw and (outside_t_value is None or outside_rh_value is None):
        status = "blocked"
        blocked_reason = "outside evidence is missing or invalid — humidity-driven ventilation cannot be authorized"
        reasons_out.append(blocked_reason)
    elif heat_loss_close_raw and vent_currently_open:
        status = "recommend_close"
        desired = "closed"
    elif cooling_open_raw or humidity_open_raw:
        # Open-movements: only recommend when not already open (hold position in-band)
        if hysteresis_in_band and hysteresis_boundary == "open-band-hold":
            status = "hold"
            reasons_out.append("inside hysteresis band above open threshold — hold current position")
        elif hysteresis_in_band and hysteresis_boundary == "closed-band-hold":
            status = "hold"
            reasons_out.append("inside hysteresis band above close threshold — hold current position")
        elif vent_currently_open:
            status = "hold"  # already open; no movement authorized
        else:
            status = "recommend_open"
            desired = "open"
    else:
        status = "hold"

    proposed_movement = None
    if status == "recommend_open":
        reason = humidity_reason if (humidity_open_raw and not cooling_open_raw) else None
        if not reason:
            reason = (
                f"temperature_high_with_cooler_outdoor: indoor {indoor_temp_value:.1f}°C >= {open_t:.1f}°C, "
                f"outside {outside_t_value:.1f}°C"
            )
        if humidity_open_raw and cooling_open_raw:
            reason = "; ".join([reason, humidity_reason]) if humidity_reason else reason
        proposed_movement = {"from": projection.get("reported_state") if projection else None,
                             "to": "open", "reason": reason}
    elif status == "recommend_close":
        proposed_movement = {"from": projection.get("reported_state") if projection else None,
                             "to": "closed",
                             "reason": f"temperature_low_heat_loss: indoor {indoor_temp_value:.1f}°C <= {close_t:.1f}°C"}

    # --- Forecast diagnostics (early-warning only, never overrides measurements) ---
    forecast_payload = {
        "available": forecast_outcome.get("available", False),
        "note": forecast_outcome.get("note"),
        "temp_10m": forecast_outcome.get("temp_10m"),
        "rh_10m": forecast_outcome.get("rh_10m"),
        "early_warning_only": True,
        "never_overrides_measured_conditions": True,
    }

    # --- Final assembly ---
    decision["status"] = status
    decision["desired_state"] = desired
    decision["desired_state_status"] = "available" if desired else "unavailable"
    decision["proposed_movement"] = proposed_movement
    decision["hold"] = status == "hold"
    decision["reasons"] = list(reasons_out)
    decision["active_ventilation_reasons"] = active_reasons
    decision["hysteresis"] = hysteresis_note
    decision["dwell_transition"] = dwell_details
    decision["missing"] = list(dict.fromkeys(missing_evidence))
    decision["measurement_safety"] = {
        "indoor": {
            "temp_ok": indoor_temp_ok,
            "rh_ok": indoor_rh_ok,
            "temp_value_c": indoor_temp_value,
            "rh_value_pct": indoor_rh_value,
        },
        "outdoor": {
            "temp_present": outside_t is not None,
            "rh_present": outside_rh is not None,
            "temp_ok": outside_temp_ok if outside_t is not None else None,
            "rh_ok": outside_rh_ok if outside_rh is not None else None,
            "temp_value_c": outside_t_value,
            "rh_value_pct": outside_rh_value,
        },
        "weather_safety": weather,
    }
    decision["forecast"] = forecast_payload
    decision["humidity_diagnostics"] = {
        "inside_humidity_ratio_gkg": (
            _humidity_ratio_gkg(indoor_temp_value, indoor_rh_value)
            if indoor_temp_ok and indoor_rh_ok else None
        ),
        "outside_humidity_ratio_gkg": (
            _humidity_ratio_gkg(outside_t_value, outside_rh_value)
            if outside_t_value is not None and outside_rh_value is not None
            and outside_temp_ok and outside_rh_ok else None
        ),
        "delta_gkg": None,
        "min_delta_gkg": 0.5,
        "approximation": "buck-like saturation estimate (Rule 3-consistent); not calibrated",
    }
    if (decision["humidity_diagnostics"]["inside_humidity_ratio_gkg"] is not None
            and decision["humidity_diagnostics"]["outside_humidity_ratio_gkg"] is not None):
        decision["humidity_diagnostics"]["delta_gkg"] = round(
            decision["humidity_diagnostics"]["inside_humidity_ratio_gkg"]
            - decision["humidity_diagnostics"]["outside_humidity_ratio_gkg"], 3
        )
    decision["safety_gating"] = {
        "temperature_interior": indoor_temp_ok,
        "humidity_interior": indoor_rh_ok,
        "outdoor_temp": outside_temp_ok if outside_t is not None else None,
        "outdoor_rh": outside_rh_ok if outside_rh is not None else None,
        "weather_safety_verified": weather.get("verified_safe", False),
        "forecast_available": forecast_payload["available"],
    }
    decision["current_reported_state"] = projection
    decision["active_command"] = projection.get("active_command") if projection else None
    decision["estimated_position_state"] = projection["reported_state"] if projection else None
    decision["no_physical_commands"] = True
    decision["unsafe"] = status == "blocked"
    decision["safe_to_move"] = status in ("recommend_open", "recommend_close")
    decision["assessment_status"] = "insufficient_data" if (not indoor_temp_ok or not indoor_rh_ok or status == "blocked") else "ok"
    return decision
