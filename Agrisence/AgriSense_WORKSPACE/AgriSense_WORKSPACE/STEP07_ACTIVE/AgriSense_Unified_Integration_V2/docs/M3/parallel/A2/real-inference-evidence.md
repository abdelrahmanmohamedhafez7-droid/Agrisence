# A2-CP02 — Real Inference Evidence (C3)

**Checkpoint:** A2-CP02 bounded independent S4 implementation
**Capture worker:** `tests_disease/parallel_s4/real_inference_capture.py` (lane-local)
**Raw log:** `evidence/raw/real-inference-capture.log` (literal command recorded inside)
**Disclosure:** every input below is a **synthetic fixture** (solid-green JPEG). No real plant
photograph exists in the repository or /tmp (verified during CP02 preflight). **No accuracy,
diagnosis, or agronomic claim is made or implied** — only contract-shaped execution evidence.

## Fixture identity (byte-exact match to the CP01 fixture)

| Property | Value |
|---|---|
| Construction | `Image.new("RGB",(1400,900),(70,135,70))`, JPEG quality=90 |
| SHA-256 | `a419254d963c3a56f200903030065ce2b86a91e35310540fc9cad679f1782657` |
| Bytes | 20693 |
| Decoded | format JPEG, 1400×900, valid=true, oriented=1400×900 |

## REAL executions (actual weights; no mocks)

### Tomato (`tomato-model-v1.0.0-integration`, registry key `v1`)

| Surface | Observed |
|---|---|
| Direct `adapters.predict` | status `classified`, predicted `Tomato___Leaf_Mold`, rule_label `leaf_mold`, confidence **0.396636** (probability scale, finite, ≤1), raw_status `accepted`, release `validation_blocked_development_only` |
| Route `POST /api/v1/disease/predict` | 200, predicted `Tomato___Leaf_Mold`, confidence **0.396649**, image JPEG, guidance `inconclusive` (0.3966 < 0.60 threshold → no actions), all authority flags: `automatic_treatment=false`, `guidance_only_no_actuation=true`, `physical_model_eligible=false`, `actuator_authorized=false`, `diagnosis_confirmed=false`, `agronomist_approved=false` |
| Direct vs CP01 record | 0.396636 / 0.396649 — identical pair to CP01 R2 real-inference record |

### Cucumber hybrid (`cucumber-model-v1.0.0`, adapter `cucumber_hybrid_v1`, registry key `v1`)

| Surface | Observed |
|---|---|
| Direct `adapters.predict` | status `classified`, predicted `Powdery_Mildew`, rule_label `powdery_mildew`, confidence **0.2139** (normalized probability), raw_status `accepted`, release `development_only_external_validation_pending` |
| `predict_batch_with_debug` (REAL detector + REAL classifier) | output `{predicted_class: Powdery_Mildew, confidence: 21.39, status: accepted, model_version: cucumber-model-v1.0.0}`; debug `{roi_label: "none", full_prediction: Powdery_Mildew, roi_prediction: Powdery_Mildew, fusion_prediction: Powdery_Mildew}` |
| Route | 200, confidence 0.2139, guidance `inconclusive`, same six authority flags as above |
| Percent→probability | pipeline `21.39` (percent, ×100 round-2 scale) ÷ 100 → `0.2139` (round 6) — verified numerically |
| Direct vs CP01 record | 0.2139 — identical to CP01 R2 |

### Frozen pipeline constants observed on the live object

`conf=0.25, iou=0.7, imgsz=640, margin=0.25, min_side=4, temperature=0.53787`,
detector names `{angular_lesions, anthracnose, healthy, leaf_miner}`,
classes `[Anthracnose, Bacterial_Wilt, Downy_Mildew, Healthy, Powdery_Mildew, Gummy_Stem_Blight]`
— all equal to `frozen_policy.json` (`1e2df3ac…`) and the registry entry.

## Fusion branch evidence — REAL vs CONTROLLED (separate)

