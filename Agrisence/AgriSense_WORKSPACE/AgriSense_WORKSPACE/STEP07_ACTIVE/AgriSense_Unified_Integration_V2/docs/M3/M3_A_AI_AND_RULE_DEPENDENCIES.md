# M3-A — AI & Rule Dependencies Audit

**Baseline:** `a7393fb` (M2 evidence commit; code `5124748`; see acceptance report section 11 for run-by-run test logs)
**Date:** 2026-11-22 (UTC)
**Severity detection is OUT OF SCOPE** (explicit owner constraint). All
findings below are for the disease/climate/rules models as they are wired.

---

## 1. Climate AI

### 1.1 Tomato climate model (`models/prediction_pipeline.py`)

**Artifacts**
- `artifacts/catboost_tair.cbm` (120 features; Tair) — **verified loadable** in this environment.
- `artifacts/gru_model.keras` (6×10 input, keras 3.13.2) — **cannot load here** (no TensorFlow, no Keras); the artifact zip contract is tested and the pipeline logic is tested with mocked dependencies.
- `artifacts/feature_scaler.json`, `artifacts/target_scaler.json`, `artifacts/metadata.json` — verified by `_validate_metadata` (feature order / targets / input_shape / engineered-feature count).

**Input contract (frozen)**
- 6 chronological readings × 10 ordered features (`Tair, Rhair, CO2air, VentLee, Ventwind, Tout, Rhout, Windsp, Rain, Iglob`), 5-minute cadence, 10-minute horizon.
- Readings validated by `DataValidator`; cadence enforced (6s tolerance); MAX_INPUT_AGE 600s; MAX_EXTERNAL_SOURCE_SKEW 120s.
- Scaler range diagnostics reported (not clipped/altered).

**Output contract (frozen)**
- `Current_Tair`, `Current_Rhair`, `Predicted_Tair`, `Predicted_Tair_CatBoost`, `Predicted_Rhair`, `temperature_forecast_method`, `input_diagnostics`.
- Output envelope: Tair ∈ [-50, 60] °C, Rhair ∈ [0, 100] %RH.
- **Temperature forecast policy:** `persistence_fallback` (configured in `config/model_config.json`; status `experimental_test_underperformance`, "Historical chronological Test evaluation did not beat the persistence baseline; CatBoost output is retained for diagnostics only until retraining on a representative dataset").
  - Effect: `predicted_tair = current_tair`; the CatBoost/GRU path is retained for diagnostics only.
  - **Independent-review correction (2026-11-22):** the CatBoost temperature output is **diagnostics-only under `persistence_fallback`** — it is **not** a validated future temperature forecast, and it must not be described as one. A real loading + inference attempt of the GRU/Keras humidity path is planned for a suitable isolated environment (documented dependencies); if dependencies remain unavailable the blocker is reported explicitly and a reproducible acceptance path is defined. **Mocks prove contracts, not loadability**; no silent retraining or replacement of scientific artifacts is permitted.

**Loadability / routing**
- Lazy, config-driven `CropModelRouter` (`config/crop_models.json`): `tomato` → `PredictionPipeline` (catboost_gru), `cucumber` → `CucumberPredictionPipeline` (lightgbm_xgboost_extra_trees).
- Registry contract enforced at startup: enabled crops must declare a pipeline and positive horizon; default crop must reference an enabled crop.
- Unknown crop → `KeyError` (reject); missing pipeline → reject; cache of loaded pipelines (`cache_loaded_pipelines=true`).
- Crop-model changes gated by `services/integration_dependency_gate.py` (cannot delete/disable a model in use by an active crop profile).

**Symptoms / failures**
- Missing/invalid/unparseable artifacts → `ValueError`/`FileNotFoundError` (fail closed).
- Non-finite or out-of-envelope output → `ValueError`.

### 1.2 Cucumber climate model (`models/cucumber_prediction_pipeline.py`)

**Artifacts**
- `artifacts/cucumber_ensemble_manifest.json` + `artifacts/cucumber_models/` (tair/rhair × lightgbm/xgboost/extratrees; 122 features) — **verified loadable and predicting** in this environment (lightgbm 4.7.0, xgboost 3.2.0, native ExtraTrees NPZ).
- Contract: `format=native_portable_ensemble`, exactly Tair/Rhair target groups, exactly 122 features, exactly LightGBM+XGBoost+ExtraTrees ensemble per target.

**Input contract (frozen)**
- Same 6×10 readings × 5-minute cadence; `_feature_vector` builds 60 raw + 2 day/night sin/cos + deltas + mean/std + slope = 122 features.
- Required `timestamp` on last reading; cadence enforced.

