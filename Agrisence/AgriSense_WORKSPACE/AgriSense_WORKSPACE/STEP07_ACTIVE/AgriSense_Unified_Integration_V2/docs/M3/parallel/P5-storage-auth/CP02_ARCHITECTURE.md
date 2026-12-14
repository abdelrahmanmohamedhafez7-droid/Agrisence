# CP02 Architecture and Authority Boundary

**Checkpoint:** `P5_CP02_AUTHORIZATION_AND_MEMBERSHIP_CORE`
**Classification:** `PROPOSED_BOUNDED_CANDIDATE` / `NOT_PRODUCTION_AUTHENTICATION` / `NOT_SHARED_API_IMPLEMENTATION`
**Tested executable:** `97954ad38b77f19abf336ec458cab128b3e49405` (tree `04ae72d0dee1ddc5ee4dc98b57995f4e00c83a56`)
**Control baseline:** `authority/P5_CONTROL_BASELINE_V1.json`

## 1. What CP02 is, and is not

CP02 delivers a **bounded, isolated authorization + membership candidate** in the
lane package `scripts/parallel/p5_storage_auth/` (`cp02_*`), exercised only on a
disposable SQLite fixture. It:

- composes the accepted F02/F03 scope grammar (`(mode, environment, tenant,
  farm, plot)`) with an isolated human principal / membership / role candidate;
- is **namespaced** (`c02_*` tables, `cp02_*` modules) and wired to nothing in
  `api/`, `services/` or any shared production path;
- is **not** a competing production auth engine. Production authentication
  strategy is an owner decision (A6-D03/D04, pending).

Explicit non-claims: no password/token/session protocol, no credential lifetime,
no approved production role policy, no G01 integrated acceptance, no Central
approval, no merge.

## 2. Module layout (`scripts/parallel/p5_storage_auth/`)

| Module | Role |
|---|---|
| `cp02_interface.py` | Leaf vocabulary: classification constants, provisional role/action map, denial taxonomy + non-disclosing public denial, `ResolvedPrincipal`, `RequestClaims`, `Decision`, `AuditContext`, `TrustedPrincipalProvider` Protocol, fixture examples. Standard library only. |
| `cp02_fixture_db.py` | Disposable SQLite fixture: synthetic resource graph, users, auth sessions, memberships, device grants, records/history, immutable audit table. `open_connection` (WAL, FK on), digests. |
| `cp02_principal.py` | **Trusted principal resolution seam**. `FixturePrincipalProvider` (fixture-only) + `UnsupportedTrustedProvider` (refuses) + `resolve_principal`. Fills only the missing human-auth seam, non-confusable with real auth. |
| `cp02_authorization.py` | Core: `evaluate_decision`, protected operations (`op_list/detail/nested_lookup/download/export/history/paginate/update/delete`), hierarchy/membership/role/grant resolution, audit append, transaction-owned mutations. |
| `cp02_revocation.py` | Linearization policy + deterministic revocation/concurrency/downgrade controls (barriers + separate connections, no sleep races). |
| `cp02_audit.py` | Audit completeness/immutability + non-disclosure controls. |
| `cp02_cases.py` | 75 named authorization/denial cases grouped by restored control IDs. |
| `cp02_a6_adoption.py` | A6_INT_01 predicate applicability matrix + enforcement controls + reconciliation of actual CP02 case records. |
| `cp02_causal.py` | ≥3 causal authorization mutants on disposable copies of the tested subject (never committed). |
| `run_cp02.py` | CLI runner producing a machine-readable result JSON. |

Tests: `tests/parallel/p5_storage_auth/test_cp02_{authorization,revocation_controls,a6_adoption,causal_mutations}.py`.

## 3. Trusted principal boundary (server-side seam)

Every decision resolves the principal **server-side** through the provider seam
(`TrustedPrincipalProvider.resolve(conn, context_ref, now_tick)`):

- The only implemented provider is `FixturePrincipalProvider`:
  `provider_kind='fixture_only'`, `is_production_authentication=False`. It
  resolves an opaque `auth_session_ref` against stored `c02_auth_session` state
  (human domain only, active status, fixture tick window, active user account).
- A `device_fixture` auth session is **refused** with
  `DENY_PRINCIPAL_DOMAIN_WRONG`, even when its stored `user_id` equals a human
  user id (`p5-dsess-d1` → `carol`).
- `UnsupportedTrustedProvider` (`provider_kind='approved_trusted'`) always
  refuses with `DENY_PRINCIPAL_PROVIDER_UNSUPPORTED`: CP02 cannot silently
  activate production authentication.
- `resolve_principal` refuses a missing provider/unavailable authority
  (`DENY_AUTHORITY_UNAVAILABLE`) and any provider claiming production auth.

