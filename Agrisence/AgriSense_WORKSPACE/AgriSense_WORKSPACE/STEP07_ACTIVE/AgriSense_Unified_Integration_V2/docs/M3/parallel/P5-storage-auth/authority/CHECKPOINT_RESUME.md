# Checkpoint Resume — P5 / G01

Durable resume note for the P5 storage/auth lane. Read this first after any
session boundary.

## Identity

| Item | Value |
|---|---|
| Repository | `abdelrahmanmohamedhafez7-droid/Agrisence` |
| Lane / Group | P5 / G01 |
| Official ref | `parallel/p5-g01-storage-auth` |
| Execution ref | `arena/f5cabea4-agrisence` |
| Initial base | `3649cc69e16ecd49d80ca08a0bf806738a1f888f` |
| ACTIVE_ROOT | `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2` |
| Write fence | `docs/M3/parallel/P5-storage-auth/**`, `scripts/parallel/p5_storage_auth/**`, `tests/parallel/p5_storage_auth/**` |

## Authoritative control baseline

`docs/M3/parallel/P5-storage-auth/authority/P5_CONTROL_BASELINE_V1.json`
(restored P5-T01..T12 titles — verbatim, not reinterpretable).

The Directive 02 operating record is `authority/DIRECTIVE_02.md`. Directive 01
verbatim text was **not recovered** and is not fabricated.

## CP01 (published, corrected)

- Official = execution = `b4d1a0c6` (tree `4f9c1c4d`, parent `f1331c63`).
- Tested executable: `1f196c7a` (tree `4d15ae2c`); later commits docs-only.
- Evidence: `evidence/CP01/`.
- CP01 executable evidence: `ACCEPTED_BOUNDED_SYNTHETIC`.
- CP01 requirement mapping: `CORRECTED` (restored titles per Directive 02 §4,
  withdrawn T08/T12 `VERIFIED`, JUnit alias reconciled — `CP01_CORRECTION_REPORT.md`).

## CP02 (complete, bounded candidate)

- Checkpoint `P5_CP02_AUTHORIZATION_AND_MEMBERSHIP_CORE`.
- Entry head `b4d1a0c6`; exec commits `97258d9d` (CP01 causal hardening),
  `532eec92` (CP02 candidate), `97954ad3` (**tested executable**, tree `04ae72d0`),
  `64e2ac19` (docs/evidence packet) + final-report addendum (docs-only).
- Evidence: `evidence/CP02/` (134/134 lane tests, 75/75 cases, 3/3 causal mutants,
  A6 adoption controls, 6 revocation controls, 3 audit controls).
- Classification: `PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_AUTHENTICATION` /
  `NOT_SHARED_API_IMPLEMENTATION`.
- Next: `EXACT_NEXT_CP = P5_CP03_STORAGE_AND_MIGRATIONS` (not started).
- See `STATUS.md`, `STATUS.json`, `CP02_FINAL_REPORT.md` for live status.

## Standing rules at every commit

1. Only write inside the write fence.
2. Never commit mutated shared source; mutants only on `/tmp` copies.
3. Never claim production authentication or mark full controls PASS from
   synthetic evidence.
4. Manifest must be regenerated after every docs edit and must not include its
   own final commit SHA.
5. `evidence/**/00_commands.log` is gitignored → `git add -f` when touched.
6. Publication: guarded non-force fast-forward with expected-old check +
   authenticated readback of both refs.


## Directive 03 — CP02 targeted correction + CP03 (2026-12-14)

- Entry head `a7d49646` (tree `f991f028`, parent `64e2ac19`); verified identical to remote refs.
- Part A correction executable `4563769a` (tree `1c2aad7a`), parent `a7d49646`:
  C02-R1/R2 single truthful audit, C02-R3 effective ancestry, C02-R4 read
  linearization, §8 audit atomicity / actor / history identity. 170 lane tests pass;
  4 correction causal mutants detected+restored; evidence `evidence/CP02-correction/`.
