# GC-S17 closeout — correspondence, concurrency and native qualification

`EXECUTION_REF=arena/92fe256e-agrisense`; entry `a17cab7e` / tree `36b0aa21` (the S16
commit, untouched). S15 and S16 evidence are not modified by this cycle.

## 0. Status, stated first

| key | value |
| --- | --- |
| `QUALIFIED_RUNTIME` | **PRESENT** — `/home/user/p1s17-runtime` + `/home/user/p1s17-broker`, recovered in CP00 from the immutable P1 entry `f2b79f45`, fingerprint `2fcde148…`, 73,340 entries |
| `A06_FINAL_RESULT` | **10/10 PASS**, rebound to this target by measurement (not by editing literals from memory) |
| `G01_FINAL_NATIVE_RESULT` | **369/369 PASS** (`tests/g01`, one interpreter, one campaign) |
| `G01_F02_AUTHORITY_CORRESPONDENCE` | **FULL** — node, principal, credential version, binding revision, boot, session compared inside F02's own transaction |
| `G01_F02_RESOURCE_SCOPE_CORRESPONDENCE` | **FULL** for farm/plot; tenant mapping is F02-owned by documented decision (no second authority) |
| `IN_FLIGHT_G01_REVOCATION` | **REFUSED, NO PROTECTED EFFECT** — a revocation committed while the delivery is paused at the boundary read is observed by that read |
| `CROSS_PROCESS_REVOCATION` | **OBSERVED AT THE NEXT DELIVERY** by a supervised gateway that was never restarted; not claimed as a mid-operation observation |
| `AUTHORITY_READ_FAILURE_FAIL_CLOSED` | **TRUE** |
| `OPERATIONAL_AUTHORIZATION_BYPASS_REFUSED` | **TRUE** — an executor that cannot enforce authorization is refused before any read |
| `G01_MEMBERSHIP_REQUIREMENTS` | **MET** — create/manage/revoke, existing-user assignment, role management, deny-by-default, tenant/resource isolation |
| `G01_REQUIREMENT_RESIDUALS` | **1 justified exclusion** (`MEMBERSHIP-R3`, self-service listing: not required by A6 or P5, Owner keeps the decision) |
| `RUNTIME_UNMODIFIED_DURING_FINAL_CAMPAIGN` | **TRUE** — fingerprint identical before and after |
| `G01_CANDIDATE_READY_FOR_FINAL_CENTRAL_ACCEPTANCE` | **TRUE** |
| `G01_ACCEPTED` | **FALSE_PENDING_CENTRAL_REVIEW** |

Campaign totals: **659 tests, 0 failed, 0 errors, 0 skipped, 0 xfail** across five JUnit
files, all produced in one run of one frozen candidate under the recovered runtime.

## 1. CP00 — the runtime was recovered, not inherited

The S15 target (`/home/user/p1s10-{runtime,broker}`) did not exist in this sandbox and the
host interpreter (3.11.2) has none of the pinned dependencies. CP00 recovered a target
through the official pipeline and nothing else: a separate detached checkout of the
immutable P1 entry, three disjoint private roots (`p1s17-runtime`, `p1s17-broker`,
`p1s17-evidence`), the `--cold` path, hash-pinned inputs, and no install, no repin, no host
substitution, no reuse of a historical fingerprint.

- entry `f2b79f4580686f2c9b71614b335bb06bd35d9e1f`, tree `00fbfa90…`, contract `52ac9491…`
- `C01`–`C13` all `PASS`; final disposition `COLD_RUNTIME_QUALIFIED`, exit `0`
- **C11 failed once and is recorded, not hidden.** Its fixed-window MQTT 5 control saw the
  gateway client report `connected: false` while `d1`/`d2` were healthy, and raised
  `RuntimeError: validated MQTT 5 connections required` at `transport_r1.py:88`. The
  sanctioned response was a same-target `resume` (identical entry, identical roots, no new
  cold run); C11 passed on the resume, and it also passed standalone afterwards. A
  transient connection-state observation, not an environment lacking the prerequisite.
