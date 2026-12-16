# D60-B Pump Clock Consistency Closure (`iot/f04_domain_reconciliation.py`)

**Decision:** `F05_D60_PUMP_CLOCK_CONSISTENCY_01`
**Status:** `CLOSED_VERIFIED_BOUNDED_SOFTWARE_SIMULATION`
**Scope:** Authorized narrow fix strictly in `iot/f04_domain_reconciliation.py` (`832610c4e2495e368f24e41a3db3bc23129086c9` -> `143f549975bcb3bd66273cddcd4667ae0d2cc33e`). Zero edits to `services/pump_simulation.py`, `services/persistence.py`, `iot/f01_contracts.py`, thresholds, interlocks, schemas, or A5 pins.

---

## 1. Root Cause Reproduced on Untouched Blob (`832610c4e2495e368f24e41a3db3bc23129086c9`)

Two `PumpSimulation.get(...)` call sites in `iot/f04_domain_reconciliation.py` omitted the authoritative application `now` parameter:
1. `_read_operation` (line 148): received `now=...` from all three callers (`lines 941, 1341, 1663`) and forwarded `now=now` to `vent.project_operation(...)`, but dropped `now` when calling `service.get(operation_id)`.
2. `reconcile_pump` (line 1456): called `service.get(link.operation_id)` without `now=now_dt` when reading `_authorized_runtime_from_snapshot(...)`.

Whenever the trusted application scenario clock (`2026-12-11T12:00:00Z`) diverged from host wall-clock time by more than `PumpSimulation`'s lazy timeout window (`300s`), `PumpSimulation.get(...)` defaulted to host wall clock (`datetime.now(timezone.utc)`) and falsely expired in-window operations to `failed` on read.

### Causal Reproduction vs Fixed Run (`tests/test_f04_d60_pump_clock_consistency.py`)

| Check | Old Blob (`832610c4...`) | Fixed Blob (`143f5499...`) |
|---|---|---|
| `test_D60_clock_divergence_valid_pump_not_prematurely_expired` | **FAILED** (`'failed' == 'command_created'`) | **PASSED** |
| `test_D60_genuinely_expired_pump_still_fails_closed` | **PASSED** | **PASSED** |
| `test_D60_device_timestamp_not_clock_authority` (+24h device `sent_at` ignored) | **FAILED** (`'failed' == 'command_created'`) | **PASSED** |
| `test_D60_pump_accounting_and_replay_conservation_under_clock_fix` | **FAILED** (`'failed' == 'simulated_running'`) | **PASSED** |

- Old-blob repro JUnit: `junit-d60-pump-clock-repro-old-blob.xml` (`4 tests, 3 failures, 0 errors, 0 skipped`, sha256 `fd9104516f369bd4ec1d33b55fcf5490707bf5b2bf1a6fe783463ce41ca143dd`).
- Fixed-blob JUnit: `junit-d60-pump-clock-fixed.xml` (`4 tests, 0 failures, 0 errors, 0 skipped`, sha256 `e3d38971fc5d315fcd957dd00e0aade3315db913abd0c3df9c49137dde22d0c6`).

---

## 2. Minimal Fix & `runtime_exceeded` Interaction Preservation

1. **`_read_operation`:** Fails closed with `DomainReconciliationRefused('read_operation', 'authoritative_clock_required', ...)` if `now is None`, and calls `service.get(operation_id, now=now)`. No host wall-clock fallback and no device-clock trust.
2. **`reconcile_pump` authorized runtime snapshot read:** Calls `service.get(link.operation_id, now=now_dt)`.
3. **`reconcile_pump` terminal `runtime_exceeded` classification (`test_D06` interaction):** When `_read_operation(..., now=now_dt)` triggers `PumpSimulation`'s own lazy `runtime_exceeded` transition (`from_state == 'simulated_running'` -> `status == 'failed'`) at the exact instant a device result reports `execution_duration_s > authorized_runtime`, `reconcile_pump` preserves the terminal `status == 'failed'` (`domain_advanced=False`, fail-closed) and surfaces `axis='measured_run_exceeded_authorization'` rather than masking the measured overrun behind `already_terminal`. Pre-run 300s timeouts and unrelated failures still return `axis='already_terminal'`.

---

## 3. Affected Regression Verification (`331/331` Passed)

- Command: `PYTHONDONTWRITEBYTECODE=1` + `/home/user/p1-runtime-d57/venv/bin/python -B -m pytest` across all 23 affected pump, reconciliation, stop, expiry, recovery, and CP04 gate suites (real Mosquitto `2.0.23` + `f04_identity_forward.so` where broker-bound).
- Result: **`331 passed, 0 failed, 0 errors, 0 skipped`** (`junit-d60-b-affected-pump-reconciliation.xml`, sha256 `9acb80b8d517685dcc6310054913cdf21392680447f7e3dad02be9d895ae418a`).
- Preserved suites untouched: `tests/test_f04_d58_cp04_integrated_campaign.py` (`03052baf...`) and `tests/test_f04_d59_cp04_gap_closure.py` (`42db1b7f...`) both passed inside the 331-test affected sweep.
