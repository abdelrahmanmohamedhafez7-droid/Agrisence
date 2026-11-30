# F02-B3.2 S3-R16 — numerical authority checkpoint, NOT READY

Starting local/remote HEAD `42f7f36bb37b5a5f7a9f68f0e2ce0f1e580f4831`; previous R15 tested executable `4b018351af0fb73f35a1cac3e5205c7dc0857e69`; R16 tested executable `26de598ddc1777afa47a894812bbcbb699407c1e`. Immutable parallel baseline `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` remains an ancestor. Final evidence-only commit follows this executable.

## Status keys

* `R15_OWNER_CONFIRMATION_AND_POLICY_COMPATIBILITY_DECISION=APPROVED_BOUNDED_SAFETY_SEMANTICS`: no hard-cap widening by flow tolerance, numeric conversion or approximate policy comparison; preserve original evidence/accounting; reject unsafe or unrepresentable values, with existing flow-consistency tolerance retained. This is not production, physical, migration or scientific-policy approval.
* `R16_ROUNDED_HISTORY_REPRODUCTION=ACTUAL_SQLITE_DIRECT_AND_HTTP_REPRODUCED_AT_R15`; `R16_WORKFLOW_ADVISORY_AUTHORITY=CORRECTED_BOUNDED_PENDING_REVIEW`.
* `R16_ORIGINAL_NUMERIC_CONVERSION=CONFIRMATION_INTEGER_ROUND_DOWN_REPRODUCED_AND_CORRECTED_BOUNDED`; `R16_EXACT_ACCOUNTING_EQUIVALENCE=SELECTED_ACTUAL_LIFECYCLE_PROOFS_INCOMPLETE`.
* `R16_ADVISORY_BOUND_INVARIANT=MATHEMATICAL_GUARD_AND_SELECTED_ACTUAL_CALLER_PROOF`; `R16_RESERVATION_BOUND_INVARIANT=MATHEMATICAL_GUARD_AND_R15_INDEPENDENT_MUTATION_PROOF`; `R16_CONFIRMATION_HARD_CAP=BOUNDED_DIRECT_HTTP_AND_OMISSION_PROOFS_PENDING_REVIEW`; `R16_SUPPORTED_NUMERICAL_DOMAIN_PROOF=INCOMPLETE`.
* `R13_R14_R15_NUMERICAL_REGRESSIONS=RETAINED_MANDATORY`; `PUMP_POLICY_INTERNAL_CONTRACT=BOUNDED_REVIEWER_ACCEPTED_BEFORE_R15_R16_NUMERIC_CHANGES`; `WATER_SOURCE_SEMANTICS=BOUNDED_REVIEWER_ACCEPTED`; `EXTERNAL_CLIENT_INTEROPERABILITY=NOT_TESTED`.
* `RULE4_SIMULATION_SEMANTICS=INCOMPLETE`; `IRRIGATION_SEMANTICS=INCOMPLETE`; `REMAINING_S3_CONSUMERS=RULE4_SIMULATION,IRRIGATION_WORKFLOW,GREENHOUSE_REQUEST,PUMP_CREATION,PUMP_TRANSITION,VENTILATION_CONTROLLER,VENT_LIFECYCLE,GLOBAL_CARRIERS,GLOBAL_SUPPORTED_MAPPING_INTERSECTIONS`.
* `S3_CARRIER_EQUIVALENCE=UNESTABLISHED`; `S3_SUPPORTED_MAPPING_INTERSECTIONS=UNESTABLISHED`; `STRICT_COMPLETION=FAIL`; `S3_READINESS=NOT_READY`.
* `S3_R01_TO_R08=R01_INCOMPLETE,R02_INCOMPLETE,R03_INCOMPLETE,R04_INCOMPLETE,R05_INCOMPLETE,R06_INCOMPLETE,R07_INCOMPLETE,R08_IMPLEMENTED_AND_VERIFIED_BOUNDED` (R08 synthetic journeys only).
* `SUPPORTED_RUNTIME=LOCAL_3_12_12_PREFLIGHT_PASS`; `V3_V4=PRESERVED`; `CORE_COMPONENT_INTEGRITY=PRESERVED`; `OWNER_HARDWARE_INVENTORY=UNCHANGED`; `PARALLEL_COORDINATION_PACKET=PROVIDED`; `PHYSICAL_ACTUATION=NOT_AUTHORIZED`; `MERGE=NOT_AUTHORIZED`.

