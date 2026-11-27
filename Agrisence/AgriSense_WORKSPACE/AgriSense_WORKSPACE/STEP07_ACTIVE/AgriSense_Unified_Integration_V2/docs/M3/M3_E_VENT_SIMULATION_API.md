# M3-E CP-03B — Public Vent Simulation HTTP API (Software-Only)

**Scope:** CP-03B, public read/command surface over the persistent, simulated
vent lifecycle established in CP-03A. Software-only. No physical window,
actuator, GPIO/PWM/ESP32/MQTT/serial/Modbus control is performed under any
circumstance. `physical_vent_command` is never `True`; every route response
carries `physical_vent_command: false` and `actuation_enabled: false`.

**Identity:** stable `vent_resource_key(farm, plot)` (never crop/stage/
environment/device labels). Crop/stage/environment context is persisted for
evidence and eligibility only, never for identity.

**Storage:** SQLite/WAL in the existing `GreenhouseStore` lane
(`vent_simulation_states`, `vent_simulation_operations`,
`vent_simulation_events`). A new service instance over the same store reads
the same persisted state — restart persistence is genuine, not in-memory.

---

## 1. Safety contract (applies to every route)

1. **Double opt-in**: every *mutation* requires both `simulation: true` and
   `simulation_confirmed: true` as literal JSON booleans. Strings, ints, `1`,
   `"true"`, or any other truthy value are rejected at the boundary
   (`422`). The service re-verifies the opt-in independently; it is not
   trusted from the request alone.
2. **Scope required and matched**: every route requires a non-empty
   `farm` and `plot`. The weather-safety evidence block, when present, must
   carry a scope that matches the request scope; mismatches are rejected.
3. **Server-authoritative decisions**: the server recomputes the Rule 3
   decision itself at operation creation and movement start. Callers may
   never supply or widen: the decision, the desired state authority, a policy,
   a profile file, an approval flag, a system time, or an authoritative
   position. `desired_state` in a create request must match the
   server-derived recommendation when supplied.
4. **Server clock only**: timestamps are server-owned. The public contract
   exposes no way to set the clock. Boundary tests inject the clock at the
   module boundary — production always uses the real server clock.
5. **Read-only paths never mutate**: `GET` routes and `/evaluate` create
   nothing and never persist a reconciliation event. The projected state
   distinguishes persisted status from the lazily-computed status (expiry is
   reported honestly but nothing is written by a read).
6. **No physical-actuation language anywhere**: no `actuation_enabled`, no
   `hardware_connected`, no `esp32_connected`, no `actuator_execution_performed`,
   no `pump_command_sent` field exists in the vent-simulation contract — every
   response carries the three-property world marker
   (`simulated: true`, `physical_vent_command: false`,
   `actuation_enabled: false`).

## 2. Endpoint set

Base path: `/api/v1/vent-simulation`. All endpoints accept and emit JSON.
Since CP03C-B every route also understands an optional **window** target
(`a`, `b` or `legacy`) — see §10; requests without a window keep the exact
legacy scope behaviour; CP04B-3C adds safety fields to read responses.

| Method | Path | Purpose |
|---|---|---|
| POST | `/initialize` | Explicitly initialize the simulated state for a farm/plot |
| POST | `/evaluate` | Read-only Rule 3 evaluation (creates no operation) |
| POST | `/operations` | Create a movement-authority operation |
| POST | `/operations/{operation_id}/transitions` | One lifecycle transition |
| GET | `/operations/{operation_id}` | Read one operation (read-only) |
| POST | `/operations/{operation_id}/safety` | Read-only in-flight safety observation |
| GET | `/state` | Project persisted state (read-only) |

### 2.1 `POST /initialize`

Request:

```json
{
  "event_id": "init-1",
  "farm": "al_zahra",
  "plot": "A-7",
  "state": "closed",
  "quality": "ok",
  "initialization_evidence": {"provenance": "synthetic_fixture", "synthetic": true},
  "simulation": true,
  "simulation_confirmed": true
}
```

- `state` ∈ `open | closed`; `quality` ∈ `ok | uncertain`.
- `initialization_evidence` must be a non-empty object with a provenance hint.
- Idempotent replay: the same `event_id` initializes nothing twice; the
  response returns `status: "already_exists"`. Re-initialization with a new
  event ID is rejected.
