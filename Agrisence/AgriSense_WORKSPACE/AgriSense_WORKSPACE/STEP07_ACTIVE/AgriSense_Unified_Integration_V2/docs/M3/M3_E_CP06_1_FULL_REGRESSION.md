# CP06-1 — full repository acceptance regression (failed; review required)

Tested revision: `54a69c118574b3ee5fb5f29bf1840759275d943b` on `arena/39adb68d-agrisence`, clean separate checkout. This evidence-only commit has the tested revision as its parent. **Not M3-E acceptance.**

## Result

One complete execution, both `tests` and `tests_disease`, without exclusion flags: **1 failed, 1744 passed, 1 skipped, 1 warning, exit 1**, in 88.20s. Raw combined stdout/stderr is `evidence/cp06-1/full-pytest.txt` (SHA-256 `338c55192b3b326e7c423da84816312fed7a2baecf8bea5478d6762291ea2419`). No required real inference was replaced for this run; existing tests include their own mocks where designed, alongside real-model tests. No tests, assertions, skips, xfails, application code, scientific artifacts or requirements were changed.

The historical real-model `tests/test_m3_b_rule3_end_to_end.py::test_rule3_cucumber_end_to_end_strict` and all 15 `tests/test_p0_1_trusted_timezone.py` tests were collected and their progress entries were passes in this execution. The sole existing conditional skip was `tests_disease/test_integration_contracts.py::test_missing_ultralytics_never_silent_classifier_fallback`: its unchanged source skips when ultralytics is installed and says to test the full cucumber model separately. The strict cucumber and trusted-timezone test-file blobs, and that conditional skip test-file blob, are identical to baseline `fb77eb64`. The two actual cucumber disease tests were separately verified in CP06-PRE and were included here. The warning is the existing Starlette `httpx` deprecation warning.

Because `-q` prints dots rather than individual passing/skip node IDs, an additional **collection-only**, non-executing audit with the same environment enumerated 1746 nodes; `evidence/cp06-1/collection-only.txt` records their order. Mapping the 1746 progress characters from the sole execution to that order identifies the first failure, the sole skip, and the 16 historical test outcomes above. The failed node independently matches the explicit pytest failure summary. The collection audit did not run the full suite again.

## Failure and proposed narrow correction — not implemented

`tests/test_api_controller_routing.py::test_rule_results_reach_correct_controllers` fails at line 51 with `AttributeError: module 'api.app' has no attribute 'ventilation_controller'` while setting up an existing capture-controller monkeypatch; it does not reach the subsequent HTTP call or routing/safety assertions. The test file is byte-identical (Git blob `3f1a2e4740479134605f4ac60a7453e89ed37e80`) at baseline, CP05-1 and tested HEAD. Baseline `fb77eb64` had `ventilation_controller = VentilationController()` and passed Rule 3 to its `evaluate` method; CP05-1 `256c1acc4d09427f08e70a0d79577ec69d00f554` removed that object/call when switching to `_cycle_ventilation` and the authoritative `evaluate_vent_decision` path. The source history identifies this as a **newly introduced compatibility/regression-test seam mismatch**, not the historical cucumber-strict failure. No baseline execution was made here, and this setup failure alone neither proves nor disproves that the new real controller routes Rule 3 correctly.

Proposed review-first correction: preserve the historical test's irrigation and ventilation Rule 4/Rule 3 routing and no-actuation assertions, but adapt its capture to the new authoritative ventilation path (ideally a forwarding spy on `evaluate_vent_decision`, exercising the real implementation and its safety behavior). Confirm the response retains the exact `source_decision` and non-execution guarantees, and retain/add coverage for actual advisory and fail-closed behavior. Investigate any further failures exposed after setup, rather than merely restoring an unused legacy object or weakening assertions. Alternatively, if the legacy module object is a supported external contract, review an adapter that delegates to the authoritative path without creating a second authority. No correction is implemented in this evidence commit.

## Runtime, invocation and reproducibility caveats

Preflight: Python 3.12.12, torch 2.11.0+cu130 (`cuda.is_available()` false), torchvision 0.26.0, TensorFlow 2.20.0, ultralytics 8.4.192, NumPy 2.1.3, pytest 9.2.0, opencv-python 5.1.0.95 (`cv2.__version__` 5.1.0), SQLite 3.50.4, OpenSSL 3.0.20, zlib compile/runtime 1.3.1/1.3.1 under the library path below. Actual `import cv2` succeeded; `python -m pip check` exited 0 (`No broken requirements found`) before and after the suite. CP06-PRE's full starting package list is `M3_E_CP06_PRE_PIP_FREEZE.txt`; the post-run list is `evidence/cp06-1/pip-freeze-after.txt`.

