# GC-S17 requirement ledger — written from the executable code

Source of the requirement ids: `docs/M3/parallel/P5-storage-auth/GOVERNING_SOURCE_INVENTORY.md`
(A6 family, `A6-G01` … `A6-G09`). Source of every status below: the code in this checkout
and the campaign in `../s17-cp04/`. Acceptance counts from earlier cycles are **not** used to
close anything; where S15's accepted population is referenced, it is named as accepted
evidence and this cycle's own native run is also named.

Statuses: **MET** (requirement satisfied and exercised natively here), **MET-EXCLUSION**
(satisfied except a named, justified exclusion).

## A6-G01-USERS — users and human authentication

| element | code | evidence |
| --- | --- | --- |
| user rows, human credentials, scrypt verifier (N=2^14, r=8, p=1), token never stored | `services/g01/identity.py` | `tests/g01/test_identity_authorization.py` (47) — plaintext never stored, unknown user and wrong password indistinguishable, session token not stored |
| session issuance, TTL 8 h, immediate revocation, forged token refused | same | same file + `tests/g01/test_login_and_bootstrap.py` (13) |
| bootstrap of the first Owner is single-use and token-gated | same | same |

**MET.**

## A6-G02-MEMBERSHIP — tenant membership (create, manage, revoke, assign, re-grant)

| element | code | evidence |
| --- | --- | --- |
| membership rows `(user_id, farm, plot, role, granted_at, granted_by)`, farm `"*"` = revocable all-farm Owner | `services/g01/identity.py` | `tests/g01/test_identity_authorization.py` |
| grant at enrolment, **assignment to an existing user**, **role change**, revoke | `enroll_user`, `assign_membership`, `change_membership_role`, `revoke_membership`, `membership_rows` | `tests/g01/test_membership_management.py` (13): second membership, conferred plot, active duplicate refused, revoked row re-granted, unknown user refused, unknown role refused, out-of-scope grant refused, role change audited `PREV->NEW`, downgrade effective on the next authorization, revoked row cannot change role, no-op reports `changed=False`, API 200/403/401 |
| API surface `POST /api/v1/g01/memberships`, `POST /api/v1/g01/memberships/{id}/role`, `POST /api/v1/g01/memberships/{id}/revoke` | `services/g01/api_scope.py`, classified in `services/g01/route_policy.py` | `tests/g01/test_route_coverage.py` (15) proves every registered route is classified and the census is derived from the executable app |
| scope from the actor's `membership:manage` grant, never from the request body | `assign_membership`, `change_membership_role` | the out-of-scope grant control; caller-supplied tenant headers are ignored by `require()` |

Residual: **`MEMBERSHIP-R3`** — no *self-service* endpoint for a user to list or manage
their own memberships. **Excluded, justified**: no A6 or P5 requirement asks for it, and
adding it would widen the authority model without a requirement. It remains in G01's ledger;
it is not moved to G02.

**MET-EXCLUSION.**

## A6-G03-ROLES — role and permission semantics

`PERMISSION_MATRIX` holds 13 permissions over `(OWNER, OPERATOR, VIEWER)`; an unlisted
permission is denied by default; `membership:manage`, `identity:enroll`, `device:manage` and
`audit:read` are OWNER-only; an unknown role is refused; a `VerifiedActor` cannot be built
from a caller's role claim. Evidence: `tests/g01/test_identity_authorization.py`
(matrix completeness, unknown permission, viewer read-only, unknown role, downgrade observed
by a cached actor, fabricated actor refused), plus the role-change controls above.

**MET.**

## A6-G04-FARM-OWNERSHIP and A6-G05-PLOT-SCOPE

Ownership is expressed as membership scope, and coverage is directional: a plot grant never
covers a farm-wide request (`services/g01/resource_scope.py:covers`). Evidence:
`tests/g01/test_resource_authorization.py` (23) — plot grant does not cover the farm-wide
scope, explicit farm-wide membership stays legitimate, cross-farm resource access refused;
`tests/g01/test_identity_authorization.py` `test_require_farm_refuses_missing_or_foreign_scope`,
`test_resource_level_scope_blocks_another_farm`.

**MET.**

## A6-G06-CROP-SESSION — crop sessions and historical identity

`tests/g01/test_crop_sessions.py` (9) and `tests/g01/test_historical_representation.py` (6):
persisted crop-session resources bound to their own authoritative `(farm, plot)` scope, and
historical rows that keep the identity they were written with.

**MET.**

