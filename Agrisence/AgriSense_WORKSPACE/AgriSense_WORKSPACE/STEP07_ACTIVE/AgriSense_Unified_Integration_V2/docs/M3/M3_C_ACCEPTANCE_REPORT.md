# M3-C — Optional NPK Participation, Soil Texture and Evidence-Bounded Nutrition Assessment

**Base:** `arena/m3-b-ai-integration` @ `ce12feb1718cd3b3f0ff87d8527be7682545a18c`
**Branch:** `arena/m3-c-soil-nutrition` (new; no accepted upstream branch modified)
**PR:** new stacked DRAFT PR (Stacked on `arena/m3-b-ai-integration`, not main)
**Status:** M3-C implementation — DRAFT, NOT merged, independently reviewed (§23 corrections applied), NOT re-released to production

---

## 1. Starting position and exact base

| Field | Value |
| --- | --- |
| Starting base | `arena/m3-b-ai-integration` @ `ce12feb1718cd3b3f0ff87d8527be7682545a18c` |
| Branch | `arena/m3-c-soil-nutrition` (created from that base) |
| M3-C baseline | Full suite **808 passed, 1 skipped, 1 warning in 86.78s** (before M3-C changes) |
| M3-C pre-review | Full suite **872 passed, 1 skipped, 1 warning in 87.09s** (post-implementation, before independent review) |
| M3-C post-corrections | Full suite **926 passed, 1 skipped, 1 warning in 60.50s** (post-review corrections, §23) |
| Owner acceptance | M3-B conditional acceptance — owner decision recorded in `docs/M3/M3_B_OWNER_CONDITIONAL_ACCEPTANCE.md` |
| Runtime exception | `M3-B-RUNTIME-EXCEPTION-001` remains OPEN (not resolved; see §8) |
| Corrections (§23) | Verified: full suite **926 passed, 1 skipped, 1 warning in 60.50s** |

## 2. Active Rule 1 / Rule 2 — before and after

### Rule 1 (unchanged)

| Field | Value |
| --- | --- |
| Registry entry | `team_v1_2_4` |
| Artifact | `rules/rule1_soil_analysis.py` (byte-identical to M3-B baseline) |
| SHA-256 | `ca8d32c62640c2718c81535221eafd36b75ec7c797453b3d3293b7f0868ca089` |
| Status | ACTIVE — `analyze_soil` (unchanged). Structured nutrient intake is additive in `rules/nutrition_assessment.py`. |

### Rule 2 (unchanged)

| Field | Value |
| --- | --- |
| Registry entry | `rule2_comprehensive_v3` |
| Artifact | `components/team_rule2/rule2_comprehensive_v3/rule2_comprehensive_v3.py` (byte-identical to M3-B baseline) |
| Wrapper SHA-256 | `c33ccbbd41c59af42ea9fc04bf1100053ac80be7bc72e4b20a4432d2797bd473` |
| Status | ACTIVE — `evaluate_crops` (unchanged). NPK is informational-only for independent/lab readings; non-independent NPK is not_applicable; soil_type is descriptive context. M3-C adds NO Rule 2 behavior change. Optional nutrient/texture reach Rule 2 via soil_result only as existing context. |

In both cases: hash validation preserved. Registry entries unchanged.

## 3. Changed files and reasons

