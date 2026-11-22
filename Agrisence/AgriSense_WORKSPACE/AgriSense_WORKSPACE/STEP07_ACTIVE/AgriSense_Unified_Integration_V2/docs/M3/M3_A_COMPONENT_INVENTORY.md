# M3-A — Component Inventory & Verification Status

**Baseline:** `a7393fb` (M2 evidence commit; code `5124748`; see acceptance report section 11 for run-by-run test logs)
**Branch:** `arena/m3-a-audit` (docs/evidence only; no production-code changes)
**Date:** 2026-11-22 (UTC)
**Scope:** Full repository audit. No hardware is connected. No agronomic
certification is claimed. Verification categories are used consistently so
every claim is honest about what is and is not proven.

## Verification categories (used throughout this document)

| Category | Meaning |
|---|---|
| `IMPLEMENTED_AND_TESTED` | Code exists and the automated suite exercises it at the final SHA. |
| `IMPLEMENTED_NOT_FULLY_TESTED` | Code exists; tests cover part of the behavior, but not all paths/endpoints. |
| `PARTIALLY_INTEGRATED` | Code exists but is reachable only through one of several possible routes, or is wired in but not asserted end-to-end. |
| `NOT_IMPLEMENTED` | Required behavior has no code. |
| `EXTERNAL_DEPENDENCY_MISSING` | Code exists but a required external runtime is absent in this environment. |
| `RESEARCH_CRITERION_MISSING` | A required agronomic/science criterion is absent (e.g. verified thresholds). |
| `INTENTIONALLY_OUT_OF_SCOPE` | Deliberately not part of the accepted baseline. |

---

## 1. Repository / package structure

| Component | Evidence | Status |
|---|---|---|
| Top-level FastAPI app | `api/app.py` (~1,077 lines) — single `/docs`, V1.2.4 team canonical + disease + unified workflow routes | `IMPLEMENTED_AND_TESTED` (735 tests collected at baseline) |
| Unified workflow routing | `api/unified_workflow.py` (~966 lines) — 3 scenarios × 2 environments = 6 plan groups (10 concrete cases) | `IMPLEMENTED_AND_TESTED` (735 tests collected at baseline; journey contracts in `tests/test_six_journey_contracts.py`) |
| Workflow graph gate | `config/workflow_graph.json` + `services/workflow_graph.py` | `IMPLEMENTED_AND_TESTED` |
| Pre-planting service | `services/preplanting_service.py` | `IMPLEMENTED_AND_TESTED` |
| Outdoor weather screening | `services/outdoor_weather_screening.py` | `IMPLEMENTED_AND_TESTED` |
| Greenhouse structural context | `services/greenhouse_structural_context.py` | `IMPLEMENTED_AND_TESTED` |
| Persistence (SQLite) | `services/persistence.py` (`GreenhouseStore`) | `IMPLEMENTED_AND_TESTED` (735 tests collected at baseline incl. M1 scope/confirmed-dose contracts) |
| Rule 4 simulation | `services/rule4_simulation.py` (software-only, never actuates) | `IMPLEMENTED_AND_TESTED` |
| Weather provider | `services/weather_provider.py` (fixture + Open-Meteo HTTP) | `IMPLEMENTED_AND_TESTED` (offline fixture path; live HTTP not exercised) |
| Integration dependency gate | `services/integration_dependency_gate.py` | `IMPLEMENTED_AND_TESTED` |
| Crop-model router | `models/crop_model_router.py` (lazy, config-driven) | `IMPLEMENTED_AND_TESTED` |
| Core component registry | `services/core_component_registry.py` + `config/core_component_registry.json` | `IMPLEMENTED_AND_TESTED` |
| Disease integration package | `agrisense/` (api, adapters, registry, images, rules_bridge, component registry/lifecycle, rule5_guidance) | `IMPLEMENTED_AND_TESTED` (`tests_disease/` 86 tests) |
| ESP32 / IoT boundary | `iot/adapters.py` + `iot/contracts.py` (Disabled + Simulated adapters only) | `IMPLEMENTED_AND_TESTED` (simulation path only; no real transport) |
| Human docs | `docs_unified/` (16 files) + `docs_disease/` (9 files) + root README/guides | `IMPLEMENTED_AND_TESTED` (docs; no machine-check) |

