> **CP05 R1 update:** CP05 frozen executable 35667a14965daa19f6edab97628c30f23ca0929c. Added lane-local freshness causal module and fixture lifecycle binding; shared source unchanged.

# P5 — Backend source inventory relevant to G01 (storage, identity, authorization, data isolation)

**Checkpoint:** `P5_CP01_SOURCE_AND_CONTRACT_INVENTORY`
**Subject:** backend at `ACTIVE_ROOT`, tested executable commit
`1f196c7a6ac7d980f8934e506a9821d0319b3702` (tree `4d15ae2c2a83c8b6ead77a16c93fca7e1e8fe415`),
which adds only the P5 lane harness/tests on top of entry `3649cc69...`.

Every entry below is a **read-only** observation from the pinned working tree. P5 created
nothing outside `scripts/parallel/p5_storage_auth/**`, `tests/parallel/p5_storage_auth/**`
and `docs/M3/parallel/P5-storage-auth/**`.

---

## 1. Repository shape (backend root)

| Area | Python files | Role for G01 |
|---|---|---|
| `iot/` | 49 | F01–F04 IoT contracts, F02 registry/schema/sessions, F03 ledger/authority, F04 principal/transport |
| `services/` | 21 | Legacy `GreenhouseStore` persistence, simulation, profile, weather, vent/pump simulation |
| `api/` | 3 | FastAPI app + unified workflow; `_trusted_adapter` shared-secret boundary |
| `agrisense/` | 12 | Rule engine bridge, registry, lifecycle, guidance |
| `rules/` | 13 | Rule backends |
| `controllers/` | 2 | Controller layer |
| `models/` | 11 | Model wrappers |
| `preprocessing/` | 5 | Feature compatibility |
| `components/` | 2 | Team rule components |
| `config/` | 2 (+34 files) | Config JSON |
| `contracts/` | 0 (+11 files) | F01 contract fixtures |
| `scripts/` | 25 (+32 files) | Existing tooling (untouched) |
| `tests/` | 270 (+281 files) | Existing test suite (untouched by P5) |

No `User`, `Role`, `Membership`, or `Ownership` class exists anywhere in the backend.
Confirmed by source read; this is the central G01 gap (A6-G01/G02/G03/G04).

---

## 2. Storage authority and persistence

