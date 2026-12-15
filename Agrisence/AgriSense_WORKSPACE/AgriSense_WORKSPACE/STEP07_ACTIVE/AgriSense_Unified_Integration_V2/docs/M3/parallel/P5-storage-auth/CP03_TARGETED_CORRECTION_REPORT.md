# CP03 Targeted Correction Report (Directive 04, Part A)

**Checkpoint:** `P5_CP04_BACKUP_RESTORE_HISTORY_AND_AUDIT` — Part A finite CP03 correction
**Entry head:** `5c2602786f454da8815ccc84c6067a756c2faa04` (tree `1c674824…`, parent `73056262…`)
**Original pinned subject identities (directive §3, reproduced):**
`cp03_migration.py` blob `4fd35bb0a98881a9963e395617f94d1c433dce35` /
sha256 `d9a35b3c58ecaeffd0152e2a04b03ea21d0f7108b2e4bdda247881e0b4f9d235`;
`cp03_conservation.py` blob `096e5a9c512025549403be6a1cfffb393ccf02bc` /
sha256 `a0446cd06f369d284824df7e2cf5b28861f00094be8a808f62b7a22756b492eb`
(verified in `evidence/CP03-correction/01_entry_identity.txt`)
**Corrected executable:** `7ea1a98c578033982e84122e323b7dd9593faf51`
(tree `b4a9bab2d74e032932e78a944ab8f63fc852968b`, parent `5c260278`)
`cp03_migration.py` blob `d34ec49d…` sha256 `6c0aad57…`;
`cp03_schema_validation.py` (new) blob `2af150bb…` sha256 `206cccc0…`;
`cp03_interface.py` sha256 `b742b288…`; interface `p5-cp03-interface/0.1.1`
**Classification:** unchanged — `PROPOSED_BOUNDED_CANDIDATE` /
`NOT_PRODUCTION_MIGRATION` / `NOT_SHARED_API_IMPLEMENTATION` / `NOT_LANE_ACCEPTANCE`

## 1. Findings reproduced on the ORIGINAL subject (evidence preserved)

Executed against the original pinned executable (`d9a35b3c…` / `a0446cd0…`);
original failure evidence preserved in `evidence/CP03-correction/02_original_reproduction.json`
(previous `evidence/CP03/**` left immutable).

| Finding | Observed on original subject |
|---|---|
| C03-R1 | injected conservation failure → `outcome=migrated`, `wrote=true`, `conservation_passed=false`, `c03_schema_meta` present with 1 marker row (already committed) |
| C03-R2 | same-name non-unique index replacing `c03_c02_membership_active_level` → `already_applied` |
| C03-R3 | dropped `c02_record_history_no_update` → `already_applied` |

Additional enforcement gaps found while reviewing all four families (§6) and
reproduced on the original executable before correction:

| Gap | Observed on original subject |
|---|---|
| G1 (C03-R2) | F02 candidate view `c03_iot_plot_scope` weakened to `SELECT mode, environment, tenant_id FROM iot_plot` → `already_applied` |
| G2 (C03-R2) | candidate marker trigger `c03_meta_no_update` recreated same-name with a no-op body → `already_applied` |
| G3 (C03-R3) | legacy-migrated greenhouse destination `DROP INDEX idx_vent_ops_resource` → `already_applied` |
| G4 (C03-R3) | F02 embedded GreenhouseStore trigger `pump_stop_command_bindings_no_update` dropped → `already_applied` (the accepted F02 validator selects only `iot_*`/`f02_*`/`f02c_*` objects) |

## 2. Corrections (actual enforcement seams)

### C03-R1 — conservation is a mandatory PRE-COMMIT gate (`cp03_migration.migrate`)

- Inside the ONE owned `BEGIN IMMEDIATE` transaction the engine now: takes the
  BEFORE snapshot under the write lock → applies the migration → validates the
  destination structurally → takes the authoritative AFTER snapshot → runs
  semantic conservation (`cp03_conservation.verify_migration`) → **only then
  COMMITs**. `applied_at_utc` (the exact intended migration timestamp) is
  passed into verification.
