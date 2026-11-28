# F02-B3.1-R2-B closure — bounded profile-authorized reference candidate

2026-11-26. Starting HEAD `3e4e05a08b6f4350938c4edd626d3053e219194c`; retained R2-A `88400554b7b96e889081f4291da6cba7077021c2`. Independent review required; B3.1 is not accepted.

## Authority and execution

The existing `ProfileAuthority` loads the explicit pinned v1→v4 history. V4 (`f02-b3-1-r2bc-authority-v4.json`, SHA-256 `12a60529069d374a1bd4a0a7840c3f1145a7a566b24eca1a81c44ef1005b1ba1`) retains every old profile/digest and chains the unchanged v3 document. Existing schema interpretations are unchanged. New schema 3 reference policies define exact formula/version, typed roles and output kind/unit/stage, exact named parameters and dimensions, applicability, evidence, classification, validity and `offline_reference` context. Policy validation constructs/checks the applicable R1 typed specifications and disallows unknown fields, physical commissioning, bad units, types, context, version and domains. Synthetic and uncommissioned policies are offline; light and gas estimates are experimental. R1 computation is reused, not duplicated.

`execute_reference(profile_id, version, digest=..., now=..., **inputs)` is an **operator-selected offline policy** entry point: active state, pinned identity/digest, time and context are checked; typed specifications and their fixed parameters come exclusively from the immutable approved profile. An extra caller coefficient, output unit, policy, or executable formula is rejected. Input records are caller assertions, not authenticated measurements. The result's last transform records the exact profile identity, retains upstream inputs/history and is never model-eligible. Fit results carry an offline reference-fit wrapper and false model eligibility. The previous free-standing `offline_*` functions remain explicitly arithmetic-only compatibility APIs; they do not authorize profile selection or inputs.

`normalize_registry` remains the actual managed B2 lease/session/channel/grant resolution boundary. It handles BME compensated input plus exact conversion, BH1750 and synthetic Modbus, returning the actual registry snapshot and result. A selected profile now also appears on the final conversion step. V4 adds High2/Low BH profiles and parameterized synthetic soil VWC, EC, pH and device-reported P/K profiles; earlier synthetic soil temperature and N remain. Unknown owner variants and register maps are not invented; NPK is not verified plant availability. PA-01 remains the conservative trusted fixture-clock candidate for current registry normalization; offline paired/series/fit operations instead permit historical input within the policy validity and no later than the trusted `now`, with explicit skew, civil-day or bounded-run rules. This is not event ingestion or an operational freshness policy. PA-02's actual immutable B2 channel identity guard remains unchanged. Pins and harness clock are operator-trusted inputs, not signatures, production anti-rollback, physical authentication or proof of calibration.

## Sixteen transformations

Machine-readable matrix: `config/sensor_reference_profiles/f02-b3-1-r2bc-transformation-coverage-v1.json`. It records exact profile/version, schema, entry point, test, context and limitations. `C` below means `tests/test_f02_b3_1_r2b_closure.py::`; sensor tests use an actual managed B2 database and synthetic fixture time.

| Formula/version | Schema / execution | Representative test |
|---|---|---|
| exact_units:1 | schema 1, BME approved composite / registry | C `test_approved_registry_sensor_profiles_v4` |
| bme280_driver_compensated_input:1 | schema 1 BME approved composite / registry | same |
| modbus_affine:1 | schema 2 / registry | same |
| bh1750_counts:1 | schema 1 / registry | same |
| linear_calibration:1 | schema 3 / offline | C `test_pinned_linear_and_light` |
| lux_ppfd_estimate:1 | schema 3 / offline | same |
| lux_irradiance_estimate:1 | schema 3 / offline | same |
| fao56_instantaneous_air_vpd:1 | schema 3 / offline | C `test_pinned_fao_and_rule3_and_dli` |
| rule3_air_vpd_diagnostic:1 | schema 3 / offline | same |
| dli_civil_day_trapezoid:1 | schema 3 / offline | same |
| mq135_load_divider:1 | schema 3 / offline | C `test_pinned_mq_divider_and_experimental_gas` |
| mq135_gas_log_fit:1 | schema 3 / offline experimental | same |
| same_boot_counter_delta:1 | schema 3 / offline | C `test_pinned_counter_flow_and_switches` |
| pulse_volume:1 | schema 3 / offline | same |
| pulse_flow:1 | schema 3 / offline | same |
| independent_float_switches:1 | schema 3 / offline | same |

Approved offline fitting policies additionally construct `referenced_linear_fit` and `referenced_flow_fit`; `test_pinned_reference_fit_policies_preserve_points` checks points, RMSE, reference run and output profile identity. The DLI profile specifies UTC, gap/coverage and asserted source profile/method/history; zero coverage is not complete. The gas fit is synthetic ammonia, never verified CO2. Counter modulus, flow K, polarities and other coefficients come from the selected policy, not the caller. No actuator authority is given. Examples are synthetic, and FAO/Rule 3 remain distinct without changing frozen Rule 3 science.

The policy catalog does not authenticate source provenance, multi-channel roles, reference instruments, wrap evidence or calibration runs; those require R2-C. R09–R13 and PA-03 are not claimed closed. R2-C also needs a unified immutable authority/result envelope, MQ derivation history, complete stage/history and quality/unsupported integration, transactional rechecks and changed-coefficient replacement/adversarial tests. None of these offline reference results is a B4 event-acceptance token.

