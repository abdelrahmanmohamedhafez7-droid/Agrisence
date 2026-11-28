# F02-B3.2 consumer integration continuation — NOT READY

Start `319c529e17e3c3f22f289df2f10dc61cc318c038`, branch `arena/39adb68d-agrisence`. B3.1 `4d7d5c9dac8763d3fefc293c66b0040f2cd7a582` remains an ancestor and owner-accepted only in bounded simulation/reference scope. No protected science or component registry modifications, new rule registration, physical eligibility or B4 work. This is partial executable progress; no acceptance candidate.

## Actual invocation map and changes

| Path | Actual component selection and coverage |
|---|---|
| Preplanting Rule 1 | `services.preplanting_service.analyze_soil` → compatibility traversal → `core_component_registry.invoke('rule1')` → selected `team_v1_2_4`, verified hash, validated result. `evaluate_preplanting` also checks soil before preprocessing. |
| Preplanting Rule 2 | `services.preplanting_service.evaluate_crops` → same guard → registry `invoke('rule2')` → active `rule2_comprehensive_v3` plugin, which forwards to `rules.rule2_comprehensive.evaluate_crops`, including season/region context. Built-in Rule 2 and v2 remain registered inactive/rollback. No selection or hash changes. |
| Greenhouse backend | `rules.backend_adapter.evaluate_request` checks typed evidence before parsing/conversion; its `analyze_soil`, `assess_greenhouse`, and `greenhouse_irrigation_decision` wrappers check again before existing verified Rule 1, 3 and 4 invocation. No calculation changed. |
| Monitoring soil | `api.unified_workflow._result` deliberately retains the prior fixed direct Rule 1 function call (not registry selection); guards the payload before calling. Typed soil evidence produces `input_evidence_unavailable`, skips soil and nutrition, and does not suppress unrelated independent Rule 4/disease status. Monitoring does not rerun Rule 2. |
| Independent irrigation | `api.unified_workflow._independent_rule4` checks before conversions, simulation or `invoke('rule4')`. Its existing caller converts evidence rejection to insufficient data, without pump command. Open-field simulation selection remains unchanged. Other direct `services.rule4_simulation` and `services.vent_controller` entry paths are not comprehensively integrated. |
| Climate | Existing merger, sensor manager, data validator and climate-window diagnostics remain. Scalar cycle outputs are marked unverified. Full consumer-specific derivation/model authority integration remains open. |
| Disease/Rule 5 | Existing API validates crop/version, MIME, decode, model prediction and guidance separately. `agrisense.rules_bridge.evaluate_disease_prediction` now rejects typed evidence in prediction/humidity before Rule 5 and labels its scalar inputs unverified; real disease model preprocessing/output behavior is unchanged. Complete image/preprocessing/fusion compatibility decisions are not yet implemented. |

`guard_consumer_evidence` walks dictionaries, lists, tuples and existing `rules.common.Reading`/`Result` carriers; a typed B3.1 object yields an `EvidenceNotEligible` with a path and an independent `CompatibilityDecision` retaining the **same object**, not a converted numeric value. It never authenticates source claims or authorizes execution. Its map covers only known field names/positions; unknown paths remain unknown. This is not resistance to arbitrary malicious Python, arbitrary custom object wrappers or provenance deliberately stripped into a scalar. Existing legacy numeric behavior is maintained, with explicit `legacy_scalar_unverified`, no physical model eligibility and no actuator authorization in workflow/preplanting/backend outputs. These labels do not turn legacy scalar regression into a trusted sensor ingress path.

A failure-injection test uses a temporary corrupted registry copy: scalar Rule 1 invocation fails genuine integrity verification; a typed input is rejected before that invocation. It does not mock or bypass the registry. Active v3 is exercised through real registry loading. All six legacy journeys have new compatibility-label tests; all four preplanting journeys reject typed soil evidence, and both monitoring journeys preserve unrelated components when typed soil is rejected. Additional Rule 3/4, Rule 5, irrigation and archive checks run against actual adapters. This is not complete six-journey matrix coverage.

## Remaining obligations and status

