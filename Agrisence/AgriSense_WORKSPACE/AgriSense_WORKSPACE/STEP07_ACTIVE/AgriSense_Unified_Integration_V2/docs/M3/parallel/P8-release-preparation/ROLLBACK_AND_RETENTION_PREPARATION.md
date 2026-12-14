# Rollback and retention preparation — decisions pending

This is a bounded preparation checklist, not an approved production policy or a rollback command. Existing P1/F02 source notes and CP03 synthetic evidence do not grant permission to restore or roll back an owner database.

## Required sequencing for any future separately authorized drill

1. Freeze an exact reviewed source/executable, contract/registry, artifact and schema identity using independent trusted expectations.
2. Confirm named owner authority, target environment, access controls, maintenance/stop window, rollback trigger, and evidence-retention/incident rules before opening any target.
3. Capture a consistency-preserving snapshot through the selected engine's approved procedure. For SQLite WAL, use a coordinated/quiescent snapshot or SQLite Online Backup API; never copy only the live main file or manually combine arbitrary main/WAL/SHM files.
4. Keep encrypted backup bytes, detached trusted metadata, keys and verification logs in separate approved custody/access domains. Do not expose secrets in manifests or logs.
5. Restore first to an isolated new target with no overwrite. Verify outer trusted identity, byte length/SHA-256, supported schema, integrity, foreign keys, logical inventory, auth/session/revocation/replay history, protected artifact references and expected application contracts.
6. Obtain a second authorized review before switching consumers or declaring a successful recovery. Preserve source and backup identities, compare before/after source state, and retain redacted evidence according to the owner-approved schedule.
7. If any check fails, stop, keep the target quarantined, alert the named owner/operator, preserve diagnostics and never promote an incomplete restore. A failed fixture stage is not a valid restore.

## Retention, monitoring and escalation

The design owner must define retention periods, deletion authority, legal hold, immutable/audit retention, encryption and key rotation/recovery, storage access, alert thresholds, backup job health, restore-drill cadence, escalation contacts, failure budgets, and evidence integrity. Access must be least-privilege and audited. Revoked sessions, credentials, auth epochs, replay cursors, idempotency keys, audit events and schema/version markers may be safety-critical; restoring a stale state can re-enable replay or revoked authority. Their actual cross-lane contracts are not inferred or implemented by this synthetic fixture.

Protected image/model artifacts and database references may live in different stores. A real process must define consistency groups and verify every referenced immutable artifact identity; CP03 does not copy or back up images, weights, owner records, credentials or registries.

## Limits and owner decisions

No operational RPO/RTO, schedule, retention, backup location, database engine, encryption/key custody, access policy, or production restore permission is set by this file. The following remain pending: `FINAL_DATABASE_ENGINE`, `BACKUP_STORAGE_LOCATION`, `BACKUP_ENCRYPTION_AND_KEY_CUSTODY`, `BACKUP_RETENTION`, `RPO`, `RTO`, `ACTUAL_BACKUP_SCHEDULE`, `PRODUCTION_RESTORE_AUTHORIZATION`, `DEPLOYMENT_PROFILE`.

The local synthetic rehearsal's elapsed time, fixture size and successful restore are not production performance guarantees. The backend component rollback command described by pinned source is not a whole-release or database rollback and was not run. No deployment, staging, tag, merge, service start, owner DB access or physical actuation is authorized.
