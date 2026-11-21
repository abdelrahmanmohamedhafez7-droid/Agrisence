"""Rule 2 (comprehensive): profile-driven multi-crop suitability assessment.

This module is the authoritative crop Rule 2 for every profile-supported crop.
The team builtin rule2_crop_suitability.py remains frozen as the pinned trusted
artifact; this comprehensive engine serves all 18 catalog crops and integrates:
  - soil criteria: pH, EC (mS/cm), soil moisture (%VWC), soil temperature (°C)
  - greenhouse air observations when supplied and stage/period are explicitly
    selected: air temperature, RH, CO2, DLI (per stage/daypart when configured)
  - open-field external weather when supplied: crop-specific optimal/stress bands

Verified vs provisional weather evidence (P1-1):
  * A fresh, timestamp-checked, unit-verified, provenance-identifiable reading
    is scored and reported with weather_scored=true.
  * A raw legacy numeric payload (no timestamp/status) is evaluated ONLY as a
    provisional advisory evaluation, honestly labeled weather_provisional=true.
    It is EXCLUDED from the authoritative evaluated subset: it does not
    contribute to the final_index numerator, partial_score, completeness,
    coverage, status, ranking or recommendation eligibility. It remains visible
    in criteria as an explanation and is treated as missing/unverified for
    scoring.
  * Ambiguous-°C, stale, future-dated, invalid, missing and provider-failure
    weather is never scored; it is reported insufficient_data.

Kept honest:
  * missing/stale/quality-failed/method-incompatible readings are NEVER scored
  * unsupported crops/environments/media are excluded with a reason
  * all thresholds are research-backed estimates; nothing here is a planting
    clearance, an agronomic certification, a probability of success, or a
    seasonal forecast.
"""
from __future__ import annotations
import math
from typing import Any

from rules.greenhouse_observations import inspect_observation, OBSERVATION_UNITS

OPEN_FIELD_WEIGHTS = {
    "ph": 0.30, "ec": 0.22, "soil_moisture": 0.20, "soil_temperature": 0.08,
    "weather_temperature": 0.20,
}
GREENHOUSE_WEIGHTS = {
    "ph": 0.22, "ec": 0.20, "soil_moisture": 0.13, "soil_temperature": 0.05,
    "air_temperature": 0.22, "air_humidity": 0.05, "co2_ppm": 0.08, "dli_mol": 0.07,
}
SCORE_BY_STATUS = {"suitable_per_available": 1.0, "needs_adjustment": 0.5}

def _weather_piecewise_score(value, opt_lo, opt_hi, stress_min, stress_max):
    """Piecewise-linear score in [0,1] over the crop-specific declared
    optimal/stress bands (profile-driven, deterministic).

    1.0 inside [opt_lo, opt_hi]. Below opt_lo: linear from 1.0 at opt_lo down
    to 0.0 at stress_min (or 0.5 when stress_min is not declared). Above
    opt_hi: linear from 1.0 at opt_hi down to 0.0 at stress_max (or 0.5 when
    stress_max is not declared). Outside the stress anchor: 0.0.
    """
    if opt_lo is None or opt_hi is None:
        return None
    v = float(value)
    if not math.isfinite(v):
        return None
    if opt_lo <= v <= opt_hi:
        return 1.0
    if v < opt_lo:
        if stress_min is not None and v < stress_min:
            return 0.0
        if (stress_min is not None and opt_lo > stress_min):
            return round((v - stress_min) / (opt_lo - stress_min), 4)
        return 0.5
    if stress_max is not None and v > stress_max:
        return 0.0
    if (stress_max is not None and stress_max > opt_hi):
        return round((stress_max - v) / (stress_max - opt_hi), 4)
    return 0.5


def _band_criterion_score(status, value, metric):
    """Binary band-based score (transparent): suitable -> 1.0, needs_adjustment -> 0.5.

    Used for soil and greenhouse criteria whose profiles declare only a band
    (no stress anchors). Continuous interpolation is NOT invented.
    """
    if status == "suitable_per_available":
        return 1.0
    if status == "needs_adjustment":
        return 0.5
    return None


# ---------------------------------------------------------------------------
# B3 — dynamic, profile-anchored criterion scoring
# ---------------------------------------------------------------------------
# Continuous interpolation is only ever built from anchors the profile declares
# (min/max band edges, optional declared stress/critical anchors, target
# tolerance). When anchors are absent the score is an honest binary band map
# and is labelled as such — no invented curves. Critical anchors are emitted
# as a `critical` flag so the caller can cap the final index honestly instead
# of presenting a severe deviation as a high-suitability score.

# ---------------------------------------------------------------------------
# P0-A — documented generic anchor policy
# ---------------------------------------------------------------------------
# Where a profile declares only a band, the engine may derive DEMONSTRABLE
# engineering/assumption anchors from the declared band edges. Derivation rules
# are documented here and nowhere else, and every result is labelled with
# anchor_provenance="engineering_assumption" — these are NOT crop-specific
# biological thresholds and are never presented as such. Where the profile
# declares explicit anchors (e.g. literature-supported critical anchors), the
# declared anchors win. No anchor is ever invented silently: the criterion
# result carries the derived anchors and the derivation note.

def _derive_generic_anchors(spec, key):
    """Derive transparent engineering anchors for a spec that has none.

    Returns (spec_copy, note). The copy is never mutated in place.
    Derivation margins are documented generic rules, not biology:
      range (pH, soil_moisture, soil_temperature): >= 0 margin band-edge = ±8 for temp.
      greenhouse air (flat range spec): ±5 °C for air temp, ±15 for RH.
      co2_ppm: min-100 / max+500 (engineering assumption).
      dli_mol: min-5 / max+15 (engineering assumption).
      maximum_threshold (EC): critical_max = max(4.0 FAO saline threshold, 2x declared max).
      minimum_threshold: critical_min = min - max(4.0, 2x declared min)... see code.
    """
    if not isinstance(spec, dict):
        return spec, None
    out = dict(spec)
    interp = out.get("interpretation", "range") or "range"
    lo = out.get("min"); hi = out.get("max")
    lo_f = float(lo) if isinstance(lo, (int, float)) else None
    hi_f = float(hi) if isinstance(hi, (int, float)) else None
    note_parts = []
    if interp == "maximum_threshold":
        if isinstance(hi_f, float) and not (isinstance(out.get("critical_max"), (int, float)) and float(out["critical_max"]) > hi_f):
            crit = max(4.0, round(2.0 * hi_f, 2))
            out["critical_max"] = crit
            note_parts.append(f"critical_max={crit} (max(4.0 FAO saline threshold, 2x declared max {hi_f}); engineering assumption)")
    elif interp == "minimum_threshold":
        if isinstance(lo_f, float) and not (isinstance(out.get("critical_min"), (int, float)) and float(out["critical_min"]) < lo_f):
            crit = max(0.0, round(lo_f - max(1.0, lo_f * 0.5), 2))
            out["critical_min"] = crit
            note_parts.append(f"critical_min={crit} (generic derivation; engineering assumption)")
    else:
        has = isinstance(out.get("stress_min"), (int, float)) and isinstance(out.get("stress_max"), (int, float))
        if not has:
            if key == "ph":
                out["stress_min"] = round((lo_f if lo_f is not None else 0.0) - 1.0, 2)
                out["stress_max"] = round((hi_f if hi_f is not None else 0.0) + 1.0, 2)
                note_parts.append("stress anchors = band ±1.0 pH (engineering assumption; literature bands are declared in the profile)")
            elif key == "soil_moisture":
                out["stress_min"] = round((lo_f if lo_f is not None else 0.0) - 15.0, 1)
                out["stress_max"] = round((hi_f if hi_f is not None else 0.0) + 15.0, 1)
                note_parts.append("stress anchors = band ±15% VWC (engineering assumption)")
            elif key in ("soil_temperature", "air_temperature"):
                margin = 8.0 if key == "soil_temperature" else 5.0
                out["stress_min"] = round((lo_f if lo_f is not None else 0.0) - margin, 1)
                out["stress_max"] = round((hi_f if hi_f is not None else 0.0) + margin, 1)
                note_parts.append(f"stress anchors = band ±{margin}°C (engineering assumption)")
            elif key == "air_humidity":
                out["stress_min"] = round((lo_f if lo_f is not None else 0.0) - 15.0, 1)
                out["stress_max"] = round((hi_f if hi_f is not None else 0.0) + 15.0, 1)
                note_parts.append("stress anchors = band ±15 RH points (engineering assumption)")
            elif key == "co2_ppm":
                out["stress_min"] = round((lo_f if lo_f is not None else 0.0) - 100.0, 1)
                out["stress_max"] = round((hi_f if hi_f is not None else 0.0) + 500.0, 1)
                note_parts.append("stress anchors = band -100/+500 ppm (engineering assumption)")
            elif key == "dli_mol":
                out["stress_min"] = round(max(0.0, (lo_f if lo_f is not None else 0.0) - 5.0), 1)
                out["stress_max"] = round((hi_f if hi_f is not None else 0.0) + 15.0, 1)
                note_parts.append("stress anchors = band -5/+15 mol/m² (engineering assumption)")
    if note_parts:
        out["_derived_anchor_note"] = "; ".join(note_parts)
        out["anchor_provenance"] = "engineering_assumption_derived"
    return out, (out.get("_derived_anchor_note"))


def _dynamic_criterion_score(value, spec, key, *, status=None):
    """Compute the criterion score, score basis and flags for one criterion.

    Returns (score, basis, extra) where `extra` may carry `critical` (bool),
    `limitation` (str) and `score_anchors` (dict). Returns (None, None, {})
    when the value cannot be scored honestly.
    """
    if not isinstance(spec, dict):
        return None, None, {"limitation": "no profile specification; not scored"}
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(float(value)):
        return None, None, {"limitation": "non-numeric value; not scored"}
    v = float(value)
    spec, derived_note = _derive_generic_anchors(spec, key)
    interpretation = spec.get("interpretation", "range") or "range"
    engineering_limitation = None
    if spec.get("anchor_provenance") == "engineering_assumption_derived":
        engineering_limitation = (
            "Stress/critical anchors are generic engineering assumptions derived from the declared "
            f"band ({derived_note}); not crop-specific biological thresholds. Sensitivity should be "
            "checked against local field validation before any agronomic use."
        )

    if interpretation == "maximum_threshold":
        hi = spec.get("max")
        if not isinstance(hi, (int, float)):
            return None, None, {"limitation": "profile_threshold_missing"}
        critical_max = spec.get("critical_max")
        if v <= float(hi):
            return 1.0, "threshold_within_limit", {"score_anchors": {"max": float(hi)}}
        # Above the declared limit (yield-loss onset region).
        if critical_max is not None and isinstance(critical_max, (int, float)) and float(critical_max) > float(hi):
            cm = float(critical_max)
            if v >= cm:
                return 0.0, "critical_stress_anchor", {"critical": True,
                                                      "score_anchors": {"max": float(hi), "critical_max": cm},
                                                      "anchor_provenance": spec.get("anchor_provenance"),
                                                      "limitation": engineering_limitation}
            score = max(0.0, 1.0 - (v - float(hi)) / (cm - float(hi)))
            return round(score, 4), "threshold_piecewise_declared", {"score_anchors": {"max": float(hi), "critical_max": cm}, "anchor_provenance": spec.get("anchor_provenance"), "limitation": engineering_limitation}
        return 0.5, "binary_band_map_no_critical_anchor", {
            "limitation": "Above declared threshold; no declared critical anchor — deviation scoring is NOT invented.",
            "score_anchors": {"max": float(hi)}}

    if interpretation == "minimum_threshold":
        lo = spec.get("min")
        if not isinstance(lo, (int, float)):
            return None, None, {"limitation": "profile_threshold_missing"}
        critical_min = spec.get("critical_min")
        if v >= float(lo):
            return 1.0, "threshold_within_limit", {"score_anchors": {"min": float(lo)}}
        if critical_min is not None and isinstance(critical_min, (int, float)) and float(critical_min) < float(lo):
            cm = float(critical_min)
            if v <= cm:
                return 0.0, "critical_stress_anchor", {"critical": True,
                                                      "score_anchors": {"min": float(lo), "critical_min": cm},
                                                      "anchor_provenance": spec.get("anchor_provenance"),
                                                      "limitation": engineering_limitation}
            score = max(0.0, 1.0 - (float(lo) - v) / (float(lo) - cm))
            return round(score, 4), "threshold_piecewise_declared", {"score_anchors": {"min": float(lo), "critical_min": cm}, "anchor_provenance": spec.get("anchor_provenance"), "limitation": engineering_limitation}
        return 0.5, "binary_band_map_no_critical_anchor", {
            "limitation": "Below declared minimum; no declared critical anchor — deviation scoring is NOT invented.",
            "score_anchors": {"min": float(lo)}}

    if interpretation == "target":
        target = spec.get("value")
        if not isinstance(target, (int, float)):
            return None, None, {"limitation": "profile_threshold_missing"}
        tolerance = spec.get("tolerance")
        tol = float(tolerance) if isinstance(tolerance, (int, float)) else None
        if tol is not None and abs(v - float(target)) <= tol:
            return 1.0, "target_within_tolerance", {"score_anchors": {"value": float(target), "tolerance": tol}}
        # Outside tolerance: no declared clearance/decay anchor, do not invent one.
        return 0.5, "binary_band_map_no_tolerance_anchor", {
            "limitation": "Outside declared target tolerance; no declared decay anchor — deviation scoring is NOT invented.",
            "score_anchors": {"value": float(target)}}

    # range interpretation (default)
    lo = spec.get("min"); hi = spec.get("max")
    if not isinstance(lo, (int, float)) and not isinstance(hi, (int, float)):
        return None, None, {"limitation": "profile_threshold_missing"}
    lo_f = float(lo) if isinstance(lo, (int, float)) else None
    hi_f = float(hi) if isinstance(hi, (int, float)) else None
    stress_min = spec.get("stress_min"); stress_max = spec.get("stress_max")
    in_range = (lo_f is None or v >= lo_f) and (hi_f is None or v <= hi_f)
    if in_range:
        # Good-band anchors (profile-declared): 1.0 inside the good band.
        good_min = spec.get("good_min"); good_max = spec.get("good_max")
        good_anchors = isinstance(good_min, (int, float)) and isinstance(good_max, (int, float)) and float(good_min) <= float(good_max)
        basis = "within_range"
        extra: dict = {}
        if good_anchors:
            extra["score_anchors"] = {"min": lo_f, "max": hi_f, "good_min": float(good_min), "good_max": float(good_max)}
        elif spec.get("stress_min") is not None or spec.get("stress_max") is not None:
            extra["score_anchors"] = {"min": lo_f, "max": hi_f,
                                     "stress_min": spec.get("stress_min"), "stress_max": spec.get("stress_max")}
        if spec.get("anchor_provenance") == "engineering_assumption_derived":
            extra["anchor_provenance"] = "engineering_assumption_derived"
            extra["limitation"] = engineering_limitation
        return 1.0, basis, extra
    # Outside the declared range. Continuous decay only toward declared anchors.
    if v < lo_f:
        if stress_min is not None and isinstance(stress_min, (int, float)):
            sm = float(stress_min)
            if v <= sm:
                return 0.0, "below_stress_anchor_critical", {"critical": True,
                                                          "score_anchors": {"min": lo_f, "stress_min": sm},
                                                          "anchor_provenance": spec.get("anchor_provenance"),
                                                          "limitation": engineering_limitation}
            if lo_f > sm:
                score = round((v - sm) / (lo_f - sm), 4)
                return score, "piecewise_linear_declared_band", {"score_anchors": {"min": lo_f, "stress_min": sm},
                                                                "anchor_provenance": spec.get("anchor_provenance"),
                                                                "limitation": engineering_limitation}
        return 0.5, "binary_band_map_no_stress_anchors", {
            "limitation": "Below declared minimum; no declared stress anchor — deviation scoring is NOT invented.",
            "score_anchors": {"min": lo_f, "max": hi_f}}
    # v > hi_f
    if stress_max is not None and isinstance(stress_max, (int, float)):
        sx = float(stress_max)
        if v >= sx:
            return 0.0, "above_stress_anchor_critical", {"critical": True,
                                                       "score_anchors": {"min": lo_f, "max": hi_f, "stress_max": sx},
                                                       "anchor_provenance": spec.get("anchor_provenance"),
                                                       "limitation": engineering_limitation}
        if sx > hi_f:
            score = round((sx - v) / (sx - hi_f), 4)
            return score, "piecewise_linear_declared_band", {"score_anchors": {"min": lo_f, "max": hi_f, "stress_max": sx},
                                                            "anchor_provenance": spec.get("anchor_provenance"),
                                                            "limitation": engineering_limitation}
    return 0.5, "binary_band_map_no_stress_anchors", {
        "limitation": "Above declared maximum; no declared stress anchor — deviation scoring is NOT invented.",
        "score_anchors": {"min": lo_f, "max": hi_f}}


