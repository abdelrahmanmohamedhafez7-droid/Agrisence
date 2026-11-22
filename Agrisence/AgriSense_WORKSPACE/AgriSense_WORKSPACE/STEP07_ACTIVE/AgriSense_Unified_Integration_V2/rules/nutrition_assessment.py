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

Method recognition is NUTRIENT-SPECIFIC: a method is recognized only for the
nutrient(s) for which it is a documented extraction/identity method. For
example, Olsen P is a plant-available phosphorus method and is NEVER accepted
for potassium or nitrogen.

Freshness (defect E): a live-sensor freshness window applies to
`independent_sensor` mode only. Laboratory samples are dated snapshots — no
implicit freshness window; the timestamp is validated (valid, timezone-aware,
not in the future) and freshness_seconds is reported, but stale-age rejection
applies only when the caller explicitly supplies `max_age_seconds`.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

from rules.rule1_soil_analysis import RANGES as _RULE1_RANGES

NUTRIENT_RANGES = {n: _RULE1_RANGES.get(n) for n in ("nitrogen", "phosphorus", "potassium")}

NUTRIENT_IDS = ("nitrogen", "phosphorus", "potassium")

# Canonical basis for all range checks and all comparisons: mg/kg (ppm-equivalent).
UNIT_TO_MG_KG = {
    "mg/kg": 1.0,
    "ppm": 1.0,
    "g/kg": 1000.0,
}

# Nutrient-specific method semantics. A method is recognized ONLY for the
# nutrient(s) for which it is a documented extraction/identity method.
METHOD_SEMANTICS_BY_NUTRIENT: dict[str, dict[str, str]] = {
    "nitrogen": {
        "kjeldahl": "total",
        "total_nitrogen_kjeldahl": "total",
        "anion_exchange_resin": "plant_available",
        "nitrate_extraction": "plant_available",
        "nitrate_anion_exchange": "plant_available",
    },
    "phosphorus": {
        "mehlich3": "plant_available",
        "mehlich-3": "plant_available",
        "olsen_p": "plant_available",
        "olsen": "plant_available",
        "ammonium_acetate": "plant_available",
        "soln_extract_ammonium_acetate": "plant_available",
    },
    "potassium": {
        "mehlich3": "plant_available",
        "mehlich-3": "plant_available",
        "ammonium_acetate": "plant_available",
        "soln_extract_ammonium_acetate": "plant_available",
    },
}

# Backward-compatibility alias (kept for external imports). NOT consulted for
# classification anymore: validation is per-nutrient via the map above.
METHOD_SEMANTICS: dict[str, str] = {}
for _n, _methods in METHOD_SEMANTICS_BY_NUTRIENT.items():
    for _method, _semantics in _methods.items():
        METHOD_SEMANTICS.setdefault(_method, _semantics)

# Verification statuses. A `verified`-family status is necessary but NOT
# sufficient: a supporting evidence reference (sample_reference / source /
# lab_extraction_method) must also be present for valid_eligible.
VERIFIED_STATUSES = {"verified", "lab_verified", "calibrated"}
INCOMPLETE_STATUSES = {
    "pending", "unverified", "unknown", "not_provided", "uncalibrated", "incomplete", "declared",
}

# Canonical live-sensor freshness window (seconds). Laboratory samples are NOT
# freshness-gated by default (no lab freshness window is claimed here).
DEFAULT_MAX_AGE_SECONDS = 1800.0
LIVE_SENSOR_MAX_AGE_SECONDS = 1800.0
LAB_DEFAULT_MAX_AGE_SECONDS: float | None = None

# Conflict detection between a structured entry and its bare Rule 1 reading
# (defect F). The two are compared on the common mg/kg basis; differences
# beyond this tolerance (absolute, or relative, whichever is larger) are
# reported as a conflict and never silently reconciled.
CONFLICT_TOLERANCE_MG_KG = 1.0
CONFLICT_RELATIVE_TOLERANCE = 0.01

SUPPORTED_NPK_MODES = {"ec_derived_placeholder", "device_reported_unverified", "independent_sensor", "lab_tested"}

# Supporting evidence reference fields (defect G). A verification status alone
# is never sufficient for valid_eligible; at least one supporting reference,
# strictly caller-declared and documented, is required.
SUPPORTING_EVIDENCE_FIELDS = ("sample_reference", "source", "lab_extraction_method")

# ---------------------------------------------------------------------------
# Criteria (synthetic test-only evidence-backed mechanism — production is empty)
# ---------------------------------------------------------------------------
# Default PRODUCTION criterion collection is intentionally EMPTY. No numeric
# production thresholds are ever published here; synthetic criteria exist
# only to prove the bounded-criterion mechanism, and are labelled test-only.
CRITERION_OPERATORS = {">=", "<=", ">", "<", "=="}
SUPPORTED_CRITERION_APPROVAL = {"test_only", "production_approved"}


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
    except (ValueError, OverflowError):
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed


