# D54-D P5 Shared Obligation Reconciliation (6 Obligations: A5, A6, GreenhouseStore Init)

**Status:** `A6_3_OF_3_CLOSED_ON_D54_RUNTIME`; `A5_2_OF_2_PROPOSED_CENTRAL_AMENDMENT_FAIL_CLOSED`; `GREENHOUSESTORE_1_OF_1_CONCURRENCY_SAFE_FIXTURE_SCHEMA_DRIFT_AWAITING_CENTRAL_P5_AMENDMENT`
**Branch:** `arena/803721a2-agrisence`
**Base Commit:** `e0b641ed3f84fe441543174c71bc89a8444cd479` (D54-C published)
**Runtime Anchor:** Exact D53 cold runtime (`mosquitto-2.0.23`, `f04_identity_forward.so`, Paho `2.1.0`)

---

## 1. Executive Summary of the 6 P5 Shared Obligations

| # | Test Node | Live D54 Result | Receipt | Disposition |
|---:|---|---|---|---|
| 1 | `tests/test_f04_a5_a6_discharge.py::test_A6_1_connection_open_accounting_comes_from_the_broker_not_the_test` | **`PASSED` (0 skips)** | `junit-d54d-a6-discharge-verified.xml` | **`CLOSED_ON_D54_RUNTIME`** |
| 2 | `tests/test_f04_a5_a6_discharge.py::test_A6_2_attestation_completeness_every_delivery_carries_an_attestation` | **`PASSED` (0 skips)** | `junit-d54d-a6-discharge-verified.xml` | **`CLOSED_ON_D54_RUNTIME`** |
| 3 | `tests/test_f04_a5_a6_discharge.py::test_A6_4_parent_child_population_conservation_is_read_from_the_journal` | **`PASSED` (0 skips)** | `junit-d54d-a6-discharge-verified.xml` | **`CLOSED_ON_D54_RUNTIME`** |
| 4 | `tests/test_f04_reuse_predicates.py::test_a5_relevant_blobs_are_unchanged_by_cp02` | **`FAILED` (fail-closed pin tripwire)** | `junit-d54d-p5-shared-initial.xml` | **`PROPOSED_AMENDMENT_AWAITING_CENTRAL_AUTHORIZATION`** (test preserved unmodified) |
| 5 | `tests/test_f04_reuse_predicates.py::test_a5_basis_is_amended_only_where_cp03_d1_was_authorized` | **`FAILED` (fail-closed pin tripwire)** | `junit-d54d-p5-shared-initial.xml` | **`PROPOSED_AMENDMENT_AWAITING_CENTRAL_AUTHORIZATION`** (test preserved unmodified) |
| 6 | `tests/test_m3_e_vent_cp03cb_review.py::test_b_r3_concurrent_store_initialization_is_safe_and_preserves_history` | **`FAILED` (line 578 table-list equality)** | `junit-d54d-p5-shared-initial.xml` | **`CROSS_WORKSTREAM_FIXTURE_SCHEMA_DRIFT_AWAITING_CENTRAL_P5_AMENDMENT`** (concurrency 0/150 errors; 4 original pump tables byte-identical; 8 empty additive F04 tables; test & persistence preserved unmodified) |

---

## 2. A6 Discharge Controls (3 Previously-Skipped Broker Controls — CLOSED)

Executing `tests/test_f04_a5_a6_discharge.py` on the exact D53 Mosquitto `2.0.23` broker with `F04_MOSQUITTO` and `F04_PLUGIN_DIR` bound yields **`10 passed, 0 failed, 0 skipped` in `6.96s`** (`junit-d54d-a6-discharge-verified.xml`), including all three previously-skipped A6 controls:
- `test_A6_1_connection_open_accounting_comes_from_the_broker_not_the_test`: **PASSED** (`2.097s`)
- `test_A6_2_attestation_completeness_every_delivery_carries_an_attestation`: **PASSED** (`1.423s`)
- `test_A6_4_parent_child_population_conservation_is_read_from_the_journal`: **PASSED** (`2.803s`)

---

## 3. A5 Reuse Pin Controls (2 Controls — Fail-Closed, Proposed Central Amendment)

Running `tests/test_f04_reuse_predicates.py` (`junit-d54d-p5-shared-initial.xml`) produced **`5 passed, 2 failed`**:
- **Passed (5):** `test_a5_protected_f01_and_f02_are_still_byte_unchanged_by_d1`, `test_the_frozen_ledger_schema_is_unchanged`, `test_cp02_new_modules_consume_no_a6_mechanism`, `test_the_a06_file_is_not_cited_as_a6_evidence_in_cp02`, `test_preserved_a6_facts_are_still_stated_where_they_belong`.
- **Failed (2):** `test_a5_relevant_blobs_are_unchanged_by_cp02` and `test_a5_basis_is_amended_only_where_cp03_d1_was_authorized`.

No self-approved weakening or modification was made to `tests/test_f04_reuse_predicates.py`. Every single pinned file was audited against `HEAD` (`e0b641ed3f84fe441543174c71bc89a8444cd479`):

### Proposed Central A5 Pin Amendment Table (`A5_CP03_D54_PROPOSED_PINS`)