- Response: `{status, scope, state, simulated, physical_vent_command, actuation_enabled}`
  where `state.reported_state` is the initialized position.
- Errors: `422` (invalid/missing evidence, malformed scope, missing opt-in),
  `409` (event-id reuse with different intent).

### 2.2 `POST /evaluate`

Request: `{farm, plot, crop, stage, environment, air_t, air_rh, outside_t?, outside_rh?, weather_safety}` —
all times timezone-aware ISO-8601. Strictly forbidden: `desired_state`,
`simulation`, `simulation_confirmed`, any decision/approval/time/state field.

- Server re-evaluates Rule 3 with the authoritative projection
  (`controller_input_projection`), computes the local-daypart instant from
  the trusted farm timezone (see §5), and returns the decision
  verbatim: `decision {status, desired_state, active_ventilation_reasons, ...}`.
- Never creates an operation; never mutates persisted state.
- Response adds `fault_assessment` and server `assessed_at` alongside `decision`.
  The decision contains the shared `hazard_assessment`, protective preference,
  confirmed position and simulation movement proposal. State and faults use
  one authoritative snapshot and the same server instant.
- Errors: `422` (bad/blank scope, environment, measurement, untrusted
  weather safety, stale weather), `409`+`422` (decision evidence unusable).

### 2.3 `POST /operations`

Request: like `/evaluate` plus `event_id`, `desired_state` (optional), and
`simulation` + `simulation_confirmed` (required literals). When
`desired_state` is supplied it must match the server-derived recommendation.

- The service re-derives the decision from the same controller path,
  validates eligibility, and persists an immutable authorization snapshot
  bound to the resource, climate evidence, weather safety context, effective
  policy, creation time, and expiry constraints.
- `status: "created"` on the first call; `status: "already_exists"` on an
  exact event-id replay (idempotent). Duplicate create under the same
  `event_id` with changed intent → `409`.
- Response: `{status, scope, operation, simulated, physical_vent_command, actuation_enabled}`.
- Errors: `422` (invalid scope/evidence/policy-boundary/environment/weather,
  missing opt-in), `409` (active-op conflict, terminal-op collision,
  event-id reuse with changed intent, unauthorized movement recommendation).
- No caller-supplied decision/approval state/policy/clock/profile is accepted.

### 2.4 `POST /operations/{operation_id}/transitions`

Request: `{event_id, event_type, expected_version, farm, plot, simulation, simulation_confirmed, ...}`
where `event_type` ∈ `acknowledge | movement_start | result_pending |
confirm | fail | cancel` and the remaining fields are event-specific
(§3). The scalar version check is strict (positive integer; no bools, no
numeric strings). Event-specific field allowlists reject unexpected fields at
the boundary (`422`).

- **acknowledge**: `awaiting_ack` → `acknowledged`. No extra evidence fields.
- **movement_start**: `acknowledged` → `moving`. Requires fresh `air_t`,
  `air_rh`, `weather_safety` (+ optional `outside_t`/`outside_rh`); the
  operation is revalidated against the same controller path with the
  authoritative projection — a rejected revalidation fails closed (`409`/`422`)
  and no movement is authorized.
- **result_pending**: `moving` → `result_pending` (no evidence fields).
- **confirm**: `result_pending` → `confirmed`. Requires `reported_state`,
  `reported_quality: "ok"`, `evidence_timestamp`, and `provenance`; the
  evidence timestamp must not predate the recorded movement start or the
  recorded result-pending event. Mismatch or unacceptable quality → `failed`
  (never a false success) and the position stays honestly unreported.
- **fail**: any non-terminal status → `failed`. Requires `reason` (and
  optional `evidence`); no measurement fields.
- **cancel**: `awaiting_ack`/`acknowledged` → `cancelled` (pre-movement only).
  No measurement fields.
- Idempotency: canonical event-intent fingerprint per `event_id`; an exact
  replay returns `status: "duplicate"` with the recorded operation; changed
  intent under the same `event_id` → `409`.
