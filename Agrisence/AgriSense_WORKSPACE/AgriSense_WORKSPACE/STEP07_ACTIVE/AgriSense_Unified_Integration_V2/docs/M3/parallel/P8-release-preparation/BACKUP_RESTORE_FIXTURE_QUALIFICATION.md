# CP03-R1 backup/restore fixture qualification — synthetic only

## Fixture identity

The fixture is defined only in `scripts/parallel/p8_release_preparation/synthetic_sqlite_rehearsal.py` and is not an application or production schema.

- SQLite `application_id`: `1345864497` (`0x50384331`).
- `PRAGMA user_version`: `1`; fixture schema version: `1`.
- Pinned fixture schema SHA-256: `c8dfde7ff76b9e786fec8c43723e42489297c28344a07ac1744297a3c5690bb4`.
- Four related tables: `synthetic_parent` (2 rows), `synthetic_child` (3 rows), `synthetic_session_history` (2 rows), `synthetic_audit_history` (3 rows). They have primary keys, unique constraints, foreign keys and checked state/type values.
- All row values and identifiers are deterministic synthetic fixtures such as `fixture-farm-a`, `fixture-child-a`, `sess-fixture-revoked`, and `audit-fixture-001`; no owner data or credentials are used.
- The fixture includes revoked session history and audit history to make state conservation visible. This does not establish the application's full auth/session/replay contract.

The backup metadata binds artifact byte length/SHA-256, backup format, app/schema identity, logical digest, and a per-table inventory of row counts and row-set digests. Restore validates strict metadata types (including rejecting bool as int), exact supported schema identity, `PRAGMA integrity_check`, `PRAGMA foreign_key_check`, logical digest and inventory before publishing a new final fixture file.

## Reproducible commands

Run from repository root `/home/user/Agrisence`, with no package installation:

```bash
D=Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
python "$D/scripts/parallel/p8_release_preparation/run_synthetic_rehearsal.py"
python "$D/scripts/parallel/p8_release_preparation/run_cp03_synthetic_tests.py" \
  --project-root "$D" \
  --junit "$D/docs/M3/parallel/P8-release-preparation/evidence/P8-CP03-R1/cp03_r1.junit.xml"
```

The runner uses `campaign_allocation()` to create a private campaign-owned `TemporaryDirectory`, then removes the entire temporary fixture allocation when it exits. No SQLite database, backup payload, or release payload is written to the repository. Sanitized execution metadata is stored in `evidence/P8-CP03-R1/`.

## Actual observed rehearsal

The final record is `evidence/P8-CP03-R1/synthetic_rehearsal.json`. It includes actual Python/SQLite runtime identities, fixture table inventory, WAL sidecar bytes at backup start, uncommitted record exclusion, backup bytes/hash, trusted metadata verification, foreign-key and SQLite integrity results, restore logical equivalence, source/backup conservation, and the raw-main-file-only comparison. These observations are local synthetic fixture facts only.

The run starts with committed rows visible in a non-empty WAL. While a separate writer holds an uncommitted parent row, the read-only online backup includes the committed four-table state and excludes that uncommitted row. After rollback, the source logical digest/inventory remains unchanged. A copy of the main file alone is rejected by the supported schema/integrity boundary or has different logical content; it is not treated as a valid snapshot.

## Limitations

This fixture is not a migration, schema compatibility, production restore, real application DB discovery, owner-data backup, image/model backup, or release qualification. The nine owner decisions in `BACKUP_AND_RESTORE_PREPARATION.md` remain pending. No timing result is an operational RPO/RTO guarantee.
