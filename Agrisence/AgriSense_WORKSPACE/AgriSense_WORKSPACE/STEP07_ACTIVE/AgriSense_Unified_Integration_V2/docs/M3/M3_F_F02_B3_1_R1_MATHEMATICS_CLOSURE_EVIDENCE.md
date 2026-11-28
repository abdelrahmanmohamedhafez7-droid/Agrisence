# F02-B3.1-R1 — bounded mathematical reference candidate

2026-11-26. Starting local/remote branch HEAD `abd4411caec19befc4aaa7af282e949efd107574` with parent accepted B2 `9f4af4c60f12c3c3d4f81e145a4362dc74064a55`. The existing math module is extended in place; no B4 ingestion, observations, networking, physical devices, profile activation or model/rule changes. This is a candidate for **independent review**, not B3.1 or production acceptance. See [formula and unit addendum](M3_F_SENSOR_FORMULA_AND_UNIT_REFERENCE_R1_ADDENDUM.md) and machine-readable `config/sensor_reference_profiles/f02-b3-1-r1-measurements-v1.json`.

## Finding dispositions and evidence

| Finding | Bounded candidate disposition |
|---|---|
| SM-R01 | **RESOLVED in the new strict reference boundary**: `SourceEvidence` requires immutable explicit identity, location, method, original stage/value/unit, F01 quality and aware time; optional profile carries ID/version/content digest. `MeasurementResult` separately records calculation status and never sets model eligibility. Quality is never relabeled: both `ok` and `good` remain as received, while fault/stale/unknown remain attached. |
| SM-R02 | **RESOLVED in the strict boundary**: structured source references and indexed ordered `TransformEvidence` retain raw evidence, all applied profile identities and parameters, additional circuit/reference readings and both VPD inputs. Test `test_sm_r01_r02_full_structured_chain_preserves_exact_original_and_profiles` follows Modbus→conversion→calibration; `test_vpd_multi_input_provenance_preserves_calibration_and_indexes` covers calibrated temperature plus humidity derivation. Legacy `Quantity` remains compatibility-only and may default `ok`; neither it nor old catalog normalization is a B4 evidence/approval boundary. |
| SM-R04 | **RESOLVED for bounded light reference**: typed BH1750 modes/MTreg, saturation and quality, explicit experimental PPFD/irradiance coefficients/ranges and profile evidence. The starting implementation's *actual* light helper rejects `fault` with `ValueError`; it does not normally return an empty sample list. An injected filter returning `([], {})` on the exact starting module reproduced `IndexError: list index out of range`. R1 catches both: legacy helper now raises `MeasurementRejected`, strict estimate yields `unsupported` for inadmissible quality. No fake Iglob. |
| SM-R05 | **RESOLVED for bounded instantaneous-air reference**: distinct versioned FAO56 and unchanged Rule 3 diagnostic, canonical air T/RH, explicit shared location, allowed methods, distinct channels and timestamp skew; retains both inputs and returns unsupported on adverse quality. No leaf or daily VPD. Below-freezing FAO water-vapor applicability remains a scientific limitation, not a threshold approval. |
| SM-R06 | **RESOLVED for bounded civil-day integration**: same deployment/node/channel/location/sensor/method/source profile and transformation history, exact timestamp evidence, strictly increasing instants, quality exclusion, gaps, correct 23/24/25-hour periods, boundary and coverage evidence. Full-day `complete` requires 100% actual coverage and no exclusions; separate `coverage_acceptable` is a chosen threshold. Frozen Rule 3 `max_ppfd=3000` excludes larger endpoints, and 25-hour days reject individual gaps over 24 hours. No inference across missing samples. |
| SM-R07 | **RESOLVED for bounded parameterized arithmetic**: typed MQ divider/context and experimental evidence-gated fits, explicit flow calibration/reference, safe integer counter and trusted wrap classification, same-boot/time checks, separate switch polarity/quality/scope/timing and immutable linear-fit reference pairs. No asserted physical coefficients or gas specificity; no pump authorization. Caller-supplied wrap classification is a trusted assertion, not hardware proof or duplicate detection. |
| SM-R03 | **OPEN for R2**: comprehensive authoritative immutable profile lifecycle, formula-specific coefficient validation, content/identity continuity across catalog revisions and trusted approval/activation are not implemented by the R1 math types. A `ProfileIdentity` only carries a digest; it does not prove catalog membership or authorization. |
| SM-R08 | **OPEN for R2**: reviewed closed profile dispatch and binding-resolved normalization into the strict evidence boundary, as well as experimental-use restrictions and persistent activation, are not integrated. Existing candidate profile catalog remains byte-identical. |

