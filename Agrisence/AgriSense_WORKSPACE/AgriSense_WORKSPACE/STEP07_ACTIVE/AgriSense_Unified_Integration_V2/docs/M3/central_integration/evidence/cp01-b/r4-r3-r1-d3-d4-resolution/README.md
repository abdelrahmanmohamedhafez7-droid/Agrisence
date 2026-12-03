# CP01-B R4-R3-R1 — D3/D4 resolution

CHECKPOINT=`CENTRAL_CP01_B_R4_R3_R1_D3_D4_RESOLUTION`
ENTRY_HEAD=`423a7c2d8a33be5e72f2d0e7db10634804ca53e4` (verified: tree `04dc1d5ddba84d1117290700b0c41a2755218437`, parent `609e014e5cc0ab3384c0459c3b099741930d480d`, ahead 4, 59 changed paths)

## Correction of my own prior report — D3 was misdiagnosed

The previous packet reported a "TMPDIR contradiction" (D3) claiming that `<A3>/tmp/a3-tmp` was created while
`/tmp/a3-tmp` was not, and that the child could not satisfy `database_isolation`. **That diagnosis was wrong**,
and this checkpoint corrects it rather than building on it:

| Claim in the previous packet | Actual measured behaviour |
|---|---|
| "`tempfile` created `<A3>/tmp/a3-tmp`" | False. `ensure_tmpdir` uses `validate_literal_dir`, which calls `os.mkdir` on the literal path. `/tmp/a3-tmp` **was** created (mode 0700, uid 1001, mtime 18:05:52, one second before the guard ran). `<A3>/tmp/a3-tmp` never existed. |
| "child TMPDIR is `<A3>/tmp/a3-tmp`, not below the isolation root" | False. `build_environment` sets `TMPDIR` to `child_tmpdir = <A3>/tmp/pytest-<run_id>`; `isolation_root` is `<attempt_root>`, so the child TMPDIR is below it. The per-run directory exists on disk. |

The real defect was narrower: `A3_TMPDIR` (the historical runtime-prerequisite path, fixed at `/tmp/a3-tmp`) was
not exported into the child environment, and the wrapper logged only the prerequisite path under the key
`tmpdir`, which made two genuinely different paths look like one contradictory path. No directory was ever
created in the wrong place.

**D3 correction applied** (`a3_run.py`): both roles are now recorded and exported separately —
`A3_TMPDIR`/`A3_PREREQUISITE_TMPDIR` = `/tmp/a3-tmp`, `TMPDIR`/`A3_CHILD_TMPDIR` = the per-run child directory —
and the wrapper logs a `tmpdir_roles` block with the child's mode, owner, isolation-root containment, and
separateness from the assignment and post-state. **No path any process uses was changed.** A pre-existing unsafe
`/tmp/a3-tmp` is still rejected rather than repaired, and nothing is chmod-ed, emptied or taken over.

## D4 — refined Option B

Central's decision is implemented exactly: keep the frozen first-launch absence contract, and move exclusive
database creation to the correct post-gate, pre-application phase.

| Phase | Where | What happens |
|---|---|---|
| 1 | `a3_run.allocate_assignment` | Allocates only the private assignment directory. Explicitly asserts the directory is empty and the target plus all sidecars are absent. **Pre-creation removed.** |
| 2 | `a3_launch.main` → `a3_bootstrap` | Unmodified suppressed startup, controlled site activation, tripwire, and the **original unmodified guard**. Its real verdict is required. |
| 3 | `a3_launch.create_assigned_database_after_gate` | Runs **only** on a real `A3_DB_GUARD=PASS`, re-validates the assignment and canonical target, requires emptiness, refuses to remove anything, and creates with `O_CREAT\|O_EXCL\|O_NOFOLLOW` at 0600. Verifies regular file, owner, strict 0600, zero length, single hard link, and that the inode afterwards is the one it created. |
| 4 | `a3_launch.dispatch` | Installs the existing SQLite audit hook **after** creation and **before** `import pytest`. |
| 5 | plugin → application | The plugin proves the hook is active before importing `api.app`; A3 post-state and isolation reporting are unchanged. |

`a3_db_guard.py` blob is `12de0e0131c164354c3cb945f14add7907bc9cb0` **before and after** — verified in the control
suite and by `git hash-object`. No controlled-restart token was created or used.

### Why the plugin needed a change, and how it stays fail-closed

`a3_pytest_plugin` runs the gate again at module import. After a legitimate post-gate creation the target is
present, so re-running the absence gate would convert a real PASS into a false failure. The plugin now reuses the
launcher's already-measured result **only** when all of these hold: `A3_LAUNCH_STATE` parses, it carries
`gate.A3_DB_GUARD == "PASS"`, `post_gate_exclusive_creation.created_after_guard is True`, the created path equals
`AGRISENSE_DB_PATH`, the owner equals the current uid, and the target's parent equals `A3_LANE_PROCESS_DIR`.
Otherwise it falls back to executing the real gate. A caller cannot fabricate the record, because the record is
written by the launcher itself after the guard returned PASS.

## Mandatory causal controls — 12/12 PASS

Run on the qualified runtime interpreter (`3.12.12`) with `-E -s -S -B`, against the committed sources, with the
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

Raw output: `controls/d3-d4-causal-controls.json`. Harness: `controls/d3_d4_causal_controls.py`,
`controls/guard_probe.py` (site-activating wrapper that runs the real guard under real suppression).

## Boundary

Nothing here is an R4-A/R4-B/R4-C/R4-D result. No application code has been imported in this checkpoint. The
single authorized runtime reconstruction remains spent and was not repeated.
