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
| Reserved/intended (today) | Sum of `reservation_ml` for non-terminal ops (today's calendar day + unconfirmed) |
| Delivered (today) | Sum of `delivered_ml` for confirmed ops confirmed today only |
| Uncertain (today / lifetime) | Sum of `uncertain_ml` for failed/cancelled/timeout ops (never disappears); lifetime = today + earlier days |
| Current-cycle quantities | Reserved + delivered + uncertain scoped to the ACTIVE persisted cycle record (never conflated with lifetime) |
| Lifetime quantities | Sum across ALL cycles (reserved + delivered + uncertain across every op) |
| Daily budget | Today's sim quantities (+ reservations/unconfirmed), never lifetime-as-cycle |

Note: cycle quantities are NEVER conflated with lifetime quantities — budget
checks run against the persisted ACTIVE cycle; lifetime is a reporting
view only.

Conservative discipline:
- A failed/cancelled/timed-out operation never disappears from accounting;
  its reservation is reclassified as `uncertain_ml`.
- A non-terminal operation's reservation counts against daily/cycle budgets.
- A confirmed operation's `delivered_ml` is used (not the reservation).

## 4. Scope isolation and identity

- `resource_key` = `(farm, plot)` (lowercased, canonical JSON, never delimiter-joined).
- Crop/medium/method/environment are descriptive metadata, NOT part of the identity —
  switching medium or environment is not a reset boundary or a new resource.
- Different farm/plot → different resource keys → independent budgets and operations.
- Same resource + one active operation allowed; second is rejected (409) until
  the first reaches a terminal state.

## 5. Day rollover / timezone

- Calendar-day boundaries are derived from the **trusted clock and the trusted farm timezone**
  (`AGRISENSE_IRRIGATION_TZ` or farm-location-config timezone), never from caller-supplied offsets.
- `created_at`/`updated_at` are stored as exact UTC instants (`timestamp_utc`).
- `daily_remaining_ml` is computed within the trusted-day window.

## 6. Idempotency / replay

- `event_id` is the global key. Same id + same canonical intent → duplicate (200).
- Same id + different canonical intent (different payload, values, types, configs or resource) → conflict (409, nothing mutated).
- Same id + different scope → conflict (409).
- Canonical intent EXCLUDES transient reading timestamps and quality qualifiers —
  a timestamp advance is evidence, not intent.
- The operation's scope (farm/plot) is pinned at create time; later transitions
  with different farm/plot are rejected.

## 7. Restart behavior

- A new `PumpSimulation` instance over the same store reads everything from the
  ledger tables (`get`, `list_operations`, `accounting_for_resource`).
- No in-memory caches or local state exist — a process restart preserves the full ledger.
- Lazy timeout detection is applied on every `get`/`transition` (idempotent).