- Response: `{status, scope, operation, simulated, physical_vent_command, actuation_enabled}`.
- Errors: `422` (bad event body, malformed evidence/state, unknown event
  type), `409` (stale version, terminal state, changed intent under event ID,
  active/terminal conflict), `404` (unknown **or foreign-scope** operation —
  one identical controlled detail, CP03C-A), `500` (storage failure).

### 2.5 `GET /operations/{operation_id}`

- Query parameters `farm` and `plot` are required.
- Returns the persisted operation record with `persisted_status`,
  `position_trusted`, and `position_unknown_pending_reconciliation` fields
  (see §4). A caller never reads another scope's operation — cross-scope
  lookups return `404`.
- Read-only: never persists a reconciliation event.
- Errors: `404` (unknown or foreign operation), `422` (missing scope).

### 2.6 `GET /state`

- Query parameters `farm` and `plot` are required.
- Returns the projected state: current reported position, initialization
  evidence, last confirmed position, active operation identity, pending
  expiry honesty (persisted vs computed), `position_trusted`, and
  `position_unknown_pending_reconciliation`.
- Response also includes `fault_assessment` and server `assessed_at`. Omitted
  window returns separate A/B fault assessments and partial group outcomes when
  windowed state exists. A trusted position is suppressed whenever its fault
  assessment cannot confirm it.
- Read-only. Errors: `422` (missing scope), `500` (storage failure).

### 2.7 `POST /operations/{operation_id}/safety`

Request: `{farm, plot, window?, air_t, air_rh, outside_t?, outside_rh?,
weather_safety}` using the same evidence objects as `/evaluate`; operation
crop, stage and environment are taken from the stored operation. A/B operations
require their explicit window. Unexpected fields or query parameters, numeric timestamps, wrong units, invalid
windows and mismatched weather scope are rejected with `422`. Evaluation also
rejects unexpected query parameters; state accepts only one each of `farm`,
`plot` and `window`.
Unknown and foreign-scope/window IDs return indistinguishable `404` responses;
an operation not in `moving` or `result_pending` returns `422`.

Response: `observation` with `assessed_at`, persisted status, shared hazard and
fault assessments, protective preference, confirmed position and no authorized
movement; the envelope also carries `assessed_at` and simulation-only flags.
Stale or adverse evidence is assessed conservatively, not treated as safety
approval. This read-only, on-demand observation does not monitor continuously,
change the lifecycle, stop motion, establish physical health or actuate hardware.
Missing confirmation and unavailable communications do not establish a physical
fault or stop. `automatic_retry_allowed: false` means no fault retry is
authorized by the assessment; it is not a permanent ban on a later ordinary
simulation decision after the existing lifecycle gates are satisfied.

## 3. Evidence semantics

- Measurement objects preserve `value`, `unit` (`°C` / `%RH`), timezone-aware
  ISO-8601 `timestamp`, `quality` (`ok` / `good`), and `source` (provenance)
  verbatim from the caller. No inference is made from any field; missing
  fields fail closed.
- Weather-safety evidence requires `provenance`, `hazard_state: "clear"`,
  `quality: "ok"` (or `"good"`), a timezone-aware `timestamp` within the
  freshness window, a scope that matches the request, `wind_speed_m_s`, and
  `rain_mm`. Stale, absent, or adverse weather fails closed.
- Timestamps must be timezone-aware; naive timestamps are rejected.

## 4. Confirmed vs desired vs reported positions

- Only `confirm` changes the confirmed position — and only when the explicit
  result matches the authorization snapshot's intended desired state.
- Expiry/mismatch never manufactures a confirmed position; the projection
  reports `position_trusted=false`, `position_unknown_pending_reconciliation=true`,
  and `awaiting_reconciliation=true` honestly rather than pretending the
  position is known.
- The operation's `persisted_status` is the stored value (e.g. `moving`)
  while the lazily-recomputed `status` may honestely show `expired` —
  both are reported side by side so nothing is silently rewritten by a read.

## 5. Time and daypart

- The server computes the local daypart instant from the trusted farm
  timezone: explicit farm config (`AGRISENCE_FARM_LOCATIONS` /
  `config/farm_locations.json`), else the trusted store timezone, else UTC.
  Unknown farms fall back to UTC, never to caller-supplied timezone data.