def _classify_field(field, *, presence, applicability, reason, provenance=None):
    """One classified field record. `applicability` is one of:
    scored | contextual_modifier | optional_missing | required_missing |
    invalid_or_stale | redundant_correlated | not_applicable | research_unsupported |
    informational_only

    informational_only = the field is received and reported honestly, but it is
    NOT connected to any downstream decision (e.g. greenhouse outdoor weather,
    advisory-only forecast detail). It must never be presented as a decision
    modifier.
    """
    return {
        "field": field,
        "presence": presence,
        "applicability": applicability,
        "reason": reason,
        "provenance": provenance,
    }

def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    out = float(value)
    return out if math.isfinite(out) else None


def _normalize_ec(value: float, source_unit: str | None, target: str | None) -> tuple[float | None, str | None]:
    if source_unit is None or target is None or source_unit == target:
        return value, None
    if target == "mS/cm" and source_unit in ("µS/cm", "uS/cm", "μS/cm"):
        return value * 0.001, None
    if target in ("µS/cm", "uS/cm", "μS/cm") and source_unit == "mS/cm":
        return value * 1000.0, None
    return None, f"unit_mismatch:{source_unit}->{target}"


def _normalize_moisture_unit(value: float, source_unit: str | None, target: str | None) -> tuple[float | None, str | None]:
    if source_unit is None or target is None or source_unit == target:
        return value, None
    t = str(target).lower(); s = str(source_unit).lower()
    if t == "%vwc" and s in ("m3/m3", "m³/m³", "cm3/cm3", "cm³/cm³", "fraction"):
        return value * 100.0, None
    if t == "%vwc" and s in ("%", "percent", "pct", "%vwc"):
        return value, None
    if t in ("%", "percent", "pct") and s in ("%vwc", "%", "percent", "pct"):
        return value, None
    if t == "fraction" and s == "%vwc":
        return value / 100.0, None
    return None, f"unit_mismatch:{source_unit}->{target}"


def _range_status(value: float, spec: dict) -> tuple[str, dict]:
    """Evaluate value against a profile spec (range / maximum_threshold / minimum_threshold / target)."""
    interpretation = spec.get("interpretation", "range")
    lo, hi = spec.get("min"), spec.get("max")
    if interpretation == "maximum_threshold":
        if not isinstance(hi, (int, float)):
            return "insufficient_data", {"reason": "profile_threshold_missing"}
        if value > float(hi):
            return "needs_adjustment", {"direction": "above", "value": value, "target": float(hi)}
        return "suitable_per_available", {"value": value, "target": float(hi)}
    if interpretation == "minimum_threshold":
        if not isinstance(lo, (int, float)):
            return "insufficient_data", {"reason": "profile_threshold_missing"}
        if value < float(lo):
            return "needs_adjustment", {"direction": "below", "value": value, "target": float(lo)}
        return "suitable_per_available", {"value": value, "target": float(lo)}
    if interpretation == "target":
        v = spec.get("value")
        if not isinstance(v, (int, float)):
            return "insufficient_data", {"reason": "profile_threshold_missing"}
        tolerance = spec.get("tolerance")
        if isinstance(tolerance, (int, float)) and abs(value - float(v)) <= float(tolerance):
            return "suitable_per_available", {"value": value, "target": float(v)}
        return "needs_adjustment", {"direction": "above" if value > float(v) else "below",
                                     "value": value, "target": float(v)}
    # default: range
    if hi is None and lo is None:
        return "insufficient_data", {"reason": "profile_threshold_missing"}
    if lo is not None and value < float(lo):
        return "needs_adjustment", {"direction": "below", "value": value,
                                     "target": [lo, hi] if hi is not None else lo}
    if hi is not None and value > float(hi):
        return "needs_adjustment", {"direction": "above", "value": value,
                                     "target": [lo, hi] if lo is not None else hi}
    return "suitable_per_available", {"value": value,
                                      "target": [lo, hi] if lo is not None and hi is not None else (lo if lo is not None else hi)}


def _soil_reading(reading: Any) -> tuple[float | None, str | None, str | None, str | None]:
    if reading is None:
        return None, None, None, "measurement_missing"
    if isinstance(reading, dict):
        quality = reading.get("quality", "ok")
        if quality not in (None, "ok", "good"):
            return None, reading.get("unit"), reading.get("method"), f"measurement_quality_{quality}"
        return _number(reading.get("value")), reading.get("unit"), reading.get("method"), None
    return _number(reading), None, None, None


# P0-D — EC/nutrient method-compatibility contract.
# EC values are only comparable to the profile's yield-loss-onset thresholds
# (ECe-type) when measured with a verified-comparable method. Unknown,
# device-reported or undocumented methods are never silently treated as
# comparable ECe. Provisional non-comparable methods are reported honestly as
# screening-only and are excluded from the authoritative evaluated subset.
EC_METHOD_COMPATIBILITY = {
    "saturated_paste": "verified_comparable",        # FAO saturated-paste ECe (comparable to profile ECe thresholds)
    "soil_water_1:2": "provisional_non_comparable",  # dilution-extract EC, not ECe-comparable
    "soil_water_1:1": "provisional_non_comparable",
    "substrate_pour_through": "provisional_non_comparable",  # substrate leachate EC, not ECe-comparable
}
OTHER_METHOD_COMPATIBILITY = {
    "thermistor": "verified_comparable",
    "device_temp": "verified_comparable",
    "soil_water_1:2": "verified_comparable",  # pH dilution method
    "saturated_paste": "verified_comparable",  # pH saturated extract
    "soil_water_1:1": "verified_comparable",
    "substrate_pour_through": "provisional_non_comparable",  # substrate pH (not ECe)
    # NOTE: gravimetric/tensiometer/capacitance_* are NOT in this map. They are
    # moisture-specific and handled by the P0-3 moisture contract in
    # _criterion_soil (see _moisture_method_compatibility), never by this map.
}

# --- P0-3: soil moisture comparability (unit- and method-specific) ---
# Reference: NRCS SSIR 45 (Soil Survey Laboratory Information Manual v2.0):
#   theta_v = (theta_m x rho_b) / rho_w   (volumetric water content from
#   gravimetric water content needs the bulk density of the soil).
# Reference: Oregon State Extension EM-9868: tensiometers report soil water
#   tension/matric potential (kPa/centibar), NOT soil water content; capacitance
#   sensors are "accurate if site calibrated (2-3%)" and need soil-specific
#   calibration. Gravimetric moisture is weight-based and cannot be compared to
#   a %VWC profile without a documented conversion + bulk-density evidence.
_MATRIC_POTENTIAL_UNITS = {"kPa", "kpa", "centibar", "cbar", "centibar",
                           "cmh2o", "cmh2O", "cm water", "m water", "mb", "mbar",
                           "millibar", "hPa", "hp", "bar", "psi"}
_GRAVIMETRIC_FRACTION_UNITS = {"g/g", "kg/kg", "fraction", "dimensionless", "v/w", "w/w"}
_GRAVIMETRIC_PERCENT_UNITS = {"%", "percent", "pct", "%mass", "%gm", "g/g_pct"}
_GRAVIMETRIC_VOLUMETRIC_UNITS = {"%vwc", "m3/m3", "m³/m³", "cm3/cm3", "cm³/cm³"}
_WATER_DENSITY_KG_M3 = 1000.0  # NRCS SSIR45 convention (water at standard temp)


def _bulk_density_kg_m3(reading):
    """Extract bulk-density evidence from a moisture reading (or None).

    Only explicitly documented units are accepted, never guessed:
      - bulk_density_kg_m3 / bulk_density_kg/m3  (numeric, 0..5000 kg/m3)
      - bulk_density_g_cm3 / bulk_density_g/cm3  (numeric, 0..5 g/cm3)
    A bare numeric `bulk_density` without a unit is unusable evidence.
    """
    if not isinstance(reading, dict):
        return None
    for key in ("bulk_density_kg_m3", "bulk_density_kg/m3", "bulk_density_kg_per_m3"):
        val = reading.get(key)
        number = _number(val)
        if number is not None and 0.0 < number <= 5000.0:
            return float(number)
    for key in ("bulk_density_g_cm3", "bulk_density_g/cm3", "bulk_density_g_per_cm3"):
        val = reading.get(key)
        number = _number(val)
        if number is not None and 0.0 < number <= 5.0:
            return float(number) * 1000.0
    return None


def _conversion_documented(reading):
    """Acknowledge the conversion is documented (NRCS/em-9868 basis)."""
    if not isinstance(reading, dict):
        return False
    if reading.get("conversion_documented") is True:
        return True
    basis = reading.get("conversion_basis")
    return isinstance(basis, str) and bool(basis.strip())


def _gravimetric_to_volumetric(value, unit, bulk_density_kg_m3):
    """Convert a gravimetric water content to a volumetric water content fraction.

    NRCS SSIR45: theta_v = (theta_m x rho_b) / rho_w.
    `unit` must already be a documented gravimetric unit.
    Returns a fraction (0..1) or None.
    """
    if not isinstance(unit, str):
        return None
    key = unit.strip().lower()
    if key in _GRAVIMETRIC_FRACTION_UNITS:
        gravimetric_fraction = float(value)
        if not (0.0 <= gravimetric_fraction <= 1.0):
            return None
    elif key in _GRAVIMETRIC_PERCENT_UNITS:
        if not (0.0 <= float(value) <= 100.0):
            return None
        gravimetric_fraction = float(value) / 100.0
    else:
        return None
    return gravimetric_fraction * float(bulk_density_kg_m3) / _WATER_DENSITY_KG_M3


def _moisture_method_compatibility(method, spec, reading):
    """P0-3: unit- and method-specific soil moisture comparability.

    Returns (status, reason_or_None) where status is one of:
      verified_comparable | provisional_non_comparable | not_comparable | unknown
    (a)  calibrated genuine VWC (capacitance_calibrated) -> verified_comparable
        ONLY when the profile unit is %VWC-compatible.
    (b)  gravimetric -> verified_comparable ONLY with a documented conversion
        and explicit bulk-density evidence and a documented gravimetric unit.
        Without the evidence the value is provisional screening, never verified VWC.
    (c)  tensiometer -> verified_comparable ONLY for a matric-potential
        criterion (spec unit is a matric-potential unit); otherwise
        provisional_non_comparable.
    (d)  capacitance_generic -> provisional_non_comparable, never independently
        verified VWC.
    """
    if method is None:
        return "unknown", "method_not_declared"
    spec_unit = str((spec or {}).get("unit") or "").strip().lower()
    is_matric_potential_spec = spec_unit in _MATRIC_POTENTIAL_UNITS
    is_vwc_spec = spec_unit in _GRAVIMETRIC_VOLUMETRIC_UNITS or spec_unit in ("fraction", "v/v", "dimensionless")
    if method == "capacitance_calibrated":
        if is_vwc_spec:
            return "verified_comparable", None
        return "provisional_non_comparable", "calibrated_capacitance_not_comparable_to_spec_unit"
    if method == "capacitance_generic":
        return "provisional_non_comparable", "generic_capacitance_not_calibrated"
    if method == "gravimetric":
        bd = _bulk_density_kg_m3(reading)
        appropriate = isinstance(reading, dict) and str(reading.get("unit") or "").strip().lower() in (
            _GRAVIMETRIC_FRACTION_UNITS | _GRAVIMETRIC_PERCENT_UNITS)
        if bd is not None and appropriate and _conversion_documented(reading):
            return "verified_comparable_gravimetric", None
        return "provisional_non_comparable", "gravimetric_without_documented_conversion_or_bulk_density"
    if method == "tensiometer":
        if is_matric_potential_spec:
            return "verified_comparable", None
        return "provisional_non_comparable", "tensiometer_not_a_water_content_method"
    return "not_comparable", "method_not_in_profile_methods"


def _method_compatibility(key, method):
    """Classify a method for the criterion. Returns
    verified_comparable | provisional_non_comparable | not_comparable | unknown."""
    if method is None:
        return "unknown"
    if key == "ec":
        return EC_METHOD_COMPATIBILITY.get(method, "not_comparable")
    return OTHER_METHOD_COMPATIBILITY.get(method, "not_comparable")


