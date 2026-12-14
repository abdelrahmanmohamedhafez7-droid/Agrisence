# P5 — Governing source inventory (CP01)

**Checkpoint:** `P5_CP01_SOURCE_AND_CONTRACT_INVENTORY`
**Lane:** P5 — G01 storage, identity, authorization, data isolation
**Repository:** `abdelrahmanmohamedhafez7-droid/Agrisence` (public)
**Entry (OFFICIAL_REF):** `parallel/p5-g01-storage-auth` @ `3649cc69e16ecd49d80ca08a0bf806738a1f888f`
**Execution branch:** `arena/f5cabea4-agrisence` (single-parent fast-forward chain from entry)
**Backend root (`ACTIVE_ROOT`):** `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2`

This inventory lists the governing sources P5 CP01 must respect, with the exact ref/commit
and blob identity each was read at. It is a **source-derived** record. It does not claim
lane or project acceptance, does not close A6/A5, and does not constitute G01 integrated
acceptance.

---

## 1. Governing lanes (fetch-only refs; read via `git show <sha>:<path>`)

| Lane | Ref | Commit | Identity read | Governing documents | Notes |
|---|---|---|---|---|---|
| P1 — runtime recovery | `parallel/p1-runtime-recovery` | `ad830a796473485dc0ca9c15db4dd8ba842e5fb4` | Historical runtime pins (Debian 12, CPython 3.12.12, SQLite 3.50.4, OpenSSL 3.0.20) | P1 lane docs + `PIN` blob check | Historical only; **not** claimed as the CP01 runtime. `A5_A6_PREDICATES.md` blob identical across `ad830a79`/`671ed4c3`/`e155d5a2`/`916d80ad`. |
| P2 — Flutter handoff | `parallel/p2-flutter-handoff` | `671ed4c3ef2ec709da2245917de54b82f2332293` | 27 proposed contracts (10 in G01), 154 schema files (130 proposed + 24 current), 276 fixtures (265 proposed + 11 current) | `P2-flutter/STATUS.json` (`LANE_ACCEPTED_BOUNDED`, `project_accepted=false`, `production_approved=false`), `FUTURE_CONTRACTS.md`, `gaps/current-future-gap-matrix.md`, `schemas/proposed/**` | All 27 contracts + G01 schemas are `PROPOSED_MOCK_ONLY` (`x-production-approved=false`, `x-actual-backend-implementation-claim=false`). Discrepancies recorded in `P2_DISCREPANCY_REGISTER.md`. |
| P3 — engineering GUI | `parallel/p3-engineering-gui` | `e155d5a2b575226762674164532890c95c225ed9` | `HANDOFF_MANIFEST.json` schema `p3-engineering-gui/handoff-manifest/v3`, 136 files | P3 lane manifest | Not a P5 authority; GUI-only. Cited for identity/traceability. |
| P4 — embedded handoff | `parallel/p4-embedded-handoff` | `916d80ad08307e345d620b7474284710567bb830` | `IDENTITY_ENROLLMENT_AND_SESSION_CONTRACT.md`, `TOPIC_IDENTITY_AND_MESSAGE_MATRIX.json`, `STATUS.json` (`lane_accepted=true`, `project_accepted=false`, `merge_authorized=false`) | F01 protocol `f01-msg/3.0`; topics `agrisense/up/{node}`, `agrisense/down/{node}`; new boot per reboot; server registry owns certificate-subject→node/credential mapping; **no enrollment REST endpoint** | P4 identity is the authoritative device identity vocabulary P5 must stay compatible with (see §4). |
| A6 — storage/auth gap ledger | `arena/797cdd6a-agrisence` | `0b811b56c9562f3ae88758ce0630d3b4ad4f0a7c` | 171 lane files; A6 started `48023032`/tree `e996700d`, baseline `d57dfd05` | `A6/README.md`, `A6/SOURCE_GAP_LEDGER.md` (17 gap IDs), `A6/G01_DECISION_PACKET.md`, `A6/G01_IMPLEMENTATION_PLAN.md`, `A6/G01_PROPOSED_DELTA.md`, `A6/SOURCE_REFERENCE_MANIFEST.json` | A6 role `A6_ARENA_EXECUTOR`; D01–D10 unresolved; **shadow** tables only (`a6_g01_principal_scope`, `a6_g01_device_ownership`, `a6_g01_migration_marker`, `auth_audit`); `ROLE_PERMISSIONS` owner{read,write,admin}/operator{read,write}/viewer{read} is a model, not production authority. |
| Central integration | `parallel/central-integration` | `41db190a46bd7427c0077035df8d13c0ceb34a22` | Central evidence + F04 gateway evidence | `central_integration/evidence/f04/cp01-gateway-core/A5_A6_PREDICATES.md` (blob `8442d328…`), `.../cp01-a/s3-proof-handoff.json`, `.../cp01-a/CP01-B-HANDOFF.md` | `A6_INT_01` predicate lives here (not in A6 lane docs). |
| A5/A6+A7 integration prep | `arena/803721a2` / `a6/a7/integration-prep/s4` | `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` | Baseline tree for A6 ledger | — | Baseline only; not advanced by P5. |
| A5 offline | `arena/a5-offline` | `40e6eb71…` | A5 offline work | — | Read-only reference; not advanced by P5. |
| main | `main` | `d80f903eb4d980c8e21d64447c31fc904f860a86` | — | — | Protected; not touched. |

