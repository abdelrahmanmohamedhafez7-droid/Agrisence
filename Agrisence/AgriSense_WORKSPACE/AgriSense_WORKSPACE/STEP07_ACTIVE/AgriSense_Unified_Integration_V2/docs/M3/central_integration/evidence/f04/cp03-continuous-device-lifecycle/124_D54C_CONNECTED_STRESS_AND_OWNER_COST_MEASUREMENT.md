# D54-C Connected Stress Qualification & Owner Accounting Cost Residual Measurement

**Status:** `CONNECTED_STRESS_QUALIFIED_ON_D54_RUNTIME`; `OWNER_ACCOUNTING_COST_RESIDUAL = OPEN_MEASURED_REQUIRES_CENTRAL_OWNER_SCHEMA_DECISION`
**Branch:** `arena/803721a2-agrisence`
**Base Commit:** `705c417a00e9609d6104e0d4cf5fd831c3535523` (D54-B published)
**Runtime Anchor:** Exact D53 cold runtime (`/home/user/p1-runtime-d53`, `/home/user/p1-broker-d53/mosquitto-2.0.23/src/mosquitto`, `/home/user/p1-broker-d53/f04_identity_forward.so`, Paho `2.1.0`)

---

## 1. D37 Connected-Stress Qualification on Current Tracked D54 Runtime

Executed `tests/test_f04_d37_connected_stress.py` unmodified against the live D53 Mosquitto `2.0.23` broker and current tracked supervised sender + recovery (`705c417a00e9609d6104e0d4cf5fd831c3535523`):

- **Receipt:** `junit-d54c-connected-stress-verified.xml` — **`3 passed, 0 failed, 0 skipped` in `52.24s`**.
- **Scenario 1 (`test_d37_actual_connected_recovery_after_10000_commands_and_5000_receipts_each`):**
  - Synthetic ineligible F03 history: `10,000` expired F03 commands + `5,000` unapplied RUN receipts + `5,000` unapplied STOP receipts (`20,000` ineligible rows).
  - Measured live per-call maxima (`D37_ACTUAL_WORK` over `1,002` recovery calls):
    - `COMMAND_VISITS`: **`10`** (cap `<= 10`) — **PASS**
    - `CHARGED_ROWS`: **`14`** (cap `<= 64`) — **PASS**
    - `COUNTED_DECODES`: **`50`** (cap `<= 64`) — **PASS**
    - `CONSUMING_ATTEMPTS`: **`10`** (cap `<= 10`) — **PASS**
    - `lookups`: `15`; authenticated simulated accounting delta: **`140.0 mL`** (`duration_s=7.0`, `sensor_flow_ml_per_min=1200.0`).
- **Scenario 2 (`test_d37_decode_exhaustion_is_incomplete_then_recovers_without_debit`):**
  - Decode budget exhaustion halts incomplete without premature debit, then completes cleanly on subsequent pass with exact **`140.0 mL`** single debit — **PASS**.
- **Scenario 3 (`test_d37_mutating_command_enforcement_violates_actual_connected_budget`):**
  - Causal mutation removing `'commands'` enforcement from `RecoveryWork.require` exceeded the `10`-command ceiling (`D37_MUTATED_WORK`: `commands=14 > 10`) and was caught as expected — **PASS**.

---

## 2. `OWNER_ACCOUNTING_COST_RESIDUAL` Exact Call Graph & Empirical Scaling

### 2.1 Exact Call Graph During Recurring Connected Recovery

1. **F04/F03 outer scheduling (`iot/f04_domain_reconciliation.py::recover_pending`):**
   - Strictly bounded by `RecoveryWork` ceilings (`10 / 64 / 64 / 10`), proved above.
   - Does **not** invoke `PumpSimulation` accounting on unrelated F03 commands or ineligible receipts.
