"""Optional greenhouse-capability/structural context (P1-2).

The greenhouse may optionally declare structural/capability context that is
relevant to ventilation / heat-load / wind / rainfall feasibility: for example
a ventilation type and capacity, a declared heat-load rating, a wind shield,
roof coverage/insulation. This context is HONEST ADVISORY CONTEXT, never an
indoor/greenhouse sensor substitute and never an actuation or planting
decision.

Design rules (never violated):
  * Outdoor weather is advisory context only. It is never a substitute for
    indoor (greenhouse) sensors, never equipment-capacity evidence and never a
    ventilation/heat-load decision on its own.
  * No equipment is ever ASSUMED to exist. A capability field must be explicitly
    declared by the caller as caller-declared context; absence is honest.
  * Where no defensible decision relationship can be established — i.e. no
    evidence, no declared capacity, no structural configuration — the item is
    reported as informational_only with the exact scientific/measurement
    dependency needed before it could support a decision.
"""
from __future__ import annotations
from typing import Any

# Optional, validated capability fields. Booleans must be explicit booleans;
# numeric fields must be numeric within documented bounds. Unknown keys are
# rejected (never silently accepted).
CAPABILITY_FIELDS = {
    "ventilation_type": {"kind": "str", "required": False},
    "ventilation_capacity_m3_h": {"kind": "number", "min": 0.0, "required": False},
    "window_area_sqm": {"kind": "number", "min": 0.0, "required": False},
    "heat_load_kw": {"kind": "number", "min": 0.0, "required": False},
    "wind_shield_installed": {"kind": "bool", "required": False},
    "roof_coverage_percent": {"kind": "number", "min": 0.0, "max": 100.0, "required": False},
    "roof_insulation_installed": {"kind": "bool", "required": False},
    "ventilation_controls_present": {"kind": "bool", "required": False},
}


def _check(key, value):
    spec = CAPABILITY_FIELDS[key]
    kind = spec["kind"]
    if kind == "str":
        if value is not None and not (isinstance(value, str) and value.strip()):
            raise ValueError(f"greenhouse_capability.{key} must be a non-empty string when provided")
        return value.strip() if isinstance(value, str) else None
    if kind == "bool":
        if value is not None and not isinstance(value, bool):
            raise ValueError(f"greenhouse_capability.{key} must be a literal boolean (true or false) when provided; string/integer/null values are rejected")
        return bool(value) if value is not None else None
    if kind == "number":
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"greenhouse_capability.{key} must be numeric when provided")
        number = float(value)
        lo = spec.get("min")
        hi = spec.get("max")
        if lo is not None and number < lo:
            raise ValueError(f"greenhouse_capability.{key} must be >= {lo}")
        if hi is not None and number > hi:
            raise ValueError(f"greenhouse_capability.{key} must be <= {hi}")
        if number <= 0 and key != "roof_coverage_percent":
            raise ValueError(f"greenhouse_capability.{key} must be a positive number when provided")
        return number
    return value


def validate_greenhouse_capability(payload: Any) -> dict:
    """Validate an optional greenhouse-capability/structural context.

    Returns a normalized dict of declared fields (only fields explicitly
    provided); None when the payload is absent. Raises ValueError on shape
    violations. Absent fields are simply absent, never assumed.
    """
    if payload is None:
        return {}
    if not isinstance(payload, dict):
        raise ValueError("greenhouse_capability must be an object when provided")
    unknown = sorted(set(payload) - set(CAPABILITY_FIELDS))
    if unknown:
        raise ValueError(f"Unknown greenhouse_capability fields: {unknown}")
    out: dict = {}
    for key, value in payload.items():
        if value is None:
            continue  # explicit null clears the field honestly
        out[key] = _check(key, value)
    return out


