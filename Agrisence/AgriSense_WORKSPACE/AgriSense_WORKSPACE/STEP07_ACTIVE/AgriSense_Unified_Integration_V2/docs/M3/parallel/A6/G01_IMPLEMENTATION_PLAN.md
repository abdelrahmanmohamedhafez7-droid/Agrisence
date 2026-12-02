# A6-CP01 — Finite Dependency-Ordered Future G01 Implementation Plan

**PROPOSED.** No task below is authorized for execution by A6-CP01. Entry
requires Central acceptance of this checkpoint, owner decisions D01–D10 as
applicable, and the accepted predecessor gates.

| Order | Task | Depends on | Exact reusable source/test | Exit criterion |
|---|---|---|---|---|
| 1 | Record engine/topology/auth/enrollment/retention/backup decisions | Central/owner D01–D10 | V3/V4 plan rows; A4 WP-06 §7-9 | Signed decision records; no unapproved engine change |
| 2 | Define canonical principal/scope identity contract | D03–D07; F01/F04 contracts; B4/F02-C state contracts | `iot/f02_schema.py` scope keys; `api/unified_workflow.py` scope resolution; A4 WP-01/02/04 | Versioned contract with server-trusted principal and claim separation; no scope-as-auth |
| 3 | Implement additive G01 schema/migration in an isolated candidate | Task 2; F02-C | `services/persistence.py` migration conventions; `iot/f02_database.py` provisioning; `iot/f02_b23_validation.py` atomic boundary; A6 fixture/oracle method | Nonempty migration, rollback, idempotence, future/partial-state rejection; exact historical equality |
| 4 | Implement principal/membership/role/ownership repositories | Tasks 2-3 | `iot/f02_registry.py` transaction/audit patterns; `iot/f02_schema.py` FK/trigger patterns; A6 `authorization/model.py` | Repository tests for positive and all negative classes; tenant-consistent composite node FK; exact resource/grant-purpose checks; full logical-state equality after denied writes |
| 5 | Integrate authentication/session mechanism | D03/D04; F04 principal propagation | Existing trusted-adapter boundary (unchanged); F02 credential/session lifecycle for devices | Authenticated principal context; no client-chosen identity; no secrets in logs/repo |
| 6 | Integrate authorization into protected API/repository paths | Tasks 4-5; F04 | `api/app.py` route inventory; A4 `auth-tenant-limitations.md`; A6 negative controls | Real API IDOR/scope/revocation tests with nonempty protected data in both tenants; protected-write IDOR with complete logical-state equality; adapter endpoints unchanged |
| 7 | Preserve history and implement revocation propagation | Tasks 3-6; F03 | `iot/f02_registry.py` `_invalidate_sessions`; `iot/f02_sessions.py` `revoke_session`; `services/persistence.py` immutable history | Membership/device/role revocation invalidates active sessions/permissions; audit complete |
| 8 | Backup/restore and maintenance acceptance | D08-D10; tasks 3-7 | `iot/f02_database.py` online backup/fingerprints; A6 B5 oracle | Nonempty isolated restore, integrity/FK checks, approved RPO/RTO/rollback policy; complete structural validation before idempotence; every synthetic connection attested |
| 9 | Integrated concurrency/restart acceptance | Tasks 3-8; F03/F05 | `ManagedSimulation` lease; `BEGIN IMMEDIATE` patterns; G02 worker design (A4 WP-07) | Conflicting writers, stale auth, worker restart, no duplicate/invalid state; F05 acceptance |
| 10 | F05 integrated acceptance | Tasks 1-9; F02-C/F03/F04 accepted | A4 WP-05; accepted F01–F04 evidence | Independent reviewer/owner disposition; only then production G01 candidate |
| 11 | Flutter/embedded integration | Task 10; external sources | A4 Flutter package and embedded package; regenerate fixtures from accepted source | Real client login/scope behavior; no mock-as-production claims |
| 12 | G02–G06 consumer enablement | Task 10 | A4 WP-07..WP-11 | Each consumer preserves authorization, history, and one state authority |

## Stop conditions for the future implementation

- Any requirement to rewrite/delete historical records to satisfy a new model.
- Any unapproved engine change or second authoritative store.
- Any client-supplied identifier treated as authority.
- Any unresolved future schema version or partial migration state.
- Any production migration without verified backup/rollback and owner approval.
- Any physical actuation or simulation→physical authority path.
