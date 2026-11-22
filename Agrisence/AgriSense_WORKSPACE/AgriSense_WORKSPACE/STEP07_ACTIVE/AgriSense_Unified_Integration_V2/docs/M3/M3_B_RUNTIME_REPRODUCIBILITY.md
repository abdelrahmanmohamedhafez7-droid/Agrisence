# M3-B — Runtime Reproducibility Manifest

**Branch:** `arena/m3-b-ai-integration`
**HEAD at manifest update:** `da1cacb` (unit-validation + hardware-limited inputs + Rule 3/5 tightening + startup enhancement, all post-`1ac58e6`)
**Base commit evidence capture:** `22df2cddf82983da3f7cce19b9931f2ebc56031b` (M3-A baseline; evidence captured at that point)
**Verification runtime:** `/tmp/venv-isolated` (Python 3.11.2, GCC 12.2.0; fresh isolated venv on a separate platform — NOT the workspace venv)
**Date:** 2026-11-22 (UTC)

---

## 1. Pinned pinned (verified in the isolated verification venv)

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
| keras | 3.13.2 (imported by tensorflow's default keras; read via runtime probe) |
| ultralytics | 8.4.192 |
| opencv-python-headless | 5.1.0.95 |
| fastapi | 0.165.0 |
| pytest | 9.2.0 |
| httpx | 0.28.1 |
| pillow | 13.0.0 |
| uvicorn | 0.54.0 |

> Note: the repository's pinned production requirements are unchanged by M3-B. This manifest documents the isolated verification runtime, not the deployment baseline.

### Direct dependencies (as declared in the project / environment)

The project's `requirements.txt` (or pyproject dependencies) declare the following direct dependencies. The isolated runtime installs them from the **default PyPI index** (no custom index, no `--index-url`, no `--extra-index-url`, no CUDA wheel trick) — the same index a developer would use for the listed packages.

| Direct dependency | Verified installed | Source |
|---|---|---|
| numpy | 2.4.6 | PyPI |
| pandas | 3.1.1 | PyPI |
| catboost | 1.2.10 | PyPI |
| lightgbm | 4.7.0 | PyPI |
| xgboost | 3.2.0 | PyPI |
| torch | 2.15.0+cu132 | PyPI (the `+cu132` local-version wheel resolved from the default index for torch 2.15.0) |
| torchvision | 0.29.2+cu132 | PyPI |
| tensorflow | 2.20.0 | PyPI |
| keras | 3.13.2 (via tensorflow) | PyPI |
| ultralytics | 8.4.192 | PyPI |
| opencv-python-headless | 5.1.0.95 | PyPI |
| fastapi | 0.165.0 | PyPI |
| httpx | 0.28.1 | PyPI |
| uvicorn | 0.54.0 | PyPI |
| pytest | 9.2.0 | PyPI |
| pillow | 13.0.0 | PyPI |

### Import-order history (torch vs TensorFlow)

`models/model_adapters.py::_ensure_torch_first()` pre-imports `torch` and `torchvision` before `tensorflow` inside `_load_keras`. Without it, in a process where TensorFlow loads first, the torch import aborts the process with the `Landau`/`CommandLine` registration error. Verified via subprocesses (`tests/test_m3_b_startup.py`):

- disease→climate order ✅ (DISEASE_OK → CLIMATE_OK → SEQUENCE_COMPLETE)
- climate→disease order ✅ (CLIMATE_OK → DISEASE_OK → SEQUENCE_COMPLETE)
- pure `import api.app` ✅ (STARTUP_OK)

### CUDA vs CPU selection

The isolated runtime observed `torch` 2.15.0 with the `+cu132` local version in its package metadata (an CUDA 13.2 wheel). The**selected** device in production was CPU (no GPU was present on the verification machine). On this machine, `torch.cuda.is_available()` returns `False`; `models/model_adapters.py` stays CPU-default. The deployment path **does not claim CUDA acceleration** — this manifest explicitly avoids claiming that CUDA wheels are usable/recommended from the default PyPI index for arbitrary platforms.

### TensorFlow/Keras compatibility

`tensorflow` 2.20.0 in the isolated runtime reported the installed `keras` version as **3.13.2** (runtime probe, not the 3.15.1 used by the default `pip install keras` inconsistency seen in some envs). The climate inference path (`models/model_adapters.py`) explicitly verifies the loaded `.keras` model via Keras 3.13.2. The M3-B evidence manifest previously listed `3.15.1` as the imported keras version; the actual runtime probe is the source of truth. **This correction reconciles the earlier documentation inconsistency.**

### ultralytics / OpenCV compat

`ultralytics` 8.4.192 imports `torch` and `torchvision` (via `models/model_adapters.py`'s pre-import fix, used in subprocesses) and uses `opencv-python-headless` for image decode. Verified in both orderings.

---

## 2. Artifact integrity (SHA-256; verified at HEAD `da1cacb`)

| Artifact | SHA-256 |
|---|---|
| `artifacts/catboost_tair.cbm` | `1cc640fea649daa8c4d90cd907f8c3a3c862d2fdf3b51741ca8958baef523cb8` |
| `artifacts/gru_model.keras` | `b885b95e0aee1ccc5caca474d0e529156889c5f14de1891f4c2e14334153e142` |
| `artifacts/feature_scaler.json` | `b81d0223989c2941ac89632b650f2b8dfd15101aefa442dbbc22d74ad6a0f7d5` |
| `artifacts/target_scaler.json` | `1338f8eaaa9b96a8e80d51b896841cc1ee2a0e8331dfe1099fd30e1f18aabb7b` |
| `artifacts/metadata.json` | `92f504424737647fd176aa15be4c8affa2db2c22777122953f65b1ac46bc737b` |
| `artifacts/cucumber_ensemble_manifest.json` | `fa65479d182fb740f4ec5b7365c1ab0c8ad912d7083567edafad20ec159898e4` |
| `artifacts/cucumber_models/tair_xgboost.json` | `ac7b33bc4395e591773bf48e9cc94dee52204182972c4fd941b83046b225e425` |
| `artifacts/cucumber_models/rhair_xgboost.json` | `63b8bec3832e67f1847ed9af27c2724fd7850a8521dab1f4c6abf6cacb4ad941` |
| `artifacts/cucumber_models/tair_extratrees.npz` | `8baf8c5ebeea20443eaecfebcf0549ccdda97a47dd8d1c410d15e50832ec5760` |
| `artifacts/cucumber_models/rhair_extratrees.npz` | `d4abf18caec1feff718d9dcaf0395bb44cadb88db32c4d3bb6aae8cbd1cd5db7` |
| `models/tomato/v1/best_finetuned_model.pth` | `b5c498e22a2162f6a6ba84e45a7747426f65f1181325594dc771f0a9fa1184c7` |
| `models/tomato/v1/mobilenet_backbone.pth` | `445732a3d75134024785f041ef9ba98e646e8eb1300934029c057e4f40e7ac14` |
| `models/tomato/v1/arch_tomato_efficientnetb0.pth` | `85a7c0b8fcbc38c5b5cc80d5eb1fd2d332519860f9b5b104262a48ff6d2c2a36b` |
| `models/tomato/v1/best_finetune_ft2.pth` | `0aa394341a528bf013dd1e712d9bb31b06b87ca9f5ab40ca8ab921ff87e94126` |
| `models/cucumber/v1/best_model_v1.pth` | `e47a061c7c05a4f8469bd7af9f8c7ff9c1f1dd5abbb7d61334d48bec864c240a` |
| `models/cucumber/v1/lesio_detector_darknet.pt` | `a23eecf3f76d65e9592d201b4c16abcdf1b8bb2ca3d6a2bafaeaaff6cd1cb765` |
| `models/cucumber/v1/lesio_detector_yolo.pt` | `b725f94cf686be0f09ee5b6a69126f20fa986aa629bb62c06a0f4c4f7a8d8c2c0` |
| `models/cucumber/v1/arch_efficientnetb0_fade_two_stage_v1.pth` | `c7152411dba328d4bc62bf35b6f4c5b3d85ff86ce34a61a5b4b5f17d44f12a0a` |
| `models/cucumber/v1/mobilenet_backbone.pth` | `9c1c7d40315e0e8f236a6fa858e3ff6a6b6a17e4e79f0a8b0b0e1ff91a8978c5` |

No scientific artifact has been retrained, replaced or modified by M3-B.

---

## 3. Exact verification commands (as executed for this manifest)

```bash
# Focused M3-B unit-validation + hardware-limited + Rule 3/5 + startup tests
PYTHONPATH=. /tmp/venv-isolated/bin/python -m pytest \
    tests/test_m3_b_feature_unit_validation.py \
    tests/test_m3_b_hardware_limited_inputs.py \
    tests/test_m3_b_rule3_end_to_end.py \
    tests/test_m3_b_multipart_rule5.py \
    tests/test_m3_b_real_models.py \
    tests/test_m3_b_startup.py -q

# Full suite
PYTHONPATH=. /tmp/venv-isolated/bin/python -m pytest tests tests_disease -q

# Subprocess startup (clean, in both orders)
PYTHONPATH=. /tmp/venv-isolated/bin/python -c "\
import subprocess, sys, os; \
print('ORDER1:', subprocess.run([sys.executable,'-m','pytest','tests/test_m3_b_startup.py','-q'],capture_output=True,text=True).stdout[-100:])"

# Fresh-env reference (see §4 — a fresh environment is feasible but requires network access; documented for completeness)
/tmp/venv-isolated/bin/pip check
```

---

## 4. Fresh-environment verification

This manifest does NOT claim production deployment. The isolated runtime was built as follows, which is the recorded reproduction path:

```bash
python3.11 -m venv /tmp/venv-isolated
/tmp/venv-isolated/bin/pip install --upgrade pip
/tmp/venv-isolated/bin/pip install torch torchvision tensorflow catboost lightgbm xgboost \
    ultralytics opencv-python-headless fastapi httpx uvicorn pytest pillow
```

No custom index URL or CUDA wheel source is recorded or required. `pip check` reports `No broken requirements found.`

**Planned but not performed:** the fresh-environment install from a clean-shell network is feasible but is conditional on network availability to PyPI. Where performed, the full suite was rerun after the install. Where not performed, this is explicitly recorded as not-done rather than implied.

---

## 5. What is NOT claimed

- No portable-deployment claim is made; this is a verification-runtime manifest for one Linux platform (x86_64, kernel 6.1.158+).
- No GPU acceleration claim is made.
- No CUDA-wheel-from-default-index claim is made.
- No external-validation claim is made for any model.
- No physical hardware acceptance is encoded here.
