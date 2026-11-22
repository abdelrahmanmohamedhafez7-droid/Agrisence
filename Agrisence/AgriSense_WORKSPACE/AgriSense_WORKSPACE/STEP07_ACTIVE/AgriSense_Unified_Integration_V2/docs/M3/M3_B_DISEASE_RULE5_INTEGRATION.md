# M3-B — Disease → Rule 5 Integration

**Branch:** `arena/m3-b-ai-integration`
**Date:** 2026-11-22 (UTC)
**Scope:** tomato disease AI, cucumber disease AI, `POST /api/v1/disease/predict`, Rule 5 bridge — no severity detection, no auto-trigger, no actuation.

---

## 1. Active registries

| Crop | Active version | Architecture | Adapter | Register path |
|---|---|---|---|---|
| Tomato | `v1` (`tomato-model-v1.0.0-integration`) | EfficientNet-B0 | `tomato_efficientnet_b0` (`agrisense/adapters.py`) | `model_registry.json` → `active.tomato = v1` |
| Cucumber | `v1` (`cucumber-model-v1.0.0`) | EfficientNet-B0 + YOLO11n selective fusion | `cucumber_hybrid_v1` (`models/cucumber/v1/inference.py`) | `model_registry.json` → `active.cucumber = v1` |

**Classes:**
- Tomato (10): `Tomato___Bacterial_spot`, `Tomato___Early_blight`, `Tomato___Late_blight`, `Tomato___Leaf_Mold`, `Tomato___Septoria_leaf_spot`, `Tomato___Spider_mites Two-spotted_spider_mite`, `Tomato___Target_Spot`, `Tomato___Tomato_Yellow_Leaf_Curl_Virus`, `Tomato___Tomato_mosaic_virus`, `Tomato___healthy`
- Cucumber (6): `Anthracnose`, `Bacterial_Wilt`, `Downy_Mildew`, `Healthy`, `Powdery_Mildew`, `Gummy_Stem_Blight`

**Artifact hashes:** see M3_B_MODEL_RUNTIME_MATRIX.md §2.1 / §2.2 (SHA-256 verified in evidence collector).

---

## 2. Contracts — preprocessing / routing / image validation

| Step | Tomato | Cucumber |
|---|---|---|
| EXIF transpose | PIL RGB | PIL RGB |
| Geometric | direct 224×224 resize | thumbnail-fit 224×224, gray-pad #808080 |
| Normalization | ImageNet | ImageNet |
| Detector (selective fusion) | n/a | YOLO11n, imgsz 640 |
| crop → model routing | adapter `predict("tomato", image)` | adapter `predict("cucumber", image)` |
| Confidence unit | probability 0–1 | probability 0–1 (adapter normalizes; registry manifest records `percent`) |

**Image validation (fail-closed, HTTP):**
- Missing file / wrong content type → 4xx (415 / 422)
- Empty or corrupt file (`b'not-an-image'`) → 422 (verified)
- Unsupported crop (`potato`) → 422 (verified)
- Model unavailable → 503 (no mocked result; fail-closed)
- Invalid/missing model version → request-time validation (model version is opt-in; default is registry-active v1)

**Endpoints (verified HTTP 200 both crops, real inference):**
- `POST /api/v1/disease/predict` — multipart (`crop_type` + `file`)
- `POST /api/v1/workflow/monitor` — multipart (`request_json` + optional `file`); when file present → `disease_model` + `rule5_disease` in `executed_components`, status `monitoring_with_disease_result`

---

## 3. Rule 5 bridge — semantics (real, unmocked)

Rule 5 is evaluated by `agrisense/rules_bridge.evaluate_disease_prediction()`, which routes through `rule5_guidance.disease_guidance` (or a `rule_plugin_v1` if registered) and annotates with registry provenance.

| Field | Behavior |
|---|---|
| `guidance_status` | `no_classification` (image/status not classified) / `inconclusive` (confidence < 0.60 or low-confidence guidance) / `not_mapped` / `provisional_unreviewed` / `requires_expert_review` / `available` |
| `automatic_treatment` | **always `False`** |
| `agronomist_approved` | **always `False`** |
| `diagnosis_confirmed` | **always `False`** |
| `guidance_only_no_actuation` | **always `True`** |
| `confidence` (input) | validated probability [0, 1]; out-of-range → rejected |
| **Low-confidence handling** | confidence < 0.60 → `guidance_status = inconclusive`; no actions emitted |
| Model release status | preserved (`tomato: validation_blocked_development_only`, `cucumber: development_only_external_validation_pending`) |
| Stage / setting | recorded as context only (not used to change guidance) |

**Verified low-confidence case (synthetic 0.35 input):**
- `guidance_status == "inconclusive"`, no `actions`, `automatic_treatment == False` (test ✅).
- Note: ~0.46 (tomato, synthetic image) and ~0.21 (cucumber, synthetic image) are NOT confirmed diagnoses; they are registry-version statements with low-confidence guidance, not confirmed disease.

**Unsupported / unknown-disease / OOD detection: NOT in M3-B scope.** The model has 10 (tomato) / 6 (cucumber) classes; any prediction is within those classes. Unknown-disease / OOD detection is explicitly out of scope.

---

## 4. Real vs synthetic — explicitly stated

- **Real:** the weights, the inference pipeline, the endpoint wiring, the Rule 5 bridge — all real.
- **Synthetic:** every disease image in this milestone (solid-green 1400×900 RGB rectangles) because the repository ships **no real leaf photographs**. Disease outputs are therefore **VERIFIED REAL INFERENCE MECHANISM with synthetic inputs**, not field-validated detections. No accuracy, sensitivity, or specificity is reported; no disease-severity or agronomic-certainty claim is made.

---

## 5. No actuation / no auto-trigger

- Disease→Rule5 guidance is advisory only: `automatic_treatment = False`, `agronomist_approved = False`.
- Rule 5 never triggers irrigation, pump, vent, or pesticide — **no disease→irrigation path exists or is wired in M3-B**.
- Environmental checks in the Rule 5 context (`rh`, `now`, `stage`, `setting`) are advisory provenance, not gates.

---

## 6. Test evidence

| Test | Result |
|---|---|
| `test_tomato_disease_real_inference_real_weights` | ✅ |
| `test_cucumber_disease_real_inference_real_weights` | ✅ |
| `test_disease_endpoint_real_end_to_end_both_crops` | ✅ (both crops → 200; `automatic_treatment:false`; Rule 5 `limitations` present) |
| `test_disease_endpoint_rejects_unsupported_crop_422` | ✅ |
| `test_disease_endpoint_rejects_corrupt_image_422` | ✅ |
| `test_rule5_low_confidence_guidance_is_inconclusive_not_actionable` | ✅ |
| `test_multipart_monitor_real_inference_and_schema[tomato]` | ✅ (schema contract, real inference) |
| `test_multipart_monitor_real_inference_and_schema[cucumber]` | ✅ (schema contract, real inference) |
| `test_multipart_missing_image_is_honest_partial` | ✅ (`monitoring_partial_without_image` + honest skipped_components) |
| `test_multipart_invalid_image_is_rejected_422` | ✅ (422, "cannot be decoded safely") |
| `test_multipart_invalid_mimetype_is_rejected` | ✅ (4xx) |
| `test_multipart_scope_is_echoed_not_defaulted` | ✅ |