| File | Key symbols (verified) | Verified facts |
|---|---|---|
| `services/persistence.py` (blob `18cba2a3…`) | `GreenhouseStore`; `add_light_samples` L931, `get_light_samples` L965, `irrigation_key` L992, `validate_irrigation_state` L1009, `get_irrigation_state` L1031, `save_irrigation_state` L1102, `record_confirmed_irrigation` L1116; `VENT_SCHEMA_VERSION=2` L79; `VENT_RESOURCE_KEY_PREFIX="vent_v1:"` L94 | SQLite + WAL + `synchronous=FULL`; scope key `(crop, medium, method) + optional farm + optional plot`; **explicit docstring: "a farm/plot scope is *not* an authentication boundary"**; immutable `irrigation_events` with idempotent/conflict ordering; trusted-timezone day boundaries; read-only `get_irrigation_state`. |
| `iot/f02_schema.py` (blob `6cc8bef3…`) | `install_schema`, `validate_schema`, `TABLES`, `INDEXES`, `TRIGGERS`, `IMMUTABLE_COLUMNS`, `HISTORY` | 22 F02 tables, 9 indexes, 75 triggers, 106 total DDL objects; history tables `iot_event, iot_ingest_attempt, iot_sequence_gap, iot_observation, iot_heartbeat, iot_registry_audit`; every row keyed by `(mode, environment, tenant_id, farm_key, plot_key)`; partial-unique indexes `iot_one_active_binding`, `iot_one_active_boot`, `iot_one_active_session`. |
| `iot/f02_database.py` (blob `8b72f6ee…`) | `ProvisioningError`, `create_new` L292, `create_synthetic_source` L300, `migrate_copy` L332, `reopen` L406, `_backup` L172, `FIXTURES` | Managed simulation DB `f02-simulation.sqlite3`; exclusive create + fingerprint/record validation; environment validated via `Deployment('simulation', environment)`; backup via `sqlite3.Connection.backup`. |
| `iot/f02_managed_database.py` (blob `332447ef…`) | `ManagedSimulation` L31 | Exclusive managed lease; commit-uncertain marker fails closed on reopen; `__enter__`/`__exit__` own connection. Used by CP01 fixture. |
| `iot/f02c_schema.py` (blob `aa5e130f…`) | `SCHEMA_VERSION=4`, `PREFIX='f02c_'`, tables `f02c_projection_meta`, `f02c_node_liveness`, `f02c_channel_freshness`, `f02c_device_claim`, `f02c_evaluation_cycle`, `f02c_policy_registry`; triggers `no_update`/`no_delete` on policy registry | F02-C projection extension; exact-DDL validation; policy identity registry. |
| `iot/f03_schema.py` (blob `076f9773…`) | `LEDGER_FILENAME='f03_ledger.sqlite3'`, `META_TABLE='f03_ledger_meta'`, `provision` L1214, `validate` L1270, `assign` L1004, `admit` L1016, `open_existing` L1146, `_check_owned_directory` L418, `OWNERSHIP_DIR_MODE=0o700`, `FIXTURE_ENVIRONMENT='fixture'` | F03 command ledger: own private 0700 root owned by euid, non-symlink; meta table pins `environment` + `trusted_high_water_utc`; `authorization_provenance` CHECK-constrained to `'fixture'`; ownership record (`f03-ownership.json`) states provisioned/active/released. Tables: `f03_command_ledger`, `f03_command_outbox`, `f03_dispatch_attempt`, `f03_domain_link`, `f03_operation_inbox`, `f03_preparation_intent`, `f03_command_ledger_identity_immutable`, `f03_dispatch_attempt_immutable`, `f03_operation_inbox_immutable` (+ no-delete triggers). |

---

## 3. Identity, principal and session primitives (existing, device/synthetic)

