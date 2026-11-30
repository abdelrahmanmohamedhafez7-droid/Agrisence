# F02-B3.2 S3-R14 — partial checkpoint; S3 NOT READY

Starting local/remote `df4b4fa67e38e6f020122f9227fe47ca242ed403`; previous tested executable `5f61ee540ed18b8bfb98339664605c313d1c03de`; bounded corrections `9cf0170a65ed0437fedeea2fc3e15a5660345ace`; reproduced binary-limit blocker/audit executable `1390a15f65fd1f7a1043e4ecd971e919b23fddcb`. Exact final regression ran on the latter; subsequent evidence-only commit changes no executable. Baseline `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` and both R13 heads are ancestors. No waiver, release, physical actuation, migration, PR, merge, S4 or later work.

## Status keys and decision

* `R13_OWNER_ZERO_REPRESENTATION_DECISION=APPROVED_BOUNDED_FAIL_CLOSED_CORRECTION`: positive dose or runtime that becomes nonpositive under the existing conservative reporting representation must fail closed. No physical resolution or scientific minimum is authorized; do not increase limits, round upward or change output precision.
* `R13_ZERO_REPRESENTATION_XFAILS=RESOLVED_AS_ORDINARY_PASSING_TESTS`: original names, inputs and assertions retained; full R13 selection executed 269 ordinary passes, zero xfails. Original R13 failure evidence and R14 reproduction remain.
* `R14_DOSE_RUNTIME_REPRESENTATION=ZERO_CORRECTED_OTHER_LIMIT_OVERSHOOT_REPRODUCED`: zero representation is fixed; separate existing binary scaling can exceed a daily/cycle limit and requires disposition. Separate conservative dose/runtime outputs may also be mutually inconsistent at nominal rate.
* `R14_DOWNSTREAM_RESERVATION_AUTHORITY=ZERO_CASES_BLOCKED_BUT_BINARY_LIMIT_OVERSHOOT_UNRESOLVED`: actual pump create and HTTP boundaries block the two authorized cases; a different reproduced simulated reservation exceeds a representable existing limit. No physical command or confirmed delivery in either finding.
* `PUMP_POLICY_INTERNAL_CONTRACT=BOUNDED_REVIEWER_ACCEPTED`; `WATER_SOURCE_SEMANTICS=BOUNDED_REVIEWER_ACCEPTED`; `BACKEND_VERSIONED_CONFORMANCE=BOUNDED_REVIEWER_ACCEPTED`; `EXTERNAL_CLIENT_INTEROPERABILITY=NOT_TESTED` (external versioned handoff remains open).
* `RULE4_SIMULATION_SEMANTICS=INCOMPLETE_WITH_REPRODUCED_LIMIT_OVERSHOOT`; `IRRIGATION_SEMANTICS=INCOMPLETE_NOT_YET_INDEPENDENTLY_REVIEWED`.
* `REMAINING_S3_CONSUMERS=IRRIGATION_WORKFLOW,GREENHOUSE_REQUEST,PUMP_CREATION,PUMP_TRANSITION,VENTILATION_CONTROLLER,VENT_LIFECYCLE` in that order, **after** simulation blocker/individual proof; then global carrier equivalence, supported mapping intersections and strict completion.
* `S3_CARRIER_EQUIVALENCE=UNESTABLISHED`; `S3_SUPPORTED_MAPPING_INTERSECTIONS=UNESTABLISHED`; `STRICT_COMPLETION=FAIL`; `S3_READINESS=NOT_READY`.
* `EXPECTED_FAILURES=0` in the exact full regression; this does **not** mean the known overshoot is resolved. Its tests deliberately pass by reproducing the defect, and strict audit has a separate hard unresolved marker.
* `SUPPORTED_RUNTIME=LOCAL_3_12_12_PREFLIGHT_PASS_RECONSTRUCTED_CACHE_ABSENT`; `V3_V4=PRESERVED`; `CORE_COMPONENT_INTEGRITY=PRESERVED`; `OWNER_HARDWARE_INVENTORY=UNCHANGED`; `PARALLEL_COORDINATION_PACKET=PROVIDED`; `PHYSICAL_ACTUATION=NOT_AUTHORIZED`; `MERGE=NOT_AUTHORIZED`.

## Zero representation, causality and downstream authority

The R13 actual-call defects were independently reproduced at baseline with the same node IDs and inputs: a 0.01 mL requested dose produced a zero represented dose, and 1 mL at 1e308 mL/min produced a zero represented runtime. Because the prior cache was absent, the first R14 reproduction used explicitly labeled system Python 3.11 and `--runxfail`; historical R13 supported-runtime failure evidence is unchanged. The reconstructed Python 3.12.12 final run executes both unmarked original nodes as ordinary passes.

