# M3-B — Model Runtime Matrix

**Branch:** `arena/m3-b-ai-integration` (stacked on `arena/m3-a-audit` @ `22df2cd`)
**Scope:** tomato disease, cucumber disease, tomato climate (CatBoost diagnostics + GRU humidity), cucumber climate (LightGBM/XGBoost/ExtraTrees ensemble)
**Date:** 2026-11-22 (UTC)
**Everything in this document was produced by actually loading and running the named artifacts in the workspace venv — no mocks.**

---

## 1. Runtime environment (isolated)

| | |
|---|---|
| Python | 3.11.2 (main, Apr 8 2026, 01:58:00) [GCC 12.2.0] — CPython |
| OS | Linux 6.1.158+ (x86_64) |
| Workspace | `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2` |
| Env | `/tmp/venv-isolated` (isolated verification runtime; see M3_B_RUNTIME_REPRODUCIBILITY.md) |

### Backend selections

| Component | Backend | Notes |
|---|---|---|
| CatBoost (tomato temperature, diagnostics only) | default (CPU) | 120 features |
| LightGBM / XGBoost / ExtraTrees (cucumber climate) | default (CPU) | 122 features |
| Keras/GRU (tomato humidity) | TensorFlow 2.20.0 | `models/gru_model.keras`, input shape [6, 10] |
| EfficientNet-B0 / YOLO11n (disease) | torch (CPU) | `torch 2.15.0+cu132`, device cpu |

**Dependency hazard — now fixed in-source (M3-B correction):** `torch`/`torchvision` must be imported **before** `tensorflow`. `models/model_adapters.py::_ensure_torch_first()` imports torch+torchvision inside `_load_keras` before any TensorFlow import, closing the abort — climate→disease and disease→climate orders both verified clean via subprocess subprocess (see M3_B_RUNTIME_REPRODUCIBILITY.md §3). The M3-B test suite and the evidence collector also enforce the correct order.

### Versions (as captured by `scripts/m3_b_collect_evidence.py`)

| Package | Version |
|---|---|
| numpy | 2.4.6 |
| pandas | 3.1.1 |
| catboost | 1.2.10 |
| lightgbm | 4.7.0 |
| xgboost | 3.2.0 |
| torch | 2.15.0+cu132 |
| keras | 3.15.1 (observed in the isolated venv) |
| tensorflow | 2.20.0 |
| ultralytics | 8.4.192 |
| opencv-python-headless | 5.1.0.95 |
| fastapi | 0.165.0 |
| pytest | 9.2.0 |

No dependency was added to or removed from repo-pinned requirements. The audit-local one-off `ultralytics==8.4.192` + `opencv-python-headless==5.1.0.95` install is an **audit-local-only** measure (it was needed to verify the cucumber disease inference path; it is not part of the repo baseline and must not be treated as a production pin).

---

## 2. Per-component runtime matrix

### 2.1 Tomato disease — EfficientNet-B0 (classification)

| Field | Value |
|---|---|
| Artifact | `models/tomato/v1/best_finetuned_model.pth` |
| Artifact SHA-256 | `b5c498e22a2162f6a6ba84e45a7747426f65f1181325594dc771f0a9fa1184c7` |
| Class names | `models/tomato/v1/class_names.json` |
| Registered active | `v1` — `tomato-model-v1.0.0-integration` |
| Classes (10) | `Tomato___Bacterial_spot`, `Tomato___Early_blight`, `Tomato___Late_blight`, `Tomato___Leaf_Mold`, `Tomato___Septoria_leaf_spot`, `Tomato___Spider_mites Two-spotted_spider_mite`, `Tomato___Target_Spot`, `Tomato___Tomato_Yellow_Leaf_Curl_Virus`, `Tomato___Tomato_mosaic_virus`, `Tomato___healthy` |
| Preprocessing | PIL RGB + EXIF transpose → direct 224×224 resize → ImageNet normalization |
| Confidence unit | probability (0–1) |
| Release status | `validation_blocked_development_only` |
| Adapter | `tomato_efficientnet_b0` (`agrisense/adapters.py`) |
| Inference evidence | REAL (see M3_B_REAL_INFERENCE_EVIDENCE.md) |

