# M3-D — Persistence and Accounting

**Status:** implemented (software-only simulation)
**Companion:** `M3_D_PERSISTENCE.PY` (services/persistence.py)

---

## 1. Storage layout

New tables (additive-only; existing tables untouched):

### `pump_simulation_operations`

One row per simulated operation. Carries: `operation_id` (PK), `resource_key`,
`farm`, `plot`, `crop`, `medium`, `method`, `environment`, `status`, `version`,
`proposed_dose_ml`, `reserved_dose_ml`, `estimated_run_s`, `nominal_flow_ml_per_min`,
`reservation_ml` (live), `delivered_ml` (confirmed), `uncertain_ml` (failed/cancelled),
`created_by_event_id`, `created_at`, `updated_at`, `payload` (canonical record).

### `pump_simulation_events`

One row per lifecycle event. Carries: `event_id` (PK), `operation_id`, `resource_key`,
`event_type`, `expected_version`, `timestamp_utc`, `outcome`, `payload` (audit).

### Existing tables (preserved)

- `light_samples`, `irrigation_states`, `irrigation_events` — unchanged.
- **`irrigation_events` is NOT used by the pump simulation ledger.** It records
  measured physically-delivered water (trusted adapter path). The pump simulation
  ledger lives in separate tables and is permanently marked simulated.

## 2. Transactional / atomicity contract

- Every lifecycle write uses `BEGIN IMMEDIATE`; either the full operation + event
  pair commits or nothing does.
- `_persist()` updates the live row atomically with the event append.
- Timeouts (lazy) are transactional with the event append.

## 3. Accounting semantics

| Quantity | Source |
|---|---|
| Reserved/intended | Sum of `reservation_ml` for non-terminal ops (today's calendar day + unconfirmed) |
| Delivered (simulated) | Sum of `delivered_ml` for confirmed ops (today's day only) |
| Uncertain | Sum of `uncertain_ml` for failed/cancelled/timeout ops (never disappears) |
| Cycle budget | All sim quantities (confirmed delivered + reservations + uncertain) |
| Daily budget | Today's sim quantities + persisted daily from `irrigation_states` |

Conservative discipline:
- A failed/cancelled/timed-out operation never disappears from accounting;
  its reservation is reclassified as `uncertain_ml`.
- A non-terminal operation's reservation counts against daily/cycle budgets.
- A confirmed operation's `delivered_ml` is used (not the reservation).

## 4. Scope isolation and identity

- `resource_key` = `(farm, plot, crop, medium, method, environment)` (lowercased).
- Descriptive metadata (stage, comments, request identity) is NOT in the identity.
- Different farm/plot → different resource keys → independent budgets and operations.
- Switching `environment` between open_field/greenhouse yields different keys.
- Same resource + one active operation allowed; second is rejected (409) until
  the first reaches a terminal state.

## 5. Day rollover / timezone

- Calendar-day boundaries are derived from the **trusted clock and the trusted farm timezone**
  (`AGRISENSE_IRRIGATION_TZ` or farm-location-config timezone), never from caller-supplied offsets.
- `created_at`/`updated_at` are stored as exact UTC instants (`timestamp_utc`).
- `daily_remaining_ml` is computed within the trusted-day window.

## 6. Idempotency / replay

- `event_id` is the global key. Same id + same scope + same payload → duplicate (200).
- Same id + same scope + different payload → conflict (409, nothing mutated).
- Same id + different scope → conflict (409).
- The operation's scope (farm/plot) is pinned at create time; later transitions
  with different farm/plot are rejected.

## 7. Restart behavior

- A new `PumpSimulation` instance over the same store reads everything from the
  ledger tables (`get`, `list_operations`, `accounting_for_resource`).
- No in-memory caches or local state exist — a process restart preserves the full ledger.
- Lazy timeout detection is applied on every `get`/`transition` (idempotent).
