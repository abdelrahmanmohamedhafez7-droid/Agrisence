# Cucumber AI — Project Master Handoff & Continuation Guide

> **Canonical project record / Technical handoff / Deployment and research roadmap**  
> **Document date:** 2026-10-30  
> **Current frozen AI release:** `cucumber-model-v1.0.0`  
> **Planned next research release:** `v1.1.0` (NOT trained or released)  
> **Intended readers:** project owner, AI engineer, backend/mobile developers, research reviewer, or a new AI assistant continuing the project.  
> **Scope:** cucumber **leaf disease classification** within the Smart Farming project. This is NOT the separate CardioAssist coronary-artery project, and NOT a completed diagnosis-and-treatment system.

---

## 0. Read this first — the most important truths

1. **Do not retrain or alter `v1.0.0` to resume development.** Its frozen inference package is backed up, checksum-verified after download from private Kaggle, and successfully loaded and executed in a new Python process.
2. **The deployment engine is ready for backend integration, but an HTTP API, mobile integration, Docker deployment, and end-to-end production tests are not yet delivered.** An app should call a Python backend; no validated on-device/mobile-native package exists.
3. **Internal reserved-test performance was excellent but field reliability is NOT established.** Frozen Hybrid obtained **4,156/4,192 = 99.14%** on its original test split; informal Purdue external check was **9/16 = 56.25%**; the later university-image exploratory pilot after exact-overlap exclusion was **9/13 = 69.23%**. These tiny, heterogeneous external samples cannot estimate a representative real-world accuracy, but they justify a dedicated generalization improvement effort.
4. **The model is closed-set (six classes).** The presence of `status: "accepted"` is NOT an assertion that the photograph is a cucumber leaf or a supported disease. A synthetic plain-color image returned `accepted` in the runtime smoke test. Robust unknown disease / out-of-distribution (OOD) rejection is **not validated**.
5. **Backend/app handoff requires one particular package**, not all historical notebooks and data: [`cucumber-ai-inference-package-v1`](https://www.kaggle.com/datasets/abdelrahmanmohafez/cucumber-ai-inference-package-v1). Keep every packaged model and support file together.
6. **Future development uses the data, checkpoints, splits, code, and an entirely new source-independent evaluation set.** Do NOT open/reuse the original reserved final test to tune `v1.1.0`.
7. **A remote listing is not the same as a verified independent backup.** Ten Kaggle dataset listings were accessible and the inference package was restored and SHA-verified. Other checkpoint/data bundles were listed, but complete download+hash verification and complete PC mirroring have not been demonstrated for each bundle.
8. **Some old `/kaggle/working` experiment outputs may be gone from the current session.** Losing print outputs does not lose the deployed model. Some external audit details, intermediate YOLO data, and research artifacts might need recovery from Kaggle saved Version outputs or reconstruction. Do not claim that all historical artifacts are preserved.

### Evidence status legend

- **VERIFIED:** direct runtime log, saved file inspection, exact-checksum validation, or explicit prior test evidence.
- **LISTED:** remote filename appeared in authenticated Kaggle listing; does **not** prove all bytes were restored.
- **REPORTED:** historical user/assistant execution output; useful provenance but not newly re-verified here.
- **OPEN / UNKNOWN:** requires a new check; do not silently mark complete.

---

## 1. What the AI is supposed to do

**Goal:** receive a photo of a cucumber leaf (or a photo containing cucumber foliage) and return a **research-use predicted class**, a confidence percentage, a status, and the frozen model version.

### Current six-class taxonomy — order matters

| Index | Class string | Meaning |
|---:|---|---|
| 0 | `Anthracnose` | Anthracnose |
| 1 | `Bacterial_Wilt` | Bacterial wilt |
| 2 | `Downy_Mildew` | Downy mildew |
| 3 | `Healthy` | Healthy cucumber leaf/appearance |
| 4 | `Powdery_Mildew` | Powdery mildew |
| 5 | `Gummy_Stem_Blight` | Gummy stem blight |

**Important:** Do not reorder labels, rename JSON class strings, or silently map unrelated conditions to these labels. An earlier experiment had a broad `Other_Unhealthy`/`Unhealthy` class; **that label is NOT part of the frozen six-class final contract**. Disease-class symptoms may overlap and some labels require expert review.

### What this system does NOT currently establish

- Reliable diagnosis of diseases absent from the six classes.
- Recognition of nutritional deficiency (e.g. N, P, K) as a diagnosed cause.
- Disease severity, exact lesion percentage, or pathogen confirmation.
- Agricultural chemical recommendation or automatic treatment/actuator control.
- Dependable confidence calibration on new field distributions.
- Offline native inference directly on Android/iOS/Flutter.
- A previously requested **Top-3 displayed predictions** as part of the final public JSON contract. Top-3 was explored internally and in diagnostics; final endpoint contract contains **four fields only** unless explicitly versioned later.

### Smart Farming integration boundary

The model can supply a tentative visual disease category to an application/rules dashboard. It **must not infer soil nutrients, soil preparation, fertilizer dose, or irrigation need** from a disease photo. Rules involving sensors require their own validated sensor inputs and business rules. Keep AI image predictions distinct from sensor/rule decisions. Any recommendations should be advisory and reviewable, not automatic spraying based on this model alone.

---

## 2. System at a glance

```mermaid
flowchart TD
  U[Farmer / user takes cucumber photo] --> A[Mobile app or web frontend]
  A --> B[Backend HTTP API — TO IMPLEMENT]
  B --> V[Validate image: type, bytes, dimensions, decode]
  V --> I[Python inference package v1.0.0 — VERIFIED]
  I --> F[EfficientNet-B0 on full image]
  I --> Y[YOLO11n auxiliary lesion detection]
  Y --> R[EfficientNet-B0 on selected ROI]
  F --> P[Frozen selective fusion policy]
  R --> P
  P --> J[4-field JSON result]
  J --> A
  J --> H[Optional advisory/rules layer with safeguards]
```

**Current true boundary:** the Python package and JSON prediction function exist and have been smoke-tested; boxes representing HTTP API / app wiring are architectural targets, **not finished code**.

---

## 3. Project evolution and what happened (historical timeline)

### Phase A — initial cucumber-image research (before final 6-class release)

- Aim: cucumber leaf condition/disease classification, showing useful predictions to a user with eventual integration into Smart Farming.
- Gathered **D1–D7** archives from Mendeley, Kaggle, Hugging Face, Zenodo and greenhouse collections; some data contained fruits, other crops, nutrient deficiencies, or only binary healthy/unhealthy labels. Not every collected image could be mapped to a six-class disease diagnosis.
- Early constraints: sparse examples for individual diseases led to experiments with an `Unhealthy`/`Other_Unhealthy` bucket. That historical pipeline must be distinguished from the current six-class classifier.
- Four old Jupyter notebooks (`01`–`04`) were created, alongside earlier experiments involving EfficientNet-B0, ResNet50, Swin-T, image quality/similarity, and development-state recovery. They are **historical**, not the exact code/package of frozen `v1.0.0`.
- Local Windows training/GPU and Google Colab/Kaggle were investigated. Separate Arena/GitHub engineering prepared additional training scripts and test scaffolding; do not mistake code-only deliverables for trained model weights.

### Phase B — new curated six-class dataset and classifier comparisons

- Assembled merged image data and cleaned/grouped splits, stored in private Kaggle datasets `cucumber-merged-raw-v1` and `dataspliting`.
- The frozen classifier uses the six labels in §1. Compared **EfficientNet-B0**, **ResNet18**, and **MobileNetV3-Large**; retained backups and training histories for these families. Avoid confusing these with any historical four-class MobileNet or other experiments.
- Chosen primary model: **EfficientNet-B0** with ImageNet transfer learning and fine-tuning, followed by calibration (temperature specified below).
- Training notebook settings recorded for EfficientNet: image size 224, seed 42, batch size 32, workers 4, 2 head-training epochs, up to 5 fine-tuning epochs, patience 3; augmentation included flips, mild rotation and color jitter. This is recorded configuration, not permission to retrain or substitute new hyperparameters without a `v1.1` protocol.

### Phase C — lesion detector and selective Hybrid inference

- Trained **YOLO11n** using a Roboflow-origin annotated lesion dataset with four detector categories: `angular_lesions`, `anthracnose`, `healthy`, `leaf_miner`.
- Evaluated full-image classifier versus classifier applied to detector ROIs; some ROI predictions helped and some introduced errors. Broad naive fusion and leaf-miner OOD abstention were not adopted.
- Frozen **selective fusion**: full-image EfficientNet-B0 is the default; replace its prediction **only if** the highest-confidence valid nonhealthy YOLO ROI is labeled **`anthracnose`** and EfficientNet-B0 applied to that ROI predicts **`Anthracnose`**. All details are authoritatively defined in `frozen_policy.json` and `inference.py` — do not reimplement from this prose in production.
- Packaged a portable preprocessing implementation and an isolated inference module. Confirmed matching preprocessing tensors and end-to-end reference predictions independently.

### Phase D — freeze, official test, remote backup

- Frozen release `cucumber-model-v1.0.0` and policy **before** using original reserved test.
- Opened/evaluated the locked 4,192-image reserved test **once** for the final official release report. Its result is archival evidence, not an ongoing development metric.
- Created/uploaded `cucumber-ai-inference-package-v1` and `cucumber-final-test-evidence-v1` to private Kaggle; their files were backed up and verified by remote checksums during the project.

### Phase E — manual/academic-source external evaluations

- User manually tested 16 Purdue University-source photos: **9/16 correct (56.25%)**.
- A small pilot included Cornell/Purdue/Pacific Pests/Fukuoka photos; 4 photos loaded and 3 were predicted as their source labels. This was **not** an independent conclusion and had two broken download links.
- Another university-source audit downloaded **14/14** images. **One was an exact match to a TRAIN image** (`UMD_BW_01`), so it was excluded from the external screened pilot. Hybrid **9/13** and full-image EfficientNet **8/13** on the remaining images.
- A five-image detailed error review compared full and ROI Top-3 predictions. It showed pronounced errors for Anthracnose, Bacterial Wilt and Gummy Stem Blight, plus one case that the selective Hybrid corrected.
- Produced a `v1.1` **data-gap / development readiness** report and began planning new-source acquisition. **No new `v1.1` training was performed.** A proposed Wikimedia candidate-acquisition cell was supplied but its execution/completed outputs were **not confirmed**.

### Phase F — archive rescue and deployment smoke test (2026-10-30)

- The current Kaggle session did **not** show many previous `/kaggle/working` directories. This means those artifacts were unavailable **in that session**; it does not imply loss of the separately saved remote datasets.
- Audited the user's **four legacy notebooks** structurally; valid Jupyter files, preserved together in an archive.
- Listed **10 private Kaggle backup datasets** successfully. Subsequent remote inference-package download initially hit a path-layout assumption, not a demonstrated corrupt file.
- Recovered the nested package directory from its ZIP, verified the expected **manifest SHA** and **nine hashed packaged files**. Standalone smoke test initially failed because Ultralytics was not installed in the current environment. Installing the package's pinned `ultralytics==8.4.192` resolved that issue.
- **Independent Python process runtime: PASS**; correct JSON keys, `model_version`, inference execution. A synthetic solid-color image produced `{"predicted_class":"Powdery_Mildew","confidence":25.32,"status":"accepted","model_version":"cucumber-model-v1.0.0"}`. This is proof of *runtime function*, not agricultural correctness.
- User reported saving the current Kaggle notebook Version. Its complete local `.ipynb` export and all older experiment output folders were **not independently inspected** in this handoff.

---

## 4. Final data and split facts

| Split | Records | Function | Allowed development use |
|---|---:|---|---|
| Train | **19,566** | Model training / fine-tuning | Can use for new development, respecting data rights and provenance |
| Validation | **4,193** | Previous model/temperature/policy development | Existing past-use data; can be used transparently as development data, not as a fresh holdout |
| Original locked test | **4,192** | Frozen `v1.0.0` official test | **DO NOT reopen for tuning, selection, calibration, or new v1.1 claims** |
| **Total** | **27,951** | Merged approved six-class split counts | Counts alone do not prove source independence |

- Split counts were rechecked on the live Kaggle mounted `dataspliting` data in the backup audit: 19,566 / 4,193 / 4,192.
- Sources were cleaned/deduplicated and prepared using manifests/group separation in the saved pipeline. Do not claim full **specimen/session/source** independence simply from a hash or group-disjoint result.
- Auditing 23,759 train/validation images created a SHA-256 + flip-invariant 64-bit dHash reference index. dHash ≤5 was treated as a **suspected visual duplicate flag**, NOT exhaustive leakage exclusion. The original test pictures were not inspected as part of this audit.
- Merged “raw” Kaggle folder means the classification **image pool already assembled for this project**, NOT the full historical untouched D1–D7 archives; preserve both if research reproducibility matters.
- DO NOT train from unlabeled/uncertain external photos merely because their filenames or search terms imply a disease.

---

## 5. Model technical specifications

### 5.1 Full-image classifier

| Property | Frozen value / evidence |
|---|---|
| Architecture | `torchvision` EfficientNet-B0, six-class head |
| Input | PIL RGB, EXIF orientation corrected as applicable |
| Preprocess | Aspect-ratio-preserving thumbnail to **224×224**, neutral padding to square, `ToTensor`, ImageNet normalization |
| ImageNet mean | `(0.485, 0.456, 0.406)` |
| ImageNet std | `(0.229, 0.224, 0.225)` |
| Calibrated temperature (full-image) | `T = 0.53787` from recorded pipeline |
| Main inference weights | `bestmodel.pt` inside frozen deployment package |
| Training best checkpoint | `efficientnet_b0_best_model.pt` in separate EfficientNet backup |

The standalone `portable_preprocessing.py` was verified against the original transform with **9/9 synthetic tensor-equality cases** and **24/24 genuine validation-photo cases**. Do not replace it with a convenient generic resize/center crop, which changes inference semantics.

### 5.2 YOLO11n auxiliary detector

| Property | Frozen description |
|---|---|
| Architecture | Ultralytics YOLO11n |
| Categories | `angular_lesions`, `anthracnose`, `healthy`, `leaf_miner` |
| Input | RGB image for lesion proposals |
| Detector operating settings | Recorded: confidence `0.25`, IoU `0.70`, image size `640`; consult frozen policy for authoritative implementation |
| ROI geometry | Detector box with approximately 25% relative margin; reject geometrically invalid tiny crops |
| Final weights | `lesion_detector_yolo11n.pt` in inference package |
| Training artifacts | Separate YOLO dataset backup contains `best.pt`, `last.pt`, `data.yaml`, `args.yaml`, `dataset_manifest.csv`, results/logs |

Detector categories **do not equal the six disease-output classes**. YOLO is not a universal five-disease classifier; a detector output alone should never be displayed as a diagnosis.

### 5.3 Frozen selective fusion policy

1. Compute EfficientNet prediction for the original full image.
2. Run YOLO on the source image and locate the highest-confidence eligible nonhealthy ROI.
3. Run EfficientNet on a valid selected crop.
4. **Switch to ROI result only for the specifically authorized `anthracnose` detector + `Anthracnose` ROI-classifier agreement.**
5. Otherwise retain full-image result.
6. No separate kNN OOD rejection or leaf-miner-triggered unsupported classification is active in this frozen version.

This behavior was selected before original test use. **Do not change thresholds, crop strategy, or fusion logic in v1.0.0**. For a changed method, create a separately versioned `v1.1` candidate and fresh evaluation protocol.

---

## 6. Output contract for backend/mobile

### Successful Python inference (existing behavior)

```python
from pathlib import Path
from PIL import Image
from inference import CucumberHybrid

package = Path("/path/to/cucumber_inference_package_v1")
model = CucumberHybrid(package_dir=package)  # load once during backend startup
with Image.open("/path/to/cucumber_leaf.jpg") as im:
    result = model.predict(im.convert("RGB"))
print(result)
```

**Note:** the snippet illustrates the documented API; match EXIF handling and image validation in the real server to the package's actual implementation and perform integration tests.

**Exact four response keys:**

```json
{
  "predicted_class": "Downy_Mildew",
  "confidence": 94.20,
  "status": "accepted",
  "model_version": "cucumber-model-v1.0.0"
}
```

- `predicted_class`: one of the six exact class labels above; on a supported inconclusive path the contract may use `"Not Supported"`.
- `confidence`: **percentage** in range 0–100, NOT 0–1; an estimate, NOT a guarantee.
- `status`: observed contract uses `accepted` or `inconclusive` (ensure invalid-image handling is defined in the backend instead of assuming every error reaches this contract).
- `model_version`: exact string `cucumber-model-v1.0.0` for frozen v1.
- The sample response is illustrative, not an actual diagnosis of any user photograph.

**Crucial safety finding:** a synthetic 448×448 solid-color image was accepted and labeled `Powdery_Mildew` at 25.32% in a smoke test. So `accepted` must not be presented as “this is definitely a cucumber leaf.” Unknown-plant/unknown-disease detection is **not delivered**. Weak/noisy images should be guided toward retake or expert review in the application even when the model produces a class.

### Proposed HTTP contract — NOT IMPLEMENTED

- Candidate endpoint: `POST /api/v1/cucumber/predict` accepting a single `multipart/form-data` image. This path is a **design proposal**, not an existing endpoint.
- Backend returns the exact four prediction fields on accepted inference; separate documented HTTP error statuses for invalid uploads/timeouts/internal errors.
- Enforce permitted formats (`JPEG`, `PNG`, optionally `WebP` after testing), byte-size and pixel limits, MIME + magic-byte verification, decompression-bomb protections, and request timeout.
- Load models once on startup; define warmup, concurrency, CPU/GPU behavior, dependency pinning and monitoring.
- Add `GET /health` or `GET /ready` checks as deliberate design choices, not assumed existing functions.
- Add automated contract, integration, negative-input and deployment tests, including failed decode, unsupported file, huge image, repeated requests, and reproducible output version.
- Keep backend-side attribution and decision-making separate from sensor rules. No auto-spraying or treatment triggers.
- When upgrading to `v1.1`, support simultaneous or rollback-selectable versions; do not silently repoint a `v1.0.0` name to new weights.

**Mobile app path:** Mobile photo/camera UI → upload to backend → backend calls inference → return result and cautionary UI. Offline on-device inference **requires a separate export, performance tests, and equivalence checks**; none have been proven for this frozen package.

---

## 7. Evaluation results and what they really mean

### 7.1 Original locked test — historical official evidence

| Frozen branch | Correct / total | Accuracy | Macro F1 | Meaning |
|---|---:|---:|---:|---|
| EfficientNet-B0 full-image | **4,157/4,192** | **99.17%** | **0.9911** | Original internal reserved split |
| Frozen selective Hybrid | **4,156/4,192** | **99.14%** | **0.9909** | Original internal reserved split |

The selective Hybrid was **one image worse overall** than full-image EfficientNet on the locked test, despite helping in some external examples. Neither figure proves performance on new farms, phones, seasons or severe images.

#### Hybrid performance by class on the original test

| Class | Correct / original-test count |
|---|---:|
| `Anthracnose` | 791/792 |
| `Bacterial_Wilt` | 645/652 |
| `Downy_Mildew` | 792/797 |
| `Healthy` | 1124/1130 |
| `Powdery_Mildew` | 319/325 |
| `Gummy_Stem_Blight` | 485/496 |
| **Total** | **4156/4192** |

The original test is **frozen and already consumed**. Do not rerun/relabel it to optimize the release or compare with `v1.1` as though it were a fresh untouched holdout.

### 7.2 Development/auxiliary detector evaluation (not the final held-out test)

- Earlier Roboflow-associated external **development** batch included **244 known** examples (108 Anthracnose and 136 Healthy). Full-image accuracy: **197/244 = 80.74%**. Selective Hybrid: **229/244 = 93.85%**. These are not a representative six-class field-validation result.
- A candidate leaf-miner rejection policy recognized 28/28 leaf-miner examples in that setup but incorrectly rejected known good leaf images; another validation check showed **395/4193 known** rejected. Therefore the aggressive leaf-miner/OOD gate was not frozen into v1.
- kNN/feature-space OOD analyses were exploratory, with no validated final unknown-disease threshold. Do not reactivate old OOD logic just because an experimental notebook exists.

### 7.3 Manual Purdue images

| Source | Correct / attempted | Caveats |
|---|---:|---|
| Purdue University cucumber disease page — user-collected photos | **9/16 = 56.25%** | Small source-specific selection; image-level labels and duplicate relations not exhaustively independently adjudicated |

Recorded class detail: Anthracnose 2/2; Bacterial Wilt 3/5; Downy Mildew 2/5; Gummy Stem Blight 0/1; Powdery Mildew 2/2; Healthy 0/1. This is a warning signal, not a precise field-accuracy estimate.

### 7.4 Academic/university photos audit

- **14/14 images downloaded** (UMD, LSU, NC State, INRAE).
- `UMD_BW_01` was an **exact SHA-256 train-data overlap** and excluded.
- On the remaining **13 screened images**: EfficientNet full **8/13 = 61.54%**, Hybrid **9/13 = 69.23%**.
- “Screened” means searched for exact and limited perceptual matches to **TRAIN + VAL**; it does NOT establish fully independent data capture, expert diagnoses, zero overlap with every historical source, or a balanced benchmark.

| Source-caption class | Hybrid correct / screened |
|---|---:|
| Anthracnose | **1/3** |
| Bacterial Wilt | **1/2** |
| Downy Mildew | **4/4** |
| Powdery Mildew | **2/2** |
| Gummy Stem Blight | **1/2** |
| Healthy | **0/0 — no examples** |

### 7.5 Detailed five-case root-cause review

| Image ID | Source label | Full-image Top-1 | ROI Top-1 | Hybrid | Main observation |
|---|---|---|---|---|---|
| `LSU_ANTH_01` | Anthracnose | Powdery 82.86% | Gummy 95.20% | **Wrong: Powdery** | Complex multi-leaf/severe lesion background; different predictions do not establish the root cause |
| `NCSU_ANTH_01` | Anthracnose (image-caption provenance needs review) | Downy 96.59% | Bacterial 96.18% | **Wrong: Downy** | ROI only 55×53; severe full/ROI disagreement; validate source-to-image label correspondence |
| `UMD_BW_02` | Bacterial Wilt | Healthy 57.93% | Healthy 57.93% | **Wrong: Healthy** | No YOLO ROI; Bacterial Wilt a strong second option (41.55%); symptoms may require whole-plant/systemic context |
| `INRA_GUMMY_01` | Gummy Stem Blight | Powdery 55.20% | Powdery 55.20% | **Wrong: Powdery** | Small 300×222 image; Gummy third at 12.12%; diagnosis/source should be checked |
| `UMD_ANTH_01` | Anthracnose | Healthy 35.56% | Anthracnose 67.91% | **Correct: Anthracnose** | Case where frozen selective ROI logic helped |

**Root-cause interpretation (hypotheses, not proven diagnoses):** domain shift; highly correlated acquisition contexts/background/lighting; similar visible symptoms; whole plant versus single leaf; tiny ROI losing context; possible label provenance errors; high-confidence incorrect classes. This is **not** demonstrated to be a broken checkpoint or changed preprocessing. A previous research report on a *different historical four-class pipeline* also found background/color shortcut risks; do not project its quantitative results onto this six-class model as if they were new tests.

---

## 8. Research-readiness and development status

### Current status

- **`v1.0.0` frozen inference:** backed up, restores and runs. For **research/prototype use** with warnings.
- **Backend HTTP API / Mobile UI:** implementation/integration pending.
- **`v1.1.0`:** proposal and data-gap analysis only. **No improved weights trained; no new external holdout evaluated.**
- **Actual field deployment:** not approved/established by evidence.

### Specific improvement targets

1. **Generalization** to independent cucumber leaves under different farms, cameras, backgrounds, lighting, leaf maturity, and disease stages.
2. **Anthracnose** confusion with Downy/Powdery; improve verified diverse cases and inspect ROI pathology relevance.
3. **Bacterial Wilt** confusion with Healthy and challenges of diagnosing systemic wilt from a single leaf.
4. **Gummy Stem Blight** low-resolution and symptom overlap.
5. **Healthy**: reliable new external negatives and confound control — no Healthy examples in 13-image screened pilot.
6. **Confidence/rejection safety:** handle unsupported plant photos, mixed/multiple disease, visually ambiguous cases, and unknown diseases without unacceptable known-class rejection. No arbitrary low-confidence threshold may be presented as validated OOD detection.
7. **Label and acquisition provenance:** exact plant host, leaf vs fruit/whole plant, source, image capture session, annotator, license and verified diagnosis when possible.
8. **Auditability and reproducibility:** save image-level predictions, complete split/version manifests, model hashes, errors, experiment scripts and independent copies.

### Ordered `v1.1` execution plan — MUST follow in order

**Gate V11-0 — Archive/compatibility baseline**
- Lock `v1.0.0` hashes, original test reports, class-index mapping and 4-field JSON contract.
- Gather available source code, merged images, frozen split manifests, relevant training checkpoints, original detector annotations and existing external audit reports. Record missing artifacts **as missing**, not silently reconstructed.
- Audit source licenses; do not redistribute licensed source images outside permitted terms.

**Gate V11-1 — Ground-truth and data diagnostics**
- Inspect source composition by disease and by acquisition/capture group; find near-duplicate clusters, questionable labels, class-source correlations, color/background shortcut effects, stage/host/scope mismatch and disease confusion.
- Use independent or two-rater disease-label review where possible. Keep suspicious labels out of automatically trusted training sets.
- Reconfirm whether leaf-only or whole-plant images are within target input scope; Bacterial Wilt may require context beyond one leaf.

**Gate V11-2 — New data acquisition (development only)**
- Collect **diverse new** cucumber disease/healthy photos; exploratory collection targets previously discussed: **50 per class** across **at least 3 distinct source groups per class**. These are planning targets, NOT statistically justified sample sizes.
- Priority sources/classes: Anthracnose, Bacterial Wilt, Gummy Stem Blight, Healthy. Expand Downy and Powdery source diversity despite good tiny-pilot results.
- Preserve original files and machine-readable manifest: URL/publication, download date, uploader/photographer, license, source group/session, host, leaf/fruit/whole plant, label review, SHA-256, duplicate family.
- Never simply relabel a different condition as one of the six diseases. Use actual supported source captions and expert review.

**Gate V11-3 — Freeze a NEW independent benchmark**
- Before experimenting, identify a **fresh external holdout** not used in v1 test, Purdue manual test, the 14-image academic pilot, or model selection. Ideally source/group/capture-disjoint and includes Egyptian farm/greenhouse photos from multiple sessions/phones.
- An initial target previously proposed was **30 independently labeled samples/class**, but this alone is NOT enough to claim statistical precision or comprehensive external validity. Use a defensible sample-size, label and diversity plan for final claims.
- Keep the holdout locked during model selection. No OOD threshold selection on it.

**Gate V11-4 — Improve model candidates, on DEV only**
- Start from EfficientNet-B0 checkpoint; compare baseline frozen full-image against careful fine-tuning with source diversity/balancing and appropriate augmentation. Preserve same class names unless a versioned task redesign is approved.
- Reassess Hybrid ROI only after reviewing failure cases and detector label mapping; test crop size/context and unknown detector classes on development data. Avoid unproven auto-switching to wrong ROI labels.
- Evaluate with grouped/source-disjoint development folds, macro-F1, per-class recall/precision, confusion matrices, confidence error, and high-confidence mistakes; record inference latency and cost.
- Calibration, abstention and OOD gates must be evaluated independently on enough known/unknown examples. They are **safety layers**, not an assumed accuracy fix.
- More complex hierarchy/detector architectures only if supported by analysis; not automatically necessary.

**Gate V11-5 — Freeze, evaluate, then hand off**
- Freeze chosen weights, preprocessing, class mapping, calibration, selective fusion/OOD policy and manifests **before** opening the new external holdout.
- Evaluate exactly according to preregistered protocol. Report per-class and per-source performance with uncertainty, sample counts, and failure cases. No retrospective tuning on holdout.
- Publish `v1.1.0` inference package with its own hashes, README, model card, API compatibility and rollback plan. Keep `v1.0.0` untouched.
- Integrate only after contract/unit/integration/production environment smoke tests and transparent user-facing limitations.

### What has NOT happened

- No confirmed completion of new Wikimedia download/acquisition cell; do not count proposed candidates as verified training samples.
- No finalized `v1.1` dataset, train run, external benchmark, new OOD gate, deployment model or medical/agronomic approval.
- No proof that just increasing dataset size will resolve the generalization gap.

---

## 9. Canonical remote links — for backend and for development

All Kaggle datasets listed are controlled by the user's private Kaggle account and may require authentication. A link is a **canonical source location**, not proof that its entire contents are already on the user's PC. Preserve version numbers/checksums when downloading.

### 9.1 Required for backend/app (server-side) — verified deployment source

| Purpose | Link | Status |
|---|---|---|
| **Frozen inference package `v1.0.0`** | https://www.kaggle.com/datasets/abdelrahmanmohafez/cucumber-ai-inference-package-v1 | **VERIFIED: ZIP restored, manifest SHA and 9 covered assets matched, Python runtime PASS** |
| **Original final-test evidence** | https://www.kaggle.com/datasets/abdelrahmanmohafez/cucumber-final-test-evidence-v1 | **REPORTED remote backup verification; current listing accessible** |

**Inference package complete inventory (10 files under `cucumber_inference_package_v1/`):**

```text
cucumber_inference_package_v1/
├── bestmodel.pt                    # EfficientNet-B0 trained weights
├── lesion_detector_yolo11n.pt      # YOLO11n trained weights
├── inference.py                    # entrypoint / frozen fusion
├── portable_preprocessing.py       # identical portable transform
├── frozen_policy.json              # authoritative classes/policy/temperature
├── package_manifest.json           # hashes of other nine package files
├── verify_standalone.py            # independent package verification
├── requirements.txt                # deployment dependency pins
├── environment.json                # recorded environment metadata
└── README.md                       # package instructions
# The outer downloaded ZIP also includes backup_receipt.json at ZIP root.
```

**Recorded runtime `requirements.txt`:**

```text
torch==2.11.0
torchvision==0.26.0
ultralytics==8.4.192
Pillow==13.0.0
numpy==2.1.3
```

The successful independent smoke test installed the missing `ultralytics==8.4.192` in a preexisting Kaggle Python environment. It did **not** establish a fresh-container install of every exact pin across operating systems; check PyTorch wheel support and versions in target backend deployment.

### 9.2 Development and training backups — remote listing verified, full mirror not verified

| Asset | Canonical Kaggle link | What it is for |
|---|---|---|
| EfficientNet best/last/history | https://www.kaggle.com/datasets/abdelrahmanmohafez/cucumber-ai-checkpoints-v1 | Fine-tuning, training-state recovery, source comparison |
| ResNet18 checkpoints | https://www.kaggle.com/datasets/abdelrahmanmohafez/cucumber-resnet18-checkpoints-v1 | Baseline model comparison / alternative architecture |
| MobileNetV3-Large checkpoints | https://www.kaggle.com/datasets/abdelrahmanmohafez/cucumber-mobilenetv3-large-checkpoints-v1 | Lightweight model comparison |
| YOLO11n detector training artifacts | https://www.kaggle.com/datasets/abdelrahmanmohafez/cucumber-lesion-detector-yolo11n-v1 | Detector checkpoint, training config, manifest and logs |
| Calibration & experimental OOD | https://www.kaggle.com/datasets/abdelrahmanmohafez/cucumber-calibration-inputs-v1 | Stored logits, embeddings, feature kNN experiments, per-class evaluation |
| Merged image dataset | https://www.kaggle.com/datasets/abdelrahmanmohafez/cucumber-merged-raw-v1 | Six-class image pool used for training/splitting |
| Cleaning and split manifests | https://www.kaggle.com/datasets/abdelrahmanmohafez/dataspliting | `CLEANING_V1/`, `SPLIT_V1/` and training/validation/test manifest records |
| Earlier external screening | https://www.kaggle.com/datasets/abdelrahmanmohafez/cucumber-external-screening-v1 | Prior source-screening reports |
| Annotated detector source (confirm exact version/license) | https://universe.roboflow.com/thesis-project-vwjro/cucumber-leaf-disease-tcqop | Original detector annotations and provenance |

**Remote listing evidence (2026-10-30):** all ten key Kaggle dataset listings succeeded; EfficientNet best/last/history names and YOLO `best.pt`, `last.pt`, `data.yaml`, `args.yaml`, `dataset_manifest.csv`, `results.csv` showed in listings. ResNet18 and MobileNetV3 best checkpoints also appeared. One local audit said “0/0 required” for several datasets simply because that script did not specify mandatory filenames; later scripts checked key filenames. Never equate that string with a comprehensive verified backup.

### 9.3 Original/historical datasets D1–D7

| ID | Historical source page | Usage caution |
|---|---|---|
| D1 | https://data.mendeley.com/datasets/y6d3z6f8z9/1 | Has leaf + fruit classes; extract leaf-label candidates carefully |
| D2 | https://www.kaggle.com/datasets/kaushigihanml/cucumber-leaf-disease-dataset | Healthy / Downy / Powdery; inspect acquisition-source distribution |
| D3 | https://data.mendeley.com/datasets/n67gctmjyj/3 | Multicrop imagery; preserve species mapping |
| D4 | https://huggingface.co/datasets/uqtwei2/PlantWild | PlantWild v2; preserve original license; noncommercial/no-derivatives restrictions may apply |
| D5 | https://zenodo.org/records/8105154 | Nutrient deficiency / healthy; not interchangeable with five-disease labels |
| D6 | https://www.kaggle.com/datasets/farahseifeld/greenhouse-cucumber-growth-stages | Growth/health state; not pathogen-specific |
| D7 | https://data.mendeley.com/datasets/mb3vnhpk8z/1 | Healthy/affected only; not pathogen-specific |

**More historical source material:** eight large `tanvirujjaman`-provided class archives (Anthracnose, Bacterial Wilt, Belly Rot, Downy Mildew, Gummy Stem Blight, Healthy Leaves, Powdery Mildew, Pythium Fruit Rot) were investigated/locally downloaded during the earlier preparation process. Their **exact upstream Kaggle dataset slug/version and incorporation into final image manifest are not independently established in this handoff**. Do not assert that every historical original ZIP has been preserved solely because the merged final image pool exists. Keep the originals on the owner's PC and recover source/version metadata if a complete historical audit is required.

### 9.4 Code / notebooks / other references

- **Current Kaggle pipeline (user reports a saved Version):** https://www.kaggle.com/code/abdelrahmanmohafez/cucumber-model-pipeline-v2/edit  
  **Must export** `.ipynb` locally with latest cells; review Version History/Output versions for previous experimental folders.
- **Historical private GitHub repository:** https://github.com/abdelrahmanmohamedhafez7-droid/cucmber-disease-_model (private and not accessible for remote file verification through this handoff).
- Prior ChatGPT conversation packaged eight local notebooks and seven training/experiment scripts plus root documentation as `ChatGPT_Cucumber_AI_Archive_Preparation.zip`. **This preparation ZIP intentionally does NOT contain model binaries, huge image datasets, or the current full Kaggle notebook.**

---

## 10. Notebook inventory and source-code boundaries

### Verified old Jupyter notebooks (user uploaded; structure inspected)

| File | Cells | Notes |
|---|---:|---|
| `Cucumber_Disease_Classification_01.ipynb` | 37 | Historical work; fully duplicated code-cell content inside Notebook 02 |
| `cucumber-disease-classification-02.ipynb` | 42 | Historical continuation; both files kept for provenance |
| `cucumber-disease-classification-03.ipynb` | 21 | Historical training/evaluation and V2 data audit; an old `FileNotFoundError` occurs in one saved output |
| `cucumber-disease-classification-04.ipynb` | 6 | Recovery workflow for historical Notebook 03 v3 checkpoints in a prior Kaggle session |

Historic Notebook 03 discussed EfficientNet-B0, ResNet50 and Swin-T and a different development state; those are **NOT** the current ResNet18/MobileNetV3-Large comparison by default. Weights are not stored in `.ipynb` JSON output merely because evaluation cells mention them.

### Other available recorded source files

- `CUCUMBER_Kaggle_EfficientNet_B0_Live_AutoBackup.ipynb`
- `CUCUMBER_Kaggle_ResNet18_Live_AutoBackup.ipynb`
- `CUCUMBER_EfficientNet_B0_Modular_Training.ipynb`
- `CUCUMBER_MERGED_RAW_V1_Builder.ipynb`
- `CUCUMBER_ResNet18_SAME_NOTEBOOK_Run.py`
- `CUCUMBER_MobileNetV3_Large_SAME_NOTEBOOK_Run.py`
- `CUCUMBER_EfficientNet_Feature_KNN_OOD_SAME_NOTEBOOK.py`
- calibration and merging helper scripts; see ChatGPT preparation archive for exact filenames and SHA manifest.

**Missing from confirmed local handoff:** export of the latest complete Kaggle Notebook, some prior-session `/kaggle/working` experiment folders, and historical special-source ZIPs. If a file is merely listed in code, it may still need downloading.

---

## 11. Model reproducibility and integrity anchors

| Object | Known SHA-256 / validation | Interpretation |
|---|---|---|
| `package_manifest.json` | `b9c8f8b02de1860ff383dbb681b7a999a77f0b1004bf6867c2b67e4e0c5f6d8f` | Recorded *exact manifest* hash; 9 referenced file hashes matched upon restore |
| `frozen_policy.json` | `1e2df3ace0b9f5214b8ce3e8406e56ea8af9099552feb37b20ee3c2144e0a530` | Frozen policy identity; compare actual bytes |
| `portable_preprocessing.py` | `f51de68704318c4c053d748824c9d30a4f7373bf73a81e968963ce58087df014` | Recorded portable source identity |
| `final_test_summary.json` | `77c935721a509cfa4b8d715b83d741f3fbc9325859f9547333bd4aafd5c30d3f` | Historical official evidence digest |
| Output validation | 33/33 reference predictions matched standalone implementation | Independent process reference comparison (reported in prior session) |
| Runtime restoration (2026-10-30) | Inference ZIP downloaded, nested folder extracted, manifest verified, 9/9 file hashes pass | Remote restore verified |
| Runtime Python smoke test | `OUTPUT_CONTRACT: PASS`, `MODEL_VERSION: PASS`, `INFERENCE_EXECUTION: PASS` | Software worked after installing Ultralytics; NOT clinical/agronomic correctness |

### Exact portable package location when downloaded

```text
<your-download-folder>/cucumber_inference_package_v1/
```

During Kaggle recovery it was:

```text
/kaggle/working/CUCUMBER_RESTORE_VERIFY_V2/
  inference_restored/cucumber_inference_package_v1/
```

The original failed restore check assumed the manifest was at the ZIP's top level. The actual bundle had a nested `cucumber_inference_package_v1/` directory, and the corrected second verification passed. A later runtime failure was due to missing `ultralytics`, resolved by installing the required version. **Neither event is evidence of damaged weights.**

---

## 12. Backup/archival gap register — do not close without evidence

| Gap ID | Missing / uncertain item | Why it matters | Required action | Blocking backend AI inference? |
|---|---|---|---|---|
| `B-01` | Current Kaggle `.ipynb` **downloaded to PC** (saved Version reported) | Preserve all modern code/cell order | Export current notebook locally and checksum | **No**, package runs |
| `B-02` | Original previous-session `CUCUMBER_EXTERNAL_GENERALIZATION_AUDIT_V1/` per-image CSV/gallery/fingerprints | Reproducible research, error reanalysis | Recover saved Version Output; otherwise reconstruct **as new run**, noting difference | No |
| `B-03` | `CUCUMBER_V11_DATA_READINESS_V1/` original JSON/MD/case review outputs | Next-research provenance | Recover or recreate from recorded outcomes; mark recreated copies | No |
| `B-04` | `FINAL_PIPELINE_CANDIDATE_V1/` and earlier detector experiment intermediate outputs | Full experiment history | Check saved version; compare against final package/policy | No |
| `B-05` | `LESION_DETECTOR_DATA_V2/` images and YOLO-format labels | Refit detector and exact reproduction | Back up actual converted data + source annotations or deterministic build script | **No** for frozen inference; YES for exact detector retraining |
| `B-06` | Full local/independent mirror of model checkpoints and source datasets | Failure recovery outside Kaggle | Download ZIPs to PC, verify CRC/hashes, replicate to independent storage | No for already remote-restored inference |
| `B-07` | Full historical original D1–D7 archives and large `tanvirujjaman` source version identities | Research provenance/license compliance | Preserve originals, version metadata, hashes and licenses | No for frozen inference |
| `B-08` | Backend API, Docker, operating-system runtime tests | Production integration | Build service, test install, performance, errors, auth | **YES for deployed API**, not for isolated Python call |
| `B-09` | Verified clean, source-independent field data and labels for `v1.1` | Trustworthy generalized performance | Collect, review, split, freeze before training | **YES for credible v1.1 performance claim** |
| `B-10` | Full end-to-end API/app contract tests and safe failure UX | Integration safety | Upload request tests, response/timeout tests, human override | YES for released app |
| `B-11` | Frozen `v1.0.0` and future `v1.1` roll-back/versioning strategy | Safe updates | Versioned model service and release manifest | Recommended before production |
| `B-12` | Complete original source licensing rights for redistribution | Legal/research reuse | Verify each provider's license before repackaging images | Can block redistribution or deployment depending on terms |

### Recovery priorities

- **P0 for immediate backend handoff:** original verified inference package, accurate README/requirements, Python smoke test, safety limitations. **Already evidenced**.
- **P0 for not losing research work:** local export of current `.ipynb`, saved Version Outputs, and independent download of important remote files. **Not all verified**.
- **P1 for actual app release:** HTTP API, validation, latency, rate/concurrency, versioning and user-facing warnings.
- **P1 for improvement:** full processed data, exact labels, source provenance, YOLO labels, grouped split diagnostics, new expert-reviewed development/holdout data.

### Two-copy retention recommendation

Keep original Kaggle datasets plus a second independently recoverable copy on the owner's PC/external drive or separate cloud storage. A Kaggle listing, Draft Saved notice, or 0.13 MB session-only ZIP is **not** a complete archive. Never include API keys/secret files inside backups or GitHub commits.

---

## 13. How to check that this archive is genuinely complete

**For inference deployment:**

1. Download the inference ZIP from canonical link; extract its nested folder. Preserve original ZIP too.
2. Verify `package_manifest.json` exact hash; compare the nine referenced file hashes; ensure all ten package files exist.
3. Use a clean Python process, install compatible requirements, instantiate `CucumberHybrid`, execute deterministic software smoke test; confirm four output keys and exact model version.
4. Verify image security handling, invalid input, CPU/GPU install, latency/memory on the target deployment host. The prior Kaggle smoke test does NOT substitute for this.
5. Keep a working rollback copy of frozen `v1.0.0` before trying `v1.1`.

**For development/training:**

1. Download and CRC/hash-verify checkpoints for EfficientNet, ResNet18, MobileNetV3-Large, YOLO, and calibration archives.
2. Download merged image data and split manifests; count rows, resolve paths, sample file readability, check class order and source provenance **without rerunning original test inference**.
3. Verify the actual YOLO images/annotations exist (a `dataset_manifest.csv` is not identical to the images and label text files).
4. Save notebook source, dependent scripts and package locks; identify non-reproducible intermediate outputs.
5. Secure new `v1.1` development images and separate untouched test, documented by source and license.
6. Test one clean restore on an independent environment and produce `SHA256SUMS.txt` or equivalent machine-readable inventory.

**Full archive cannot be called `100% complete` until these checks are evidenced.**

---

## 14. Decision history and scientific constraints

- Original benchmark result and policy are **locked**. No after-the-fact tweaking and re-reporting of original test accuracy.
- Data from an academic extension page are source-caption labels, not necessarily lab-confirmed diagnoses. Validate exact image provenance; inspect `NCSU_ANTH_01` specifically because the initial linked article may not have been the exact Anthracnose image page.
- The 14-image audit contained an exact training duplicate (`UMD_BW_01`), establishing that public image sources can overlap with training even when they feel “external.”
- Detector ROI should not be assumed superior; on internal test it was very slightly worse and on some small external crops it was confidently wrong.
- `status: accepted` is an inference/policy output, **not a validated leaf/disease quality gate**.
- Fine-tuning using the Purdue/13-image diagnostic cases and then retesting on the same images would not establish new generalization. These are now **used development/audit evidence**.
- The next major scientific bottleneck is *validated source-independent data*, not a missing model architecture or an uninstalled package.
- The backend/app should treat predictions as **advisory**, with uncertainty and manual escalation, not authoritative disease diagnosis or automatic treatment.

---

## 15. Suggested collaboration workflow and ownership

| Workstream | Primary tasks | Deliverable |
|---|---|---|
| AI / ML | Freeze v1, dataset provenance, v1.1 development, external benchmark, release manifest | Versioned model package and report |
| Backend | HTTP upload API, file safety, model loading, error mapping, observability, deployment | API implementation + tests + OpenAPI documentation |
| Frontend/mobile | Photo capture/upload, progress/errors, display tentative result and model version, warning/feedback | Integrated user flow |
| Rules/sensors team | Separate sensor logic; decide whether and how to use *advisory* disease output | Safety-reviewed rule interfaces |
| Research reviewer/agronomist | Confirm disease labels and test-set scope, document limitations | Source-grounded, human-reviewed benchmark |

**App-facing output must not change without a versioned contract.** The existing four-field JSON is the safe compatibility baseline. If the user later needs Top-3 predictions, ROI boxes, severity, or recommendations, define a new versioned schema and write dedicated integration tests. Never silently insert a fabricated nutrient-deficiency output.

---

## 16. Exact next steps for the next AI assistant / engineer

**First reply after reading this file should NOT begin with a new training loop.** Establish what is accessible, then proceed:

1. **Identify which task the user wants next:** (a) backend integration, (b) data backup closure, or (c) v1.1 generalization improvement. If user wants both, plan parallel independent tracks.
2. **Read existing artifacts in this order:** this handoff → frozen package `README.md` / `frozen_policy.json` / `inference.py` → `package_manifest.json` → final-test `FINAL_TEST_MODEL_CARD.md` → cleaning/split manifests → modern notebook → detector config and old reports. Do not infer unsupported behavior from model names.
3. **For backend:** download fixed package, verify manifest, build a thin versioned API with an *unchanged* Python inference function; implement safe image handling, load-once model, validation/errors/limits, tests, and measured latency. Tell app developers exactly what is implemented versus proposed. A deployment smoke test in Kaggle is not a finished REST backend.
4. **For archive:** obtain saved Kaggle Version outputs, export latest `.ipynb`, recover/freeze relevant CSVs, and verify remote model data downloads. Record unrecoverable intermediate outputs honestly. Do not redo original reserved-test inference merely to recreate missing plots.
5. **For v1.1:** start with datasets/source audit and expert-review protocol. Curate new development images and a distinct frozen external benchmark. Use the old manual and academic pilot examples for *error discovery only*, not a fresh final score. Then run controlled comparisons and release new version only after preregistered tests.
6. **For any new AI-generated code:** prefer complete, self-contained Kaggle cells if the owner requests code; print explicit `PASS/FAIL`, preserve exact paths and logs; separate exploratory changes from frozen release. Never report an unexecuted script as tested. Never assert a Kaggle file is durable before checking the saved Version/output or remote Dataset.
7. **Protect privacy/credentials and licenses:** use secrets manager, never embed `KAGGLE_KEY`/tokens in scripts, notebooks, archives or source-control commits; check dataset license before redistribution.
8. **Versioning/integrity:** record checkpoint and preprocessing SHA-256, class order, dataset split digest, frozen policy, dependencies, and code commit. Add a changelog entry for each real new release.

### Acceptance criteria for finishing future tasks

- **Deployment handoff finished** only when external backend receives an uploaded image and returns correct typed JSON plus errors, with tests/health checks, secure handling and monitored deployment on target environment.
- **`v1.1` improvement finished** only when new data provenance and locked benchmark are documented; improved candidate is frozen before new evaluation; performance, reliability and limitations are reported against a fair old-baseline comparison; rollback is retained.
- **Archive finished** only when all required files for the requested scope are recoverable from two independent locations and tested for integrity. Distinguish *deployment archive complete* from *historical research archive complete*.

---

## 17. Final status on 2026-10-30

| Topic | Current decision |
|---|---|
| Saved runtime weights for EfficientNet + YOLO | **VERIFIED PRESENT** |
| Inference package checksum/remote restore | **PASS** |
| Independent process inference/JSON contract | **PASS** |
| Original final test evidence | **PRESERVED, LOCKED** |
| Original reserved-test scientific accuracy | **99.14% Hybrid; internal-data benchmark only** |
| External field generalization | **NOT PROVEN; small pilots show substantial errors** |
| Backend HTTP service + mobile integration | **NOT YET IMPLEMENTED/VERIFIED** |
| Robust arbitrary-photo / new-disease OOD rejection | **NOT VALIDATED** |
| Model `v1.1.0` training and external evaluation | **NOT STARTED / NOT COMPLETED** |
| Full local historical notebooks/datasets/experiment archive | **PARTIAL; see Gap Register §12** |

**One-sentence canonical conclusion:** The six-class cucumber `v1.0.0` AI engine is preserved, reproducibly restorable, and technically callable by a Python backend, but it is a *research prototype* whose external generalization, complete historical backup, API integration, and next improved release still need deliberate work.

---

## Appendix A — Project references / source-of-truth priority

1. **Highest priority for release behavior:** exact bytes inside the frozen inference package + its manifest hashes.
2. **Highest priority for official v1 outcome:** frozen Final Test Evidence files and model card; no retuning after results.
3. **Highest priority for available training data:** `cucumber-merged-raw-v1` and `dataspliting` published Kaggle versions plus source manifests.
4. **Highest priority for new scientific claims:** fresh preregistered source-independent evaluation and verified labels.
5. **Historical notebooks/research reports:** useful context; may reflect earlier four-class systems or unfinished experiments. Interpret in version context.
6. **Chat transcripts and screenshots:** support project chronology, not a replacement for files or reproducible evidence.

## Appendix B — Quick-reference evidence file names

```text
Deployment:
  cucumber_inference_package_v1/{bestmodel.pt,lesion_detector_yolo11n.pt,
    inference.py,portable_preprocessing.py,frozen_policy.json,
    package_manifest.json,verify_standalone.py,requirements.txt,
    environment.json,README.md}

Official locked evaluation:
  FINAL_TEST_MODEL_CARD.md
  final_test_summary.json
  final_test_predictions.csv
  confusion_matrix_full.png
  confusion_matrix_hybrid.png
  evidence_manifest.json
  run_final_test_once.py
  run_state.json

Development backups:
  efficientnet_b0_best_model.pt
  efficientnet_b0_last_checkpoint.pt
  efficientnet_b0_training_history.csv
  resnet18_best_model.pt
  mobilenetv3_large_best_model.pt
  best.pt / last.pt / data.yaml / args.yaml  # YOLO archive
  efficientnet_knn_reference_bank.npz
  efficientnet_ood_eval_embeddings.npz
  efficientnet_val_ood_logits.npz
  SPLIT_V1/train.csv
  SPLIT_V1/val.csv
  SPLIT_V1/test.csv  # preserve, do NOT rerun for selection

Recent research (original prior /kaggle/working session):
  CUCUMBER_EXTERNAL_GENERALIZATION_AUDIT_V1/
  CUCUMBER_V11_DATA_READINESS_V1/
  CUCUMBER_V11_NEW_DATA_ACQUISITION_V1/  # completion NOT confirmed
  FINAL_PIPELINE_CANDIDATE_V1/
  LESION_DETECTOR_EXPERIMENT_V1/
  LESION_DETECTOR_DATA_V2/

Notebook reference:
  https://www.kaggle.com/code/abdelrahmanmohafez/cucumber-model-pipeline-v2/edit
```

*This handoff is a dated technical record, not a warranty of field accuracy or a claim that pending deliverables already exist. Update it after each confirmed backup, integration milestone, or new model release.*