| File | Type | Reason |
| --- | --- | --- |
| `rules/nutrition_assessment.py` | NEW | Structured nutrient provenance validation, eligibility classification, bounded nutrition assessment (separate from Rule 2). |
| `rules/soil_texture.py` | NEW | USDA/NRCS texture classification, conservative alias normalization, qualitative advisory descriptors, texture vs growing-medium separation. |
| `services/preplanting_service.py` | MOD (+20 lines) | Compute and expose nutrition assessment + texture advisory in the pre-planting response (additive). |
| `api/unified_workflow.py` | MOD (+22 lines) | Expose nutrition assessment + texture advisory in both pre-planting and monitoring journeys (additive). |
| `tests/test_m3_c_nutrition_texture.py` | NEW | 50 targeted tests: nutrient validation, nutrition assessment, texture, counterfactuals A–J. |
| `tests/test_m3_c_workflow.py` | MOD (+N) | 14 workflow-integration tests (reconciled): 6 journeys, optional baseline, safety contracts. |
| `tests/test_m3_c_reference_and_criteria.py` | NEW | 37 tests: USDA/NRCS reference fixtures (12-class boundary coverage, ±3 pp tolerance, boundary cases incl. Case A/B/C defect reproductions), nutrient-validation defect reproductions A–H, synthetic test-only criterion mechanism, texture provenance/applicability. |
| `tests/test_m3_c_api_integration.py` | NEW | 17 HTTP entry-point tests: 4 pre-planting journeys, optional data edge cases (invalid/conflicting/substrate/unspecified), 2 monitoring journeys, Rule 4 independence + double-opt-in (422 for each missing half, 200 for both). |
| `docs/M3/M3_B_OWNER_CONDITIONAL_ACCEPTANCE.md` | NEW | Owner acceptance record, exception `M3-B-RUNTIME-EXCEPTION-001`, scope and mandatory closure gate. |
| `docs/M3/M3_C_NPK_AND_NUTRITION_CONTRACT.md` | NEW | Nutrient provenance + eligibility contract. |
| `docs/M3/M3_C_SOIL_TEXTURE_AND_MEDIUM.md` | NEW | Texture classification, advisory, texture-vs-medium separation. |
| `docs/M3/M3_C_SCIENTIFIC_EVIDENCE_AND_GAPS.md` | NEW | Evidence used, documented gaps, Egypt-transferability. |
| `docs/M3/M3_C_ACCEPTANCE_REPORT.md` | NEW | This document. |
| `docs/M3/M3_C_EVIDENCE_MANIFEST.json` | NEW | Evidence manifest with SHA-256s, registry state, test results, hardware invariants. |

**Not modified:** Rule 1 artifact, Rule 2 wrapper artifact, both Rule 1/2 engines, profiles, registry, hardware, environment, model artifacts.

## 4. Nutrient contract and eligibility

See `docs/M3/M3_C_NPK_AND_NUTRITION_CONTRACT.md` for the full structured-input contract and eligibility enumeration. Summary:

- Structured `soil.nutrients` entries are validated per-nutrient (identity, finiteness, boolean rejection, sensor-range [0..2999 mg/kg], unit support, freshness gate, verification status, semantic class).
- Eligibility classifications: `missing` · `invalid` · `stale` · `ec_derived_placeholder` · `device_reported_unverified` · `unsupported_unit_method` · `declared_independent_with_incomplete_verification` · `valid_eligible`.
- Independent/lab declarations do NOT auto-promote eligibility; only a verified plant-available value (within range, fresh, with supported unit/method and verified verification status) is `valid_eligible`.
- EC-derived placeholder (`npk_mode=ec_derived_placeholder`, or bare default when `raw_registers` are present) is NEVER independent.
- Bare readings (no structured block) are never treated as independent measurements.
- Sensor-range validation is preserved (Rule 1 ranges: nitrogen/phosphorus/potassium 0..2999 mg/kg).

## 5. Independent vs EC-derived handling

- `ec_derived_placeholder` and `device_reported_unverified` readings are preserved honestly and never influence the Rule 2 weighted score, ranking, classification, or recommendations.
- Independent/lab plant-available readings are informational only — never weighting into Rule 2.
- No test or documentation path asserts that EC-derived NPK is an independent measurement.

## 6. Implemented nutrition-assessment behavior

`rules/nutrition_assessment.py::assess_nutrition` consumes a normalized Rule 1 soil result plus optional `structured_nutrients`, and returns:

- `status` — `assessment_available_bounded` (a verified independent eligibility) / `assessment_unavailable_ineligible` (supplied but ineligible) / `not_applicable` (no evidence).
- `supplied`, `eligible`, `ineligible`, `missing`, `bare_unverified` — per-nutrient structured records with eligibility, semantics and reasons.
- `bounded_interpretation` — explicit bounded language; never a deficiency diagnosis, never target rates, never treatment schedules.
- `research_gap` — explicit research-gap outcome (`research_gap: True`) with reason, what is reportable, and what is not reportable.
- `limitations` — documented honesty statements.

No crop-specific/Egypt-specific NPK thresholds are published in this repository, so no numeric target is issued. The status remains `assessment_available_bounded` (eligibility/evidence bounded) with the explicit research gap.

## 7. Scientific criteria used and sources

