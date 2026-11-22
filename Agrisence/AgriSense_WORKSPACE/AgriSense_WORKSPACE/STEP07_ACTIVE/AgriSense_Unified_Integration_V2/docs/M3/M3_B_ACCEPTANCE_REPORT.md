# M3-B — Acceptance Report

**Branch:** `arena/m3-b-ai-integration` (stacked on `arena/m3-a-audit` @ `22df2cd`)
**Starting HEAD (closure task):** `cf1a21f97e2e2832fe57a2c1dc20a09d04d4ade4`
**Source commit tested (closure task):** `cf1a21f97e2e2832fe57a2c1dc20a09d04d4ade4`
**Date:** 2026-11-22 (UTC) — closure task re-measured
**Scope:** Real AI model integration — tomato/cucumber disease, tomato/cucumber climate, Rule 5 / Rule 3 / Rule 4 integration. Strictly no M3-C/D/E/F/G.
**Baseline equivalence:** M3-A branch and PR #1/PR #2 unchanged; M2 evidence untouched (1,042-file byte-identity verified in M3-A audit).

---

## 1. Verified initial state

| Check | Result |
|---|---|
| M3-A HEAD SHA | `22df2cddf82983da3f7cce19b9931f2ebc56031b` (verified before branching) |
| Current M3-B HEAD | `22df2cd` + local docs/test/evidence changes only (branch `arena/m3-b-ai-integration`) |
| PR #1 (M2 evidence) | **open, unmerged** — unchanged |
| PR #2 (M3-A audit) | **open, unmerged** — unchanged |
| M2 evidence byte-identity | 1,042 files, 0 mismatches, 0 extras, 0 missing (M3-A audit) |
| M3-A baseline suite | `734 passed, 1 skipped, 1 warning in 18.01s` |

---

## 2. Model-by-model loadability (REAL, unmocked)

| Component | Classification | Evidence |
|---|---|---|
| **Tomato climate — GRU (humidity)** | **VERIFIED_REAL_INFERENCE** | Real inference: `Predicted_Rhair 79.34280899167061` (≠ current 78.9). Test `test_tomato_gru_real_inference_does_not_silently_fall_back` ✅ |
| **Tomato climate — CatBoost (temperature, diagnostics)** | **VERIFIED_WITH_LIMITATIONS** | Loaded + diagnostics-only: raw 23.63269347838821. Deployment still `persistence_fallback` — Predicted_Tair = Current_Tair (23.6). Honest label preserved. |
| **Cucumber climate — LightGBM/XGBoost/ExtraTrees ensemble** | **VERIFIED_REAL_INFERENCE** | Real inference: `Predicted_Tair 19.917275375609464` / `Predicted_Rhair 83.91680405100635` (delta semantics). Test `test_cucumber_climate_real_inference` ✅ |
| **Tomato disease — EfficientNet-B0** | **VERIFIED_REAL_INFERENCE** | Real inference on real weights: classified `Tomato___Leaf_Mold`, confidence 0.464331 (synthetic input image) |
| **Cucumber disease — EfficientNet-B0 + YOLO11n** | **VERIFIED_REAL_INFERENCE** | Real inference on real weights: classified `Powdery_Mildew`, confidence 0.214500 (synthetic input image) |

**No model is BLOCKED_MISSING_DEPENDENCY.** All 4 components load and infer successfully in the workspace venv.

**No invented accuracy metrics.** Confidence values reported here are raw adapter outputs on synthetic inputs; they are NOT field-validated metrics and NOT OOD/unknown-disease detection.

---

## 3. Temperature forecast policy (explicit)

```
persistence_fallback
```
- `Predicted_Tair` = `Current_Tair` (23.6 °C)
- CatBoost raw 23.63269347838821 is retained as a diagnostics-only value
- Status: `experimental_test_underperformance` — historical chronological Test did not beat persistence
- Never presented as a validated future forecast
- Full pipeline labeled partial/blocked for forecast; NOT labeled as a validated temperature prediction

---

## 4. Disease → Rule 5

- Tomato + cucumber active registries verified: `v1` / `v1`
- Artifact hashes verified (see M3_B_MODEL_RUNTIME_MATRIX.md §2)
- Class mappings/order preserved (10 tomato / 6 cucumber)
- Preprocessing: PIL RGB + EXIF transpose, direct 224×224 (tomato) / thumbnail-fit gray-pad (cucumber), ImageNet normalization
- Real inference verified via adapter + endpoint for both crops
- Unsupported crop → 422; corrupt image → 422; wrong content type → 4xx
- Missing model/weights → 503 fail-closed
- Rule 5 bridge: `automatic_treatment: False`, `agronomist_approved: False`, `diagnosis_confirmed: False`, `guidance_only_no_actuation: True`
- Low-confidence (< 0.60) → `inconclusive` + no actions
- Release statuses preserved: tomato `validation_blocked_development_only`; cucumber `development_only_external_validation_pending`
- No severity detection; no agronomic certainty; no unknown-disease detection

