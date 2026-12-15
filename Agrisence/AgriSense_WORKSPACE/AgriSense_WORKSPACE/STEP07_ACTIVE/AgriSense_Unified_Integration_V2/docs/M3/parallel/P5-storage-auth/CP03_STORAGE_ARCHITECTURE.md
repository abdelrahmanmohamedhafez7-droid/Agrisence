# CP03 Storage Architecture

**Checkpoint:** `P5_CP03_STORAGE_AND_MIGRATIONS`
**Classification:** `PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_MIGRATION` / `NOT_SHARED_API_IMPLEMENTATION` / `NOT_LANE_ACCEPTANCE`
**Tested executable:** `9a3574907d6f5fbda2b65970f023cbfa4ec754b6` (tree `95f3f059d37357d9da7cc6c2de8ebb1f422481c1`); **correction executable:** `7ea1a98c578033982e84122e323b7dd9593faf51` (tree `b4a9bab2…`, parent `5c260278…`)
**Interface version:** `p5-cp03-interface/0.1.1` → correction `p5-cp03-interface/0.1.1`
**Evidence:** `evidence/CP03/` (00–19) + correction `evidence/CP03-correction/`

## 1. What CP03 is, and is not

CP03 delivers a **bounded, isolated versioned migration candidate** in the lane
package `scripts/parallel/p5_storage_auth/` (`cp03_*`), exercised only on
disposable `/tmp` SQLite subjects built from the actual supported source
schemas.

- It **reads** the pinned source (`services/persistence.py`, `iot/f02_*.py`,
  `iot/f02c_*.py`, `iot/f03_schema.py`) and reuses their accepted validators
  unchanged.
- It is **namespaced** (`c03_*` tables/views/indexes/triggers, `cp03_*`
  modules).
- It is **wired to nothing** in `api/`, `services/` or any shared production
  path. No shared file, no default/production DB path, no storage-engine change.
- SQLite remains the candidate engine. No owner database or real credential
  material is used.

Explicit non-claims: not production migration, not a competing production
storage authority, not producer of a unified production schema, not a backup
or retention policy, not G01 integrated acceptance, not Central approval, not
merge.

## 2. Module layout (`scripts/parallel/p5_storage_auth/`)

| Module | Role |
|---|---|
| `cp03_interface.py` | Leaf vocabulary: classifications, family/plan identities, version constants, error taxonomy, fixed policy strings (`MIGRATION_POLICY`, `TRANSACTION_POLICY`, `CONSTRAINT_POLICY`, `FAILURE_POLICY`, `IDENTITY_POLICY`, `LEGACY_POLICY`, `SUBJECT_POLICY`), `INTERFACE_VERSION`. |
| `cp03_digest.py` | Deterministic canonical logical-state digesting: `logical_state`, `table_digest`, `row_digest`, `schema_identity`, `schema_objects`, `row_counts`, `foreign_key_report`, `integrity_report`, `query_plan`, `user_version`. |
| `cp03_subjects.py` | Disposable private `/tmp/p5-cp03-*` (0700) subject builders for the four families (legacy current-shape GreenhouseStore, F02 exact-v1+additive extensions, F03 ledger, corrected CP02 candidate fixture), via the accepted source producers. `assert_disposable_path`, `dispose_subject`. |
| `cp03_migration.py` | **Migration candidate**: `identify_source`, `validate_source`, `migrate(conn, applied_at_utc=, fail_at=, verify_conservation=)`, `snapshot_state`, `describe`, `candidate_objects`, `validate_candidate_destination`, `require_strict_connection`, per-family source/destination validators, `plan_greenhouse_reconciliation`, `is_windowed_vent_identity`. 17 fault points (`FAULT_POINTS`). **C03-R1 correction**: conservation is a mandatory pre-commit gate; **C03-R2/C03-R3**: exact structural destination/reopen validation. |
| `cp03_schema_validation.py` | **Correction (Directive 04)**: producer-derived exact structural validation via normalized stored DDL + SQLite introspection (`object_structure`, `compare_objects`, `assert_view_exact`); references `fresh_greenhouse_reference`, `legacy_greenhouse_reference`, `legacy_light_reference`, `reconciliation_reference`, `cp02_source_reference`, `cp02_destination_reference`, `candidate_marker_reference`. |
| `cp03_conservation.py` | `verify_migration(before, after, source=, plan_result=, applied_at_utc=)` — nonempty conservation proof per family (schema/version identity, inventory, counts, per-table digests, unchanged-table identity, protected histories, transformed-field expectations, `foreign_key_check`, `integrity_check`). |
| `cp03_constraints.py` | Database-level constraint/refusal controls per family (refusal checks, index/query-plan checks, scope containment), greenhouse reopen projection, dangling-FK fail-closed, `run_constraint_controls`. |
| `cp03_controls.py` | Deterministic concurrency/transaction ownership/crash controls (barriers + separate connections, no sleep races): 10 controls. |
| `cp03_causal.py` | 9 genuine constraint/migration causality mutants on disposable copies of the committed subject (never committed), 4-step discipline (pristine/mutant/rebuilt). |
| `cp03_correction_causal.py` | 8 correction causality mutants (DC1..DC8) covering the C03-R1/R2/R3 correction seams on disposable copies (never committed). |
| `cp03_cases.py` | `run_all_family_cases` / `run_family_case` — representative nonempty migration case per family. |
| `cp03_a6_adoption.py` | §19: A6 strict-adoption applicability matrix over CP03 artifact kinds + reconciliation of the ACTUAL CP03 family and constraint records, reusing `cp02_a6_adoption.reconcile` and the same seven predicates. |
| `run_cp03.py` | CLI runner (`--repo-root/--output/--skip-causal`) producing a machine-readable result JSON. |

