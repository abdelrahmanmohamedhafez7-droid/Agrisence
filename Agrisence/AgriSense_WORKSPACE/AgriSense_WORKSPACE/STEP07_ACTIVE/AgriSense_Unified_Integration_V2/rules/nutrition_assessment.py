"""M3-C — Separate, scientifically bounded nutrient provenance and assessment.

This module is DISTINCT from Rule 2 crop-suitability scoring. It consumes the
normalized Rule 1 soil result (bare readings) PLUS optional top-level
structured nutrient entries, and reports an honest, evidence-bounded
nutrition assessment.

It does NOT:
  - add nutrient criteria to the Rule 2 weighted score
  - convert EC/pH/moisture into nutrient estimates
  - treat EC-derived NPK placeholders as independent measurements
  - fabricate missing nutrient values (no zero substitution)
  - print fertilizer doses, rates or treatment schedules
  - invent thresholds for a crop/stage/medium that are not published in this
    repository

Semantic classes (documented; no numeric range is claimed here):
  total                  — laboratory total nutrient (e.g. total N); NOT a
                           plant-available measurement
  plant_available        — laboratory/sensor value for the plant-available
                           fraction; MAY be compared against plant-available
                           criteria only
  device_reported        — unverified ZTS-3002 register read-back; never an
                           independent assay
  ec_derived_placeholder — EC-derived placeholder/computation; never a
                           nutrient measurement
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

from rules.rule1_soil_analysis import RANGES as _RULE1_RANGES

NUTRIENT_RANGES = {n: _RULE1_RANGES.get(n) for n in ("nitrogen", "phosphorus", "potassium")}

NUTRIENT_IDS = ("nitrogen", "phosphorus", "potassium")

UNIT_TO_MG_KG = {
    "mg/kg": 1.0,
    "ppm": 1.0,
    "g/kg": 1000.0,
}

METHOD_SEMANTICS = {
    # total nitrogen (laboratory total)
    "kjeldahl": "total",
    "total_nitrogen_kjeldahl": "total",
    # plant-available phosphorus / potassium (laboratory/sensor extraction)
    "mehlich3": "plant_available",
    "mehlich-3": "plant_available",
    "olsen_p": "plant_available",
    "olsen": "plant_available",
    "ammonium_acetate": "plant_available",
    "soln_extract_ammonium_acetate": "plant_available",
    # plant-available nitrogen (nitrate extraction)
    "anion_exchange_resin": "plant_available",
    "nitrate_extraction": "plant_available",
    "nitrate_anion_exchange": "plant_available",
}

VERIFIED_STATUSES = {"verified", "lab_verified", "calibrated"}
INCOMPLETE_STATUSES = {"pending", "unverified", "unknown", "not_provided", "uncalibrated", "incomplete"}

DEFAULT_MAX_AGE_SECONDS = 1800.0

SUPPORTED_NPK_MODES = {"ec_derived_placeholder", "device_reported_unverified", "independent_sensor", "lab_tested"}


def _number(v: Any) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    out = float(v)
    if not math.isfinite(out):
        return None
    return out


def _parse_timestamp(value: Any):
    if value is None:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed


def validate_nutrient(
    nutrient_id: str,
    entry: Any,
    *,
    npk_mode: str | None = None,
    now: datetime | None = None,
    max_age_seconds: float = DEFAULT_MAX_AGE_SECONDS,
) -> dict:
    """Validate a single structured nutrient entry.

    Returns a structured dict with keys: nutrient, value (float|None), unit,
    method, semantic_class, eligibility, errors, provenance, freshness_seconds.
    Eligibility is one of:
      missing | invalid | stale | ec_derived_placeholder |
      device_reported_unverified | unsupported_unit_method |
      declared_independent_with_incomplete_verification | valid_eligible
    """
    out = {
        "nutrient": nutrient_id,
        "value": None,
        "unit": None,
        "method": None,
        "semantic_class": None,
        "eligibility": "missing",
        "errors": [],
        "provenance": {},
        "freshness_seconds": None,
    }
    if entry is None:
        out["errors"].append("nutrient entry missing")
        return out
    if not isinstance(entry, dict):
        out["eligibility"] = "invalid"
        out["errors"].append("nutrient entry must be an object")
        return out

    if nutrient_id not in NUTRIENT_IDS:
        out["eligibility"] = "invalid"
        out["errors"].append(f"unsupported nutrient identity {nutrient_id!r}")
        return out

    # Value
    value = _number(entry.get("value"))
    if value is None:
        out["errors"].append("nutrient value must be a finite number")
        out["eligibility"] = "invalid"
        return out
    if value < 0:
        out["errors"].append("nutrient value must be non-negative")
        out["eligibility"] = "invalid"
        return out
    # Preserve the Rule 1 sensor-range validation for structured entries.
    _range = NUTRIENT_RANGES.get(nutrient_id)
    if isinstance(_range, tuple) and len(_range) == 3:
        _lo, _hi, _unit = _range
        if _lo is not None and value < _lo:
            out["errors"].append(f"outside supported sensor range {_lo}..{_hi}")
            out["eligibility"] = "invalid"
            return out
        if _hi is not None and value > _hi:
            out["errors"].append(f"outside supported sensor range {_lo}..{_hi}")
            out["eligibility"] = "invalid"
            return out
    out["value"] = value

    # Unit
    unit = entry.get("unit")
    if unit is not None and not isinstance(unit, str):
        out["errors"].append("unit must be a string when supplied")
        out["eligibility"] = "invalid"
        return out
    if isinstance(unit, str):
        unit_norm = unit.strip().lower()
        if unit_norm not in UNIT_TO_MG_KG:
            out["errors"].append(f"unsupported unit {unit!r}")
            out["eligibility"] = "unsupported_unit_method"
            return out
        out["unit"] = unit_norm

    # Mode-dependent classification (first-pass — independent of optional fields).
    method = entry.get("method")
    if isinstance(method, str):
        method = method.strip().lower() or None

    if npk_mode == "ec_derived_placeholder":
        out["eligibility"] = "ec_derived_placeholder"
        out["method"] = method
        out["semantic_class"] = "ec_derived_placeholder"
        out["provenance"] = {"value": out["value"], "unit": out["unit"], "method": method,
                             "semantics": "ec_derived_placeholder", "independent": False}
        return out

    if npk_mode == "device_reported_unverified" or npk_mode is None:
        out["eligibility"] = "device_reported_unverified"
        out["method"] = method
        out["semantic_class"] = "device_reported"
        out["provenance"] = {"value": out["value"], "unit": out["unit"], "method": method,
                             "semantics": "device_reported", "independent": False}
        return out

    if npk_mode not in ("independent_sensor", "lab_tested"):
        # Unknown/invalid mode → honest device-reported context.
        out["eligibility"] = "device_reported_unverified"
        out["method"] = method
        out["semantic_class"] = "device_reported"
        out["provenance"] = {"value": out["value"], "unit": out["unit"], "method": method,
                             "semantics": "device_reported", "independent": False}
        return out

    # Declared independent/lab. Verify method semantics and verification status.
    if method is None or method == "":
        out["errors"].append("method not declared for independent/lab nutrient")
        out["eligibility"] = "declared_independent_with_incomplete_verification"
        out["method"] = method
        out["semantic_class"] = "unknown"
        out["provenance"] = {"value": out["value"], "unit": out["unit"], "method": method,
                             "semantics": "unknown", "independent": True}
        return out

    semantic = METHOD_SEMANTICS.get(method)
    if semantic is None:
        out["eligibility"] = "unsupported_unit_method"
        out["errors"].append(f"unsupported/unknown method {method!r}")
        out["method"] = method
        out["semantic_class"] = "unknown"
        out["provenance"] = {"value": out["value"], "unit": out["unit"], "method": method,
                             "semantics": "unknown", "independent": True}
        return out
    out["method"] = method
    out["semantic_class"] = semantic

    # Verification status
    verification = entry.get("verification_status")
    if verification is not None and not isinstance(verification, str):
        out["errors"].append("verification_status must be a string when supplied")
        verification = None
    verification = verification.strip().lower() if isinstance(verification, str) else None

    # Freshness
    timestamp = entry.get("timestamp")
    parsed = _parse_timestamp(timestamp)
    if timestamp is not None and parsed is None:
        out["errors"].append("timestamp is not a valid timezone-aware ISO-8601 string")
        if out["eligibility"] != "invalid":
            out["eligibility"] = "invalid"
    if parsed is not None and now is not None:
        age = (now.astimezone(timezone.utc) - parsed.astimezone(timezone.utc)).total_seconds()
        out["freshness_seconds"] = max(0.0, age)
        if age > max_age_seconds:
            out["errors"].append(f"stale nutrient ({age:.0f}s old; max {max_age_seconds:.0f}s)")
            out["eligibility"] = "stale"
            out["provenance"] = {"value": out["value"], "unit": out["unit"], "method": method,
                                 "semantics": semantic, "independent": True,
                                 "verification_status": verification,
                                 "timestamp": parsed.isoformat()}
            return out
        if age < -5:
            out["errors"].append("nutrient timestamp is in the future")
            out["eligibility"] = "invalid"
            out["provenance"] = {"value": out["value"], "unit": out["unit"], "method": method,
                                 "semantics": semantic, "independent": True,
                                 "verification_status": verification,
                                 "timestamp": parsed.isoformat()}
            return out
    if out["eligibility"] in ("invalid", "unsupported_unit_method"):
        # Freshness/validation failure — do not fall through to valid_eligible.
        out["provenance"] = {"value": out["value"], "unit": out["unit"], "method": method,
                             "semantics": semantic, "independent": True,
                             "verification_status": verification,
                             "timestamp": parsed.isoformat() if parsed else None}
        return out

    # Lab-tested total-nutrient semantics are reported honestly but never
    # used as plant-available evidence.
    if semantic == "total":
        out["eligibility"] = "declared_independent_with_incomplete_verification"
        out["errors"].append("total-nutrient measurement is not plant-available; never compared against plant-available criteria")
        out["provenance"] = {"value": out["value"], "unit": out["unit"], "method": method,
                             "semantics": "total", "independent": True,
                             "verification_status": verification,
                             "timestamp": parsed.isoformat() if parsed else None}
        return out

    if verification is None or verification in INCOMPLETE_STATUSES:
        out["eligibility"] = "declared_independent_with_incomplete_verification"
        out["errors"].append(f"independent/lab verification status is incomplete ({verification!r})")
        out["provenance"] = {"value": out["value"], "unit": out["unit"], "method": method,
                             "semantics": semantic, "independent": True,
                             "verification_status": verification,
                             "timestamp": parsed.isoformat() if parsed else None}
        return out

    if verification not in VERIFIED_STATUSES:
        out["eligibility"] = "declared_independent_with_incomplete_verification"
        out["errors"].append(f"unsupported verification status {verification!r}")
        out["provenance"] = {"value": out["value"], "unit": out["unit"], "method": method,
                             "semantics": semantic, "independent": True,
                             "verification_status": verification,
                             "timestamp": parsed.isoformat() if parsed else None}
        return out

    # All checks passed: plant-available, verified semantics.
    out["eligibility"] = "valid_eligible"
    out["provenance"] = {
        "value": out["value"],
        "unit": out["unit"],
        "method": method,
        "semantics": semantic,
        "independent": True,
        "verification_status": verification,
        "timestamp": parsed.isoformat() if parsed else None,
        "sample_reference": entry.get("sample_reference"),
        "sample_depth": entry.get("sample_depth"),
        "lab_extraction_method": entry.get("lab_extraction_method"),
        "medium_context": entry.get("medium_context"),
        "source": entry.get("source"),
    }
    return out


def assess_nutrition(
    rule1_result: dict,
    *,
    structured_nutrients: dict | None = None,
    crop: str | None = None,
    stage: str | None = None,
    medium: str | None = None,
    now: datetime | None = None,
    max_age_seconds: float = DEFAULT_MAX_AGE_SECONDS,
) -> dict:
    """Assess nutrition eligibility from a normalized Rule 1 result.

    Parameters
    ----------
    rule1_result : normalized Rule 1 result (readings, invalid, npk_interpretation)
    structured_nutrients : optional structured per-nutrient entries (dict)
    crop, stage, medium, now, max_age_seconds : context/freshness

    Returns a structured assessment. It never fabricates values.
    """
    if not isinstance(rule1_result, dict):
        raise ValueError("rule1_result must be an object")
    now = (now or datetime.now(timezone.utc))
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")

    npk_interpretation = rule1_result.get("npk_interpretation", {})
    if not isinstance(npk_interpretation, dict):
        npk_interpretation = {}
    npk_mode = npk_interpretation.get("mode") if isinstance(npk_interpretation.get("mode"), str) else None
    if npk_mode not in SUPPORTED_NPK_MODES:
        npk_mode = None
    readings = rule1_result.get("readings", {})
    if not isinstance(readings, dict):
        readings = {}
    structured_nutrients = structured_nutrients if isinstance(structured_nutrients, dict) else {}

    eligible: list[dict] = []
    ineligible: list[dict] = []
    supplied: list[str] = []
    missing: list[str] = []
    bare_unverified: list[dict] = []
    limitations: list[str] = []

    context_notes = []
    if crop:
        context_notes.append(f"crop={crop!r}")
    if stage:
        context_notes.append(f"stage={stage!r}")
    if medium:
        context_notes.append(f"medium={medium!r}")

    for nid in NUTRIENT_IDS:
        structured_entry = structured_nutrients.get(nid)
        # Structured entry takes precedence for the eligibility decision.
        if structured_entry is not None:
            validated = validate_nutrient(nid, structured_entry, npk_mode=npk_mode, now=now, max_age_seconds=max_age_seconds)
            if validated["eligibility"] == "valid_eligible":
                supplied.append(nid)
                eligible.append({
                    "nutrient": nid,
                    "value": validated["provenance"].get("value"),
                    "unit": validated["provenance"].get("unit"),
                    "method": validated["provenance"].get("method"),
                    "semantics": validated["provenance"].get("semantics"),
                    "independent": True,
                    "verification_status": validated["provenance"].get("verification_status"),
                    "timestamp": validated["provenance"].get("timestamp"),
                    "freshness_seconds": validated.get("freshness_seconds"),
                    "sample_reference": validated["provenance"].get("sample_reference"),
                    "sample_depth": validated["provenance"].get("sample_depth"),
                })
            else:
                supplied.append(nid)
                ineligible.append({
                    "nutrient": nid,
                    "eligibility": validated["eligibility"],
                    "errors": validated["errors"],
                    "semantics": validated["semantic_class"],
                    "method": validated["method"],
                })
            continue

        # Bare reading present (no structured block) → honest unverified.
        reading = readings.get(nid)
        if reading is not None:
            value = reading.get("value") if isinstance(reading, dict) else reading
            unit = reading.get("unit") if isinstance(reading, dict) else None
            v_num = _number(value)
            if v_num is not None:
                bare_unverified.append({
                    "nutrient": nid,
                    "value": v_num,
                    "unit": unit,
                    "reason": "Bare reading present without structured provenance; never treated as independent evidence.",
                })
                supplied.append(nid)
                _bare_eligibility = "ec_derived_placeholder" if npk_mode == "ec_derived_placeholder" else "device_reported_unverified"
                _bare_semantics = "ec_derived_placeholder" if npk_mode == "ec_derived_placeholder" else "device_reported"
                ineligible.append({
                    "nutrient": nid,
                    "eligibility": _bare_eligibility,
                    "errors": ["bare reading; no structured provenance block"],
                    "semantics": _bare_semantics,
                    "method": reading.get("method") if isinstance(reading, dict) else None,
                })
            else:
                missing.append(nid)
            continue

        missing.append(nid)

    # Honest eligibility accounting.
    research_gap_reason = None
    what_reported = None
    what_not_reported = None
    if eligible:
        status = "assessment_available_bounded"
        research_gap_reason = ("No crop-specific/Egypt-specific plant-available NPK criterion or threshold for this crop/stage/medium is published in this repository. "
                                 "A scientifically defensible bounded interpretation is not available without independent source evidence.")
        what_reported = "Eligibility classification, provenance and supplied nutrient values with their units/methods/verification status only."
        what_not_reported = "Nutrient deficiency diagnosis, planting-safe target rates, fertilizer dosing, treatment schedules, or any crop-specific nutrient recommendation."
    elif supplied:
        status = "assessment_unavailable_ineligible"
        research_gap_reason = "No nutrient reading passes the documented eligibility gate, so no bounded interpretation is possible."
        what_reported = "Per-nutrient eligibility classification and provenance for transparency."
        what_not_reported = "Any agronomic interpretation."
    else:
        status = "not_applicable"
        research_gap_reason = "No structured nutrient evidence supplied; nothing to assess."
        what_reported = "Absence of nutrient evidence."
        what_not_reported = "Any agronomic interpretation."

    bounded_interpretation = [
        "Validated independent/lab plant-available nutrient readings are supplied and eligibility-classified. "
        "No crop-specific/Egypt-specific planting thresholds are published in this repository for this crop/stage/medium; "
        "no bounded agronomic interpretation beyond eligibility is asserted."
        if eligible else
        ("Nutrient readings are supplied but NONE are eligibility-validated for bounded interpretation. "
         "They are reported for transparency and never promoted to independent evidence." if supplied else
         "No validated nutrient evidence is supplied; nutrition assessment is reported as not-assessable.")
    ]

    limitations.append("This nutrition assessment is bounded to the documented eligibility classification; it is NOT a fertilizer recommendation.")
    limitations.append("No crop-specific/Egypt-specific NPK thresholds are published in this repository.")
    limitations.append("Plant-available vs total vs device-reported semantics are NOT interchangeable and are never mixed.")
    if bare_unverified:
        limitations.append("Bare numeric nutrient readings without structured provenance are never treated as independent measurements.")

    return {
        "nutrition_assessment": {
            "status": status,
            "scope": "NPK (nitrogen, phosphorus, potassium) only — documented M3-C scope",
            "npk_mode": npk_mode,
            "supplied": supplied,
            "eligible": eligible,
            "ineligible": ineligible,
            "missing": missing,
            "bare_unverified": bare_unverified,
            "context": context_notes or None,
            "bounded_interpretation": bounded_interpretation,
            "research_gap": {
                "research_gap": True,
                "reason": research_gap_reason,
                "what_is_reportable": what_reported,
                "what_is_not_reportable": what_not_reported,
            },
            "limitations": limitations,
        },
        "no_actuation": True,
    }