**Output contract**
- `Current_Tair`, `Current_Rhair`, `Predicted_Tair`, `Predicted_Rhair`, `input_diagnostics` (crop_model, feature_count, rain_binary_encoded, model_artifacts).
- Output envelope: Tair ∈ [-50, 60] °C, Rhair ∈ [0, 100] %RH.
- **Crucially different from tomato:** `predicted_* = current_value + ensemble_mean_prediction` (delta-style offset), not persistence fallback.

**Failure modes**
- Wrong reading count → `ValueError`; missing timestamp → `ValueError`; non-finite ensemble output → `ValueError`; out-of-envelope → `ValueError`.

### 1.3 Behavioral gaps

| Gap | Severity | Evidence |
|---|---|---|
| Tomato CatBoost temperature forecast is diagnostic-only (persistence fallback) | **High** | `config/model_config.json` (`deployment_policy`), `models/prediction_pipeline.py` (`select_temperature_forecast`) |
| Tomato GRU Rhair cannot load in this environment (no Keras/TensorFlow) | **High** | `models/model_adapters.py` (`_load_keras` → `RuntimeError: Keras 3 is required`) — corrected plan: real isolated-environment load attempt in M3-B; explicit blocker report if dependencies unavailable; mocks are NOT a loadability proof |
| No crop-specific output-contract parity check between tomato and cucumber beyond ad-hoc envelope validation | Medium | Both pipelines validate envelope but tomato has `temperature_forecast_method` extra key |
| Climate model is NOT gated by Rule 3; climate model does NOT require Rule 1 soil readings | Low (by design) | `config/workflow_graph.json` (climate_model → rule3 edge only) |
| Climate model uses `Rain` feature but does not emit rainfall-dependent advisory | Low | frozen feature contract |

---

## 2. Disease AI

### 2.1 Tomato disease model

| Property | Detail |
|---|---|
| Artifacts | `models/tomato/v1/best_finetuned_model.pth` (EfficientNet-B0; 10 classes; 360 state-dict keys) — **verified loadable** (torch 2.15.0 CPU) |
| Registry | `model_registry.json` (cucumber/tomato v1); `weights_sha256` enforced; `release_status = validation_blocked_development_only` |
| Classes | 10: Bacterial_spot, Early_blight, Late_blight, Leaf_Mold, Septoria_leaf_spot, Spider_mites, Target_Spot, Yellow_Leaf_Curl_Virus, mosaic_virus, healthy |
| Confidence | probability unit (0..1); `status=accepted`; `rule_label` normalized (`septoria_leaf_spot`) |
| Adapter | `agrisense/adapters.py` → `TomatoAdapter` |
| Failure handling | `ModelUnavailable` (adapter load) / `PredictionContractError` (class mismatch) / 503 at the HTTP boundary |
| Evidence status | **RESEARCH_CRITERION_MISSING** — scientific/agronomic validation blocked; adapter is development-only |

### 2.2 Cucumber disease model

| Property | Detail |
|---|---|
| Artifacts | `bestmodel.pt` (EfficientNet-B0; 6 classes) + `lesion_detector_yolo11n.pt` (YOLO11n; 4 detector labels) — **verified loadable after installing ultralytics + opencv-headless** |
| Registry | `model_registry.json`; `weights_sha256` enforced; `detector_sha256` enforced; `release_status = development_only_external_validation_pending` |
| Classes | 6: Anthracnose, Bacterial_Wilt, Downy_Mildew, Healthy, Powdery_Mildew, Gummy_Stem_Blight |
| Detector labels | angular_lesions, anthracnose, healthy, leaf_miner (selective ROI fusion for anthracnose only) |
| Confidence | **percent** unit (0..100 → /100); `status=accepted` |
| Adapter | `agrisense/adapters.py` → `CucumberAdapter` (wraps original `inference.py`; no classifier-only fallback) |
| OOD handling | Frozen policy disables automatic Leaf Miner abstention and kNN gate (both failed compatibility tests); `general_unknown_detection_certified=false`; `Not Supported` = unreadable image only, **not** general unknown detection |
| Evidence status | **RESEARCH_CRITERION_MISSING** — external validation pending; OOD/unknown detection NOT certified |

### 2.3 Disease pipeline routing