| File | Key symbols | Verified facts |
|---|---|---|
| `iot/f02_registry.py` (blob `844c43ac…`) | `SyntheticAdministrator`, `Registry`, `ChannelBinding`, `ResourceBinding`, `Binding`, `_invalidate_sessions` L239, `_node_transition` L314, `_credential_transition` L331, `_resolve_principal` L347, `_register_binding` L259 | Registry owns tenant/plot/node/credential/binding state inside `BEGIN IMMEDIATE` transactions with rollback; transitions: node `pending→{active,revoked,retired}`, `active→{suspended,revoked,retired}`, `suspended→{active,revoked,retired}`, `revoked→{retired}`; credential `pending→{active,revoked}`, `active→{suspended,revoked}`, `suspended→{active,revoked}`; credential change invalidates active sessions with audit `authority_session_invalidated`. |
| `iot/f02_registry_extension.py` (blob `2aa19f63…`) | `DDL` (12 entries), `validate_extension` | Adds `f02_registry_extension` marker (`registry_extension` version 1) and audit payload table. |
| `iot/f02_sessions.py` (blob `bcead1bf…`) | `SyntheticPrincipal` L20, `ReplayState` L34, `validate_replay` L46, `SessionAuthority` L74, `Sessions` L84, `_authority` L104 | `SyntheticPrincipal(environment, principal_ref, credential_version)` — a **trusted harness reference only**, not a password/token/device claim. `_authority` resolves against `iot_credential_ref JOIN iot_node JOIN iot_tenant JOIN iot_deployment JOIN iot_binding_revision` where all statuses are `active`; refuses if `len(rows)!=1` or `claimed_node` mismatches. `start_boot` requires an administrator authorization; audit actor is `synthetic-principal:<principal_ref>`. |
| `iot/f02_b23_validation.py` (blob `2b903ade…`) | `validate_boundary` | Managed admission boundary used by `Sessions`. |
| `iot/f04_principal.py` (blob `e2f441f1…`) | `DerivedPrincipal`, `derive_f02_principal` L120, `simulated_context` L209, `broker_context` L227, `ISOLATED_ENVIRONMENT='sim'`, `BROKER_ENVIRONMENT='broker'`, `ATTESTATION_KEY` | Converts an `AuthenticatedPrincipalContext` into an F02 principal; **no authority lookup**; refuses outside the isolated environment; explicitly not an authorization module. |
| `iot/f04_transport.py` (blob `91ac0906…`) | `AuthenticatedPrincipalContext` L113, `TransportDelivery`, `OutboundFrame`, `TransportPort`, `SimulationTransport` L361, `UnavailableTransport` L433 | Transport-owner claim about *who published*; `is_network_authenticated()` true only for `broker_authenticated_channel`; simulation source explicitly not authenticated. |
| `iot/f01_contracts.py` (blob `33b3d633…`) | `Deployment`, `_identifier`, `_TOKEN = [A-Za-z0-9][A-Za-z0-9._~-]{0,127}\Z` (re.ASCII) | Identifier grammar; `Deployment(mode∈{simulation,physical}, environment)`. |
| `iot/f03_authority.py` (blob `15ea5cde…`) | `AdmissionRefused` L55, `Admission` L59, `admit` L79, `_CREDENTIAL_SHAPED` L43 (`token`, `password`, …), `_UNRESOLVED` L50 (`raw_tenant`, `claim`, …), `FixtureOperationAdapter`, `CONNECTED_ADAPTER_REQUIREMENTS` | Caller-authority admission gate: accepts only a resolved `LedgerScope` + explicit `FixtureAuthorization`; refuses credential-shaped and unresolved-authority caller fields; explicitly **not** authentication (G01 owns authn, F02-C owns authority resolution). |
| `iot/f03_contracts.py` (blob `7276cc8e…`) | `SCHEMA_VERSION=9`, `LEDGER_CONTRACT='f03-command-ledger/1'`, `LedgerScope` L639, `CommandSubmission`, `DeviceIdentity`, `ResourceIdentity`, `OperationIdentity`, `FixtureAuthorization`, `command_resource_key`, `command_digest`, `SIMULATION_MODE='simulation'`, `INTENTS=('pump_run','pump_stop','window_state')` | Resolved scope `(mode=simulation, environment, tenant_id, farm, plot)`; `LedgerScope` normalises farm/plot lower/strip; resource keys `v1:[farm,plot]` (pump) and `vent_v1:[farm,plot,"a"|"b"]` (window). |
| `iot/f03_ledger.py` (blob `a3feb180…`) | `CommandRecord`, `transaction` L106, `issuance_transaction` L150, `submit` L281, `expire_command`, `cancel_command`, `get_command`, `find_by_request` | Command ledger write path; `submit` records a command with `authorization_provenance='fixture'`; failure records a refusal row without mutating authority. |
| `iot/f03_clock.py` (blob `9c2bd55f…`) | `HIGH_WATER_COLUMN='trusted_high_water_utc'`, `high_water` L62, `admit` L75, `admit_outside_transaction` L107 | Durable monotonic trusted-time high-water in the ledger meta; regressed clock refused. |
| `iot/f02c_read.py` (blob `bd49046c…`) | `ReadScope` L32, `ScopeRefused` L27, `INTERNAL_READ_CONTRACT_VERSION='f02c-internal-read/2'`, `node_status` L300, `channel_status` L674, `node_view` L825, `published_http_contract` L893 | Scoped internal read: `tenant_ids` authoritative; farm/plot narrow only; `node_scope`/`historical` explicit flags; projection revalidated against current authority; non-disclosing refusal. No HTTP route defined. |

