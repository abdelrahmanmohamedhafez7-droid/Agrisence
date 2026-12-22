"""Software-only research/simulation Rule 4 decisions.

This module is the SOLE place where provisional (research) irrigation
thresholds are used to produce an irrigation/no-irrigation *software* decision.
It is never part of the pinned production Rule 4 artifact and it is never
actuatable by construction:

* Gated behind an explicit caller opt-in: `simulation=true` AND
  `simulation_confirmed=true` must both be present (validated in the unified
  workflow before this module is invoked).
* Thresholds are loaded from ``config/irrigation_simulation_thresholds.json``,
  which is marked ``mode=software_only_simulation``, ``status=provisional_unverified``.
  These profiles are research placeholders and are NEVER treated as verified;
  no simulated profile may claim agronomy verification.
* This module NEVER enables physical actuation. Every decision it emits has
  ``pump_on=False`` and requires independent controller safety interlocks.
* Production/hardware behaviour is unchanged: the pinned Rule 4 remains
  strict — a threshold profile must be verified before any production
  irrigation decision is produced.

Measurement contracts (see config/irrigation_simulation_thresholds.json):
``capacitive_calibrated`` reports %VWC and is compared directly against %VWC
thresholds. ``tensiometer`` reports soil-water tension (typically kPa/centibar)
and is NOT a supported simulation method; the coco/tensiometer profile is
disabled in the configuration until a substrate-specific tension adapter is
implemented and documented. Comparing a tension measurement against a %VWC
threshold would fabricate a scientific relationship that does not exist.

Decisions are software-only advisory outputs. They must not be used to
authorize planting, irrigation delivery, or any physical action.
"""
from __future__ import annotations

import json
import math
from fractions import Fraction
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from rules.common import (
    Reading, Result, OK, ADJUST, INSUFFICIENT,
    VWC_UNITS, check_reading, to_vwc_pct, sources_of, parse_timestamp,
)
from services.water_source import resolve_water_source
from rules.rule4_dynamic import (
    _number, _validate_dose_config, _tank_state, _state_valid, _flow_feedback_check, _stop,
    _load_profiles, list_irrigation_crops,
    DEFAULT_PROFILE_FILE, DEFAULT_MOISTURE_MAX_AGE_S, DEFAULT_TANK_MAX_AGE_S,
)

DEFAULT_SIMULATION_CONFIG = Path(__file__).resolve().parents[1] / "config" / "irrigation_simulation_thresholds.json"

APPROVAL_STATUS = "provisional_unverified_not_for_production"
ALLOWED_MODE = "software_only_simulation"


class Rule4SimulationError(ValueError):
    pass


def _simulation_number(value):
    """Use the shared numeric predicate, treating unrepresentable ints as invalid."""
    try:
        return _number(value)
    except OverflowError:
        return False


def load_simulation_thresholds(path: str | Path | None = None) -> dict[str, Any]:
    """Load the simulation threshold configuration and validate the contract.

    Returns the ``threshold_profiles`` mapping keyed by profile id.
    Raises Rule4SimulationError on any contract violation.
    """
    cfg_path = Path(path) if path else DEFAULT_SIMULATION_CONFIG
    try:
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise Rule4SimulationError(f"simulation threshold configuration is unreadable: {exc}") from exc
    if not isinstance(raw, dict):
        raise Rule4SimulationError("simulation threshold configuration must be a JSON object")
    if raw.get("mode") != ALLOWED_MODE:
        raise Rule4SimulationError(f"simulation mode must be {ALLOWED_MODE!r}")
    if raw.get("verified") is True or raw.get("status") == "verified":
        raise Rule4SimulationError("simulation mode must never claim verified status")
    profiles = raw.get("threshold_profiles")
    if not isinstance(profiles, dict) or not profiles:
        raise Rule4SimulationError("simulation threshold configuration has no threshold_profiles")
    out = {}
    for key, item in profiles.items():
        if not isinstance(item, dict):
            raise Rule4SimulationError(f"simulation threshold profile {key!r} must be an object")
        if item.get("enabled") is False:
            # Disabled profiles are documented metadata only — never used for
            # decisions. A disabled entry must honestly state why it is disabled.
            reason = item.get("disabled_reason")
            if not isinstance(reason, str) or not reason.strip():
                raise Rule4SimulationError(
                    f"simulation threshold profile {key!r} is disabled but carries no disabled_reason"
                )
            continue
        out[str(key)] = _validate_profile(key, item)
    if not out:
        raise Rule4SimulationError("simulation threshold configuration has no enabled threshold profiles")
    return out