- fingerprint `2fcde1483f6fc16b88b3dbe15521e4188fe1a294ddc4ad84a95ae408d300f860` over
  73,340 entries, recomputed independently by
  `s17-cp04/measure_fingerprint.py` and matching the C13 receipt exactly.
- cold evidence exported to `s17-cp00/p1-runtime-export`: run
  `r7-export-20261218T202442Z-dbc8b4a7`, 866 files, manifest
  `b78d912e…` (299,600 bytes), verification `PASS`, `exact_byte_identity_verified=true`.

`tests/f04_a06_binding.py` was **re-measured** against that export: runtime/broker paths,
manifest digest and size, run id, file count, fingerprint, broker and plugin digests, C09
and C13 receipt digests, target record. No S10 value survives in it. The two earlier
bindings (`c4405921…` S07/p1s04, `53f551c5…` S12/D60-R4A) are recorded as historical and
are **not claimed**.

The module docstring states the reason the fingerprint differs from S15's: the digest covers
absolute paths as well as bytes, so an identical toolchain at a different root necessarily
digests differently. The identity is re-derived from the artifacts at every run.

## 2. CP01 — correspondence at the mutation boundary

S16 checked correspondence at the gate and then a *second* time by a separate read before
submission. Central named two defects: an authority-read failure fell through to an
unconstrained write, and a check that runs before the transaction is a check-to-use window
however carefully it is written. Both are closed by moving the comparison to the operation.

What exists now:

| element | where |
| --- | --- |
| sealed, typed, server-owned authorization | `iot/f02_g01_authorization.py`: `G01DeviceAuthorization` (constructible only through `seal_from_receipt`), `require_correspondence`, `require_durable_g01_agreement`, `AuthorizationRefused` |
| the comparison | `iot/f02_ingest.py` inside `BEGIN IMMEDIATE`, after `_load_authority` and `_channel_scope`/`_heartbeat_scope`, **before** the replay check, the cursor, the gap writer and any persisted effect — and before `_CLOCK()` is consulted |
| the durable re-read | `IngressSession(g01_binding_reader=…)`, injected by the operational executor; there is no caller-visible parameter and no default that silently passes |
| refusal | F02's own `not_authorized`, no attempt row, no receipt, no disclosure; the bounded internal attribution rides on `IngressOutcome.refusal_detail` (in-process only, never sent to a device, outward reason unchanged) |
| gate side | `iot/f04_gateway.py` seals what it authorized instead of re-reading; a gate-authorized delivery handed to an executor that cannot enforce authorization is refused before any read |

Fields compared: node, principal, credential id and version, binding revision, boot,
session, farm, plot, resource kind, and the exact delivered bytes (`frame_sha256`). Not
compared, deliberately: `authority_revision` (grant) is never substituted for
`binding_revision` (node binding) or the G01 row's own revision — no counter substitution.
Scope never comes from payload labels. Required-but-unavailable is a refusal, never a match.

Causally demonstrated, not by timing:

- each refusal is paired with an admission on the same path in the same test
  (`test_a_contradictory_resource_scope_is_refused_before_any_protected_effect` refuses the
  contradictory scope and then admits the corresponding one, on one store, in one test);
- the operational controls run against a real broker, a real supervised gateway and the
  real G01 store, and the S15 mismatched frame is **reproduced natively and refused** by a
  running gateway (`test_the_s15_mismatched_revision_is_refused_by_the_running_gateway`).

`S15_MISMATCH_REPRODUCED_NATIVELY=TRUE` — it was `FALSE` in S16 for want of a runtime.

## 3. CP02 — ordering at the mutation boundary, and cross-process revocation

`AuthorityLeaseRegistry` remains process-local and nothing was added to it. The ordering
boundary is not a new mechanism: it is the existing durable authority read, executed inside
F02's own write transaction. Because the write transaction is opened `BEGIN IMMEDIATE` and
the authoritative G01 row is read there, any G01 mutation that commits before that read is
observed, and any that commits after it is ordered after the delivery's commit. That is an
enforceable ordering boundary, not a check-then-use window.

