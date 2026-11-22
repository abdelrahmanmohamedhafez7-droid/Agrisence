# M3-A — Data & State Continuity Audit

**Baseline:** `a7393fb` (M2 evidence commit; code `5124748`; see acceptance report section 11 for run-by-run test logs)
**Date:** 2026-11-22 (UTC)

## 1. What persists today

### 1.1 Persistent (SQLite, `GreenhouseStore`)

| Record | Table | Scope | Retention |
|---|---|---|---|
| Light samples (ppfd, lux) | `light_samples` | (kind, timestamp_utc, farm, plot) | Last 30 days (delete-on-write) |
| Irrigation states | `irrigation_states` | (crop, medium, method, farm, plot) | Rollover-aware; requested-day semantics; never rewritten by reads |
| Confirmed-dose events | `irrigation_events` | immutable; event_id global PK + state_key | Immutable; idempotent on event_id |

**What this means:**
- Farm/plot scope is honored across all three stores.
- Irrigation state is authoritative; client-supplied state is ignored for
  daily/cycle usage (`client_state_claim.ignored_conflicts` is reported but
  never lowers limits).
- Confirmed-dose event is idempotent on `event_id` within a scope; duplicate
  event_id with identical payload returns `duplicate=true`; different payload
  → `PersistenceError` (conflict).
- Out-of-order events are recorded but do NOT roll back authoritative state.
- Trusted timezone (default UTC) derives calendar days; incoming timestamps'
  own offsets are never used to redefine the farm's day.

### 1.2 In-memory (process-scoped, NOT restart-durable)

| Record | Location | Notes |
|---|---|---|
| Reading buffer (six-reading sequence) | `api/app.py` `_buffer_for(farm, plot)` | In-memory per-scope buffer; no persistence; cleared on restart |
| Weather provenance | workflow response only | Recomputed per request; not persisted |
| Disease monitoring context | request-scoped | Not persisted |

### 1.3 Not persisted today (per-request state)

| State | Status | Required for what |
|---|---|---|
| Planting metadata (crop, stage, intent, planting_date) | Not persisted | Selection-start journey (`plant_selected_crop`) |
| Selected-crop identity | Not persisted | Monitoring scenarios (`monitor_existing_crop`) |
| Climate/irrigation decision history | Not persisted | Continuous embedded layer (desired-vs-reported) |
| Vent decision history | Not persisted | Continuous embedded layer |
| NPK / soil-type measurements | Not persisted | Current crop-suite — Rule 2 uses per-request soil payload. **Corrected M3-C (owner-approved 2026-11-22):** NPK/soil-type are optional; durability of these values is required only when the owner approves persistence — absent optional fields must preserve baseline behavior. |
| Disease decision history | Not persisted | Rule 5 advisory is request-scoped |

## 2. Minimum lifecycle / state model — selection-start journey

For `plant_selected_crop` (greenhouse + open field), the owner needs durable:

```
Planting record:
  farm, plot, crop, growing_medium, soil_type, measurement_methods,
  planting_date, planting_intent, stage, period, month, region,
  created_at, planting_intent (current|future|perennial|monitoring)
```

**Missing today:** the workflow accepts all of this per request but never writes
a durable planting record. The monitoring scenario accepts `crop` + `stage` but
the farm/plot scope is the only durable identity.

## 3. Minimum lifecycle / state model — existing-crop-start journey

For `monitor_existing_crop` (greenhouse + open field, with optional climate/Rule 3/Rule 4/Disease), the owner needs durable:

```
Crop lifecycle record:
  farm, plot, crop, stage, medium, method, planted_date,
  monitoring_since, current_state (established|vegetative|...), last_climate_evaluation,
  last_rule4_evaluation, last_disease_evaluation, confirmed_dose_count
```

Plus:
```
Climate series:
  farm, plot, crop, six-reading sequence (Tair..Iglob), cadence/timestamps,
  predicted_tair/rhair, current_tair/rhair, input_diagnostics, evaluated_at
```

