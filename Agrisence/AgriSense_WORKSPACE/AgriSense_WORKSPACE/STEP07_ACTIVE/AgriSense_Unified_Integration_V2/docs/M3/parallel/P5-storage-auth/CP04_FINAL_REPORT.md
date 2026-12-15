# CP04 Final Report — P5 Backup, Restore, History and Audit

**CHECKPOINT:** `P5_CP04_BACKUP_RESTORE_HISTORY_AND_AUDIT`
**DISPOSITION:** `CP04_EXECUTABLE_COMPLETE_BOUNDED_CANDIDATE` — bounded synthetic
candidate; NOT production backup/restore policy, NOT production authentication,
NOT lane/G01 acceptance, NOT Central approval, NOT merge.
**ARENA_SESSION:** `f5cabea4`
**OFFICIAL_REF:** `parallel/p5-g01-storage-auth`
**EXECUTION_REF:** `arena/f5cabea4-agrisence`

## 1. Identities

| Item | Value |
|---|---|
| Entry base (recovered) | `aa043b904ff5821ee6fb8fe30856edecd276d8e2` (CP03 correction publication addendum) |
| CP03 correction executable | `7ea1a98c578033982e84122e323b7dd9593faf51` (tree `b4a9bab2…`) |
| **Recovery increment** | `89633437128d2386533eaef27f71ce2e8484c22f` (tree `e1195711…`) — 6 recovered CP04 modules + resume directive + recovery receipt (CP04_RECOVERED_SOURCE_UNQUALIFIED) |
| Exec increment (causal/tests/runner) | `2ededf90283fd4a89da67c5cab7d75ecb4c62f91` |
| **CP04 tested executable** | `dbf36d1088f523880bc8dc18f4cc4d68ff622d9f` (tree `64503b3d1cbd80e56410ce624f089f017072dd18`, parent `2ededf90…`) |
| Interface version | `p5-cp04-interface/0.1.0` |
| Manifest schema | `p5-cp04-backup-manifest/v1` |
| Classification | `PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_BACKUP_RESTORE_POLICY` / `NOT_PRODUCTION_AUTHENTICATION` / `NOT_SHARED_API_IMPLEMENTATION` / `NOT_LANE_ACCEPTANCE` |

## 1a. Recovery (Directive 04 RESUME 01)

The prior sandbox was lost; local HEAD reset to the initial base `3649cc69` with
the 6 unpublished CP04 modules surviving as untracked files. **Case A**: the
recovery artifact (`P5_CP04_unpublished_recovery_only.txt`, 174359 bytes, sha256
`a15dc85c…`) matched expected but was **NOT re-applied**. HEAD was realigned to
the published head `aa043b90`; the six module sha256 matched the artifact exactly
(`06152fab`, `e255d189`, `317793ef`, `911b6e08`, `56794ca4`, `032f0cc8`).
Recovered source persisted in `89633437` (unqualified), then executable
`dbf36d10`. Receipt: `evidence/CP04/01_recovery_receipt.txt`; directive:
`authority/DIRECTIVE_04_RESUME_01.md`.

## 2. Deliverables

- Modules: `cp04_interface.py`, `cp04_backup.py`, `cp04_restore.py`,
  `cp04_history.py`, `cp04_backup_controls.py`, `cp04_a6_adoption.py`,
  `cp04_causal.py`, `run_cp04.py`.
- Tests: `test_cp04_backup.py` (16), `test_cp04_restore.py` (5),
  `test_cp04_history.py` (9), `test_cp04_a6_adoption.py` (7),
  `test_cp04_causal.py` (2) = **40 dedicated CP04 tests**.
- Docs: `CP04_BACKUP_RESTORE_ARCHITECTURE.md`,
  `CP04_BACKUP_MANIFEST_CONTRACT.md`, `CP04_WAL_SNAPSHOT_POLICY.md`,
  `CP04_RESTORE_AND_REVOCATION_POLICY.md`, `CP04_HISTORY_AND_AUDIT_MATRIX.md`,
  `CP04_CENTRAL_ADOPTION_PROPOSAL.md`, `CP04_FINAL_REPORT.md`.
