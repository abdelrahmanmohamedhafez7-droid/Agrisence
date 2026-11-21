# Technical-Review Correction Set — 2026-11-21 (this session)

Branch: `arena/38ada4cb-agrisence` (head `80420f6`; correction-set fixes **committed on this branch**).
Goal: correct the verified P0/P1 findings from the technical review. **No Gate05 close, no Gate06/07, no merge.**

## P0 fixes delivered

### 1. Fresh/injected weather evidence only — no silent scoring of stale data
- `services/weather_provider.py` (NEW): explicit weather source abstraction.
  - `FixtureWeatherProvider` — offline, deterministic fixture readings.
  - `HttpWeatherProvider` — Open-Meteo live weather; **NOT verified** (see `OWNER_STEPS_NOT_VERIFIED.md`).
  - `resolve_weather(payload, source=..., region=..., now=...)` — precedence: injected payload wins, else configured provider; provider failure is reported honestly; missing/stale/invalid/unsupported source are never fabricated.
  - Freshness threshold 24 h; plausible bounds −50…65 °C; per-reading provenance `{source, provider, fetched_at, freshness_seconds, units}`.
- `rules/rule2_comprehensive.py` — `_weather_criterion()` only scores **fresh** resolved readings or legacy numeric payloads; stale/invalid/missing/provider_failure → `insufficient_data` with an honest reason. Top-level `weather_scored` and crop-level `weather_scored` both require a fresh reading; `weather_provenance` passes through.
- `services/preplanting_service.py` — resolves weather via the provider at the top of `evaluate_preplanting`; injected weather wins; `context.weather_assessment` carries `{status, received, scored, source, provider, read, unit, fetched_at, freshness_seconds, fresh, reason, provenance}`; never silently defaults to a provider when the caller supplied nothing.
- `config/weather_fixtures.json` (NEW) — `default`/`giza`/`cairo`/`alexandria`, `deterministic_fixture_not_live_data`.
- Behavior before: stale/injected weather scored as if fresh. Behavior now: stale/injected-without-timestamp is reported honestly; never scored.

### 2. Rule 4 independent of the climate model and Rule 3
- `services/workflow_graph.py` — removed the `rule3 → rule4` mandatory dependency; the greenhouse monitor plan requires only `climate_model` + `rule3`. Rule 4 may precede Rule 3 or be absent entirely.
- `config/workflow_graph.json` — monitor note updated (rule4 optional; climate model + Rule 3 required; rule4 optional).
- `api/unified_workflow.py` — **independent Rule 4 evaluation** for greenhouse monitoring. A request carrying an `irrigation` block (`medium`, `moisture_method`, `moisture`, `water_level`, `dose`, `state`, optional `tank_unit`/`low_tank_pct`/`actual_flow_ml`/`require_flow_feedback`) evaluates Rule 4 on its own inputs, independent of the climate model and Rule 3. Absent the block, the API reports `rule4_independent: {evaluated: false, status: "not_requested", independent_of_climate_model: true}` and does not gate monitoring on it. Pre-planting `irrigation` blocks are rejected with 422. Safety: Rule 4 still cannot actuate (`pump_command_sent: false`, `actuator_execution_performed: false`).
- Smoke-verified: default graph valid (6 plans); rule4-before-rule3 and rule4-absent both validate; default plan sequence is unchanged (`rule1, climate_model, rule3, rule4, disease_model, rule5`).

### 3. One explicit recommendation contract
- The 7 overlapping recommendation fields (`actual_crop_recommendations`, `ranked_crops`, `combined_advisory_ranking`, `weather_scored`, `weather_suitability_scored`, `no_final_crop_recommendation`, `data_sources.weather`) are now reconciled under a single `recommendation_contract` block in the pre-planting response: `advisory_not_planting_permit`, `no_final_crop_recommendation: true`, `weather_suitability_scored: false`, and a `field_semantics` map explaining each legacy field. The pre-planting response is always advisory-only and never authorizes planting.
- The outdoor heat/cold screen remains a **qualitative, not numerical**, screen: `weather_suitability_scored: false`, `weather_scored` only when Rule 2 evaluated a fresh reading, and `planting_clearance.authorized` stays `false`.

### 4. Honest data sourcing
- `weather_provider_status`/`weather_provider_state`/`weather_provider_reason`/`weather_assessment.*`/`weather_advisory.*`/`data_sources.weather` report exactly where the reading came from (`request_payload` / `provider:fixture` / `provider:http` / `provider:none`) and in what state. Missing weather is **never silently replaced** by fixture data.

## P1/coverage
- Fresh Linux test evidence: **396 passed, 1 warning** (`tests/` 310 + `tests_disease/` 86 = 396; 2 new graph-independence tests added this session). Raw log: `raw_pytest_linux_396_passed.txt`.
- Windows evidence remains **NOT VERIFIED** — see `OWNER_STEPS_NOT_VERIFIED.md`.
- Real model inference remains **NOT VERIFIED** — see `OWNER_STEPS_NOT_VERIFIED.md`.

## Files changed (committed on `arena/38ada4cb-agrisence` in the checkpoint commit)
- `services/weather_provider.py` (NEW), `config/weather_fixtures.json` (NEW), `services/preplanting_service.py`, `rules/rule2_comprehensive.py`, `services/workflow_graph.py`, `config/workflow_graph.json`, `api/unified_workflow.py`, `tests/test_unified_workflow_phase3.py` (graph independence test + mutation3 moved to a genuinely-invalid case), `tests/test_regression_v123_fixes.py` (weather_assessment status/field update).

## Executive limits
- Transport-layer and test semantics are verified; **production readiness is NOT claimed**; **all agronomic thresholds remain provisional_unverified**; **weather is never planting clearance**; **no physical actuation** (pump_command_sent is always false).
