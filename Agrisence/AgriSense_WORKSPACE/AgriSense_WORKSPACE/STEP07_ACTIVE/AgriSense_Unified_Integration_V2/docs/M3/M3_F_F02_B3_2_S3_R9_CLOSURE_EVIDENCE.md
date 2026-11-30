# F02-B3.2 S3-R9 — partial evidence, NOT READY

**No acceptance or waiver.** Baseline `b40326a553894f9f6d9ca7f4f07bd0a7cdbbd29c`; tested executable/audit SHA `3caebeae07b6e8547cd00ad13fa8412773f0ccdf`. This checkpoint does not complete the requested all-nine semantics/carriers or global supported-path/ambiguity obligations. S3 remains NOT READY; do not start S4 without independent review. F02-B3.2 is not ready; S4/S5/B4, physical commissioning and actuation remain unauthorized. No protected science was edited or re-pinned.

## Work and bounds

* The two extra simulation positional aliases are retained direct-guard diagnostic compatibility, not a path forwarded by the actual public simulation entry even if it is called positionally. Their original evidence/feature and no authority are exercised; the literal direct-name AST caller scan is bounded and does not rule out arbitrary indirect invocation.
* The 96 greenhouse extra aliases are accounted against 150 independently derived S1/S2 concrete representative paths, with exact feature/category, unique representative binding, selected unknowns, separate soil/reading moisture, and six missing/duplicate/extra/rebind/category/competing mutations. See `evidence/f02-b3-2-s3-r9/alias-dispositions.md` for the individual roles. This is representative accounting, not a formal proof of all regex intersections or all runtime semantics. Indexed scalar climate is diagnostic-only where the actual input rejects a list.
* R9 crosses five typed evidence classes with direct, dictionary, list, tuple and Reading.value carriers at the shared ventilation guard; tests Reading metadata and seven ventilation Result fields, actual entry forwarding for one representative in each of nine S3 consumers, identity/path/feature and no actuation authority, and four real guard omission mutations. Persistence is guarded by a sentinel in representative entry tests. Result traversal is deliberately consumer-specific (for simulation `details`, not `status`); no universal carrier applicability, scalar validity, or physical source is inferred.
* Retained R8 independent simulation and ventilation finite profile grammars, seven historical row/alias bijections, 528 explicit historical rows (zero generic and zero unassigned), R5 join/accounting proof, R3 safety and R4 bounded six journeys. Supported unmapped and competing-mapping totals remain **UNESTABLISHED**, not zero.
* R9 strict-audit manifest expands the retained R1/R5/R6/R7/R8 pins by 63 R9 instances and four required bounded proof groups. Negative tests cover missing groups/nodes, skips/failures/errors, old invalid ledger tests and bounded alias/guard mutations. It does not yet independently validate all consumer semantics or all competing mappings. `audit-manifest.md` documents the exact pin. No narrative or generated inventory substitutes for those obligations.

## Remaining independent acceptance work

The expanded per-consumer crosswalk is `evidence/f02-b3-2-s3-r8/acceptance-crosswalk.md`; R8 closure remains historical. Beyond the new alias/carrier representatives above, remaining work includes independent actual scalar/missing/invalid and metadata/scope/authority/binding proofs for simulation dose/state/context; greenhouse `readings.water_level` and irrigation timestamp; workflow dose and `require_flow_feedback`; all seven water source containers; pump-create `max_run_s`; transition `evidence.delivered_ml`; all ten pump-policy fields; ventilation hysteresis and historical rows; and lifecycle `duration_s` and method-specific semantics. Full applicable per-consumer typed carriers and exceptions need actual-entry equivalence evidence and omission mutations. Supported finite static/dynamic domains must be independently derived in both directions and all intersections—including shared extras—resolved by same-feature equivalence, documented deterministic context or reproduced correction; selected examples and counts cannot establish that. Strict audit needs genuinely complete semantics/path proof nodes and negative tests before the two hard unresolved obligations can be removed. Preserve accepted R8 grammars and protected artifacts; do not invent scientific thresholds.

## Individual dispositions