Protected refs captured pre-work in `evidence/CP01/04_protected-refs-before.txt`.

---

## 2. A6 gap ledger (17 IDs) — status vocabulary `EXISTING · REUSABLE · MISSING · CONFLICTING · DEPENDENCY_GATED · OWNER_DECISION_REQUIRED`

From `docs/M3/parallel/A6/SOURCE_GAP_LEDGER.md` @ `0b811b56` (blob `98d1e7190dcf927a98aed014d3acb4b38499a098`):

| Gap ID | Obligation | A6 status | Owner/Central decision |
|---|---|---|---|
| A6-G01-USERS | Users & human authentication | MISSING; DEPENDENCY_GATED | Owner auth/session strategy; Central sequencing |
| A6-G02-MEMBERSHIP | Tenant membership | MISSING; REUSABLE substrate | Owner membership/role policy |
| A6-G03-ROLES | Role & permission semantics | MISSING; CONFLICTING (scope≠role) | Owner role policy; Central contract composition |
| A6-G04-FARM-OWNERSHIP | Farm ownership | MISSING | Owner ownership semantics |
| A6-G05-PLOT-SCOPE | Plot ownership & farm association | MISSING; CONFLICTING (two scope representations) | Owner canonical scope identity |
| A6-G06-CROP-SESSION | Crop sessions & historical identity | MISSING | Owner crop-session model |
| A6-G07-DEVICE-ENROLLMENT | Device ownership & enrollment | MISSING; DEPENDENCY_GATED | Owner enrollment/credential model |
| A6-G08-AUTHN-AUTHZ | Authentication vs authorization separation | MISSING; REUSABLE | Owner auth/session/transport; Central composition |
| A6-G09-REVOCATION | Membership & device revocation | MISSING; REUSABLE mechanism | Owner revocation policy; Central integration |
| A6-G10-IRRIGATION-HISTORY | Irrigation history preservation | EXISTING; REUSABLE | Central migration acceptance; owner retention |
| A6-G11-VENT-HISTORY | Ventilation history preservation | EXISTING; REUSABLE | Central migration acceptance; owner reconciliation |
| A6-G12-MIGRATION-VERSION | Migration & schema versioning | REUSABLE; CONFLICTING (two version authorities) | Central sequence; owner rollback policy |
| A6-G13-BACKUP-RESTORE | Backup, restoration, retention | MISSING; REUSABLE; OWNER_DECISION_REQUIRED | Owner backup/retention/RPO/RTO |
| A6-G14-TRANSACTIONS | Transaction boundaries & concurrency | REUSABLE; DEPENDENCY_GATED; CONFLICTING (two authorities) | Central architecture; owner topology |
| A6-G15-AUDIT-HISTORY | Audit & historical preservation | MISSING; REUSABLE | Owner audit/retention; Central F03/F04 contracts |
| A6-G16-STORAGE-ENGINE | Storage authority & engine | EXISTING; OWNER_DECISION_REQUIRED | Owner final engine |
| A6-G17-API-SCOPE | Actual API scope/auth behaviour | MISSING; CONFLICTING (documented trust gap) | Owner transport/auth; Central API sequencing |