- The day/night open threshold is read from the effective profile for the
  crop/stage/environment (e.g. day-profile °C targets), not from arbitrary
  server constants.

## 6. Error model

| HTTP | Meaning | Example causes |
|---|---|---|
| `422` | Contract/evidence validation failure | missing scope, malformed ISO-8601, non-literal opt-in, missing evidence fields, stale weather, mismatched scope, invalid event fields, invalid `window` value, windowless mutation on a windowed-only database, windowless create where no legacy lane exists |
| `404` | Unknown or foreign operation | operation ID not found, belongs to a different farm/plot, or explicitly targeted at a different window than the operation |
| `409` | Conflict | stale/wrong-version transition, terminal state, duplicate `event_id` with changed intent (including the same event id replayed against another window), active-op conflict, event-id reuse, active legacy operation pending explicit reconciliation |
| `500` | Uncontrolled storage/read failure | database write failure mid-transaction (the operation and its event are rolled back; no half-written state) |

All responses carry `scope`, `simulated`, `physical_vent_command` and
`actuation_enabled`. No physical command or actuation is performed by any
route.

## CP04B-3B: lifecycle safety (simulation service)

Creation and movement start combine the existing controller/hazard decision
with the fault assessment over the same authoritative lane transaction.
Untrusted positions, unresolved reconciliation and inconsistent lifecycle
timestamps cannot authorize movement. A past pre-movement failure and the
absence of a physical communication contract do not themselves prevent a
later simulated movement.

For an already moving or result-pending operation, the internal
`assess_operation_safety` service method can assess newly supplied evidence in
a read-only snapshot. It exposes protective preference separately from
confirmed position and authorizes no further movement. It does **not** run
continuously, issue a stop, persist a hazard event, or prove that movement has
stopped. Existing result confirmation, failure and timeout reconciliation
remain the only lifecycle paths. CP04B-3C exposes this on-demand observation
through the read-only HTTP endpoint described in §2.7; it adds no monitoring or
physical actuation.

## 7. Non-goals (CP-03B)

- No physical hardware control, no actuator, no calibration claims.
- No manual override API; no workflow integration; no M3-F transport.
- No hazard-dependent fault policy (CP-04); no caller-defined clocks; no
  caller-widened policies.
- No mutation of the scientific model, no retraining, no new production
  thresholds.

## 8. Restart persistence and verification

- A new service instance over the same store reads the same persisted state —
  the full trace survives an in-process restart.
- Integration tests exercise the real HTTP path (TestClient + real FastAPI
  routes + temporary SQLite databases + a deterministic injected test-boundary
  clock). No real-time sleeps, no fabricated timestamps, no physical
  actuator.

## 9. CP03C-A amendments (boundary hardening)

CP03C-A hardens the boundary without changing any success-path contract.
All items below were reproduced against the CP03B baseline (`fb77eb6`) before
fixing and are covered by
`tests/test_m3_e_vent_boundary_hardening_cp03c_a.py`.

- **Raw numeric validation before coercion (§2.3/§2.4).** Numeric evidence
  (`value`, `wind_speed_m_s`, `rain_mm`) must be an actual finite JSON
  number; booleans, numeric strings, `NaN` and `±Infinity` are rejected at
  the boundary with a controlled `422` (previously a boolean measurement was
  coerced to `1.0`, non-finite weather numbers passed through, and a `NaN`
  measurement crashed the 422 response into a `500`). `expected_version`
  must be a positive JSON integer — no booleans, no numeric strings, no
  floats (§2.4 already specified this; the implementation now enforces it at
  the raw layer). Optional `wind_speed_m_s`/`rain_mm` may still be absent or
  `null` (legitimate contract preserved). Non-finite numbers anywhere inside
  `initialization_evidence`/`evidence` objects are rejected the same way.
- **`position_trusted` semantics (§4).** The current position is presented
  as trusted only when the persisted position is a known state with
  confirmed quality **and** no movement is unresolved: unknown/uncertain
  reported position, invalid quality, in-flight (`moving`/`result_pending`)
  movement, post-movement failure and any overdue operation are never
  trusted. Historical confirmed evidence (`last_confirmed_*`) is carried
  separately and is never rewritten.
