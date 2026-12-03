# CENTRAL-INTEGRATION CP01-B R4-R3-R1 — D3/D4 resolution + focused R4-A..D

CHECKPOINT=CENTRAL_CP01_B_R4_R3_R1_D3_D4_RESOLUTION
BRANCH=arena/b7904c38-agrisence
ENTRY_HEAD=423a7c2d8a33be5e72f2d0e7db10634804ca53e4
EXECUTION_HEAD=0a161995df6fff300486c3d9f9f20c824a1d5887 (tree 1cbe954daf88cc53feecaa989b8019a3aef684f6)

## STATUS

`READY_FOR_CENTRAL_REVIEW`

D3 corrected (my prior diagnosis was wrong, and is retracted rather than patched over). D4 resolved via
refined Option B with the original guard untouched. 12/12 mandatory causal controls pass. Both authorized
bounded R4-A cases pass end-to-end against the real application. R4-B, R4-C and R4-D each have measured
evidence rather than arguments.

`D4_POST_GATE_CREATION=PASS`
`D3_CHILD_TMPDIR=PASS` (behavior was already correct; the record was not)
`MANDATORY_CAUSAL_CONTROLS=12/12 PASS`
`r4a-same-day=PASS (exit 0, 1 passed, HTTP 200, post-state PASS)`
`r4a-midnight=PASS (exit 0, 1 passed, HTTP 200, post-state PASS)`
`R4_B_ISOLATION_COMPOSITION=MEASURED PASS`
`R4_C_CANDIDATE_PREFLIGHT=PASS 17/17`
`R4_D_EXECUTION_AUTHORITY=PASS 22/22`
`INTEGRATED_S4_ACCEPTANCE=NOT_SELF_AUTHORIZED`
`FRESH_S3=NOT_RUN` `FULL_REGRESSION=NOT_RUN` `S5=NOT_STARTED`
`MERGE=DONE` `DEPLOYMENT=NOT_AUTHORIZED`

## Frozen references

- `a3_db_guard.py` blob `12de0e0131c164354c3cb945f14add7907bc9cb0` — unchanged before and after; verified by
  `git hash-object` and independently by the control suite.
- Protected identities 126/126 PASS at the published head; frozen refs 8/8 unchanged.
- Native binaries 9/9 unchanged; package freeze 123 packages,
  `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`.
- Runtime reconstruction allowance remained **SPENT**; no runtime was rebuilt or relocated.

## What changed, and why each change was necessary

| File | Change | Necessity |
|---|---|---|
| `a3_run.py` | `allocate_assignment` no longer pre-creates the database; asserts an empty assignment and an absent target/sidecars. `build_environment` returns and logs distinct tmpdir roles. | Phase 1 of the contract; the pre-creation was the actual D4 defect. |
| `a3_launch.py` | New `create_assigned_database_after_gate()`; pytest branch creates after a real PASS with `O_CREAT\|O_EXCL\|O_NOFOLLOW` 0600 plus full identity/no-sidecar revalidation; verdict published on the state that `dispatch` serialises; **all state writes merge-preserving**. | Phase 3 of the contract, and the mechanism the plugin needs to reuse a verdict safely. |
| `a3_pytest_plugin.py` | Reuses the launcher's measured verdict under a strict record match; carries the **full** measured report; falls back to the real gate otherwise. | Without reuse, a legitimate PASS becomes a false `TARGET_OR_SIDECAR_ALREADY_EXISTS`. |
| `r4-r3-actual-corrective-execution/tests/test_actual_accounting.py` | Diagnostic query reads `configured_at` instead of the non-existent `updated_at`. | The accepted schema has no `updated_at` on that table; the value is recorded, never asserted. |

`database_isolation.py` and `pytest_db_isolation.py` were **not** modified — the legacy contract and the
point-9 ordering both already held.

## Failures found by execution (not by inspection), all fixed and re-verified

1. `main()` overwrote `A3_LAUNCH_STATE` with a reduced dict that omitted the verdict → reuse never fired.
2. The verdict lived on the local `state` while `dispatch()` republished the module `STATE` → that write
   erased the only reusable evidence.
3. Reuse synthesised a 3-key stub, so `post_state_extras` produced an empty `startup` block and the parent
   correctly rejected the run with `POST_STATE_STARTUP_INCOMPLETE`.
4. The R4-A diagnostic read a column the schema does not define.

Each of these was caught by the gates, not argued away. The merge-preserving invariant now has its own
structural control (`controls/d4-handoff-rehearsal.json`, 11 checks).

## Bounded R4-A results

| | same-day | midnight |
|---|---|---|
| enclosing exit | 0 | 0 |
| pytest | 1 passed | 1 passed |
| post-state / mandatory safety | PASS / all four PASS | PASS / all four PASS |
| HTTP workflow | 200 | 200 |
| physical actuation | false | false |
| advisory paths mutated DB | false | false |
| local day crosses midnight | false | **true** |
| daily vs cycle vs lifetime usage | equal | **0.1 vs 0.148 vs 0.148** |

The midnight case is the discriminating measurement: it separates daily-exact accounting from cycle and
lifetime accounting exactly at the boundary where a naive local-vs-UTC day collapse would hide the
difference.

## Non-reuse and non-replay

Every dispatch consumed a fresh, single-use nonce bound to the candidate head, tree, remote head, runtime
identity, protected snapshot, frozen-ref snapshot and native manifest. The previously consumed nonce was
never reused. The earlier failed assignment, its zero-length database and its failure record are preserved
untouched. Rejected attempts created no database (or, before the Phase-1 fix, the empty file that the guard
then rejected — recorded, not erased).

## Evidence

`docs/M3/central_integration/evidence/cp01-b/r4-r3-r1-d3-d4-resolution/`
- `README.md` — full narrative, including the D3 retraction
- `controls/` — 12-control harness + results, handoff rehearsal, guard probe, authority issuer
- `execution/` — both cases: wrapper log, exit code, post-state, isolation attestation
- `results/` — the two application-produced accounting artifacts
- `r4-b/`, `r4-c/`, `r4-d/` — per-area evidence
- `protected-before.json`, `protected-final.json`, `frozen-refs-final.json`, `runtime-reentry.json`
- `source/` — source diffs
- `SHA256SUMS` (29 files, 0 failures), `EVIDENCE-LEDGER.json`

## Honest limitations

- These are **focused R4-A measurements**, not integrated S4 acceptance. Scope is
  `ACTUAL_APPLICATION_DIAGNOSTIC_NOT_ACCEPTANCE`.
- Fresh S3 rerun and full regression were **not** run (not authorized); the historical 3,795/3,778/17
  figures remain the only S3 data.
- The midnight case crosses a day boundary for a **synthetic** farm identity using a private synthetic
  fixture; it does not assert anything about the owner's real farm.
- macOS/other-platform behavior is untouched by this work.
