
"""AgriSense AI - Rule 3 Dynamic Greenhouse Environment Assessment.

Safety model:
- This module evaluates conditions and produces recommendations.
- Executable actuator commands are disabled unless explicitly enabled in
  profiles_dynamic_draft.json -> settings.rule3.control_enabled and every
  actuator interlock is satisfied.
- The rule integrates PPFD. The backend may convert configured Lux samples
  to estimated PPFD using an explicit spectrum profile before they reach here.
  Lux is never treated as PPFD without that conversion metadata.
"""
from __future__ import annotations

from datetime import datetime, timezone
from math import exp, isfinite
from typing import Optional

from .common import (
    Reading, Result, OK, ADJUST, INSUFFICIENT,
    TEMP_UNIT, RH_UNIT, PPM_UNIT, PPFD_UNITS,
    check_reading, sources_of, load_json,
)

DEFAULT_PROFILE_FILE = "profiles_dynamic_draft.json"


def _load_profiles(profile_file=DEFAULT_PROFILE_FILE):
    return load_json(profile_file)


def _settings(data):
    settings = data.get("settings", {}).get("rule3")
    if settings is None:  # legacy profiles.json compatibility
        settings = data.get("rule3_settings", {})
    return settings or {}


def list_greenhouse_crops(profile_file=DEFAULT_PROFILE_FILE):
    """Return enabled crops that have a greenhouse environment profile."""
    data = _load_profiles(profile_file)
    found = []
    for crop_id, crop in data.get("crops", {}).items():
        if crop.get("metadata", {}).get("enabled", True) is False:
            continue
        if "environments" in crop:
            if "greenhouse" in crop.get("environments", {}):
                found.append(crop_id)
        elif "greenhouse" in crop:
            found.append(crop_id)
    return sorted(found)


def _greenhouse_profile(crop_id, profile_file=DEFAULT_PROFILE_FILE):
    data = _load_profiles(profile_file)
    crop = data.get("crops", {}).get(crop_id)
    if not crop or crop.get("metadata", {}).get("enabled", True) is False:
        return data, None, None

    if "environments" in crop:  # Dynamic schema
        env = crop.get("environments", {}).get("greenhouse")
        if not env:
            return data, None, None
        req = env.get("environmental_requirements", {})
        air = req.get("air", {})
        co2 = req.get("co2_ppm")
        dli = req.get("dli_mol")
        verified = (
            crop.get("metadata", {}).get("data_status") == "verified"
            and env.get("verification_status") == "verified"
        )
        refs = [
            r.get("description", r.get("title", ""))
            for r in env.get("references", [])
            if isinstance(r, dict)
        ]
        return data, {"air": air, "co2_ppm": co2, "dli_mol": dli,
                      "verified": verified, "refs": refs}, env

    # Legacy schema compatibility
    env = crop.get("greenhouse")
    if not env:
        return data, None, None
    return data, {
        "air": env.get("air", {}),
        "co2_ppm": env.get("co2_ppm"),
        "dli_mol": env.get("dli_mol"),
        "verified": bool(env.get("verified")),
        "refs": [env.get("ref", ""), env.get("air_source", "")],
    }, env


def daypart(local_dt: datetime, day_start=6, day_end=18):
    if not isinstance(local_dt, datetime):
        raise TypeError("local_dt must be a datetime")
    if local_dt.tzinfo is None or local_dt.utcoffset() is None:
        raise ValueError("local_dt must be timezone-aware")
    if not (0 <= day_start <= 23 and 0 <= day_end <= 23) or day_start == day_end:
        raise ValueError("day_start/day_end must be different hours from 0 to 23")
    hour = local_dt.hour
    is_day = (day_start <= hour < day_end) if day_start < day_end else (
        hour >= day_start or hour < day_end
    )
    return "day" if is_day else "night"


def _range_status(value, limits):
    return "low" if value < limits[0] else "high" if value > limits[1] else "ok"


def _finite_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(float(value))


def _validate_forecast(forecast):
    if forecast is None:
        return False, "forecast is missing"
    if not isinstance(forecast, dict):
        return False, "forecast must be a dictionary"
    cleaned = {}
    for key, lo, hi in (("temp_10m", -10, 60), ("rh_10m", 0, 100)):
        value = forecast.get(key)
        if value is None:
            cleaned[key] = None
        elif not _finite_number(value) or not lo <= float(value) <= hi:
            return False, f"{key} must be a finite value in [{lo}, {hi}]"
        else:
            cleaned[key] = float(value)
    if all(v is None for v in cleaned.values()):
        return False, "forecast contains no usable values"
    return True, cleaned


