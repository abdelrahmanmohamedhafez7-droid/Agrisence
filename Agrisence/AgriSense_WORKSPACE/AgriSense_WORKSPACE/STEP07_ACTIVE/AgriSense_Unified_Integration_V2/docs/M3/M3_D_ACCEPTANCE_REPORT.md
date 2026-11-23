# M3-D — Acceptance Report

**Status:** independent-review checkpoint — pre-merge, no actuation, no production
thresholds, Draft PR stacked on M3-C
**Date:** 2026-11-23 (actual verification date, UTC)
**Tested source commit:** `ea5e55f7b623fe5ff58418927680814a78c81d22` (this working tree)
**Branch:** `arena/m3-d-irrigation-simulation` (stacked on `arena/m3-c-soil-nutrition`)
**Scope-out:** M3-E/M3-F/M3-G/M4 and physical deployment remain out of scope

---

## 1. Verification results

| Check | Command | Result |
|---|---|---|
| Full regression | `pytest tests tests_disease -q` | **1136 passed / 1 skipped / 1 warning (50.64s)** |
| Focused M3-D tests | `pytest tests/test_m3_d_*.py -q` | **167 passed** (safety_contracts + pump_simulation + api_integration + e2e + water_source + final_corrections) |
| Inherited M3-C tests | `pytest tests/test_m3_c_*.py -q` | **157 passed** (unchanged) |
| Inherited M3-B tests | `pytest tests/test_m3_b_*.py -q` | **74 passed** (unchanged) |
| Final correction A tests (active-cycle/35% continuation; legitimately closed + 35% blocked; closed + <30% opens; closed + carried uncertainty after midnight blocked; exhausted active cycle never closes on exhaustion alone) | `pytest tests/test_m3_d_final_corrections.py -k "a1 or a2 or a3 or a4 or a5" -q` | **6 passed** (5 services-level + 1 HTTP workflow A4) |
| Final correction B tests (genuine absence / persisted policy / malformed / storage-read failure / shared resolver) | `pytest tests/test_m3_d_final_corrections.py -k "b1 or b2 or b3 or b4 or b5 or b6" -q` | **7 passed** |
| Frozen Rule 1 / Rule 2 / Rule 4 artifacts | sha256sum | **unchanged** |
| `TRUSTED_PRODUCTION_CRITERIA` | — | **EMPTY** (unchanged) |
| coco/tensiometer profile | — | **disabled** (unchanged) |
| 18 open-field + 9 greenhouse crop profiles | — | **preserved** (unchanged) |
| Owner hardware inventory | — | **preserved** (unchanged) |
| M3-B runtime exception | — | **preserved** (OPEN — not closed or expanded) |

## 2. Behavior verified

- **Common architecture:** one decision path evaluates BOTH `open_field` and `greenhouse`.
- **open_field:** independent irrigation is software-only research (requires `simulation=true` +
  `simulation_confirmed=true`); refusal is explicit and never silently simulated.
- **greenhouse:** non-simulation path preserved and unchanged (production Rule 4 fails closed on
  unverified thresholds); simulation opt-in now also supports open-field crop profiles.
- **Water-source contract:** tank (continuous + float switch), network, alternative — all fail
  closed on unknown/stale/future/malformed evidence. Float switch never fabricates a percentage
  and never infers polarity.
- **Persistent pump simulation lifecycle:** idempotent, scoped, transactional, versioned, lazy-timeout,
  accounting-conserving (failed/cancelled operations never disappear from accounting).
- **One shared effective-policy resolution:** the workflow evaluate path and the lifecycle recompute
  bind the SAME server-governed policy (persisted policy wins over caller claims; genuine absence →
  documented first-operation defaults from the validated synthetic dose; malformed/unreadable persisted
  policy → fail closed; active-cycle budget immutable and never widened; caller conflicts reported as
  ignored claims). `flow_tolerance_pct` is threaded into both decision paths.
