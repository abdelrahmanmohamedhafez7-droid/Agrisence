> **CP05 R1 update:** IR-06/IR-09 R1: `cp02_interface/0.1.2`, `cp04_interface/0.1.1`; per-operation process-local trusted fixture freshness, not a deployable authority API. Missing binding denies; F02/F03 structural only.

# P5 — Versioned interface register for P6 / P7 / G02 consumers

**Checkpoint:** `P5_CP02_AUTHORIZATION_AND_MEMBERSHIP_CORE` (CP01 entries preserved)
**Status of every entry:** `LANE_REVIEWED_DRAFT_ONLY` — this is a **proposal for review**.
It is **not** an accepted contract, not implemented by P5, not production-approved, and carries
no owner signature. No entry here may be consumed as implemented authority until a separately
authorised checkpoint implements and verifies it.

**Register version:** `p5-interface-register/0.2.3-draft`
**Previous version:** `0.2.2-draft` (CP03) — CP04 adds IR-09 (backup/restore/history interface, `p5-cp04-interface/0.1.0`) without changing IR-01..IR-08.
**Subject commit (CP01 executable):** `1f196c7a6ac7d980f8934e506a9821d0319b3702` (tree `4d15ae2c2a83c8b6ead77a16c93fca7e1e8fe415`)
**Subject commit (CP02 executable, corrected):** `4563769a9d4a3bff8df1ced1526a9cad3483464d` (tree `1c2aad7a385966f901395a4a9ec06ad09eb2eee1`); original `97954ad3` preserved in evidence.
**Entry:** `parallel/p5-g01-storage-auth` @ `3649cc69e16ecd49d80ca08a0bf806738a1f888f`

Each entry states: the **existing verified seam** a consumer may rely on today (and its exact
blob), and (where relevant) the **proposed interface** that is draft-only.

---

## Compatibility baseline (must not be broken by P5 or consumers)

| Concern | Authoritative voice | Value at CP01 | Source |
|---|---|---|---|
| Deployment mode | F01 `Deployment` | `simulation` only for F02/F03 primitives; `physical` exists but no production authn | `iot/f01_contracts.py` (`33b3d633…`) |
| Identifier grammar | F01 `_TOKEN` | `[A-Za-z0-9][A-Za-z0-9._~-]{0,127}` ASCII | `iot/f01_contracts.py` L28 |
| Resource keys | F02 schema / F03 contracts | pump `v1:[farm,plot]`; window `vent_v1:[farm,plot,"a"\|"b"]` | `iot/f02_schema.py` CHECK; `iot/f03_contracts.py` |
| Device identity | P4 identity contract | separate main/camera principals; new boot per reboot; server-owned credential mapping; **no enrollment REST endpoint** | P4 `IDENTITY_ENROLLMENT_AND_SESSION_CONTRACT.md` @ `916d80ad` |
| Scope model | F02/F03/F02-C | `(mode, environment, tenant_id, farm_key, plot_key)`; farm/plot are partitions, **not** authentication | `services/persistence.py` docstring; `iot/f03_contracts.py` L639 |
| API scope levels (proposed) | P2 proposals | `USER \| FARM \| UNIT \| WINDOW \| ADMIN` (PROPOSED_MOCK_ONLY) | P2 @ `671ed4c3` |
| Roles (proposed) | P2 proposals / A6 model | P2 wire roles `OWNER \| MANAGER \| OPERATOR \| VIEWER`; A6 model owner{read,write,admin}/operator{read,write}/viewer{read} | P2 / A6 — both non-authoritative |

---

## IR-01 — F02 managed synthetic session authority seam (EXISTING; consumer-stable)

- **Source blob:** `iot/f02_sessions.py` `bcead1bf…`, `iot/f02_registry.py` `844c43ac…`,
  `iot/f02_managed_database.py` `332447ef…`
- **Verified by CP01:** positive + 9 denial cases + bounded revocation (see
  `evidence/CP01/13_sanitized-logical-outputs.md`).
