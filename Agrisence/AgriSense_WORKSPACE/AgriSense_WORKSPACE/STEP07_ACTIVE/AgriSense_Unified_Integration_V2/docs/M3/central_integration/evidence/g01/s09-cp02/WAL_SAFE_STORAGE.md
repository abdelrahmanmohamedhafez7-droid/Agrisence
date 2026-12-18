# S09-CP02 — WAL-safe migration, full inventory, journaled recovery

## The mechanism defect Central reproduced

`migrate_allocation()` rolled back with `shutil.copy2()` of the raw main file. In
WAL mode that copy can miss committed rows — Central measured 1 committed row and
0 visible in the raw copy. The inventory also covered only two files, state was
compared by row counts, and one restore assertion ended in `or True`.

## Correction

| defect | correction |
|---|---|
| raw-file rollback | **SQLite Online Backup** (`src.backup(dst)`) for every snapshot and restore; verified by the WAL discriminator test (committed WAL row present in the snapshot) |
| incomplete inventory | every `*.sqlite3` in the allocation participates, including `f03_ledger.sqlite3` and the F02 registry; domains that need no schema change are reported `UNCHANGED_BY_DESIGN` and their logical digest is asserted unchanged |
| counts only | ordered logical digest per database: `user_version` + every row of every user table, hashed |
| no interruption protocol | a journal (`g01-migration-journal.json`) carrying per-file snapshot digest and logical digest is written before any migration; `recover_interrupted_migration()` reports divergence and clears it |
| no late-failure proof | `fail_at="after_first_domain"` raises after the application domain has already committed, and every domain's logical digest is compared before/after |
| `or True` | removed; the restore test asserts `authority_activated is False` exactly, and the activation state is the literal `NOT_ACTIVATED` |
| implicit databases | `api_scope.allocate_authority_path()` refuses a symlinked path, refuses to create a database outside a 0700 allocation, and refuses to create the default database at all if it does not already exist |

## Actual results (`tests/g01/test_cross_domain_migration.py`, 10 controls, all pass)

cross-domain conservation on a nonempty population (application history, F02 node
and credential, F03 live authority, G01 owner and device binding) · late-domain
failure restores every domain · early failure restores every domain · idempotent
restart · device trust and revocation conserved · WAL backup + verified isolated
restore · restored activation refused · configured database refused · committed
WAL row survives a snapshot · recovery with no journal reports nothing to do.

## Honest scope

The journal records and detects divergence; a real recovery re-runs the migration
from a clean snapshot set. It is a local-first maintenance protocol, not
distributed atomicity across two files, and is not described as such.
