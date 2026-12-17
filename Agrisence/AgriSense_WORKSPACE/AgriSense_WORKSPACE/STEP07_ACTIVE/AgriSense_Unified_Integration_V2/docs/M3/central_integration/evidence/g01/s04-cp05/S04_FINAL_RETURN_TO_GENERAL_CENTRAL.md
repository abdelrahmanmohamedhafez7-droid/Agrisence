# GC-S04 — final return to General Central

Branch `arena/92fe256e-agrisence`. Non-force publication. No merge, no
deployment, no physical actuation, no authority activation.

| identity | value |
|---|---|
| entry head | `5ebd1aa5785aad12c4b4d2326bd24db89385a04a` |
| entry tree | `ce40d496c1ec3555ccc004f2b7daaf28dfcf068c` |
| tested executable `HEAD` | `bb95a5b92d257c17ddb18110bb230102c6fa1759` |
| tested executable tree | `a4c63f29a7c5444e6030daa640ffb64a264c5525` |
| tested executable parent | `5ebd1aa5785aad12c4b4d2326bd24db89385a04a` |
| final published head | this docs-only commit, fixed by the push readback |
| protected refs | `main` `d80f903e…`, `arena/b7904c38-agrisence` `3649cc69…`, `arena/803721a2-agrisence` `cf6ec596…` — unchanged |

## §6 ledger

| id | actual result |
|---|---|
| `RUNTIME_RECOVERY_ACTUALLY_STARTED` | **TRUE** — one cold target, controller from the immutable P1 checkout |
| `RECOVERY_TARGETS_TOTAL_STARTED` | **1** (authorization not re-issued; no replacement target) |
| `RECOVERY_TARGET_ID` | `/home/user/p1s04-runtime` (broker `/home/user/p1s04-broker`, evidence `/home/user/p1s04-evidence`) |
| `RECOVERY_LAST_COMPLETED_STAGE` | **C04** passed; C05 native build in progress at publication |
| `RECOVERY_QUALIFIED` | **FALSE** — a partial stage stop is not qualification |
| `C13_FINGERPRINT` | not established |
| `C13_EXPORT_VERIFIED` | **FALSE** |
| `A06_EXACT_REBIND` | **NOT APPLIED** (conditional on C13); binding file unmodified |
| `A06_ACTUAL_COLLECTION` | 5 passed / 5 failed / 0 errors / 0 skipped — carried from S03, deliberately not rerun |
| `A06_ACTUAL_RESULT` | **FAIL** (required 10/0/0/0) |
| `D01_STALE_ACTOR_REFUSAL` | **PASS** — authoritative revalidation + `BEGIN IMMEDIATE` admission boundary |
| `D02_FABRICATED_ACTOR_REFUSAL` | **PASS** — no authoritative session ⇒ denied; claimed memberships ignored |
| `D03_AUDIT_IMMUTABILITY` | **PASS** — append-only triggers, seal-bound tail conservation; unrestricted filesystem attacker explicitly out of model |
| `D04_COMPLETE_OBSERVATION_BINDING` | **PASS** — canonical identity digest bound to the issued token (9 substitution controls) |
| `D05_TRUST_ANCHOR_VALIDATION` | **PASS** — HMAC-sealed anchors and populations bound to the issuing boundary |
| `A6_ACTUAL_CONNECTION_COVERAGE` | `PARTIAL` — authority and adapter opens are managed and observed; imported P5 backup/restore opens are source-backed, not claimed |
| `A6_COMPLETE_POPULATION_CONSERVATION` | `IMPLEMENTED_AND_HOST_CONTROLLED` (`omitted_issued_observation`, full-population equality) |
| `A6_NATIVE_QUALIFICATION` | **FALSE** |
| `A6_INT_01` | `IMPLEMENTED_CANDIDATE` / `HOST_TESTED` / `NOT_NATIVE_QUALIFIED` |
| `A5_R1_Q02` | not qualified |
| `G01_ACTUAL_REGISTERED_ROUTES` | **66** |
| `G01_PROTECTED_ROUTE_COVERAGE` | **53 authenticated + 5 device-domain enforced of 66** (8 public by explicit justification) |
| `G01_UNCLASSIFIED_ROUTES` | **0** |
| `G01_UNENFORCED_PROTECTED_ROUTES` | **0** |
| `G01_SESSION_REVOCATION` | **PASS** — refused at the route boundary and inside every authorization |
| `G01_ROLE_MEMBERSHIP_AUTHORITY` | **PASS** — deny-by-default matrix, authoritative membership only |
| `G01_DEVICE_AUTHORITY_PRESERVED` | **TRUE (unchanged)** — device paths not converted; G01 device table **not** bound to F02/F04, so not claimed as device authority |
| `G01_MIGRATION_QUALIFICATION` | `ADDITIVE_VERSIONED_SCHEMA_ONLY` — cross-domain compatibility not qualified |
| `G01_BACKUP_RESTORE_QUALIFICATION` | `P5_PRIMITIVES_CONSERVED` — not re-qualified at C13 |
| `G01_INTEGRATED_QUALIFICATION` | **FALSE** — bounded; resource-scoped data selection and device binding incomplete |
| `R25_G01_DISPOSITION` | G01-scoped items covered by host controls; **not** declared green as a block |
| `R25_G02_RESIDUAL` | remains G02-dependent |
| `OWNER_ARCHITECTURE_DECISION_PRESERVED` | **TRUE** — `GC_OWNER_G01_ARCHITECTURE_APPROVAL_01` untouched |
| `P5_PRIOR_ADOPTION_PRESERVED` | **TRUE** — 83 files byte-identical; no reimport |
| `F05_PRIOR_ACCEPTANCE_PRESERVED` | **TRUE** — ref `cf6ec596…` unchanged |
| `G01_CANDIDATE_READY_FOR_CENTRAL_REVIEW` | **TRUE** |
| `G01_ACCEPTED` | **FALSE_PENDING_CENTRAL_REVIEW** |
| `G01_AUTHORITY_ACTIVATED` | **FALSE** |
| `PHYSICAL_ENABLEMENT` | **FALSE** |
| `GATE_SW_ACCEPTED` / `GATE_FULL_ACCEPTED` | **FALSE** |

## Remaining blockers, stated plainly

1. **C13 not reached.** The cold campaign passed C01–C04 and was executing the
   native build (C05) at publication. No fingerprint exists, nothing is natively
   qualified, and the recovery authorization remains a single started target —
   the same target is resumable.
2. **A06 collection not met** (5/5) and cannot be met before C13.
3. **Resource-scoped data selection** across list/detail/pagination/nested/
   history is not implemented for resource routes.
4. **G01 device authority is not bound** to the accepted F02/F04 lifecycle.
5. `test_api_crop_routing.py` remains uncollectable without the qualified
   dependency set.

## Claims deliberately not made

Native or integrated qualification beyond the stated bounds; A6 closure; A5_R1_Q02;
device authority reuse; cross-domain migration compatibility; resistance to an
unrestricted filesystem attacker on the audit log; login rate limiting; Central
acceptance.