## 2. Rules 1–5

| Rule | Where | Status | Notes |
|---|---|---|---|
| Rule 1 — soil ingestion/normalization/quality | `rules/rule1_soil_analysis.py` | `IMPLEMENTED_AND_TESTED` | Modbus register map, EC-derived NPK warning, staleness, future timestamp rejection |
| Rule 2 — crop suitability | `rules/rule2_crop_suitability.py` + `rules/rule2_comprehensive.py` (~2,465 lines) | `IMPLEMENTED_AND_TESTED` | Profile-driven, advisory; 18 crops (20 listed incl. 2 archived); weather screening integrated |
| Rule 3 — greenhouse control | `rules/rule3_dynamic.py` (~576 lines) | `IMPLEMENTED_AND_TESTED` | Advisory; actuator actions disabled unless `settings.rule3.control_enabled` + interlocks; vent decision logic exists but `control_enabled` is never configured true (see M3-A_EMBEDDED doc) |
| Rule 4 — irrigation | `rules/rule4_dynamic.py` (~463 lines) + `services/rule4_simulation.py` | `IMPLEMENTED_AND_TESTED` | Greenhouse decision (blocked until verified thresholds) + open-field FAO-style advice + simulation mode (double opt-in, never actuates) |
| Rule 5 — disease guidance | `agrisense/rule5_guidance.py` + `guidance_v1_2.json` + `guidance_v1_4.json` + `components/rule5_guidance/integrated_v1_6/guidance.json` | `IMPLEMENTED_AND_TESTED` | Advisory only; never generates treatment/actuation; specialist signoff always pending |

## 3. Climate AI (models)

| Component | Evidence | Status | Notes |
|---|---|---|---|
| Tomato climate: CatBoost Tair | `artifacts/catboost_tair.cbm` (120 features) | `IMPLEMENTED_AND_TESTED` | Loads in this environment (torch/numpy present); **deployment policy = `persistence_fallback`** — CatBoost output is diagnostics-only, not used for production forecast |
| Tomato climate: Keras/GRU Rhair | `artifacts/gru_model.keras` (3.13.2; 6×10 input) | `EXTERNAL_DEPENDENCY_MISSING` | Cannot load here: no TensorFlow and no Keras in the venv; tests exercise the artifact contract (zip structure) and the pipeline logic with mocks — **mocks prove contracts, not loadability**. Corrected M3-B: real loading + inference attempt in a suitable isolated environment (documented dependencies); explicit blocker report + reproducible acceptance path if unavailable; no silent retraining/replacement |
| Cucumber climate: LightGBM+XGBoost+ExtraTrees | `artifacts/cucumber_ensemble_manifest.json` + `artifacts/cucumber_models/*` (122 features, Tair/Rhair) | `IMPLEMENTED_AND_TESTED` | Loads and predicts in this environment (`lightgbm 4.7.0`, `xgboost 3.2.0`, native portable ExtraTrees NPZ); 735 tests collected |
| Crop-model router | `models/crop_model_router.py` | `IMPLEMENTED_AND_TESTED` | Lazy load; registry contract enforced; unknown/missing crops rejected |
| Native portable ExtraTrees | `models/portable_estimators.py` | `IMPLEMENTED_AND_TESTED` | Non-pickle NPZ decision-tree inference; unit-tested |
| XGBoost lifecycle guard | `models/xgboost_lifecycle.py` | `IMPLEMENTED_AND_TESTED` | atexit release of booster handles |

## 4. Disease AI (models)

