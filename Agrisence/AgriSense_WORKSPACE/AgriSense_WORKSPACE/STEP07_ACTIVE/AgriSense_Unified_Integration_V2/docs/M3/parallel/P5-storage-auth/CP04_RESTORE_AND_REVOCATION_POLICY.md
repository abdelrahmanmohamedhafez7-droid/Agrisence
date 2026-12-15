# CP04 Restore and Revocation Policy

**Checkpoint:** `P5_CP04_BACKUP_RESTORE_HISTORY_AND_AUDIT` (Directive 04 §14–§16)
**Classification:** `PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_BACKUP_RESTORE_POLICY` / `NOT_PRODUCTION_AUTHENTICATION`
**Interface version:** `p5-cp04-interface/0.1.0`

## 1. Isolated restore policy

- `RESTORE_POLICY = newly_allocated_private_target_verify_then_expose_never_overwrite_live`
- `RESTORE_REFUSAL_POLICY = fail_closed_typed_refusal_no_partial_accepted_target`

A restore allocates a **brand-new** private 0700 target
(`/tmp/p5-cp04-restore-*`) and never overwrites a live or existing owner
database. It refuses symlink / hardlink / path substitutions and unexpected
existing targets. The restored subject is exposed only after **all** checks
pass; any failure or interruption at any stage removes the allocated target so
no apparently accepted partial target remains. The original backup artifact is
only read and is verified unchanged.

## 2. Restore sequence (fail-closed)

1. validate backup root + manifest identity (`load_manifest` → `parse_manifest`
   → `validate_manifest_shape`, incl. `backup_id` self-consistency) and optional
   trusted `expected_manifest_sha256`;
2. verify artifact byte count and SHA256 **before use**;
3. copy bytes into a newly allocated private target (`O_CREAT|O_EXCL`);
   `assert_restore_target` refuses substitution;
4. verify integrity + foreign keys;
5. verify exact source schema/version identity, candidate state, table
   inventory + row counts, logical digest, history digests, authority state
   against the manifest;
6. verify immutable history/audit protections (pinned triggers);
7. validate the complete candidate/source schema via the accepted CP03
   validators (`validate_candidate_destination` / `validate_source`);
8. compare canonical logical state to the manifest;
9. classify restored authority activation (fail-closed PENDING).

`RESTORE_STAGES` fault points: `after_copy`, `after_integrity`, `after_identity`,
`after_state`, `after_protections`, `after_schema`, `after_activation`.

## 3. Target / source admissibility refusals (8)

`unexpected_existing_target_file`, `existing_target_root`, `symlink_target_root`,
`hardlink_target`, `non_temp_target_root` (`RestoreTargetError`);
`inadmissible_source_outside_tmp`, `symlink_backup_source` (`BackupSourceError`);
`interrupted_restore` (`RestoreInterruptedError`, target removed, no residual
`p5-cp04-restore-*` root). An unrelated exception (e.g. `ValueError`) is
distinguished from a typed refusal and is never treated as a refusal.

## 4. Corruption and wrong-subject refusals (15)

`truncated_backup`, `wrong_sha256`, `wrong_byte_count`, `corrupted_content`,
`corrupted_content_resigned`, `failed_integrity_validation`
(`BackupIntegrityError`); `expected_manifest_sha_mismatch`,
`wrong_source_family_manifest_consistency`, `malformed_manifest_field`,
`missing_manifest_field`, `tampered_manifest_id_mismatch`,
`missing_manifest_file` (`BackupManifestError`); `wrong_source_family_foreign_artifact`,
`unsupported_future_schema`, `mismatched_logical_digest` (`RestoreRefusedError`).
Protected source and backup state are verified unchanged.

## 5. Semantic corruption refusals (6)

