# GC-S03 — final return to General Central

Branch `arena/92fe256e-agrisence`. Non-force publication. No merge.
No deployment. No physical actuation. No authority activation.

| identity | value |
|---|---|
| tested executable `HEAD` | `84950021942dd34f721f0f310d2c2f2f15fbcc2d` |
| tested executable tree | `72f2601f260c28bde3302cc10887056110c985e6` |
| tested executable parent | `c57ce7262f33a4e53e948181d9683930f131a2e3` |
| final published head | this docs-only commit — a commit cannot contain its own object id; the value is fixed by the push readback below |
| entry `HEAD` (unchanged expectations) | `c57ce726…` |

## §8 ledger — concrete results

| id | result | evidence |
|---|---|---|
| `OWNER_G01_ARCHITECTURE_APPROVAL_01` | **RECORDED** — D01–D10 direction approved; four-state model in force (`OWNER_DIRECTION_APPROVED` / `DETAILED_CONTRACT_IMPLEMENTED` / `LOCAL_QUALIFICATION_PENDING` / `PRODUCTION_OPERATION_APPROVAL_PENDING`) | `s03-cp01/OWNER_G01_ARCHITECTURE_APPROVAL_01.md` |
| `OWNER_DETAILED_CONTRACT_IMPLEMENTED` | D03, D04, D05, D06, D07, D08, D10 | `services/g01/identity.py`, `services/g01/api_scope.py` |
| `OWNER_LOCAL_QUALIFICATION_PENDING` | D09 RPO/RTO; M5 topology/retention/credential policy | recorded, not claimed |
| `P5_IMPORT` | **CONSERVED_EXISTING_83_FILES** — no reimport, no rebuild, bytes untouched | S02 import map unchanged |
| `P5_CORRECTED_AUDIT` | 288/288, 0 defects (conserved, not re-run as new) | `s02-cp02/P5_CORRECTED_AUDIT.json` |
| `A6_IMPLEMENTATION` | **TARGETED_CORRECTION_IMPLEMENTED** — C01–C06 all accepted as defects and closed with causal controls; 21 S02 identities preserved | `s03-cp01/A6_TARGETED_CORRECTION.md` |
| `A6_MANDATORY_COLLECTION` | **5 passed / 5 failed / 0 errors / 0 skipped** — required 10/0/0/0 **NOT MET** (`paho` absent; native-identity controls unsatisfiable on host) | measured this checkpoint, recorded as nonpass |
| `A6_NATIVE_QUALIFICATION` | **FALSE** | — |
| `A5_R1_Q02` | **NOT QUALIFIED** | — |
| `A6_INT_01` | `OPEN_BLOCKING_APPLICABLE_REUSE`; reconciler R2 `IMPLEMENTED_CANDIDATE` / `HOST_TESTED` | — |
| `P1_ARTIFACT_PREFLIGHT` | **PASS — 29/29**, 0 missing, 0 LFS pointers, 0 byte/sha256 mismatches, worktree materializes 29/29; 94,168,553 bytes | `s03-cp02/C12_ARTIFACT_PREFLIGHT.{md,json}` |
| `S02_LFS_CONCLUSION` | **WITHDRAWN** — it generalized from `climate_model_cucmber_grernhouse/greenhouse_model.joblib`, which is not a member of the accepted 29 | `s03-cp02` |
| `RECOVERY_AUTHORIZATION` | `GC_S02_SINGLE_CONSUMING_RUNTIME_RECOVERY_01` reused; **started 0, remaining 1** | — |
| `RECOVERY_TARGETS_STARTED` | **0 this checkpoint** | see "carried work" |
| `G01_SOURCE_IMPLEMENTED` | **TRUE** | `services/g01/identity.py`, `api_scope.py`, mounted on `api/app.py` |
| `G01_HOST_TESTED` | **TRUE** — 117 passed / 0 failed / 0 errors / 0 skipped, exit 0; 20/20 enforcement probe checks | `s03-cp05/junit-g01-s03.xml`, `s03-cp04/G01_ENFORCEMENT_PROBE.txt` |
| `G01_NATIVE_QUALIFIED` | **FALSE** | — |
| `G01_INTEGRATED_QUALIFIED` | **FALSE** — integration is real but bounded; every unenforced route is enumerated | `s03-cp04` census |
| `G01_AUTHORITY_ACTIVATED` | **FALSE** | — |
| `G01_ACCEPTED` | **FALSE_PENDING_CENTRAL_REVIEW** | — |
| `CATALOG_IMPORTED` | **PASS** | S02, conserved |
| `HARDWARE_SOURCE_PIN_RECONCILIATION` | `PASS_9_OF_9` | conserved |
| `DUAL_FLOAT_PROFILE_EXISTING` | `VERIFIED_BOUNDED_HOST_SCOPE` | conserved |
| `DUAL_FLOAT_ADAPTER_VERIFIED` | **PENDING** — no duplicate paired-float interpreter created; `services/water_source.py` adapter still pending | — |
| `PHYSICAL_ENABLEMENT` | **FALSE** | — |
| `R25_GLOBAL_INVENTORY` | **OPEN** — G02-dependent | — |
| `GATE_SW_ACCEPTED` | **FALSE** | — |
| `GATE_FULL_ACCEPTED` | **FALSE** | — |
| `PUBLICATION_VERIFIED` | non-force push `c57ce726..84950021`, ref read back to the same object; `main` `d80f903e`, `arena/b7904c38-agrisence` `3649cc69`, `arena/803721a2-agrisence` `cf6ec596` **unchanged** | readback transcript |

## Carried work, stated plainly

`CP03` (the single consuming runtime recovery) was **not started**. The directive
requires the corrected implementation and its evidence to be published *before*
long-running recovery work, and it forbids a partial stop being reported as
qualification. The recovery prerequisites are now verified rather than assumed:
all 29 C12 artifacts are ordinary blobs that materialize byte-identically, so
the S02 blocker is gone. The authorization remains unspent (started 0,
remaining 1), and the target command packet needs the staged C01–C13 sequence to
be driven from the immutable detached checkout `f2b79f45…`.

Still open: `CP03` in full (C01–C13, real C13, 10/0/0/0 A06 collection, then
`A6_INT_01` native + `A5_R1_Q02`); full route migration for G01 enforcement;
`B23`, `R25_GLOBAL_INVENTORY`, `R-S01-HW-{POLARITY,ADAPTER,OV3660,WHITE,POWER,
PUMP,SOIL,COUNTS}`, `C4_2_NIGHT_POLICY`, `RT02`, `D38`, `D36`, `B07_R14`,
`OWNER_ACCOUNTING_COST_RESIDUAL`.

## Claims deliberately not made

Native qualification; Central acceptance; authority activation; full app-wide
authorization coverage; production operation; that the S02 LFS reasoning was
defensible; that the A06 collection passed.