| Component | Evidence | Status | Notes |
|---|---|---|---|
| Tomato disease model | `models/tomato/v1/best_finetuned_model.pth` (EfficientNet-B0, 10 classes) | `IMPLEMENTED_AND_TESTED` | **Verified loadable in this environment** (torch 2.15.0 CPU); adapter end-to-end inference works (`agrisense/adapters.py` `TomatoAdapter`) |
| Cucumber disease model | `models/cucumber/v1/bestmodel.pt` + `lesion_detector_yolo11n.pt` + `inference.py` (EfficientNet-B0 + YOLO11n selective fusion, 6 classes) | `IMPLEMENTED_AND_TESTED` after dependency install | Verified loadable in this environment **after** `pip install ultralytics==8.4.192` + `opencv-python-headless` (see note); `agrisense/adapters.py` `CucumberAdapter` |
| Disease model registry | `model_registry.json` (cucumber/tomato v1) | `IMPLEMENTED_AND_TESTED` | Versioned manifest; SHA-256 weights verification enforced |
| Disease adapter / contract | `agrisense/adapters.py` | `IMPLEMENTED_AND_TESTED` | Fail-closed on version/class-order mismatch; no silent fallback |
| Disease guidance (Rule 5) | `agrisense/rule5_guidance.py` + `components/rule5_guidance/` | `IMPLEMENTED_AND_TESTED` | Nonchemical advisory only; `specialist_confirmation=false` by policy |
| Tomato release status | `model_registry.json` | `RESEARCH_CRITERION_MISSING` | `validation_blocked_development_only`; scientific validation blocked |
| Cucumber release status | `model_registry.json` | `RESEARCH_CRITERION_MISSING` | `development_only_external_validation_pending`; external validation pending |

> **Note (audit attempt):** ultralytics 8.4.192 was installed for this audit
> because cucumber inference is otherwise un-verifiable in this environment.
> It requires a GUI/system codec; `opencv-python` failed on `libGL.so.1`, so
> `opencv-python-headless` was substituted to load the detector. Both are
> installed OUTSIDE the repo (venv `/home/user/venv-agrisence`); **no repo file
> was modified**. Deployment still requires `ultralytics==8.4.192` + full
> `opencv-python` (or a headless-compatible variant) on the target machine.

## 5. IoT / embedded boundary

| Component | Evidence | Status | Notes |
|---|---|---|---|
| ESP32 adapter (disabled) | `iot/adapters.py` — `DisabledESP32Adapter` | `IMPLEMENTED_AND_TESTED` | Production default; never transmits |
| ESP32 adapter (simulated) | `iot/adapters.py` — `SimulatedESP32Adapter` | `IMPLEMENTED_AND_TESTED` | In-memory heartbeat/sequence simulator; **never wired into `/api/v1/cycle`, actuators, or persistent state** (explicitly deliberate) |
| Telemetry contracts | `iot/contracts.py` — `TELEMETRY_SCHEMA_VERSION=1.0`, `validate_telemetry` | `IMPLEMENTED_AND_TESTED` | Versioned envelope, freshness window (600s max age, 30s clock lead), monotonic sequence check, ≤64 sensors |
| Modbus register map (Rule 1) | `rules/rule1_soil_analysis.py` (ZTS-3002 map 0x0000–0x0008) | `IMPLEMENTED_AND_TESTED` | Input-side only; no live transport |

## 6. Persistence / state

| Component | Evidence | Status | Notes |
|---|---|---|---|
| SQLite store | `services/persistence.py` (`GreenhouseStore`) | `IMPLEMENTED_AND_TESTED` | Light samples (ppfd/lux), irrigation states (per scope), confirmed-dose event log (immutable, idempotent), trusted timezone day derivation |
| Data buffer (readings) | `api/app.py` (`_buffer_for`) | `IMPLEMENTED_AND_TESTED` | In-memory per-scope buffer (not restart-durable) |
| Irrigation confirmed-dose API | `api/app.py` (`PUT /api/v1/irrigation/state`, `POST /api/v1/irrigation/confirmed-dose`) | `IMPLEMENTED_AND_TESTED` | Trusted-adapter token required for confirmed-dose writes |
| Farm/plot scope | `farm`/`plot` fields throughout | `IMPLEMENTED_AND_TESTED` | Scope-derived; **not** an authentication boundary (documented) |

