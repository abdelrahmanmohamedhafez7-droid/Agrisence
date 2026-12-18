# GC-S09 — final return to General Central

Branch `arena/92fe256e-agrisence`. Non-force. No merge, no deployment, no physical
actuation, no authority activation.

| identity | value |
|---|---|
| entry head | `df66402d8540b9c388fa2a5cde03e30eeaddd180` |
| tested executable head | `8b58287ed4cc8bf4897f31beb466bd56d7f8ac0f` |
| tested executable tree | `cfdf563e91af515097f4639b77e6db09082c048c` |
| tested executable parent | `df66402d8540b9c388fa2a5cde03e30eeaddd180` |
| final published head | fixed by the push readback |

## Section 8 ledger

| identifier | actual result |
|---|---|
| `P1_PRIOR_ACCEPTANCE_PRESERVED` | **TRUE** |
| `C13_IDENTITY_PRESERVED` | **TRUE** — 0 files newer than the C13 closeout |
| `A06_PRIOR_ACCEPTANCE_PRESERVED` | **TRUE** — binding untouched, not rerun |
| `DEVICE_AUTHENTICATED_PRINCIPAL_BINDING` | **IMPLEMENTED, UNQUALIFIED** — requires `AuthenticatedPrincipalContext` with `is_network_authenticated()`; no broker-authenticated carrier could be executed here |
| `DEVICE_IDENTIFIER_ONLY_REFUSAL` | **TRUE** — refused on all five device/internal routes, with or without the adapter secret |
| `DEVICE_EXISTING_CREDENTIAL_SESSION_AUTHORITY` | **BOUND** — principal must equal the live authority's device id and the credential recorded on the grant |
| `DEVICE_CAPABILITY_AND_SCOPE_ENFORCEMENT` | **IMPLEMENTED** — declared scope must equal the authoritative binding; capability remains F02-side |
| `DEVICE_BATCH_RESET_BOUNDARY` | **ENFORCED** — batch and reset refuse identifier-only requests (was the S08 gap) |
| `DEVICE_REVOCATION_CONSERVATION` | **PASS** — F03 revocation and supersession both refuse; G01 revocation durable |
| `G01_AUTHORITY_ALLOCATION_GATE` | **IMPLEMENTED** — symlink refused, creation only inside a 0700 allocation, no implicit default database |
| `G01_WAL_SAFE_MIGRATION_SNAPSHOT` | **IMPLEMENTED** — SQLite Online Backup for snapshot and rollback; committed WAL row proven present |
| `G01_ALL_DOMAIN_INVENTORY` | **TRUE** — every `*.sqlite3` in the allocation participates; device domains explicit `UNCHANGED_BY_DESIGN` |
| `G01_LOGICAL_HISTORY_CONSERVATION` | **PASS** — ordered logical digests per database |
| `G01_LATE_FAILURE_ROLLBACK` | **PASS** — failure after the first domain committed restores every domain |
| `G01_INTERRUPTED_MIGRATION_RECOVERY` | **PARTIAL** — journal written before mutation, divergence detectable and cleared; a real recovery re-runs the migration from snapshots |
| `P5_ORIGINAL_SOURCE_PRESERVED` | **TRUE** — no P5 file modified; the adapter is separate |
| `G01_INTEGRATED_BACKUP` | **HOST_TESTED** for the authority domain via the adapter; application domain via the P5 path |
| `G01_VERIFIED_ISOLATED_RESTORE` | **HOST_TESTED** — byte, integrity, FK, schema and logical verification |
| `G01_RESTORED_AUTHORITY_ACTIVATION_REFUSAL` | **TRUE** — unconditional, and asserted without an `or True` |
| `A6_ACTUAL_CONNECTION_COVERAGE` | **UNCHANGED** — reconciler conserved, not extended in this checkpoint |
| `A6_NATIVE_QUALIFICATION` | **FALSE** |
| `A6_INT_01` | `IMPLEMENTED_CANDIDATE` / `HOST_TESTED` / `NOT_NATIVE_QUALIFIED` |
| `A5_R1_Q02` | **not qualified** |
| `AFFECTED_NATIVE_TEST_POPULATION` | 236 G01 tests native; 397 host |
| `AFFECTED_NATIVE_TEST_RESULT` | **236 passed** native; **397 passed** host, both orders |
| `S06_AFFECTED_NONPASS_DISPOSITION` | C, E and F still open; no reclassification without evidence |
| `A6_G01_G17_LEDGER` | unchanged from S08; A06 MET, A6_INT_01 open |
| `R25_G01_DISPOSITION` | device authenticity corrected; storage WAL-safe; backup adapter delivered; A6_INT_01/A5_R1_Q02 open |
| `R25_G02_RESIDUAL` | **OPEN** |
| `G01_INTEGRATED_QUALIFICATION` | **FALSE** |
| `G01_CANDIDATE_READY_FOR_CENTRAL_REVIEW` | **TRUE** |
| `G01_ACCEPTED` | **FALSE_PENDING_CENTRAL_REVIEW** |
| `G01_AUTHORITY_ACTIVATED` | **FALSE** |
| `PHYSICAL_ENABLEMENT` | **FALSE** |
| `GATE_SW_ACCEPTED` / `GATE_FULL_ACCEPTED` | **FALSE** |

## Remaining blockers (precise)

1. **Positive device authentication** requires the broker/TLS carrier; not executed
   here and not faked. Everything reachable is refused.
2. **A6_INT_01 / A5_R1_Q02** — reconciler conserved, integration not extended.
3. **Nonpass classes C (adapter fixture setup), E (missing model artifacts / environment), F (unresolved)** in
   the historical suites.
4. **Coordinated single backup** across application + authority + device domains —
   the adapter covers the authority domain; unifying the artifact set is the next step.
5. **Crop-session nesting** — still no persisted crop-session resource to bind; a
   product decision, not a code gap I should invent.