- **Foreign-scope error mapping (§2.4/§6).** A transition on another
  resource's operation now returns the same controlled `404` detail as an
  unknown id — the previous `422 "… does not belong to this resource scope"`
  leaked operation existence. Unknown/foreign rejections happen BEFORE lazy
  reconciliation, so a rejected request mutates no storage. Owned
  operations keep CP-03A §12 behaviour: a due timeout is still persisted
  even when the subsequent mutation is rejected.
- **One server timestamp per evaluate (§5).** `POST /evaluate` captures one
  authoritative server instant and uses it for the state projection, the
  trusted-timezone local daypart and the controller reference clock (three
  separate clock reads before).
- **Read-only operation projection (§2.5/§4).** `GET /operations/{id}`
  now returns the documented view: the stored record with
  `persisted_status`, the lazily-computed `status` (honest `expired` when
  due), `due_timeout`, and the scope's `position_trusted` /
  `position_unknown_pending_reconciliation` — side by side, exactly like the
  state projection. Reads and `evaluate` never persist reconciliation,
  never fabricate state and never authorize movement.
- **Single read-only snapshot (§2.5, CP03C-A review round).**
  `GET /operations/{id}` derives the operation row and the owning scope's
  state projection inside ONE read transaction on ONE connection with the
  store lock held across both reads (shared `_project_state_conn`
  projection logic — no duplicated state calculation). A concurrent
  transition can therefore never be observed between the two reads: the
  view always reflects one consistent snapshot (deterministic concurrency
  regression test included).
- **Explicit position distinction in evaluation results (§5, CP03C-A
  review round).** Every `POST /evaluate` decision now carries four
  additive fields: `position_trusted` (bool), `trusted_current_position`
  (`"open"`/`"closed"`/`null`), `historical_reported_position`
  (`"open"`/`"closed"`/`null`) and `position_distinction` — one of
  `trusted_current_position`, `historical_only_unresolved_movement`,
  `historical_only_pending_expiry`, `historical_only_position_unconfirmed`,
  `position_unconfirmed` or `position_not_evaluated`. During unresolved
  movement or a pending evidenced expiry the historical reported position
  is explicitly labeled as historical only and is never presented as
  trusted current truth. Authorization, movement-start revalidation and
  all existing status/gate semantics are unchanged.

## 10. CP03C-B amendments (dual-window targeting and group projection)

CP03C-B adds physical window identity (`a`, `b`) beside the legacy
single-window lane without changing any frozen Rule-3 decision logic: demand
and weather safety stay shared per farm/plot, while position/safety state
are independent per window. Coverage:
`tests/test_m3_e_vent_dual_window_migration.py` (schema/migration),
`tests/test_m3_e_vent_dual_window.py` (service + HTTP API).

- **Explicit window field on the four POST bodies** (`/initialize`,
  `/evaluate`, `/operations`, `/operations/{id}/transitions`): optional
  string, strictly canonical (`a` | `b` | `legacy`, case-normalized),
  `null`/absent = legacy default. Invalid values are a controlled `422` —
  a wrong window must never be silently defaulted onto an actuator lane.
- **Response scope echo**: `scope.window` is present only when the request
  explicitly targeted a window; every legacy response stays byte-identical.
  `GET /state` and `GET /operations/{id}` accept the same optional
  `window` query parameter with identical validation (`422` when invalid).
- **Read semantics**: on a database with windowed state, a windowless
  `GET /state` returns the **group** projection — per-window `state`,
  `group_status` (`consistent` | `partial` | `conflict` | `uncertain` |
  `uninitialized`), `partial_success`/`partial_failure`/`uncertainty` and
  the aggregate `position_trusted` (true only when both windows are
  initialized, trusted and in the same position). `partial_failure` means
  ACTUAL failure only (an initialized window whose position is unknown
  after a failed movement); normal in-flight movement is uncertainty and
  never counted as failure. A windowless read never hides a failed or
  uninitialized window. Every state projection (legacy, windowed and
  group) additionally carries `legacy_reconciliation_pending` (bool) and
  `legacy_blocked_operations` (ids of pre-migration operations still
  awaiting explicit reconciliation) so blocked legacy history can never be
  mistaken for resolved dual-window state. On a migrated legacy database
  the windowless read keeps the exact pre-CP03C-B shape (no group keys,
  no `scope.window`).
