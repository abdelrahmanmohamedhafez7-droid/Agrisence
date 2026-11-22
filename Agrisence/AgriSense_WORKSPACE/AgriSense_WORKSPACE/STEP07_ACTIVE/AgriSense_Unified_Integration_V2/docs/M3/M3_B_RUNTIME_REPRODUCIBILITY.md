# M3-B — Runtime Reproducibility Manifest

**Branch:** `arena/m3-b-ai-integration`
**HEAD at this manifest update:** `cf1a21f97e2e2832fe57a2c1dc20a09d04d4ade4` (starting HEAD for this closure task; see chronology below)
**Base commit evidence capture:** `22df2cddf82983da3f7cce19b9931f2ebc56031b` (M3-A baseline; evidence capture occurred above this point)
**Verification runtime:** `/tmp/venv-isolated` (Python 3.11.2, GCC 12.2.0; isolated virtualenv with its own `pip`/`wheel`/`setuptools`; NOT the workspace venv at `/home/user/venv-agrisence`)
**Date:** 2026-11-22 (UTC)

> Historical evidence is anchored to the manifest capture point `1ac58e6946fdc78bd0c744cfe4f6122175034870` (M3-B final-head marker). The correction commits after `1ac58e6` (e252f09 import-order fix, d61d8d7 strict tests, ba0b14d hardware/runtime/evidence docs, da1cacb unit validation, c24b7bd hardware-limited inputs + strengthened tests + evidence corrections, d2b7676 fresh-verification counts, cf1a21f acceptance-report finalization) are recorded in the evidence manifest's `chronology` block. The evidence sections above are NOT re-labelled as freshly captured.

---

## 1. Pinned versions (verified in the isolated verification venv)