def _criterion_soil(key, spec, reading, declared_method, medium):
    if not isinstance(spec, dict):
        return None
    unit = spec.get("unit")
    value, source_unit, reading_method, issue = _soil_reading(reading)
    if issue:
        result = {"status": "insufficient_data", "reason": "measurement_missing" if issue == "measurement_missing" else "measurement_invalid",
                  "profile_status": spec.get("status", "unspecified"), "unit": unit}
        if issue != "measurement_missing":
            result["detail"] = issue
        return result
    if value is None:
        return {"status": "insufficient_data", "reason": "measurement_missing",
                "profile_status": spec.get("status", "unspecified"), "unit": unit}
    moisture_conversion = None  # P0-3 documented gravimetric conversion
    if key == "ec":
        value, unit_error = _normalize_ec(value, source_unit, unit)
    elif key == "soil_moisture":
        spec_unit = str(unit or "").strip().lower()
        is_gravimetric_method = (reading_method or declared_method) == "gravimetric"
        if is_gravimetric_method:
            # P0-3 (b): gravimetric requires a documented conversion + bulk-density
            # evidence + a documented gravimetric unit before comparison with a
            # %VWC profile. Verification gates the conversion, not the other way around.
            bd = _bulk_density_kg_m3(reading)
            appropriate = isinstance(reading, dict) and str(reading.get("unit") or "").strip().lower() in (
                _GRAVIMETRIC_FRACTION_UNITS | _GRAVIMETRIC_PERCENT_UNITS)
            if bd is not None and appropriate and _conversion_documented(reading):
                # Preserve the raw value through the conversion; only a
                # failure assigns a unit_error.
                volumetric_fraction = _gravimetric_to_volumetric(value, source_unit, bd)
                unit_error = None
                if volumetric_fraction is None:
                    value, unit_error = None, "gravimetric_conversion_failed"
                else:
                    if spec_unit in ("%vwc", "%", "percent", "pct"):
                        value = volumetric_fraction * 100.0
                    elif spec_unit in ("fraction", "dimensionless", "v/v"):
                        value = volumetric_fraction
                    elif spec_unit in ("m3/m3", "m³/m³", "cm3/cm3", "cm³/cm³"):
                        value = volumetric_fraction  # m3/m3 and cm3/cm3 are dimensionless
                    else:
                        value, unit_error = None, f"gravimetric_conversion_target_not_supported:{spec_unit}"
                    if unit_error is None:
                        moisture_conversion = {
                            "basis": "NRCS SSIR45: theta_v = (theta_m x rho_b)/rho_w (rho_w = 1000 kg/m3)",
                            "bulk_density_kg_m3": round(bd, 1),
                            "source_unit": source_unit,
                        }
            else:
                # Not verifiable as VWC without the evidence: do not compare.
                value, unit_error = None, (
                    "gravimetric_requires_documented_conversion_and_bulk_density_evidence")
        else:
            value, unit_error = _normalize_moisture_unit(value, source_unit, unit)
            # Deliberate hardening: generic capacitance is NOT a verified VWC
            # method. It is still normalized for display but never reaches the
            # verified-comparable path (see _moisture_method_compatibility below).
    else:
        value, unit_error = value, None
    if unit_error:
        reason = "measurement_unit_mismatch"
        if unit_error == "gravimetric_requires_documented_conversion_and_bulk_density_evidence":
            reason = "measurement_method_not_comparable"
        return {"status": "insufficient_data", "reason": reason,
                "detail": unit_error, "profile_status": spec.get("status", "unspecified"),
                **({"limitations": [
                    "Gravimetric moisture is a weight-based measurement, not volumetric. "
                    "It is never treated as verified VWC without a documented conversion and bulk-density evidence."]}
                   if unit_error == "gravimetric_requires_documented_conversion_and_bulk_density_evidence" else {})}
    method = reading_method or declared_method
    accepted = spec.get("methods")
    if isinstance(accepted, list) and accepted:
        if method is None:
            method_status = "unverified_method"
        elif method in accepted:
            method_status = "declared"
        else:
            return {"status": "insufficient_data", "reason": "measurement_method_not_applicable",
                    "accepted_methods": accepted, "provided_method": method,
                    "profile_status": spec.get("status", "unspecified")}
    else:
        method_status = None
    allowed_media = spec.get("media")
    if isinstance(allowed_media, list) and allowed_media and medium is not None and medium not in allowed_media:
        return {"status": "insufficient_data", "reason": "growing_medium_not_applicable",
                "accepted_media": allowed_media, "provided_medium": medium,
                "profile_status": spec.get("status", "unspecified")}
    status, detail = _range_status(value, spec)
    result = {"status": status, "unit": unit or source_unit,
              "profile_status": spec.get("status", "unspecified"),
              "interpretation": spec.get("interpretation", "range"),
              "reference_ids": spec.get("reference_ids", [])}
    if key == "ec" and spec.get("interpretation") == "maximum_threshold":
        result["threshold_semantics"] = "yield_loss_onset"
        if spec.get("review_note"):
            result["review_note"] = spec.get("review_note")
    if spec.get("review_status"):
        result["review_status"] = spec.get("review_status")
    result.update(detail)
    if key == "soil_moisture":
        # P0-3 — unit- and method-specific moisture comparability.
        moisture_compatibility, moisture_reason = _moisture_method_compatibility(method, spec, reading)
        if moisture_compatibility == "verified_comparable_gravimetric":
            # Documented gravimetric conversion applied above.
            result["method"] = method
            result["method_compatibility"] = "verified_comparable"
            if moisture_conversion:
                result["verified_gravimetric_conversion"] = moisture_conversion
        elif moisture_compatibility == "verified_comparable":
            result["method"] = method
            result["method_compatibility"] = "verified_comparable"
        elif moisture_compatibility == "not_comparable":
            # An accepted-but-unverifiable method is not comparable: refuse.
            return {"status": "insufficient_data", "reason": "measurement_method_not_comparable",
                    "accepted_methods": accepted, "provided_method": method,
                    "profile_status": spec.get("status", "unspecified"),
                    "limitations": [
                        f"Soil moisture method {method!r} is not comparable to this profile "
                        f"criterion ({moisture_reason}); the value is NOT counted as comparable evidence."]}
        else:
            # provisional_non_comparable, unknown — screening-only, never verified VWC.
            result["method"] = method
            result["provisional_method"] = True
            result["method_compatibility"] = "provisional_non_comparable"
            result["limitations"] = [
                f"Measurement method {method} is provisional non-comparable "
                f"({moisture_reason}); screening-only, never a verified agronomic measurement."]
        return result
    method_compatibility = _method_compatibility(key, method)
    if method_status == "unverified_method":
        # P0-D: unknown-method values are never silently treated as comparable.
        # They are screened as provisional non-comparable evidence only.
        result["provisional_method"] = True
        result["method_compatibility"] = "provisional_non_comparable"
        result["limitations"] = ["Measurement method not declared; value is provisional non-comparable screening evidence, never a verified agronomic measurement."]
    elif method_status == "declared":
        result["method"] = method
        if key == "ec":
            result["method_compatibility"] = method_compatibility
            if method_compatibility != "verified_comparable":
                # P0-D: provisional non-comparable EC (e.g. substrate pour-through
                # leachate) is screened honestly but is NEVER comparable ECe and
                # is excluded from the authoritative evaluated subset.
                result["provisional_method"] = True
                result["limitations"] = [
                    "EC method is not a verified-comparable ECe measurement "
                    f"({method}: {method_compatibility}); screening advisory only, "
                    "never comparable to ECe-based thresholds."]
        else:
            result["method_compatibility"] = method_compatibility
            if method_compatibility != "verified_comparable":
                result["provisional_method"] = True
                result["limitations"] = [
                    f"Measurement method {method} is provisional non-comparable "
                    f"({method_compatibility}); screening-only, never a verified agronomic measurement."]
    if key == "ec" and method_status == "declared" and method_compatibility == "not_comparable":
        # An accepted-but-unverifiable method is not comparable: refuse to score.
        return {"status": "insufficient_data", "reason": "measurement_method_not_comparable",
                "accepted_methods": accepted, "provided_method": method,
                "profile_status": spec.get("status", "unspecified"),
                "limitations": [
                    f"EC method {method!r} is not a verified-comparable ECe measurement; "
                    "the value is NOT counted as comparable evidence."]}
    return result


def _extract_weather_temperature(weather: dict | None) -> tuple[float | None, str | None]:
    if not isinstance(weather, dict):
        return None, None
    for key in ("air_temperature_c", "air_temperature", "temperature_2m",
                "temperature", "current_temperature", "current"):
        raw = weather.get(key)
        if isinstance(raw, dict):
            raw = raw.get("air_temperature_c", raw.get("temperature_2m", raw.get("value")))
        numeric = _number(raw)
        if numeric is not None:
            return numeric, key
    return None, None


def _weather_criterion(weather: dict | None, weather_spec: dict | None):
    """Evaluate a crop-specific weather-temperature band.

    A weather dict is only evaluated when it is usable for scoring:
    fresh, unit-verified, provenance-identifiable, finite and in-range.
    Timestamp freshness alone is NEVER sufficient (M1-A). Ambiguous-°C,
    stale, future-dated, invalid, missing and provider-failure weather is
    never scored. A legacy raw numeric payload is accepted only for
    explicitly-Celsius-named keys and is labeled provisional.
    """
    from services.weather_provider import weather_scoring_eligible

    if not isinstance(weather_spec, dict):
        return None
    temp_spec = weather_spec.get("temperature_c")
    if not isinstance(temp_spec, dict):
        return {"status": "insufficient_data", "reason": "profile_requirement_missing", "profile_status": "unspecified"}
    resolved = weather if isinstance(weather, dict) else None
    resolved_status = resolved.get("status") if isinstance(resolved, dict) else None
    if resolved_status is not None and resolved_status != "fresh":
        reason = {
            "provider_failure": "weather_provider_unavailable",
            "stale": "weather_timestamp_stale",
            "missing": "weather_temperature_missing",
            "invalid": "weather_temperature_invalid",
            "unverified": "weather_timestamp_unverified",
            "future_dated": "weather_timestamp_future",
            "location_conflict": "weather_location_conflict",
            "invalid_location": "weather_location_invalid",
            "missing_location": "weather_location_missing",
        }.get(resolved_status, "weather_not_usable")
        return {"status": "insufficient_data", "reason": reason,
                "weather_provenance": resolved.get("provenance"),
                "profile_status": "unspecified"}
    eligibility = weather_scoring_eligible(resolved)
    if not eligibility.get("eligible"):
        return {"status": "insufficient_data",
                "reason": eligibility.get("reason") or "weather_not_usable",
                "weather_provenance": resolved.get("provenance") if isinstance(resolved, dict) else None,
                "profile_status": "unspecified"}
    value, source_key = _extract_weather_temperature(resolved)
    if value is None:
        return {"status": "insufficient_data", "reason": "weather_temperature_missing", "profile_status": "unspecified"}
    if not -50 <= value <= 65:
        return {"status": "insufficient_data", "reason": "weather_temperature_invalid",
                "profile_status": "unspecified"}
    # Provisional is honest: a raw legacy payload (no timestamp/status) scores
    # as a provisional advisory evaluation only. It is NEVER represented as a
    # verified, current suitability measurement.
    eligibility_provisional = bool(eligibility.get("provisional"))
    optimal = temp_spec.get("optimal"); stress_min = temp_spec.get("stress_min"); stress_max = temp_spec.get("stress_max")
    opt_lo = float(optimal[0]) if isinstance(optimal, (list, tuple)) and len(optimal) == 2 else None
    opt_hi = float(optimal[1]) if isinstance(optimal, (list, tuple)) and len(optimal) == 2 else None
    limitations = ["Single-reading weather screen (advisory). It is not a forecast, not a seasonal suitability score, and never a planting clearance."]
    provisional = {"provisional": True} if eligibility_provisional else {}

    if opt_lo is not None and opt_hi is not None and opt_lo <= value <= opt_hi:
        return {"status": "suitable_per_available", "value": round(value, 2), "unit": "°C",
                "target": [opt_lo, opt_hi], "source_key": source_key, "advisory": True,
                "profile_status": "unspecified", "limitations": limitations, **provisional}
    if opt_lo is not None and (stress_min is None or value < opt_lo):
        return {"status": "needs_adjustment", "direction": "below", "value": round(value, 2), "unit": "°C",
                "target": [opt_lo, opt_hi] if opt_hi is not None else opt_lo, "source_key": source_key,
                "advisory": True, "profile_status": "unspecified", "limitations": limitations, **provisional}
    if opt_hi is not None and (stress_max is None or value > opt_hi):
        return {"status": "needs_adjustment", "direction": "above", "value": round(value, 2), "unit": "°C",
                "target": [opt_lo, opt_hi] if opt_lo is not None else opt_hi, "source_key": source_key,
                "advisory": True, "profile_status": "unspecified", "limitations": limitations, **provisional}
    return {"status": "needs_adjustment", "direction": "above" if (opt_hi is not None and value > opt_hi) else "below",
            "value": round(value, 2), "unit": "°C", **provisional,
            "target": [opt_lo, opt_hi] if opt_lo is not None else None,
            "source_key": source_key, "advisory": True, "profile_status": "unspecified", "limitations": limitations}


def _air_criterion_stage(observations, explicit_stage):
    """Effective stage for greenhouse air scoring: explicit arg, else observations."""
    if explicit_stage:
        return explicit_stage
    if isinstance(observations, dict):
        return observations.get("stage") or explicit_stage
    return explicit_stage


def _air_criterion_period(observations, explicit_period):
    """Effective period for greenhouse air scoring: explicit arg, else observations."""
    if explicit_period:
        return explicit_period
    if isinstance(observations, dict):
        return observations.get("period") or explicit_period
    return explicit_period


def _air_criterion(obs: dict, req_air: dict, metric: str, stage: str | None, period: str | None):
    if not isinstance(req_air, dict) or not req_air:
        return None
    known_stages = set(req_air)
    known_periods = {pp for periods in req_air.values() if isinstance(periods, dict) for pp in periods}
    if stage is None:
        return {"status": "insufficient_data", "reason": "stage_period_requirement_missing",
                "profile_status": "unspecified"}
    if stage not in known_stages:
        return {"status": "insufficient_data", "reason": "unknown_stage", "profile_status": "unspecified"}
    if period is None:
        return {"status": "insufficient_data", "reason": "stage_period_requirement_missing",
                "profile_status": "unspecified"}
    if period not in known_periods:
        return {"status": "insufficient_data", "reason": "unknown_period", "profile_status": "unspecified"}
    stage_map = req_air.get(stage, {})
    if not isinstance(stage_map, dict):
        return {"status": "insufficient_data", "reason": "profile_requirement_missing", "profile_status": "unspecified"}
    period_map = stage_map.get(period, {})
    if not isinstance(period_map, dict):
        return {"status": "insufficient_data", "reason": "profile_requirement_missing", "profile_status": "unspecified"}
    profile_key = "t" if metric == "air_temperature" else "rh"
    bounds = period_map.get(profile_key)
    if not isinstance(bounds, (list, tuple)) or len(bounds) != 2:
        return {"status": "insufficient_data", "reason": "profile_requirement_missing", "profile_status": "unspecified"}
    numeric, issue = inspect_observation(metric, obs.get(metric))
    if issue and issue != "measurement_missing":
        return {"status": "insufficient_data", "reason": issue, "profile_status": "unspecified"}
    if numeric is None:
        return {"status": "insufficient_data", "reason": "measurement_missing", "profile_status": "unspecified"}
    lo, hi = float(bounds[0]), float(bounds[1])
    unit = OBSERVATION_UNITS[metric]
    if numeric < lo:
        return {"status": "needs_adjustment", "direction": "below", "value": round(numeric, 3),
                "unit": unit, "target": [lo, hi], "stage": stage, "daypart": period, "profile_status": "unspecified"}
    if numeric > hi:
        return {"status": "needs_adjustment", "direction": "above", "value": round(numeric, 3),
                "unit": unit, "target": [lo, hi], "stage": stage, "daypart": period, "profile_status": "unspecified"}
    return {"status": "suitable_per_available", "value": round(numeric, 3),
            "unit": unit, "target": [lo, hi], "stage": stage, "daypart": period, "profile_status": "unspecified"}


def _scalar_obs_criterion(obs: dict, spec: dict | None, metric: str):
    if not isinstance(spec, dict):
        return None
    lo = spec.get("min"); hi = spec.get("max")
    if not isinstance(lo, (int, float)) or not isinstance(hi, (int, float)):
        return {"status": "insufficient_data", "reason": "profile_requirement_missing", "profile_status": "unspecified"}
    numeric, issue = inspect_observation(metric, obs.get(metric))
    if issue and issue != "measurement_missing":
        return {"status": "insufficient_data", "reason": issue, "profile_status": "unspecified"}
    if numeric is None:
        return {"status": "insufficient_data", "reason": "measurement_missing", "profile_status": "unspecified"}
    lo, hi = float(lo), float(hi)
    unit = OBSERVATION_UNITS[metric]
    if numeric < lo:
        return {"status": "needs_adjustment", "direction": "below", "value": round(numeric, 3),
                "unit": unit, "target": [lo, hi], "profile_status": "unspecified"}
    if numeric > hi:
        return {"status": "needs_adjustment", "direction": "above", "value": round(numeric, 3),
                "unit": unit, "target": [lo, hi], "profile_status": "unspecified"}
    return {"status": "suitable_per_available", "value": round(numeric, 3),
            "unit": unit, "target": [lo, hi], "profile_status": "unspecified"}