- Part B CP03 (`P5_CP03_STORAGE_AND_MIGRATIONS`) — **executable COMPLETE, bounded
  candidate.** Executable increments `432bb3b0` → `a3d50ed3` → **tested
  executable `9a357490`** (tree `95f3f059`, parent `a3d50ed3`), published to both
  refs by guarded non-force fast-forward with authenticated readback. Evidence
  `evidence/CP03/` (00–18). Bounded results: lane **220/220 passed**, dedicated
  CP03 **50** (27 migration + 15 constraints + 2 causal + 6 A6), 4 nonempty
  migrations, constraint checks 58 (+dangling FK), 10 concurrency/rollback
  controls, 9/9 causal mutants detected+restored, A6 reconciliation passed
  (same 7 predicates). Classification `PROPOSED_BOUNDED_CANDIDATE` /
  `NOT_PRODUCTION_MIGRATION` / `NOT_SHARED_API_IMPLEMENTATION` /
  `NOT_LANE_ACCEPTANCE`.
- CP03 packet (docs-only commit on top of `9a357490`): CP03_*.md (8 docs),
  STATUS/SOURCE_INVENTORY/REQUIREMENT_MATRIX/INTERFACE_REGISTER (IR-08,
  `0.2.2-draft`)/P2_DISCREPANCY_REGISTER/PATH_ALLOWLIST/CHANGELOG/
  A6_ADOPTION_APPLICABILITY_MATRIX/HANDOFF_MANIFEST/CHECKPOINT_RESUME.
- `A6_INT_01` stays `OPEN_BLOCKING_APPLICABLE_REUSE`; `B23_SPECIFIC_NEGATIVE_CAUSE`
  `NOT_ESTABLISHED`. Pre-existing unrelated failure
  `tests/test_m3_e_vent_cp03cb_review.py::test_b_r3_…` reproduces at base
  `709eb676` (outside fence) — recorded, not fixed.
- `EXACT_NEXT_CP = P5_CP04_BACKUP_RESTORE_HISTORY_AND_AUDIT` (not started; do not
  advance without independent Central review of CP03).
- Write fence unchanged: `docs/M3/parallel/P5-storage-auth/**`,
  `scripts/parallel/p5_storage_auth/**`, `tests/parallel/p5_storage_auth/**`.

## Directive 04 — Targeted CP03 correction + CP04 (2026-12-14)

- Entry verified: local HEAD/tree/parent = remote both refs =
  `5c2602786f454da8815ccc84c6067a756c2faa04` / `1c674824722012d1aa011ae2c87680f87147fc90` /
  `73056262d9a7858c7720f9f632e2f2549028d05d`; worktree clean; manifest sha256
  `8f824430…` (git blob `bf4e97ba…`); pinned source blobs verified
  (`cp03_migration.py` `4fd35bb0…`, `cp03_conservation.py` `096e5a9c…`).
- Directive persisted at `authority/DIRECTIVE_04.md`.
- **PART A (finite CP03 correction) — COMPLETE (bounded), executable `7ea1a98c`:**
  C03-R1 conservation is a MANDATORY pre-commit gate (typed `ConservationError`
  + full rollback; verifier exception rolls back+propagates; no bypass; exact
  `applied_at_utc`; write lock held across validation→COMMIT); C03-R2 exact
  structural destination validation against producer-derived references (never
  object-name-only; normalized stored DDL + SQLite introspection); C03-R3
  complete destination/history-protection validation on reopen in one coherent
  snapshot (CP02 28 objects; greenhouse 46 producer-reference objects; F02
  embedded greenhouse 46; integrity/FK). 3 directive defects + 4 additional
  enforcement gaps reproduced on original pinned executable (`d9a35b3c…`/
  `a0446cd0…`) and corrected. Correction executable commit
  `7ea1a98c578033982e84122e323b7dd9593faf51` (tree `b4a9bab2…`, parent
  `5c260278…`); interface `p5-cp03-interface/0.1.1`; evidence
  `evidence/CP03-correction/` (01–15); report `CP03_TARGETED_CORRECTION_REPORT.md`.
  Results: correction regression **30 passed**; correction causal **8/8**
  (DC1..DC8) detected+restored (never committed); original CP03 causal still
  9/9; full lane **252 passed** (0 fail/error/skip); CP03 dedicated **82**
  (27+15+2+6+30+2); runner `ok=true`; focused existing sanity 266 passed;
  pre-existing vent regression still failing identically at `709eb676`
  (recorded, NOT fixed, NOT claimed resolved).