Important qualification to CP06-PRE: without the local `LD_LIBRARY_PATH`, importing `cv2` **before** `zlib` mapped system `/usr/lib/x86_64-linux-gnu/libz.so.1.2.13` and Python reported header/runtime 1.3.1/1.2.13. Importing zlib first had reported 1.3.1/1.3.1. With the path below, even `import cv2,zlib` reports 1.3.1/1.3.1. The earlier unconditional assertion that the mismatch does not apply was too broad; it is import-order dependent without this environment setting. The suite and its subprocesses inherited that setting; deployment portability is not established.

A second caveat: the post-run freeze differs from the CP06-PRE freeze by **`pi_heif==1.4.0`**, installed in the venv at 23:26:14 while this suite was running. No agent-initiated install was performed. Ultralytics 8.4.192's installed `utils/patches.py` patches `PIL.Image.open` and calls `check_requirements("pi-heif")` on an unidentified image; automatic installation is enabled by default. That is a plausible mechanism, but pytest's captured output does not prove the specific triggering call. Thus this execution was not fully package-immutable, despite `pip check` passing, and reproducibility remains a gate. Before any later acceptance rerun, investigate and control or explicitly provision the dependency through an approved reproducible environment; do not silently alter requirements, skip the relevant tests or rerun under a changed configuration as though this were the same execution.

From the backend directory in the clean checkout, with `R=/home/user/.cache/agrisence-cp06`, the exact execution was:

```bash
export PYTHONPATH="$R/pytest-plugin:$PWD" PYTEST_PLUGINS=cp06_torch_first LD_LIBRARY_PATH=/home/user/.cache/agrisence-cp05/deps/lib CUDA_VISIBLE_DEVICES=-1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2
unset PYTEST_ADDOPTS PYTEST_DEBUG PYTEST_CURRENT_TEST
/home/user/.cache/agrisence-cp05/venv/bin/python -m pytest tests tests_disease -q --tb=short 2>&1 | tee "$R/cp06-1-full-pytest.log"
# Captured pytest's PIPESTATUS[0] = 1, not tee's status.
```

The explicitly added pytest plugin, `$R/pytest-plugin/cp06_torch_first.py`, contained exactly:

```python
"""Ensure established model-library load order before pytest collection."""
import torch
import torchvision
```

It adds no pytest hooks, mocks, skips or assertion changes. This preserves Torch-before-TensorFlow before collection while retaining the requested `python -m pytest` invocation; real subprocess startup tests were included. The collection-only audit used the same environment and `/home/user/.cache/agrisence-cp05/venv/bin/python -m pytest tests tests_disease --collect-only -q`. Environments, source-built libraries, plugin and clean checkout are ephemeral. `M3-B-RUNTIME-EXCEPTION-001` and deployment/physical commissioning gates remain open.

## Integrity and refs

All 15 historical scientific artifact hashes listed in `M3_B_RUNTIME_REPRODUCIBILITY.md` matched before execution; all 26 tracked files under `artifacts/`, `models/tomato/v1/`, and `models/cucumber/v1/` matched the pre-run SHA-256 manifest after execution (`evidence/cp06-1/scientific-artifacts.sha256`). Inventory V1 `41d905d8f81f2011f48cc0db6e40bb39da3c85ffdd409dd60977775b9ca52409`, plan V3 `46d4a1d43b287cdccc4666c593e61b896f5786874a1e6f1297a25e4a8cec3cdc`, moving fixture `fe362152d5da8106918de2f0ad08dcecd83c26977eed50b594dcf54d8fa130d8`, awaiting fixture `616c93acd0afdbe9b607aa45044d99b9bed9a90b534980fa99383cb6c749355c` matched before and after. Clean clone had no tracked changes after the run, before writing this evidence.

Before and after execution, remote `arena/m3-e-ventilation-simulation` was `fb77eb64c9ed0a7b7c25fb7b9a27614098ae57bd`, `arena/38ada4cb-agrisence` was `a7393fbbf0e1d61daf8b308d69836b8fe2d71b92`, and PR #6 remained OPEN/DRAFT at `fb77eb64`. The original dirty checkout stayed at `fb77eb64`; its `git status --porcelain -z`, binary diff, and untracked SHA-256 manifest fingerprints remained respectively `4c16af753b11c316510bbcf387737aa260eabb4b7aed36ab3bb4a51bdfdfdff2`, `773cd58332c01f0d1955c5c90375eda24dd2f0f9714cb1c2ef85962e6b7472fd`, and `13b4cfccaf32f98be15f5accc9ab655737b0bb69a2fa411778de9d80494a6c71`. The working branch alone is advanced by the evidence commit.

No M3-F work, retraining, physical actuation, PR creation, merge, force push, or acceptance declaration. Stop for independent review.