def assess_crop(crop_id: str, crop: dict, *, environment: str, soil_result: dict,
                measurement_methods: dict | None = None,
                environmental_observations: dict | None = None,
                weather: dict | None = None,
                stage: str | None = None,
                period: str | None = None,
                context: dict | None = None) -> dict:
    methods = measurement_methods or {}
    envs = crop.get("environments", {}) if isinstance(crop.get("environments"), dict) else {}
    env = envs.get(environment) if isinstance(envs, dict) else None
    meta = crop.get("metadata", {}) if isinstance(crop.get("metadata"), dict) else {}
    base = {"crop_id": crop_id,
            "display_name": meta.get("display_name", crop_id),
            "scientific_name": meta.get("scientific_name"),
            "category": meta.get("category"),
            "lifecycle": meta.get("lifecycle"),
            "planting_season": meta.get("planting_season"),
            "environment": environment,
            "profile_data_status": meta.get("data_status", "unspecified")}
    if meta.get("enabled", True) is not True:
        return {**base, "status": "disabled", "eligible": False, "score": None,
                "partial_score": None, "final_index": None, "coverage_pct": 0.0,
                "coverage": {"applicable": 0, "evaluated": 0, "missing": [], "excluded": []},
                "criteria": {}, "limitations": [meta.get("data_status", "unverified")],
                "key_reasons": [], "rank": None, "excluded_reason": "crop_disabled"}
    if environment not in crop.get("supported_environments", []) or not isinstance(env, dict):
        return {**base, "status": "unsupported_environment", "eligible": False,
                "score": None, "partial_score": None, "final_index": None,
                "coverage_pct": 0.0, "coverage": {"applicable": 0, "evaluated": 0, "missing": [], "excluded": []},
                "criteria": {}, "limitations": [], "key_reasons": [], "rank": None,
                "excluded_reason": "unsupported_environment"}
    medium = soil_result.get("soil_context", {}).get("growing_medium") if isinstance(soil_result, dict) else None
    allowed_media = env.get("allowed_media", [])
    if medium is not None and allowed_media and medium not in allowed_media:
        return {**base, "status": "unsupported_growing_medium", "eligible": False,
                "score": None, "partial_score": None, "final_index": None,
                "coverage_pct": 0.0, "coverage": {"applicable": 0, "evaluated": 0, "missing": [], "excluded": []},
                "criteria": {}, "limitations": [], "key_reasons": [], "rank": None,
                "provided_medium": medium, "accepted_media": allowed_media,
                "excluded_reason": "growing_medium_not_applicable"}

    soil_readings = soil_result.get("readings", {}) if isinstance(soil_result, dict) else {}
    invalid_readings = soil_result.get("invalid", {}) if isinstance(soil_result, dict) else {}
    specs = env.get("measurements", {}) if isinstance(env, dict) else {}
    criteria: dict[str, dict] = {}

    # --- soil criteria ---
    for key in ("ph", "ec", "soil_moisture", "soil_temperature"):
        spec = specs.get(key) if isinstance(specs, dict) else None
        if not isinstance(spec, dict):
            continue
        declared = methods.get(key)
        invalid_reason = invalid_readings.get(key) if isinstance(invalid_readings, dict) else None
        if isinstance(invalid_reason, (str, int)) and str(invalid_reason).strip():
            criteria[key] = {"status": "insufficient_data", "reason": "measurement_invalid",
                             "detail": str(invalid_reason),
                             "profile_status": spec.get("status", "unspecified"),
                             "unit": spec.get("unit")}
            continue
        reading = soil_readings.get(key)
        result = _criterion_soil(key, spec, reading, declared, medium)
        if result is not None:
            criteria[key] = result

    # --- greenhouse air criteria (observations required) ---
    if environment == "greenhouse":
        req = env.get("environmental_requirements", {}) if isinstance(env, dict) else {}
        if isinstance(req, dict) and req:
            req_air = req.get("air", {}) if isinstance(req.get("air"), dict) else {}
            spec_co2 = req.get("co2_ppm") if isinstance(req.get("co2_ppm"), dict) else None
            spec_dli = req.get("dli_mol") if isinstance(req.get("dli_mol"), dict) else None
            observations = environmental_observations if isinstance(environmental_observations, dict) else None
            stage_eff = stage or (observations or {}).get("stage") if observations else stage
            period_eff = period or (observations or {}).get("period") if observations else period
            if observations is not None:
                if isinstance(req_air, dict) and req_air:
                    at = _air_criterion(observations, req_air, "air_temperature", stage_eff, period_eff)
                    ah = _air_criterion(observations, req_air, "air_humidity", stage_eff, period_eff)
                    if at is not None:
                        criteria["air_temperature"] = at
                    if ah is not None:
                        criteria["air_humidity"] = ah
                if spec_co2 is not None:
                    criteria["co2_ppm"] = _scalar_obs_criterion(observations, spec_co2, "co2_ppm")
                if spec_dli is not None:
                    criteria["dli_mol"] = _scalar_obs_criterion(observations, spec_dli, "dli_mol")
            else:
                # Explicit missing representation: every air, CO2 and DLI criterion
                # declared by the profile must appear in the criteria set as
                # insufficient_data with a reason. They are never silently omitted
                # from scoring, and the assessment can never claim a complete score.
                if isinstance(req_air, dict) and req_air:
                    for metric in ("air_temperature", "air_humidity"):
                        criteria[metric] = {
                            "status": "insufficient_data",
                            "reason": "environmental_observations_missing",
                            "profile_status": "unspecified",
                            "missing_observations": True,
                        }
                if spec_co2 is not None:
                    criteria["co2_ppm"] = {
                        "status": "insufficient_data",
                        "reason": "environmental_observations_missing",
                        "profile_status": "unspecified",
                        "missing_observations": True,
                    }
                if spec_dli is not None:
                    criteria["dli_mol"] = {
                        "status": "insufficient_data",
                        "reason": "environmental_observations_missing",
                        "profile_status": "unspecified",
                        "missing_observations": True,
                    }

    # --- open-field weather criterion ---
    weather_criterion = None
    if environment == "open_field":
        weather_spec = env.get("weather") if isinstance(env, dict) else None
        weather_criterion = _weather_criterion(weather, weather_spec)
        if weather_criterion is not None:
            criteria["weather_temperature"] = weather_criterion

    # --- transparent continuous scores (profile-driven; never fabricated) ---
    # B3: every range/threshold criterion is scored against profile-declared
    # anchors. Weather keeps its explicit optimal/stress piecewise anchors;
    # soil and greenhouse criteria use the same transparent policy. Where no
    # anchors are declared the score is an honest binary band map, labelled as
    # such, and a limitation is emitted instead of an invented curve.
    _weather_anchors = None
    if environment == "open_field":
        _weather_spec = env.get("weather") if isinstance(env, dict) else None
        _temp_spec = _weather_spec.get("temperature_c") if isinstance(_weather_spec, dict) else None
        if isinstance(_temp_spec, dict):
            _opt = _temp_spec.get("optimal")
            _opt_lo = float(_opt[0]) if isinstance(_opt, (list, tuple)) and len(_opt) == 2 else None
            _opt_hi = float(_opt[1]) if isinstance(_opt, (list, tuple)) and len(_opt) == 2 else None
            _stress_min = _temp_spec.get("stress_min")
            _stress_max = _temp_spec.get("stress_max")
            if _opt_lo is not None and _opt_hi is not None:
                _weather_anchors = (_opt_lo, _opt_hi,
                                    float(_stress_min) if isinstance(_stress_min, (int, float)) else None,
                                    float(_stress_max) if isinstance(_stress_max, (int, float)) else None)

    # Per-criterion spec lookup for the dynamic scorer (soil/greenhouse).
    def _criterion_spec_for(_k):
        if _k in ("ph", "ec", "soil_moisture", "soil_temperature"):
            return specs.get(_k) if isinstance(specs, dict) else None
        if environment == "greenhouse":
            if _k in ("air_temperature", "air_humidity"):
                req = env.get("environmental_requirements", {}) if isinstance(env, dict) else {}
                if isinstance(req, dict):
                    req_air = req.get("air", {}) if isinstance(req.get("air"), dict) else {}
                    # Stage/period-specific band; convert to a flat range spec for
                    # scoring (the criterion result already reports direction).
                    _eff_stage = _air_criterion_stage(environmental_observations, stage)
                    _eff_period = _air_criterion_period(environmental_observations, period)
                    stage_map = req_air.get(_eff_stage, {}) if isinstance(_eff_stage, str) else {}
                    if not isinstance(stage_map, dict):
                        return None
                    period_map = stage_map.get(_eff_period, {}) if isinstance(_eff_period, str) else {}
                    if not isinstance(period_map, dict):
                        return None
                    bounds = period_map.get("t" if _k == "air_temperature" else "rh")
                    if isinstance(bounds, (list, tuple)) and len(bounds) == 2:
                        return {"interpretation": "range", "min": bounds[0], "max": bounds[1],
                                "_note": "greenhouse air band (stage/period specific)"}
                    return None
            if _k == "co2_ppm":
                req = env.get("environmental_requirements", {}) if isinstance(env, dict) else {}
                return req.get("co2_ppm") if isinstance(req, dict) else None
            if _k == "dli_mol":
                req = env.get("environmental_requirements", {}) if isinstance(env, dict) else {}
                return req.get("dli_mol") if isinstance(req, dict) else None
        return None

    for _k, _v in list(criteria.items()):
        if not isinstance(_v, dict):
            continue
        if _v.get("status") == "insufficient_data":
            _v["criterion_score"] = None
            continue
        if _k == "weather_temperature" and _v.get("provisional"):
            # Legacy raw payload: advisory only, never a verified score.
            _v["criterion_score"] = None
            _v["score_basis"] = "advisory_excluded_from_authoritative_score"
            continue
        if _v.get("provisional_method"):
            # P0-D: provisional non-comparable screening — never an authoritative score.
            _v["criterion_score"] = None
            _v["score_basis"] = "provisional_non_comparable_screening"
            continue
        _crit_value = _v.get("value")
        _crit_value_num = float(_crit_value) if isinstance(_crit_value, (int, float)) and not isinstance(_crit_value, bool) else None
        _crit_critical = False
        _crit_limitation = None
        _crit_anchors = None
        _crit_anchor_provenance = None
        _crit_basis = None
        if _k == "weather_temperature" and _weather_anchors is not None:
            _crit_score = _weather_piecewise_score(
                _crit_value_num if _crit_value_num is not None else float("nan"),
                *_weather_anchors)
            _crit_basis = "piecewise_linear_declared_band"
            _crit_anchors = {"opt_lo": _weather_anchors[0], "opt_hi": _weather_anchors[1],
                             "stress_min": _weather_anchors[2], "stress_max": _weather_anchors[3]}
            # Critical: beyond declared stress anchors (climate-stress, advisory only).
            if _crit_value_num is not None and _weather_anchors[2] is not None and _crit_value_num < _weather_anchors[2]:
                _crit_critical = True
            if _crit_value_num is not None and _weather_anchors[3] is not None and _crit_value_num > _weather_anchors[3]:
                _crit_critical = True
        else:
            _crit_spec = _criterion_spec_for(_k)
            _dyn_score, _dyn_basis, _dyn_extra = _dynamic_criterion_score(_crit_value_num, _crit_spec or {}, _k, status=_v.get("status"))
            _crit_basis = _dyn_basis or "binary_band_map"
            _crit_anchors = _dyn_extra.get("score_anchors")
            _crit_limitation = _dyn_extra.get("limitation")
            _crit_critical = bool(_dyn_extra.get("critical"))
            _crit_anchor_provenance = _dyn_extra.get("anchor_provenance")
            if _dyn_score is None:
                # Dynamic scoring unavailable (e.g. no spec/band): honest binary fallback
                # and a visible limitation rather than an invented curve.
                _dyn_score = _band_criterion_score(_v.get("status"), _v.get("value"), _k)
                _crit_basis = "binary_band_map"
                _crit_limitation = _crit_limitation or "No declared anchors for dynamic scoring; binary band map (never invented)."
            _crit_score = _dyn_score
        if _crit_score is None:
            _v["criterion_score"] = None
            _v["score_basis"] = "not_scorable"
        else:
            _v["criterion_score"] = _crit_score
            _v["score_basis"] = _crit_basis
        if _crit_anchors:
            _v["score_anchors"] = _crit_anchors
        if _crit_anchor_provenance:
            _v["anchor_provenance"] = _crit_anchor_provenance
        if _crit_limitation:
            _v["scoring_limitation"] = _crit_limitation
        if _crit_critical:
            _v["critical"] = True

    # --- scoring ---
    weights = OPEN_FIELD_WEIGHTS if environment == "open_field" else GREENHOUSE_WEIGHTS
    applicable = dict(criteria)
    # Provisional weather (raw legacy payload) is explanation-only. It is
    # excluded from the authoritative evaluated subset so it cannot move the
    # final index, coverage, completeness or ranking. It is treated as
    # unverified/missing for primary-score completeness and coverage, and is
    # never silently treated as suitable.
    weather_criterion_provisional = bool(isinstance(weather_criterion, dict) and weather_criterion.get("provisional"))
    evaluated = {
        k: v for k, v in applicable.items()
        if v.get("status") in SCORE_BY_STATUS
        and not (k == "weather_temperature" and weather_criterion_provisional)
        # P0-D: provisional non-comparable measurements (undeclared method,
        # non-comparable EC method, etc.) are screenings, never authoritative.
        and not bool(v.get("provisional_method"))
    }
    missing = [k for k in applicable if k not in evaluated]

    total_weight = sum(weights.get(k, 0.0) for k in applicable)
    weighted_evaluated = sum(weights.get(k, 0.0) * (v.get("criterion_score") if v.get("criterion_score") is not None else SCORE_BY_STATUS.get(v.get("status"), 0.0)) for k, v in evaluated.items())
    critical_criteria = [k for k, v in evaluated.items() if v.get("critical") is True]
    raw_final_index = round(100 * weighted_evaluated / total_weight, 1) if total_weight else None
    # P0-B — weather exposure risk. Derived from the fresh/eligible weather
    # object only; stale/unverified/missing/failed weather is never screened.
    weather_exposure = None
    if isinstance(weather, dict):
        from services.weather_provider import weather_scoring_eligible as _eligible
        # P0-1: the whole exposure block is gated on the central trust contract —
        # fresh + unit-verified + provenance-identifiable + in-window + not
        # future-dated. A raw "fresh" status alone never drives the screen.
        _eligibility = _eligible(weather)
        _screen_ok = bool(_eligibility.get("eligible")) and not bool(_eligibility.get("provisional"))
        if environment == "open_field":
            # A provisional legacy payload must never move the ranking/index.
            _screen_ok = _screen_ok and weather_criterion is not None and not bool(weather_criterion.get("provisional"))
        if _screen_ok:
            weather_exposure = _weather_exposure_risk(weather)
        # The exposure block is never derived from a stale/unverified/future-dated/
        # out-of-range or unprovenanced reading; the caller records the honest
        # reason per-field via field_provenance (weather_exposure absent here).
    # Greenhouse outdoor readings are advisory context only: they NEVER cap the
    # index, never change the status and never act as an indoor substitute.
    weather_exposure_critical = (
        environment == "open_field"
        and isinstance(weather_exposure, dict)
        and weather_exposure.get("status") == "critical")
    # Critical-stress cap (B3) + weather-exposure cap (P0-B): a criterion beyond its
    # declared stress anchor or a critical weather-exposure proxy is a severe,
    # transparent deviation. The raw weighted index would show a mild-looking 80+
    # score which is misleading. Cap the displayed final index honestly; the raw
    # weighted index is preserved for audit.
    final_index = raw_final_index
    if (critical_criteria or weather_exposure_critical) and raw_final_index is not None:
        final_index = round(min(raw_final_index, 50.0), 1)
    good = sum(1 for v in evaluated.values() if v.get("status") == "suitable_per_available")
    partial_score = round(100 * good / len(evaluated), 1) if evaluated else None
    missing_count = len(missing)
    score_complete = None
    if evaluated and missing_count == 0 and total_weight:
        score_complete = final_index
    coverage = round(100.0 * len(evaluated) / len(applicable), 1) if applicable else 0.0
    has_adjustment = any(v.get("status") == "needs_adjustment" for v in evaluated.values())
    if not evaluated:
        status = "insufficient_data"
    elif critical_criteria:
        # Critical stress dominates: honest advisory, never a crop-failure claim.
        status = "critical_stress_advisory"
    elif weather_exposure_critical:
        # P0-B: critical weather exposure (frost/heat/wind/rain/humidity) is a severe,
        # transparent advisory — never a planting clearance.
        status = "weather_exposure_risk_advisory"
    elif missing_count:
        status = "partial_assessment"
    elif has_adjustment:
        status = "needs_adjustment"
    else:
        status = "suitable_per_available"

    key_reasons: list[str] = []
    for k, v in evaluated.items():
        if v.get("status") == "needs_adjustment":
            key_reasons.append(
                f"{k} outside target: {v.get('direction', 'unspecified')} ({v.get('value')} {v.get('unit')}, target {v.get('target')})")
    if critical_criteria:
        key_reasons.append(f"Critical stress constraint violated: {', '.join(critical_criteria)}; final index capped at 50 (advisory, not a planting clearance).")
    if environment == "open_field" and weather_exposure_critical:
        key_reasons.append(
            "Critical weather exposure risk ("
            + ", ".join(f"{k}={v}" for k, v in weather_exposure.get("flags", {}).items() if k != "humidity" and v == "critical")
            + "): final index capped at 50 (advisory, not a planting clearance).")
    elif environment == "open_field" and isinstance(weather_exposure, dict) and weather_exposure.get("status") == "moderate":
        key_reasons.append(
            "Moderate weather exposure risk (" + ", ".join(f"{k}={v}" for k, v in weather_exposure.get("flags", {}).items() if k != "humidity" and v != "none") + ") — advisory; not a planting clearance.")
    elif environment == "greenhouse" and isinstance(weather_exposure, dict) and weather_exposure.get("status") in ("moderate", "critical"):
        key_reasons.append(
            "Outdoor advisory exposure screen (advisory only; NOT an indoor suitability input, not an actuation trigger): "
            + ", ".join(f"{k}={v}" for k, v in weather_exposure.get("flags", {}).items() if k != "humidity" and v != "none"))
    # Humidity is advisory risk context only — visible to the caller, never an index
    # cap, never a recommendation-status change, never a crop-specific criterion.
    _rh_flag = (weather_exposure.get("flags") or {}).get("humidity") if isinstance(weather_exposure, dict) else None
    if _rh_flag in ("moderate", "critical"):
        key_reasons.append(
            "High humidity advisory (>= 70%): advisory risk context only — never a numerical suitability criterion, "
            "never an index cap, never a recommendation-status change.")
    if not evaluated:
        key_reasons.append("No usable criteria: all applicable criteria are missing or incompatible.")
    elif missing_count:
        key_reasons.append(f"{len(evaluated)}/{len(applicable)} applicable criteria evaluated; {missing_count} criterion/criteria missing.")
    elif has_adjustment:
        key_reasons.append("Criteria outside target range; adjust before planting.")
    else:
        key_reasons.append("All applicable criteria are within target ranges (advisory, not a planting permit).")

    limitations = [
        "Criteria are research-backed advisory estimates; they are not an agronomic guarantee or planting permit.",
    ]
    if meta.get("data_status"):
        limitations.append(f"profile data status: {meta.get('data_status')}")
    if any(v.get("provisional_method") for v in evaluated.values()):
        limitations.append("One or more measurements used undeclared methods; treat the crop score as provisional.")
    if environment == "open_field" and weather_criterion is not None:
        limitations.append("Weather snapshot is advisory; it is not a forecast or a seasonal suitability assessment.")
    if weather_criterion_provisional:
        limitations.append(
            "Weather evidence is provisional and unverified (no timestamp/provenance); "
            "it is NOT a verified current suitability measurement and is NOT counted in "
            "weather_scored."
        )
    if environment == "greenhouse":
        limitations.append("External weather is advisory for greenhouse crops; internal sensor readings remain authoritative.")

    weather_provenance = (weather or {}).get("provenance") if isinstance(weather, dict) else None

    # --- season / region active (contextual) factors ---
    season_region = _season_region_block(meta, context)
    season_region_integration = _season_region_integration(season_region, meta)
    for advisory in season_region.get("advisories", []):
        key_reasons.append(advisory)
    if season_region_integration.get("warning"):
        key_reasons.append(season_region_integration["warning"])

    # --- transparent field-level provenance and classifications ---
    field_provenance = _classify_fields(
        environment=environment, soil_result=soil_result, criteria=criteria,
        weather=weather, weather_criterion=weather_criterion,
        profile=specs, meta=meta, season_region=season_region,
        environmental_observations=environmental_observations,
        stage=stage, period=period, context=context,
        season_region_integration=season_region_integration, evaluated=evaluated,
        weather_exposure=weather_exposure)

    return {**base,
            "weather_provenance": weather_provenance,
            "season_region": season_region,
            "season_region_eligibility": season_region_integration,
            "field_provenance": field_provenance,
            "field_provenance_summary": _field_provenance_summary(field_provenance) if field_provenance else None,
            "status": status,
            "eligible": True,
            "score": score_complete,
            "partial_score": partial_score,
            "final_index": final_index,
            "final_index_raw": raw_final_index,
            "critical_criteria": list(critical_criteria),
            "critical_stress_cap": ("critical_stress_capped_at_50" if critical_criteria and raw_final_index is not None else None),
            "score_basis": "coverage-adjusted weighted mean" + (" (critical-stress cap applied)" if critical_criteria and raw_final_index is not None else "") if final_index is not None else "no_usable_criteria",
            "coverage_pct": coverage,
            "coverage": {"applicable": len(applicable), "evaluated": len(evaluated), "missing": missing, "excluded": []},
            "criteria": criteria,
            "weather_exposure": weather_exposure,
            "weather_exposure_critical": weather_exposure_critical,
            "weather_scored": environment == "open_field" and weather_criterion is not None and not weather_criterion_provisional and weather_criterion.get("status") in SCORE_BY_STATUS,
            "weather_provisional": bool(weather_criterion_provisional) if environment == "open_field" else False,
            "limitations": limitations,
            "key_reasons": key_reasons,
            "reason": key_reasons[0] if key_reasons else None,
            "rank": None,
            "rank_basis": "coverage-adjusted weighted mean over applicable criteria (0..100); not a probability of success"}


