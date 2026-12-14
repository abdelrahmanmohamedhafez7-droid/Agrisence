# Backup and restore preparation — source-linked, not production policy

## Authority and exact source basis

This preparation note is tied to the accepted P8 CP02 source tree at commit `3940e1e678c112503a020900d9057a44a0edf4ef` (tree `ca117aa63636412dfbf5b823b8f76a64f9e067c7`). The following accepted blobs were inspected from that commit; they are read-only references and were not modified:

| Path | Git blob | Source observation |
|---|---|---|
| `services/persistence.py` | `18cba2a37597fe061242392793b1277768287f76` | `GreenhouseStore` connects with a 10-second timeout; enables `foreign_keys=ON`, `busy_timeout=10000`, `synchronous=FULL`, and WAL. It reserves `PRAGMA user_version` 2 for its vent migration policy. The class creates its parent directory and accepts a caller-supplied DB path; this CP03 fixture helper does not import or invoke it. |
| `iot/f02_database.py` | `8b72f6ee983b6c0a7baaf34632127228e80717f3` | F02 provisioning is explicitly an isolated simulation provisioner with a fixed DB name, private sandbox/preflight and controlled source/fixture policy; it is not a general backup service. |
| `iot/f02_schema.py` | `6cc8bef382b91b583f295f1449488cb0dea3a45c` | Defines F02 simulation schema/validation behavior and version metadata; those schemas are not installed by CP03. |
| `scripts/f02_b3_2_runtime/database_isolation.py` | `40348bf4774e82020d126a53ecd3aa10b6d68a63` | Requires exact per-run private isolation root, pre-created assigned database, path/environment agreement, and rejects caller-selected DB paths. It is test runner infrastructure, not authorization for this rehearsal to open the application DB. |
| `docs/M3/M3_F_F02_B2_SUPPORTED_MIGRATION_POLICY.md` | `846b95bf25c2ffde8c163bc4e4e7b88b98f4e9b4` | F02 migration paths are bounded to explicit simulation cases; a raw copy of an active WAL database is prohibited. Historical policy does not authorize new owner/production operations. |

The implementation observations above describe existing pinned sources, not an approved final database engine or cross-lane backup contract. CP03 adds no shared storage implementation, migration, requirement, or source edit.

## CP03-R1 synthetic backup contract

`scripts/parallel/p8_release_preparation/synthetic_sqlite_rehearsal.py` accepts only a `CampaignAllocation` created by `campaign_allocation()`. That factory creates a private mode-0700 `TemporaryDirectory` plus an owner marker; ordinary public operations reject arbitrary roots and require canonical relative paths beneath the allocation. SQLite DBs and sidecars must be private, owned by the current UID, regular, and non-symlink. Existing destination files and sidecars are rejected. The documented threat model excludes a hostile process running as the same UID racing the private fixture directory; no stronger filesystem race guarantee is claimed.

The source connection is opened read-only. A committed WAL snapshot is obtained with `sqlite3.Connection.backup`, never by copying the active main file. Before the backup, a fixture expectation is captured; the online backup must preserve its fixed application ID, fixture schema version, schema fingerprint, foreign-key integrity, total logical digest and per-table logical inventory. Source state is checked again after the operation. The raw-main-only control is strictly disposable and does not access an application source.

A backup produces detached metadata containing a strict metadata schema version, format identifier, exact artifact byte length/SHA-256, supported application/schema identity, trusted expected logical digest, and per-table counts/digests. Restore requires that full metadata as a separate `expected_metadata` input. The caller must obtain it from a control channel independent of the backup payload; this helper enforces the supplied identity but does not authenticate the caller or sign the metadata. The restore checks bytes and SHA-256 before SQLite opens the backup or creates a restore stage. It then validates `integrity_check`, `foreign_key_check`, supported schema/app IDs, logical digest and table inventory.

Restore is first performed into an exclusive private staging file. Only after all checks pass is that same inode linked into a previously absent final fixture path without replacement. Failure cleans only the stage inode reserved by the operation and sidecar inodes captured as newly created within the private allocation. If inode/ownership checks cannot establish ownership, the code refuses cleanup and reports a quarantined failed stage; it never reports such a stage as a successful restore. Pre-existing source, backup, destination, or unknown files are not deleted.

## Production integration prerequisites — all pending

No production schedule, backup location, database engine, encryption method, key custody, access policy, retention, RPO, RTO, or restore authority is implicitly selected. The following owner decisions remain OPEN:

- `FINAL_DATABASE_ENGINE`
- `BACKUP_STORAGE_LOCATION`
- `BACKUP_ENCRYPTION_AND_KEY_CUSTODY`
- `BACKUP_RETENTION`
- `RPO`
- `RTO`
- `ACTUAL_BACKUP_SCHEDULE`
- `PRODUCTION_RESTORE_AUTHORIZATION`
- `DEPLOYMENT_PROFILE`

A future approved design must explicitly cover:

1. Snapshot consistency and coordinated quiescence/online backup procedure for the selected engine; treatment of WAL/SHM/journal sidecars; tested restore order and expected source state.
2. Trusted detached artifact identity, schema migration compatibility, foreign-key and domain checks, logical inventory and post-restore verification before any target is exposed.
3. Source conservation and isolated restore destination, fail-closed staging, no-overwrite/rollback procedure, named operators, and a tested recovery/failure escalation plan.
4. Encryption at rest/in transit, key generation, custody, rotation, recovery, revocation and evidence that never discloses secret values.
5. Least-privilege access controls; audit and revocation/session history; anti-replay/cursor state preservation; prevention of rollback to stale credentials or replay histories.
6. Protected image/model/artifact storage and data references. CP03 does not back up model weights, protected images, secrets, registries, or owner data; cross-store consistency/integrity remains an integration requirement.
7. Retention, legal/owner constraints, monitoring, alerts, restore drills, evidence retention, escalation, and authority to stop a failed operation.

The temporary synthetic test timing and small fixture byte sizes are not production performance or RPO/RTO evidence. No owner DB was accessed, no package was installed, no migration was performed, and no production restore or activation is authorized.