- **Contract for consumers (P6/P7/G02, F04):**
  - `ManagedSimulation(root, environment=...)` is an exclusive lease on a synthetic DB in a
    private `0700` root with a startup lock; no default/env DB path is used.
  - `Sessions(Registry(lease, administrator=SyntheticAdministrator()))` resolves a
    `SyntheticPrincipal(environment, principal_ref, credential_version)` against durable
    `iot_credential_ref/iot_node/iot_tenant/iot_deployment/iot_binding_revision` where all are
    `active`; failure raises `ProvisioningError` and leaves state unchanged.
  - `start_boot(principal, boot_id, session_id, authorization=...)` requires a
    `SyntheticAdministrator`; returns `{node_id, old_boot, new_boot, new_session,
    credential_version, binding_revision, authorized_by}`.
  - Audit actor is `synthetic-principal:<principal_ref>`; credential revocation invalidates the
    active session with one `authority_session_invalidated` row.
- **Explicit limit:** this is **device/synthetic** authority, not a human principal. P6/P7/G02
  must not treat a `SyntheticPrincipal` as an authenticated user.

---

## IR-02 — F03 caller-authority admission seam (EXISTING; consumer-stable)

- **Source blob:** `iot/f03_authority.py` `15ea5cde…`, `iot/f03_contracts.py` `7276cc8e…`,
  `iot/f03_ledger.py` `a3feb180…`, `iot/f03_schema.py` `076f9773…`
- **Verified by CP01:** positive (admitted, disposition `AUTHORIZED`, provenance `fixture`) +
  8 denial cases with unchanged ledger digest.
- **Contract for consumers:**
  - `admit(scope: LedgerScope, authorization: FixtureAuthorization)` — accepts only a resolved
    `LedgerScope(mode='simulation', environment, tenant_id, farm, plot)` and an explicit
    `FixtureAuthorization(kind='simulation_fixture', reference=...)`.
  - Refuses (raises `AdmissionRefused`) credential-shaped caller fields (`token`, `password`, …)
    and unresolved-authority fields (`raw_tenant`, `claim`, …), and malformed scope dicts.
  - `ledger.submit(conn, CommandSubmission(...), now_utc=...)` records a command with
    `authorization_provenance='fixture'` (CHECK-constrained); cross-scope resources raise
    `F03ScopeError` at `CommandSubmission` construction.
  - Provisioning: `f03_schema.provision(root, installed_at_utc=...)` on a private `0700` root.
- **Explicit limit:** `admit` is **not** authentication; `FixtureAuthorization` is **not** real
  pump/venting authority. F03 does not resolve credentials.

---

## IR-03 — Proposed G01 HTTP surface (DRAFT ONLY — not implemented)

Derived from P2 proposed contracts (`PROPOSED_MOCK_ONLY`) and constrained by the P4 rule that
**no enrollment REST endpoint** may be invented and by the A6 rule that farm/plot keys do not
create tenant authority. **None of these routes exists in the backend.** P6/P7/G02 may reference
them only as a draft.

| Draft ID | Method | Path | Proposed scope | Authn (draft) | Notes |
|---|---|---|---|---|---|
| D-G01-01 | POST | `/api/v2/auth/login` | USER | none | Establishes a session; no backend route exists today |
| D-G01-02 | POST | `/api/v2/auth/logout` | USER | required | Ends a session |
| D-G01-03 | POST | `/api/v2/auth/refresh` | USER | none | Refreshes a session; token semantics NOT designed in P5 |
| D-G01-04 | GET | `/api/v2/auth/memberships` | USER | required | Membership list; role vocabulary from P2 is proposed only |
| D-G01-05 | GET | `/api/v2/farms` | USER | required | Farm list |
| D-G01-06 | GET | `/api/v2/farms/{farm_id}/units` | FARM | required | Units of a farm |
| D-G01-07 | GET | `/api/v2/units/{unit_id}/devices` | UNIT | required | Devices of a unit |
| D-G01-08 | GET | `/api/v2/units/{unit_id}/crop-sessions` | UNIT | required | Crop-session list (P2 proposal) |
| D-G01-09 | GET | `/api/v2/units/{unit_id}/disease-images` | UNIT | required | Image history |
| D-G01-10 | GET | `/api/v2/units/{unit_id}/reports` | UNIT | required | Reports export |

