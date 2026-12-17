# CP03 Transaction and Rollback Policy

**Checkpoint:** `P5_CP03_STORAGE_AND_MIGRATIONS`
**Classification:** `PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_MIGRATION`
**Tested executable:** `9a3574907d6f5fbda2b65970f023cbfa4ec754b6` (tree `95f3f059d37357d9da7cc6c2de8ebb1f422481c1`)
**Modules:** `cp03_migration.py`, `cp03_controls.py`
**Evidence:** `evidence/CP03/15_controls.json`, `13_migration_cases.json`

## 1. Transaction ownership policy

`TRANSACTION_POLICY = begin_immediate_single_transaction_rollback_on_failure`.

- The migration owns exactly **one** `BEGIN IMMEDIATE` transaction. Every DDL,
  DML, index/trigger/view creation, membership rebuild and the version/marker
  write occur inside it.
- `require_strict_connection` enforces `PRAGMA foreign_keys=ON` before any write.
- On any error (fault injection, constraint violation, conservation failure,
  incompatibility) the transaction is rolled back: original schema identity,
  version marker, row data and histories are restored; no residual candidate
  objects; no partially advanced version marker. (Full rollback is proven by
  `cp03_controls`, the fault points in `CP03_MIGRATION_CONTRACT.md`, and the
  C03-R1 correction controls.)
- **C03-R1 correction (pre-commit conservation gate):** the BEFORE snapshot,
  apply, exact destination validation, authoritative AFTER snapshot and
  semantic conservation all run inside the SAME owned write transaction; COMMIT
  occurs only after conservation passes. A conservation failure raises typed
  `ConservationError` and rolls back the whole transaction; a verifier exception
  rolls back and propagates; `verify_conservation` cannot be disabled. No
  competing writer can alter the authoritative snapshot between validation and
  COMMIT (write lock held). Evidence
  `evidence/CP03-correction/03_corrected_behavior.json`.
- An idle/stale writer that commits before the migration lock is observed; a
  writer holding the lock is waited on deterministically (no sleep-only logic).
  A rejected transaction leaves no partial state, version advance, history
  rewrite, false audit, or resurrected authority.

## 2. Deterministic concurrency and crash controls (10/10 passed)

All concurrency uses `threading.Barrier` + separate connections with
deterministic ordering; no sleep races.

| Control | What it proves | Result |
|---|---|---|
| `competing_identity_insertions` | Two connections racing to insert the same unique active identity: exactly **one** commits and **one** is refused by `IntegrityError`; final active row count = 1. | passed |
| `competing_migrators_race` | Two migrators race on one subject: outcomes `migrated` + `already_applied`; `wrote` flags `[true, false]`; one reconciliation row; `user_version=2`; no error. | passed |
| `competing_writer_holds_lock` | A competing writer holds the write lock; the migration blocks then proceeds (`blocked_on_writer_lock=True`), candidate objects present, competing row conserved. | passed |
| `competing_writer_rollback` | A competing writer's transaction rolls back; the rolled-back row is absent (`rolled_back_row_absent=True`), outcome migrated. | passed |
| `concurrent_conflicting_updates` | Two connections do conflicting read-modify-write on the same row: final = initial + 2 (`10 → 12`), observed `[10, 11]`, **no lost update**. | passed |
| `constraint_failure_rollback` | A valid record + history write is followed by an FK-violating write; the entire transaction rolls back (`earlier_valid_write_rolled_back=True`), state unchanged. | passed |
| `crash_rollback_<family>` × 4 | Fault injected **after real intermediate modification** in a child process (`fail_at` per family); the child aborts (`returncode 77`), the WAL database is `integrity_ok`, logical state identical and DB sha256 identical to pre-migration; `stayed_unmigrated=True`; a subsequent real migration proceeds to `migrated`. | passed ×4 |

Crash-rollback families and injected fault points:

- cp02: `after_unique_indexes`
- f02: `after_marker`
- f03: `after_views`
- greenhouse: `after_reconciliation_copy`

**Crash-durability honesty.** A separate child process is used so the container
closes its connection abortively on exit (an abortive close, with a WAL journal,
leaves the interrupted transaction uncommitted rather than falsely claiming
process-crash durability from an ordinary in-process exception). This is a
bounded, deterministic recovery proof, not a hardware power-loss proof.

## 3. Fault atomicity (in-process)

`migrate(conn, fail_at=<point>)` raises `FaultInjectedError` at each of the 17
family fault points (`FAULT_POINTS`) **after** real intermediate modification.
Rollback restores the original state; verified by `test_cp03_constraints.py`
and the crash controls above. No partially advanced marker, no residual object.

## 4. Subsequent invocation after recovery

After any injected fault or crash rollback, a subsequent clean `migrate()`
succeeds (`post_crash_migrate_outcome = migrated`) — proving recovery is safe,
not merely that the failure rolled back.

## 5. Idempotence and repeat invocation

A second `migrate()` on an already-migrated destination returns
`already_applied`, `wrote=False`, validates the destination, and leaves logical
state unchanged. **C03-R3 correction:** classification and validation run in
one coherent snapshot (a deferred read snapshot when idle; a complete validation
before COMMIT under an owned write lock). The 4 family cases and the
competing-migrator race both confirm idempotence (evidence
`18_conservation_and_idempotence.json`; correction `03_corrected_behavior.json`).

## 6. Non-claims

These controls are bounded synthetic proofs on disposable `/tmp` subjects. They
are not production concurrency certification, not a backup/restore policy, and
not a claim of process-crash/hardware durability beyond the abortive-close WAL
recovery demonstrated. `B23_SPECIFIC_NEGATIVE_CAUSE` remains `NOT_ESTABLISHED`
and `A6_INT_01` remains `OPEN_BLOCKING_APPLICABLE_REUSE`.