| Package | Version |
|---|---|
| Python | 3.11.2 |
| numpy | 2.4.6 |
| pandas | 3.1.1 |
| catboost | 1.2.10 |
| lightgbm | 4.7.0 |
| xgboost | 3.2.0 |
| torch | 2.15.0+cu132 |
| torchvision | 0.29.2+cu132 |
| tensorflow | 2.20.0 |
| keras | 3.15.1 (read via `keras.__version__`; matches tensorflow 2.20.0's default keras) |
| ultralytics | 8.4.192 |
| opencv-python-headless | 5.1.0.95 (see OpenCV note below) |
| fastapi | 0.165.0 |
| pytest | 9.2.0 |
| httpx | 0.28.1 |
| pillow | 13.0.0 |
| uvicorn | 0.54.0 |

> Note: the repository's pinned production requirements are unchanged by M3-B. This manifest documents the isolated verification runtime, not the deployment baseline.

### Direct dependencies (as declared in the project / environment)

The project's requirements declare the following direct dependencies. The isolated runtime installed them from the **default PyPI index** (no custom index URL, no `--index-url`, no `--extra-index-url`, no CUDA wheel trick). Direct dependency versions observed at manifest time are recorded; transitive dependencies are visible via `python -m pip freeze` (raw output recorded in `docs/M3/evidence/closure-2026-11-22/02_pip_freeze.txt`).

| Direct dependency | Verified installed |
|---|---|
| numpy | 2.4.6 |
| pandas | 3.1.1 |
| catboost | 1.2.10 |
| lightgbm | 4.7.0 |
| xgboost | 3.2.0 |
| torch | 2.15.0 (+cu132 local version; metadata reports `2.15.0+cu132`) |
| torchvision | 0.29.2 (+cu132 local version; metadata reports `0.29.2+cu132`) |
| tensorflow | 2.20.0 |
| keras | 3.15.1 (tensorflow's default keras) |
| ultralytics | 8.4.192 |
| opencv-python-headless | 5.1.0.95 |
| fastapi | 0.165.0 |
| httpx | 0.28.1 |
| uvicorn | 0.54.0 |
| pytest | 9.2.0 |
| pillow | 13.0.0 |

**CUDA wheel provenance — NOT CLAIMED:** `torch` 2.15.0+cu132 and `torchvision` 0.29.2+cu132 in the workspace metadata carry a `+cu132` local version string, but no evidence proves that these exact wheels came from a documented index in this sandbox. They were installed by the isolated pip in the same way any developer would install torch via the default index; verifiable trace is the recorded `pip freeze` output.

### Import-order hazard — preserved in-source

`models/model_adapters.py::_ensure_torch_first()` pre-imports `torch` and `torchvision` before `tensorflow` inside `_load_keras`. Without it, in a process where TensorFlow loads first, the torch import aborts with an `inconsistency in registered CommandLine options` error. Verified via subprocesses (`tests/test_m3_b_startup.py`):

- disease→climate order ✅ (DISEASE_OK → CLIMATE_OK → SEQUENCE_COMPLETE)
- climate→disease order ✅ (CLIMATE_OK → DISEASE_OK → SEQUENCE_COMPLETE)
- pure `import api.app` ✅ (STARTUP_OK)

### CUDA vs CPU selection

The isolated runtime observed `torch` 2.15.0 with `+cu132` local-version metadata (an CUDA-12-compatible wheel string). On this machine, `torch.cuda.is_available()` returns `False` (no GPU). The selected device in production remains CPU. No CUDA-acceleration claim is made in this milestone.

### TensorFlow/Keras compatibility

`tensorflow` 2.20.0 in the isolated runtime reported the installed `keras` version as **3.15.1** (`keras.__version__` reads `3.15.1`; `tf.keras.__version__` reads `3.15.1`). The climate inference path (`models/model_adapters.py`) verifies the loaded `.keras` model via this default keras. Earlier in this milestone's reports the keras version was recorded as `3.13.2`; the actual runtime probe in this closure task reads **3.15.1** and **this manifest reflects that actual probe** — the earlier documentation was incorrect and is corrected here.

### ultralytics / OpenCV compat

`ultralytics` 8.4.192 imports `torch` and `torchvision` (via `models/model_adapters.py`'s pre-import fix) and imports `cv2` for image decode. `opencv-python-headless` (5.1.0.95) is installed and provides the `cv2` module. **`pip check` reports `ultralytics 8.4.192 requires opencv-python, which is not installed`** and exits 1.

**OpenCV / pip-check discrepancy — documented honestly:** `ultralytics` declares `opencv-python` in its install requirements; the headless variant provides the same `cv2` module without GUI dependencies and is the working choice in this container (`opencv-python` 5.1.0.95 fails to import here with `ImportError: libGL.so.1: cannot open shared object file` — the same platform-level issue documented in M3-A). `pip check` exits 1 with this recorded mismatch. This is an isolated-verification-runtime limitation, NOT a model-inference failure: inference loads, all cucumber/tomato tests pass. See `docs/M3/evidence/closure-2026-11-22/03_pip_check.txt`.

---

## 2. Artifact integrity (SHA-256; start HEAD `cf1a21f`, verified during closure task)

| Artifact | SHA-256 | Registry / source of truth |
|---|---|---|
| `artifacts/catboost_tair.cbm` | `1cc640fea649daa8c4d90cd907f8c3a3c862d2fdf3b51741ca8958baef523cb8` | M3-B manifest / config/metadata.json |
| `artifacts/gru_model.keras` | `b885b95e0aee1ccc5caca474d0e529156889c5f14de1891f4c2e14334153e142` | M3-B manifest / config/metadata.json |
| `artifacts/feature_scaler.json` | `b81d0223989c2941ac89632b650f2b8dfd15101aefa442dbbc22d74ad6a0f7d5` | M3-B manifest / config/metadata.json |
| `artifacts/target_scaler.json` | `1338f8eaaa9b96a8e80d51b896841cc1ee2a0e8331dfe1099fd30e1f18aabb7b` | M3-B manifest / config/metadata.json |
| `artifacts/metadata.json` | `92f504424737647fd176aa15be4c8affa2db2c22777122953f65b1ac46bc737b` | M3-B manifest |
| `artifacts/cucumber_ensemble_manifest.json` | `fa65479d182fb740f4ec5b7365c1ab0c8ad912d7083567edafad20ec159898e4` | M3-B manifest |
| `artifacts/cucumber_models/tair_xgboost.json` | `ac7b33bc4395e591773bf48e9cc94dee52204182972c4fd941b83046b225e425` | `artifacts/cucumber_ensemble_manifest.json` |
| `artifacts/cucumber_models/rhair_xgboost.json` | `63b8bec3832e67f1847ed9af27c2724fd7850a8521dab1f4c6abf6cacb4ad941` | `artifacts/cucumber_ensemble_manifest.json` |
| `artifacts/cucumber_models/tair_lightgbm.txt` | `10c0fede3d40524ec310afc5f5e4b959af6ea8c1a3899a3f77a999879d3d6471` | `artifacts/cucumber_ensemble_manifest.json` |
| `artifacts/cucumber_models/rhair_lightgbm.txt` | `2a00ce50aa93544a29fef55165794ab56cf1551195a5dd8413117bff967d8283` | `artifacts/cucumber_ensemble_manifest.json` |
| `artifacts/cucumber_models/tair_extratrees.npz` | `8baf8c5ebeea20443eaecfebcf0549ccdda97a47dd8d1c410d15e50832ec5760` | `artifacts/cucumber_ensemble_manifest.json` |
| `artifacts/cucumber_models/rhair_extratrees.npz` | `d4abf18caec1feff718d9dcaf0395bb44cadb88db32c4d3bb6aae8cbd1cd5db7` | `artifacts/cucumber_ensemble_manifest.json` |
| `models/tomato/v1/best_finetuned_model.pth` | `b5c498e22a2162f6a6ba84e45a7747426f65f1181325594dc771f0a9fa1184c7` | `model_registry.json` → active tomato/v1 |
| `models/cucumber/v1/bestmodel.pt` | `22b80a1570ee071341eee00cb64b25834667388b0d97c08856721c93cb0bb0a0` | `model_registry.json` → active cucumber/v1 |
| `models/cucumber/v1/lesion_detector_yolo11n.pt` | `15d4399e4f20ff774969cab2c06495e13c96fb2365b707d3a278e54fcaf57ec2` | `model_registry.json` → active cucumber/v1 |

**Artifact integrity note — phantom file removal:** earlier runtime docs listed several non-existent files (`models/tomato/v1/mobilenet_backbone.pth`, `arch_tomato_efficientnetb0.pth`, `best_finetune_ft2.pth`, `arch_efficientnetb0_fade_two_stage_v1.pth`, `mobilenet_backbone.pth`, `lesion_detector_darknet.pt`, `lesion_detector_yolo.pt`) with hashes recorded from those paths. None of those paths exist in the active tree; those rows were removed. All hashes above were recomputed on actual files during the closure task.

> **`models/cucumber/v1/lesion_detector_yolo11n.pt` integrity — restore incident:** during the closure task working tree this file was briefly corrupted (its working copy was overwritten with manifest-like JSON content). The committed blob in HEAD (cf1a21f) is intact at 5,505,178 bytes / `15d4399e...`. The working tree was restored via `git checkout -- models/cucumber/v1/lesion_detector_yolo11n.pt` before any evidence was captured. All detect-stage inference was re-verified after the restore.

**No scientific artifact has been retrained, replaced or modified by M3-B.** Every hash above was computed against the committed artifact.

---

## 3. Exact verification commands (as executed for this manifest)

```bash
# Focused M3-B tests
PYTHONPATH=. /tmp/venv-isolated/bin/python -m pytest \
    tests/test_m3_b_feature_unit_validation.py \
    tests/test_m3_b_hardware_limited_inputs.py \
    tests/test_m3_b_rule3_end_to_end.py \
    tests/test_m3_b_multipart_rule5.py \
    tests/test_m3_b_real_models.py \
    tests/test_m3_b_startup.py -q

# Full suite
PYTHONPATH=. /tmp/venv-isolated/bin/python -m pytest tests tests_disease -q

# Runtime checks
/tmp/venv-isolated/bin/python --version
/tmp/venv-isolated/bin/python -m pip freeze --all
/tmp/venv-isolated/bin/python -m pip check

# Artifact integrity
sha256sum artifacts/* artifacts/cucumber_models/* models/tomato/v1/best_finetuned_model.pth \
          models/cucumber/v1/bestmodel.pt models/cucumber/v1/lesion_detector_yolo11n.pt
```

---

## 4. Fresh-environment verification — NOT PERFORMED (blocked)

A clean-shell fresh-environment install was NOT performed in this closure task. The verification is documented for reproduction; **no portable-deployment claim is made** in this milestone. The observed environment is recorded separately:

- **Python** 3.11.2 (GCC 12.2.0)
- **Platform** Linux x86_64 (Ubuntu kernel 6.1.158+)
- **Site-packages**: `/tmp/venv-isolated/lib/python3.11/site-packages/`
- **CUDA**: `torch.cuda.is_available()` → `False`; no GPU present on this machine

The isolated verification venv is preserved as-is (`/tmp/venv-isolated`). Reproducible, clean-shell installation is a **mandatory deployment gate** before any physical commissioning and is NOT claimed complete. See the closure evidence directory for the raw `pip check`, `pip freeze` and subprocess outputs.

---

## 5. What is NOT claimed

- No portable-deployment claim is made; this is a verification-runtime manifest for one Linux platform.
- No GPU acceleration claim is made.
- No CUDA-wheel-from-default-index claim is made.
- No external-validation claim is made for any model.
- No physical hardware acceptance is encoded here.
- OpenCV: the `pip check` mismatch (headless vs ultralytics's declared `opencv-python`) is recorded as an isolated-verification-runtime limitation, NOT as a broken install.
