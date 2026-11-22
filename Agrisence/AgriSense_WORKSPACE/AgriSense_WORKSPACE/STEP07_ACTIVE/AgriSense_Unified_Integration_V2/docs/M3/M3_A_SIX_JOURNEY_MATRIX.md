# M3-A — Six-Journey Execution Matrix

**Baseline:** `a7393fb` (M2 evidence commit; code `5124748`; see acceptance report section 11 for run-by-run test logs)
**Date:** 2026-11-22 (UTC)
**Note on chronology:** The matrix is **not chronological** — the six journeys
are directional acceptance groups (2 environments × 3 scenarios), not a
time-ordered sequence. No Rule 2 re-run is permitted during monitoring.
No journey grants planting clearance or any actuation.

**Capture method:** offline TestClient + in-memory temp SQLite store
(`scripts/capture_six_journey_evidence.py`, mode `offline_testclient_fixture`).
**Result at baseline:** all 6 journeys HTTP 200; full raw capture in the
acceptance report (`M3_A_ACCEPTANCE_REPORT.md`).

> **M3-G correction (2026-11-22, independent review):** six HTTP 200 responses establish route availability only — they do NOT constitute full-system integration. M3-G acceptance must exceed HTTP 200 checks: correct components execute in all six journeys; correct decision/advisory inputs; unsupported inputs cannot silently influence decisions; real model inference wherever artifacts are actually available; missing-artifact and missing-dependency failure modes; disease prediction → Rule5; climate forecast → Rule3; independent Rule4 in both environments; optional NPK and soil-type scenarios; pump and vent simulation lifecycle; device disconnect/reconnect and fault recovery; farm/plot isolation; persistent state across restart; safety properties and no physical actuation; backward compatibility and M2 regression tests. Offline TestClient smoke captures remain supplemental evidence only.

## The matrix

| # | Journey | Rule 1 | Rule 2 | Weather / obs | Climate model | Rule 3 | Rule 4 | Disease model + Rule 5 | Status / honesty |
|---|---|---|---|---|---|---|---|---|---|
| 1 | open_field · plant_selected_crop | executed | executed (target crop only) | fresh injected weather, scored | skipped | skipped | skipped | skipped (no image in pre-planting) | `partial_assessment`; actuator false |
| 2 | open_field · recommend_crop | executed | executed (ranked discovery) | fresh injected weather, scored | skipped | skipped | skipped | skipped (no image in pre-planting) | `partial_assessment`; actuator false |
| 3 | open_field · monitor_existing_crop | executed | skipped (no re-run during monitoring) | fresh injected weather — advisory only | skipped | skipped | skipped (greenhouse-only independent path) | executed only if image uploaded — **else `disease_model_no_image` / `rule5_no_prediction` skipped** | `monitoring_partial_without_image` (no image); actuator false |
| 4 | greenhouse · plant_selected_crop | executed | executed (target crop only) | fresh injected weather — context only; greenhouse_observations advisory | skipped | skipped | skipped | skipped (no image in pre-planting) | `partial_assessment`; actuator false |
| 5 | greenhouse · recommend_crop | executed | executed (ranked discovery) | fresh injected weather — context only; greenhouse_observations advisory | skipped | skipped | skipped | skipped (no image in pre-planting) | `partial_assessment`; actuator false |
| 6 | greenhouse · monitor_existing_crop | executed | skipped (no re-run during monitoring) | fresh injected weather — advisory only | skipped (not requested) | skipped (not requested) | **executed independently** (double-opt-in simulation) + confirmed-dose registration + persisted state read-back | executed only if image uploaded — **else `disease_model_no_image` / `rule5_no_prediction` skipped** | `monitoring_partial_without_image` (no image); actuator false; simulation `provisional_unverified_not_for_production` |

## Key properties

1. **Pre-planting scenarios never run climate control / Rule 3 / Rule 4 / disease.**
   This is enforced by `config/workflow_graph.json`
   (`recommend_crop`/`plant_selected_crop` plans contain only `rule1`,
   `weather_context`/`greenhouse_observations`, `rule2`) and by the graph
   validator, which fails closed on misplaced nodes.
2. **Monitoring never re-runs Rule 2.** Rule 2 is a pre-planting/target-crop
   assessment; the monitoring scenarios run Rule 1 + optional disease +
   (greenhouse only) optional climate model/Rule 3 + independent Rule 4.
