# C01 — Process-bound attestation

**Status: QUALIFIED WITH A DISCLOSED RESIDUAL GAP.**

C01 asked for evidence that the database attestation is bound to the process that
actually ran the workload, rather than to a parent driver that could belong to a
different process tree.

## What now holds

The accepted launcher obtains its attestation from inside the child, and the
child is the process that owns the store connection:

| Layer | Where it runs | Evidence |
| --- | --- | --- |
| `A3_POST_GATE_CREATION` | child, pre-import | `owning_pid = 81694`, `owning_uid = 1001`, DB `mode = 0o600`, `target_absent_before_create = true`, `created_after_guard = true`, `created_before_application_import = true` |
| `pytest_sessionfinish` → `attest_application('api.app')` | child | `pragma_database_list = [[0, "main", <assigned>/state.sqlite3]]` |
| Parent re-derivation | wrapper | `attestation.matches = true`, `env == app == store == pragma_main` |

Every field is derived from the imported application object and a connection
taken through `store._connect()` inside the child. The parent does not accept a
child-supplied verdict string; it re-derives each predicate from the raw fields
(`a3_run.py` L930-979), and a child status of 0 never converts a failed
post-state into success.

Observed on every accepted execution in this checkpoint: `attestation.matches =
true`, `post_state_status = PASS`, `overall_status = 0`.

## The residual gap — disclosed, not resolved

`attest_application()` obtains its connection through `store._connect()`
(`a3_db_guard.py` L559-560). Opening a SQLite file **creates it if absent**.
The pytest driver calls this at `pytest_sessionfinish`
(`a3_pytest_plugin.py` L228-241), i.e. *after* the test bodies have run.

Consequence, measured directly:

| Step | inode | size |
| --- | --- | --- |
| gate-created DB | 1067234 | 0 |
| child saw and deleted | 1067234 | 151552 |
| present after post-state | 1067234 | 0 |

The child deleted the assigned database inside the test body and verified the
absence. The attestation then **recreated** the file at the same inode with size
0, `PRAGMA database_list` resolved `main` to the expected path, and the run was
reported `PASS / child 0 / overall 0 / post PASS`.

So the attestation is genuinely process-bound, but it is a **path-identity**
attestation: it proves *which path* the store would use, not that the database
the workload used is still the one on disk, nor that it is non-empty or
structurally intact. A child that destroys the database during the run is not
detected by this control. The empty-file check is not present in
`validate_post_state` (only `state.sqlite3 in entries`).

## Why this is not fixed here

The defect lives in `a3_db_guard.py` / `a3_pytest_plugin.py` /
`a3_run.py` — accepted Central authority that this checkpoint is forbidden to
modify. A lane-local substitute would itself be an unauthorized competing
attestation, which V01 explicitly prohibits. Recording it as a finding is the
permitted action; changing it requires a Central disposition.

## Recommended remedy (for Central, not applied)

Attest **before** the workload runs and record `(dev, ino, size, st_size,
PRAGMA schema_version, page_count)` into the post-state; then verify at exit
that the same `(dev, ino)` is still present and that `page_count > 0`. A
departed inode or a zero page count is a torn run and must be `overall_status =
FAIL`, independent of `child_status`.
