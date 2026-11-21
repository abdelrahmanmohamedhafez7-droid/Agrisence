# GATE05 OWNER REVIEW — INDEX OF EVIDENCE

Date: 2026-11-21 · branch `arena/38ada4cb-agrisence` · base HEAD `80420f6` · **correction round in working tree (uncommitted)**

## Final test evidence

- Command: `/home/user/Agrisence/.venv/bin/python -m pytest tests tests_disease -q`
- Result: **484 passed, 1 warning in 9.58s** (raw log: `EVIDENCE/TECHNICAL_REVIEW_FIXES_2026-11-20/raw_pytest_linux_484_after_correction.txt`)
- Breakdown (correction round): `tests/` ≈ 402, `tests_disease/` ≈ 82+ (full suite 484; 41 new focused tests added this session on top of the 443 prior passing)
- Linux evidence is NOT interchangeable with the Windows acceptance run (see `EVIDENCE/TECHNICAL_REVIEW_FIXES_2026-11-20/OWNER_STEPS_NOT_VERIFIED.md`)

## Correction-round changes (this session)

- `services/persistence.py` — scope-aware event_id; trust-boundary docstring.
- `api/app.py` — farm/plot on models + routes; scope echo; farm/plot validation.
- `api/unified_workflow.py` — strict opt-in; farm/plot validation; weather_location + unit labels.
- `config/irrigation_simulation_thresholds.json` — coco/tensiometer disabled; supported measurement contracts documented.
- `services/rule4_simulation.py` — skip disabled profiles; measurement-contract docstring.
- `services/weather_provider.py` — `unit_verified`/`unit_source` provenance.
- `tests/test_p1_regression_weather_rule4_simulation.py` — coco-disabled updates.
- `tests/test_p0_cross_endpoint_integration.py` (NEW), `tests/test_six_journey_contracts.py` (NEW), `scripts/capture_six_journey_evidence.py` (NEW)
- `INDEX_OF_EVIDENCE.md` + `README.md` + `OWNER_STEPS_NOT_VERIFIED.md` + `BEFORE_AFTER_API_EVIDENCE.json` + `REAL_REQUEST_RESPONSE_JSON.json` (this package)
- Full request/response JSON for all six journeys: `EVIDENCE/TECHNICAL_REVIEW_FIXES_2026-11-20/REAL_REQUEST_RESPONSE_JSON.json` (offline TestClient fixture captures — never live HTTP, never real-model inference)
- Before/after API signals: `EVIDENCE/TECHNICAL_REVIEW_FIXES_2026-11-20/BEFORE_AFTER_API_EVIDENCE.json`
- Not verified (owner steps): `EVIDENCE/TECHNICAL_REVIEW_FIXES_2026-11-20/OWNER_STEPS_NOT_VERIFIED.md`

## Requirement-to-code-to-test matrix

