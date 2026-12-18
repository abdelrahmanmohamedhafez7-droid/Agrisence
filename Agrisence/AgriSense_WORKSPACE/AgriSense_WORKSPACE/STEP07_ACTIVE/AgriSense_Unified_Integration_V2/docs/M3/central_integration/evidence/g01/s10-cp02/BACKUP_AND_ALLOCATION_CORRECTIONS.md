# S10-CP02 — the four reproduced adapter defects, corrected in place

Central executed the S09 adapter against disposable SQLite data and got D01-D04. Each
one is now an executed refusal control in `tests/g01/test_backup_adapter.py`.

| defect | correction | control |
|---|---|---|
| D01 unrelated tables accepted as `family="g01-authority"` | family is an exact claim: `user_version == SCHEMA_VERSION` **and** the user-table set **and** every table's normalized DDL equal the schema the authority itself creates (derived from `identity.py`, so the reference cannot drift) | `test_d01_a_foreign_database_is_not_the_authority_family` |
| D02 FK-violating database backed up with `foreign_keys_clean=False` | a non-empty `PRAGMA foreign_key_check` is a refusal, checked on the pinned source and again on the artifact | `test_d02_a_foreign_key_violation_is_never_backed_up` |
| D03 that artifact restored with `schema_version=0` | restore requires the exact supported version, refuses FK damage and re-verifies the family | `test_d03_a_zero_version_artifact_is_never_restored` |
| D04 existing unapproved configured database admitted | provenance is required, never granted: a private 0700 owned canonical directory, a marker that names the database, and a private regular file. A restored artifact cannot become live by pointing `AGRISENCE_G01_DB` at it | `test_d04_an_existing_unprovisioned_configured_database_is_refused`, `test_a_restored_authority_cannot_become_live_by_configuration` |

Also hardened, as Central directed:

* **canonical, deterministic, type-preserving logical state** — every value carries a
  type tag, so `1`, `1.0`, `'1'` and `b'1'` stay distinct, and rows are ordered by
  their canonical encoding rather than by an unordered `SELECT *`;
* **the source digest comes from the same pinned read transaction the snapshot is
  taken from**, never from a later observation of the file;
* the governed restore requires the trusted expected manifest identity — a restore
  that validates itself against bytes it just read proves nothing;
* exact artifact membership; stray paths and symlinked members are refused;
* artifacts are normalized to a single self-contained file (a WAL artifact otherwise
  grows `-wal`/`-shm` members as soon as it is read).

A real inventory gap was found while building the coordinated backup: a participating
database was identified only by the literal `*.sqlite3` suffix, so an authority stored
as `authority.sqlite` was silently excluded from the domain inventory. Domains are now
identified by format suffix with sidecars excluded.
