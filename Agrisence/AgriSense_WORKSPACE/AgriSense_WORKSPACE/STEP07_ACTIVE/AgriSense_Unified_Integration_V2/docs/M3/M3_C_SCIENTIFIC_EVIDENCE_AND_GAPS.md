# M3-C — Scientific Evidence and Documented Gaps

**Base:** `arena/m3-b-ai-integration` @ `ce12feb1718cd3b3f0ff87d8527be7682545a18c`
**Branch:** `arena/m3-c-soil-nutrition`

This document records the authoritative evidence used for the M3-C nutrient
and texture contracts, the limitations of Egypt transferability, and the gaps
that MUST NOT be filled with fabricated thresholds or citations.

---

## 1. Evidence used

### 1.1 Texture classification — USDA/NRCS

| Field | Value |
| --- | --- |
| Source | USDA-NRCS Soil Survey Manual (NRCS Handbook No. 18, 2017) |
| Title | Soil Taxonomy: Soil Texture Triangle (USDA-NRCS) |
| URL | https://www.nrcs.usda.gov/soils/survey/laboratory-services/spade or https://www.nrcs.usda.gov/wps/portal/nrcs/detail/soils/survey/?cid=nrcs142p2_054525 |
| Crop/stage | n/a (classification of mineral fine-earth, applicable to agricultural crops) |
| Medium | Natural mineral soil |
| Method/units | Percentages by weight, fine-earth < 2 mm (sand 0.05–2.0 mm; silt 0.002–0.05 mm; clay < 0.002 mm) |
| Geo-applicability | General USDA-NRCS; applicable to mineral soils in Egyptian agriculture province (applicable, not Egypt-calibrated) |
| Assumptions | Laboratory particle-size analysis (mechanical analysis) of the surface/root-zone fine-earth fraction (<2 mm) |
| Qualitative or quantitative | Classification (quantitatively defined boundaries; 12 classes) |
| Egypt-transfer-justified | General mineral-soil applicability; NOT a crop-specific Egyptian nutrient criterion; Egypt-specific texture advisory thresholds are not published |
| Review status | USDA-NRCS published/verified classification; reviewed 2026-11-21 |

### 1.2 Texture advisory — qualitative descriptors

| Field | Value |
| --- | --- |
| Source | FAO — Physical properties of sandy soils in relation to cropping and soil conservation practices (FAO, 1968); USDA/NRCS qualitative family groupings |
| Title | "Physical properties of sandy soils in relation to cropping and soil conservation practices" (FAO Working Papers) |
| URL | https://www.fao.org/4/x5869e/x5869e04.htm |
| Crop/stage | n/a (qualitative context for mineral soils) |
| Medium | Natural mineral soil |
| Method/units | Qualitative (low/moderate/high) — no absolute values |
| Geo-applicability | General (all climates with erosion concerns; sandy soils); applicable to Egyptian sandy soils in the Nile Delta (general) |
| Assumptions | Organic matter and structure are significant modifiers of the qualitative family descriptors (FAO notes); the qualitative descriptors are not quantitative |
| Qualitative or quantitative | QUALITATIVE |
| Egypt-transfer-justified | General sandy-soil applicability; no Egyptian-specific calibration published |
| Review status | FAO/USDA-NRCS published qualitative descriptions; reviewed 2026-11-21 |

### 1.3 Nutrient eligibility — no published crop-specific thresholds in repository

| Field | Value |
| --- | --- |
| Source | n/a (none published in repository) |
| Crop/stage | n/a |
| Medium | n/a |
| Method/units | n/a |
| Geo-applicability | n/a |
| Egypt-transfer-justified | n/a |
| Review status | No evidence; the absence is the documented outcome |

**Documented research gap:** No crop-specific or Egypt-specific plant-available
NPK criterion or threshold is published in this repository for the supported
crops. Therefore no numeric nutrient threshold is issued. The M3-C
implementation reports eligibility and provenance only, with an explicit
`research_gap: True` outcome.

This is NOT a fabricated criterion. It is an honest, evidence-bound gap.

## 2. What Egypt-specific evidence would be needed

- Egypt-specific plant-available NPK critical values (e.g., for Nile Delta
  soils, by crop and stage) in Egyptian academic/extension publications.
- Egypt-specific calibration/EC/moisture thresholds for the supported crops.
- Egypt-specific texture advisory calibrations (e.g., Egyptian agricultural
  research center publications).

These are not available in this repository. They must not be invented or
transferred from unrelated sources without explicit verification.

## 3. What M3-C explicitly refuses to do

- Invent numeric NPK thresholds for crops/stages.
- Invent texture-specific suitability penalties.
- Convert EC/pH/moisture into NPK estimates.
- Mislabel device-reported registers as independent measurements.
- Claim sensor calibration or Modbus capability for ZTS-3002.
- Claim a production-readiness outcome for this milestone.
