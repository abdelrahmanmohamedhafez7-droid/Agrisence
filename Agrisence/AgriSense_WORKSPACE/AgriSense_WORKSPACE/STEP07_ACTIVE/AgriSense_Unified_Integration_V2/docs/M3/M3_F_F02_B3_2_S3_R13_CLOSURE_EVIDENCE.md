# F02-B3.2 S3-R13 — partial checkpoint; S3 NOT READY

Baseline `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d`; prior tested executable `6a1e5b3fdb5c0609264a7a93e8b8d7ad6c7d01f9`; final tested executable `5f61ee540ed18b8bfb98339664605c313d1c03de`. All are ancestors of the final evidence-only commit on `arena/39adb68d-agrisence`. No waiver, global acceptance, physical action, release, migration, PR, merge or later milestone is claimed. Stop for independent review.

## Explicit status keys and owner decision

* `S3_READINESS=NOT_READY`; `STRICT_COMPLETION=FAIL` (exit 1).
* `R12_OWNER_FLAG_COMPATIBILITY_DECISION=APPROVED_BOUNDED_DEVELOPMENT_CORRECTION`: literal boolean and unrepresentable numeric fail-closed behavior; no unsafe truthy fallback, no release authorization. Prior R11 bounded scope/clock/age decision remains in R12.
* `PUMP_POLICY_INTERNAL_CONTRACT=ESTABLISHED_BOUNDED_PENDING_INDEPENDENT_REVIEW`; `PUMP_POLICY_SEMANTICS=ESTABLISHED_BOUNDED_PENDING_INDEPENDENT_REVIEW`; `BACKEND_VERSIONED_CONFORMANCE=BOUNDED_CANDIDATE_PASS_PENDING_INDEPENDENT_REVIEW`. No complete external release contract or client handoff is claimed.
* `EXTERNAL_CLIENT_INTEROPERABILITY=NOT_TESTED`; `PRODUCTION_RELEASE_READINESS=NOT_READY`; `R13_VERSIONED_CONTRACT_HANDLING=BOUNDED_INTERNAL_FIXTURE_EXTERNAL_HANDOFF_OPEN`.
* `R13_UPSTREAM_FLAGS=BOUNDED_CORRECTED_PENDING_INDEPENDENT_REVIEW`; `RULE4_SIMULATION_SEMANTICS=INCOMPLETE_WITH_REPRODUCTION`; `R13_DERIVED_ROUNDING_ZERO_COMPATIBILITY=OWNER_DECISION_REQUIRED`.
* `WATER_SOURCE_SEMANTICS=ACCEPTED_BOUNDED_BY_REVIEWER`; `IRRIGATION_SEMANTICS=INCOMPLETE`; `GREENHOUSE_REQUEST_SEMANTICS=INCOMPLETE`; `PUMP_CREATE_SEMANTICS=INCOMPLETE`; `PUMP_TRANSITION_SEMANTICS=INCOMPLETE`; `VENTILATION_SEMANTICS=INCOMPLETE`; `VENT_LIFECYCLE_SEMANTICS=INCOMPLETE`.
* `S3_UNMAPPED_SUPPORTED_FAMILIES=UNESTABLISHED`; `S3_AMBIGUOUS_SUPPORTED_MAPPINGS=UNESTABLISHED`; `GLOBAL_CARRIER_AND_INTERSECTION_PROOF=UNESTABLISHED`. These are not zero.

## Contract and callers

`evidence/f02-b3-2-s3-r13/policy-contract.md` separates the bounded internal Python revision, enforcement by existing REST schemas, any genuinely incompatible supported external contract, and external deployment handoff. The executable fixture revision `s3-r13-policy-conformance/1` binds the existing `f02-b3-2-feature-contracts/1` diagnostic schema and unchanged `v1:` resource-key encoding; it is not new wire negotiation or another registry. Actual scope and conflict handling, records, stable errors and write safety are covered by the retained 173 R10, 54 R11, 67 R12 and 25 R13 policy/caller cases (319 focused pass). An affected external supported client contract, if identified, needs reviewed version/adapter handling using existing architecture; an unsafe historical fallback is not allowed. Flutter/Embedded were not tested.