def _tz_aware_now(now: Any) -> datetime | None:
    if isinstance(now, datetime) and (now.tzinfo is not None and now.utcoffset() is not None):
        return now
    if now is None:
        return datetime.now(timezone.utc)
    return None


def _norm_metadata(entry: dict, key: str) -> str | None:
    """Return a stripped string or None. Non-string values are treated as
    malformed (not supporting evidence), never silently coerced."""
    value = entry.get(key)
    if value is None:
        return None
    if isinstance(value, str):
        text = value.strip()
        return text if text else None
    return None


def _supporting_evidence(entry: dict) -> dict:
    """Supporting provenance references for a structured entry (defect G).
    Returns a dict of the fields present; an empty dict means the caller
    declared a verification status with NO supporting reference, which is
    NOT enough for valid_eligible."""
    evidence = {}
    for key in SUPPORTING_EVIDENCE_FIELDS:
        val = _norm_metadata(entry, key)
        if val is not None:
            evidence[key] = val
    if _norm_metadata(entry, "sample_depth") is not None:
        evidence["sample_depth"] = _norm_metadata(entry, "sample_depth")
    return evidence


def validate_nutrient(
    nutrient_id: str,
    entry: Any,
    *,
    npk_mode: str | None = None,
    now: datetime | None = None,
    max_age_seconds: float | None = None,
) -> dict:
    """Validate one structured nutrient entry.

    Returns a structured dict with keys: nutrient, value (float|None, mg/kg),
    unit (canonical mg/kg), method, semantic_class, eligibility, errors,
    provenance, freshness_seconds, supporting_evidence.

    Eligibility is one of:
      missing | invalid | stale | ec_derived_placeholder |
      device_reported_unverified | unsupported_unit_method |
      declared_independent_with_incomplete_verification | valid_eligible
    """
    out = {
        "nutrient": nutrient_id,
        "value": None,
        "unit": None,
        "original_value": None,
        "original_unit": None,
        "method": None,
        "semantic_class": None,
        "eligibility": "missing",
        "errors": [],
        "provenance": {},
        "freshness_seconds": None,
        "supporting_evidence": {},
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

    now = _tz_aware_now(now)
    if now is None:
        # Missing or naive now is not usable; treat entry as invalid rather
        # than fabricating a freshness result.
        out["eligibility"] = "invalid"
        out["errors"].append("now must be timezone-aware")
        return out

    # ---- Value (finite, non-negative, in the Rule 1 range after conversion) ----
    raw_value = entry.get("value")
    value_raw = _number(raw_value)
    if value_raw is None:
        out["errors"].append("nutrient value must be a finite number")
        out["eligibility"] = "invalid"
        return out
    if value_raw < 0:
        out["errors"].append("nutrient value must be non-negative")
        out["eligibility"] = "invalid"
        return out
    out["original_value"] = value_raw

    # ---- Unit (required for a declared value to be interpreted) ----
    unit_raw = entry.get("unit")
    if unit_raw is not None and not isinstance(unit_raw, str):
        out["errors"].append("unit must be a string when supplied")
        out["eligibility"] = "invalid"
        return out
    unit = unit_raw.strip().lower() if isinstance(unit_raw, str) else None
    if unit is not None:
        if unit not in UNIT_TO_MG_KG:
            out["errors"].append(f"unsupported unit {unit_raw!r}")
            out["eligibility"] = "unsupported_unit_method"
            return out
        out["unit"] = "mg/kg"
        out["original_unit"] = unit
        value = value_raw * UNIT_TO_MG_KG[unit]
    else:
        # Missing unit (defect A): not an error by itself for honest
        # device-reported context; but it can never reach valid_eligible.
        out["original_unit"] = None
        # No conversion basis; evaluate at face value but do not range-check
        # against a basis we have not proven.
        value = value_raw

    out["value"] = value

    # ---- Sensor range (checked on the converted mg/kg basis; defect D) ----
    if out["unit"] == "mg/kg":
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
    else:
        # No proven unit basis: do not invent a range for the value.
        out["errors"].append("unit missing or unsupported; sensor-range check deferred")

    # ---- Mode-dependent classification ----
    method = entry.get("method")
    if isinstance(method, str):
        method = method.strip().lower() or None
    else:
        method = None

    if npk_mode == "ec_derived_placeholder":
        out["eligibility"] = "ec_derived_placeholder"
        out["method"] = method
        out["semantic_class"] = "ec_derived_placeholder"
        out["provenance"] = {"value": out["value"], "unit": out["unit"],
                             "original_value": out["original_value"],
                             "original_unit": out["original_unit"],
                             "method": method,
                             "semantics": "ec_derived_placeholder", "independent": False}
        return out

    if npk_mode == "device_reported_unverified" or npk_mode is None:
        out["eligibility"] = "device_reported_unverified"
        out["method"] = method
        out["semantic_class"] = "device_reported"
        out["provenance"] = {"value": out["value"], "unit": out["unit"],
                             "original_value": out["original_value"],
                             "original_unit": out["original_unit"],
                             "method": method,
                             "semantics": "device_reported", "independent": False}
        return out

    if npk_mode not in ("independent_sensor", "lab_tested"):
        # Unknown/invalid mode → honest device-reported context.
        out["eligibility"] = "device_reported_unverified"
        out["method"] = method
        out["semantic_class"] = "device_reported"
        out["provenance"] = {"value": out["value"], "unit": out["unit"],
                             "original_value": out["original_value"],
                             "original_unit": out["original_unit"],
                             "method": method,
                             "semantics": "device_reported", "independent": False}
        return out

    # ---- Declared independent/lab mode (defects A, B, C, G, H) ----

    # Unit is required (defect A). A missing unit cannot be interpreted.
    if out["unit"] is None:
        out["errors"].append("unit is required for independent/lab nutrient entries")
        out["eligibility"] = "declared_independent_with_incomplete_verification"
        out["semantic_class"] = "unknown"
        out["provenance"] = {"value": out["value"], "unit": None,
                             "original_value": out["original_value"],
                             "original_unit": None,
                             "method": method,
                             "semantics": "unknown", "independent": True}
        return out

    # Method is required, and must be nutrient-specific (defect C).
    if method is None or method == "":
        out["errors"].append("method is required for independent/lab nutrient entries")
        out["eligibility"] = "declared_independent_with_incomplete_verification"
        out["semantic_class"] = "unknown"
        out["provenance"] = {"value": out["value"], "unit": out["unit"],
                             "original_value": out["original_value"],
                             "original_unit": out["original_unit"],
                             "method": None,
                             "semantics": "unknown", "independent": True}
        return out

    semantic = METHOD_SEMANTICS_BY_NUTRIENT.get(nutrient_id, {}).get(method)
    if semantic is None:
        out["eligibility"] = "unsupported_unit_method"
        out["errors"].append(f"unsupported/unknown method {method!r} for nutrient {nutrient_id!r}")
        out["method"] = method
        out["semantic_class"] = "unknown"
        out["provenance"] = {"value": out["value"], "unit": out["unit"],
                             "original_value": out["original_value"],
                             "original_unit": out["original_unit"],
                             "method": method,
                             "semantics": "unknown", "independent": True}
        return out
    out["method"] = method
    out["semantic_class"] = semantic

    # Total-nutrient semantics are never plant-available evidence.
    if semantic == "total":
        out["eligibility"] = "declared_independent_with_incomplete_verification"
        out["errors"].append("total-nutrient measurement is not plant-available; never compared against plant-available criteria")
        out["provenance"] = {"value": out["value"], "unit": out["unit"],
                             "original_value": out["original_value"],
                             "original_unit": out["original_unit"],
                             "method": method,
                             "semantics": "total", "independent": True}
        return out

    # ---- Verification status (defect G) ----
    verification_raw = entry.get("verification_status")
    if verification_raw is not None and not isinstance(verification_raw, str):
        out["errors"].append("verification_status must be a string when supplied")
        out["provenance"] = {"value": out["value"], "unit": out["unit"],
                             "original_value": out["original_value"],
                             "original_unit": out["original_unit"],
                             "method": method,
                             "semantics": semantic, "independent": True,
                             "verification_status": None,
                             "timestamp": None}
        out["eligibility"] = "declared_independent_with_incomplete_verification"
        return out
    verification = verification_raw.strip().lower() if isinstance(verification_raw, str) else None

    if verification is None or verification in INCOMPLETE_STATUSES:
        out["errors"].append(f"independent/lab verification status is incomplete ({verification!r})")
        out["eligibility"] = "declared_independent_with_incomplete_verification"
        out["provenance"] = {"value": out["value"], "unit": out["unit"],
                             "original_value": out["original_value"],
                             "original_unit": out["original_unit"],
                             "method": method,
                             "semantics": semantic, "independent": True,
                             "verification_status": verification,
                             "timestamp": _norm_metadata(entry, "timestamp")}
        return out

    if verification not in VERIFIED_STATUSES:
        out["errors"].append(f"unsupported verification status {verification!r}")
        out["eligibility"] = "declared_independent_with_incomplete_verification"
        out["provenance"] = {"value": out["value"], "unit": out["unit"],
                             "original_value": out["original_value"],
                             "original_unit": out["original_unit"],
                             "method": method,
                             "semantics": semantic, "independent": True,
                             "verification_status": verification,
                             "timestamp": _norm_metadata(entry, "timestamp")}
        return out

    # ---- Supporting evidence (defect G): a verification status alone is NOT ----
    # ---- sufficient. A supporting reference must be present. ----
    supporting_evidence = _supporting_evidence(entry)
    if not supporting_evidence:
        out["errors"].append("supporting evidence reference (sample_reference, source or lab_extraction_method) is required for valid_eligible")
        out["eligibility"] = "declared_independent_with_incomplete_verification"
        out["provenance"] = {"value": out["value"], "unit": out["unit"],
                             "original_value": out["original_value"],
                             "original_unit": out["original_unit"],
                             "method": method,
                             "semantics": semantic, "independent": True,
                             "verification_status": verification,
                             "timestamp": _norm_metadata(entry, "timestamp")}
        return out
    out["supporting_evidence"] = supporting_evidence

    # ---- Timestamp (required for valid_eligible; defect B) ----
    timestamp_raw = entry.get("timestamp")
    if timestamp_raw is None:
        out["errors"].append("timestamp is required for structured independent/lab nutrient entries")
        out["eligibility"] = "declared_independent_with_incomplete_verification"
        out["provenance"] = {"value": out["value"], "unit": out["unit"],
                             "original_value": out["original_value"],
                             "original_unit": out["original_unit"],
                             "method": method,
                             "semantics": semantic, "independent": True,
                             "verification_status": verification,
                             "timestamp": None}
        return out
    parsed = _parse_timestamp(timestamp_raw)
    if parsed is None:
        out["errors"].append("timestamp is not a valid timezone-aware ISO-8601 string")
        out["eligibility"] = "invalid"
        out["provenance"] = {"value": out["value"], "unit": out["unit"],
                             "original_value": out["original_value"],
                             "original_unit": out["original_unit"],
                             "method": method,
                             "semantics": semantic, "independent": True,
                             "verification_status": verification,
                             "timestamp": None}
        return out

    # ---- Freshness (defect E: lab samples have NO default window) ----
    try:
        age = (now.astimezone(timezone.utc) - parsed.astimezone(timezone.utc)).total_seconds()
    except (OverflowError, ValueError):
        age = None
    if age is not None:
        out["freshness_seconds"] = max(0.0, age)
        if age < -5:
            out["errors"].append("nutrient timestamp is in the future")
            out["eligibility"] = "invalid"
            out["provenance"] = {"value": out["value"], "unit": out["unit"],
                                 "original_value": out["original_value"],
                                 "original_unit": out["original_unit"],
                                 "method": method,
                                 "semantics": semantic, "independent": True,
                                 "verification_status": verification,
                                 "timestamp": parsed.isoformat()}
            return out

    # Effective freshness window: only live (independent_sensor) readings use
    # the default 1800s window. Laboratory samples use the caller-supplied
    # max_age_seconds, or no window at all (defect E).
    effective_max_age = max_age_seconds
    if effective_max_age is None and npk_mode == "independent_sensor":
        effective_max_age = LIVE_SENSOR_MAX_AGE_SECONDS
    if effective_max_age is not None:
        if not math.isfinite(effective_max_age) or effective_max_age < 0:
            out["errors"].append("max_age_seconds must be finite and non-negative")
            out["eligibility"] = "invalid"
            return out
        if age is not None and age > effective_max_age:
            out["errors"].append(f"stale nutrient ({age:.0f}s old; max {effective_max_age:.0f}s)")
            out["eligibility"] = "stale"
            out["provenance"] = {"value": out["value"], "unit": out["unit"],
                                 "original_value": out["original_value"],
                                 "original_unit": out["original_unit"],
                                 "method": method,
                                 "semantics": semantic, "independent": True,
                                 "verification_status": verification,
                                 "timestamp": parsed.isoformat()}
            return out

    # All checks passed: plant-available, verified, supported unit/method.
    out["eligibility"] = "valid_eligible"
    out["provenance"] = {
        "value": out["value"],
        "unit": out["unit"],
        "original_value": out["original_value"],
        "original_unit": out["original_unit"],
        "method": method,
        "semantics": semantic,
        "independent": True,
        "verification_status": verification,
        "timestamp": parsed.isoformat(),
        "sample_reference": supporting_evidence.get("sample_reference"),
        "sample_depth": supporting_evidence.get("sample_depth"),
        "lab_extraction_method": supporting_evidence.get("lab_extraction_method"),
        "source": supporting_evidence.get("source"),
        "medium_context": _norm_metadata(entry, "medium_context"),
    }
    return out


# ---------------------------------------------------------------------------
# Criteria evaluation (test-only synthetic mechanism)
# ---------------------------------------------------------------------------

def evaluate_criterion(
    criterion: Any,
    record: dict | None,
    context: dict | None = None,
) -> dict:
    """Evaluate one declared criterion for compatibility with one eligible
    structured record. Returns a per-criterion outcome with reasons.

    Compatibility requires:
      - criterion identity match (nutrient)
      - semantics match (total vs plant_available)
      - unit match (canonical mg/kg)
      - method match (when the criterion declares a method)
      - crop match (when the criterion declares a crop)
      - stage match (when the criterion declares a stage)
      - medium match (when the criterion declares a medium)
      - verification present (record must be eligible / verified)
      - provenance present (record must carry supporting evidence)
      - approval status recorded honestly (test_only vs production_approved)

    A criterion is NEVER production-usable unless its approval status is
    "production_approved" AND it is part of a production-approved collection.
    """
    context = context if isinstance(context, dict) else {}
    outcome = {
        "criterion_id": None,
        "compatible": False,
        "reasons": [],
        "approval_status": None,
        "use_allowed": False,
        "outcome": "not_evaluated",
    }
    if not isinstance(criterion, dict):
        outcome["reasons"].append("criterion must be an object")
        outcome["outcome"] = "not_evaluated"
        return outcome

    criterion_id = criterion.get("criterion_id")
    outcome["criterion_id"] = criterion_id if isinstance(criterion_id, str) and criterion_id.strip() else None
    approval_status = criterion.get("approval_status")
    if not isinstance(approval_status, str) or approval_status.strip().lower() not in SUPPORTED_CRITERION_APPROVAL:
        outcome["approval_status"] = None
        outcome["reasons"].append("criterion approval_status must be one of 'test_only' or 'production_approved' when supplied")
        outcome["outcome"] = "not_evaluated"
        return outcome
    approval_status = approval_status.strip().lower()
    outcome["approval_status"] = approval_status

    if record is None or not isinstance(record, dict):
        outcome["reasons"].append("no eligible record supplied for criterion evaluation")
        outcome["outcome"] = "not_evaluated"
        return outcome

    reasons = []

    def _declared(value):
        return isinstance(value, str) and value.strip()

    # Nutrient identity
    c_nutrient = criterion.get("nutrient")
    if not _declared(c_nutrient):
        reasons.append("criterion must declare a nutrient identity")
    elif str(c_nutrient).strip().lower() != record.get("nutrient"):
        reasons.append(f"nutrient mismatch: criterion {c_nutrient!r} vs record {record.get('nutrient')!r}")

    # Semantics
    c_semantics = criterion.get("semantics")
    if not _declared(c_semantics):
        reasons.append("criterion must declare a semantics class")
    elif str(c_semantics).strip().lower() != str(record.get("semantics") or "").strip().lower():
        reasons.append(f"semantics mismatch: criterion {c_semantics!r} vs record {record.get('semantics')!r}")

    # Unit
    c_unit = criterion.get("unit")
    if not _declared(c_unit):
        reasons.append("criterion must declare a unit")
    else:
        c_unit_norm = str(c_unit).strip().lower()
        if c_unit_norm not in UNIT_TO_MG_KG:
            reasons.append(f"criterion unit {c_unit!r} is not a supported unit")
        elif str(record.get("unit") or "").strip().lower() != "mg/kg":
            reasons.append(f"unit mismatch: criterion {c_unit_norm!r} vs record unit {record.get('unit')!r}")

    # Method (optional)
    c_method = criterion.get("method")
    if _declared(c_method):
        if str(record.get("method") or "").strip().lower() != str(c_method).strip().lower():
            reasons.append(f"method mismatch: criterion {c_method!r} vs record {record.get('method')!r}")

    # Crop (optional)
    c_crop = criterion.get("crop")
    if _declared(c_crop):
        rec_crop = context.get("crop")
        if not _declared(rec_crop) or str(rec_crop).strip().lower() != str(c_crop).strip().lower():
            reasons.append(f"crop mismatch: criterion {c_crop!r} vs context {rec_crop!r}")

    # Stage (optional)
    c_stage = criterion.get("stage")
    if _declared(c_stage):
        rec_stage = context.get("stage")
        if not _declared(rec_stage) or str(rec_stage).strip().lower() != str(c_stage).strip().lower():
            reasons.append(f"stage mismatch: criterion {c_stage!r} vs context {rec_stage!r}")

    # Medium (optional)
    c_medium = criterion.get("medium")
    if _declared(c_medium):
        rec_medium = context.get("medium")
        if not _declared(rec_medium) or str(rec_medium).strip().lower() != str(c_medium).strip().lower():
            reasons.append(f"medium mismatch: criterion {c_medium!r} vs context {rec_medium!r}")

    # Verification requirement (criterion expects verified record)
    if bool(criterion.get("verification_required", True)):
        if record.get("verification_status") not in VERIFIED_STATUSES:
            reasons.append("verification not satisfied (record is not verified-eligible)")

    # Provenance requirement
    if bool(criterion.get("provenance_required", True)):
        if not record.get("supporting_evidence"):
            reasons.append("supporting provenance reference absent")

    outcome["reasons"] = reasons
    outcome["compatible"] = not reasons

    # use_allowed: never for test-only criteria in a production context.
    outcome["use_allowed"] = (
        outcome["compatible"]
        and approval_status == "production_approved"
    )

    if approval_status != "production_approved":
        outcome["outcome"] = "test_only" if outcome["compatible"] else "not_compatible"
    elif outcome["compatible"]:
        outcome["outcome"] = "production_compatible"
    else:
        outcome["outcome"] = "not_compatible"
    return outcome


def criterion_interpretation(criterion: dict, record: dict) -> dict:
    """Bounded interpretation against a compatible criterion's declared
    (test-only or production) band. The criterion declares the band; this
    function never invents one."""
    band = criterion.get("declared_band")
    result = {"within": None, "declared_band": None, "statement": None}
    if not isinstance(band, dict):
        result["statement"] = "criterion declares no band; no bounded interpretation asserted"
        return result
    operator = band.get("operator")
    threshold = band.get("threshold")
    if not isinstance(operator, str) or operator not in CRITERION_OPERATORS:
        result["statement"] = "criterion band operator is not supported"
        return result
    threshold_num = _number(threshold)
    if threshold_num is None:
        result["statement"] = "criterion band threshold is not a finite number"
        return result

    value = record.get("value")
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(float(value)):
        result["statement"] = "record value is not a finite number"
        return result
    value = float(value)
    within = (
        value >= threshold_num if operator == ">=" else
        value <= threshold_num if operator == "<=" else
        value > threshold_num if operator == ">" else
        value < threshold_num if operator == "<" else
        abs(value - threshold_num) <= 1e-12 if operator == "==" else
        None
    )
    band_unit = band.get("unit", "mg/kg")
    result["declared_band"] = {"operator": operator, "threshold": threshold_num, "unit": band_unit}
    if within is None:
        result["statement"] = "criterion operator not recognised"
        return result
    if within:
        result["statement"] = f"value {value:.2f} mg/kg is within the criterion band ({operator} {threshold_num:.2f} {band_unit})"
    else:
        result["statement"] = f"value {value:.2f} mg/kg is OUTSIDE the criterion band ({operator} {threshold_num:.2f} {band_unit})"
    result["within"] = within
    return result


def assess_nutrition(
    rule1_result: dict,
    *,
    structured_nutrients: dict | None = None,
    crop: str | None = None,
    stage: str | None = None,
    medium: str | None = None,
    now: datetime | None = None,
    max_age_seconds: float | None = None,
    criteria: list | None = None,
) -> dict:
    """Assess nutrition eligibility from a normalized Rule 1 result.

    Parameters
    ----------
    rule1_result : normalized Rule 1 result (readings, invalid, npk_interpretation)
    structured_nutrients : optional structured per-nutrient entries (dict)
    crop, stage, medium, now, max_age_seconds : context/freshness
    criteria : optional synthetic/test-only criterion declarations to evaluate
        (default production collection is EMPTY — no production thresholds)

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

    context_for_criteria = {"crop": crop, "stage": stage, "medium": medium}

    for nid in NUTRIENT_IDS:
        structured_entry = structured_nutrients.get(nid)
        bare_reading = readings.get(nid)

        # Validate bare reading only for conflict detection; the bare value is
        # never promoted to independent evidence.
        bare_norm = None
        if bare_reading is not None:
            _bare_val = bare_reading.get("value") if isinstance(bare_reading, dict) else bare_reading
            _bare_unit = bare_reading.get("unit") if isinstance(bare_reading, dict) else None
            _bare_num = _number(_bare_val)
            if _bare_num is not None:
                bare_norm = _normalize_bare(_bare_num, _bare_unit)

        # Structured entry takes precedence for the eligibility decision.
        if structured_entry is not None:
            validated = validate_nutrient(nid, structured_entry, npk_mode=npk_mode, now=now, max_age_seconds=max_age_seconds)
            # Conflict detection (defect F): compare structured value against
            # bare Rule 1 reading on the common mg/kg basis.
            conflict = None
            if (bare_norm is not None and bare_norm.get("value_mg_kg") is not None
                    and validated.get("unit") == "mg/kg" and validated.get("value") is not None):
                diff = abs(float(validated["value"]) - bare_norm["value_mg_kg"])
                tolerance = max(CONFLICT_TOLERANCE_MG_KG, CONFLICT_RELATIVE_TOLERANCE * max(abs(float(validated["value"])), abs(bare_norm["value_mg_kg"])))
                if diff > tolerance:
                    conflict = {
                        "structured_value_mg_kg": float(validated["value"]),
                        "bare_value_mg_kg": bare_norm["value_mg_kg"],
                        "unit": "mg/kg",
                        "tolerance": tolerance,
                        "difference": diff,
                        "reason": "structured nutrient value conflicts with bare Rule 1 reading; never silently reconciled",
                    }

            if validated["eligibility"] == "valid_eligible":
                if conflict is not None:
                    # Conflict: structured value is NOT promoted. Keep evidence
                    # transparent and never silently average or reconcile.
                    validation_errors = list(validated["errors"]) + ["structured value conflicts with bare Rule 1 reading"]
                    ineligible.append({
                        "nutrient": nid,
                        "eligibility": "declared_independent_with_incomplete_verification",
                        "errors": validation_errors,
                        "semantics": validated["semantic_class"],
                        "method": validated["method"],
                        "value": validated["value"],
                        "unit": validated["unit"],
                        "conflict": conflict,
                    })
                    supplied.append(nid)
                    bare_unverified.append({
                        "nutrient": nid,
                        "value": bare_norm["value_mg_kg"],
                        "unit": "mg/kg",
                        "reason": "Bare reading present without structured provenance; never treated as independent evidence.",
                    })
                    continue
                record = {
                    "nutrient": nid,
                    "value": validated["provenance"].get("value"),
                    "unit": validated["provenance"].get("unit"),
                    "original_value": validated["provenance"].get("original_value"),
                    "original_unit": validated["provenance"].get("original_unit"),
                    "method": validated["provenance"].get("method"),
                    "semantics": validated["provenance"].get("semantics"),
                    "independent": True,
                    "verification_status": validated["provenance"].get("verification_status"),
                    "timestamp": validated["provenance"].get("timestamp"),
                    "freshness_seconds": validated.get("freshness_seconds"),
                    "sample_reference": validated["provenance"].get("sample_reference"),
                    "sample_depth": validated["provenance"].get("sample_depth"),
                    "supporting_evidence": validated.get("supporting_evidence"),
                    "conflict": False,
                }
                eligible.append(record)
                supplied.append(nid)
                continue
            # Not valid_eligible: record the structured entry honestly.
            record_ineligible = {
                "nutrient": nid,
                "eligibility": validated["eligibility"],
                "errors": list(validated["errors"]),
                "semantics": validated["semantic_class"],
                "method": validated["method"],
                "value": validated.get("value"),
                "unit": validated.get("unit"),
                "supporting_evidence": validated.get("supporting_evidence"),
            }
            if conflict is not None:
                record_ineligible["conflict"] = conflict
                record_ineligible["errors"].append("structured value conflicts with bare Rule 1 reading")
            ineligible.append(record_ineligible)
            supplied.append(nid)
            if bare_norm is not None:
                bare_unverified.append({
                    "nutrient": nid,
                    "value": bare_norm["value_mg_kg"],
                    "unit": "mg/kg",
                    "reason": "Bare reading present without structured provenance; never treated as independent evidence.",
                })
            continue

        # No structured entry: bare Rule 1 reading is unverified, never independent.
        if bare_reading is not None:
            _bare_val = bare_reading.get("value") if isinstance(bare_reading, dict) else bare_reading
            _bare_unit = bare_reading.get("unit") if isinstance(bare_reading, dict) else None
            _bare_num = _number(_bare_val)
            if _bare_num is not None:
                bare_unverified.append({
                    "nutrient": nid,
                    "value": bare_norm["value_mg_kg"] if bare_norm else _bare_num,
                    "unit": "mg/kg" if bare_norm else _bare_unit,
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
                    "method": bare_reading.get("method") if isinstance(bare_reading, dict) else None,
                })
            else:
                missing.append(nid)
            continue

        missing.append(nid)

    # ---- Criteria evaluation (synthetic / test-only; production empty) ----
    criteria_input = criteria if isinstance(criteria, list) else []
    criteria_evaluation: list[dict] = []
    compatible_count = 0
    bound_interpretation_statements: list[str] = []
    for criterion in criteria_input:
        # A criterion is evaluated against every eligible record for the
        # nutrient it declares.
        c_nutrient = criterion.get("nutrient") if isinstance(criterion, dict) else None
        c_nutrient = str(c_nutrient).strip().lower() if isinstance(c_nutrient, str) else None
        matched = False
        for rec in eligible:
            if c_nutrient and rec.get("nutrient") != c_nutrient:
                continue
            outcome = evaluate_criterion(criterion, rec, context_for_criteria)
            outcome["record_nutrient"] = rec.get("nutrient")
            criteria_evaluation.append(outcome)
            matched = True
            if outcome["compatible"]:
                compatible_count += 1
                band_result = criterion_interpretation(criterion, rec)
                statement = band_result.get("statement")
                interp = {
                    "criterion_id": outcome.get("criterion_id"),
                    "approval_status": outcome.get("approval_status"),
                    "nutrient": rec.get("nutrient"),
                    "value": rec.get("value"),
                    "within_band": band_result.get("within"),
                    "statement": statement,
                }
                bound_interpretation_statements.append(interp)
        if not matched:
            # No eligible record matches the nutrient declared by the criterion.
            outcome = evaluate_criterion(criterion, None, context_for_criteria)
            criteria_evaluation.append(outcome)

    production_approved_count = sum(1 for e in criteria_evaluation if e.get("approval_status") == "production_approved" and e.get("compatible"))
    test_only_compatible_count = sum(1 for e in criteria_evaluation if e.get("approval_status") == "test_only" and e.get("compatible"))

    # ---- Honest eligibility accounting + status ----
    status_notes: list[str] = []
    research_gap_reason = None
    what_reported = None
    what_not_reported = None

    if eligible:
        if test_only_compatible_count > 0 or production_approved_count > 0:
            status = "bounded_interpretation_available"
            research_gap_reason = ("A synthetic test-only criterion is evaluated for mechanism proof; "
                                   "production approval is NOT granted — no production-approved criterion collection "
                                   "is published." if test_only_compatible_count > 0 and production_approved_count == 0 else
                                   "A production-approved criterion was evaluated.")
            what_reported = "Eligibility classification, provenance, and a bounded interpretation at a declared criterion band."
            what_not_reported = "Nutrient deficiency diagnosis, planting-safe target rates, fertilizer dosing, treatment schedules, or any crop-specific nutrient recommendation."
        elif criteria_input and compatible_count == 0:
            status = "no_compatible_criterion"
            research_gap_reason = "Evidence is supplied but no compatible criterion (production-approved or test-only) matches the eligible record; interpretation is unavailable."
            what_reported = "Eligibility classification and provenance only; criterion compatibility outcomes reported for transparency."
            what_not_reported = "Any agronomic interpretation beyond eligibility and the explicit research gap."
        else:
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

    # bounded_interpretation summary text
    if eligible:
        if status == "bounded_interpretation_available":
            interp_lines = [
                "Eligibility is valid and a declared criterion band was evaluated.",
                "The declared criterion is synthetic/test-only and is NOT production-approved; "
                "no production threshold is published." if test_only_compatible_count > 0 else
                "The declared criterion is production-approved; no Egypt-specific validation is claimed.",
            ]
            for interp in bound_interpretation_statements:
                interp_lines.append(f"[{interp['approval_status']}] criterion {interp['criterion_id']!r}: {interp['statement']}.")
        elif status == "no_compatible_criterion":
            interp_lines = [
                "Evidence supplied, but no provided criterion is compatible with the eligible record "
                "(identity/semantics/unit/method/crop/stage/medium/verification/provenance/approval).",
                "Interpretation is unavailable; eligibility remains reported honestly.",
            ]
        else:
            interp_lines = [
                "Validated independent/lab plant-available nutrient readings are supplied and eligibility-classified. "
                "No crop-specific/Egypt-specific plant-available NPK criterion is published in this repository; "
                "no bounded agronomic interpretation beyond eligibility is asserted."
            ]
    elif supplied:
        interp_lines = [
            "Nutrient readings are supplied but NONE are eligibility-validated for bounded interpretation. "
            "They are reported for transparency and never promoted to independent evidence."
        ]
    else:
        interp_lines = [
            "No validated nutrient evidence is supplied; nutrition assessment is reported as not-assessable."
        ]

    limitations.append("This nutrition assessment is bounded to the documented eligibility classification; it is NOT a fertilizer recommendation.")
    limitations.append("No crop-specific/Egypt-specific NPK thresholds are published in this repository.")
    limitations.append("Plant-available vs total vs device-reported semantics are NOT interchangeable and are never mixed.")
    if bare_unverified:
        limitations.append("Bare numeric nutrient readings without structured provenance are never treated as independent measurements.")
    if criteria_input:
        limitations.append("Criteria supplied in-call are synthetic/test-only or declared; production default collection is EMPTY — no production thresholds are published.")

    criteria_block = {
        "production_approved": [],
        "incall_count": len(criteria_input),
        "evaluation": criteria_evaluation,
        "compatible_count": compatible_count,
        "test_only_compatible_count": test_only_compatible_count,
        "no_compatible_criterion": bool(criteria_input) and compatible_count == 0 and bool(eligible),
        "production_default_collection_empty": True,
    }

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
            "bounded_interpretation": interp_lines,
            "research_gap": {
                "research_gap": True,
                "reason": research_gap_reason,
                "what_is_reportable": what_reported,
                "what_is_not_reportable": what_not_reported,
            },
            "criteria": criteria_block,
            "limitations": limitations,
        },
        "no_actuation": True,
    }


def _normalize_bare(value: float, unit: Any) -> dict | None:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    num = float(value)
    if not math.isfinite(num):
        return None
    unit_norm = None
    if isinstance(unit, str) and unit.strip():
        unit_norm = unit.strip().lower()
    if unit_norm and unit_norm not in UNIT_TO_MG_KG:
        # Unknown unit: honest reporting without conversion — cannot compare.
        return {"value_mg_kg": None, "original_unit": unit_norm}
    factor = UNIT_TO_MG_KG.get(unit_norm, 1.0) if unit_norm else 1.0
    return {"value_mg_kg": num * factor, "original_unit": unit_norm}