`missing_history_trigger_direct_check` (`RestoreRefusedError` via
`verify_history_protections`), `missing_history_trigger_backup_refused`
(`SchemaShapeError` from the CP03 exact destination validator at the snapshot
boundary), `missing_history_trigger_restore_refused` (re-signed artifact with a
dropped trigger → `RestoreRefusedError`), `altered_authority_records`
(`RestoreRefusedError`), `ambiguous_candidate_state` (`RestoreRefusedError`),
`foreign_key_violation` (`BackupIntegrityError`).

## 6. Authority activation states (fail-closed)

`AUTHORITY_ACTIVATION_POLICY = fail_closed_pending_authoritative_reconciliation_no_silent_resurrection`.

| State | Meaning |
|---|---|
| `NOT_APPLICABLE_NO_CP02_AUTHORITY_TABLES` | non-CP02 family (greenhouse/f02/f03) |
| `PENDING_AUTHORITATIVE_RECONCILIATION` | restored CP02 authority cannot be accepted as current (no/insufficient evidence, or current differs) |
| `ACTIVE_RESTORED_AUTHORITY_EQUALS_CURRENT_FIXTURE` | restored authority digest equals the supplied current authority digest (fixture) |
| `ACTIVE_AFTER_VERIFIED_BOUNDED_RECONCILIATION` | verified bounded-fixture reconciliation record with `outcome=reconciled_current_authority_applied` |
| `REFUSED_MISSING_RECONCILIATION_EVIDENCE` | declared vocabulary for missing evidence |
| `REFUSED_CONTRADICTORY_OR_INCOMPLETE_EVIDENCE` | contradictory/incomplete/self-declared-non-fixture evidence |

`activate_restored_authority` accepts only `NOT_APPLICABLE`,
`..._EQUALS_CURRENT_FIXTURE`, or `..._VERIFIED_BOUNDED_RECONCILIATION`; every
other state raises `AuthorityActivationError`. `classify_activation` is pure
(never mutates).

## 7. Revocation and restore trust conservation (cases A–E)

Executed in `control_revocation_restore_trust_conservation` on a migrated CP02
fixture. All five pass:

- **A — revocation inside the backed-up snapshot → preserved.** `m-alice`
  revoked before the backup; restored status counts keep ≥2 revoked rows; the
  revoked user is denied (`DENY_MEMBERSHIP_REVOKED`); activation state is
  `ACTIVE_RESTORED_AUTHORITY_EQUALS_CURRENT_FIXTURE` (current digest equals the
  restored snapshot).
- **B — revocation AFTER an older backup → not resurrected.** `m-bob` revoked
  after the backup; the restored snapshot digest differs from current; activation
  is `PENDING_AUTHORITATIVE_RECONCILIATION` and `activate_restored_authority`
  raises `AuthorityActivationError`. No silent resurrection of access.
- **C — missing reconciliation evidence → refused/pending.** No evidence →
  `PENDING`, `authority_activated = false`.
- **D — contradictory/incomplete evidence → refused.** `incomplete`,
  `contradictory`, `self_declared_not_fixture`, `extra_field` all →
  `REFUSED_CONTRADICTORY_OR_INCOMPLETE_EVIDENCE`, `authority_activated = false`.
- **E — verified bounded-fixture reconciliation → isolated.** A complete,
  `fixture_only=true`, digest-matching record with
  `outcome=reconciled_current_authority_applied` yields
  `ACTIVE_AFTER_VERIFIED_BOUNDED_RECONCILIATION` and agreement through
  `activate_restored_authority`; marked `fixture_only` — NOT an approved
  production revocation-recovery protocol.

`FIXTURE_ONLY_AUTHORITY_POLICY = bounded_fixture_reconciliation_demonstration_no_production_protocol`.
No second production authority ledger exists; no self-declared fixture
attestation is treated as authoritative production approval. A6-D09 and
A6-D10 remain pending owner/Central decisions.

## 8. Non-claims

- Not a production restore/cutover/deployment policy.
- Not an approved production revocation-recovery protocol; case E is a bounded
  fixture demonstration only.
- Not production authentication; restored CP02 authority is a bounded candidate.
- No owner database is read, restored or overwritten.