The only runtime correction uses `_stop(result, "insufficient_data", ...)` when `safe_amount <= 0 or safe_run_s <= 0`, after unchanged finite checks and conservative floors and before recommendation construction. Both cases retain the provisional approval block, `pump_on=False`, `irrigating_next=False` and no dose/runtime recommendation; no substitute or increase is made. Ordinary positive outputs and the 0.1 representation precision remain unchanged. Causal tests cover each alone and both, exact/below/above representation, regular outputs, daily and cycle remainder, runtime-cap amount, derived overflow, underflow, exhausted budgets, and two real guard-omission mutations. The increment is a formatting representation, not a physical limit or agronomic prescription.

Real `PumpSimulation.create_operation`, workflow HTTP and pump-create HTTP tests each exercise both zero cases against SQLite: no simulated operation, reservation or confirmed-delivery record is created; the workflow returns existing insufficient-data status with no suggested dose and no pump command; pump endpoint uses its existing 422 envelope. A separate same-scope completed/confirmed synthetic delivery fixture verifies pre-existing usage and all DB rows remain unchanged for a blocked create. Legitimate independently necessary lifecycle reconciliation is not prohibited by this claim. Tests prove only these cases, not all pump lifecycle behavior.

## Further reproduced safety blocker — do not infer closure

At 0.8999999999999999 mL (`math.nextafter(0.9, 0.0)`) as requested, cycle and daily limits, binary multiplication by 10 rounds to exactly 9.0 before flooring; the current representation outputs 0.9 mL, above all three input values. Actual pump creation with the same valid limits also records a **0.9 mL software-only reservation above those limits**, although no confirmed delivery or physical actuation occurs. This is an existing constraint violation, not a tolerance-based proof of safety. See `evidence/f02-b3-2-s3-r14/binary-overshoot-disposition.md`, `binary-overshoot-reproduction.txt` and `tests/test_f02_b3_2_s3_r14_rounding_discovery.py`. Their passing tests deliberately demonstrate the defect; they are not approval of it.

Separately, 0.29 mL at 100 mL/min yields independently floored advisory/reservation values 0.2 mL and 0.1 s. At the nominal rate 0.1 s corresponds to about 0.1667 mL, so the pair is not mutually exact. The lifecycle recomputes and stores those values but no delivery is recorded; a client must not interpret them as a physical measurement. Both issues require independent safety/compatibility review and an owner decision on any additional fail-closed or other correction. The bounded zero decision did not authorize a new rounding policy or precision change. The next correction must enforce existing amount/runtime limits at both simulation and lifecycle boundaries without inventing physical resolution or unsafe fallback.

## Simulation proof and carrier correction

R13 actual family, 71 static-alias language, 19 direct root, structured-water child, independent mapping mutation and dynamic-profile tests are retained. R12 valid structured-network freshness causal proof and reviewer-accepted direct-water contract are reused, not reopened. `simulation-broad.txt` passed 858 on supported runtime (before the further overshoot discovery); exact R14/R13 and retained selections are below.

A distinct shared-reference defect was reproduced: a `Result` shared between a non-profile water-source input and a profile source could first be marked visited under the less strict path, suppressing strict profile Result metadata traversal. If moisture is absent, the function exits before delegated water validation and returned that Result, with original typed evidence in its status, as simulation provenance. `shared-reference-reproduction.txt` demonstrates the defect; no physical authority arose. The shared guard now keys Rule4 simulation visitation by object identity **and** profile/non-profile traversal context, preserving cycle handling and leaving other consumers unchanged. Five typed evidence types and six Result metadata fields, original path/identity/no authority, cyclic containers and a real omission mutation are tested. Non-profile Result exceptions remain as accepted: unsupported moisture-source Result is not copied to `data_sources`, and unsupported Result value is blocked rather than numerically extracted.

This is not a claim that all supported scalar/metadata/carrier combinations and static/dynamic intersections are individually established. Completion is blocked by the reproducible over-limit defect, separate rounding-pair interpretation and remaining exhaustive individual semantic/intersection review. No advance into irrigation consumer closure is claimed while simulation is incomplete.

## Strict audit and queue