- Evidence: `evidence/CP04/` (01–17).
- Maintained: STATUS(.md/.json), SOURCE_INVENTORY, REQUIREMENT_MATRIX(.json/.csv),
  INTERFACE_REGISTER, P2_DISCREPANCY_REGISTER, PATH_ALLOWLIST, CHANGELOG,
  A6_ADOPTION_APPLICABILITY_MATRIX, HANDOFF_MANIFEST, CHECKPOINT_RESUME.

## 3. MIGRATION_SUBJECT / backup subjects (representative nonempty)

All four CP03 families, pre- and post-migration (`evidence/CP04/09_cp04_runner.json`):

| Subject | Family | Migrated | Candidate state | Tables | Rows | History tables | Authority tables | Activation |
|---|---|---|---|---|---|---|---|---|
| greenhouse_store/pre_migration | greenhouse_store | false | absent | 10 | 23 | 3 | 0 | NOT_APPLICABLE |
| greenhouse_store/post_migration | greenhouse_store | true | complete | 11 | 24 | 4 | 0 | NOT_APPLICABLE |
| f02_iot/pre_migration | f02_iot | false | absent | 49 | 95 | 5 | 5 | NOT_APPLICABLE |
| f02_iot/post_migration | f02_iot | true | complete | 50 | 96 | 5 | 5 | NOT_APPLICABLE |
| f03_command_ledger/post_migration | f03_command_ledger | true | complete | 9 | 6 | 3 | 1 | NOT_APPLICABLE |
| cp02_candidate_fixture/post_migration | cp02_candidate_fixture | true | complete | 13 | 98 | 2 | 3 | PENDING_AUTHORITATIVE_RECONCILIATION |

Every subject: backed up, restored into a new private target, source unchanged,
artifact unchanged, candidate state conserved.

## 4. WAL_SNAPSHOT_RESULTS (`control_wal_snapshot_linearization`)

`journal_mode=wal`; committed-uncheckpointed row (`wal-user`) in WAL;
`immutable_read_misses_wal_row=true`; progress hook fired mid-copy; competing
writer commits `wal-during` during backup; uncommitted txn excluded; artifact
contains exactly the pinned committed rows (`alice..zoe`, `wal-user`);
`wal-after`/`wal-during`/`wal-uncommitted` excluded from artifact and present
as expected in source; no checkpoint forced. **PASS**.

## 5. MANIFEST_RESULTS

Strict `p5-cp04-backup-manifest/v1`; `backup_id` binds the manifest core;
artifact byte count + SHA256 bound; history/audit and authority digests recorded;
integrity `{ok:true}`, foreign_keys `{clean:true}`; `trust_assumptions` declare
"checksum verifies integrity against a trusted expected value — not owner
authorization". Manifest is NOT production authenticity evidence.

## 6. RESTORE_RESULTS

Isolated restore into a new private target; exposed only after all checks;
`triggers_verified=4` for CP02 (pinned triggers with `RAISE(ABORT)`); schema
validation passed; artifact/source unchanged. Interruption at each of the 7
`RESTORE_STAGES` removes the allocated target. **PASS**.

## 7. CORRUPTION / WRONG-SUBJECT REFUSALS (15)

All 15 typed refusals raised with expected error classes; protected source and
backup unchanged. Cases: truncated_backup, wrong_sha256, wrong_byte_count,
expected_manifest_sha_mismatch, corrupted_content, corrupted_content_resigned,
wrong_source_family_manifest_consistency, wrong_source_family_foreign_artifact,
unsupported_future_schema, malformed_manifest_field, missing_manifest_field,
tampered_manifest_id_mismatch, mismatched_logical_digest,
failed_integrity_validation, missing_manifest_file. **15/15**.

## 8. RESTORE TARGET / SOURCE ADMISSIBILITY REFUSALS (8)