**Missing today:** climate evaluation history is NOT persisted (buffer is
in-memory; workflow response is per-request). Rule 4 decisions are not
persisted beyond the confirmed-dose ledger and `irrigation_states` row.

## 4. State across restarts

| Record | Survives restart? | Notes |
|---|---|---|
| Irrigation state | YES (SQLite) | Rollover derived on read |
| Confirmed-dose event log | YES (SQLite) | Immutable; idempotent |
| Light samples (ppfd/lux) | YES (SQLite) | 30-day retention |
| Reading buffer | NO | In-memory; six-readings requirement re-established per restart |
| Disease decision context | NO | Per-request |
| Weather provenance | NO | Recomputed per request |
| Planting metadata | NO | Not stored |

## 5. Open gaps / risks

1. **Buffer not durable across restart** — monitoring journey fails to
   re-establish the climate cycle after restart until six fresh readings are
   ingested again. This is honest but operationally weak for continuous monitoring.
2. **No planting/lifecycle record** — selection-start and existing-crop-start
   have no durable identity beyond farm/plot. Continuity of a crop's lifecycle
   is NOT guaranteed.
3. **No climate-history record** — prior climate evaluations are not stored;
   only the current in-memory buffer is used for the rule.
4. **No vent-decision history** — vent actions are request-scoped advisories.
5. **No desired-vs-reported state record** — no bidirectional state machine.
6. **No NPK/soil-type durable record** — Rule 1 normalizes but does not persist.
7. **No disease-decision history** — only per-request response.

## 6. What MUST persist (minimum lifecycle design — for M3-A planning)

For a continuous embedded layer, the owner must persist at minimum:

| Store | Key | Retention |
|---|---|---|
| Planting record | (farm, plot, crop, stage) | Permanent |
| Crop-lifecycle state | (farm, plot, crop) | Permanent |
| NPK / soil-type observation | (farm, plot, crop) | Optional, schema-versioned — only where owner-approved |
| Climate series | (farm, plot, crop, ts) | Until re-evaluation or TTL |
| Confirmed dose history | (farm, plot, crop, medium, method) | 30 days (current design) |
| Vent decision history | (farm, plot) | Rolling 24h |
| Command outbox | (farm, plot, command_id) | Until acked or TTL |
| Telemetry heartbeat | (farm, plot) | TTL (heartbeat timeout) |
| Manual override record | (farm, plot, command_id) | Until manual release |
| Desired/reported device state | (farm, plot) | Until reconciled or TTL |
| Command/event ledger | (farm, plot, command_id) | Until acked or TTL |

## 7. Continuity contract (what is IMPLEMENTED and VERIFIED TODAY)

- All three persistent stores are exercised by the M2 evidence suite
  (`tests/test_api_persistence.py`, `tests/test_m1_scope_contract.py`,
  `tests/test_p0_c_scope_identity.py`).
- Confirmed-dose idempotency and duplicate detection are tested.
- Irrigation state read-only-derived views are tested (no read rewrites state).
- Trusted timezone day derivation is tested (P0-1).

**What is NOT verified:** restart-survival of climate series; durable planting
records; vent history; desired-vs-reported reconciliation.

**Correction reference (2026-11-22, independent review):**
- M3-G acceptance is explicitly **not** HTTP 200 captures alone — it includes farm/plot isolation, persistent state across restart, device disconnect/reconnect + fault recovery, safety (no physical actuation), backward compatibility + M2 regression (see M3_A_EXECUTION_PLAN.md, M3-G section).
- M3-F required durability: periodic telemetry/heartbeat with monotonic sequence, durable command/event ledger (idempotent), desired-vs-reported reconciliation, process restart + lost-communication tests — with real hardware deferred to a separately approved integration stage.
- Optional NPK / soil-type: no durable record today; absent optional fields must preserve baseline behavior; durable records are NOT invented where criteria are unavailable (see M3-C correction in M3_A_EXECUTION_PLAN.md).
