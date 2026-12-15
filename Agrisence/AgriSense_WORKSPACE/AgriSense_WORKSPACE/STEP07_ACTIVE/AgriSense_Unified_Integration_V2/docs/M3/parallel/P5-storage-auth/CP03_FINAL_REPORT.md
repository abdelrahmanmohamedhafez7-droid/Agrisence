# CP03 Final Report — P5 Storage and Migrations

**CHECKPOINT:** `P5_CP03_STORAGE_AND_MIGRATIONS`
**DISPOSITION:** `CP03_EXECUTABLE_COMPLETE_BOUNDED_CANDIDATE` — bounded synthetic
candidate; NOT production migration, NOT lane/G01 acceptance, NOT Central
approval.
**ARENA_SESSION:** `f5cabea4`
**OFFICIAL_REF:** `parallel/p5-g01-storage-auth`
**EXECUTION_REF:** `arena/f5cabea4-agrisence`

## 1. Identities

| Item | Value |
|---|---|
| ENTRY_HEAD (CP02-correction published) | `709eb6767545324c848fb8a0a04c4207d590efe5` |
| CP02 correction executable | `4563769a9d4a3bff8df1ced1526a9cad3483464d` (tree `1c2aad7a…`) |
| CP03 exec 1 (candidate core) | `432bb3b004d6f9ca89b36875f2704ac546aaf099` (tree `ab8bac1d…`) |
| CP03 exec 2 (typed validator translation, M8/M9, 3 controls) | `a3d50ed320278805ba46cbc6e39251aae98b539d` (tree `05b91e01…`) |
| **CP03 tested executable** | `9a3574907d6f5fbda2b65970f023cbfa4ec754b6` (tree `95f3f059d37357d9da7cc6c2de8ebb1f422481c1`, parent `a3d50ed3…`) |
| Interface version | `p5-cp03-interface/0.1.1`; correction `p5-cp03-interface/0.1.1` |
| **Directive 04 correction executable** | `7ea1a98c578033982e84122e323b7dd9593faf51` (tree `b4a9bab2d74e032932e78a944ab8f63fc852968b`, parent `5c260278…`) |
| CP03 correction report | `CP03_TARGETED_CORRECTION_REPORT.md` |
| Classification | `PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_MIGRATION` / `NOT_SHARED_API_IMPLEMENTATION` / `NOT_LANE_ACCEPTANCE` |

The tested executable commit `9a357490` is published to both refs (guarded
non-force fast-forward; authenticated readback verified). Later CP03 packet
commits are docs-only and leave the executable subtree byte-identical.

## 1a. Directive 04 Part A (CP03 targeted correction) — carried result

`C03_R1_RESULT = CORRECTED` (mandatory pre-commit conservation gate),
`C03_R2_RESULT = CORRECTED` (exact structural destination validation, never
name-only), `C03_R3_RESULT = CORRECTED` (complete destination/history-protection
validation on reopen with coherent snapshot). Findings reproduced on the
original pinned executable (`d9a35b3c…`/`a0446cd0…`) with evidence preserved;
3 directive defects + 4 additional enforcement gaps corrected. Correction
regression 30 passed; correction causal campaign 8/8 detected+restored (never
committed); full lane **252 passed** (0 fail/error/skip); runner `ok=true`.
Evidence `evidence/CP03-correction/`; report `CP03_TARGETED_CORRECTION_REPORT.md`.

## 2. Directive 03 Part A (CP02 correction) — carried result

`C02_R1..R4_RESULT = CORRECTED` (single truthful audit, effective ancestry,
read linearization, atomicity), `AUDIT_ATOMICITY_RESULT = CORRECTED`,
`ACTOR_PROVENANCE_RESULT = CORRECTED`, `HISTORY_IDENTITY_RESULT = CORRECTED`,
`CORRECTION_REGRESSION = 28 passed`, correction causal mutants 4/4
detected+restored. Evidence `evidence/CP02-correction/`. Interface
`p5-cp02-interface/0.1.1`.

## 3. Source schema identities