At actual workflow, pump service and HTTP boundaries, 22 baseline failures demonstrated raw flags converted by `bool()` (`flags-reproduction.txt`); invalid flags could reach persistence or simulated advice. `2f434f5` validates before DB access, preserves true/false and documented optional null/omission, rejects 0/1, strings, lists/dicts, Reading and Result, preserves original typed evidence identity/path, and uses existing HTTP insufficient-data or REST 422 envelopes. Validated null mapping, authoritative persisted server state and raw user input are not conflated. Tests include no-access/no-mutation, typed evidence and guard omission mutations: 53 focused, 1148 broader passed. This is not independent whole-workflow or whole-pump proof.

## Simulation and compatibility blocker

`evidence/f02-b3-2-s3-r13/arithmetic-reproduction.txt` captures three failures through the actual simulation function. Finite values could overflow at decimal scaling, and two positive quantities could be rounded down to zero in a nominal recommendation. `5f61ee5` adds a finite-derived-arithmetic guard within approved bounded unrepresentable-numeric development scope; no protected scientific artifacts were edited and no new scientific threshold was set. Its omission mutation reproduces the overflow.

A possible guard for zero-rounded positive outputs passed exploratory tests but was **removed** because it is an additional observable behavioral change, not expressly within the owner's bounded decision. The two reproductions are retained as strict xfails, not passes or waivers. They block consumer closure and require an owner compatibility decision: whether to fail closed when positive values cannot be represented at the current reporting resolution, plus appropriate reviewed versioned-client handling. Independent reviewer must verify any authorized correction. `simulation-disposition.md` distinguishes exploratory candidate-pass logs from committed results and details the remaining coverage. 751 focused passed, 2 xfailed; R13 tests independently cover basic dose/state/limits/time/flow/reading paths, 71 finite static alias languages and mutations, all structured water child paths and six carrier forms for five typed evidence classes at one actual dose path. Retained R5/R8 dynamic profile proofs and R12 valid-network freshness proof are not equivalent to exhaustive actual-entry family/carrier/intersection semantics. Simulation remains provisional, non-actuating and no external data is promoted to trusted physical evidence.

## Individual queue and R01–R08

Direct water remains accepted bounded, not physical commissioning; caller applicability still open. Policy internal contract remains bounded pending independent review, with external version handoff separate. Complete the simulation after owner disposition and independently prove all remaining family behavior, applicable carriers including Result exceptions, all actual paths and static/dynamic intersections, and mutations. Do not infer completion from this partial checkpoint.

Then, in this order, independently establish: irrigation workflow (starting `args[0].dose.dose_ml`, `args[0].require_flow_feedback`, server-owned state/accounting/water/scope); greenhouse request (`readings.water_level`, `config.irrigation.state.last_dose_time`, delegation, all S1/S2 and diagnostic-only roles); pump creation (`irrigation.dose.max_run_s`, policy/identity/water/reservation); pump transition (`evidence.delivered_ml`, event identity/replay/version/scope/flow/accounting); ventilation (`policy.hysteresis_band_c`, weather/climate/forecast/position/Result, dynamic profiles); vent lifecycle (`duration_s`, action-specific initialization/override/confirmation/transition, A/B identity). Each needs individual semantics, applicable carriers, independent mappings/intersections and mutations, with its own verified push. Finally prove both global obligations and rerun strict acceptance. Do not advance these as completed based on representative tests.

R01 **INCOMPLETE** (global path/semantic/intersection evidence); R02 **INCOMPLETE** (simulation); R03 **INCOMPLETE** (workflow/create/transition and policy independent review); R04 **INCOMPLETE** (direct water bounded, caller applicability open); R05 **INCOMPLETE** (vent controller); R06 **INCOMPLETE** (vent lifecycle); R07 **INCOMPLETE** (both global obligations); R08 **IMPLEMENTED_AND_VERIFIED_BOUNDED** (retained synthetic managed counter rollover/two-float and exactly-once trusted-dose journeys, not a physical measurement or operation).

## Exact committed-executable regression

All commands ran against `5f61ee540ed18b8bfb98339664605c313d1c03de` using the existing Python 3.12.12 runtime, Torch-first plugin, CPU/thread limits and a different disposable SQLite DB per process. Exact shell commands, DB paths, outputs, durations and exits are `evidence/f02-b3-2-s3-r13/final-*.txt`; summary below. The following evidence-only commit changes no executable. Full suite has two strict xfails (known unresolved zero-reporting defects), one conditional skip and one existing Starlette/httpx deprecation warning; skip is `tests_disease/test_integration_contracts.py:181`, because Ultralytics is installed and full cucumber model tested separately. Matrix check passes with existing invalid-escape SyntaxWarnings. The strict audit currently pins policy/flags but not the partial simulation xfail suite; 2386 bounded tests pass yet the global obligations remain UNESTABLISHED, so audit exits 1. Do not use its historical R10 policy label as external release acceptance.

