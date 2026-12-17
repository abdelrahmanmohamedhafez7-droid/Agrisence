> **CP05 R1 update:** CP05: P2 DTOs remain draft-only; role/session/error/USER-scope discrepancies are unresolved. Fixture freshness does not supply a P2 login or an API contract.

# P5 — P2 DTO discrepancy register (CP01)

**Checkpoint:** `P5_CP01_SOURCE_AND_CONTRACT_INVENTORY`
**P2 source:** `parallel/p2-flutter-handoff` @ `671ed4c3ef2ec709da2245917de54b82f2332293`
**P2 status (source):** `LANE_ACCEPTED_BOUNDED`, `lane_accepted=true`, `project_accepted=false`,
`external_team_released=false`, `merge_performed=false`, `production_approved=false`,
`flutter_build_performed=false`. All 27 proposed contracts and their 130 proposed schema files are
`PROPOSED_MOCK_ONLY` (`x-production-approved=false`,
`x-actual-backend-implementation-claim=false`, `runtime_verified=false`).

This register lists where P2's **proposed** G01 data-transfer objects / identifiers diverge from
the **existing** backend primitives P5 CP01 verified. Each discrepancy is a finding for review,
not a defect filing against P2 (P2's proposals are explicitly mock-only).

---

## Baseline P2 G01 vocabulary (from `schemas/proposed/` @ `671ed4c3`)

- Scope levels: `USER | FARM | UNIT | WINDOW | ADMIN` (`common/scope-context.json`).
- Identifier prefixes (`common/resource-identity.json`): `farm-`, `unit-`, `plot-`, `dev-`,
  `sen-`, `cs-`, `ses-`, `mem-`, `usr-`, `alt-`, `cap-`, `rcp-`, `job-`, `int-`, `rec-`, `rep-`,
  `cmp-`, `itm-`, `evt-`. Identifier regex `^[a-z0-9][a-z0-9-]{2,63}$`.
- Roles: `OWNER | MANAGER | OPERATOR | VIEWER`.
- Error envelope `common/error-envelope.json`; resource identity `common/resource-identity.json`;
  scope context `common/scope-context.json`.

## Existing backend vocabulary P5 CP01 verified

- F01 identifier grammar: `[A-Za-z0-9][A-Za-z0-9._~-]{0,127}` (ASCII) — `iot/f01_contracts.py`.
- F02 identifiers constrained in schema to `[A-Za-z0-9]` start and `[A-Za-z0-9._~-]*` —
  `iot/f02_schema.py` `text()`.
- F03 resolved scope: `(mode='simulation', environment, tenant_id, farm, plot)` with
  `farm`/`plot` normalised lower/strip — `iot/f03_contracts.py` `LedgerScope` L639.
- F02/F03/F02-C do **not** use P2 prefix conventions; they accept general identifiers.
- Existing identity is device/synthetic (`SyntheticPrincipal`), not a human `usr-` user.

---

## Discrepancies

| ID | Area | P2 proposal | Existing backend | Impact on P5 | Disposition |
|---|---|---|---|---|---|
| P2-D-01 | Farm identifier | `^farm-[a-z0-9][a-z0-9-]{2,60}$` | `LedgerScope.farm` is any non-empty lower/stripped string; F02 `farm_key` up to 16384 bytes | P2's `farm-` prefix is a mock convention, not enforced backend authority | PROPOSAL_REQUIRED — adopt or normalise at the G01 boundary only after owner decision; P5 does not enforce P2 prefixes |
| P2-D-02 | Unit vs Plot | P2 separates `unitId` (`unit-`) from `plotId` (`plot-`) | Backend has `farm_key`/`plot_key` only; no `unit` entity | Mapping `unit → plot` is undefined | BLOCKED_BY_AUTHORITATIVE_SOURCE (A6-G05 canonical scope identity) |
| P2-D-03 | Scope levels | `USER \| FARM \| UNIT \| WINDOW \| ADMIN` | Backend scope is `(mode, environment, tenant_id, farm, plot)` | P2 levels are UI/partition concepts, not enforced scopes | PROPOSAL_REQUIRED — must not be treated as backend enforcement |
| P2-D-04 | Roles | `OWNER \| MANAGER \| OPERATOR \| VIEWER` | No human role model in backend; A6 model uses owner/operator/viewer `ROLE_PERMISSIONS` | P2 and A6 disagree on role names (MANAGER absent in A6) | PROPOSAL_REQUIRED — reconcile with owner; neither is authoritative |
| P2-D-05 | User identity | `usr-`, `mem-`, `ses-` identifiers | No user/membership/auth-session tables in backend | P2 user/session DTOs have no backend counterpart | MISSING (A6-G01/G02) |
| P2-D-06 | Auth session vs device session | `G01-AUTH-*` "authentication session" `ses-` | Backend `iot_session` is a **device boot session**, not a human auth session | High-risk name collision: `ses-` must not be conflated with `iot_session.session_id` | RECORDED — separate namespaces required in any future implementation |
| P2-D-07 | Credential/token material | P2 login "tokens are synthetic strings" | Backend has **no** token/password concept; `SyntheticPrincipal` is a reference+version only; F03 refuses credential-shaped fields | P2 mock tokens carry no authority and must not be read as credential design | PROPOSAL_REQUIRED — no credential semantics may be inferred from P2 |
| P2-D-08 | Crop session | `G01-SESSIONS-LIST-V1` `cs-` | Backend has no crop-session entity (A6-G06) | DTO has no backend source | MISSING (A6-G06) |
| P2-D-09 | Device list | `G01-DEVICES-LIST-V1` `dev-`/`sen-` | Backend devices are F02 nodes/channels keyed by `node_id`/`channel_id` | `dev-`/`sen-` prefixes do not match F02 ids | PROPOSAL_REQUIRED — mapping to F02 ids required |
| P2-D-10 | Error envelope | `error-envelope.json` with `code/http_status/category/...` | Backend returns FastAPI `HTTPException` detail strings; F02 `ProvisioningError`, F03 `AdmissionRefused`/`F03ScopeError` are exceptions, not HTTP envelopes | No backend error envelope matches P2 | PROPOSAL_REQUIRED |
| P2-D-11 | `farm_id` optional/null | `scope-context.farm_id` may be null (USER scope) | F03 requires non-empty `farm`/`plot`; F02 REQUIRES non-null `farm_key`/`plot_key` on scope rows | USER-scope DTOs cannot map to F03 submissions | RECORDED — USER scope is pre-admission only |
| P2-D-12 | 202/pending async | `G01-REPORTS-EXPORT-V1` allows 202 | No async job backend for reports | DTO has no backend support | PROPOSAL_REQUIRED |

---

## Non-discrepancies confirmed aligned

- P2 error envelope description says "a failure is never encoded as a success" — consistent with
  F02/F03 fail-closed refusal behavior.
- P2 `scope-context.json` description itself states "Scope is a partition and display context; it
  is not a claim of tenant enforcement in the pinned backend" — aligned with
  `services/persistence.py` docstring ("a farm/plot scope is *not* an authentication boundary").
- P2 `G01-MEMBERSHIPS-V1` description says "Membership is a proposed authorization input; the
  pinned backend has no membership enforcement" — aligns with A6-G02-MEMBERSHIP MISSING.

## Decision authority

Every `PROPOSAL_REQUIRED` / `BLOCKED_BY_AUTHORITATIVE_SOURCE` row needs an owner or General
Central decision before any P5 follow-up implements a mapping. P5 CP01 implements none of them.

---

## CP02 update (bounded candidate; no P2 mock contract promoted)

CP02 added a PROPOSED_BOUNDED_CANDIDATE authorization interface (`INTERFACE_REGISTER` IR-06).
It does **not** promote any P2 mock contract to an actual API contract. CP02 reconciles:

- **P2-D-04 (roles)**: CP02 uses a **provisional** A6-aligned vocabulary
  `owner/operator/viewer` (`ROLE_POLICY_CLASSIFICATION =
  PROPOSED_BOUNDED_CANDIDATE_NOT_APPROVED_PRODUCTION_POLICY`). P2 `OWNER/MANAGER/OPERATOR/VIEWER`
  is still not adopted; the discrepancy remains `PROPOSAL_REQUIRED` pending owner policy.
- **P2-D-06 / P2-D-05 (session/user identity)**: CP02 introduces synthetic `user_id` and an
  opaque fixture `auth_session_ref` (`p5-fsess-*`) strictly inside the fixture. It does **not**
  reuse `iot_session` and does not adopt `ses-/usr-/mem-`. P2-D-06 stays recorded (namespaces
  remain separate); P2-D-05 remains MISSING for shared source (A6-G01/G02).
- **P2-D-08 (crop session)**: CP02 adds a synthetic fixture crop-session entity only; shared
  source still has none (A6-G06). Discrepancy remains.
- **P2-D-10 (error envelope)**: CP02 public denial is a **non-disclosing** 3-string view for the
  candidate, not the P2 `error-envelope.json`. Discrepancy remains `PROPOSAL_REQUIRED` for any
  shared API.
- **P2-D-11 (nullable farm_id / USER scope)**: CP02 requires explicit tenant/farm/plot claims on
  every operation; no USER-scope/unscoped fallback. Consistent with F03 requiring resolved scope;
  discrepancy remains for any P2 USER-scope DTO.

No P2 route (`D-G01-*`) is implemented; IR-03 remains draft-only.


---

## CP03 update (bounded candidate; no P2 mock contract promoted)

CP03 adds an isolated storage/migration candidate (`INTERFACE_REGISTER` IR-08,
`p5-cp03-interface/0.1.0`, correction `0.1.1`) over four actual source families. It does **not**
promote or resolve any P2 contract:

- **P2-D-04 (roles)** remains `PROPOSAL_REQUIRED` (owner policy; CP03 does not
  define a role policy).
- **P2-D-05/06 (session/user identity namespaces)** remain recorded: CP03 leaves
  `iot_session`/`iot_credential_ref` (nonsecret refs) and the CP02 synthetic
  fixture namespaces separate; no `ses-/usr-/mem-` adoption.
- **P2-D-08 (crop session)** remains: CP03 preserves the CP02 fixture crop
  session and adds its composite FK on membership; shared source still has none.
- **P2-D-10 (error envelope)** remains `PROPOSAL_REQUIRED`: CP03 typed migration
  errors (`SchemaShapeError`, `IncompatibleSchemaVersion`, `UnknownSchemaError`)
  are internal, not the P2 error envelope.
- **P2-D-11 (nullable farm_id / USER scope)** remains: CP03 migration requires
  explicit resolved scope columns and does not add an unscoped fallback.
- No P2 route (`D-G01-*`) is implemented; IR-03 remains draft-only. CP03 does
  not claim a production DB path or storage-engine change.

---

## CP04 update (bounded candidate; no P2 mock contract promoted)

CP04 adds an isolated backup/restore/history candidate (`INTERFACE_REGISTER`
IR-09, `p5-cp04-interface/0.1.0`, manifest `p5-cp04-backup-manifest/v1`). It
does **not** promote or resolve any P2 contract:

- **P2-D-04 (roles)** remains `PROPOSAL_REQUIRED` (owner policy; CP04 history
  reuses the CP02 candidate roles unchanged).
- **P2-D-05/06 (session/user identity namespaces)** remain recorded: CP04 does
  not adopt `ses-/usr-/mem-`; restored CP02 authority stays
  `PENDING_AUTHORITATIVE_RECONCILIATION` (never silently activated).
- **P2-D-08 (crop session)** remains: CP04 restores/preserves the CP02 fixture
  crop session; it adds no shared crop session.
- **P2-D-10 (error envelope)** remains `PROPOSAL_REQUIRED`: CP04 typed backup /
  restore / activation errors (`BackupSourceError`, `BackupIntegrityError`,
  `BackupManifestError`, `RestoreTargetError`, `RestoreRefusedError`,
  `RestoreInterruptedError`, `AuthorityActivationError`) are internal, not the
  P2 error envelope.
- **P2-D-11 (nullable farm_id / USER scope)** remains: CP04 history/pagination
  stay bound to the resolved scope; no unscoped fallback.
- No P2 route (`D-G01-*`) is implemented; IR-03 remains draft-only. CP04 does
  not claim a production DB path, backup policy or retention/RPO/RTO.