## 7. Weather / location

| Component | Evidence | Status | Notes |
|---|---|---|---|
| Weather providers (fixture + Open-Meteo) | `services/weather_provider.py` | `IMPLEMENTED_AND_TESTED` | Offline fixture path fully tested; HTTP path code-reviewed, not exercised (no network to Open-Meteo in this environment) |
| Farm location config | `config/farm_locations.json` | `IMPLEMENTED_AND_TESTED` | Trusted geography wins over caller-declared values |
| Outdoor weather screening | `services/outdoor_weather_screening.py` | `IMPLEMENTED_AND_TESTED` | Qualitative, not a numeric weather score; never a planting permit |

## 8. Known NOT_IMPLEMENTED / EXTERNAL_DEPENDENCY_MISSING / RESEARCH_CRITERION_MISSING

| # | Item | Category | Why |
|---|---|---|---|
| 1 | Keras/GRU climate model load in THIS environment | `EXTERNAL_DEPENDENCY_MISSING` | No TensorFlow, no Keras in venv. Corrected M3-B plan: real isolated-environment load + inference attempt; explicit blocker report + reproducible acceptance path; mocks are not a loadability proof |
| 2 | Live IoT transport (MQTT / Modbus / ESP32) | `EXTERNAL_DEPENDENCY_MISSING` | No physical device or transport is commissioned; by design |
| 3 | Real actuation (pump / vent) | `EXTERNAL_DEPENDENCY_MISSING` | No hardware; `control_enabled` never set true in profiles; pump_on always False |
| 4 | Verified irrigation thresholds | `RESEARCH_CRITERION_MISSING` | Only provisional unverified profiles exist; production path is blocked |
| 5 | Scientific/agronomic validation of disease models | `RESEARCH_CRITERION_MISSING` | Tomato validation blocked, cucumber external validation pending |
| 6 | Crop threshold verification | `RESEARCH_CRITERION_MISSING` | Profiles marked `research` / `unverified` throughout (`schema_status: research_supported_draft`) |
| 7 | Live weather (Open-Meteo HTTP) | `EXTERNAL_DEPENDENCY_MISSING` | Not exercised in this environment; fixture path tested |
| 8 | NPK independent-measurement profiles | `NOT_IMPLEMENTED` | ZTS-3002 default is EC-derived placeholder; Rule 1 never treats it as independent. Corrected M3-C (owner-approved 2026-11-22): NPK optional; missing NPK never blocks evaluation; EC-derived/unverified/incompatible never affects a decision; valid independent NPK MAY participate in a scientifically defensible nutrition assessment when method/units/crop-stage applicability + evidence-backed criteria are available; bounded effect only; no invented thresholds/doses; nutrition assessment distinguished from pre-planting crop suitability |
| 9 | Soil type verification | `NOT_IMPLEMENTED` | `soil_type` is recorded as context but never compared to a per-texture criterion. Corrected M3-C (owner-approved 2026-11-22): soil type optional; absent → workflows continue normally; present+valid → defensible texture-specific interpretations where supported (moisture, water-holding, crop/root-zone); no arbitrary penalties/bonuses; texture distinguished from growing medium; counterfactual tests required; advisory-only + research limitation where criteria unavailable |
| 10 | Multi-day/forecast weather suitability | `NOT_IMPLEMENTED` | Outdoor screening is single-reading qualitative only |

## 9. INTENTIONALLY_OUT_OF_SCOPE (for this milestone)

| Item | Reason |
|---|---|
| M3-B/C/D/E/F/G implementation | Owner approved M3-A audit/docs only |
| Hardware actuation / commissioning | Explicitly out of scope |
| Agromantic certification / planting clearance | Never granted by this repository |
