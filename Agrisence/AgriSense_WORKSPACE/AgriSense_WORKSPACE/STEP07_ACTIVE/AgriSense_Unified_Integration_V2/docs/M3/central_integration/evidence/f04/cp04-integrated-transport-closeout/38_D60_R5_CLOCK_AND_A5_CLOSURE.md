# D60-R5 CP01: SQLite Clock High-Water Fix (`iot/f03_clock.py`) & A5 Pin Governance Closure

- **Directive:** `DIRECTIVE 60-R5` (`DECISION_ID=F05_D60_R5_FINAL_BLOCKER_CLOSURE_01`)
- **Pre-Fix Entry Head:** `78d239631654f010f4ddd250fd37ec19942fdb62` (`ENTRY_TREE=6de1a8e3e43187486b62855f75c2cbc37c0a97b6`)
- **Scope:** Minimal bounded fix to `iot/f03_clock.py` only (`9c2bd55f12f0348df988307d95f1d9263859ac36` -> `25f3c3287ee68ae7aa8456799a14dfd142c815e6`), deterministic SQLite controls (`tests/test_f03_d60_r5_high_water_controls.py`, `8e043050fc944ecd54d0c1aae992c2b933fcbd5b`), and bounded D60-R4 A5 pin amendment (`tests/test_f04_reuse_predicates.py`, `50c90b92125e1b6334ce710a18d140e70f980dd3` -> `0cdb2c2852a9a0053b106b81f7e8c5633f511884`).
- **Frozen / Unrelated Production Files Untouched:**
  - `iot/f01_contracts.py` = `33b3d6330de56f6df14e97790a25e30c21a0f45f`
  - `iot/f02_ingest.py` = `8d42790ced6b202bf4705d02aaa2d951c66239d1`
  - `iot/f02_sessions.py` = `bcead1bf72989914e2ec3cb73ac03e0d02223b6f`
  - `iot/f02c_read.py` = `bd49046c25428c68000b8a4a0eb7e54a4c84f573`
  - `iot/f03_contracts.py` = `2bec8ce4bc837b0aeeb58df3c9e477825e42a2b3`
  - `services/pump_simulation.py` = `c6fa63cf42435d188d53bb60ebf0f8a396b9c804`
  - `iot/f04_domain_reconciliation.py` = `239c048a875497b7d5ad54f37881a841d22a007a`
  - `services/persistence.py` = `2a8e6fbb61f18bd0d2e0c2edc4f96f9406a44c09`

## 1. Production Change (`iot/f03_clock.py`)

Eliminated SQLite lexical `trusted_high_water_utc <= ?` comparison in `admit()`:
1. Validated `now_utc` via `require_utc_instant(now_utc, name='now_utc')` before touching SQLite ordering.
2. Read `f03_ledger_meta WHERE component='f03_command_ledger'` via `fetchall()` and failed closed (`F03ClockError`) unless `len(rows) == 1`.
3. Validated non-`None` `current` via `isinstance(current, str)` + `require_utc_instant(current, name='trusted_high_water_utc')` and enforced `compare_instants(now_utc, current) >= 0` (zero-tolerance regression refusal; same-instant admission preserved, including `'...Z'` vs `'....000000Z'`).
4. Replaced lexical `<= ?` with compare-and-set (`UPDATE f03_ledger_meta SET trusted_high_water_utc=? WHERE component='f03_command_ledger' AND trusted_high_water_utc IS ?`, binding `(now_utc, current)`), enforced `cur.rowcount == 1`, and verified durable post-state inside the same connection/transaction (`len(after) == 1 and after[0][0] == now_utc`).
5. Preserved owned `BEGIN IMMEDIATE` transaction ownership model (`admit_outside_transaction` wraps `with transaction(conn):`; `admit` supports both `with transaction(conn):` callers and legacy autocommit callers inside `tests/test_f03_cp03_entry.py`).

## 2. Verification Results (CP01 Scope, Python 3.12.12 `/home/user/p1-runtime-d60r4a`)

| Suite | Pre-Fix Result | Post-Fix Result | JUnit Receipt |
|---|---|---|---|
| `tests/test_f03_d60_r5_high_water_controls.py` (`HW01`–`HW14`) | `9 failed, 12 passed` | `21/21 passed` | `junit-d60r5-high-water-baseline-failure.xml` -> `junit-d60r5-high-water-post-fix.xml` |
| `tests/test_f04_reuse_predicates.py` (A5/A6 Governance + Mutation Discriminators) | `2 failed, 8 passed` | `11/11 passed` | `junit-d60r5-a5-reuse-predicates-baseline-failure.xml` -> `junit-d60r5-a5-reuse-predicates-post-fix.xml` |
| `tests/test_f04_d60_r4_clock_discriminators.py` (`CLOCK01`–`CLOCK12`) | — | `18/18 passed` | `junit-d60r5-clock-discriminators.xml` |
| `tests/test_f03_cp03_entry.py` (F03 Entry Controls) | — | `68/68 passed` | `junit-d60r5-f03-cp03-entry.xml` |

## 3. A5 Pin Governance Amendment (`tests/test_f04_reuse_predicates.py`)

- Historical `A5_CP02_PINS`, `A5_CP03_D1_AMENDED_PINS`, `A5_CP03_OE_AMENDED_PINS`, `A5_D55_PROTECTED_UNCHANGED_ANCHORS`, and `A5_CP03_D55_AMENDED_PINS` are preserved verbatim.
- `A5_D60_R4_AMENDED_PINS` explicitly records `iot/f03_contracts.py` from `7276cc8e6e02c01c830c9f0b876b2679d9dd6794` (`prior_d55_blob`) to `2bec8ce4bc837b0aeeb58df3c9e477825e42a2b3` (`current_blob`), disjoint from `A5_PROTECTED_UNCHANGED_ANCHORS` (`iot/f01_contracts.py`, `iot/f02_ingest.py`, `iot/f02_sessions.py`) and `A5_CP03_D55_AMENDED_PINS`.
- Original test names `test_a5_relevant_blobs_are_unchanged_by_cp02` and `test_a5_basis_is_amended_only_where_cp03_d1_was_authorized` remain intact, supplemented by `test_a5_d60_r4_causal_discriminator_rejects_drift_on_amended_contract` proving 1-nibble drift or reversion to `7276cc8e...` fails closed.
- Note: CP01 establishes source + SQLite + A5 pin correctness only; F05 live runtime qualification (`A06` and impact-based runtime suites) runs in CP02–CP04 (`F05_ACCEPTED=FALSE` until Central decision).
