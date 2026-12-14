# CP03 Source Schema Inventory

**Checkpoint:** `P5_CP03_STORAGE_AND_MIGRATIONS`
**Classification:** `PROPOSED_BOUNDED_CANDIDATE` (isolated synthetic lane)
**Executable pins at** `9a3574907d6f5fbda2b65970f023cbfa4ec754b6` (tree `95f3f059d37357d9da7cc6c2de8ebb1f422481c1`)
**Evidence:** `evidence/CP03/10_source_pins.txt`, `evidence/CP03/13_migration_cases.json`

This inventory is derived by reading the pinned source blobs and by empirical
inspection of representative isolated databases. Nothing here invents a unified
production schema or a competing production authority.

## 1. Pinned source files (blob / sha256 / lines)

| Source | Blob | Lines |
|---|---|---|
| `services/persistence.py` | `18cba2a37597fe061242392793b1277768287f76` | 1251 |
| `iot/f02_database.py` | `8b72f6ee983b6c0a7baaf34632127228e80717f3` | 409 |
| `iot/f02_schema.py` | `6cc8bef382b91b583f295f1449488cb0dea3a45c` | 388 |
| `iot/f02_managed_database.py` | `332447ef5b4af022474c04e4da261301982efcda` | 259 |
| `iot/f02_registry_extension.py` | `2aa19f6342e7fbb3b153567facf6a6ac8fa869ea` | 84 |
| `iot/f02_sessions.py` | `bcead1bf72989914e2ec3cb73ac03e0d02223b6f` | 218 |
| `iot/f02_b23_validation.py` | `2b903ade4d8c38eb22248600f7573d428f75543c` | 181 |
| `iot/f02c_schema.py` | `aa5e130f…` | — |
| `iot/f02c_repository.py` | `f180e993…` | — |
| `iot/f03_schema.py` | `076f9773…` | 1298 |
| `iot/f03_contracts.py` | `F03_SCHEMA_VERSION = 9` | — |

A6 accepted artifacts: `A6_ACCEPTED_EXECUTABLE=400b2919049194a554a9699429a2dee397d61660`,
`A6_FINAL_HANDOFF=0b811b56c9562f3ae88758ce0630d3b4ad4f0a7c`
(`G01_DECISION_PACKET.md` blob `738de8a2…`).

## 2. Four supported source families

CP03 recognizes exactly four source schema families. Anything else is refused
(`UnknownSchemaError`) — no migration is invented for an unrecognized schema.

### 2.1 `greenhouse_store` — `services.persistence.GreenhouseStore`

- Version authority: **`PRAGMA user_version`** (`VENT_SCHEMA_VERSION = 2`).
  Supported legacy versions: `0`, `1` (pre-dual-window). Current: `2`.
  A future version (`> 2`) is refused before any write.
- Legacy (pre-dual-window) shape: **10** tables, **5** optional indexes, **0**
  triggers. Legacy `light_samples` is the 4-column unscoped shape
  `(kind, timestamp_utc, payload, created_at)` PK `(kind, timestamp_utc)`.
- Current shape (after `GreenhouseStore` reopen): **21** tables / **34** indexes
  (7 non-autoindex + autoindexes) / **18** triggers. The 18 triggers are the
  immutable stop-evidence / provenance triggers from the pinned source
  (`pump_measurement_provenance_*`, `pump_stop_command_bindings_*`,
  `pump_stop_publication_{admissions,consumptions,intents}_*`,
  `pump_stop_receipt_provenance_*`).
- Legacy tables (10): `irrigation_states`, `irrigation_events`, `light_samples`,
  `pump_simulation_cycles`, `pump_simulation_events`,
  `pump_simulation_operations`, `pump_simulation_policies`,
  `vent_simulation_states`, `vent_simulation_events`,
  `vent_simulation_operations`. Additive delta adds
  `vent_legacy_reconciliation` (and, on reopen, the source's own 11 additional
  tables).
- Existing constraint notes:
  - `irrigation_events.state_key` → `irrigation_states.state_key` (the only
    legacy FK);
  - `pump_simulation_events.operation_id` → `pump_simulation_operations`;
  - scoped `light_samples` PK `(kind, timestamp_utc, farm, plot)` with
    `CHECK(kind IN ('ppfd','lux'))`;
  - `vent_simulation_operations.status` non-terminal states
    `awaiting_ack, acknowledged, moving, result_pending` are the operations the
    legacy reconciliation ledger must record when their `resource_key` is not a
    windowed (`vent_v1:[farm,plot,a|b]`) identity.

### 2.2 `f02_iot` — `iot.f02_schema` exact v1 (+ additive extensions)

- Identity: `iot_schema_meta` = `(component='f02_iot', version=1)`.
  Requires **`PRAGMA user_version = 2`** (`F02_REQUIRED_USER_VERSION`). This is
  a SOURCE schema version, distinct from any CP03 candidate marker.
- Representative isolated subject: **49** tables, **16** non-autoindex indexes,
  **111** triggers (exact v1 schema + `registry_extension/1` + `b23_boundary/1`).
- Optional additive extensions (each validated by its own accepted validator):
  - `registry_extension/1`: `f02_registry_ext_meta`,
    `f02_registry_channel_metadata`, `f02_registry_audit_payload`;
  - `b23_boundary/1`: `f02_b23_meta`, `f02_b23_legacy_channel`,
    `f02_b23_legacy_audit`;
  - `f02c_projection/4` (present only when provisioned).
