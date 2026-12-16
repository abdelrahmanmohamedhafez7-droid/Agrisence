# D60-R5 Clock High-Water & A5 Pre-Fix Baseline Reproduction

- **Directive:** `DIRECTIVE 60-R5` (`DECISION_ID=F05_D60_R5_FINAL_BLOCKER_CLOSURE_01`)
- **Entry Head (`arena/803721a2-agrisence`):** `78d239631654f010f4ddd250fd37ec19942fdb62`
- **Entry Tree:** `6de1a8e3e43187486b62855f75c2cbc37c0a97b6`
- **Entry Parent:** `33a49dea34c7eb401682b7c9c24d3dd3d6c884b0`
- **Qualified Runtime Environment:** `/home/user/p1-runtime-d60r4a` (`Python 3.12.12`) + `/home/user/p1-broker-d60r4a` + `/home/user/p1-evidence-d60r4a` (`C13=1d3207178a95280b40c31096c029d9d68eb3dd9364a0b302509d5b66e659d2a0`)

## 1. Pre-Fix `iot/f03_clock.py` (`9c2bd55f12f0348df988307d95f1d9263859ac36`) SQLite Failure Evidence

On the exact entry commit `78d239631654f010f4ddd250fd37ec19942fdb62`, `iot/f03_clock.py:99-103` executed:

```sql
UPDATE f03_ledger_meta SET trusted_high_water_utc=?
WHERE component='f03_command_ledger'
AND (trusted_high_water_utc IS NULL OR trusted_high_water_utc <= ?)
```

In SQLite, `TEXT` comparison `<=` is lexical (`'.' = 0x2E < 'Z' = 0x5A`), so `'2026-12-11T12:00:08Z' <= '2026-12-11T12:00:08.500000Z'` evaluated **FALSE** (`rowcount = 0`), yet `admit()` ignored `rowcount` and returned `'2026-12-11T12:00:08.500000Z'` while leaving `trusted_high_water_utc` stuck at `'2026-12-11T12:00:08Z'`. Additionally, when `f03_ledger_meta` lacked the `'f03_command_ledger'` row (`len(rows) != 1`), `high_water()` returned `None` and the `UPDATE` silently matched `0` rows without failing closed.

- **Authentic Pre-Fix Control Receipt:** `junit-d60r5-high-water-baseline-failure.xml` (executed against detached checkout of `78d239631654f010f4ddd250fd37ec19942fdb62`, `iot/f03_clock.py` blob `9c2bd55f12f0348df988307d95f1d9263859ac36`)
- **Result:** `9 failed, 12 passed` (`21` collected tests across `HW01`–`HW14`)
- **Confirmed Baseline Failures:**
  - `test_HW02_whole_second_z_advances_to_fractional_same_second` (`trusted_high_water_utc` remained `'2026-12-11T12:00:08Z'` instead of `'2026-12-11T12:00:08.500000Z'`)
  - `test_HW03_quarter_second_refused_after_half_second_admitted` (failed to raise `F03ClockError`)
  - `test_HW05_equal_instant_is_admitted_safely` (high-water remained stuck at `'2026-12-11T12:00:08Z'` after advancing to `'2026-12-11T12:00:08.500000Z'`)
  - `test_HW06_microsecond_rollover_advances_correctly` (stuck at `'2027-01-01T00:00:00Z'` after `'2027-01-01T00:00:00.000001Z'`)
  - `test_HW08_failed_or_ignored_update_cannot_report_success` (`RAISE(IGNORE)` trigger caused `rowcount=0`, `admit()` failed to raise)
  - `test_HW10_reopened_sqlite_connection_observes_exact_committed_high_water` (reopened connection saw stale `'2026-12-11T12:00:08Z'`)
  - `test_HW11_concurrent_writers_cannot_lose_later_admitted_high_water` (reopened connection saw `'2026-12-11T12:00:08Z'` instead of `'2026-12-11T12:00:08.900000Z'`)
  - `test_HW13_absent_or_unexpected_ledger_metadata_row_fails_closed` (missing metadata row succeeded instead of raising `F03ClockError`)
  - `test_HW14_stop_expiry_replay_and_outbox_enforce_monotone_contract_after_subsecond_advance` (high-water remained `'2026-12-11T12:00:08Z'`)

## 2. Pre-Fix A5 Pin Tripwire Failure Evidence (`tests/test_f04_reuse_predicates.py` `50c90b92125e1b6334ce710a18d140e70f980dd3`)

- **Pre-Fix A5 Receipt:** `junit-d60r5-a5-reuse-predicates-baseline-failure.xml` (complementing D60-R4 `junit-d60r4-impact-a5-reuse-predicates.xml`)
- **Result:** `2 failed, 8 passed` (`10` collected tests)
- **Confirmed Baseline Failures:**
  - `test_a5_relevant_blobs_are_unchanged_by_cp02`: `iot/f03_contracts.py` blob `2bec8ce4bc837b0aeeb58df3c9e477825e42a2b3 != 7276cc8e6e02c01c830c9f0b876b2679d9dd6794`
  - `test_a5_basis_is_amended_only_where_cp03_d1_was_authorized`: same exact full-SHA mismatch on `iot/f03_contracts.py`.
