"""M3-C — Optional soil type/texture and growing medium separation.

Scope (documented, no invented thresholds):
  - Records soil_type / texture as CONTEXT, never a fabricated criterion.
  - Classifies USDA texture classes from particle-size analysis
    (sand/silt/clay percentages) using the published USDA/NRCS boundaries
    (Soil Survey Manual (NRCS Handbook No. 18, 2017)).
  - Produces QUALITATIVE (non-numeric) advisory descriptors for the twelve
    USDA classes (water retention, drainage, aeration, workability) derived
    from the published FAO/NRCS qualitative family descriptions. No absolute
    mm or porosity values are invented.
  - DISTINGUISHES natural mineral soil texture from growing_medium
    (coco/peat/perlite/soilless/substrates are NOT natural mineral soil).
    For soilless/substrate contexts, texture classification is not applicable
    and is reported honestly as not-applicable — never fabricated.
  - Conservative alias normalization; original user value is preserved.
  - Never infers texture from moisture/pH/EC/NPK.

Sources (all authoritative/published; no unverifiable generic sites):
  - USDA-NRCS Soil Survey Manual (NRCS Handbook No. 18, 2017)
  - FAO — "Physical properties of sandy soils..." (FAO Working Papers, 1968):
      sand low water-holding/high infiltration; clayey high water-holding/slow drainage
  - USDA/NRCS qualitative family groupings: sand/loamy sand (coarse),
    sandy loam (moderately coarse), loam/silt-loam/silt (medium),
    sandy-clay-loam/clay-loam/silty-clay-loam (moderately fine),
    sandy-clay/silty-clay/clay (fine)
"""
from __future__ import annotations

import math
from typing import Any

# ---------------------------------------------------------------------------
# USDA-NRCS texture class aliases (conservative, exact).
# ---------------------------------------------------------------------------
USDA_ALIASES = {
    "sand": "sand",
    "loamy sand": "loamy_sand",
    "loamy_sand": "loamy_sand",
    "sandy loam": "sandy_loam",
    "sandy_loam": "sandy_loam",
    "loam": "loam",
    "silt loam": "silt_loam",
    "silt_loam": "silt_loam",
    "silt": "silt",
    "sandy clay loam": "sandy_clay_loam",
    "sandy_clay_loam": "sandy_clay_loam",
    "clay loam": "clay_loam",
    "clay_loam": "clay_loam",
    "silty clay loam": "silty_clay_loam",
    "silty_clay_loam": "silty_clay_loam",
    "sandy clay": "sandy_clay",
    "sandy_clay": "sandy_clay",
    "silty clay": "silty_clay",
    "silty_clay": "silty_clay",
    "clay": "clay",
}

USDA_CLASSES = (
    "sand", "loamy_sand", "sandy_loam", "silt_loam", "silt", "loam",
    "sandy_clay_loam", "clay_loam", "silty_clay_loam", "sandy_clay",
    "silty_clay", "clay",
)

# Qualitative (non-numeric) family descriptors. Derived from the published
# FAO/NRCS qualitative family grouping and standard qualitative family
# behavior. All descriptors are qualitative — no numeric retained values.
FAMILY_DESCRIPTORS = {
    "sand":              {"family": "coarse", "water_retention": "very_low", "drainage": "very_rapid", "aeration": "very_high", "workability": "easy"},
    "loamy_sand":        {"family": "coarse", "water_retention": "low", "drainage": "rapid", "aeration": "high", "workability": "easy"},
    "sandy_loam":        {"family": "moderately_coarse", "water_retention": "low-moderate", "drainage": "moderate-fast", "aeration": "high", "workability": "easy"},
    "silt_loam":         {"family": "medium", "water_retention": "moderate", "drainage": "moderate", "aeration": "moderate", "workability": "moderate"},
    "silt":              {"family": "medium", "water_retention": "moderate", "drainage": "moderate", "aeration": "moderate", "workability": "moderate"},
    "loam":              {"family": "medium", "water_retention": "moderate", "drainage": "moderate", "aeration": "moderate", "workability": "good"},
    "sandy_clay_loam":   {"family": "moderately_fine", "water_retention": "moderate-high", "drainage": "moderate-slow", "aeration": "moderate", "workability": "moderate"},
    "clay_loam":         {"family": "moderately_fine", "water_retention": "high", "drainage": "slow", "aeration": "moderate", "workability": "moderate-difficult"},
    "silty_clay_loam":   {"family": "moderately_fine", "water_retention": "high", "drainage": "slow", "aeration": "moderate", "workability": "moderate-difficult"},
    "sandy_clay":        {"family": "fine", "water_retention": "high", "drainage": "slow", "aeration": "low", "workability": "difficult"},
    "silty_clay":        {"family": "fine", "water_retention": "very_high", "drainage": "slow", "aeration": "low", "workability": "difficult"},
    "clay":              {"family": "fine", "water_retention": "very_high", "drainage": "very_slow", "aeration": "low", "workability": "difficult"},
}