| Requirement | Disposition | Basis |
|---|---|---|
| R01 | INCOMPLETE_WITH_REPRODUCTION | Alias representatives and historical rows pass, but full path domain/intersection and complete row semantics unproven. |
| R02 | INCOMPLETE_WITH_REPRODUCTION | Simulation grammar and two extra aliases bounded; full dose/state/context/authority semantics and carriers open. |
| R03 | INCOMPLETE_WITH_REPRODUCTION | Workflow, pump-create and transition bounded checks pass; named scalar and metadata/authority cases open. |
| R04 | INCOMPLETE_WITH_REPRODUCTION | Retained managed source/scope and separate trusted accounting; complete source-container and other consumer proofs open. |
| R05 | INCOMPLETE_WITH_REPRODUCTION | Vent grammar and new carrier samples pass; historical controller semantics and applicable carriers open. |
| R06 | INCOMPLETE_WITH_REPRODUCTION | Lifecycle bounded method probes pass; duration and method-specific complete semantics open. |
| R07 | INCOMPLETE_WITH_REPRODUCTION | Both whole-nine independent obligations remain unresolved; strict completion fails. |
| R08 | IMPLEMENTED_AND_VERIFIED (bounded) | Retained managed flow/float, separate trusted accounting, six journeys and isolation; not physical commissioning. |

## Final exact-executable tests

At `3caebeae07b6e8547cd00ad13fa8412773f0ccdf`, every focused selection and generator exited 0. Commands, isolated disposable DBs, exact wall times and warnings are in `evidence/f02-b3-2-s3-r9/final-*.txt` and `regression-summary.txt`. Torch-first Python 3.12.12 and CPU/thread limits match the retained runtime manifest. One initial full run at `091fb31` was deliberately interrupted before a result to correct missing-required-group detection; the final run below is a fresh full run at the committed corrected SHA, not a claimed outcome for the interrupted run.

| Selection | Result | Wall seconds | Exit |
|---|---|---:|---:|
| Full `tests tests_disease -ra --tb=short` | 5638 passed, 1 skipped, 1 warning; pytest 156.57s | 161.135 | 0 |
| Generator check | pass, existing invalid-escape SyntaxWarnings | 0.162 | 0 |
| Strict audit | 1460 passed, 1 warning, pinned collection and four bounded groups pass; two obligations unestablished | 23.722 | **1** |
| R9 / R8 / R7 / R6 | 63 / 146 / 144 / 958 passed, one warning each | 5.325 / 5.365 / 4.222 / 16.141 | 0 each |
| R5 / R4 / R3 / R2 | 67 / 30 / 145 / 370 passed, one warning each | 5.832 / 6.028 / 5.486 / 8.844 | 0 each |
| R1 independent / prior S3 | 91 / 129 passed, one warning each | 5.055 / 5.430 | 0 each |
| Irrigation/vent / boundary/journey | 297 / 239 passed, one warning each | 16.066 / 16.758 | 0 each |
| B3.1 / S1 / S2 | 497 / 563 / 299 passed; S1/S2 one warning each | 29.946 / 14.492 / 35.896 | 0 each |
| Historical nine / trusted dose | 9 / 12 passed, one warning each | 12.372 / 4.091 | 0 each |

The full skip is `tests_disease/test_integration_contracts.py:181` (Ultralytics installed; full cucumber model tested separately). The warning is the existing Starlette/httpx deprecation. The strict audit explicitly prints `STRICT_COMPLETION=FAIL`; passing regression is not acceptance.

## Integrity and provenance

Before and after verification, original dirty checkout HEAD/status/binary-diff/untracked-content fingerprints match the R9 baseline; it was not modified. Runtime preflight and pip check passed before and after, freeze SHA `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`; clean-host reproducibility remains separate. All 26 scientific hashes, registered artifact digests, active/rollback selections, registry, downstream Rule2, inventory and V3/V4 match. R5 audit unchanged. An initial integrity script transcribed one registry expected hash incorrectly and failed; the independently compared baseline commit and corrected recheck passed, with both preserved in `integrity-after.txt`. See baseline, original, preflight and integrity logs for details. Final evidence-only changes do not alter tested executable bytes.

Next: complete the two independent obligations and strict negative coverage, commit/push incremental validated checkpoints, rerun all exact-final-executable checks, then stop for independent review before any S4 authorization. No PR, merge, physical actuation or later-slice implementation was performed.
