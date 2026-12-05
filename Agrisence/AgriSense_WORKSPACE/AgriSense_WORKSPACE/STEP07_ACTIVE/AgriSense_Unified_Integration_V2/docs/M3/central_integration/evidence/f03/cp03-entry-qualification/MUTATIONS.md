# CP03 Package A — mutation register

Three results, kept separate. The first is historical and is not revised.

## 1. CP02 record — unchanged

**11 KILLED / 1 SURVIVED.** The survivor was R15, the `_cmp` expiry comparison inside
`pending_commands()`. The CP02 packet reports it as a survivor; CP03 does not rewrite that.

## 2. CP03 sweep against the 40-control entry suite — 9 KILLED / 2 SURVIVED

Each mutation is one predicate, restored immediately after, re-measured by a script that
fails loudly on a missing anchor (`NO ANCHOR` is printed rather than counted as a kill).

| # | Mutation | Predicate | Result |
|---|---|---|---|
| M1 | `owner != claim.owner_token` → `if False` | ownership verified before send | KILLED |
| M2 | `state != 'CLAIMED'` → `if False` | attempt still claimable | KILLED |
| M3 | `reserved_at is not None` guard removed | duplicate reservation | KILLED |
| M4 | `sent_at is not None` guard removed | already-sent duplicate | **SURVIVED** |
| M5 | dispatch-time expiry → `if False` | expiry at send | KILLED |
| M6 | inbox revalidation → `if False` | authority from clock, not stored row | KILLED |
| M7 | `reason not in SAFE_RETRY_REASONS` → `if False` | retry eligibility by reason | KILLED |
| M8 | `reserved_at`-and-not-safe clause removed | retry of possibly-sent attempt | **SURVIVED** |
| M9 | `mode=rw` → `mode=rwc` | non-creating reopen | KILLED |
| M10 | `actual != expected_identity` → `if False` | `dev:ino` assignment identity | KILLED |
| M11 | `datetime(...)` → integer concatenation | calendar validity | KILLED |

### M4 — subsumed by ordering, not a gap

`sent_at_utc` is only ever written by the post-send update, which requires
`state='CLAIMED'`; the reservation write (step 6) sets `reserved_at_utc` in the same
transaction and is a precondition of reaching the adapter at all. Measured: no row can
exist with `sent_at_utc IS NOT NULL AND reserved_at_utc IS NULL` (0 rows post-dispatch).
Because M3's `reserved_at` guard runs first and fires, M4 is unreachable while M3 is
present. It is retained as a second line that would matter if the ordering ever changed —
defence in depth, **not** a discriminated predicate, and not counted as a kill.

### M8 — subsumed by the reason check, not counted as a kill

For any attempt reaching `retry_attempt` in a retryable state, `failure_reason` is
`TRANSPORT_REFUSED`, which is in `SAFE_RETRY_REASONS`. So
`reserved_at is not None and reason in SAFE_RETRY_REASONS` is exactly the legitimate retry
case and the clause cannot fire there. The reason check (M7) already refuses every unsafe
case. Also defence in depth, also not counted.

### R15 is now a kill, by reachability rather than deletion

CP02 called the `pending_commands()` expiry check unreachable. That was true of the path
CP02 exercised — after `reconcile()` the command is `REFUSED` — and false in general: a
caller that enumerates work *without* reconciling first passes through it. The new control
exercises that supported path. **No safeguard was deleted to convert a survivor into a
kill**, and the CP02 row stays at 11/1.

## 3. A defect this sweep found in CP03's own work

M9 originally **survived**, and chasing why exposed a real problem: `open_existing` still
began with `if not path.exists()`, the very check-then-act that A04 exists to remove. The
`mode=rw` guarantee was present but shadowed by its own pre-check, so removing `mode=rw`
changed nothing observable.

Fixed by deleting the pre-check and deriving the refusal from the open itself (catch
`sqlite3.OperationalError` and re-raise as `F03SchemaError`). A new control proves the
refusal comes from the open and not from a look before it: it patches `Path.exists` to
report `True` for a ledger that is not there. A pre-check waves that through; `mode=rw`
still refuses. M9 is killed against the 40-control suite.

This is recorded because the surviving mutation is what surfaced it. The count went
9 KILLED / 2 SURVIVED only after the fix; before it, the same sweep read 8 KILLED / 3.
