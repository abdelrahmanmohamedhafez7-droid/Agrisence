> **CP05 R1 update:** SUPERSEDING SECURITY NOTICE: section 3 historical description allowing self-declared divergent reconciliation is invalid. R1 Option A refuses divergent self-declarations; equal marker is only a prerequisite to trusted live freshness verification. See CP04_TARGETED_CORRECTION_REPORT.md.

# CP04 Central Adoption Proposal (source-pinned; UNAPPLIED)

**Checkpoint:** `P5_CP04_BACKUP_RESTORE_HISTORY_AND_AUDIT` (Directive 04 §20)
**Classification:** `PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_BACKUP_RESTORE_POLICY` / `NOT_SHARED_API_IMPLEMENTATION`
**Status:** proposal only — **nothing here is applied** to `api/`, `services/` or any shared path.

## 1. Source-pinned inputs (unchanged, read-only)

- CP03 corrected migration candidate (`7ea1a98c`): four families, exact
  destination validators, mandatory pre-commit conservation gate.
- Pinned producers/validators: `services/persistence.py` (`GreenhouseStore`),
  `iot/f02_database.py`, `iot/f02_managed_database.py`, `iot/f02_schema.py`,
  `iot/f02_sessions.py`, `iot/f02c_repository.py`, `iot/f03_schema.py`.
- CP02 corrected authorization/membership candidate (`4563769a`), interface
  `p5-cp02-interface/0.1.1`.
- A6 accepted executable `400b2919…`, final handoff `0b811b56…`.

## 2. CP04 backup and isolated-restore entry points (proposed)

| Entry point | Module | Purpose |
|---|---|---|
| `create_backup_root` / `dispose_root` | `cp04_backup.py` | allocate/remove a private disposable backup root |
| `assert_admissible_backup_source(path)` | `cp04_backup.py` | refuse non-private / non-`/tmp` / managed-lease sources |
| `backup_snapshot(source, snapshot_at_utc=, backup_root=, progress_hook=)` | `cp04_backup.py` | WAL-consistent online backup + strict manifest |
| `validate_manifest_shape` / `parse_manifest` / `load_manifest` | `cp04_restore.py` | strict manifest verification |
| `restore_backup(backup_root, target_root=, expected_manifest_sha256=, current_authority_path=, reconciliation_record=, fail_at=)` | `cp04_restore.py` | isolated fail-closed restore |
| `classify_activation` / `activate_restored_authority` | `cp04_restore.py` | fail-closed authority activation gate |
| `verify_history_protections` / `verify_restored_state` / `verify_restored_schema` | `cp04_restore.py` | restored-state verification |

## 3. Required authority reconciliation before activation

Restored CP02 authority is **never silently activated**. Activation requires
either equality with a supplied current authority digest (fixture) or a
complete, digest-matching, `fixture_only=true` bounded reconciliation record
with `outcome=reconciled_current_authority_applied`. In production this must be
replaced by an owner-approved authoritative reconciliation protocol (A6-D09 /
owner decision) — the bounded fixture record is **NOT** that protocol.

## 4. Actual current vs proposed shared interfaces

- **Actual current (existing, read-only):** F02 managed session authority seam
  (IR-01), F03 caller-authority admission seam (IR-02), internal read contract
  (IR-04), device identity/transport (IR-05).
- **Proposed (lane-local, not shared):** CP04 backup/restore/manifest/history
  interfaces above and the `p5-cp04-interface/0.1.0` vocabulary. No shared
  module imports `cp04_*`; no shared path is modified.

## 5. Schema adoption order

1. Adopt the corrected CP03 candidate schema (mandatory pre-commit conservation
   gate, exact structural destination validation) for each family.
2. Establish a backup baseline with the CP04 manifest contract (strict fields,
   `backup_id` binding, artifact SHA256, history/audit digests, authority state).
3. Verify restore into a newly allocated isolated target (full fail-closed
   sequence).
4. Gate restored authority through `classify_activation` with owner-approved
   reconciliation evidence before any cutover.

## 6. Transaction / failure policy

- Backup: pinned read snapshot; no forced checkpoint; no second writer on a
  managed sandbox; artifact normalized and verified before manifest write.
- Restore: newly allocated private target; fail-closed; any failure/interruption
  removes the target; original artifact verified unchanged.
- Activation: pure classification; refusal raises `AuthorityActivationError`.

## 7. Runtime qualification prerequisites

The bounded CP04 candidate runs on a disposable `/tmp/p5venv` (CPython 3.11.2,
SQLite 3.40.1, OpenSSL 3.0.20). This is **not** a P1 rebuild or runtime
qualification claim. Production adoption requires the owner/Central runtime
qualification and retention/RPO/RTO policy (A6-D09), and production migration
maintenance policy (A6-D10).

## 8. Rollback / forward-repair limitations

- CP04 provides isolated restore **into a new target**, not an in-place rollback
  of a live owner database.
- There is no automated production rollback/cutover; forward repair and
  retention are owner/Central policy (A6-D09/D10), pending.
- A stale backup cannot silently become current authority (case B).

## 9. P2 DTO/API reconciliation

No shared API/DTO is changed. Restoration/activation results are lane-local
result dicts; any exposure through the G01 HTTP surface (IR-03) or P2 DTOs
requires a separate owner/Central-approved central adoption step. Recorded in
`P2_DISCREPANCY_REGISTER.md`.

## 10. P6 / P7 / G02 consumer dependencies

- Backup/restore/manifest types would need a versioned shared contract before
  P6/P7/G02 consumers depend on them; currently lane-local.
- History/pagination semantics reuse the corrected CP02 candidate interface
  (IR-06/IR-07); consumers must not treat pagination as a snapshot export.
- The manifest is not authenticity evidence; consumers must supply trusted
  expected values out of band.

## 11. Remaining production decisions (owner/Central — pending)

- A6-D09 backup strategy / RPO / RTO / retention / scheduling.
- A6-D10 production migration maintenance / forward-repair policy.
- Production revocation-recovery protocol (case E is fixture-only).
- Production authentication (CP02 candidate remains bounded).

## 12. Explicit non-application

No file in `api/`, `services/`, `iot/`, `contracts/`, `agrisense/`,
`controllers/`, `config/` or any shared path is modified by CP04. No
shared-path patch is invented where an exact one cannot safely be derived before
F05. Recorded unresolved contract: production backup/restore scheduling and
authoritative reconciliation are owner decisions, not lane-inventable.
