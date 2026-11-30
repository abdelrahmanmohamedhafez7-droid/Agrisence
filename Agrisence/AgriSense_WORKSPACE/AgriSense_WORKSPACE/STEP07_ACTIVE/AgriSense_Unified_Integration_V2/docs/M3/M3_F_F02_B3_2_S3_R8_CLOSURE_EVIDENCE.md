# F02-B3.2 S3-R8 — partial evidence, NOT READY

This is an **incomplete** verification checkpoint, not acceptance or a waiver. S3 remains NOT READY and S4 is unauthorized. Baseline `c14074ce897f1cbfacc19a960939a8ad1c196fda`; tested executable/audit SHA `8cfde14770391f01b7d9be85bddaccf7fbb8e097`. The later evidence-only commit does not change tested executable bytes. R6/R7 interim reports and R5 historical audit are preserved.

## Independent acceptance crosswalk

The detailed executable crosswalk is `evidence/f02-b3-2-s3-r8/acceptance-crosswalk.md`. It names actual entry points, finite families, independently transcribed expectations, representations, specific test nodes, mutation tests and concrete outstanding verification per consumer. It is a cross-reference to existing test oracles, not a second generated inventory. R1 independently checks expected concrete historical paths in both directions for all nine consumers. R8 checks exact row/alias binding parity for seven groups and detects missing, extra, duplicate and rebound aliases. Simulation and greenhouse request are excluded from that parity check for documented legacy/shared aliases; they are not deleted.

| Consumer | Independent executable result | Concrete remaining acceptance work |
|---|---|---|
| rule4_simulation | Historical R5 signature/path oracle and finite direct profile grammar R6/R7/R8 pass; typed profile evidence unavailable and identity preserved. | Justify two extra legacy positional aliases against actual supported entry points; extend exact validation/missing/representation/authority checks beyond the specifically checked `dose.flow_ml_per_min`. |
| greenhouse_request | R5 historical 37-row path/family oracle, scalar soil reading and selected units pass. | Account for 96 additional S1/S2 aliases by actual shared role and prove nonconflict; independently assert e.g. `readings.water_level` and `config.irrigation.state.last_dose_time` validation/missing/metadata. |
| irrigation | R6 workflow path/category/family/unit checks and actual typed boundaries pass; R8 alias parity passes. | Assert exact scalar semantics, missing behavior, representation and metadata for e.g. `args[0].dose.dose_ml` and `args[0].require_flow_feedback`, not only `dose.wait_s` and `state.last_dose_time`. |
| water_source | R5 29-row path/child semantic checks, actual freshness/threshold and managed source tests; R8 alias parity pass. | Independently verify all seven source-container validation/missing semantics and supported representation/carrier equivalence. |
| pump_create | R6 70-row family/path oracle, actual boundaries and R8 alias parity pass. | Verify e.g. `irrigation.dose.max_run_s` invalid/missing and complete source/scope/authority semantics beyond the checked `wait_s` and state timestamp. |
| pump_transition | R6 50-row family/path oracle, actual boundaries and R8 alias parity pass. | Verify `evidence.delivered_ml` missing/invalid behavior and transition-specific scalar/metadata semantics beyond the checked calibration provenance. |
| pump_policy | R5 10-field signature, category, unit, family, validation/missing, policy invalid tests and R8 alias parity pass. | Independently compare each field's quantity, representation, source/scope and authority restrictions and supported carrier handling. |
| ventilation | R6 134-row historical path/binding checks; R8 finite modern/legacy profile grammar, target/context/settings/metadata and alias parity pass. | Historical row semantics, e.g. `policy.hysteresis_band_c` exact validation/missing/source and all applicable carrier behavior, still need independent verification; profile grammar alone does not prove whole controller. |
| vent_lifecycle | R6 64-row method/alias/path checks and bounded validators; R8 alias parity pass. | Exact per-method `duration_s` and other action/identity missing/invalid/source/authority semantics and carrier applicability remain unproved. |

Shared traversal recognizes SourceEvidence, Quantity, MeasurementResult, SimulationEvidence and DailyIntegral, and recursively traverses Reading, Result, mapping, list and tuple. R8 exercises all five evidence types at selected/unselected simulation and ventilation profile boundaries and nested supported carriers, while R1/R6 have representative actual guards. A complete proof that these shared mechanisms cover all applicable per-consumer cases and exceptions remains open. Typed rejection is not a substitute for scalar semantics.

## Finite profile grammars and mutations

**Simulation profile grammar:** independent consumer transcription is entry plus `media`, `method`, `unit`, `start`, `target`, `stop`, `key`, `source`. R7 covers nine representative actual mapping keys, selected/unselected entries, entry/field identity, scalar selector/default, malformed and duplicate selection, and alias conflicts. R8 adds direct container/type/range/boundary classes, loader mode/verification/source/disabled/media-alias behavior, direct ignored claims, selected/unselected five evidence classes and nested carrier rejection. Both expected↔actual field directions, unknown paths and removed/extra/bound contract/competing mapping mutations pass. Direct target may equal stop or default to stop; the validated loader requires strict `start < target < stop`. Direct malformed entries raise their existing programming error. Dict equality governs key collisions; arbitrary custom Python objects are outside the finite claim.

**Ventilation profile grammar:** R6 independently derives 25 container, six setting and 32 target templates, and tests real boundaries and metadata mutations; R7 covers four modern/legacy layouts and eight representative stage key classes, precedence, unselected branch, genuine competition and real separately loaded Rule3 file. R8 checks aggregate grammar equality, duplicates/extra/missing/binding mutations, exact validation/missing for all 10 container and six setting families with 32 targeted mutations, selected and unselected typed targets, day/night boundaries, target shapes/finiteness/order/RH limits, index bounds, and None-only fallback. Rule2-only `measurements.ph.min` remains unmapped for ventilation; S1 regression passes. The selected local `profile_data` does not establish the separately loaded `profile_file`, scientific approval or physical authority. No threshold or frozen Rule3 edit/re-pin.