- A failed conservation result raises the typed `ConservationError` and rolls
  the complete transaction back; an unexpected verifier exception rolls back
  and propagates unchanged; no caller flag can bypass the gate
  (`verify_conservation=False`/`None`/`0` is refused with `SchemaShapeError`
  before any write). No competing writer can alter the authoritative AFTER
  snapshot between validation and COMMIT (the write lock is held for the whole
  gate).
- Successful migration record adds `destination_validation`,
  `conservation_gate='pre_commit_enforced'`.

### C03-R2 — exact structural destination validation (`cp03_schema_validation.py`, new)

Destination validation is no longer object-name-only. Every stored schema
object is compared to a PRODUCER-DERIVED reference using BOTH normalized
stored `sqlite_master.sql` and SQLite introspection (`PRAGMA table_info` /
`table_xinfo` / `foreign_key_list` / `index_list` / `index_xinfo` — columns,
NOT NULL, defaults, PK columns, FK columns/targets/actions, index uniqueness,
index column order, indexed expressions, collations, partial predicates):

- candidate marker table + immutability triggers vs the pinned candidate DDL;
- candidate views vs the pinned candidate SELECT (`assert_view_exact`);
- candidate indexes (CP02) vs the corrected CP02 destination reference
  (`cp02_destination_reference`, built from `cp02_fixture_db.SCHEMA_STATEMENTS`
  + `CP02_MEMBERSHIP_REBUILD_DDL` + `CP02_CANDIDATE_INDEXES` + marker/triggers);
- the marker row metadata (component/version/plan/source/granularity + valid
  UTC `applied_at_utc`) is validated; malformed metadata is refused.

### C03-R3 — complete destination/history validation on reopen

- CP02 reopen validates the COMPLETE expected destination object inventory
  (28 objects: corrected fixture source + the documented `c02_membership`
  rebuild + the 5 candidate indexes + marker table + 2 immutable triggers),
  so dropped/weakened immutable history/audit triggers, anti-reparenting,
  record-uid immutability and history index are refused without repair.
- GreenhouseStore legacy-migrated and current shapes are validated structurally
  against the fresh `GreenhouseStore` producer reference (46 objects; 21 tables
  + 7 indexes + 18 triggers), with explicit legacy index handling
  (`GREENHOUSE_LEGACY_MANDATORY_INDEXES` — `idx_vent_ops_resource` etc. —
  whereas `idx_light_timestamp` may legitimately be absent on a legacy-migrated
  destination). Current-shape trigger bodies are compared, not just names.
- F02 destination validation additionally structurally validates its 46
  embedded GreenhouseStore objects (uncovered by the accepted F02 validator),
  in addition to the unchanged accepted F02/F03 validators.
- F03 continues to use the unchanged accepted `f03_schema.validate`.
- `already_applied` / `describe()` classification+validation run inside ONE
  coherent snapshot: a deferred read transaction on an idle connection; under
  an owned write lock the complete validation is performed before COMMIT.
- Integrity (`PRAGMA integrity_check`) and `PRAGMA foreign_key_check` are
  verified on every complete destination (including idempotent reopen).

### Interface policy additions

`cp03_interface.py` adds `CONSERVATION_GATE_POLICY`,
`DESTINATION_VALIDATION_POLICY`, `REOPEN_VALIDATION_POLICY`; interface version
`p5-cp03-interface/0.1.1`. `verify_conservation` remains a parameter that MUST
be `True`; passing anything else is refused.

## 3. Correction validation (this increment)

