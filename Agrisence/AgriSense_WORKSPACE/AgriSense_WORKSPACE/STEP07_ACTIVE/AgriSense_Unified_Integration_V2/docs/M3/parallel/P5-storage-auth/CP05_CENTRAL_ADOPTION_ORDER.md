# Central adoption order — proposal only, unapplied

1. Resolve A5 pinned-source drift and A6 broker prerequisites against current
   owning F04/F03 authority; preserve A6-G01..G17, A6-D01..D10 and all seven
   strict reconciliation predicates. Do not infer global closure.
2. Review `cp02_principal.FixturePrincipalProvider` and `cp02_authorization.op_*`
   solely as synthetic examples; establish owner-approved human/device principal
   separation, role, membership, session, revocation, audit and transport policy.
   P2 mock DTOs and P4 device identity are not implemented production contracts.
3. For each target family review `cp03_migration.migrate`, `describe`,
   `validate_source`/`validate_candidate_destination` and `cp03_conservation`;
   validate actual source, plan backup, rollback, writer ownership and runtime.
4. Review `cp04_backup.backup_snapshot`, `cp04_restore.restore_backup` and
   `activate_restored_authority`; the local marker and process registry are
   fixture-only, not a shared restoration policy. Never treat a restore label,
   caller path or self-declared evidence as authority. Approve authoritative
   freshness, lifecycle fencing and reconciliation before any cutover; preserve
   history/audit and check every paginated/historical access.
5. F02/F03 structural restore does not activate credentials, sessions, grants
   or command authority. F04/F05 owners must define trusted source ownership,
   consistent revocation, restart and operation linearization integration.
6. Shared candidate paths needing owner/Central design include `api/app.py`
   (principal dependency and route enforcement), `services/persistence.py`
   (migration ownership and immutable history), `iot/f02_sessions.py` and
   `iot/f03_connected.py` (device and command authority). Exact patch is not
   safe before F05 and the authoritative identity/recovery decisions; acceptance
   tests must cover revoked-before-operation, operation-first, restart, source
   loss, cross-tenant scope and audit conservation. No shared patch was applied.
7. P6/P7/G02 consumers may review IR-06..IR-09 as drafts only. P2 role/session
   and DTO discrepancies remain; no enrollment route, password, hashing, token,
   storage engine, retention, RPO/RTO or deployment decision is made here.

No merge, production deployment, physical operation or General Central approval.
