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


def classify_texture_from_particles(sand_pct: Any, silt_pct: Any, clay_pct: Any) -> dict:
    """Classify using the published USDA/NRCS soil triangle rules.

    Returns recognized=True only when the particle percentages are finite
    non-negative, sum to 100+/-tolerance, and classify unambiguously.
    """
    def _num(v):
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            return None
        out = float(v)
        return out if math.isfinite(out) and out >= 0 else None

    s = _num(sand_pct)
    si = _num(silt_pct)
    c = _num(clay_pct)
    if s is None or si is None or c is None:
        return {"recognized": False, "class": None,
                "reason": "particle-size percentages must be finite non-negative numbers"}
    total = s + si + c
    if abs(total - 100.0) > 3.0:
        return {"recognized": False, "class": None,
                "reason": f"particle-size fractions must total ~100% (got {total:.1f}%)"}

    if s >= 85 and si + 1.5 * c < 15:
        texture = "sand"
    elif s > 70 and s <= 90 and si + 1.5 * c >= 15 and si + 2 * c < 30:
        texture = "loamy_sand"
    elif s > 52 and s <= 85 and si + 2 * c >= 30:
        texture = "sandy_loam"
    elif s <= 20 and si >= 80 and c < 12:
        texture = "silt"
    elif s <= 50 and si >= 50 and c < 27:
        texture = "silt_loam"
    elif 7 <= c < 27 and 28 <= si < 50 and 23 <= s <= 52:
        texture = "loam"
    elif s > 45 and si < 28 and 20 <= c < 35:
        texture = "sandy_clay_loam"
    elif s <= 20 and si > 40 and 27 <= c < 40:
        texture = "silty_clay_loam"
    elif 20 < s <= 45 and 27 <= c < 40 and si < 53:
        texture = "clay_loam"
    elif s > 45 and si < 20 and 35 <= c < 55:
        texture = "sandy_clay"
    elif s <= 20 and si >= 40 and 40 <= c <= 60:
        texture = "silty_clay"
    elif c >= 40:
        texture = "clay"
    else:
        return {"recognized": False, "class": None,
                "reason": f"particle percentages (sand={s:.1f}, silt={si:.1f}, clay={c:.1f}) do not match a documented USDA class boundary"}

    return {"recognized": True, "class": texture, "reason": "classified via documented USDA/NRCS boundary rules",
            "sand_pct": s, "silt_pct": si, "clay_pct": c}


def analyze_texture(payload: dict | None) -> dict:
    """Analyze the texture/medium context honestly.

    - soil_type text input: normalized/preserved, no inference
    - particle-size analysis (sand_pct/silt_pct/clay_pct): USDA classification
    - growing_medium: natural vs substrate separation
    """
    out = {
        "status": "not_applicable",
        "soil_type": None,
        "soil_type_alias": None,
        "recognized_class": None,
        "classification": None,
        "advisory": None,
        "medium_context": None,
        "separation": None,
        "errors": [],
        "notes": [],
    }
    if not isinstance(payload, dict):
        return out

    soil_type = payload.get("soil_type")
    medium = payload.get("growing_medium")
    parts = payload.get("particle_size") or {}
    if not isinstance(parts, dict):
        parts = {}

    # --- soil_type (kept verbatim; conservative alias normalization) ---
    if isinstance(soil_type, str) and soil_type.strip():
        alias = normalize_soil_type_alias(soil_type)
        out["soil_type"] = alias["original"]
        out["soil_type_alias"] = alias["normalized"]
        out["status"] = "recognized" if alias["recognized"] else "unrecognized"
        # The alias is descriptive context; a measured particle-size classification
        # (when supplied) is authoritative for the advisory, which is reported
        # via `classification`/`recognized_class`.
        if not alias["recognized"]:
            out["notes"].append(alias["reason"])
        if alias["recognized"]:
            # Preserve a gentle note so a later particle-size classification
            # overriding the alias is transparent.
            out["notes"].append(f"soil_type label {alias['original']!r} normalized to {alias['normalized']!r} (context, not a measured classification)")

    # --- particle-size analysis (optional) ---
    s, si, c = parts.get("sand_pct"), parts.get("silt_pct"), parts.get("clay_pct")
    if s is not None or si is not None or c is not None:
        cls = classify_texture_from_particles(s, si, c)
        if cls.get("recognized"):
            out["classification"] = cls
            out["status"] = "classified"
            out["recognized_class"] = cls.get("class")
            if out["soil_type_alias"] and out["soil_type_alias"] != cls.get("class"):
                out["notes"].append(f"measured particle-size classification {cls.get('class')!r} differs from free-text soil_type label {out['soil_type_alias']!r}; measurement is authoritative")
            out["notes"].append("particle-size analysis classified via USDA/NRCS boundary rules")
        else:
            out["errors"].append(cls.get("reason", "particle-size classification failed"))
    if not out["classification"] and out["soil_type_alias"]:
        # No particle-size evidence; fall back to the soil_type alias for the advisory.
        out["recognized_class"] = out["soil_type_alias"]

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
    elif out["recognized_class"]:
        out["medium_context"] = {
            "medium": medium,
            "kind": "natural_mineral_soil_assumed_context",
            "note": "soil_type provided with no growing_medium; no substrate classification assumed. Texture advisory is reported as natural-mineral-soil context.",
        }
        out["separation"] = "applicable"

    # --- advisory (qualitative only; never a score). Only applicable to
    # recognized natural-mineral-soil context — never for substrates or unknown.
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
                "basis": "qualitative FAO/NRCS qualitative family descriptors; not a calibrated threshold or moisture percentage",
                "no_fabricated_thresholds": True,
            }

    if not out["soil_type"] and not out["classification"]:
        out["status"] = "absent"
        out["notes"].append("no texture/particle-size evidence supplied; optional field absent")

    return out
