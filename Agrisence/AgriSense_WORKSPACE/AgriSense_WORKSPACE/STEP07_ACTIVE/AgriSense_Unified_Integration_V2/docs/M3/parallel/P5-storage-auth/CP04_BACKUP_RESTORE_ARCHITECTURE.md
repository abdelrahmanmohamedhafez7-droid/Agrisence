# CP04 Backup, Restore, History and Audit Architecture

**Checkpoint:** `P5_CP04_BACKUP_RESTORE_HISTORY_AND_AUDIT` (Directive 04 Part B)
**Classification:** `PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_BACKUP_RESTORE_POLICY` / `NOT_PRODUCTION_AUTHENTICATION` / `NOT_SHARED_API_IMPLEMENTATION` / `NOT_LANE_ACCEPTANCE`
**Tested executable:** `dbf36d1088f523880bc8dc18f4cc4d68ff622d9f` (tree `64503b3d1cbd80e56410ce624f089f017072dd18`, parent `2ededf90283fd4a89da67c5cab7d75ecb4c62f91`); recovered-source increment `89633437` (CP04_RECOVERED_SOURCE_UNQUALIFIED)
**Interface version:** `p5-cp04-interface/0.1.0`; manifest schema `p5-cp04-backup-manifest/v1`
**Evidence:** `evidence/CP04/` (01–17)

## 1. What CP04 is, and is not

CP04 delivers a **bounded, isolated backup / restore / history-and-audit
candidate** in the lane package `scripts/parallel/p5_storage_auth/` (`cp04_*`),
exercised only on disposable `/tmp` SQLite subjects built from the actual
supported source schemas (the same four CP03 families).

- It **reads** the pinned source producers/validators (`services/persistence.py`,
  `iot/f02_*.py`, `iot/f02c_*.py`, `iot/f03_schema.py`) and reuses the accepted
  CP03 validators unchanged (`mig.describe`, `mig.validate_candidate_destination`,
  `mig.validate_source`, `dg.*`).
- It is **namespaced** (`cp04_*` modules; no shared names).
- It is **wired to nothing** in `api/`, `services/` or any shared production
  path. No shared file, no default/production DB path, no storage-engine change.
- SQLite remains the candidate engine. No owner database, no real credential
  material, no backup database committed to Git.

Explicit non-claims: not a production backup/restore policy, not a production
retention/RPO/RTO policy, not an approved production revocation-recovery
protocol, not a second production authority ledger, not production
authentication, not G01 integrated acceptance, not Central approval, not merge.

## 2. Module layout (`scripts/parallel/p5_storage_auth/`)