unexpected_existing_target_file, existing_target_root, symlink_target_root,
hardlink_target, non_temp_target_root, inadmissible_source_outside_tmp,
symlink_backup_source, interrupted_restore. Interrupted target removed; no
residual restore root; unrelated exception distinguished. **8/8**.

## 9. SEMANTIC CORRUPTION REFUSALS (6)

missing_history_trigger_direct_check, missing_history_trigger_backup_refused,
missing_history_trigger_restore_refused, altered_authority_records,
ambiguous_candidate_state, foreign_key_violation. **6/6**.

## 10. REVOCATION / RESTORE TRUST (cases A–E)

A (revocation in snapshot preserved) PASS; B (revocation after older backup –
PENDING, not resurrected, activation refused) PASS; C (missing evidence –
PENDING) PASS; D (incomplete/contradictory/self-declared/extra-field – refused)
PASS; E (verified bounded fixture reconciliation – isolated, fixture_only)
PASS. `no_second_production_authority_ledger=true`;
`fixture_reconciliation_only_demonstration=true`. **5/5**.

## 11. HISTORY / AUDIT / PAGINATION (8/8)

`current_membership_controls_history`, `cross_tenant_history_denied_no_disclosure`
(public views identical, no existence disclosure), `deleted_history_survives_and_uid_reuse_isolated`,
`actor_and_tenant_provenance_preserved` (forged actor refused),
`role_downgrade_keeps_history_read_refuses_write`,
`pagination_consistent_and_revalidated` (pages `[2,2,0]`, totals `[4,4,4]`,
malformed/stale/cross-scope refused, page revalidation after revocation, new
event behavior recorded, no multi-page export claim),
`history_after_isolated_backup_restore`,
`denied_history_read_leaves_domain_unchanged_single_audit`. All PASS.

## 12. CP04 CAUSAL RESULTS (`cp04_causal.run_campaign`)

7/7 mutants detected as behavioural failures and restored from fresh pristine
extraction; mutants never committed; each mutated exactly one path:

| Mutant | Target | Pristine | Mutant | Rebuilt |
|---|---|---|---|---|
| M1_BACKUP_ARTIFACT_SHA256_CHECK_DISABLED | cp04_restore.py | 0 | 1 | 0 |
| M2_MANIFEST_BACKUP_ID_CONSISTENCY_DISABLED | cp04_restore.py | 0 | 1 | 0 |
| M3_RESTORE_SCHEMA_DESTINATION_VERIFICATION_DISABLED | cp04_restore.py | 0 | 1 | 0 |
| M4_REVOCATION_RESTORE_ACTIVATION_GATE_REMOVED | cp04_restore.py | 0 | 1 | 0 |
| M5_HISTORY_TENANT_SCOPE_FILTER_REMOVED | cp02_authorization.py | 0 | 1 | 0 |
| M6_HISTORY_DIGEST_CONSERVATION_DISABLED | cp04_backup.py | 0 | 1 | 0 |
| M7_DENIED_AUDIT_OUTCOME_DECOUPLED_FROM_DECISION | cp02_authorization.py | 0 | 1 | 0 |

`all_detected=true`, `all_restored=true`, `mutant_committed=false`.

## 13. A6_APPLICABILITY_RESULT

Same seven `A6_INT_01` predicates over 9 CP04 artifact kinds
(`cp04_a6_adoption.APPLICABILITY_MATRIX`); enforcement controls pass; ACTUAL
CP04 records reconciled: **49 attestations** (backup_controls 7,
corruption_and_wrong_subject_refusals 15,
restore_target_and_source_admissibility_refusals 8, semantic_corruption_refusals
6, revocation_trust 5, history_controls 8), `all_passed=true`,
`failed_predicates=[]`. `A6_INT_01` stays `OPEN_BLOCKING_APPLICABLE_REUSE`;
`B23_SPECIFIC_NEGATIVE_CAUSE` stays `NOT_ESTABLISHED`; `global_closure_claimed=false`.

## 14. OWNER_DECISIONS_PENDING / SHARED_ADOPTION_PROPOSAL