## A6-G07-DEVICE-ENROLLMENT — device ownership and enrollment

`tests/g01/test_device_authority.py` (18), `test_device_authority_managed.py` (3),
`test_device_end_to_end.py` (8): binding creation, revocation, re-grant, credential version,
and the end-to-end device path.

**MET.**

## A6-G08-AUTHN-AUTHZ — authentication separated from authorization

Authentication establishes *who*; authorization is a separate, per-operation decision that
re-reads durable state. Human side: `require(permission)` in `services/g01/api_scope.py`.
Device side: F02's `_load_authority`/`_channel_scope` plus, from this cycle, the sealed G01
correspondence compared **inside** F02's write transaction
(`iot/f02_ingest.py::_require_g01_correspondence`). Evidence:
`tests/g01/test_authority_correspondence.py` (15), `tests/test_f02_g01_authorization.py`
(18), `tests/g01/test_operational_gateway_g01.py` (7), `tests/test_f04_gateway.py` (14),
`tests/test_f04_connected_authority.py` (10).

The operational bypass is refused structurally: `SimulationExecutor(require_g01_authorization=True)`
cannot be opened without a reader, and `f04_gateway` refuses to hand a gate-authorized
delivery to an executor that cannot enforce authorization.

**MET.**

## A6-G09-REVOCATION — membership and device revocation, including in flight

| requirement | evidence |
| --- | --- |
| a revoked session/membership is refused at the next operation | `test_d01_cached_actor_is_refused_after_membership_revocation`, `test_session_revocation_is_immediate` |
| revocation preserves history | `test_revocation_preserves_history_and_session_alone_confers_nothing` |
| revocation committed **while a delivery is in flight** | `test_a_g01_revocation_committed_while_the_delivery_is_paused_refuses_it` — paused at the boundary read, revoked from another thread, refused with 0 observations and 0 attempts |
| the reverse ordering | `test_a_revocation_after_an_admitted_delivery_is_ordered_after_it` |
| revocation from another process against a running gateway | `test_a_superseded_binding_revision_refuses_then_recovers_without_a_restart` — a supervised gateway child refuses and then recovers without a restart |
| a revocation cannot be replaced by a counter comparison | the boundary compares `binding_revision` with the G01 binding row's own revision; `authority_revision` is never substituted |

**MET.**

## A6 applicable operation / root / child reconciliation

`tests/g01/test_a6_integration.py` (13) runs the A6 operation/root/child reconciliation
natively in this campaign. **MET.**

## Accepted storage, migration and restore requirements

Not reopened: no defect was demonstrated, and the directive forbids reopening the accepted
storage migration without one. Exercised natively anyway: `test_storage_adoption` (14),
`test_allocation_backup` (13), `test_backup_adapter` (16), `test_cross_domain_migration` (15),
`test_sqlite_open_reconciliation` (65), `test_p5_manifest_audit` (27),
`test_maintenance_exclusion` (22), `test_cross_process_exclusion` (7).

Storage decision unchanged: local SQLite under the existing authorized policy; an engine
change remains subject to Owner approval; no PostgreSQL, no migration.

## Corrections to earlier ledgers (historical text, not edited)

| key | value |
| --- | --- |
| `A6_LEDGER_ROW_G02_MEMBERSHIP` | the S14/S15 text "membership not implemented" was already corrected in `../s16-cp03/LEDGER.md` and is reinforced here: implementation present, and as of this cycle with assignment and role management |
| `S16_G01_F02_RESOURCE_SCOPE_CORRESPONDENCE` | was `PARTIAL`; now **FULL** for farm/plot, with the tenant mapping F02-owned by documented decision |
| `S16_NAMED_RESIDUAL_R1` | **closed** — a G01-only revocation committing before F02's commit is now observed by the read inside that commit |
| `S16_NAMED_RESIDUAL_R2` | **narrowed and stated** — a cross-process revocation is observed at the next delivery, never claimed as a mid-operation observation |
| `S16_D50_D52_RERUN` | **done** — 5 + 10 pass natively in this campaign |
| `S16_A06_RERUN` | **done** — 10/10 against the recovered, re-measured target |
| `S15_MISMATCH_REPRODUCED_NATIVELY` | **TRUE** — reproduced and refused by a running gateway |
| `M3_G02_SCHEDULER_MILESTONE` | external to this checkout; not started, no mapping invented |
| `R25_G02_RESIDUAL` | OPEN and re-scoped as the A6 family residual, unchanged by this cycle |