| Module | Role |
|---|---|
| `cp04_interface.py` | Leaf vocabulary: classification flags, `INTERFACE_VERSION`, manifest schema/filenames, root prefixes, policy strings (`WAL_BACKUP_POLICY`, `SNAPSHOT_LINEARIZATION_POLICY`, `RESTORE_POLICY`, `RESTORE_REFUSAL_POLICY`, `MANIFEST_TRUST_POLICY`, `AUTHORITY_ACTIVATION_POLICY`, `HISTORY_POLICY`, `PAGINATION_POLICY`, `FIXTURE_ONLY_AUTHORITY_POLICY`), `SUPPORTED_FAMILIES`, `FAMILY_HISTORY_TABLES`, `CP02_AUTHORITY_TABLES`, activation states, reconciliation vocabulary, `MANIFEST_REQUIRED_FIELDS`, typed refusal classes (`Cp04BackupError` + 7 subclasses), `is_digest`. Opens no path, touches no database. |
| `cp04_backup.py` | WAL-consistent backup candidate: `create_backup_root`/`dispose_root` (private 0700 `/tmp/p5-cp04-backup-*`), `assert_admissible_backup_source` (private disposable `/tmp` subject file only; refuses symlinks/hardlinks/non-owned/non-private; refuses a managed F02 sandbox under an accepted lease), `backup_snapshot(source, snapshot_at_utc=, backup_root=, progress_hook=)` using the SQLite online backup API (`Connection.backup`) from a **pinned read snapshot** on a dedicated `query_only` reader connection; manifest builder `build_manifest`; `authority_state`/`authority_digest_from_connection`; `snapshot_view`; `verify_artifact_files` (integrity + FK). |
| `cp04_restore.py` | Safe isolated restore + authority activation: `create_restore_root`/`assert_restore_target`, `validate_manifest_shape`/`load_manifest`/`parse_manifest`, `verify_restored_integrity`, `verify_history_protections`, `verify_restored_state`, `verify_restored_schema`, `classify_activation`, `activate_restored_authority`, `restore_backup(backup_root, target_root=, expected_manifest_sha256=, current_authority_path=, reconciliation_record=, fail_at=)`. 7 fault-injection stages `RESTORE_STAGES`; pinned `HISTORY_PROTECTION_TRIGGERS`. |
| `cp04_history.py` | 8 history/audit/pagination controls over the corrected CP02 candidate seam (`run_history_controls`), covering Directive 04 §17 (P5-T11). |
| `cp04_backup_controls.py` | 7 backup/restore/revocation controls (`run_backup_controls`), covering §11–§16: representative subjects, real WAL linearization, managed-F02 lease boundary, corruption/wrong-subject refusals, restore target/source admissibility refusals, semantic corruption refusals, revocation trust cases A–E. |
| `cp04_a6_adoption.py` | A6 strict-adoption applicability matrix + reconciliation over ACTUAL CP04 records, reusing the CP02 predicate evaluator (`reconcile_actual_cp04_artifacts`). `A6_INT_01` stays open. |
| `cp04_causal.py` | 7-mutant CP04 causal campaign (never committed): integrity, manifest id, schema destination, revocation gate, history tenant scope, history digest, audit/decision coupling. |
| `run_cp04.py` | Bounded executable runner: runs the controls, history controls, A6 reconciliation and (unless `--skip-causal`) the causal campaign; writes a result JSON. |

## 3. Backup path (data flow)

1. `assert_admissible_backup_source` refuses anything that is not a private
   (`0700`), singly-linked, owned regular file directly under a `p5-*` `/tmp`
   root (and refuses a managed F02 sandbox carrying `.f02-provision.json`).
2. A dedicated reader connection opens the source `PRAGMA foreign_keys=ON;
   PRAGMA query_only=ON`, begins a read transaction, and performs its **first
   read** (`SELECT COUNT(*) FROM sqlite_master`). That read is the snapshot
   linearization point.
3. `snapshot_view(reader)` captures the full snapshot identity from that pinned
   snapshot: source identity (`identify_source`), candidate state, table
   inventory + row counts, canonical logical digest (`cp03_digest.logical_state`),
   immutable history/audit digests (`history_digests`), authority state, schema
   identity, `user_version`.
4. The SQLite online backup (`Connection.backup`) copies from the pinned reader
   transaction into a freshly allocated private artifact (no checkpoint forced;
   no copy of the live main DB file).
5. The artifact is normalized to a self-contained `journal_mode=DELETE` file,
   its byte count and SHA256 are computed, integrity + FK are verified, and the
   artifact's own `snapshot_view` is compared **field-for-field** to the pinned
   snapshot (any divergence raises `BackupIntegrityError`).
6. `build_manifest` writes the strict `p5-cp04-backup-manifest/v1` record; the
   source's bytes/SHA256 are verified unchanged by the backup.

The backup never writes the source, never forces a checkpoint, and never opens a
second participating writer of a managed sandbox.

## 4. Manifest boundary

The manifest is a **self-declared, checksum-verified integrity record**. Its
`backup_id` binds the manifest core (`_manifest_core` → canonical JSON →
SHA256), so post-hoc edits without re-signing are detected. It is explicitly
**NOT** owner authorization / production authenticity evidence; see
`CP04_BACKUP_MANIFEST_CONTRACT.md` and the `trust_assumptions` list it carries.

## 5. Restore path (fail-closed, expose only after all checks)

1. Validate the backup root + manifest (`load_manifest` → `parse_manifest` →
   `validate_manifest_shape`, including `backup_id` self-consistency) and the
   optional trusted `expected_manifest_sha256`.
2. Verify artifact byte count and SHA256 **before any use**.
3. Copy bytes into a newly allocated private `p5-cp04-restore-*` target
   (`O_CREAT|O_EXCL`); `assert_restore_target` refuses symlink/hardlink/path
   substitution.
