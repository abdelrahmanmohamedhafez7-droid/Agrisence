"""M3-E — Common software-only greenhouse vent decision controller (CP-02B).

Read-only decision service. It:

- Consumes the actual server-side Rule 3 assessment (frozen team registry)
  for climate evidence and target ranges.
- Validates the effective provisional simulation policy (never production).
- Validates indoor/outdoor measurement evidence AND simulation weather-safety
  evidence (explicit quality, timestamp, provenance, scope — never inferred).
- Validates internal authoritative-state projection history (timing).
- Produces a structured, non-actuating decision: desired state, hold/no-action,
  proposed movement, blocked movement, reasons, targets, hysteresis, dwell and
  transition restrictions, safety and forecast status.

It never creates commands, acknowledges movement, updates reported position or
simulates completed execution. Persistence and lifecycle are CP-03.
Manual override is enforced by the simulation service. CP04B-3A adds the
shared hazard gate; fault-lifecycle integration remains outside this layer.

Contract notes (CP-01/CP-02):
- Crop/stage/environment are NOT part of resource identity (farm/plot only);
  they are validated for eligibility and applicability before any movement
  proposal can be issued.
- Unknown reported position blocks ordinary movement authorization.
- Forecasts are early-warning only and never override measured conditions.
- A read-only simulation proposal is never a mutation authorization.
- `simulation_confirmed` is a read-only acknowledgment of the simulation lane —
  NOT proof of actual caller double opt-in for a future mutation.
- Unknown/adverse/missing weather safety evidence never reports verified
  physical safety.
- `verified_safe` remains false for ALL evidence; a simulation movement
  eligibility is an explicit simulation-only statement.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Mapping

from rules.common import Reading, Result, check_reading
from services.vent_hazard_matrix import assess_controller_hazards
from services.vent_contracts import (
    VENT_SIMULATION_POLICY_VERSION,
    VENT_ID,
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

# --- Evidence windows (explicit; not production thresholds) ------------------
INDOOR_MAX_AGE_S = 600.0
OUTDOOR_MAX_AGE_S = 1800.0
FORECAST_MAX_AGE_S = 1800.0
WEATHER_MAX_AGE_S = 1800.0

# Provenance labels distinguishing verified/declared/synthetic evidence.
# All are explicitly labeled and none is a verified physical safety claim.
READING_PROVENANCE_ALLOWED = (
    "synthetic_fixture",   # explicitly labeled simulation/test fixture
    "user_declaration",    # explicitly declared by the caller
    "provider_estimate",   # estimated by an external sensor/provider
    "station_observation", # measured at an explicit station
)

# Weather-safety scope and hazard contract (explicit, provisional, synthetic).
# The synthetic contract deliberately does NOT invent physical wind/load limits:
# hazard state is an explicit documented label — never a numeric threshold.
WEATHER_PROVENANCE_ALLOWED = (
    "synthetic_fixture",
    "user_declaration",
    "provider_estimate",
    "station_observation",
)
WEATHER_HAZARD_STATES = ("clear", "adverse", "unknown")
WEATHER_QUALITY_ALLOWED = ("ok", "good")
WEATHER_TIMESTAMP_REQUIRED = True  # explicit, fresh timestamp required for movement eligibility

# Forecast bounds (mirroring the frozen Rule 3 forecast contract).
_FORECAST_TEMP_LO, _FORECAST_TEMP_HI = -10.0, 60.0
_FORECAST_RH_LO, _FORECAST_RH_HI = 0.0, 100.0

# Humidity-ratio constants (Explicit, documented approximation consistent with the
# frozen Rule 3 artifact — not a calibrated physically verified quantity.)
_HUMIDITY_RATIO_KPA = 0.61094
_HUMIDITY_RATIO_EXP_T = 17.625
_HUMIDITY_RATIO_SIZE = 243.04
_HUMIDITY_RATIO_DEFAULT_PRESSURE_KPA = 101.325

# Provisional explicit simulation settings (documented, synthetic — never
# production thresholds). The humidity release band is a provisional simulation
# setting, not a crop-specific threshold.
PROVISIONAL_HUMIDITY_RELEASE_BAND_POINTS = 5.0

# Effective climate-control settings for the controller — read from the frozen
# profile settings with the same documented fallbacks as the frozen Rule 3 artifact.
_DEFAULT_RULE3_SETTINGS = {
    "min_cooling_delta_c": 1.0,
    "min_humidity_ratio_delta_gkg": 0.5,
    "rh_vent_max_outside_warmer_c": 5.0,
    "max_vent_cooling_below_target_c": 2.0,
}


class VentControllerError(Exception):
    """Raised on contract-level failures that must never produce a positive proposal."""


def _safe_float(value):
    """Parse a finite float or return None. Overflow/invalid input returns None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        numeric = float(value)
    except (OverflowError, ValueError, TypeError):
        return None
    if not math.isfinite(numeric):
        return None
    return numeric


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


def _source_label(reading):
    src = getattr(reading, "source", None)
    if isinstance(src, str) and src.strip():
        return src.strip().lower()
    return None


def _provenance_ok(reading, name):
    """Required-evidence provenance check (simulation boundary)."""
    if not isinstance(reading, Reading):
        return False, f"{name}: missing"
    src = _source_label(reading)
    if src not in READING_PROVENANCE_ALLOWED:
        return False, f"{name}: provenance {src!r} is not an explicitly labeled simulation context"
    return True, "ok"


def _validate_quality_when_required(reading, name):
    """Explicit quality validation for simulation-movement evidence.

    The shared check_reading() accepts quality=None, so the controller adds its
    own explicit eligibility check — never silently accepting a missing quality.
    """
    if not isinstance(reading, Reading):
        return False, f"{name}: missing"
    quality = getattr(reading, "quality", None)
    if quality not in ("ok", "good"):
        return False, f"{name}: quality {quality!r} is not explicitly acceptable"
    return True, "ok"


def _validate_indoor_reading(reading, now, name):
    """Validate indoor evidence: actual frozen Rule 3 bounds + simulation-boundary
    quality/provenance. Never weakens the inherited shared contract."""
    ok, why = check_reading(
        reading, now=now, max_age_s=INDOOR_MAX_AGE_S,
        units=["°C"] if "temp" in name else ["%RH"],
        lo=-10.0 if "temp" in name else 0.0,
        hi=60.0 if "temp" in name else 100.0,
    )
    if not ok:
        return False, why
    quality_ok, quality_why = _validate_quality_when_required(reading, name)
    if not quality_ok:
        return False, quality_why
    prov_ok, prov_why = _provenance_ok(reading, name)
    if not prov_ok:
        return False, prov_why
    return True, "ok"


def _validate_outdoor_reading(reading, now, name):
    ok, why = check_reading(
        reading, now=now, max_age_s=OUTDOOR_MAX_AGE_S,
        units=["°C"] if "temp" in name else ["%RH"],
        lo=-20.0 if "temp" in name else 0.0,
        hi=60.0 if "temp" in name else 100.0,
    )
    if not ok:
        return False, why
    quality_ok, quality_why = _validate_quality_when_required(reading, name)
    if not quality_ok:
        return False, quality_why
    prov_ok, prov_why = _provenance_ok(reading, name)
    if not prov_ok:
        return False, prov_why
    return True, "ok"


