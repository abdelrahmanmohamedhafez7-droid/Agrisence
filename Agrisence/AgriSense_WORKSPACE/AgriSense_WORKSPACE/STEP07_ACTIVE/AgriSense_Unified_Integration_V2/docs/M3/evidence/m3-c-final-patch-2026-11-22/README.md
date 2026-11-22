# M3-C Minimal Final Patch evidence

**Tested source commit:** `cafae74f9047a9d747c9b09f283f83a26f37e8bb` (this working tree)
**Date:** 2026-11-22 (actual verification date; not backdated)
**Predecessor evidence pack:** `docs/M3/evidence/m3-c-closure-2026-11-20/` (preserved unchanged; its contents describe pre-patch behavior and are not silently rewritten)
**Branch:** `arena/m3-c-soil-nutrition` (Draft PR #4, base `arena/m3-b-ai-integration`)
**State:** independent-review checkpoint — pre-merge, no physical actuation, no new production thresholds, `TRUSTED_PRODUCTION_CRITERIA` remains EMPTY

## Scope — only the three findings

1. **P0 — Non-finite values after normalization** (`rules/nutrition_assessment.py`)
2. **P1 — Explicit ppm measurement basis**
3. **P1 — Missing criterion-band status**

## Source SHA and verification results

| Check | Command | Result |
|---|---|---|
| Focused M3-C regression | `pytest tests/test_m3_c_nutrition_texture.py tests/test_m3_c_workflow.py tests/test_m3_c_reference_and_criteria.py tests/test_m3_c_api_integration.py -q` | **157 passed** |
| Inherited M3-B focused (six files) | `pytest tests/test_m3_b_feature_unit_validation.py tests/test_m3_b_hardware_limited_inputs.py tests/test_m3_b_multipart_rule5.py tests/test_m3_b_real_models.py tests/test_m3_b_rule3_end_to_end.py tests/test_m3_b_startup.py -q` | **74 passed** (34.86s) |
| Full regression | `pytest tests tests_disease -q` | **965 passed / 1 skipped / 1 warning in 46.45s** |

## P0 defect reproduction (pre-fix, observed before the patch)

Direct function path:

```
validate_nutrient("nitrogen", {"value": 1e308, "unit": "g/kg", "method": "nitrate_extraction",
                                "reported_as": "nitrate_n", "verification_status": "verified",
                                "timestamp": NOW, "sample_reference": "LAB-001"},
                  npk_mode="lab_tested", now=NOW)
  → eligibility: valid_eligible
  → value: inf
  → provenance.value: inf
```

Public workflow API (`POST /api/v1/workflow/evaluate`): HTTP 500 Internal Server Error —
`ValueError: Out of range float values are not JSON compliant` raised during response
serialization, before any response body was emitted.

Post-fix behavior (unit + API):

- `validate_nutrient` → `eligibility: invalid`, `value: None`, original preserved
  (`original_value: 1e308`, `original_unit: g/kg`); provenance carries no non-finite number.
- HTTP `POST /api/v1/workflow/evaluate` → 200 OK; body contains no `Infinity`/`NaN`;
  entry is reported honestly as ineligible (`eligibility: invalid`); Rule 2 crop ranking
  is unaffected; ordinary valid structured journeys are unchanged.
- Equivalent normalization operation (`_normalize_bare`): `1e308 g/kg` → `value_mg_kg: None`
  (no non-finite); finite values unchanged.

## P1 defect reproduction (pre-fix, observed before the patch)

Direct function path:

```
validate_nutrient("nitrogen", {"value": 120.0, "unit": "ppm", ...}, npk_mode="lab_tested")
  → eligibility: valid_eligible  (no basis was ever checked)
```

Criterion conversion path (`07_criterion_conversions.txt` in the prior pack):

- Absent `declared_band` was recorded as a compatible criterion (`no band` statement
  with a compatible outcome); the assessment could therefore report
  `bounded_interpretation_available` even though no numeric interpretation occurred.

Post-fix behavior:

- ppm without declared `measurement_basis` (or with `solution` / any unspecified basis)
  for independent/lab (`lab_tested`, `independent_sensor`) → never `valid_eligible`
  (`declared_independent_with_incomplete_verification`); original unit and basis preserved.
- ppm with `measurement_basis: mass_mass` → `valid_eligible`, canonical unit `mg/kg`,
  provenance records `measurement_basis: mass_mass` (original `ppm` preserved).
- Equivalent check applied to synthetic ppm criteria (`evaluate_criterion`): ppm unit with
  no explicit basis → incompatible with reason; with explicit `mass_mass` → compatible.
- Criterion band status: absent band → `band_status: no_band`,
  `evaluation_status: not_completed` (applicability ≠ evaluation); malformed / non-finite
  band → `malformed_band`, `not_completed`; only `evaluated` from
  `criterion_interpretation` counts as completed (`completed_count`,
  `test_only_compatible_count` now require evaluation success); the bounded-interpretation
  statement and `bounded_interpretation_available` status are not asserted for completed
  misclassification.

## Preservation / boundary

- Frozen Rule 1 / Rule 2 artifacts, registry entries, hashes and historical evidence: unchanged.
- Suitability scores, rankings and all scientific model artifacts: unchanged.
- USDA texture classifier implementation and its 5,151 compositions: unchanged.
- Owner hardware inventory, M3-A/M3-B/M3-C historical evidence: unchanged.
- Existing tests: no acceptance test removed; new regression tests added in
  `tests/test_m3_c_reference_and_criteria.py` (16 new) and
  `tests/test_m3_c_api_integration.py` (4 new, including P0 and ppm-basis HTTP regressions).
- `TRUSTED_PRODUCTION_CRITERIA` remains EMPTY; no production thresholds introduced;
  no M3-D; no merge; no retarget; no physical actuation.
