# M3-E CP-03A — Software-Only Simulated Vent Lifecycle

**Scope:** CP-03A (persistent vent state + lifecycle service) and CP-03B (public
software-only vent-simulation HTTP API — see `docs/M3/M3_E_VENT_SIMULATION_API.md`). Software-only. No
physical window, actuator, GPIO/PWM/ESP32/MQTT/serial/Modbus control is performed
under any circumstance. `control_enabled`, `automatic_control_enabled`,
`physical_window_command`, `hardware_connected`, `esp32_connected`,
`actuator_execution_performed` and `pump_command_sent` are never set to `True`.

**Identity:** stable `vent_resource_key(farm, plot)` (never crop/stage/
environment/device labels). Crop/stage/environment context is persisted for
evidence and eligibility only, never for identity.

---

## 1. Lifecycle vocabulary

One canonical vocabulary, shared everywhere:

| status | meaning |
|---|---|
| `awaiting_ack` | created; acknowledged nothing yet; deadline 30 s |
| `acknowledged` | ack recorded; movement-start deadline 30 s |
| `moving` | movement started; movement deadline 120 s |
| `result_pending` | movement finished; result pending; deadline 300 s |
| `confirmed` | terminal; compatible explicit simulated result recorded |
| `expired` | terminal; a deadline was exceeded (event-driven, lazy) |
| `failed` | terminal; explicit failure or position/quality mismatch |
| `cancelled` | terminal; pre-movement cancellation |

Valid transitions only (forward-only):

```
awaiting_ack → acknowledged → moving → result_pending → confirmed
awaiting_ack → failed / cancelled
acknowledged → failed / cancelled
moving       → failed
result_pending → failed
awaiting_ack / acknowledged / moving / result_pending
              → expired (lazy, deadline-driven)
```

No transition is permitted out of a terminal state; terminal states are
terminal. CP-03A exposed no public route; CP-03B adds the public software-only HTTP
API documented in `docs/M3/M3_E_VENT_SIMULATION_API.md`. All routes are
simulation-only and never actuate physical vent hardware.

## 2. State record (authoritative)

Persisted per `vent_resource_key`:

- `resource_key`, `farm`, `plot`
- `reported_state` (`unknown` until initialization or a confirmed transition)
- `reported_quality` (`ok` / `uncertain` / `unknown`)
- `initialization_timestamp` — server-owned
- `last_confirmed_transition_at` — last result confirmation (only event that
  changes the confirmed position)
- `desired_state` — the server-derived intended state when established
- `active_command_identity` — `{command_id, event_id, version, status}` while
  an operation is active
- `active_ventilation_reasons` — previous-demand context (e.g.
  `["temperature_cooling"]`) for release-boundary logic
- `state_version`, `policy_identity`, `updated_at`, audit fields

**Initialization is not previous confirmed movement.** It provides a
conservative timing basis: until a confirmed transition occurs, it is the only
"last transition" the controller uses for dwell/anti-chatter, and it never
bypasses timing history. Initialization is explicit and audited
(`initialization_evidence`), and must never be re-run — reset is rejected.

## 3. Deadlines and event-driven timeouts

| deadline | starts at | source |
|---|---|---|
| acknowledgment 30 s | `created_at` (operation creation) | policy/service default |
| movement-start 30 s (bounded) | `ack_at` | service default |
| movement 120 s | `movement_started_at` | effective policy |
| result 300 s | `result_pending_at` | effective policy |

Event-driven/lazy reconciliation: on the next mutation attempt for the
affected resource the operation is checked and, if its deadline is exceeded,
it transitions to `expired` with a persisted timeout event
(`timeout:{operation_id}:{version}`, idempotent). A due timeout is persisted
**even when the subsequent requested mutation is rejected** — the timeout is
committed before the mutation is validated. There are no continuous-watchdog
claims.

## 4. Creation (server-authoritative)

`create_operation`:

1. Strict literal double opt-in (`simulation=True and simulation_confirmed=True`).
2. Deterministic clocks injected (`now`); server-owned timestamps
   (`_utc_iso`/`_now`).
3. Atomic transaction (`BEGIN IMMEDIATE`): idempotent replay check, active-op
   conflict check, authoritative state read, controller recomputation — the
   server-derived decision is authoritative; caller claims are never trusted.
4. Requires an eligible movement recommendation (`recommend_open`/
   `recommend_close`) whose movement target differs from the currently
   confirmed position.
5. If the caller supplies `desired_state`, it must match the server-derived
   recommendation. No caller-supplied Rule 3 result, caller-supplied
   authoritative state, caller-selected profile files, caller safety flags,
   caller-widened policy or caller-defined system time may grant eligibility.

An **immutable authorization snapshot** is persisted with the operation,
bound to: resource, crop/stage/environment context, intended desired state,
previous reported state/version, relevant climate evidence, effective
server-controlled policy, weather safety context, decision identity, creation
time, and expiry constraints. Callers cannot supply or widen any of this.

## 5. Command lifecycle transitions

Every transition requires strict double opt-in, the correct resource scope
match, the expected operation version (stale version → reject), a valid
transition rule, and canonical semantic intent (exact replay → idempotent
replay, altered intent under the same event ID → reject). Each mutation
event records `event_id`, `operation_id`, `expected_version`, `timestamp_utc`,
`outcome`, and evidence.