def evaluate_crops(profile_data: dict, *, environment: str, soil_result: dict,
                   target_crop: str | None = None, measurement_methods: dict | None = None,
                   environmental_observations: dict | None = None,
                   weather: dict | None = None,
                   stage: str | None = None,
                   period: str | None = None,
                   context: dict | None = None) -> dict:
    crops = profile_data.get("crops", {})
    if not isinstance(crops, dict):
        raise ValueError("profiles.crops must be an object")
    if target_crop and target_crop not in crops:
        raise ValueError(f"Unknown target crop '{target_crop}'")
    candidates = [target_crop] if target_crop else list(crops)
    assessments = []
    excluded = []
    for cid in candidates:
        crop = crops.get(cid)
        if not isinstance(crop, dict):
            continue
        result = assess_crop(
            cid, crop, environment=environment, soil_result=soil_result,
            measurement_methods=measurement_methods,
            environmental_observations=environmental_observations if environment == "greenhouse" else None,
            # B2: outdoor weather is forwarded for BOTH environments. Open-field
            # weather is scored against crop-specific bands; greenhouse outdoor
            # weather is classified as advisory context only (never an indoor
            # substitute, never scored).
            weather=weather,
            stage=stage, period=period, context=context)
        if result.get("eligible"):
            assessments.append(result)
        else:
            excluded.append(result)

    def _season_region_feasible(item):
        integration = item.get("season_region_eligibility")
        if not isinstance(integration, dict):
            return True  # not assessed -> no feasibility gate
        return bool(integration.get("feasible", True))

    def _sort_key(item):
        index = item.get("final_index")
        if index is None:
            index = -1.0
        coverage = item.get("coverage_pct") or 0.0
        has_score = item.get("score") is not None
        feasible = _season_region_feasible(item)
        # Feasible crops rank above infeasible crops; within feasible tier,
        # higher final index first (then coverage, then stable crop id).
        return (not has_score, not feasible, -index, -coverage, item["crop_id"])

    assessments.sort(key=_sort_key)
    for rank, item in enumerate(assessments, 1):
        item["rank"] = rank

    has_complete = any(a.get("score") is not None for a in assessments)
    has_partial = any(a.get("partial_score") is not None for a in assessments)
    overall_status = "evaluated" if has_complete else ("partial_assessment" if has_partial else "insufficient_data")
    # B4: actual recommendations only include season/region-feasible candidates.
    recommended = [a for a in assessments
                   if a.get("score") is not None
                   and a["status"] in ("suitable_per_available", "needs_adjustment")
                   and _season_region_feasible(a)]
    actual_recommendations = [
        {"crop_id": a["crop_id"], "display_name": a["display_name"], "category": a.get("category"),
         "lifecycle": a.get("lifecycle"), "rank": a["rank"], "score": a["score"],
         "final_index": a["final_index"], "coverage_pct": a["coverage_pct"],
         "status": a["status"], "key_reasons": a.get("key_reasons") or [],
         "limitations": a.get("limitations") or [],
         "season_region_feasibility": (a.get("season_region_eligibility") or {}).get("recommendation_feasibility")}
        for a in recommended[:5]]
    if not actual_recommendations:
        # For target_crop assessments, recommend the selected crop as partial
        # rather than fabricating a complete recommendation — but only when the
        # crop is season/region feasible. Infeasible crops are never silently
        # promoted as recommendations; they stay visible in the ranked list with
        # an honest not_recommended_* feasibility label.
        recommended = [a for a in assessments
                       if a.get("partial_score") is not None
                       and isinstance(a.get("season_region_eligibility"), dict)
                       and bool(a["season_region_eligibility"].get("feasible", True))][:1]
        actual_recommendations = [
            {"crop_id": a["crop_id"], "display_name": a["display_name"], "category": a.get("category"),
             "lifecycle": a.get("lifecycle"), "rank": a["rank"], "score": a.get("score"),
             "final_index": a.get("final_index"), "coverage_pct": a.get("coverage_pct"),
             "status": a.get("status"), "key_reasons": a.get("key_reasons") or [],
             "limitations": (a.get("limitations") or []) + ["Incomplete assessment; not a planting permit."],
             "season_region_feasibility": (a.get("season_region_eligibility") or {}).get("recommendation_feasibility"),
             "recommendation_feasibility_reason": (a.get("season_region_eligibility") or {}).get("reason")}
            for a in recommended]

    mode = "target_crop_assessment" if target_crop else "crop_discovery"
    weather_scored = environment == "open_field" and weather is not None and any(
        a.get("weather_scored") for a in assessments)
    weather_provisional = environment == "open_field" and weather is not None and any(
        a.get("weather_provisional") for a in assessments)
    weather_provenance = (weather or {}).get("provenance") if isinstance(weather, dict) else None
    return {"rule": "rule2_crop_suitability", "mode": mode, "environment": environment,
            "target_crop": target_crop, "status": overall_status,
            "ranked_crops": assessments, "excluded": excluded,
            "actual_crop_recommendations": actual_recommendations,
            "weather_scored": weather_scored,
            "weather_provisional": weather_provisional,
            "weather_provenance": weather_provenance,
            "scoring_policy": {
                "basis": "coverage-adjusted weighted mean over applicable criteria (0..100); not a probability of success",
                "weights": (OPEN_FIELD_WEIGHTS if environment == "open_field" else GREENHOUSE_WEIGHTS),
                "status_to_score": SCORE_BY_STATUS,
                "score_semantics": {
                    "score": "coverage-adjusted complete-score only when no applicable criterion is missing",
                    "final_index": "coverage-adjusted weighted mean over evaluated criteria (0..100); advisory",
                    "partial_score": "mean across evaluated criteria only; not a complete score"},
                "excluded_reason_policy": "missing/stale/quality-failed/incompatible-method criteria are excluded from scoring but never silently treated as suitable; provisional (raw legacy, timestamp-less) weather is excluded from the authoritative score entirely",
                "advisory_only": True,
            },
            "decision_policy": "Only configured criteria are compared. A null complete score with partial_score indicates incomplete coverage; provisional profiles are not authoritative agronomic advice.",
            "limitations": [
                "Advisory decision support; not a planting permit or agronomic certification.",
                "Thresholds are research-backed estimates pending local validation.",
            ]}


def _season_region_block(meta: dict, context: dict | None) -> dict:
    """Season and region are ACTIVE contextual factors (advisory, never scored).

    Uses ONLY declared profile metadata (preferred_months / supported_regions)
    and the caller's declared context (month / farm_region). It NEVER infers
    suitability from current-day weather or from 24-hour forecasts.
    Returns: {"season": {...}, "region": {...}, "advisories": [...]}
    """
    meta = meta if isinstance(meta, dict) else {}
    context = context if isinstance(context, dict) else {}
    preferred = sorted({int(m) for m in (meta.get("preferred_months") or []) if isinstance(m, int) and 1 <= m <= 12})
    regions = meta.get("supported_regions") if isinstance(meta.get("supported_regions"), list) else []
    month = context.get("month")
    farm_region = context.get("farm_region") if isinstance(context.get("farm_region"), str) else None
    farm_region = (farm_region or "").strip().lower() or None
    season = {"status": "unknown", "preferred_months": preferred, "month": month}
    season["status"] = "in_preferred_season" if (isinstance(month, int) and month in preferred) else (
        "out_of_preferred_season" if (isinstance(month, int) and preferred) else "not_declared")
    region = {"status": "unknown", "supported_regions": regions, "farm_region": farm_region}
    region["status"] = "region_supported" if (farm_region and regions and farm_region in regions) else (
        "region_unsupported" if (farm_region and regions) else "not_declared")
    advisories = []
    if season["status"] == "out_of_preferred_season":
        advisories.append(
            f"Season advisory: current month {month} is outside the declared preferred months for this crop "
            f"({preferred}); treat suitability as advisory, not a planting clearance.")
    if region["status"] == "region_unsupported":
        advisories.append(
            f"Region: farm region {farm_region!r} is not in the crop's declared supported regions "
            f"({regions}); the crop is not feasible for this farm (advisory, not a planting clearance).")
    planting_date = context.get("planting_date")
    planting_intent = context.get("planting_intent")
    intent_validation = context.get("planting_intent_validation") if isinstance(context.get("planting_intent_validation"), dict) else None
    # Planting intent: the season check uses the planting month (the calendar
    # month of the planting date), not the current month. The advisory wording
    # is intent-aware — a past or current date is never labelled "Future".
    if planting_date and isinstance(planting_date, str) and planting_date.strip():
        intent_label = {
            "future_planting": "Future planting date",
            "past_planting": "Past planting date",
            "current_planting": "Current planting date",
            "perennial_establishment": "Perennial establishment date",
            "monitoring": "Monitoring planting date",
        }.get(str(planting_intent or "").strip().lower(), "Planting date")
        advisories.append(
            f"{intent_label} {planting_date.strip()} declared (intent={planting_intent or 'unspecified'}); "
            "season feasibility is evaluated against the planting month, not the current month.")
    # P1-3: record the intent-validation result honestly. A past date labeled
    # future_planting (or any caller/calendar mismatch) is NEVER silently
    # reported as a genuine future establishment.
    if intent_validation and intent_validation.get("mismatch_reason"):
        advisories.append(
            f"Planting intent mismatch (never silently reported as genuine {intent_validation.get('caller_intent')}): "
            f"{intent_validation.get('mismatch_reason')}")
    return {"season": season, "region": region, "advisories": advisories,
            "season_month": month, "farm_region": farm_region,
            "month_source": context.get("month_source"),
            "farm_region_source": context.get("farm_region_source"),
            "farm_region_trusted": context.get("farm_region_trusted"),
            "planting_date": planting_date,
            "planting_intent": planting_intent,
            "planting_date_source": context.get("planting_date_source"),
            "planting_intent_validation": intent_validation}


# ---------------------------------------------------------------------------
# B4 — season / region active integration (eligibility + feasibility + ranking)
# ---------------------------------------------------------------------------
def _lifecycle_is_annual(meta) -> bool:
    life = str((meta or {}).get("lifecycle") or "").strip().lower()
    return life == "annual"


def _season_region_integration(season_region: dict, meta: dict) -> dict:
    """Season/region feasibility integration (B4).

    This is NOT a planting clearance and NOT a crop-failure claim. It is a
    transparent feasibility gate used for eligibility/ranking and for the
    recommendation filter. It distinguishes annual vs perennial crops.

    Rules (conservative, declared-metadata only):
      - Region unsupported (declared regions exist and farm region not among
        them): the crop is not feasible for this farm region — for ANY lifecycle.
        The crop stays in the ranked list with a transparent reason, but is
        excluded from `actual_recommendations` and from the default recommended
        tier of ranking.
      - Annual crop outside declared preferred months: not recommended this
        season (advisory; seasonal planting timing is a hard advisory, not a
        clearance). Distinguished from perennials.
      - Perennial crop outside declared preferred months: kept in recommendations
        (established perennial context); the out-of-season status is carried as
        an honest advisory, never hidden.
      - Undeclared month/region (not_declared): no feasibility block; honest
        "unverified" status only.
    """
    season = (season_region or {}).get("season", {}) if isinstance(season_region, dict) else {}
    region = (season_region or {}).get("region", {}) if isinstance(season_region, dict) else {}
    month = season.get("month")
    regions = region.get("supported_regions") or []
    preferred = season.get("preferred_months") or []
    farm_region = region.get("farm_region")
    season_status = season.get("status")
    region_status = region.get("status")
    is_annual = _lifecycle_is_annual(meta)

    if region_status == "region_unsupported":
        recommendation_feasibility = "not_recommended_region"
        feasible = False
        reason = (f"Farm region {farm_region!r} is not in the crop's declared supported regions "
                  f"({sorted(regions)}); this crop is not feasible for this farm (advisory).")
        warning = None
    elif season_status == "out_of_preferred_season":
        # P0-C: a perennial must never be treated as suitable outside its planting
        # window just because it is botanically a perennial. Both annual planting and
        # perennial establishment are blocked by the same declared window; the reason
        # distinguishes the two honestly.
        recommendation_feasibility = "not_recommended_season"
        feasible = False
        life_word = "perennial" if not is_annual else "annual"
        action_word = "establishment" if not is_annual else "planting"
        reason = (f"Month {month} is outside the declared preferred months for this {life_word} crop "
                  f"({preferred}); establishment not recommended for this season (advisory).")
        warning = reason
    else:
        recommendation_feasibility = "feasible"
        feasible = True
        reason = None
        warning = None
        if season_status == "in_preferred_season":
            warning = f"Season is within the declared preferred months for this {'annual' if is_annual else 'perennial'} crop ({preferred})."
        elif season_status == "not_declared":
            warning = "Month not declared; season suitability not assessed."

    status_note = {
        "in_preferred_season": "season within declared preferred months",
        "out_of_preferred_season": "outside declared preferred months",
        "not_declared": "season month not declared",
    }.get(season_status, "unknown season status")
    region_note = {
        "region_supported": f"farm region {farm_region!r} is supported",
        "region_unsupported": f"farm region {farm_region!r} NOT supported by crop",
        "not_declared": "region not declared",
    }.get(region_status, "unknown region status")
    return {
        "lifecycle": "annual" if is_annual else ("perennial" if str((meta or {}).get("lifecycle") or "").lower() == "perennial" else "unspecified"),
        "action": "planting" if is_annual else ("establishment" if str((meta or {}).get("lifecycle") or "").lower() == "perennial" else "unspecified"),
        "season_status": season_status,
        "region_status": region_status,
        "status_note": status_note,
        "region_note": region_note,
        "feasible": feasible,
        "recommendation_feasibility": recommendation_feasibility,
        "reason": reason,
        "warning": warning,
        "sources": {
            "month_source": (season_region or {}).get("month_source"),
            "farm_region_source": (season_region or {}).get("farm_region_source"),
            "farm_region_trusted": (season_region or {}).get("farm_region_trusted"),
            "planting_date": (season_region or {}).get("planting_date"),
            "planting_intent": (season_region or {}).get("planting_intent"),
            "planting_date_source": (season_region or {}).get("planting_date_source"),
        },
    }