| Requirement (P0/P1) | Code | Focused tests | Evidence |
|---|---|---|---|
| Farm/plot scope end-to-end through models/store/routes | `api/app.py` (models/routes), `services/persistence.py` | `tests/test_p0_cross_endpoint_integration.py::test_confirmed_dose_recorded_and_readable_for_same_scope` | `REAL_REQUEST_RESPONSE_JSON.json` journeys 3–6 |
| No cross-farm/plot leakage | `services/persistence.py`, `api/app.py` | `test_confirmed_dose_does_not_leak_across_farms_and_plots` | Six-journey captures (scope echo) |
| Legacy unscoped compatibility | `services/persistence.py::irrigation_key`, `api/app.py` | `test_unscoped_legacy_key_preserved` | `REAL_REQUEST_RESPONSE_JSON.json` journey 3 |
| Duplicate event_id same scope → idempotent `duplicate=true` | `services/persistence.py` | `test_duplicate_event_is_idempotent_within_same_scope` | `BEFORE_AFTER_API_EVIDENCE.json` case 1 |
| Duplicate event_id different scope → deterministic error | `services/persistence.py` | `test_duplicate_event_across_scopes_is_deterministic_not_silent_dup` | `BEFORE_AFTER_API_EVIDENCE.json` case 1 |
| Confirmed dose → scoped state → Rule 4 (exact scope) | `api/unified_workflow.py`, `services/persistence.py`, `api/app.py` | `test_confirmed_dose_flows_into_shared_scope_state` | `REAL_REQUEST_RESPONSE_JSON.json` journey 6 |
| Blank farm/plot rejected | `api/app.py`, `api/unified_workflow.py` | `test_confirmed_dose_rejects_blank_farm_and_plot`, `test_six_journey_contracts.py` | `BEFORE_AFTER_API_EVIDENCE.json` case 4 |
| Untrusted clients must not overwrite authoritative state | `api/unified_workflow.py::_rule4_independent_evaluation` | `test_confirmed_dose_flows_into_shared_scope_state` (state_source=persisted), existing `test_api_persistence.py` | `REAL_REQUEST_RESPONSE_JSON.json` journey 6 |
| Persistence across reinit/rollover/duplicates/concurrency | `services/persistence.py` | `test_state_persists_across_store_reinitialization`, `test_daily_rollover_resets_usage`, `test_concurrent_duplicate_events_apply_once`, `test_concurrent_distinct_events_accumulate_correctly` | `tests/test_p0_cross_endpoint_integration.py` |
| Never record simulated recommendations as physical delivery | `services/persistence.py`, `services/rule4_simulation.py`, `api/app.py` | `test_simulation_recommendation_is_never_recorded_as_delivery` | `REAL_REQUEST_RESPONSE_JSON.json` journey 6 (safety: pump_command_sent=false) |
| Simulation opt-in literal booleans | `api/unified_workflow.py::WorkflowRequest.validate_scenario` | `test_simulation_flag_must_be_literal_bool`, `test_simulation_confirmed_must_be_literal_bool`, `test_simulation_confirmed_without_simulation_is_ambiguous`, `test_explicit_false_is_accepted_not_a_simulation_request`, `test_literal_true_pair_enables_simulation` | `BEFORE_AFTER_API_EVIDENCE.json` cases 2–3 |
| coco/tensiometer disabled (kPa ≠ %VWC) | `config/irrigation_simulation_thresholds.json`, `services/rule4_simulation.py` | `test_simulation_coco_tensiometer_profile_is_disabled`, `test_simulation_config_loads_and_is_provisional_only` | `BEFORE_AFTER_API_EVIDENCE.json` case 5 |
| Valid %VWC profiles preserved | `config/irrigation_simulation_thresholds.json` | `test_simulation_mineral_soil_profile_exists` (+ peat_perlite in the same file) | `REAL_REQUEST_RESPONSE_JSON.json` journey 6 |
| Measurement contracts documented | `config/irrigation_simulation_thresholds.json`, `services/rule4_simulation.py` | `test_p1_regression_weather_rule4_simulation.py` | `config/irrigation_simulation_thresholds.json` |
| Freshness/future/provenance/location weather | `services/weather_provider.py`, `rules/rule2_comprehensive.py` | `tests/test_p1_regression_weather_rule4_simulation.py` (freshness, future-dated, stale), `tests/test_six_journey_contracts.py::test_weather_units_explicit_or_provisional_never_verified_celsius`, `test_unverified_weather_not_scored_in_open_field` | `REAL_REQUEST_RESPONSE_JSON.json` journeys 1–6 |
| Explicit or labeled-provisional units | `services/weather_provider.py`, `services/preplanting_service.py` | `tests/test_six_journey_contracts.py::test_weather_units_explicit_or_provisional_never_verified_celsius` | `BEFORE_AFTER_API_EVIDENCE.json` cases 6–7 |
| Six-journey contracts | `scripts/capture_six_journey_evidence.py` | `tests/test_six_journey_contracts.py` (8 tests across the six journeys) | `REAL_REQUEST_RESPONSE_JSON.json` |
| Pre-planting never authorizes planting | `api/unified_workflow.py` | `tests/test_p1_regression_weather_rule4_simulation.py` | `REAL_REQUEST_RESPONSE_JSON.json` journeys 1,2,4,5 |
| Rule 3 climate (open-field) honest `climate_cycle_not_requested` | `api/unified_workflow.py` | `tests/test_p1_regression_weather_rule4_simulation.py` | `REAL_REQUEST_RESPONSE_JSON.json` journey 3 |
| Disease honest awaiting_leaf_image | `api/unified_workflow.py` | `test_greenhouse_monitor_existing_crop_contract`, `test_open_field_monitor_existing_crop_contract` | `REAL_REQUEST_RESPONSE_JSON.json` journeys 3,6 |

## Profile / catalog evidence (unchanged)

- Crops: **18** · Reference registry: **40** entries, all unverified
- Validator: `valid=True, errors=0, warnings=59`
- Production readiness: **False** (by design)

## Rule 2 registry evidence (unchanged)

- Active: `rule2_comprehensive_v2` (version `rule2-comprehensive-v2.0.0`); previous (rollback): `team_v1_2_4` (sha256 pinned, builtin unchanged)
- Both preflight green; smoke: `technical_preflight_passed`

## Compliance-relevant hashes

(See `PROJECT_COMPLETION_REPORT.md` and `REMAINING_GAPS_AND_DEPENDENCIES.md` — unchanged.)

## Review checklist — owner must verify

- [ ] Gate05 explicitly NOT approved; no Gate06/07 started.
- [ ] All tests pass on the owner's clean machine (Linux count 484; Windows run NOT VERIFIED — owner steps).
- [ ] Profile files have `provisional_unverified` status on every threshold.
- [ ] `weather_scored` semantics documented and honestly reflected in UI.
- [ ] Rule 2 builtin rollback is functional and tests the rebuilt plugin.
- [ ] Rule 4 irrigation remains blocked until agronomist-verified thresholds.
- [ ] No disease model files changed; disease models + guidance unchanged.
- [ ] Evidence package verified end-to-end.
