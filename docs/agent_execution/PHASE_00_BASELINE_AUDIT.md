# PHASE 00 — Baseline Audit & Repository Discovery

Date: 2026-11-20
Branch: `arena/38ada4cb-agrisence` (from `main` @ d80f903 "Upload complete clean Agrisence project")
Active source: `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/`

## 1. Repository inventory (verified on disk)

Runtime code (~9.6k LOC across the workspace): FastAPI app (`api/app.py`, `api/unified_workflow.py`),
rules (`rules/rule1..4_dynamic`, `backend_adapter`, `profile_validator`, `light_conversion`),
services (`preplanting_service`, `profile_service`, `outdoor_weather_screening`, `workflow_graph`,
`persistence`, `core_component_registry`, `unified_release`, `integration_dependency_gate`, `guidance_audit`),
models (`prediction_pipeline`, `crop_model_router`, `cucumber_prediction_pipeline`, `model_manager`, `model_adapters`),
R5 disease runtime (`agrisense/` with registry/lifecycle/rule5_guidance),
CLI entry (`main.py` → `api.app:app`).

Model artifacts present and committed (verified by file listing):
- Toma tomato climate: `artifacts/catboost_tair.cbm`, `artifacts/gru_model.keras`, scalers, `cucumber_models/*`
  (lightgbm/xgboost/extratrees for cucumber T/RH), `artifacts/metadata.json`.
- Disease models: `models/cucumber/v1/bestmodel.pt`, `lesion_detector_yolo11n.pt`, `models/tomato/v1/best_finetuned_model.pth`.

Config: `profiles_dynamic_draft.json` (only tomato + cucumber; draft_migration, unverified),
`outdoor_weather_screening.json` (stress flags only), `crop_models.json`, `model_config.json`,
`core_component_registry.json`, `workflow_graph.json`, `sensors_registry.json`, `workflow_graph.json`.

Historical Gate evidence (GATE01..05) under `Agrisence/_GATES/_GATES/` — 17 Gate04/05 zip archives + G5D viewer.

## 2. Environment baseline (2026-11-20)

- Python 3.11.2 only (repo targets 3.12.x; requirements declare tensorflow 2.20/torch 2.10 — **not installed here**).
- Installed pip set (cp311, CPU): fastapi, uvicorn, pydantic, numpy 2.1.3, pandas 2.2.3, catboost 1.2.8,
  xgboost 3.1.3, lightgbm 4.6.0, requests, httpx, pytest 8, python-multipart, Pillow.
- Torch (disease/cucumber portability tests) NOT installed — 2 tests fail on import.
- TensorFlow NOT installed — tomato GRU humidity path unverified at runtime; `models/model_adapters.py` documents the `KERAS_BACKEND=torch` opt-in.

## 3. Baseline test results (`pytest tests tests_disease -q -rs`)

394 collected. Result: **384 passed, 10 failed** (all rule4 registry integrity + 2 torch-import).
Failures:
1. `tests/test_core_lifecycle_unified.py::test_team_rules_four_pinned_preflight_green` and 7 `test_unified_release_phase5.py`
   — `CoreComponentError: Core artifact is missing or changed: rule4`.
   **Root cause:** `config/core_component_registry.json` (and `SHA256SUMS.txt`/`UPSTREAM_TEAM_SHA256SUMS_ORIGINAL.txt`,
   and `GATE01_WORKFLOW_AUDIT/STEP06_BASELINE_CORE_HASHES.json`) all record `rules/rule4_dynamic.py` = `3da0e7e2…`,
   but the on-disk file hashes to `50a24cd1…`. The file changed (it is the version whose own unit tests pass:
   irrigation/moisture/pre_dose/max_runtime/tank tests) without the registry being updated.
2. 2 `tests_disease/test_integration_contracts.py` — `No module named 'torch'`.
   **Not a code regression:** torch missing from the sandbox.

The recorded Gate05 evidence (897 passed, 2 skipped) was captured on the owner's Windows machine at a
different state; the on-disk baseline here has drifted. Do not equate the recorded evidence with current status.

## 4. Where the recorded Gate05 gaps actually live (source-verified)

| Gap (from prompt) | Source | Root cause |
|---|---|---|
| Weather not in Rule2 | `services/outdoor_weather_screening.py`, `api/unified_workflow.py`, `services/preplanting_service.py` | Weather retained as context only; rule2 never scores weather; `weather_scored=false` hardcoded |
| Rule2 minimal criteria | `rules/rule2_crop_suitability.py` | Scores only pH+EC (open field) and pH/EC/air/RH/CO2/DLI (greenhouse); ignores soil_moisture/soil_temperature; no fruit crops |
| P2B screening path | `services/crop_sensor_screen_p2b.py` — **absent from active source** (payload exists only under `_GATES/.../P2B_SIMPLE_SENSOR/payload`) | Missing whole module + referenced `crop_catalog_m09`/`crop_requirements_m09b` |
| Fruit crops absent | `config/profiles_dynamic_draft.json` | Only cucumber+tomato (2 crops); no fruit crops |
| Empty `actual_crop_recommendations` | rule2 ranked list w/ partial-score fallback | Ranking not comparable; no coverage-aware ranking; score null if any criterion missing |
| Lighting integration | `api/app.py` `run_cycle`, `api/unified_workflow.py` | pre-planting passes `ppfd_series=None`; monitoring reads light from SQLite store, not payload |
| Irrigation config | `rules/rule4_dynamic.py`, profiles (`example_peat_perlite` only) | Missing medium/method threshold profiles; `blocked_unverified_threshold` |
| Rule4/Rule3 independence | `rules/backend_adapter.py`, `services/workflow_graph.py` | `rule4` requires `rule3` dependency; unified graph forces sequential deps |
| Legacy vs scoped reporting | `api/unified_workflow.py` `_result` | `executed_components`/`skipped_components` + `pre_planting` duplicated; disease trace shape inconsistent |
| Human-approval flags | profiles `data_status=legacy_migrated_unverified`, `outdoor_weather_screening.json approval_status` | Blocks autonomy in evaluation despite source-supported criteria |

## 5. Known non-functional issues

- File name `diseases` typo in folder `Diseace Connection` (do not rename without purpose).
- `.gitignore` covers `data/agrisense_state.sqlite3`? — verify; verify `.venv` excluded from git.
- `OPENAI`/secrets: none found in active source (checked `.env`, key names).

## 6. Top-priority fixes (Phase 1→3)

1. Reconcile rule4 registry hash + document the baseline drift.
2. Rule2 comprehensive rewrite: soil moisture/temperature/EC/pH + weather + greenhouse observations,
   data-driven crop profiles, comparable ranking.
3. Add Egyptian fruit + field-crop profiles (wheat, maize, potato, pepper, eggplant, lettuce, onion, faba bean,
   strawberry, melon, watermelon, grapes, citrus, mango, guava, date palm).
4. Rule3 lighting integration; Rule4 independent + threshold profiles.
5. Unify legacy/scoped execution traces; add actual crop recommendations.