| Item | Disposition |
|---|---|
| FC-01 | **PARTIAL**. Existing partial climate/Rule 1 inventories are not the required full field-level matrix. Active v3 inputs, all derived features, nested temporal/method contracts, other rule consumers, disease and workflows still need exhaustive executable coverage. |
| FC-02 | **PARTIAL**. Existing dimensional/method/source/quality/scope/time axes are used in real callers, but some consumer mappings and explicit outcomes remain missing; no trusted synthetic-vs-physical path. |
| FC-03 | **PARTIAL**. Preplanting, greenhouse backend, monitoring soil, independent irrigation and Rule 5 entry checks are integrated as above. Direct alternate rule/vent/simulation/model paths and full field-level assessments need integration; current typed inputs fail closed rather than granting execution. |
| FC-04 | **PARTIAL**. Prior wrapper, cadence, timestamp, same-BME and profile checks preserved; consumer-level location and provenance continuity are not completely implemented. No invented freshness policy. |
| FC-05 | **PARTIAL**. New six scalar-journey and typed-soil integration tests exist, but not all required missing/incompatible/experimental/model-degraded cases are covered end-to-end with a complete matrix. |
| RT-01 | **ARCHIVE_CHECKS_EXERCISED; independent build unverified**. All 11 recorded source digests matched local archives. Parameterized tests corrupt each named toy archive in isolated temporary script copies, verify approved digest literals, and assert rejection before extraction/compilation. Extracted SQLite header matched and its modified private copy failed the digest check. |
| RT-02 | **PARTIAL**. Existing runtime preflight passed, CPU/Torch-first pytest setup is documented in the runtime manifest. A separate clean-host rebuild of the hardened scripts was not performed; portability and owner/reviewer approval remain open. |

The absence of complete integration is **not** attributed to component integrity as an external blocker: the adapter-level route exists and is now partially implemented. Remaining work is the field-by-field consumer mapping, actual compatibility decisions and complete integration/tests described above. No in-place protected component edit, registry re-pin, alternate registry or skipped scientific calculation is proposed. Fixed owner hardware is unchanged; B3.1 synthetic evidence remains non-model-eligible.

## Local supported-runtime verification

Retained Python 3.12.12 preflight and actual ML imports passed; `pip check` clean before/after, unchanged package freeze SHA `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`. No rebuild. `M3-B-RUNTIME-EXCEPTION-001` stays **OPEN**: local prior failures are resolved, but clean-host reproduction, deployment portability and independent/owner disposition are not established.

