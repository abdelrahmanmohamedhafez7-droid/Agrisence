# F02-B3.2 S3-R15 — bounded numerical checkpoint, S3 NOT READY

Starting evidence commit `1a3deba89af0556f330276ec8c0dc5607e21e13d`; tested executable `4b018351af0fb73f35a1cac3e5205c7dc0857e69`. Owner decision `APPROVED_BOUNDED_SAFETY_CORRECTION` permits fail-closed rejection of representations exceeding existing bounds. No new scientific bounds, reporting precision, physical actuation, production, migration, branch/PR or merge are authorized. Historical R14 discovery remains at its original Git commit and in R14 evidence.

## Exact status keys

* `R15_NUMERICAL_CORRECTION=IMPLEMENTED_BOUNDED_PENDING_INDEPENDENT_REVIEW`; `R15_SUPPORTED_FINITE_DOMAIN_PROOF=INCOMPLETE` (deterministic exact-oracle boundaries do not prove every history, magnitude, mapping or lifecycle intersection).
* `R14_DOSE_RUNTIME_REPRESENTATION=BOUNDED_EXACT_LIMIT_CHECKS_PENDING_REVIEW`; `R14_DOWNSTREAM_RESERVATION_AUTHORITY=BOUNDED_INDEPENDENT_CHECKS_PENDING_REVIEW`; `R13_ZERO_REPRESENTATION_XFAILS=RESOLVED_AS_ORDINARY_PASSING_TESTS`.
* `R15_CONFIRMATION_HARD_CAP=REPRODUCED_AND_BOUNDED_CORRECTION_PENDING_REVIEW`; `R15_POLICY_NUMERIC_CONVERSION=REPRODUCED_AND_BOUNDED_CORRECTION_PENDING_REVIEW`.
* `RULE4_SIMULATION_SEMANTICS=INCOMPLETE`; `IRRIGATION_SEMANTICS=INCOMPLETE`; `S3_CARRIER_EQUIVALENCE=UNESTABLISHED`; `S3_SUPPORTED_MAPPING_INTERSECTIONS=UNESTABLISHED`; `STRICT_COMPLETION=FAIL`; `S3_READINESS=NOT_READY`.
* `PUMP_POLICY_INTERNAL_CONTRACT=BOUNDED_REVIEWER_ACCEPTED_BEFORE_R15_NUMERIC_CORRECTIONS`; `WATER_SOURCE_SEMANTICS=BOUNDED_REVIEWER_ACCEPTED`; `BACKEND_VERSIONED_CONFORMANCE=BOUNDED_REVIEWER_ACCEPTED`; `EXTERNAL_CLIENT_INTEROPERABILITY=NOT_TESTED`. The accepted policy label is not independent approval of R15's newly reproduced numeric cases.
* `SUPPORTED_RUNTIME=LOCAL_3_12_12_PREFLIGHT_PASS`; `V3_V4=PRESERVED`; `CORE_COMPONENT_INTEGRITY=PRESERVED`; `OWNER_HARDWARE_INVENTORY=UNCHANGED`; `PARALLEL_COORDINATION_PACKET=PROVIDED`; `PHYSICAL_ACTUATION=NOT_AUTHORIZED`; `MERGE=NOT_AUTHORIZED`.

## Changes and causal evidence

`services/rule4_simulation.py` compares the exact rational meaning of each represented float against original accepted dose and daily/cycle remainder, against runtime/nominal-flow volume and runtime bounds; existing fail-closed result is used if any inequality fails. The 0.1 reporting formula and original scientific equations stay intact. Neither actual measurement nor dose-to-runtime equality is invented: separately truncated values are independently bounded, not asserted physically equivalent.

`services/pump_simulation.py` independently compares represented reservation/runtime to the server decision, current policy, exact sums of persisted rows, current persisted cycle budget and nominal-flow/runtime bounds, inside the existing transaction. The private exact snapshot uses the same status/day/cycle attribution as the public accounting projection; it does not change its displayed values. Failures roll back. The actual guard-omission mutation uses a bypassed advisory so the downstream correction is not masked by the upstream guard. Tests use Python Decimal with ample precision as a separate oracle from production Fraction, plus adjacent floats and ordinary controls.

R15 inspection reproduced additional *actual*, synthetic-only defects, with logs in `evidence/f02-b3-2-s3-r15/`: delivered `150.00000000000003` was accepted against immutable authorization `150.0` due to existing `+1e-9`; first-policy integer `9007199254740995` was converted upward and reserved as `9007199254740996.0`; a mixed policy update silently ignored an adjacent narrower daily bound. R15 rejects unsafe hard-bound widening at conversion, rejects inexact rate conversion, detects an actual one-float policy change, and removes epsilon from confirmation authorization and remaining daily/cycle hard-cap decisions using exact row sums. Flow-tolerance comparisons remain as before; a fault preserves raw evidence through existing lifecycle behavior, not a fabricated measurement. These corrections are bounded and need independent review, not blanket policy or lifecycle closure.

