# M3-C — Optional Soil Type/Texture and Growing Medium Separation

**Base:** `arena/m3-b-ai-integration` @ `ce12feb1718cd3b3f0ff87d8527be7682545a18c`
**Branch:** `arena/m3-c-soil-nutrition`
**Status:** M3-C implementation (corrected after independent review); no accepted M3-B evidence modified.

**Software contract version:** `rules/soil_texture.py` — **v3 (corrected after closure review)**.
The original M3-C draft had no released version. v3 supersedes v2: it tightens the
particle-size policy (per-value bounds, narrow total-tolerance policy, absent
vs malformed vs invalid vs valid separation) and preserves all prior v2 behavior.

---

## 1. Definitions (strict separation)

| Term | Meaning |
| --- | --- |
| **Soil type / texture** | USDA/NRCS natural mineral soil texture class — a classification of the fine-earth particle-size distribution (sand / silt / clay %). |
| **Soil classification** | The USDA/NRCS texture-class assignment produced from particle-size fractions. |
| **Growing medium** | The medium the crop actually grows in (mineral_soil, coco, peat, perlite, rockwool, peat_perlite, …). |
| **Substrate** | Non-natural (soilless) medium such as coco, peat, perlite, rockwool and their documented mixtures. |
| **Unknown** | Anything that is not a recognized texture class or growing medium vocabulary. Never fabricated. |

These are never conflated. `soil_type` (free text) is descriptive context;
particle-size analysis (`particle_size`) is a classification.

## 2. Particle-size classification (optional, evidence-backed)

When the payload carries `particle_size: { sand_pct, silt_pct, clay_pct }`,
the analysis classifies using the published USDA/NRCS soil-triangle boundary
rules (Soil Survey Manual, NRCS Handbook No. 18, 2017, ch. 3, pp. 122–125).

**Documented validation policy (v3):**
- Each of `sand_pct`, `silt_pct`, `clay_pct` must be finite and in [0, 100].
  A value outside that interval is rejected — never normalized, never rescaled.
- The total must be within **±0.5 percentage points of 100.0%** (inclusive).
  This is a narrow, documented computational tolerance, NOT the arbitrary ±3 pp
  window used by the earlier draft. Totals outside ±0.5 pp are rejected.
- Original values are always preserved verbatim in the classification record;
  no value is dropped, clamped or normalized to force a classification.
- Exactly one USDA predicate must match a valid composition; conflicting or
  unmatched compositions are not recognized.
- `particle_size_status` distinguishes: `absent` (no particle_size payload),
  `malformed` (present but not an object, missing keys, non-numeric values,
  non-finite values), `invalid` (recognized shape but values out of bounds or
  total out of tolerance), and `valid` (fully accepted). A malformed payload is
  NEVER reported as absent.

The twelve USDA classes are evaluated as exclusive boundary conditions:

| Class | SSM boundary condition |
| --- | --- |
| Sand | sand > 85; silt + 1.5×clay < 15 |
| Loamy sand | 70 ≤ sand ≤ 90; silt + 1.5×clay ≥ 15; silt + 2×clay < 30 |
| Sandy loam | (7 ≤ clay < 20; sand > 52; silt + 2×clay ≥ 30) OR (clay < 7; silt < 50; silt + 2×clay ≥ 30) |
| Loam | 7 ≤ clay < 27; 28 ≤ silt < 50; sand ≤ 52 |
| Silt loam | (silt ≥ 50; 12 ≤ clay < 27) OR (50 ≤ silt < 80; clay < 12) |
| Silt | silt ≥ 80; clay < 12 |
| Sandy clay loam | 20 ≤ clay < 35; silt < 28; sand > 45 |
| Clay loam | 27 ≤ clay < 40; 20 < sand ≤ 45 |
| Silty clay loam | 27 ≤ clay < 40; sand ≤ 20 |
| Sandy clay | clay ≥ 35; sand > 45 |
| Silty clay | clay ≥ 40; silt ≥ 40 |
| Clay | clay ≥ 40; sand ≤ 45; silt < 40 |

Provenance discipline (defect / review section 3–4):
- The classified class is CALCULATED from caller-supplied percentages. It is
  reported as `basis: calculated_from_user_supplied_particle_size` and
  `provenance: user_supplied_not_verified` — arbitrary percentages are NEVER
  called a verified laboratory result.
- A caller may explicitly declare `particle_size.provenance: verified_lab`. This
  is reported as `caller_declared_verified_lab` with an explicit note that it is
  NOT system-verified.
- A measured particle-size classification is authoritative over any free-text
  label; when they differ, BOTH are kept (`declared_label` and `classification`)
  and the difference is noted, never silently reconciled.


## 2.1 Reference fixtures and boundary policy

Reference fixtures are honestly derived from the official SSM ch.3 boundaries,
NOT from implementation output. Each 12-class boundary has a fixture:

