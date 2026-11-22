# M3-C — Optional Soil Type/Texture and Growing Medium Separation

**Base:** `arena/m3-b-ai-integration` @ `ce12feb1718cd3b3f0ff87d8527be7682545a18c`
**Branch:** `arena/m3-c-soil-nutrition`
**Status:** M3-C implementation; no accepted M3-B evidence modified.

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
rules (Soil Survey Manual, NRCS Handbook No. 18, 2017). Percentages must be
finite non-negative numbers and total approximately 100% (tolerance ±3 pp).

A measured particle-size classification is authoritative over any free-text label.

## 3. Texture advisory (qualitative only, never a score)

For recognized natural-mineral-soil contexts, the analysis reports qualitative
descriptors only — `water_retention`, `drainage`, `aeration`, `workability`
(from the published qualitative family groupings, FAO/NRCS):

| Family | Water retention | Drainage | Aeration | Workability |
| --- | --- | --- | --- | --- |
| Coarse (sand, loamy sand) | very low / low | very rapid / rapid | very high / high | easy |
| Moderately coarse (sandy loam) | low–moderate | moderate–fast | high | easy |
| Medium (loam, silt loam, silt) | moderate | moderate | moderate | moderate / good |
| Moderately fine (sandy clay loam, clay loam, silty clay loam) | moderate–high / high | moderate–slow / slow | moderate | moderate / moderate–difficult |
| Fine (sandy clay, silty clay, clay) | high / very high | slow / very slow | low | difficult |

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
