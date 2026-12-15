> **CP05 R1 update:** CP05 R1: process-local trusted fixture freshness binding and SQLite writer guard; 326 P5 tests pass. F04 governing pin checks fail (2), broker probes skipped (3); no acceptance claimed.

# P5 — CHANGELOG

## CP01 — `P5_CP01_SOURCE_AND_CONTRACT_INVENTORY` (bounded synthetic-only)

**Entry:** `parallel/p5-g01-storage-auth` @ `3649cc69e16ecd49d80ca08a0bf806738a1f888f`
**Tested executable commit:** `1f196c7a6ac7d980f8934e506a9821d0319b3702` (tree `4d15ae2c2a83c8b6ead77a16c93fca7e1e8fe415`)

### Executable commits (local, execution branch)

1. `60a9b16d50a97a115a59bf569219d7dcaa09caeb` (tree `6794a3fb6d10ef7cf489187bc990fe7b4e5925a3`) —
   first executable candidate: CP01 harness package + tests.
2. `1f196c7a6ac7d980f8934e506a9821d0319b3702` (tree `4d15ae2c2a83c8b6ead77a16c93fca7e1e8fe415`) —
   resolve git root for causal subject extraction (adds `_git_root` in `run_cp01.py` and the
   test's `git rev-parse --show-toplevel`). **This is the final tested executable commit.**

### Added — harness (`scripts/parallel/p5_storage_auth/`)

- `__init__.py` — package docstring (bounded synthetic-only harness).
- `cp01_fixture.py` — private `/tmp` sandbox builder through accepted primitives + `logical_state_digest`.
- `cp01_f02_authority.py` — positive, 9 denial cases, bounded revocation observation.
- `cp01_f03_admission.py` — positive, 8 denial cases, ledger digest.
- `cp01_causal.py` — disposable `/tmp` mutant causal control (mutant never committed).
- `run_cp01.py` — CLI runner (`--repo-root/--output/--skip-causal`).

### Added — tests (`tests/parallel/p5_storage_auth/`)

- `conftest.py`, `test_cp01_f02_authority.py`, `test_cp01_f03_admission.py`,
  `test_cp01_causal_control.py`.

### Results

- Harness: **23 collected / 23 passed** (`evidence/CP01/06_test-results.txt`).
- Runner: `ok=true`; F02 denials 9/9; F03 denials 8/8; causal pristine YES / mutant NO / rebuilt YES.

### Added — packet documents (`docs/M3/parallel/P5-storage-auth/`)

- `STATUS.md`, `STATUS.json`
- `GOVERNING_SOURCE_INVENTORY.md`
- `SOURCE_INVENTORY.md`
- `REQUIREMENT_MATRIX.json`, `REQUIREMENT_MATRIX.csv`
- `INTERFACE_REGISTER.md` (`p5-interface-register/0.1.0-draft`, lane-reviewed draft only)
- `P2_DISCREPANCY_REGISTER.md`
- `PATH_ALLOWLIST.md`
- `PATCH_PROPOSALS.md` (unapplied only)
- `HANDOFF_MANIFEST.json`
- `CHANGELOG.md`, `README.md`, `RECOVERY.md`
- `evidence/CP01/**` (evidence files 00–14, junit XMLs, sanitized logical outputs, causal record)

### Not changed

- No file outside the P5 allowlist was modified. No shared source, migration, conftest, CI or
  dependency change. No production authn/authz or identity store. No merge/force-push.
- A6, A5, `A6_INT_01`, and historical A6_INT_01 residuals are untouched.

### Known limitations / disclosures

- The verbatim Directive 01 text was not persisted; `P5-T01..T12` titles/obligations in
  `REQUIREMENT_MATRIX` are a reconstruction grounded in source (only P5-T01 and P5-T05 are quoted
  verbatim by name in the harness). See `REQUIREMENT_MATRIX.json` `provenance_note`.
- Development runtime is Debian 12 / CPython 3.11.2 / SQLite 3.40.1 / OpenSSL 3.0.20 in a
  disposable `/tmp/p5venv`; it is **not** the historical P1 qualified runtime and not claimed as such.

## CP02 entry — targeted CP01 correction (`P5_CP02_AUTHORIZATION_AND_MEMBERSHIP_CORE`, docs-only increment)

**Entry head:** `b4d1a0c6fbc6d946f7c30d6d2e39a6be7f272dd4` (tree `4f9c1c4d…`)
**Tested executable commit (unchanged):** `1f196c7a6ac7d980f8934e506a9821d0319b3702`

Triggered by `CP01_REQUIREMENT_MAPPING = CORRECTION_REQUIRED` (Directive 02 §4).

### Added

- `authority/P5_CONTROL_BASELINE_V1.json` — restored P5-T01..T12 exact titles
  (authoritative), seven requirement dimensions, A6 pins, authorization flags.
- `authority/DIRECTIVE_02.md` — durable Directive 02 operating record.
- `authority/CHECKPOINT_RESUME.md` — resume note.
- `CP01_CORRECTION_REPORT.md` — what was wrong, restored mapping, withdrawn
  claims, JUnit filename reconciliation, unavailable raw receipts.
- `evidence/CP01/07_junit-cp01-harness.alias.txt` — explicit JUnit alias pointer.

### Changed (docs-only; historical evidence not rewritten)

- `REQUIREMENT_MATRIX.json` / `.csv` — restored exact control titles; seven
  separated dimensions per requirement; auxiliary IDs `P5-A01..P5-A07`; `T08`
  and `T12` `EXISTING_VERIFIED` withdrawn to `EXISTING_PARTIAL`; status
  vocabulary drops `EXISTING_VERIFIED`, adds `BOUNDED_CANDIDATE_PARTIAL`.
- `STATUS.md` / `STATUS.json` — correction result recorded; CP02 in progress.
- `evidence/CP01/test-summary.json` — additive `filename_alias` note
  (`junit-cp01-harness.xml` → `07_junit-cp01-harness.xml`); counts unchanged.
- `README.md`, `RECOVERY.md`, `PATH_ALLOWLIST.md`, `HANDOFF_MANIFEST.json`
  refreshed for the correction increment and authority files.

### Withdrawn

- Reconstructed CP01 control titles (non-authoritative).
- `P5-T08` / `P5-T12` `EXISTING_VERIFIED` claims.

### Not changed

- CP01 executable commits `60a9b16d` → `1f196c7a`; executable tree `4d15ae2c`.
- CP01 evidence files 00–17 content (except additive alias note); no shared
  source, config, or other-lane change; no force push or history rewrite.

## CP02 — `P5_CP02_AUTHORIZATION_AND_MEMBERSHIP_CORE` (bounded candidate)

**CP02 entry head:** `b4d1a0c6…` · **Tested executable:** `97954ad38b77f19abf336ec458cab128b3e49405` (tree `04ae72d0dee1ddc5ee4dc98b57995f4e00c83a56`)

### Executable increments (execution branch)

1. `97258d9df20a30b7aebe7cefdf533fd5372454b3` — harden `cp01_causal.py` (Directive 02 §5):
   typed refusal class + stable expected reason, unrelated-exception FAIL, valid-authority
   positive control, injected-unrelated-error control (no false security PASS); `run_cp01.py`
   records the unrelated-error control; `test_cp01_causal_control.py` asserts the typed contract.
2. `532eec928f426fc105832ea5575221b5a27a10c6` — CP02 candidate: `cp02_interface.py`,
   `cp02_fixture_db.py`, `cp02_principal.py`, `cp02_authorization.py`, `cp02_revocation.py`,
   `cp02_audit.py`, `cp02_cases.py`, `cp02_a6_adoption.py`, `cp02_causal.py`, `run_cp02.py` +
   tests `test_cp02_{authorization,revocation_controls,a6_adoption,causal_mutations}.py`.
3. `97954ad38b77f19abf336ec458cab128b3e49405` — causal subject copy uses `--noconftest` so the
   self-contained discriminating tests avoid the shared F04 `tests/conftest.py`. **Tested executable.**

### CP02 results (bounded synthetic)

- Full P5 lane: **134 collected / 134 passed** (0 failed/error/skipped).
- CP02 cases: 75/75 expected reason, one audit row each, domain unchanged on denials.
- Revocation/concurrency: 6/6 deterministic controls. Audit/non-disclosure: 3/3.
- Causal authorization mutants: 3/3 detected (behavioural) + restored; never committed.
- A6_INT_01 applicability: 7 predicates × 6 artifact kinds, positive + negative controls pass;
  75 actual CP02 records reconciled passed; A6_INT_01 stays `OPEN_BLOCKING_APPLICABLE_REUSE`.
- Focused existing sanity (not counted): f02 registry 26, sessions 60, managed 11, f03 isolated 40,
  matrix 17, f01 d1 71, A06 12 = 237.

### Added — packet documents

`CP02_ARCHITECTURE.md`, `REQUIREMENT_TO_TEST_CROSSWALK.md`, `CP02_THREAT_MODEL.md`,
`CP02_IMPLEMENTATION_RECORD.md`, `CP02_REVOCATION_TRANSACTION_POLICY.md`,
`A6_ADOPTION_APPLICABILITY_MATRIX.md`; `INTERFACE_REGISTER.md` → `0.2.0-draft` (adds IR-06);
updated `P2_DISCREPANCY_REGISTER.md`, `REQUIREMENT_MATRIX.*`, `STATUS.*`, `README.md`,
`RECOVERY.md`, `PATH_ALLOWLIST.md`, `HANDOFF_MANIFEST.json`; `evidence/CP02/**`.

### Not changed / not claimed

No shared source/config/schema/API/requirements change; no P2 mock promoted; no production auth,
role policy, migration, backup/restore or causal constraint mutation (deferred to CP03).
No merge/force-push/history rewrite. A6_INT_01 not closed; A6/A5 untouched.


## CP02 targeted correction — Directive 03 Part A (entry `a7d49646`)

**Corrected executable:** `4563769a9d4a3bff8df1ced1526a9cad3483464d` (tree `1c2aad7a385966f901395a4a9ec06ad09eb2eee1`)

- C02-R1/R2: single truthful final decision audit; operation input validated before
  recording outcome; denied operations never carry an ALLOW audit.
- C02-R3: effective record ancestry from the stored record row; optional crop claim
  can only narrow/match; closed-crop history readable for `history` under current
  membership; `olga` crop-limited fixture user added.
- C02-R4: bounded read linearization (read-snapshot pre-check + BEGIN IMMEDIATE
  finalization re-verify; both deterministic orderings; target `record_uid` pin).
- §8A mutation+success audit atomicity (one transaction); §8B actual actor + correlation
  in history rows; §8C `record_uid` identity, event-time scope, re-parent refusal,
  scope-bound history pagination.
- Interface `p5-cp02-interface/0.1.1`; register `p5-interface-register/0.2.1-draft` (IR-07).
- Tests: `test_cp02_correction.py` (28), `cp02_correction_causal.py` (4 mutants M4..M7),
  `cp02_cases` +5 (80), full lane **170 passed**, CP02 runner ok, CP01 runner ok.
- Evidence: `evidence/CP02-correction/` (00–13). No shared source/config/requirements change.

## CP03 — Directive 03 Part B (`P5_CP03_STORAGE_AND_MIGRATIONS`, bounded candidate)

**Entry (CP02-correction published head):** `709eb6767545324c848fb8a0a04c4207d590efe5`
**Executable increments:** `432bb3b0` (candidate core: 4 families, conservation,
constraints, controls, 7-mutant causal) → `a3d50ed3` (typed F02/F03 validator
translation, M8/M9, 3 concurrency/rollback controls) → **`9a357490`** (A6 strict
adoption + runner `a6_adoption`, M1..M9) = **tested executable** (tree
`95f3f059`, parent `a3d50ed3`).

### Added — CP03 modules (`scripts/parallel/p5_storage_auth/`)

- `cp03_interface.py` (`p5-cp03-interface/0.1.0`), `cp03_digest.py`,
  `cp03_subjects.py`, `cp03_migration.py` (17 fault points, idempotent,
  single-transaction), `cp03_conservation.py`, `cp03_constraints.py`,
  `cp03_controls.py` (10 controls), `cp03_causal.py` (9 mutants),
  `cp03_cases.py`, `cp03_a6_adoption.py`, `run_cp03.py`.

### Added — CP03 tests (`tests/parallel/p5_storage_auth/`)

- `test_cp03_migration.py` (27), `test_cp03_constraints.py` (15),
  `test_cp03_causal.py` (2), `test_cp03_a6_adoption.py` (6) = **50 dedicated**.

### Results

- Full P5 lane **220/220 passed** (0 fail/error/skip); dedicated CP03 50;
  focused existing storage/migration/authority sanity **266 passed** (not
  counted toward CP03). CP03 runner `ok=true`.
- 4 representative nonempty migrations; conservation by canonical digests;
  constraint checks (cp02 24, f02 13, f03 10, greenhouse 6, reopen 5, dangling
  FK 1); 10 concurrency/transaction/crash controls; 9/9 causal mutants
  detected+restored; A6 reconciliation passed (same 7 predicates).
- Pre-existing unrelated failing existing test
  `tests/test_m3_e_vent_cp03cb_review.py::test_b_r3_…` reproduces at base
  `709eb676` (outside fence) — recorded, not fixed.

### Added — CP03 packet documents

`CP03_STORAGE_ARCHITECTURE.md`, `CP03_SOURCE_SCHEMA_INVENTORY.md`,
`CP03_MIGRATION_CONTRACT.md`, `CP03_DATA_CONSERVATION.md`,
`CP03_TRANSACTION_AND_ROLLBACK_POLICY.md`, `CP03_CONSTRAINT_MATRIX.md`,
`CP03_CENTRAL_ADOPTION_PROPOSAL.md`, `CP03_FINAL_REPORT.md`; updated
`STATUS.md/.json`, `SOURCE_INVENTORY.md`, `REQUIREMENT_MATRIX.json/.csv`
(`status_cp03`; T08/T09/T12 → `BOUNDED_CANDIDATE_PARTIAL`, T10 stays
`EXISTING_PARTIAL`), `INTERFACE_REGISTER.md` (`0.2.2-draft`, IR-08),
`P2_DISCREPANCY_REGISTER.md`, `PATH_ALLOWLIST.md`, `CHANGELOG.md`,
`A6_ADOPTION_APPLICABILITY_MATRIX.md`, `authority/CHECKPOINT_RESUME.md`,
`HANDOFF_MANIFEST.json`; `evidence/CP03/**` (00–18).

### Classification / non-claims

`PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_MIGRATION` /
`NOT_SHARED_API_IMPLEMENTATION` / `NOT_LANE_ACCEPTANCE`. No shared path patched;
no storage-engine change; no G01 acceptance / Central approval / merge;
`A6_INT_01` stays `OPEN_BLOCKING_APPLICABLE_REUSE`; `B23_SPECIFIC_NEGATIVE_CAUSE`
`NOT_ESTABLISHED`. Next: `P5_CP04_BACKUP_RESTORE_HISTORY_AND_AUDIT` (not started,
pending independent Central review).

## CP03 targeted correction — Directive 04 Part A (`C03-R1/R2/R3`, bounded)

**Entry head:** `5c2602786f454da8815ccc84c6067a756c2faa04` (CP03 + addendum)
**Corrected executable commit:** `7ea1a98c578033982e84122e323b7dd9593faf51`
(tree `b4a9bab2d74e032932e78a944ab8f63fc852968b`, parent `5c260278`)
**Interface:** `p5-cp03-interface/0.1.1` (was `0.1.0`).

### Findings reproduced on the original pinned executable (`d9a35b3c…`/`a0446cd0…`)

- C03-R1: conservation failure after write → migration still committed (`migrated`, marker present).
- C03-R2: same-name non-unique index replacing a candidate unique index → `already_applied`.
- C03-R3: dropped immutable history trigger on reopen → `already_applied`.
- Additional gaps found while reviewing all four families: F02 candidate view weakened;
  candidate marker trigger recreated with no-op body; legacy-migrated greenhouse mandatory
  index dropped; F02 embedded GreenhouseStore trigger dropped (all previously accepted).

### Corrections (executable at `7ea1a98c`)

- `cp03_migration.py`: C03-R1 pre-commit conservation gate (BEFORE snapshot under owned
  write lock → apply → exact structural destination validation → authoritative AFTER
  snapshot → `cp03_conservation.verify_migration` → COMMIT only if passed; typed
  `ConservationError` + full rollback; verifier exception rolls back+propagates; no bypass
  (`verify_conservation` must be `True`); exact `applied_at_utc` passed). C03-R2 exact
  structural destination validation via new `cp03_schema_validation.py`. C03-R3 complete
  reopen/history validation in one coherent snapshot (28 CP02 objects; 46 greenhouse
  producer-reference objects; embedded F02 greenhouse; integrity/FK). Record fields
  `destination_validation`, `conservation_gate`.
- `cp03_schema_validation.py` (new): producer-derived references + normalized stored DDL
  and SQLite introspection (`object_structure`, `compare_objects`, `assert_view_exact`).
- `cp03_interface.py`: 3 policy constants (`CONSERVATION_GATE_POLICY`,
  `DESTINATION_VALIDATION_POLICY`, `REOPEN_VALIDATION_POLICY`), version `0.1.1`.
- `cp03_correction_causal.py` (new): 8 correction mutants DC1..DC8.
- Tests: `test_cp03_correction.py` (30), `test_cp03_correction_causal.py` (2).

### Results

- Correction regression **30 passed**; correction causal **8/8** detected+restored
  (mutants never committed); original CP03 causal still **9/9**.
- Full P5 lane **252 passed** (0 fail/error/skip); CP03 dedicated **82** = 27+15+2+6+30+2.
- Incremental pre-commit fix lane 220 passed; focused existing sanity 266 passed.
- CP03 runner `ok=true`; 4/4 family cases, 53/53 constraint checks, 10/10 controls,
  A6 reconciliation passed; `A6_INT_01=OPEN_BLOCKING_APPLICABLE_REUSE`.
- Pre-existing vent regression still fails identically at base `709eb676` — recorded,
  NOT fixed, NOT claimed resolved.
- Evidence `evidence/CP03-correction/` (01–14); report
  `CP03_TARGETED_CORRECTION_REPORT.md`. Prior `evidence/CP03/**` immutable.

### Classification / non-claims

`PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_MIGRATION` /
`NOT_SHARED_API_IMPLEMENTATION` / `NOT_LANE_ACCEPTANCE`. All approval/merge flags false.
Next: `P5_CP04_BACKUP_RESTORE_HISTORY_AND_AUDIT` (Directive 04 Part B; CP05 not authorized).

## P5_CP04_BACKUP_RESTORE_HISTORY_AND_AUDIT (Directive 04 Part B) — 2026-12-15

### Recovery (Directive 04 RESUME 01, Case A)
- Sandbox reset to base `3649cc69`; working tree carried 6 unpublished CP04 modules.
  Recovery artifact `P5_CP04_unpublished_recovery_only.txt` (174359 bytes, sha256
  `a15dc85c…`) matched expected and was **NOT re-applied**. HEAD realigned to
  published head `aa043b90`; six module sha256 verified exact.
- Recovery increment `89633437` (tree `e1195711`): 6 recovered modules
  (`cp04_interface`, `cp04_backup`, `cp04_restore`, `cp04_history`,
  `cp04_backup_controls`, `cp04_a6_adoption`) + `authority/DIRECTIVE_04_RESUME_01.md`
  + `evidence/CP04/01_recovery_receipt.txt` — labeled CP04_RECOVERED_SOURCE_UNQUALIFIED.
- Runtime restored: `/tmp/p5venv` (CPython 3.11.2, SQLite 3.40.1, OpenSSL 3.0.20,
  pytest 9.2.0, rfc8785 0.1.4; + fastapi/httpx/python-multipart/Pillow for focused
  existing suites). NOT a P1 rebuild.

### Executable (tested executable `dbf36d10`, parent `2ededf90`)
- `cp04_causal.py` (new): 7 discriminant mutants M1..M7 (artifact SHA256, manifest
  backup_id consistency, schema/destination verification, revocation restore gate,
  history tenant scope, history digest conservation, denied-audit outcome coupling).
- `run_cp04.py` (new): runner for backup/restore controls, history controls, A6
  reconciliation and causal campaign.
- Tests (new): `test_cp04_backup.py` (16), `test_cp04_restore.py` (5),
  `test_cp04_history.py` (9), `test_cp04_a6_adoption.py` (7), `test_cp04_causal.py` (2).
- Interface `p5-cp04-interface/0.1.0`; manifest schema `p5-cp04-backup-manifest/v1`;
  register `p5-interface-register/0.2.3-draft` (IR-09).

### Results
- Backup/restore controls **7/7** pass; representative backup subjects 6 (all four
  families pre/post migration); 15 corruption/wrong-subject refusals; 8 restore
  target/source refusals; 6 semantic corruption refusals; revocation cases A–E pass;
  real WAL snapshot linearization pass (no checkpoint forced).
- History/audit/pagination controls **8/8** pass.
- CP04 causal campaign **7/7** detected+restored (never committed).
- A6 strict adoption: 9 CP04 artifact kinds; **49** actual CP04 attestations reconcile
  passed; `A6_INT_01=OPEN_BLOCKING_APPLICABLE_REUSE`; B23 `NOT_ESTABLISHED`.
- Full P5 lane **292 passed**; dedicated CP04 **40**; runner `ok=true`; focused
  existing sanity 266 passed (not counted). Pre-existing vent regression still fails
  identically (recorded, NOT fixed).
- Evidence `evidence/CP04/` (01–17); docs `CP04_*.md` (7).

### Classification / non-claims
`PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_BACKUP_RESTORE_POLICY` /
`NOT_PRODUCTION_AUTHENTICATION` / `NOT_SHARED_API_IMPLEMENTATION` /
`NOT_LANE_ACCEPTANCE`. All approval/merge/production flags false.
`EXACT_NEXT_CP = P5_CP05_FOCUSED_REGRESSION_AND_BOUNDED_HANDOFF` (not begun).
