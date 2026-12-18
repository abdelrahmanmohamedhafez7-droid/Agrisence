# GC-S16 ledger — authority correspondence, ordering limits, requirement reconciliation

`EXECUTION_REF=arena/92fe256e-agrisence`; entry `892463466989e271b37bb428116ebbc850567371`,
tree `57d23b03ec1c8df8e0b07a300df9a2327c6261f4` (the S15 commit, unchanged; S15 evidence
untouched).

## 0. Qualification status of this campaign, stated first

| key | value |
| --- | --- |
| `QUALIFIED_RUNTIME` | **ABSENT** — `/home/user/p1s10-{runtime,broker,evidence}` and `agrisense-a3` do not exist; host interpreter 3.11.2 has no `rfc8785`, `paho`, `fastapi` or `pytest` |
| `RUNTIME_RECONSTRUCTION` | NOT PERFORMED (prohibited) |
| `DEPENDENCY_INSTALLATION` | NOT PERFORMED (prohibited) |
| `RUNTIME_FINGERPRINT_BEFORE` / `_AFTER` | **NOT MEASURABLE** — root absent; `RUNTIME_UNMODIFIED=UNVERIFIABLE_ROOT_ABSENT` |
| `QUALIFIED_TEST_COUNTS` | **NONE** — no test was run under the qualified runtime in this campaign |
| `EXECUTED_MEASUREMENT` | one: `../s16-cp01/s16_cp01_probe.json`, 12/12 cases of the production requirement on `/usr/bin/python3` 3.11.2, `qualification=NON_QUALIFIED_INTERPRETER` |
| `CP01_S15_MISMATCH_REPRODUCED_NATIVELY` | **FALSE** (blocked, see `../s16-cp01/README.md` §3); confirmed by source instead |
| `CP02_CORRECTION` | implemented, **not executed** under the qualified runtime |
| `CP03` | this ledger — requirement reconciliation only; no requalification claimed |

The honest return is therefore: CP01 establishes the defect and the concurrency limit and
reproduces the decision logic, CP02 closes the revision/session/credential correspondence and
names two residuals it cannot close with the accepted F02 API, and CP03 does the §5
reconciliation. The qualification half of CP03 is **not done**.

## 1. §5 — reconciling the G01 ledger with the V7 handoff

`V7_HANDOFF_PRESENT_IN_CHECKOUT=FALSE`: the successor handoff is an attachment, recorded by
content digest `31804653…4771602` in `../s01-cp00-entry/ENTRY_RECEIPT.md`. Nothing below is
read out of it.

### 1.1 Three different things are all called "G02"

| label | what it actually is | where it lives | relation to G01 identity |
| --- | --- | --- | --- |
| `A6-G02-MEMBERSHIP` | a **P5 governing-source inventory** requirement id for tenant membership | `docs/M3/parallel/P5-storage-auth/GOVERNING_SOURCE_INVENTORY.md` (was `MISSING; REUSABLE substrate`), carried forward as the A6 family residual `G02-MEMBERSHIP` in the S14/S15 ledgers | **is** the G01 membership requirement |
| `G02-01` … `G02-11` (and `G01-01` … `G01-11`) | **report-local crosswalk labels** for the F02 S3 strict-audit proof groups, introduced by `docs/M3/evidence/f02-b3-2-s3-r25/g01-g02-condition-crosswalk.md`; they map 1:1 onto `G01_PROOF_GROUPS`/`G02_PROOF_GROUPS` keys in the strict-completion audit | `docs/M3/evidence/f02-b3-2-s3-r25/` | **nothing** — these are S3 path/alias/grammar proof groups (pump policy, vent semantics, carrier cross-products, dynamic grammars), not users, roles, memberships or isolation |
| `M3-G02` (scheduler milestone) | an M3 milestone label from the V7 handoff | **not defined anywhere in this checkout** (`grep` over `docs/` for `M3-G0*` → no match) | **nothing** |

`R25_LABEL_CONFLATION=NAMED_AND_REFUSED`: discharging `A6-G02-MEMBERSHIP` or
`A6-G03-ROLES` with R25's `G02-0x`/`G01-0x` results would be exactly the substitution the
directive forbids. They are not used, and no unmet G01 identity/membership/isolation
requirement is moved to G02.

### 1.2 G01 users / roles / memberships — implemented, and where the evidence is

Implementation in this checkout:

| element | where |
| --- | --- |
| user + credential + session rows | `services/g01/identity.py` (`g01_users`, `g01_human_credentials`, scrypt verifier, token never stored) |
| membership rows | `g01_memberships` (`membership_id, user_id, farm, plot, role, granted_at, granted_by`), farm `"*"` = all-farm Owner membership that is still revocable |
| roles | `ROLES = (OWNER, OPERATOR, VIEWER)`, `_RANK`, `VerifiedActor.role_for()` |
| deny-by-default permissions | `PERMISSION_MATRIX` (13 permissions; unlisted ⇒ refused), `membership:manage` OWNER-only |
| membership lifecycle | grant at `enroll_user` (Owner-only `identity:enroll`), `revoke_membership`, `membership_rows`, fresh re-read on every protected operation |
| API | `services/g01/api_scope.py`: `require(permission)`, `/memberships/{id}/revoke`, caller-supplied tenant headers ignored, body-declared farm/plot checked against membership and never trusted |
| storage | **local SQLite, existing authorized policy** — no new engine, no PostgreSQL, no migration; an engine change remains subject to Owner approval |

Accepted evidence (part of the S15-accepted `tests/g01` population; referred to, **not
re-derived here**):

| requirement | precise accepted evidence |
| --- | --- |
| `A6-G01-USERS` | `tests/g01/test_identity_authorization.py`: `test_password_verifier_is_scrypt_and_never_plaintext`, `test_unknown_user_and_wrong_password_are_indistinguishable`, `test_session_token_is_not_stored`, `test_session_expiry_is_enforced`, `test_session_revocation_is_immediate`, `test_forged_session_token_is_refused`, `test_bootstrap_requires_configured_token_and_is_single_use`, `test_weak_password_is_refused`; plus `tests/g01/test_login_and_bootstrap.py` (13 tests) |
| `A6-G02-MEMBERSHIP` | `test_revocation_preserves_history_and_session_alone_confers_nothing`, `test_d01_cached_actor_is_refused_after_membership_revocation`, `test_d02_actor_claiming_memberships_it_does_not_have_is_refused`, `test_api_revoked_session_and_revoked_membership_are_refused`, `test_require_farm_refuses_missing_or_foreign_scope`, `test_resource_level_scope_blocks_another_farm` |
| `A6-G03-ROLES` | `test_every_matrix_permission_is_known_and_role_restricted`, `test_unknown_permission_is_denied_by_default`, `test_viewer_is_read_only`, `test_unknown_role_is_refused`, `test_d01_role_downgrade_is_observed_by_a_cached_actor`, `test_verified_actor_cannot_be_constructed_from_a_caller_role_claim`, `test_api_owner_can_operate_and_viewer_cannot` |
| isolation (`I01`/`I02`) | `test_i01_cross_domain_actor_is_refused`, `test_i01_cross_domain_actor_is_refused_inside_a_protected_operation`, `test_i02_fabricated_actor_cannot_revoke_a_real_session`, `test_i02_stale_actor_cannot_revoke`, `test_i02_session_revocation_is_audited_with_the_authoritative_actor`, `test_d02_cross_domain_actor_cannot_borrow_a_device_identity` |
| `A6-G08-AUTHN-AUTHZ` | same file, plus `tests/g01/test_operational_gateway_g01.py` for the device tier |

### 1.3 The stale row this reconciliation corrects

The S14 and S15 ledgers carry `G02-MEMBERSHIP | tenant membership | G02 residual, still open
— not implemented`. **That sentence is false for this checkout** and is contradicted by
§1.2. The S14/S15 ledgers are historical and are **not edited**; the correction is recorded
here.

`A6_LEDGER_ROW_G02_MEMBERSHIP=STALE_TEXT_CORRECTED_HERE`.
`G02_MEMBERSHIP_IMPLEMENTATION=PRESENT`; `R25_G02_RESIDUAL=OPEN` therefore means *the A6
family residual*, not "membership missing".

Concrete residuals of the membership implementation, named precisely:

| id | residual |
| --- | --- |
| `MEMBERSHIP-R1` | membership is granted only at `enroll_user`; there is **no API endpoint to add a membership to an existing user** (only `/memberships/{id}/revoke` exists) |
| `MEMBERSHIP-R2` | **no API for a role change**; role changes are exercised in tests as direct row updates, so the API surface offers grant-at-enrolment, revoke, and read |
| `MEMBERSHIP-R3` | `membership:manage` is OWNER-only and every membership mutation is audited, but the *self-service* half (a user listing or managing their own memberships) has no endpoint |

These are API-surface gaps of the G01 identity implementation. They stay in G01's own
ledger; they are **not** moved to G02 and **not** discharged by R25.