def _region_is_unverifiable(season_region: dict) -> bool:
    region = (season_region or {}).get("region", {}) if isinstance(season_region, dict) else {}
    s = region.get("status")
    return s in (None, "not_declared", "unknown")


def _classify_weather_fields(weather, weather_criterion, fname_list, environment):
    """B2: classify every received weather field individually with a precise reason.

    Returns a dict of field -> classification record.
    """
    prov = {}
    if weather is not None and not isinstance(weather, dict):
        for fname in fname_list:
            prov[fname] = _classify_field(fname, presence="present", applicability="invalid_or_stale",
                                          reason="Weather payload is not an object; cannot be classified.", provenance=None)
        return prov

    if not isinstance(weather, dict):
        # No weather object at all.
        for fname in fname_list:
            prov[fname] = _classify_field(fname, presence="absent",
                                          applicability=("optional_missing" if environment == "greenhouse" else "required_missing"),
                                          reason=("Outdoor weather not supplied; greenhouse indoor authority is preserved."
                                                   if environment == "greenhouse"
                                                   else "Open-field weather not supplied; weather criterion is unscored."),
                                          provenance=None)
        return prov

    status = weather.get("status")
    temp_val = weather.get("air_temperature_c")
    if environment == "open_field":
        criterion_status = weather_criterion.get("status") if isinstance(weather_criterion, dict) else None
        criterion_score = weather_criterion.get("criterion_score") if isinstance(weather_criterion, dict) else None
        provisional = bool(isinstance(weather_criterion, dict) and weather_criterion.get("provisional"))
        if provisional:
            reason = "Legacy raw payload (no timestamp/status) evaluated as PROVISIONAL advisory only; excluded from authoritative score."
            applicability = "contextual_modifier"
        elif status == "fresh" and isinstance(criterion_score, (int, float)) and criterion_score is not None and criterion_status in SCORE_BY_STATUS:
            reason = "Fresh, unit-verified, provenance-identifiable reading scored against crop-specific optimal/stress band."
            applicability = "scored"
        elif status in ("provider_failure", "stale", "unverified", "future_dated", "invalid", "missing",
                        "invalid_location", "missing_location", "location_conflict"):
            reason = f"Weather not usable for scoring (status={status})."
            applicability = "invalid_or_stale"
        elif isinstance(temperature_val := temp_val, (int, float)) and criterion_status == "insufficient_data":
            reason = "Weather criterion unscored: " + str(weather_criterion.get("reason", "unknown")) if isinstance(weather_criterion, dict) else "Weather criterion unscored."
            applicability = "research_unsupported" if str(weather_criterion.get("reason", "")).startswith("profile_requirement_missing") else "invalid_or_stale"
        else:
            reason = "Weather not usable for scoring."
            applicability = "invalid_or_stale"
        prov["air_temperature_c"] = _classify_field("air_temperature_c", presence="present" if temp_val is not None else "absent",
                                                     applicability=applicability, reason=reason,
                                                     provenance={"value": temp_val, "unit": weather.get("unit", "°C"),
                                                                  "source": weather.get("source"),
                                                                  "provider": weather.get("provider"),
                                                                  "status": status})
    else:
        # Greenhouse: outdoor weather is informational-only context. It cannot
        # be quantitatively related to greenhouse feasibility without structural/
        # ventilation/heating/cooling configuration, which is never configured in
        # this prototype. Indoor sensor readings remain authoritative.
        if status == "fresh":
            reason = ("Outdoor air temperature is informational-only for this greenhouse prototype; it is never "
                      "an indoor substitute, never scored, and never a decision modifier. Structural/ventilation "
                      "configuration is required to quantify outdoor exposure feasibility (not available here). "
                      "Indoor sensor readings remain authoritative.")
            applicability = "informational_only"
        elif status == "provider_failure" or status in ("stale", "unverified", "future_dated", "invalid", "missing",
                                                         "invalid_location", "missing_location", "location_conflict"):
            reason = f"Outdoor advisory weather unusable (status={status}); not used for indoor scoring."
            applicability = "invalid_or_stale"
        else:
            reason = "Outdoor weather present but not usable; not an indoor substitute, not a decision modifier."
            applicability = "invalid_or_stale"
        prov["air_temperature_c"] = _classify_field("air_temperature_c", presence="present" if temp_val is not None else "absent",
                                                     applicability=applicability, reason=reason,
                                                     provenance={"value": temp_val, "unit": weather.get("unit", "°C"),
                                                                  "source": weather.get("source"),
                                                                  "provider": weather.get("provider"),
                                                                  "status": status})

    # Humidity / precipitation / wind: received; honestly classified by what
    # actually uses them. Humidity is advisory risk context only (humidity flag,
    # never a 50.0 index cap or weather_exposure_risk_advisory status). It is
    # informational_only in every environment (never a numerical suitability
    # criterion, never a recommendation-status change). Precipitation and wind
    # flow into the open-field exposure screen (rain/wind flags -> 50.0 index
    # cap and weather_exposure_risk_advisory) -> contextual_modifier for open-field;
    # for greenhouse they are informational_only (never an indoor decision
    # input, never a feasibility input without structural/ventilation config).
    # Per-sub-field eligibility (P0-1/P1-2): never label a sub-field
    # contextual_modifier solely because the overall reading is eligible.
    # Each received sub-field is classified against its own central-trust
    # validation (unit, range, window, freshness, provenance) via the same
    # validator the exposure screen uses — a sub-field that fails is honestly
    # reported invalid_or_stale and never presented as a decision modifier.
    from services.weather_provider import weather_subfields_validated as _subfields
    from services.weather_provider import _validate_hourly_forecast_entries as _validate_entries

    _validated = _subfields(weather)
    _temp_sub = _validated.get("air_temperature_c") or {}
    _base_eligible = bool(_temp_sub.get("eligible"))
    _base_provisional = bool(_temp_sub.get("provisional"))
    _base_reason = _temp_sub.get("reason") or "weather_not_eligible"

    for fname, key, note in (
        ("relative_humidity_pct", "relative_humidity_pct", "Relative humidity is advisory risk context only (humidity flag in the exposure screen); it is NEVER a numerical suitability criterion, never a final-index cap or recommendation-status change, and never a crop-specific profile criterion."),
        ("precipitation_mm", "precipitation_mm", "Precipitation feeds the exposure screen (rain flag); it does not drive any profile score directly."),
        ("wind_speed_kmh", "wind_speed_kmh", "Wind speed feeds the exposure screen (wind flag); it does not drive any profile score directly."),
    ):
        sub = _validated.get(fname) or {}
        sub_value = sub.get("value")
        raw_value = weather.get(key)
        sub_eligible = bool(sub.get("eligible")) and not _base_provisional
        if raw_value is None and sub_value is None:
            prov[fname] = _classify_field(fname, presence="absent", applicability="not_applicable",
                                          reason=f"{note} Weather field not received/supported by provider.", provenance=None)
        elif not _base_eligible:
            prov[fname] = _classify_field(fname, presence="present", applicability="invalid_or_stale",
                                          reason=(f"{note} Reading not usable for scoring ({_base_reason}); "
                                                   "never presented as usable evidence or a decision modifier."),
                                          provenance={"value": sub_value, "unit": None,
                                                      "source": weather.get("source"), "provider": weather.get("provider")})
        elif not sub_eligible:
            prov[fname] = _classify_field(fname, presence="present", applicability="invalid_or_stale",
                                          reason=(f"{note} Sub-field not usable for scoring ({sub.get('reason') or 'invalid'}); "
                                                   "never presented as usable evidence or a decision modifier."),
                                          provenance={"value": sub_value, "unit": None,
                                                      "source": weather.get("source"), "provider": weather.get("provider")})
        else:
            if fname == "relative_humidity_pct":
                # Honest: RH is advisory risk context only — visible in the exposure
                # block's humidity flag, never a numerical criterion, never an index cap.
                applicability = "informational_only"
                if environment == "greenhouse":
                    reason = note + (" For greenhouse it is informational-only context: not scored, not an indoor "
                                     "substitute, and never a feasibility input without structural/ventilation config.")
                else:
                    reason = (note + " (validated risk-context input; the humidity flag is visible in the exposure "
                              "block; duration/leaf-wetness evidence is not available in this prototype).")
            elif environment == "open_field":
                applicability = "contextual_modifier"
                reason = note + " (advisory exposure input; not a profile criterion)."
            else:
                applicability = "informational_only"
                reason = note + (" For greenhouse it is informational-only context: not scored, not an indoor "
                                 "substitute, and not quantifiable against greenhouse feasibility without "
                                 "structural/ventilation/heating configuration.")
            prov[fname] = _classify_field(fname, presence="present", applicability=applicability,
                                          reason=reason,
                                          provenance={"value": sub_value, "unit": None,
                                                       "source": weather.get("source"), "provider": weather.get("provider")})

    # Hourly forecast — advisory only, where supported AND eligible.
    # Same central eligibility contract as the exposure screen, PER ENTRY: a
    # reading that is stale/unverified/future-dated is rejected outright; and
    # when every entry fails timestamp/horizon/unit validation the forecast and
    # the derived forecast exposure are reported excluded/invalid — never
    # presented as decision modifiers.
    hourly = weather.get("hourly_forecast")
    hourly_block = _validated.get("hourly_forecast") or {}
    _validated_entries = (hourly_block.get("value")
                          if hourly_block.get("eligible") and not _base_provisional else None)
    if isinstance(hourly, list) and hourly:
        if not _base_eligible:
            prov["hourly_forecast"] = _classify_field(
                "hourly_forecast", presence="present", applicability="invalid_or_stale",
                reason=(f"24h hourly forecast not usable for scoring ({_base_reason}); exposure block excluded. "
                        "never presented as advisory usable evidence or a decision modifier."),
                provenance={"entries_provided": len(hourly),
                            "note": "entries not derived or presented; reading not usable for scoring"})
            prov["forecast_exposure"] = _classify_field(
                "forecast_exposure", presence="present", applicability="invalid_or_stale",
                reason=(f"Derived 24h forecast exposure features excluded: reading not usable for scoring "
                        f"({_base_reason})."),
                provenance={"entries_provided": len(hourly),
                            "note": "features not derived; reading not usable for scoring"})
        elif not _validated_entries:
            # Every entry failed timestamp/horizon/unit validation.
            _reject_reason = hourly_block.get("reason") or "hourly_forecast_no_valid_entries"
            _reject_completeness = hourly_block.get("completeness")
            prov["hourly_forecast"] = _classify_field(
                "hourly_forecast", presence="present", applicability="invalid_or_stale",
                reason=(f"24h hourly forecast rejected: every entry failed timestamp/horizon/unit validation "
                        f"({_reject_reason}); never presented as advisory usable evidence or a decision modifier."),
                provenance={"entries_provided": len(hourly),
                            "note": "entries not derived or presented; all entries failed validation",
                            "completeness": _reject_completeness})
            prov["forecast_exposure"] = _classify_field(
                "forecast_exposure", presence="present", applicability="invalid_or_stale",
                reason=(f"Derived 24h forecast exposure features excluded: every entry failed "
                        f"timestamp/horizon/unit validation ({_reject_reason})."),
                provenance={"entries_provided": len(hourly),
                            "note": "features not derived; all entries failed validation",
                            "completeness": _reject_completeness})
        else:
            exposure = _forecast_exposure_features(hourly)
            if not exposure or not exposure.get("hours_considered"):
                # Defend against a feature derivation with no usable entries.
                prov["hourly_forecast"] = _classify_field(
                    "hourly_forecast", presence="present", applicability="invalid_or_stale",
                    reason="24h hourly forecast rejected: no valid entries after validation; "
                           "never presented as advisory usable evidence or a decision modifier.",
                    provenance={"entries_provided": len(hourly),
                                "note": "entries not derived or presented"})
                prov["forecast_exposure"] = _classify_field(
                    "forecast_exposure", presence="present", applicability="invalid_or_stale",
                    reason="Derived 24h forecast exposure features excluded: no valid entries after validation.",
                    provenance={"entries_provided": len(hourly),
                                "note": "features not derived; no valid entries"})
                return prov
            _forecast_applicability = "contextual_modifier" if environment == "open_field" else "informational_only"
            _forecast_note = ("24h hourly forecast is advisory context only (feeds the open-field exposure screen; "
                              "not a suitability score or seasonal forecast)." if environment == "open_field"
                              else "24h hourly forecast is informational-only for greenhouse; not scored, not an indoor "
                                      "substitute, not quantifiable without structural/ventilation configuration.")
            prov["hourly_forecast"] = _classify_field(
                "hourly_forecast", presence="present", applicability=_forecast_applicability,
                reason=_forecast_note,
                provenance={"hours_considered": exposure.get("hours_considered"),
                            "max_temp": exposure.get("max_temp"), "min_temp": exposure.get("min_temp"),
                            "mean_temp": exposure.get("mean_temp"),
                            "frost_proxy_hours": exposure.get("frost_proxy_hours"),
                            "heat_proxy_hours": exposure.get("heat_proxy_hours"),
                            "precipitation_hours": exposure.get("precipitation_hours"),
                            "forecast_uncertainty": "hourly forecast is deterministic fixture/Open-Meteo style advisory data",
                            "note": "not a seasonal forecast; not a planting clearance"})
            prov["forecast_exposure"] = _classify_field(
                "forecast_exposure", presence="present", applicability=_forecast_applicability,
                reason=("Derived 24h forecast exposure features (advisory): " if environment == "open_field"
                        else "Derived 24h forecast exposure features (informational-only for greenhouse): ") + "; ".join(
                    f"{k}={exposure[k]}" for k in ("hours_considered", "max_temp", "min_temp", "frost_proxy_hours", "heat_proxy_hours", "precipitation_hours") if k in exposure),
                provenance=exposure)
    else:
        prov["hourly_forecast"] = _classify_field(
            "hourly_forecast", presence="absent", applicability="not_applicable",
            reason="Hourly forecast not received/supported by this provider (e.g. fixture provider); single current reading is explicit.", provenance=None)
        prov["forecast_exposure"] = _classify_field(
            "forecast_exposure", presence="absent", applicability="not_applicable",
            reason="No 24h hourly forecast available to derive exposure features; not applicable (never substituted).", provenance=None)
    return prov


# ---------------------------------------------------------------------------
# P0-B — weather exposure risk (current + 24h forecast), documented thresholds
# ---------------------------------------------------------------------------
# Derivation is transparent and crop-agnostic. Thresholds are engineering
# assumptions (harvest/night-protection proxies), documented here and carried
# with every exposure block; they are never presented as crop-specific
# biology, never a planting clearance and never a substitute for the
# crop-specific temperature band. The temperature band remains the
# crop-specific scoring input; this block is an ADDITIONAL transparent
# exposure screen.
# _WEATHER_EXPOSURE_THRESHOLDS:
#   frost:  ≤2 °C = moderate (near-freezing); ≤0 °C = critical (freezing)
#   heat:   ≥35 °C = moderate; ≥40 °C = critical
#   wind:   ≥40 km/h = moderate; ≥60 km/h = critical
#   rain:   ≥10 mm total (forecast) or single-reading ≥10 mm = moderate;
#            ≥25 mm total / single-reading ≥25 mm = critical
_WEATHER_EXPOSURE_THRESHOLDS = {
    "frost": {"moderate_c": 2.0, "critical_c": 0.0},
    "heat": {"moderate_c": 35.0, "critical_c": 40.0},
    "wind_speed_kmh": {"moderate_kmh": 40.0, "critical_kmh": 60.0},
    "precipitation_mm": {"moderate_mm": 10.0, "critical_mm": 25.0},
    # Humidity: advisory RISK context only — crop-agnostic engineering-assumption
    # proxy, NOT a crop/stage-specific suitability criterion. The bands are informed
    # by published extension guidance (UKY PPFS-GH-1: disease-favoring environments
    # include high RH ~90%+ / free moisture / warm temperature — a multi-factor
    # scenario, not a single RH threshold; UMN tomato-leaf-mold: over 85% favors
    # severe epidemics but disease can occur below 85%; UMN tree/shrub leaf spots:
    # infection needs ~12–24 h of prolonged very-high humidity or free moisture).
    # Humidity is NEVER a capping/critical exposure flag.
    "humidity_pct": {"moderate_pct": 70.0, "critical_pct": 85.0},
}