def compute_dli(
    ppfd_series, *, expected_s=86400, max_gap_s=900,
    min_coverage=0.90, max_ppfd=3000
):
    """Trapezoidal DLI integration. Each item is (aware_datetime, Reading).

    Both endpoints of an interval must be valid PPFD readings. Invalid,
    duplicated, reversed, or overlong intervals are excluded from coverage.
    """
    if not _finite_number(expected_s) or expected_s <= 0:
        raise ValueError("expected_s must be positive and finite")
    if not _finite_number(max_gap_s) or max_gap_s <= 0:
        raise ValueError("max_gap_s must be positive and finite")
    if not _finite_number(min_coverage) or not 0 < min_coverage <= 1:
        raise ValueError("min_coverage must be in (0, 1]")
    series = list(ppfd_series or [])
    if len(series) < 2:
        raise ValueError("at least two PPFD readings are required")

    parsed = []
    for item in series:
        if not isinstance(item, (tuple, list)) or len(item) != 2:
            raise ValueError("each PPFD item must be (timestamp, Reading)")
        ts, reading = item
        if not isinstance(ts, datetime) or ts.tzinfo is None or ts.utcoffset() is None:
            raise ValueError("PPFD timestamps must be timezone-aware")
        if not isinstance(reading, Reading):
            raise ValueError("PPFD values must be common.Reading objects")
        if reading.unit not in PPFD_UNITS:
            raise ValueError(
                f"PPFD unit required; received {reading.unit!r}. "
                "Lux from BH1750 cannot be used directly."
            )
        parsed.append((ts, reading))

    parsed.sort(key=lambda x: x[0])
    if (parsed[-1][0] - parsed[0][0]).total_seconds() > 86400:
        raise ValueError("PPFD series must cover no more than one day")

    energy_umol = 0.0
    covered = 0.0
    rejected = 0
    for (t0, r0), (t1, r1) in zip(parsed, parsed[1:]):
        dt = (t1 - t0).total_seconds()
        if dt <= 0 or dt > max_gap_s:
            rejected += 1
            continue
        ok0, _ = check_reading(r0, lo=0, hi=max_ppfd)
        ok1, _ = check_reading(r1, lo=0, hi=max_ppfd)
        if not ok0 or not ok1:
            rejected += 1
            continue
        energy_umol += ((float(r0.value) + float(r1.value)) / 2.0) * dt
        covered += dt

    coverage = min(covered / float(expected_s), 1.0)
    return {
        "dli_mol": energy_umol / 1_000_000,
        "coverage": coverage,
        "covered_seconds": covered,
        "rejected_intervals": rejected,
        "complete": coverage >= min_coverage and rejected == 0,
        "integration": "trapezoidal",
    }


def _usable(name, devices):
    item = (devices or {}).get(name)
    return bool(
        isinstance(item, dict)
        and item.get("readable") is True
        and item.get("healthy") is True
    )


def _humidity_ratio_gkg(temp_c, rh_pct, pressure_kpa=101.325):
    """Approximate humidity ratio (g water/kg dry air) from T and RH."""
    # Buck-like saturation vapour pressure approximation, kPa.
    es = 0.61094 * exp((17.625 * temp_c) / (temp_c + 243.04))
    vapor = (rh_pct / 100.0) * es
    vapor = min(vapor, pressure_kpa * 0.99)
    return 621.98 * vapor / (pressure_kpa - vapor)


def _vpd_kpa_air_estimate(temp_c, rh_pct):
    """Estimate air VPD (kPa); assumes leaf temperature equals air temperature.

    This is a diagnostic only. It is not used as a crop control threshold because
    leaf temperature and crop/stage-specific validated VPD targets are absent.
    """
    es = 0.61094 * exp((17.625 * temp_c) / (temp_c + 243.04))
    return es * (1.0 - rh_pct / 100.0)


def _device_state(devices, name):
    item = (devices or {}).get(name)
    if not isinstance(item, dict):
        return None
    state = item.get("state")
    return state if state in ("open", "closed", "on", "off") else None