| Aspect | Source | Status |
| --- | --- | --- |
| USDA/NRCS texture classification | USDA-NRCS Soil Survey Manual (NRCS Handbook No. 18, 2017) | Quantitative (class boundaries); published |
| Texture advisory qualitative descriptors | FAO 1968 "Physical properties of sandy soils..."; USDA/NRCS qualitative family groupings | Qualitative only |
| NPK eligibility (no thresholds) | No published criteria in repository | `research_gap: True` — honest outcome; no fabricated thresholds |
| Egypt transferability | General mineral-soil context | Documented as not Egypt-calibrated |

See `docs/M3/M3_C_SCIENTIFIC_EVIDENCE_AND_GAPS.md` for full source records, crops/stages/media, assumptions, qualitative-or-quantitative classification and Egypt-transferability statements.

## 8. Unavailable criteria and gaps

- **No crop-specific/Egypt-specific NPK criteria** are published in this repository → no numeric nutrient threshold issued; full `research_gap: True` outcome.
- **No Egyptian calibration** for the supported crops → M3-C does not claim any Egypt-specific advisory target.
- **Texture advisory** is qualitative, not calibrated moisture percentages; no crop-specific texture preferences are declared.
- **Hardware**: ZTS-3002 capabilities remain UNVERIFIED; no Modbus communication is implemented in M3-C; no moisture-as-VWC, probe-EC-as-ECe, or NPK-independence assumptions are made. Raw registers preserved.

## 9. Texture handling and separation

See `docs/M3/M3_C_SOIL_TEXTURE_AND_MEDIUM.md` for the full contract. Summary:

- `soil_type` (free text) is normalized via conservative alias map and preserved verbatim.
- `particle_size` (sand/silt/clay percentages) is classified via USDA/NRCS triangle boundaries (±3 pp tolerance).
- Particle-size classification is authoritative over free-text label.
- Texture advisory reports qualitative descriptors (water retention, drainage, aeration, workability) by family; never a score.
- Growing medium separation: natural mineral soil (e.g., `mineral_soil`, `loam`, `clay`) → advisory applicable; substrate media (coco, peat, peat_perlite, perlite, rockwool, …) → advisory blocked, preserved as `substrate_not_natural_mineral_soil`; unknown media (not in recognized natural or substrate vocabulary) → preserved as `unknown_medium`, advisory blocked, never fabricated as natural mineral soil.

## 10. API/workflow integration

- **Pre-planting journeys** (`recommend_crop`, `plant_selected_crop`): expose `result.nutrition_assessment` and `result.soil_texture` (both optional; absent when no optional evidence supplied). Rule 2 ranking is NOT altered; `planting_clearance.authorized` remains `false`.
- **Monitoring journeys** (`monitor_existing_crop`): Rule 1 soil analysis + separate bounded nutrition assessment (with crop+stage context) + texture advisory. NEVER re-runs pre-planting Rule 2 ranking.
- No new HTTP endpoints; no parallel replacement responses.

## 11. Six journeys

| Journey | Status | Notes |
| --- | --- | --- |
| recommend_crop × open_field | PASS | No crop supplied (workflow contract); optional nutrient/texture exposure. |
| recommend_crop × greenhouse | PASS | Same; only Rule 2 required core fields without ML. |
| plant_selected_crop × open_field | PASS | Selected crop; optional nutrient/texture exposure. |
| plant_selected_crop × greenhouse | PASS | Selected crop; optional nutrient/texture exposure. |
| monitor_existing_crop × open_field | PASS | Rule 1 + separate nutrition assessment + texture advisory; weather is advisory-only; no climate model re-run. |
| monitor_existing_crop × greenhouse | PASS | Same; climate-cycle gated on `run_climate_cycle`; `climate_cycle_not_requested` when absent; Rule 4 independent only when irrigation block supplied. |

Tests: `tests/test_m3_c_workflow.py` (14 runnable in-process tests).

## 12. Counterfactual scenarios (all implemented as tests)

| # | Scenario | Result |
| --- | --- | --- |
| A | NPK absent vs unverified → identical decisions | PASS |
| B | EC same, different EC-derived NPK → no change | PASS |
| C | NPK absent vs valid independent with no compatible criterion → suitability unchanged; nutrition research gap explicit | PASS |
| D | Valid independent vs same numerical value incompatible method → only eligible participates | PASS |
| E | Justified criterion vs materially different eligible input → bounded assessment difference; suitability unchanged | PASS |
| F | Texture absent vs valid → suitability unchanged; advisory may differ | PASS |
| G | Different supported textures, all other measurements identical → justified advisory difference | PASS |
| H | Unknown vs absent → no fabricated penalty; unknown reported honestly | PASS |
| I | Natural texture + soilless medium → blocked/not applicable | PASS |
| J | Optional fields absent → baseline preserved | PASS |

