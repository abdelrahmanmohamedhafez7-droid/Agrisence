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
