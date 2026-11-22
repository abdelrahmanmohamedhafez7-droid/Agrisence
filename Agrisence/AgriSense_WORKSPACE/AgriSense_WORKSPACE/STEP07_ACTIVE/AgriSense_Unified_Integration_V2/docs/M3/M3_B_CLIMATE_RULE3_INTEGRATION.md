# M3-B — Climate → Rule 3 Integration

**Branch:** `arena/m3-b-ai-integration`
**Date:** 2026-11-22 (UTC)
**Scope:** tomato climate pipeline (CatBoost diagnostics + GRU humidity), cucumber climate ensemble (LightGBM/XGBoost/ExtraTrees), Rule 3 greenhouse control cycle — **no physical or simulated vent movement in M3-B**.

---

## 1. Architecture

```
/api/v1/readings  (farm/plot-scoped buffer)
        │   6 × 5-min cadenced readings
        ▼
api/app.py::run_cycle(CycleContext)          <- farm/plot scoping via _buffer_for
        │
        ▼
Tomato: models/prediction_pipeline.py          Cucumber: models/cucumber_prediction_pipeline.py
  CatBoost (diagnostics-only temperature)        LightGBM/XGBoost/ExtraTrees ensemble
  GRU (humidity, real)                           (real, 122 features, delta semantics)
        │
        ▼
Rule 3 greenhouse advisory (rule_plugin_v1 or vendor/rules/rule3_greenhouse.py)
        │
        ▼
Outputs: temp/humidity/CO2/light readings, PPFD/PAR + DLI, growth-stage/daypart interpretation
        (advisory, non-executable commands — never actuation)
```

---

## 2. Tomato climate pipeline — real load + real inference ✅

**Contract (from `config/model_config.json`):**
- exactly 6 chronological readings, 5-minute cadence, 10 ordered features (`Tair, Rhair, CO2air, VentLee, Ventwind, Tout, Rhout, Windsp, Rain, Iglob`), forecast horizon 10 min
- targets `[Tair, Rhair]`; input shape `[6, 10]`

**Real inference (verified):**
- `Current_Tair` 23.6 °C / `Current_Rhair` 78.9 %
- `Predicted_Rhair` **79.34280899167061** — real GRU (≠ current) — ✅
- `Predicted_Tair` 23.6 °C — **persistence_fallback** (diagnostics-only; CatBoost raw 23.63269347838821 retained separately)
- `input_diagnostics`: `has_distribution_shift_warning = false`, `out_of_training_range = {}`

**Explicitly NOT validated:** `Current_Tair` persistence is NOT a future temperature forecast. The report and pipeline explicitly label this `persistence_fallback`.

**Validated (unit-level):** tensor shapes, timestamps, feature ordering, timestamps (5-min cadence enforced), output bounds (`Predicted_Rhair` ∈ [0, 100], finite).

**Failure modes:**
- `test_missing_gru_artifact_fails_closed` ✅ — FileNotFoundError, no fake result
- `test_tomato_pipeline_rejects_wrong_reading_count` ✅ — ValueError (5 readings)
- `test_tomato_pipeline_rejects_cadence_violation` ✅ — ValueError on 24-minute gap
- CatBoost policy pinned to `persistence_fallback`; status `experimental_test_underperformance` (explicit, no silent upgrade) ✅

---

## 3. Cucumber climate pipeline — real load + real inference ✅

**Contract (from `artifacts/cucumber_ensemble_manifest.json`):**
- manifest format `native_portable_ensemble` v2.0.0; 122 features; ensemble size 3; targets `Tair`/`Rhair`
- weights: `tair_lightgbm.txt`, `tair_xgboost.json`, `tair_extratrees.npz`, `rhair_lightgbm.txt`, `rhair_xgboost.json`, `rhair_extratrees.npz`

**Real inference (verified):**
- `Current_Tair` 19.9 °C / `Current_Rhair` 83.8 %
- `Predicted_Tair` **19.917275375609464** (delta: `Current + ensemble_mean_delta`)
- `Predicted_Rhair` **83.91680405100635** (delta)
- `feature_count = 122`

**Validated:** `Predicted_*` is not identical to `Current_*` (delta semantics) ✅
**Failure modes:** missing manifest → `FileNotFoundError` ✅; missing/stale/malformed readings handled by `DataValidator` (ValueError) — no silent substitution; real storage artifacts only.

---

## 4. Rule 3 — greenhouse control cycle (HTTP, tomato, real models)

**Workflow (`/api/v1/cycle`, `/api/v1/workflow/evaluate` with `run_climate_cycle: true`):**
- farm/plot-scoped buffer (`_buffer_for`); 6 readings must be present + cadence-validated
- buffer not ready → `climate_model_missing_history` in `skipped_components` + out-of-scope `rule3`/climate
- buffer ready → `team_climate_model` + `rule3_team_greenhouse` execute; `environment_monitoring` = full cycle result
- `test_rule3_climate_cycle_real_models_via_api` ✅ (real body, `persistence_fallback` present)

## 4a. Strict Rule 3 end-to-end tests (added this session)

`tests/test_m3_b_rule3_end_to_end.py` — 8 strict end-to-end tests both crops, targeting real-model response schemas (not just HTTP codes):

