# M3-C — Optional NPK, Nutrient Provenance and Bounded Nutrition Assessment Contract

**Base:** `arena/m3-b-ai-integration` @ `ce12feb1718cd3b3f0ff87d8527be7682545a18c`
**Branch:** `arena/m3-c-soil-nutrition`
**Status:** M3-C implementation (corrected after independent review); no accepted M3-B evidence modified.

This document defines the structured nutrient provenance contract, eligibility
classification, honest reporting and bounded nutrition assessment introduced by
M3-C. It does NOT modify the active Rule 1/Rule 2 registered artifacts.

---

## 1. Software contract version

| Contract | Version | Status |
| --- | --- | --- |
| `rules/nutrition_assessment.py` (structured provenance + eligibility + bounded assessment) | **v2 — corrected after independent review** | NEW; no prior accepted version existed |
| `rules/soil_texture.py` (USDA classification + medium separation) | **v2 — corrected after independent review** | NEW; no prior accepted version existed |
| Rule 1 `team_v1_2_4` | (unchanged) | Frozen; hash-validated artifact |
| Rule 2 `rule2_comprehensive_v3` | (unchanged) | Frozen; hash-validated artifact |

The original M3-C draft (pre-review) had no released version and is superseded
by the corrected v2 contracts. Corrections applied: USDA boundary rules,
nutrient-specific method recognition, unit conversion before range check,
supporting-evidence requirement, laboratory-vs-live freshness split, structured
vs bare conflict detection, and the evidence-backed bounded criterion mechanism.

---

## 2. Structured nutrient provenance (input contract)

Optional structured entries are passed via `soil.nutrients` on the pre-planting
and monitoring payloads. Bare readings remain fully supported (additive; never
replacing). Each entry is an object with optional keys:

| Key | Type | Required | Notes |
| --- | --- | --- | --- |
| `value` | number (>= 0) | **required** | Must be finite, non-negative, inside Rule 1 sensor ranges (0..2999 mg/kg). |
| `unit` | string | **required for valid_eligible** | `"mg/kg"`, `"ppm"` or `"g/kg"` (converted to mg/kg basis for range checks and comparisons). Other units are unsupported. |
| `method` | string | **required** | Nutrient-specific method identifier. See §3. |
| `verification_status` | string | **required** | `verified`, `lab_verified`, `calibrated` (eligible); `pending`/`unverified`/`unknown`/`not_provided`/`uncalibrated`/`incomplete`/`declared` (ineligible). |
| `timestamp` | string (ISO-8601, tz-aware) | **required for valid_eligible** | Not-future, valid tz-aware ISO-8601. No implicit freshness window for laboratory samples (see §5); live sensors are freshness-gated. |
| `sample_reference` | string | **supporting evidence — required for valid_eligible** | Caller-declared lab reference; never fabricated. |
| `sample_depth` | string | optional | Documented sample-depth context where supplied. |
| `lab_extraction_method` | string | **supporting evidence** (one of `sample_reference` / `source` / `lab_extraction_method`) | Fine-grained lab extraction method where the lab reports it. |
| `medium_context` | string | optional | Context such as the medium used at sampling. |
| `source` | string | **supporting evidence** (see above) | Caller-declared provenance reference. |

All structured entries preserve the original caller values. No numeric value is
inferred from EC/pH/moisture. A caller-declared verification status is never
treated as independent verification — at least one supporting evidence reference
must be present for `valid_eligible`.

## 3. Eligibility classification (explicit, never inferred)

Each structured nutrient entry is classified into exactly one of:

| Eligibility | Meaning |
| --- | --- |
| `missing` | No structured entry AND no bare reading. |
| `invalid` | Value is non-finite, negative, boolean, out-of-range or timestamp unparsable/future. |
| `stale` | Structured timestamp is older than the explicit `max_age_seconds` (live-sensor default 1800 s; lab samples have NO default window). |
| `ec_derived_placeholder` | Declared by `npk_mode = ec_derived_placeholder` (or bare default when `raw_registers` present). NEVER promoted, regardless of declared independence or method. |
| `device_reported_unverified` | Declared `npk_mode = device_reported_unverified` (or bare readings with no structured block). NEVER promoted. |
| `unsupported_unit_method` | Method is not a documented, nutrient-specific lab/sensor semantic class, or unit is unsupported. |
| `declared_independent_with_incomplete_verification` | Independent/lab declaration (`independent_sensor`, `lab_tested`) with incomplete/missing verification status, missing unit, missing timestamp, missing method, missing supporting evidence, or total-vs-plant-available semantic mismatch. |
| `valid_eligible` | Independent/lab plant-available value with verified status, valid timestamp, supporting evidence reference, within range, supported unit/method, and (for live sensors) within the freshness window. |

Eligibility is never promoted merely because a caller declares independence.
Independent/lab declarations only reach `valid_eligible` when verification
status, supporting evidence, method semantics and unit basis all pass.

## 4. Bare readings (compatibility path)

When only bare numeric readings (e.g., ZTS-3002 registers) are supplied, they are
reported as `device_reported_unverified` or `ec_derived_placeholder` (per Rule 1
`npk_mode`), reported honestly as unverified. They are NEVER silently treated as
independent measurements.

When BOTH a structured entry and a bare Rule 1 reading exist for the same
nutrient, the structured entry is the primary record, but bare vs structured
values are compared on the common mg/kg basis. Material differences (> 1%
relative or > 1.0 mg/kg absolute) are reported as a conflict and the
structured value is NOT promoted to `valid_eligible`. Both values are preserved.

## 5. Method recognition — nutrient-specific (defect C)

A method is recognized ONLY for the nutrient(s) for which it is a documented
extraction/identity method:

| Method | Nutrient | Semantics |
| --- | --- | --- |
| `kjeldahl`, `total_nitrogen_kjeldahl` | nitrogen | total |
| `anion_exchange_resin`, `nitrate_extraction`, `nitrate_anion_exchange` | nitrogen | plant_available |
| `mehlich3`, `mehlich-3` | phosphorus, potassium | plant_available |
| `olsen_p`, `olsen` | phosphorus | plant_available |
| `ammonium_acetate`, `soln_extract_ammonium_acetate` | phosphorus, potassium | plant_available |

Any method/nutrient pairing outside this table is `unsupported_unit_method`.

## 6. Unit handling and range check (defect D)

- Supported units: `"mg/kg"`, `"ppm"`, `"g/kg"`.
- Values are converted to mg/kg basis BEFORE the Rule 1 sensor-range check.
- `5 g/kg` is NOT `5 mg/kg`; it is 5000 mg/kg and OUT OF RANGE.
- ppm is documented as 1.0 mg/kg-equivalent (documented approximation).

## 7. Freshness policy (defect E)

- `independent_sensor` (live sensor): default freshness window 1800 s.
- `lab_tested` (laboratory sample): NO implicit freshness window. The timestamp
  is validated (valid, timezone-aware, not future) and freshness_seconds is
  reported, but stale-age rejection applies only when the caller explicitly
  supplies `max_age_seconds`.

## 8. What a bounded nutrition assessment reports

- `status` — `not_applicable` (no evidence) / `assessment_unavailable_ineligible`
  (evidence supplied, none eligible) / `assessment_available_bounded` (eligible
  evidence; research gap explicit) / `no_compatible_criterion` (criteria
  provided, none compatible) / `bounded_interpretation_available` (compatible
  criterion found).
- `supplied`, `eligible`, `ineligible`, `missing`, `bare_unverified` — per-nutrient
  structured records with eligibility, semantics, reasons and supporting evidence.
- `criteria` — production collection (EMPTY), in-call criterion evaluations and
  compatibility outcomes (test-only criteria are labelled test-only).
