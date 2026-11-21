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