def _validate_profile(key: str, item: dict) -> dict:
    media = item.get("media") or item.get("media_id")
    if not isinstance(media, str) or not media.strip():
        raise Rule4SimulationError(f"simulation threshold profile {key!r}: media is required")
    method = item.get("method")
    if not isinstance(method, str) or not method.strip():
        raise Rule4SimulationError(f"simulation threshold profile {key!r}: method is required")
    if item.get("unit") != "%VWC":
        raise Rule4SimulationError(f"simulation threshold profile {key!r}: unit must be explicitly '%VWC'")
    if item.get("verified") is True or item.get("status") == "verified":
        raise Rule4SimulationError(f"simulation threshold profile {key!r}: verified status is not allowed")
    start, target, stop = item.get("start"), item.get("target"), item.get("stop")
    for name, value in (("start", start), ("target", target), ("stop", stop)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            raise Rule4SimulationError(f"simulation threshold profile {key!r}: {name} must be a finite number")
    if not (0 <= start < target < stop <= 100):
        raise Rule4SimulationError(
            f"simulation threshold profile {key!r}: require 0 <= start < target < stop <= 100 "
            f"(got start={start}, target={target}, stop={stop})"
        )
    source = item.get("source")
    if not isinstance(source, str) or not source.strip():
        raise Rule4SimulationError(f"simulation threshold profile {key!r}: source documentation is required")
    return {
        "key": str(key),
        "media": media.strip(),
        "method": method.strip(),
        "unit": "%VWC",
        "start": float(start),
        "target": float(target),
        "stop": float(stop),
        "status": "provisional_unverified",
        "verified": False,
        "source": source.strip(),
        "_note": item.get("_note"),
    }


def simulation_profile_for(profiles: dict[str, dict], medium: str, method: str) -> tuple[str | None, dict | None]:
    candidates = []
    for key, item in (profiles or {}).items():
        if item.get("media") == medium and item.get("method") == method:
            candidates.append((key, item))
    if len(candidates) == 1:
        return candidates[0]
    return None, None


def simulation_approval_block(profile: dict | None) -> dict:
    return {
        "simulated": True,
        "simulation": "software_only_simulation",
        "approval_status": APPROVAL_STATUS,
        "approval_note": "Provisional simulation thresholds are research placeholders and are never production irrigation thresholds. Keep physical actuation disabled.",
        "simulation_note": "Software-only simulation mode; decisions are advisory and simulated, never physical actions",
        "simulation_threshold_profile_id": profile.get("key") if profile else None,
        "simulation_source": profile.get("source") if profile else None,
    }


def _simulation_decision_body(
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
    simulation_profiles: Optional[dict] = None,
    environment: str = "greenhouse",
    water_source: Optional[dict] = None,
):
    """Software-only simulation irrigation decision (NEVER production).

    Mirrors the production Rule 4 decision flow but substitutes the VERIFIED
    profile with a documented provisional simulation profile. Crop/stage gating,
    dose validation, state validation, moisture freshness, post-dose evidence,
    tank gating, hysteresis, dose limits, flow feedback and state transitions
    are applied exactly as in the production rule. No threshold may be treated
    as verified here, and physical actuation is never enabled.
    """
    if not isinstance(simulation_profiles, dict) or not simulation_profiles:
        raise Rule4SimulationError(
            "simulation mode requires an explicit simulation_profiles mapping; "
            "use services.rule4_simulation.load_simulation_thresholds()"
        )
    if now is None:
        now = datetime.now(timezone.utc)
    result = Result(rule="4_irrigation_greenhouse", status=OK)

    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        return _stop(result, "insufficient_data", "now must be timezone-aware", missing=["now"])

    # Crop/stage gating is identical to production Rule 4. Open-field crops have
    # no recorded growth-stage contract in the profiles; crop enabled for the
    # requested environment is the complete documented gate, and any non-empty
    # stage is honestly reported as stage-declared (not profile-validated).
    if crop not in list_irrigation_crops(environment, profile_file):
        return _stop(result, "insufficient_data", f"Crop {crop!r} has no enabled {environment} profile.", missing=["crop"])
    if not isinstance(stage, str) or not stage.strip():
        return _stop(result, "insufficient_data", "A crop growth stage is required.", missing=["stage"])
    if not isinstance(medium, str) or not medium.strip():
        return _stop(result, "insufficient_data", "Growing medium is required.", missing=["medium"])
    if not isinstance(method, str) or not method.strip():
        return _stop(result, "insufficient_data", "Moisture measurement method is required.", missing=["method"])
    crop_data = _load_profiles(profile_file).get("crops", {}).get(crop, {})
    env_data = (crop_data.get("environments") or {}).get(environment, {}) or {}
    # Media compatibility: only media the crop profile explicitly declares for
    # this environment are acceptable. Never fall back to another medium or to a
    # silently greenhouse-like threshold for an open-field mineral-soil case.
    allowed_media = env_data.get("allowed_media")
    if isinstance(allowed_media, list) and allowed_media:
        medium_norm = medium.strip().lower()
        if medium_norm not in [str(m).strip().lower() for m in allowed_media]:
            return _stop(result, "insufficient_data",
                        f"Medium {medium!r} is not declared for crop {crop!r} in {environment!r} "
                        f"(allowed: {', '.join(str(m) for m in allowed_media)}).",
                        missing=["medium"])
    # Stage honesty: when the crop profile declares configured stages, a stage
    # must match exactly; otherwise the stage is reported as stage-declared
    # (not profile-validated) rather than being presented as validated.
    stage_validation = "stage_declared"
    if environment == "greenhouse":
        configured_stages = env_data.get("environmental_requirements", {}).get("air", {})
        if configured_stages and stage not in configured_stages:
            return _stop(result, "insufficient_data", f"Stage {stage!r} is not configured for crop {crop!r}.", missing=["stage_profile"])
        if configured_stages:
            stage_validation = "profile_validated"
    elif environment == "open_field":
        configured_stages = env_data.get("growth_stages", {})
        if configured_stages and stage not in configured_stages:
            return _stop(result, "insufficient_data", f"Stage {stage!r} is not configured for crop {crop!r}.", missing=["stage_profile"])
        if configured_stages:
            stage_validation = "profile_validated"
    result.details["stage_validation"] = stage_validation

    key, threshold = simulation_profile_for(simulation_profiles, medium, method)
    if threshold is None:
        return _stop(
            result, "insufficient_data",
            f"No simulation threshold profile exists for medium={medium!r}, method={method!r}.",
            missing=["simulation_threshold"],
        )
    result.details["threshold_profile_id"] = key
    result.details["threshold_status"] = "provisional_simulation"

    if threshold.get("unit") != "%VWC":
        return _stop(
            result, "insufficient_data",
            "Simulation threshold unit must be explicitly '%VWC'; thresholds cannot be compared across moisture units.",
            missing=["threshold_unit"],
        )

    start = threshold.get("start")
    stop = threshold.get("stop")
    target = threshold.get("target", stop)
    if not all(_simulation_number(x) for x in (start, stop, target)) or not (0 <= start < target <= stop <= 100):
        return _stop(result, "insufficient_data", "Thresholds must satisfy 0 <= start < target <= stop <= 100.")

    try:
        ok, reason, missing = _validate_dose_config(dose)
    except OverflowError:
        return _stop(result, "insufficient_data", "Dose configuration contains an unrepresentable number.", missing=["dose_config"])
    if not ok:
        return _stop(result, "insufficient_data", reason, missing=missing or ["dose_config"])

    try:
        valid_state, state_reason = _state_valid(state, now)
    except OverflowError:
        return _stop(result, "state_invalid", "Irrigation state contains an unrepresentable number.", missing=["state"])
    if not valid_state:
        return _stop(result, "state_invalid", state_reason, missing=["state"])
    if not isinstance(state.get("cycle_active", False), bool):
        return _stop(result, "state_invalid", "cycle_active must be boolean.", missing=["state"])
    if not isinstance(require_flow_feedback, bool):
        return _stop(result, "insufficient_data", "require_flow_feedback must be boolean.", missing=["require_flow_feedback"])

    # check_reading treats None as an explicit request to disable freshness.
    # This decision boundary requires freshness, even for legacy Readings.
    if max_age_s is None:
        return _stop(result, "blocked_sensor", "Moisture freshness limit is required.", missing=["moisture"])

    # Check moisture first. The measurement method and VWC unit must match.
    if not isinstance(moisture, Reading):
        return _stop(result, "blocked_sensor", "Soil moisture reading is missing.", missing=["moisture"])
    try:
        ok, why = check_reading(
            moisture, now=now, max_age_s=max_age_s, units=VWC_UNITS,
            methods=[method], lo=0, hi=100,
        )
    except OverflowError:
        return _stop(result, "blocked_sensor", "Moisture reading or freshness limit is unrepresentable.", missing=["moisture"])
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
    if not _simulation_number(vwc) or not 0 <= vwc <= 100:
        return _stop(result, "blocked_sensor", "Converted VWC is outside 0–100%.", missing=["moisture"])

    # ---- Water-source gate (M3-D) ----
    # A structured water_source (tank/network/alternative) is resolved through
    # the versioned contract; otherwise the legacy continuous-tank Reading path
    # is used (greenhouse compatibility). No source may bypass the common
    # safety controls.
    water_source_provenance = None
    if water_source is not None:
        ws = resolve_water_source(water_source, now=now, tank_max_age_s=tank_max_age_s,
                                  low_tank_pct=low_tank_pct)
        result.details["water_source"] = ws["provenance"]
        result.details["water_source_status"] = ws["status"]
        water_source_provenance = ws["provenance"]
        if not ws["ok"]:
            return _stop(result, "blocked_tank", f"Water source is not available: {ws['reason']}", missing=["water_source"])
    else:
        if tank_max_age_s is None:
            return _stop(result, "blocked_tank", "Tank freshness limit is required.", missing=["water_level"])
        try:
            tank, tank_reason = _tank_state(water_level, now, tank_max_age_s, tank_unit)
        except OverflowError:
            return _stop(result, "blocked_tank", "Tank reading or freshness limit is unrepresentable.", missing=["water_level"])
        result.details["tank_state"] = tank
        if tank != "ok":
            return _stop(result, "blocked_tank", f"Tank status is unknown: {tank_reason}; pumping is blocked.", missing=["water_level"])
        if not _simulation_number(low_tank_pct) or not 0 <= low_tank_pct < 100:
            return _stop(result, "insufficient_data", "low_tank_pct must be between 0 and 100.")
        if float(water_level.value) <= low_tank_pct:
            return _stop(result, "blocked_tank", f"Tank level {water_level.value}% is at/below the {low_tank_pct}% minimum.")

    result.data_sources = sources_of(moisture, water_level) if water_source is None else [f"moisture", f"water_source:{water_source_provenance.get('type')}"]
    result.details.update({
        "crop": crop, "stage": stage, "medium": medium, "method": method,
        "environment": environment,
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
            try:
                flow_state, flow_message = _flow_feedback_check(last_dose, actual_flow_ml, flow_tolerance_pct)
            except OverflowError:
                return _stop(result, "flow_fault", "Flow feedback contains an unrepresentable number.", missing=["flow_feedback"])
            result.details["flow_feedback"] = flow_state
            if flow_state != "ok":
                return _stop(result, "flow_fault", flow_message, missing=["flow_feedback"])
        prev = state.get("prev_moisture_vwc_pct")
        min_response = dose.get("min_response_pct", 0.5)
        if not _simulation_number(prev) or not 0 <= prev <= 100 or not _simulation_number(min_response) or min_response < 0:
            return _stop(result, "state_invalid", "Previous moisture or minimum response state is invalid.", missing=["previous_moisture"])
        if vwc <= prev + min_response:
            return _stop(result, "flow_fault", "Moisture did not increase plausibly after the last dose; inspect flow, leaks and sensor.", missing=["moisture_response"])

    # The value as text: one decimal, or more when rounding would contradict a comparison below.
    vwc_text = next(text for text in (f"{vwc:.1f}", f"{vwc:.2f}", repr(vwc))
                    if all((float(text) >= limit) == (vwc >= limit) for limit in (start, target, stop)))
    if vwc >= stop:
        result.details.update(decision="stop_target_reached", irrigating_next=False)
        result.reasons.append(f"Moisture is {vwc_text}% VWC, at/above stop threshold {stop:.1f}%.")
        return result

    irrigating = state.get("irrigating", False)
    # Explicit persisted cycle state — never inferred from the pump running or
    # from a historical dose. `irrigating` is the simulated pump running state;
    # `cycle_active` is whether a persisted active cycle exists;
    # `last_dose_at` is the historical last dose (never a signal of an active
    # cycle). A legitimately completed cycle closes the cycle record — it does
    # NOT keep a "continue" implicit through a stale last-dose timestamp.
    cycle_active = state.get("cycle_active", False)
    last_dose_at = state.get("last_dose_time")

    # Hysteresis: start below the lower limit, continue only until the target
    # is reached. `stop` is the independent high-moisture safety ceiling. Fresh
    # post-dose evidence is the ONLY basis for closing the cycle; while the
    # soil remains below the target, the cycle continues — never closes early.
    if irrigating and vwc >= target:
        result.details.update(decision="target_reached", irrigating_next=False)
        result.reasons.append(f"Moisture reached target {target:.1f}% VWC; stop the irrigation cycle.")
        return result

    if vwc >= target and not irrigating:
        # At/above the target: a legitimate completion, never an over-dose.
        result.details.update(decision="target_reached", irrigating_next=False)
        result.reasons.append(f"Moisture reached target {target:.1f}% VWC; stop the irrigation cycle." if cycle_active else
                              f"Moisture is {vwc_text}% VWC, at or above the target {target:.1f}%; no irrigation is needed.")
        return result

    if vwc >= start and not irrigating and (not cycle_active or last_dose_at is None):
        # No persisted active cycle (or no dose yet): a closed cycle never resumes on an old last_dose_time.
        result.details.update(decision="no_action", irrigating_next=False)
        result.reasons.append(f"Moisture is {vwc_text}% VWC, at or above the start threshold {start:.1f}%; no irrigation is started.")
        return result

    # Below the target. At/above start only a persisted open cycle reaches this, so the reason names it.

    daily_used = float(state.get("daily_used_ml", 0))
    cycle_used = float(state.get("cycle_used_ml", 0))
    daily_left = max(0.0, dose["max_daily_ml"] - daily_used)
    cycle_left = max(0.0, dose["max_cycle_ml"] - cycle_used)
    amount = min(float(dose["dose_ml"]), daily_left, cycle_left)
    if amount <= 0:
        return _stop(result, "limit_reached", "Daily or cycle irrigation volume limit has been reached.")

    run_s = amount / float(dose["flow_ml_per_min"]) * 60
    if not math.isfinite(run_s):
        return _stop(result, "insufficient_data", "Calculated run time is not finite.")
    if run_s > dose["max_run_s"]:
        run_s = float(dose["max_run_s"])
        amount = run_s / 60 * float(dose["flow_ml_per_min"])
    if not math.isfinite(amount) or not math.isfinite(run_s):
        return _stop(result, "insufficient_data", "Calculated dose or run time is not finite.")
    if amount <= 0 or run_s <= 0:
        return _stop(result, "limit_reached", "No permitted irrigation volume remains.")

    scaled_amount, scaled_run_s = amount * 10, run_s * 10
    if not math.isfinite(scaled_amount) or not math.isfinite(scaled_run_s):
        return _stop(result, "insufficient_data", "Calculated dose or run time cannot be represented.")
    safe_amount = math.floor(scaled_amount) / 10.0
    safe_run_s = math.floor(scaled_run_s) / 10.0
    if safe_amount <= 0 or safe_run_s <= 0:
        return _stop(result, "insufficient_data", "Calculated dose or run time cannot be represented as positive.")
    # Fraction represents the actual accepted Python numbers exactly, not a
    # decimal reinterpretation. Compare against original bounds rather than
    # rounded subtraction, multiplication, division or scaling intermediates.
    requested = Fraction(dose["dose_ml"])
    daily_remaining = Fraction(dose["max_daily_ml"]) - Fraction(state.get("daily_used_ml", 0))
    cycle_remaining = Fraction(dose["max_cycle_ml"]) - Fraction(state.get("cycle_used_ml", 0))
    flow = Fraction(dose["flow_ml_per_min"])
    max_run = Fraction(dose["max_run_s"])
    permitted_volume = min(requested, daily_remaining, cycle_remaining)
    if (Fraction(safe_amount) > permitted_volume or
            Fraction(safe_amount) * 60 > max_run * flow or
            Fraction(safe_run_s) > max_run or
            Fraction(safe_run_s) * flow > permitted_volume * 60):
        return _stop(result, "insufficient_data", "Calculated dose or run time exceeds an existing limit.")
    result.status = ADJUST
    result.details.update({
        "decision": "irrigate_recommended",
        "dose_ml": safe_amount,
        "estimated_run_s": safe_run_s,
        "wait_s": dose["wait_s"],
        "irrigating_next": True,
        "pump_on": False,
    })
    result.reasons.append(
        (f"Moisture {vwc_text}% VWC is below start threshold {start:.1f}%. " if vwc < start else
         f"Moisture {vwc_text}% VWC is below the target {target:.1f}%, and an irrigation cycle is already open, so it may continue. ") +
        f"Recommended dose is {result.details['dose_ml']:.1f} ml (estimated {result.details['estimated_run_s']:.1f} s), "
        "subject to independent controller safety checks."
    )

    return result


def simulation_irrigation_decision(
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
    simulation_profiles: Optional[dict] = None,
    environment: str = "greenhouse",
    water_source: Optional[dict] = None,
):
    """Software-only simulation irrigation decision (NEVER production).

    Public entry point. Every returned decision is advisory software-only
    research: provisional thresholds, never production or physical actuation.
    The simulation approval block is merged uniformly regardless of which
    decision path was taken, so no early-return path can silently present a
    simulated decision as an ordinary production one.
    """
    from preprocessing.feature_compatibility import guard_consumer_evidence
    guard_consumer_evidence('rule4_simulation', crop=crop, stage=stage, medium=medium,
                            moisture=moisture, water_level=water_level, dose=dose, state=state,
                            method=method, now=now, profile_file=profile_file, max_age_s=max_age_s,
                            tank_max_age_s=tank_max_age_s, tank_unit=tank_unit, low_tank_pct=low_tank_pct,
                            actual_flow_ml=actual_flow_ml, flow_tolerance_pct=flow_tolerance_pct,
                            require_flow_feedback=require_flow_feedback, simulation_profiles=simulation_profiles,
                            environment=environment, water_source=water_source)
    if not isinstance(simulation_profiles, dict) or not simulation_profiles:
        raise Rule4SimulationError(
            "simulation mode requires an explicit simulation_profiles mapping; "
            "use services.rule4_simulation.load_simulation_thresholds()"
        )
    result = _simulation_decision_body(
        crop, stage, medium, moisture, water_level, dose, state,
        method=method, now=now, profile_file=profile_file,
        max_age_s=max_age_s, tank_max_age_s=tank_max_age_s,
        tank_unit=tank_unit, low_tank_pct=low_tank_pct,
        actual_flow_ml=actual_flow_ml, flow_tolerance_pct=flow_tolerance_pct,
        require_flow_feedback=require_flow_feedback,
        simulation_profiles=simulation_profiles,
        environment=environment,
        water_source=water_source,
    )
    matched = None
    for item in simulation_profiles.values():
        if item.get("media") == medium and item.get("method") == method:
            matched = item
            break
    result.details.update(simulation_approval_block(matched))
    # Early fail-closed returns use the shared Rule4 stop helper, which
    # guarantees pump_on=False but predates the simulation-only
    # automatic_actuation field. Keep the public simulation result contract
    # uniform on every conditional path, not only a positive recommendation.
    result.details["automatic_actuation"] = False
    result.details["environment"] = environment
    result.details["common_irrigation_architecture"] = "common_simulation_decision_v1"
    result.reasons.append(
        "Software-only simulation: provisional thresholds; decision is advisory and must never be treated as production or physical actuation."
    )
    return result