def _exposure_risk_flag(value, moderate, critical, mode="le"):
    """Return none/moderate/critical for a scalar value vs documented proxies.

    mode 'le': lower value = worse (frost); mode 'ge': higher value = worse.
    """
    if value is None:
        return "none"
    if mode == "le":
        if value <= critical:
            return "critical"
        if value <= moderate:
            return "moderate"
        return "none"
    if value >= critical:
        return "critical"
    if value >= moderate:
        return "moderate"
    return "none"


def _weather_exposure_risk(weather, *, now=None, horizon_hours=24):
    """Derive a transparent exposure-risk block from a weather dict.

    P0-1/P0-2 honesty contract:
      - the block is never derived from a reading that is not eligible under
        the central trust contract (fresh, unit-verified, provenance-identifiable,
        in-window, not future-dated, temperature in range) — the caller must not
        call this with a non-eligible reading;
      - every sub-field (RH, precipitation, wind, hourly forecast) is validated
        individually before it can move a flag, the status or a recommendation.

    Returns {status, flags, current, forecast, thresholds, basis, advisory_only}.
    Honest: returns {}-like block with status 'none' when nothing usable is
    present; never fabricates thresholds; never scores the crop.
    Humidity is recorded in `flags` as advisory risk context only — it never
    changes `status`, never caps the final index, and never changes a status.
    """
    from services.weather_provider import weather_subfields_validated

    out = {
        "status": "none",
        "flags": {"frost": "none", "heat": "none", "wind": "none", "rain": "none", "humidity": "none"},
        "current": {},
        "forecast": {},
        "thresholds": dict(_WEATHER_EXPOSURE_THRESHOLDS),
        "basis": "documented generic engineering-assumption thresholds; advisory, not crop-specific biology",
        "advisory_only": True,
        "subfield_eligibility": {},
    }
    if not isinstance(weather, dict):
        return out

    # P0-1: validate every weather sub-field individually against the central
    # contract; invalid/unverified/stale/future-dated sub-fields never move the
    # flags or the status.
    validated = weather_subfields_validated(weather, now=now, horizon_hours=horizon_hours)
    out["subfield_eligibility"] = {
        name: {"eligible": bool(v.get("eligible")), "reason": v.get("reason")}
        for name, v in validated.items()
        if isinstance(v, dict)
    }

    temp = (validated.get("air_temperature_c") or {}).get("value")
    wind = (validated.get("wind_speed_kmh") or {}).get("value")
    precip = (validated.get("precipitation_mm") or {}).get("value")
    rh = (validated.get("relative_humidity_pct") or {}).get("value")
    for key, val in (("air_temperature_c", temp), ("wind_speed_kmh", wind),
                     ("precipitation_mm", precip), ("relative_humidity_pct", rh)):
        if val is not None:
            out["current"][key] = round(val, 2)
    if temp is not None:
        out["flags"]["frost"] = _exposure_risk_flag(temp, 2.0, 0.0, "le")
        out["flags"]["heat"] = _exposure_risk_flag(temp, 35.0, 40.0, "ge")
    if wind is not None:
        out["flags"]["wind"] = _exposure_risk_flag(wind, 40.0, 60.0, "ge")
    if precip is not None:
        out["flags"]["rain"] = _exposure_risk_flag(precip, 10.0, 25.0, "ge")
    if rh is not None:
        out["flags"]["humidity"] = _exposure_risk_flag(rh, 70.0, 85.0, "ge")

    # --- forecast (24h hourly) derived exposure features ---
    forecast_block = validated.get("hourly_forecast") or {}
    hourly = forecast_block.get("value")
    if isinstance(hourly, list) and hourly:
        features = _forecast_exposure_features(hourly, now=now, horizon_hours=horizon_hours)
        if features:
            out["forecast"] = features
            out["forecast"]["completeness"] = forecast_block.get("completeness")
            f_min = features.get("min_temp")
            f_max = features.get("max_temp")
            f_precip_total = features.get("total_precipitation_mm")
            f_wind = features.get("max_wind_kmh")
            f_frost_hours = features.get("frost_proxy_hours", 0)
            f_heat_hours = features.get("heat_proxy_hours", 0)
            f_rain_hours = features.get("precipitation_hours", 0)
            if f_min is not None:
                # Forecast frost/heat: min temp below the freeze proxies.
                out["flags"]["frost"] = _exposure_risk_flag(
                    min(f_min, temp if temp is not None else 99.0), 2.0, 0.0, "le") if f_min <= 2.0 else out["flags"]["frost"]
                if f_min <= 2.0 and out["flags"]["frost"] not in ("critical",):
                    out["flags"]["frost"] = "moderate" if f_min > 0.0 else "critical"
            if f_max is not None and f_max >= 35.0:
                fc = "critical" if f_max >= 40.0 else "moderate"
                if out["flags"]["heat"] == "none" or out["flags"]["heat"] == "moderate":
                    out["flags"]["heat"] = fc
            if f_wind is not None and f_wind >= 40.0:
                fc = "critical" if f_wind >= 60.0 else "moderate"
                if out["flags"]["wind"] == "none" or out["flags"]["wind"] == "moderate":
                    out["flags"]["wind"] = fc
            if f_precip_total is not None and f_precip_total >= 10.0:
                fc = "critical" if f_precip_total >= 25.0 else "moderate"
                if out["flags"]["rain"] == "none" or out["flags"]["rain"] == "moderate":
                    out["flags"]["rain"] = fc
            out["forecast"]["frost_hours_proxy"] = f_frost_hours
            out["forecast"]["heat_hours_proxy"] = f_heat_hours
            out["forecast"]["precipitation_hours"] = f_rain_hours

    # --- overall status: worst flag wins ---
    # Humidity is recorded as advisory risk context only. It is NOT aggregated into
    # the status/cap: a single RH snapshot must not fabricate a crop-wide penalty.
    # Only frost/heat/wind/rain flags (and forecast-derived flags) drive status.
    _rank = {"none": 0, "moderate": 1, "critical": 2}
    worst = max((_rank.get(v, 0) for k, v in out["flags"].items() if k != "humidity"), default=0)
    if worst == 2:
        out["status"] = "critical"
    elif worst == 1:
        out["status"] = "moderate"
    # Transparent advisory note for the caller: visible, non-capping.
    _rh_flag = out["flags"].get("humidity", "none")
    if _rh_flag in ("moderate", "critical"):
        out["humidity_advisory"] = (
            "High humidity (>= 70%) recorded as advisory risk context only. The band is a "
            "crop-agnostic proxy — NOT a crop/stage-specific suitability criterion, "
            "NOT a disease/infection probability, and NEVER a final-index cap or an "
            "equipment/structural verdict. Duration/leaf-wetness/disease-presence evidence "
            "is not available in this prototype.")
    return out


def _forecast_exposure_features(hourly, *, now=None, horizon_hours=24):
    """Derived (transparent) 24h forecast exposure features from hourly entries.

    P0-2: every entry is re-validated here before it may be used — timestamp
    parsing, timezone normalization, chronological ordering, deduplication and
    24-hour-horizon filtering, plus per-variable unit validation. Entries that
    fail any of these tests never influence the exposure status, score, ranking
    or recommendations. Completeness is reported honestly.

    Only uses profile-independent, documented thresholds (frost/heat proxies) and
    arithmetic over the validated forecast entries. Returns honest, advisory values.
    """
    from services.weather_provider import _validate_hourly_forecast_entries

    if not isinstance(hourly, list) or not hourly:
        return {"hours_considered": 0}
    validated = _validate_hourly_forecast_entries(hourly, now=now, horizon_hours=horizon_hours)
    entries = validated["entries"]
    temps = [e.get("temperature_2m") for e in entries if isinstance(e, dict) and isinstance(e.get("temperature_2m"), (int, float))]
    precip = [e.get("precipitation_mm") for e in entries if isinstance(e, dict) and isinstance(e.get("precipitation_mm"), (int, float))]
    wind = [e.get("wind_speed_kmh") for e in entries if isinstance(e, dict) and isinstance(e.get("wind_speed_kmh"), (int, float))]
    out = {
        "hours_considered": len(entries),
        "completeness": validated.get("completeness"),
    }
    if not temps and not precip and not wind:
        return out
    if temps:
        out["max_temp"] = round(max(temps), 2)
        out["min_temp"] = round(min(temps), 2)
        out["mean_temp"] = round(sum(temps) / len(temps), 2)
        out["frost_proxy_hours"] = sum(1 for t in temps if t < 5.0)
        out["heat_proxy_hours"] = sum(1 for t in temps if t >= 35.0)
    if precip:
        out["precipitation_hours"] = sum(1 for p in precip if p > 0.0)
        out["total_precipitation_mm"] = round(sum(precip), 2)
    if wind:
        out["max_wind_kmh"] = round(max(wind), 2)
    out["source"] = "derived from 24h hourly forecast entries"
    out["basis"] = "advisory derived features, not a seasonal suitability forecast"
    return out