---

## 4. API surface (read-only observation)

| File | Symbol | Fact |
|---|---|---|
| `api/app.py` (blob `3f06c080…`) | `_trusted_adapter` L727 | The **only** auth-like check in the API: `AGRISENSE_TRUSTED_ADAPTER_TOKEN` env + header `x-agrisense-trusted-adapter-token`, `hmac.compare_digest`, fail-closed 403. Protects only `PUT /api/v1/irrigation/state` and `POST /api/v1/irrigation/confirmed-dose`. |
| `api/app.py` | all other routes | Profiles, pump-simulation, vent-simulation, readings, workflow rely on caller-supplied farm/plot scope with **no user auth**. A6-G17 records this as a documented trust gap. |
| `api/unified_workflow.py` (blob `448f4a68…`) | `WorkflowRequest.farm/plot` | Farm/plot are free request fields, not authority. |
| `services/profile_service.py` (blob `4caab980…`) | profile registry | No identity coupling. |

---

## 5. Tests present at entry relevant to CP01 (excluded from P5's own count; run only as environment sanity)

| Suite | Result at CP01 (evidence `existing-*.txt`, `junit-existing-*.xml`) |
|---|---|
| `tests/test_f02_b2_2_registry.py` | 26 passed |
| `tests/test_f02_b2_3_sessions.py` | 60 passed |
| `tests/test_f02_b2_managed_database.py` | 11 passed |
| `tests/test_f03_cp02_isolated.py` | 40 passed |
| `tests/test_f03_b07_matrix.py` | 17 passed |

These prove the existing accepted primitives are intact in this environment. They are
**not** counted toward P5's CP01 control total (P5 CP01 = 23 collected / 23 passed in
`tests/parallel/p5_storage_auth/`).

---

## 6. Identity/ownership gaps in source (summary)

- No human user, membership, or role model in the backend (A6-G01/G02/G03).
- No ownership record on farms/plots; farm/plot is a scope attribute only (A6-G04/G05).
- No crop-session entity; crop is a string key (A6-G06).
- No network enrollment endpoint (A6-G07; P4 confirms none is specified).
- Two SQLite authorities already coexist (`GreenhouseStore`, F02 managed DB, plus F03
  ledger); consolidation is an owner decision (A6-G16/G14).
- No production authn/authz, migration sequence, or backup/retention policy (A6-G08/G12/G13).

---

## CP03 source-schema reconciliation (Directive 03 §11–§12; pins at tested executable `9a357490`)

Pinned source blobs recorded in `evidence/CP03/10_source_pins.txt` (source read
from the tested executable commit `9a357490`):

| Source | Blob |
|---|---|
| `services/persistence.py` | `18cba2a37597fe061242392793b1277768287f76` |
| `iot/f02_database.py` | `8b72f6ee983b6c0a7baaf34632127228e80717f3` |
| `iot/f02_schema.py` | `6cc8bef382b91b583f295f1449488cb0dea3a45c` |
| `iot/f02_managed_database.py` | `332447ef5b4af022474c04e4da261301982efcda` |
| `iot/f02_registry_extension.py` | `2aa19f6342e7fbb3b153567facf6a6ac8fa869ea` |
| `iot/f02_sessions.py` | `bcead1bf72989914e2ec3cb73ac03e0d02223b6f` |
| `iot/f02_b23_validation.py` | `2b903ade4d8c38eb22248600f7573d428f75543c` |
| `iot/f02c_schema.py` | `aa5e130f…` |
| `iot/f02c_repository.py` | `f180e993…` |
| `iot/f03_schema.py` | `076f9773…` |

Source-owned version authorities (distinct, not conflated):

- `greenhouse_store`: `PRAGMA user_version ≤ 2` (legacy 10-table shape; current
  21-table/34-index/18-trigger shape on `GreenhouseStore` reopen).
