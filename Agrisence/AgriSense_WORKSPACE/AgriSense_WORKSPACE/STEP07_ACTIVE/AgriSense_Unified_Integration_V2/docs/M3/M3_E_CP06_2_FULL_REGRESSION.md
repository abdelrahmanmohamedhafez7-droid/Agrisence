# CP06-2 — full repository regression evidence

## Result and scope

Tested SHA **`cddb1e5a6eac2ef53b4ba66297ce23f3b378b3c7`**, branch `arena/39adb68d-agrisence`, clean separate checkout. The evidence-only commit containing this report has that tested SHA as its parent. The complete `tests tests_disease` suite was executed **once**, without test-module exclusions or test-selection flags: **1745 passed, 1 skipped, 1 warning, 0 failures, exit 0**, 75.59s. Combined raw stdout/stderr: `evidence/cp06-2/full-pytest.txt`, SHA-256 `5173fafd80f9373a2bd6e703e4eff225b5f8450bc2fe7198f07f52ec84f01e9a`; the captured pytest exit code is `evidence/cp06-2/full-pytest-exit.txt`.

The existing conditional skip is `tests_disease/test_integration_contracts.py::test_missing_ultralytics_never_silent_classifier_fallback`: its unchanged test source skips when ultralytics is installed and directs testing the full cucumber model separately. It was not introduced or configured by this run; the absent-ultralytics branch was therefore **not** exercised here. The real cucumber disease inference and both-crop disease endpoint tests passed. The previously failing controller-routing test, historical strict cucumber Rule 3 test, all 15 trusted-timezone tests and both clean-subprocess climate/disease startup orders passed. No model or assertion was replaced for this run; tests use their existing fixtures and mocks alongside real-model tests. The warning is Starlette's `httpx` deprecation warning.

To identify individual outcomes from pytest's `-q` progress dots, a separate **collection-only** audit (no tests executed) enumerated 1746 node IDs in the same environment. `evidence/cp06-2/collection-only.txt` records their order, and `progress-audit.txt` maps the single run's progress characters to that order. The latter also records the skip and selected required tests. Collection exit 0 is recorded in `collection-exit.txt`. No additional full execution was performed.

This is a software regression result for the recorded ephemeral environment, **not final M3-E, owner, deployment, scientific or hardware acceptance**. Stop for independent review and owner acceptance.

## Runtime and exact commands

Preflight confirmed Python 3.12.12, torch 2.11.0+cu130, torchvision 0.26.0+cu130, TensorFlow 2.20.0, ultralytics 8.4.192, opencv-python 5.1.0.95 (`cv2` 5.1.0), pi-heif 1.4.0, Pillow 13.0.0, NumPy 2.1.3 and pytest 9.2.0. CUDA was unavailable and GPU visibility disabled. SQLite runtime 3.50.4 and the CP06-R1 matching header share source ID `2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3`; zlib compile/runtime was 1.3.1/1.3.1 with the local library path. OpenSSL 3.0.20. `cv2` imported and `pip check` returned `No broken requirements found` before and after. Preflight output and pip-check outputs are in the evidence directory.

The `pip freeze --all` inventory before the run was identical to CP06-R1's ending inventory. Inventories before and after this run and the collection audit were byte-identical, SHA-256 **`5315e2ed07ce6bd9cc59602a8e71a624db86890e0caf3091ac0323bc09fb198d`** each; both are recorded in the evidence directory. This verifies distribution/version inventories, not all files in the environment. The supported `YOLO_AUTOINSTALL=False` was confirmed false inside ultralytics before testing; it is inherited by subprocesses. Required pi-heif was provisioned before CP06-R1 tests, not dynamically installed in this run. The local library path is necessary to avoid the earlier OpenCV-first system-zlib mismatch.

From `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2` in the clean checkout:

```bash
C=/home/user/.cache/agrisence-cp06/checkout
R=/home/user/.cache/agrisence-cp06
P=/home/user/.cache/agrisence-cp05/venv/bin/python
"$P" -m pip freeze --all > "$R/cp06-2-freeze-before.txt"
"$P" -m pip check
export PYTHONPATH="$R/pytest-plugin:$PWD" PYTEST_PLUGINS=cp06_torch_first LD_LIBRARY_PATH=/home/user/.cache/agrisence-cp05/deps/lib YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2
unset PYTEST_ADDOPTS PYTEST_DEBUG PYTEST_CURRENT_TEST
set -o pipefail
/home/user/.cache/agrisence-cp05/venv/bin/python -m pytest tests tests_disease -q --tb=short 2>&1 | tee "$R/cp06-2-full-pytest.txt"
rc=${PIPESTATUS[0]}
printf '%s\n' "$rc" > "$R/cp06-2-full-pytest.exit"
# Separate collection-only audit, not another test execution:
"$P" -m pytest tests tests_disease --collect-only -q > "$R/cp06-2-collection.txt" 2>&1
"$P" -m pip freeze --all > "$R/cp06-2-freeze-after.txt"
cmp "$R/cp06-2-freeze-before.txt" "$R/cp06-2-freeze-after.txt"
"$P" -m pip check
```

The external plugin `$R/pytest-plugin/cp06_torch_first.py` is exactly a docstring followed by `import torch` and `import torchvision`; it has no pytest hooks, mocks or selection logic. It preserves the established Torch-before-TensorFlow order before pytest collection. The full-suite exit was captured from pytest's `PIPESTATUS[0]`, not `tee`. All runtime settings match CP06-R1; no tracked dependency declarations changed. The clone, venv, plugin and system/local libraries remain temporary and do not establish a portable deployment.

## Integrity and historical references

Before and after execution, all 26 tracked files under `artifacts/`, `models/tomato/v1/` and `models/cucumber/v1/` matched `evidence/cp06-1/scientific-artifacts.sha256`. The frozen inventory, plan and migration fixtures matched their expected SHA-256 values:

- Inventory V1: `41d905d8f81f2011f48cc0db6e40bb39da3c85ffdd409dd60977775b9ca52409`
- Plan V3: `46d4a1d43b287cdccc4666c593e61b896f5786874a1e6f1297a25e4a8cec3cdc`
- Moving fixture: `fe362152d5da8106918de2f0ad08dcecd83c26977eed50b594dcf54d8fa130d8`
- Awaiting fixture: `616c93acd0afdbe9b607aa45044d99b9bed9a90b534980fa99383cb6c749355c`

The clean clone had no tracked changes after testing and before evidence creation. Before and after testing, remote `arena/m3-e-ventilation-simulation` remained `fb77eb64c9ed0a7b7c25fb7b9a27614098ae57bd` and `arena/38ada4cb-agrisence` remained `a7393fbbf0e1d61daf8b308d69836b8fe2d71b92`; PR #6 remained OPEN/DRAFT at `fb77eb64`. The original dirty checkout stayed at `fb77eb64` and its status, binary diff and untracked-manifest fingerprints remained unchanged (`4c16af75…`, `773cd583…`, `13b4cfcc…`). The complete post-run output is `evidence/cp06-2/integrity-and-refs.txt`. Only this session's working branch is advanced by the evidence commit.

The earlier M3-B runtime exception and reproducible-deployment/physical-commissioning obligations are not closed by this single temporary-environment run. No implementation change, M3-F work, retraining, physical actuation, PR creation or merge was performed. Independent review and owner acceptance remain required.