# Non-natural growing-medium vocabulary (substrates). Natural mineral texture
# does NOT apply to these.
SUBSTRATE_MEDIA = {
    # Natural mineral soil is NOT a substrate; everything below is soilless/substrate.
    "coco", "coco_fibre", "coco_peat", "cocopeat", "peat", "peat_moss", "sphagnum",
    "peat_perlite", "perlite", "perlite_coco", "perlite_peat", "perlite-coco",
    "vermiculite", "rockwool", "coir", "cocos", "soilless", "soil_less",
    "substrate", "aggregate", "sand_perlite", "coco_fibre_perlite",
    "mix", "blend", "sterilized_mix", "coconut_fibre",
}

# Natural growing-medium vocabulary (mineral soil, structured/amended soil).
NATURAL_MEDIA = {
    "mineral_soil", "natural_soil", "soil", "loam", "clay", "sand",
    "sand_loam", "loam_sand", "sandy_loam", "clay_loam", "silt_loam",
    "silt", "clay_silt", "clay-loam", "silty_clay_loam", "silt-loam",
}


def normalize_soil_type_alias(value: Any) -> dict:
    """Conservative alias normalization. Preserves the original value."""
    if not isinstance(value, str) or not value.strip():
        return {"original": value, "normalized": None, "recognized": False, "reason": "not a non-empty string"}
    text = value.strip().lower().replace("-", "_").replace(" ", "_")
    spaced = text.replace("_", " ")
    norm = USDA_ALIASES.get(spaced) or USDA_ALIASES.get(text)
    if norm is None:
        return {"original": value, "normalized": None, "recognized": False,
                "reason": "not a recognized USDA texture class or alias (kept verbatim; no inference)"}
    return {"original": value, "normalized": norm, "recognized": True, "reason": "recognized USDA/NRCS texture class or alias"}


# Narrow, documented computational tolerance for the particle-size total.
# Particle-size fractions are reported in percentages; laboratory reports and
# digital entry round fractions to one decimal place, so the computed total can
# differ from 100 by a floating-point rounding amount. We accept a total within
# +/- 0.5 percentage points of 100.0. This is a NARROW, honest computational
# tolerance — not an agronomic boundary. Anything outside is rejected as invalid.
TOTAL_TOLERANCE_PP = 0.5

# Particle percentages must each be within the physical range [0, 100].
MAX_FRACTION_PCT = 100.0

# USDA/NRCS per-class boundary predicates (SSM ch. 3, 2017, pp. 122-125).
# Each class is an exclusive condition. A valid composition must satisfy
# EXACTLY ONE predicate; the classifier reports "unrecognized" otherwise.
# Exported so callers and the exhaustive coverage test assert exactly-one-match.
USDA_PREDICATES: list[tuple[str, "callable"]] = [
    # Coarse classes (evaluated first).
    ("sand",              lambda s, si, c: s > 85 and si + 1.5 * c < 15),
    ("loamy_sand",        lambda s, si, c: 70 <= s <= 90 and si + 1.5 * c >= 15 and si + 2 * c < 30),
    ("sandy_loam",        lambda s, si, c: (7 <= c < 20 and s > 52 and si + 2 * c >= 30) or (c < 7 and si < 50 and si + 2 * c >= 30)),
    ("silt",              lambda s, si, c: si >= 80 and c < 12),
    ("silt_loam",         lambda s, si, c: (si >= 50 and 12 <= c < 27) or (50 <= si < 80 and c < 12)),
    ("loam",              lambda s, si, c: 7 <= c < 27 and 28 <= si < 50 and s <= 52),
    # Moderately fine classes.
    ("sandy_clay_loam",   lambda s, si, c: 20 <= c < 35 and si < 28 and s > 45),
    ("silty_clay_loam",   lambda s, si, c: 27 <= c < 40 and s <= 20),
    ("clay_loam",         lambda s, si, c: 27 <= c < 40 and 20 < s <= 45),
    # Fine classes.
    ("sandy_clay",        lambda s, si, c: c >= 35 and s > 45),
    ("silty_clay",        lambda s, si, c: c >= 40 and si >= 40),
    ("clay",              lambda s, si, c: c >= 40 and s <= 45 and si < 40),
]


