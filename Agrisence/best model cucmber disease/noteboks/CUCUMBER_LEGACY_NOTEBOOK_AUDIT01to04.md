# Cucumber Project — Legacy Notebook Verification

## Scope
Four original notebook uploads inspected without executing training or accessing test images. This does **not** verify any remote model backups.

## Verified notebook inventory

| Notebook | Size (MB) | Cells | Code | Cells with saved outputs | Structure |
|---|---:|---:|---:|---:|---|
| `Cucumber_Disease_Classification_01.ipynb` | 9.81 | 37 | 37 | 36 | Valid Jupyter v4 |
| `cucumber-disease-classification-02.ipynb` | 9.82 | 42 | 42 | 40 | Valid Jupyter v4 |
| `cucumber-disease-classification-03.ipynb` | 17.93 | 21 | 21 | 20 | Valid Jupyter v4 |
| `cucumber-disease-classification-04.ipynb` | 3.61 | 6 | 6 | 5 | Valid Jupyter v4 |

## Findings

- Notebook 01 code is completely contained in notebook 02 (37/37 matching source cells); both remain worth preserving as historical versions.
- Notebook 03 includes a historical EfficientNet-B0 / ResNet50 / Swin-T training and image/split audit pipeline; saved outputs are present but checkpoint weights are **not** included in the `.ipynb`.
- Notebook 03 shows one FileNotFoundError when attempting to find `active_v2_development_state.json` (before the later recovery workflow).
- Notebook 04 recorded recovering **three historical model files** from saved Kaggle notebook 03 **version 3**, then verifying their checksums in that session; this is evidence of a previous recovery, **not a new remote verification**.
- These are **not** the notebooks for the current six-class EfficientNet-B0 + YOLO11n hybrid inference workflow.

## What must still be secured before the backup page can be closed

1. Export the current six-class Kaggle notebook `.ipynb` and make a durable copy of the new External Audit and V1.1 reports (previous working folders are absent in the new runtime).
2. Verify current remote Kaggle datasets (inference package, final test evidence, three model checkpoints, detector, calibration, raw and splits). Prefer downloading and checking hashes for small/high-value packages.
3. Confirm the saved Kaggle notebook 03 version 3 still exposes the three **historical** model checkpoints, if retaining those experiments matters.
4. Preserve transformed YOLO data and its annotations or the deterministic rebuild recipe, with source license and provenance.
5. Download an archive to a computer or independent cloud location and test extraction; a ZIP of just two small files is **not** a full-project backup.

## SHA-256 manifest

- `Cucumber_Disease_Classification_01.ipynb`: `5e4b7dd33aa969bd99c63ca48a5f65879c2d10a2060a416577c2b418d3664f7d`
- `cucumber-disease-classification-02.ipynb`: `db7951add4088375eee5b1acb3ea8215a8c39fab4a8cdfed42477617da9eb206`
- `cucumber-disease-classification-03.ipynb`: `5961463922d72b428ebe9027ad02332d33988bb333f2e50e3314e9f65ac962b6`
- `cucumber-disease-classification-04.ipynb`: `ea8e632ff74e0a71ce0d8126f4ecf11a4c95af19842f9a248d576428fcc454da`