2. **Owner-side confirmation call (`iot/f04_domain_reconciliation.py:877` -> `services/pump_simulation.py`):**
   - When an authenticated measurement receipt reaches confirmation, F04 calls `owner.transition(link.operation_id, event_type='confirm', ...)`.
   - Inside `PumpSimulation.transition` (`services/pump_simulation.py:2548`): `self._reconcile_one(conn, record, now)` is `O(1)` (single operation).
   - Inside `PumpSimulation._validate_confirm_evidence` (`services/pump_simulation.py:3017`): calls `self._usage_today_and_lifetime(conn, key, now, tz, exact_authorization=True)`.
   - Inside `_usage_today_and_lifetime` (`services/pump_simulation.py:1039–1128`), four SQL queries scan full per-resource history (`N` historical operations + `1` today operation):
     1. `_row_for_resource(conn, resource_key)` (`line 608`): `SELECT payload, cycle_number FROM pump_simulation_operations WHERE resource_key=? ORDER BY created_at ASC` — fetches & `json.loads()` all `N+1` operations.
     2. `_events_by_op(conn, op_ids)` (`line 1005`): `SELECT ... FROM pump_simulation_events WHERE operation_id IN (?,...,?)` — fetches all event rows using `N+1` SQL bind variables (which also approaches SQLite's `SQLITE_MAX_VARIABLE_NUMBER` at >32,766 historical operations per resource).
     3. `_current_cycle(conn, resource_key)` (`line 856`): `O(1)`.
     4. `_cycle_usage(conn, resource_key, current_cycle_number, now, tz)` (`line 948`, called inside `_usage_today_and_lifetime` at line 1097): invokes `_row_for_resource` and `_events_by_op` a **second** full time (`2 * (N+1)` JSON decodes total).

### 2.2 Live Empirical Measurements (Unmodified `services/pump_simulation.py`)

Measured by `tests/test_f04_d54_owner_accounting_measurement.py` (`junit-d54c-owner-accounting-measurement.xml`, **`1 passed` in `0.61s`**) on disposable SQLite owner stores with `N` historical confirmed operations (cycle 1, prior days) plus `1` current-day cycle-2 confirmed operation (`140.0 mL`):

| Historical Ops `N` | SQL Statements | Rows Fetched | `json.loads` Calls | Elapsed (ms) | `_exact_daily_used` (`Fraction`) | `_exact_cycle_used` (`Fraction`) | `lifetime_used_ml` |
|---:|---:|---:|---:|---:|---:|---:|---:|
| `10` | `5` | `35` | `22` | `0.85` | `Fraction(140, 1)` | `Fraction(140, 1)` | `1140.0` |
| `100` | `5` | `305` | `202` | `3.17` | `Fraction(140, 1)` | `Fraction(140, 1)` | `10140.0` |
| `1,000` | `5` | `3,005` | `2,002` | `47.10` | `Fraction(140, 1)` | `Fraction(140, 1)` | `100140.0` |
| `5,000` | `5` | `15,005` | `10,002` | `150.08` | `Fraction(140, 1)` | `Fraction(140, 1)` | `500140.0` |

### 2.3 Honest Disposition (No Speculative Owner Schema Rewrite)

- **Disposition:** **`OPEN_MEASURED_REQUIRES_CENTRAL_OWNER_SCHEMA_DECISION`**.
- **Basis (consistent with D38 `96_D38_TESTED_INCREMENT.md`):**
  - Making owner-side accounting asymptotically `O(1)` across unbounded history requires a Central-authorized versioned durable materialized-aggregate schema and migration preserving exact `Fraction` daily/cycle/lifetime sums, local-timezone calendar-day attribution across DST/midnight boundaries, fail-closed detection of malformed earlier timestamps/events, full public `get()` event history, and atomic rollback/concurrent-writer invariants.
  - Merely removing the redundant `_cycle_usage` rescan would only change `2N -> 1N` (still `O(N)` and still hitting the `IN (...)` bind-variable ceiling) while mutating the untouched M3-D anchor `services/pump_simulation.py`.
  - Therefore `services/pump_simulation.py` (`483db59a...`) and `iot/f01_contracts.py` (`33b3d633...`) remain **byte-identical and untouched**, exact `Fraction` arithmetic is preserved, and the measured scaling evidence is placed directly before Central for a schema/migration decision.