- `agrisense/registry.py` → `select_model(crop, version)`; crop restricted to `cucumber|tomato`; version defaults to `active` in `model_registry.json`.
- `agrisense/adapters.py` → `get_adapter` (lru_cached max 8); verifies registry hash at load time; adapter type is declared in registry (`tomato_efficientnet_b0` / `cucumber_hybrid_v1` / `python_plugin_v1`).
- HTTP boundary (`agrisense/api.py` + `api/app.py`): `POST /api/v1/disease/predict` (crop_type Form, optional model_version); image validation (jpeg/png + extension MIME + max 5MB); disease predictions NEVER executed in the unified pre-planting/monitoring scenarios without an uploaded leaf image.
- **NEVER does disease inference actuation or any treatment** — `automatic_treatment=false` by policy; guidance is nonchemical advisory; `specialist_confirmation=false`.

---

## 3. Rules 1–5 — deep audit

### 3.1 Rule 1 — Soil analysis (`rules/rule1_soil_analysis.py`)

- **Purpose:** soil sensor ingestion, normalization, quality assessment. Never infers soil type; never treats EC-derived NPK as independent measurements.
- **Inputs:** `measurements` dict + `raw_registers` (Modbus ZTS-3002 map 0x0000–0x0008; soil_temperature sign-extended); `npk_mode` ∈ `{ec_derived_placeholder, device_reported_unverified, independent_sensor, lab_tested}`.
- **Units:** soil_moisture %VWC (0..100), soil_temperature °C (-40..80), ec µS/cm (0..20000), ph (3..9), NPK mg/kg (0..2999), salinity/TDS sensor_unit (≥0, unbounded).
- **Schema:** `analysis` envelope; `raw_registers` retained; timestamp ISO-8601 with timezone; `max_age_seconds` default 1800s; future-timestamp rejection (`age < -5`).
- **Applicability:** all environments, all crops; not environment-specific.
- **Code paths:** `analyze_soil` → called by pre-planting service; also via `agrisense/rules_bridge.py` `evaluate_rule(1, ...)`.
- **Tests:** covered by Rule 1 + Rule 2 contracts in `tests/` and journey tests.
- **Limitations:** EC-derived NPK is a placeholder by default; never independent-measurement evidence; salinity/TDS have no verified range/unit (non-negativity only).
- **Decision vs advisory:** normalizes + reports quality; advisory.

### 3.2 Rule 2 — Crop suitability (`rules/rule2_crop_suitability.py` + `rules/rule2_comprehensive.py`)

- **Purpose:** profile-driven crop assessment + ranking (soil + weather context + greenhouse observations).
- **Inputs:** soil result (Rule 1), profile (per-crop, per-medium, per-method thresholds), measurement methods (per-criterion), environmental observations (stage/period/air/co2/dli), weather (via outdoor screening), planting date/intent, month/region.
- **Units:** soil (as Rule 1); air temp °C, RH % (via `inspect_observation`); CO2 ppm; DLI mol/m²/day.
- **Schema:** per-crop assessment `{status, score, partial_score, coverage_pct, criteria, limitations}`; discovery `ranked_crops`.
- **Applicability:** both environments; only crops with enabled profiles and matching environment; disabled crops skipped; unsupported environment → `unsupported_environment`.
- **Code paths:** `assess_crop` / `evaluate_crops` → `services/preplanting_service.evaluate_preplanting` (Rule 2); `rules/backend_adapter.py` bridge for unified workflow.
- **Decision vs advisory:** advisory only. `no_final_crop_recommendation=true`; `planting_clearance.authorized=false` (never authorized by this repository).
- **Tests:** 735-test suite collected at baseline (Rule 2 contracts, B1–B7 in M2, journey contracts).
- **Limitations:**
  - Thresholds are provisional/unverified for most crops — `schema_status: research_supported_draft`.
  - Weather screening is single-reading qualitative; not a multi-day score.
  - NPK is never scored today (no validated crop-specific nutrient thresholds). **Independent-review correction (owner-approved 2026-11-22):** NPK remains optional; missing NPK never blocks ordinary crop evaluation; unverified/EC-derived/incompatible NPK never affects a decision; valid independent NPK MAY participate in a scientifically defensible nutrition assessment when method/units/crop-stage applicability and evidence-backed criteria are available; nutrition assessment is distinguished from pre-planting crop suitability; bounded effect only where scientifically justified; no invented weights/thresholds/adequacy/fertilizer doses; where criteria are unavailable, the research gap is documented.
  - Soil type / texture is recorded as context, never compared against a texture-specific criterion today. **Independent-review correction (owner-approved 2026-11-22):** soil type is optional; if absent, workflows continue normally; if present and valid, defensible texture-specific interpretations are used where supported (moisture interpretation, water-holding behavior, crop/root-zone requirements); no arbitrary penalties/bonuses; soil type/texture is distinguished from growing medium; counterfactual tests must prove when the optional field genuinely changes an eligible assessment; where criteria are unavailable, advisory-only behavior + research limitation is reported honestly.
  - Greenhouse observations: advisory partial score; unknown stage/period selectors → `insufficient_data`.