From backend root, use `R=/home/user/.cache/agrisence-b32; P=$R/venv/bin/python`, `PYTHONPATH="$R/pytest-plugin:$PWD"`, `PYTEST_PLUGINS=cp06_torch_first`, `LD_LIBRARY_PATH="$R/deps/lib:$R/deps/lib64"`, `YOLO_AUTOINSTALL=False`, `CUDA_VISIBLE_DEVICES=-1`, `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `TF_NUM_INTRAOP_THREADS=1`, `TF_NUM_INTEROP_THREADS=1`, `TF_CPP_MIN_LOG_LEVEL=2`. The plugin only imports Torch then TorchVision. Each invocation used a separate `d=$(mktemp -d); export AGRISENCE_DB_PATH="$d/app.sqlite"`. Shell `time` wall durations, pipefail/actual pytest exit preserved; all lines below **exit 0** and each has the same one Starlette TestClient/httpx deprecation warning.

| Test group | Collected / passed | Skips | pytest / wall seconds |
|---|---:|---:|---:|
| adapters, prior guards, soil, six journeys and disease | 124 / 124 | 0 | 2.76 / 7.383 |
| exact eight old failures plus cucumber routing | 9 / 9 | 0 | 9.59 / 14.292 |
| reconstructed Rule 3 group plus cucumber routing | 136 / 136 | 0 | 12.09 / 17.750 |
| real climate/disease, startup/import order, workflows | 146 / 146 | 0 | 41.73 / 47.366 |
| B3.1 numerical/sensor | 603 / 603 | 0 | 30.37 / 34.689 |
| B2/persistence | 341 / 341 | 0 | 26.68 / 30.728 |
| F01/IoT | 612 / 612 | 0 | 2.08 / 5.803 |
| full `tests tests_disease` | 3220 / 3219 | 1 | 134.26 / 141.253 |

The existing full-suite skip is `tests_disease/test_integration_contracts.py::test_missing_ultralytics_never_silent_classifier_fallback`, conditional on Ultralytics being installed; real cucumber disease inference is separately tested. The historical 132-node Rule 3 list is unavailable; 135 reconstructed cases plus routing are not claimed identical to that historical selection. Exact eight node IDs are preserved in `M3_F_F02_B3_2_EXECUTION_CONTINUATION_EVIDENCE.md`.

```sh
$P -m pytest -q tests/test_f02_b3_2_consumer_adapters.py tests/test_f02_b3_2_continuation.py tests/test_f02_b3_2_feature_compatibility.py tests/test_rule1_rule2_preplanting.py tests/test_p1_2_rule2_paths.py tests/test_six_journey_contracts.py tests/test_unified_disease_phase4.py --tb=short
# Exact eight former Rule 3 nodes (see linked previous evidence) and the cucumber routing node were run together.
$P -m pytest -q tests/test_f02_b3_1_sensor_math.py tests/test_f02_b_sensor_math_reference.py tests/test_light_conversion.py tests/test_sensor_modularity.py tests/test_patch_rule3_device_safety.py tests/test_p1_regression_weather_rule4_simulation.py tests/test_m3_b_feature_unit_validation.py tests/test_m3_b_rule3_end_to_end.py tests/test_api_crop_routing.py::test_cucumber_crop_uses_its_own_real_ensemble_through_api --tb=short
$P -m pytest -q tests/test_m3_b_real_models.py tests/test_m3_b_startup.py tests/test_m3_b_multipart_rule5.py tests/test_m3_b_hardware_limited_inputs.py tests/test_api_crop_routing.py tests/test_six_journey_contracts.py tests/test_m1_six_journey_config.py tests/test_unified_disease_phase4.py tests/test_m3_e_workflow_vent.py --tb=short
$P -m pytest -q tests/test_f02_b3_1*.py tests/test_f02_b_sensor_math_reference.py tests/test_light_conversion.py tests/test_sensor_modularity.py tests/test_patch_rule3_device_safety.py tests/test_p1_regression_weather_rule4_simulation.py tests/test_m3_b_feature_unit_validation.py --tb=short
$P -m pytest -q tests/test_f02_b2_3_r1.py tests/test_f02_b2_3_sessions.py tests/test_f02_b2_2_registry.py tests/test_f02_b2_managed_database.py tests/test_f02_b2_registry_partial.py tests/test_f02_b1_3_database.py tests/test_f02_b1_schema.py tests/test_f02_b1_preflight.py tests/test_persistence.py tests/test_api_persistence.py tests/test_m3_e_vent_persistence.py tests/test_m3_e_vent_dual_window_migration.py tests/test_m3_e_vent_cp03cb_review.py --tb=short
$P -m pytest -q tests/test_patch_iot_base.py tests/test_f01_d1_contracts.py tests/test_f01_d2_contracts.py tests/test_f01_e2a_contracts.py tests/test_f01_e2b_artifacts.py tests/test_f01_e2r1_contracts.py --tb=short
$P -m pytest -q tests tests_disease --tb=short
```

Raw summaries and before/after freeze, 26 science and all six registered active/inactive component SHA checks are in `docs/M3/evidence/f02-b3-2-consumer-integration/`. Registry SHA `f3e2ebe7ea5e1e6d58ebfa6b4df7a07373480fc124594815f32f9635026c891b`, downstream Rule 2 implementation SHA `594dbeba6ebc4591616bb15a271072e49c38e413b2cf907fbfba7219f78c565b`, inventory V2 SHA `8c6f3c2cca60fcd2dd66f3256aa98483d47b589431913b806a5c55bcc997adbf` unchanged. The original dirty checkout fingerprints are checked at handoff.

```text
F02_B3_1=OWNER_ACCEPTED_BOUNDED_SIMULATION_REFERENCE
OWNER_HARDWARE_INVENTORY=UNCHANGED
CORE_COMPONENT_INTEGRITY=PRESERVED
ACTIVE_COMPONENT_SELECTIONS=UNCHANGED
RULE1_RULE2_ADAPTER_INTEGRATION=PARTIAL
RULE3_RULE4_ADAPTER_INTEGRATION=PARTIAL
CLIMATE_MODEL_COMPATIBILITY=PARTIAL
DISEASE_RULE5_COMPATIBILITY=PARTIAL
MODEL_RULE_FEATURE_MATRIX=INCOMPLETE
FEATURE_COMPATIBILITY_BOUNDARY=PARTIAL_FAIL_CLOSED
SIX_JOURNEY_COMPATIBILITY=PARTIAL
FC_01=PARTIAL FC_02=PARTIAL FC_03=PARTIAL FC_04=PARTIAL FC_05=PARTIAL
RT_01=ARCHIVE_CHECKS_EXERCISED RT_02=PARTIAL_CLEAN_HOST_UNVERIFIED
SUPPORTED_LOCAL_ML_RUNTIME=RESTORED_VERIFIED_LOCALLY
CLEAN_HOST_RUNTIME_REPRODUCTION=NOT_VERIFIED
M3_B_RUNTIME_EXCEPTION_001=OPEN
FULL_BACKEND_REGRESSION=3219_PASSED_1_CONDITIONAL_SKIP_1_WARNING
F02_B3_2=NOT_READY
F02_B4=NOT_STARTED
PHYSICAL_ACTUATION=NOT_AUTHORIZED
MERGE=NOT_AUTHORIZED
```