## Actual causal reproductions and corrections

`workflow-repro-at-r15.txt` records actual service-created, acknowledged, started, stopped and confirmed SQLite operations of 148.0 mL and 0.1 mL in the same resource and cycle, with independent fresh moisture/water and valid policy changes. R15 public float accumulation returns 148.1; persisted daily cap 149.0 then leads to 0.9 mL advice in both actual direct workflow and HTTP (`148 + exact_float(0.1) + exact_float(0.9) > 149`). Pump remains off and no lifecycle operation is created by evaluation. The valid 149.1-cap control still advises 0.9. Separate actual active-cycle-budget test establishes the same concern when the persisted cycle budget is 149 while daily policy is 400. The actual R16 omission mutation replaces only the private directed representation with the former rounded float and reproduces the unsafe direct recommendation.

R16 requests the exact existing ledger snapshot, and converts each nonnegative exact usage sum to the smallest binary64 value no smaller than that sum. This conservative representation is **private decision input**, not a measured or delivered quantity and not a change to public accounting display. Unrepresentable results fail closed. The workflow now reads projection, exact usage, active cycle budget and effective policy in one SQLite read transaction; a real competing SQLite writer test verifies snapshot consistency. Create recomputation uses the same private input inside its existing write transaction, and still independently checks final reservation against exact rows. A workflow response is an advisory snapshot, not a reservation or guarantee against future concurrent writes.

`confirmation-integer-repro-at-r15.txt` demonstrates an actual lifecycle with immutable authorized `9007199254740992.0`, submitted Python integer `9007199254740993` and a successfully confirmed lower rounded float. REST transition evidence is `dict[str, Any]` and retains this integer through model validation; direct service also accepts int/float. R16 compares the original supported numeric evidence exactly, faults on exceedance, and refuses to confirm an inexact integer conversion even below the cap. Failed events preserve raw submitted evidence in the existing audit payload and use a conservative representable uncertainty ceiling; successful confirmed delivery is not fabricated. Direct and HTTP tests cover the integer defect, adjacent-float hard-cap fault, replay and audit; direct tests retain exact authorized and lower valid positive controls, wrong scope and a hard-cap omission which actually recreates unsafe confirmation. Existing flow-consistency tolerance is unchanged and cannot bypass immutable authorization. No physical calibration or delivery is asserted.

## Numerical argument and limits of proof

For finite validated `int`/binary64 inputs, `Fraction` gives the exact accepted Python value. With requested dose `Q`, policy daily `D`, cycle budget `C`, exact persisted daily/cycle sums `U,V`, nominal flow `F>0`, max runtime `T`, and private usage ceilings `U' >= U`, `V' >= V`, the successful simulation final guard requires represented dose `A>0`, runtime `R>0`, `A <= min(Q,D-U',C-V')`, `60A <= TF`, `R<=T`, and `RF <= 60 min(Q,D-U',C-V')`. Therefore the same inequalities hold against original `U,V`; intermediate float arithmetic may only produce a rejection, not widen the post-checked bound. The separate create guard compares actual represented reservation to server decision and exact persisted-row totals and cycle budget, and verifies nominal-flow/runtime inequalities. The confirm guard compares raw original evidence against immutable authorized dose and, only after exact representability, against remaining daily/current-cycle exact accounting; runtime and flow-consistency checks remain independent. These are mathematical implications of the implemented guards, not exhaustive enumeration or a complete proof that every relevant source/caller/persistence transition supplies correct original values.

The independent Decimal oracle and actual mutation tests provide representative executable evidence. The persisted-history accounting oracle reads actual operation payloads and events and independently attributes active reservations across midnight, confirmed delivery by confirmation day, failed/cancelled uncertainty by fault day, current versus historical cycle, local timezone interpretation and carried closed-cycle uncertainty. It includes legitimate cycle completion that commits despite create rejection. It does **not** yet establish every valid invalid ledger history, summation order, timezone configuration, reconciliation intersection or original quantity conversion. In particular, complete end-to-end numerical proof remains open rather than inferred from sample counts.

## Individual simulation and next consumers

