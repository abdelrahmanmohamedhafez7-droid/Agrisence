# M3-B — Real Inference Evidence

**Branch:** `arena/m3-b-ai-integration`
**Date:** 2026-11-22 (UTC)
**Evidence source:** `scripts/m3_b_collect_evidence.py` (no mocks) + `tests/test_m3_b_real_models.py` (18 tests, all passing) + `tests/test_m3_b_rule3_end_to_end.py` (8 strict Rule 3 tests) + `tests/test_m3_b_multipart_rule5.py` (6 strict multipart/Rule 5 tests) + `tests/test_m3_b_startup.py` (3 subprocess import-order/startup regression tests)
**Machine:** Linux 6.1.158+ x86_64, Python 3.11.2, `/tmp/venv-isolated` (isolated verification runtime)

> **No accuracy metrics are invented.** All numbers below are the output of real artifact executions against the committed weights. The repository ships **no real leaf photographs** (verified: no `.jpg`/`.png`/`.jpeg` leaf assets in the workspace); every disease image is a **synthetic** PIL RGB image. Disease outputs are therefore labeled **VERIFIED REAL INFERENCE (mechanism) / synthetic input**, not real-field evidence.

---

## 1. Tomato climate — REAL GRU humidity + CatBoost diagnostics

**Command:** `PredictionPipeline()` + `load_components()` + `predict(6 × readings)` (6 chronological readings at 5-min cadence, 10 ordered features)

| Output | Value | Notes |
|---|---|---|
| GRU loaded | ✅ `true` | `gru_model.keras` (SHA-256 `b885b95e…`) |
| CatBoost loaded | ✅ `true` | `catboost_tair.cbm` (SHA-256 `1cc640fe…`) |
| `Current_Tair` / `Current_Rhair` | 23.6 °C / 78.9 % | from latest reading (23.6, 78.9) |
| `Predicted_Rhair` | **79.34280899167061** | REAL GRU — differs from `Current_Rhair` (78.9), proving the GRU ran |
| `Predicted_Tair` | 23.6 | **persistence_fallback** — `Current_Tair`, NOT a CatBoost forecast |
| `Predicted_Tair_CatBoost` | 23.63269347838821 | retained diagnostics-only; **not a validated future forecast** |
| `temperature_forecast_method` | `persistence_fallback` | explicit, documented policy |
| `input_diagnostics.has_distribution_shift_warning` | `false` | `out_of_training_range` empty |
| `input_diagnostics.out_of_training_range` | `{}` | — |

**Verification tests (real, unmocked):**
- `test_tomato_climate_real_pipeline_loads_and_predicts` ✅
- `test_tomato_gru_real_inference_does_not_silently_fall_back` ✅ (asserts `Predicted_Rhair != Current_Rhair`)

**Fail-closed test:** `test_missing_gru_artifact_fails_closed` ✅ — missing `gru_model.keras` path → `FileNotFoundError` (not a fake result).

**Cadence rejection:** `test_tomato_pipeline_rejects_cadence_violation` ✅ — 24-minute gap between readings 3 and 4 raises `ValueError` matching `interval|cadence|minute|5`.
**Wrong reading count:** `test_tomato_pipeline_rejects_wrong_reading_count` ✅ — 5 readings raises `ValueError`.

**CatBoost policy verification:** `test_catboost_diagnostics_only_temperature_policy_is_explicit` ✅ — `config/model_config.json` still carries `deployment_policy = persistence_fallback` and `status = experimental_test_underperformance`.

> CatBoost evaluation history (M3-A audit): historical chronological Test did not beat persistence; CatBoost output retained for diagnostics only until retraining on a representative dataset. Humidity is unaffected by this fallback.

---

## 2. Cucumber climate — REAL LightGBM/XGBoost/ExtraTrees ensemble

**Command:** `CucumberPredictionPipeline()` + `load_components()` + `predict(6 × readings)`

| Output | Value | Notes |
|---|---|---|
| Loaded | ✅ `true` | manifest `cucumber_ensemble_manifest.json` (SHA-256 `fa65479d…`) |
| `Current_Tair` / `Current_Rhair` | 19.9 °C / 83.8 % | from latest reading |
| `Predicted_Tair` | **19.917275375609464** | delta semantics: `19.9 + ensemble_mean_delta` |
| `Predicted_Rhair` | **83.91680405100635** | delta semantics |
| `feature_count` | 122 | contract verified by shape/count |
| Bounds | finite; `0 ≤ Predicted_Rhair ≤ 100` | asserted in test |

