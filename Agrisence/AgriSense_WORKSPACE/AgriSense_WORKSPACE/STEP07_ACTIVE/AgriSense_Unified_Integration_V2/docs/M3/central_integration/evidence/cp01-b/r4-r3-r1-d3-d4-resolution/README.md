# CP01-B R4-R3-R1 — D3/D4 resolution and bounded R4-A execution

CHECKPOINT=`CENTRAL_CP01_B_R4_R3_R1_D3_D4_RESOLUTION`
ENTRY_HEAD=`423a7c2d8a33be5e72f2d0e7db10634804ca53e4`
EXECUTION_HEAD=`0a161995df6fff300486c3d9f9f20c824a1d5887` (tree `1cbe954daf88cc53feecaa989b8019a3aef684f6`)

## Correction of my own prior report — D3 was misdiagnosed

The previous packet reported a "TMPDIR contradiction". **That diagnosis was wrong**, and this checkpoint
corrects it rather than building on it:

| Claim in the previous packet | Actual measured behaviour |
|---|---|
| "`tempfile` created `<A3>/tmp/a3-tmp`" | False. `ensure_tmpdir` calls `validate_literal_dir`, i.e. `os.mkdir` on the literal path. `/tmp/a3-tmp` **was** created (0700, uid 1001), one second before the guard ran. `<A3>/tmp/a3-tmp` never existed. |
| "child TMPDIR is `<A3>/tmp/a3-tmp`, not below the isolation root" | False. `build_environment` sets `TMPDIR` to `<A3>/tmp/pytest-<run_id>`; `isolation_root` is `<attempt_root>`, so the child TMPDIR **is** below it. The directory existed. |

The real defect was narrower: `A3_TMPDIR` (the runtime-prerequisite path, fixed at `/tmp/a3-tmp`) was not
exported to the child, and the wrapper logged only the prerequisite path under the key `tmpdir`, making two
genuinely different paths look like one contradictory path. **No directory was ever created in the wrong place.**

**Correction applied** (`a3_run.py`): both roles are exported and logged separately — `A3_TMPDIR` /
`A3_PREREQUISITE_TMPDIR` = `/tmp/a3-tmp`, `TMPDIR` / `A3_CHILD_TMPDIR` = the per-run child directory — plus a
`tmpdir_roles` block recording the child's mode, owner, isolation-root containment and separateness from the
assignment and post-state. **No path any process uses changed.** A pre-existing unsafe `/tmp/a3-tmp` is still
rejected, never repaired; nothing is chmod-ed, emptied or taken over.

## D4 — refined Option B, as implemented

| Phase | Where | What happens |
|---|---|---|
| 1 | `a3_run.allocate_assignment` | Allocates only the private assignment directory; asserts it is empty and that target + sidecars are absent. **Pre-creation removed.** |
| 2 | `a3_launch.main` → `a3_bootstrap` | Unmodified suppressed startup, controlled site activation, tripwire, and the **original unmodified guard**, whose real verdict is required. |
| 3 | `a3_launch.create_assigned_database_after_gate` | Runs **only** on a real `A3_DB_GUARD=PASS`; re-validates assignment + canonical target; requires emptiness; refuses to remove anything; creates with `O_CREAT\|O_EXCL\|O_NOFOLLOW` at 0600; verifies regular file, owner, strict mode, zero length, nlink 1, and inode identity afterwards. |
| 4 | `a3_launch.dispatch` | Installs the existing SQLite audit hook **after** creation and **before** `import pytest`. |
| 5 | plugin → application | Plugin proves the hook is active before importing `api.app`; A3 post-state and isolation reporting unchanged. |

`a3_db_guard.py` blob is `12de0e0131c164354c3cb945f14add7907bc9cb0` **before and after** (verified by the control
suite and `git hash-object`). No controlled-restart token was created or used.

### The plugin reuse, and why it is fail-closed