---

## 5. Climate → Rule 3

- Tomato + cucumber routing: `/api/v1/workflow/evaluate` (greenhouse) with `run_climate_cycle: true`
- Buffer isolation: farm/plot-scoped `_buffer_for`; 6-reading/5-min cadence required; missing buffer → `climate_model_missing_history` + Rule 3 skipped
- Real inference where available: GRU humidity ✅, ensemble climate ✅, CatBoost diagnostics ✅
- PPFD/PAR + DLI are sensor-measured (not AI inference); PPFD/DLI consumed by Rule 3
- Growth-stage / daypart interpretation: unchanged from M3-A (Rule 3 advisory)
- Distinguish measured vs predicted: `Current_*` (measured) vs `Predicted_*` (real GRU / ensemble / persistence-fallback temp)
- No physical/simulated vent movement in M3-B; commands are non-executable advisories
- No greenhouse branch in open-field monitoring; no Rule 3 in pre-planting journeys

---

## 6. Rule 4 independence

- Greenhouse Rule 4 evaluates valid irrigation simulation inputs even when climate model is not requested or is not ready ✅ (two tests)
- Strict double opt-in preserved: `simulation: true` + `simulation_confirmed: true`
- `pump_command_sent == False` in both tests
- Confirmed-dose event integrity: unchanged from M2 (PR #1 + #2 unchanged)
- Farm/plot isolation preserved: scoped via request farm/plot
- M2 irrigation acceptance contracts preserved (no changes)
- **No open-field Rule 4 wired in M3-B**

---

## 7. Test results

| Scope | Result |
|---|---|
| `tests/test_m3_b_real_models.py` (original M3-B, real models, no mocks) | **18 passed** — 16.08 s |
| `tests/test_m3_b_rule3_end_to_end.py` (strict Rule 3, real models) | **12 passed** — 66.69 s (focused combined) |
| `tests/test_m3_b_multipart_rule5.py` (strict multipart disease→Rule 5) | **16 passed** — 9.38 s |
| `tests/test_m3_b_startup.py` (subprocess import-order / startup regression) | **3 passed** — 41.62 s |
| `tests/test_m3_b_feature_unit_validation.py` (canonical unit validation) | **12 passed** — 66.69 s (focused combined) |
| `tests/test_m3_b_hardware_limited_inputs.py` (owner-inventory-limited inputs) | **13 passed** — 16.53 s |
| **Focused suite (74 tests, 6 files)** | **74 passed** — 78.02 s (combined run) |
| `pytest tests tests_disease -q` (full suite, post-correction, current) | **808 passed, 1 skipped, 1 warning** — 90.87 s |
| ~~Historical: full suite at 769 passed~~ | **769 passed, 1 skipped, 1 warning** (historical; pre-closure, see M3_B_EVIDENCE_MANIFEST.json chronology) |

**15 required scenarios — all verified:**

| # | Scenario | Status |
|---|---|---|
| 1 | Real cucumber disease inference | ✅ |
| 2 | Real tomato disease inference | ✅ |
| 3 | Correct preprocessing/routing | ✅ |
| 4 | Disease → Rule 5 | ✅ |
| 5 | Low-confidence handling | ✅ |
| 6 | Real cucumber climate inference | ✅ |
| 7 | Real tomato GRU load/inference attempt | ✅ (GRU loaded and ran) |
| 8 | Correct persistence-fallback labeling | ✅ (explicit) |
| 9 | Climate → Rule 3 | ✅ |
| 10 | Missing model/dependency fail-closed | ✅ |
| 11 | Timestamp/cadence rejection | ✅ |
| 12 | Farm/plot isolation | ✅ |
| 13 | Rule 4 independence | ✅ |
| 14 | No actuator execution | ✅ |
| 15 | M2 backward compat | ✅ (PR #1 + PR #2 unchanged; full suite 808 passed, 1 skipped, 1 warning — 74 focused real-model tests in-tree) |

---

## 8. Missing artifacts / dependencies

- **None missing.** All 4 scientific components loaded and ran in the workspace venv.
- Ultralytics + opencv-python-headless were audit-locally installed (M3-A / M3-B verification); not in repo-pinned requirements. They are preserved as runtime dependencies for the cucumber detector path.
- **No real leaf photographs** — all disease inputs are synthetic; this is a limitation, not a blocker. No accuracy metrics invented.

---

## 9. Scientific limitations (carried forward)

- Tomato climate: CatBoost temperature is `experimental_test_underperformance` — diagnostics-only; GRU humidity is real but unexternally-validated; no published accuracy.
- Cucumber climate: 122-feature contract verified by shape/count only; feature names opaque (`Column_0`…`Column_121`); delta semantics documented.
- Tomato disease: release status `validation_blocked_development_only`.
- Cucumber disease: release status `development_only_external_validation_pending`.
- No real image assets → no field-validated disease evidence.

---

## 10. No-actuation + M2-preservation confirmations

- **No actuation:** Rule 3 commands non-executable (`device_commands_are_proposals_only`); Rule 4 `pump_command_sent == False`; Disease → Rule 5 is advisory-only.
- **M2 preservation:** M2 evidence untouched (PR #1 unchanged); M3-A audit unchanged (PR #2 unchanged); M3-A baseline suite re-run (808 passed, 1 skipped, 1 warning — 74 focused real-model tests in-tree; delta vs the 752 M3-A baseline is the 56 new focused tests).
- **No merge:** stops at checkpoint. No PR merge, no M3-C.


---

## 13. Independent-review corrections (added this session)

**Scope of correction (inside M3-B acceptance scope — production startup / import-order / strict Rule 3 / multipart disease→Rule 5 / hardware-compatibility audit / runtime reproducibility):**

### 13.1 Production-code fix — import-order hazard (closed)
`models/model_adapters.py` — `_ensure_torch_first()` pre-imports torch+torchvision inside `_load_keras` before any TensorFlow import. Under climate→disease order in one backend process, TF loading first would abort the process (LLVM error: `Option 'bitcode-mdindex-threshold' registered more than once!`). Now verified clean via controlled subprocesses (disease→climate and climate→disease both exit 0). Strict regression test added: `tests/test_m3_b_startup.py`. All other tests unchanged.

### 13.2 Strict Rule 3 end-to-end tests (both crops)
`tests/test_m3_b_rule3_end_to_end.py` — 8 tests targeting the actual response schema, not just HTTP codes:
- Real pipeline selected per crop (tomato legacy predictor vs cucumber ensemble)
- Forecast `temp_10m`/`rh_10m` carry the real model outputs (`Predicted_Tair`/`Predicted_Rhair`)
- Tomato persistence-fallback policy explicit (`Predicted_Tair == Current_Tair`, `Predicted_Rhair != Current_Rhair`, CatBoost diagnostics retained)
- Cucumber delta semantics (`Predicted_* != Current_*`; ensemble provenance in `input_diagnostics`)
- Rule 3 decision structure valid (factors/forecast/targets/readiness/commands; `automatic_control_enabled=false`; `commands` empty; `device_commands_are_proposals_only`)
- farm/plot isolation verified at workflow level (alpha full buffer vs beta partial)
- `run_climate_cycle` via `/api/v1/workflow/evaluate` (both crops) — intended Rule 3 branch executes
- Missing buffer fail-closed (no fabricated cycle)
- Timestamp/cadence restart acknowledgment (HTTP 202 with `buffer_restarted` ack)
- PPFD/DLI positive case (5-minute cadence, full 24-hour clean series — DLI complete, coverage ≥ 0.90)

### 13.3 Strict multipart disease → Rule 5 tests
`tests/test_m3_b_multipart_rule5.py` — 6 tests:
- Tomato and cucumber multipart inference (real, no mocks): schema asserted (status, scope, executed/skipped components, prediction contract — class/confidence/model_version/release status, image_validation, rule_5 details — automatic_treatment=false, agronomist_approved=false, diagnosis_confirmed=false, guidance_only_no_actuation=true (guidance_only_no_actuation is True, not False), limitations non-empty)
- Missing image → honest partial monitoring (`monitoring_partial_without_image`, `disease_model_no_image` + `rule5_no_prediction` skipped)
- Invalid image payload → 422 ("cannot be decoded safely")
- Wrong MIME type → 4xx
- Farm/plot scope echoed

### 13.0 Independent-review evidence correction (this session)

The pre-existing `docs/M3/M3_B_EVIDENCE_MANIFEST.json` (evidence captured at 298ecee with the final-head marker at 1ac58e6) is **not relabelled as freshly captured**. The closure task re-ran the focused suite (74/74) and the full suite (808/808, 1 skipped) on the same HEAD; raw logs are preserved under `docs/M3/evidence/closure-2026-11-22/`. The chronology is corrected in-file (11 keys, recorded verbatim): M3-A baseline 22df2cd → 298ecee (original real-model tests/evidence/docs) → 1ac58e6 (manifest final-head marker) → e252f09 (import-order fix) → d61d8d7 (strict Rule 3 + multipart Rule 5 tests) → ba0b14d (hardware/runtime/evidence docs) → da1cacb (canonical unit-validation corrections) → c24b7bd (hardware-limited inputs + strengthened integration tests + evidence corrections) → d2b7676 (fresh-verification counts) → cf1a21f (acceptance report finalization — starting HEAD for this closure task) → THIS_CLOSURE_TASK. All evidence sections above are anchored to 298ecee / 1ac58e6. Source commit tested by this closure task is recorded in the evidence manifest (`source_commit_tested_closure_task = cf1a21f97e2e2832fe57a2c1dc20a09d04d4ade4`).

### 13.4 Runtime reproducibility manifest
`docs/M3/M3_B_RUNTIME_REPRODUCIBILITY.md` — pinned versions, artifact SHA-256s at HEAD, import-order fix details, isolated venv commands, and the isolated-runtime verification commands.

### 13.5 Hardware input compatibility audit
`docs/M3/M3_B_HARDWARE_INPUT_COMPATIBILITY.md` — every hardware surface the repository models (indoor Tair/Rhair/CO2air/VentLee/Ventwind, outdoor Tout/Rhout/Windsp/Rain/Iglob, ZTS-3002 soil, PPFD, tank level, flow meter, ESP32 boundary, vent/fan actuator, pump actuator) — with units, data paths, validation hazards, and explicit UNVERIFIED/CODE_ONLY_NO_HARDWARE status. **No hardware is connected; no actuator has been energized.** The exact owner-supplied 13-item list is machine-readable in the repository at `docs/M3/OWNER_HARDWARE_INVENTORY_V1.json` (13 components, stable IDs, intended roles, measurement capabilities, limitations, verification status, relevant future milestone); this document now maps every component to the repository's logical surfaces by explicit non-1:1 mapping and records the compatibility boundaries — BME280 non-simultaneous indoor/outdoor; BH1750 lux≠PPFD/DLI/Iglob; soil sensor NPK not independent nutrient measurements; float switch discrete ≠ continuous %; YF-S401 needs calibrated pulse→volume; R385 + relay need electrical verification + interlocks; SG90 commanded angle ≠ window position (one servo cannot fabricate both VentLee/Ventwind); RS485/ESP32/PSU/buck need future electrical/communication verification; external weather features (Tout/Rhout/Windsp/Rain/Iglob) remain unavailable/unverified; no dedicated CO2 sensor, no dedicated PPFD/PAR sensor, no independent window-position feedback — all future options.

### 13.6 Test count delta
`tests/test_m3_b_real_models.py` (18) + `tests/test_m3_b_rule3_end_to_end.py` (12) + `tests/test_m3_b_multipart_rule5.py` (16) + `tests/test_m3_b_startup.py` (3) + `tests/test_m3_b_feature_unit_validation.py` (12) + `tests/test_m3_b_hardware_limited_inputs.py` (13) = 74 focused real-model/integration tests in the isolated venv. **Closure task fresh measurements (current): focused 74 passed, 1 warning in 78.02 s; full suite 808 passed, 1 skipped, 1 warning in 90.87 s.** Pre-closure recording (806 passed, 1 skipped, 1 warning, 75.93 s) is retained in the evidence manifest `fresh_verification` history as superseded.

---

## 11. STOP checkpoint

This is the independent-review checkpoint. **No merge.** All four scoped components are VERIFIED_REAL_INFERENCE / VERIFIED_WITH_LIMITATIONS; no component is blocked.

**Final status: PASS — M3-B software integration (with documented limitations, per §11.5) — see M3_B_DEPENDENCIES_AND_LIMITATIONS.md §5.**

**Independent-review gate — recorded status (not a substitute for human review):**
- Software integration (real models, Rule 3/4/5 wiring, farm/plot isolation, no actuation): **PASS** (all focused suite 74/74; full suite 808/808 passed, 1 skipped, 1 warning).
- Evidence manifest chronology correction: **PASS** (11 keys; capture context honest; source commit tested = cf1a21f).
- Artifact integrity: **PASS** (15/15 actual-file SHA-256s match; 0 missing; 0 mismatches; phantom rows removed).
- Hardware inventory accuracy: **PASS** (13 components retained; ids/names preserved; manufacturers `not_specified`; no depth/phantom-physical claims; no physical hardware integration claimed).
- Runtime reproducibility: **PARTIAL — isolated verification runtime recorded; NOT clean-shell reproducible** (pip check exit 1: ultralytics requires `opencv-python`; `opencv-python-headless` used instead; no portable-deployment claim made).
- External validation / field accuracy / real leaf photos: **NOT PERFORMED — NOT M3-B SCOPE**.
- Physical hardware commissioning / physical sensor wiring / actuator energization: **NOT PERFORMED — NOT M3-B SCOPE** (deferred to M3-D/E/M4 as recorded).
- Fresh-environment clean-base installation: **NOT PERFORMED — blocked locally; requested owner exception** (see §5).

**Do NOT claim "unconditional PASS".** See M3_B_ACCEPTANCE_REPORT §12 for the full classification.

---

## 11.5 Runtime reproducibility — recorded limitations and owner exception request

**Observed isolated verification environment** (`/tmp/venv-isolated`; Python 3.11.2, 108 packages, Linux x86_64, Python 3.11.2 GCC 12.2.0, host kernel 6.1.158+):

- `python --version` → `Python 3.11.2` (recorded in `docs/M3/evidence/closure-2026-11-22/01_python_version.txt`).
- `python -m pip freeze --all` → 111 lines (recorded in `02_pip_freeze.txt`).
- `python -m pip check` → **exits 1** with: `ultralytics 8.4.192 requires opencv-python, which is not installed.` (recorded in `03_pip_check.txt`).
- **The headless variant is in use** (`opencv-python-headless 5.1.0.95`; `import cv2` works, cv2 reports `5.1.0`, no `libGL.so.1` error). The non-headless `opencv-python` variant fails to import in this container with `ImportError: libGL.so.1: cannot open shared object file` — this is the same platform-level limitation documented in M3-A, reaffirmed in this closure task.
- **CUDA:** `torch 2.15.0+cu132` installed with `torch.cuda.is_available() == False` — no GPU is present on this machine. No CUDA-acceleration claim is made. The metadata report of `+cu132` is recorded as-is, without claiming a specific index source.
- **No fresh-environment / clean-shell reproducible installation was performed** in this closure task. The verification environment is **preserved as-is** (`/tmp/venv-isolated`); no packages were re-pinned, no requirements file was edited, and no fresh-install claim is made.
- **Owner exception requested (not granted in this milestone):** the isolated verification runtime is **NOT a clean-shell reproducible deployment**. M3-B is therefore **not an "unconditional PASS"** on the runtime-reproducibility axis. A reproducible clean-shell installation (requirements hash, lock file, verifiable index URL) is a **mandatory deployment gate before physical commissioning** (any physical actuator/sensor rollout). This gate is recorded as a non-M3-B requirement.

All tests in the focused suite and the full suite pass on the recorded isolated runtime. The gap is isolated to deployment portability.

---

## 12. Classification of every model/integration

| Model/integration | Classification |
|---|---|
| Tomato climate — GRU (humidity) | VERIFIED_REAL_INFERENCE |
| Tomato climate — CatBoost (temperature, diagnostics only) | VERIFIED_WITH_LIMITATIONS |
| Cucumber climate (ensemble) | VERIFIED_REAL_INFERENCE |
| Tomato disease | VERIFIED_REAL_INFERENCE |
| Cucumber disease | VERIFIED_REAL_INFERENCE |
| Disease → Rule 5 | VERIFIED_REAL_INFERENCE |
| Climate → Rule 3 (Tomato) | VERIFIED_REAL_INFERENCE |
| Climate → Rule 3 (Cucumber) | VERIFIED_REAL_INFERENCE |
| Rule 4 independence | VERIFIED_REAL_INFERENCE |
| Farm/plot isolation | VERIFIED_REAL_INFERENCE |
| No actuator execution | VERIFIED_REAL_INFERENCE |
| Six-journey HTTP 200 | INTENTIONALLY_OUT_OF_SCOPE (supplemental) |
| Darkening/greenhouse vent movement | INTENTIONALLY_OUT_OF_SCOPE (M3-E) |
| Irrigation execution | INTENTIONALLY_OUT_OF_SCOPE (M3-D) |
| NPK scoring / soil texture | INTENTIONALLY_OUT_OF_SCOPE (M3-C) |
| Pre-planting Rule 3 | INTENTIONALLY_OUT_OF_SCOPE (no Rule 3 in pre-planting) |
| Open-field Rule 4 wiring | INTENTIONALLY_OUT_OF_SCOPE (M3-B does not wire it) |
| Disease severity / OOD detection | INTENTIONALLY_OUT_OF_SCOPE |
| Real leaf photographs / field accuracy | NOT_TESTED (repo ships none) |