- `f02_iot`: `iot_schema_meta` `f02_iot/1`, `PRAGMA user_version=2`, exact v1
  + `registry_extension/1` + `b23_boundary/1` (+ optional `f02c_projection/4`).
  Representative isolated subject 49 tables / 16 non-autoindex indexes / 111
  triggers.
- `f03_command_ledger`: `f03_ledger_meta` `f03_command_ledger/9`
  (`iot.f03_contracts.SCHEMA_VERSION=9`). 8 tables / 1 index / 6 triggers.
  Documented source fact: `f03_current_authority_live` is a non-unique partial
  index (one-live-authority rule applied in `f03_connected`, not a unique index).
- `cp02_candidate_fixture`: corrected CP02 fixture schema `PRAGMA user_version=0`
  (12 tables / 1 index / 6 triggers).

Accepted source validators reused unchanged by CP03 (`validate_schema`,
`validate_extension`, `validate_boundary`, `validate_replay`,
`f02c_schema.validate_extension`, `f03_schema.validate`, `GreenhouseStore`
reopen). No shared source file was modified by CP03. Full schema inventory in
`CP03_SOURCE_SCHEMA_INVENTORY.md`.

## CP04 backup/restore source reconciliation (Directive 04 §10; pins at tested executable `dbf36d10`)

CP04 reuses the pinned source producers/validators unchanged (no shared file
modified): `services/persistence.py` (`GreenhouseStore`), `iot/f02_database.py`,
`iot/f02_managed_database.py`, `iot/f02_schema.py` (`validate_schema`),
`iot/f02_sessions.py`, `iot/f02c_repository.py`, `iot/f03_schema.py`.

- **Encryption at rest:** not provided by the pinned source; CP04 uses SQLite's
  supported online backup API (`Connection.backup`) from a pinned read snapshot,
  normalized to a self-contained `journal_mode=DELETE` artifact. No owner DB,
  no credential material.
- **Managed F02 ownership:** a managed sandbox carries `.f02-provision.json`;
  CP04 refuses live backup of it (`BackupSourceError`) to avoid bypassing the
  accepted lease or opening a second writer; an independent disposable copy
  fixture validates against `iot.f02_schema.validate_schema`.
- **History/audit protected tables per family** (`FAMILY_HISTORY_TABLES`):
  greenhouse `vent_simulation_events`, `pump_simulation_events`,
  `irrigation_events`, `vent_legacy_reconciliation`; f02 `iot_registry_audit`,
  `f02_registry_audit_payload`, `iot_binding_revision`, `iot_session`,
  `iot_event`; f03 `f03_command_ledger`, `f03_dispatch_attempt`,
  `f03_operation_inbox`; cp02 `c02_record_history`, `c02_auth_audit`.
- **Immutable history triggers verified on restore** (`HISTORY_PROTECTION_TRIGGERS`,
  each requiring `RAISE(ABORT)`): cp02 4 triggers across 2 tables; f02 15 triggers
  across 5 tables; f03 6 triggers across 3 tables; greenhouse 0 (its exact
  structure is validated by the CP03 destination validator instead).
- **Authority-relevant tables per family** (`AUTHORITY_SPEC`): f02
  `iot_credential_ref.status`, `iot_node_grant.status`, `iot_session.state`,
  `iot_resource_binding.status`, `iot_node.lifecycle`; f03
  `f03_current_authority`; cp02 `c02_membership.status`,
  `c02_device_grant.status`, `c02_auth_session.status`; greenhouse none.
- **Snapshot semantics:** the reader transaction's first read is the linearization
  point; committed rows before it are included, later commits and uncommitted
  transactions excluded; no checkpoint forced. Documented in
  `CP04_WAL_SNAPSHOT_POLICY.md`. Retention/RPO/RTO (A6-D09) and production
  migration maintenance (A6-D10) remain pending owner/Central decisions.
