# GC-S05 — final return to General Central

Branch `arena/92fe256e-agrisence`. Non-force. No merge, no deployment, no
physical actuation, no authority activation.

| identity | value |
|---|---|
| entry head | `443510a49f6996ffac4736808f235fe93ed2ace1` |
| tested executable head | `f90f9e724f4b349b01c7e0f1569aef20264063a9` |
| tested executable tree | `6bd9a061e2f7e2fb25dbc0d8d3e1caed03d7c68c` |
| tested executable parent | `443510a49f6996ffac4736808f235fe93ed2ace1` |
| final published head | this docs-only commit, fixed by the push readback |
| protected refs | `main` `d80f903e…`, `arena/b7904c38-agrisence` `3649cc69…`, `arena/803721a2-agrisence` `cf6ec596…` — unchanged |

## §8 ledger

| id | actual result |
|---|---|
| `RECOVERY_TARGET_SURVIVAL` | **SURVIVED** — original roots and receipts intact |
| `RECOVERY_EXISTING_PROCESS_STATE` | **RUNNING** at entry; not interrupted, no competing controller started |
| `RECOVERY_TARGETS_TOTAL_STARTED` | 1 |
| `RECOVERY_LAST_COMPLETED_STAGE` | **C07** (C01–C07 PASS); **C08 RUNNING** |
| `RECOVERY_QUALIFIED` | **FALSE** |
| `C13_FINGERPRINT` | not established |
| `C13_EXPORT_VERIFIED` | **FALSE** |
| `A06_EXACT_REBIND` | **NOT APPLIED** — conditional on C13; binding file unmodified |
| `A06_ACTUAL_RESULT` | **5 passed / 5 failed / 0 errors / 0 skipped → NOT MET** (not rerun, per directive) |
| `I01_CROSS_DOMAIN_ACTOR_REFUSAL` | **PASS** |
| `I02_FABRICATED_REVOCATION_REFUSAL` | **PASS** — authoritative admission; self-logout preserved |
| `ACTUAL_MUTATION_LINEARIZATION` | **BOUND** — enroll/device/membership/session-revocation admission and effect share one `BEGIN IMMEDIATE` transaction |
| `LOGIN_ABUSE_PROTECTION` | **NOT IMPLEMENTED** — stated as open, not implied |
| `TEST_HARNESS_ISOLATION` | **PASS** — global Owner injection removed; explicit private allocation, real login, per-call binding, 207 passing in both collection orders |
| `G01_ROUTE_CLASSIFICATION` | 66 registered; 8 public / 34 authenticated / 19 permission-enforced / 3 trusted-internal / 2 device; **0 unclassified** |
| `G01_ACTUAL_PERMISSION_ENFORCEMENT` | **PARTIAL** — 19 mutating routes require a matrix permission; the rest require only a verified session |
| `G01_ACTUAL_RESOURCE_SELECTION` | **NOT IMPLEMENTED** — list/detail/pagination/nested/history ownership filtering outstanding |
| `G01_UNENFORCED_PROTECTED_ROUTES` | **0 for authentication/credential boundaries**; resource-level selection incomplete as above |
| `G01_SENSOR_INGEST_AUTHORITY` | **ENFORCED** — trusted internal adapter, middleware, no mutation on refusal |
| `G01_SENSOR_RESET_AUTHORITY` | **ENFORCED** — same boundary |
| `G01_DEVICE_AUTHORITY_BINDING` | **NOT IMPLEMENTED** — G01 device table not bound to F02/F04; not claimed as device authentication |
| `G01_ALTERNATE_DEVICE_AUTHORITY_DISABLED` | **TRUE** — issuer closed by default; no device rows issuable |
| `G01_CROSS_DOMAIN_MIGRATION` | **NOT QUALIFIED** — additive versioned G01 schema only |
| `G01_BACKUP_RESTORE_QUALIFICATION` | **P5 primitives conserved, not re-qualified** at C13 |
| `A6_ACTUAL_CONNECTION_COVERAGE` | `PARTIAL` — authority and adapter managed; imported P5 backup/restore source-backed |
| `A6_NATIVE_QUALIFICATION` | **FALSE** |
| `A6_INT_01` | `IMPLEMENTED_CANDIDATE` / `HOST_TESTED` / `NOT_NATIVE_QUALIFIED`; reconciler not reopened |
| `A5_R1_Q02` | not qualified |
| `R25_G01_DISPOSITION` | G01-scoped host items covered; **not** declared green as a block |
| `R25_G02_RESIDUAL` | G02-dependent items remain open |
| `G01_INTEGRATED_QUALIFICATION` | **FALSE** |
| `G01_CANDIDATE_READY_FOR_CENTRAL_REVIEW` | **TRUE** |
| `G01_ACCEPTED` | **FALSE_PENDING_CENTRAL_REVIEW** |
| `G01_AUTHORITY_ACTIVATED` | **FALSE** |
| `PHYSICAL_ENABLEMENT` | **FALSE** |
| `GATE_SW_ACCEPTED` / `GATE_FULL_ACCEPTED` | **FALSE** |

## Remaining blockers

1. **C08 running, C13 not reached.** No runtime tuple, no fingerprint, nothing
   natively qualified. The single started target remains resumable; no
   replacement target is authorized.
2. **A06 collection not met** and cannot be met before C13.
3. **Resource-level data selection** is not implemented.
4. **G01 device authority is not bound** to the F02/F04 lifecycle; the alternate
   issuer is disabled rather than faked.
5. **Login abuse protection** and **cross-domain migration qualification** are
   outstanding.
6. `tests/test_api_crop_routing.py` remains uncollectable without C08/C09.

## Claims deliberately not made

Native or integrated qualification beyond the stated bounds; A6 closure;
A5_R1_Q02; device identity reuse; cross-domain migration compatibility; login rate
limiting; that classification alone constitutes resource authorization; Central
acceptance.