**Claims vs evidence.** `user_id`, `tenant_id`, `farm_id`, `plot_id`,
`crop_session_id`, `device_id`, `role`, `permission`, `actor`, `scope` supplied
by a caller are **claims, not evidence**. `RequestClaims` carries `user_id`,
`actor`, `role`, `permission`, `scope`; if any is present the core refuses with
`DENY_REQUEST_AUTHORITY_FIELD`. The `user_id` used for authorization comes from
the stored principal row, never from the request.

**Same-process trust assumptions (documented, not a security boundary).** A
Python dataclass constructor is not a security boundary; a caller inside the
same process can construct any `RequestClaims`/`ResolvedPrincipal`. CP02 relies
on the embedding process supplying a trusted provider; it claims no protection
against malicious same-process code. See `CP02_IMPLEMENTATION_RECORD.md`.

## 4. Resource graph (disposable fixture)

Two tenants with **overlapping local ids** (`f1`, `p1`, `c1`, `d1` exist under
both `p5-ta` and `p5-tb`):

```
p5-ta (tenant, active)
├─ f1 (farm, active)
│  ├─ p1 (plot, active)
│  │  ├─ crop c1 (active), crop c2 (active)
│  │  ├─ device d1 (active), device d2 (active)
│  │  └─ records rec-1..3 (c1), rec-4 (c2), rec-7 (c1, archived)
│  └─ p2 (plot, active)
│     ├─ crop c3 (active)
│     └─ record rec-5
├─ f2 (farm, active) → p3 (plot, active) → crop c4, device d3, record rec-8
├─ f3 (farm, disabled) → p4 (active) → crop c5, device d4         [inactive farm]
└─ f4 (farm, active) → p5 (plot, disabled) → crop c6             [inactive plot]
p5-tb (tenant, active)
└─ f1 (farm, active) → p1 (plot, active) → crop c1, device d1, record rec-6
```

Users (all synthetic): `alice` (owner ta/f1/p1, auth active), `bob` (operator
ta/f1/p1), `carol` (viewer ta/f1/p1), `dave` (owner tb/f1/p1), `erin` (revoked
membership), `frank` (disabled account), `grace` (owner, device grant `d1`
revoked), `heidi` (owner ta/f1/p2), `ivan` (no membership), `judy` (two
overlapping active memberships → ambiguous), `yuki` (inactive membership), `zoe`
(unknown role value), `nina` (owner + active device grant `d1`), `mona` (owner
ta/f2/p3 + device grant `d3`).

Ancestry (tenant→farm→plot→crop/device/record) is resolved from stored
relationships on the current connection; no claim is trusted as a relationship.

## 5. Action → permission map and role policy (provisional)

`ACTION_PERMISSION`: list/detail/nested_lookup/history/paginate/download/export
→ `read`; update → `write`; delete → `admin`. Human principals may not request
device actions (`device_command`, `pump_run`, …) → `DENY_UNSUPPORTED_ACTION`.

Provisional role vocabulary (aligned to the A6 isolated model, **not** an
approved production policy):
`owner {read,write,admin}`, `operator {read,write}`, `viewer {read}`.
`ROLE_POLICY_CLASSIFICATION = PROPOSED_BOUNDED_CANDIDATE_NOT_APPROVED_PRODUCTION_POLICY`.
P2 wire roles (OWNER/MANAGER/OPERATOR/VIEWER) are **not** adopted.

## 6. Boundary with F02/F03 device & command authority

The CP02 candidate governs **human** principals only. It does not modify or
replace F02 device/synthetic authority or F03 caller-authority admission and
command ledger. A human principal cannot acquire device authority by claiming a
`device_id` (device-scoped access additionally requires an active
`c02_device_grant`; a device-domain session is refused as a human principal).
CP02 does not alter the F02 lease epoch or solve F04 ACTIVE recovery.

## 7. Denial taxonomy and non-disclosure

Internal diagnostic reason classes (`DENY_*`, stable strings) map to one of three
**non-disclosing** public errors: `unauthenticated`, `forbidden`,
`invalid_request` (`public_denial`). The public view never contains the internal
reason class or any tenant/resource name; an existing-but-unauthorized object and
a nonexistent object yield byte-identical public views for a non-member
(`cp02_audit.control_non_disclosure`).

## 8. Audit context

Every decision appends exactly one immutable row to `c02_auth_audit`
(update/delete refused by trigger): trusted actor + domain, requested scope,
resolved scope, action, outcome (`allowed`/`denied`), internal reason class,
public reason, authoritative membership state, grant state, auth-session ref,
provenance, fixture clock tick, correlation id. Refused requests do not mutate
protected domain state (verified by before/after domain digest).