### 3.3 Rule 3 — Greenhouse environment assessment (`rules/rule3_dynamic.py`)

- **Purpose:** greenhouse condition assessment + vent decision logic; never executes hardware.
- **Inputs:** `crop`, `stage`, `local_dt`, `air_t`, `air_rh`, `ppfd_series`, `co2`, `outside_t`, `outside_rh`, `devices`, `forecast`, `light_conversion_info`, `ppfd_log` (`24h|daylight`).
- **Units:** temp °C (target from profile), RH % (target from profile), PPFD µmol/m²/s (+ lux → estimated PPFD via explicit conversion metadata), CO2 ppm, DLI mol/m²/day.
- **Schema:** `factors` (temp/rh/light/co2/humidity); recommendations; commands (device/desired_state/reason/executable).
- **Applicability:** greenhouse only; uses stage/daypart-specific targets from `profiles_dynamic_draft.json`.
- **Code paths:** `assess_greenhouse` → `services/backend_adapter.py` (Rule 3 then Rule 4 via active registry) → unified workflow climate-model/Rule-3 branch.
- **Decision vs advisory:** advisory by default; `commands` are `executable=false` unless `settings.rule3.control_enabled=true` AND device readable/healthy AND current state known AND elapsed since last change ≥ min interval.
- **Tests:** Rule 3 tests in suite (temp/rh/DLI/co2/vent paths, daypart, forecast).
- **Limitations / gaps:**
  - **`control_enabled` is never configured `true`** in `profiles_dynamic_draft.json` — every command is blocked by `automatic_control_disabled`.
  - **No hysteresis/anti-chatter lock-out beyond min-state-change interval** (`min_state_change_s=300` default). No expiration/acknowledgment/interlock/failsafe beyond device health + unknown-state rejection.
  - **No vent interlocks**: no independent physical-interlock verification, no manual-override precedence, no watchdog. The rule documents that hardware safety is external.
  - **Independent-review correction (M3-E, owner-approved 2026-11-22):** a testable software-only vent controller is required as an M3-E deliverable — desired/reported state machine, temp/humidity logic, outdoor safety gating, hysteresis, dwell/transition intervals, anti-chatter, manual override precedence, command expiry/ack/result, fault handling + hazard-dependent safe-state (NOT always-close on fault), hardware disabled.
  - **`rh_vent_max_outside_warmer_c=5`** + `min_humidity_ratio_delta_gkg=0.5` + `min_cooling_delta_c=1.0` — all tunable but not calibrated.
  - **PPFD**: Lux→PPFD conversion uses `daylight_sunlight` spectrum (0.0185 factor, estimated, uncalibrated); PPFD-only if explicit metadata supplied. DLI computed trapezoidally from PPFD series.

### 3.4 Rule 4 — Irrigation (`rules/rule4_dynamic.py` + `services/rule4_simulation.py`)

- **Purpose:** greenhouse moisture/dose decision + open-field FAO-style estimate; never actuates.
- **Inputs:** `crop`, `stage`, `medium`, `moisture` (Reading), `water_level` (Reading), `dose` (object), `state` (object), `method`, `tank_unit`, `low_tank_pct`, `actual_flow_ml`, `flow_tolerance_pct`, `require_flow_feedback`, `low_tank_pct`.
- **Units:** %VWC (converted via `to_vwc_pct`), tank % (must explicitly be `%`), depth vs volume (mm × m² = L).
- **Schema:** `decision` ∈ `{irrigate_recommended, target_reached, no_action, wait_s, limit_reached, stop_target_reached, insufficient_data, blocked_unverified_threshold, blocked_tank, blocked_sensor, state_invalid, flow_fault}`; `pump_on=false` always.
- **Applicability:** greenhouse (moisture/dose cycle) + open-field (FAO-style estimate, separate `open_field_advice`).
- **Code paths:** `greenhouse_irrigation_decision` / `open_field_advice` (production); `simulation_irrigation_decision` (software-only, gated by `irrigation.simulation=true` + `irrigation.simulation_confirmed=true`, never false-positive).
- **Decision vs advisory:** advisory only; pump_on always false; `requires_external_safety_interlocks=true`.
- **Tests:** Rule 4 tests in suite; simulation double-opt-in contract; confirmed-dose ledger.
- **Limitations / gaps:**
  - **Open-field irrigation is FAO-style advisory-only** — no dose cycle, no tank interlocks, no independent irrigation evaluation path in open field monitoring. `open_field_advice` is present but **not wired into the unified workflow** (verified by journey capture: open-field monitor skips `rule4_irrigation`).
  - **Independent-review correction (M3-D, owner-approved 2026-11-22):** M3-D must deliver a **common Rule4-based irrigation decision architecture** usable in BOTH environments — not a standalone FAO-style estimate — with water-source abstraction (tank/network/alternative), interlocks only when applicable, last irrigation + authoritative persisted state, dose/duration/daily-cycle limits + wait times, flow feedback + delivery confirmation when available, weather/rain effects only with evidence + validated rules, pump simulation with actual software state transitions, command ack + confirmation concepts, an explicit recommendation/simulated-command/receipt/execution/verified-delivery distinction, and no physical actuation. The confirmed-dose ledger records an accepted dose — it is NOT proof that a future pump was physically controlled.
  - Verified thresholds are `RESEARCH_CRITERION_MISSING` — production path always blocked unless a verified threshold profile is configured; simulation path uses provisional thresholds explicitly labelled unverified.
  - No closed-loop flow/delivery verification beyond `actual_flow_ml` + tolerance (15% default).
  - No pump runtime measurement / tank-level feedback beyond static check; no pump-on limits / vent limits in the rule logic (the rule never sets pump_on).

