# M3-C — Optional NPK, Nutrient Provenance and Bounded Nutrition Assessment Contract

**Base:** `arena/m3-b-ai-integration` @ `ce12feb1718cd3b3f0ff87d8527be7682545a18c`
**Branch:** `arena/m3-c-soil-nutrition`
**Status:** M3-C implementation (new); no accepted M3-B evidence modified.

This document defines the structured nutrient provenance contract, eligibility
classification, honest reporting and bounded nutrition assessment introduced by
M3-C. It does NOT modify the active Rule 1/Rule 2 registered artifacts.

---

## 1. Captured facts (architecture before change)

- Active Rule 1 registry entry: `team_v1_2_4` (`rules/rule1_soil_analysis.py`,
  `team_builtin_v1`, SHA-256 `ca8d32c62640c2718c81535221eafd36b75ec7c797453b3d3293b7f0868ca089`,
  `rules.rule1_soil_analysis:analyze_soil`).
- Active Rule 2 registry entry: `rule2_comprehensive_v3` (`components/team_rule2/rule2_comprehensive_v3/rule2_comprehensive_v3.py`,
  `reviewed_rule_plugin_v1`, SHA-256 `c33ccbbd41c59af42ea9fc04bf1100053ac80be7bc72e4b20a4432d2797bd473`).
  The wrapper delegates to `rules/rule2_comprehensive.py::evaluate_crops` (the
  registered hash validates the wrapper file; the engine is imported at runtime).
- `rules/rule2_crop_suitability.py` is the pinned trusted artifact (SHA-256
  `2b8db1ca580a1d3beb9f44d399aa8100326d9b588eb7db8e27f933b03435aed2`) and is NOT
  the active engine. Do not edit it.
- Rule 1 and Rule 2 are hash-verified at every registry invocation. Editing either
  the wrapper wrapper artifact or the Rule 1 artifact would fail verification and
  is explicitly out of scope. M3-C adds structured nutrient provenance in a NEW
  module (`rules/nutrition_assessment.py`) called from the service layer — the
  registered Rule 1/2 artifacts remain byte-identical.

## 2. Structured nutrient provenance (input contract)

Optional structured entries are passed via `soil.nutrients` on the pre-planting
and monitoring payloads. Bare readings remain fully supported (additive; never
replacing). Each entry is an object with optional keys:

| Key | Type | Required | Notes |
| --- | --- | --- | --- |
| `value` | number (>= 0) | required | Must be finite, non-negative, inside Rule 1 sensor ranges (0..2999 mg/kg). |
| `unit` | string | recommended | `"mg/kg"`, `"ppm"` or `"g/kg"` (converted to mg/kg basis for documentation). Other units are unsupported. |
| `method` | string | NOT required at input | Lab/sensor method identifier (e.g. `mehlich3`, `olsen_p`, `ammonium_acetate`, `anion_exchange_resin`, `kjeldahl`). |
| `verification_status` | string | NOT required at input | `verified`, `lab_verified`, `calibrated` (eligible); `pending`/`unverified`/`unknown`/`not_provided`/`uncalibrated`/`incomplete` (ineligible). |
| `timestamp` | string (ISO-8601, tz-aware) | optional | Freshness gate (default 1800 s; overridable). |
| `sample_reference` | string | optional | Caller-declared lab reference; never fabricated. |
| `sample_depth` | string | optional | Documented sample-depth context where supplied. |
| `lab_extraction_method` | string | optional | Fine-grained lab extraction method where the lab reports it. |
| `medium_context` | string | optional | Context such as the medium used at sampling. |
| `source` | string | optional | Caller-declared provenance reference. |

All structured entries preserve the original caller values. No numeric value is
inferred from EC/pH/moisture.

## 3. Eligibility classification (explicit, never inferred)

Each structured nutrient entry is classified into exactly one of:

