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
| `tests/test_m3_b_real_models.py` (new, real models, no mocks) | **18 passed**, 1 warning — 9.78 s |
| `pytest tests tests_disease -q` (full suite) | **752 passed, 1 skipped**, 1 warning — 20.17 s (skip is the deliberate ultralytics-present case) |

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
| 15 | M2 backward compat | ✅ (PR #1 + PR #2 unchanged; full suite 752 passed) |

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
- **M2 preservation:** M2 evidence untouched (PR #1 unchanged); M3-A audit unchanged (PR #2 unchanged); M3-A baseline suite re-run (752 passed, 1 skipped — the delta is the new 18 real-model tests).
- **No merge:** stops at checkpoint. No PR merge, no M3-C.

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
