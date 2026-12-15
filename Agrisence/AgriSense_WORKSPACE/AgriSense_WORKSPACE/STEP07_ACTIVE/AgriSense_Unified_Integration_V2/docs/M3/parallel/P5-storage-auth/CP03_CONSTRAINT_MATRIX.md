# CP03 Constraint Matrix

**Checkpoint:** `P5_CP03_STORAGE_AND_MIGRATIONS`
**Classification:** `PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_MIGRATION`
**Tested executable:** `9a3574907d6f5fbda2b65970f023cbfa4ec754b6` (tree `95f3f059…`); **correction executable:** `7ea1a98c578033982e84122e323b7dd9593faf51` (tree `b4a9bab2…`)
**Modules:** `cp03_constraints.py`, `cp03_schema_validation.py`
**Evidence:** `evidence/CP03/14_constraints.json`; correction `evidence/CP03-correction/`

All constraints below are enforced at the **database level** (PK/UNIQUE/CHECK/
NOT NULL/FK/triggers/partial unique indexes) and verified on the *migrated*
subject; Python prevalidation is never the sole enforcement
(`CONSTRAINT_POLICY = database_enforced_constraints_never_python_prevalidation_only`).
Each refusal asserts the exact SQLite error class and that state is unchanged.

**C03-R2 (Directive 04 correction):** destination constraints are ALSO
validated structurally against producer-derived references (never object-name-
only): candidate unique/ordinary indexes (uniqueness, column order, indexed
expressions, partial predicates), the composite crop foreign key (columns and
ON UPDATE/DELETE RESTRICT actions), rebuilt `c02_membership` columns NOT
NULL/CHECK/PK, the candidate marker table + immutability triggers, and the
candidate views. A same-name weakened index/trigger/view/table is refused
without repair (`evidence/CP03-correction/03_corrected_behavior.json`,
`04_additional_correction_probes.json`).

## 1. Result summary (tested executable)

| Family | Refusal/acceptance checks | Passed | Index/query-plan | Scope |
|---|---|---|---|---|
| `cp02_candidate_fixture` | 24 | 24/24 | 3 checks | all in scope |
| `f02_iot` | 13 | 13/13 | 1 check | all in scope |
| `f03_command_ledger` | 10 | 10/10 | 1 check | all in scope |
| `greenhouse_store` | 6 | 6/6 | 1 check | (index/plan) |
| `greenhouse_store:reopen` | 5 | 5/5 | — | projection |
| dangling-FK fail-closed | 1 | passed | — | fail closed |

## 2. `cp02_candidate_fixture` (24 checks)

- **Acceptance (4):** valid nested (plot-level) membership, valid plot-level
  membership, valid device grant, revoked-duplicate membership allowed.
- **Composite / cross-tenant FK (6):** nested membership wrong plot/crop,
  cross-tenant membership crop, cross-tenant membership plot, orphan child
  record, cross-tenant device grant, orphan user membership — all refused.
- **Unique identity (5):** duplicate active membership same level, duplicate
  active crop membership, duplicate active device grant, update-to-duplicate
  active level, ambiguous same-level authority — refused (partial unique
  indexes `c03_c02_membership_active_level`, `c03_c02_device_grant_active`).
- **NOT NULL / CHECK (3):** membership role NOT NULL, membership status CHECK,
  crop-session status CHECK.
- **Immutable triggers (6):** audit update/delete, history update/delete,
  record reparent, record uid change — refused by triggers.

Query-plan / scope: `c03_c02_record_scope_idx`, `c03_c02_membership_scope_idx`,
`c03_c02_device_grant_scope_idx` used by the scoped queries; tenant-A vs
tenant-B scope containment verified (no cross-tenant row leakage).

## 3. `f02_iot` (13 checks)

- **Acceptance (1):** valid new plot accepted.
- **FK / cross-tenant / nesting (3):** orphan node unknown tenant, cross-tenant
  composite binding, nested session binding mismatch — refused.
- **Unique identity (3):** duplicate tenancy identity, duplicate plot scope,
  second active binding — refused.
- **NOT NULL / CHECK (2):** tenant NOT NULL, lifecycle enum CHECK — refused.
- **Immutable triggers (3):** registry audit delete, registry audit update,
  credential identity immutable — refused.
- **Active uniqueness (1):** active-session uniqueness — refused.

Source validators reused unchanged: validate_schema / validate_extension /
validate_boundary / validate_replay / f02c_schema.validate_extension all return
`ok=True` on the migrated subject. Index/plan: `iot_node_tenant_lifecycle`.

## 4. `f03_command_ledger` (10 checks)

- **Unique request identity (1):** duplicate request identity refused
  (`UNIQUE(mode,environment,tenant_id,farm,plot,request_id)`).
- **FK (1):** orphan outbox command refused.
- **CHECK (2):** invalid receipt kind, invalid receipt applied — refused.
- **Immutable triggers (2):** command identity update, command delete — refused.
- **Authority (4):** second live authority **structurally accepted** (documented
  source fact: `f03_current_authority_live` is non-unique; one-live-authority is
  applied in `f03_connected`); duplicate authority revision refused; superseded
  second authority accepted; authority revision < 1 refused.

Source validator reused unchanged: `f03_schema.validate` returns `ok=True`.
Index/plan: `f03_command_ledger` unique request-identity autoindex.

## 5. `greenhouse_store` (6 checks) and reopen (5 checks)

- **FK (2):** orphan irrigation event, orphan pump event — refused.
- **Unique / CHECK (3):** duplicate light sample (`light_samples` PK scoped),
  light kind CHECK (`ppfd|lux`), duplicate reconciliation identity — refused.
- **NOT NULL (1):** reconciliation reason NOT NULL — refused.
- **Reopen (5):** valid stop authorization accepted; immutable stop-evidence
  update/delete/replace refused by source triggers; pump check owner version
  refused. Reopen projection: 21 tables / 7 non-autoindex indexes / 18 triggers,
  `user_version=2`, `reopen_completed_current_shape=true`, second reopen
  idempotent.
- Legacy reconciliation: blocked operation `vent-op-fx-c3` recorded, status
  preserved, `blocked_all_reconciled=true`.
- Index/plan: `idx_vent_ops_resource` used for the resource/status query.

## 6. Dangling foreign keys fail closed

`dangling_fk_fails_closed()` injects a dangling non-FK-checkable reference
(`iot_channel` → missing `iot_node`), `foreign_key_check` reports the violation,
and the migration/validator **refuses** (`foreign key violations`) rather than
silently repairing.

## 7. Causality (T12 — CP03 constraint mutations)

Nine genuine constraint/migration mutants (see `cp03_causal.py`,
`CP03_FINAL_REPORT.md` §constraint-causal) are detected behaviorally and
restored on disposable copies; never committed. Categories covered: composite FK
fence, unique identity / duplicate refusal, transaction rollback / migration
atomicity, incompatible schema/version refusal.
