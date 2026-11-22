"""Versioned water-source contract (M3-D).

Both environments (open field + greenhouse) share this abstraction. A water source
is never inferred from a binary switch state and never fabricated:

  - Tank (continuous):   {"type": "tank", "tank": {"level_pct": {...}}}
                         continuous percentage evidence; compares against low_tank_pct.
  - Tank (float switch): {"type": "tank", "tank": {"float_switch": {
                             "state": "closed"|"open",           # physical switch state
                             "polarity": "closed_when_sufficient"|"closed_when_low",
                             "timestamp": <ISO>, "quality": "ok", "source": <str>}}}
                         A discrete on/off switch does NOT measure volume. The
                         physical polarity is REQUIRED for fixtures — it is never
                         inferred. Low/empty/unknown/stale/faulted conditions
                         block irrigation.
  - Network:             {"type": "network", "network": {
                             "availability": "available"|"unavailable"|"unknown",
                             "timestamp": <ISO>, "quality": "ok", "source": <str>}}
                         No tank-level interlocks apply; explicit availability evidence
                         is required. Unknown availability is NEVER sufficient.
  - Alternative:         {"type": "alternative", "alternative": {
                             "name": <supported name>,
                             "availability": "available"|"unavailable"|"unknown"|"faulted",
                             "timestamp": <ISO>, "quality": "ok", "source": <str>}}

Unknown or unsupported source types fail closed. No source may bypass the common
safety controls (dose/limits/cooldown/moisture).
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
    if raw_quality is None:
        return True
    if not isinstance(raw_quality, str):
        return False
    return raw_quality.strip().lower() in ("ok", "healthy")


def _result(ok, status, reason, *, provenance=None):
    return {
        "ok": ok,
        "status": status,
        "reason": reason,
        "provenance": provenance or {},
    }


def _continuous_tank(tank: dict, now, max_age_s, low_tank_pct):
    level = tank.get("level_pct")
    if not isinstance(level, dict):
        return _result(False, AVAILABILITY_UNKNOWN, "tank level_pct evidence is missing or not an object")
    ts, err = _parse_ts(level.get("timestamp"), "tank.level_pct.timestamp")
    if ts is None:
        return _result(False, AVAILABILITY_UNKNOWN, err, provenance={"type": "tank", "mode": "continuous_pct"})
    if not _quality_ok(level.get("quality")):
        return _result(False, AVAILABILITY_FAULTED, f"tank level quality is not ok: {level.get('quality')!r}",
                       provenance={"type": "tank", "mode": "continuous_pct", "quality": level.get("quality")})
    age, err = _freshness(ts, now, None)
    if age is None:
        return _result(False, AVAILABILITY_UNKNOWN, err or "tank level timestamp is invalid",
                       provenance={"type": "tank", "mode": "continuous_pct"})
    if age > max_age_s:
        return _result(False, AVAILABILITY_STALE, f"tank level evidence is stale ({age:.0f}s old; max {max_age_s}s)",
                       provenance={"type": "tank", "mode": "continuous_pct", "freshness_seconds": round(age, 1)})
    value = level.get("value")
    unit = (level.get("unit") or "").strip().lower()
    if unit != "%":
        return _result(False, AVAILABILITY_UNKNOWN, "tank level_pct unit must be explicitly '%'",
                       provenance={"type": "tank", "mode": "continuous_pct"})
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        return _result(False, AVAILABILITY_UNKNOWN, "tank level_pct value must be a finite number",
                       provenance={"type": "tank", "mode": "continuous_pct"})
    prov = {
        "type": "tank", "mode": "continuous_pct", "level_pct": float(value),
        "freshness_seconds": round(age, 1),
        "quality": level.get("quality", "ok"),
        "source": level.get("source"),
    }
    low = 0.0 if low_tank_pct is None else float(low_tank_pct)
    if float(value) <= low:
        return _result(False, AVAILABILITY_UNAVAILABLE,
                       f"tank level {value}% is at/below the {low}% minimum",
                       provenance=prov)
    return _result(True, AVAILABILITY_OK, "tank level is available", provenance=prov)


def _float_switch(tank: dict, now, max_age_s):
    sw = tank.get("float_switch")
    if not isinstance(sw, dict):
        return _result(False, AVAILABILITY_UNKNOWN, "tank float_switch evidence is missing or not an object")
    state = sw.get("state")
    polarity = sw.get("polarity")
    ts, err = _parse_ts(sw.get("timestamp"), "tank.float_switch.timestamp")
    if ts is None:
        return _result(False, AVAILABILITY_UNKNOWN, err, provenance={"type": "tank", "mode": "float_switch"})
    if not _quality_ok(sw.get("quality")):
        return _result(False, AVAILABILITY_FAULTED, f"float switch quality is not ok: {sw.get('quality')!r}",
                       provenance={"type": "tank", "mode": "float_switch", "quality": sw.get("quality")})
    age, err = _freshness(ts, now, None)
    if age is None:
        return _result(False, AVAILABILITY_UNKNOWN, err or "float switch timestamp is invalid",
                       provenance={"type": "tank", "mode": "float_switch"})
    if age > max_age_s:
        return _result(False, AVAILABILITY_STALE, f"float switch evidence is stale ({age:.0f}s old; max {max_age_s}s)",
                       provenance={"type": "tank", "mode": "float_switch", "freshness_seconds": round(age, 1)})
    # Explicit polarity/meaning is REQUIRED — never inferred.
    if polarity not in ("closed_when_sufficient", "closed_when_low"):
        return _result(False, AVAILABILITY_UNKNOWN,
                       "float switch polarity is required ('closed_when_sufficient' or 'closed_when_low'); never inferred from the switch state",
                       provenance={"type": "tank", "mode": "float_switch", "state": state, "polarity": polarity})
    if state not in ("closed", "open"):
        return _result(False, AVAILABILITY_UNKNOWN, "float switch state must be explicitly 'closed' or 'open'",
                       provenance={"type": "tank", "mode": "float_switch", "polarity": polarity})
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
    """
    now = now or datetime.now(timezone.utc)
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
        if "float_switch" in tank:
            return _float_switch(tank, now, tank_max_age_s)
        if "level_pct" in tank:
            return _continuous_tank(tank, now, tank_max_age_s, low_tank_pct)
        return _result(False, AVAILABILITY_UNKNOWN,
                       "tank water source requires either 'level_pct' or 'float_switch' evidence")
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