`greenhouse_store`: `PRAGMA user_version ≤ 2` (legacy 10-table shape;
current 21-table/34-index/18-trigger shape on reopen). `f02_iot`: `iot_schema_meta`
`f02_iot/1`, `user_version=2`, exact v1 + `registry_extension/1` +
`b23_boundary/1` (+ optional `f02c_projection/4`). `f03_command_ledger`:
`f03_ledger_meta` `f03_command_ledger/9` (`SCHEMA_VERSION=9`). Source pins in
`evidence/CP03/10_source_pins.txt`; full inventory in
`CP03_SOURCE_SCHEMA_INVENTORY.md`.

## 4. Candidate schema identities

Plan `greenhouse_vent_v2` (no candidate marker; source marker is completion);
`f02_iot_v1_candidate` (additive `c03_schema_meta` + `c03_*` views);
`f03_command_ledger_v9_candidate` (additive `c03_schema_meta` +
`c03_f03_ledger_scope`); `cp02_fixture_candidate` (rebuild `c02_membership`
composite crop FK + 5 `c03_c02_*` indexes + marker). Marker component
`p5_cp03_storage_candidate` v1.

## 5. Migration modules

`cp03_interface`, `cp03_digest`, `cp03_subjects`, `cp03_migration`,
`cp03_conservation`, `cp03_constraints`, `cp03_controls`, `cp03_causal`,
`cp03_cases`, `cp03_a6_adoption`, `run_cp03`.

## 6. MIGRATION_SUBJECTS (representative nonempty)

| Family | Subject | Tables | Rows before |
|---|---|---|---|
| greenhouse_store | legacy 10-table + scoped light + vent ops (moving) | 10 | 23 |
| f02_iot | exact v1 + registry_ext + b23_boundary | 49 | 95 |
| f03_command_ledger | ledger v9 seeded cmds | 8 | 5 |
| cp02_candidate_fixture | corrected CP02 fixture (12 tables) | 12 | 97 |

All subjects include tenants/farms/plots/crop sessions/users/memberships,
devices/grants, revoked/inactive records, sessions, nonsecret credential
references, immutable audit/history, provenance. No real credentials, no owner
DB copies.

## 7. NONEMPTY_MIGRATION_RESULTS

4/4 families migrate nonempty with `outcome = migrated`, `conservation_problems
= []`; second invocation `already_applied`, `wrote=False`; post-migration
`foreign_key_check` clean and `integrity_check` ok.

## 8. BEFORE_AFTER_COUNTS / SEMANTIC_DIGEST_CONSERVATION

| Family | before | after | delta | unchanged tables digest-identical |
|---|---|---|---|---|
| greenhouse_store | 23 | 24 | +1 ledger | 9 |
| f02_iot | 95 | 96 | +1 marker | 49 |
| f03_command_ledger | 5 | 6 | +1 marker | 8 |
| cp02_candidate_fixture | 97 | 98 | +1 marker | 11 |

`SEMANTIC_DIGEST_CONSERVATION = PASSED` — proven by canonical logical digests
and full before/after comparison, not counts alone (`CP03_DATA_CONSERVATION.md`).

## 9. Constraint, foreign-key, unique, index/scope results

- `FOREIGN_KEY_RESULTS`: composite/cross-tenant/orphan FK refusals pass
  (cp02 6, f02 3, f03 1, greenhouse 2); `foreign_key_check` clean after
  migration; dangling-FK fail-closed passes.
- `UNIQUE_CONSTRAINT_RESULTS`: duplicate identity refusals pass (cp02 5, f02 3,
  f03 1, greenhouse 3); partial unique active indexes enforced.
- `INDEX_AND_SCOPE_RESULTS`: scoped queries use `c03_c02_*_scope_idx`,
  `c03_c02_membership_active_level`, `c03_c02_device_grant_active`,
  `iot_node_tenant_lifecycle`, `f03_command_ledger` request-identity index,
  `idx_vent_ops_resource`; scope containment all-in-scope, no cross-tenant
  leakage.
- Total refusal/acceptance checks: cp02 24/24, f02 13/13, f03 10/10, greenhouse
  6/6, reopen 5/5.