A6 also records `ROLE_PERMISSIONS = owner{read,write,admin}, operator{read,write}, viewer{read}` and
99 R1 tests — these are **lane-local model evidence**, not production authority.

---

## 3. A6_INT_01 predicates (Central integration evidence)

From `docs/M3/central_integration/evidence/f04/cp01-gateway-core/A5_A6_PREDICATES.md`
@ `916d80ad` (blob `8442d3289bf11968e82d0f304a012ab25a8c5ea9`):
`A6_INT_01 = A6_INT_01_STRICT_RECONCILIATION_BEFORE_REUSE`. Status remains
`OPEN_BLOCKING_APPLICABLE_REUSE`; it is **not** closed by CP01 and is **not** the
B23 negative worker-cause probe (`B23_SPECIFIC_NEGATIVE_CAUSE = NOT_ESTABLISHED`).
Seven reconciliation predicates are listed (authorized test-local exceptions only;
every authoritative open failure fails; missing authoritative attestations fail;
exact identity+outcome correspondence; duplicate/contradictory/malformed/unmatched
records fail; every material invalid record affects the verdict; parent/child
attribution + population conservation). P5 CP01 does **not** re-open A5/A6.

---

## 4. G01 conditions & P4 identity compatibility

### 4.1 `s3-proof-handoff.json` G01 conditions (Central `parallel/central-integration` @ `916d80ad`)

The Central S3 handoff (`cp01-a/s3-proof-handoff.json`) defines 22 conditions in two
mandatory groups: **G01-01..G01-11** (nine-consumer path/semantics/carrier proof groups)
and **G02-01..G02-11** (alias catalog / supported paths). `CP01-B-HANDOFF.md` requires
**all G01 and G02 groups**. These are **S3 rule-path proof conditions for the nine
consumers**, not P5-T01..T12 storage/auth controls — the two naming systems must not be
conflated:

| Condition | Group | Obligation class |
|---|---|---|
| G01-01 | `independent_nine_consumer_path_oracle` | independent source-derived inventory; exact forward/reverse bindings; mutation detection |
| G01-02 | `simulation_and_greenhouse_semantics` | feature/category/representation; applicability; validation; authority restriction |
| G01-03 | `pump_policy_and_water_source_semantics` | parameter binding; branch/metadata; invalid/missing; no actuation authority |
| G01-04 | `irrigation_and_pump_operation_semantics` | source-bound semantics; evidence identity; pre-write rejection; A01–A06/B01–B04/C01 |
| G01-05 | `ventilation_and_lifecycle_semantics` | selected/unselected context; missing/optional/invalid; profile/metadata; authority restriction |
| G01-06 | `all_nine_actual_entry_carriers` | original evidence preserved; actual boundary rejection before persistence |
| G01-07 | `greenhouse_request_actual_intersections` | actual-boundary evidence rejection; missing/error; pre-write no-mutation |
| G01-08 | `pump_create_actual_intersections` | first-operation scope; missing/invalid fail-closed; pre-write no-mutation |
| G01-09 | `pump_transition_actual_intersections` | original evidence persistence; pre-database rejection; cancel/fault/timeout distinct |
| G01-10 | `vent_controller_actual_intersections` | default/profile gap semantics; inclusive release boundary; no new thresholds |
| G01-11 | `vent_lifecycle_actual_intersections` | bounded duration domain; expiry boundary; pre-database rejection; A/B identity |

`CP01B_S3_STATIC_HANDOFF = PREPARED_NOT_EXECUTED`; proof_case_count_sum = 3795, 49 suites.
P5 CP01 does **not** execute or close these.

### 4.2 P4 identity vocabulary P5 must remain compatible with

From `P4-embedded/IDENTITY_ENROLLMENT_AND_SESSION_CONTRACT.md` @ `916d80ad`:

- Main and camera are **separate principals** (separate certificates, node IDs, boot/session
  identities, per-stream counters); neither may borrow the other's credential/sequence.
- MQTT client ID, payload `node_id`, certificate subject, or a user property **alone** is not
  enrollment authority. Certificate-subject→node/credential mapping is **server-owned**.