3. **Open-field monitoring has no independent irrigation path.** Irrigation
   evaluation is greenhouse-only (`api/unified_workflow.py`:
   `irrigation` validates `environment == "greenhouse"` and
   `scenario == "monitor_existing_crop"`). Open-field Rule 4 is reached only
   via the confirmed-dose/persistence path, which is trusted-adapter-tokened
   and ends at storage, never actuation.
4. **Independent Rule 4 is not gated by Rule 3 or the climate model.** The
   greenhouse monitoring journey (6) executes `rule4_team_irrigation` with its
   own inputs even when the climate model is skipped. This is the deliberate
   Rule 4 independence property.
5. **Rule 5 / disease inference never actuates.** It returns advisory content
   only; a humidity-associated disease handoff emits a `advisory_review_only`
   note with `actuator_request_generated: false`.
6. **Every journey records `safety.actuator_execution_performed: false` and
   `pump_command_sent: false`.**

## Journey-by-journey honesty notes

### Journey 1 — Open Field, plant selected crop
- Rule 2 runs on the selected crop only; `weather_scored=true` (fresh injected
  reading, single-reading advisory screen); `weather_provider_status=fresh`.
- The selected crop's ranking is advisory, never a planting permit.
- **Not verified:** no verified multi-day weather suitability; no field-tested
  dose; no actuation.

### Journey 2 — Open Field, recommend crop
- Discovery mode; ranked crop list with per-criterion evidence; weather
  screening is single-reading qualitative (`combined_advisory_ranking`);
  weather score is never a suitability score.
- **Not verified:** no verified crop thresholds; no multi-day predictions.

### Journey 3 — Open Field, monitor existing crop
- Rule 1 executed; climate/greenhouse nodes skipped by design; disease
  inference optional with image.
- Confirmed-dose + persisted-state steps are end-to-end demonstrable (trusted
  token) but **are not a Rule 4 irrigation decision** — open-field irrigation
  is FAO-style advisory-only (`open_field_advice`), not a dose-cycle engine.
- **Not verified:** any actual actuation; Rule 4 in open field has no dose
  cycle or tank interlocks.

### Journey 4 — Greenhouse, plant selected crop
- Rule 2 runs on the selected crop only; greenhouse observations are
  advisory (Stage/period target comparison, no score).
- Weather is fresh but **not used for suitability scoring** in greenhouse
  pre-planting (`weather_scored=false`).
- **Not verified:** no verified crop thresholds; no thermal/light suitability
  verdict beyond the advisory structural context block.

### Journey 5 — Greenhouse, recommend crop
- Discovery mode; no final recommendation.
- **Not verified:** as journey 4.

### Journey 6 — Greenhouse, monitor existing crop
- Independent Rule 4 runs with the double-opt-in simulation opt-in
  (`irrigation.simulation=true` + `simulation_confirmed=true`); thresholds are
  provisional (`provisional_unverified_not_for_production`);
  `pump_on=false`; `requires_external_safety_interlocks=true`.
- The climate model and Rule 3 are NOT run (not requested in this capture);
  they run independently of Rule 4.
- Confirmed-dose registration (trusted token) writes the immutable event log
  and advances the scoped irrigation state; state read-back is verified.
- Disease model + Rule 5 optional with image (not captured in the offline
  capture).

## Contracts exercised per journey

| Contract | Journeys |
|---|---|
| Rule 1 soil ingestion + quality gate | 1, 2, 3, 4, 5, 6 |
| Rule 2 advisory ranking / per-criterion evidence | 1, 2, 4, 5 |
| Weather freshness/unit verification (open field) | 1, 2, 3 |
| Greenhouse structural context block | 4, 5, 6 (advisory) |
| Greenhouse structural/outdoor-heat block (independent of indoor suitability) | 4, 5, 6 |
| Rule 3 / climate model | 6 (skipped in offline capture; tested by suite) |
| Independent Rule 4 (greenhouse) | 6 |
| Confirmed-dose ledger (trusted token) | 3, 6 |
| Disease model + Rule 5 | optional, all monitoring journeys (not captured offline) |

## Test evidence

- `tests/test_six_journey_contracts.py` (journey contracts; 200 responses +
  executed/skipped sets)
- `tests/test_m1_six_journey_config.py` (config-driven plans)
- `tests/test_api_crop_routing.py` (crop routing per journey)
- Offline capture: `scripts/capture_six_journey_evidence.py` — 6/6 journeys HTTP 200