## 10. INCOMPATIBLE_SCHEMA_REFUSAL / IDEMPOTENCE_RESULTS

- Unknown schema → `UnknownSchemaError`; future version (greenhouse `>2`) →
  refused before any write; F02/F03 shape drift → `SchemaShapeError` with cause;
  F02/F03 validator errors translated (declared classes only, non-validator
  `RuntimeError` not reclassified).
- `IDEMPOTENCE_RESULTS`: repeat `migrate()` → `already_applied`, `wrote=False`,
  destination validates, logical state unchanged (all 4 families).

## 11. ROLLBACK_RESULTS / CONCURRENCY_RESULTS

- `ROLLBACK_RESULTS`: 17 fault points inject failure after real intermediate
  modification; rollback restores original state; 4 crash-rollback controls
  (abortive child close, WAL) restore byte-identical DB sha256 and stay
  unmigrated; subsequent migration succeeds.
- `CONCURRENCY_RESULTS`: 10/10 controls pass — competing identity insertions
  (one commit, one `IntegrityError`), competing migrators race
  (`migrated`+`already_applied`), competing writer holds lock (blocks then
  proceeds), competing writer rollback, concurrent conflicting updates (final =
  initial+2, no lost update), constraint-failure rollback. Barriers + separate
  connections, no sleep races.

## 12. CONSTRAINT_CAUSAL_RESULTS (T12)

9 genuine mutants detected behaviorally + restored; never committed
(`mutant_committed=False`): M1 FK precondition, M2 transaction rollback, M3
windowed identity rule, M4 CP02 crop FK, M5 CP02 active-level uniqueness, M6
light projection conservation, M7 CP02 status CHECK, M8 future-version refusal,
M9 CP02 device-grant uniqueness. Categories covered: composite FK fence, unique
identity/duplicate refusal, rollback/migration atomicity, incompatible
version refusal. Preserves CP02 authorization mutants M1..M7.

## 13. A6_APPLICABILITY_RESULT

The same seven `A6_INT_01` predicates (reusing `cp02_a6_adoption.reconcile`)
apply to all 6 CP03 artifact kinds; enforcement controls positive pass / all
negatives fail; actual CP03 family (4) and constraint (53) records reconcile
passed. `A6_INT_01` remains `OPEN_BLOCKING_APPLICABLE_REUSE`;
`B23_SPECIFIC_NEGATIVE_CAUSE = NOT_ESTABLISHED`; `global_closure_claimed =
false`. Owner production decisions pending.

## 14. OWNER_DECISIONS_PENDING / SHARED_ADOPTION_PROPOSAL

Pending: A6-D03..D07, A6-D09, A6-D10, A6-G01..G17 (identity/membership/role,
ownership, storage consolidation, migration/rollback policy, backup/RPO/RTO).
`SHARED_ADOPTION_PROPOSAL = CP03_CENTRAL_ADOPTION_PROPOSAL.md` (P5-ADOPT-03,
unapplied — no shared path patched).

## 15. RUNTIME_CLASS

`BOUNDED_DEVELOPMENT_ENV` — Debian GNU/Linux 12 x86_64, CPython 3.11.2
(`/tmp/p5venv`), SQLite 3.40.1, OpenSSL 3.0.20. No P1 runtime equivalence
claimed.

## 16. ACTUAL_TEST_COMMANDS / COLLECTION_COUNTS / TEST_COUNTS

- Full P5 lane: `pytest tests/parallel/p5_storage_auth -q --junitxml=…` →
  **220 collected / 220 passed** (0 failed/error/skipped), 56.51s
  (`04_test-results.txt`, `03_junit-cp03-full-lane.xml`, `02_collection.txt`).
- Dedicated CP03: `pytest tests/parallel/p5_storage_auth/test_cp03_{migration,constraints,causal,a6_adoption}.py`
  → **50 collected** = 27 migration + 15 constraints + 2 causal + 6 A6
  (`05_cp03_dedicated_collection.txt`).
