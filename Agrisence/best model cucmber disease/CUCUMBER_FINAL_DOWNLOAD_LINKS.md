# Cucumber AI — Final source/download links and verification status

Date: 2026-10-30

**Interpretation:** These are the designated source links for frozen v1.0.0 deployment and for v1.1 development. A designated source link is not the same as a locally downloaded, fully mirrored, verified archive. Private Kaggle sources need owner access.

## A. Backend / App (server-hosted inference)

1. **REQUIRED frozen inference package — RESTORE + SHA-256 + subprocess smoke test PASS**
   https://www.kaggle.com/datasets/abdelrahmanmohafez/cucumber-ai-inference-package-v1
   Contains: bestmodel.pt, lesion_detector_yolo11n.pt, inference.py, portable_preprocessing.py, frozen_policy.json, package_manifest.json, verify_standalone.py, environment.json, requirements.txt, README.md. Keep the package folder hierarchy, and the receipt alongside it. Use the exact package files together.
2. **Official frozen model test evidence — previously remotely checked**
   https://www.kaggle.com/datasets/abdelrahmanmohafez/cucumber-final-test-evidence-v1
   Holds final summary, predictions, confusion matrices, model card, test script and receipts/state. Internal hybrid test: 4156/4192; external generalization not established.

For application integration: mobile/web -> backend HTTP API -> Python package. No mobile-native/offline export or actual backend API has yet been validated. Synthetic input produced accepted status; arbitrary/unknown image rejection is not validated. Requirements were not all installed from scratch in a clean production container: runtime passed after installing missing ultralytics in the Kaggle environment.

## B. Development / training archive (source links; remote listings accessible, not all local hashes verified)

- EfficientNet best/last/history: https://www.kaggle.com/datasets/abdelrahmanmohafez/cucumber-ai-checkpoints-v1
- ResNet18 checkpoint and training data: https://www.kaggle.com/datasets/abdelrahmanmohafez/cucumber-resnet18-checkpoints-v1
- MobileNetV3-Large checkpoint and training data: https://www.kaggle.com/datasets/abdelrahmanmohafez/cucumber-mobilenetv3-large-checkpoints-v1
- YOLO11n best/last/config/logs/manifest: https://www.kaggle.com/datasets/abdelrahmanmohafez/cucumber-lesion-detector-yolo11n-v1
- Calibration, logits, embeddings, OOD diagnostics: https://www.kaggle.com/datasets/abdelrahmanmohafez/cucumber-calibration-inputs-v1
- Merged six-class image dataset: https://www.kaggle.com/datasets/abdelrahmanmohafez/cucumber-merged-raw-v1
- Cleaning and Train/Validation/Test split CSVs: https://www.kaggle.com/datasets/abdelrahmanmohafez/dataspliting
- Earlier external screening: https://www.kaggle.com/datasets/abdelrahmanmohafez/cucumber-external-screening-v1
- Original YOLO dataset/annotations (confirm exact version): https://universe.roboflow.com/thesis-project-vwjro/cucumber-leaf-disease-tcqop

## C. Notebooks, code and documentation

- Latest Kaggle pipeline notebook — user reports saved Version; also download the `.ipynb` locally: https://www.kaggle.com/code/abdelrahmanmohafez/cucumber-model-pipeline-v2/edit
- Historical private GitHub repository (cannot verify contents through current GitHub connection): https://github.com/abdelrahmanmohamedhafez7-droid/cucmber-disease-_model
- Four older notebooks + additional training/processing notebooks and scripts + provisional README, MODEL_DOCUMENTATION, req.txt were combined into ChatGPT_Cucumber_AI_Archive_Preparation.zip, in this conversation's download links. This preparation archive DOES NOT contain model weights or large datasets and does not contain the latest complete Kaggle notebook.

## D. Original datasets D1–D7 (historical provenance; not all are required for inference or v1.1 fine-tuning)

- D1: https://data.mendeley.com/datasets/y6d3z6f8z9/1
- D2: https://www.kaggle.com/datasets/kaushigihanml/cucumber-leaf-disease-dataset
- D3: https://data.mendeley.com/datasets/n67gctmjyj/3
- D4: https://huggingface.co/datasets/uqtwei2/PlantWild
- D5: https://zenodo.org/records/8105154
- D6: https://www.kaggle.com/datasets/farahseifeld/greenhouse-cucumber-growth-stages
- D7: https://data.mendeley.com/datasets/mb3vnhpk8z/1

These source sets serve different purposes; D5 is mainly nutrient deficiency, D6 growth/health state and D7 a healthy/affected binary dataset. Not interchangeable with disease-specific six-class labels. Respect license terms. Exact provider URL/version of eight large `tanvirujjaman` original archive subsets still unverified; retain locally held ZIPs and recover metadata if a complete *historical original* archive is required.

## E. Outstanding items (NOT covered by permanent links above)

- Latest pre-reset `/kaggle/working/CUCUMBER_EXTERNAL_GENERALIZATION_AUDIT_V1/` image/CSV/gallery/fingerprint files — check previous Kaggle Version Output files; may require re-creating development audit without rerunning the reserved final test.
- `/kaggle/working/CUCUMBER_V11_DATA_READINESS_V1/` reports and source cases — check previous versions.
- `LESION_DETECTOR_DATA_V2/` transformed YOLO image/annotation training dataset — backup not conclusively verified. `YOLO` checkpoint backup includes `dataset_manifest.csv` and `data.yaml`, which are NOT the same as the full training images + label TXT files.
- `FINAL_PIPELINE_CANDIDATE_V1/` and detector experiment intermediate code/artifacts beyond the frozen package — check versions.
- Real backend API, HTTP contract tests, Docker/deployment lock, validation and OOD handling, appropriate disclaimers, on-device mobile version (if needed) — not shipped in the model package.
- New, independently labeled v1.1 development images and untouched external holdout — not yet built.

## F. Closure check

Keep at least two independent copies (PC and separate backup). After downloading model/checkpoint ZIPs, test extraction and file hashes; verify dataset split CSV paths resolve to image files; export latest `.ipynb` and check saved Version outputs; document anything unrecoverable honestly. Preserve frozen v1.0.0, do not re-run old reserved test for archiving. Backend integration can begin independently; v1.1 can start after documenting gaps.
