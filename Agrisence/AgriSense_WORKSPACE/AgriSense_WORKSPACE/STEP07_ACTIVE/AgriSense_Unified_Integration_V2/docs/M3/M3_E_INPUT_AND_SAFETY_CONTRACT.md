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
| crop/stage/environment | never part of identity; their eligibility and applicability must be validated for automatic vent decisions (unsupported profile/stage/environment blocks the decision) |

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

## 4. Policy validation (version 1.0.0) — COMPLETE, effective, server-governed

- `version` must equal `"1.0.0"`.
- `control_enabled` must be literal `false`. `simulation`/`simulation_confirmed` must be
  literal `true`.
- `states_supported` must be exactly `["open", "closed"]`.
- `status_allowed` must be literal `true` when present (never numeric `1`).
- **Completeness is required.** All of the following are REQUIRED before any active
  decision can be produced (missing fields are never read as zero):
  - `acknowledgment_deadline_s`, `movement_deadline_s`, `result_deadline_s` — finite, positive.
  - `min_open_dwell_s`, `min_closed_dwell_s`, `min_transition_interval_s`,
    `anti_chatter_interval_s` — finite, non-negative.
  - `open_temperature_c`, `close_temperature_c` — absolute celsius (any finite value,
    negative allowed).
  - `hysteresis_band_c` — finite, non-negative.
- **Threshold ordering** must be coherent: `open_temperature_c` strictly greater than
  `close_temperature_c`; `hysteresis_band_c` must not exceed the gap between them.
- Numeric overflow/underflow (OverflowError, inf, nan, non-numeric) are rejected.
- Nested dict/list values are never accepted for scalar fields.
- Extra unlisted fields are ignored for output (the returned policy is keyed only by
  the documented allowlist).
- Every policy returned by `validate_policy` is marked `provisional: true`.
- `open_temperature_c`/`close_temperature_c` come from the crop/stage/daypart profile
  through the controller (never arbitrary global defaults); only timing/hysteresis are
  provisional server-governed defaults (see below).

**Explicit server defaults (provisional, synthetic — never production):**
- Deadlines (`acknowledgment_deadline_s=30.0`, `movement_deadline_s=120.0`,
  `result_deadline_s=300.0`).
- Dwell/interval (`min_open_dwell_s=300.0`, `min_closed_dwell_s=300.0`,
  `min_transition_interval_s=120.0`, `anti_chatter_interval_s=30.0`).
- Hysteresis width (`hysteresis_band_c=2.0`), capped at the profile open/close gap.
- `status_allowed=true`.

**Absolute temperatures (open/close thresholds) are deliberately NOT defaulted** —
they must come from the actual crop/stage/daypart profile (`build_effective_policy`).
An invalid operational policy must never produce a positive movement authorization.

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

## 8. Weather-safety simulation safety contract (CP-02B)

The vent controller distinguishes:

1. **Agronomic ventilation recommendation** (climate demand) — is the vent
   needed to reduce a temperature or humidity burden?
2. **Simulation safety eligibility** — is the simulation allowed to propose
   this movement (explicit hazard state, quality, timestamp, provenance, scope)?
3. **Physical safety verification** — ALWAYS `false`. No reading, fixture,
   declaration or estimate is treated as verified physical safety.