- Focused existing storage/migration/authority suites (sanity, NOT counted
  toward CP03): **266 passed**, 1 warning (`06_focused_existing_regression.txt`).
- CP03 runner: `run_cp03.py --repo-root . --output …/07_cp03_runner.json` →
  exit 0, `ok=true`; 4 family cases, constraints pass, 10 controls, A6 pass,
  9/9 causal detected+restored.

## 17. FAILED_OR_UNRUN

None in CP03. Note: the pre-existing unrelated existing test
`tests/test_m3_e_vent_cp03cb_review.py::test_b_r3_concurrent_store_initialization_is_safe_and_preserves_history`
fails identically at the published base `709eb676` (outside the P5 write fence,
`services/` untouched); recorded, not fixed. All CP03 test files have no
skip/xfail.

## 18. REQUIREMENT_BY_REQUIREMENT_STATUS (CP03 delta)

- **Primary (12):** T01..T07, T11 `BOUNDED_CANDIDATE_PARTIAL` (unchanged; CP03
  adds storage-conservation corroboration only); **T08 `BOUNDED_CANDIDATE_PARTIAL`**
  (constraint + rollback controls + causal mutants); **T09 `BOUNDED_CANDIDATE_PARTIAL`**
  (4 representative nonempty migrations, conservation, idempotence);
  **T12 `BOUNDED_CANDIDATE_PARTIAL`** (9 constraint/migration causal mutants +
  preserved CP02 authorization mutants). **T10** (CP04-primary backup/restore)
  remains `EXISTING_PARTIAL`: CP03 proves crash-rollback/WAL-recovery in its
  controls but does not claim WAL backup/restore or corrupt-input backup
  rejection; deferred to CP04.
- **Auxiliary (12):** unchanged statuses; CP03 does not regress them.

Exact per-control evidence dimensions are authoritative in
`REQUIREMENT_MATRIX.json`/`.csv` (`status_cp03` and the added CP03 dimension
updates).

## 19. SCOPE

All CP03 work is confined to `docs/M3/parallel/P5-storage-auth/**`,
`scripts/parallel/p5_storage_auth/**` and `tests/parallel/p5_storage_auth/**`.
The executable increment `709eb676 → 9a357490` is 15 files (§21); CP03 packet
docs and durable evidence/CP03 are added by the following docs-only commit.
`PATH_ALLOWLIST_RESULT = PASS` (§22).

## 20. TESTED_EXECUTABLE_HEAD/TREE

`9a3574907d6f5fbda2b65970f023cbfa4ec754b6` / `95f3f059d37357d9da7cc6c2de8ebb1f422481c1`
(tree; parent `a3d50ed3…`). Executable subtree OIDs:
`scripts/parallel/p5_storage_auth` `393e69fc…`, `tests/parallel/p5_storage_auth`
`253fbc09…` at the tested commit.

## 21. CHANGED_FILES (709eb676 → 9a357490: 15 files, all inside write fence)

CP03 modules (11): `cp03_a6_adoption.py`, `cp03_cases.py`, `cp03_causal.py`,
`cp03_conservation.py`, `cp03_constraints.py`, `cp03_controls.py`,
`cp03_digest.py`, `cp03_interface.py`, `cp03_migration.py`, `cp03_subjects.py`,
`run_cp03.py`.
CP03 tests (4): `test_cp03_a6_adoption.py`, `test_cp03_causal.py`,
`test_cp03_constraints.py`, `test_cp03_migration.py`.
(CP02-correction docs/evidence were in `evidence/CP02-correction/` and the prior
published increment `709eb676`; CP03 packet docs/evidence are added by the
docs-only commit following `9a357490`.)

## 22. PATH_ALLOWLIST_RESULT

`PASS` — `git diff --name-status 709eb676..9a357490` = 15 files, all within
`docs/M3/parallel/P5-storage-auth/**`, `scripts/parallel/p5_storage_auth/**`,
`tests/parallel/p5_storage_auth/**`; 0 disallowed (`evidence/CP03/11_scope_and_allowlist.txt`).

## 23. PROTECTED_REFS / MANIFEST / PUBLICATION

