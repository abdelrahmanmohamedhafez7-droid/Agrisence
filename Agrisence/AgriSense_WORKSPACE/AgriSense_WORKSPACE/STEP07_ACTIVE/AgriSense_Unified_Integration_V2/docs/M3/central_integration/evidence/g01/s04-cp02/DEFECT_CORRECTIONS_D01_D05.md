# S04-CP02 — the five reproduced Central defects, corrected in place

Every one of the five is **accepted as a defect**. None is disputed. Each has a
causal control that fails on the S03 code and passes now, plus a positive
control showing the legitimate path still works.

## D01 — stale actor after session revocation

*Reproduced*: bootstrap, authenticate, resolve an actor, revoke that actor's
session, then `require()` with the cached actor → succeeded.

*Correction*: a `VerifiedActor` is now treated as a snapshot, never as a grant.
`G01Authority._authoritative_actor()` re-derives session validity, account
state and membership from authoritative rows inside every authorization. A
cached actor therefore fails immediately after revocation, membership removal,
account deactivation or a role downgrade.

*Check-to-use race*: `protected_operation()` runs admission and the caller's
mutation in a single `BEGIN IMMEDIATE` transaction, so revocation committed
before admission is seen and revocation after admission is linearized after the
mutation. There is no window between check and use. This is the documented
linearization boundary.

Controls: `test_d01_stale_actor_is_refused_after_session_revocation`,
`test_d01_cached_actor_is_refused_after_membership_revocation`,
`test_d01_account_deactivation_is_observed_by_a_cached_actor`,
`test_d01_role_downgrade_is_observed_by_a_cached_actor`,
`test_d01_protected_operation_linearizes_admission_with_the_mutation`,
`test_d01_revocation_committed_before_admission_is_seen`,
`test_d01_denied_operation_writes_no_mutation`, plus the positive control
`test_api_owner_can_operate_and_viewer_cannot`.

## D02 — fabricated internal actor

*Reproduced*: a `VerifiedActor` naming nonexistent user/session identities with
a claimed global Owner membership authorized successfully.

*Correction*: authorization no longer reads `actor.memberships` at all — it
loads the membership rows for the session's user. A session id that does not
exist is refused (`actor names no authoritative session`), an actor whose
`user_id` disagrees with its session is refused, claimed memberships are
ignored, and a device identity cannot be presented as a human session.

Controls: `test_d02_fabricated_actor_with_nonexistent_session_is_refused`,
`test_d02_actor_claiming_memberships_it_does_not_have_is_refused`,
`test_d02_cross_domain_actor_cannot_borrow_a_device_identity`, plus the earlier
`test_actor_must_be_a_verified_actor_not_a_mapping`.

## D03 — audit log was not actually immutable

*Reproduced*: deleting the last audit row left `verify_audit_chain()` returning
`True`.

*Correction*: three layers.
1. Append-only enforcement at the database boundary: `BEFORE UPDATE`/`DELETE`
   triggers `RAISE(ABORT)` on `g01_audit_log`, and on `g01_audit_seal`.
2. Durable tail conservation: a single-row seal records `entry_count` and the
   head hash; the seal may only advance by exactly one entry and may not be
   deleted or re-inserted.
3. `verify_audit_chain()` verifies the chain **and** that the row count and head
   match the seal, so a truncated tail is detected even when the remaining rows
   still chain internally.

Threat model stated honestly: this resists an unprivileged SQL writer and
detects tail truncation. It does **not** claim resistance to an attacker with
unrestricted filesystem access to the database file, and the evidence says so.

Controls: `test_audit_log_is_append_only_and_hash_chained` (UPDATE, DELETE and
seal deletion each raise `IntegrityError`),
`test_d03_tail_truncation_is_detected`, `test_d03_seal_cannot_shrink_or_be_replaced`.

## D04 — observation identity not bound to the issued token

*Reproduced*: a genuine open's observation was copied with `database_token`
replaced while the original `trace_token` was retained → reconciliation passed.

*Correction*: `TrustAnchor.observation_digests` binds the **complete canonical
identity** — observation id, campaign, operation, outcome, process, producer,
database token, sequence, trace token, parent, role, quality and error kind.
Substituting any material field while keeping the issued token yields
`altered_observation_material`. Membership in a token set is no longer
sufficient.