Numerical functions are pure; `MEASUREMENT_UNITS` defines supported quantities and unit domains including device-reported NPK, light, electrical, flow and discrete tank states. Boolean numeric input, nonfinite/subnormal values, invalid kind/unit and stage combinations, repeated conversion, invalid divisors, impossible temperature, invalid RH/VWC/pH, unsafe integer counters and overflow/underflow reject. Relevant compatibility-only helpers translate common Python input/arithmetic failures to `MeasurementRejected`; they do not gain a trusted source-evidence contract. Explicit allowed methods/locations, circuit details, calibration and profile references are trusted **inputs to the offline calculation**, not authenticated assertions. Calibration residuals/RMSE do not establish instrument traceability or commissioning.

Reference tests include independent 16/32-bit signed and unsigned Modbus vectors and alternate orders, BME temperature/RH/pressure bounds, all BH modes and selected MTreg extremes, FAO/Rule 3 independent values, full-day and DST DLI, profile changes and gaps, MQ circuit/log fit, reference flow K/volume/flow, explicit wrap/reset, all 16 switch/polarity combinations and fit residuals/degeneracy. The owner hardware variants and physical coefficients remain unverified; no register map, CO2 calibration, continuous tank level, verified nutrient availability or universal light coefficient has been invented.

## Tests and environment

Backend root `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2`. Linux, `/home/user/.cache/agrisence-f02/venv/bin/python`: Python 3.11.2, SQLite 3.40.1, pytest 9.2.0. Each concurrent application-importing command used its own disposable `AGRISENSE_DB_PATH=$(mktemp -u /tmp/<distinct-prefix>-XXXXXX.sqlite)`; no shared application database or original dirty checkout. Exact final commands, after final code changes:

```sh
V=/home/user/.cache/agrisence-f02/venv/bin/python
"$V" -m pytest -q tests/test_f02_b3_1_r1_math.py
# 103 passed, exit 0
"$V" -m pytest -q tests/test_f02_b3_1_sensor_math.py tests/test_f02_b_sensor_math_reference.py
# 29 passed, exit 0
"$V" -m pytest -q tests/test_f02_b3_1_r1_math.py tests/test_f02_b3_1_sensor_math.py tests/test_f02_b_sensor_math_reference.py tests/test_light_conversion.py tests/test_sensor_modularity.py tests/test_patch_rule3_device_safety.py tests/test_p1_regression_weather_rule4_simulation.py tests/test_m3_b_feature_unit_validation.py
# 226 passed, 1 warning, exit 0
"$V" -m pytest -q tests/test_f02_b2_3_r1.py tests/test_f02_b2_3_sessions.py tests/test_f02_b2_2_registry.py tests/test_f02_b2_managed_database.py tests/test_f02_b2_registry_partial.py tests/test_f02_b1_3_database.py tests/test_f02_b1_schema.py tests/test_f02_b1_preflight.py tests/test_persistence.py tests/test_api_persistence.py tests/test_m3_e_vent_persistence.py tests/test_m3_e_vent_dual_window_migration.py tests/test_m3_e_vent_cp03cb_review.py
# 341 passed, 1 warning, exit 0
"$V" -m pytest -q tests/test_patch_iot_base.py tests/test_f01_d1_contracts.py tests/test_f01_d2_contracts.py tests/test_f01_e2a_contracts.py tests/test_f01_e2b_artifacts.py tests/test_f01_e2r1_contracts.py
# 612 passed, 1 warning, exit 0
```

The warning is Starlette's existing `httpx` test-client deprecation. No skips in these runs. Intermediate new tests initially had eight failures due to an inverted test expectation tuple for low/high switch states; the expected state ordering was corrected, not the implementation. A later new provenance test initially used an unsupported keyword on the test factory, corrected the fixture. A malformed legacy-input test exposed `decode_register(profile=None)` raising `AttributeError`, corrected with explicit type checking. First attempt to load the pre-change module used an incorrect Git relative path and failed; the corrected `git show HEAD:./iot/sensor_math_reference.py` reproduction reported the results above. These are not historical assertion changes.

## Prior Rule 3 ML failure and restoration prerequisite

The prior B3.1 combined run including `tests/test_m3_b_rule3_end_to_end.py` remains **8 failed, 124 passed, 1 warning, exit 1**, not rerun as green here. Missing pandas caused tomato paths; missing lightgbm caused cucumber paths. Affected test IDs: `test_rule3_tomato_end_to_end_strict`, `test_rule3_cucumber_end_to_end_strict`, `test_rule3_workflow_evaluate_entry_point[tomato]`, `test_rule3_workflow_evaluate_entry_point[cucumber]`, `test_rule3_farm_plot_isolation_workflow`, `test_rule3_with_ppfd_series_complete_dli`, `test_rule3_positive_cooling_branch_proposed_action_present_non_executable`, `test_rule3_disabled_control_never_executable_even_when_device_ready`. Prior exact combined command and output summary are preserved in `M3_F_F02_B3_1_SENSOR_MATHEMATICS_AND_CALIBRATION_EVIDENCE.md`. No historical test is skipped or weakened in this R1, and the 226-pass numerical group is **not** the full ML end-to-end group.