**Prohibited in this draft:** any credential/password/token field, any encryption/hashing scheme,
any session-lifetime constant, any enrollment route, and any ownership derivation from a
caller-supplied id. These require an authoritative owner/Central requirement (A6-G01/G07/G08).

---

## IR-04 — Internal read contract (EXISTING; draft exposure)

- **Source blob:** `iot/f02c_read.py` `bd49046c…` — `f02c-internal-read/2`.
- `ReadScope(tenant_ids, environment, farm_key=None, plot_key=None, node_scope=False,
  historical=False)`; tenant IDs are authoritative; farm/plot narrow only; `ScopeRefused` is
  non-disclosing; projections revalidated against current authority.
- **No HTTP route** is defined; it is an internal interface for trusted callers. Exposing it is
  out of scope for CP01 and requires a later authorised checkpoint.

---

## IR-05 — Device identity / transport compatibility (EXISTING + P4)

- `iot/f04_principal.py` `derive_f02_principal` converts a transport `AuthenticatedPrincipalContext`
  into an F02 principal and refuses outside `sim`/`broker`; it is **not** authorization.
- P4 topic identities `agrisense/up/{node}`, `agrisense/down/{node}`; protocol `f01-msg/3.0`;
  certificate-subject→node/credential mapping is server-owned; no enrollment endpoint.
- Any G02 control-intent consumer must submit through the F03 ledger (`pump_run` / `pump_stop` /
  `window_state`), never bypass it.

---

---

## IR-06 — CP02 consumer-facing authorization interface (PROPOSED_BOUNDED_CANDIDATE; importable, isolated)

- **Module:** `scripts/parallel/p5_storage_auth/cp02_interface.py` — `p5-cp02-interface/0.1.0`.
- **Classification (mandatory tags):** `PROPOSED_BOUNDED_CANDIDATE` /
  `NOT_PRODUCTION_AUTHENTICATION` / `NOT_SHARED_API_IMPLEMENTATION`.
- **Import path for a consumer (read-only reference):**
  `from scripts.parallel.p5_storage_auth.cp02_interface import ...`.

### Consumer-facing types and semantics

| Element | Contract |
|---|---|
| `ResolvedPrincipal` | Server-resolved principal with provenance: `user_id`, `principal_domain` (`human_fixture`), `provenance` (`cp02_fixture_auth_session`), `auth_session_ref`, `is_production_authentication` (always `False` in CP02). |
| `TrustedPrincipalProvider` (Protocol) | The seam a future owner-approved trusted provider implements: `resolve(conn, context_ref, now_tick) -> ResolvedPrincipal`; `provider_kind`; `is_production_authentication`. |
| `ScopeIds` / `RequestClaims` | Scope ids (tenant/farm/plot + optional crop/device/record) and caller claims. `role/permission/actor/user_id/scope` are CLAIMS and are refused (`DENY_REQUEST_AUTHORITY_FIELD`). |
| Requested `action` | Closed `ACTION_PERMISSION`: `list/detail/nested_lookup/history/paginate/download/export → read`; `update → write`; `delete → admin`. Device actions refused (`DENY_UNSUPPORTED_ACTION`). |
| Current `decision` | `Decision(allowed, reason_class)`; `public_view()` returns `{allowed: True}` or `{allowed: False, error: <one of unauthenticated/forbidden/invalid_request>}`. |
| Membership/revocation semantics | Membership `(user, tenant, farm, plot[, crop])` with role + status; revoked/inactive/absent deny; ambiguous deny; revocation linearized at COMMIT (see CP02_REVOCATION_TRANSACTION_POLICY.md). |
| Denial taxonomy | Internal `DENY_*` classes (`DENIAL_TAXONOMY`) mapped to 3 non-disclosing public errors via `public_denial(reason_class)`. |
| Audit context | `AuditContext` recorded in immutable `c02_auth_audit` (trusted actor, requested/resolved scope, action, outcome, reason class, membership/grant state, fixture clock tick, correlation id, provenance). |
| Failure / unavailable authority | Missing/unsupported provider → `DENY_AUTHORITY_UNAVAILABLE` / `DENY_PRINCIPAL_PROVIDER_UNSUPPORTED` (fail closed); unexpected provider exception → fail closed. |
| Fixture-only examples | `cp02_interface.EXAMPLES` (classification map + fixture usage string). |