`a3_pytest_plugin` also runs the gate at import. After a legitimate post-gate creation the target is present, so
re-running the absence gate would convert a real PASS into a false failure. The plugin reuses the launcher's
already-measured result **only** when: `A3_LAUNCH_STATE` parses; `gate.A3_DB_GUARD == "PASS"`;
`post_gate_exclusive_creation.created_after_guard is True`; the created path equals `AGRISENSE_DB_PATH`; the owner
equals the current uid; and the target's parent equals `A3_LANE_PROCESS_DIR`. Otherwise it executes the real gate.
The record cannot be fabricated by a caller — the launcher writes it itself after the guard returned PASS.

**Three defects in my own first implementation were found by execution, not by inspection**, and each is fixed:

1. `main()` overwrote `A3_LAUNCH_STATE` with a reduced dict that omitted the verdict → reuse never fired, the
   plugin re-ran the absence gate against the new file and reported a false `TARGET_OR_SIDECAR_ALREADY_EXISTS`.
2. The verdict lived on the local `state` dict while `dispatch()` republished the module `STATE` → that write
   erased the only evidence the plugin is allowed to rely on.
3. Reuse synthesised a 3-key stub report, so `post_state_extras` derived an empty `startup` block and the parent
   correctly rejected the run with `POST_STATE_STARTUP_INCOMPLETE`. Fixed by carrying the **full measured report**
   (`gate_report_full`) verbatim.

All four `A3_LAUNCH_STATE` writes are now merge-preserving; the single exception is `main()`'s first publication,
which legitimately *establishes* the record. `controls/d4-handoff-rehearsal.json` proves this structurally and
proves the near-misses (fail verdict, missing record, wrong path/owner/parent) all fall through to the real gate.

## Mandatory causal controls — 12/12 PASS

Run on the qualified runtime interpreter (3.12.12) with `-E -s -S -B`, against the committed sources, with the
frozen guard imported read-only. No application module imported; no owner database touched.

| # | Control | Result |
|---|---|---|
| 1 | Fresh assignment, absent target and sidecars, real guard PASS | PASS |
| 2 | Guard passes **before** exclusive creation (target absent when the gate ran) | PASS |
| 3 | Exclusive creation of the exact assigned file; second create refused | PASS |
| 4 | Pre-existing target rejected by the original guard; file not removed | PASS |
| 5 | Intruder appearing between gate and create refused | PASS |
| 6 | Symlink, sidecar, hard-link and ownership violations all rejected | PASS |
| 7 | Correct child TMPDIR / isolation-root correlation | PASS |
| 8 | Escaping, missing and world-readable TMPDIR all refused | PASS |
| 9 | SQLite guard installed before application import (structural, per executing unit) | PASS |
| 10 | Legacy standalone isolation requirements preserved | PASS |
| 11 | Failure prevents downstream dispatch (no target created after rejection) | PASS |
| 12 | No fabricated gate reuse without a launcher creation record | PASS |

Plus the 11-check handoff rehearsal (`controls/d4-handoff-rehearsal.json`): PASS.

## Bounded R4-A execution — both authorized cases PASS

Both cases ran through the full chain: fresh assignment → real guard PASS with target absent → exclusive
post-gate creation (0600, 0 bytes, nlink 1, inode verified) → SQLite audit hook → plugin gate reuse → `api.app`
import → pytest → application-served HTTP 200 → mandatory post-state PASS. Distinct nonces, distinct assignments.

| | `r4a-same-day` | `r4a-midnight` |
|---|---|---|
| wrapper exit | **0** | **0** |
| pytest | 1 passed | 1 passed |
| post-state | PASS | PASS |
| mandatory safety | gate PASS / launch SUPPRESSED_OK / startup PASS / tripwire EMPTY | identical |
| app DB binding | `matches: true`, single `main` entry = assigned DB | identical |
| HTTP workflow | 200 | 200 |
| physical actuation | **false** | **false** |
| advisory paths mutated DB | **false** | **false** |
| trusted local day crosses midnight | false | **true** (`148 ml` on the 3rd, evaluation on the 4th) |
| daily / cycle / lifetime usage | all equal (no crossing) | **0.1 vs 0.148 vs 0.148** |
| persisted operations / events | 2 / 10 | 2 / 10 |