The R14 two historical reproduction node names and inputs now assert safe failure; their prior unsafe source/assertions are recoverable at `1a3deba`. The old R14 runtime-exact control is now blocked: the float `0.1` is strictly above the exact nominal 0.1-second bound. Its zero-guard omission fixture uses flow 1 to prevent the new independent guard masking the original omission. All pinned historical collection identities/hashes remain; R15 new manifests include mandatory safety and audit tests. Historical R13 zero inputs/assertions/node IDs were not changed.

## Scope limitations and remaining queue

The tests establish selected concrete boundary cases, not a universal supported finite-domain or all-lifecycle proof. In particular, public `project_simulation_state` still returns rounded aggregate usage and workflow advisory uses that projection; the independent reservation guard uses exact row sums, but the effect of rounded historical aggregates on successful *workflow recommendations* requires independent reproduction/analysis. No claim is made that every authoritative recommendation or confirmation intersection is proven. Further tests should isolate each dose, daily, cycle, nominal-flow and runtime constraint independently and combined across persisted cycles, statuses, day changes, extremes, and confirmation flow tolerance; cover actual workflow/REST journeys, failures and mutation detection. Review transaction behavior and possible underflow/overflow failure envelopes. Consider exact sum versus outward-rounded advisory state only with maintained accounting authority, not a redesign.

Sequence remains: complete individual Rule4 simulation semantics, supported carriers, provenance and mapping/intersection proofs; then irrigation workflow, greenhouse request, pump creation, pump transition, ventilation controller, vent lifecycle. Finally prove global all-nine semantics/carriers and supported-path ambiguity/intersections. `R01=INCOMPLETE`, `R02=INCOMPLETE`, `R03=INCOMPLETE`, `R04=INCOMPLETE`, `R05=INCOMPLETE`, `R06=INCOMPLETE`, `R07=INCOMPLETE`, `R08=IMPLEMENTED_AND_VERIFIED_BOUNDED` (synthetic journeys only). No consumer or global acceptance is inferred from test counts.

Strict audit retains all historical pinned manifests and both global unestablished obligations. Its R14 binary-boundary marker is only removed for the bounded execution when all mandatory historical and R15 groups actually run and pass, including both genuine omission mutations and no failures/skips/xfails. This is **not** universal numerical proof or global acceptance. Missing groups, collected nodes, failure, skip or xfail fail proof checks; global semantics and mappings remain explicit blockers.

## Exact executable verification

Every `final-*.txt` in `evidence/f02-b3-2-s3-r15/` records exact HEAD, command, disposable SQLite path, elapsed time and exit; `regression-summary.txt` records the requested selections. Generator `--check` passes; strict audit returns exit 1 deliberately. Supported Python 3.12.12, CPU/thread-limited Torch-first environment is the existing functioning runtime. One conditional full-suite skip is `tests_disease/test_integration_contracts.py:181` (Ultralytics installed; full cucumber model exercised separately); zero xfails and one existing Starlette/httpx deprecation warning. Generator may emit existing invalid-escape SyntaxWarnings. Candidate/intentional baseline/failing explorations are labeled separately and are not final evidence.

6597 passed, 1 skipped, 1 warning in 179.44s (0:02:59) WALL_SECONDS=184.987 EXIT=0  (full-first)
WALL_SECONDS=0.168 EXIT=0  (generator)
INDEPENDENT_BOUNDED_TEST_EXIT= 0 STRICT_COMPLETION=FAIL WALL_SECONDS=40.489 EXIT=1  (strict-audit)
62 passed, 1 warning in 1.67s WALL_SECONDS=5.005 EXIT=0  (r15)
70 passed, 1 warning in 1.49s WALL_SECONDS=5.052 EXIT=0  (r14)
269 passed, 1 warning in 3.00s WALL_SECONDS=6.363 EXIT=0  (r13)
95 passed, 1 warning in 2.45s WALL_SECONDS=5.900 EXIT=0  (r12)
70 passed, 1 warning in 1.97s WALL_SECONDS=5.333 EXIT=0  (r11)
393 passed, 1 warning in 4.95s WALL_SECONDS=8.184 EXIT=0  (r10)
63 passed, 1 warning in 1.83s WALL_SECONDS=4.990 EXIT=0  (r9)
146 passed, 1 warning in 2.20s WALL_SECONDS=5.516 EXIT=0  (r8)
144 passed, 1 warning in 1.18s WALL_SECONDS=4.577 EXIT=0  (r7)
958 passed, 1 warning in 13.87s WALL_SECONDS=17.242 EXIT=0  (r6)
67 passed, 1 warning in 3.33s WALL_SECONDS=6.863 EXIT=0  (s3-r5)
30 passed, 1 warning in 3.29s WALL_SECONDS=6.834 EXIT=0  (s3-r4)
145 passed, 1 warning in 2.86s WALL_SECONDS=6.328 EXIT=0  (s3-r3)
370 passed, 1 warning in 6.49s WALL_SECONDS=9.889 EXIT=0  (s3-r2)
91 passed, 1 warning in 2.46s WALL_SECONDS=6.329 EXIT=0  (independent)
129 passed, 1 warning in 2.13s WALL_SECONDS=5.739 EXIT=0  (s3-focused)
297 passed, 1 warning in 12.53s WALL_SECONDS=16.962 EXIT=0  (irrigation-vent-regression)
239 passed, 1 warning in 13.32s WALL_SECONDS=17.529 EXIT=0  (boundaries)
497 passed in 27.90s WALL_SECONDS=31.344 EXIT=0  (b31)
563 passed, 1 warning in 12.62s WALL_SECONDS=16.375 EXIT=0  (s1-focused)
299 passed, 1 warning in 34.61s WALL_SECONDS=39.343 EXIT=0  (s2-focused)
9 passed, 1 warning in 9.08s WALL_SECONDS=13.268 EXIT=0  (historical-nine)
12 passed, 1 warning in 0.89s WALL_SECONDS=4.100 EXIT=0  (trusted-dose)
6597 passed, 1 skipped, 1 warning in 173.08s (0:02:53) WALL_SECONDS=177.866 EXIT=0  (full)