- Constraint notes:
  - Core composite foreign keys with `ON UPDATE/DELETE RESTRICT`;
  - `CHECK` clauses for hashes/identifiers/enums;
  - exact-DDL reference validation via `validate_schema` (even benign
    alternative spellings are refused);
  - `no_delete` / `immutable` / `no_replace` / `no_replace_active` triggers;
  - partial unique indexes `iot_one_active_binding`, `iot_one_active_boot`,
    `iot_one_active_session` over `status/state='active'`.
- Source validators used UNCHANGED by CP03:
  `validate_schema`, `validate_extension`, `validate_boundary`,
  `validate_replay`, `f02c_schema.validate_extension`. Their declared error
  classes (`SchemaError`, `ProvisioningError`, `ExtensionError`) are translated
  into the typed CP03 `SchemaShapeError` with the original cause preserved.

### 2.3 `f03_command_ledger` — `iot.f03_schema` exact ledger

- Identity: `f03_ledger_meta` component `f03_command_ledger`,
  `schema_version = 9` (`iot.f03_contracts.SCHEMA_VERSION`).
- Representative isolated subject: **8** tables, **1** non-autoindex index,
  **6** triggers.
- Tables: `f03_command_ledger`, `f03_command_outbox`,
  `f03_dispatch_attempt`, `f03_operation_inbox`, `f03_current_authority`,
  `f03_domain_link`, `f03_preparation_intent`, `f03_ledger_meta`.
- Constraint notes:
  - `f03_command_ledger` `UNIQUE (mode, environment, tenant_id, farm, plot,
    request_id)` (request identity per scope), PK `command_id`;
  - immutable triggers (`f03_command_ledger_identity_immutable`,
    `_no_delete`; `f03_operation_inbox` immutable/no-delete;
    `f03_dispatch_attempt` immutable/no-delete);
  - outbox → command ledger FK; receipt → command ledger FK.
  - **SOURCE FACT preserved (not a CP03 defect):**
    `f03_current_authority_live` is a **non-unique** partial index
    (`ON f03_current_authority(node_id) WHERE superseded_at_utc IS NULL`).
    The one-live-authority rule is applied in `f03_connected`, not enforced by
    a unique index. CP03 does not claim storage enforcement the pinned source
    does not provide and does not alter the pinned schema.
- Source validator used UNCHANGED: `f03_schema.validate(...)`. Its declared
  `F03SchemaError` is translated into the typed CP03 `SchemaShapeError` with the
  original cause preserved.

### 2.4 `cp02_candidate_fixture` — corrected CP02 lane fixture

- Identity: the `cp02_fixture_db.SCHEMA_STATEMENTS` schema (interface
  `p5-cp02-interface/0.1.1`). `PRAGMA user_version = 0`.
- Representative isolated subject: **12** tables, **1** non-autoindex index,
  **6** triggers.
- Tables: `c02_tenant`, `c02_farm`, `c02_plot`, `c02_crop_session`,
  `c02_device`, `c02_user`, `c02_auth_session`, `c02_membership`,
  `c02_device_grant`, `c02_record`, `c02_record_history`, `c02_auth_audit`.
- Constraint notes (pre-migration): `c02_record` composite FK to
  `c02_crop_session(tenant_id,farm_id,plot_id,crop_session_id)`;
  `c02_membership` had **no** crop-session FK before CP03 (only user + plot FKs).
  Immutable triggers on `c02_auth_audit` and `c02_record_history`, plus
  `c02_record_no_reparent` and `c02_record_uid_immutable`.

## 3. Version authorities (distinct, not conflated)

| Family | Source-owned identity | CP03 candidate identity |
|---|---|---|
| `greenhouse_store` | `PRAGMA user_version = 2` | none (CP03 writes NO candidate objects into a GreenhouseStore database; the source marker IS the completion marker) |
| `f02_iot` | `iot_schema_meta` = `f02_iot/1`, `PRAGMA user_version = 2` | own namespace `c03_schema_meta` + `c03_*` views |
| `f03_command_ledger` | `f03_ledger_meta` = `f03_command_ledger/9` | own namespace `c03_schema_meta` + `c03_*` view |
| `cp02_candidate_fixture` | fixture schema, `PRAGMA user_version = 0` | own namespace `c03_schema_meta` + `c03_*` indexes, rebuilt `c02_membership` |

CP03 never overwrites a time/environment authority it does not own. For the
marker families it records the observed source identity in its OWN marker row
and refuses to touch source-owned version columns.

## 4. Accepted validators (unchanged, reused)

- F02: `iot.f02_schema.validate_schema`, `iot.f02_registry_extension.validate_extension`,
  `iot.f02_b23_validation.validate_boundary`, `iot.f02_sessions.validate_replay`,
  `iot.f02c_schema.validate_extension`.
- F03: `iot.f03_schema.validate`.
- GreenhouseStore reopen: `services.persistence.GreenhouseStore` (the accepted
  producer constructor).

No accepted validator and no shared source file was modified by CP03.

## 5. Immutable histories (preserved exactly)

Every unchanged table must be row- and DDL-identical across migration; the
explicitly enumerated protected sets per family are in
`CP03_DATA_CONSERVATION.md`. Trust histories, revocation states, audit rows,
record histories and immutable domain events are preserved without rewrite.
