# A stray repository default database, found and removed in CP04

`observed-default-db.bin` is a byte copy of
`data/agrisense_state.sqlite3`, 253,952 bytes,
sha256 `2125d894dbb5c00ea838cc8019763660d72e43826409509a1ec98938bb98463d`.

## What it was

The project invariant (asserted by `tests/test_f02_b4_ingest.py::
test_repository_database_is_never_created_by_ingress`) is that a repository default
database must not exist, and that if one is found, execution stops and reports rather
than deleting and proceeding.

One was found, on the first full native run of this campaign, and it is reported here.

- Created 2026-12-18T20:26:49Z, i.e. during **my own** first qualification run, not by an
  application workload and not by any earlier cycle.
- Content: 21 tables, **0 rows** in every one of them. Schema only. No user, farming,
  pump or vent record of any kind.
- Cause: `api/app.py:431` constructs `GreenhouseStore(_db_path, ...)` at import, and that
  constructor creates its database eagerly. Every test module that imports `api.app` --
  the G01 route census, the API controls, and anything downstream of them -- therefore
  wrote the repository default database at collection/import time. This is a pre-existing
  property of the accepted application, not something this cycle introduced: no earlier
  campaign ran `tests/test_f02_b4_ingest.py`, which is the only control that looks for it.
- The `-wal`/`-shm` sidecars next to it were produced by my own read-only inspection at
  20:36, not by the application.

## What was done

1. The cause was fixed at the test boundary, not papered over: `tests/conftest.py` now
   points the whole session at a disposable `AGRISENSE_DB_PATH` unless one is already
   set, before any test module imports the app. Production paths are unchanged; the
   variable only takes effect when it is unset, as it is for a test run.
2. The observed file is preserved here, byte for byte, with its digest, before it was
   removed from the working tree -- so the *evidence* of the finding survives the removal
   of the artifact.
3. The file itself was removed afterwards, because leaving it in place would mean the
   tested tree is not the published tree: an untracked, gitignored, zero-row database in
   `data/` is not part of the candidate, and the qualification is only meaningful if the
   tree that passed is the tree that is published.

This is a finding about the delivery mechanism (an import-time side effect that writes
into the repository), recorded rather than silently cleaned: any future run of a module
that imports `api.app` outside a test session would create the same file.