Existing adequate evidence is retained: R8 dynamic profile grammar; R9 positional alias disposition; R10 profile provenance and bounded direct-water semantics; R11/R12 scope, clock, freshness, numeric and flag validation; R13 dose/state/feedback cases, 19 actual roots and 71 static path languages; R14 zero and path-sensitive shared Result correction; R15 numerical boundaries and independent advisory/reservation omissions. R16 adds causal historical/HTTP evidence but **does not establish complete individual simulation acceptance**. Specific remaining work: (1) complete path-specific typed Reading/Result metadata and diagnostic identity for each applicable dose/state, source and profile family; (2) independently prove actual profile selection against static/dynamic mapping intersections including conflicting keys and selected provenance; (3) cover missing/invalid and conditional state/time/feedback/source/unit interactions through the actual consumer; (4) finish original-input/conversion and historical-accounting invariants across all supported boundaries. The existing crosswalk records what is already adequate and the exact gaps; do not duplicate it with another inventory.

Then complete irrigation workflow contracts (state/policy snapshot, actual dose, scope, water, feedback, opt-in, claims, carriers/intersections); greenhouse request; pump creation; pump transition; ventilation controller; vent lifecycle; global carrier equivalence and supported mapping intersections, in that order. R16's workflow accounting evidence is reuse, not proof of the complete workflow consumer. Strict audit explicitly retains the two global obligations and a distinct R16 end-to-end numerical/accounting unresolved marker; it requires the R16 exact pinned test manifests and actual omission nodes and fails on missing, skipped, xfail, failed or altered collection. R14 bounded binary proof can pass only after mandatory R13–R16 proofs actually execute; it does not clear the R16/global blockers.

## Runtime, integrity and exact regression

Before/after checks use the existing Python 3.12.12 runtime; `env -u PYTHONPATH ... --preflight` and `pip check` pass and freeze SHA remains `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`. All 26 scientific hashes, six registry artifact digests, active/rollback, registry, Rule2, owner inventory, frozen V3 and V4 match. Original dirty workspace remains at `fb77eb64c9ed0a7b7c25fb7b9a27614098ae57bd`, with identical status, binary diff and untracked-content fingerprints. No functioning runtime was rebuilt. Clean-host reproducibility remains A3.

Exact committed executable commands, disposable SQLite path, elapsed time and exits are in `evidence/f02-b3-2-s3-r16/final-*.txt`. The following summary is this R16 executable, not reused R15 results:

```text
WALL_SECONDS=0.158 EXIT=0  (generator)
INDEPENDENT_BOUNDED_TEST_EXIT= 0 STRICT_COMPLETION=FAIL WALL_SECONDS=48.663 EXIT=1  (strict-audit)
20 passed, 1 warning in 1.58s WALL_SECONDS=5.711 EXIT=0  (r16)
62 passed, 1 warning in 1.89s WALL_SECONDS=5.735 EXIT=0  (r15)
70 passed, 1 warning in 1.59s WALL_SECONDS=5.285 EXIT=0  (r14)
269 passed, 1 warning in 3.23s WALL_SECONDS=6.901 EXIT=0  (r13)
95 passed, 1 warning in 2.56s WALL_SECONDS=5.961 EXIT=0  (r12)
70 passed, 1 warning in 2.22s WALL_SECONDS=5.997 EXIT=0  (r11)
393 passed, 1 warning in 5.29s WALL_SECONDS=8.860 EXIT=0  (r10)
63 passed, 1 warning in 1.96s WALL_SECONDS=5.345 EXIT=0  (r9)
146 passed, 1 warning in 1.98s WALL_SECONDS=5.327 EXIT=0  (r8)
144 passed, 1 warning in 1.21s WALL_SECONDS=4.724 EXIT=0  (r7)
958 passed, 1 warning in 14.30s WALL_SECONDS=17.518 EXIT=0  (r6)
67 passed, 1 warning in 3.61s WALL_SECONDS=7.349 EXIT=0  (s3-r5)
30 passed, 1 warning in 3.27s WALL_SECONDS=6.544 EXIT=0  (s3-r4)
145 passed, 1 warning in 3.04s WALL_SECONDS=6.441 EXIT=0  (s3-r3)
370 passed, 1 warning in 6.70s WALL_SECONDS=10.404 EXIT=0  (s3-r2)
91 passed, 1 warning in 2.24s WALL_SECONDS=5.954 EXIT=0  (independent)
129 passed, 1 warning in 2.01s WALL_SECONDS=5.386 EXIT=0  (s3-focused)
297 passed, 1 warning in 13.49s WALL_SECONDS=17.902 EXIT=0  (irrigation-vent-regression)
239 passed, 1 warning in 14.60s WALL_SECONDS=19.110 EXIT=0  (boundaries)
497 passed in 28.64s WALL_SECONDS=32.153 EXIT=0  (b31)
563 passed, 1 warning in 12.52s WALL_SECONDS=15.964 EXIT=0  (s1-focused)
299 passed, 1 warning in 34.81s WALL_SECONDS=39.241 EXIT=0  (s2-focused)
9 passed, 1 warning in 9.06s WALL_SECONDS=13.469 EXIT=0  (historical-nine)
12 passed, 1 warning in 0.92s WALL_SECONDS=4.314 EXIT=0  (trusted-dose)
6617 passed, 1 skipped, 1 warning in 181.35s (0:03:01) WALL_SECONDS=186.033 EXIT=0  (full)
```