- **Cycle-state semantics:** the persisted cycle record (not the pump-running flag, not a historical
  last-dose timestamp) is what keeps a cycle alive; a legitimately completed cycle never silently resumes.
- **Unresolved uncertainty:** carried on the closed-cycle records (lifetime-level); a new cycle cannot
  open while any closed cycle carries > 0 ml of unresolved uncertainty, even after midnight rollover —
  lifecycle create and the workflow evaluate path both block with an explicit operator-inspection
  outcome; the uncertainty is never reset or reconciled automatically.
- **Resource identity:** stable `(farm, plot)` — crop/medium/method/environment are descriptive
  metadata, never a reset boundary.
- **No actuation:** all simulation outputs permanently marked simulated; `physical_pump_command`
  false; no GPIO/serial/Modbus/MQTT/ESP32 firmware; no relay/valve/pump actuation;
  `TRUSTED_PRODUCTION_CRITERIA` remains EMPTY.
- **No new production thresholds:** `irrigation_simulation_thresholds.json` remains
  `provisional_unverified`.
- **Pre-planting:** never actuates; irrigation block is rejected (422) during pre-planting.

## 2b. Contract corrections (2026-11-22, tested at `362d93c`)

- **Stop-time deadline parity:** the stop-time runtime-exceed check in
  `transition()` now uses the op-specific `authorized_runtime_s` (the same
  deadline the lazy reconciliation enforces) instead of the raw policy
  `max_run_s`; stop-time and lazy timeouts now cite the same enforced value.
- **Canonical-intent replay identity:** replay identity (create and transition)
  is computed on canonical intent — transient reading timestamps and quality
  qualifiers are stripped; values, types, configs, modes and the scoped resource
  stay semantic. Timestamp-advance is evidence, not intent.
- **P0-3 (evaluate-only lifecycle contract):** the workflow monitor path never
  fabricates lifecycle creation. The evaluate-only response carries a
  machine-readable `lifecycle_authorization` block (endpoint, method, required
  double opt-in flags, recommendation, cooldown, replay note) and the simulation
  top-level `replay_note` no longer points at the production confirmed-dose
  endpoint; lifecycle recordings happen explicitly through
  `/api/v1/pump-simulation/operations` with the double opt-in.
- **Structural check before evidence validation:** `ALLOWED_TRANSITIONS` is
  validated before the per-event-type evidence validation.
- **Honest contract tests:** the inherited tests that asserted the pre-P0-9
  `empty_baseline` / production-ledger contract now assert the post-P0-9
  simulation-ledger authority (`state_source=simulation_ledger`, production
  delivery never leaks into the simulation decision, client claim never
  resets the ledger). No invariant was weakened: the client-claim test still
  records a REAL simulation dose through the lifecycle and still asserts the
  decision never follows the claim.

## 2c. Final corrections (2026-11-23, tested at `ea5e55f`)

Closure of the two CP-04 hold-out defects. All 12 new tests are durable regression tests
(`tests/test_m3_d_final_corrections.py`); 4 pre-existing tests were corrected (complete
synthetic dose blocks) where their minimal doses were rejected by the corrected fail-closed
first-operation establishment.

- **Final correction A — historical unresolved uncertainty** (A1–A5): active cycles continue at
  fresh sub-target readings (35% VWC); a legitimate close (55% VWC, stop_target_reached) with
  carried unresolved uncertainty blocks a new cycle even after midnight rollover (the lifecycle
  create raises operator-inspection; the workflow evaluate returns an explicit
  `insufficient_data` inspection-required outcome — never a fresh budget, never a reset); a
  legitimately closed cycle with no carried uncertainty opens a new cycle normally; an exhausted
  active cycle is NEVER closed by exhaustion alone (any attempt is blocked and the cycle remains
  active). Projection now carries `cycle_active`, `closed_cycle_count`,
  `carried_unresolved_uncertainty_ml`; the Rule 4 no-action branch no longer trusts a historical
  last_dose_time as an active-cycle signal.
