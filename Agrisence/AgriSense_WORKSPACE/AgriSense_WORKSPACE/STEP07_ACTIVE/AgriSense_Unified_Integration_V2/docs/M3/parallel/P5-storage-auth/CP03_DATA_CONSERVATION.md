# CP03 Data Conservation

**Checkpoint:** `P5_CP03_STORAGE_AND_MIGRATIONS`
**Classification:** `PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_MIGRATION`
**Tested executable:** `9a3574907d6f5fbda2b65970f023cbfa4ec754b6` (tree `95f3f059d37357d9da7cc6c2de8ebb1f422481c1`)
**Module:** `cp03_conservation.py` (`verify_migration`), `cp03_digest.py`
**Evidence:** `evidence/CP03/18_conservation_and_idempotence.json`, `13_migration_cases.json`

Conservation is proven by canonical logical digests and full before/after
comparison, **never** from row counts alone. Every family case returns
`conservation_problems: []` and `conservation_summary.passed = true`.

## 1. What is compared (`verify_migration`)

For each family, `migrate()` snapshots `before` (schema identity + inventory +
per-table rows/digests + counts) and `after`, then verifies:

- **Schema/version identity**: before source identity recorded; after destination
  identity validated (`describe`/`validate_candidate_destination`); no source
  version column overwritten.
- **Table inventory**: every unchanged table is DDL- and row-identical
  (`unchanged_tables_verified_identical` enumerated per family).
- **Row counts**: `before_row_total` vs `after_row_total` with the expected
  additive delta explained (see §4).
- **Canonical logical digests**: `cp03_digest.logical_state` over all tables;
  per-table `table_digest`/`row_digest` using column-ordered canonical encoding.
- **Identity/relationship mapping**: source row identities and relationships
  preserved exactly (`IDENTITY_POLICY`).
- **`foreign_key_check`** clean and **`integrity_check`** ok post-migration.
- **Immutable history / audit / revocation** tables preserved without rewrite.
- **Expected transformed fields** and **introduced/deprecated fields** recorded
  (`transformed_tables`).
- **Semantic equivalence** via the documented deterministic projection where a
  representation changes (e.g. legacy unscoped `light_samples`).

## 2. Per-family conservation results (tested executable)

### 2.1 `greenhouse_store` (before 23 rows → after 24 rows, +1 additive ledger)

- Unchanged, digest-identical (9 tables): `irrigation_events`,
  `irrigation_states`, `pump_simulation_cycles`, `pump_simulation_events`,
  `pump_simulation_operations`, `pump_simulation_policies`,
  `vent_simulation_events`, `vent_simulation_operations`,
  `vent_simulation_states`.
- Transformed: `light_samples` (legacy unscoped → scoped rebuild): 2 rows before
  and after; preserved fields `kind, timestamp_utc, payload, created_at`;
  expected transformed fields `farm=''`, `plot=''`; identity mapping
  `(kind, timestamp_utc) → (kind, timestamp_utc, '', '')`.
- Introduced additive ledger: `vent_legacy_reconciliation` with 1 blocked,
  non-terminal legacy operation `vent-op-fx-c3` (status preserved, reason
  recorded).
- Version: `0 → 2`. Source producer reopen (`GreenhouseStore`) completes the
  current 21-table / 34-index / 18-trigger projection; `reopen_ok = true`, the
  second reopen is idempotent.

### 2.2 `f02_iot` (before 95 rows → after 96 rows, +1 marker)

- Unchanged, digest-identical: all 49 source tables (v1 + `registry_extension/1`
  + `b23_boundary/1`), including `iot_registry_audit`, `iot_credential_ref`
  (nonsecret references), `iot_session` revocation state, immutable histories.
- Introduced: `c03_schema_meta` (1 marker row), triggers `c03_meta_no_update`,
  `c03_meta_no_delete`, views `c03_iot_node_scope`, `c03_iot_plot_scope`.
- Version: source `user_version = 2` preserved; source marker untouched.

### 2.3 `f03_command_ledger` (before 5 rows → after 6 rows, +1 marker)

- Unchanged, digest-identical: all 8 ledger tables (`f03_command_ledger`,
  `f03_command_outbox`, `f03_current_authority`, `f03_dispatch_attempt`,
  `f03_domain_link`, `f03_ledger_meta`, `f03_operation_inbox`,
  `f03_preparation_intent`), including immutable triggers and the seeded
  commands (`p5-req-1` AUTHORIZED, `p5-req-2` CANCELLED) with their authority
  rows.
- Introduced: `c03_schema_meta` (+triggers), view `c03_f03_ledger_scope`.

### 2.4 `cp02_candidate_fixture` (before 97 rows → after 98 rows, +1 marker)

- Unchanged, digest-identical: the 11 non-membership tables (`c02_auth_audit`,
  `c02_auth_session`, `c02_crop_session`, `c02_device`, `c02_device_grant`,
  `c02_farm`, `c02_plot`, `c02_record`, `c02_record_history`, `c02_tenant`,
  `c02_user`), including immutable audit/history triggers.
- Transformed: `c02_membership` constraint rebuild — 16 rows before/after, rows
  identical, columns identical, composite crop FK added
  `(tenant_id,farm_id,plot_id,crop_session_id)`; revoked/inactive rows preserved.
- Introduced: `c03_schema_meta` (+triggers), 5 scope/unique indexes
  (`c03_c02_record_scope_idx`, `c03_c02_membership_scope_idx`,
  `c03_c02_membership_active_level`, `c03_c02_device_grant_scope_idx`,
  `c03_c02_device_grant_active`).

## 3. Row-count conservation honesty

The before→after total increases by exactly one row in the three marker families
(the single immutable `c03_schema_meta` row) and by exactly one row in
`greenhouse_store` (the single reconciliation ledger row). No source row is
dropped. Counts are corroborated by digests, not relied on alone.

| Family | before total | after total | delta | explanation |
|---|---|---|---|---|
| greenhouse_store | 23 | 24 | +1 | 1 reconciliation ledger row |
| f02_iot | 95 | 96 | +1 | 1 candidate marker row |
| f03_command_ledger | 5 | 6 | +1 | 1 candidate marker row |
| cp02_candidate_fixture | 97 | 98 | +1 | 1 candidate marker row |

## 4. Fail-closed on any violation

**C03-R1 correction:** conservation is a MANDATORY pre-commit gate. `migrate()`
takes the BEFORE snapshot under the owned write lock, applies, validates the
destination, takes the authoritative AFTER snapshot, runs `verify_migration`
BEFORE COMMIT, and commits only when `problems == []`. On any
problem the typed `ConservationError` is raised and the whole transaction is
rolled back, leaving the source untouched; a verifier exception rolls back and
propagates; no caller flag can bypass the gate. A dropped unchanged table or a
mutated protected history is detected by digest difference, not masked by
counts.

## 5. Protected histories verified preserved

For every family, the digest-identical unchanged set explicitly includes the
immutable trust histories and audit tables (audit rows, record histories,
revocation/status state, immutable domain events and provenance). No immutable
history is rewritten, resurrected or re-dated.

## 6. Non-claims

These results are bounded synthetic-fixture proofs, not production data
conservation and not a backup/restore or retention policy (CP04 scope). No owner
database was read or modified.