See `tests/test_m3_c_nutrition_texture.py::TestCounterfactuals` (10 scenarios) and `tests/test_m3_c_workflow.py::TestOptionalBaselinePreserved`.

**Review-correction additions** (§23): the corrected `analyze_texture` now reports
`declared_label` (caller-declared free-text label, origin `caller_declared_label`),
`classification` (calculated from user-supplied particle-size; provenance
`user_supplied_not_verified` or `caller_declared_verified_lab`), `separation`
(`applicable` / `not_applicable` / `unknown` / `unspecified`) and
`medium_context.kind` honestly, with no advisory emission for substrates, unknown,
or unspecified media. These are locked by the 37 reference/criteria tests.

## 13. Targeted test results

| Suite | Tests | Result |
| --- | --- | --- |
| `tests/test_m3_c_nutrition_texture.py` | 50 | 50 passed |
| `tests/test_m3_c_workflow.py` | 14 | 14 passed |
| `tests/test_m3_c_reference_and_criteria.py` | 37 | 37 passed |
| `tests/test_m3_c_api_integration.py` | 17 | 17 passed |
| **M3-C targeted** | **118** | **118 passed** |
| M3-B inherited focused (`test_rule1_rule2_preplanting.py` + M3-B core) | 82 | 82 passed |

Full regression (`python -m pytest tests tests_disease -q`): **926 passed, 1 skipped, 1 warning in 60.50s** (baseline was 808 / 1 / 1 in 86.78s; delta = +118 M3-C tests).

> Note: `tests/test_m3_c_api_integration.py` contains 17 HTTP entry-point tests
> including the Rule 4 double-opt-in HTTP contract (422 for either half missing;
> 200 for both). These tests assert the corrected response shape and never pin
> canned/synthetic responses.

## 14. Artifact integrity confirmation

| Artifact | Registry hash | Verified |
| --- | --- | --- |
| `rules/rule1_soil_analysis.py` | `ca8d32c6...` | byte-identical (hash validation active) |
| `components/team_rule2/rule2_comprehensive_v3/rule2_comprehensive_v3.py` | `c33ccbbd...` | byte-identical |
| `rules/rule2_crop_suitability.py` (pinned artifact) | `2b8db1ca...` | byte-identical (untouched) |
| `config/core_component_registry.json` | unchanged | active rule1/2/3/4 unchanged |
| All 15 scientific model artifacts | unchanged | M3-B SHA-256 verification preserved (see `docs/M3/evidence/closure-2026-11-22/`) |
| Corrected M3-C files (see §24) | new SHAs | `docs/M3/evidence/m3-c-2026-11-22/evidence_capture.json` records SHA-256s for all changed files |

## 15. Registry versioning and integrity

- Registry entries are not modified.
- Registry hash validation is not disabled.
- No new registry entry is registered in M3-C.
- M3-C behavior is exposed through additive modules and the service/workflow layers, never through a hash-verified Rule 1/2 artifact edit.
- No M3-C code is marked human-reviewed — M3-C requires independent review.

## 16. Hardware inventory preserved

- `docs/M3/OWNER_HARDWARE_INVENTORY_V1.json` unchanged (13 components, including ZTS-3002 soil sensor; NPK-independence explicitly unverified).
- No Modbus in M3-C.

## 17. Example requests/responses (evidence-captured)

Raw responses are stored under `docs/M3/evidence/m3-c-2026-11-21/` and summarized in `docs/M3/M3_C_EVIDENCE_MANIFEST.json`. Summaries:

| # | Scenario | Status |
| --- | --- | --- |
| 1 | Ordinary pre-planting (no optional) | `insufficient_data`, nutrition `not_applicable`, texture `recognized` (sandy_loam), planting clearance `false` |
| 2 | EC-derived NPK | nutrition `assessment_unavailable_ineligible`, all three nutrients ineligible (`ec_derived_placeholder`), Rule 2 unchanged |
| 3 | Independent w/ unsupported criteria | nutrition `assessment_available_bounded`, N eligible (LAB-001), research gap explicit, Rule 2 unchanged |
| 4 | Compatible criterion | No compatible criterion exists in schema; eligibility + research gap only (same as example 3) |
| 5 | Known texture in natural context | texture `recognized` (`loam`), advisory qualitative (medium — moderate retention/moderate drainage/moderate aeration/good workability) |
| 6 | Soilless medium (greenhouse coco) | texture `recognized`, separation `not_applicable`, advisory `null`, medium kind `substrate_not_natural_mineral_soil` |
| 7 | Existing-crop monitoring with nutrient | `monitoring_partial_without_image`, nutrition `assessment_available_bounded` (N eligible), texture `recognized` |
| 8 | API: substrate medium (coco) blocks advisory | `separation="not_applicable"`, advisory `null`, medium kind `substrate_not_natural_mineral_soil` |
| 9 | API: unspecified medium | `separation="unspecified"`, advisory `null`, medium kind `unspecified` |
| 10 | API: full double opt-in simulation | `rule4_independent.simulated=true`, `simulation_requested=true`, `pump_command_sent=false`, `independent_of_climate_model=true` |
| 11 | API: Rule 4 double opt-in incomplete (either half) | HTTP 422 |

## 18. No-actuation confirmation

- No pump command, no actuation, no hardware write, no Modbus, no physical actuation — ever.
- Rule 3/4 evaluated `False` in pre-planting path; Rule 4 evaluated `False` in monitoring when no irrigation block supplied.
- `safety.pump_command_sent: False` on every pre-planting and monitoring response (verified by tests).

## 19. Deferred items for M3-D..G / M4

- Irrigation decisions/pump simulation (M3-D).
- Real moisture-as-VWC / probe-EC-as-ECe handling (M3-D).
- Physical hardware activation (M3-D/E).
- Egyptian nutrient/texture calibrations (M4 / M3-E research).
- Production deployment approval (blocked by `M3-B-RUNTIME-EXCEPTION-001`).
- Actual physical commissioning (not authorized by any M3-C scope).

## 20. Acceptance classifications (per directive §20)

| Classification | Status |
| --- | --- |
| Rule 1 nutrient handling | **SOFTWARE_IMPLEMENTED** — structured provenance + eligibility, preserved bare behavior; environment-independent |
| Nutrition assessment software | **SOFTWARE_IMPLEMENTED** — bounded eligibility + research gap; no fertilizer dosing; no diagnosis |
| Scientific nutrient interpretation | **SOFTWARE_IMPLEMENTED_BOUNDED** — research gap explicit; no numeric thresholds; no crops-specific/Egyptian targets |
| Soil texture software | **SOFTWARE_IMPLEMENTED** — USDA classification + qualitative advisory + texture/medium separation |
| Scientific texture interpretation | **SOFTWARE_IMPLEMENTED_BOUNDED** — qualitative USDA/FAO descriptors; no crop preferences; no calibration |
| Rule 2 baseline preservation | **PRESERVED** — Rule 2 artifacts byte-identical; decisions unchanged (tests A/B/C/F/J) |
| Workflow integration | **SOFTWARE_IMPLEMENTED** — 6 journeys, additive exposure; no new endpoints; no parallel responses |
| Runtime reproducibility | **UNRESOLVED** — exception `M3-B-RUNTIME-EXCEPTION-001` OPEN |
| Physical hardware readiness | **UNVERIFIED** — ZTS-3002 capabilities unverified; no Modbus |

## 21. Overall status

**PASS — M3-C software implementation with explicit runtime exception open, corrected after independent review, and bounded scientific outcome.** M3-C does NOT claim scientific nutrient certification, crop-specific recommendations, validated NPK assessment, or production readiness. M3-C requires independent review and owner approval before any deployment or physical commissioning.

## 22. Runtime exception (recorded OPEN)

- `M3-B-RUNTIME-EXCEPTION-001` remains **OPEN**.
- Closure gate: resolve dependency conflict → clean env install → successful pip check → backend startup → real-model tests → full suite → independent review. Not yet closed.

## 23. Independent-review corrections (this round)

The pre-review M3-C draft had several defects that were identified during
independent review and corrected in this round. Every defect has a paired
regression test; no fix is claimed without its test.

### 23.1 Texture classification (§2–§3 of `M3_C_SOIL_TEXTURE_AND_MEDIUM.md`)