- **Mutation authority**: windowless creates/transitions operate only on
  the legacy lane; on a windowed-only database they are rejected (`422`).
  On a windowed database an operation can only be read or transitioned
  with its own explicit window — a wrong/absent window shares the
  controlled `404` detail of an unknown id (no existence or window leak),
  and a duplicate `event_id` replayed against a different window is a
  `409` (replay identity includes the stored resource key).
- **Legacy migration**: pre-migration databases are upgraded additively
  (`user_version` 0 → 2): table/column additions and backfills only, every
  historical row byte-identical, no historical evidence ever assigned to a
  window without an explicit mapping, Window B never inherits fabricated
  confirmation. Non-terminal legacy operations stay blocked and frozen —
  advancing one returns `409 pending explicit reconciliation`; only honest
  terminal reconciliation (`fail`/`cancel`) is allowed, and the read model
  reports the computed due deadline beside the persisted status.
- **Shared demand, independent safety**: `POST /evaluate` with a window
  projects that window's state into the unchanged controller (no second
  Rule 3); without a window it evaluates the group, and an untrusted or
  divergent group never yields an eligible movement recommendation.
  Weather safety stays farm/plot-scoped (one physical weather exposure).
- **Fixtures**: frozen byte-identical legacy SQLite fixtures
  (`tests/fixtures/vent_legacy_v1_moving.sqlite3`,
  `vent_legacy_v1_awaiting.sqlite3` + manifest) are copied to temp paths
  by the tests and prove migration, restart, idempotency, historical
  preservation, blocked/ambiguous operations and rollback on injected
  failure; pump/irrigation rows are preserved untouched.

## 11. CP03C-B independent review corrections (B-R1–B-R3)

Corrections from the CP03C-B independent review, reproduced against the
completion checkpoint `f785ec5` before fixing and pinned by
`tests/test_m3_e_vent_cp03cb_review.py`.

- **B-R1 — operation projection and API consistency.** `GET
  /operations/{id}` on a windowed (A/B) operation now REQUIRES the
  operation's own explicit `window`: a missing window, a wrong window or
  an unknown id produce one indistinguishable controlled `404` (the
  detail only echoes the requested id — no existence or window leak).
  Previously a windowless read succeeded and projected the operation
  through the legacy resource key, silently reporting the wrong lane's
  position trust. The projection is now always keyed by the operation's
  own stored resource identity. Legacy operations keep their windowless
  and `legacy`-targeted read paths; single-snapshot reads (one
  transaction, one connection, lock held) are unchanged.
- **B-R2 — group state and safety.**
  - The controller input now carries the full `active_operations` list;
    simultaneous unresolved operations on BOTH windows can no longer
    collapse the singular `active_command` to `None` and lose the
    active-operation interlock (any unresolved operation blocks
    positive movement, same controlled reason).
  - An explicit `position_trusted: false` never yields
    `recommend_open`/`recommend_close` — group or lane, even when the
    reported state and quality look clean.
  - Contradictory internal position-trust projections are REJECTED at
    validation (trusted position coexisting with an unknown/uncertain
    position, in-flight or overdue movement, or missing confirmation
    history) instead of being consumed; non-overdue
    `awaiting_ack`/`acknowledged` pending acknowledgements legitimately
    coexist with a trusted position and stay allowed.
  - `partial_failure` now means actual failure only; normal movement,
    uninitialized state, divergent positions (`conflict`) and
    uncertainty remain distinguishable via `group_status` and the
    `partial_*`/`uncertainty` flags — untrusted is not failed.
  - Blocked legacy reconciliation is exposed on every projection
    (see §10) until honest terminal reconciliation clears the pending
    set; the ledger row itself remains as historical record.
  - Movement-start revalidation is preserved: only the operation being
    started is masked from the interlock inputs; every other unresolved
    operation still blocks.
