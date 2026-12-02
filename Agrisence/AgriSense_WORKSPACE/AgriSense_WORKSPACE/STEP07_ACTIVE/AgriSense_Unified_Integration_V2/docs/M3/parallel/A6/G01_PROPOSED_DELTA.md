# A6-CP01 — PROPOSED Implementation-Ready G01 Delta

**Everything in §2–§8 is PROPOSED.** It is not an implemented production
schema, API contract, or migration. It is derived from the gap ledger and
isolated feasibility evidence. Existing assets to retain are identified first.

## 1. Existing authoritative assets to retain (verified source)

| Asset | Source citation | Retain because |
|---|---|---|
| `GreenhouseStore` and its SQLite database (`AGRISENSE_DB_PATH`, default `data/agrisense_state.sqlite3`) | `services/persistence.py` blob `6a9f28a4…`; `api/app.py:416` | Authoritative irrigation/light/vent simulation history; WAL/FK/serialized migration discipline |
| Tables `irrigation_states`, `irrigation_events`, `light_samples`, `pump_simulation_*`, `vent_simulation_*`, `vent_overrides*`, `vent_legacy_reconciliation` | `services/persistence.py` DDL lines 192-545 | Nonempty historical records and accepted M3-D/M3-E behavior |
| F02 schema (22 tables/9 indexes/75 triggers) | `iot/f02_schema.py` blob `6cc8bef3…` | Tenant/plot/device/credential/binding/grant/session scope and immutable history |
| B1 provisioning/migration | `iot/f02_database.py` blob `8b72f6ee…` | Exclusive sandbox, online backup, fingerprint, `user_version=2`, quarantine semantics |
| Managed coordinator | `iot/f02_managed_database.py` blob `62365bc2…` `ManagedSimulation` | Exclusive lease, runtime profile, commit-uncertainty fail-closed behavior |
| Registry/session mechanisms | `iot/f02_registry.py`, `iot/f02_sessions.py` | Enrollment, credential versions, binding revisions, grants, revocation, session invalidation, audit |
| Existing migration tests | `tests/test_m3_e_vent_dual_window_migration.py`, `tests/test_f02_b1_3_database.py`, `tests/test_f02_b2_managed_database.py`, `tests/test_f02_b2_3_sessions.py`, `tests/test_persistence.py`, `tests/test_p0_c_scope_identity.py` | Regression protection for retained behavior |
| Trusted adapter boundary | `api/app.py` `_trusted_adapter` | Only existing trusted write boundary; must remain unchanged unless separately approved |

## 2. PROPOSED new entities / fields

The A6 probes used shadow tables in disposable databases only. They are a
feasible shape, not a frozen contract:

| PROPOSED entity | Purpose | Key constraints to preserve |
|---|---|---|
| `principal` | Human/service identity distinct from device credential | Stable server-side principal ID; no client-chosen authority; credential material external |
| `tenant_membership` | Principal↔tenant membership with role/status | Composite FK to tenant; unique `(tenant,principal)`; role enum; status active/revoked; timestamps |
| `farm_ownership` / `plot_ownership` | Owner/tenant binding for farm/plot aggregates | FK to authoritative `iot_plot` or canonical scope mapping; no cross-tenant substitution |
| `crop_session` | Stable crop-session identity and history binding | Scope + crop + start/end; historical irrigation/vent/camera records reference stable ID |
| `device_ownership` | Binds `iot_node` to tenant/farm/plot and enrolling principal | FK to `iot_node` and authoritative plot; unique node; status active/revoked |
| `principal_scope` (probe name `a6_g01_principal_scope`) | Membership role scoped to farm/plot | Composite FK to `iot_plot`; role/status CHECK; PK includes principal+scope |
| `device_ownership` (probe name `a6_g01_device_ownership`) | Tenant-consistent node ownership | Composite FK `(mode,environment,node_id,tenant_id)` to the authoritative `iot_node` unique identity **and** composite FK to `iot_plot`; PK `(mode,environment,node_id)`; status CHECK |
| `migration_marker` (probe name `a6_g01_migration_marker`) | Isolated shadow-plan marker | Exact plan/version row; `already_applied` only after complete structural validation; separate from `iot_schema_meta` |
| `auth_audit` | Append-only human/authz audit | Actor principal, action, resource, decision, reason, UTC timestamp; no token/secret payloads |

PROPOSED fields on existing entities should be additive nullable columns or
side tables; existing primary keys, payload JSON, timestamps and fingerprints
must not be rewritten.

## 3. Historical preservation requirements (verified feasible)

- `irrigation_states`, `irrigation_events`, `light_samples`, all pump/vent
  operation/event/override/reconciliation rows: **byte-identical logical
  records** before/after migration. The B1 probe compares complete ordered
  logical dumps and independently reopens the database.
- Legacy non-terminal vent operations must be recorded in
  `vent_legacy_reconciliation` using the source's **structural** windowed
  identity rule; no assignment to window A/B; terminal operations untouched.
- `light_samples` legacy `(kind,timestamp_utc)` rows must migrate to the exact
  scoped shape with empty-string legacy farm/plot values, preserving payload
  and `created_at`.
- F02 IoT rows must remain unchanged when G01 scope entities are added.
  `iot_schema_meta` stays `version=1`; a separate marker is required because
  the pinned schema enforces `CHECK(version=1)`.

## 4. PROPOSED interfaces and boundaries

- A server-side `PrincipalContext` established by the approved auth strategy;
  never constructed from client user/tenant/farm/plot identifiers.