| Class | Fixture (sand/silt/clay) |
| --- | --- |
| Sand | (90, 5, 5) |
| Loamy sand | (85, 12, 3) |
| Sandy loam | (65, 25, 10) |
| Loam | (40, 40, 20) |
| Silt loam | (30, 50, 20) |
| Silt | (15, 85, 0) |
| Sandy clay loam | (50, 25, 25) |
| Clay loam | (40, 25, 35) |
| Silty clay loam | (15, 55, 30) |
| Sandy clay | (50, 15, 35) |
| Silty clay | (15, 45, 40) |
| Clay | (30, 30, 40) |

Normalization note: every fixture totals exactly 100.0%. Boundary and transition cases are asserted
explicitly in `tests/test_m3_c_reference_and_criteria.py::TestUSDAReferences`
(including the sand/loamy-sand boundary at sand=85, the loam/sandy-loam boundary at
sand=52, the clay-loam boundary at sand=45, and the silty-clay-loam boundary at
sand=20).

**Exhaustive coverage (v3):** the full space of 5,151 valid integer compositions
(sand+silt+clay == 100, each in [0, 100]) is verified — every composition
yields exactly one matching USDA predicate and agrees with the classifier's
12-class assignment. Per-class counts: clay 1540, clay_loam 325, loam 349,
loamy_sand 155, sand 85, sandy_clay 210, sandy_clay_loam 392, sandy_loam 565,
silt 186, silt_loam 840, silty_clay 231, silty_clay_loam 273 (sum 5151).

## 3. Texture advisory (qualitative only, never a score)

For recognized natural-mineral-soil contexts ONLY, the analysis reports
qualitative descriptors only — `water_retention`, `drainage`, `aeration`,
`workability` (from the published qualitative family groupings, FAO/NRCS). The
advisory is suppressed for substrate media, unrecognized media and unspecified
(absent) media.

The advisory:
- NEVER represents structure, organic-matter content, compaction, or
  measurement-condition behavior (it is never presented as such).
- NEVER means a calibrated moisture percentage or a crop suitability score.
- NEVER enters the Rule 2 weighted score.

| Class | Qualitative family | Water retention | Drainage | Aeration | Workability |
| --- | --- | --- | --- | --- | --- |

| Coarse (sand, loamy sand) | very low / low | very rapid / rapid | very high / high | easy |
| Moderately coarse (sandy loam) | low–moderate | moderate–fast | high | easy |
| Medium (loam, silt loam, silt) | moderate | moderate | moderate | moderate / good |
| Moderately fine (sandy clay loam, clay loam, silty clay loam) | moderate–high / high | moderate–slow / slow | moderate | moderate / moderate–difficult |
| Fine (sandy clay, silty clay, clay) | high / very high | slow / very slow | low | difficult |

No absolute mm, %, or porosity values are invented.

## 3.1 Declared vs calculated vs verified-lab separation

| Field | Provenance | Example |
| --- | --- | --- |
| `declared_label` | caller-declared free-text label (preserved verbatim, conservative alias normalization) | `soil_type: "sandy loam"` |
| `classification` | calculated from user-supplied percentages via USDA boundary rules | `particle_size: {sand_pct: 40, silt_pct: 40, clay_pct: 20}` |
| `advisory` | qualitative descriptor of the recognized class, ONLY when applicable | loam advisory (moderate/moderate/moderate/good) |

When declared vs calculated differ, BOTH are reported in the output; the
calculated classification is authoritative for the advisory, and the disagreement
is noted.

## 3.2 Growing medium: unspecified ≠ verified mineral soil

| `growing_medium` | `separation` | advisory |
| --- | --- | --- |
| recognized substrate (coco, peat, perlite, rockwool, …) | `not_applicable` | suppressed |
| recognized natural mineral soil | `applicable` | emitted |
| unrecognized medium | `unknown` | suppressed |
| absent | `unspecified` | suppressed |

An absent/unspecified medium is NEVER claimed as verified natural mineral soil.


No absolute mm, %, or porosity values are invented. Advisory output never
enters the Rule 2 weighted score, ranking, eligibility, or recommendations.

## 4. Texture vs growing medium (M3-C separation)

For substrate/soilless growing media (coco, peat, perlite, rockwool, peat_perlite,
sand_perlite, soilless mixes and any other unrecognized medium), the USDA/NRCS
natural mineral-soil texture does NOT apply. The analysis:

- Preserves the original `soil_type` user value.
- Reports the medium kind (`substrate_not_natural_mineral_soil` or
  `unknown_medium`) honestly.
- Does NOT fabricate a natural-mineral-soil advisory.
- Does NOT apply natural mineral texture classifications to soilless media.

## 5. Conservative alias normalization (never inferred)

- `Soil_type` free text is normalized via a conservative alias map
  (`Sandy Loam` → `sandy_loam`, `Clay Loam` → `clay_loam`, …).
- The original user value is always preserved.
- Unknown values are preserved as-is with `recognized: False` and no fabricated class.

## 6. Soil texture NEVER inferred from

Moisture, pH, EC, NPK or any other auxiliary readings. `particle_size` must be
supplied explicitly.

## 7. Known limitations

- Soil texture advisory is qualitative; it is not a calibrated moisture
  percentage or a crop suitability score.
- No crop-specific texture preferences or penalties are applied.
- No irrigation-volume or controller thresholds are invented (M3-D concern).
- No particle-size inference from sensor registers.