All previous proof hashes and nodes remain. R14 adds exact manifests for 191 R13 simulation nodes and 70 R14 nodes, including both specifically named original regressions, representation/carrier/downstream/mapping/semantic tests and audit negative tests. Missing tests, failure/error/skip including xfail, missing carrier or semantic nodes, and retained incorrect/competing mapping mutations fail proof collection. A new separate hard unresolved marker `rule4_simulation_binary_rounding_can_exceed_existing_limits` records the actual defect without changing historical obligation tuple semantics. Final strict audit: 2647 bounded tests passed and proof collection passed, but `STRICT_COMPLETION=FAIL`, exit 1; both `independent_all_nine_consumers_bidirectional_semantics_and_carriers` and `independent_all_supported_paths_and_ambiguities` remain unestablished. 528 historical S3 rows retained; supported missing/ambiguous counts remain UNESTABLISHED, not zero. No pass is inferred from generated inventories.

R01 **INCOMPLETE** (global paths and semantics); R02 **INCOMPLETE** (simulation limit overshoot and individual proof); R03 **INCOMPLETE** (workflow/create/transition; bounded policy accepted, external handoff open); R04 **INCOMPLETE** (bounded direct water accepted, caller applicability open); R05 **INCOMPLETE** (ventilation controller); R06 **INCOMPLETE** (vent lifecycle); R07 **INCOMPLETE** (global strict obligations); R08 **IMPLEMENTED_AND_VERIFIED_BOUNDED** (synthetic managed rollover/two-float and exactly-once trusted-dose journeys, not commissioning).

After owner/reviewer disposition and correction of simulation and pump limit overshoot and complete simulation proof, proceed sequentially: irrigation workflow (actual `args[0].dose.dose_ml`, `args[0].require_flow_feedback`, authoritative state/accounting/policy/water/scope); greenhouse (`readings.water_level`, `config.irrigation.state.last_dose_time`, delegation and historical roles); pump create (limits, policy, reservation and carriers); pump transition (delivered evidence, identity/replay/version/accounting); ventilation controller (hysteresis, forecast/climate/position and dynamic profiles); vent lifecycle (duration, method-specific actions, A/B identity and state transitions). Independently establish and push each consumer before global proof and strict acceptance. No representative-only shortcut or later milestone is authorized.

## Final exact-committed regression

Executed on `1390a15f65fd1f7a1043e4ecd971e919b23fddcb`, supported Python 3.12.12, Torch-first plugin, CPU/thread limits and distinct disposable SQLite DB per process. Exact commands, DBs, SHA, timing, warnings, skips and exits are in `evidence/f02-b3-2-s3-r14/final-*.txt`; the following summary includes all requested selections. Full suite has **6535 passed, one conditional skip, zero xfails, one warning**, exit 0; the skip is `tests_disease/test_integration_contracts.py:181` because Ultralytics is installed and the full cucumber model is tested separately. Warning is existing Starlette/httpx deprecation. Generator passes with existing invalid-escape SyntaxWarnings. The earlier `interrupted-*` run and intermediate audit fixture failures are retained, not represented as final evidence. Regression success does not erase the reproduced defect.

```text
WALL_SECONDS=0.198 EXIT=0  (generator)
INDEPENDENT_BOUNDED_TEST_EXIT= 0 STRICT_COMPLETION=FAIL WALL_SECONDS=37.538 EXIT=1  (strict-audit)
70 passed, 1 warning in 1.39s WALL_SECONDS=4.586 EXIT=0  (r14)
269 passed, 1 warning in 2.64s WALL_SECONDS=5.544 EXIT=0  (r13)
95 passed, 1 warning in 2.30s WALL_SECONDS=5.446 EXIT=0  (r12)
70 passed, 1 warning in 1.83s WALL_SECONDS=5.123 EXIT=0  (r11)
393 passed, 1 warning in 4.33s WALL_SECONDS=7.041 EXIT=0  (r10)
63 passed, 1 warning in 1.86s WALL_SECONDS=4.905 EXIT=0  (r9)
146 passed, 1 warning in 2.21s WALL_SECONDS=5.631 EXIT=0  (r8)
144 passed, 1 warning in 1.09s WALL_SECONDS=4.253 EXIT=0  (r7)
958 passed, 1 warning in 13.09s WALL_SECONDS=16.145 EXIT=0  (r6)
67 passed, 1 warning in 3.26s WALL_SECONDS=6.329 EXIT=0  (s3-r5)
30 passed, 1 warning in 2.88s WALL_SECONDS=5.701 EXIT=0  (s3-r4)
145 passed, 1 warning in 2.37s WALL_SECONDS=5.619 EXIT=0  (s3-r3)
370 passed, 1 warning in 5.87s WALL_SECONDS=9.198 EXIT=0  (s3-r2)
91 passed, 1 warning in 2.09s WALL_SECONDS=5.468 EXIT=0  (independent)
129 passed, 1 warning in 2.11s WALL_SECONDS=5.166 EXIT=0  (s3-focused)
297 passed, 1 warning in 13.31s WALL_SECONDS=17.727 EXIT=0  (irrigation-vent-regression)
239 passed, 1 warning in 13.46s WALL_SECONDS=17.944 EXIT=0  (boundaries)
497 passed in 27.24s WALL_SECONDS=30.611 EXIT=0  (b31)
563 passed, 1 warning in 12.43s WALL_SECONDS=15.943 EXIT=0  (s1-focused)
299 passed, 1 warning in 35.15s WALL_SECONDS=39.790 EXIT=0  (s2-focused)
9 passed, 1 warning in 9.68s WALL_SECONDS=14.012 EXIT=0  (historical-nine)
12 passed, 1 warning in 1.01s WALL_SECONDS=4.270 EXIT=0  (trusted-dose)
6535 passed, 1 skipped, 1 warning in 173.86s (0:02:53) WALL_SECONDS=178.976 EXIT=0  (full)
```

