# P5 — G01 storage, identity, authorization, data isolation

**Lane:** P5 — G01 storage, identity, authorization, data isolation
**Checkpoint:** `P5_CP03_STORAGE_AND_MIGRATIONS` (CP03 executable complete — bounded candidate; CP02 correction published)
**Repository:** `abdelrahmanmohamedhafez7-droid/Agrisence` (public)
**Official ref:** `parallel/p5-g01-storage-auth`
**Execution ref:** `arena/f5cabea4-agrisence`
**Initial base:** `3649cc69e16ecd49d80ca08a0bf806738a1f888f`
**CP01 entry head:** `b4d1a0c6fbc6d946f7c30d6d2e39a6be7f272dd4` (tree `4f9c1c4d844a5b19133a2426bbf407013a55b826`)
**CP01 tested executable commit:** `1f196c7a6ac7d980f8934e506a9821d0319b3702` (tree `4d15ae2c2a83c8b6ead77a16c93fca7e1e8fe415`)
**CP02 tested executable commit (corrected):** `4563769a9d4a3bff8df1ced1526a9cad3483464d` (tree `1c2aad7a385966f901395a4a9ec06ad09eb2eee1`); original `97954ad3` preserved
**CP03 tested executable commit:** `9a3574907d6f5fbda2b65970f023cbfa4ec754b6` (tree `95f3f059d37357d9da7cc6c2de8ebb1f422481c1`, parent `a3d50ed3…`); interface `p5-cp03-interface/0.1.0`
**CP03 correction executable (Directive 04 Part A):** `7ea1a98c578033982e84122e323b7dd9593faf51` (tree `b4a9bab2…`, parent `5c260278…`); interface `p5-cp03-interface/0.1.1`
**CP02 correction entry head:** `a7d496466eb102856a6c176b05efde35463367ef` (tree `f991f028…`, parent `64e2ac19…`)
**Control baseline:** `authority/P5_CONTROL_BASELINE_V1.json` (sha256 `a4bb9ab1…`)

## Gates and flags

| Flag | Value |
|---|---|
| `CP01_EXECUTABLE_EVIDENCE` | `ACCEPTED_BOUNDED_SYNTHETIC` |
| `CP01_REQUIREMENT_MAPPING` | `CORRECTED` (this checkpoint) |
| `CP02_CLASSIFICATION` | `PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_AUTHENTICATION` / `NOT_SHARED_API_IMPLEMENTATION` |
| `lane_accepted` / `project_accepted` | `false` / `false` |
| `g01_integrated_acceptance` | `false` |
| `general_central_approval` | `false` |
| `production_approved` | `false` |
| `merge_authorized` | `false` |
| `merge_performed` | `false` |
| `A5_A6_INT_01_CLOSED` | `false` (`A6_INT_01` stays `OPEN_BLOCKING_APPLICABLE_REUSE`) |

| `CP03_EXECUTABLE_EVIDENCE` | `BOUNDED_SYNTHETIC_COMPLETE` |
| `CP03_TARGETED_CORRECTION` | `COMPLETE_BOUNDED` (executable `7ea1a98c`; C03-R1/R2/R3 corrected) |

## CP01 correction increment (docs-only)

- Restored exact P5-T01..T12 titles (Directive 02 §4) replace the rejected
  reconstruction; seven separated dimensions per requirement; auxiliary IDs
  `P5-A01..A07`; `T08`/`T12` `EXISTING_VERIFIED` withdrawn to `EXISTING_PARTIAL`;
  JUnit filename alias reconciled (`junit-cp01-harness.xml` → `07_junit-cp01-harness.xml`).
- See `CP01_CORRECTION_REPORT.md`.

## CP01 causal predicate hardening

`cp01_causal.py` hardened (Directive 02 §5): typed refusal (`ProvisioningError` /
`synthetic authority unavailable`), unrelated exception → FAIL, valid-authority
positive control, unrelated-injected-error control (no false security PASS),
4-step mutation discipline retained, mutant never committed. Verified by
`test_cp01_causal_control.py` (3 tests).

## CP02 executable results (bounded synthetic; authoritative = `evidence/CP02/`)