| Eligibility | Meaning |
| --- | --- |
| `missing` | No structured entry AND no bare reading. |
| `invalid` | Value is non-finite, negative, boolean, out-of-range or timestamp unparsable/future. |
| `stale` | Structured timestamp is older than `max_age_seconds` (default 1800 s). |
| `ec_derived_placeholder` | Declared by `npk_mode = ec_derived_placeholder` (or bare default when `raw_registers` present). NEVER promoted, regardless of declared independence or method. |
| `device_reported_unverified` | Declared `npk_mode = device_reported_unverified` (or bare readings with no structured block). NEVER promoted to independent. |
| `unsupported_unit_method` | Method is not a documented lab/sensor semantic class (or unit is unsupported). |
| `declared_independent_with_incomplete_verification` | Independent/lab declaration (`independent_sensor`, `lab_tested`) with missing/incomplete verification status or a total-nutrient semantic class that is not plant-available. |
| `valid_eligible` | Independent/lab plant-available value with verified status, fresh within the freshness gate, within sensor range, with supported unit/method. |

Eligibility is never promoted merely because a caller declares independence.
Independent/lab declarations only reach `valid_eligible` when verification
status and method semantics pass.

## 4. Bare readings (compatibility path)

When only bare numeric readings (e.g., ZTS-3002 registers) are supplied, they are
reported as `device_reported_unverified` or `ec_derived_placeholder` (per Rule 1
`npk_mode`), reported honestly as unverified. They are NEVER silently treated as
independent measurements.

## 5. What a bounded nutrition assessment reports

- `status` (`assessment_available_bounded` / `assessment_unavailable_ineligible` / `not_applicable`)
- `supplied` — nutrient identities with any reading (structured or bare)
- `eligible` — structured nutrient entries passing `valid_eligible`
- `ineligible` — structured entries with their eligibility reason
- `missing` — nutrient identities with no evidence
- `bare_unverified` — bare readings preserved for transparency
- `bounded_interpretation` — text limited to eligibility and provenance; never
  a deficiency diagnosis, never a target rate, never a fertilizer dose
- `research_gap` — explicit `research_gap: True` with the reason, what is reportable, and what is not reportable
- `limitations` — documented honesty statements

## 6. What the nutrition assessment NEVER produces

- Fertilizer doses, rates, treatment schedules, or planting-safe nutrient targets.
- Nutrient deficiency or excess diagnosis.
- Crop-specific nutrient recommendations.
- Weighting into Rule 2 scores or affecting Rule 2 eligibility/ranking.
- Mislabeling EC-derived or device-reported values as independent.
- Fabricating values for missing nutrients.

## 7. Scientific semantics boundary (never interchangeable)

- `total` (e.g. total-N via kjeldahl) vs `plant_available` (e.g. Mehlich-3 P/K, `olsen_p`, `ammonium_acetate`, nitrate extraction) vs `device_reported` vs `ec_derived_placeholder` are NOT interchangeable.
- Plant-available lab values may be compared against plant-available criteria only. Total-nutrient values are reported but never used for plant-available interpretation.
- Device-reported register values and EC-derived placeholders are never promoted.

## 8. The research gap, stated honestly

No crop-specific or Egypt-specific plant-available NPK criterion is published in
this repository (no per-crop nutrient thresholds, no Egyptian calibration). The
M3-C nutrition assessment therefore reports eligibility and provenance as bounded
evidence, with an explicit `research_gap: True` outcome. No numeric threshold is
fabricated in its place.

## 9. What Rule 2 still does (unchanged)

Rule 2 evaluates crops across pH, EC, soil moisture, soil temperature, weather,
and environmental requirements. NPK, texture and nutrition assessment NEVER
insert into or alter the weighted score, ranking, eligibility, classification,
recommendations, coverage or exclusion logic. Optional fields absent →
baseline behavior preserved exactly.

## 10. Hardware boundary (ZTS-3002)

- `ZTS-3002` 7-in-1 RS485 soil sensor (see MN3-B `OWNER_HARDWARE_INVENTORY_V1.json`).
- No Modbus communication implemented in M3-C.
- Device capabilities remain unverified; no unsupported assumption (e.g., volumetric moisture = VWC, probe EC = ECe) is made. Raw registers are preserved for auditability.
- NPK independence does not exist in the device spec; no fabricated independence is claimed.
