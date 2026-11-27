# CP06-R1 — routing regression and runtime stability

Starting tested revision `b2f79cde1ef8e8fc6d0c9faadc779f875433c616`, branch `arena/39adb68d-agrisence`, in the separate clean checkout. This commit contains the one test correction below and evidence only; the test was run on that parent plus the test-file diff in this commit. No full-suite rerun or M3-E acceptance is claimed. Stop for independent review.

## Routing regression

The CP06-1 failure was reproduced before modification: `tests/test_api_controller_routing.py::test_rule_results_reach_correct_controllers`, **1 failed, exit 1**, `AttributeError` because CP05-1 removed `api.app.ventilation_controller`; raw output `evidence/cp06-r1/routing-before.txt`.

The original test remains and its irrigation Rule 4 routing, ventilation Rule 3 routing, and irrigation/ventilation execution and global no-actuation assertions remain. It now wraps and calls the **real** `evaluate_request` to obtain a correctly structured, actual frozen Rule 3 result, replacing only the existing Rule 4 routing sentinel. It installs a forwarding spy on `api_module.evaluate_vent_decision` which calls the **real authoritative controller** and captures its inputs and actual returned decision. The test checks one call, exact Rule 3 routing, response `source_decision`, actual returned controller decision, Rule 3 targets and factors, and irrigation `source_decision`. A deterministic server clock and high-temperature input produce a valid actual Rule 3 `high` factor. With no explicit safety evidence or trusted position, it asserts a blocked real decision, false `safe_to_move`, true `safety_blocked`, no proposed/authorized movement, no eligible weather evidence, no command, and no execution. This is still the existing routing test's fake climate predictor and irrigation capture, not a real-model inference claim. Real-model regressions below exercise the real models separately. No legacy ventilation controller was restored, and no production code or tracked requirements were changed.

Corrected individual routing test: **1 passed, 1 warning, exit 0** (`evidence/cp06-r1/routing-after.txt`). Directly affected set: **212 passed, 1 warning, exit 0**, 43.13s (`evidence/cp06-r1/focused-pytest.txt`). The warning is the Starlette `httpx` deprecation warning. That set includes the real Rule 3 tomato/cucumber end-to-end module, CP05 real-model workflow lifecycle, both real cucumber disease tests, real startup subprocess tests, API and ventilation integration/unit tests, and corrupt-image tests. No test skips or xfails were added or observed in these runs.

## Runtime stability and investigation

The unexpected CP06-1 `pi_heif` install remains temporally observed but its exact original triggering test is not proven by the captured CP06-1 output. Inspection of ultralytics 8.4.192 showed that it replaces `PIL.Image.open`; when Pillow reports an unidentified image, its wrapper calls `check_requirements("pi-heif")` and then imports `pi_heif.register_heif_opener`. Auto-install defaults to enabled when `YOLO_AUTOINSTALL` is unset. A separate diagnostic process forwarded (rather than bypassed) the real requirement checker: with a corrupt upload, it observed the `pi-heif` check and plugin registration, and the application correctly rejected the upload. This demonstrates a plausible, test-relevant installation path, not conclusive attribution of the earlier event.

The supported `YOLO_AUTOINSTALL=False` setting was exported **before** importing ultralytics in every test process and inherited by subprocesses. The diagnostic verified `AUTOINSTALL is False` and that a deliberately absent requirement returns `False` rather than being installed; normal requirement validation was not disabled. Because the ultralytics image wrapper imports `pi_heif` on the corrupt-image path even with auto-install disabled, the compatible existing `pi-heif==1.4.0` was explicitly provisioned/verified before testing via the normal resolver (`pip install 'pi-heif==1.4.0'`: already satisfied; Pillow 13.0.0 satisfies its declared `>=11.1.0`). `pip check` exited 0 before and after, with no broken requirements. This is an explicit temporary-runtime dependency, not a tracked requirement or deployment fix.

`pip freeze --all` immediately before testing and after all focused tests produced byte-identical files: SHA-256 `5315e2ed07ce6bd9cc59602a8e71a624db86890e0caf3091ac0323bc09fb198d` for each; both inventories are preserved in `evidence/cp06-r1/`. This comparison checks installed distributions/versions, not arbitrary on-disk modifications. Key versions: Python 3.12.12; torch 2.11.0+cu130 (CUDA unavailable, CPU forced); torchvision 0.26.0; TensorFlow 2.20.0; ultralytics 8.4.192; opencv-python 5.1.0.95 (`cv2` 5.1.0); NumPy 2.1.3; pytest 9.2.0; pi-heif 1.4.0; Pillow 13.0.0; OpenSSL 3.0.20.

With `LD_LIBRARY_PATH=/home/user/.cache/agrisence-cp05/deps/lib`, in **fresh processes** both `import cv2, sqlite3, zlib` and `import sqlite3, zlib, cv2` succeeded. Both reported SQLite runtime 3.50.4 and source ID `2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3`, matching the installed SQLite header version and source ID, and zlib header/runtime 1.3.1/1.3.1. `cv2` imported as 5.1.0 in both. This setting addresses the earlier OpenCV-first system-zlib selection within these processes; it is not a portable deployment guarantee. The venv, local libraries and preloading plugin remain ephemeral.

## Commands and raw evidence

Executed from `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2` in the clean checkout. Bootstrap `$R/pytest-plugin/cp06_torch_first.py` is exactly `import torch` then `import torchvision` (plus a docstring); it adds no pytest hooks. It preserves Torch-before-TensorFlow during collection. The same environment is inherited by startup subprocesses.