A6-D09 backup strategy/RPO/RTO/retention; A6-D10 production migration
maintenance; production revocation-recovery protocol; production authentication.
Shared adoption proposal: `CP04_CENTRAL_ADOPTION_PROPOSAL.md` (unapplied; no
shared path modified; no exact shared patch invented).

## 15. RUNTIME_CLASS

Bounded disposable `/tmp/p5venv` — Debian 12 x86_64, CPython 3.11.2, SQLite
3.40.1, OpenSSL 3.0.20; pytest 9.2.0, rfc8785 0.1.4 (+ minimal shared-suite
imports fastapi/httpx/python-multipart/Pillow for the focused existing
regression). NOT a P1 rebuild or runtime qualification claim.

## 16. ACTUAL_TEST_COMMANDS / COLLECTION_COUNTS / TEST_COUNTS

- Lane collection: **292** (`03_collection_lane.txt`); lane execution: **292
  passed** in 89.27s, 0 failed/error/skip (`04_junit_cp04_full_lane.xml`,
  `05_lane_results.txt`).
- Dedicated CP04 collection: **40** (`06_collection_cp04_dedicated.txt`);
  execution: **40 passed** in 18.58s (`07_junit_cp04_dedicated.xml`,
  `08_cp04_dedicated_results.txt`).
- CP04 runner: exit 0, `ok=true` (`09_cp04_runner.json`).
- Focused existing suites: **266 passed**, 1 warning (sanity only; NOT counted
  toward CP04) (`12_focused_existing_regression.txt`).

## 17. FAILED_OR_UNRUN

- Pre-existing unrelated `tests/test_m3_e_vent_cp03cb_review.py::test_b_r3_concurrent_store_initialization_is_safe_and_preserves_history`
  still fails identically (shared `services/` path, NOT modified by P5, NOT
  fixed, NOT claimed resolved) — `13_preexisting_vent_regression_receipt.txt`.
- No CP04 test skipped/xfailed; no unrun CP04 node.

## 18. REQUIREMENT_BY_REQUIREMENT_STATUS (CP04 delta)

- `P5-T10` WAL-consistent backup/restore and corrupt input rejection:
  `EXISTING_PARTIAL` → `BOUNDED_CANDIDATE_PARTIAL` (CP04 primary).
- `P5-T11` Historical audit and pagination scope: `BOUNDED_CANDIDATE_PARTIAL`
  (CP04 primary; extended with backup/restore/pagination-revalidation controls).
- Carried/extended: T03, T05, T08, T09, T12 remain `BOUNDED_CANDIDATE_PARTIAL`.
  T01, T02, T04, T06, T07 unchanged. Auxiliary P5-A08..A12 remain
  `BOUNDED_CANDIDATE_PARTIAL`.
- Authoritative per-control status: `REQUIREMENT_MATRIX.json` (`status_cp04`).

## 19. SCOPE

All CP04 changed files are inside the write fence (`scripts/parallel/p5_storage_auth/**`,
`tests/parallel/p5_storage_auth/**`, `docs/M3/parallel/P5-storage-auth/**`).
No shared file, no `api/`, `services/`, `iot/`, `contracts/` change.

## 20. TESTED_EXECUTABLE_HEAD/TREE

`dbf36d1088f523880bc8dc18f4cc4d68ff622d9f` / tree
`64503b3d1cbd80e56410ce624f089f017072dd18` (parent `2ededf9028…`); scripts
subtree `120c4d15…`, tests subtree `aa89856c…`.

## 21. CHANGED_FILES (aa043b90 → dbf36d10)

15 files, all inside the write fence (`17_scope_and_allowlist.txt`): 6 recovered
CP04 modules + `cp04_causal.py` + `run_cp04.py` + 5 CP04 test modules +
`authority/DIRECTIVE_04_RESUME_01.md` + `evidence/CP04/01_recovery_receipt.txt`.

## 22. PATH_ALLOWLIST_RESULT