| Check | Result | Evidence |
|---|---|---|
| Full P5 lane collection | 134 tests | `evidence/CP02/02_collection.txt` |
| Full P5 lane execution | **134 passed**, 0 failed/error/skipped | `04_test-results.txt`, `03_junit-cp02-full-lane.xml` |
| CP02 candidate cases | **75/75** expected reason, 1 audit row each, domain unchanged on denials | `13_cp02_cases.json` |
| Revocation/concurrency | 6/6 controls deterministic (barriers, no sleep) | `11_revocation_controls.json` |
| Audit/non-disclosure | completeness+immutability, non-disclosure, refused-mutation | `12_audit_controls.json` |
| Causal authorization mutants | **3/3** detected (behavioural) + restored; never committed | `10_causal_campaign.json` |
| A6_INT_01 applicability | 7 predicates × 6 artifact kinds; positive + negatives enforced; actual 75 records reconciled passed | `09_a6_adoption_applicability.json` |
| CP01 runner (hardened) | `ok=true` | `07_cp01_runner_hardened.json` |
| CP02 runner | `ok=true` | `05_cp02_runner_results.json` |
| Focused existing suites | f02 registry 26, sessions 60, managed 11, f03 isolated 40, matrix 17, f01 d1 71, A06 12 = **237 passed** (sanity only, NOT counted toward CP02) | `existing-*.txt`, `existing-junit-*.xml` |

No silent exclusions/skip/xfail. Historical CP01 counts (23 harness) are not
added to current CP02 run counts.

## CP02 targeted correction (Directive 03 Part A) — complete

Findings C02-R1..R4 reproduced on original subject `a7d49646` and corrected at
`4563769a`; §8 audit atomicity / actor provenance / history identity corrected.
Evidence `evidence/CP02-correction/` (00–13). Results: correction regression
**28 passed**; full lane **170 passed** (0 fail/error/skip); correction causal
campaign 4/4 detected+restored; existing CP02 causal 3/3; CP02 runner ok
(80 cases, `audit_matches_decision` all true); CP01 runner ok. Interface
`p5-cp02-interface/0.1.1`, register `p5-interface-register/0.2.1-draft` (IR-07).
Report: `CP02_TARGETED_CORRECTION_REPORT.md`. CP02 remains
`PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_AUTHENTICATION`.

## CP03 targeted correction (Directive 04 Part A) — complete

Findings C03-R1..R3 reproduced on the original pinned executable
(`d9a35b3c…`/`a0446cd0…`) and corrected at `7ea1a98c`; 3 directive defects + 4
additional enforcement gaps corrected (F02 candidate view weaken, marker
trigger no-op, greenhouse legacy index drop, F02 embedded greenhouse trigger
drop). Conservation is now a MANDATORY pre-commit gate; destination validation
is exact structural validation against producer-derived references (never
object-name-only); reopen re-validates the complete destination schema,
immutable history/audit triggers, integrity and foreign keys in one coherent
snapshot. Evidence `evidence/CP03-correction/`; report
`CP03_TARGETED_CORRECTION_REPORT.md`. Results: correction regression **30
passed**; correction causal campaign **8/8** detected+restored (never
committed); full lane **252 passed** (0 fail/error/skip); runner `ok=true`.
Interface `p5-cp03-interface/0.1.1`. Published: correction packet commit
`a83a5fcb` (docs-only, parent `7ea1a98c`), both refs at `a83a5fcb` via guarded
non-force fast-forward with authenticated readback; executable subtrees
byte-identical.

## CP03 executable results (bounded synthetic; authoritative = `evidence/CP03/`)

Tested executable `9a357490` (tree `95f3f059`, parent `a3d50ed3`); classification
`PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_MIGRATION` /
`NOT_SHARED_API_IMPLEMENTATION` / `NOT_LANE_ACCEPTANCE`.

