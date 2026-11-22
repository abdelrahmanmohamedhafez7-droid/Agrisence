# M3-D — Common Irrigation Architecture

**Status:** implemented (software-only simulation; no actuation)
**Date:** 2026-11-22 (UTC)
**Tested source commit:** `249913360cba06c552955cd10464c2c47c7d9b05`
**Build target:** open field + greenhouse (common path), software-only simulation

---

## 1. Purpose and scope

M1-M3-C provided a greenhouse-only production Rule 4 path (fails closed on
unverified production thresholds), a provisional software-only simulation path
(greenhouse-gated) and — separately — an out-of-band advisory FAO-style open-field
heuristic that never actuates and is never wired into monitoring.

M3-D completes the **common irrigation decision architecture**: one decision path
that evaluates both `open_field` and `greenhouse` environments, requires an
explicit software-only simulation opt-in for open-field scheduling, keeps the
greenhouse production path unchanged, and preserves the M3-C isolation contract.

This is **not** an agronomist-validated production threshold system. The simulation
thresholds remain provisional and documented
(`config/irrigation_simulation_thresholds.json`, `provisional_unverified`).

## 2. Architecture diagram

```
HTTP POST /api/v1/workflow/evaluate  (unified workflow)
  │
  ├── (pre-planting, any environment) → Rule 1/2 pre-planting journey
  │     Rule 4 never evaluated; irrigation block is rejected (422).
  │
  └── (monitor_existing_crop, open_field | greenhouse)
        │
        ├── environment == greenhouse
        │     ├── independent `irrigation` block (none) → rule4_independent: not_requested
        │     ├── independent `irrigation` block present:
        │     │     ├── non-simulation → production Rule 4 (greenhouse_irrigation_decision)
        │     │     │     production path fails closed on unverified thresholds
        │     │     └── simulation=true + simulation_confirmed=true → common simulation path
        │     └── climate cycle path (unchanged): climate_context.irrigation → team rule4
        │
        ├── environment == open_field
        │     ├── independent `irrigation` block present — REQUIRES simulation opt-in
        │     │     ├── simulation absent → evaluated=False (honest; reason documented)
        │     │     └── simulation=true + simulation_confirmed=true → common simulation path
        │     │           (crop gated by list_irrigation_crops("open_field"); stage honestly reported)
        │     └── no climate_model / rule3 / greenhouse_observations (still skipped)
        │
        └── independent Rule 4 is NEVER gated on successful climate-model execution

Common simulation decision path  (services/rule4_simulation.py)
  ├── crop/stage gating (environment-aware)
  ├── simulation profile resolution (provisional; greenhouse-only coco disabled)
  ├── moisture validation (units, method, window, quality, provenance, freshness)
  ├── water-source gate:
  │     ├── structured water_source (water_source.py) → tank/network/alternative
  │     └── legacy continuous tank Reading (greenhouse compatibility)
  ├── dose/limits/cooldown/usage-limit enforcement (min(configured, remaining capacity))
  ├── flow-fault detection on actual_flow_ml (post-dose)
  └── simulated decision: irrigate_recommended | waiting | no_action | stop_target_reached
                          | limit_reached | storage_on_blocked | blocked_sensor | blocked_tank | flow_fault

Persistent pump simulation lifecycle  (services/pump_simulation.py)
  ├── POST  /api/v1/pump-simulation/operations        — create (scope-keyed reservation)
  ├── POST  /api/v1/pump-simulation/operations/{id}/transitions
  ├── GET   /api/v1/pump-simulation/operations/{id}
  ├── GET   /api/v1/pump-simulation/operations
  └── GET   /api/v1/pump-simulation/accounting
```

## 3. The common decision path — environment and water-source support

### 3.1 Environment awareness

- `environment` flows into `_simulation_decision_body` / `simulation_irrigation_decision`.
- `list_irrigation_crops(environment, profile_file)` gates which crops are eligible.
- Crop/stage gating: greenhouse crops are gated by the documented `environmental_requirements.air`
  stage contract (required stage must be a configured air band). Open-field crops have no recorded
  growth-stage contract in `config/profiles_dynamic_draft.json`; the stage is an opaque but validated
  declared string (non-empty, honestly reported — never fabricated).
- `open_field` + simulation requires the double opt-in; the same path serves both environments.

### 3.2 Water-source gate

A structured `water_source` (the preferred, versioned contract) is resolved by
`services/water_source.py`. A **legacy continuous-tank `water_level` Reading** is still accepted
for greenhouse compatibility (identical behavior to M3-C). Exactly one of the two forms is required
per request. No water source may bypass the common safety controls.

### 3.3 Recommendation ≠ command ≠ receipt ≠ execution ≠ simulated confirmation

The recommendation is an advisory decision. The `pump_simulation` lifecycle (M3-D) is a separate
software-only accounting boundary:

- `recommendation` — advisory decision (read-only)
- `simulated_command` — `create_operation` reserves capacity and emits a `command_created` event
- `acknowledged` — receipt recorded (no execution)
- `simulated_running` — simulator enters running state (no hardware; `simulated_pump_running=True`)
- `simulated_confirmation` — compatible simulated evidence confirms delivery (never physical)

These are distinct states with distinct event types and timing; no state is ever collapsed.

## 4. Fail-closed behaviors

| Where | Rule |
|---|---|
| Open-field + non-simulation | `evaluated=False`, `status=insufficient_data`, reason documents requirement for simulation opt-in |
| Unknown/unsupported water source | `blocked_tank`; `water_source_status=unknown` |
| Float switch without polarity | `blocked_tank`; `water_source_status=unknown` (never inferred) |
| Tank %VWC below low_tank_pct | `blocked_tank` |
| Stale/future/future-dated moisture | `blocked_sensor` |
| NaN/Inf/bool/negative/zero dose config | `insufficient_data` / validation error |
| Dose/run rounding | `floor` — never exceeds configured limits |
| Concurrent active operation for same resource | rejected (409) |
| Replay with different payload | rejected (409) |
| Terminal state transition attempt | rejected (409) |
| Stale expected_version | rejected (409) |
| Flow fault beyond tolerance | confirmed never; operation fails |

## 5. What this architecture does NOT establish

- No physical actuation of any kind.
- No production irrigation thresholds (`TRUSTED_PRODUCTION_CRITERIA` remains EMPTY;
  `irrigation_simulation_thresholds.json` remains `provisional_unverified`).
- No verified calibration of any water-flow meter, float switch, or tank level over time.
- No deployment readiness.
- No M3-E/M3-F/M3-G/M4 responsibilities.

## 6. Relationship to existing paths

- Greenhouse production Rule 4 path: **unchanged** (`greenhouse_irrigation_decision`, frozen hashes).
- Open-field pre-existing FAO-style advisory (`open_field_advice`) is out of scope — it remains an
  indicative, never-actuating heuristic and is NEVER wired into monitoring.
- M3-C workflow behavior is preserved: greenhouse monitoring can still supply the climate cycle
  (`climate_context.irrigation`) or an independent Rule 4 block; the independent path now also
  supports open-field.