`disallowed_count=0`; `allowlist_result=PASS` (`17_scope_and_allowlist.txt`).

## 23. PROTECTED_REFS / MANIFEST / PUBLICATION

Guarded non-force fast-forward of both refs with expected-old verification and
authenticated readback at each increment (`8963343`, `dbf36d10`). Manifest
regenerated (self-hash excluded). Final publication fields in `STATUS.json` and
`HANDOFF_MANIFEST.json`.

## 24. WORKTREE_STATUS / FINAL FLAGS

All approval/merge/production flags **false**:
`lane_accepted=false`, `project_accepted=false`, `g01_integrated_acceptance=false`,
`general_central_approval=false`, `production_approved=false`,
`merge_authorized=false`, `merge_performed=false`, `A5_A6_INT_01_CLOSED=false`,
`CP05_AUTHORIZATION=false`.

## 25. Remaining CP05 and integrated G01 gates

`A6_INT_01` remains open; production backup policy/retention (A6-D09) and
production migration maintenance (A6-D10) pending owner/Central; production
authentication/migration not claimed; independent Central review of CP04
required before CP05.
`EXACT_NEXT_CP=P5_CP05_FOCUSED_REGRESSION_AND_BOUNDED_HANDOFF` (NOT begun).

---

## Publication addendum (authenticated readback)

- **TESTED_EXECUTABLE_COMMIT/TREE** (unchanged by the docs-only packet commit):
  `dbf36d1088f523880bc8dc18f4cc4d68ff622d9f` / `64503b3d1cbd80e56410ce624f089f017072dd18`
  (parent `2ededf90283fd4a89da67c5cab7d75ecb4c62f91`).
- **CP04 packet commit (docs-only):** `8612a42537c164124fbd7e79dddc053832d7906c`
  (tree `f6ea0617abfc578132ad193e4106caab2f22c902`, parent `dbf36d10…`),
  **37 files changed**, all under `docs/M3/parallel/P5-storage-auth/**`;
  executable subtree OIDs identical to `dbf36d10`
  (`scripts/parallel/p5_storage_auth` `120c4d15…`, `tests/parallel/p5_storage_auth`
  `aa89856c…`); `git diff dbf36d10..8612a42 -- scripts tests` empty.
- **PUBLISHED_HEAD/TREE/PARENT:** `8612a42…` / `f6ea0617…` / `dbf36d10…`.
- **PROTECTED_REFS_BEFORE_AFTER:** both `arena/f5cabea4-agrisence` and
  `parallel/p5-g01-storage-auth` advanced `dbf36d10` → `8612a42` by guarded
  **non-force** fast-forward (no force, no history rewrite, no merge).
- **AUTHENTICATED_READBACK (gh api):**
  - `git/ref/heads/arena/f5cabea4-agrisence` → `8612a42537c164124fbd7e79dddc053832d7906c`
  - `git/ref/heads/parallel/p5-g01-storage-auth` → `8612a42537c164124fbd7e79dddc053832d7906c`
  - `git/commits/8612a42…` → tree `f6ea0617…`, parent `dbf36d10…`, 37 files;
    no file under `scripts/` or `tests/`.
- **OFFICIAL_REF_FINAL_HEAD = EXECUTION_REF_FINAL_HEAD = `8612a42537c164124fbd7e79dddc053832d7906c`.**
- **MANIFEST:** `HANDOFF_MANIFEST.json` (regenerated after this addendum by the
  final docs-only commit; 240 entries pre-addendum; self-hash and own final
  commit SHA excluded).
- **MERGE_PERFORMED=FALSE**, **PRODUCTION_APPROVED=FALSE**,
  **GENERAL_CENTRAL_APPROVAL=FALSE**, **G01_INTEGRATED_ACCEPTANCE=FALSE**.
- **EXACT_NEXT_ACTION:** independent Central review of CP04 before any CP05 work.
- **EXACT_NEXT_CP = `P5_CP05_FOCUSED_REGRESSION_AND_BOUNDED_HANDOFF`** (not started).
