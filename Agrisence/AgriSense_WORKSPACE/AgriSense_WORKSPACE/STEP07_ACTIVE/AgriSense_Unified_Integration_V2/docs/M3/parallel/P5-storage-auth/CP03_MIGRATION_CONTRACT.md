# CP03 Migration Contract

**Checkpoint:** `P5_CP03_STORAGE_AND_MIGRATIONS`
**Classification:** `PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_MIGRATION`
**Tested executable:** `9a3574907d6f5fbda2b65970f023cbfa4ec754b6` (tree `95f3f059d37357d9da7cc6c2de8ebb1f422481c1`)
**Interface version:** `p5-cp03-interface/0.1.0`
**Modules:** `cp03_migration.py`, `cp03_conservation.py`, `cp03_cases.py`
**Evidence:** `evidence/CP03/13_migration_cases.json`, `18_conservation_and_idempotence.json`

## 1. Supported source identity → destination plan

`identify_source(conn)` returns a source descriptor (`family`, `plan`,
`user_version`, `version_label`). Only the four exact families are accepted;
anything else raises `UnknownSchemaError`.

| Family | Plan | Source pin | Migration outcome |
|---|---|---|---|
| `greenhouse_store` | `greenhouse_vent_v2` | `services/persistence.py` (`PRAGMA user_version ≤ 2`) | legacy→dual-window + reconciliation ledger; version stamped `2` |
| `f02_iot` | `f02_iot_v1_candidate` | `iot/f02_schema.py` exact v1 (+ext) `user_version=2` | additive marker + scoped views |
| `f03_command_ledger` | `f03_command_ledger_v9_candidate` | `iot/f03_schema.py` ledger v9 | additive marker + scope view |
| `cp02_candidate_fixture` | `cp02_fixture_candidate` | corrected CP02 fixture | rebuild membership FK + scope/unique indexes + marker |

`describe(conn)` returns the current family/version/candidate state.

## 2. Version compatibility and refusal

`validate_source(conn, source)` (per-family `validate_*_source`) validates shape
using the accepted source validators unchanged:
- F02: `validate_schema` / `validate_extension` / `validate_boundary` /
  `validate_replay` / `f02c_schema.validate_extension`.
- F03: `f03_schema.validate`.
- GreenhouseStore: shape/version checks against `GREENHOUSE_LEGACY_TABLES`,
  `GREENHOUSE_EXPECTED_TABLES/INDEXES/TRIGGERS`; reopen uses the accepted
  producer `GreenhouseStore`.
- CP02 fixture: `validate_cp02_source`.

Refusal semantics (all fail-closed, `SchemaShapeError` with preserved cause):
- unknown/unrecognized schema (missing marker tables, wrong exact DDL) → refuse;
- **incompatible future version** (`greenhouse_store` `user_version > 2`;
  F02 marker version ≠ 1; F03 `schema_version > 9`) → `IncompatibleSchemaVersion`
  / `SchemaShapeError` **before any write**;
- shape drift (a `f03_*` view added, an F02 lifecycle table dropped) → refuse;
- a declared source-validator `SchemaError`/`ProvisioningError`/`ExtensionError`/
  `F03SchemaError` is translated to `SchemaShapeError` (never a blanket catch);
- a non-validator `RuntimeError` (e.g. monkeypatched `validate_schema`) is
  **not** reclassified.
- dangling foreign keys → refuse (`foreign_key_check` violations fail closed).

## 3. Transaction boundaries and idempotence

- `require_strict_connection(conn)` requires `PRAGMA foreign_keys=ON`; migrating
  on a connection with FK disabled raises `SchemaShapeError` (precondition).
- `migrate(conn, applied_at_utc=, fail_at=, verify_conservation=True)`:
  - acquires a single `BEGIN IMMEDIATE` transaction; all DDL/DML/marker writes
    occur inside it; any failure rolls back to the original schema/version/data.
  - outcome is `migrated` (first run) or `already_applied` (repeat), never a
    partial advance.
  - **idempotent**: a second invocation on a migrated destination returns
    `already_applied`, `wrote=False`, destination validates, and logical state
    is unchanged (evidence `18_*`/`second_run`).
- No silent destructive repair; no default/production DB path; no network side
  effects.

## 4. Fault injection (`fail_at`) — 17 fault points

`FAULT_POINTS` declares per-family intermediate failure points reached after
real intermediate modification:

| Family | Fault points |
|---|---|
| `greenhouse_vent_v2` | `after_light_copy`, `after_light_migration`, `after_reconciliation_copy`, `after_reconciliation`, `before_version_stamp`, `after_version_stamp` |
| `f02_iot_v1_candidate` | `after_first_view`, `after_views`, `after_marker` |
| `f03_command_ledger_v9_candidate` | `after_first_view`, `after_views`, `after_marker` |
| `cp02_fixture_candidate` | `after_membership_copy`, `after_membership_rebuild`, `after_unique_indexes`, `after_scope_indexes`, `after_marker` |

At each fault the injected failure raises `FaultInjectedError`; rollback restores
the original state. See `CP03_TRANSACTION_AND_ROLLBACK_POLICY.md`.

## 5. Data conservation (contract hook)

`migrate(..., verify_conservation=True)` snapshots before/after and calls
`cp03_conservation.verify_migration(before, after, source=, plan_result=,
applied_at_utc=)`. A `ConservationError` fails the migration. Details in
`CP03_DATA_CONSERVATION.md`.

## 6. Legacy reconciliation (greenhouse_store)

When a legacy pre-dual-window database has **non-terminal** operation states
(`awaiting_ack, acknowledged, moving, result_pending`) whose `resource_key` is
not a windowed `vent_v1:[farm,plot,a|b]` identity, it cannot be advanced
automatically. `plan_greenhouse_reconciliation(conn)` records each such operation
in the additive `vent_legacy_reconciliation` ledger with reason
`GREENHOUSE_RECONCILIATION_REASON` and preserves its status — **blocked pending
explicit reconciliation**, never silently rewritten. Terminal operations are not
blocked. In the moving fixture exactly one operation (`vent-op-fx-c3`) is
blocked and reconciled.

## 7. Determinism

Given identical source state, `applied_at_utc`, and no fault, the migration is
deterministic: identical introduced objects, identical row counts/digests,
identical marker row, identical `describe_after`. `applied_at_utc` must be an
explicit UTC timestamp (a non-UTC/offset value is refused).

## 8. Explicit non-claims

Not a production migration sequence, not an approved backup/RPO/RTO policy, not
applied to any owner database or shared path, not a storage-engine change.
Shared adoption of the proposed delta is expressed only as an **unapplied**
proposal (`CP03_CENTRAL_ADOPTION_PROPOSAL.md`).