def classify_texture_from_particles(sand_pct: Any, silt_pct: Any, clay_pct: Any) -> dict:
    """Classify using the published USDA/NRCS soil triangle rules.

    Boundaries are the 12 USDA texture classes from Chapter 3 of the
    USDA/NRCS Soil Survey Manual (NRCS Handbook No. 18, 2017), pp. 122-125.

    Particle validation policy (narrow, documented):
      - Each fraction must be a finite number in [0, 100] (inclusive).
      - The sum must be within +/- 0.5 percentage points of 100.0.
      - Individual fractions are never normalized or silently rescaled; the
        original supplied values are preserved in the output. Anything
        outside this policy is reported as invalid, never classified.

    Explicit logic for boundary classes (exclusive predicates):
      Each class is evaluated as an exclusive predicate. A valid composition
      must satisfy exactly one predicate. If it matches zero predicates the
      input is reported as unrecognized; if it matches more than one the
      input is ALSO reported as unrecognized and the conflict is noted.

    Returns recognized=True only when the percentages validate and exactly one
    predicate matches.

    Output contract:
      recognized: bool
      class: str|None
      reason: str
      status: "valid" | "invalid" | "malformed"
      total_pct: float|None
      sand_pct, silt_pct, clay_pct: original supplied values (preserved, unnormalized)
    """
    def _num(v):
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            return None
        try:
            out = float(v)
        except (OverflowError, ValueError):
            return None
        return out if math.isfinite(out) else None

    s = _num(sand_pct)
    si = _num(silt_pct)
    c = _num(clay_pct)
    if s is None or si is None or c is None:
        return {"recognized": False, "class": None, "status": "malformed",
                "reason": "particle-size percentages must be finite numbers",
                "sand_pct": None, "silt_pct": None, "clay_pct": None,
                "total_pct": None}

    if s < 0 or si < 0 or c < 0:
        return {"recognized": False, "class": None, "status": "invalid",
                "reason": "particle-size percentages must not be negative",
                "sand_pct": s, "silt_pct": si, "clay_pct": c, "total_pct": None}

    if s > MAX_FRACTION_PCT or si > MAX_FRACTION_PCT or c > MAX_FRACTION_PCT:
        return {"recognized": False, "class": None, "status": "invalid",
                "reason": f"particle-size percentages must not exceed {MAX_FRACTION_PCT:.0f}% (got sand={s:.1f}, silt={si:.1f}, clay={c:.1f})",
                "sand_pct": s, "silt_pct": si, "clay_pct": c, "total_pct": None}

    total = s + si + c
    if abs(total - 100.0) > TOTAL_TOLERANCE_PP:
        return {"recognized": False, "class": None, "status": "invalid",
                "reason": f"particle-size fractions must total ~100% within ±{TOTAL_TOLERANCE_PP:.1f} pp (got {total:.1f}%)",
                "sand_pct": s, "silt_pct": si, "clay_pct": c, "total_pct": total}

    matches = [name for name, pred in USDA_PREDICATES if pred(s, si, c)]
    if len(matches) != 1:
        if len(matches) == 0:
            reason = (f"particle percentages (sand={s:.1f}, silt={si:.1f}, clay={c:.1f}) do not match a documented USDA class boundary")
        else:
            reason = f"particle percentages match multiple USDA classes ({', '.join(matches)}); ambiguous input not classified"
        return {"recognized": False, "class": None, "status": "invalid",
                "reason": reason,
                "sand_pct": s, "silt_pct": si, "clay_pct": c, "total_pct": total}

    return {"recognized": True, "class": matches[0], "status": "valid",
            "reason": "classified via documented USDA/NRCS boundary rules (Soil Survey Manual / NRCS Handbook No. 18, 2017, ch. 3)",
            "sand_pct": s, "silt_pct": si, "clay_pct": c, "total_pct": total}