- **PART B CP04** (`P5_CP04_BACKUP_RESTORE_HISTORY_AND_AUDIT`; P5-T10/T11 primary):
  WAL-consistent backup, isolated restore, manifest contract, corruption/wrong-
  subject refusals, revocation/restore trust conservation, history/audit/pagination,
  causal controls, A6 adoption, proposals, docs (`CP04_*.md`, `evidence/CP04/`),
  then publish.
- **CP03 correction packet PUBLISHED (docs-only commit `a83a5fcb` on top of
  executable `7ea1a98c`):** 35 files, only under `docs/M3/parallel/P5-storage-auth/**`;
  executable subtrees byte-identical (`scripts/parallel/p5_storage_auth`
  `2f8d4e0d…`, `tests/parallel/p5_storage_auth` `fd9dfb97…`). Both
  `arena/f5cabea4-agrisence` and `parallel/p5-g01-storage-auth` advanced
  `5c260278` → `a83a5fcb` by guarded non-force fast-forward; authenticated
  readback confirmed both refs at `a83a5fcbdb99ce7a02f02fcfebd5d63ad0605e76`
  (tree `416719d2…`, parent `7ea1a98c…`, 35 files).
- `EXACT_NEXT_ACTION`: BEGIN PART B CP04
  (`P5_CP04_BACKUP_RESTORE_HISTORY_AND_AUDIT`, P5-T10/T11 primary; WAL-consistent
  backup, isolated restore, manifest contract, corruption/wrong-subject
  refusals, revocation/restore trust conservation, history/audit/pagination,
  causal controls, A6 adoption, proposals, docs `CP04_*.md`, `evidence/CP04/`).
  CP05 NOT authorized; all approval/merge flags remain FALSE.
- Write fence unchanged: `docs/M3/parallel/P5-storage-auth/**`,
  `scripts/parallel/p5_storage_auth/**`, `tests/parallel/p5_storage_auth/**`.

## Directive 04 RESUME 01 + Part B — CP04 recovery and completion (2026-12-15)

- **Recovery (RESUME 01, Case A):** local sandbox reset to base `3649cc69`; 6
  unpublished CP04 modules survived as untracked files; recovery artifact
  `P5_CP04_unpublished_recovery_only.txt` (174359 bytes, sha256 `a15dc85c…`)
  matched expected and was **NOT re-applied**; HEAD realigned to published head
  `aa043b90`; six module sha256 verified exact (`06152fab`, `e255d189`,
  `317793ef`, `911b6e08`, `56794ca4`, `032f0cc8`). Recovery increment `89633437`
  (tree `e1195711`, docs `DIRECTIVE_04_RESUME_01.md` + `evidence/CP04/01_recovery_receipt.txt`).
- **CP04 executable:** `cp04_causal.py` (7 mutants) + `run_cp04.py` + 5 CP04 test
  modules at `2ededf90`; assertion tweak at **tested executable
  `dbf36d1088f523880bc8dc18f4cc4d68ff622d9f`** (tree `64503b3d`, parent `2ededf90`).
  Published to both refs by guarded non-force fast-forward with authenticated
  readback (recovery increment and executable).
