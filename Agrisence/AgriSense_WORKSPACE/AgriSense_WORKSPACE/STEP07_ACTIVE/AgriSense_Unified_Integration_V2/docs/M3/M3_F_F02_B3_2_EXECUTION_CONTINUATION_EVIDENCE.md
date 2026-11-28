# F02-B3.2 execution continuation — partial, not acceptance

Starting branch `arena/39adb68d-agrisence`, parent `92d6cd8c24f8717da3f8f3afc881e1b2e9ed9cc2`, B3.1 owner-accepted `4d7d5c9dac8763d3fefc293c66b0040f2cd7a582` ancestor. Tests below run against the current partial implementation, not just the parent. No B4, real ingestion, calibration, physical actuation, artifact/threshold/dataset modifications, or owner hardware changes. Previous NOT READY evidence remains intact.

## Track A — local restored verification only

Private Linux x86-64 CPython 3.12.12 source-build, FTS-enabled SQLite 3.50.4 source ID `2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3`, zlib compile/runtime 1.3.1, OpenSSL 3.0.20, system libffi.so.8/liblzma.so.5 and genuine GLVND (`libGL.so.1` linked to the local libGLX and libGLdispatch); FTS3/FTS5/RTree compile flags set, FTS4 table creation passed. `_sqlite3` and `zlib` linked to private libraries, `_ssl` to private libssl/libcrypto. Static bzip2 is compiled into Python module. Fresh processes imported cv2 before sqlite/zlib and sqlite/zlib before cv2: both retained matching zlib 1.3.1 and SQLite source ID. Tested with OpenCV 5.1.0, Torch 2.11.0+cu130, TorchVision 0.26.0+cu130, TensorFlow 2.20.0, Keras 3.13.2, CatBoost 1.2.8, LightGBM 4.6.0, XGBoost 3.1.3, NumPy 2.1.3, pandas 2.2.3, Ultralytics 8.4.192, pi-heif 1.4.0, with CUDA unavailable and `YOLO_AUTOINSTALL=False` verified. Real-model and subprocess import-order tests below ran with CPU/thread settings, Torch-before-TensorFlow pytest bootstrap. `pip check`: no broken requirements, exit 0; only `opencv-python` provides cv2 (not competing headless). The current freeze before and after tests is identical, SHA-256 `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`; CP06 freeze SHA `5315e2ed07ce6bd9cc59602a8e71a624db86890e0caf3091ac0323bc09fb198d` is used as constraints. Current resolved freeze adds `rfc8785`, `jsonschema`, `attrs`, `jsonschema-specifications`, `referencing` and `rpds-py` relative to CP06. See checked-in freeze and `M3_F_F02_B3_2_RUNTIME_BUILD_COMMAND_MANIFEST.md` for exact commands, source hashes, host requirements and incomplete portability.

`M3-B-RUNTIME-EXCEPTION-001` remains **OPEN**: this is not an independently repeated clean-host build or a portable deployment record; exception closure also needs reviewer and owner approval. The historical runtime-failure evidence remains unaltered.

## Track B — what actually executes and what does not

`preprocessing/feature_compatibility.py` implements conservative candidate and climate-window metadata assessments that preserve the original evidence and report dimension, method, quality, scope, cadence, time and same-BME limitations where visible. It reports all B3.1 objects unavailable and never authorizes physical inference or actuation. Guards in merger, sensor manager, model data validator and shared rule-reading validation reject those evidence objects rather than allowing their use as scalar authority. Legacy scalar climate cycle output is labelled `legacy_scalar_unverified`; this does **not** disable the pre-existing legacy scalar model path and is not trusted sensor ingress. Workflow handling preserves independent irrigation and optional disease when climate cycle reports 409/422 and returns unassessed ventilation; disease 503 or an unregistered crop no longer suppresses unrelated monitoring. Existing registered-crop 415/422 error behavior is preserved; unregistered crop image validity is explicitly not established.

**Still missing:** a complete field-level machine-readable model/rule feature matrix (the new 14-signature JSON is explicitly incomplete); comprehensive exact/missing/incompatible/unknown/uncommissioned/experimental/invalid/synthetic-only/degraded decision states; trusted synthetic-vs-future-ingress authority and end-to-end evidence-bearing adapters; all actual soil/recommendation, Rules 1–5 and disease consumers and six journeys proven against that matrix; complete adversarial compatibility integration tests. Caller-constructed dataclasses and Booleans grant no authority. Tests of current legacy behavior do not prove physical compatibility, model training semantics or complete journey readiness. No numerical imputation or physical eligibility is claimed.

## Verification commands and outputs

All commands from backend root, with a separate `d=$(mktemp -d); export AGRISENCE_DB_PATH="$d/app.sqlite"` per invocation. Variables and bootstrap:

```sh
R=/home/user/.cache/agrisence-b32
export PYTHONPATH="$R/pytest-plugin:$PWD" PYTEST_PLUGINS=cp06_torch_first
export LD_LIBRARY_PATH="$R/deps/lib:$R/deps/lib64" YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2
P="$R/venv/bin/python"
# cp06_torch_first.py is only a docstring, `import torch`, `import torchvision`; no hooks.
```

1. Exact original eight failed Rule 3 node IDs from `M3_F_F02_B3_1_R1_MATHEMATICS_CLOSURE_EVIDENCE.md` plus the failed cucumber routing node, all passed: **9 passed, 1 warning, 0 skipped, exit 0**, pytest 10.87s, wall 16.921s. Command:

```sh
"$P" -m pytest -q \
 tests/test_m3_b_rule3_end_to_end.py::test_rule3_tomato_end_to_end_strict \
 tests/test_m3_b_rule3_end_to_end.py::test_rule3_cucumber_end_to_end_strict \
 'tests/test_m3_b_rule3_end_to_end.py::test_rule3_workflow_evaluate_entry_point[tomato]' \
 'tests/test_m3_b_rule3_end_to_end.py::test_rule3_workflow_evaluate_entry_point[cucumber]' \
 tests/test_m3_b_rule3_end_to_end.py::test_rule3_farm_plot_isolation_workflow \
 tests/test_m3_b_rule3_end_to_end.py::test_rule3_with_ppfd_series_complete_dli \
 tests/test_m3_b_rule3_end_to_end.py::test_rule3_positive_cooling_branch_proposed_action_present_non_executable \
 tests/test_m3_b_rule3_end_to_end.py::test_rule3_disabled_control_never_executable_even_when_device_ready \
 tests/test_api_crop_routing.py::test_cucumber_crop_uses_its_own_real_ensemble_through_api --tb=short
```

2. Reconstructed historical full Rule 3 group: **135 passed, 1 warning, 0 skipped, exit 0**, pytest 10.89s, wall 16.481s. The originally recorded count was 132 (124 passed + 8 failed). Historical exact collected node list is unavailable, so no assertion of node-for-node equality is made. The whole current Rule 3 end-to-end file and all files listed in the historical command are included.

```sh
"$P" -m pytest -q tests/test_f02_b3_1_sensor_math.py tests/test_f02_b_sensor_math_reference.py tests/test_light_conversion.py tests/test_sensor_modularity.py tests/test_patch_rule3_device_safety.py tests/test_p1_regression_weather_rule4_simulation.py tests/test_m3_b_feature_unit_validation.py tests/test_m3_b_rule3_end_to_end.py --tb=short
```

3. Model, disease, startup, original routing, six-journey configuration/contracts, new compatibility and workflow tests: **173 passed, 1 warning, 0 skipped, exit 0**, pytest 36.78s, wall 42.503s. This includes actual frozen tomato/cucumber climate and disease inference, real API inference and clean subprocess import-order tests. It does not establish complete B3.2 integration.

```sh
"$P" -m pytest -q tests/test_m3_b_real_models.py tests/test_m3_b_startup.py tests/test_m3_b_multipart_rule5.py tests/test_m3_b_hardware_limited_inputs.py tests/test_api_crop_routing.py tests/test_six_journey_contracts.py tests/test_m1_six_journey_config.py tests/test_f02_b3_2_feature_compatibility.py tests/test_unified_disease_phase4.py tests/test_m3_e_workflow_vent.py --tb=short
```

4. Full current backend suite, including all numerical/sensor, B2/persistence, F01/IoT, model/rule/workflow and new tests: **3170 passed, 1 skipped, 1 warning, exit 0**, pytest 141.33s, wall 147.633s:

```sh
"$P" -m pytest -q tests tests_disease --tb=short
```

The skip is the existing `tests_disease/test_integration_contracts.py::test_missing_ultralytics_never_silent_classifier_fallback`, conditional because Ultralytics is installed; full cucumber real inference passed separately. The warning in all four runs is the pre-existing Starlette TestClient/httpx deprecation. No tests were altered to weaken, replace or skip failures. Raw pytest summaries and two freeze snapshots are in `evidence/f02-b3-2-execution/`.

A separate diagnostic-only Python 3.11 run of numerical/sensor **603 passed**, B2/persistence **341 passed**, F01/IoT **612 passed**, one warning each, exits 0, but these are superseded for the current implementation by inclusion in the 3.12 full suite. Diagnostic-only runs had missing ML dependencies and earlier failures; see prior notes rather than presenting them as green supported-runtime evidence.

## Integrity and scope

`sha256sum -c docs/M3/evidence/cp06-1/scientific-artifacts.sha256` reported all 26 OK before and after tests; output snapshots are checked in, actual expected per-file hashes are in the existing manifest. Plan V3 `46d4a1d43b287cdccc4666c593e61b896f5786874a1e6f1297a25e4a8cec3cdc`, inventory V1 `41d905d8f81f2011f48cc0db6e40bb39da3c85ffdd409dd60977775b9ca52409`, V2 `8c6f3c2cca60fcd2dd66f3256aa98483d47b589431913b806a5c55bcc997adbf`, moving fixture `fe362152d5da8106918de2f0ad08dcecd83c26977eed50b594dcf54d8fa130d8`, awaiting fixture `616c93acd0afdbe9b607aa45044d99b9bed9a90b534980fa99383cb6c749355c` unchanged. Original dirty checkout HEAD `fb77eb64c9ed0a7b7c25fb7b9a27614098ae57bd`, NUL status hash `4c16af753b11c316510bbcf387737aa260eabb4b7aed36ab3bb4a51bdfdfdff2`, binary diff hash `773cd58332c01f0d1955c5c90375eda24dd2f0f9714cb1c2ef85962e6b7472fd`, and untracked manifest `13b4cfccaf32f98be15f5accc9ab655737b0bb69a2fa411778de9d80494a6c71` unchanged.

```text
F02_B3_1=OWNER_ACCEPTED_BOUNDED_SIMULATION_REFERENCE
F02_B3_2=NOT_READY
TRACK_A=LOCAL_RESTORED_VERIFICATION_PORTABILITY_AND_APPROVAL_OPEN
TRACK_B=PARTIAL_EXECUTABLE_PROGRESS_NOT_COMPLETE
M3-B-RUNTIME-EXCEPTION-001=OPEN
OWNER_HARDWARE_INVENTORY=UNCHANGED
F02_B4=NOT_STARTED
```
