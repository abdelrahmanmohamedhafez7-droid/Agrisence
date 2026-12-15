> **CP05 R1 update:** CP05 R1 changes remain confined to the existing P5 docs/scripts/tests fence; no shared patch applied.

# P5 — Write allowlist and fence verification (CP01/CP02)

**Checkpoint:** `P5_CP02_AUTHORIZATION_AND_MEMBERSHIP_CORE` (corrects `P5_CP01_SOURCE_AND_CONTRACT_INVENTORY`)
**Backend root (`ACTIVE_ROOT`):** `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2`
**Base (entry) commit:** `3649cc69e16ecd49d80ca08a0bf806738a1f888f`
**Tested executable commit:** `1f196c7a6ac7d980f8934e506a9821d0319b3702`

## Allowed write paths (P5 CP01)

Relative to `ACTIVE_ROOT`:

```
docs/M3/parallel/P5-storage-auth/**
scripts/parallel/p5_storage_auth/**
tests/parallel/p5_storage_auth/**
```

Everything else is **read-only**: `iot/**`, `services/**`, `api/**`, `agrisense/**`, `config/**`,
`contracts/**`, `models/**`, `rules/**`, `controllers/**`, shared `tests/conftest.py`, shared DB
files/migrations, root requirements/locks, CI/deploy config, `docs/M3/central_integration/**`,
other `docs/M3/parallel/**` directories, and repository-root archives/files.

## Collision check before creating directories (verified at CP01 entry)

- `docs/M3/parallel/` did **not** exist at HEAD (`3649cc69`) → no P5 directory collision.
- `tests/parallel/` did **not** exist at HEAD → no collision.
- `scripts/parallel/` did **not** exist at HEAD → no collision.

## Changed-path proof (entry → tested executable commit)

`git diff --name-status 3649cc69...HEAD` (full output in
`evidence/CP01/11_scope-verification.txt`) lists **10 added files**, all inside the allowlist:

- `scripts/parallel/p5_storage_auth/{__init__,cp01_causal,cp01_f02_authority,cp01_f03_admission,cp01_fixture,run_cp01}.py`
- `tests/parallel/p5_storage_auth/{conftest,test_cp01_causal_control,test_cp01_f02_authority,test_cp01_f03_admission}.py`

Allowlist validation result in evidence: `ALLOWLIST_RESULT=PASS`.

## Docs/evidence publication

All CP01 packet documents and evidence under `docs/M3/parallel/P5-storage-auth/**` are written by
later commit(s). Those commits touch **only** the docs/evidence subtree and leave the executable
subtree (`scripts/**`, `tests/**`) byte-identical. That leaf proof is computed before publication
and recorded in `HANDOFF_MANIFEST.json` and `STATUS.json`.

## No shared changes applied

No shared file was modified. Any shared change P5 believes is needed is expressed only as an
**unapplied** patch proposal inside `docs/M3/parallel/P5-storage-auth/` (see
`PATCH_PROPOSALS.md`). None are applied or authorised by CP01.

## CP02 increment (bounded candidate)

The `authority/` directory and `CP01_CORRECTION_REPORT.md` were added inside the same
allowlist (`docs/M3/parallel/P5-storage-auth/**`). No path outside the write fence was
touched by the correction increment; the executable subtree remains byte-identical to
tested commit `1f196c7a` (subtree OIDs `73b7a48d…`, `d8f8058c…`).

## CP02 changed-path proof

`git diff --name-status b4d1a0c6..97954ad3` (tested executable) touches only lane files inside the
allowlist (`docs/M3/parallel/P5-storage-auth/**`, `scripts/parallel/p5_storage_auth/**`,
`tests/parallel/p5_storage_auth/**`). `ALLOWLIST_RESULT=PASS` recorded in
`evidence/CP02/01_entry-and-scope.txt`. CP02 adds 10 `cp02_*`/`run_cp02.py` script modules,
4 `test_cp02_*` test modules, and the CP02 packet/authority/evidence documents; no shared path,
conftest, config, requirements or other-lane change.