For a separately authorized B3.2/runtime checkpoint, start from `requirements-unified.txt` and its included `requirements.txt`, using their documented Python 3.12/3.13 runtime and pinned pandas 2.2.3, LightGBM 4.6.0, NumPy 2.1.3, CatBoost 1.2.8, XGBoost 3.1.3, TensorFlow 2.20.0 and Keras 3.13.2; restore documented compatible torch/torchvision dependencies and system libraries, preserve Torch-before-TensorFlow where applicable, record `pip freeze`/`pip check` and artifact hashes, then rerun the exact failed tests. Prior `M3_B_RUNTIME_REPRODUCIBILITY.md` describes a different historical resolved environment and an OpenCV pip-check discrepancy; `M3_E_CP06_PRE_RUNTIME_VERIFICATION.md` describes Python 3.12.12 and unmodified project requirements. Reconcile that provenance rather than arbitrarily upgrading model dependencies or assuming the old environment still exists. `M3-B-RUNTIME-EXCEPTION-001` remains open.

## Status and handoff

```text
F02_B1=OWNER_ACCEPTED_BOUNDED_SIMULATION_FOUNDATION
F02_B2=OWNER_ACCEPTED_BOUNDED_SIMULATION_REGISTRY_AND_SESSIONS
SM_R01=RESOLVED_IN_STRICT_REFERENCE_BOUNDARY
SM_R02=RESOLVED_IN_STRICT_REFERENCE_BOUNDARY
SM_R04=RESOLVED_IN_BOUNDED_REFERENCE
SM_R05=RESOLVED_IN_BOUNDED_REFERENCE
SM_R06=RESOLVED_IN_BOUNDED_REFERENCE
SM_R07=RESOLVED_IN_BOUNDED_REFERENCE
SM_R03=OPEN_PENDING_R2
SM_R08=OPEN_PENDING_R2
SENSOR_MATHEMATICS=BOUNDED_REFERENCE_READY_FOR_INDEPENDENT_REVIEW
F02_B3_1_R1=READY_FOR_INDEPENDENT_REVIEW
F02_B3_1_R2=NOT_STARTED
F02_B3_1=IN_PROGRESS_NOT_ACCEPTED
F02_B3_2=NOT_STARTED
F02_B4=NOT_STARTED
RULE3_FULL_ML_REGRESSION=FAILED_ENVIRONMENT_PENDING_RERUN
SENSOR_CALIBRATION=PHYSICAL_VERIFICATION_PENDING
PHYSICAL_ACTUATION=NOT_AUTHORIZED
MERGE=NOT_AUTHORIZED
```

R2 must validate trusted binding-selected profiles, formula-specific dimensional coefficients, applicability, evidence and lifetime, immutable history across revisions, closed dispatch and offline-only experimental gas. B4 must implement event/replay transactions, raw evidence storage and atomic normalization after separately authorized design. B3.2 must establish model/rule compatibility and training lineage; no unit conversion proves model eligibility. No real physical commissioning, backup/recovery, live MQTT/HTTP or deployment safety is implied.

## Preservation verification

Before commit, starting local and remote SHA were identical; accepted B1 and B2 are ancestors. All 26 scientific manifest SHA-256 entries passed. Plan hash `46d4a1d43b287cdccc4666c593e61b896f5786874a1e6f1297a25e4a8cec3cdc`, owner inventories V1 `41d905d8f81f2011f48cc0db6e40bb39da3c85ffdd409dd60977775b9ca52409` and V2 `8c6f3c2cca60fcd2dd66f3256aa98483d47b589431913b806a5c55bcc997adbf`, moving fixture `fe362152d5da8106918de2f0ad08dcecd83c26977eed50b594dcf54d8fa130d8`, awaiting fixture `616c93acd0afdbe9b607aa45044d99b9bed9a90b534980fa99383cb6c749355c`, and existing candidate catalog `0a18e085921f267bdc43f82e61824dbb672995399808ce5173d27d01c8210db2` match prior evidence. Frozen rules, historical tests, inventory, plan, fixtures and candidate profile/catalog have no diff. Original dirty checkout head `fb77eb64c9ed0a7b7c25fb7b9a27614098ae57bd`; status hash `4c16af753b11c316510bbcf387737aa260eabb4b7aed36ab3bb4a51bdfdfdff2`, binary diff hash `773cd58332c01f0d1955c5c90375eda24dd2f0f9714cb1c2ef85962e6b7472fd`, unchanged. This document cannot include the SHA of its own containing commit; inspect final local and remote HEAD for that identity.