### Discrepancies and unapplied integration proposals (recorded, not applied)

- **DISC-CP02-01** `c02_*` table/`user_id` vocabulary is lane-local synthetic; it does **not**
  map to P2 `usr-/mem-/ses-` DTOs (see P2 register). No P2 mock contract is promoted.
- **DISC-CP02-02** CP02 crop-session fixture entity is synthetic; shared source has no
  crop-session entity (A6-G06). Not a shared schema change.
- **DISC-CP02-03** Role vocabulary `owner/operator/viewer` follows the A6 isolated model, not
  P2 `OWNER/MANAGER/OPERATOR/VIEWER`; classification `PROPOSED_BOUNDED_CANDIDATE_NOT_APPROVED_PRODUCTION_POLICY`.
- **PROPOSAL-CP02-A (unapplied)** Wire CP02 authorization into `api/app.py` protected routes:
  **not applied**; requires G01 route authorization + owner A6-D03/D04/D06/D07 decisions.
- **PROPOSAL-CP02-B (unapplied)** Replace `FixturePrincipalProvider` with an owner-approved
  trusted provider implementing `TrustedPrincipalProvider`: **not applied**; the seam is ready,
  no approved provider exists.
- **PROPOSAL-CP02-C (unapplied)** Adopt `c02_*` tables into a shared migration: **not applied**
  (CP03 storage/migrations; owner migration policy A6-D10).

**Do not** treat IR-06 as a shared API implementation, production authentication, or an
approved role policy. P6/P7/G02 may import the leaf vocabulary for review only.

---

## Change discipline for this register

- Version string changes only by lane-reviewed commit; every change records which signal
  (owner/Central requirement) authorised it.
- No entry may be promoted from `LANE_REVIEWED_DRAFT_ONLY` to implemented without an authorised
  implementation checkpoint and its own evidence.
- This register does not authorise any production route, credential scheme, or storage engine.


## IR-07 — CP02 correction semantics for the IR-06 consumer interface (Directive 03)

**Status:** `LANE_REVIEWED_DRAFT_ONLY` · **Interface version:** `p5-cp02-interface/0.1.1`
**Subject:** corrected executable `4563769a9d4a3bff8df1ced1526a9cad3483464d`.

The IR-06 interface is unchanged in shape; the correction fixes four behavioral
defects and adds documented policy markers in `cp02_interface.py`:

| Marker | Semantics |
|---|---|
| `DECISION_AUDIT_POLICY = 'one_truthful_final_decision_audit_per_completed_request'` | Exactly one audit row per completed request; the persisted `outcome`/`reason_class` equals the returned `Decision`; a denied operation never carries an ALLOW final audit. |
| `READ_LINEARIZATION_POLICY = 'finalize_write_lock_read_linearization'` | A protected read runs a coherent read-snapshot pre-check, then a finalizing `BEGIN IMMEDIATE` transaction (the linearization point) that re-verifies the decision, selects the data and appends the final audit before COMMIT. A revocation committed before the finalizing lock is respected; a revocation during it is ordered after. |
| `HISTORY_CLOSED_CROP_POLICY = 'closed_crop_history_readable_current_membership'` | Effective ancestry comes from the stored record row; `history` remains readable for a CLOSED crop session under current membership; ordinary detail/download/update deny `DENY_RESOURCE_INACTIVE`. |
| `MUTATION_AUDIT_ATOMICITY_POLICY = 'mutation_and_success_audit_single_transaction'` | Protected mutation and its mandatory success audit commit in one transaction; an audit-write failure rolls the mutation back. |

Consumer-visible behavior changes (all within `PROPOSED_BOUNDED_CANDIDATE` /
`NOT_PRODUCTION_AUTHENTICATION` / `NOT_SHARED_API_IMPLEMENTATION`):
- The read operations `op_list/op_detail/op_nested_lookup/op_download/op_export/op_history/op_paginate`
  accept optional deterministic test hooks `after_authorize_hook` and `in_finalize_hook`
  (used only by the concurrency controls; default `None`).