## CP03 increment (bounded candidate; Directive 03 Part B)

Checkpoint `P5_CP03_STORAGE_AND_MIGRATIONS`. Tested executable
`9a3574907d6f5fbda2b65970f023cbfa4ec754b6` (tree `95f3f059`, parent `a3d50ed3`).

- `git diff --name-status 709eb6767545324c848fb8a0a04c4207d590efe5..9a357490`
  = **15 files**, all inside the write fence: 11 CP03 modules
  (`scripts/parallel/p5_storage_auth/cp03_*.py`, `run_cp03.py`) + 4 CP03 test
  modules (`tests/parallel/p5_storage_auth/test_cp03_*.py`).
  `ALLOWLIST_RESULT=PASS`, 0 disallowed (`evidence/CP03/11_scope_and_allowlist.txt`).
- Executable subtree OIDs at tested commit: `scripts/parallel/p5_storage_auth`
  `393e69fc…`, `tests/parallel/p5_storage_auth` `253fbc09…`.
- CP03 packet docs (`CP03_*.md`, updated `STATUS/SOURCE_INVENTORY/
  REQUIREMENT_MATRIX/INTERFACE_REGISTER/P2_DISCREPANCY_REGISTER/PATH_ALLOWLIST/
  CHANGELOG/CHECKPOINT_RESUME/HANDOFF_MANIFEST`, `A6_ADOPTION_APPLICABILITY_MATRIX.md`)
  and `evidence/CP03/**` are published by a following **docs-only** commit that
  leaves the executable subtree byte-identical to `9a357490`.
- No path outside `docs/M3/parallel/P5-storage-auth/**`,
  `scripts/parallel/p5_storage_auth/**`, `tests/parallel/p5_storage_auth/**`
  was touched; no shared file, config, requirements/lock, conftest or other-lane
  path modified. `evidence/**/00_commands.log` is gitignored (`git add -f`).

## CP04 increment (bounded candidate; Directive 04 Part B)

Checkpoint `P5_CP04_BACKUP_RESTORE_HISTORY_AND_AUDIT`. Recovery increment
`89633437` (6 recovered CP04 modules + resume directive + recovery receipt),
exec increment `2ededf90` (causal/tests/runner), **tested executable
`dbf36d1088f523880bc8dc18f4cc4d68ff622d9f`** (tree `64503b3d`, parent `2ededf90`).

- `git diff --name-status aa043b904ff5821ee6fb8fe30856edecd276d8e2..dbf36d10`
  = **15 files**, all inside the write fence: 8 CP04 modules
  (`cp04_*.py`, `run_cp04.py`) + 5 CP04 test modules (`test_cp04_*.py`) +
  `authority/DIRECTIVE_04_RESUME_01.md` + `evidence/CP04/01_recovery_receipt.txt`.
  `ALLOWLIST_RESULT=PASS`, 0 disallowed (`evidence/CP04/17_scope_and_allowlist.txt`).
- Executable subtree OIDs at tested commit: `scripts/parallel/p5_storage_auth`
  `120c4d15…`, `tests/parallel/p5_storage_auth` `aa89856c…`.
- CP04 packet docs (`CP04_*.md`, updated `STATUS/SOURCE_INVENTORY/
  REQUIREMENT_MATRIX/INTERFACE_REGISTER/P2_DISCREPANCY_REGISTER/PATH_ALLOWLIST/
  CHANGELOG/CHECKPOINT_RESUME/HANDOFF_MANIFEST`, `A6_ADOPTION_APPLICABILITY_MATRIX.md`)
  and `evidence/CP04/**` are published by a following **docs-only** commit that
  leaves the executable subtree byte-identical to `dbf36d10`.
- No path outside `docs/M3/parallel/P5-storage-auth/**`,
  `scripts/parallel/p5_storage_auth/**`, `tests/parallel/p5_storage_auth/**`
  was touched; no shared file, config, requirements/lock, conftest or other-lane
  path modified. `evidence/**/00_commands.log` is gitignored (`git add -f`).
- No backup SQLite artifact, runtime root, credential or personal data committed.