| File | CP02 Pin | CP03-OE Pin | Current D54 Full Blob SHA-1 | State | Last Authorizing Commit |
|---|---|---|---|---|---|
| `iot/f01_contracts.py` | `33b3d633` | — | `33b3d6330de56f6df14e97790a25e30c21a0f45f` | **UNCHANGED** | `1c1d027` (restored frozen F01) |
| `iot/f02_ingest.py` | `8d42790c` | — | `8d42790ced6b202bf4705d02aaa2d951c66239d1` | **UNCHANGED** | `a3d1983` |
| `iot/f02_sessions.py` | `bcead1bf` | — | `bcead1bf72989914e2ec3cb73ac03e0d02223b6f` | **UNCHANGED** | `a3d1983` |
| `iot/f03_contracts.py` | — | `7276cc8e` | `7276cc8e6e02c01c830c9f0b876b2679d9dd6794` | **UNCHANGED** | `2637485` |
| `iot/f03_connected.py` | `5142eea4` | `19ea616c` | `7635843784afdfe6e356321f6823dcfc5f469512` | **PROPOSED AMEND** | `1c1d027` (D38 bounded recovery + frozen F01) |
| `iot/f03_inbox.py` | — | `42e17ef9` | `5eb034d20dc2afdd9809b364055db190e5cc7adf` | **PROPOSED AMEND** | `9061da5` (D31/D34 wire result verdict) |
| `iot/f03_schema.py` | `076f9773` | — | `63bf999b60a0ee34043c626dca95774a39a0b4ee` | **PROPOSED AMEND** | `9024641` (D52-B/C durable coupled recovery) |
| `iot/f03_wire.py` | `da9f8d5b` | — | `254a0a96407add4b077b06fe4e01ca8cff20b621` | **PROPOSED AMEND** | `020c6df` (D32 stop parameter projection) |
| `iot/f03_ledger.py` | `c7f87495` | — | `56148f146bd7d3265cac2bb8f51eaf7b5885f69c` | **PROPOSED AMEND** | `c69dc23` (D37 owned indexed recovery) |
| `iot/f03_outbox.py` | `4b8340b9` | — | `a297c66a00dbf0137d5749da6574745f1cfafae5` | **PROPOSED AMEND** | `b4c57a8` (D33 receiver running evidence) |

All three frozen F01/F02 pins (`f01_contracts.py`, `f02_ingest.py`, `f02_sessions.py`) and `f03_contracts.py` remain byte-identical. Central authorization is requested to record `A5_CP03_D54_PROPOSED_PINS` beside the historical CP02/D1/OE pins in `tests/test_f04_reuse_predicates.py`.

---

## 4. `GreenhouseStore` Concurrent Initialization (1 Control — Concurrency Proven Safe; Cross-Workstream Fixture Table-List Drift)

Executing `tests/test_m3_e_vent_cp03cb_review.py` yields **`21 passed, 1 failed`**:
- Only failing node: `test_b_r3_concurrent_store_initialization_is_safe_and_preserves_history` at `line 578`:
  ```python
  assert pump_tables == pristine_pump_tables
  ```
- **Exact Root Cause (Zero Concurrency Defect):**
  1. All concurrency assertions (`errors == []` across 4 barrier-synchronized threads), schema version (`PRAGMA user_version == 2`), legacy reconciliation seeding (`{'vent-op-fx-c3'}`), historical vent payload byte-identity, and restart non-reseeding **PASSED**.
  2. Additional `25 × 6`-thread barrier stress testing against copies of `vent_legacy_v1_moving.sqlite3` produced **`0` failures across `150` concurrent `GreenhouseStore` initializations**.
  3. The exact diff at line 578 is that `GreenhouseStore._ensure_pump_simulation_tables(conn)` (`services/persistence.py:565–850`), as extended across 9 accepted F04 CP03 commits (`86770ba`..`5ce690e`), creates 8 additive F04 owner tables via `CREATE TABLE IF NOT EXISTS`:
     - `pump_measurement_provenance` (`0` rows)
     - `pump_stop_admissions` (`0` rows)
     - `pump_stop_authorizations` (`0` rows)
     - `pump_stop_command_bindings` (`0` rows)
     - `pump_stop_publication_admissions` (`0` rows)
     - `pump_stop_publication_consumptions` (`0` rows)
     - `pump_stop_publication_intents` (`0` rows)
     - `pump_stop_receipt_provenance` (`0` rows)
  4. All 4 original M3-D tables in the fixture (`pump_simulation_cycles`, `pump_simulation_events`, `pump_simulation_operations`, `pump_simulation_policies`) are **100% row-for-row byte-identical** (`1` row each, `identical=True`).
- **Disposition:** Both `services/persistence.py` (which enforces required fail-closed F04 stop/provenance DDL) and `tests/test_m3_e_vent_cp03cb_review.py` (accepted M3-E P5 review suite) are preserved **unmodified**. Central / P5 sign-off is requested to amend line 578 of `tests/test_m3_e_vent_cp03cb_review.py` to assert that (a) `set(pristine_pump_tables).issubset(set(pump_tables))`, (b) any added `pump%` tables are strictly within the 8 authorized additive F04 tables with `0` rows, and (c) all 4 original M3-D tables remain row-for-row identical.