### 3.5 Rule 5 — Disease guidance (`agrisense/rule5_guidance.py`)

- **Purpose:** nonchemical advisory guidance for disease classes; never treatment/actuation.
- **Inputs:** `crop`, `label`, `confidence`, `image_ok`, `model_classes`, `rh` (Reading), `conf_threshold` (0.60 default), `rh_conflict_below=50`, `stage`, `setting`, `guidance_data` (loaded from active `components/rule5_guidance/` registry).
- **Schema:** `guidance_version`, `actions[]`, `management_plan`, `confirmation_checks[]`, `when_to_escalate`, `urgency`, `source_urls[]`, `context_caution`, `source_review_date`, `evidence_status: reference_checked_nonchemical_specialist_signoff_pending`.
- **Decision vs advisory:** advisory; confidence gate (0.60); never approves; `specialist_confirmation=false`.
- **Code paths:** `disease_guidance` → `agrisense/rules_bridge.py` `evaluate_disease_prediction` → HTTP `/api/v1/rules/5/evaluate` + disease predict endpoint.
- **Tests:** Rule 5 tests in `tests_disease/`.
- **Limitations:**
  - **Confidence of a single humidity reading is never a diagnostic decision** (note contract: `single_rh_reading_is_not_diagnostic=true`).
  - Guidance is nonchemical/IPM-style; **no pesticide/dose/fertilizer rules**; `agronomist_approved=false` always.
  - **No severity detection** (explicitly out of scope; the rule never emits lesion-area or risk-score).
  - `guidance_v1_6` is a draft — `components/rule5_guidance/integrated_v1_6/guidance.json`; specialist signoff pending.

---

## 4. Cross-rule dependency graph (runtime)

```
Rule 1 (soil) ──► Rule 2 (suitability) ──► (pre-planting only)
Rule 1 (soil) ──► (monitoring only)
Climate model ──► Rule 3 (greenhouse) ──► commands (advisory)
Rule 4 (independent) ────────────────────► greenhouse monitoring only
Disease model ──► Rule 5 ──► advisory only (no actuation)
```

- Rule 2 REQUIRES Rule 1 (graph edge); Rule 2 requires NO climate model.
- Rule 3 REQUIRES the climate model (6 cadenced readings); Rule 3 NEVER requires Rule 4.
- Rule 4 REQUIRES nothing — it is an **independent branch** by design.
- Rule 5 REQUIRES disease model; never requires Rule 2/3/4.
- Rule 1 is used by BOTH pre-planting and monitoring journeys.

## 5. Rules decision-vs-advisory contract (explicit)

| Rule | Decision? | Advisory? | Actuation? |
|---|---|---|---|
| Rule 1 | normalizes | yes | no |
| Rule 2 | ranks (advisory) | yes | no |
| Rule 3 | evaluates | yes | commands advisory-only; never executed without explicit control config |
| Rule 4 | evaluates | yes | no (`pump_on=false` always) |
| Rule 5 | none | yes | no |

**Rule 2 vs monitoring:** Rule 2 never re-runs during monitoring — the monitoring journeys skip it by design.

**Rule 1/Rule 2 M2 behavior:** unchanged since M2 final (verified by `tests/test_m2_b2_b4.py` + RH/heat counterfactuals — see evidence manifest).
