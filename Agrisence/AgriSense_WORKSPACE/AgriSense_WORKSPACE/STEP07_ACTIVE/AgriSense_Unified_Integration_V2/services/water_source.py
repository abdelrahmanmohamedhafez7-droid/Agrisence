"""Versioned water-source contract (M3-D).

Both environments (open field + greenhouse) share this abstraction. A water
source is never inferred from a binary switch state and never fabricated:

  - Tank (continuous):   {"type": "tank", "tank": {"level_pct": {...}}}
                         continuous percentage evidence; compares against low_tank_pct.
                         Quality/provenance are REQUIRED — never silently healed.
  - Tank (float switch): {"type": "tank", "tank": {"float_switch": {
                             "state": "closed"|"open",
                             "polarity": "closed_when_sufficient"|"closed_when_low",
                             "timestamp": <ISO>, "quality": "ok", "source": <str>}}}
                         A discrete on/off switch does NOT measure volume. The
                         physical polarity is REQUIRED — it is never inferred.
  - Network:             {"type": "network", "network": {
                             "availability": "available"|"unavailable"|"unknown",
                             "timestamp": <ISO>, "quality": "ok", "source": <str>}}
  - Alternative:         {"type": "alternative", "alternative": {
                             "name": <supported name>,
                             "availability": "available"|"unavailable"|"unknown"|"faulted",
                             "timestamp": <ISO>, "quality": "ok", "source": <str>}}

Unknown, unsupported, ambiguous, stale, future, or missing-quality specifications
fail closed. No source may bypass the common safety controls (dose/limits/cooldown/
moisture). Ambiguous evidence (both level_pct and float_switch) is rejected — never
silently prioritized.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Optional

SUPPORTED_TYPES = ("tank", "network", "alternative")
SUPPORTED_ALTERNATIVE_NAMES = (
    "well", "pond", "piped_water", "manual_supply",
    "community_supply", "surface_water", "tank_transfer",
)

AVAILABILITY_OK = "available"
AVAILABILITY_UNAVAILABLE = "unavailable"
AVAILABILITY_UNKNOWN = "unknown"
AVAILABILITY_STALE = "stale"
AVAILABILITY_FAULTED = "faulted"

# Quality strings accepted for structured, positive availability evidence.
# Missing quality, unknown strings and faulted/invalid quality all fail closed.
_QUALITY_OK_STRINGS = ("ok", "healthy")


def _parse_ts(value, field: str):
    if value is None:
        return None, "timestamp is missing"
    if isinstance(value, datetime):
        ts = value
    elif isinstance(value, str):
        try:
            ts = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None, f"{field} must be ISO-8601"
    else:
        return None, f"{field} must be an ISO-8601 timestamp or datetime"
    if ts.tzinfo is None or ts.utcoffset() is None:
        return None, f"{field} must include timezone information"
    return ts, None


def _freshness(ts: Optional[datetime], now, max_age_s):
    if ts is None:
        return None, "timestamp is missing"
    try:
        age = (now - ts).total_seconds()
    except (OverflowError, ValueError):
        return None, "timestamp is not comparable"
    if age < -60:  # more than one minute in the future -> invalid, not stale
        return None, "timestamp is in the future"
    return age, None


def _quality_ok(raw_quality):
    """Structured evidence requires an explicit, known-good quality string."""
    if not isinstance(raw_quality, str):
        return False
    return raw_quality.strip().lower() in _QUALITY_OK_STRINGS


def _quality_present(raw_quality) -> bool:
    """Whether a quality field was supplied at all (any string was provided)."""
    return isinstance(raw_quality, str) and bool(raw_quality.strip())


def _result(ok, status, reason, *, provenance=None):
    return {
        "ok": ok,
        "status": status,
        "reason": reason,
        "provenance": provenance or {},
    }


def _validate_low_tank_pct(low_tank_pct):
    """Fail-closed threshold validation; returns (error_reason, normalized_pct)."""
    if low_tank_pct is None:
        low_tank_pct = 0.0
    if isinstance(low_tank_pct, bool) or not isinstance(low_tank_pct, (int, float)):
        return "low_tank_pct must be a finite number", None
    try:
        low_tank_pct = float(low_tank_pct)
    except OverflowError:
        return "low_tank_pct must be finite", None
    if not math.isfinite(low_tank_pct):
        return "low_tank_pct must be finite", None
    if not 0.0 <= low_tank_pct < 100.0:
        return "low_tank_pct must be between 0 (inclusive) and 100 (exclusive)", None
    return None, low_tank_pct


def _continuous_tank(tank: dict, now, max_age_s, low_tank_pct):
    if "level_pct" not in tank or not isinstance(tank.get("level_pct"), dict):
        return _result(False, AVAILABILITY_UNKNOWN, "tank level_pct evidence is missing or not an object")
    level = tank["level_pct"]
    ts, err = _parse_ts(level.get("timestamp"), "tank.level_pct.timestamp")
    if ts is None:
        return _result(False, AVAILABILITY_UNKNOWN, err, provenance={"type": "tank", "mode": "continuous_pct"})
    prov = {"type": "tank", "mode": "continuous_pct"}
    # Explicit quality is required — missing quality is never silently healthy.
    if not _quality_present(level.get("quality")):
        return _result(False, AVAILABILITY_FAULTED,
                       "tank level_pct quality is required (explicit 'ok' is never silently assumed)",
                       provenance=prov)
    if not _quality_ok(level.get("quality")):
        return _result(False, AVAILABILITY_FAULTED, f"tank level quality is not ok: {level.get('quality')!r}",
                       provenance={**prov, "quality": level.get("quality")})
    age, err = _freshness(ts, now, None)
    if age is None:
        return _result(False, AVAILABILITY_UNKNOWN, err or "tank level timestamp is invalid",
                       provenance=prov)
    if age > max_age_s:
        return _result(False, AVAILABILITY_STALE, f"tank level evidence is stale ({age:.0f}s old; max {max_age_s}s)",
                       provenance={**prov, "freshness_seconds": round(age, 1)})
    # Explicitly typed unit — never inferred, never coerced.
    unit = level.get("unit")
    if not isinstance(unit, str) or unit.strip().lower() != "%":
        return _result(False, AVAILABILITY_UNKNOWN, "tank level_pct unit must be explicitly '%'",
                       provenance=prov)
    value = level.get("value")
    try:
        valid_value = (not isinstance(value, bool) and isinstance(value, (int, float))
                       and math.isfinite(float(value)))
    except OverflowError:
        valid_value = False
    if not valid_value:
        return _result(False, AVAILABILITY_UNKNOWN, "tank level_pct value must be a finite number",
                       provenance=prov)
    value = float(value)
    if not 0.0 <= value <= 100.0:
        return _result(False, AVAILABILITY_UNKNOWN,
                       f"tank level_pct value {value} is outside 0..100%",
                       provenance=prov)
    # low_tank_pct is validated by the caller (resolve_water_source); guard here.
    if isinstance(low_tank_pct, bool) or not isinstance(low_tank_pct, (int, float)) or not math.isfinite(float(low_tank_pct)):
        return _result(False, AVAILABILITY_UNKNOWN, "low_tank_pct must be a finite number",
                       provenance={**prov, "value": value, "freshness_seconds": round(age, 1)})
    low = float(low_tank_pct)
    if value <= low:
        return _result(False, AVAILABILITY_UNAVAILABLE,
                       f"tank level {value}% is at/below the {low}% minimum",
                       provenance={**prov, "value": value, "freshness_seconds": round(age, 1)})
    return _result(True, AVAILABILITY_OK, "tank level is available",
                   provenance={**prov, "level_pct": value, "freshness_seconds": round(age, 1),
                               "quality": level.get("quality", "ok"), "source": level.get("source")})


def _float_switch(tank: dict, now, max_age_s):
    if "float_switch" not in tank or not isinstance(tank.get("float_switch"), dict):
        return _result(False, AVAILABILITY_UNKNOWN, "tank float_switch evidence is missing or not an object")
    sw = tank["float_switch"]
    state = sw.get("state")
    polarity = sw.get("polarity")
    ts, err = _parse_ts(sw.get("timestamp"), "tank.float_switch.timestamp")
    if ts is None:
        return _result(False, AVAILABILITY_UNKNOWN, err, provenance={"type": "tank", "mode": "float_switch"})
    prov = {"type": "tank", "mode": "float_switch"}
    if not _quality_present(sw.get("quality")):
        return _result(False, AVAILABILITY_FAULTED,
                       "float switch quality is required (explicit 'ok' is never silently assumed)",
                       provenance=prov)
    if not _quality_ok(sw.get("quality")):
        return _result(False, AVAILABILITY_FAULTED, f"float switch quality is not ok: {sw.get('quality')!r}",
                       provenance={**prov, "quality": sw.get("quality")})
    age, err = _freshness(ts, now, None)
    if age is None:
        return _result(False, AVAILABILITY_UNKNOWN, err or "float switch timestamp is invalid",
                       provenance=prov)
    if age > max_age_s:
        return _result(False, AVAILABILITY_STALE, f"float switch evidence is stale ({age:.0f}s old; max {max_age_s}s)",
                       provenance={**prov, "freshness_seconds": round(age, 1)})
    # Explicit polarity/meaning is REQUIRED — never inferred.
    if polarity not in ("closed_when_sufficient", "closed_when_low"):
        return _result(False, AVAILABILITY_UNKNOWN,
                       "float switch polarity is required ('closed_when_sufficient' or 'closed_when_low'); never inferred from the switch state",
                       provenance={**prov, "state": state, "polarity": polarity})
    if state not in ("closed", "open"):
        return _result(False, AVAILABILITY_UNKNOWN, "float switch state must be explicitly 'closed' or 'open'",
                       provenance={**prov, "polarity": polarity})
    # Physical switch state -> availability, using the DECLARED polarity only.
    if polarity == "closed_when_sufficient":
        sufficient = state == "closed"
    else:  # closed_when_low
        sufficient = state == "open"
    prov = {
        "type": "tank", "mode": "float_switch", "state": state, "polarity": polarity,
        "freshness_seconds": round(age, 1), "quality": sw.get("quality", "ok"),
        "source": sw.get("source"),
        "switch_is_not_a_continuous_percentage": True,
    }
    if sufficient:
        return _result(True, AVAILABILITY_OK, "float switch indicates tank is sufficient", provenance=prov)
    return _result(False, AVAILABILITY_UNAVAILABLE,
                   "float switch indicates tank is low/empty or unknown-meaning", provenance=prov)


def _network(source: dict, now, max_age_s):
    if not _quality_present(source.get("quality")):
        return _result(False, AVAILABILITY_FAULTED,
                       "network quality is required (explicit 'ok' is never silently assumed)",
                       provenance={"type": "network"})
    availability = source.get("availability")
    ts, err = _parse_ts(source.get("timestamp"), "network.timestamp")
    if ts is None:
        return _result(False, AVAILABILITY_UNKNOWN, err, provenance={"type": "network"})
    if not _quality_ok(source.get("quality")):
        return _result(False, AVAILABILITY_FAULTED, f"network quality is not ok: {source.get('quality')!r}",
                       provenance={"type": "network", "quality": source.get("quality")})
    age, err = _freshness(ts, now, None)
    if age is None:
        return _result(False, AVAILABILITY_UNKNOWN, err or "network timestamp is invalid",
                       provenance={"type": "network"})
    if age > max_age_s:
        return _result(False, AVAILABILITY_STALE, f"network evidence is stale ({age:.0f}s old; max {max_age_s}s)",
                       provenance={"type": "network", "freshness_seconds": round(age, 1)})
    prov = {"type": "network", "freshness_seconds": round(age, 1),
            "quality": source.get("quality", "ok"), "source": source.get("source")}
    if availability == "available":
        return _result(True, AVAILABILITY_OK, "network supply is available", provenance=prov)
    if availability == "unavailable":
        return _result(False, AVAILABILITY_UNAVAILABLE, "network supply is unavailable", provenance=prov)
    if availability == "unknown":
        return _result(False, AVAILABILITY_UNKNOWN, "network supply availability is unknown; never reported as sufficient", provenance=prov)
    return _result(False, AVAILABILITY_UNKNOWN, "network availability must be explicitly 'available', 'unavailable' or 'unknown'", provenance=prov)


def _alternative(source: dict, now, max_age_s):
    name = source.get("name")
    if not isinstance(name, str) or not name.strip():
        return _result(False, AVAILABILITY_UNKNOWN, "alternative source name is required")
    name = name.strip().lower()
    if name not in SUPPORTED_ALTERNATIVE_NAMES:
        return _result(False, AVAILABILITY_UNKNOWN,
                       f"alternative source {name!r} is not an explicitly supported source "
                       f"(supported: {', '.join(SUPPORTED_ALTERNATIVE_NAMES)})")
    if not _quality_present(source.get("quality")):
        return _result(False, AVAILABILITY_FAULTED,
                       "alternative source quality is required (explicit 'ok' is never silently assumed)",
                       provenance={"type": "alternative", "name": name})
    availability = source.get("availability")
    ts, err = _parse_ts(source.get("timestamp"), "alternative.timestamp")
    if ts is None:
        return _result(False, AVAILABILITY_UNKNOWN, err, provenance={"type": "alternative", "name": name})
    if not _quality_ok(source.get("quality")):
        return _result(False, AVAILABILITY_FAULTED, f"alternative source quality is not ok: {source.get('quality')!r}",
                       provenance={"type": "alternative", "name": name, "quality": source.get("quality")})
    age, err = _freshness(ts, now, None)
    if age is None:
        return _result(False, AVAILABILITY_UNKNOWN, err or "alternative timestamp is invalid",
                       provenance={"type": "alternative", "name": name})
    if age > max_age_s:
        return _result(False, AVAILABILITY_STALE, f"alternative source evidence is stale ({age:.0f}s old; max {max_age_s}s)",
                       provenance={"type": "alternative", "name": name, "freshness_seconds": round(age, 1)})
    prov = {"type": "alternative", "name": name, "freshness_seconds": round(age, 1),
            "quality": source.get("quality", "ok"), "source": source.get("source")}
    if availability == "available":
        return _result(True, AVAILABILITY_OK, f"alternative source {name!r} is available", provenance=prov)
    if availability == "unavailable":
        return _result(False, AVAILABILITY_UNAVAILABLE, f"alternative source {name!r} is unavailable", provenance=prov)
    if availability == "faulted":
        return _result(False, AVAILABILITY_FAULTED, f"alternative source {name!r} is faulted", provenance=prov)
    if availability == "unknown":
        return _result(False, AVAILABILITY_UNKNOWN, f"alternative source {name!r} availability is unknown; never reported as sufficient", provenance=prov)
    return _result(False, AVAILABILITY_UNKNOWN,
                   "alternative availability must be explicitly 'available', 'unavailable', 'unknown' or 'faulted'",
                   provenance=prov)


def resolve_water_source(spec: Any, *, now=None, tank_max_age_s: int = 600,
                         low_tank_pct: float = 5.0) -> dict:
    """Validate a structured water-source specification.

    Returns a dict: {ok: bool, status: str, reason: str, provenance: dict}.
    Never raises on malformed input — unknown/unsupported sources fail closed.

    Centralizes the structured-quality/provenance contract so direct service
    calls cannot bypass the workflow wrapper.
    """
    from preprocessing.feature_compatibility import guard_consumer_evidence
    guard_consumer_evidence("water_source", water_source=spec, now=now,
                            tank_max_age_s=tank_max_age_s, low_tank_pct=low_tank_pct)
    if now is None:
        now = datetime.now(timezone.utc)
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        return _result(False, AVAILABILITY_UNKNOWN, "now must be a timezone-aware datetime")
    try:
        valid_age = (not isinstance(tank_max_age_s, bool) and isinstance(tank_max_age_s, (int, float))
                     and math.isfinite(float(tank_max_age_s)) and float(tank_max_age_s) >= 0)
    except OverflowError:
        valid_age = False
    if not valid_age:
        return _result(False, AVAILABILITY_UNKNOWN, "tank_max_age_s must be a finite non-negative number")
    if not isinstance(spec, dict):
        return _result(False, AVAILABILITY_UNKNOWN, "water_source must be an object")
    source_type = spec.get("type")
    if source_type not in SUPPORTED_TYPES:
        return _result(False, AVAILABILITY_UNKNOWN,
                       f"water source type {source_type!r} is not supported "
                       f"(supported: {', '.join(SUPPORTED_TYPES)})")
    if source_type == "tank":
        tank = spec.get("tank")
        if not isinstance(tank, dict):
            return _result(False, AVAILABILITY_UNKNOWN, "tank water source requires a 'tank' object")
        has_level = "level_pct" in tank
        has_switch = "float_switch" in tank
        if has_level and has_switch:
            return _result(False, AVAILABILITY_UNKNOWN,
                           "ambiguous tank evidence: supply exactly one of 'level_pct' or 'float_switch'; both together are not allowed")
        if not has_level and not has_switch:
            return _result(False, AVAILABILITY_UNKNOWN,
                           "tank water source requires either 'level_pct' or 'float_switch' evidence")
        # Fail-closed threshold validation before any comparison.
        pct_err, low = _validate_low_tank_pct(low_tank_pct)
        if pct_err is not None:
            return _result(False, AVAILABILITY_UNKNOWN, pct_err,
                           provenance={"type": "tank"})
        if has_switch:
            return _float_switch(tank, now, tank_max_age_s)
        return _continuous_tank(tank, now, tank_max_age_s, low)
    if source_type == "network":
        network = spec.get("network")
        if not isinstance(network, dict):
            return _result(False, AVAILABILITY_UNKNOWN, "network water source requires a 'network' object")
        return _network(network, now, tank_max_age_s)
    # alternatives
    alternative = spec.get("alternative")
    if not isinstance(alternative, dict):
        return _result(False, AVAILABILITY_UNKNOWN, "alternative water source requires an 'alternative' object")
    return _alternative(alternative, now, tank_max_age_s)