Contract input (`weather_safety`, explicit, never defaulted):
- `hazard_state`: `"clear" | "adverse" | "unknown"` (required).
- `provenance`: `"synthetic_fixture" | "user_declaration" | "provider_estimate" | "station_observation"` (required; never inferred).
- `quality`: `"ok" | "good"` (required).
- `timestamp`: ISO-8601 with offset (required, fresh ≤ 1800 s — records age; future is rejected).
- `scope`: `{"farm": ..., "plot": ...}` (required and must match the request; never
  inferred from the request itself — the request's farm/plot alone proves no sensor provenance).
- `wind_speed_m_s`, `rain_mm`: optional explicit diagnostics (finite, non-negative,
  overflow-guarded). The provisional contract deliberately does NOT invent wind/load
  limits — hazard-state is an explicit documented label, never a numeric threshold.

Eligibility is `blocked` (not eligible for movement) whenever the evidence is
missing, malformed, adverse, unknown, stale, future, or scope-mismatched.
Held positions (steady state) are exempt from movement eligibility — hold is a
non-movement steady state.

`verified_safe` remains `false` for every evidence source. `synthetic_fixture` is
clearly labeled synthetic and may establish simulation-only eligibility.

## 9. Measurement provenance and evidence requirements (CP-02B)

The simulation boundary re-validates relay readings without weakening the
inherited shared `check_reading` contract:

- Required indoor evidence (temperature, humidity) must carry an explicitly
  labeled provenance: `"synthetic_fixture"` (explicit synthetic fixture),
  `"user_declaration"` (declared), `"provider_estimate"` (estimated),
  `"station_observation"` (station). Unknown or missing provenance → not eligible.
- Provenance is never inferred from the request's farm/plot or from a fixture type.
- Outdoor evidence (required only for movement decisions) follows the same rules.
- Frozen Rule 3 validated temperature bounds (-10 … 60°C) are used for indoor
  readings; outdoor follows Rule 3's -20 … 60°C.

## 10. Effective policy and climate settings (CP-02B)

- Effective thresholds (open/close temperature) come from the actual server-side
  Rule 3 (`assess_greenhouse` details.targets) — never arbitrary global defaults.
- Frozen Rule 3 settings (`min_cooling_delta_c`, `min_humidity_ratio_delta_gkg`,
  `rh_vent_max_outside_warmer_c`, `max_vent_cooling_below_target_c`) are read from
  the same frozen profile with the same documented fallbacks.
- Hysteresis (`hysteresis_band_c`) is capped at the open/close gap.
- Dwell/timing (min_open_dwell_s, min_closed_dwell_s, min_transition_interval_s,
  anti_chatter_interval_s) and humidity release band (5.0 percentage points,
  provisional) are server-governed explicit provisional simulation settings.
- `simulation_confirmed` is a read-only acknowledgment of the simulation lane —
  it is NOT proof of caller double opt-in for a future mutation.

## 11. Internal service inputs (CP-02B)

`rule3_result`, `profile_data`, `profile_file`, `policy` and `reported_state` are
INTERNAL service inputs only. They are not public caller-authoritative approval or
configuration mechanisms. Their content is validated conservatively — a pre-computed
or profile-supplied payload must be structurally consistent (Rule 3 targets must match
the local profile derivation) or the evaluation blocks.

## 12. Timing-history contract (CP-02B)

A known reported state requires either:
- an authoritative `last_transition_at` timestamp (validated, non-future), or
- an explicit `initialization_confirmed: true` initialization-evidence marker.

Unknown timing history must not silently satisfy dwell and anti-chatter restrictions.
CP-03 will own persistence; the internal projection shapes are documented here as
the contract the controller consumes.

## 13. Decision-status semantics (CP-02B)

- `hold` — steady state, no movement authorized (steady-state hold is never blocked
  by weather eligibility; weather is a diagnostic).
- `recommend_open` / `recommend_close` — positive proposed movement (requires valid
  weather eligibility, valid timing history, and no active command).
- `blocked` — no movement is authorized. Advisory recommendations (climate demand)
  are preserved as a separate field, never as a proposed movement.

The humidity demand gate distinguishes:
- **Demand** (indoor RH factor high — the actual ventilation driver),
- **Opportunity** (humidity-ratio reduction opportunity + temp interlocks),
- **Continuation/release** (hysteresis transitions),
- **Eligibility** (weather gate + dwell/history + active command).

No demand is inferred from raw RH percent alone when it is below the applicable
crop/stage/daypart target band.