`FULL_BACKEND_REGRESSION=6617_PASSED_1_SKIPPED_0_XFAILED_1_WARNING_EXIT_0` (pytest 181.35s; wall 186.033s). The skip is `tests_disease/test_integration_contracts.py:181`: Ultralytics is installed and the full cucumber model is separately exercised. The warning is the existing Starlette/httpx deprecation. Generator succeeds with pre-existing invalid-escape SyntaxWarnings. `EXPECTED_FAILURES=0` and neither zero xfails nor passing reproduction-counts establishes S3 readiness. Strict audit has **2729 passed**, one warning, mandatory proof collection PASS but `STRICT_COMPLETION=FAIL`, exit 1, 48.663s, due to the numerical/accounting and two global markers; no zero unsupported or ambiguous count is claimed. Initial failed candidate test and original R15 reproductions are preserved in evidence and are not final test results.

## Coordination packet — A1 to A2/A3/A4

* **Baseline/SHAs:** common `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d`; R15 evidence `42f7f36bb37b5a5f7a9f68f0e2ce0f1e580f4831`; R16 implementation and exact test executable `26de598ddc1777afa47a894812bbcbb699407c1e`. Final evidence commit is its descendant; its exact SHA is supplied in the handoff. Other workstreams and branches were not changed, launched, reset or merged.
* **Shared paths:** `api/unified_workflow.py::_independent_rule4`; `services/pump_simulation.py::project_simulation_state`, `::_recompute_decision`, `::_validate_confirm_evidence`, and private `::_decision_usage_ceiling`; `docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py`; `tests/test_f02_b3_2_s3_r16_{numerical,audit}.py`; this report, progress, crosswalk and evidence. No registry, generator, protected Rule4 equation or other scientific module was edited. A1 is sole writer for these shared correction and audit surfaces.
* **Affected interfaces:** direct and HTTP `/api/v1/workflow/evaluate` may now return a lower advisory or an existing fail-closed result where rounded history previously authorized too much. Public `simulation_projection` remains its existing float display; it is not the private bound or a measurement. A private exact-row-derived upward decision representation never appears as a public Fraction. SQLite policy, cycle and usage are read from one snapshot. `PumpSimulation.create_operation` recomputation uses the same bound and retains its independent final reservation guard. Direct and HTTP pump transitions may now fail and retain uncertainty for an originally inexact or over-authorized confirmed-delivery integer; raw event evidence remains unchanged. No change to fixed valid envelopes, flow tolerance, measured sensor equation or public precision is intended.
* **Valid controls / integration gates:** valid 149.1-budget workflow advice remains 0.9 mL, 149.0 now advises 0.8 mL in the reproduced history; exact 150 and valid lower 148 simulated confirmations remain accepted. Replay and wrong scope do not change durable state; runtime authorization remains independently enforced by existing lifecycle paths. Re-run exact R16 tests, R15/R14/R13 mandatory nodes, actual advisory/reservation/confirmation omission mutations, policy/water and all R12–R1, boundary/journey, B3.1/S1/S2, historical nine, trusted-dose, generator, strict audit and full backend. External clients and release/version handoff remain untested.
* **A2 disease:** `parallel/s4-disease-compatibility` is the separately approved source and `arena/33eb9825-agrisence` its reported execution branch; A2's own runtime and implementation gates remain separate. Reuse the shared reviewed interfaces; do not duplicate authority correction. **A3:** local preflight is not independent clean-host or release reproducibility. **A4:** reconcile the changed advisory and confirmation failure behavior with actual clients, A2/A3 artifacts and integration gates; do not merge unreviewed parallel work. Neither this packet nor owner numerical approval approves S4/S5/B4, production or physical actuation.

Stop for independent review. Complete the enumerated numerical/simulation obligations before advancing the ordered consumer queue; no global completion is claimed.