- `bounded_interpretation` — text limited to eligibility and provenance; never
  a deficiency diagnosis, never target rates, never fertilizer doses.
- `research_gap` — explicit `research_gap: True` with reason, what is reportable, and what is not reportable.
- `limitations` — documented honesty statements.

## 9. What the nutrition assessment NEVER produces

- Fertilizer doses, rates, treatment schedules, or planting-safe nutrient targets.
- Nutrient deficiency or excess diagnosis.
- Crop-specific nutrient recommendations.
- Weighting into Rule 2 scores or affecting Rule 2 eligibility/ranking.
- Mislabeling EC-derived or device-reported values as independent.
- Fabricating values for missing nutrients.

## 10. Scientific semantics boundary (never interchangeable)

- `total` (e.g. total-N via kjeldahl) vs `plant_available` (e.g. Mehlich-3 P/K,
  `olsen_p`, `ammonium_acetate`, nitrate extraction) vs `device_reported` vs
  `ec_derived_placeholder` are NOT interchangeable.
- Plant-available lab values may be compared against plant-available criteria only. Total-nutrient values are reported but never used for plant-available interpretation.
- Device-reported register values and EC-derived placeholders are never promoted.

## 9.5 The bounded criterion mechanism (synthetic, test-only)

`rules/nutrition_assessment.py::evaluate_criteria` / `assess_nutrition(..., criteria=[...])`
support an explicit, evidence-backed criterion mechanism. A criterion is a dict:

```python
{
    "name": "example_criterion",
    "crops": ["cucumber"],
    "stage": "vegetative",
    "medium": "mineral_soil",
    "nutrient": "nitrogen",
    "method": "nitrate_extraction",
    "unit": "mg/kg",
    "source_reference": "caller-declared (NOT system-verified)",
    "test_only": True,
    "operational_unit": "plant_available_mg_per_kg",
    "bounded_interpretation": "text, never a diagnosis",
    "min": 0, "max": 100,
}
```

Compatibility requirements that defeat compatibility: different crop, stage,
medium, nutrient, method, or unit (with the documented ppm/mg/kg equivalence),
different bounded interpretation, or caller-declared vs system-reported provenance.
A criterion is compatible only with caller-verified eligible evidence.

**The production default criterion collection is EMPTY.** Synthetic criteria are
exclusively test-only and labelled `test_only: True`; they NEVER prove a production
criterion and NEVER justify a production recommendation. Tests assert the
mechanism (bounded interpretation, different values → different interpretation,
incompatibility by different basis, absent-criterion → research gap,
never-production_approved) but do NOT claim scientific certification.

## 11. The research gap, stated honestly

No crop-specific or Egypt-specific plant-available NPK criterion is published in
this repository (no per-crop nutrient thresholds, no Egyptian calibration). The
M3-C nutrition assessment therefore reports eligibility and provenance as bounded
evidence, with an explicit `research_gap: True` outcome. No numeric threshold is
fabricated in its place. Synthetic test-only criteria prove the bounded-criterion
mechanism only; production default collection is EMPTY.

## 12. What Rule 2 still does (unchanged)

Rule 2 evaluates crops across pH, EC, soil moisture, soil temperature, weather,
and environmental requirements. NPK, texture and nutrition assessment NEVER
insert into or alter the weighted score, ranking, eligibility, classification,
recommendations, coverage or exclusion logic. Optional fields absent →
baseline behavior preserved exactly.

## 13. Hardware boundary (ZTS-3002)

- `ZTS-3002` 7-in-1 RS485 soil sensor (see MN3-B `OWNER_HARDWARE_INVENTORY_V1.json`).
- No Modbus communication implemented in M3-C.
- Device capabilities remain unverified; no unsupported assumption (e.g., volumetric moisture = VWC, probe EC = ECe) is made. Raw registers are preserved for auditability.
- NPK independence does not exist in the device spec; no fabricated independence is claimed.
