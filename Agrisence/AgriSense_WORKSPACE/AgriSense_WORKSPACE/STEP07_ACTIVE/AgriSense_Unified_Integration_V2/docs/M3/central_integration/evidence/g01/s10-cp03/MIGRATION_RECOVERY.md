# S10-CP03 — detection replaced by actual recovery

Central's finding was exact: `recover_interrupted_migration()` read the journal,
observed divergence, deleted the journal and returned `recovered=True` without
restoring a single database. A journal is not a recovery operation.

## What the coordinator does now

1. **Admission** — an exclusive durable maintenance lease per allocation; a second
   maintenance attempt is refused while the holder's pid is alive.
2. **Quiescence** — every participating database must yield `BEGIN IMMEDIATE`; a held
   write lock is a refusal, not a torn snapshot.
3. **Canonical inventory** — domains keyed by relative path and logical domain, never
   by bare filename, identified by format suffix with sidecars excluded.
4. **Durable snapshots before mutation** — verified snapshots live inside the
   allocation (`/.g01-migration/snapshots/<run_id>/`), not in a temp directory that
   dies with the process.
5. **Durable journal** — `journal.json` v2, fsynced (file and directory) before the
   first irreversible mutation, naming each domain, its snapshot, byte identity,
   logical digest and schema version.
6. **Late-domain rollback** — a failure after a committed domain restores every domain
   from its verified snapshot and re-verifies logical equality.
7. **Real restart recovery** — restores each domain through the backup API, verifies
   the complete logical state, and only then removes the journal.
8. **Closed on doubt** — a missing or corrupted snapshot, a digest mismatch or an
   inventory that no longer matches writes a durable `RECOVERY_BLOCKED.json` that also
   closes the allocation at the application boundary, so `AGRISENCE_G01_DB` cannot
   open it.

## Executed evidence

* `test_a_real_process_interruption_is_actually_recovered` — a **separate process**
  runs the migration and dies with `os._exit(17)` after the application domain has
  committed. The journal survives, the diverged state is asserted, and recovery
  restores every domain to its pre-migration logical digest.
* `test_recovery_refuses_a_missing_snapshot_and_closes_the_allocation` — journal
  retained, block written, and the application boundary refuses to open the authority.
* `test_recovery_refuses_a_corrupt_snapshot`, `test_concurrent_maintenance_is_refused`,
  `test_a_foreign_writer_blocks_maintenance`.

No interruption is faked by writing a journal over unchanged databases: the crashing
process genuinely commits a domain before dying.

## Honest scope

Recovery is a local-first maintenance protocol over one allocation's SQLite files. It
is not distributed atomicity and is not described as such.
