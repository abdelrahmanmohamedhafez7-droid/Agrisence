# M2-D — Tests for M2-C changes

Date: 2026-11-21
New test file: `tests/test_p2_profile_data_and_engine.py` (13 tests, all passing at final HEAD b4c6914).
Full suite: **653 passed** (was 640 baseline before M2-C; +13 new M2-D tests).

## Coverage matrix
| # | Test | Demonstrates |
|---|---|---|
| 1 | `test_ec_criterion_carries_yield_loss_onset_semantics` | EC criterion carries `threshold_semantics=yield_loss_onset`, `review_note`, `review_status=threshold_semantics_reviewed_unverified` |
| 2 | `test_weather_criterion_score_is_piecewise_linear_between_anchors` | 25°C in band → 1.0; 15°C between stress_min/opt_lo → 0.5 (interpolated); 5°C below stress_min → 0.0; 36°C above stress_max → 0.0; `score_basis=piecewise_linear_declared_band`; anchors carried |
| 3 | `test_weather_criterion_score_participates_in_weighted_index` | 15°C vs 25°C → final_index 90.0 vs 100.0 (fractional weighting changes the weighted mean) |
| 4 | `test_season_region_is_advisory_not_scored_and_not_clearance` | garlic in July/out-of-season region → out_of_preferred_season + region_supported/unsupported advisories, advisory-only, status unchanged by season |
| 5 | `test_season_region_not_declared_context_is_honest_not_silent` | context=None → status `not_declared`, no silent suitability |
| 6 | `test_field_provenance_classified_per_field` | salinity/tds absent → optional_missing; NPK absent → not_applicable; soil fields → scored; weather fresh → scored |
| 7 | `test_salinity_tds_redundant_when_ec_present` | EC + salinity/tds present → `redundant_correlated` (never double-counted) |
| 8 | `test_salinity_tds_research_unsupported_when_ec_absent` | salinity/tds present without EC → `research_unsupported` (no calibrated mapping) |
| 9 | `test_archived_legacy_crops_are_excluded_never_scored` | wheat/maize → ranked_crops empty, excluded with `crop_disabled` |
| 10 | `test_service_completeness_is_complete_when_only_optional_fields_missing` | all required present, optional absent → completeness `complete` with optional_missing listing salinity/tds/NPK |
| 11 | `test_service_completeness_is_partial_when_required_fields_missing` | ph-only → completeness `partial`, required_missing = ec/soil_moisture/soil_temperature |
| 12 | `test_service_season_region_block_advisory_only` | target garlic, month=12, nile_delta → in_preferred_season + region_supported, per-crop block |
| 13 | `test_service_season_region_advisory_for_out_of_season_region` | month=6, sinai_off → out_of_preferred_season + region_unsupported + 2 advisories |

## Verification
Suite run command: `pytest tests tests_disease -q -p no:cacheprovider` → **653 passed in ~12s** (raw log: `raw_pytest_output.txt`).
The 640 pre-existing tests (M1-A..M2-A baseline) all still pass; this file was added without modifying any pre-existing test.

## Honest scope note on the new tests
- `test_ec_criterion_carries_yield_loss_onset_semantics` and `test_weather_criterion_score_*` exercise the engine through the DIRECT path (`evaluate_crops`, engine context).
- Archival exclusion and service-completeness tests use the real profile file + `services/preplanting_service.py` (the pinned-registry path).
- Season/region advisories are verified at the engine level (direct call with context) AND at the service level (`context.season_region` block).
