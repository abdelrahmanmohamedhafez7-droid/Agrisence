# M3-B — Runtime Reproducibility Manifest

**Branch:** `arena/m3-b-ai-integration`
**Date:** 2026-11-22 (UTC)
**Environment:** `/tmp/venv-isolated` (Python 3.11.2, GCC 12.2.0; fresh venv, not the workspace venv at `/home/user/venv-agrisence`)

---

## 1. Pinned versions (observed in the isolated verification venv)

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
| keras | 3.15.1 (imported by tensorflow's default keras; read via `keras.__version__`) |
| ultralytics | 8.4.192 |
| opencv-python-headless | 5.1.0.95 |
| fastapi | 0.165.0 |
| pytest | 9.2.0 |
| httpx | 0.28.1 |
| pillow | 13.0.0 |
| uvicorn | 0.54.0 |

> Note: the repository's pinned requirements are unchanged by M3-B; this manifest documents the isolated verification runtime, not the deployment baseline. The production deployment requirements remain in the repo.

---

## 2. Artifact integrity (SHA-256, verified at HEAD `1ac58e6946fdc78bd0c744cfe4f6122175034870`)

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

`scripts/m3_b_collect_evidence.py` (line 23–25) requires torch+torchvision to precede tensorflow; the `models/model_adapters.py` `_ensure_torch_first()` fix now enforces the same contract inside the climate path (see "Import-order hazard" below).

---

## 3. Import-order hazard — fixed in-source

Before this milestone, `models/model_adapters.py::_load_keras` imported `tensorflow` directly. Under the production backend (`api/app.py`), the climate path loads TensorFlow first while the disease path lazily imports torch/torchvision (`agrisense/adapters.py` `TomatoAdapter`/`CucumberAdapter`). In a process where TensorFlow loads first, the subsequent torch import aborts the process with:

```
: CommandLine Error: Option 'bitcode-mdindex-threshold' registered more than once!
LLVM ERROR: inconsistency in registered CommandLine options
```

Fix applied in this milestone (`models/model_adapters.py` `_ensure_torch_first()`):

```python
def _ensure_torch_first():
    try:
        import torch  # noqa: F401
        import torchvision  # noqa: F401
    except ImportError:
        pass  # climate-only deployment without torch: continue (TF already loads)
```

and called at the top of `_load_keras` before any tensorflow import. Verified via controlled subprocesses:
- disease→climate order ✅ (DISEASE_OK → CLIMATE_OK → SEQUENCE_COMPLETE)
- climate→disease order ✅ (CLIMATE_OK → DISEASE_OK → SEQUENCE_COMPLETE)
- pure `import api.app` ✅ (STARTUP_OK)

Both orders now run in clean subprocesses with exit code 0. Strict subprocess regression tests: `tests/test_m3_b_startup.py`.

---

## 4. Isolated runtime verification

The isolated verification runtime was created with:

```bash
python3.11 -m venv /tmp/venv-isolated
/tmp/venv-isolated/bin/pip install numpy==2.4.6 pandas==3.1.1 \
    catboost==1.2.10 lightgbm==4.7.0 xgboost==3.2.0 \
    fastapi==0.165.0 pytest==9.2.0 pillow==13.0.0 pydantic httpx==0.28.1 \
    python-multipart uvicorn
/tmp/venv-isolated/bin/pip install tensorflow==2.20.0
/tmp/venv-isolated/bin/pip install torch==2.15.0+cu132 torchvision==0.29.2+cu132
/tmp/venv-isolated/bin/pip install ultralytics==8.4.192 opencv-python-headless==5.1.0.95
```

Full verification commands:

```bash
cd /tmp/m3-b-isolated/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
PYTHONPATH=. /tmp/venv-isolated/bin/python -m pytest tests tests_disease -q   # 769 passed, 1 skipped
PYTHONPATH=. /tmp/venv-isolated/bin/python -m pytest tests/test_m3_b_startup.py -q  # 3 passed
```

The original workspace at `/home/user/Agrisence` was not modified, not reset, not cleaned, and not pushed. The isolated clone was used exclusively for M3-B work.

---

## 5. Fresh isolated runtime reproducibility — PASS

Every M3-B test (18 + 8 + 6 + 3 = 35 focused real-model tests) ran against the isolated runtime above, with artifact SHA-256s verified before and after. The M2 evidence ledger, `RELEASE_INFO.json`, `STEP06_DELTA.json`, and all scientific artifacts remain unchanged.