- `PROTECTED_REFS_BEFORE_AFTER`: both refs `709eb676` → `9a357490` (guarded
  non-force fast-forward; expected-old `709eb676…`). No other protected ref
  touched. `MERGE_PERFORMED=FALSE`, `PRODUCTION_APPROVED=FALSE`,
  `GENERAL_CENTRAL_APPROVAL=FALSE`, `G01_INTEGRATED_ACCEPTANCE=FALSE`.
- `MANIFEST_PATH`: `docs/M3/parallel/P5-storage-auth/HANDOFF_MANIFEST.json`;
  entries + sha256 recorded there (manifest excludes its own final commit SHA).
- `PUBLISHED_HEAD/TREE/PARENT` and `AUTHENTICATED_READBACK`: recorded in §24
  once the docs-only packet commit is published.

## 24. Publication (docs-only packet commit, post `9a357490`)

The CP03 packet (this report + 6 CP03 docs + updated
STATUS/SOURCE_INVENTORY/REQUIREMENT_MATRIX/INTERFACE_REGISTER/
P2_DISCREPANCY_REGISTER/PATH_ALLOWLIST/CHANGELOG/CHECKPOINT_RESUME/
HANDOFF_MANIFEST + evidence/CP03) is published as a docs-only commit on top of
`9a357490`; executable subtrees remain byte-identical. `PUBLISHED_HEAD/TREE/PARENT`,
`AUTHENTICATED_READBACK`, `OFFICIAL_REF_FINAL_HEAD`, `EXECUTION_REF_FINAL_HEAD`
are recorded in the addendum below after the authenticated readback.

## 25. WORKTREE_STATUS / FINAL FLAGS

Clean worktree after publication. `MERGE_PERFORMED=FALSE`,
`PRODUCTION_APPROVED=FALSE`, `GENERAL_CENTRAL_APPROVAL=FALSE`,
`G01_INTEGRATED_ACCEPTANCE=FALSE`, `A5_A6_INT_01_CLOSED=FALSE`.

## 25a. Directive 04 publication addendum (CP03 correction)

- **CORRECTION EXECUTABLE COMMIT:** `7ea1a98c578033982e84122e323b7dd9593faf51`
  (tree `b4a9bab2…`, parent `5c260278…`); executable subtrees
  `scripts/parallel/p5_storage_auth/**`, `tests/parallel/p5_storage_auth/**`.
- Correction docs/evidence packet is a docs-only commit on top of the
  correction executable; executable subtrees stay byte-identical.
- `C03_R1/R2/R3_RESULT = CORRECTED`; interface `p5-cp03-interface/0.1.1`.
- Non-claims unchanged (not production migration, not Central approval, not
  merge; `A6_INT_01=OPEN_BLOCKING_APPLICABLE_REUSE`).
- **CORRECTION PACKET COMMIT (docs-only):** `a83a5fcbdb99ce7a02f02fcfebd5d63ad0605e76`
  (tree `416719d21d22091c235d1d7131c5a27683d0de30`, parent `7ea1a98c578033982e84122e323b7dd9593faf51`), 35 files, only under
  `docs/M3/parallel/P5-storage-auth/**`; executable subtrees byte-identical to
  `7ea1a98c` (`scripts/parallel/p5_storage_auth` `2f8d4e0d…`,
  `tests/parallel/p5_storage_auth` `fd9dfb97…`).
- **PROTECTED_REFS_BEFORE_AFTER:** both `arena/f5cabea4-agrisence` and
  `parallel/p5-g01-storage-auth` advanced `5c2602786f454da8815ccc84c6067a756c2faa04` → `a83a5fcbdb99ce7a02f02fcfebd5d63ad0605e76` by guarded
  **non-force** fast-forward (expected-old verified for both refs; ancestry
  verified; no force, no history rewrite, no merge).
