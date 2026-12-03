# R4 application dispatch — exact integration blocker (fail-closed, preserved)

RUN_AT=`609e014e5cc0ab3384c0459c3b099741930d480d` / `528b75a72b23ae5049c0e2b80b1f5c36989f8ea3`
STAGE_ATTEMPTED=`r4a-same-day` (first, and only, bounded case attempted)
OUTER_OBSERVED_EXIT=`3`
APPLICATION_IMPORT_REACHED=`NO`
DATABASE_MUTATION=`NONE_BY_GUARD`
TESTS_COLLECTED=`0`

## What happened

The A3 bounded preflight **passed in full**: candidate clean and correctly bound, native identity re-measured,
live 123-entry freeze equal to the approved pin, `pip check` clean, runtime versions correct, one-use nonce
consumed atomically, timezone fixture validated. The wrapper then launched the suppressed child, and the
**frozen A3 pre-import guard rejected the launch before any application module was imported**:

```
A3_DB_GUARD              FAIL
REASON                   TARGET_OR_SIDECAR_ALREADY_EXISTS
APPLICATION_IMPORT_REACHED  NO
DATABASE_MUTATION        NONE_BY_GUARD
```

This is the guard behaving exactly as designed. It is not a runtime failure, not an accounting result, and
not evidence that the application is broken.

## Why it is a hard contradiction, not a transient error

| Component | Status | Requirement for first launch |
|---|---|---|
| `parallel_a3/a3_run.py` (adopted) | adopted in `25224b0`, **authorized** | pre-creates `<assignment>/state.sqlite3` with `O_CREAT\|O_EXCL`, owner-only, before child launch (`allocate_assignment`, line ~305) |
| `f02_b3_2_runtime/database_isolation.py` (adopted) | adopted in `25224b0`, **authorized** | `validate_a3_assignment(pre_import=True)` requires `state.sqlite3` to **already exist**, owner-only, with **no sidecars** |
| `parallel_a3/a3_db_guard.py` (frozen) | **not** in the authorized four-file inventory | section H iterates `sidecars(db_path)` — target *and* `-wal/-shm/-journal` — and fails with `TARGET_OR_SIDECAR_ALREADY_EXISTS` if **any** is present |

The only escape in the guard is an explicitly authorized *controlled restart*, which requires
`A3_CONTROLLED_RESTART=1` plus a single-use token under `<A3_ROOT>/tmp/restart-tokens/<assignment>` written by
the owning A3 process for **that same assignment**. A first launch is not a controlled restart, and producing
that token by hand would be fabricating authorization. It was not used.

Container order does not help: `a3_launch.dispatch()` installs the Central isolation guard — which needs the
pre-created database — *before* pytest loads `a3_pytest_plugin`, which runs the A3 pre-import guard — which
demands the database be absent. Either order contradicts the other.

**Therefore every bounded case, and every `pytest`/`script`/`server` mode, is blocked at the same gate.** No
combination of the currently authorized files can satisfy both contracts; the contradiction is between the
adopted wrapper + adopted helper on one side and the frozen guard on the other.

## What is *not* the cause

Ruled out by direct measurement, in this order, before the dispatch attempt:

1. Runtime — build exit 0, native linkage, suppressed startup, venv prefix, single exact `.pth`, dependency
   activation, `pip check`, exact 123-entry freeze, glvnd 1.6.0, `runtime.sh --preflight` all PASS.
2. Candidate hygiene — clean worktree, correct branch/origin, published HEAD equal to local HEAD.
3. Protected state — 126/126 protected paths unchanged; default DB and all sidecars absent.
4. Frozen refs — 8/8 exact refs match; moving A7 execution ref never queried.
5. Attempt layout — owner-only roots, correct modes, no symlinks, timezone fixtures `0400` and schema-valid.
6. Two genuine defects found and fixed *before* dispatch (both candidate-bound, both published):
   - `a3_run.bounded_r4_preflight` resolved native files through `attempt_root/a3-runtime/runtime/...`, which
     duplicated the `runtime/` component. Corrected to `a3_root / rel`. Until fixed, the preflight itself could
     never pass.
   - the allowlisted R4-A module imports reviewed helpers from `<backend>/tests`, which the launcher's
     constrained `sys.path` does not include. Added an explicit, fail-closed resolution that derives the
     backend root from the measured `sys.path` (never from an environment variable).

## What a resolution requires

Exactly one of the following, and all of them need Central to decide — none is within the current authorization:

- **A.** Add `parallel_a3/a3_db_guard.py` to the authorized source inventory and relax section H so the
  A3-owned, owner-only, sidecar-free pre-created `state.sqlite3` is accepted on first launch. This is the
  smallest change and preserves the adopted design, but it edits a file explicitly outside the four authorized.
- **B.** Revert the pre-creation contract: change `a3_run.py` to *not* pre-create, and change
  `database_isolation.py` to accept an absent database on first launch and bind only after the application
  creates it. Both files are authorized, but this rewrites the isolation semantics Central reviewed.
- **C.** Central authorizes dispatch through the existing controlled-restart contract with an explicit,
  assignment-bound token. This is the only option that changes no source, and it converts "first launch" into a
  formally declared restart.

Until Central chooses, the correct state of this checkpoint is **fail-closed**: no application code imported,
no database created or mutated, no test collected, no actuation.

## Preserved evidence

`execution/r4a-same-day-attempt-1/` holds the byte-exact `wrapper.log` (all three JSON lines), the actual
`wrapper.exit` file, the case id and the correlation label. The `outer_observed_exit` field in `result.json`
is the exit of the trusted enclosing shell process, not a value read from any child-written file.