def greenhouse_structural_context_block(capability: dict | None) -> dict:
    """Build the advisory, validated structural-context block.

    The block reports WHY each item is (not) decision-applicable. Outdoor
    weather is context only; no equipment is assumed; no decision is made.
    """
    capability = capability if isinstance(capability, dict) else {}
    declared = sorted(capability)
    items = [
        {
            "item": "ventilation",
            "status": "informational_only",
            "reason": (
                "Ventilation feasibility needs a validated ventilation type/capacity, an indoor/outdoor "
                "temperature differential measured from indoor sensors, and equipment ratings; it is not "
                "decision-applicable without those facts. Reported as advisory context only."
            ),
            "required_evidence_dependency": "validated indoor sensor differential + ventilation configuration + equipment ratings",
        },
        {
            "item": "heat_load",
            "status": "informational_only",
            "reason": (
                "Heat-load feasibility needs equipment heat-load ratings AND measured indoor temperature "
                "differential; the greenhouse is indoor-authoritative and outdoor weather is an advisory "
                "context only. No equipment is assumed to exist."
            ),
            "required_evidence_dependency": "equipment heat-load rating + validated indoor temperature differential",
        },
        {
            "item": "wind",
            "status": "informational_only",
            "reason": (
                "Wind feasibility needs wind-shield/roof coverage evidence AND a wind-speed reading; the "
                "outdoor wind speed is an advisory external context only, never a structural assumption."
            ),
            "required_evidence_dependency": "wind-shield/roof coverage evidence + outdoor wind-speed reading",
        },
        {
            "item": "rainfall",
            "status": "informational_only",
            "reason": (
                "Rainfall feasibility needs roof coverage/drainage evidence AND precipitation; the outdoor "
                "precipitation is an advisory external context only, never a structural assumption."
            ),
            "required_evidence_dependency": "roof coverage/drainage evidence + outdoor precipitation reading",
        },
    ]
    return {
        "policy": (
            "Greenhouse-capability/structural context is OPTIONAL, validated, caller-declared advisory context only. "
            "Outdoor weather is advisory; indoor greenhouse readings remain authoritative; no equipment is assumed. "
            "No decision is made from this block."
        ),
        "status": "advisory_contextual_only",
        "advisory_only": True,
        "capability_received": len(declared) > 0,
        "capability_declared_fields": declared,
        "capability_values": capability,
        "indoor_authoritative": True,
        "items": items,
    }


# ---------------------------------------------------------------------------
# Module: outdoor heat context (outdoor weather × declared capability)
# ---------------------------------------------------------------------------
# The outdoor temperature is an ADVISORY signal of outdoor heat that the greenhouse
# may have to absorb — NOT a verdict about indoor conditions and never a substitute
# for indoor sensor readings. The block exists so the external heat signal is
# honestly recorded instead of silently dropped (P1-B advisory evidence).
#
# Threshold policy — documented, crop-agnostic, engineering-assumption style:
#   < 30.0 °C  -> nominal      (ASAE EP406.4: most common vegetables do not need
#                                greenhouse temperatures above 30–32 °C on a typical day)
#   30.0-31.9  -> elevated     (~86–90 °F warning band: common warning point for many
#                                crops; ASAE EP406.4 upper-bound 30–32 °C general rule)
#   >= 32.0 °C -> critical     (~90 °F+ advisory ceiling: ASAE EP406.4 general rule
#                                "greenhouse temperatures should be limited to
#                                less than 30 to 32 °C"; pollination of tomatoes and
#                                peppers fails above 85–95 °F)
# These thresholds are crop-agnostic screening proxies (engineering assumptions),
# not crop-specific biology. No equipment performance is assumed or claimed:
# ventilation/cooling capacity is NOT verified and is never fabricated.
_HEAT_WARNING_C = 30.0
_HEAT_CRITICAL_C = 32.0


