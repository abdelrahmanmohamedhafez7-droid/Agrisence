# Technical-Review Correction Set — 2026-11-21 (Independent Rule4 round)

Branch: `arena/38ada4cb-agrisence`. Correction round P0/P1 per the independent review. No Gate05 close, no Gate06/07, no merge.

## P0 corrections implemented (this round)

### A. Farm/plot-scoped persistence end-to-end
- `services/persistence.py`: `irrigation_key()` carries `(farm, plot)` scope; `get_irrigation_state`/`save_irrigation_state`/`record_confirmed_irrigation` accept and honor the scope. `record_confirmed_irrigation` event_id handling is now scope-aware — same scope + same event_id → idempotent `duplicate=true`; same event_id different scope → deterministic `PersistenceError` (no silent global duplicate).
- `api/app.py`: `IrrigationStateIn`/`ConfirmedIrrigationIn` carry `farm`/`plot` (blank strings rejected); all three irrigation routes forward scope and echo `scope.{farm,plot}` in the response. GET validates non-empty scope strings. Legacy unscoped (no farm/plot) keys still work.
- `api/unified_workflow.py`: `irrigation` block farm/plot must be non-empty strings when provided; mirrored into the independent Rule 4 `rule4_independent` response (`farm`/`plot`).
- Scope is a persistence scope, NOT an authentication boundary — callers need an adapter/proxy layer for multi-tenant isolation (see `OWNER_STEPS_NOT_VERIFIED.md` §4).

### B. Strict simulation opt-in type validation
- `api/unified_workflow.py` (`WorkflowRequest.validate_scenario`): `simulation` and `simulation_confirmed` must each be **literal booleans** when provided — strings ("yes"/"true"/"false"), integers, null are all rejected (422). `simulation=True` requires `simulation_confirmed is True`; `simulation_confirmed=True` without `simulation=True` → 422.
- `services/rule4_simulation.py` remains software-only; no physical actuation.

### C. Coco/tensiometer profile disabled — sensor unit compatibility
- `config/irrigation_simulation_thresholds.json`: `coco_tensiometer` is now `{unit: kPa, enabled: false, disabled_reason: <justification>}` — tensiometers report tension (kPa/centibar), not %VWC; a %VWC threshold cannot be compared against a tension measurement. The valid `peat_perlite_capacitive_calibrated` and `mineral_soil_capacitive_calibrated` profiles (%VWC, 35/45/55 and 30/40/50, still provisional_unverified) are preserved unchanged.
- Supported measurement contracts are documented in the config (`supported_measurement_contracts`) and in `services/rule4_simulation.py` (loader skips disabled profiles; disabled entries require an honest `disabled_reason`).

### D. Weather unit provenance (this session)
- `services/weather_provider.py`: `normalize_injected_weather` now returns `unit_verified` + `unit_source` — explicit unit → `verified/explicit`; `air_temperature_c`/`temperature_2m` key convention → `verified/explicit_key_celsius`; ambiguous key → `unverified/assumed_provisional`; never silently "verified". Fixture provider carries `unit_verified=true, unit_source=explicit_key_celsius`. HTTP provider carries `unit_verified=true, unit_source=provider_contract_celsius` (Open-Meteo returns °C — **NOT verified in this sandbox**).

## P1 verification (this session)
- Full suite: **484 passed, 1 warning** on Linux (`raw_pytest_linux_484_after_correction.txt`).
- New focused tests: `tests/test_p0_cross_endpoint_integration.py` (33 tests — scope-aware persistence, duplicate semantics, strict opt-in, confirmed-dose→state→Rule4 integration, simulation-never-recorded-as-delivery) and `tests/test_six_journey_contracts.py` (8 tests — six-journey contracts + weather unit provenance + unverified weather not scored).
- Six-journey captures: `REAL_REQUEST_RESPONSE_JSON.json` — full request/response JSON for all six journeys (Open Field / Greenhouse × recommend / plant-selected / monitor). All captures are offline TestClient fixture evidence, never live HTTP and never real-model inference.
- Requirements-to-code-to-test matrix: `INDEX_OF_EVIDENCE.md § requirement-to-code-to-test matrix`.

## P0 tests (new this round)
- Duplicate event_id same scope → idempotent `duplicate=true`, no double count.
- Duplicate event_id across scopes → deterministic 422, no silent false-duplicate.
- Blank farm/plot → 422.
- State persists across store reinitialization (process restart) and daily rollover; unscoped legacy key preserved.
- Concurrency: 12 racing same-event threads record exactly once; 8 racing distinct-event threads accumulate.
- Strict opt-in: `simulation`/`simulation_confirmed` × {"yes","true","false","1",1,0,null,[],{}} → 422; literal True pair → 200 with simulated=true.
- coco tensiometer: profile excluded; Rule 4 returns insufficient_data with honest reason.
- Six-journey contracts (incl. unverified weather not scored, weather unit provenance, Rule2 ranked crops for selected crop, `planting_clearance.authorized=false`).

## Files changed (this round)
- `services/persistence.py` (scope-aware event_id, trust-boundary docstring)
- `api/app.py` (scope on models + routes + scope echo; farm/plot validation)
- `api/unified_workflow.py` (strict opt-in, farm/plot validation, weather_location + unit labels)
- `config/irrigation_simulation_thresholds.json` (coco disabled; contracts documented)
- `services/rule4_simulation.py` (skip disabled profiles; measurement-contract doc)
- `services/weather_provider.py` (unit_verified/unit_source provenance)
- `tests/test_p1_regression_weather_rule4_simulation.py` (coco-disabled updates)
- `tests/test_p0_cross_endpoint_integration.py` (NEW)
- `tests/test_six_journey_contracts.py` (NEW)
- `scripts/capture_six_journey_evidence.py` (NEW, offline evidence capture)
- `INDEX_OF_EVIDENCE.md` + `README.md` + `OWNER_STEPS_NOT_VERIFIED.md` + `BEFORE_AFTER_API_EVIDENCE.json` + `REAL_REQUEST_RESPONSE_JSON.json` (this package)

## Executive limits (unchanged)
- No Gate05 close, no Gate06/07, no merge; all agronomic thresholds remain provisional_unverified; weather is never planting clearance; no physical actuation (`pump_command_sent` always false; `actuator_execution_performed: false`).