- **Final correction B — one shared effective-policy resolution** (B1–B6): `resolve_effective_policy`
  consumed by BOTH the workflow evaluate path and the lifecycle recompute. Genuine absence →
  documented first-operation defaults (operational limits from the validated synthetic dose; hard
  safety constraints from server document defaults; genuinely absent is the ONLY fallback).
  Persisted policy → authoritative, never caller-widened (active-cycle budget immutable at open).
  Malformed persisted policy → fail closed (no positive recommendation, never more permissive
  defaults). Genuine storage read failure → workflow evaluate returns insufficient_data
  (`missing: ["policy"]`); lifecycle create returns 422 — never a positive recommendation.
  Caller-supplied conflicting values are reported as ignored claims: hard constraints always,
  operational limits only when a persisted policy exists. `flow_tolerance_pct` is threaded into
  the recomputed decision in both paths. Obsolete workflow `get_policy` silent-except is removed.

## 3. Representative request/response examples

All examples are SYNTHETIC test fixture values — they are not physical measurements.
They are recorded for review only; no physical actuation is represented.

### Example 1 — open_field monitoring + simulation opt-in (accepted)

POST `/api/v1/workflow/evaluate` with `environment=open_field`, `irrigation` block carrying
`simulation=true, simulation_confirmed=true`, structured tank source, mineral_soil, 25% VWC moisture.

Response (excerpt):
```json
{
  "rule4_independent": {
    "evaluated": true, "simulated": true, "environment": "open_field",
    "details": {"decision": "irrigate_recommended", "water_source_status": "available",
                "dose_ml": 100.0},
    "state_source": "simulation_ledger", "pump_command_sent": false
  }
}
```

### Example 2 — open_field monitoring WITHOUT simulation opt-in (honest refusal)

Same payload without `simulation`/`simulation_confirmed`. HTTP 200 with:
```json
{
  "rule4_independent": {
    "evaluated": false, "status": "insufficient_data",
    "reason": "Open-field irrigation evaluation requires the explicit software-only simulation opt-in ...",
    "simulation_requested": false, "simulated": false
  }
}
```
Never a fabricated production decision.

### Example 3 — greenhouse production path (unverified thresholds)

Same request with `environment=greenhouse`, no simulation flags. HTTP 200, production path:
```json
{"rule4_independent": {"evaluated": true, "simulated": false,
  "details": {"decision": "blocked_unverified_threshold"}, "state_source": "empty_baseline"}}
```

### Example 4 — pump simulation create

POST `/api/v1/pump-simulation/operations` (open_field, al_zahra/A-7, 150 ml proposed):
```json
{"status": "created", "simulation": true, "physical_pump_command": false,
 "operation": {"operation_id": "sim-example-evt-1", "status": "command_created",
               "version": 1, "reservation_ml": 150.0}}
```

### Example 5 — ack → start → stop → confirm (full lifecycle)

```
ack    (expected_version=1) → command_acknowledged (version=2)
start  (expected_version=2) → simulated_running (version=3)
stop   (expected_version=3) → awaiting_confirmation (version=4)
confirm (expected_version=4, evidence: synthetic_fixture + 145 ml within tolerance)
      → confirmed (version=5), delivered_ml=145.0, reservation_ml=0.0
```

### Example 6 — conflicting create event_id (409)

POST create twice with the same `event_id` but different `proposed_dose_ml`:
HTTP 409 — `event_id 'example-evt-1' is already recorded with a different create payload`.

### Example 7 — stale expected_version (409)

POST transition with `expected_version=99` on an operation at version 1:
HTTP 409 — `expected_version 99 does not match current version 1`.

### Example 8 — flow fault (under-delivery beyond tolerance)