- History items now include `record_uid`, `actor_domain`, `correlation_id`; the
  history query is keyed by the immutable `record_uid`.
- `OpResult.decision`/`audit` always correspond; callers must not rely on a
  prior authorization result as a reusable permit.
- Discrepancies: none new against shared source; the correction is lane-local.



---

## IR-08 — CP03 storage/migration interface (PROPOSED_BOUNDED_CANDIDATE; lane-local, not shared)

**Status:** `LANE_REVIEWED_DRAFT_ONLY` · **Interface version:** `p5-cp03-interface/0.1.1` (correction; was `0.1.0`)
**Subject:** tested executable `9a3574907d6f5fbda2b65970f023cbfa4ec754b6` (tree `95f3f059…`); correction executable `7ea1a98c578033982e84122e323b7dd9593faf51` (tree `b4a9bab2…`).
**Classification:** `PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_MIGRATION` /
`NOT_SHARED_API_IMPLEMENTATION` / `NOT_LANE_ACCEPTANCE`.

CP03 adds an **isolated, namespaced** versioned migration candidate
(`cp03_*` modules, `c03_*` objects) over four actual source families. It is
**not** a shared storage engine, **not** a production migration, and promotes no
P2 mock contract. It reuses the accepted source validators unchanged.

| Family | Source identity | Candidate plan | Candidate objects (`c03_*`) |
|---|---|---|---|
| `greenhouse_store` | `PRAGMA user_version ≤ 2` | `greenhouse_vent_v2` | none (source marker is completion); additive `vent_legacy_reconciliation` |
| `f02_iot` | `f02_iot/1`, `user_version=2` | `f02_iot_v1_candidate` | `c03_schema_meta` (+immutable triggers), `c03_iot_node_scope`, `c03_iot_plot_scope` |
| `f03_command_ledger` | `f03_command_ledger/9` | `f03_command_ledger_v9_candidate` | `c03_schema_meta`, `c03_f03_ledger_scope` |
| `cp02_candidate_fixture` | corrected fixture | `cp02_fixture_candidate` | rebuilt `c02_membership` composite crop FK + 5 `c03_c02_*` indexes + marker |

Consumer-visible contract:

- `migrate(conn, applied_at_utc=, fail_at=, verify_conservation=True)` returns an
  outcome `migrated | already_applied` (idempotent), single transaction, fail
  closed, no destructive repair; requires `PRAGMA foreign_keys=ON` and an
  explicit UTC `applied_at_utc`. **Correction (0.1.1):** `verify_conservation`
  is a mandatory gate (must be `True`; anything else refused); conservation,
  exact structural destination validation and the authoritative AFTER snapshot
  run BEFORE COMMIT inside the owned transaction; destination validation is
  structural against producer-derived references (never object-name-only);
  reopen re-validates the complete destination schema, history protections,
  integrity and foreign keys in one coherent snapshot. Policies:
  `CONSERVATION_GATE_POLICY`, `DESTINATION_VALIDATION_POLICY`,
  `REOPEN_VALIDATION_POLICY`.
- Refuses unknown/incompatible/future schema before any write
  (`UnknownSchemaError`, `IncompatibleSchemaVersion`, `SchemaShapeError` with
  preserved source-validator cause).
- Marker namespace `c03_schema_meta` component `p5_cp03_storage_candidate` v1.
- No default/production DB path; disposable `/tmp` subjects only.

**Do not** treat IR-08 as a shared migration or production storage authority.
Future shared adoption is only the **unapplied** proposal
`CP03_CENTRAL_ADOPTION_PROPOSAL.md` (P5-ADOPT-03). No P2 route (`D-G01-*`) or
IR-03 is implemented; discrepancies P2-D-04/05/06/08/10/11 remain.

---

## IR-09 — CP04 backup/restore/history interface (PROPOSED_BOUNDED_CANDIDATE; lane-local, not shared)