- Real pipeline selected per crop (tomato legacy predictor vs cucumber ensemble); response body pins the provenance (`temperature_forecast_method == "persistence_fallback"` for tomato; `input_diagnostics.crop_model == "cucumber_ensemble_v1_native"` for cucumber)
- Forecast contract: `details.forecast.temp_10m`/`rh_10m` carry `Predicted_Tair`/`Predicted_Rhair` from the real pipeline
- Tomato: `Predicted_Tair == Current_Tair` (persistence-fallback policy, not a validated forecast); `Predicted_Rhair != Current_Rhair` (real GRU); CatBoost diagnostics retained separately
- Cucumber: `Predicted_Tair != Current_Tair` and `Predicted_Rhair != Current_Rhair` (delta semantics, no persistence fallback)
- Rule 3 decision structure: `factors`/`forecast`/`targets`/`readiness`/`daypart`; `automatic_control_enabled=false`; `commands` empty; `device_commands_are_proposals_only` asserted
- Workflow evaluate entry point (both crops): intended `team_climate_model` + `rule3_team_greenhouse` execute
- Farm/plot isolation at workflow level: full buffer vs partial buffer (alpha executes; beta skips `climate_model_missing_history`)
- Missing buffer fail-closed: no fabricated cycle
- PPFD/DLI positive case: full clean 24-hour series at 5-minute cadence → `dli.complete=true`, coverage ≥ 0.90, light factor no longer `insufficient`
- Cadence restart acknowledgment: HTTP 202 `buffer_restarted`

**Explicitly no:**
- ❌ Greenhouse branch in open-field monitoring — open-field skips Rule 3 + climate (`greenhouse_climate_model`, `rule3_greenhouse`, `rule4_irrigation` skipped)
- ❌ Rule 3 execution in pre-planting journeys — pre-planting journeys skip climate (`rule3_control`, `rule4_irrigation`, climate skipped)
- ❌ Physical or simulated vent movement in M3-B — Rule 3 emits advisory commands only (`device_commands_are_proposals_only`)
- ❌ Actuation of any kind — no Rule 3 → vent/pump/pesticide path

**Advisory semantics:** all Rule 3 outputs are **advisory proposals** — non-executable, never device actions. `temperature_forecast_method` is preserved in the body; the GRU-humidity result is labeled real.

---

## 5. PPFD / PAR / DLI — integration scope

- **PPFD/PAR + DLI** are consumed by Rule 3 (`assess_greenhouse` with `ppfd_series` or `ppfd_log`); M3-B does not add PPFD computation.
- PPFD/PAR are measured sensor inputs (0–1000+ µmol m⁻² s⁻¹), never AI inference.
- DLI is computed by Rule 3 from PPFD series + growth-stage/daypart interpretation.
- **No AI-assisted PAR/DLI inference exists in M3-B** — they remain sensor-measured; AI outputs are temperature/humidity.

---

## 6. Distinguish measured vs predicted

| Field | Measured (sensor-derived) | Predicted (real AI) |
|---|---|---|
| `Tair` | ✅ from 6 readings (latest = `Current_Tair`) | `Predicted_Tair` = persistence fallback (NOT a validated forecast) |
| `Rhair` | ✅ from 6 readings (latest = `Current_Rhair`) | `Predicted_Rhair` = real GRU output (not persistence) |
| CO₂/PPFD/DLI | ✅ measured | n/a (no AI inference for these) |
| `climate_model_status` | n/a | `deferred_not_connected` (Rule 3 bridge annotates) |

---

## 7. Rule 4 independence (in-scope boundary)

Rule 4 is **independent** of the climate model; it is evaluated even when the climate cycle is not requested or its buffer is not ready. See M3_B_REAL_INFERENCE_EVIDENCE.md §6 (two independent-rule4 tests, both ✅, both with `pump_command_sent == False` and `simulated == True`).

**Rule 4 strict double opt-in is preserved:** irrigation simulation requires `simulation: true` AND `simulation_confirmed: true`; absent either → Rule 4 returns `insufficient_data`. M2 irrigation acceptance contracts (M2 evidence, PR #1/#2 unchanged) are preserved. **Open-field Rule 4 is NOT wired in M3-B.**

---

## 8. Test evidence

| Test | Result |
|---|---|
| `test_rule3_climate_cycle_real_models_via_api` | ✅ |
| `test_farm_plot_isolation_climate_buffer` | ✅ (buffer isolation) |
| `test_rule4_independent_of_climate_not_requested` | ✅ |
| `test_rule4_independent_when_climate_not_ready` | ✅ |
| `test_tomato_climate_real_pipeline_loads_and_predicts` | ✅ |
| `test_tomato_gru_real_inference_does_not_silently_fall_back` | ✅ |
| `test_cucumber_climate_real_inference` | ✅ |
| `test_cucumber_pipeline_missing_artifact_fails_closed` | ✅ |
| `test_missing_gru_artifact_fails_closed` | ✅ |
| `test_tomato_pipeline_rejects_wrong_reading_count` | ✅ |
| `test_tomato_pipeline_rejects_cadence_violation` | ✅ |
| `test_catboost_diagnostics_only_temperature_policy_is_explicit` | ✅ |
