# CP02 Revocation and Transaction Linearization Policy

**Classification:** `PROPOSED_BOUNDED_CANDIDATE`. Disposable fixture only.
**Tested executable:** `97954ad38b77f19abf336ec458cab128b3e49405`.

## Policy

1. **Decision + mutation share one transaction.** A protected mutation
   (`op_update`, `op_delete`) runs its authorization re-read and its write in
   ONE `BEGIN IMMEDIATE` transaction on ONE SQLite connection. There is no
   cached permission between decision and write.

2. **Revocation is a committed write on its own connection.** A membership,
   role, or device-grant revocation executes `BEGIN IMMEDIATE … COMMIT` on a
   separate connection. Its effect is linearized at its COMMIT.

3. **Ordering consequences.**
   - Revocation COMMIT **before** the operation's write lock is acquired → the
     operation's in-transaction re-read sees the revoked state and the
     operation is DENIED (no stale authorization).
   - Revocation requested **while** the operation holds the write lock → the
     revocation cannot commit until the operation commits. The operation is
     linearized **before** the revocation and is allowed; the very next
     operation is DENIED. This follows from SQLite single-writer serialization.

4. **No sleep-based races.** Concurrency controls use `threading.Event`
   barriers and separate connections to force exact interleavings.

5. **Out of scope.** CP02 does not alter the F02 lease epoch and does not solve
   F04 ACTIVE recovery. Concurrency claims are bounded to the SQLite single-writer
   model on the disposable fixture; no cross-process coordinator is claimed.

## Deterministic controls (`test_cp02_revocation_controls.py`)

| Control | Method | Expected ordering/result |
|---|---|---|
| `revocation_at_operation_time_and_restart` | revoke on separate connection; read immediately; close+reopen | DENY before restart and after reopen |
| `revocation_before_linearization` | revoker takes write lock, sets `writer_locked`, commits, sets `writer_committed`; operation starts only after commit | operation DENIED (`DENY_MEMBERSHIP_REVOKED`) |
| `in_flight_revocation_after_linearization` | operation in `BEGIN IMMEDIATE`; hook launches revoker which blocks on write lock; operation commits; revoker commits | operation ALLOWED; next operation DENIED |
| `role_downgrade_invalidates` | downgrade owner→viewer; update | write DENIED (`DENY_ROLE_LACKS_PERMISSION`) |
| `unrelated_tenant_unaffected` | revoke tenant-a user; tenant-b owner reads | tenant-a DENIED, tenant-b ALLOWED |
| `device_grant_revocation` | revoke device grant; nested lookup | DENY (`DENY_DEVICE_GRANT_REVOKED`) |

## Linearization statement

For any operation O and revocation R: exactly one of (a) R commits before O's
write lock (O denied) or (b) O commits before R (O allowed, subsequent O' denied).
No interleaving yields a stale-authorized write after a committed revocation.