- **B-R3 — migration concurrency.** Schema-version verification lives
  inside the migration transaction and is rechecked after the database
  write lock is held: a concurrent store initialization that already
  migrated makes this opener a complete no-op (no reseed of
  already-migrated or newly created operations, no re-stamp). The seed
  only ever records window-less legacy identities. Unsupported future
  schema versions (`user_version > 2`) are rejected with
  `PersistenceError` before any pragma, DDL or migration step — the
  newer database is never modified. Frozen fixtures, historical
  identities/fingerprints and pump/irrigation records stay byte-stable
  (concurrency and restart proven in the review test module).

## 12. CP04A persistent manual override endpoints

Simulation-only authority endpoints under the same conventions (strict
`extra="forbid"` bodies, the world envelope with
`physical_vent_command: false` / `actuation_enabled: false`, controlled
404/409/422 mapping, single `_now_utc()` clock). No endpoint ever issues
a physical command; `control_enabled` stays `false` on every override
projection.

### `POST /api/v1/vent-simulation/overrides` — activate

| Field | Rules |
| --- | --- |
| `event_id` | required, non-empty; idempotency key (`override_id = vent-ovr-<event_id>`) |
| `farm`, `plot` | required non-empty scope (normalized server-side) |
| `window` | REQUIRED and explicit: `a`, `b` or `group` — a windowless request is rejected (422) and never silently expanded to both windows |
| `requested_position` | `open` or `closed` |
| `operator`, `reason` | non-empty declared simulation context (NOT authenticated authorization), length-bounded |
| `duration_s` | finite JSON number, `> 0` and `<= 3600` (provisional bound); booleans, strings and non-finite values are rejected before coercion (422) |
| `simulation`, `simulation_confirmed` | literal JSON `true` double opt-in; numeric and string flags are rejected before coercion (422) |

Behavior: at most one EFFECTIVE (non-expired, active) override per
overlapping scope — `group` overlaps every window, `a`/`b` are disjoint;
overlaps → **409**. Pre-movement automatic operations (awaiting/ack) in
the overlapped scope are invalidated atomically inside the activation
transaction (cancel + reason + version + event); in-flight
(moving/result_pending) operations **defer activation** (409) and are
never pretended stopped. Exact event replays return
`status: "duplicate"`; a changed payload under the same `event_id` → 409.

### `POST /api/v1/vent-simulation/overrides/{override_id}/release`

Body: required `event_id`, `farm`, `plot`, `window`, `expected_version`,
`simulation`, `simulation_confirmed`; optional `operator`. The normalized
farm, plot, and exact override scope (`a`, `b`, or `group`) must match the
stored override inside the release transaction. Unknown IDs and IDs outside
that scope return the same controlled 404 detail. `expected_version` must
be a positive JSON integer: booleans, floats (including `1.0`), strings,
null and missing values are rejected before coercion (422); a valid but stale
version returns 409. Both simulation flags must be literal JSON `true`;
numeric and string flags are rejected (422).

Only an effectively ACTIVE override may be released: already released →
409, expired → 409. Version bumps to `+1` with a `release` audit event;
exact delayed replays are idempotent (`status: "duplicate"`) and preserve
original timestamps. For a historical release recorded without a version,
retry using its original event ID and payload plus the required scope and the
version consumed by that release (release event version minus one); historical
records are not rewritten.

### `GET /api/v1/vent-simulation/overrides/{override_id}?farm=&plot=` — read-only status

Never mutates storage. Effective `status` (`active`/`released`/`expired`)
is derived from the durable `expires_at` against the server clock, so
restart recovery needs no sweeper and audit rows are never rewritten.
Unknown and foreign-scope ids share one controlled 404 detail (no
existence leak).

### `GET /api/v1/vent-simulation/overrides?farm=&plot=&scope=` — read-only listing

Scope-normalized filter (`scope` ∈ `a|b|group`); returns every override
row for the scope (history preserved).

### Authority semantics (service-enforced, HTTP-visible)

- Automatic creation in a covered scope while an override is effective →
  **409** ("under manual override … advisory remains available"); the
  read-only `evaluate` advisory keeps recommending normally.
