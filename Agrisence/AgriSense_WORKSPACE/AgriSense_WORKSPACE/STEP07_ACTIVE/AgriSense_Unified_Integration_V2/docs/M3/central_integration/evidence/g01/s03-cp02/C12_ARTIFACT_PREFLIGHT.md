# S03-CP02 — C12 artifact preflight against the immutable P1 subject

Checkpoint: `GC_S03` / CP02. Scope: host-only, read-only, no network.

Subject: P1 executable `f2b79f4580686f2c9b71614b335bb06bd35d9e1f`,
tree `00fbfa908edb1cc0da76b8ddca8ef21e2c68f1d7`.

Manifest: `docs/M3/.../CP06-E/artifacts.json`, blob
`a91cb755f28cace94c1dbfe7cbf1b0488f050f9a`, **29 entries**, 94,168,553 declared bytes.

## Correction carried from S02

The S02 conclusion that "the C12 artifacts are LFS pointers and therefore
unreachable" was **wrong and is withdrawn**. It was derived from unrelated
historical LFS-tracked paths (`climate_model_cucmber_grernhouse/greenhouse_model.joblib`),
which are **not** members of the 29 accepted artifacts. No member of the
accepted manifest is an LFS pointer.

## Result

`C12_ARTIFACT_PREFLIGHT=PASS` — 29/29 verified, 0 missing, 0 LFS pointers,
0 byte mismatches, 0 sha256 mismatches. The detached P1 worktree materializes
all 29 files with identical bytes and identical SHA-256.

| path | exp blob | act blob | exp B | act B | exp sha256 | act sha256 | type | LFS | worktree | status | evidence |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `artifacts/catboost_tair.cbm` | `eb71d1d5776e` | `eb71d1d5776e` | 560288 | 560288 | `1cc640fea649` | `1cc640fea649` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |
| `artifacts/cucumber_ensemble_manifest.json` | `6587ecd4b0e1` | `6587ecd4b0e1` | 5887 | 5887 | `fa65479d182f` | `fa65479d182f` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |
| `artifacts/cucumber_models/rhair_extratrees.npz` | `dfd4cdf12460` | `dfd4cdf12460` | 25445455 | 25445455 | `d4abf18caec1` | `d4abf18caec1` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |
| `artifacts/cucumber_models/rhair_lightgbm.txt` | `046e1129cf66` | `046e1129cf66` | 1343155 | 1343155 | `2a00ce50aa93` | `2a00ce50aa93` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |
| `artifacts/cucumber_models/rhair_xgboost.json` | `51d7a07dd28a` | `51d7a07dd28a` | 1378676 | 1378676 | `63b8bec3832e` | `63b8bec3832e` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |
| `artifacts/cucumber_models/tair_extratrees.npz` | `749846d2f615` | `749846d2f615` | 24133121 | 24133121 | `8baf8c5ebeea` | `8baf8c5ebeea` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |
| `artifacts/cucumber_models/tair_lightgbm.txt` | `7799ffc314e2` | `7799ffc314e2` | 1373796 | 1373796 | `10c0fede3d40` | `10c0fede3d40` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |
| `artifacts/cucumber_models/tair_xgboost.json` | `57ba5cc6dd83` | `57ba5cc6dd83` | 1388015 | 1388015 | `ac7b33bc4395` | `ac7b33bc4395` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |
| `artifacts/feature_scaler.json` | `51c1ea8268a0` | `51c1ea8268a0` | 1178 | 1178 | `b81d0223989c` | `b81d0223989c` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |
| `artifacts/gru_model.keras` | `85ae36549a7a` | `85ae36549a7a` | 231943 | 231943 | `b885b95e0aee` | `b885b95e0aee` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |
| `artifacts/metadata.json` | `52d669e297f6` | `52d669e297f6` | 1904 | 1904 | `92f504424737` | `92f504424737` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |
| `artifacts/target_scaler.json` | `8bc2a623f3ea` | `8bc2a623f3ea` | 480 | 480 | `1338f8eaaa9b` | `1338f8eaaa9b` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |
| `config/model_config.json` | `9818ec304937` | `9818ec304937` | 1276 | 1276 | `9a6546a61b8b` | `9a6546a61b8b` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |
| `model_registry.json` | `0b002bfc6170` | `0b002bfc6170` | 2514 | 2514 | `293a96280fc0` | `293a96280fc0` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |
| `models/cucumber/v1/README.md` | `b3738176b907` | `b3738176b907` | 988 | 988 | `4de787462dda` | `4de787462dda` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |
| `models/cucumber/v1/bestmodel.pt` | `7318acfb55f0` | `7318acfb55f0` | 16367321 | 16367321 | `22b80a1570ee` | `22b80a1570ee` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |
| `models/cucumber/v1/environment.json` | `ab1b89f00f43` | `ab1b89f00f43` | 156 | 156 | `afb84b3189a7` | `afb84b3189a7` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |
| `models/cucumber/v1/frozen_policy.json` | `f2d635bc1374` | `f2d635bc1374` | 2183 | 2183 | `1e2df3ace0b9` | `1e2df3ace0b9` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |
| `models/cucumber/v1/inference.py` | `1897459e860a` | `1897459e860a` | 10715 | 10715 | `a78522ba4017` | `a78522ba4017` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |
| `models/cucumber/v1/lesion_detector_yolo11n.pt` | `712ea9fe51aa` | `712ea9fe51aa` | 5505178 | 5505178 | `15d4399e4f20` | `15d4399e4f20` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |
| `models/cucumber/v1/package_manifest.json` | `6d84742c8572` | `6d84742c8572` | 1190 | 1190 | `b9c8f8b02de1` | `b9c8f8b02de1` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |
| `models/cucumber/v1/portable_preprocessing.py` | `07698a15bae6` | `07698a15bae6` | 959 | 959 | `f51de6870431` | `f51de6870431` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |
| `models/cucumber/v1/requirements.txt` | `a13d1f86553b` | `a13d1f86553b` | 83 | 83 | `1d8f3bbb5fa7` | `1d8f3bbb5fa7` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |
| `models/cucumber/v1/verify_standalone.py` | `0294fdcdb6be` | `0294fdcdb6be` | 3160 | 3160 | `ff6b5cf97b56` | `ff6b5cf97b56` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |
| `models/tomato/v1/best_finetuned_model.pth` | `1bce4e15284d` | `1bce4e15284d` | 16384581 | 16384581 | `b5c498e22a21` | `b5c498e22a21` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |
| `models/tomato/v1/class_names.json` | `07b75ac85dae` | `07b75ac85dae` | 338 | 338 | `ff1c1c8616ed` | `ff1c1c8616ed` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |
| `models/tomato/v1/original_requirements.txt` | `422af40013f9` | `422af40013f9` | 2072 | 2072 | `2100b76c1a4c` | `2100b76c1a4c` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |
| `models/tomato/v1/original_streamlit_app.py` | `eb99cdf667c1` | `eb99cdf667c1` | 2571 | 2571 | `1b582de72f33` | `1b582de72f33` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |
| `tests/test_m3_b_real_models.py` | `b50ad76c494e` | `b50ad76c494e` | 19370 | 19370 | `628be25102df` | `628be25102df` | `blob` | no | identical | **VERIFIED** | P1 `f2b79f45` |

Totals: 29 entries, 94,168,553 bytes, all `blob`, all `VERIFIED`,
worktree materialization 29/29.

Machine-readable: `C12_ARTIFACT_PREFLIGHT.json`.
