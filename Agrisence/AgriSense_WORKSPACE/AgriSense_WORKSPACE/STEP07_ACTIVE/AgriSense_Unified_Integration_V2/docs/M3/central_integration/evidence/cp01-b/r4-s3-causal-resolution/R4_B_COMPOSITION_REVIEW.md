# R4-B database isolation composition — static review and bounded limitation

## Observed accepted mechanisms

- `a3_run.py` strips `PYTHONPATH` and reserved caller database variables, launches with `-E -s -S -B`, and delegates to `a3_launch.py`.
- `a3_launch.dispatch()` prepends `-p a3_pytest_plugin`. That plugin installs the A3 import tripwire and enters the A3 private assignment gate before collection; its session-finish hook writes the mandatory A3 post-state.
- `pytest_db_isolation.py` imports `database_isolation` at module load, validates `AGRISENSE_DB_PATH`, `AGRISENSE_ISOLATION_ASSIGNED_DB`, `AGRISENSE_ISOLATION_ROOT`, `AGRISENSE_ISOLATION_REPORT`, and `TMPDIR`, installs a SQLite audit hook, imports `api.app`, verifies the actual app/store/PRAGMA path, and writes its own report.
- `database_isolation.prepare_isolated_environment()` creates a *new* database and sets `PYTHONPATH`. It must not be used in an A3 run because that would establish a competing database assignment and broaden the import environment.
- Historical S3 loaded A3's plugin and has A3 path agreement evidence, but no report proving `pytest_db_isolation` loaded. The seven failures match the resulting missing helper import/configuration and inactive SQLite hook.

## Candidate composition proposal (not activated)

1. Continue to use A3 as the only allocator and authority for `A3_LANE_PROCESS_DIR/state.sqlite3`. Do not call `prepare_isolated_environment()` and do not create another database.
2. Preserve A3 plugin-first ordering. A Central-owned bootstrap plugin would validate the exact helper path and hash, validate the A3 assignment/database/report paths, and provide a single explicitly validated helper import path. The pytest arguments would load the A3 plugin first, then the bootstrap, then the existing `pytest_db_isolation` module before collection.
3. Map `AGRISENSE_DB_PATH` and `AGRISENSE_ISOLATION_ASSIGNED_DB` to the same A3 `state.sqlite3`. Set `AGRISENSE_ISOLATION_ROOT` to the narrow A3 assigned directory. The report must be copied to a unique private evidence path outside the assignment before A3 post-state checks the assignment contents.
4. The existing helper requires `TMPDIR` below `AGRISENSE_ISOLATION_ROOT`. A temporary, owner-only directory inside the same assignment would satisfy its validator, but the A3 wrapper also attests assignment contents. Cleanup/export ordering must therefore be proven to run before A3's mandatory post-state hook; any failure to clean/export must fail the child and enclosing stage. The existing A3 `TMPDIR` / `/tmp` safety checks remain independently required.
5. The helper's SQLite audit guard must be active before `api.app` import and continue to allow only the same assigned DB, memory DBs, and its exact hash-pinned immutable read-only fixture URIs. The A3 gate/tripwire, path equality, import ordering, report identity, parent/runtime identity, and outer wrapper propagation remain mandatory and independently attested.
6. Child probe scripts invoke `python -c` and import `database_isolation` themselves. A path inserted into the parent pytest process does not propagate to those child interpreters. A proposed single-helper import path for these probes must be narrowly validated and tested without violating A3's `-E` suppression or introducing a broad `PYTHONPATH` search path. This compatibility detail is unresolved.

## Disposition

This is a design proposal only. The recovered qualified runtime and private attempt root are absent. No application child was launched, no adapter/plugin was activated, and no mechanism is claimed to have passed composition. Without the runtime, fresh attempt assignment, and fresh candidate-bound authority, the ordering, cleanup, child-import, actual audit-hook, wrong-parent/runtime, raw-write, outside-root, report, and A3 post-state interactions cannot be safely verified. Continue static preparation only; do not bypass either gate. Return the unresolved compatibility path to Central Engineering if it cannot be proven under the authorized runtime without changing frozen A3 or protected source.