def _build_action(device, desired, reason, devices, settings, now=None):
    """Only return an executable command when explicit control is enabled."""
    current = _device_state(devices, device)
    action = {
        "device": device,
        "desired_state": desired,
        "reason": reason,
        "executable": False,
        "blocked_by": [],
    }
    if not settings.get("control_enabled", False):
        action["blocked_by"].append("automatic_control_disabled")
        return action
    if not _usable(device, devices):
        action["blocked_by"].append("device_not_readable_and_healthy")
        return action
    if current is None:
        action["blocked_by"].append("current_device_state_unknown")
        return action

    expected_current = "closed" if desired == "open" else "open" if desired == "closed" else (
        "off" if desired == "on" else "on"
    )
    if current == desired:
        action["blocked_by"].append("already_in_desired_state")
        return action
    if current != expected_current:
        action["blocked_by"].append("unexpected_device_state")
        return action

    # Minimum state-change interval protects relays/motors from rapid cycling.
    changed_at = (devices or {}).get(device, {}).get("last_changed_at")
    min_interval = settings.get("min_state_change_s", 300)
    if not _finite_number(min_interval) or min_interval < 0:
        action["blocked_by"].append("invalid_min_state_change_s")
        return action
    if changed_at is None:
        action["blocked_by"].append("last_changed_at_missing")
        return action
    try:
        changed = datetime.fromisoformat(changed_at.replace("Z", "+00:00"))
        if changed.tzinfo is None or changed.utcoffset() is None:
            raise ValueError()
        reference_now = now or datetime.now(timezone.utc)
        if not isinstance(reference_now, datetime) or reference_now.tzinfo is None or reference_now.utcoffset() is None:
            raise ValueError("now must be timezone-aware")
        elapsed = (reference_now.astimezone(timezone.utc) - changed.astimezone(timezone.utc)).total_seconds()
        if elapsed < min_interval:
            action["blocked_by"].append("minimum_state_change_interval")
            return action
    except (TypeError, ValueError, AttributeError):
        action["blocked_by"].append("invalid_last_changed_at")
        return action

    action["executable"] = True
    action["action"] = desired
    return action