| Check | Result | Evidence |
|---|---|---|
| Full P5 lane | **220 collected / 220 passed** (0 fail/error/skip, 56.51s) | `02_collection.txt`, `04_test-results.txt`, `03_junit-cp03-full-lane.xml` |
| Dedicated CP03 | **50** = 27 migration + 15 constraints + 2 causal + 6 A6 | `05_cp03_dedicated_collection.txt` |
| Representative nonempty migrations | 4/4 families `migrated`, conservation `[]`, second run `already_applied` | `13_migration_cases.json`, `18_conservation_and_idempotence.json` |
| Constraint controls | cp02 24/24, f02 13/13, f03 10/10, greenhouse 6/6, reopen 5/5, dangling-FK pass | `14_constraints.json` |
| Concurrency/rollback controls | **10/10** deterministic (barriers, no sleep) incl. 4 crash-rollback | `15_controls.json` |
| Constraint causal mutants | **9/9** detected + restored; never committed | `16_causal_campaign.json` |
| A6 strict adoption | same 7 predicates over 6 CP03 artifact kinds; actual family (4) + constraint (53) reconcile passed | `09_cp03_a6_applicability.json` |
| CP03 runner | `ok=true` | `07_cp03_runner.json` |
| Focused existing storage/migration/authority suites | **266 passed** (sanity only, NOT counted toward CP03) | `06_focused_existing_regression.txt` |

Explicit non-claim: pre-existing unrelated existing test
`tests/test_m3_e_vent_cp03cb_review.py::test_b_r3_concurrent_store_initialization_is_safe_and_preserves_history`
fails identically at published base `709eb676` (outside P5 write fence); recorded, not fixed.
See `CP03_STORAGE_ARCHITECTURE.md`, `CP03_SOURCE_SCHEMA_INVENTORY.md`,
`CP03_MIGRATION_CONTRACT.md`, `CP03_DATA_CONSERVATION.md`,
`CP03_TRANSACTION_AND_ROLLBACK_POLICY.md`, `CP03_CONSTRAINT_MATRIX.md`,
`CP03_CENTRAL_ADOPTION_PROPOSAL.md`, `CP03_FINAL_REPORT.md`.

## Requirement status roll-up (CP03)

Primary (restored controls), 12 total:
- `BOUNDED_CANDIDATE_PARTIAL` (11): T01–T09, T11, T12.
- `EXISTING_PARTIAL` (1): T10 (CP04-primary backup/restore; CP03 proves
  crash-rollback/WAL recovery only).
- `PENDING_CP03` (0).

Auxiliary: 12 (`P5-A01..A12`) unchanged. Authoritative per-control status is
`REQUIREMENT_MATRIX.json` (`status_cp03`).

## Requirement status roll-up (CP02)

Primary (restored controls), 12 total:
- `BOUNDED_CANDIDATE_PARTIAL` (9): T01, T02, T03, T04, T05, T06, T07, T11, T12.
- `PENDING_CP03` (3): T08, T09, T10.

Exact per-control CP02 status is authoritative in `REQUIREMENT_MATRIX.json`
(`status_cp02`) and the final CP02 report.

Auxiliary: 12 (`P5-A01..A12`).

## CP02 deliverables (this packet)

`CP01_CORRECTION_REPORT.md`, `CP02_ARCHITECTURE.md`,
`REQUIREMENT_TO_TEST_CROSSWALK.md`, `CP02_THREAT_MODEL.md`,
`CP02_IMPLEMENTATION_RECORD.md`, `CP02_REVOCATION_TRANSACTION_POLICY.md`,
`A6_ADOPTION_APPLICABILITY_MATRIX.md`, updated `INTERFACE_REGISTER.md`
(`p5-interface-register/0.2.0-draft`, IR-06), updated
`P2_DISCREPANCY_REGISTER.md`, updated `REQUIREMENT_MATRIX.*`,
`HANDOFF_MANIFEST.json`, `CHANGELOG.md`, `evidence/CP02/**` (CP01 preserved).

## Standing non-claims

- **Not** G01 integrated acceptance, **not** General Central approval, **not** lane/project acceptance.
- **Not** production authentication, authorization, identity store, migration or storage-engine change.
- **Not** a full PASS on any restored control from bounded/synthetic evidence.
- **Not** A5/A6 closure or `A6_INT_01` closure.
- **Not** runtime equivalence to the historical P1 qualified runtime.

## Next

`EXACT_NEXT_CP = P5_CP04_BACKUP_RESTORE_HISTORY_AND_AUDIT`. CP03 targeted correction (Directive 04 Part A) complete at `7ea1a98c`; CP04 (Part B) proceeds only per Directive 04 §9–§24 (independent Central review of the corrected CP03 before CP05).

## Publication notes

- Executable commits tested first; packet/evidence docs-only, leaving the executable
  subtree byte-identical to `97954ad3`. No force push, no history rewrite, no merge.
- OFFICIAL_REF advances by guarded non-force fast-forward only, with expected-old
  verification and authenticated readback.