4. Verify integrity + foreign keys (`PRAGMA integrity_check`,
   `PRAGMA foreign_key_check`).
5. Verify exact source schema/version identity, candidate state, table
   inventory + row counts, logical digest, history digests, authority state
   against the manifest.
6. Verify immutable history/audit protections (pinned triggers with
   `RAISE(ABORT)`).
7. Validate the complete candidate/source schema through the accepted CP03
   validators (`validate_candidate_destination` / `validate_source`).
8. Compare canonical logical state to the manifest (conservative digest
   comparisons, never counts alone).
9. Classify restored authority activation (fail-closed **PENDING**; never
   silently resurrect access).

Any failure or interruption (`fail_at` at any of 7 stages) removes the allocated
target, so no apparently accepted partial target remains. The original backup
artifact is only read and is verified unchanged.

## 6. Authority activation gate (revocation trust conservation)

`classify_activation` decides (never mutates) whether restored authority may be
accepted, using the fail-closed policy
`fail_closed_pending_authoritative_reconciliation_no_silent_resurrection`:

| Case | Situation | Activation state |
|---|---|---|
| A | revocation inside the backed-up snapshot | `ACTIVE_RESTORED_AUTHORITY_EQUALS_CURRENT_FIXTURE` (revoked rows conserved) |
| B | revocation AFTER an older backup | `PENDING_AUTHORITATIVE_RECONCILIATION` — fail-closed, not activated |
| C | missing reconciliation evidence | `PENDING` / `REFUSED_MISSING_RECONCILIATION_EVIDENCE` — never activated |
| D | contradictory / incomplete evidence | `REFUSED_CONTRADICTORY_OR_INCOMPLETE_EVIDENCE` |
| E | verified **bounded-fixture** reconciliation | `ACTIVE_AFTER_VERIFIED_BOUNDED_RECONCILIATION` (isolated demonstration only) |

`activate_restored_authority` raises `AuthorityActivationError` unless the state
is `NOT_APPLICABLE` (non-CP02 family), `ACTIVE_RESTORED_AUTHORITY_EQUALS_CURRENT_FIXTURE`,
or `ACTIVE_AFTER_VERIFIED_BOUNDED_RECONCILIATION`. There is no second production
authority ledger; no self-declared fixture attestation is treated as production
approval.

## 7. History / audit / pagination

Extends the corrected CP02 candidate read seam (`op_history`, `op_paginate`,
`_run_read`, `_authorize`, `_resolve_membership`, `_resolve_hierarchy`). See
`CP04_HISTORY_AND_AUDIT_MATRIX.md` for the full control matrix. Key invariants:
current valid membership governs history; revoked membership refused;
cross-tenant historical IDOR denied without foreign existence disclosure;
immutable history preserved across delete and record-id reuse by immutable
`record_uid`; provenance from the trusted resolved principal (forged actor
refused); authorization revalidated on every page; denied reads never mutate
protected history; the audit row equals the final decision.

## 8. Causal enforcement seams (`cp04_causal.py`)

7 mutants (never committed), each detected as a behavioural failure and
restored from a fresh pristine extraction:

| Id | Seam | Target |
|---|---|---|
| M1 | backup artifact SHA256 validation | `cp04_restore.py` |
| M2 | manifest `backup_id` self-consistency | `cp04_restore.py` |
| M3 | exact schema/destination verification | `cp04_restore.py` |
| M4 | revocation restore activation gate | `cp04_restore.py` |
| M5 | historical tenant/scope predicate | `cp02_authorization.py` |
| M6 | immutable history/audit digest conservation | `cp04_backup.py` |
| M7 | denied-audit outcome ↔ decision coupling | `cp02_authorization.py` |

## 9. Boundaries / limitations (unchanged)

- No production cutover, deployment, owner database backup, retention policy,
  scheduling, or RPO/RTO is provided or claimed (A6-D09 pending owner/Central;
  A6-D10 production migration maintenance pending owner/Central).
- Live backup of a managed F02 sandbox is **unsupported** by the accepted source
  boundary; an independent disposable copy fixture is used instead.
- The manifest is not production authenticity evidence.
- `A6_INT_01` remains `OPEN_BLOCKING_APPLICABLE_REUSE`; `B23` negative cause
  stays `NOT_ESTABLISHED`.