The midnight case is the discriminating one: it separates daily-exact (0.1) from cycle and lifetime (0.148) usage
exactly where a naive local-vs-UTC day boundary would collapse them, which is precisely the R4-A accounting
question this case exists to ask.

## One correction to previously published test tooling

The R4-A test's `_persisted` diagnostic read `updated_at` from `pump_simulation_policies`. That column does not
exist in the accepted schema (`services/persistence.py` declares `configured_at`; `updated_at` belongs to other
tables), so the run failed on the *diagnostic* query before reaching any accounting assertion. The value is
recorded, never asserted, so the fix is to read the column the application actually writes — no assertion or
acceptance threshold was weakened, and no application code was changed.

## R4-B — isolation composition (measured, not argued)

Both runs produced an A3 isolation attestation (`r4-b/*-isolation-attestation.json`, schema
`cp01b-r4-a3-isolation-attestation-v1`, `status: PASS`) that answers R4-B's questions directly:

| R4-B requirement | Measured value (both runs) |
|---|---|
| A3 is the sole allocator | `allocator: A3_ONLY` |
| helper actually imported and activated in the child | `audit_hook_installed: true` |
| app, env, store and PRAGMA agree on one database | `application_db_path == assigned_database_path == environment_database_path == store_db_path == pragma_main_path` |
| `PRAGMA database_list` has one `main` entry, the assigned DB | single entry, matching path |
| no second allocator / misspelled variable | `misspelled_variable_present: false` |
| assignment vs runtime vs report correlation | `assignment_id`, `run_id`, `pid`, `ppid`, `uid`, `executable_sha256` all recorded |
| child TMPDIR distinct, private, under the isolation root | `pytest_tmpdir: <a3_root>/tmp/pytest-<run_id>` |
| report written before A3 post-state | isolation report written at session finish, post-state references the same run |

The immutable fixture handling is also enforced end-to-end: the test re-hashes the private timezone
fixture and aborts if it no longer matches the A3 preflight pin (`AGRISENSE_FARM_LOCATIONS_SHA256`).

## R4-C — candidate strict preflight: PASS 17/17

`r4-c/r4c-candidate-preflight.json`. A **candidate-specific** preflight was written rather than
reusing the historical A1 audit entrypoint, which assumes A1's exact runtime-root/cache layout.
It measures the current private root and binds every fact to the candidate: clean source inventory,
candidate head/tree, owner-only canonical root plus `a3-runtime`, `db-assignments`, `tmp` and
`evidence` (0700, real directory, not a symlink, realpath == literal), required cache/home present,
protected default DB **absent**, interpreter `3.12.12 / OpenSSL 3.0.20 / SQLite 3.50.4 / zlib 1.3.1`,
9/9 native pins matching, build tools present, frozen guard blob unchanged, exactly one
assignment-creation primitive in exactly one runtime module, and every existing assignment consumed
exactly once. No A1 path, cache marker or audit internal was fabricated.

## R4-D — execution authority and exit chain: PASS 22/22

`r4-d/r4d-exit-authority.json`. For both runs, the **observed enclosing exit** equals the parent's
`overall_status` (0/0), child status 0, mandatory post-state PASS, artifacts bound to the execution
commit `0a16199`/tree `1cbe954d`, attempt id and nonce recorded and distinct from the assignment,
no physical actuation, advisory paths left the DB unchanged, and store/assignment/report paths agree.
The two runs used **distinct** assignments.

The fail-closed property was then verified against the **real launcher executable**: a missing target
script must exit nonzero, and it does. Late commits were confirmed to be evidence-only — the audit
asserts that the execution commit is an ancestor of the published head and that **no non-evidence
file changed after execution**, so the published code is byte-identical to what actually ran.

## Boundary

Scope is `ACTUAL_APPLICATION_DIAGNOSTIC_NOT_ACCEPTANCE`. These are focused R4-A measurements, not integrated S4
acceptance. No merge, no deployment, no protected DB migration, no scientific artifact modification, no physical
actuation. Fresh S3 rerun and full regression were **not** run (not authorized). S5 `NOT_STARTED`.