- Manual creation passes `manual_override_id` on
  `POST …/operations`: the operation binds `override_id` +
  `override_version` in its authorization snapshot. Movement start
  revalidates the binding — released/expired/version-changed authority →
  409, no new movement. Started operations complete honestly after
  release/expiry; fresh automatic evaluation resumes after termination.
  Unknown and foreign-scope override IDs return the same controlled 404,
  without disclosing another scope's override data.
- Manual creation requires the additive hard-safety verdict
  (`safety_blocked is false`: position trust, weather eligibility,
  dwell/anti-chatter, same-scope legacy reconciliation). Climate demand
  is superseded by the override; hard safety never is.
- Legacy lane: outside override coverage (documented scope rule).

## Climate cycle advisory (CP05-1)

`POST /api/v1/cycle` retains its existing Rule 3 result and ventilation
recommendation envelope (`device`, `mode`, `command`, `source_decision`,
`executed`, `reason`). The `controllers.ventilation` envelope also contains
`decision`, the read-only `state` and `fault_assessment` from one simulation
safety snapshot, `assessed_at`, and `safety_snapshot_available`. For a group
snapshot, `windows.a` and `windows.b` each carry their own state, fault
assessment and authoritative decision derived from that same snapshot. The
group result is not a substitute for a per-window movement decision.

Optional `ventilation_safety` supplies `window` (`a`, `b`, or `legacy`),
`air_t`, `air_rh`, `outside_t`, `outside_rh`, and `weather_safety`. Each
measurement uses the ventilation API's explicit value, unit, timezone-aware
timestamp, quality and source fields. Weather uses its explicit provenance,
quality, timestamp, farm/plot scope, wind, rain and hazard state. All are
validated by the existing ventilation contracts; missing, stale, unsafe or
untrusted evidence cannot authorize unsupported movement. A fully specified
farm and plot are required to consult a simulation snapshot; otherwise the
position is unavailable. Snapshot failure is reported and does not establish a
position.

The existing model buffer does not retain measurement quality or provenance.
For safe reuse of the already computed frozen Rule 3 result, an explicit
safety measurement must match the corresponding latest buffered scalar and its
exact timestamp. Mismatched inputs are withheld and named in
`unaligned_safety_readings`; they are not silently substituted into Rule 3.
The optional cycle `local_datetime` remains supported for the historical Rule
3 and irrigation response, but it cannot set the ventilation safety clock. If
it does not represent the trusted server instant, safety readings are withheld
and `trusted_cycle_time` is false. Model forecasts remain advisory, never
measured safety evidence. `decision.authorized_movement` is a simulation
recommendation, not a command or permission to actuate: the cycle creates no
operation, leaves `command` null and `executed` false, and never controls
hardware. A separate explicitly opted-in simulation operation is required for
the simulated lifecycle.
If the ventilation assessment itself fails, `decision` is null, the envelope
reports the assessment as unavailable, and the independently computed cycle
and irrigation results remain available; no movement is authorized.

## Unified workflow advisory (CP05-2)

Both `POST /api/v1/workflow/evaluate` and the multipart
`POST /api/v1/workflow/monitor` expose a top-level `ventilation` block. For a
completed greenhouse monitoring cycle it is the existing
`environment_monitoring.controllers.ventilation` result, unchanged: a single
cycle prediction and Rule 3 assessment supply the same read-only group and
per-window decisions, state, faults, and override context. Pass explicit cycle
safety evidence as `climate_context.ventilation_safety` using the CP05-1
contract above. The workflow's selected crop, stage, and environment cannot be
overridden in `climate_context`. All component farm/plot declarations must
agree with the workflow's effective scope; the existing component-scope
fallback remains available when no request-level scope is supplied.

Pre-planting and open-field journeys report ventilation `not_applicable`.
Greenhouse monitoring without a requested cycle reports `not_requested`; a
requested cycle without six ready readings reports `awaiting_climate_history`.
In these cases no ventilation decision, state, fault assessment, or window
claim is fabricated. A completed cycle with missing safety evidence exposes
its controller's blocked decision rather than inferring evidence from weather
advisories or model inputs. Independent irrigation and disease processing
remain separate, and neither workflow endpoint creates a ventilation operation
or issues physical commands.