| key | value |
| --- | --- |
| `R25_G01_DISPOSITION` | unchanged: device binding + connected ingress + operational ingress closed with native causal evidence (S15, Central-accepted) |
| `R25_G02_RESIDUAL` | **OPEN**, and re-scoped: "A6 family residual (`A6-G02-MEMBERSHIP`)"; not an M3-G02 scheduler milestone and not an R25 `G02-0x` group |
| `M3_G02_SCHEDULER_MILESTONE` | `EXTERNAL_TO_THIS_CHECKOUT` — no claim, no mapping invented |
| `STORAGE_DECISION` | local SQLite under the existing authorized policy; engine change subject to Owner approval; no PostgreSQL, no migration |

## 2. §2/§3/§4 status summary

| key | value |
| --- | --- |
| `CORRESPONDENCE_ENFORCED` | node, binding revision, boot, session, credential version — before any protected mutation (`iot/f04_gateway.py` step 2b) |
| `COUNTER_SUBSTITUTION` | none: `authority_revision` (grant) is never compared with `binding_revision` (node binding) or with `credential_version` (credential row) |
| `G01_F02_RESOURCE_SCOPE_CORRESPONDENCE` | **PARTIAL** — unenforceable before mutation with the accepted F02 API; residual + smallest correction recorded in `../s16-cp02/README.md` §4 |
| `G01_F02_SCOPE_RESIDUAL` | **OPEN** (contradictory farm/plot is admitted, effect recorded under F02's scope) |
| `UNTRUSTED_PAYLOAD_LABELS` | never used for scope; the requirement reads the G01 receipt and F02's own resolution only |
| `AUTHORITY_LEASE_REGISTRY` | in-process only (`iot/f04_connected_authority.py:222`); no cross-process claim |
| `NAMED_RESIDUAL_R1` | a G01-only revocation committing between the gate's commit and F02's commit is not observed by F02's own recheck |
| `NAMED_RESIDUAL_R2` | a revocation from another process is observed at the next gate call, not inside the current window |
| `PAUSED_DELIVERY_CONTROL` | **NOT EXECUTED**; no pause seam was added to production code |
| `NO_SLEEP_ONLY_NEGATIVES` | `PARTIAL`, and stated: each absence assertion is paired with an admitted control on the same path |
| `SECOND_AUTHORITY` | NONE — no new transport, registry, lock, table or decision engine |

## 3. Counter and campaign labels

| key | value |
| --- | --- |
| `S15_ACCEPTED_COUNTS` | referenced, **not** re-derived: G01 341, operational 7, D50 5, D52 10, A06 10, B07 17 (unique, S15) |
| `S16_QUALIFIED_RUNS` | **0** |
| `S16_PROBE_CASES` | 12 (non-qualified interpreter; unique label `s16-cp01-probe`) |
| `S16_CONTROLS_WRITTEN` | 15 (12 unit + 3 operational) in `tests/g01/test_authority_correspondence.py`; **0 executed** |
| `S16_S15_CONTROL_MODIFIED` | 1 — `test_a_superseded_binding_revision_refuses_then_recovers_without_a_restart`, subject and assertions preserved, world advanced through the real F02 lifecycle; **not re-run** |
| `HISTORICAL_FAILING_EVIDENCE` | preserved: `../s14-cp02/junit-b07-signature-native.xml`; S15 JUnit files byte-identical |
| `D50_D52_RERUN` | NOT PERFORMED — their consumer path is affected by this change, so they **must** be re-run at the next qualified cycle (see below) |
| `A06_RERUN` | NOT PERFORMED — mandatory before any acceptance |

Required at the next qualified cycle, in this order: `tests/g01` (full), the operational
module, `test_f04_gateway`/`test_f04_connected_authority` (the ingest path changed), D50/D52
(their consumer path changed), and A06 (mandatory).

## 4. Return terms

```
G01_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW
TERM1_ACCEPTED=FALSE
GATE_SW_ACCEPTED=FALSE
GATE_FULL_ACCEPTED=FALSE
PHYSICAL_ENABLEMENT=FALSE
R25_G02_RESIDUAL=OPEN
QUALIFIED_RUNTIME=ABSENT
S16_CP01_REPRODUCED_NATIVELY=FALSE
S16_CP02_EXECUTED=FALSE
S16_CP03_QUALIFICATION=NOT_DONE
G01_F02_SCOPE_RESIDUAL=OPEN
AUTHORITY_LEASE_REGISTRY=IN_PROCESS_ONLY
MERGE=NOT_PERFORMED   FORCE_PUSH=NOT_PERFORMED
DEPLOYMENT=NOT_PERFORMED   PHYSICAL_ACTUATION=NOT_PERFORMED
NEW_PARALLEL_LANES=NONE
```