def assess_greenhouse(
    crop, stage, local_dt,
    air_t: Optional[Reading], air_rh: Optional[Reading],
    ppfd_series=None, co2: Optional[Reading] = None,
    soil_result: Optional[Result] = None,
    outside_t: Optional[Reading] = None,
    forecast=None, devices=None, now=None,
    outside_rh: Optional[Reading] = None,
    ppfd_log="24h", profile_file=DEFAULT_PROFILE_FILE,
    light_conversion_info=None,
):
    """Assess greenhouse conditions for any configured crop.

    `devices` entries can contain readable, healthy, state, last_changed_at.
    Commands remain advisory unless control_enabled is explicitly true in
    settings.rule3 and device safety interlocks pass.
    """
    data, prof, raw_env = _greenhouse_profile(crop, profile_file)
    settings = _settings(data)
    result = Result(rule="3_greenhouse", status=OK)
    if prof is None:
        result.status = INSUFFICIENT
        result.missing.append("greenhouse_crop_profile")
        result.reasons.append(f"No enabled greenhouse profile for crop {crop!r}")
        return result

    result.references = [x for x in prof.get("refs", []) if x]
    if light_conversion_info is not None:
        result.details["light_conversion"] = light_conversion_info
    if not prof.get("verified"):
        result.details["profile_status"] = "unverified"
        result.reasons.append(
            "Crop greenhouse thresholds are provisional/unverified; "
            "environment assessment is advisory, not a verified agronomic verdict."
        )

    try:
        part = daypart(
            local_dt,
            settings.get("day_start", 6),
            settings.get("day_end", 18),
        )
    except (TypeError, ValueError) as exc:
        result.status = INSUFFICIENT
        result.missing.append("valid_local_datetime")
        result.reasons.append(str(exc))
        return result

    stage_profile = prof.get("air", {}).get(stage, {})
    target = stage_profile.get(part)
    if not isinstance(target, dict) or "t" not in target or "rh" not in target:
        result.status = INSUFFICIENT
        result.missing.append("crop_stage_air_requirements")
        result.reasons.append(f"No air targets for {crop}/{stage}/{part}")
        return result

    factors = {}
    measurements = (
        ("temp", air_t, target["t"], TEMP_UNIT, -10, 60, 600),
        ("rh", air_rh, target["rh"], RH_UNIT, 0, 100, 600),
    )
    for name, reading, limits, unit, lo, hi, age in measurements:
        ok, why = check_reading(
            reading, now=now, max_age_s=age, units=[unit], lo=lo, hi=hi
        )
        if not ok:
            factors[name] = "insufficient"
            result.missing.append(name)
            result.reasons.append(f"{name}: {why}")
        else:
            value = float(reading.value)
            factors[name] = _range_status(value, limits)
            if factors[name] != "ok":
                result.reasons.append(
                    f"{name} is {factors[name]} ({value:g}; target {limits[0]}–{limits[1]} {unit})"
                )

    # Forecast is an early warning only; never overrides measured conditions.
    f_ok, f_value = _validate_forecast(forecast)
    result.details["forecast"] = f_value if f_ok else {"ignored": f_value}
    if f_ok:
        for name, key, limits in (
            ("temp", "temp_10m", target["t"]),
            ("rh", "rh_10m", target["rh"]),
        ):
            value = f_value.get(key)
            if value is not None and factors.get(name) == "ok":
                forecast_status = _range_status(value, limits)
                if forecast_status != "ok":
                    result.reasons.append(
                        f"Early warning: {name} may become {forecast_status} within 10 minutes."
                    )

    # DLI
    if ppfd_series:
        try:
            if ppfd_log == "daylight":
                start = settings.get("day_start", 6)
                end = settings.get("day_end", 18)
                daylight_seconds = ((end - start) % 24) * 3600
                if daylight_seconds == 0:
                    raise ValueError("invalid daylight window")
                expected = daylight_seconds
            elif ppfd_log == "24h":
                expected = 86400
            else:
                raise ValueError("ppfd_log must be '24h' or 'daylight'")
            dli = compute_dli(ppfd_series, expected_s=expected)
            dli["log_mode"] = ppfd_log
            result.details["dli"] = dli
            limits = prof.get("dli_mol")
            if not isinstance(limits, dict) or not all(k in limits for k in ("min", "max")):
                factors["light"] = "insufficient"
                result.missing.append("dli_crop_limits")
            elif not dli["complete"]:
                factors["light"] = "incomplete_day"
                result.reasons.append(
                    "DLI log is incomplete or contains rejected intervals; no final light judgement."
                )
            else:
                factors["light"] = _range_status(dli["dli_mol"], [limits["min"], limits["max"]])
                result.details["dli"]["target"] = {
                    "min": limits["min"], "max": limits["max"]
                }
                if factors["light"] != "ok":
                    result.reasons.append(
                        f"DLI is {factors['light']} ({dli['dli_mol']:.2f} mol/m²/day; "
                        f"target {limits['min']}–{limits['max']})."
                    )
        except (ValueError, TypeError, AttributeError) as exc:
            factors["light"] = "insufficient"
            result.missing.append("light")
            result.reasons.append(f"DLI unavailable: {exc}")
    else:
        factors["light"] = "insufficient"
        result.missing.append("light")
        result.reasons.append("PPFD time series is missing; Lux cannot substitute for PPFD.")

    # CO2
    co2_limits = prof.get("co2_ppm")
    if not isinstance(co2_limits, dict) or not all(k in co2_limits for k in ("min", "max")):
        factors["co2"] = "insufficient"
        result.missing.append("co2_crop_limits")
    else:
        ok, why = check_reading(
            co2, now=now, max_age_s=900, units=[PPM_UNIT], lo=0, hi=10000
        )
        if not ok:
            factors["co2"] = "insufficient"
            result.missing.append("co2")
            result.reasons.append(f"CO2: {why}")
        else:
            factors["co2"] = _range_status(float(co2.value), [co2_limits["min"], co2_limits["max"]])
            if factors["co2"] != "ok":
                result.reasons.append(
                    f"CO2 is {factors['co2']} ({float(co2.value):g} ppm; "
                    f"target {co2_limits['min']}–{co2_limits['max']} ppm)."
                )

    if soil_result is not None:
        factors["soil"] = soil_result.status
        if soil_result.status == INSUFFICIENT:
            result.missing.append("soil")
        elif soil_result.status == ADJUST:
            result.reasons.append("Soil assessment indicates an adjustment is needed.")
    else:
        factors["soil"] = "not_assessed"

    # Weather/device safety assessment.
    outside_t_ok, outside_t_why = check_reading(
        outside_t, now=now, max_age_s=1800, units=[TEMP_UNIT], lo=-20, hi=60
    )
    outside_rh_ok, outside_rh_why = check_reading(
        outside_rh, now=now, max_age_s=1800, units=[RH_UNIT], lo=0, hi=100
    )
    recommendations = []
    actions = []

    if factors.get("temp") == "high":
        if outside_t_ok and air_t is not None and float(outside_t.value) < float(air_t.value) - settings.get("min_cooling_delta_c", 1.0):
            if _usable("vent", devices):
                recommendations.append("Open ventilation: outside air is sufficiently cooler.")
                actions.append(_build_action("vent", "open", "temperature_high_outside_cooler", devices, settings, now))
            elif _usable("fan", devices) and settings.get("fan_mode") == "exhaust":
                recommendations.append("Run exhaust fan: outside air is cooler.")
                actions.append(_build_action("fan", "on", "temperature_high_exhaust", devices, settings, now))
            else:
                recommendations.append("Cooling opportunity exists, but no verified suitable actuator is available.")
        elif not outside_t_ok:
            recommendations.append(f"No cooling command: outside temperature unavailable ({outside_t_why}).")
        else:
            recommendations.append("Do not ventilate for cooling: outside air is not sufficiently cooler.")

    if factors.get("temp") == "low":
        if _usable("vent", devices) and _device_state(devices, "vent") == "open":
            recommendations.append("Close ventilation to reduce heat loss.")
            actions.append(_build_action("vent", "closed", "temperature_low", devices, settings, now))

    if factors.get("rh") == "high":
        if outside_t_ok and outside_rh_ok and air_t is not None and air_rh is not None:
            inside_w = _humidity_ratio_gkg(float(air_t.value), float(air_rh.value))
            outside_w = _humidity_ratio_gkg(float(outside_t.value), float(outside_rh.value))
            delta = settings.get("min_humidity_ratio_delta_gkg", 0.5)
            max_warmer = settings.get("rh_vent_max_outside_warmer_c", 5)
            # Never open vents for dehumidification while the measured crop-zone
            # air temperature is already below its stage/daypart target.
            inside_temp_safe = (
                factors.get("temp") in ("ok", "high")
                and float(air_t.value) >= target["t"][0]
            )
            avoids_overcool = float(outside_t.value) >= target["t"][0] - settings.get("max_vent_cooling_below_target_c", 2)
            not_overheat = float(outside_t.value) <= float(air_t.value) + max_warmer
            if outside_w <= inside_w - delta and inside_temp_safe and avoids_overcool and not_overheat and _usable("vent", devices):
                recommendations.append(
                    f"Ventilation can dehumidify: outside humidity ratio {outside_w:.2f} "
                    f"g/kg vs inside {inside_w:.2f} g/kg."
                )
                actions.append(_build_action("vent", "open", "humidity_ratio_outside_lower", devices, settings, now))
            else:
                recommendations.append(
                    "Do not ventilate for dehumidification: outside air is not sufficiently drier "
                    "or temperature interlocks would be violated."
                )
        else:
            recommendations.append(
                "No dehumidification command: valid inside/outside temperature and humidity are required."
            )

    if factors.get("co2") == "low":
        recommendations.append("CO2 is low; review ventilation timing and sensor calibration. No CO2 injection actuator is configured.")
    elif factors.get("co2") == "high":
        recommendations.append("CO2 is high; verify sensor reading and investigate source. No CO2 removal actuator is configured.")

    # Remove duplicate vent actions generated by simultaneous temp/RH conditions.
    deduped = {}
    for action in actions:
        deduped[(action["device"], action["desired_state"])] = action
    actions = list(deduped.values())

    result.data_sources = sources_of(
        air_t, air_rh, co2, outside_t, outside_rh,
        *[r for _, r in (ppfd_series or [])]
    )
    humidity_diagnostics = {}
    if factors.get("temp") in ("ok", "high") and factors.get("rh") in ("ok", "high"):
        humidity_diagnostics = {
            "inside_humidity_ratio_gkg": round(
                _humidity_ratio_gkg(float(air_t.value), float(air_rh.value)), 3
            ),
            "air_vpd_estimate_kpa": round(
                _vpd_kpa_air_estimate(float(air_t.value), float(air_rh.value)), 3
            ),
            "vpd_note": (
                "Air-temperature estimate only; leaf temperature is not measured, "
                "and no verified crop/stage VPD target is configured."
            ),
        }

    result.details.update({
        "daypart": part,
        "targets": target,
        "humidity_diagnostics": humidity_diagnostics,
        "factors": factors,
        "recommendations": recommendations,
        "commands": actions,
        "automatic_control_enabled": bool(settings.get("control_enabled", False)),
        "requires_safety_check": True,
        "profile_status": result.details.get("profile_status", "verified"),
    })

    bad = [k for k, v in factors.items() if v in ("low", "high", ADJUST)]
    if bad:
        result.status = ADJUST
        result.details["adjust"] = bad
    elif result.missing or "incomplete_day" in factors.values():
        result.status = INSUFFICIENT

    # An unverified profile can never yield a verified readiness verdict.
    if not prof.get("verified"):
        result.status = INSUFFICIENT
    result.details["readiness"] = "ready" if result.status == OK else "conditional"
    return result
