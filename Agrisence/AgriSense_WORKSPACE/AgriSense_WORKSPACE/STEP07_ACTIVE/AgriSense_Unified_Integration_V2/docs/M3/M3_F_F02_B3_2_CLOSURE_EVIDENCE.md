# F02-B3.2 closure evidence — NOT CLOSED

Starting checkout and remote `arena/39adb68d-agrisence` at `63b67777f935bcb19cabfc61e5b2bcae7a1eaab2`; owner-accepted B3.1 `4d7d5c9dac8763d3fefc293c66b0040f2cd7a582` remains an ancestor. This is a partial executable continuation, not an acceptance candidate. Original accepted B3.1 and all prior NOT READY evidence remain intact. No B4, physical ingress/calibration/actuation, retraining, inventory expansion or protected science change.

## Individual dispositions

| ID | Status | Work and remaining gap |
|---|---|---|
| FC-01 | **PARTIAL** | Existing climate raw inventory plus new machine-readable `M3_F_F02_B3_2_PARTIAL_RULE1_FIELD_INVENTORY.json` cover ten raw climate features and nine Rule 1 numeric fields. A test compares them to `SELECTED_FEATURES` and `RANGES` respectively. This does not cover nested request/context fields, engineered inputs, all rule versions, disease or six journeys and is expressly not a complete matrix. |
| FC-02 | **PARTIAL** | Diagnostic decisions now report separate dimensional, method, provenance, quality, scope, time, source-classification and authorization axes; unknown consumer, missing, foreign, incompatible, experimental and unverified cases remain distinct. Matching dimensions and any caller-supplied claims never grant execution. All typed evidence remains unavailable for physical/model execution. It does not yet provide the full requested consumer-specific outcome vocabulary or a separate trusted synthetic execution path. |
| FC-03 | **PARTIAL** | Existing model/merger/sensor-manager/shared-reading guards retained. `DailyIntegral` is also rejected. Existing Rule 1 and Rule 2 direct consumers demonstrably treat typed evidence as invalid/insufficient; their active integration has not been converted to a reusable explicit compatibility boundary. Legacy scalar climate inputs are labelled unverified, not physical proof. No trusted physical ingress, proof of numerical extraction resistance after losing provenance, or full soil/recommendation/flow/float/disease/Rule 5 integration is claimed. |
| FC-04 | **PARTIAL** | Climate diagnostics use underlying sources for direct source, result and simulation-result wrappers, detect same BME across indoor/outdoor temperature or RH, alignment and per-channel profile discontinuity; unstructured `Quantity` timestamp checks and DLI completeness diagnostics added. They preserve original objects and confer no authority. Full field-specific location, profile/transform history, trusted provenance and all source representations remain open; no new freshness threshold is invented. |
| FC-05 | **PARTIAL** | Existing six-journey tests pass but do not prove compatibility integration for all journeys/cases. Climate degradation now applies only to explicit known stale/unregistered climate model exceptions, not arbitrary 409/422; disease degradation only to explicit model unavailability or unregistered crop, not arbitrary 503/internal/contract failure. New tests preserve invalid MIME/version errors and independent branches. Full requested six-journey compatibility cases remain unimplemented. |
| RT-01 | **PARTIAL** | SHA-256 enforcement was added for every manifest source archive, including CPython, Node archive, bzip2, xz, libffi, GLVND and existing verified inputs. The SQLite header is independently checked. Three corrupted-archive early-failure tests pass; exhaustive mutation/replay tests for every archive and independent reconstruction remain open. |
| RT-02 | **PARTIAL** | Private-root preflight/build entry point checks prerequisites, expected local freeze, imports and selected native identities, refuses overwriting a Python/venv and reuses verified archives. Existing local runtime passed preflight. The changed build sequence has not been independently exercised on a clean host, and host system ABI and package sources remain obligations. No portable deployment claim. |

A direct attempt to add guards inside `rules/rule1_soil_analysis.py` and `rules/rule2_crop_suitability.py` triggered the existing pinned core-component integrity check: an intermediate group had **54 passed, 2 failed** (preplanting rejected the changed Rule 1 artifact). Those edits were reverted; the pinned registry/hashes were not altered. The unchanged Rule 1 and Rule 2 numeric rejection behavior is covered by new tests but is not full integration. The existing mocked climate-unavailability test was adjusted to raise the new explicit expected-unavailability subclass rather than an arbitrary 422; its original independent Rule 4 assertions remain, and a separate new test verifies generic 422 propagates. No accepted assertions were removed.

## Runtime and exception