**Verification tests:**
- `test_cucumber_climate_real_inference` ✅ (asserts both aren't just persistence: `Predicted_Tair != Current_Tair`, `Predicted_Rhair != Current_Rhair`)
- `test_cucumber_pipeline_missing_artifact_fails_closed` ✅ — nonexistent manifest path → `FileNotFoundError`

**Error behavior when artifact is missing:** fail-closed `FileNotFoundError` with the artifact path, never a fake prediction.

---

## 3. Disease — REAL inference on real weights, both crops

**Command:** `agrisense.adapters.predict(crop, image)` (no mocks); endpoint `POST /api/v1/disease/predict` also exercised via TestClient.

| Crop | Predicted class | Confidence | Status | Model version |
|---|---|---|---|---|
| Tomato | `Tomato___Leaf_Mold` | 0.464331 | `classified` | `tomato-model-v1.0.0-integration` |
| Cucumber | `Powdery_Mildew` | 0.214500 | `classified` | `cucumber-model-v1.0.0` |

> Synthetic input image (solid-green RGB rectangle 1400×900, NOT a leaf photograph).
> Confidence values are NOT clinical/agronomic certainty; see M3_B_DISEASE_RULE5_INTEGRATION.md.

**Verification tests (all real inference):**
- `test_tomato_disease_real_inference_real_weights` ✅
- `test_cucumber_disease_real_inference_real_weights` ✅
- `test_disease_endpoint_real_end_to_end_both_crops` ✅ (HTTP 200 both crops; Rule 5 bridge: `automatic_treatment: false`, `agronomist_approved: false`)
- `test_disease_endpoint_rejects_unsupported_crop_422` ✅ (`potato` → 422)
- `test_disease_endpoint_rejects_corrupt_image_422` ✅ (`b'not-an-image'` → 422)

**Release statuses preserved (unchanged):**
- Tomato: `validation_blocked_development_only`
- Cucumber: `development_only_external_validation_pending`

---

## 4. Rule 3 — REAL climate cycle via HTTP (tomato greenhouse)

**Command:** POST 6 readings to `/api/v1/readings`, then `POST /api/v1/cycle` with `{"crop":"tomato","stage":"vegetative"}`

| Check | Result |
|---|---|
| `status` | `completed` |
| Tomato pipeline ran | ✅ — response body contains `persistence_fallback` |
| Humidity | real GRU-driven (per climate pipeline evidence in §1) |
| Rule 3 commands | advisory/non-executable (`device_commands_are_proposals_only`) |
| No actuation | no vent/pump command is emitted in M3-B |

`test_rule3_climate_cycle_real_models_via_api` ✅ (uses real models via the HTTP workflow; asserts body contains `persistence_fallback` and no executable command claim).

---

## 5. Farm/plot isolation — climate buffers scoped

`test_farm_plot_isolation_climate_buffer` ✅:
- 6 readings for `farm-alpha/plot-1` → buffer `is_ready() == True`
- 3 readings for `farm-beta/plot-1` → 3/6, not ready
- Alpha and beta buffers are **separate** (`_buffer_for(farm, plot)`)

---

## 6. Rule 4 independence (greenhouse)

`test_rule4_independent_of_climate_not_requested` ✅:
- `run_climate_cycle` NOT requested → `team_climate_model` and `rule3_team_greenhouse` absent from `executed_components`
- `rule4_independent.independent_of_climate_model == True`
- `pump_command_sent == False`; `simulated == True`

`test_rule4_independent_when_climate_not_ready` ✅ (monkeypatched empty buffer):
- `climate_model_missing_history` in `skipped_components`
- Rule 4 STILL evaluates (`independent_of_climate_model == True`)
- `pump_command_sent == False`

Both tests use the strict double opt-in: `simulation: true` + `simulation_confirmed: true` (see M3_B_DISEASE_RULE5_INTEGRATION.md safety notes and M3_B_CLIMATE_RULE3_INTEGRATION.md).

---

## 7. Fail-closed / degraded-state summary

| Scenario | Behavior | Test |
|---|---|---|
| Missing GRU artifact | `FileNotFoundError` | `test_missing_gru_artifact_fails_closed` ✅ |
| Missing cucumber ensemble manifest | `FileNotFoundError` | `test_cucumber_pipeline_missing_artifact_fails_closed` ✅ |
| Wrong reading count | `ValueError` | `test_tomato_pipeline_rejects_wrong_reading_count` ✅ |
| Cadence violation (24 min gap) | `ValueError` | `test_tomato_pipeline_rejects_cadence_violation` ✅ |
| Unsupported disease crop | HTTP 422 | `test_disease_endpoint_rejects_unsupported_crop_422` ✅ |
| Corrupt image upload | HTTP 422 | `test_disease_endpoint_rejects_corrupt_image_422` ✅ |
| Rule 5 low-confidence (0.35) | `guidance_status=inconclusive`, no actions | `test_rule5_low_confidence_guidance_is_inconclusive_not_actionable` ✅ |

---

## 8. Full suite

| Scope | Result |
|---|---|
| `tests/test_m3_b_real_models.py` (new, real models, no mocks) | **18 passed**, 1 warning (StarletteDeprecationWarning) — 16.24 s |
| `tests/test_m3_b_rule3_end_to_end.py` (strict, real models) | **8 passed** |
| `tests/test_m3_b_multipart_rule5.py` (strict multipart, real models) | **6 passed** |
| `tests/test_m3_b_startup.py` (subprocess import-order) | **3 passed** |
| `pytest tests tests_disease -q` (full suite incl. new files) | **769 passed, 1 skipped**, 1 warning — 71.31 s |