### 2.2 Cucumber disease — EfficientNet-B0 + YOLO11n selective fusion

| Field | Value |
|---|---|
| Artifacts | `models/cucumber/v1/bestmodel.pt` (classifier), `models/cucumber/v1/lesion_detector_yolo11n.pt` (detector) |
| Artifact SHA-256 (classifier) | `22b80a1570ee071341eee00cb64b25834667388b0d97c08856721c93cb0bb0a0` |
| Artifact SHA-256 (detector) | `15d4399e4f20ff774969cab2c06495e13c96fb2365b707d3a278e54fcaf57ec2` |
| Class names | `models/cucumber/v1/class_names.json` |
| Registered active | `v1` — `cucumber-model-v1.0.0` |
| Classes (6) | `Anthracnose`, `Bacterial_Wilt`, `Downy_Mildew`, `Healthy`, `Powdery_Mildew`, `Gummy_Stem_Blight` |
| Preprocessing | PIL RGB + EXIF transpose → thumbnail-fit 224×224 gray-pad (#808080) → ImageNet normalization; detector imgsz 640 |
| Confidence unit | probability (adapter normalizes; registered as `percent` in manifest, verified 0–1 by adapter) |
| Release status | `development_only_external_validation_pending` |
| Adapter | `cucumber_hybrid_v1` (`models/cucumber/v1/inference.py`) |
| Inference evidence | REAL (see M3_B_REAL_INFERENCE_EVIDENCE.md) |

### 2.3 Tomato climate — CatBoost (temperature, diagnostics only) + GRU (humidity)

| Field | Value |
|---|---|
| Temperature artifact | `artifacts/catboost_tair.cbm` SHA-256 `1cc640fea649daa8c4d90cd907f8c3a3c862d2fdf3b51741ca8958baef523cb8` |
| Humidity artifact | `artifacts/gru_model.keras` SHA-256 `b885b95e0aee1ccc5caca474d0e529156889c5f14de1891f4c2e14334153e142` |
| Scalers | `artifacts/feature_scaler.json` (`b81d0223…`), `artifacts/target_scaler.json` (`1338f8ea…`) |
| Metadata | `artifacts/metadata.json` (`92f50442…`) — 10 selected features, 60 engineered, targets `[Tair, Rhair]`, input shape `[6,10]`, interval 5 min, horizon 10 min |
| Model config | `config/model_config.json` — `temperature.deployment_policy = persistence_fallback`, status `experimental_test_underperformance` |
| Backend | CatBoost (default CPU) + GRU/Keras (TensorFlow 2.20.0) |
| Input contract | exactly 6 chronological readings (5-min cadence), 10 ordered features: Tair, Rhair, CO2air, VentLee, Ventwind, Tout, Rhout, Windsp, Rain, Iglob |
| Temperature forecast policy | **persistence_fallback — Predicted_Tair = Current_Tair**; CatBoost output is diagnostics-only, **not a validated future forecast** |
| Humidity | **real GRU inference** — `Predicted_Rhair` is driven by the GRU (verified to differ from `Current_Rhair`) |

### 2.4 Cucumber climate — LightGBM/XGBoost/ExtraTrees ensemble

| Field | Value |
|---|---|
| Ensemble manifest | `artifacts/cucumber_ensemble_manifest.json` SHA-256 `fa65479d182fb740f4ec5b7365c1ab0c8ad912d7083567edafad20ec159898e4` |
| Manifest format | `native_portable_ensemble` v2.0.0, 122 features, targets `Tair`/`Rhair`, ensemble size 3 |
| Artifacts | `artifacts/cucumber_models/tair_lightgbm.txt`, `tair_xgboost.json`, `tair_extratrees.npz`, `rhair_lightgbm.txt`, `rhair_xgboost.json`, `rhair_extratrees.npz` |
| Backend | LightGBM 4.7.0 / XGBoost 3.2.0 / native ExtraTrees — default CPU |
| Input contract | 6 chronological readings (5-min cadence); 122 ordered features (10 raw + 24 engineered stats + selected preprocessing columns) |
| Semantics | **delta-style**: `Predicted_* = Current_* + ensemble_mean_delta` (not an absolute forecast) |
| Feature names | `Column_0` … `Column_121` (no semantic names registered in the manifest) |
| Provenance | Manifest claims v2.0.0 schema; weights were NOT re-provenanced in this milestone (no retraining performed) |

---

## 3. Exact load / inference commands (as executed in this milestone)

**Tomato climate (real pipeline):**
```bash
cd <repo>
/tmp/venv-isolated/bin/python - <<'PY'
from models.prediction_pipeline import PredictionPipeline
p = PredictionPipeline()
p.load_components()
# readings = 6 × {Tair,Rhair,CO2air,VentLee,Ventwind,Tout,Rhout,Windsp,Rain,Iglob,"timestamp": ...}
print(p.predict(readings))
PY
```
**Cucumber climate (real ensemble):**
```bash
/tmp/venv-isolated/bin/python - <<'PY'
from models.cucumber_prediction_pipeline import CucumberPredictionPipeline
p = CucumberPredictionPipeline()
p.load_components()
print(p.predict(readings))
PY
```
**Disease (real inference, both crops):**
```bash
/tmp/venv-isolated/bin/python - <<'PY'
from agrisense.adapters import predict
from PIL import Image
print(predict("tomato", Image.open("leaf.jpg")))
print(predict("cucumber", Image.open("leaf.jpg")))
PY
```
**HTTP endpoints:**
```bash
POST /api/v1/disease/predict   (multipart, crop_type + file)
POST /api/v1/workflow/evaluate (JSON, monitor_existing_crop)
POST /api/v1/workflow/monitor  (multipart, optional disease image)
```

**Fail-closed checks executed:**
- Missing GRU artifact → `ModelManager.load_models()` raises `FileNotFoundError` (`does_not_exist.keras`).
- Missing cucumber ensemble manifest → `CucumberPredictionPipeline.load_components()` raises `FileNotFoundError` (`/nonexistent/...`).
- Missing/unreadable disease weights → adapter raises; endpoint returns 503 (no mocked result).

---

## 4. Incompatibilities / known gaps in this matrix

| # | Gap | Consequence |
|---|---|---|
| 1 | **Temperature policy is `persistence_fallback`** | CatBoost temperature output is diagnostics-only; it is never presented as a validated future forecast. `Current_Tair` is reported as `Predicted_Tair` with method `persistence_fallback`. |
| 2 | **CatBoost status `experimental_test_underperformance`** | The historical chronological Test evaluation did not beat persistence; retain only for diagnostics until retraining on a representative dataset. |
| 3 | **GRU humidity has no external accuracy evidence** | GRU-driven `Predicted_Rhair` is verified to load and run, but there is no published validation accuracy in the repo. No accuracy metrics are invented. |
| 4 | **Cucumber climate feature names are opaque** (`Column_0`…`Column_121`) | The 122-feature contract is verified by shape/count only; no per-feature semantic names or units are registered in the manifest. |
| 5 | **Cucumber disease release status** | `development_only_external_validation_pending` — not an external-validated detector. |
| 6 | **Tomato disease release status** | `validation_blocked_development_only` — blocked from validation; development-only. |
| 7 | **Torch/TF import order hazard** | Process aborts if TF is imported before torch; documented above. |
| 8 | **Ultralytics presence is load-bearing** | Cucumber disease path requires `ultralytics` + `opencv-python-headless`; without it the adapter raises (fail-closed), it does not silently fall back to the classifier. |

**None of the above is silently resolved, retrained, or re-pinned.**