Preflight confirmed retained CPython 3.12.12, SQLite 3.50.4 source ID `2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3`, zlib compile/runtime 1.3.1, OpenSSL 3.0.20; `_sqlite3`, zlib and OpenSSL link local builds; system libffi.so.8 and liblzma.so.5 remain host dependencies. Torch 2.11.0+cu130 / TorchVision 0.26.0+cu130 imported before TensorFlow 2.20.0, with Keras 3.13.2, OpenCV 5.1.0, CatBoost, LightGBM, XGBoost, NumPy, pandas, Ultralytics and pi-heif; CPU selected. `pip check` exited 0 before and after; the `pip freeze --all` before/after matches SHA-256 `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597` and the committed prior local baseline. The baseline itself differs from CP06 by explicitly recorded current project/test packages. The exact required CP06 baseline SHA `5315e2ed07ce6bd9cc59602a8e71a624db86890e0caf3091ac0323bc09fb198d` is retained unchanged.

Previously observed dependency-related failures are resolved **locally**. Local real-model verification is restored. Clean-host replay, deployment portability and independent reviewer/owner approval remain open. `M3-B-RUNTIME-EXCEPTION-001` remains **OPEN**; no unilateral closure recommendation.

## Final supported-runtime test evidence

Backend root. For every command allocate a separate `d=$(mktemp -d); export AGRISENCE_DB_PATH="$d/app.sqlite"`; `R=/home/user/.cache/agrisence-b32`, `P=$R/venv/bin/python`, `PYTHONPATH="$R/pytest-plugin:$PWD"`, `PYTEST_PLUGINS=cp06_torch_first` (the existing plugin only imports Torch then TorchVision), `LD_LIBRARY_PATH="$R/deps/lib:$R/deps/lib64"`, `YOLO_AUTOINSTALL=False`, `CUDA_VISIBLE_DEVICES=-1`, `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `TF_NUM_INTRAOP_THREADS=1`, `TF_NUM_INTEROP_THREADS=1`, `TF_CPP_MIN_LOG_LEVEL=2`. Commands use `--tb=short`; shell pipefail preserves pytest status. The single warning on each group is Starlette TestClient/httpx deprecation.

| Group | Collected/passed | Skipped | Warning | Pytest / wall seconds | Exit |
|---|---:|---:|---:|---:|---:|
| new compatibility + prior guards + soil/preplanting | 60 / 60 | 0 | 1 | 1.42 / 6.525 | 0 |
| exact eight former failures plus cucumber routing | 9 / 9 | 0 | 1 | 10.56 / 16.342 | 0 |
| reconstructed full Rule 3 group | 135 / 135 | 0 | 1 | 12.39 / 18.342 | 0 |
| climate/disease/model/startup/legacy journeys/new compatibility | 190 / 190 | 0 | 1 | 42.21 / 48.203 | 0 |
| B3.1 combined numerical/sensor | 603 / 603 | 0 | 1 | 31.20 / 35.739 | 0 |
| B2/persistence | 341 / 341 | 0 | 1 | 23.43 / 27.252 | 0 |
| F01/IoT | 612 / 612 | 0 | 1 | 2.11 / 6.056 | 0 |
| full `tests tests_disease` | 3188 / 3187 | 1 | 1 | 137.85 / 143.984 | 0 |

The full-suite skip remains the existing `tests_disease/test_integration_contracts.py::test_missing_ultralytics_never_silent_classifier_fallback`, skipped because Ultralytics is present; real cucumber disease inference is separately exercised. The historical 132-node Rule 3 list is unavailable; the current 135-file-selection result is not represented as identical. An intermediate full run before the last four new tests/change passed 3183 with the same skip; a later in-progress run was deliberately stopped and restarted after source/tests changed, not reported as final evidence. Final full suite covers current code.

```sh
# New guards, direct soil behavior and existing preplanting coverage
$P -m pytest -q tests/test_f02_b3_2_continuation.py tests/test_f02_b3_2_feature_compatibility.py tests/test_rule1_rule2_preplanting.py tests/test_p1_2_rule2_paths.py --tb=short
# Exact node IDs are the eight listed in M3_F_F02_B3_2_EXECUTION_CONTINUATION_EVIDENCE.md,
# plus tests/test_api_crop_routing.py::test_cucumber_crop_uses_its_own_real_ensemble_through_api.
$P -m pytest -q tests/test_f02_b3_1_sensor_math.py tests/test_f02_b_sensor_math_reference.py tests/test_light_conversion.py tests/test_sensor_modularity.py tests/test_patch_rule3_device_safety.py tests/test_p1_regression_weather_rule4_simulation.py tests/test_m3_b_feature_unit_validation.py tests/test_m3_b_rule3_end_to_end.py --tb=short
$P -m pytest -q tests/test_api_crop_routing.py tests/test_m3_b_real_models.py tests/test_m3_b_startup.py tests/test_m3_b_multipart_rule5.py tests/test_m3_b_hardware_limited_inputs.py tests/test_six_journey_contracts.py tests/test_m1_six_journey_config.py tests/test_unified_disease_phase4.py tests/test_m3_e_workflow_vent.py tests/test_f02_b3_2_feature_compatibility.py tests/test_f02_b3_2_continuation.py --tb=short
$P -m pytest -q tests/test_f02_b3_1*.py tests/test_f02_b_sensor_math_reference.py tests/test_light_conversion.py tests/test_sensor_modularity.py tests/test_patch_rule3_device_safety.py tests/test_p1_regression_weather_rule4_simulation.py tests/test_m3_b_feature_unit_validation.py --tb=short
$P -m pytest -q tests/test_f02_b2_3_r1.py tests/test_f02_b2_3_sessions.py tests/test_f02_b2_2_registry.py tests/test_f02_b2_managed_database.py tests/test_f02_b2_registry_partial.py tests/test_f02_b1_3_database.py tests/test_f02_b1_schema.py tests/test_f02_b1_preflight.py tests/test_persistence.py tests/test_api_persistence.py tests/test_m3_e_vent_persistence.py tests/test_m3_e_vent_dual_window_migration.py tests/test_m3_e_vent_cp03cb_review.py --tb=short
$P -m pytest -q tests/test_patch_iot_base.py tests/test_f01_d1_contracts.py tests/test_f01_d2_contracts.py tests/test_f01_e2a_contracts.py tests/test_f01_e2b_artifacts.py tests/test_f01_e2r1_contracts.py --tb=short
$P -m pytest -q tests tests_disease --tb=short
```

Outputs and before/after freezes and hash checks: `docs/M3/evidence/f02-b3-2-continuation/`. All 26 frozen scientific manifest checks passed before and after. Inventory V1 `41d905d8f81f2011f48cc0db6e40bb39da3c85ffdd409dd60977775b9ca52409`, V2 `8c6f3c2cca60fcd2dd66f3256aa98483d47b589431913b806a5c55bcc997adbf`, plan `46d4a1d43b287cdccc4666c593e61b896f5786874a1e6f1297a25e4a8cec3cdc`, fixture hashes `fe362152d5da8106918de2f0ad08dcecd83c26977eed50b594dcf54d8fa130d8` / `616c93acd0afdbe9b607aa45044d99b9bed9a90b534980fa99383cb6c749355c` unchanged. Original dirty checkout HEAD/status/binary-diff/untracked hashes match prior evidence; verification repeated at handoff.

```text
F02_B3_1=OWNER_ACCEPTED_BOUNDED_SIMULATION_REFERENCE
OWNER_HARDWARE_INVENTORY=UNCHANGED
SUPPORTED_LOCAL_ML_RUNTIME=RESTORED_VERIFIED_LOCALLY
CLEAN_HOST_RUNTIME_REPRODUCTION=NOT_VERIFIED
MODEL_RULE_FEATURE_MATRIX=PARTIAL
FEATURE_COMPATIBILITY_BOUNDARY=PARTIAL_FAIL_CLOSED_NO_PHYSICAL_AUTHORITY
ACTUAL_MODEL_RULE_INTEGRATION=PARTIAL
SIX_JOURNEY_COMPATIBILITY=INCOMPLETE
FC_01=PARTIAL FC_02=PARTIAL FC_03=PARTIAL FC_04=PARTIAL FC_05=PARTIAL
RT_01=PARTIAL RT_02=PARTIAL
PREVIOUS_EIGHT_ML_FAILURES=8_PASSED
CUCUMBER_ROUTING_FAILURE=PASSED
RULE3_FULL_ML_REGRESSION=135_PASSED_HISTORICAL_NODE_IDENTITY_UNVERIFIED
M3_B_RUNTIME_EXCEPTION_001=OPEN
FULL_BACKEND_REGRESSION=3187_PASSED_1_CONDITIONAL_SKIP_1_WARNING
F02_B3_2=NOT_READY
F02_B4=NOT_STARTED
PHYSICAL_ACTUATION=NOT_AUTHORIZED
MERGE=NOT_AUTHORIZED
```