Tests: `tests/parallel/p5_storage_auth/test_cp03_{migration,constraints,causal,a6_adoption}.py` + correction `test_cp03_correction.py` (30) and `test_cp03_correction_causal.py` (2).

## 3. Schema/version identities (source vs candidate)

| Family | Source-owned identity | CP03 plan / candidate identity |
|---|---|---|
| `greenhouse_store` | `PRAGMA user_version` up to `2` | plan `greenhouse_vent_v2`; **no candidate marker** (source marker is completion) |
| `f02_iot` | `iot_schema_meta` `f02_iot/1`; `user_version=2` | plan `f02_iot_v1_candidate`; `c03_schema_meta` marker + `c03_*` views |
| `f03_command_ledger` | `f03_ledger_meta` `f03_command_ledger/9` | plan `f03_command_ledger_v9_candidate`; `c03_schema_meta` marker + `c03_f03_ledger_scope` view |
| `cp02_candidate_fixture` | corrected CP02 fixture schema `user_version=0` | plan `cp02_fixture_candidate`; `c03_schema_meta` marker + `c03_*` indexes + rebuilt `c02_membership` |

The marker namespace `c03_schema_meta` (`component='p5_cp03_storage_candidate'`,
`version=1`) carries immutable triggers `c03_meta_no_update` / `c03_meta_no_delete`.
CP03 never overwrites source-owned version columns it does not own.

## 4. Per-family candidate delta (summary)

- **greenhouse_store**: legacy unscoped `light_samples` → scoped
  `(kind, timestamp_utc, farm, plot)` preserving rows (empty farm/plot), additive
  `vent_legacy_reconciliation` ledger recording blocked non-terminal legacy
  operations; version stamped to `2`; source producer reopen completes the
  current 21-table/34-index/18-trigger shape.
- **f02_iot**: additive `c03_schema_meta` (+immutable triggers) and two scoped
  views `c03_iot_node_scope`, `c03_iot_plot_scope`; all 49 source tables
  untouched and digest-identical.
- **f03_command_ledger**: additive `c03_schema_meta` (+triggers) and
  `c03_f03_ledger_scope` view; all 8 ledger tables untouched.
- **cp02_candidate_fixture**: rebuilt `c02_membership` adding the composite crop
  FK `(tenant_id,farm_id,plot_id,crop_session_id)` with identical rows/columns;
  five `c03_c02_*` scope/unique indexes; additive `c03_schema_meta`.

## 5. Isolation and safety properties

- Disposable `/tmp` subjects only (`assert_disposable_path`), mode `0700`, no
  production/owner DB path anywhere.
- `require_strict_connection` refuses `PRAGMA foreign_keys` OFF
  (`SchemaShapeError`) as a migration precondition.
- Fail-closed, no destructive repair, no silent fixup (`FAILURE_POLICY`).
- Single-transaction migration with rollback on failure (`TRANSACTION_POLICY`).
- **C03-R1** conservation is a mandatory pre-commit gate (`CONSERVATION_GATE_POLICY`); **C03-R2** exact structural destination validation never name-only (`DESTINATION_VALIDATION_POLICY`); **C03-R3** complete reopen/history-protection validation in one coherent snapshot (`REOPEN_VALIDATION_POLICY`).
- Source-adapter validators reused unchanged; their typed errors are translated
  to `SchemaShapeError` with the original cause preserved, never swallowed.

## 6. Runtime identity (bounded development environment)

Debian GNU/Linux 12 (bookworm) x86_64; CPython 3.11.2 (`/tmp/p5venv` disposable
venv); SQLite 3.40.1; OpenSSL 3.0.20. No historical P1 runtime equivalence is
claimed. Evidence: `evidence/CP03/12_runtime_identity.json`,
`17_runtime_and_scope.json`.