Evidence, using test-owned barriers (never sleeps, never an "unlikely" timeout):

| control | what it establishes |
| --- | --- |
| `test_a_g01_revocation_committed_while_the_delivery_is_paused_refuses_it` | the delivery is paused **at the boundary read**, the Owner revokes in another thread, the read observes the revocation → refused with 0 observations and 0 attempts. Direction 1. |
| `test_a_revocation_after_an_admitted_delivery_is_ordered_after_it` | the delivery commits first, the revocation then refuses the next one, and the first effect survives. Direction 2. |
| `test_a_superseded_binding_revision_refuses_then_recovers_without_a_restart` | the test process revokes and re-grants while a **supervised gateway child** is alive: stale frame refused, recovery admitted, process never restarted |
| `test_an_authority_read_failure_fails_closed` | a reader that raises yields a refusal, not a pass — the S16 hole, closed |
| `test_a_missing_durable_binding_is_refused`, `test_a_durable_binding_at_another_revision_is_refused` | required-but-unavailable and stale are refusals |
| `test_replay_cannot_produce_a_second_protected_effect` | replays cannot mint a second protected effect (1 observation, 2 attempts) |

Nested or deadlocked waits: none. Each barrier is an `Event` the test owns and every wait is
bounded by an assertion, so a missing release fails loudly instead of hanging.

## 4. CP03 — membership reconciled against the actual requirements

S16 named three API-surface gaps. Two are now implemented in `services/g01/identity.py` and
`services/g01/api_scope.py`:

- `assign_membership(actor, user_id=, farm=, plot=, role=)` — grants a membership to an
  **existing** user; scope comes from `membership:manage` on the granted farm, never from the
  request body; an active duplicate, an unknown user and a deactivated user are refused; a
  soft-revoked row is reactivated.
- `change_membership_role(actor, membership_id, role=)` — changes a role, audits
  `PREV->NEW`, reports `changed=False` on a no-op, and refuses a revoked membership.
- routes `POST /api/v1/g01/memberships` and
  `POST /api/v1/g01/memberships/{membership_id}/role`, classified in
  `services/g01/route_policy.py` so the route census (derived from the executable app)
  accounts for them.

`MEMBERSHIP-R1` (assignment) and `MEMBERSHIP-R2` (role management) are **closed**, with 13
native controls (`tests/g01/test_membership_management.py`). `MEMBERSHIP-R3` (self-service
listing) is **excluded, not unowned**: no A6/P5 requirement asks a user to enumerate or
manage their own memberships, and giving them that surface would widen the authority model
without a requirement. It stays in G01's ledger as a justified exclusion.

`M3-G02` was not started. No unmet G01 requirement was transferred to G02.

## 5. CP04 — freeze, then the campaign

Frozen candidate: `204cf3be` (source). The campaign ran from the tree recorded in
`s17-cp04/run_campaign.sh`, with the exact environment block in that script: recovered
interpreter, recovered broker, `f04_identity_forward.so`, `OPENSSL_CONF`, `PYTHONPATH` for
the broker's Paho, `PYTHONDONTWRITEBYTECODE=1`, `-B -p no:cacheprovider`.

| suite | file | tests | result |
| --- | --- | --- | --- |
| `tests/g01` (full, incl. operational gateway and A6 integration) | `junit-g01-native.xml` | 369 | PASS |
| F02 affected: correspondence + ingress/authority/concurrency/faults/restart/verification/registry/sessions | `junit-f02-native.xml` | 222 | PASS |
| F04: gateway, connected authority, supervised gateway, D50, D52 | `junit-f04-native.xml` | 41 | PASS |
| B07 matrix | `junit-b07-native.xml` | 17 | PASS |
| A06: live identity + 9 negative controls | `junit-a06-native.xml` | 10 | PASS |

Runtime fingerprint before and after: `2fcde148…`, 73,340 entries, **identical**
(`fingerprint-before.json`, `fingerprint-after.json`).

Eight findings came out of *executing* the candidate, all fixed in-cycle and then re-frozen
before the run above. They are listed in §6 because a campaign that only reports passes is
not evidence of anything.