- **CP04 results (bounded synthetic):** lane **292 passed** (0 fail/error/skip);
  dedicated CP04 **40** = 16 backup + 5 restore/revocation + 9 history + 7 A6 +
  2 causal + 1 vocab; backup/restore controls **7/7**; history controls **8/8**;
  CP04 causal **7/7** detected+restored (never committed); A6 reconciliation of
  **49** actual CP04 attestations passed; runner `ok=true`; focused existing
  sanity 266 passed. Pre-existing vent regression still fails identically
  (recorded, NOT fixed, NOT claimed resolved).
- **Classification:** `PROPOSED_BOUNDED_CANDIDATE` /
  `NOT_PRODUCTION_BACKUP_RESTORE_POLICY` / `NOT_PRODUCTION_AUTHENTICATION` /
  `NOT_SHARED_API_IMPLEMENTATION` / `NOT_LANE_ACCEPTANCE`. Interface
  `p5-cp04-interface/0.1.0`; manifest `p5-cp04-backup-manifest/v1`; register
  `p5-interface-register/0.2.3-draft` (IR-09).
- `A6_INT_01` stays `OPEN_BLOCKING_APPLICABLE_REUSE`; `B23_SPECIFIC_NEGATIVE_CAUSE`
  `NOT_ESTABLISHED`; `global_closure_claimed=false`. All approval/merge/production
  flags false.
- **EXACT_NEXT_CP = `P5_CP05_FOCUSED_REGRESSION_AND_BOUNDED_HANDOFF`** (NOT begun;
  requires independent Central review of CP04).
- Write fence unchanged: `docs/M3/parallel/P5-storage-auth/**`,
  `scripts/parallel/p5_storage_auth/**`, `tests/parallel/p5_storage_auth/**`.

### CP04 publication addendum
- **CP04 packet commit (docs-only):** `8612a42537c164124fbd7e79dddc053832d7906c`
  (tree `f6ea0617…`, parent `dbf36d10…`), 37 files under
  `docs/M3/parallel/P5-storage-auth/**`; executable subtrees byte-identical to
  `dbf36d10` (`scripts/parallel/p5_storage_auth` `120c4d15…`,
  `tests/parallel/p5_storage_auth` `aa89856c…`).
- **Both refs** (`parallel/p5-g01-storage-auth`, `arena/f5cabea4-agrisence`)
  advanced `dbf36d10` → `8612a42` by guarded **non-force** fast-forward;
  authenticated `gh api` readback confirmed both at `8612a42`.
- Manifest regenerated by the following docs-only addendum commit (self-hash and
  own final commit SHA excluded). Worktree clean after publication.
- **EXACT_NEXT_CP = `P5_CP05_FOCUSED_REGRESSION_AND_BOUNDED_HANDOFF`** (not started).

## Directive 05 — CP04 finite security correction + CP05 final regression and bounded handoff (2026-12-15)

- Directive persisted as `authority/DIRECTIVE_05.md`. Entry verified: HEAD
  `72f23bf90bee5f4e4ff78526ad5ff6a1535b457b` (tree `92702d51…`, parent
  `8612a425…`), both refs at entry head; environment and `/tmp/p5venv`
  survived (CPython 3.11.2, pytest 9.2.0).
- Independent Central reproduced a material security boundary defect in CP04
  (`cp04_restore.py` blob `833a7e36…`, `cp04_backup.py` blob `0b012bd1…`):
  - **C04-R1:** restored DB classified `PENDING_AUTHORITATIVE_RECONCILIATION`
    still allowed protected resource access (`op_detail` → ALLOW).
  - **C04-R2:** a self-declared reconciliation record classified divergent
    restored authority as `ACTIVE_AFTER_VERIFIED_BOUNDED_RECONCILIATION`
    without applying/enforcing current revocation state.
- Scope: PART A finite correction (restored-authority gate at the common
  enforcement boundary; real reconciliation or keep-divergent-pending; F02/F03
  applicability review; discriminating regression + causal controls). PART B
  CP05 final regression + bounded handoff (`FINAL_CENTRAL_HANDOFF.md`,
  evidence `evidence/CP04-correction/`, `evidence/CP05/`).