def _validate_weather_safety(weather, now, scope):
    """Validate the explicit synthetic/observed weather-safety evidence.

    Never claims physical safety. Unknown/malformed/unverified evidence is
    honestly reported as unusable — never as verified safe.

    Required for simulation movement eligibility:
    - explicit provenance (one of the documented labels; never defaulted)
    - explicit hazard_state ("clear" / "adverse" / "unknown")
    - explicit quality ("ok"/"good")
    - explicit fresh timestamp
    - explicit scope matching the request (farm/plot)
    """
    out = {
        "provided": False,
        "provenance": None,
        "hazard_state": None,
        "quality": None,
        "timestamp": None,
        "scope_match": None,
        "rain_mm": None,
        "wind_speed_m_s": None,
        "age_s": None,
        "verified_safe": False,
        "eligible_for_movement": False,
        "synthetic": False,
        "synthetic_fixture": False,
        "reason": None,
    }
    if weather is None:
        out["reason"] = "weather safety evidence was not provided"
        return out
    if not isinstance(weather, dict):
        out["provided"] = True
        out["reason"] = "weather safety evidence must be an object"
        return out
    out["provided"] = True

    # Explicit provenance — never defaulted to synthetic_fixture.
    provenance = weather.get("provenance")
    if not isinstance(provenance, str) or provenance not in WEATHER_PROVENANCE_ALLOWED:
        out["reason"] = "weather safety provenance is missing or invalid"
        return out
    out["provenance"] = provenance
    synthetic = provenance == "synthetic_fixture"
    out["synthetic"] = synthetic
    out["synthetic_fixture"] = synthetic

    # Explicit hazard state (never a numeric threshold).
    hazard_state = weather.get("hazard_state")
    if not isinstance(hazard_state, str) or hazard_state not in WEATHER_HAZARD_STATES:
        out["reason"] = "weather hazard_state must be one of 'clear', 'adverse', 'unknown'"
        return out
    out["hazard_state"] = hazard_state

    # Explicit quality.
    quality = weather.get("quality")
    if not isinstance(quality, str) or quality not in WEATHER_QUALITY_ALLOWED:
        out["reason"] = "weather quality must be 'ok' or 'good'"
        return out
    out["quality"] = quality

    # Explicit, fresh timestamp.
    ts = weather.get("timestamp")
    if ts is None:
        out["reason"] = "weather safety timestamp is missing"
        return out
    try:
        parsed = validate_timestamp(ts, "weather_safety.timestamp")
        age = (now.astimezone(timezone.utc) - parsed.astimezone(timezone.utc)).total_seconds()
        if age < 0:
            out["reason"] = "weather safety evidence is in the future"
            return out
        if age > WEATHER_MAX_AGE_S:
            out["reason"] = "weather safety evidence is stale"
            return out
        out["timestamp"] = parsed.isoformat()
        out["age_s"] = age
    except VentContractError as exc:
        out["reason"] = f"weather safety timestamp: {exc}"
        return out

    # Scope must match the request (never inferred from the request alone).
    wscope = weather.get("scope")
    try:
        wsrc = None
        if isinstance(wscope, dict):
            wsrc = validate_scope(wscope.get("farm"), wscope.get("plot"))
        else:
            out["reason"] = "weather safety scope is required (farm/plot matching the request)"
            return out
    except VentContractError as exc:
        out["reason"] = f"weather safety scope is invalid: {exc}"
        return out
    out["scope_match"] = bool(wsrc["farm"] == scope["farm"] and wsrc["plot"] == scope["plot"])
    if not out["scope_match"]:
        out["reason"] = "weather safety scope does not match the request"
        return out

    # Optional structured diagnostics (overflow-guarded).
    if "wind_speed_m_s" in weather and weather.get("wind_speed_m_s") is not None:
        ws = _safe_float(weather.get("wind_speed_m_s"))
        if ws is None or ws < 0 or ws > 200.0:
            out["reason"] = "wind_speed_m_s must be a finite number in [0, 200]"
            return out
        out["wind_speed_m_s"] = ws
    if "rain_mm" in weather and weather.get("rain_mm") is not None:
        rr = _safe_float(weather.get("rain_mm"))
        if rr is None or rr < 0 or rr > 1000.0:
            out["reason"] = "rain_mm must be a finite number in [0, 1000]"
            return out
        out["rain_mm"] = rr

    # Eligibility: clear + ok quality + fresh timestamp + scope match.
    eligibility = bool(hazard_state == "clear")
    out["eligible_for_movement"] = eligibility
    if eligibility:
        out["reason"] = (
            "synthetic fixture — simulation movement eligibility only; not verified physical safety"
            if synthetic else
            "explicit declaration — simulation movement eligibility only; not verified physical safety"
        )
    elif hazard_state == "adverse":
        out["reason"] = "weather hazard state is 'adverse' — movement blocked"
    else:
        out["reason"] = "weather hazard state is 'unknown' — movement blocked"
    out["verified_safe"] = False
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
        tv = _safe_float(t)
        if tv is None or not (_FORECAST_TEMP_LO <= tv <= _FORECAST_TEMP_HI):
            problems.append("temp_10m out of range or invalid")
        else:
            cleaned["temp_10m"] = tv
    if r is not None:
        rv = _safe_float(r)
        if rv is None or not (_FORECAST_RH_LO <= rv <= _FORECAST_RH_HI):
            problems.append("rh_10m out of range or invalid")
        else:
            cleaned["rh_10m"] = rv
    if problems:
        return {"available": False, "note": "; ".join(problems), "temp_10m": None, "rh_10m": None}
    if not cleaned:
        return {"available": False, "note": "forecast contains no usable values", "temp_10m": None, "rh_10m": None}
    cleaned["available"] = True
    cleaned["note"] = ("early warning only; never overrides measured conditions; never authorizes movement")
    return cleaned


def _position_trust_contradictions(*, state, quality, active_command,
                                   active_operations, awaiting_reconciliation,
                                   active_command_stale,
                                   initialization_confirmed,
                                   last_transition_at,
                                   last_command_attempt_at=None,
                                   now=None):
    """Shared fact-check for a position_trusted=True claim (CP04A entry 1).

    SINGLE source of truth used by BOTH projection validation (malformed
    input rejected before evaluation) and the trusted-vs-historical
    distinction (every evaluation return path): a contradictory or
    malformed projection — including SIMULTANEOUS active_operations with
    no singular active_command — can never emit a trusted current
    position. Pre-movement acknowledgments (awaiting_ack/acknowledged,
    non-overdue) do NOT contradict a trusted position. Returns the list
    of contradiction strings; an empty list means the claim is supported.
    """
    problems = []
    if state not in ("open", "closed"):
        problems.append(f"reported_state={state!r}")
    if quality != "ok":
        problems.append(f"reported_quality={quality!r}")
    if isinstance(active_command, dict):
        if active_command.get("status") not in ("awaiting_ack", "acknowledged"):
            problems.append(
                f"active_command status={active_command.get('status')!r}")
    elif active_command is not None:
        problems.append(f"active_command status={active_command!r}")
    if active_operations is not None and not isinstance(active_operations, list):
        problems.append("active_operations malformed")
    else:
        for op in (active_operations or []):
            status = op.get("status") if isinstance(op, dict) else None
            if status not in ("awaiting_ack", "acknowledged"):
                problems.append("unresolved in-flight active_operations")
                break
    if awaiting_reconciliation or active_command_stale:
        problems.append("awaiting reconciliation (overdue operation)")
    if not initialization_confirmed and last_transition_at is None:
        problems.append("no confirmed position history")
    for field, value in (("last_transition_at", last_transition_at),
                         ("last_command_attempt_at", last_command_attempt_at)):
        if value is None:
            continue
        try:
            parsed = validate_timestamp(value, field)
        except VentContractError:
            problems.append(f"{field} malformed")
            continue
        if (now is not None
                and parsed.astimezone(timezone.utc) > now.astimezone(timezone.utc)):
            problems.append(f"{field} is in the future")
    return problems