The strict audit at the tested SHA establishes only these two finite dynamic-profile obligations. R1/R5/R6/R7/R8 mandatory suites run under the supported runtime with an isolated DB; exact suite/testcase-name hashes and counts are checked, and missing/changed collection, skips, failures, errors and missing XML fail. Both generic validation and generic missing behavior are checked. R8 negative tests exercise missing/changed collection, mandatory skip/failure/error, generic missing descriptions and failed proof inputs; existing R5/R6/R8 test nodes reject family, alias, category, quantity, unit, binding, validation, missing, dynamic grammar, metadata and ambiguity mutations where independently specified. They do **not** cover every whole-consumer semantic mutation. Strict audit logs actual bounded per-consumer outcomes, reports two unresolved obligations and returns **STRICT_COMPLETION=FAIL, exit 1**. It does not manufacture zero supported unmapped or ambiguous counts.

## Individual dispositions

| Requirement | Disposition | Reason |
|---|---|---|
| R01 | INCOMPLETE_WITH_REPRODUCTION | 528 historical assignments retained, but two extra simulation aliases, 96 shared greenhouse aliases and independently unverified historical field semantics prevent complete supported-path/ambiguity proof. |
| R02 | INCOMPLETE_WITH_REPRODUCTION | Finite simulation profile grammar verified; entire simulation consumer semantic/authority and alias-role proof remains open. |
| R03 | INCOMPLETE_WITH_REPRODUCTION | Workflow, pump create/transition bounded proofs pass; exact missing/invalid and metadata behavior for the named paths above remains open. |
| R04 | INCOMPLETE_WITH_REPRODUCTION | R5 joined pin/source/scope rejection and separate trusted accounting remain verified; whole-consumer path/semantic proof required by R8 remains open. |
| R05 | INCOMPLETE_WITH_REPRODUCTION | Modern/legacy profile grammar verified; complete historical controller field/metadata/carrier proof remains open. |
| R06 | INCOMPLETE_WITH_REPRODUCTION | Lifecycle method/binding tests pass; per-method action and confirmation semantic assertions such as `duration_s` remain incomplete. |
| R07 | INCOMPLETE_WITH_REPRODUCTION | Independent whole-nine semantic/carrier oracle and all supported static/dynamic alias ambiguity proof not complete; strict audit fails. |
| R08 | IMPLEMENTED_AND_VERIFIED | Retained bounded six-journey, managed flow/two-float, separate trusted accounting and durable isolation tests; not physical commissioning. |

## Final-checkpoint regression and integrity

All selections below ran on exact committed `8cfde14770391f01b7d9be85bddaccf7fbb8e097`. Commands, unique per-process SQLite DB paths, timings, exits and warning details are in `evidence/f02-b3-2-s3-r8/final-*.txt` and `regression-summary.txt`. Torch-first Python 3.12.12, CPU/thread limits and documented runtime library path were used. The initial sequential selection runner stopped after successful R8 due to a shell grouping error; this is retained in `regression-runner-note.txt`, and the corrected runner resumed from R7 with distinct DBs.

| Selection | Actual result | Wall seconds | Exit |
|---|---|---:|---:|
| Generator check | pass (existing invalid-escape SyntaxWarnings) | 0.128 | 0 |
| Strict audit | 1397 passed, 1 warning; 2 obligations unresolved | 20.435 | 1 |
| R8 / R7 / R6 | 146 / 144 / 958 passed; 1 warning each | 4.959 / 3.684 / 15.508 | 0 each |
| R5 / R4 / R3 / R2 | 67 / 30 / 145 / 370 passed; 1 warning each | 5.839 / 5.812 / 5.606 / 8.467 | 0 each |
| R1 independent / prior S3 | 91 / 129 passed; 1 warning each | 4.939 / 4.936 | 0 each |
| Irrigation/vent / boundary-journey | 297 / 239 passed; 1 warning each | 15.925 / 16.729 | 0 each |
| B3.1 / S1 / S2 | 497 / 563 / 299 passed; S1/S2 each 1 warning | 28.935 / 15.181 / 36.956 | 0 each |
| Historical nine / trusted dose | 9 / 12 passed; 1 warning each | 12.642 / 4.002 | 0 each |
| Full `tests tests_disease -ra --tb=short` | **5575 passed, 1 skipped, 1 warning**, pytest 152.32 s | 156.847 | 0 |

The skip is `tests_disease/test_integration_contracts.py:181` (Ultralytics installed; full cucumber model tested separately). The warning is existing Starlette TestClient/httpx deprecation. Full success does not replace missing independent semantic/ambiguity proofs. Historical R5 4327-pass full run is not used as R8 evidence.

Baseline and post-run runtime preflight/pip check pass, freeze SHA `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`; clean-host reproducibility remains a separate release obligation. All 26 scientific hashes, six component digests, active/rollback selections, registry, downstream Rule2, inventory V2 and frozen V3/V4 match baseline before/after. Original dirty checkout HEAD/status/diff/untracked-content fingerprints match baseline; untouched. Historical R5 audit unchanged. See `baseline.txt`, `integrity-after.txt`, `preflight-after.txt`, `original-after.txt`.

No S4/S5/B4 implementation, new registry/controller, hardware, physical actuation, migration, PR or merge is authorized. Continue the explicitly enumerated remaining oracle/alias and semantics work, rerun exact-final-executable verification after any executable change, then stop for independent review before S4.