- **AUTHENTICATED_READBACK (gh api):**
  - `git/ref/heads/arena/f5cabea4-agrisence` → `a83a5fcbdb99ce7a02f02fcfebd5d63ad0605e76`
  - `git/ref/heads/parallel/p5-g01-storage-auth` → `a83a5fcbdb99ce7a02f02fcfebd5d63ad0605e76`
  - `git/commits/a83a5fcbdb99ce7a02f02fcfebd5d63ad0605e76` → tree `416719d21d22091c235d1d7131c5a27683d0de30`, parent `7ea1a98c578033982e84122e323b7dd9593faf51`, 35 files.
- **OFFICIAL_REF_FINAL_HEAD = EXECUTION_REF_FINAL_HEAD = `a83a5fcbdb99ce7a02f02fcfebd5d63ad0605e76`.**
- **WORKTREE_STATUS:** clean after publication.
- **EXACT_NEXT_ACTION:** begin Directive 04 Part B CP04
  (`P5_CP04_BACKUP_RESTORE_HISTORY_AND_AUDIT`; P5-T10/T11 primary; CP05 NOT
  authorized).

## 26. Remaining CP04 and integrated G01 gates

- CP04 (`P5_CP04_BACKUP_RESTORE_HISTORY_AND_AUDIT`): WAL-consistent backup/
  restore, corrupt-input backup rejection, further historical audit/pagination
  controls (P5-T10 primary).
- CP03 exit conditions met; do not advance to CP04 without independent Central
  review.
- EXACT_NEXT_CP = `P5_CP04_BACKUP_RESTORE_HISTORY_AND_AUDIT`.

---

## 27. Publication addendum (authenticated readback)

- **TESTED_EXECUTABLE_HEAD/TREE** (unchanged by the docs-only packet commit):
  `9a3574907d6f5fbda2b65970f023cbfa4ec754b6` / `95f3f059d37357d9da7cc6c2de8ebb1f422481c1`
  (parent `a3d50ed320278805ba46cbc6e39251aae98b539d`).
- **CP03 packet commit (docs-only):** `73056262d9a7858c7720f9f632e2f2549028d05d`
  (tree `c6944f74cf3b47386b03d8dc05580807548083b0`, parent `9a357490…`),
  39 files changed, only under `docs/M3/parallel/P5-storage-auth/**`;
  executable subtree OIDs identical to `9a357490` (`scripts/parallel/p5_storage_auth`
  `393e69fc…`, `tests/parallel/p5_storage_auth` `253fbc09…`).
- **PUBLISHED_HEAD/TREE/PARENT:** `73056262…` / `c6944f74…` / `9a357490…`.
- **PROTECTED_REFS_BEFORE_AFTER:** both `arena/f5cabea4-agrisence` and
  `parallel/p5-g01-storage-auth` advanced `9a357490` → `73056262` by guarded
  **non-force** fast-forward (no force, no history rewrite, no merge).
- **AUTHENTICATED_READBACK (gh api):**
  - `git/ref/heads/arena/f5cabea4-agrisence` → `73056262d9a7858c7720f9f632e2f2549028d05d`
  - `git/ref/heads/parallel/p5-g01-storage-auth` → `73056262d9a7858c7720f9f632e2f2549028d05d`
  - `git/commits/73056262…` → tree `c6944f74…`, parent `9a357490…`, 39 files,
    9795 insertions.
- **OFFICIAL_REF_FINAL_HEAD = EXECUTION_REF_FINAL_HEAD = `73056262d9a7858c7720f9f632e2f2549028d05d`.**
- **MANIFEST:** `docs/M3/parallel/P5-storage-auth/HANDOFF_MANIFEST.json`
  (regenerated after this addendum by the final docs-only commit; entry count
  and sha256 recorded in the session return; self-hash and own final commit
  SHA excluded).
- **WORKTREE_STATUS:** clean after publication.
- **MERGE_PERFORMED=FALSE**, **PRODUCTION_APPROVED=FALSE**,
  **GENERAL_CENTRAL_APPROVAL=FALSE**, **G01_INTEGRATED_ACCEPTANCE=FALSE**.
- **EXACT_NEXT_ACTION:** independent Central review of CP03 before any CP04 work.
- **EXACT_NEXT_CP = `P5_CP04_BACKUP_RESTORE_HISTORY_AND_AUDIT`** (not started).
