# P5 — Versioned interface register for P6 / P7 / G02 consumers

**Checkpoint:** `P5_CP01_SOURCE_AND_CONTRACT_INVENTORY`
**Status of every entry:** `LANE_REVIEWED_DRAFT_ONLY` — this is a **proposal for review**.
It is **not** an accepted contract, not implemented by P5, not production-approved, and carries
no owner signature. No entry here may be consumed as implemented authority until a separately
authorised checkpoint implements and verifies it.

**Register version:** `p5-interface-register/0.1.0-draft`
**Subject commit:** `1f196c7a6ac7d980f8934e506a9821d0319b3702` (tree `4d15ae2c2a83c8b6ead77a16c93fca7e1e8fe415`)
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

## Change discipline for this register

- Version string changes only by lane-reviewed commit; every change records which signal
  (owner/Central requirement) authorised it.
- No entry may be promoted from `LANE_REVIEWED_DRAFT_ONLY` to implemented without an authorised
  implementation checkpoint and its own evidence.
- This register does not authorise any production route, credential scheme, or storage engine.
