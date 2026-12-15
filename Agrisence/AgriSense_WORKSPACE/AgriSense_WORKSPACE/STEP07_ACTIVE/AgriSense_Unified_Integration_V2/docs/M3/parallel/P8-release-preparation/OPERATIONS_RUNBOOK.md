# Operations runbook — preparation only; not an authorization to operate

**Classification:** CP04 documentation. No service, database, broker, worker, device or backup was started or accessed. This runbook is an operator checklist for a future independently authorized environment, not deployment instructions for current P8. P8 CP03 acceptance was synthetic backup/restore and release-verification preparation only.

## 1. Current operational posture

- Current source is not a qualified production deployment. `api.app:app` and local SQLite persistence code exist; no CP04 server/runtime execution occurred.
- `FINAL_DATABASE_ENGINE`, `DEPLOYMENT_PROFILE` and the remaining owner decisions are pending; do not infer SQLite as the approved production engine.
- No owner database was inspected, copied, migrated, backed up, restored or modified.
- No package installation, clean-host build, staging, network exposure, secrets/TLS provisioning or external provider configuration occurred.
- No F04 broker/client, background service, device, hardware or physical load was operated.
- No actual model weights were loaded or inference performed.
- Flutter, engineering GUI and embedded artifacts remain historical/bounded lane evidence rather than a current production integrated set.

## 2. Stop / no-go checks before any future work

Stop before execution if any are unresolved or mismatched: written owner/change authorization and exact target; immutable source/artifact hashes; supported OS/runtime/native matrix and complete dependency lock; service identity and least privilege; network exposure/authN/authZ; database engine/schema/backup procedure; synthetic-vs-owner data boundary; recovery approval; device commissioning boundary; rollback owner; test and evidence plan. Do not use production credentials with fixtures or fixture keys against owner services. Never infer a physical stop from offline/stale status.

## 3. Owner decisions required (all pending)

1. `FINAL_DATABASE_ENGINE`
2. `BACKUP_STORAGE_LOCATION`
3. `BACKUP_ENCRYPTION_AND_KEY_CUSTODY`
4. `BACKUP_RETENTION`
5. `RPO`
6. `RTO`
7. `ACTUAL_BACKUP_SCHEDULE`
8. `PRODUCTION_RESTORE_AUTHORIZATION`
9. `DEPLOYMENT_PROFILE`

Record decision owner, signed/traceable approval, applicability, source, effective date and review date in a future approved decision register. CP04 does not assign these values.

## 4. Future source review and release candidate controls

1. Check out the explicitly approved commit read-only; record branch/ref, commit/tree/parent and manifest digest.
2. Compare every listed production artifact against immutable Git object identity and verify file mode/size/hash; document explicit out-of-tree artifacts separately with authorized path and digest.
3. Preserve all prior accepted source/test/evidence records. Do not reset, clean, force-push, or rewrite official refs. Candidate publication must be fast-forward/non-force to its authorized execution ref with authenticated readback; official P8 advancement requires separate Central approval.
4. Run approved test commands in a disposable isolated environment and exact runtime. Save unedited stdout/stderr, exit code, JUnit, full collected node IDs, duration and environment manifest. Never infer a pass from absent output or a prior run.
5. Report every failed, skipped, excluded and unrun population. No log may be relabeled Central execution if Central did not run it.

## 5. Future backup/restore decision tree

**Not executable until all required owner decisions and restore authorization are explicit.**

- Identify the approved engine and native consistent-snapshot method; quiescence/transaction strategy is engine-specific and must be reviewed against actual source and owner operations.
- Use only the approved destination, encryption method and key custody. Verify access controls, retention and integrity metadata independently.
- Preserve the original source and backup; never overwrite in place during validation. Hash and identify every component, schema version, WAL/journal or companion file as required by the engine.
- Restore only to an isolated approved stage; verify schema, integrity, required invariants, data counts and application compatibility without user-facing or device effects.
- Quarantine on digest/schema/identity mismatch. Do not repair, migrate, promote, delete or retry destructively without owner approval and retained evidence.
- Promotion is a separate authorized change with atomic/rollback strategy and exact health checks. Retain the prior good state for the approved window; recovery point/time must be measured under the approved procedure.
- Measure actual RPO/RTO only from an authorized rehearsal with start/end clocks and agreed success criteria. Do not claim from synthetic harness timing.

CP03 synthetic evidence only tested bounded helper/fixture behavior; it did not qualify real engine consistency, production storage, key custody, retention, backup schedule or restore authorization. See `evidence/P8-CP03-R1/INDEPENDENT_CENTRAL_FORMAL_ACCEPTANCE.md` and preserve historical pending statements.

## 6. Future service/transport start and stop controls

Only after an explicit deploy authorization and exact target profile: use the owner-approved supervisor and bind address; apply TLS/ACL/identity controls; restrict ingress/egress; confirm secrets are provisioned through the approved custody system, never in source/logs; verify no fallback model or DB path; verify liveness/readiness and audit; conduct a limited smoke test against synthetic data first. Broker and physical hardware commissioning each require separate owner approvals. Use the approved stop procedure; preserve logs; reconcile in-flight operations to known/unknown; do not mark unknown as stopped/completed.

No command, shell line, endpoint or command-dispatch operation is provided here as a suggestion to run against the current environment.

## 7. Incident handling and evidence preservation

For suspected wrong-scope access, digest mismatch, duplicate/replayed event, unexpected migration, data loss, stale telemetry, provider outage or unintended physical effect: stop the relevant integration boundary under the approved owner procedure; preserve exact logs and immutable subject; record timestamps, identities, correlation IDs, actual state vs desired state, and evidence digest; notify designated owner; do not delete evidence or retry external effects blindly. Treat unresolved device status as `unknown`; require independent safe-state verification by authorized personnel.

## 8. Checkpoint handoff checklist

- [ ] CP03 bounded adoption record and earlier historical pending files both retained.
- [ ] CP04 docs manifest includes all requested and justified ignored evidence by explicit authorized path.
- [ ] Exact source identities and claim classifications included.
- [ ] Reconciled runnable test inventory includes CP01–CP03 unchanged and unrun populations.
- [ ] New CP04 test run has exact interpreter, exact commands, collection, logs/JUnit, exit status and hashes.
- [ ] Documentation validator results are limited to structural/traceability findings.
- [ ] Nine owner decisions remain open until evidenced by authorized owner records.
- [ ] Candidate ref publication/readback is distinct from official P8 movement and from production qualification.
- [ ] No CP05/final M5/production/physical claim without separate authorization and evidence.
