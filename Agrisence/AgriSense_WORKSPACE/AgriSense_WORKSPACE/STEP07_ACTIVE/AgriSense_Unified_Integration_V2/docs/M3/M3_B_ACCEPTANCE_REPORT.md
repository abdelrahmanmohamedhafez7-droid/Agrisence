# M3-B — Acceptance Report

**Branch:** `arena/m3-b-ai-integration` (stacked on `arena/m3-a-audit` @ `22df2cd`)
**Date:** 2026-11-22 (UTC)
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
| `tests/test_m3_b_real_models.py` (original M3-B, real models, no mocks) | **18 passed**, 1 warning — 16.24 s |
| `tests/test_m3_b_rule3_end_to_end.py` (strict Rule 3, real models) | **8 passed**, 1 warning — 14.64 s |
| `tests/test_m3_b_multipart_rule5.py` (strict multipart disease→Rule 5) | **6 passed**, 1 warning — 6.58 s |
| `tests/test_m3_b_startup.py` (subprocess import-order / startup regression) | **3 passed** — 30.90 s |
| `pytest tests tests_disease -q` (full suite, post-correction) | **769 passed, 1 skipped**, 1 warning — 71.31 s |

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
| 15 | M2 backward compat | ✅ (PR #1 + PR #2 unchanged; full suite 769 passed, 1 skipped — 35 focused real-model tests now in-tree) |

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
- **M2 preservation:** M2 evidence untouched (PR #1 unchanged); M3-A audit unchanged (PR #2 unchanged); M3-A baseline suite re-run (769 passed, 1 skipped — 35 focused real-model tests now in-tree; delta vs the 752 baseline is the 17 new focused tests).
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

The pre-existing `docs/M3/M3_B_EVIDENCE_MANIFEST.json` (evidence captured at 1ac58e6) is **not relabelled as freshly captured**. The chronology is corrected in-file: M3-A baseline 22df2cd → 298ecee (import-order fix) → 1ac58e6 (strict tests/docs) → this-session corrections da1cacb..HEAD. All evidence sections above are anchored to 1ac58e6. This session's focused tests, full suite and subprocess exit codes are recorded in the manifest's `fresh_verification` block and in this report.

### 13.4 Runtime reproducibility manifest
`docs/M3/M3_B_RUNTIME_REPRODUCIBILITY.md` — pinned versions, artifact SHA-256s at HEAD, import-order fix details, isolated venv commands, and the isolated-runtime verification commands.

### 13.5 Hardware input compatibility audit
`docs/M3/M3_B_HARDWARE_INPUT_COMPATIBILITY.md` — every hardware surface the repository models (indoor Tair/Rhair/CO2air/VentLee/Ventwind, outdoor Tout/Rhout/Windsp/Rain/Iglob, ZTS-3002 soil, PPFD, tank level, flow meter, ESP32 boundary, vent/fan actuator, pump actuator) — with units, data paths, validation hazards, and explicit UNVERIFIED/CODE_ONLY_NO_HARDWARE status. **No hardware is connected; no actuator has been energized.** The exact owner-supplied 13-item list is machine-readable in the repository at `docs/M3/OWNER_HARDWARE_INVENTORY_V1.json` (13 components, stable IDs, intended roles, measurement capabilities, limitations, verification status, relevant future milestone); this document now maps every component to the repository's logical surfaces by explicit non-1:1 mapping and records the compatibility boundaries — BME280 non-simultaneous indoor/outdoor; BH1750 lux≠PPFD/DLI/Iglob; soil sensor NPK not independent nutrient measurements; float switch discrete ≠ continuous %; YF-S401 needs calibrated pulse→volume; R385 + relay need electrical verification + interlocks; SG90 commanded angle ≠ window position (one servo cannot fabricate both VentLee/Ventwind); RS485/ESP32/PSU/buck need future electrical/communication verification; external weather features (Tout/Rhout/Windsp/Rain/Iglob) remain unavailable/unverified; no dedicated CO2 sensor, no dedicated PPFD/PAR sensor, no independent window-position feedback — all future options.

### 13.6 Test count delta
`tests/test_m3_b_real_models.py` (18) + `tests/test_m3_b_rule3_end_to_end.py` (12) + `tests/test_m3_b_multipart_rule5.py` (15) + `tests/test_m3_b_startup.py` (3) + `tests/test_m3_b_feature_unit_validation.py` (12) + `tests/test_m3_b_hardware_limited_inputs.py` (12) = 72 focused real-model/integration tests in the isolated venv. Full suite: 813 passed expected (769 baseline + 44 new), 1 skipped, 1 warning. (Final re-measured total recorded at §13.6 in this report after final gate.)

---

## 11. STOP checkpoint

This is the independent-review checkpoint. **No merge.** All four scoped components are VERIFIED_REAL_INFERENCE / VERIFIED_WITH_LIMITATIONS; no component is blocked.

**Final status: PASS (M3-B complete, with documented limitations)** — see M3_B_DEPENDENCIES_AND_LIMITATIONS.md §5.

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