def analyze_texture(payload: dict | None) -> dict:
    """Analyze the texture/medium context honestly.

    Provenance discipline (defect / review section 4):
      - soil_type free-text label is a caller-DECLARED label, never a
        measurement; kept separate from the classification
      - particle-size percentages are caller-SUPPLIED inputs; the class is
        CALCULATED from them via USDA/NRCS boundary rules and is NEVER
        reported as a verified lab result (a caller-declared verified-lab
        provenance block is reported as caller-declared, not system-verified)
      - growing_medium: known-substrate vs known-natural-mineral-soil vs
        unrecognized/absent; unspecified/unknown medium is NEVER reported
        as verified mineral soil

    Qualitative descriptors (advisory) are qualitative family descriptors only
    and must not overclaim structure, organic-matter, compaction, or
    measurement-condition behavior. They are advisory-only context: never a
    score, never a crop suitability component, never an actuation.
    """
    out = {
        "status": "not_applicable",
        "soil_type": None,            # original free-text label (caller-declared)
        "soil_type_alias": None,      # normalized alias (caller-declared, context)
        "recognized_class": None,     # classified OR declared (advisory source)
        "declared_label": None,       # {original, normalized, recognized} (caller-declared)
        "classification": None,       # {value, basis, provenance, sand/silt/clay, recognized}
        "advisory": None,             # qualitative family descriptor; never a score
        "medium_context": None,       # {medium, kind, note}
        "separation": None,           # applicable | not_applicable | unknown | unspecified
        "particle_size_status": "absent",  # absent | malformed | invalid | valid
        "errors": [],
        "notes": [],
    }
    if not isinstance(payload, dict):
        return out

    soil_type = payload.get("soil_type")
    medium = payload.get("growing_medium")
    # Distinguish particle-size states explicitly: absent / malformed / invalid / valid.
    particle_size_raw = payload.get("particle_size")
    if particle_size_raw is None:
        # absent
        parts = None
        particle_size_status = "absent"
    elif not isinstance(particle_size_raw, dict):
        # present but not an object — malformed (never silently reported as absent)
        parts = None
        particle_size_status = "malformed"
        out["errors"].append("particle_size must be an object with sand_pct/silt_pct/clay_pct")
        out["notes"].append("particle_size supplied as an unsupported type; not treated as evidence")
    else:
        parts = particle_size_raw
        if not ("sand_pct" in parts and "silt_pct" in parts and "clay_pct" in parts):
            parts = None
            particle_size_status = "malformed"
            out["errors"].append("particle_size is missing one or more required keys (sand_pct, silt_pct, clay_pct)")
            out["notes"].append("particle_size supplied without all required fractions; not treated as evidence")
        else:
            particle_size_status = "present"

    # --- declared label (kept verbatim, conservative alias normalization) ---
    if isinstance(soil_type, str) and soil_type.strip():
        alias = normalize_soil_type_alias(soil_type)
        out["soil_type"] = alias["original"]
        out["soil_type_alias"] = alias["normalized"]
        out["declared_label"] = {
            "original": alias["original"],
            "normalized": alias["normalized"] if alias["recognized"] else None,
            "recognized": alias["recognized"],
            "origin": "caller_declared_label",
        }
        out["status"] = "recognized" if alias["recognized"] else "unrecognized"
        if not alias["recognized"]:
            out["notes"].append(alias["reason"])
        else:
            out["notes"].append(f"soil_type label {alias['original']!r} normalized to {alias['normalized']!r} (context, not a measured classification)")

    # --- particle-size analysis (optional; honest provenance) ---
    out["particle_size_status"] = particle_size_status
    if parts is not None and particle_size_status == "present":
        s, si, c = parts.get("sand_pct"), parts.get("silt_pct"), parts.get("clay_pct")
        verified_lab_claimed = str(parts.get("provenance", "") or "").strip().lower() in ("verified_lab", "verified_lab_report", "lab_verified")
        cls = classify_texture_from_particles(s, si, c)
        if cls.get("recognized"):
            out["particle_size_status"] = "valid"
            out["classification"] = {
                "value": cls["class"],
                "basis": "calculated_from_user_supplied_particle_size",
                "provenance": "caller_declared_verified_lab" if verified_lab_claimed else "user_supplied_not_verified",
                "sand_pct": cls.get("sand_pct"),
                "silt_pct": cls.get("silt_pct"),
                "clay_pct": cls.get("clay_pct"),
                "total_pct": cls.get("total_pct"),
                "recognized": True,
                "reason": cls.get("reason"),
            }
            out["status"] = "classified"
            out["recognized_class"] = cls.get("class")
            if out["soil_type_alias"] and out["soil_type_alias"] != cls.get("class"):
                out["notes"].append(
                    f"measured particle-size classification {cls.get('class')!r} differs from free-text soil_type label "
                    f"{out['soil_type_alias']!r}; the particle-size classification is authoritative for the advisory "
                    "(both values are preserved)"
                )
            out["notes"].append("particle-size analysis classified via USDA/NRCS boundary rules (Soil Survey Manual / NRCS Handbook No. 18, 2017, ch. 3)")
            if verified_lab_claimed:
                out["notes"].append("caller-declared verified-lab provenance; NOT system-verified — classification is still user-supplied")
        else:
            # Present but invalid percentages — reported honestly as invalid.
            out["particle_size_status"] = "invalid"
            out["classification"] = None
            out["errors"].append(cls.get("reason", "particle-size classification failed"))
            out["notes"].append("particle_size supplied but invalid; not treated as a valid classification")
    elif particle_size_status == "malformed":
        out["classification"] = None
        out["notes"].append("particle_size is malformed; not treated as a valid classification")

    # --- user-declared texture fallback (no valid classification) ---
    if not out["classification"] and out["soil_type_alias"]:
        # No valid particle-size evidence; fall back to the declared label for the advisory.
        out["recognized_class"] = out["soil_type_alias"]
        out["notes"].append("no valid particle-size classification; texture advisory uses caller-declared soil_type label only")

    # --- growing medium vs natural mineral soil texture ---
    if isinstance(medium, str) and medium.strip():
        med = medium.strip().lower().replace("-", "_").replace(" ", "_")
        med_compact = med.replace("_", "")
        substrate_compact = {p.replace("_", "") for p in SUBSTRATE_MEDIA}
        natural_compact = {p.replace("_", "") for p in NATURAL_MEDIA}
        if (med in SUBSTRATE_MEDIA) or (med_compact in substrate_compact):
            out["medium_context"] = {
                "medium": medium,
                "kind": "substrate_not_natural_mineral_soil",
                "note": "Growing medium is a substrate/soilless medium; USDA/NRCS natural mineral texture does NOT apply. Texture advisory is not applicable.",
            }
            out["separation"] = "not_applicable"
            if out["recognized_class"]:
                out["notes"].append("USDA texture class was preserved as context but is not applicable to substrate medium; never treated as natural mineral soil.")
        elif (med in NATURAL_MEDIA) or (med_compact in natural_compact):
            out["medium_context"] = {
                "medium": medium,
                "kind": "natural_mineral_soil",
                "note": "Growing medium is a natural mineral soil; texture advisory is applicable.",
            }
            out["separation"] = "applicable"
        else:
            out["medium_context"] = {
                "medium": medium,
                "kind": "unknown_medium",
                "note": "Growing medium is not a recognized natural mineral-soil vocabulary value; texture context is preserved but no natural-mineral-soil advisory is fabricated.",
            }
            out["separation"] = "unknown"
            out["notes"].append(f"growing_medium {medium!r} is not a recognized natural mineral-soil value; treated as unknown context, not fabricated as natural mineral soil.")
    else:
        # Medium absent: honestly unspecified — never a verified mineral-soil claim.
        out["medium_context"] = {
            "medium": None,
            "kind": "unspecified",
            "note": "Growing medium not supplied; texture context is reported without a natural-mineral-soil claim.",
        }
        out["separation"] = "unspecified"
        out["notes"].append("growing_medium absent; not treated as verified mineral soil")

    # --- advisory (qualitative only; never a score). Only applicable to
    # declared natural-mineral-soil contexts — never for substrates, unknown,
    # or unspecified media.
    if out["recognized_class"] and out["separation"] == "applicable":
        fd = FAMILY_DESCRIPTORS.get(out["recognized_class"])
        if fd:
            out["advisory"] = {
                "class": out["recognized_class"],
                "family": fd["family"],
                "water_retention": fd["water_retention"],
                "drainage": fd["drainage"],
                "aeration": fd["aeration"],
                "workability": fd["workability"],
                "basis": "qualitative FAO/NRCS qualitative family descriptors; not a calibrated threshold, moisture percentage, structure/organic-matter/compaction estimate, or measurement-condition claim",
                "no_fabricated_thresholds": True,
                "not_organic_matter_or_structure_claim": True,
            }

    if not out["soil_type"] and not out["classification"]:
        # No texture evidence at all — but do not report this as "absent" when
        # particle_size was supplied in a malformed/invalid way.
        if out["particle_size_status"] in ("malformed", "invalid"):
            out["status"] = "malformed" if out["particle_size_status"] == "malformed" else "unrecognized"
            out["notes"].append(f"particle_size was supplied but is {out['particle_size_status']}; no texture evidence available")
        else:
            out["status"] = "absent"
            out["notes"].append("no texture/particle-size evidence supplied; optional field absent")

    return out