- **acknowledge**: `awaiting_ack` → `acknowledged` (within ack deadline).
- **movement_start**: `acknowledged` → `moving` (bounded start window). Before
  advancing, the operation is **revalidated**: the current evidence and weather
  safety context are re-evaluated through the same controller with the
  authoritative persisted projection (masked only for the current operation) —
  current eligibility must hold. A rejected revalidation (or an explicit
  error) fails closed: no movement is authorized. Expires the current
  operation. Others are never invalidated by a start.
- **result_pending**: `moving` → `result_pending`.
- **confirm**: `result_pending` → `confirmed`. **Only a compatible, valid
  explicit simulated result confirms the requested state.** `reported_state`
  must equal the authorization snapshot's intended desired state and
  `reported_quality` must be explicitly acceptable (`"ok"`). A mismatch or
  non-acceptable quality produces `failed` with the mismatch evidence
  preserved — never a false success. A mismatch preserves position only via
  the full-position-unknown semantics (see §6).
- **fail**: any non-terminal status → `failed`. Pre-movement failure preserves
  the previously confirmed position. Post-movement failure (the movement
  already started) marks the position `unknown` with `uncertain` quality.
- **cancel**: `awaiting_ack` / `acknowledged` → `cancelled` (pre-movement only).
  Preserves the previously confirmed position. Post-movement cancellation is
  rejected in favor of confirm/fail.

## 6. Confirmed vs desired vs reported positions

- Creation, acknowledge, movement-start, and result-pending never change the
  confirmed position.
- Only the confirmation event changes the confirmed position — and only when
  the explicit simulated result matches the requested state.
- After a post-movement failure or an expiry of a moving/result-pending
  operation, the position is marked `unknown` (`uncertain`) — a confirmed
  position is never fabricated.
- A result with mismatch (e.g. closed → authorized open → reported `closed`)
  produces a `failed` operation; the position is marked `unknown`; the
  mismatch evidence is preserved. Expiry in the moving/result-pending state
  does the same.
- No physical window-position claims are made.

## 7. Expiry and time

- All times are server-owned (injected clock for tests; real clock for
  production — never caller-defined).
- Expiry is event-driven and lazy: transitions never perform a continuous
  watchdog. A due timeout is persisted (timeout event + ops marked expired)
  even when the subsequent requested mutation is rejected.
- The immutable authorization snapshots carry the creation-time and the
  operation-specific deadlines; later transitions never extend the authorized
  window. An expired operation may not be confirmed.
- Anti-chatter is enforced by the controller's dwell/interval rules against
  the persisted timing history (initialization or confirmed transition) —
  initialization is not a previous movement and does not bypass timing
  checks.

## 8. Idempotency and transactions

- Canonical event intent (semantic fingerprint) per event ID; exact replay is
  an idempotent no-op returning the recorded operation.
- Changed measurement facts under the same event ID (timestamp, quality,
  provenance, values) are new semantic intent → reject, never silently
  accepted. ``freshness_seconds`` is the only excluded server-computed field.
- `BEGIN IMMEDIATE` + WAL + unique `event_id` + expected-version checks. No
  in-process locks alone; cross-instance protection via SQLite transactions.
- `operation_id`s live under a deterministic `vent-op-{event_id}` identity;
  collisions across resources are rejected.
- Restart persistence: state + operations + events are all in SQLite; a new
  store instance reads the same persisted state (no in-memory state).

## 9. Safety gating

- The controller (Rule 3) decides eligibility and is re-evaluated at every
  creation and movement-start — never caller-supplied decisions.
- The weather-safety gate requires explicit evidence (`hazard_state:
  clear`), distinct movement-eligibility, and freshness windows.
- CP-03A does NOT implement a complete hazard-dependent fault policy — that
  is CP-04. CP-03A adds command-level safety revalidation for the current
  operation only.
- Freeze Rule 3: this checkpoint wires the rule-3 decision to a persistence
  layer, does not retrain, and does not change the Rule 3 artifact.

## 10. Public API (CP-03B)

CP-03B exposes the following public software-only vent-simulation HTTP routes
(`docs/M3/M3_E_VENT_SIMULATION_API.md`): initialize, evaluate (read-only),
operation creation, transition, and the two read-only projections. Every
*mutation* re-verifies the strict literal double opt-in (`simulation=true` and
`simulation_confirmed=true`) and the farm/plot resource scope; evaluation is
read-only and creates no operation; state reads never mutate anything. Every
response carries `physical_vent_command: false` and `actuation_enabled: false`
— no physical window/actuator command is ever sent, and there is no manual
override API, no workflow integration, no double opt-out, and no
caller-supplied policy, profile file, clock, or state.

## 11. Non-goals / explicit exclusions

- No physical window control, no GPIO/PWM/ESP32/MQTT/serial/Modbus, no real
  servo angles, no calibration claims, no `_build_action` connections.
- No new crops, no new production thresholds, no retraining, no hazard
  policy, no workflow integration, no M3-F transport.
- No new public thresholds, no time-based public clocks, no initialization
  bypass, no caller-authoritative state, no real hardware control. CP-03B
  adds the public HTTP surface; it never adds physical-actuator capability.
