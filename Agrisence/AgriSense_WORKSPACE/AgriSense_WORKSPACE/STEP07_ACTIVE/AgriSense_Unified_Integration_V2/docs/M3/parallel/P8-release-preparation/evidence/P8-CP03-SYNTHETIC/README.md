# CP03 synthetic rehearsal evidence

This evidence records the Directive 06 Part B synthetic-only implementation and actual local execution. The Part A closeout gate passed and was authenticated on the execution branch before this work began. CP03 remains published pending Independent Central review; this is not formal CP03 or M5 acceptance.

## Executed result

- Disposable SQLite fixture entered WAL mode; a committed row remained in a non-empty `-wal` sidecar when backup started.
- Backup used Python's `sqlite3.Connection.backup` from a read-only source connection. The operation checked SQLite integrity and produced a logical-content SHA-256.
- Restore used the same SQLite online backup API into a new, exclusive destination. The restored logical-content SHA-256 matched the backup, and the restored database passed `PRAGMA integrity_check`.
- A separate bounded release-artifact fixture passed exact manifest membership, byte-length, and SHA-256 verification.
- Focused regression: **12 collected, 12 passed, 0 failures, 0 errors, 0 skipped**. Test IDs and JUnit are recorded in `cp03_synthetic.junit.xml`.
- Standalone rehearsal record is `synthetic_rehearsal.json`; it contains only synthetic fixture identities and bounded operation results.

## Implementation and safety boundary

- `scripts/parallel/p8_release_preparation/synthetic_sqlite_rehearsal.py` requires caller-selected relative paths inside an existing scratch directory; opens the database source read-only; uses SQLite's online backup API (not filesystem copying of a live main database); rejects symlinks, traversal, missing parent directories, and existing destinations; and verifies integrity/logical content.
- `scripts/parallel/p8_release_preparation/release_artifact_verifier.py` is read-only. It accepts one explicit artifact root and schema-versioned manifest, enforces exact file membership, rejects path traversal and symlinks, and bounds file count and total bytes while validating size and SHA-256.
- `run_synthetic_rehearsal.py` creates and cleans a `TemporaryDirectory` fixture. Test fixtures are likewise disposable.
- No application database discovery, owner/production database, credentials, package installation, network, service, production writes, migrations, staging, deployment, release tag, merge, external dispatch, or physical actuation was used or authorized.

## Limitations and owner decisions

This is synthetic fixture qualification only. It establishes no operational RPO/RTO, schedule, retention, storage backend, encryption/key custody, production restore authority, final database engine, deployment profile, or production readiness. The following owner decisions remain pending: `FINAL_DATABASE_ENGINE`, `BACKUP_STORAGE_LOCATION`, `BACKUP_ENCRYPTION_AND_KEY_CUSTODY`, `BACKUP_RETENTION`, `RPO`, `RTO`, `ACTUAL_BACKUP_SCHEDULE`, `PRODUCTION_RESTORE_AUTHORIZATION`, and `DEPLOYMENT_PROFILE`.

No full backend regression, P1 runtime qualification, final integrated release qualification, M5 completion, or formal release acceptance is claimed. Official P8 remains at accepted CP01 commit `1e7880fb94c1114c6f06cf39a3ba97c8210e618c`.