- A repository-level authorization boundary with explicit decisions and denial
  reasons (modeled in `feasibility/authorization/model.py`). R1 binds device
  operations to a finite allowlist (`pump_resource`, `window_resource_a`,
  `window_resource_b`), the exact source resource key
  (`v1:[farm,plot]` / `vent_v1:[farm,plot,"a"|"b"]`) and exact required grant
  kind. Windowless defaults, arbitrary operation strings and grant-purpose
  substitution are rejected:
  `authorize_resource(principal, resource_claim, action)` and
  `authorize_device_operation(principal, claimed_node, claimed_scope, operation)`.
- Every protected operation re-reads authoritative membership/role/device state
  in the same transaction as the mutation; no cached permission across commits.
- Keep `_trusted_adapter` semantics for internal irrigation writes. G01 must not
  turn the shared adapter secret into a user/tenant credential.

## 5. PROPOSED migration sequencing (dependency ordered)

1. **Pre-migration:** verify backups, exact source versions, future-version
   rejection, and clean coordinator ownership.
2. **Additive G01 scope/ownership entities** in a single `BEGIN IMMEDIATE`
   transaction per authoritative database, with a dedicated migration marker
   (not `iot_schema_meta` for F02). No historical row rewrite.
3. **Backfill ownership only from explicitly reviewed mappings.** Unknown
   ownership must remain unassigned/blocked, not guessed.
4. **Add authorization enforcement** behind the approved principal propagation.
   R1 isolates human/service management authorization from device credential
   verification and device session authority; it does not implement or prove
   production device authentication.
   mechanism; client scope remains a claim.
5. **Enable new consumers (G02–G06)** only after F05 acceptance of the
   integrated storage/auth boundary.
6. **Rollback:** on any failure, roll back the transaction. For post-commit
   defects, restore from the verified pre-migration backup under the approved
   maintenance policy; never silently repair.

## 6. Backup/restore and concurrency acceptance (future)

- Nonempty backup using SQLite's online backup API (or approved engine
  equivalent); restore into an isolated path; compare ordered logical records,
  `integrity_check`, `foreign_key_check`, schema objects, and reopened usable
  state. Record RPO/RTO only after owner approval (D09).
- Integrated concurrency tests must cover: conflicting writers, uniqueness,
  stale authorization between decision and write, membership/device revocation
  concurrent with a protected operation, and worker restart behavior. The A6
  standalone two-connection results are bounded and do not prove this.

## 7. Dependency map

| Dependency | G01 reliance |
|---|---|
| B4 | Trusted ingestion/service boundary; enrollment/ownership integration |
| F02-C | Durable freshness/recovery and versioned state contracts |
| F03 | Command ledger/outbox and operation identity/authorization consumers |
| F04 | Secure transport and server-trusted principal propagation |
| F05 | **Required acceptance gate** before integrated G01 production behavior |
| G02 | Workers consume membership/scope; must re-evaluate authorization and use serialized writes |
| G03 | Camera jobs require device/crop/scope/time binding and protected image references |
| G04 | Faults/alerts consume ownership, audit, and authorization-denial events |
| G05 | Lifecycle/revocation must invalidate sessions and permissions |
| G06 | Six-journey acceptance must include auth/scope/IDOR/revocation and restore |
| Flutter | Login/tenant UI is unavailable until G01; scope pickers are not security controls; regenerate fixtures from accepted G01 source |
| Embedded | Enrollment/credentials/revocation remain offline until B4/F04; no silent protocol downgrade; no simulation→physical authority |

## 8. Transferability of each isolated probe

| Probe | Classification |
|---|---|
| Source-derived legacy fixture + ordered logical comparison | `DIRECTLY_REUSABLE_WITHIN_PROVEN_SCOPE` (fixture construction/oracle method) |
| Greenhouse additive migration/reconciliation/light scope rebuild | `REQUIRES_PRODUCTION_INTERFACE_ADAPTATION` |
| F02 shadow principal/device scope entities | `REQUIRES_G01_IMPLEMENTATION_AND_TEST` |
| FK/unique/delete/cross-tenant constraint probes | `DIRECTLY_REUSABLE_WITHIN_PROVEN_SCOPE` for constraint semantics; `REQUIRES_F05_ACCEPTANCE` for integration |
| Rollback / process interruption / idempotence / partial-state rejection | `REQUIRES_PRODUCTION_INTERFACE_ADAPTATION` |
| Online backup/restore equivalence | `REQUIRES_PRODUCTION_INTERFACE_ADAPTATION`; production policy `REQUIRES_OWNER_DECISION` |
| Two-connection concurrency and stale-state checks | `REQUIRES_F05_ACCEPTANCE`; `REQUIRES_G01_IMPLEMENTATION_AND_TEST` |
| Tenant-consistent composite ownership FK and exact grant binding | `DIRECTLY_REUSABLE_WITHIN_PROVEN_SCOPE` for isolated design evidence; `REQUIRES_G01_IMPLEMENTATION_AND_TEST` for production |
| Complete shadow structural/marker validation before idempotence | `DIRECTLY_REUSABLE_WITHIN_PROVEN_SCOPE`; production migration semantics `REQUIRES_OWNER_DECISION` and F05 acceptance |
| Authorization principal/resource model | `REQUIRES_PRODUCTION_INTERFACE_ADAPTATION`; auth strategy `REQUIRES_OWNER_DECISION` |
| Cross-tenant/IDOR/revocation/role/device negative controls | `REQUIRES_G01_IMPLEMENTATION_AND_TEST` against real API/repository; security certification not established |
