# CP05-3 — real-model HTTP verification (awaiting independent review)

Starting revision: `f8d2ca569603b40884aa6557ab17365659c15b49`.
This is focused simulation evidence, not CP06 closure or full-repository,
physical-device, model-performance, or deployment acceptance.

## Test scope

`tests/test_m3_e_real_workflow_lifecycle.py` submits six cadenced samples per
scope via `/api/v1/readings` and uses real tomato and cucumber artifacts, the
frozen Rule 3 and workflow/controller code. Server and data-buffer clocks are
frozen at the test boundary; no climate prediction is mocked. Evidence and
confirmation are synthetic fixtures, not physical observations. Both model
orders execute in one application with distinct scoped inputs, followed by a
repeat to verify model instances are retained. Each crop's workflow trace covers
an automatic open recommendation, explicit operation creation, acknowledgement,
unsafe-start rejection, start, pending, confirmation and persisted state after
reopening the simulation service. A's automatic recovery close and B's explicit
manual override/open demonstrate independent state. Unsafe manual and automatic
requests are rejected; read-only cycle evaluations do not create operations.

## Reproduced defects

Before the fix, the new tests produced **1 passed, 2 failed, exit 1**: a
cucumber-first cycle set the shared `models_loaded` flag, causing tomato to
skip loading and return HTTP 422; health also falsely listed tomato after only
cucumber was loaded. The reproducing assertions remain. Tomato initialization
now checks its own pipeline's `is_loaded` state; health lists tomato only when
its separate predictor is loaded. The any-model compatibility flag remains.

## Final focused test command

Run from `AgriSense_Unified_Integration_V2` (Torch and torchvision are imported
before TensorFlow can load):

```sh
CUDA_VISIBLE_DEVICES=-1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2 /home/user/.cache/agrisence-cp05/venv/bin/python -c 'import torch, torchvision, pytest; raise SystemExit(pytest.main(["tests/test_m3_e_real_workflow_lifecycle.py", "tests/test_m3_e_climate_cycle_vent.py", "tests/test_m3_e_workflow_vent.py", "tests/test_m3_b_rule3_end_to_end.py", "tests/test_m3_b_real_models.py::test_tomato_climate_real_pipeline_loads_and_predicts", "tests/test_m3_b_real_models.py::test_cucumber_climate_real_inference", "tests/test_api_crop_routing.py", "tests/test_api_smoke.py", "tests/test_crop_model_router.py", "tests/test_m3_e_vent_api_integration.py", "tests/test_m3_e_vent_override_api.py", "-q", "-s", "--tb=short"]))'
```

Result: **176 passed, 1 warning, exit 0**. TensorFlow also logged a CUDA
initialization error while GPU visibility was disabled; CPU inference completed.
No full suite was run.

## Real inference traces

At `2026-04-10T12:00:00Z` using separate six-reading synthetic input scopes:

| Crop | Current T / RH | Predicted T / RH | Other | Rule 3 temperature |
|---|---|---|---|---|
| Tomato | 30.5 °C / 70% | 30.5 °C / 69.04771937131882% | CatBoost diagnostic 29.295725761665516 °C; temperature uses persistence fallback | high |
| Cucumber | 31.5 °C / 70% | 31.26356255513383 °C / 69.12933523737706% | native ensemble | high |

The traces were identical in both crop orders. At recovery, tomato predicted
25.5 °C / 69.5422373533249% RH and cucumber predicted
25.572513391857143 °C / 70.00157487688517% RH. Both received
`recommend_close` on A; after confirmation both A and B were closed. After a
separate manual B operation A remained closed and B was simulated open.
Predictions remain advisory; evidence gates the movement recommendation.

## Open limitations

The isolated runtime is disposable and not a reproducible deployment. Existing
OpenCV `libGL.so.1` and `M3-B-RUNTIME-EXCEPTION-001`, SQLite/zlib header versus
runtime compatibility, `cucumber-strict`, trusted-timezone exclusion and
broader inherited acceptance obligations remain open. No disease real-model
rerun or full suite was claimed by this verification. No physical actuation,
threshold or dependency changes, retraining, PR, or merge was performed.