def _classify_fields(*, environment, soil_result, criteria, weather, weather_criterion,
                     profile, meta, season_region, environmental_observations, stage, period,
                     context, season_region_integration=None, evaluated=None, weather_exposure=None):
    """Field-level provenance and classification for the pre-planting decision.

    Every received field is tagged with ONE applicability status:
    scored | contextual_modifier | optional_missing | required_missing |
    invalid_or_stale | redundant_correlated | not_applicable | research_unsupported |
    informational_only.

    B1 honest semantics:
      * a field is labelled "scored" ONLY when its criterion was actually
        evaluated AND contributed to the authoritative final index (per the
        `evaluated` subset passed by the caller). Mismatch-rejected readings
        (unit/method/stale/invalid) NEVER carry the "scored" label.
      * auxiliary/raw readings that cannot be scored (salinity/TDS without EC
        mapping, non-independent NPK, unstructured readings) are classified
        as research_unsupported / invalid_or_stale with precise reasons — never
        silently dropped or silently scored.
    """
    reads = soil_result.get("readings", {}) if isinstance(soil_result, dict) else {}
    invalid = soil_result.get("invalid", {}) if isinstance(soil_result, dict) else {}
    completeness = soil_result.get("completeness") if isinstance(soil_result, dict) else None
    npk_interpretation = soil_result.get("npk_interpretation", {}) if isinstance(soil_result, dict) else {}
    if not isinstance(npk_interpretation, dict):
        npk_interpretation = {}
    npk_independent = bool(npk_interpretation.get("independent_measurement") is True)
    prov = {}

    evaluated = evaluated if isinstance(evaluated, dict) else {}

    def _field_value(reading):
        if isinstance(reading, dict):
            return reading.get("value"), reading.get("unit"), reading.get("method"), reading.get("confidence")
        if isinstance(reading, (int, float)) and not isinstance(reading, bool):
            return reading, None, None, None
        return None, None, None, None

    def _crit_scored(name):
        crit = criteria.get(name) if isinstance(criteria, dict) else None
        if not isinstance(crit, dict):
            return False
        if crit.get("status") not in SCORE_BY_STATUS:
            return False
        if crit.get("criterion_score") is None:
            return False
        if name not in evaluated:
            return False
        return True

    def soil_field_classification(name, spec_label):
        reading = reads.get(name)
        invalid_reason = invalid.get(name) if isinstance(invalid, dict) else None
        if isinstance(invalid_reason, (str, int)) and str(invalid_reason).strip():
            return _classify_field(name, presence="invalid", applicability="invalid_or_stale",
                                   reason=str(invalid_reason), provenance=None)
        presence = "absent"
        if reading is None:
            presence = "absent"
        elif not isinstance(reading, dict):
            # Unstructured reading (raw scalar). Honestly unscorable.
            val, unit, meth, conf = _field_value(reading)
            if isinstance(reading, (int, float)) and not isinstance(reading, bool):
                return _classify_field(name, presence="present", applicability="invalid_or_stale",
                                       reason="Reading is an unstructured scalar; no structured provenance/unit. Never scored.",
                                       provenance={"value": val, "unit": unit})
            return _classify_field(name, presence="present", applicability="invalid_or_stale",
                                   reason="Unstructured reading (not an object); never scored.",
                                   provenance=None)
        else:
            presence = "present"
        if presence == "absent":
            return _classify_field(name, presence="absent", applicability="required_missing",
                                   reason="Required measured field is missing from Rule1 input.", provenance=None)
        val, unit, meth, conf = _field_value(reading)
        provisional = bool(reading.get("quality") == "stale")
        if provisional:
            return _classify_field(name, presence="stale", applicability="invalid_or_stale",
                                   reason="Stale soil reading (quality=stale); never scored.",
                                   provenance={"value": val, "unit": unit})
        if _crit_scored(name):
            return _classify_field(name, presence="present", applicability="scored",
                                   reason="Scored against crop-specific profile band.",
                                   provenance={"value": val, "unit": unit, "method": meth, "confidence": conf})
        # Not scored: classify honestly by the profile/criterion reason.
        crit = criteria.get(name) if isinstance(criteria, dict) else None
        crit_reason = crit.get("reason") if isinstance(crit, dict) else None
        crit_status = crit.get("status") if isinstance(crit, dict) else None
        if isinstance(crit, dict) and crit.get("provisional_method"):
            # P0-D: provisional non-comparable screening — never a verified
            # comparable measurement; excluded from the authoritative subset.
            return _classify_field(name, presence="present", applicability="research_unsupported",
                                   reason="Provisional non-comparable screening (undeclared method or "
                                          "non-comparable method); never a verified comparable measurement.",
                                   provenance={"value": val, "unit": unit, "method": meth,
                                               "method_compatibility": crit.get("method_compatibility"),
                                               "confidence": conf})
        reason_text = str(crit_reason or "criterion_unscored")
        if crit_status == "insufficient_data":
            if reason_text.startswith("measurement_missing") or reason_text.startswith("environmental_observations_missing"):
                applicability, reason = "required_missing", "Criterion unscored: " + reason_text
            elif reason_text.startswith("measurement_unit_mismatch") or reason_text.startswith("measurement_invalid"):
                applicability, reason = "invalid_or_stale", "Criterion unscored: " + reason_text
            elif reason_text.startswith("measurement_method_not_applicable") or reason_text.startswith("growing_medium_not_applicable"):
                applicability, reason = "research_unsupported", "Criterion unscored: " + reason_text
            elif reason_text.startswith("unknown_stage") or reason_text.startswith("unknown_period") or reason_text.startswith("stage_period_requirement_missing"):
                applicability, reason = "required_missing", "Criterion unscored: " + reason_text
            else:
                applicability, reason = "invalid_or_stale", "Criterion unscored: " + reason_text
        else:
            applicability, reason = "invalid_or_stale", "Criterion unscored: " + reason_text
        return _classify_field(name, presence="present", applicability=applicability, reason=reason,
                               provenance={"value": val, "unit": unit, "method": meth, "confidence": conf})

    prov["ph"] = soil_field_classification("ph", "ph")
    prov["ec"] = soil_field_classification("ec", "ec")
    prov["soil_moisture"] = soil_field_classification("soil_moisture", "soil_moisture")
    prov["soil_temperature"] = soil_field_classification("soil_temperature", "soil_temperature")

    # Nutrient keys (forward-compatible: profiled NPK criteria would be scored)
    for nutrient in ("nitrogen", "phosphorus", "potassium"):
        prov[nutrient] = soil_field_classification(nutrient, nutrient)

    # --- TDS / Salinity: optional, method-aware, deduplicated against EC ---
    ec_present = reads.get("ec") is not None
    salinity = reads.get("salinity")
    tds = reads.get("tds")

    def _aux_value(reading):
        if reading is None:
            return None
        if isinstance(reading, dict):
            return reading.get("value") or reading.get("unit")
        return reading

    def _aux_prov(reading):
        if isinstance(reading, dict):
            return {"value": reading.get("value"), "unit": reading.get("unit")}
        if isinstance(reading, (int, float)) and not isinstance(reading, bool):
            return {"value": reading, "unit": None}
        return {"value": reading, "unit": None}

    salinity_present = salinity is not None
    tds_present = tds is not None
    salinity_valid = isinstance(salinity, dict) or (isinstance(salinity, (int, float)) and not isinstance(salinity, bool))
    tds_valid = isinstance(tds, dict) or (isinstance(tds, (int, float)) and not isinstance(tds, bool))

    if ec_present and (salinity_present or tds_present):
        # EC already encodes the salinity signal; raw aux readings are never scored.
        for aux_field, reading in (("salinity", salinity), ("tds", tds)):
            if reading is None:
                prov[aux_field] = _classify_field(
                    aux_field, presence="absent", applicability="optional_missing",
                    reason="Optional field absent; EC is already an EC-based salinity proxy. Never blocks scoring.")
            elif isinstance(reading, dict) and bool(reading.get("quality") == "stale"):
                prov[aux_field] = _classify_field(
                    aux_field, presence="stale", applicability="invalid_or_stale",
                    reason="Stale salinity/tds reading; never scored.", provenance=_aux_prov(reading))
            elif isinstance(reading, dict) and not _aux_value(reading):
                prov[aux_field] = _classify_field(
                    aux_field, presence="invalid", applicability="invalid_or_stale",
                    reason="Salinity/tds reading present but unmeasurable; never scored.", provenance=_aux_prov(reading))
            else:
                prov[aux_field] = _classify_field(
                    aux_field, presence="present", applicability="redundant_correlated",
                    reason="EC already encodes the salinity signal; raw salinity/tds readings are NOT scored (never double-counted).",
                    provenance=_aux_prov(reading))
    elif ec_present:
        prov["salinity"] = _classify_field("salinity", presence="absent", applicability="optional_missing",
                                           reason="Optional field absent; EC is already an EC-based salinity proxy. Never blocks scoring.")
        prov["tds"] = _classify_field("tds", presence="absent", applicability="optional_missing",
                                      reason="Optional field absent; EC is already an EC-based salinity proxy. Never blocks scoring.")
    elif salinity_present or tds_present:
        # EC absent, auxiliary reading present: no calibrated profile maps raw units to ECe.
        for aux_field, reading in (("salinity", salinity), ("tds", tds)):
            if reading is None:
                prov[aux_field] = _classify_field(aux_field, presence="absent", applicability="optional_missing",
                                                  reason="Optional field absent.")
                continue
            is_stale = isinstance(reading, dict) and bool(reading.get("quality") == "stale")
            if is_stale:
                prov[aux_field] = _classify_field(aux_field, presence="stale", applicability="invalid_or_stale",
                                                   reason="Stale salinity/tds reading; never scored.",
                                                   provenance=_aux_prov(reading))
            elif isinstance(reading, dict) and not _aux_value(reading):
                prov[aux_field] = _classify_field(aux_field, presence="invalid", applicability="invalid_or_stale",
                                                   reason="Salinity/tds reading present but unmeasurable; never scored.",
                                                   provenance=_aux_prov(reading))
            else:
                prov[aux_field] = _classify_field(aux_field, presence="present", applicability="research_unsupported",
                                                   reason=("Raw salinity register has no calibrated profile mapping for this environment; never scored."
                                                           if aux_field == "salinity" else
                                                           "Raw TDS register has no calibrated profile mapping for this environment; never scored. Do not convert TDS→EC without a verified factor."),
                                                   provenance=_aux_prov(reading))
    else:
        prov["salinity"] = _classify_field("salinity", presence="absent", applicability="optional_missing",
                                           reason="Optional field absent; never blocks scoring.")
        prov["tds"] = _classify_field("tds", presence="absent", applicability="optional_missing",
                                      reason="Optional field absent; never blocks scoring.")

    # --- nutrient field classification (B5): independent/lab NPK only ---
    # NPK has NO profile-declared nutrient criterion in this prototype. Even an
    # independent lab/sensor NPK reading therefore drives no downstream decision;
    # it is reported honestly as informational_only, never presented as a
    # decision modifier. Non-independent/unknown NPK is not_applicable with an
    # explicit unsupported-method reason.
    for nutrient in ("nitrogen", "phosphorus", "potassium"):
        reading = reads.get(nutrient)
        if reading is not None:
            val, unit, meth, conf = _field_value(reading)
            if npk_independent:
                prov[nutrient] = _classify_field(
                    nutrient, presence="present",
                    applicability="informational_only",
                    reason="Independent NPK reading (lab/independent sensor); no profile-declared nutrient criterion for this crop/environment, so it is NOT scored and is never a decision modifier. Indicative only; never fertilizer-dosing guidance.",
                    provenance={"value": val, "unit": unit, "method": meth or (npk_interpretation.get("mode") if isinstance(npk_interpretation, dict) else None),
                                    "confidence": conf,
                                    "independent": True})
            else:
                prov[nutrient] = _classify_field(
                    nutrient, presence="present",
                    applicability="not_applicable",
                    reason="NPK is not independent evidence (EC-derived ZTS-3002 placeholder or unverified device register). Never scored; explicit unsupported-method reason.",
                    provenance={"value": val, "unit": unit, "method": meth or (npk_interpretation.get("mode") if isinstance(npk_interpretation, dict) else None),
                                    "confidence": conf,
                                    "independent": False})
        else:
            prov[nutrient] = _classify_field(nutrient, presence="absent", applicability="not_applicable",
                                             reason="NPK is not used for suitability scoring; no profile binding.")

    # --- weather fields (B2): every received field classified individually ---
    _weather_fields = ("air_temperature_c", "relative_humidity_pct", "precipitation_mm",
                       "wind_speed_kmh", "hourly_forecast", "forecast_exposure")
    if environment == "open_field":
        prov.update(_classify_weather_fields(weather, weather_criterion, _weather_fields, "open_field"))
    else:
        prov.update(_classify_weather_fields(weather, weather_criterion, _weather_fields, "greenhouse"))
    # P0-B: the weather-exposure block is a derived, transparent advisory feature.
    if weather_exposure is None:
        prov["weather_exposure"] = _classify_field(
            "weather_exposure", presence="absent", applicability="not_applicable",
            reason=("No usable fresh weather; exposure risk not derived (never screened stale/unverified weather)."),
            provenance=None)
    else:
        _exp = weather_exposure
        _flags = _exp.get("flags", {}) if isinstance(_exp, dict) else {}
        _non_none = {k: v for k, v in _flags.items() if v != "none"}
        if environment == "open_field":
            _exp_applicability = "contextual_modifier"
            _exp_reason = ("Derived frost/heat/wind/rain/humidity exposure screen (advisory; open-field frost/heat/wind/rain "
                          "feeds the 50.0 cap and weather_exposure_risk_advisory): "
                           + ("; ".join(f"{k}={v}" for k, v in _non_none.items()) if _non_none else "all proxies nominal")
                           + " — humidity is recorded as advisory risk context only (never a cap or criterion).")
        else:
            _exp_applicability = "informational_only"
            _exp_reason = ("Derived frost/heat/wind/rain/humidity exposure screen is informational-only for greenhouse; "
                           "never an indoor suitability input, never an actuation trigger, never quantifiable "
                           "against structure/ventilation configuration (not available here): "
                           + ("; ".join(f"{k}={v}" for k, v in _non_none.items()) if _non_none else "all proxies nominal"))
        prov["weather_exposure"] = _classify_field(
            "weather_exposure", presence="present", applicability=_exp_applicability,
            reason=_exp_reason,
            provenance={"status": _exp.get("status"), "flags": _flags,
                        "forecast": _exp.get("forecast")})

    # Top-level weather record kept for compatibility and summary counts.
    if environment == "open_field" and isinstance(weather, dict):
        _temp_crit = criteria.get("weather_temperature") if isinstance(criteria, dict) else None
        _prov = bool(isinstance(weather_criterion, dict) and weather_criterion.get("provisional"))
        _crit_status = weather_criterion.get("status") if isinstance(weather_criterion, dict) else None
        _wstatus = weather.get("status")
        if _temp_crit is not None and _temp_crit.get("status") in SCORE_BY_STATUS and not _prov and isinstance(_temp_crit.get("criterion_score"), (int, float)):
            _w_app = "scored"
            _w_reason = "Fresh, unit-verified, provenance-identifiable reading; scored against crop-specific optimal/stress band."
        elif _prov:
            _w_app = "contextual_modifier"
            _w_reason = "Legacy raw payload (no timestamp/status) evaluated as PROVISIONAL advisory only; excluded from authoritative score."
        elif _wstatus == "provider_failure" or _wstatus in ("stale", "unverified", "future_dated", "invalid", "missing", "invalid_location", "missing_location", "location_conflict"):
            _w_app = "invalid_or_stale"
            _w_reason = f"Weather not usable for scoring (status={_wstatus})."
        else:
            _w_app = "invalid_or_stale"
            _w_reason = "Weather not usable for scoring; excluded from authoritative score."
        prov["weather"] = _classify_field("weather", presence="present", applicability=_w_app, reason=_w_reason,
                                          provenance=(weather.get("provenance") if isinstance(weather_criterion, dict) else None))
    elif environment == "open_field":
        prov["weather"] = _classify_field("weather", presence="absent", applicability="required_missing",
                                          reason="Open-field weather not supplied; weather criterion is unscored.", provenance=None)
    else:
        prov["weather"] = _classify_field("weather", presence="absent" if not isinstance(weather, dict) else "present",
                                          applicability="informational_only" if isinstance(weather, dict) else "optional_missing",
                                          reason="Greenhouse: outdoor weather is informational-only context (never an indoor substitute, never a decision modifier); internal sensor readings remain authoritative.", provenance=None)

    # Greenhouse observations
    if environment == "greenhouse":
        observations = environmental_observations if isinstance(environmental_observations, dict) else None
        for metric in ("air_temperature", "air_humidity", "co2_ppm", "dli_mol"):
            reading = None
            if observations is not None:
                raw_obs = observations.get(metric)
                if isinstance(raw_obs, dict): reading = raw_obs
                elif isinstance(raw_obs, (int, float)) and not isinstance(raw_obs, bool):
                    reading = {"value": raw_obs, "unit": None}
            if observations is None:
                prov[metric] = _classify_field(metric, presence="absent", applicability="required_missing",
                                              reason="Greenhouse observations missing; all profile air/CO2/DLI criteria are unscored.", provenance=None)
            elif reading is None:
                prov[metric] = _classify_field(metric, presence="absent", applicability="required_missing",
                                              reason="Observation field absent; never scored.", provenance=None)
            else:
                crit = criteria.get(metric)
                if _crit_scored(metric):
                    prov[metric] = _classify_field(metric, presence="present", applicability="scored",
                                                   reason="Scored against stage/period-specific profile band.",
                                                   provenance={"value": reading.get("value"), "unit": reading.get("unit")})
                else:
                    status = crit.get("status") if isinstance(crit, dict) else None
                    reason = "Criterion unscored: " + str(crit.get("reason", "unknown")) if isinstance(crit, dict) else "Criterion unscored."
                    crit_status_reason = str(crit.get("reason", "")) if isinstance(crit, dict) else ""
                    if status == "insufficient_data" and (crit_status_reason.startswith("measurement_missing") or crit_status_reason.startswith("environmental_observations_missing") or crit_status_reason.startswith("unknown_stage") or crit_status_reason.startswith("unknown_period") or crit_status_reason.startswith("stage_period_requirement_missing")):
                        applicability = "required_missing"
                    elif status == "insufficient_data":
                        applicability = "research_unsupported" if crit_status_reason.startswith("profile_requirement_missing") else "invalid_or_stale"
                    else:
                        applicability = "invalid_or_stale"
                    prov[metric] = _classify_field(metric, presence="present", applicability=applicability,
                                                   reason=reason,
                                                   provenance={"value": reading.get("value"), "unit": reading.get("unit")})
        stage_eff = stage
        period_eff = period
        prov["stage"] = _classify_field("stage", presence="present" if stage_eff else "absent",
                                       applicability="contextual_modifier",
                                       reason="Selected growth stage (required for day/night air criteria)." if stage_eff else "Stage not selected; air temperature/RH criteria are unscored.",
                                       provenance={"stage": stage_eff})
        prov["period"] = _classify_field("period", presence="present" if period_eff else "absent",
                                        applicability="contextual_modifier",
                                        reason="Selected daypart (required for stage band selection)." if period_eff else "Period not selected; air temperature/RH criteria are unscored.",
                                        provenance={"period": period_eff})
    else:
        for metric in ("air_temperature", "air_humidity", "co2_ppm", "dli_mol"):
            prov[metric] = _classify_field(metric, presence="absent", applicability="not_applicable",
                                          reason="Open-field assessment; greenhouse observations not applicable.", provenance=None)
        prov["stage"] = _classify_field("stage", presence="absent", applicability="not_applicable",
                                        reason="Season stage not applicable to open-field scoring.", provenance=None)
        prov["period"] = _classify_field("period", presence="absent", applicability="not_applicable",
                                         reason="Period not applicable.", provenance=None)

    # Season / region (contextual, advisory -> eligibility integration)
    season = season_region.get("season", {}) if isinstance(season_region, dict) else {}
    region = season_region.get("region", {}) if isinstance(season_region, dict) else {}
    month = season.get("month")
    integration = season_region_integration if isinstance(season_region_integration, dict) else {}
    prov["season"] = _classify_field("season",
                                    presence="present" if month else "absent",
                                    applicability="contextual_modifier" if month else "not_applicable",
                                    reason=("Season is within the declared preferred months (advisory; not a planting clearance)." if season.get("status") == "in_preferred_season"
                                            else ("Out of preferred season (advisory; not a planting clearance)." if season.get("status") == "out_of_preferred_season"
                                                   else "Season month not declared; checked against declared crop months only.")),
                                    provenance={"month": month, "preferred_months": season.get("preferred_months"),
                                                "month_source": season_region.get("month_source") if isinstance(season_region, dict) else None})
    prov["region"] = _classify_field("region",
                                    presence="present" if region.get("farm_region") else "absent",
                                    applicability="contextual_modifier" if region.get("farm_region") else "not_applicable",
                                    reason=("Farm region supported by crop (advisory)." if region.get("status") == "region_supported"
                                            else ("Farm region NOT in crop supported regions; crop is not feasible for this farm (advisory; not a planting clearance)." if region.get("status") == "region_unsupported"
                                                   else "Farm region not declared; region checked against declared supported regions only.")),
                                    provenance={"farm_region": region.get("farm_region"), "supported_regions": region.get("supported_regions"),
                                                "farm_region_source": season_region.get("farm_region_source") if isinstance(season_region, dict) else None,
                                                "farm_region_trusted": season_region.get("farm_region_trusted") if isinstance(season_region, dict) else None})
    # Season/region feasibility (B4) — explicit eligibility gate summary
    prov["season_region_eligibility"] = _classify_field(
        "season_region_eligibility", presence="present" if integration else "absent",
        applicability=("contextual_modifier" if integration.get("feasible") else "research_unsupported") if integration else "not_applicable",
        reason=(integration.get("reason") or integration.get("status_note") or "Season/region not declared; feasibility not assessed." if integration else "Season/region integration unavailable."),
        provenance={"feasible": integration.get("feasible"), "recommendation_feasibility": integration.get("recommendation_feasibility"),
                    "lifecycle": integration.get("lifecycle"), "season_status": integration.get("season_status"),
                    "region_status": integration.get("region_status")} if integration else None)
    prov["growing_medium"] = _classify_field(
        "growing_medium", presence="present" if (soil_result or {}).get("soil_context", {}).get("growing_medium") else "absent",
        applicability="contextual_modifier",
        reason="Medium checked against crop allowed_media at eligibility time; not a score input.",
        provenance={"growing_medium": (soil_result or {}).get("soil_context", {}).get("growing_medium")})
    prov["soil_type"] = _classify_field(
        "soil_type", presence="present" if (soil_result or {}).get("soil_context", {}).get("soil_type") else "absent",
        applicability="contextual_modifier" if (soil_result or {}).get("soil_context", {}).get("soil_type") else "not_applicable",
        reason="Soil texture is descriptive context; no calibrated soil-texture thresholds in this schema." if (soil_result or {}).get("soil_context", {}).get("soil_type") else "Soil type not declared; no calibrated soil-texture thresholds in this schema.",
        provenance={"soil_type": (soil_result or {}).get("soil_context", {}).get("soil_type")})
    prov["completeness"] = _classify_field("completeness", presence="present",
                                          applicability="contextual_modifier",
                                          reason=f"Rule1 completeness = {completeness}.",
                                          provenance={"completeness": completeness})
    return prov


def _field_provenance_summary(prov):
    counts = {"scored": 0, "contextual_modifier": 0, "optional_missing": 0, "required_missing": 0,
              "invalid_or_stale": 0, "redundant_correlated": 0, "not_applicable": 0, "research_unsupported": 0,
              "informational_only": 0}
    for entry in prov.values():
        key = entry.get("applicability")
        if key in counts:
            counts[key] += 1
    return counts