## Regression evidence

Linux, Python 3.11.2, SQLite 3.40.1, pytest 9.2.0. Backend root. Set `V=/home/user/.cache/agrisence-f02/venv/bin/python`. Each concurrent group independently used `d=$(mktemp -d /tmp/agri-r2bc-<group>-XXXXXX) && AGRISENSE_DB_PATH="$d/app.sqlite"`, with group `focus`, `num`, `reg` or `f01`.

```sh
$V -m pytest -q tests/test_f02_b3_1_r2b_closure.py tests/test_f02_b3_1_r2b_partial_dispatch.py tests/test_f02_b3_1_r2a_authority.py tests/test_f02_b3_1_r2_partial_guards.py tests/test_f02_b3_1_r1_math.py tests/test_f02_b3_1_sensor_math.py tests/test_f02_b_sensor_math_reference.py
# 426 passed, exit 0; includes 194 closure cases
$V -m pytest -q tests/test_f02_b3_1_r2b_closure.py tests/test_f02_b3_1_r2b_partial_dispatch.py tests/test_f02_b3_1_r2a_authority.py tests/test_f02_b3_1_r2_partial_guards.py tests/test_f02_b3_1_r1_math.py tests/test_f02_b3_1_sensor_math.py tests/test_f02_b_sensor_math_reference.py tests/test_light_conversion.py tests/test_sensor_modularity.py tests/test_patch_rule3_device_safety.py tests/test_p1_regression_weather_rule4_simulation.py tests/test_m3_b_feature_unit_validation.py
# 520 passed, 1 warning, exit 0
$V -m pytest -q tests/test_f02_b2_3_r1.py tests/test_f02_b2_3_sessions.py tests/test_f02_b2_2_registry.py tests/test_f02_b2_managed_database.py tests/test_f02_b2_registry_partial.py tests/test_f02_b1_3_database.py tests/test_f02_b1_schema.py tests/test_f02_b1_preflight.py tests/test_persistence.py tests/test_api_persistence.py tests/test_m3_e_vent_persistence.py tests/test_m3_e_vent_dual_window_migration.py tests/test_m3_e_vent_cp03cb_review.py
# 341 passed, 1 warning, exit 0
$V -m pytest -q tests/test_patch_iot_base.py tests/test_f01_d1_contracts.py tests/test_f01_d2_contracts.py tests/test_f01_e2a_contracts.py tests/test_f01_e2b_artifacts.py tests/test_f01_e2r1_contracts.py
# 612 passed, 1 warning, exit 0
```

Warnings are the existing Starlette httpx test-client deprecation; no skips. Prior Rule 3 full ML regression remains **8 failed, 124 passed, 1 warning** due to missing pandas/lightgbm; it was not rerun. `M3-B-RUNTIME-EXCEPTION-001` remains open. No runtime reconstruction or dependency upgrade occurred.

All 26 scientific manifest checks passed. Plan, both owner inventories, both historical SQLite fixtures, old candidate catalog and v1/v2/v3 authority documents retain prior SHA-256 hashes. Original dirty workspace HEAD `fb77eb64c9ed0a7b7c25fb7b9a27614098ae57bd`, NUL-terminated status hash `4c16af753b11c316510bbcf387737aa260eabb4b7aed36ab3bb4a51bdfdfdff2`, and binary diff hash `773cd58332c01f0d1955c5c90375eda24dd2f0f9714cb1c2ef85962e6b7472fd` are unchanged. Accepted B1/B2, R1, R2-A and starting R2-B are ancestors; inspect final local/remote branch HEAD for the containing commit.

```text
F02_B2=OWNER_ACCEPTED_BOUNDED_SIMULATION_REGISTRY_AND_SESSIONS
F02_B3_1_R2_A=RETAINED_BOUNDED_IMPLEMENTATION
FORMULA_PROFILE_SCHEMAS=COMPLETE_BOUNDED_REFERENCE
CLOSED_FORMULA_DISPATCHER=COMPLETE_PROFILE_AUTHORIZED_REFERENCE
REGISTRY_RESOLVED_NORMALIZATION=BOUNDED_BME_BH_SYNTHETIC_MODBUS
OFFLINE_MULTI_INPUT_DISPATCH=PROFILE_AUTHORIZED_INPUT_AUTHORITY_PENDING_R2_C
PA_01=BOUNDED_TRUSTED_FIXTURE_CLOCK_CANDIDATE
PA_02=CHANNEL_IDENTITY_GUARD_CANDIDATE
PA_03=OPEN_PENDING_R2_C
F02_B3_1_R2_B=READY_FOR_INDEPENDENT_REVIEW
F02_B3_1_R2_C=NOT_STARTED
F02_B3_1=IN_PROGRESS_NOT_ACCEPTED
F02_B3_2=NOT_STARTED
RULE3_FULL_ML_REGRESSION=FAILED_ENVIRONMENT_PENDING_RERUN
F02_B4=NOT_STARTED
SENSOR_CALIBRATION=PHYSICAL_VERIFICATION_PENDING
PHYSICAL_ACTUATION=NOT_AUTHORIZED
MERGE=NOT_AUTHORIZED
```