```text
WALL_SECONDS=0.170 EXIT=0  (generator)
INDEPENDENT_BOUNDED_TEST_EXIT= 0 STRICT_COMPLETION=FAIL WALL_SECONDS=37.510 EXIT=1  (strict-audit)
267 passed, 2 xfailed, 1 warning in 2.73s WALL_SECONDS=5.842 EXIT=0  (r13)
95 passed, 1 warning in 2.39s WALL_SECONDS=5.922 EXIT=0  (r12)
70 passed, 1 warning in 1.95s WALL_SECONDS=5.308 EXIT=0  (r11)
6463 passed, 1 skipped, 2 xfailed, 1 warning in 163.89s (0:02:43) WALL_SECONDS=168.905 EXIT=0  (full)
393 passed, 1 warning in 4.09s WALL_SECONDS=7.204 EXIT=0  (r10)
63 passed, 1 warning in 1.91s WALL_SECONDS=4.938 EXIT=0  (r9)
497 passed in 26.81s WALL_SECONDS=30.088 EXIT=0  (b31)
239 passed, 1 warning in 12.27s WALL_SECONDS=16.476 EXIT=0  (boundaries)
9 passed, 1 warning in 8.98s WALL_SECONDS=13.343 EXIT=0  (historical-nine)
91 passed, 1 warning in 1.89s WALL_SECONDS=5.601 EXIT=0  (independent)
297 passed, 1 warning in 12.28s WALL_SECONDS=16.794 EXIT=0  (irrigation-vent-regression)
958 passed, 1 warning in 13.58s WALL_SECONDS=17.191 EXIT=0  (r6)
144 passed, 1 warning in 1.06s WALL_SECONDS=4.498 EXIT=0  (r7)
146 passed, 1 warning in 2.11s WALL_SECONDS=5.751 EXIT=0  (r8)
563 passed, 1 warning in 11.96s WALL_SECONDS=15.537 EXIT=0  (s1-focused)
299 passed, 1 warning in 34.41s WALL_SECONDS=38.813 EXIT=0  (s2-focused)
129 passed, 1 warning in 2.00s WALL_SECONDS=5.278 EXIT=0  (s3-focused)
370 passed, 1 warning in 6.19s WALL_SECONDS=9.503 EXIT=0  (s3-r2)
145 passed, 1 warning in 3.13s WALL_SECONDS=6.705 EXIT=0  (s3-r3)
30 passed, 1 warning in 3.06s WALL_SECONDS=6.664 EXIT=0  (s3-r4)
67 passed, 1 warning in 3.25s WALL_SECONDS=6.743 EXIT=0  (s3-r5)
12 passed, 1 warning in 1.11s WALL_SECONDS=4.275 EXIT=0  (trusted-dose)
```

## Integrity and coordination

Preflight and `pip check` pass; freeze SHA `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`. All 26 protected scientific artifacts, six registered component digests, active/rollback selections, registry, downstream Rule2, hardware inventory and V3/V4 checked unchanged (`baseline.txt`, `integrity-after.txt`, `preflight-after.txt`). Original dirty checkout unchanged: HEAD `fb77eb64c9ed0a7b7c25fb7b9a27614098ae57bd`, status `4c16af753b11c316510bbcf387737aa260eabb4b7aed36ab3bb4a51bdfdfdff2`, diff `773cd58332c01f0d1955c5c90375eda24dd2f0f9714cb1c2ef85962e6b7472fd`, untracked contents `13b4cfccaf32f98be15f5accc9ab655737b0bb69a2fa411778de9d80494a6c71` (`original-after.txt`). Clean-host reproducibility remains separate. The 528 historical rows remain; zero generic/missing descriptive family rows do not establish zero missing or ambiguous supported mappings.

Shared-interface handoff: internal policy scope rejects malformed raw values, preserves `v1:` key encoding; workflow passes resolved scope and rejects invalid raw feedback flags; pump create validates feedback before transaction; REST optional feedback null means default false; direct simulation requires literal booleans and valid clocks/ages and rejects unrepresentable arithmetic. Feature matrix/generator and strict manifest reflect bounded flag/policy proofs. No new client negotiation, registry, controller, science pin or hardware authority. No parallel S4 disease, clean-host or Flutter/Embedded workstreams should write shared resolver/matrix/generator without explicit coordination; independent consumers must use reviewed interfaces, not unreviewed parallel commits.