- Dedicated correction regression tests `test_cp03_correction.py` (**30**):
  pre-commit gate (normal, injected conservation failure, verifier exception,
  real domain mutation by disposable mutant, bypass refusal, timestamp passed,
  competing-writer ordering, no residual marker/partial state, safe subsequent
  invocation); structural destination (same-name non-unique, wrong columns,
  missing predicate, device-grant non-unique, weakened candidate view, marker
  trigger no-op, marker table CHECK weakened, valid idempotent no-write);
  reopen/history (all six CP02 protected triggers, history index, same-name
  weakened history trigger, greenhouse mandatory index, greenhouse current
  trigger body, F02 embedded greenhouse trigger, F03 source trigger cause,
  malformed marker metadata, integrity/FK, describe).
- Correction causal campaign `cp03_correction_causal.py` (**8** mutants
  DC1..DC8) detected behaviourally + restored, never committed
  (`evidence/CP03-correction/05_causal_campaigns.json`); original CP03 causal
  campaign still 9/9 detected + restored.
- Full P5 lane **252 passed** (220 prior + 30 correction + 2 correction
  causal), 0 failed/error/skipped (`07_junit_cp03_correction_lane.xml`,
  `08_lane_results.txt`).
- Dedicated CP03 collected **82** (27 migration + 15 constraints + 2 causal +
  6 A6 + 30 correction + 2 correction causal)
  (`13_collection_cp03_dedicated.txt`).
- CP03 runner `ok=true`; 4/4 family cases, 53/53 constraint checks, 10/10
  controls, A6 reconciliation passes, `A6_INT_01=OPEN_BLOCKING_APPLICABLE_REUSE`
  (`09_cp03_runner_corrected.json`).
- Focused existing storage/migration/authority suites **266 passed** (sanity
  only; NOT counted toward CP03) (`11_focused_existing_regression.txt`).
- Pre-existing vent regression `tests/test_m3_e_vent_cp03cb_review.py::test_b_r3_concurrent_store_initialization_is_safe_and_preserves_history`
  still fails identically at prior published base `709eb676`; recorded, NOT
  fixed, NOT claimed resolved (`14_preexisting_vent_regression_receipt.txt`).

## 4. Requirement dimension updates (T08, T09, T12)

- **P5-T08 Constraint and transaction rollback** → bounded evidence extended
  with C03-R1 pre-commit conservation gate + C03-R2 exact structural
  constraint validation; still `BOUNDED_CANDIDATE_PARTIAL` (not production).
- **P5-T09 Representative nonempty migration** → bounded evidence extended
  with pre-commit conservation gate and exact destination constraint
  validation across the 4 families; still `BOUNDED_CANDIDATE_PARTIAL`.
- **P5-T12 Causal authorization and constraint mutations** → bounded evidence
  extended with the 8-mutant CP03 correction causal campaign; still
  `BOUNDED_CANDIDATE_PARTIAL`.

Full control status remains recorded in `REQUIREMENT_MATRIX.json` /
`REQUIREMENT_MATRIX.csv`.

## 5. Evidence (this correction increment — `evidence/CP03-correction/`)

`01_entry_identity.txt` · `02_original_reproduction.json` (+stderr) ·
`03_corrected_behavior.json` (+stderr) · `04_additional_correction_probes.json`
(+stderr) · `05_causal_campaigns.json` · `06_runtime.txt` ·
`07_junit_cp03_correction_lane.xml` · `08_lane_results.txt` ·
`09_cp03_runner_corrected.json` · `10_cp03_runner_corrected_stdout.txt` ·
`11_focused_existing_regression.txt` · `12_collection_lane.txt` ·
`13_collection_cp03_dedicated.txt` · `14_preexisting_vent_regression_receipt.txt`.

Prior `evidence/CP03/**` (00–19) is unchanged/immutable.

## 6. Explicit non-claims

Not production migration/storage-engine change, not shared API implementation,
not lane/project acceptance, not G01 integrated acceptance, not A5/A6 or
`A6_INT_01` closure (`OPEN_BLOCKING_APPLICABLE_REUSE`), not an approved
backup/RPO/RTO or production restore policy, not resolution of the
pre-existing vent regression.