- Write fence unchanged. All approval flags false. `MERGE_PERFORMED=FALSE`,
  `PRODUCTION_APPROVED=FALSE`, `GENERAL_CENTRAL_APPROVAL=FALSE`,
  `G01_INTEGRATED_ACCEPTANCE=FALSE`.


### Directive 05 correction increment — verification in progress

The original finding is preserved under `evidence/CP04-correction/`, including
its reproduction source and output. An implementation increment adds a
versioned SQLite header marker and common CP02 gate, makes divergent
self-declared reconciliation pending, and labels F02/F03 restores structural
only. Focused affected tests: 145 passed; additional correction tests:
15 passed. Historical CP04 control case E now checks a stale protected read
and a fresh equal-current positive fixture. The dedicated two-mutant campaign
and full lane remain to be run against the committed increment. No CP05 or
Central acceptance is claimed.

The equality marker attests to a coherent comparison at activation time; it is
not a live subscription to a separate current-authority database. The fixture
caller must supply a trusted current source, and any authority changes after
activation require a fresh reconciliation/quarantine policy; production
semantics are not approved. The marker is not tamper-proof against unrestricted
SQLite access, copying or relocation by a trusted in-process administrator.
These boundaries require explicit review before any wider acceptance.

### BLOCKER: post-activation current revocation

After the previous 308-pass lane run, an additional actual-operation test
revealed a material gap: activate a restore equal to current, revoke Bob on the
source, and the current source denies Bob while the restored subject still
returns ALLOW. `tests/parallel/p5_storage_auth/test_cp04_correction_post_activation.py`
is intentionally failing (not xfail); raw receipt
`evidence/CP04-correction/04_post_activation_security_failure.txt`. The earlier
308-pass run preceded this test and is not a final pass. `CP04_TARGETED_CORRECTION_REPORT.md`
contains the exact blocker and next executable node. Stop before CP05 per
Directive 05 §9; do not claim corrected restore security or bounded acceptance.

### Continuation R1 — executable candidate, before causal verification

Execution ref and 6,540 worktree blobs/modes were authenticated against
`fc7817858491df730e820bb7fcf02b4acd9ca614`; recovery used index/ref update
without overwriting working files. Official stayed `72f23bf`. The recorded
CP04 environment was rebuilt from exact `evidence/CP04/16_environment_packages.txt`
pins in an isolated venv. Blocked-subject test reproduced (1 failed) in
`evidence/CP04-correction/R1/01_blocked_subject.txt`.

A candidate process-local fixture lifecycle binding, per-operation source
`BEGIN IMMEDIATE` writer reservation, target/source authority inventory
comparison and fail-closed unbound behavior were implemented. An initial
focused 63-test attempt had one test setup failure: the copied test source was
outside the admissible direct `/tmp` private-root layout (not a security pass);
the test was corrected to use a disposable admissible root and 63 passed, see
`R1/02_focused.txt`. An additional focused run after identity checks: 32 passed.
Next: commit executable, run committed-subject causal campaigns and complete
all remaining gates; current result is NOT a correction acceptance or CP05.

### Continuation R1 — frozen executable and partial CP05

Frozen executable `35667a14965daa19f6edab97628c30f23ca0929c`, tree
`df935acc37e06e5e318af6f7803959d6647a711c`, parent `385631256ffc6619db97cdff6c5d3d217c6c8eef`.
P5 collection and lane 326/326; CP01–CP04 runners pass; freshness/correction
causal campaigns 2/2 each; 266 governing tests pass. Known vent regression
still fails. Additional F04 A5/A6 governing run: 12 passed, two pin failures,
three broker-prerequisite skips. Those two source blobs and the pin test blob
are identical at initial base and frozen executable; no native rebuild was
authorized. Details and raw receipts in CP05_FINAL_REGRESSION_REPORT.md and
evidence/CP05/. CP05 status PARTIAL, not bounded acceptance. Next: Central
resolve or classify source pin drift, supply authorized broker prerequisites,
then rerun governing controls and decide acceptance; do not hide skips/failures.