| Branch | Class | Evidence |
|---|---|---|
| Default full-image branch on this input (`roi_label == "none"` → no eligible ROI) | **REAL** | `REAL_HYBRID_DEBUG` above: real YOLO11n detector executed on the synthetic image, produced no eligible lesion (`roi_label: "none"`), real EfficientNet-B0 classifier selected; `fusion_prediction == full_prediction` |
| Detector execution itself (labels/boxes path) | **REAL** | same debug line — `roi_label` produced by real `detector.predict` at conf 0.25 / iou 0.7 / imgsz 640 |
| Classifier execution + temperature scaling | **REAL** | `21.39 = round(softmax(logits/0.53787)[Powdery_Mildew]*100, 2)` path executed with real weights (value consistent across direct/route/debug surfaces) |
| ROI-override branch (`roi_label=="anthracnose"` AND ROI-classifier `Anthracnose`) | **CONTROLLED** | `test_parallel_s4_cucumber_hybrid::test_controlled_roi_override_branch` — detector boxes + classifier logits replaced by deterministic seams; **real** `_roi` filtering, **real** `use_roi` selection, **real** confidence scaling under test; expected value computed independently from frozen T |
| Classifier disagreement (`roi_label=="anthracnose"`, ROI class ≠ Anthracnose → full branch) | **CONTROLLED** | `test_controlled_classifier_disagreement_uses_full_image` |
| Detector label blocks override (`angular_lesions`) | **CONTROLLED** | `test_controlled_detector_label_blocks_override` |
| No eligible ROI (empty detections) | **CONTROLLED** | `test_controlled_no_eligible_roi_uses_full_image` (also observed REAL on the fixture) |
| ROI candidate filters (healthy skipped, non-finite box/conf skipped, degenerate box skipped, too-small-after-margin skipped) | **CONTROLLED** (real `_roi` code, synthetic detection objects) | `test_controlled_roi_candidate_filters_real_code` |
| Unsupported/undecodable input → `inconclusive` / `Not Supported` / 0.0 | **REAL fault path** | `test_unsupported_input_is_inconclusive_real_fault_path` (real `read_image` failure handling) |

**Synthetic-only disclosure (again):** no controlled branch claim is made about detector accuracy,
class accuracy, or field performance. Controlled seams replace *model outputs only*; every line of
consumer fusion logic executed is the frozen production source (`models/cucumber/v1/inference.py`,
`a78522ba…`).

## Missing-dependency and fault states (real code paths)

| State | Observed |
|---|---|
| `ultralytics` import blocked (seam: `sys.modules['ultralytics']=None`) | `ModelUnavailable("ultralytics is required…")` → route 503 detail carries the exact reason; never a silent classifier fallback |
| Detector digest mismatch (sandbox registry) | `RegistryError("Artifact SHA-256 mismatch: models/cucumber/v1/lesion_detector_yolo11n.pt")` → route 503, construction aborted before inference |
| Weights digest mismatch (sandbox registry, tomato) | `RegistryError("Artifact SHA-256 mismatch: models/tomato/v1/best_finetuned_model.pth")` → route 503 |
| Legacy conditional skip | `tests_disease/test_integration_contracts.py:181` skips only when ultralytics is absent; this environment has ultralytics (installed) → that test skips (the single skip in the full regression) and the real hybrid is exercised in `test_parallel_s4_cucumber_hybrid.py` instead |


---

## CP02-R1 central decisions affecting this evidence (F01/F02)

- `S4_F01_LEGACY_DISEASE_API=EXISTING_INDEPENDENT_ALLOWLIST_SEMANTICS_ACCEPTED_BOUNDED_SCOPE` —
  the allowlist behavior, decoded-format authority and caps exercised by these REAL runs are the
  accepted bounded scope; future ESP32-CAM transport requirements are documented as future-only
  (no camera work performed).
- `S4_F02=EXISTING_PROTECTION_ACCEPTED_WITHIN_TESTED_SCOPE` — degradation tests were extended
  only where F03/F04 required; the REAL capture itself is unchanged.
- R1 re-executed the capture after the executable commit (`evidence/raw/r1-real-inference-capture.log`,
  exit 0): synthetic fixture sha `a419254d963c3a56f200903030065ce2b86a91e35310540fc9cad679f1782657`
  identical to CP01/CP02; REAL/CONTROLLED labels, synthetic limitation and no-accuracy-claim
  policy unchanged.

## R2 capture (CP02-R2, source `bd633a7…`)

- Command: `env -u AGRISENCE_DB_PATH AGRISENSE_DB_PATH=/tmp/agrisence-a2-cp02/r2ri.<mktemp>/state.sqlite3 HOME=/home/user/.agrisence-a2 YOLO_AUTOINSTALL=False /tmp/agrisence-a2/run_a2.sh -m tests_disease.parallel_s4.real_inference_capture` → **exit 0** (`evidence/raw/r2-real-inference-capture.log`).
- Tomato route 200: `Tomato___Leaf_Mold`, confidence 0.396649 (inconclusive partition), all six authority flags false; cucumber route 200: `Powdery_Mildew`, confidence 0.2139; pipeline constants and hybrid debug identical to the frozen historical capture (detector `15d4399e…`, weights `b5c498e2…`/`22b80a15…`, synthetic q90 JPEG `a419254d…`).
- No accuracy claim; advisory-only; synthetic fixture disclosed; ENV-002 unchanged.