Controls: `test_d04_altered_observation_material_is_rejected` (9
parametrisations: database, operation, outcome, sequence, role, campaign,
observation id, quality), `test_d04_unmodified_observation_still_passes`.

## D05 — trust anchor seal was not verified

*Reproduced*: a valid anchor copied with `seal="invalid"` reconciled as `ok`.

*Correction*: anchors carry an HMAC-SHA256 seal over their canonical material
and a per-process key; `verify_anchor()` rejects modified seals, self-declared
anchors and tampered digest sets. Expected populations are now sealed by
`ManagedSqliteOpener.declare_expected()` and bound to the issuing opener
instance, so a caller-built population, or one borrowed from another boundary,
is refused (`unauthenticated_expected_population`). Every issued observation
must also be presented, so a smaller re-declared boundary cannot hide one
(`omitted_issued_observation`).

This is standard HMAC over a canonical encoding, not a custom protocol, and it
claims nothing beyond the in-process instrumentation trust model: an attacker
already executing inside this process is out of scope.

Controls: `test_d05_modified_anchor_seal_is_rejected`,
`test_d05_self_declared_anchor_is_rejected`,
`test_d05_tampered_anchor_digest_is_rejected`,
`test_d05_caller_built_population_is_rejected`,
`test_d05_population_from_another_boundary_is_rejected`,
`test_d05_omitted_issued_observation_is_rejected`, plus the positive controls
`test_complete_valid_authoritative_population_passes` and
`test_d05_unmodified_observation_still_passes`.

The seven governing A6 predicates and the authentic negative-control registry
are preserved; the registry remains the only way a mandatory failure can be
classified as expected.

## Additional finite requirements

| id | requirement | disposition |
|---|---|---|
| A | complete connection coverage | **IMPLEMENTED** — `G01Authority._connect()` and `protected_operation()` now open through `ManagedSqliteOpener.managed_connection(...)`, so the authority is not a second connection authority and its actual opens appear in the A6 population. Controls: `test_authority_opens_are_observed_by_the_managed_instrumentation`, `test_authority_opens_reconcile_as_a_governed_population`. The P5 backup/restore primitives still open their own connections from inside the imported, byte-preserved modules; their coverage is recorded as `SOURCE_BACKED_SCOPE` rather than claimed (see CP04). |
| B | disposable allocation provenance | **PARTIAL** — allocation roots are recorded at creation, and adoption verifies non-symlink, real-parent containment, owner uid, private 0700 mode and non-symlinked root. Explicit `allocate_subject_root()` provenance is now required for arbitrary paths. Residual: a caller with import access can still call the adoption helper, so the boundary is in-process trust rather than a capability. |
| C | device authority | **NOT IMPLEMENTED** — the `g01_device_credentials` table exists and is exercised, but it is **not** bound to the accepted F02/F04 device identity, binding and revocation lifecycle. It is therefore not claimed as device authentication, and no alternate device token is exposed as authority. `G01_DEVICE_AUTHORITY_PRESERVED=UNCHANGED_EXISTING_PATHS`. |
| D | storage migration | **PARTIAL** — the G01 schema is additive and versioned (`PRAGMA user_version=4`) with a refuse-to-downgrade guard, and adding it does not touch the existing persistence/F02 schema domains. Independence from those domains is **not** claimed as qualified; no representative nonempty cross-domain migration was executed. Default database creation does not bootstrap a principal: without a configured bootstrap token enrollment stays closed. |
| E | credential/session policy | **REVIEWED, bounded** — scrypt N=2^14, r=8, p=1, 16-byte salt, 32-byte digest, constant work for unknown users, uniform failure message, ≥12-character minimum, opaque URL-safe session tokens stored only as SHA-256 digests, 8-hour expiry, immediate revocation, single-use bootstrap requiring a deployment token. No login rate limiting is implemented and that is stated as an open item rather than implied. |

## Test population after correction

`tests/g01/` → **152 passed, 0 failed, 0 errors, 0 skipped**.
Combined affected regression (7 historical API suites + `tests/g01/`) →
**193 passed, 0 failed, 0 errors, 0 skipped** in both collection orders.