## 6. What executing the candidate actually found

| # | finding | disposition |
| --- | --- | --- |
| 1 | two new G01 routes were unclassified, so the executable route census could not account for them | fixed: both classified in `route_policy.py` |
| 2 | the membership API controls addressed `/api/v1/memberships`; the G01 router is mounted at `/api/v1/g01` | fixed: the tests were wrong, the app was right |
| 3 | the two operational renewal controls advanced F03's binding/authority revisions but not its boot/session, then claimed boot `b2`/session `s2` | the check refused correctly; the test worlds now record the new boot/session in F03. The refusal is preserved as a control |
| 4 | a refusal's attribution was dropped at the ingress boundary (`not_authorized` with no detail) | fixed: bounded in-process `refusal_detail`; outward reason unchanged |
| 5 | `Reader(None)` meant "use the default row", not "no durable binding" | fixed with a sentinel — a real sentinel bug, and it would have made the missing-authority control vacuous |
| 6 | the read-only count helper left a `-shm` sidecar, so the next managed admission refused its own store | fixed: `immutable=1` read |
| 7 | importing `api.app` constructs `GreenhouseStore`, which creates the repository default database — every test that imported the app wrote `data/agrisense_state.sqlite3`, violating the project's stop-and-report invariant | cause fixed at the test boundary (`AGRISENSE_DB_PATH`); the one file created (21 tables, **0 rows**) is preserved byte-for-byte with its digest under `s17-cp04/stray-default-db/` and then removed so the tested tree equals the published tree |
| 8 | the cross-process exclusion control announced `HELD` before writing its readiness file, so the parent raced the child | fixed: readiness file first; 1 failure in 3 runs is now 0 in 8 |

Findings 3, 5, 7 and 8 were latent in earlier cycles' artefacts; none was visible without
executing under a qualified runtime, which is precisely what this cycle existed to obtain.

## 7. Requirement ledger

See `LEDGER.md` in this directory: requirement by requirement, written from the executable
code and the requirement text, with the evidence that discharges each one.

## 8. Terms

```
QUALIFIED_RUNTIME=PRESENT(f2b79f45/p1s17, fingerprint 2fcde148, 73340 entries)
A06_FINAL_RESULT=10/10_PASS
G01_FINAL_NATIVE_RESULT=369/369_PASS
G01_F02_AUTHORITY_CORRESPONDENCE=FULL_IN_TRANSACTION
G01_F02_RESOURCE_SCOPE_CORRESPONDENCE=FULL_FARM_PLOT(TENANT_F02_OWNED_BY_DECISION)
IN_FLIGHT_G01_REVOCATION=REFUSED_NO_PROTECTED_EFFECT
CROSS_PROCESS_REVOCATION=OBSERVED_AT_NEXT_DELIVERY_SUPERVISED_GATEWAY
AUTHORITY_READ_FAILURE_FAIL_CLOSED=TRUE
OPERATIONAL_AUTHORIZATION_BYPASS_REFUSED=TRUE
G01_MEMBERSHIP_REQUIREMENTS=MET
G01_REQUIREMENT_RESIDUALS=MEMBERSHIP-R3_SELF_SERVICE_JUSTIFIED_EXCLUSION
RUNTIME_UNMODIFIED_DURING_FINAL_CAMPAIGN=TRUE
S15_MISMATCH_REPRODUCED_NATIVELY=TRUE
G01_CANDIDATE_READY_FOR_FINAL_CENTRAL_ACCEPTANCE=TRUE
G01_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW
G02_STARTED=FALSE
TERM1_ACCEPTED=FALSE
GATE_SW_ACCEPTED=FALSE
GATE_FULL_ACCEPTED=FALSE
PHYSICAL_ENABLEMENT=FALSE
MERGE=NOT_PERFORMED
FORCE_PUSH=NOT_PERFORMED
PROTECTED_REF_CHANGES=NONE
DEPLOYMENT=NOT_PERFORMED
PHYSICAL_ACTUATION=NOT_PERFORMED
NEW_PARALLEL_LANES=NONE
```