**Status:** `LANE_REVIEWED_DRAFT_ONLY` · **Interface version:** `p5-cp04-interface/0.1.0`
**Subject:** tested executable `dbf36d1088f523880bc8dc18f4cc4d68ff622d9f` (tree `64503b3d…`); recovery increment `89633437` (unqualified).
**Manifest schema:** `p5-cp04-backup-manifest/v1`.
**Classification:** `PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_BACKUP_RESTORE_POLICY` /
`NOT_PRODUCTION_AUTHENTICATION` / `NOT_SHARED_API_IMPLEMENTATION` / `NOT_LANE_ACCEPTANCE`.

CP04 adds an **isolated, namespaced** backup / restore / history-and-audit
candidate (`cp04_*` modules) over the same four CP03 families. It is **not** a
production backup/restore policy, **not** a second production authority ledger,
and promotes no P2 mock contract. No shared module imports `cp04_*`.

| Entry point | Module | Notes |
|---|---|---|
| `create_backup_root` / `dispose_root` | `cp04_backup.py` | private 0700 `/tmp/p5-cp04-backup-*` |
| `assert_admissible_backup_source(path)` | `cp04_backup.py` | private disposable `/tmp` subject file only; refuses managed F02 sandbox under lease |
| `backup_snapshot(source, snapshot_at_utc=, backup_root=, progress_hook=)` | `cp04_backup.py` | WAL-consistent online backup from pinned read snapshot (no checkpoint forced) |
| `validate_manifest_shape` / `parse_manifest` / `load_manifest` | `cp04_restore.py` | strict manifest verification (`backup_id` self-consistency) |
| `restore_backup(backup_root, target_root=, expected_manifest_sha256=, current_authority_path=, reconciliation_record=, fail_at=)` | `cp04_restore.py` | isolated fail-closed restore; target removed on failure/interruption |
| `classify_activation` / `activate_restored_authority` | `cp04_restore.py` | fail-closed authority activation gate (`AuthorityActivationError`) |
| `verify_history_protections` / `verify_restored_state` / `verify_restored_schema` | `cp04_restore.py` | restored-state verification |
| `run_backup_controls` / `run_history_controls` | `cp04_backup_controls.py` / `cp04_history.py` | 7 + 8 bounded controls |
| `reconcile_actual_cp04_artifacts` | `cp04_a6_adoption.py` | A6 reconciliation of actual CP04 records |

Policies (leaf constants in `cp04_interface.py`): `WAL_BACKUP_POLICY`,
`SNAPSHOT_LINEARIZATION_POLICY`, `RESTORE_POLICY`, `RESTORE_REFUSAL_POLICY`,
`MANIFEST_TRUST_POLICY` (checksum verifies integrity against a trusted expected
value — **not** owner authorization), `AUTHORITY_ACTIVATION_POLICY` (fail-closed
pending reconciliation — no silent resurrection), `HISTORY_POLICY`,
`PAGINATION_POLICY`, `FIXTURE_ONLY_AUTHORITY_POLICY`.

Typed refusal vocabulary: `Cp04BackupError` with `BackupSourceError`,
`BackupIntegrityError`, `BackupManifestError`, `RestoreTargetError`,
`RestoreRefusedError`, `RestoreInterruptedError`, `AuthorityActivationError`.

Activation states: `NOT_APPLICABLE_NO_CP02_AUTHORITY_TABLES`,
`PENDING_AUTHORITATIVE_RECONCILIATION`,
`ACTIVE_RESTORED_AUTHORITY_EQUALS_CURRENT_FIXTURE`,
`ACTIVE_AFTER_VERIFIED_BOUNDED_RECONCILIATION`,
`REFUSED_MISSING_RECONCILIATION_EVIDENCE`,
`REFUSED_CONTRADICTORY_OR_INCOMPLETE_EVIDENCE`.

**Do not** treat IR-09 as a shared backup/restore or production storage
authority. Future shared adoption is only the **unapplied** proposal
`CP04_CENTRAL_ADOPTION_PROPOSAL.md`. No P2 route (`D-G01-*`) or IR-03 is
implemented; discrepancies P2-D-04/05/06/08/10/11 remain. The manifest is not
production authenticity evidence; the bounded-fixture reconciliation record
(case E) is not an approved production revocation-recovery protocol.