confirm with `delivered_ml=40.0` (reservation 150 ml, 15% tolerance → lower bound ≈ 127.5 ml)
→ operation becomes **failed** (never confirmed) with `reserved_ml → uncertain_ml=150.0`.

### Example 9 — open_field with network water source (accepted)

`water_source={type:network, network:{availability:available}}` →
`decision: irrigate_recommended`, `water_source_status: available`, `dose_ml: 100.0`.

### Example 10 — open_field with float switch missing polarity (fail closed)

`water_source={type:tank, tank:{float_switch:{state:closed, timestamp:"..."}}}`
→ `decision: blocked_tank`, `water_source_status: unknown` (polarity never inferred).

### Example 11 — open_field with tank at/below minimum (blocked)

`water_source={type:tank, tank:{level_pct:{value:3.0, unit:"%", timestamp:"..."}}}`
(with `low_tank_pct=5.0`) → `decision: blocked_tank`.

### Example 12 — accounting endpoint

GET `/api/v1/pump-simulation/accounting?farm=al_zahra&plot=A-7`
→ `{"accounting": {"resource_scope": {"farm": "al_zahra", "plot": "A-7"},
   "intended_reserved_ml": 150.0, "delivered_ml": 0.0, "uncertain_ml": 0.0,
   "current_cycle_budget_ml": 300.0, "current_cycle_usage_ml": 150.0,
   "current_cycle_remaining_ml": 150.0, "lifetime_quantities_ml": 150.0,
   "non_terminal_operations": 1, "terminal_operations": 0}}`

(Resource identity is `(farm, plot)` only — crop/medium/method/environment are descriptive metadata,
never a reset boundary. Cycle quantities are scoped to the ACTIVE persisted cycle; lifetime sums all
cycles; uncertainty amounts are never conflated with either.)

### Example 13 — confirmation evidence timestamp in the future (rejected)

POST confirm with evidence `timestamp` = far future → HTTP 422 —
`confirm evidence timestamp is in the future`.

---

## 4. Failures observed and corrective actions

- The first `pump_simulation` implementation stored event payload fingerprints in the
  event audit log; the final implementation stores the full audit payload. Caught
  during focused verification; no release artifact was built before this fix.
- The first timeout-message string echoed the post-failure status; fixed to record
  the prior state (`command_created` etc.). No release artifact was built before the fix.
- The `test_m3_d_pump_simulation.py` `test_create_reserves_only_remaining_capacity`
  initial test design (second op after first op remained active) was corrected to
  the honest behavior (second op after first reaches confirmed).
- The test suite previously asserted `rule4_irrigation` skipped for open-field monitoring;
  this assertion remains — the greenhouse climate-cycle Rule 4 is still skipped — and
  the independent-Rule-4 entry point is a separate, documented path.

## 5. Scope boundaries (explicit)

| Allowed | Not allowed |
|---|---|
| Software-only simulation of irrigation decisions | Physical actuation of any kind |
| Advisory recommendation + simulation lifecycle | Production irrigation decisions |
| open_field + greenhouse environments | M3-E/M3-F/M3-G/M4 responsibilities |
| Strict fail-closed behavior on unknown water sources | New production thresholds |
| Existing farm/plot scope isolation | Relaxing greenhouse production path |

## 6. Deferred responsibilities

- M3-E: physical actuation / ESP32 / relay / valve control (explicitly NOT in this milestone)
- M3-F: production irrigation threshold verification (explicitly NOT in this milestone)
- M3-G / M4: physical deployment, operations, production acceptance

## 7. Recommendation

**PASS for software acceptance of M3-D within bounded scope.**

The architecture is focused, transparent, scoped, transactional, fail-closed and
non-actuating. It preserves all accepted M3-A/M3-B/M3-C behavior. No physical
actuation, no new production thresholds, no M3-E/M3-F/M3-G/M4 responsibilities.
This is a software-only research/evaluation milestone; no production irrigation
authorization is claimed.

**Independent-review checkpoint.** Not merged.