- **New boot identity per actual reboot**; application session is server-owned; reconnect must
  not manufacture a reboot or reset counters; revoked session/credential cannot be revived by
  reconnect.
- **No enrollment REST endpoint** is specified or invented; provisioning is out of band; no
  production enrollment API is supplied.
- Tenant ownership belongs to registry authority; **farm/plot resource keys do not create tenant
  authority**.
- `F02 ReplayState/validate_replay` manifest is exactly `telemetry + heartbeat` (not all ten
  F01 streams); capture/image/operation_evidence have no implied F02 cursor/admission path.
- Topics: `agrisense/up/{node}`, `agrisense/down/{node}`, `f04/trusted/{original_source_topic}`
  (broker plugin only; device publish DENIED).

P5 CP01 uses exactly this compatible model: F02 `SyntheticPrincipal` + server-resolved
credential/binding via `Sessions._authority`, and it does not invent any enrollment endpoint.

### 4.3 P2 proposed G01 API vocabulary (PROPOSED_MOCK_ONLY — lane-reviewed draft only)

| Contract | Method | Path | Scope | Auth required |
|---|---|---|---|---|
| G01-AUTH-LOGIN-V1 | POST | `/api/v2/auth/login` | USER | no |
| G01-AUTH-LOGOUT-V1 | POST | `/api/v2/auth/logout` | USER | yes |
| G01-AUTH-REFRESH-V1 | POST | `/api/v2/auth/refresh` | USER | no |
| G01-MEMBERSHIPS-V1 | GET | `/api/v2/auth/memberships` | USER | yes |
| G01-FARMS-LIST-V1 | GET | `/api/v2/farms` | USER | yes |
| G01-UNITS-LIST-V1 | GET | `/api/v2/farms/{farm_id}/units` | FARM | yes |
| G01-DEVICES-LIST-V1 | GET | `/api/v2/units/{unit_id}/devices` | UNIT | yes |
| G01-SESSIONS-LIST-V1 | GET | `/api/v2/units/{unit_id}/crop-sessions` | UNIT | yes |
| G01-IMAGE-HISTORY-V1 | GET | `/api/v2/units/{unit_id}/disease-images` | UNIT | yes |
| G01-REPORTS-EXPORT-V1 | GET | `/api/v2/units/{unit_id}/reports` | UNIT | yes |

Scope levels `USER | FARM | UNIT | WINDOW | ADMIN`; roles `OWNER | MANAGER | OPERATOR | VIEWER`;
prefixes `farm-`, `unit-`, `plot-`, `dev-`, `sen-`, `cs-`, `ses-`, `mem-`. These remain
proposals and are **not implemented** by P5.

---

## 5. Source-identity pins verified at CP01 entry

Verified against the directive-pinned baseline (see `evidence/CP01/03_source-pins.txt`):

| Path | Blob SHA-1 | Match |
|---|---|---|
| `services/persistence.py` | `18cba2a37597fe061242392793b1277768287f76` | PINNED ✓ |
| `iot/f02_registry.py` | `844c43acc52f9a2eabd18f9e79a4b569f92e823a` | PINNED ✓ |
| `iot/f03_authority.py` | `15ea5cdea3196a4ff0896e72d2686eaf5e9de591` | PINNED ✓ |
| `iot/f01_contracts.py` | `33b3d6330de56f6df14e97790a25e30c21a0f45f` | PINNED ✓ |
| `api/app.py` | `3f06c080619ecc19c8b9220e908daebf52ed6cb3` | PINNED ✓ |

A6 baseline citations inside `SOURCE_GAP_LEDGER.md` reference earlier baseline blob hashes
(e.g. `api/app.py` `8c8a2c9a…`, `services/persistence.py` `6a9f28a4…`) at common baseline
`d57dfd05`; the pinned entry blobs above are the current HEAD values and are the ones P5 pins.

---

## 6. What this inventory does NOT claim

- Not G01 integrated acceptance; not General Central approval; not lane acceptance.
- A5/A6 closure or A6_INT_01 closure — Central determinations.
- Production authentication, authorization, identity store, migration, or storage-engine change.
- Any runtime equivalence to the historical P1 qualified runtime.