## Integrity, baseline and runtime

`baseline.txt` documents exact remote/local baseline and four-forward ancestry, prior isolated checkout/runtime absence, original dirty fingerprints and pre-change protected hashes. Runtime was reconstructed only because the functioning private cache was absent; no working runtime was overwritten. The clean `env -u PYTHONPATH ... --preflight` and `pip check` pass; exact package-freeze SHA `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`; clean-host reproducibility is separate. All 26 protected scientific hashes, six registered digests, active/rollback, registry, downstream Rule2, inventory V2, frozen V3 and V4 match baseline (`integrity-after.txt`). Original dirty HEAD/status/diff/untracked-content fingerprints match before/after (`original-after.txt`); no scientific artifact edits, re-pinning or changes in original dirty checkout.

## Coordination Packet — A1 to A2/A3/A4

Common parallel baseline remains `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d`; A1 alone owns the shared compatibility resolver, S3 matrix/generator/audit and authorized irrigation/vent/API corrections. No other workstream was launched, altered or merged.

* **Affected actual interface:** `services.rule4_simulation.simulation_irrigation_decision` returns existing `Result`/`details`; workflow and pump/API consume that result. Previously zero-represented positive dose/runtime returned `needs_adjustment` / `irrigate_recommended` with zero and `irrigating_next=True`; now `insufficient_data`, no reported dose/runtime, `irrigating_next=False`, `pump_on=False`, same provisional software-only approval. Positive representable in-limit ordinary payloads keep their existing form; unsafe binary overshoot is a known open defect, not a supported guarantee.
* **Shared resolver:** `preprocessing/feature_compatibility.py::guard_consumer_evidence` now treats simulation profile vs non-profile shared objects as different visitation contexts; nested typed evidence in profile Result metadata is rejected with original identity/path. No global carrier acceptance or new registry.
* **Implementation SHA:** `9cf0170a65ed0437fedeea2fc3e15a5660345ace`; strict blocker and known-issue reproduction SHA `1390a15f65fd1f7a1043e4ecd971e919b23fddcb`; final regression exact executable same latter SHA. Evidence-only final head is its descendant.
* **Touched shared executable files:** `services/rule4_simulation.py`, `preprocessing/feature_compatibility.py`, `docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py`; tests and acceptance crosswalk/evidence added. No generated matrix or protected Rule4 file changed in R14. Prior R13 workflow/pump/API feedback validation still applies.
* **External handoff:** this is a behavioral correction for formerly unsafe inputs, not new REST version negotiation; coordinate review of client error/unavailability handling and any genuinely affected supported contract through V4 architecture, never restore unsafe output. Flutter/Embedded are not tested.
* **Required integration gates:** original R13 zero nodes as normal tests, R14 representation/omission/shared-carrier/SQLite/HTTP tests, all retained policy/water and consumer proofs, strict audit with unresolved flags, exact full regression and separate future safe-limit invariant after owner authorization. The two known-issue tests currently passing are reproductions, not integration approval.
* **A2 disease:** consume reviewed shared interface only after coordination; no S4 implementation or merge here. **A3 runtime:** this sandbox restored the historical local runtime only because cache was missing; clean-host reconstruction and independent portability remain A3 obligations. **A4 integration:** do not merge unreviewed parallel work; reconcile the blocked zero/error contract, typed profile traversal and open binary overshoot with external handoff and later review gates.

Stop for independent review; obtain explicit compatibility/safety disposition for the over-limit and inconsistent-pair findings before further behavior changes or individual simulation closure.
