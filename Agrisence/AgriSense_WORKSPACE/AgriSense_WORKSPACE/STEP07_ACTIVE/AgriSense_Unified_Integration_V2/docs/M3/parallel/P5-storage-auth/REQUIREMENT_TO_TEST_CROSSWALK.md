> **CP05 R1 update:** CP05 per-T01..T12 actual bounded test mapping and seven separated dimensions are in REQUIREMENT_MATRIX.json/csv; full collected node IDs are in evidence/CP05/01_collection.txt.

# CP02 Requirement-to-Test Crosswalk (restored control baseline)

Maps the restored P5-T01..P5-T12 controls (`authority/P5_CONTROL_BASELINE_V1.json`)
to the CP02 executable controls. A CP02 control is **bounded synthetic evidence
only**; no restored control is marked complete from it.

## Restored control → CP02 status and tests

| Control | Restored exact title | CP01-corrected | CP02 status | CP02 controls (bounded) | CP02 note |
|---|---|---|---|---|---|
| P5-T01 | Authenticated permitted user | MISSING | `BOUNDED_CANDIDATE_PARTIAL` | `test_cp02_authorization.py` t01_* cases (allow + audit); `cp02_principal.FixturePrincipalProvider` | A trusted **fixture** human principal (NOT production auth) reaches protected resources. Production authentication remains unverified. |
| P5-T02 | Unauthenticated and default deny | EXISTING_PARTIAL | `BOUNDED_CANDIDATE_PARTIAL` | t02_* cases (24 denials: missing/unknown/wrong-type/malformed/expired/revoked/inactive context, unknown/unsupported action, authority-field claims, malformed claims, unsupported/no provider, disabled user) | Default deny over the candidate resource surface. |
| P5-T03 | Cross-tenant object and list isolation | EXISTING_PARTIAL | `BOUNDED_CANDIDATE_PARTIAL` | t03_* cases (read/update/delete/download/list/export negatives; overlapping local ids; tenant-b own-scope positive) | Object + list isolation for the candidate; cross-tenant negatives + positive controls. |
| P5-T04 | Nested farm/plot/crop/device mismatch | EXISTING_PARTIAL | `BOUNDED_CANDIDATE_PARTIAL` | t04_* cases (crop/device/record under wrong plot, record under wrong crop, farm/plot mismatch, inactive farm/plot, archived record) | Full ancestry resolved from stored relationships. |
| P5-T05 | Revocation during operation and after restart | EXISTING_PARTIAL | `BOUNDED_CANDIDATE_PARTIAL` | t05_* cases; `test_cp02_revocation_controls.py` (persist across restart, before-linearization deny, in-flight-after-linearization ordering, role downgrade, unrelated tenant unaffected, device-grant revocation) | Deterministic barrier/transaction ordering. Does not alter F02 lease epoch; does not solve F04 ACTIVE recovery. |
| P5-T06 | Role escalation and forged actor refusal | EXISTING_PARTIAL | `BOUNDED_CANDIDATE_PARTIAL` | t06_* cases (viewer/operator over-permission, unknown role, forged actor/role claim, authority-field claim); role downgrade control | Provisional role map, not an approved policy. |
| P5-T07 | Device principal versus human principal confusion | EXISTING_PARTIAL | `BOUNDED_CANDIDATE_PARTIAL` | t07_* cases (device-domain session refused as human; human claiming device requires active grant; missing/revoked grant; viewer+grant stays read-only) | Device session whose stored user_id = human id is refused. |
| P5-T08 | Constraint and transaction rollback | EXISTING_PARTIAL | `PENDING_CP03` (not exercised) | — | Deferred to CP03 (storage and migrations). |
| P5-T09 | Representative nonempty migration | MISSING | `PENDING_CP03` (not exercised) | — | Deferred to CP03. |
| P5-T10 | WAL-consistent backup/restore and corrupt input rejection | EXISTING_PARTIAL | `PENDING_CP03` (not exercised) | — | Deferred to CP03. |
| P5-T11 | Historical audit and pagination scope | EXISTING_PARTIAL | `BOUNDED_CANDIDATE_PARTIAL` (partial) | `cp02_audit.control_audit_completeness_and_immutability`; `op_history`/`op_paginate`; `DENY_PAGINATION_SCOPE` | Immutable authorization audit + scoped pagination history on the candidate. Full T11 (historical audit across the system) still requires scope/pagination acceptance. |
| P5-T12 | Causal authorization and constraint mutations | EXISTING_PARTIAL | `BOUNDED_CANDIDATE_PARTIAL` | `cp02_causal.py` ≥3 authorization mutants; CP01 hardening (`cp01_causal.py`) | Causal **authorization** mutations executed (M1/M2/M3). Causal **constraint** mutations deferred to CP03. |

## Auxiliary CP02 obligations (not substitutes for restored controls)

| Aux ID | Obligation | CP02 controls |
|---|---|---|
| P5-A08 | Non-disclosing denial / public-private separation | `cp02_audit.control_non_disclosure` |
| P5-A09 | Immutable audit context completeness | `cp02_audit.control_audit_completeness_and_immutability` |
| P5-A10 | Refused mutations leave domain state unchanged | every denial case (`domain_unchanged`) + `cp02_audit.control_refused_mutation_leaves_state_and_audit_consistent` |
| P5-A11 | A6_INT_01 applicability + enforcement | `cp02_a6_adoption.py` (7 predicates × 6 CP02 artifact kinds, positive + negative controls) |
| P5-A12 | Ambiguous scope / pagination-scope refusal | `aux_ambiguous_scope`, `aux_pagination_*` cases |

## Causal mutation campaign (T12)

| Mutant | Enforcement removed | Target | Discriminating test |
|---|---|---|---|
| M1_TENANT_BOUNDARY_REMOVED | tenant predicate in membership lookup | `cp02_authorization._resolve_membership` | `test_cross_tenant_scope_is_denied` |
| M2_REVOKED_MEMBERSHIP_ACCEPTED | revoked counts as active | `cp02_authorization._resolve_membership` | `test_revoked_membership_is_denied` |
| M3_DEVICE_DOMAIN_ACCEPTED_AS_HUMAN | principal-domain boundary | `cp02_principal.FixturePrincipalProvider.resolve` | `test_device_domain_cannot_act_as_human` |

Each: pristine pass → single weakening → discriminating test detects (behavioural
failure, not runtime error) → fresh pristine pass + byte-identical rebuild;
mutant never committed.
