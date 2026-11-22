# M3-B — Dependencies and Limitations

**Branch:** `arena/m3-b-ai-integration`
**Date:** 2026-11-22 (UTC)

---

## 1. Dependency manifest (as installed in the isolated verification venv `/tmp/venv-isolated`)

| Package | Version | Purpose | Pinned? |
|---|---|---|---|
| Python | 3.11.2 (GCC 12.2.0) | runtime | isolated verification venv (`/tmp/venv-isolated`) |
| numpy | 2.4.6 | tensors / ensemble | runtime |
| pandas | 3.1.1 | data handling | runtime |
| catboost | 1.2.10 | tomato temperature (diagnostics) | runtime |
| lightgbm | 4.7.0 | cucumber climate | runtime |
| xgboost | 3.2.0 | cucumber climate | runtime |
| tensorflow | 2.20.0 | tomato GRU/Keras | runtime |
| keras | 3.15.1 | tomato GRU/Keras | runtime |
| torch | 2.15.0+cu132 | disease (EfficientNet-B0) | runtime |
| torchvision | 0.15.0 (paired with torch 2.15.0) | disease preprocessing | runtime |
| ultralytics | 8.4.192 | cucumber detector (YOLO11n) | runtime (audit-local) |
| opencv-python-headless | 5.1.0.95 | cucumber detector image I/O | runtime (audit-local) |
| fastapi | 0.165.0 | HTTP endpoints | runtime |
| pytest | 9.2.0 | test suite | dev |

**Repository-pinned dependencies were not changed in this milestone.** The `ultralytics` + `opencv-python-headless` combination was installed audit-locally to verify the cucumber disease path; it reflects the same version-class the M2/M3-A audits documented. Production/deployment pins remain in the repo; this document does not change them.

---

## 2. Known hazards / incompatibilities

| # | Hazard | Mitigation |
|---|---|---|
| 1 | **TF/torch import order** — importing TensorFlow before torch aborts the process with `Option 'bitcode-mdindex-threshold' registered more than once!` / LLVM Error. | **FIXED in this milestone** — `models/model_adapters.py::_ensure_torch_first()` pre-imports torch/torchvision inside `_load_keras` before any TensorFlow import; climate-only deployments without torch still load the GRU via TensorFlow. Controlled subprocesses verified both import orders cleanly (see M3_B_RUNTIME_REPRODUCIBILITY.md §3). |
| 2 | **Cucumber disease detector requires `ultralytics` + `opencv`** — without it, the adapter raises (fail-closed); no silent classifier fallback is performed. | Do not remove ultralytics from deployment to "lighten" the image; the explicit contract is fail-closed. |
| 3 | **Keras/TF + pretrainedweights loading** — FT-validated GRU/Keras artifacts were loaded through the same runtime that trained/shipped them in this repo; no second framework is involved. | Verified by direct load + inference, no retraining. |
| 4 | **NumPy 2.x / pandas 3.x** — the repo is on numpy 2.4.6 / pandas 3.1.1 (current). Inputs are validated by shape and range checks, not by version-specific behavior. | Do not down-pin to older numpy/pandas. |

---

## 3. Limitations (explicit)

| # | Limitation | Scope |
|---|---|---|
| 1 | **No field-validated accuracy.** All disease confidence values (0.46 tomato, 0.21 cucumber, synthetic images) and climate outputs (GRU-driven 79.34 % RH, ensemble-driven 19.92 °C / 83.92 % RH) have **no published external validation**. No accuracy metrics are invented or reported. | Disease + climate |
| 2 | **No real leaf photographs.** The repository ships no real leaf image assets. All disease inputs are synthetic solid-green images. Disease outputs are therefore verified as real inference mechanism (weights loading, forward pass, endpoint, Rule 5 bridge) — NOT field-validated detections. | Disease |
| 3 | **Temperature forecast is persistence-fallback.** `Predicted_Tair = Current_Tair`. CatBoost 23.63 °C is retained as diagnostics-only and is NOT a validated future forecast. | Tomato climate |
| 4 | **Cucumber climate feature names are opaque** (`Column_0`…`Column_121`). The 122-feature contract is verified by shape/count only; no per-feature semantic names or units are registered in the manifest. | Cucumber climate |
| 5 | **Cucumber ensemble provenance** — manifest claims format `native_portable_ensemble` v2.0.0; weights were not re-provenanced in this milestone (no retraining performed). | Cucumber climate |
| 6 | **Release statuses preserved (unchanged):** tomato `validation_blocked_development_only`; cucumber `development_only_external_validation_pending`. | Disease |
| 7 | **No command execution in M3-B.** No vent/pump/irrigation/pesticide path executes. All Rule 3 outputs are advisory. M3-E (vent controller) and M3-D (irrigation) are out of scope. | All |
| 8 | **Climate Rule 3 is NOT wired in open-field monitoring or pre-planting journeys.** Open-field monitoring: Rule 3 skipped. Pre-planting journeys: Rule 3 skipped (Rule 3 is greenhouse-only). | Rule 3 |
| 9 | **No Rule 3 in pre-planting journeys.** | Rule 3 |
| 10 | **No disease severity detection.** Only classification + confidence + Rule 5 guidance. | Disease |
| 11 | **No unknown-disease / OOD detection.** Known classes only (10 tomato / 6 cucumber). | Disease |
| 12 | **No irrigation execution in M3-B.** Rule 4 remains independent (see M3_B_CLIMATE_RULE3_INTEGRATION.md §7). | Rule 4 |
| 13 | **No M3-C/D/E/F/G scope.** | — |
| 14 | **Six-journey HTTP 200 capture is supplemental evidence only** — not M3-B acceptance. | Evidence |
| 15 | **No actuation in Rule 4.** Rule 4 simulates with strict double opt-in; `pump_command_sent == False`. | Rule 4 |

---

## 4. No-actuation confirmation

- Rule 3 (`rule3_team_greenhouse`) emits advisory commands only; `device_commands_are_proposals_only` is asserted.
- Rule 4 (`rule4_team_irrigation`) requires `simulation: true` + `simulation_confirmed: true`; `pump_command_sent` is always `False`. Confirmed by two independent Rule 4 tests.
- Disease → Rule 5: `automatic_treatment: False`, `agronomist_approved: False`, `diagnosis_confirmed: False`, `guidance_only_no_actuation: True`.
- M2 irrigation acceptance contracts (PR #1/#2) unchanged; PR #1 + PR #2 remain unmerged.

---

## 5. Scientific-model blockers / degraded states

None of the 4 scientific components is blocked. However:
- **CatBoost temperature** is retained for diagnostics only (`experimental_test_underperformance`). This is a documented degraded state — NOT a validated forecast.
- **Tomato disease** is `validation_blocked_development_only` (known state, preserved).
- **Cucumber disease** is `development_only_external_validation_pending` (known state, preserved).

**Verdict: no model is BLOCKED_MISSING_DEPENDENCY or BLOCKED_INCOMPATIBLE_ARTIFACT.** All 4 are VERIFIED_REAL_INFERENCE or VERIFIED_WITH_LIMITATIONS (see M3_B_ACCEPTANCE_REPORT.md).