```bash
R=/home/user/.cache/agrisence-cp06
P=/home/user/.cache/agrisence-cp05/venv/bin/python
"$P" -m pip install 'pi-heif==1.4.0'
"$P" -m pip check
"$P" -m pip freeze --all > "$R/cp06-r1-freeze-before.txt"
export PYTHONPATH="$R/pytest-plugin:$PWD" PYTEST_PLUGINS=cp06_torch_first LD_LIBRARY_PATH=/home/user/.cache/agrisence-cp05/deps/lib YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2
unset PYTEST_ADDOPTS PYTEST_DEBUG PYTEST_CURRENT_TEST
# Same command once before and once after the test correction:
"$P" -m pytest tests/test_api_controller_routing.py -q --tb=short
# Directly affected set (no whole-repository rerun):
"$P" -m pytest tests/test_api_controller_routing.py tests/test_m3_e_vent_controller.py tests/test_m3_e_climate_cycle_vent.py tests/test_m3_e_workflow_vent.py tests/test_m3_e_real_workflow_lifecycle.py tests/test_m3_b_rule3_end_to_end.py tests/test_m3_b_multipart_rule5.py tests/test_m3_b_real_models.py::test_cucumber_disease_real_inference_real_weights tests/test_m3_b_real_models.py::test_disease_endpoint_real_end_to_end_both_crops tests/test_m3_b_real_models.py::test_disease_endpoint_rejects_corrupt_image_422 tests/test_m3_b_startup.py tests_disease/test_integration_contracts.py::test_reject_corrupt_image tests/test_api_smoke.py tests/test_api_persistence.py -q --tb=short
"$P" -m pip freeze --all > "$R/cp06-r1-freeze-after.txt"
cmp "$R/cp06-r1-freeze-before.txt" "$R/cp06-r1-freeze-after.txt"
"$P" -m pip check
```

The pytest invocations piped combined stdout/stderr to `tee` with `set -o pipefail`; exit codes were captured from `PIPESTATUS[0]`, not `tee`. The local zlib/SQLite probes were run before tests exactly as:

```bash
for order in 'import cv2, sqlite3, zlib' 'import sqlite3, zlib, cv2'; do
  LD_LIBRARY_PATH=/home/user/.cache/agrisence-cp05/deps/lib "$P" -c "$order; print('ORDER: $order'); print('cv2',cv2.__version__,'sqlite',sqlite3.sqlite_version,sqlite3.connect(':memory:').execute('select sqlite_source_id()').fetchone()[0],'zlib',zlib.ZLIB_VERSION,zlib.ZLIB_RUNTIME_VERSION); assert sqlite3.sqlite_version=='3.50.4'; assert zlib.ZLIB_VERSION==zlib.ZLIB_RUNTIME_VERSION=='1.3.1'"
done
```

The runtime diagnostic used the environment above (without needing `PYTEST_PLUGINS`) and this exact script; its output is `evidence/cp06-r1/runtime-probe.txt`. The recording spy forwarded to the unmodified checker and was used **only in this diagnostic process**, not any real-model test.

```bash
"$P" - <<'PYCODE'
import io
import importlib.metadata as metadata
import torch, torchvision
import ultralytics
from ultralytics.utils import AUTOINSTALL
from ultralytics.utils import checks, patches
from agrisense.images import read_upload, InvalidImage
print('AUTOINSTALL', AUTOINSTALL, 'pi_heif', metadata.version('pi-heif'))
assert AUTOINSTALL is False
orig = checks.check_requirements
seen=[]
def spy(*a, **kw):
    seen.append(a[0])
    return orig(*a, **kw)
checks.check_requirements=spy
try:
    read_upload(b'not-an-image')
except InvalidImage:
    print('invalid upload correctly rejected')
else:
    raise AssertionError('invalid upload accepted')
print('forwarded requirement checks', seen, 'plugin registered', patches._pil_plugins_registered)
assert 'pi-heif' in seen and patches._pil_plugins_registered
checks.check_requirements=orig
result=orig('cp06-r1-nonexistent-probe-package-732194')
print('missing requirement check result', result, 'AUTOINSTALL', AUTOINSTALL)
assert result is False
PYCODE
LD_LIBRARY_PATH=/home/user/.cache/agrisence-cp05/deps/lib env -u YOLO_AUTOINSTALL "$P" -c 'from ultralytics.utils import AUTOINSTALL; print("YOLO_AUTOINSTALL unset:",AUTOINSTALL); assert AUTOINSTALL is True'
```

## Integrity and remaining gates

All 26 scientific files in the CP06-1 SHA-256 manifest still match; inventory V1 `41d905d8f81f2011f48cc0db6e40bb39da3c85ffdd409dd60977775b9ca52409`, plan V3 `46d4a1d43b287cdccc4666c593e61b896f5786874a1e6f1297a25e4a8cec3cdc`, moving fixture `fe362152d5da8106918de2f0ad08dcecd83c26977eed50b594dcf54d8fa130d8`, and awaiting fixture `616c93acd0afdbe9b607aa45044d99b9bed9a90b534980fa99383cb6c749355c` are unchanged. Remote `arena/m3-e-ventilation-simulation` remains `fb77eb64c9ed0a7b7c25fb7b9a27614098ae57bd`, `arena/38ada4cb-agrisence` remains `a7393fbbf0e1d61daf8b308d69836b8fe2d71b92`, and PR #6 is OPEN/DRAFT at `fb77eb64`. Original dirty checkout HEAD/status/diff/untracked fingerprints remain unchanged from CP06-1.

`M3-B-RUNTIME-EXCEPTION-001`, reproducible deployment and independent review remain open. No full regression rerun, retraining, M3-F work, physical actuation, PR creation, merge, force push or acceptance declaration.