The final repeated full run at the same executable was **6597 passed, 1 skipped, 0 xfailed, 1 warning**, pytest 173.08s, wall 177.866s, exit 0; an earlier exact full run had the same counts, wall 184.987s. Strict bounded collection was **2709 passed, 1 warning**, proof collection PASS, overall `STRICT_COMPLETION=FAIL`, exit 1, wall 40.489s. All separately requested retained selections passed. No release or global completeness follows from these results.

## Integrity, baseline, and runtime

Before/after integrity logs establish all 26 protected scientific hashes, six registered artifact digests, active and rollback selections, Rule2, registry, owner inventory, V3 and V4 unchanged. Original dirty checkout remains at `fb77eb64c9ed0a7b7c25fb7b9a27614098ae57bd` with identical status NUL, binary diff and untracked-content hashes before/after; it was not modified or reset. Runtime preflight before/after passes and freeze SHA is `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`. This is local reuse, not A3 clean-host portability proof. Common parallel baseline `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` is an ancestor; current executable is on the authorized branch.

## Coordination packet — A1 to A2/A3/A4

* **Common base:** `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d`; R14 evidence `1a3deba89af0556f330276ec8c0dc5607e21e13d`; R15 tested executable `4b018351af0fb73f35a1cac3e5205c7dc0857e69`. A1 owns resolver, matrix/generator, strict S3 audit and authorized irrigation/vent/API corrections. No other workstream was launched, changed or merged.
* **Interfaces/files:** `services/rule4_simulation.py::simulation_irrigation_decision` retains its Result/diagnostics; over-limit represented advice now fails closed as `insufficient_data`. `services/pump_simulation.py::PumpSimulation.create_operation` returns the existing operation format for permitted reservations and rejects unsafe representation transactionally; no physical commands are sent. Policy establishment and `set_policy` now reject unsafe numeric conversion and recognize exact adjacent hard-bound changes. Confirmation retains the existing transition/flow-tolerance envelope but flags exact hard-cap exceedance rather than accepting epsilon overshoot. The shared resolver itself and scientific artifacts did not change in R15.
* **Safety meaning:** decision dose is advisory; reservation is server-authorized from the recomputed decision and current authoritative policy/accounting; authorized runtime is separately stored; reported simulated delivery is evidence subject to independent confirmation and tolerances, never inferred from nominal flow or planned dose. Existing lifecycle reconciliation, actual raw feedback handling and diagnostic-only typed provenance remain; no physical or calibrated observation is asserted.
* **Tests for handoff:** execute R15 numerical/confirmation/audit modules, both original R13 zero nodes, all R14 modules including independent downstream and omission, retained R12–R1, pump/water/irrigation/vent journeys, B3.1/S1/S2, historical nine, trusted dose, generator, strict audit and full backend. Resolve all independent proof gaps before changing strict completion. Exact commands and counts are in `final-*` evidence. External-client behavior/version handling has not been tested.
* **A2 disease:** no S4 work or registry/framework fork; integrate only reviewed compatible shared contracts and preserve base lineage. **A3 runtime:** reuse of this local supported runtime does not establish clean-host reconstruction, deployment or portability; those remain A3. **A4 integration:** review changed fail-closed API/consumer behavior, synthetic confirmation hard caps and numerical conversion, independently test external clients, and do not merge unreviewed work. Both global obligations and rounded advisory-history analysis remain open.

Stop for independent review. This checkpoint is not a release, merge, commissioning, physical safety or universal-domain acceptance.

Final repeated full execution: 6597 passed, 1 skipped, 1 warning in 173.08s (0:02:53) WALL_SECONDS=177.866 EXIT=0  (full)
