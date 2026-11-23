# M3-E — Architecture (CP-01 — Foundation)

**Status:** CP-01 (foundation, contracts, baseline) — NOT the full vent controller or
simulator. No movement logic, no lifecycle, no override exists yet in this milestone.
**Branch:** `arena/m3-e-ventilation-simulation` (stacked on `arena/m3-d-irrigation-simulation`)
**Accepted foundation HEAD:** `29defeb7d6d02a73d2b13d209cbf4ec9e5de364f`
**Date:** 2026-11-23 (UTC)

---

## 1. Purpose

Define the foundation for the M3-E software-only greenhouse vent controller and
persistent SG90 simulation without enabling any physical actuation:

- Stable simulated vent resource identity.
- Versioned input/output contracts.
- Policy validation (finite numbers, strict booleans, supported states, units,
  timestamps, scope).
- Documentation of the actual active and legacy execution paths so that CP-02+
  integrate without duplicating or bypassing existing authority.

## 2. Actual active call graph (inspected at `29defeb`)

### 2.1 Direct greenhouse cycle — `POST /api/v1/cycle` (`api/app.py::run_cycle`)

1. Six-cadenced `ReadingIn` samples in memory (`DataBuffer`), scope-isolated by farm/plot.
2. Six readings → climate model (in `api.app` `run_cycle`): `predictor` + `crop_router`.
3. `evaluate_request(request)` (`rules/backend_adapter.py`) →
   - `assess_greenhouse` (`rules/rule3_dynamic.py::assess_greenhouse`) — Rule 3 advisory:
     temp/RH/CO2/DLI, forecast is early-warning only; actions are non-executable unless
     `settings.rule3.control_enabled` is explicitly true **and** every device interlock passes.
   - Optional greenhouse irrigation (Rule 4 decisions live in the unified path; the direct
     cycle path evaluates `evaluator`/rule4 via `results`).
4. `irrigation_controller.evaluate(results.get("rule4", {}))` — recommendation-only shim
   (`controllers/base.py::IrrigationController`).
5. `ventilation_controller.evaluate(results.get("rule3", {}))` — recommendation-only
   shim (`controllers/base.py::VentilationController`). Reports mode
   `recommendation_only`, `command: None`, `executed: False`.
6. Response carries `controllers.irrigation/.ventilation` + `safety` flags.
   `actuator_execution_performed: False`, `pump_command_sent: False`, `esp32_connected: False`.

### 2.2 Unified greenhouse monitoring — `POST /api/v1/workflow/evaluate` and `/monitor` (`api/unified_workflow.py`)

1. `WorkflowRequest` (strict `extra="forbid"`) with explicit farm/plot scope → `_result(payload)`.
2. Climate cycle nodes (`climate_model`, then `rule3`, `rule4`) run only when their inputs are
   supplied (`optional_nodes_run_only_with_data`, `services/workflow_graph.py` plan
   `greenhouse:monitor_existing_crop`).
3. Rule 4 independent branch: `_independent_rule4` — result + `lifecycle_authorization`
   (explicit double opt-in `simulation=true` + `simulation_confirmed=true`); never actuates.
4. Rule 5 disease branch: uncorrelated with Rule 3/4.
5. Final response carries per-node declared/executed/skipped component reporting.

### 2.3 Important isolation facts

- The direct cycle and the unified monitoring path are **separate** entrypoints; both
  must expose the same vent authority in CP-05 and must not bypass each other.
- The `ventilation_controller` shim in the direct cycle reports
  `recommendation_only` today. M3-E CP-05 will extend this path with the common vent
  decision authority (CP-02) without changing the physical contract.
- There is no vent-simulation lifecycle in either path today. M3-D's pump simulation
  (`services/pump_simulation.py`) is the closest precedent for the future vent lifecycle.
- Open-field and pre-planting journeys do not include vent control; the vent controller
  is greenhouse-monitoring-only and will reject incompatible vent inputs.

## 3. Legacy paths (read-only reference)

- `rules/rule3_dynamic.py::assess_greenhouse` remains advisory and non-executable unless
  `control_enabled` is explicitly true in `profiles_dynamic_draft.json -> settings.rule3`
  AND `settings.rule3.min_state_change_s` and every device interlock pass — M3-E does
  **not** enable this production path.
- `controllers/base.py::VentilationController` — recommendation-only shim; retained.
- `services/persistence.py` — existing tables preserved; vent decision history (M3-E CP-03)
  lives in additive-only migration, not a destructive `CREATE TABLE` over `irrigation_states`.
- `services/pump_simulation.py` — the closest M3-D precedent; parallel vent simulation
  (CP-03) should follow its lifecycle/persistence posture without unifying code.
- No M3-E code may rewrite Rule 1/2/3/4 artifacts, scientific model artifacts, profiles,
  the owner hardware inventory, or the current Rule 3 registry entry.

## 4. Resource identity and contract foundation

- **Stable vent resource:** one logical vent per farm/plot scope. Canonical identity is
  the JSON-encoded `(farm, plot)` scope (collision-safe, never delimiter-joined), prefixed
  `vent_v1:`. Crop/stage/environment/device labels are never part of identity, but their
  eligibility and applicability are validated for automatic vent decisions — an unknown,
  unsupported or disabled crop/stage/environment never authorizes a movement. This mirrors
  M3-D irrigation resource identity (identity is farm/plot; decision context is separate).
- **Server-defined vent identity:** `"vent"` (single intended SG90 window actuator per the
  owner inventory HW-623). No physical register/channel/position feedback is implied.
- **Policy version:** `1.0.0` — provisional, software-only; never production-approved,
  never physical. All values explicit and validated.

## 5. Explicit field set (foundation contract — CP-01)

Required for simulation authorization and projection (CP-02+):

| Field | Semantics |
|---|---|
| `desired_state` | `open` or `closed` (never `unknown`; desired is an intent) |
| `simulated_reported_state` | `open`, `closed`, or `unknown` |
| `reported_state_quality` | `ok`, `uncertain`, or `unknown` |
| `simulated_command_status` | `not_requested`, `proposed`, `blocked`, `awaiting_ack`, `acknowledged`, `moving`, `result_pending`, `confirmed`, `expired`, `failed`, `cancelled` |
| `last_simulated_transition_at` | ISO-8601 timestamp or null (when no simulated transition is known) |
| `active_command_identity` | `{command_id, event_id, version}` or null |
| `control_enabled` | literal `false` (never true in M3-E) |
| `simulation` | literal `true` (double opt-in, strict) |
| `simulation_confirmed` | literal `true` (double opt-in, strict) |

## 6. Strict boundaries

- **No physical actuation in any M3-E checkpoint.** `control_enabled` stays literal
  `false`; `actuator_execution_performed`, `physical_window_command`, `hardware_connected`,
  `esp32_connected`, `pump_command_sent` all remain/reported `false`.
- The only acceptable physical-ish action is none: no GPIO, no PWM, no serial, no MQTT,
  no Modbus, no physical window movement, no servo calibration.
- The M3-B-RUNTIME-EXCEPTION-001 remains OPEN; M3-E does not close it.

## 7. Evidence and baseline (CP-01)

- Full inherited regression on branch at `29defeb` + 30 new contract tests:
  **1166 passed, 1 skipped, 1 warning** (53.94s).
- Explicitly: 30 new contract tests (`tests/test_m3_e_contracts.py`).
- Nothing is claimed as verified beyond this milestone. No production thresholds, no
  physical commissioning, no new scientific claims.