def greenhouse_outdoor_heat_context(outdoor_temperature_c, capability, *,
                                    indoor_observation_present=None) -> dict:
    """Build the advisory, validated outdoor-heat context block for a greenhouse.

    Inputs (caller-declared, never fabricated):
      outdoor_temperature_c: fresh, validated outdoor air temperature (°C) — or
        None/unusable, in which case the block is honestly unavailable.
      capability: validated greenhouse capability dict (ventilation_type,
        heat_load_kw, wind_shield_installed, ...). Absent capability never
        fabricates equipment.
      indoor_observation_present: whether indoor observations were received —
        used only for the honest note, never for a decision.

    Returns a transparent advisory-only block:
      status: "nominal" | "elevated" | "critical" | "unavailable"
      flags: {"outdoor_heat": "none"|"moderate"|"critical"}
      capability_declared_fields, capability_values: caller-declared facts
      notes: honest reasons, including what is NOT verified (cooling/ventilation
        capacity) and that indoor sensors remain authoritative.
    Never: an equipment performance claim, a suitability score, an actuation
    trigger, or a planting clearance.
    """
    capability = capability if isinstance(capability, dict) else {}
    declared = sorted(capability)
    temp = outdoor_temperature_c if isinstance(outdoor_temperature_c, (int, float)) and outdoor_temperature_c is not None else None
    temp_present = temp is not None and not isinstance(temp, bool)
    if temp_present:
        if temp >= _HEAT_CRITICAL_C:
            status, flag = "critical", "critical"
        elif temp >= _HEAT_WARNING_C:
            status, flag = "elevated", "moderate"
        else:
            status, flag = "nominal", "none"
    else:
        status, flag = "unavailable", "none"
    flags = {"outdoor_heat": flag}
    notes = []
    if status == "unavailable":
        notes.append(
            "Outdoor temperature unavailable (missing, stale, or unusable for scoring); "
            "heating context is honestly unavailable — no reading is fabricated.")
    else:
        notes.append(
            f"Outdoor air temperature {round(temp, 1)} °C (documented screening proxy, ASAE EP406.4 general rule "
            "30–32 °C ceiling; ~90 °F warning point for common crops).")
        if flag == "none":
            notes.append(
                "Outdoor heat is within the documented nominal band; indoor thermal comfort is still verified "
                "by indoor sensor readings, which remain authoritative.")
        elif flag == "moderate":
            notes.append(
                "Outdoor heat is in the warning band (~30–32 °C): indoor heat risk is NOT verified — no "
                "ventilation/cooling capacity is declared, so indoor temperature cannot be assumed safe. "
                "Indoor sensor readings remain authoritative.")
        else:
            notes.append(
                "Outdoor heat is above the documented ceiling (~32 °C): high indoor heat risk is likely — "
                "no ventilation/cooling capacity is declared, so indoor temperature CANNOT be assumed safe. "
                "Indoor sensor readings remain authoritative; consider cooling/ventilation before relying "
                "on the greenhouse.")
    if declared:
        notes.append(
            "Caller-declared capability (NOT equipment-verified): "
            + ", ".join(f"{k}={capability[k]!r}" for k in declared)
            + ". No equipment performance is assumed or verified here.")
    else:
        notes.append("No capability declared; nothing about cooling or ventilation capacity is assumed.")
    if indoor_observation_present:
        notes.append(
            "Indoor greenhouse observations were received; they remain authoritative for suitability.")
    else:
        notes.append(
            "Indoor greenhouse observations were NOT received; this block is the honest record of outdoor "
            "heat only — no indoor thermal verdict is made.")
    return {
        "policy": (
            "Outdoor heat context is ADVISORY-ONLY risk context built from the outdoor reading and the "
            "caller-declared capability. It is never a suitability score, never a cooling-performance "
            "claim, and never an actuation trigger. Indoor readings remain authoritative."),
        "status": status,
        "flags": flags,
        "advisory_only": True,
        "outdoor_temperature_c": round(float(temp), 1) if temp_present else None,
        "indoor_observation_present": bool(indoor_observation_present) if indoor_observation_present is not None else None,
        "capability_declared_fields": declared,
        "capability_values": capability,
        "thresholds": {"nominal_max_c": _HEAT_WARNING_C, "critical_c": _HEAT_CRITICAL_C},
        "indoor_authoritative": True,
        "notes": notes,
    }