def _validate_reported_projection(projection, now):
    """Validate the internal authoritative-state projection.

    Never guessed. Requires a valid reported state and quality, plus either
    authoritative transition history (last_transition_at) or an explicit
    initialization marker. Active command blocks ordinary movement.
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
    initialization_confirmed = projection.get("initialization_confirmed")
    if initialization_confirmed is not None and not isinstance(initialization_confirmed, bool):
        return None, {"reason": "initialization_confirmed must be a boolean when provided", "blocked": True}
    initialization_confirmed = bool(initialization_confirmed)
    if last_at is not None:
        try:
            parsed = validate_timestamp(last_at, "last_transition_at")
            if parsed.astimezone(timezone.utc) > now.astimezone(timezone.utc):
                return None, {"reason": "last_transition_at is in the future", "blocked": True}
            last_at = parsed
        except VentContractError as exc:
            return None, {"reason": str(exc), "blocked": True}
    elif not initialization_confirmed:
        # Known reported state without transition history or an explicit
        # initialization marker must not silently satisfy dwell/anti-chatter.
        return {
            "reported_state": state,
            "reported_quality": quality,
            "last_transition_at": None,
            "initialization_confirmed": False,
            "active_command": None,
            "awaiting_reconciliation": False,
            "active_command_stale": False,
            "last_command_attempt_at": None,
            "state_age_s": None,
        }, {"reason": "transition history is missing (last_transition_at not provided and initialization_confirmed not set)",
             "blocked": False, "missing_history": True}
    attempt_raw = projection.get("last_command_attempt_at")
    attempt_at = None
    if attempt_raw is not None:
        try:
            attempt_at = validate_timestamp(attempt_raw, "last_command_attempt_at")
            if attempt_at.astimezone(timezone.utc) > now.astimezone(timezone.utc):
                return None, {"reason": "last_command_attempt_at is in the future", "blocked": True}
        except VentContractError as exc:
            return None, {"reason": str(exc), "blocked": True}
    awaiting_reconciliation = projection.get("awaiting_reconciliation")
    active_command_stale = projection.get("active_command_stale")
    for label, value in (("awaiting_reconciliation", awaiting_reconciliation),
                         ("active_command_stale", active_command_stale)):
        if value is not None and not isinstance(value, bool):
            return None, {"reason": f"{label} must be a boolean when provided", "blocked": True}
    awaiting_reconciliation = bool(awaiting_reconciliation or active_command_stale)
    reasons_in = projection.get("active_ventilation_reasons")
    if reasons_in is None:
        reasons_normalized = None
    elif isinstance(reasons_in, list) and all(isinstance(r, str) for r in reasons_in):
        unsupported = [r for r in reasons_in if r not in ("temperature_cooling", "humidity_dehumidification")]
        if unsupported:
            return None, {"reason": f"active_ventilation_reasons contains unsupported reasons: {unsupported!r}", "blocked": True}
        reasons_normalized = sorted(set(reasons_in))
    else:
        return None, {"reason": "active_ventilation_reasons must be a list of strings", "blocked": True}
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
        if not isinstance(active_identity["command_id"], str) or not active_identity["command_id"].strip():
            return None, {"reason": "active_command.command_id must be a non-empty string", "blocked": True}
        active_identity["status"] = active.get("status")
    # Unresolved operation list (CP03C-B review B-R2): group projections can
    # carry active operations on BOTH windows while the singular
    # active_command collapses to None — the list keeps the interlock.
    active_ops = projection.get("active_operations")
    if active_ops is None:
        active_ops_list = []
    elif isinstance(active_ops, list) and all(isinstance(o, dict) for o in active_ops):
        active_ops_list = active_ops
    else:
        return None, {"reason": "active_operations must be a list of objects", "blocked": True}
    # Position-trust input (CP03C-B review B-R2): must be a boolean when
    # the service supplies it; contradictions are REJECTED below, never
    # silently consumed.
    position_trusted = projection.get("position_trusted")
    if position_trusted is not None and not isinstance(position_trusted, bool):
        return None, {"reason": "position_trusted must be a boolean when provided", "blocked": True}
    blocked_reason = None
    if state == "unknown" or quality in ("unknown", "uncertain"):
        blocked_reason = f"reported state is {state} (quality {quality}) — not safe to authorize movement"
    if active_identity is not None:
        blocked_reason = "an active simulated operation is in progress"
    if blocked_reason is None and active_ops_list:
        blocked_reason = "an active simulated operation is in progress"
    # --- Contradictory internal position-trust projections are rejected.
    # A trusted CURRENT position cannot coexist with an unknown/uncertain
    # position, an unresolved (in-flight or overdue) movement, or missing
    # confirmation history. Pre-movement pending acknowledgements
    # (awaiting_ack/acknowledged, non-overdue) legitimately coexist with a
    # trusted position and are NOT contradictory.
    if position_trusted is True:
        # Consolidated through the shared contradiction helper (CP04A
        # entry 1): validation and the trusted-vs-historical distinction
        # can never disagree about which facts contradict a trust claim.
        contradictions = _position_trust_contradictions(
            state=state, quality=quality, active_command=active_identity,
            active_operations=active_ops_list,
            awaiting_reconciliation=awaiting_reconciliation,
            active_command_stale=bool(active_command_stale),
            initialization_confirmed=initialization_confirmed,
            last_transition_at=last_at,
            last_command_attempt_at=attempt_at, now=now)
        if contradictions:
            return None, {
                "reason": "contradictory position-trust projection: "
                          + "; ".join(contradictions)
                          + " — a trusted position cannot coexist with these facts",
                "blocked": True,
            }
    return {
        "reported_state": state,
        "reported_quality": quality,
        "last_transition_at": last_at,
        "initialization_confirmed": initialization_confirmed,
        "active_command": active_identity,
        "active_operations": active_ops_list,
        "awaiting_reconciliation": awaiting_reconciliation,
        "active_command_stale": bool(active_command_stale),
        "last_command_attempt_at": attempt_at,
        "active_ventilation_reasons": reasons_normalized,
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
    except (TypeError, ValueError, OverflowError):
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


def _rule3_settings(data):
    """Effective climate-control settings for the controller.

    Read from the same frozen profile as the frozen Rule 3 artifact, with the
    same documented fallbacks. Validation is honest — never silently defaulting
    missing effective settings. Invalid values → blocked.
    """
    raw = ((data or {}).get("settings", {}) or {}).get("rule3", {}) or {}
    out = {}
    for key, default in _DEFAULT_RULE3_SETTINGS.items():
        value = raw.get(key, default)
        v = _safe_float(value)
        if v is None or v < 0:
            return None, f"effective Rule 3 setting '{key}' is invalid ({value!r})"
        out[key] = v
    return out, None


def _rule3_result(crop, stage, local_dt, air_t, air_rh, outside_t, outside_rh, forecast,
                  now, ppfd_series=None, co2=None, soil_result=None, light_conversion_info=None,
                  profile_file=None):
    """Invoke the actual frozen server-side Rule 3 assessment.

    Returns the assess_greenhouse result. Failures are propagated as typed
    exceptions (never silently swallowed); the decision builder maps them to
    explicit insufficient-data outcomes.
    """
    from rules.backend_adapter import assess_greenhouse
    kwargs = {}
    if profile_file is not None:
        kwargs["profile_file"] = str(profile_file)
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
        **kwargs,
    )


def _validate_rule3_payload(rule3_result):
    """Validate an internal service-supplied Rule 3 payload.

    Never trusts caller claims; requires the minimal structured shape.
    """
    if isinstance(rule3_result, Result):
        rule3_dict = rule3_result.to_dict()
    elif isinstance(rule3_result, dict):
        rule3_dict = rule3_result
    else:
        raise VentControllerError("rule3_result must be a Result or dict")
    if "status" not in rule3_dict:
        raise VentControllerError("rule3_result is missing 'status'")
    details = rule3_dict.get("details")
    if not isinstance(details, dict):
        raise VentControllerError("rule3_result is missing 'details'")
    targets = details.get("targets")
    factors = details.get("factors")
    if not isinstance(targets, dict):
        raise VentControllerError("rule3_result is missing details.targets")
    tt = targets.get("t")
    rhh = targets.get("rh")
    if not (isinstance(tt, list) and len(tt) == 2 and isinstance(rhh, list) and len(rhh) == 2):
        raise VentControllerError("rule3_result targets must contain t and rh [lo, hi] pairs")
    if not isinstance(factors, dict):
        raise VentControllerError("rule3_result is missing details.factors")
    return rule3_dict


def build_effective_policy(crop_profile_targets, override_policy=None, *, climate_settings=None):
    """Compose the effective provisional policy for an active decision.

    Thresholds (open/close temperature) come from the actual server-side Rule 3
    targets; timing/hysteresis/deadlines come from documented provisional
    defaults (or an explicit validated override).
    """
    base = default_vent_policy()
    if crop_profile_targets is None:
        raise VentControllerError("insufficient crop profile target for effective policy")
    t = crop_profile_targets["t"]
    try:
        open_t = float(t[1])
        close_t = float(t[0])
    except (TypeError, ValueError, OverflowError) as exc:
        raise VentControllerError("profile target is not a finite pair") from exc
    if not (math.isfinite(open_t) and math.isfinite(close_t)):
        raise VentControllerError("profile target must be finite")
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
        # Thresholds must NOT be overridden by the caller; profile targets win.
        policy["open_temperature_c"] = open_t
        policy["close_temperature_c"] = close_t
    out = validate_policy(policy)
    return out


def _base_decision(*, resource_key, scope, crop, stage, environment, reference_now):
    return {
        "schema_version": "1.0.0",
        "controller_version": VENT_CONTROLLER_VERSION,
        "resource_key": resource_key,
        "scope": {**{"farm": scope["farm"], "plot": scope["plot"]},
                  **({"window": scope["window"]} if "window" in scope else {})},
        "crop": crop,
        "stage": stage,
        "environment": environment,
        "vent_id": VENT_ID,
        "control_enabled": False,
        "simulation": True,
        "simulation_confirmed": True,
        "simulation_confirmed_note": "read-only acknowledgment of the simulation lane; not a mutation authorization or a caller double opt-in",
        "reference_now": reference_now.isoformat() if isinstance(reference_now, datetime) else None,
        "rule3_assessment": None,
        "rule3_status": None,
        "rule3_missing": [],
        "rule3_reasons": [],
        "rule3_targets": None,
        "rule3_factors": {},
        "rule3_forecast": None,
        "humidity_demand": False,
        "temperature_demand": False,
        "advisory_recommendation": None,
        "hold": False,
        "active_ventilation_reasons": [],
        "hysteresis": {"band_c": None, "in_band": False, "boundary": None, "humidity_release_band_points": None, "humidity_in_band": False},
        "dwell_transition": {
            "min_open_dwell_s": None, "min_closed_dwell_s": None,
            "min_transition_interval_s": None, "anti_chatter_interval_s": None,
            "last_transition_elapsed_s": None, "initialization_confirmed": None,
            "missing_transition_history": False, "blocked_reason": None,
        },
        "missing": [],
        "measurement_safety": {
            "indoor": {"temp_ok": False, "rh_ok": False, "temp_value_c": None, "rh_value_pct": None, "temp_provenance": None, "rh_provenance": None},
            "outdoor": {"temp_present": False, "rh_present": False, "temp_ok": None, "rh_ok": None, "temp_value_c": None, "rh_value_pct": None},
            "weather_safety": {
                "provided": False, "provenance": None, "hazard_state": None, "quality": None,
                "timestamp": None, "age_s": None, "scope_match": None,
                "rain_mm": None, "wind_speed_m_s": None,
                "verified_safe": False, "eligible_for_movement": False,
                "synthetic": False, "synthetic_fixture": False,
                "reason": "not evaluated",
            },
        },
        "safety_gating": {
            "temperature_interior": False, "humidity_interior": False,
            "outdoor_temp": None, "outdoor_rh": None,
            "weather_safety_verified": False, "weather_movement_eligibility": False,
            "forecast_available": False,
            "transition_history_available": False,
            "provisional_force_from_rule3": False,
        },
        "forecast": {"available": False, "note": None, "temp_10m": None, "rh_10m": None,
                     "early_warning_only": True, "never_overrides_measured_conditions": True},
        "humidity_diagnostics": {"inside_humidity_ratio_gkg": None, "outside_humidity_ratio_gkg": None,
                                 "delta_gkg": None, "min_delta_gkg": None,
                                 "approximation": "buck-like saturation estimate (Rule 3-consistent); not calibrated"},
        "current_reported_state": None,
        "active_command": None,
        "estimated_position_state": None,
        # Position distinction (CP03C-A review): explicit separation of a
        # TRUSTED CURRENT position from the HISTORICAL reported position.
        # Defaults = no trusted position and nothing evaluated yet; set by
        # _apply_position_distinction on every evaluation path.
        "position_trusted": False,
        "trusted_current_position": None,
        "historical_reported_position": None,
        "position_distinction": "position_not_evaluated",
        "no_physical_commands": True,
        "unsafe": True,
        "safe_to_move": False,
        "assessment_status": "insufficient_data",
        "desired_state": None,
        "desired_state_status": "unavailable",
        "status": "blocked",
        "proposed_movement": None,
        "reasons": [],
        # CP04A hard-safety verdict: None/[] until the full path evaluates
        # it (early returns never claim a safety verdict); manual override
        # authorization requires an explicit False.
        "safety_blocked": None,
        "safety_reasons": [],
    }


def _integrate_hazard_assessment(decision):
    """Narrow one validated controller result using the shared hazard matrix.

    There are only two supported logical positions. With a trusted position,
    any actual movement necessarily targets the opposite position; therefore
    when a supported protective preference is already satisfied, the single
    scalar hard-safety verdict also blocks a manual move away from it. No
    operation, fault lifecycle or physical-communication claim is made here.
    """
    hazard = assess_controller_hazards(decision)
    gate = list(hazard["movement_gate_reasons"])
    preferred = hazard["preferred_protective_position"]
    position = hazard["confirmed_reported_position"]
    if preferred is not None and preferred == position:
        gate.append("movement away from the supported protective position is not authorized")
    gate = list(dict.fromkeys(gate))

    # Early returns retain their unavailable verdict (None); a manual caller
    # already requires an explicit False. Never manufacture a safety verdict.
    if decision.get("safety_blocked") is not None and gate:
        decision["safety_blocked"] = True
        decision["safety_reasons"] = list(dict.fromkeys(decision.get("safety_reasons", []) + gate))
    if (decision.get("status") in ("recommend_open", "recommend_close")
            and (gate or decision.get("safety_blocked") is not False)):
        decision["status"] = "blocked"
        decision["desired_state"] = None
        decision["desired_state_status"] = "unavailable"
        decision["proposed_movement"] = None
        decision["hold"] = False
        decision["safe_to_move"] = False
        decision["unsafe"] = True
        decision["assessment_status"] = "insufficient_data"
        decision["reasons"] = list(dict.fromkeys(decision.get("reasons", []) + gate
                                                  + decision.get("safety_reasons", [])))
    elif hazard["conflicting_requirements"]:
        decision["status"] = "blocked"
        decision["hold"] = False
        decision["safe_to_move"] = False
        decision["unsafe"] = True
        decision["assessment_status"] = "insufficient_data"
        decision["reasons"] = list(dict.fromkeys(decision.get("reasons", []) + gate))
    decision["hazard_assessment"] = hazard
    decision["preferred_protective_position"] = preferred
    decision["confirmed_reported_position"] = position
    proposal = decision.get("proposed_movement")
    decision["authorized_movement"] = dict(proposal) if isinstance(proposal, dict) else None
    return decision


def _default_output_fields(decision, *, status="blocked", desired=None, reasons=None,
                           missing=None, safe_to_move=False, advisory=None):
    decision["status"] = status
    decision["desired_state"] = desired
    decision["desired_state_status"] = "available" if desired else "unavailable"
    decision["proposed_movement"] = None
    decision["advisory_recommendation"] = advisory
    decision["hold"] = status == "hold"
    decision["reasons"] = list(reasons or [])
    decision["missing"] = list(missing or [])
    decision["safe_to_move"] = bool(safe_to_move)
    decision["unsafe"] = status == "blocked"
    return _integrate_hazard_assessment(decision)



def _advisory_target(vent_currently_open, heat_loss_active, temp_demand_active, humidity_demand_active):
    """Advisory climate-demand recommendation when movement is not eligible."""
    if not (temp_demand_active or humidity_demand_active or (heat_loss_active and vent_currently_open)):
        return None
    if vent_currently_open and heat_loss_active:
        return {"to": "closed",
                "reason": "climate demand exists (advisory only — movement not eligible)",
                "eligible": False}
    return {"to": "open",
            "reason": "climate demand exists (advisory only — movement not eligible)",
            "eligible": False}


def _trust_claim_supported(reported_state, *, raw_state, raw_quality,
                           active_command, active_operations=None,
                           awaiting_reconciliation, active_command_stale,
                           now=None):
    """Cross-check a raw position_trusted=True claim against the facts.

    Delegates to the shared contradiction helper (CP04A entry 1) so this
    guard and projection validation can never disagree: contradictory or
    malformed projections (unknown/uncertain position, in-flight or
    overdue movement — INCLUDING simultaneous active_operations with no
    singular active_command — missing confirmation history,
    unparseable/future timestamps) fail closed so no trusted current
    position is ever emitted for them. Pre-movement acknowledgments
    (awaiting_ack/acknowledged, non-overdue) legitimately support a
    trusted position.
    """
    return not _position_trust_contradictions(
        state=raw_state, quality=raw_quality, active_command=active_command,
        active_operations=active_operations,
        awaiting_reconciliation=awaiting_reconciliation,
        active_command_stale=active_command_stale,
        initialization_confirmed=bool(
            reported_state.get("initialization_confirmed")),
        last_transition_at=reported_state.get("last_transition_at"),
        last_command_attempt_at=reported_state.get("last_command_attempt_at"),
        now=now)


def _apply_position_distinction(decision, reported_state, *, now=None):
    """Explicit trusted-current vs historical-reported position context.

    CP03C-A review finding 2: evaluation results must explicitly distinguish
    a TRUSTED CURRENT position from the HISTORICAL reported position while
    movement is unresolved or an evidenced expiry is pending — the historical
    reported position is never silently presented as trusted current truth.

    Reads ONLY the internal service projection (never caller claims); sets
    four additive output fields and touches nothing else: no gates, no
    status, no authorization, no movement-start revalidation semantics.
    A raw trust claim over contradictory or malformed facts is never
    emitted as a trusted current position (historical evidence survives);
    this runs before every early return, so early-return paths inherit the
    same guarantee (CP03C-B closure finding 2).
    """
    if not isinstance(reported_state, dict):
        # No projection supplied: the _base_decision defaults stand
        # (position_trusted False, distinction "position_not_evaluated").
        return
    raw_state = reported_state.get("reported_state")
    raw_quality = reported_state.get("reported_quality", "unknown")
    active_command = reported_state.get("active_command")
    raw_active_operations = reported_state.get("active_operations")
    active_operations = (raw_active_operations
                         if isinstance(raw_active_operations, list) else [])
    # Simultaneous unresolved operations with NO singular active_command
    # (both windows in flight) are unresolved movement for derivation and
    # labeling alike (CP04A entry 1).
    ops_unresolved = any(
        not isinstance(op, dict)
        or op.get("status") not in ("awaiting_ack", "acknowledged")
        for op in active_operations
    )
    awaiting_reconciliation = bool(reported_state.get("awaiting_reconciliation"))
    active_command_stale = bool(reported_state.get("active_command_stale"))

    # Trust: the server-computed flag when supplied (service projections
    # always carry it: position known AND no unresolved movement AND no
    # pending expiry) — but only after the claim is cross-checked against
    # the facts; otherwise the conservative rules recomputed here so
    # direct controller callers get the same semantics.
    trusted = reported_state.get("position_trusted")
    if not isinstance(trusted, bool):
        position_known = raw_state in ("open", "closed") and raw_quality == "ok"
        if isinstance(active_command, dict):
            # Pre-movement pending states (awaiting_ack/acknowledged) are
            # not unresolved movement; any other command status
            # (moving/result_pending/unknown) is.
            unresolved_movement = (
                active_command.get("status") not in ("awaiting_ack", "acknowledged")
            )
        else:
            unresolved_movement = active_command is not None
        unresolved_movement = unresolved_movement or ops_unresolved
        trusted = (
            position_known
            and not unresolved_movement
            and not awaiting_reconciliation
            and not active_command_stale
        )
    elif trusted and not _trust_claim_supported(
            reported_state, raw_state=raw_state, raw_quality=raw_quality,
            active_command=active_command, active_operations=active_operations,
            awaiting_reconciliation=awaiting_reconciliation,
            active_command_stale=active_command_stale, now=now):
        # Contradictory or malformed raw claim: fail closed (never a
        # trusted current position) while historical evidence below is
        # preserved untouched.
        trusted = False

    # Historical reported position: the last confirmed persisted position;
    # direct callers that omit the history marker fall back to the known
    # reported position (still historical, never claimed current).
    historical = reported_state.get("last_confirmed_reported_state")
    if historical is None and raw_state in ("open", "closed"):
        historical = raw_state

    if trusted:
        distinction = "trusted_current_position"
        current = raw_state if raw_state in ("open", "closed") else None
    else:
        current = None
        if awaiting_reconciliation or active_command_stale:
            # Evidenced deadline pending reconciliation — position is not
            # trusted until the server reconciles it.
            distinction = "historical_only_pending_expiry"
        elif active_command is not None or ops_unresolved:
            # Commanded movement unresolved (moving/result_pending) — the
            # reported position is pre-movement history, not current truth.
            distinction = "historical_only_unresolved_movement"
        elif historical is not None:
            # Position unknown/unconfirmed (e.g., post-movement failure).
            distinction = "historical_only_position_unconfirmed"
        else:
            distinction = "position_unconfirmed"

    decision["position_trusted"] = bool(trusted)
    decision["trusted_current_position"] = current
    decision["historical_reported_position"] = historical
    decision["position_distinction"] = distinction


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
    window=None,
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
    - air_t/air_rh: Reading objects (explicit simulation-context provenance).
    - outside_t/outside_rh: optional Reading objects (required for movement).
    - forecast: optional normalized dict (early-warning only).
    - weather_safety: optional explicit synthetic/observed context.
    - reported_state: INTERNAL service input — internal authoritative-state
      projection ({reported_state, reported_quality, last_transition_at,
      initialization_confirmed, active_command}). Never a public caller-authoritative
      approval or position claim.
    - policy: INTERNAL service input — explicit effective policy override (timing
      only; thresholds always come from the validated server-side Rule 3 target).
    - farm/plot: scope (legacy-unscoped allowed).
    - window: optional explicit window target ('a'/'b'/'legacy'); absent for
      legacy/aggregate evaluations. Identity only — the demand (Rule 3) is
      shared greenhouse demand and is never duplicated per window.
    - reference_now: injected deterministic clock; default is the real clock.
    - rule3_result: INTERNAL service input — pre-computed frozen registry result;
      the controller invokes it when not supplied. Never a public approval claim.
    - profile_data/profile_file: INTERNAL service input — consistency evidence.
      PROFILEING IS INTERNAL; never a public configuration/approval mechanism.
    """
    from preprocessing.feature_compatibility import guard_consumer_evidence
    guard_consumer_evidence('ventilation', crop=crop, stage=stage, local_dt=local_dt,
                            air_t=air_t, air_rh=air_rh, environment=environment,
                            outside_t=outside_t, outside_rh=outside_rh, forecast=forecast,
                            weather_safety=weather_safety, reported_state=reported_state, policy=policy,
                            farm=farm, plot=plot, window=window, reference_now=reference_now,
                            rule3_result=rule3_result, co2=co2, ppfd_series=ppfd_series,
                            soil_result=soil_result, light_conversion_info=light_conversion_info,
                            ppfd_log=ppfd_log, profile_data=profile_data, profile_file=profile_file)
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

    scope = validate_scope(farm, plot, window)
    resource_key = vent_resource_key(scope["farm"], scope["plot"],
                                     scope.get("window"))

    decision = _base_decision(resource_key=resource_key, scope=scope, crop=crop, stage=stage,
                              environment=environment, reference_now=reference_now)

    # Position distinction (CP03C-A review finding 2): computed BEFORE any
    # early return so every evaluation result — blocked or full — explicitly
    # separates trusted current position from historical reported position.
    # The authoritative clock lets the cross-check reject future/malformed
    # trust claims even on early-return paths (CP03C-B closure finding 2).
    _apply_position_distinction(decision, reported_state, now=reference_now)

    # Eligibility/applicability (never identity)
    try:
        data = profile_data
        if data is None:
            data = _load_profile_data(profile_file)
        eligibility, eligibility_error = _validate_crop_stage(data, crop, stage, environment)
    except Exception as exc:
        return _default_output_fields(decision,
                                      status="blocked",
                                      reasons=[f"profile/assessment unavailable: {exc}"],
                                      missing=["crop_profile_load_failed"],
                                      safe_to_move=False)

    if eligibility is None:
        eligibility_error = str(eligibility_error)
        return _default_output_fields(decision,
                                      status="blocked",
                                      reasons=[eligibility_error],
                                      missing=["crop_or_stage"],
                                      safe_to_move=False)

    # --- Effective Rule 3 settings (from the frozen profile) -------------------
    effective_settings, settings_error = _rule3_settings(data)
    if effective_settings is None:
        return _default_output_fields(decision,
                                      status="blocked",
                                      reasons=[settings_error],
                                      missing=["effective_rule3_settings"],
                                      safe_to_move=False)

    # --- Rule 3 actual server-side assessment (frozen registry) ----------------
    try:
        if rule3_result is None:
            rule3_result = _rule3_result(
                eligibility["crop_key"], stage, local_dt_parsed, air_t, air_rh,
                outside_t, outside_rh, forecast, reference_now,
                ppfd_series=ppfd_series, co2=co2, soil_result=soil_result,
                light_conversion_info=light_conversion_info,
                profile_file=profile_file,
            )
            is_actual_registry = True
        else:
            is_actual_registry = False
        rule3_dict = _validate_rule3_payload(rule3_result)
        decision["rule3_assessment"] = "frozen_registry_rule3" if is_actual_registry else "internal_service_rule3_payload"
        decision["rule3_status"] = rule3_dict.get("status", "insufficient_data")
        decision["rule3_missing"] = list(rule3_dict.get("missing", []))
        decision["rule3_reasons"] = list(rule3_dict.get("reasons", []))
        decision["rule3_factors"] = dict(rule3_dict.get("details", {}).get("factors", {}))
        decision["rule3_targets"] = rule3_dict.get("details", {}).get("targets")
        decision["rule3_forecast"] = rule3_dict.get("details", {}).get("forecast")
    except Exception as exc:
        return _default_output_fields(decision,
                                      status="blocked",
                                      reasons=[f"actual Rule 3 assessment failed: {exc}"],
                                      missing=["rule3_assessment"],
                                      safe_to_move=False)

    rule3_targets = decision["rule3_targets"]
    rule3_factors = decision["rule3_factors"]
    if not isinstance(rule3_targets, dict):
        return _default_output_fields(decision,
                                      status="blocked",
                                      reasons=["rule3_result is malformed (missing details.targets)"],
                                      missing=["rule3_targets"],
                                      safe_to_move=False)

    # --- Eligibility/applicability of daypart + target (local cross-check vs
    # the actual Rule 3 targets) -----------------------------------------------
    stage_air = eligibility["stage_air"]
    local_targets = _profile_targets_for_daypart(stage_air, local_dt_parsed)
    if local_targets is None:
        return _default_output_fields(decision,
                                      status="blocked",
                                      reasons=["crop/stage target is missing or malformed for the daypart"],
                                      missing=["crop_stage_daypart_target"],
                                      safe_to_move=False)

    if (local_targets["t"][0] != float(rule3_targets.get("t", [None, None])[0])
            or local_targets["t"][1] != float(rule3_targets.get("t", [None, None])[1])):
        return _default_output_fields(decision,
                                      status="blocked",
                                      reasons=["inconsistent Rule 3 context: local profile targets differ from the actual Rule 3 targets — refusing to authorize"],
                                      missing=["rule3_targets_inconsistent"],
                                      safe_to_move=False)

    # --- Effective policy (thresholds from actual Rule 3 targets) --------------
    effective_policy = None
    try:
        effective_policy = build_effective_policy(rule3_targets, override_policy=policy,
                                                  climate_settings=effective_settings)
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
        return _default_output_fields(decision,
                                      status="blocked",
                                      reasons=[f"effective policy invalid: {exc}"],
                                      missing=["effective_policy"],
                                      safe_to_move=False)

    # --- Measurements: indoor evidence ----------------------------------------
    indoor_temp_ok, indoor_temp_why = _validate_indoor_reading(air_t, reference_now, "temp")
    indoor_rh_ok, indoor_rh_why = _validate_indoor_reading(air_rh, reference_now, "rh")
    indoor_temp_value = _safe_float(air_t.value) if indoor_temp_ok else None
    indoor_rh_value = _safe_float(air_rh.value) if indoor_rh_ok else None
    missing = []
    reasons = []
    if not indoor_temp_ok:
        missing.append("indoor_temperature")
        reasons.append(f"indoor temperature: {indoor_temp_why}")
    if not indoor_rh_ok:
        missing.append("indoor_humidity")
        reasons.append(f"indoor humidity: {indoor_rh_why}")

    # --- Outdoor evidence ------------------------------------------------------
    outside_temp_ok, outside_temp_why = (True, "ok"), ""
    outside_rh_ok, outside_rh_why = (True, "ok"), ""
    if outside_t is not None:
        outside_temp_ok, outside_temp_why = _validate_outdoor_reading(outside_t, reference_now, "temp")
    if outside_rh is not None:
        outside_rh_ok, outside_rh_why = _validate_outdoor_reading(outside_rh, reference_now, "rh")
    outside_t_value = _safe_float(outside_t.value) if (outside_t is not None and outside_temp_ok) else None
    outside_rh_value = _safe_float(outside_rh.value) if (outside_rh is not None and outside_rh_ok) else None
    if outside_t is not None and not outside_temp_ok:
        missing.append("outdoor_temperature")
        reasons.append(f"outdoor temperature: {outside_temp_why}")
    if outside_rh is not None and not outside_rh_ok:
        missing.append("outdoor_humidity")
        reasons.append(f"outdoor humidity: {outside_rh_why}")

    # --- Weather safety (explicit, never defaults) -----------------------------
    weather = _validate_weather_safety(weather_safety, reference_now, scope)

    # --- Forecast (early-warning only) -----------------------------------------
    forecast_outcome = _validate_forecast(forecast)

    # --- Reported-state projection -------------------------------------------
    projection, projection_block = _validate_reported_projection(reported_state, reference_now)
    if projection is not None:
        decision["current_reported_state"] = projection
        decision["active_command"] = projection.get("active_command")
        decision["estimated_position_state"] = projection.get("reported_state")

    # Indoor/temperature-factor status from Rule 3 (actual server-side assessment).
    temp_factor = rule3_factors.get("temp")
    rh_factor = rule3_factors.get("rh")

    t_lo, t_hi = rule3_targets["t"][0], rule3_targets["t"][1]
    rh_lo, rh_hi = rule3_targets["rh"][0], rule3_targets["rh"][1]
    band = effective_policy["hysteresis_band_c"]
    open_t = effective_policy["open_temperature_c"]
    close_t = effective_policy["close_temperature_c"]
    humidity_band_points = PROVISIONAL_HUMIDITY_RELEASE_BAND_POINTS

    # Provenance-on-required-evidence gate: indoor evidence must be valid per
    # actual Rule 3 (not the controller alone) — a temperature Rule 3 rejected
    # must never produce positive movement.
    rule3_temp_rejected = (temp_factor in ("insufficient", None) or rule3_factors.get("temp") is None)
    rule3_rh_rejected = (rh_factor in ("insufficient", None) or rule3_factors.get("rh") is None)
    if rule3_temp_rejected:
        missing.append("rule3_temp")
        reasons.append("actual Rule 3 rejected the indoor temperature reading")
    if rule3_rh_rejected:
        missing.append("rule3_rh")
        reasons.append("actual Rule 3 rejected the indoor humidity reading")

    # --- Demands (actual server-side climate demand, not raw RH naivety) -------
    humidity_demand_active = bool(rh_factor == "high" and indoor_rh_ok and indoor_temp_ok)
    temperature_demand_active = bool(temp_factor == "high" and indoor_temp_ok)
    heat_loss_active = bool(temp_factor == "low" and indoor_temp_ok)  # vent open → heat-loss close
    rh_in_band = indoor_rh_ok and indoor_rh_value is not None and rh_hi - humidity_band_points < indoor_rh_value <= rh_hi
    humidity_release_crossed = indoor_rh_ok and indoor_rh_value is not None and indoor_rh_value <= rh_hi - humidity_band_points

    # --- Physical opportunity from humidity ratio (diagnostic + gating) --------
    humidity_opportunity = False
    humidity_reason = None
    if (indoor_temp_ok and indoor_rh_ok and outside_temp_ok and outside_rh_ok
            and indoor_temp_value is not None and indoor_rh_value is not None
            and outside_t_value is not None and outside_rh_value is not None):
        inside_w = _humidity_ratio_gkg(indoor_temp_value, indoor_rh_value)
        outside_w = _humidity_ratio_gkg(outside_t_value, outside_rh_value)
        delta = effective_settings["min_humidity_ratio_delta_gkg"]
        max_warmer = effective_settings["rh_vent_max_outside_warmer_c"]
        max_cooling_below_target = effective_settings["max_vent_cooling_below_target_c"]
        inside_temp_safe = temp_factor in ("ok", "high") and indoor_temp_value >= t_lo
        avoids_overcool = outside_t_value >= t_lo - max_cooling_below_target
        not_overheat = outside_t_value <= indoor_temp_value + max_warmer
        if (inside_w is not None and outside_w is not None
                and outside_w <= inside_w - delta
                and inside_temp_safe and avoids_overcool and not_overheat):
            humidity_opportunity = True
            humidity_reason = (
                f"humidity_ratio_outside_lower: {outside_w:.2f} g/kg outside vs "
                f"{inside_w:.2f} g/kg inside (min delta {delta} g/kg)"
            )

    # --- Temperature: cooling opportunity (valid only with cooler outside air) --
    cool_delta = effective_settings["min_cooling_delta_c"]
    temperature_opportunity = bool(
        indoor_temp_value is not None and outside_t_value is not None
        and indoor_temp_value >= open_t
        and outside_t_value < indoor_temp_value - cool_delta
    )

    # --- Dwell / transition / anti-chatter (internal projection) ---------------
    # Dwell gates are based on legitimately confirmed movement/initialization
    # (last_transition_at). The min-transition-interval/anti-chatter gates are
    # based on persisted attempted-command history (last_command_attempt_at),
    # so a failed/cancelled pre-movement operation still blocks new movement.
    elapsed_s = _timestamp_age_s(projection.get("last_transition_at"), reference_now) if (projection and projection.get("last_transition_at") is not None) else None
    attempt_s = _timestamp_age_s(projection.get("last_command_attempt_at"), reference_now) if (projection and projection.get("last_command_attempt_at") is not None) else None
    missing_history = bool(projection_block and projection_block.get("missing_history") and not projection_block.get("blocked"))
    dwell_reasons = []
    initialization_confirmed = bool(projection and projection.get("initialization_confirmed"))
    vent_currently_open = bool(projection and projection["reported_state"] == "open")
    vent_currently_closed = bool(projection and projection["reported_state"] == "closed")

    if missing_history:
        # Unknown timing history must not silently satisfy dwell.
        dwell_reasons.append("transition history missing — dwell/anti-chatter restrictions cannot be evaluated")
    if projection is not None and projection.get("active_command") is not None:
        dwell_reasons.append("active simulated operation in progress")
    if projection is not None and (projection.get("awaiting_reconciliation") or projection.get("active_command_stale")):
        # An in-flight operation past its computed deadline, awaiting
        # reconciliation — read-only evaluation must not authorize new
        # ordinary movement on expired/uncertain state.
        dwell_reasons.append(
            "active simulated operation is past its deadline — awaiting reconciliation; "
            "not authorizing new ordinary movement"
        )
    if elapsed_s is not None:
        if vent_currently_open and elapsed_s < effective_policy["min_open_dwell_s"]:
            dwell_reasons.append(
                f"minimum open dwell not met (elapsed {elapsed_s:.1f}s < {effective_policy['min_open_dwell_s']:.0f}s)"
            )
        if vent_currently_closed and elapsed_s < effective_policy["min_closed_dwell_s"]:
            dwell_reasons.append(
                f"minimum closed dwell not met (elapsed {elapsed_s:.1f}s < {effective_policy['min_closed_dwell_s']:.0f}s)"
            )
    if attempt_s is not None:
        if attempt_s < effective_policy["min_transition_interval_s"]:
            dwell_reasons.append(
                f"minimum transition interval not met (elapsed {attempt_s:.1f}s < {effective_policy['min_transition_interval_s']:.0f}s)"
            )
        if attempt_s < effective_policy["anti_chatter_interval_s"]:
            dwell_reasons.append(
                f"anti-chatter interval not met (elapsed {attempt_s:.1f}s < {effective_policy['anti_chatter_interval_s']:.0f}s)"
            )
    elif elapsed_s is not None:
        # Fallback for legacy projections without attempt history: keep the
        # conservative confirmed-transition basis.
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
        "last_command_attempt_elapsed_s": attempt_s,
        "initialization_confirmed": initialization_confirmed,
        "missing_transition_history": missing_history,
        "blocked_reason": "; ".join(dwell_reasons) if dwell_reasons else None,
    }

    # ------------------------------------------------------------------
    # Status selection: actual demands + hysteresis-release behavior
    # ------------------------------------------------------------------
    reasons_out = list(reasons)
    advisory = None
    active_reasons = []
    if temperature_demand_active and temperature_opportunity:
        active_reasons.append("temperature_cooling")
    if humidity_demand_active and humidity_opportunity:
        active_reasons.append("humidity_dehumidification")

    hysteresis = {"band_c": band, "in_band": False, "boundary": None,
                  "humidity_release_band_points": humidity_band_points,
                  "humidity_in_band": rh_in_band}
    missing_evidence = list(missing)

    if projection_block and projection_block.get("blocked"):
        status = "blocked"
        blocked_reason = projection_block["reason"]
        missing_evidence.append("reported_state")
        reasons_out.append(blocked_reason)
        status = "blocked"
        advisory = None
    elif not indoor_temp_ok or not indoor_rh_ok:
        status = "blocked"
        missing_evidence.append("measurements")
        reasons_out.append("missing or invalid indoor temperature/humidity evidence")
        advisory = None
    elif rule3_temp_rejected or rule3_rh_rejected:
        status = "blocked"
        missing_evidence.append("rule3_required_factors")
        reasons_out.append("required climate evidence was rejected by the actual Rule 3 assessment")
        advisory = None
    elif (temperature_demand_active and (not outside_temp_ok or outside_t_value is None)) or (
        humidity_demand_active and (outside_t_value is None or outside_rh_value is None or not outside_rh_ok)
    ):
        # Active demand with missing/invalid required outside evidence — not authorized
        status = "blocked"
        missing_evidence.append("outside_evidence")
        reasons_out.append("outside evidence is missing or invalid — ventilation cannot be authorized")
        advisory = _advisory_target(vent_currently_open, heat_loss_active, temperature_demand_active, humidity_demand_active)

    else:
        # --- Demand-based state evaluation (holds may proceed) ---
        if vent_currently_open:
            # Continuation while a valid applicable demand remains (both a
            # genuine demand AND a compatible opportunity/safety context).
            continued_demand = (
                (temperature_demand_active and temperature_opportunity)
                or (humidity_demand_active and humidity_opportunity)
            )
            if continued_demand:
                status = "hold"
                reasons_out.append("ventilation demand persists — hold current open position")
            elif heat_loss_active and indoor_temp_value is not None and indoor_temp_value <= close_t:
                status = "recommend_close"
                hysteresis["boundary"] = "heat-loss-close"
                reasons_out.append(
                    f"temperature_low_heat_loss: indoor {indoor_temp_value:.1f}°C <= {close_t:.1f}°C — close for heat-loss protection"
                )
            else:
                # Demand cleared — release only once the relevant boundaries
                # (the ones established for the previously active demands)
                # are crossed. No unrelated release boundary is imposed.
                previous_reasons = (projection or {}).get("active_ventilation_reasons")
                previous_reasons = [r for r in previous_reasons if isinstance(r, str)] if isinstance(previous_reasons, list) else None
                cooling_prev = previous_reasons is None or "temperature_cooling" in previous_reasons
                humidity_prev = previous_reasons is None or "humidity_dehumidification" in previous_reasons
                temp_released = (not cooling_prev) or (indoor_temp_value is not None and indoor_temp_value <= open_t - band)
                humidity_released = (not humidity_prev) or humidity_release_crossed

                if temp_released and humidity_released:
                    status = "recommend_close"
                    hysteresis["boundary"] = "release-boundary-crossed"
                    reasons_out.append(
                        "temperature/humidity demands cleared beyond release boundaries — permit close"
                    )
                else:
                    if indoor_temp_value is not None and indoor_temp_value > open_t - band:
                        hysteresis["in_band"] = True
                        hysteresis["boundary"] = "open-band-hold"
                    if rh_in_band:
                        hysteresis["humidity_in_band"] = True
                    status = "hold"
                    reasons_out.append("inside hysteresis band — hold current open position")
        elif vent_currently_closed:
            # Hysteresis-based continuation is impossible (vent is closed); hold
            # unless a valid applicable demand plus boundaries authorizes opening
            if temperature_demand_active and temperature_opportunity:
                if indoor_temp_value is not None and indoor_temp_value <= open_t - band:
                    # Already below band — hold closed (no fluctuation-driven open)
                    status = "hold"
                    reasons_out.append("inside closed hysteresis band — hold closed")
                else:
                    status = "recommend_open"
                    hysteresis["boundary"] = "open-band-entry"
            elif humidity_demand_active and humidity_opportunity:
                if rh_in_band:
                    status = "hold"
                    reasons_out.append("inside humidity band — hold closed")
                else:
                    status = "recommend_open"
                    hysteresis["boundary"] = "humidity-release-entry"
            elif heat_loss_active:
                # Vent already closed; heat-loss protection satisfied — hold.
                status = "hold"
                reasons_out.append("vent already closed — heat-loss protection satisfied")
            elif temperature_demand_active or humidity_demand_active:
                # Demand present but opportunity fails (outside not cooler, interlocks, etc.)
                if indoor_temp_value is not None and indoor_temp_value >= open_t:
                    reasons_out.append(
                        f"do not ventilate for cooling: indoor {indoor_temp_value:.1f}°C at/above target but "
                        f"outside {outside_t_value:.1f}°C is not sufficiently cooler"
                        if outside_t_value is not None else
                        "do not ventilate for cooling: outside temperature unavailable"
                    )
                if humidity_demand_active:
                    reasons_out.append("humidity demand present but physical opportunity not met — hold closed")
                status = "hold"
            else:
                status = "hold"
        else:
            status = "hold"

        # Raw demand rationale goes into reasons only for positive movement
        if status == "recommend_open":
            if humidity_demand_active and humidity_opportunity and humidity_reason:
                reasons_out.append(humidity_reason)
            if temperature_demand_active and temperature_opportunity:
                reasons_out.append(
                    f"temperature_high_with_cooler_outdoor: indoor {indoor_temp_value:.1f}°C >= {open_t:.1f}°C; "
                    f"outside {outside_t_value:.1f}°C is sufficiently cooler (delta {cool_delta}°C)"
                )

        # --- Movement-time gates apply only to positive movement -----------------
        if status in ("recommend_open", "recommend_close"):
            # CP04A entry: same-scope unresolved legacy reconciliation is
            # explicitly considered BEFORE authorizing new movement. The
            # service projection only carries this flag for its own
            # normalized (farm, plot) scope, so unrelated farms/plots are
            # never blocked; create/start raise the same gate server-side.
            legacy_pending = (
                bool(reported_state.get("legacy_reconciliation_pending"))
                if isinstance(reported_state, dict) else False
            )
            # CP03C-B review B-R2: an explicitly untrusted position never
            # yields eligible movement — group or lane, regardless of how
            # clean the reported state/quality look.
            raw_position_trusted = (
                reported_state.get("position_trusted")
                if isinstance(reported_state, dict) else None
            )
            if legacy_pending:
                status = "blocked"
                missing_evidence.append("legacy_reconciliation")
                reasons_out.append(
                    "same-scope legacy reconciliation pending explicit resolution — "
                    "not authorizing new movement"
                )
                advisory = _advisory_target(vent_currently_open, heat_loss_active,
                                            temperature_demand_active, humidity_demand_active)
            elif raw_position_trusted is False:
                status = "blocked"
                missing_evidence.append("trusted_position")
                reasons_out.append(
                    "current position is not trusted — not authorizing movement"
                )
                advisory = _advisory_target(vent_currently_open, heat_loss_active,
                                            temperature_demand_active, humidity_demand_active)
            # Movement eligibility: weather safety evidence must be explicit + eligible
            elif not weather["eligible_for_movement"]:
                status = "blocked"
                missing_evidence.append("weather_safety_eligibility")
                reasons_out.append(f"weather safety is not eligible: {weather['reason']}")
                advisory = _advisory_target(vent_currently_open, heat_loss_active, temperature_demand_active, humidity_demand_active)
            # Timing/history must be available + satisfied
            elif dwell_reasons:
                status = "blocked"
                reasons_out.append(dwell_details["blocked_reason"])
                advisory = _advisory_target(vent_currently_open, heat_loss_active, temperature_demand_active, humidity_demand_active)
            # Advisory note when climate demand exists and movement is blocked
            if status == "blocked" and advisory is None:
                advisory = _advisory_target(vent_currently_open, heat_loss_active, temperature_demand_active, humidity_demand_active)

        elif status == "hold":
            # Hold is steady state — weather remains a diagnostic, never a gate.
            pass

    desired = None
    if status == "recommend_open":
        desired = "open"
    elif status == "recommend_close":
        desired = "closed"

    # --- Proposed movement -----------------------------------------------------
    proposed_movement = None
    if status == "recommend_open":
        if temperature_demand_active and not humidity_demand_active:
            reason = (
                f"temperature_high_with_cooler_outdoor: indoor {indoor_temp_value:.1f}°C >= {open_t:.1f}°C, "
                f"outside {outside_t_value:.1f}°C"
            )
        elif humidity_demand_active and not temperature_demand_active:
            reason = humidity_reason or "humidity_dehumidification"
        else:
            reason = "; ".join(part for part in (
                f"temperature_high_with_cooler_outdoor: indoor {indoor_temp_value:.1f}°C >= {open_t:.1f}°C, "
                f"outside {outside_t_value:.1f}°C",
                humidity_reason,
            ) if part)
        proposed_movement = {"from": projection.get("reported_state") if projection else None,
                             "to": "open", "reason": reason}
    elif status == "recommend_close":
        if heat_loss_active and vent_currently_open:
            close_reason = f"temperature_low_heat_loss: indoor {indoor_temp_value:.1f}°C <= {close_t:.1f}°C"
        else:
            close_reason = "temperature/humidity demands cleared beyond release boundaries — permit close"
        proposed_movement = {"from": projection.get("reported_state") if projection else None,
                             "to": "closed", "reason": close_reason}

    # Advisory recommendation for climate demand when blocked (any gate)
    if advisory is None and status == "blocked" and (temperature_demand_active or humidity_demand_active):
        advisory = _advisory_target(vent_currently_open, heat_loss_active, temperature_demand_active, humidity_demand_active)

    # --- Forecast diagnostics --------------------------------------------------
    forecast_payload = {
        "available": forecast_outcome.get("available", False),
        "note": forecast_outcome.get("note"),
        "temp_10m": forecast_outcome.get("temp_10m"),
        "rh_10m": forecast_outcome.get("rh_10m"),
        "early_warning_only": True,
        "never_overrides_measured_conditions": True,
    }

    # --- Humidity diagnostics ----------------------------------------------------
    inside_w = _humidity_ratio_gkg(indoor_temp_value, indoor_rh_value) if (indoor_temp_value is not None and indoor_rh_value is not None) else None
    outside_w = _humidity_ratio_gkg(outside_t_value, outside_rh_value) if (outside_t_value is not None and outside_rh_value is not None) else None
    humidity_delta = round(inside_w - outside_w, 3) if (inside_w is not None and outside_w is not None) else None

    decision["policy"] = decision.get("policy", {})
    decision["status"] = status
    decision["desired_state"] = desired
    decision["desired_state_status"] = "available" if desired else "unavailable"
    decision["proposed_movement"] = proposed_movement
    decision["advisory_recommendation"] = advisory
    decision["hold"] = status == "hold"
    decision["reasons"] = list(reasons_out)
    decision["active_ventilation_reasons"] = active_reasons
    decision["hysteresis"] = hysteresis
    decision["dwell_transition"] = dwell_details
    decision["missing"] = list(dict.fromkeys(missing_evidence))
    decision["humidity_demand"] = bool(humidity_demand_active)
    decision["temperature_demand"] = bool(temperature_demand_active)
    decision["measurement_safety"] = {
        "indoor": {
            "temp_ok": indoor_temp_ok,
            "rh_ok": indoor_rh_ok,
            "temp_value_c": indoor_temp_value,
            "rh_value_pct": indoor_rh_value,
            "temp_provenance": _source_label(air_t) if isinstance(air_t, Reading) else None,
            "rh_provenance": _source_label(air_rh) if isinstance(air_rh, Reading) else None,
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
    decision["safety_gating"] = {
        "temperature_interior": indoor_temp_ok,
        "humidity_interior": indoor_rh_ok,
        "outdoor_temp": outside_temp_ok if outside_t is not None else None,
        "outdoor_rh": outside_rh_ok if outside_rh is not None else None,
        "weather_safety_verified": False,
        "weather_movement_eligibility": bool(weather.get("eligible_for_movement")),
        "forecast_available": forecast_payload["available"],
        "transition_history_available": not missing_history if projection is not None else False,
        "provisional_force_from_rule3": True,
    }
    decision["forecast"] = forecast_payload
    decision["humidity_diagnostics"] = {
        "inside_humidity_ratio_gkg": inside_w,
        "outside_humidity_ratio_gkg": outside_w,
        "delta_gkg": humidity_delta,
        "min_delta_gkg": effective_settings["min_humidity_ratio_delta_gkg"],
        "approximation": "buck-like saturation estimate (Rule 3-consistent); not calibrated",
    }
    # --- Hard-safety verdict (CP04A / CP04A-R1) ------------------------------
    # ONE consolidated verdict of the facts that gate ANY movement —
    # automatic or manual — computed for every full evaluation regardless
    # of climate demand, so a manual override can supersede the
    # recommendation but never hard safety: projection validity (state
    # quality, position facts, the active-operation interlock, overdue
    # reconciliation), required measurement validity + freshness (indoor
    # required, outdoor when provided — the same check_reading facts the
    # automatic path blocks on), the frozen Rule 3 required-factor
    # rejection FACT (read, never re-derived — Rule 3 stays untouched),
    # weather eligibility (incl. staleness), dwell/anti-chatter, position
    # trust, and same-scope legacy reconciliation. Demand/hold/block
    # status is intentionally NOT part of this verdict. Outer scope:
    # reached by every full-path execution; creation AND movement-start
    # revalidation both require `safety_blocked is False`.
    safety_reasons = []
    if projection_block and projection_block.get("blocked"):
        safety_reasons.append(
            str(projection_block.get("reason")
                or "reported state projection is not valid"))
    if projection is not None and projection.get("active_operations"):
        safety_reasons.append("an active simulated operation is in progress")
    if (isinstance(reported_state, dict)
            and reported_state.get("legacy_reconciliation_pending")):
        safety_reasons.append(
            "same-scope legacy reconciliation pending explicit resolution")
    raw_trusted_for_safety = (
        reported_state.get("position_trusted")
        if isinstance(reported_state, dict) else None
    )
    if raw_trusted_for_safety is False:
        safety_reasons.append("current position is not trusted")
    if not indoor_temp_ok:
        safety_reasons.append(
            "indoor temperature evidence invalid "
            f"(validity/freshness/quality): {indoor_temp_why}")
    if not indoor_rh_ok:
        safety_reasons.append(
            "indoor humidity evidence invalid "
            f"(validity/freshness/quality): {indoor_rh_why}")
    if outside_t is not None and not outside_temp_ok:
        safety_reasons.append(
            "outdoor temperature evidence invalid "
            f"(validity/freshness/quality): {outside_temp_why}")
    if outside_rh is not None and not outside_rh_ok:
        safety_reasons.append(
            "outdoor humidity evidence invalid "
            f"(validity/freshness/quality): {outside_rh_why}")
    if rule3_temp_rejected or rule3_rh_rejected:
        safety_reasons.append(
            "required climate evidence was rejected by the actual Rule 3 "
            "assessment")
    if not weather["eligible_for_movement"]:
        safety_reasons.append(
            f"weather safety is not eligible: {weather['reason']}")
    if dwell_reasons:
        safety_reasons.append(dwell_details["blocked_reason"])
    safety_blocked = bool(safety_reasons)

    decision["unsafe"] = status == "blocked"
    decision["safe_to_move"] = status in ("recommend_open", "recommend_close")
    # CP04A hard-safety verdict (additive): independent of demand status.
    decision["safety_blocked"] = safety_blocked
    decision["safety_reasons"] = list(safety_reasons)
    decision["assessment_status"] = "insufficient_data" if (not indoor_temp_ok or not indoor_rh_ok or status == "blocked") else "ok"
    return _integrate_hazard_assessment(decision)
