# M3-E — Input and Safety Contract (CP-01 — Version 1.0.0)

**Status:** Foundation contract (CP-01). NOT production-approved. Provisional,
software-only, explicit.
**Version:** `1.0.0` (`services/vent_contracts.py`)

---

## 1. Purpose

Minimal, versioned definition of the vent simulation input/output contract and the
policy validation rules for the M3-E software-only greenhouse vent controller.

## 2. States

**Desired state (open/closed):** a requested movement intent. Never `unknown`.
`("open", "closed")` — exact match, strict string, never truthy values.

**Simulated reported state:** `("open", "closed", "unknown")`.
`unknown` is required for an unassessed or uncertain reported state.

**Command status:**
`not_requested | proposed | blocked | awaiting_ack | acknowledged | moving |
result_pending | confirmed | expired | failed | cancelled`.

**Reported quality:** `("ok", "uncertain", "unknown")`.

## 3. Inputs

### 3.1 Command context

| Field | Rule |
|---|---|
| `farm`, `plot` | optional; when provided must be non-empty strings (normalized lowercase). Stable farm/plot scope; descriptive metadata is never part of identity. |
| `desired_state` | required, strict string in `("open", "closed")` |
| `simulation` | required, literal boolean `true` |
| `simulation_confirmed` | required, literal boolean `true` (double opt-in; literal `True` only; never strings/ints) |
| `control_enabled` | must be literal boolean `false` (M3-E never enables production control; never caller-supplied) |
| `requested_at` | ISO-8601 timestamp with timezone offset (naive timestamps rejected) |
| crop/stage/environment | descriptive metadata only; never part of identity, never used for authorization |

### 3.2 Outputs / projection

| Field | Rule |
|---|---|
| `desired_state` | strict string in `("open", "closed")` |
| `simulated_reported_state` | strict string in `("open", "closed", "unknown")` |
| `reported_state_quality` | strict string in `("ok", "uncertain", "unknown")` |
| `simulated_command_status` | strict string from the 11-value status set |
| `last_simulated_transition_at` | ISO-8601 timestamp or null |
| `active_command_identity` | `{command_id, event_id, version}` or null; never an array of unvalidated objects |
| `control_enabled` | literal `false` (always) |
| `simulation` | literal `true` (always) |
| `simulation_confirmed` | literal `true` (always) |

## 4. Policy validation (version 1.0.0)

- `version` must equal `"1.0.0"`.
- `control_enabled` must be literal `false`. `simulation`/`simulation_confirmed` must be
  literal `true`.
- Any of `acknowledgment_deadline_s`, `movement_deadline_s`, `result_deadline_s` when
  present must be a finite, positive number (strict).
- Any of `min_open_dwell_s`, `min_closed_dwell_s`, `min_transition_interval_s`,
  `anti_chatter_interval_s` when present must be a finite, non-negative number.
- Any of `hysteresis_band_c`, `open_temperature_c`, `close_temperature_c` when present
  must be a finite number (zero allowed).
- `states_supported` may only be `["open", "closed"]`.
- Nested dict/list values are never accepted for scalar fields.
- Any extra unlisted field is ignored for output (the returned policy is keyed only by
  the documented allowlist).
- Every policy returned by `validate_policy` is marked `provisional: true`.

Units are explicit: `seconds` for deadlines/dwells/intervals, `celsius` for
temperatures/bands. The simulation never infers units from values.

## 5. Resource identity

- Canonical identity: JSON-encoded `[farm, plot]`, lowercased, prefixed `vent_v1:` —
  collision-safe, never delimiter-joined.
- Descriptive metadata (crop/stage/environment/device labels) never enters the identity.
- Server-defined vent identity inside a plot: `"vent"` — one intended actuator (owner
  inventory HW-623 SG90 micro servo).
- Legacy unscoped posture (no farm/plot) is supported (mirrors M3-D); a provided-but-empty
  scope is rejected.

## 6. Safety and non-actuation invariants

- No GPIO, PWM, serial, Modbus, MQTT, ESP32 firmware, relay, valve or pump command.
- `physical_window_command`, `hardware_connected`, `esp32_connected`,
  `actuator_execution_performed`, `pump_command_sent` remain `false` / absent.
- No production services consume vent simulation inputs.
- The vent controller is greenhouse-monitoring-only; open-field monitoring and pre-planting
  journeys reject vent simulation inputs.
- No caller can supply an arbitrary desired position as automatic authority.
- No shared-resource path allows a second concurrent in-flight command; (lifecycle
  guarantees land in CP-03).

## 7. Explicit non-goals (this CP)

- No control logic, movement, persistence, override, fault policy or API endpoint.
- No physical calibration, geometry, travel limits, torque/load, end stops or position
  feedback. A virtual servo angle, if introduced for testing in later checkpoints, must
  be explicitly synthetic and never a physical calibration constant.