| # | Defect | Corrected behavior | Test |
| --- | --- | --- | --- |
| 1 | Classifier used an incomplete/incorrect USDA boundary set | Corrected to the official Soil Survey Manual (2017) ch. 3 boundary rules; Case A → sandy_clay_loam, Case B → sandy_clay, Case C → sandy_loam | `TestUSDAReferences::test_Case_A_*`, `test_Case_B_*`, `test_Case_C_*` |
| 2 | `analyze_texture` treated caller-declared labels as measured classification | Now reports `declared_label` (caller-declared) and `classification` (calculated) separately; classification authoritative | `TestTextureProvenanceAndApplicability::test_declared_label_kept_distinct_from_classification` |
| 3 | Caller-declared verified-lab provenance was reported as if system-verified | Reported as `caller_declared_verified_lab` with "NOT system-verified" note | `TestTextureProvenanceAndApplicability::test_caller_declared_verified_lab_is_reported_as_caller_declared` |
| 4 | Particle-size values were unvalidated | Now finite, non-negative, total within ±3 pp; otherwise unrecognized | `test_particle_size_must_total_100`, `test_total_tolerance_boundary` |
| 5 | Medium-absent case claimed natural mineral soil | Now `separation="unspecified"`, advisory suppressed | `TestTextureProvenanceAndApplicability::test_advisory_suppressed_for_unspecified_medium` |
| 6 | Advisory emitted for substrate/unknown mediums | Advisory suppressed; medium preserved as context | `test_advisory_suppressed_for_substrate_medium`, `test_advisory_suppressed_for_unknown_medium` |

### 23.2 Nutrition validation defects A–H (`rules/nutrition_assessment.py`)

| # | Defect | Corrected behavior | Test |
| --- | --- | --- | --- |
| A | Missing unit accepted | `unsupported_unit_method` | `TestDefectReproductions::test_missing_unit_rejected` |
| B | Missing timestamp accepted | `unsupported_unit_method` | `TestDefectReproductions::test_missing_timestamp_rejected` |
| C | Method not nutrient-specific (olsen_p for nitrogen) | Method/nutrient pairing rejected | `TestDefectReproductions::test_olsen_p_rejected_for_nitrogen` |
| D | Unit not converted before range check (5 g/kg → 5 mg/kg) | Convert to mg/kg basis before range check; out-of-range rejected | `TestDefectReproductions::test_g_per_kg_converted_before_range_check` |
| E | Lab and live sensor used the same freshness window | Laboratory: no implicit window; independent_sensor: 1800 s default | `TestDefectReproductions::test_lab_no_freshness_window`, `test_sensor_freshness_window` |
| F | Structured vs bare conflict not detected | Both preserved; conflict reported; structured not promoted | `TestDefectReproductions::test_structured_vs_bare_conflict_detected` |
| G | Caller-declared verified accepted without evidence | Caller-declared verified without supporting evidence → ineligible | `TestDefectReproductions::test_declared_verified_without_evidence_rejected` |
| H | Malformed metadata (NaN/inf/bool/neg) accepted | Rejected at validation; never eligible | `TestDefectReproductions::test_malformed_metadata_rejected` |

### 23.3 Bounded criterion mechanism (synthetic, test-only)

`rules/nutrition_assessment.py::evaluate_criteria` /
`assess_nutrition(..., criteria=[...])` support an explicit, evidence-backed
criterion mechanism. The production default criterion collection is EMPTY — synthetic
criteria are label `test_only: True` and NEVER justify a production recommendation.
Tests: `TestCriterionMechanism::test_compatible_criterion_bounded_assessment`, `test_different_values_different_interpretation`, `test_incompatible_method_no_use`, `test_incompatible_unit_no_use`, `test_same_canonical_unit_basis_compatible`, `test_incompatible_crop_no_use` + (stage/medium/nutrient/provenance) — all present in `tests/test_m3_c_reference_and_criteria.py`.

### 23.4 HTTP entry-point corrections

`tests/test_m3_c_api_integration.py` locks in: 4 pre-planting journeys, 2 monitoring
journeys, optional-data edge cases, Rule 4 independence + double opt-in via HTTP
(422 for either half missing; 200 when both present), and missing-climate honest reporting.

### 23.5 Corrected acceptance

- Texture classification: 12-class USDA/NRCS with corrected boundaries.
- Nutrition validation: defects A–H reproduced and corrected.
- Texture advisory: applicable only when `separation=="applicable"`.
- HTTP entry points: locked by 17 new tests.
- Synthetic test-only criteria: locked; production default collection empty.

## 24. Artifact/registry/safety/hardware notes

- No Rule 1/Rule 2 registry hash changed.
- Artifact integrity preserved.
- No direct hazards.
