# F02-B3.2 S3-R10 — individual consumer progress, NOT READY

**Partial; no acceptance or waiver.** R10 baseline `65d1c7941f718e0cd02b7800417874323f3bbbd4`. Tested executable/audit SHA `e9aacc28827426d0756fe9cad07047ab6de956a1`. Pump policy and the direct water-source resolver have finite software-contract acceptance results pending independent review; the other seven consumers are not accepted. Global all-nine semantic/carrier and supported-domain/intersection obligations are still unestablished. `STRICT_COMPLETION=FAIL`; S3 is NOT READY, F02-B3.2 is not complete, and no S4/S5/B4 or physical actuation is authorized. This is a progress checkpoint, not an independent reviewer approval.

## Individual executable crosswalk

For the independent expected families, detailed test nodes, retained prior proofs and reproduced defects see `evidence/f02-b3-2-s3-r8/acceptance-crosswalk.md` and `evidence/f02-b3-2-s3-r10/`. The following results are specific to the actual entry points, not nine claims inferred from a common test count.

| Status key | Actual disposition, completed proof and exact remaining work |
|---|---|
| `PUMP_POLICY_SEMANTICS` | **ESTABLISHED_PENDING_INDEPENDENT_REVIEW** for the ten literal keyword inputs of `PumpSimulation.set_policy`. Independent `test_policy_full_static_domain_intersections_and_contract_metadata` and mutation nodes, all-five evidence types on each root, all Result fields in both scope components, actual invalid/required/default/scoped/audited cases, nine corrupted persisted limit checks and R3/R5/lifecycle dependencies. Ten exact anchored literal patterns are pairwise disjoint; no profile grammar here. A Result.status farm-scope typed-evidence bypass that changed an unscoped simulated policy was reproduced and corrected; malformed reason/oversized numbers now raise the service error before storage. Legacy nullable hard constraints retain server defaults as in R3; no physical authorization. |
| `WATER_SOURCE_SEMANTICS` | **ESTABLISHED_PENDING_INDEPENDENT_REVIEW** for direct `resolve_water_source`: seven containers, 19 child fields and three parameters, 29 exact anchored and pairwise disjoint literal paths, no dynamic profile grammar. R10 static/metadata oracles and mutations, actual root/container and all four branch semantics, timing/quality/source, every mapped typed path, applicable carriers and existing R4/R5 checks. NaN/infinite freshness making stale evidence available and untraversed typed Result provenance were reproduced and corrected. Direct resolver now fails closed on invalid reference time/freshness limits; managed two-float discrete reference is exercised directly and never becomes percentage. Caller source is a declaration, not authenticated hardware evidence. |
| `RULE4_SIMULATION_SEMANTICS` | **INCOMPLETE_WITH_REPRODUCTION**. R8 finite profile grammar and R9 diagnostic-only positional aliases preserved. R10 reproduced typed Result.status in profile `source` returned in simulated provenance; profile-specific Result traversal corrected and 373 focused tests passed. Still needed: complete actual dose/state/moisture/water/timing/method/flow/context/safety scalar, missing, invalid, source and authority assertions, every applicable consumer-specific carrier and intersections between historical static paths and the accepted dynamic grammar. The moisture-root Result.status exception is intentionally not claimed to be universally traversed. |
| `IRRIGATION_SEMANTICS` | **INCOMPLETE**. R6 workflow family oracle and actual representative guard tests plus R8 exact historical alias bijection pass. Still needed: real `args[0].dose.dose_ml` and `args[0].require_flow_feedback` semantics and remaining dose/state/reading/water/policy/simulation/scope behavior, server-owned accounting and error-path applicability, all carriers and intersections. |
| `GREENHOUSE_REQUEST_SEMANTICS` | **INCOMPLETE**. R5 37 historical paths and R9 96 additional S1/S2 aliases mapped to 150 independent representatives pass. Still needed: real `readings.water_level`, `config.irrigation.state.last_dose_time`, all scalar/metadata/authority and actual delegated/separated/diagnostic-only shared families, supported carrier equivalence and all shared-pattern intersections; indexed scalar climate is diagnostic-only. |
| `PUMP_CREATE_SEMANTICS` | **INCOMPLETE**. R6 70 historical row/family/entry tests and R8 bijection pass. Still needed: actual `irrigation.dose.max_run_s` missing/invalid, server policy/scope/identity/dose/water/simulation opt-in, non-authorized reservation and full applicable carriers/intersections. |
| `PUMP_TRANSITION_SEMANTICS` | **INCOMPLETE**. R6 50 row/family tests and R8 bijection pass. Still needed: actual `evidence.delivered_ml`, event-specific duration/volume/flow/source, replay/mutation/accounting and all applicable carriers/intersections; synthetic reference is not confirmed physical delivery. |
| `VENTILATION_SEMANTICS` | **INCOMPLETE**. R8 modern/legacy finite profile grammar, precedence, Rule2 separation, R7 profile-file distinction and R6 134 historical path checks preserved. Still needed: historical policy including `policy.hysteresis_band_c`, weather/climate/forecast/position/Result/context semantics, applicable carriers and historical-vs-dynamic intersection proof. |
| `VENT_LIFECYCLE_SEMANTICS` | **INCOMPLETE**. R6 64 historical path/method and R8 bijection and bounded A/B isolation tests pass. Still needed: `duration_s`, per-method required/missing/invalid identity, initialization/override/confirmation/transition semantics, scope, applicable carriers and intersections; not every path applies to every method. |

R10's two individual results are limited to supported standard representations and declared software behavior, not arbitrary custom Python objects, authenticated sources, scientific approval, or commissioning. The shared guard preserves diagnostic evidence identity and path. `Result` traversal is not universal: only the specifically established policy, direct water, ventilation, and simulation-profile cases may be described as traversed; existing simulation moisture-root exception remains. Cross-consumer carrier equivalence is incomplete. No zero total for supported missing or competing mappings is justified: global intersections remain UNESTABLISHED, despite exact disjoint literal domains for the two finite consumers and the accepted bounded profile grammars.

## Individual requirements

| Requirement | Disposition | Reason |
|---|---|---|
| R01 | INCOMPLETE | 528 assignments retained; global path coverage/intersections and seven consumer proofs remain open. |
| R02 | INCOMPLETE | Simulation profile grammar retained; whole-consumer semantics/carriers and intersections open despite corrected profile Result leak. |
| R03 | INCOMPLETE | Direct policy acceptance improved; workflow, pump create and transition semantic and carrier proofs remain open. |
| R04 | INCOMPLETE | Direct water resolver acceptance and retained R5 joined source/scope/accounting proof do not establish all actual caller semantics. |
| R05 | INCOMPLETE | Vent profile grammar retained; historical controller semantics/carriers remain open. |
| R06 | INCOMPLETE | Lifecycle bounded tests retained; complete method-specific action/evidence proofs remain open. |
| R07 | INCOMPLETE | Both all-nine semantics/carriers and complete supported paths/ambiguities remain unresolved, strict audit exit 1. |
| R08 | IMPLEMENTED_AND_VERIFIED (bounded) | Retained synthetic managed flow/two-float, separate trusted accounting and six journey evidence; no physical commissioning claim. |

## Audit and reproducible defects

Existing R1/R5/R6/R7/R8/R9 pins and group checks remain. R10 adds pinned R3/R4 and M3-D dependencies, 173 policy, 191 water, 20 simulation and nine audit tests, required consumer proof groups and audit negatives for missing consumers/nodes/carriers, failure/error/skip, semantic mutations and competing mappings. Full pins and scope are documented in `evidence/f02-b3-2-s3-r10/audit-manifest.md`. Both global obligations remain explicit hard fail-closed markers; no narrative or generated matrix establishes them.

Reproduction logs: `policy-result-reproduction.txt` (unscoped simulated policy mutation), `policy-invalid-reproduction.txt` (AttributeError and OverflowError), `water-reproduction.txt` (Result-provenance bypass and stale evidence under NaN/infinite age) and `simulation-blocker-reproduction.txt` (untraversed Result returned in simulated profile provenance). Corrected focused checks and retained exploratory failures are recorded in the same directory. An initial water focused run had an incorrect retained test helper import; corrected, broad rerun passed. R9 guard-source mutation test was preserved unchanged when adjusting the policy correction.

## Final committed-state verification

All checks below used committed executable `e9aacc28827426d0756fe9cad07047ab6de956a1`, Python 3.12.12 with Torch-first plugin, CPU/thread limits and a distinct disposable SQLite database for each process. Exact shell-escaped commands, database names, timings, warning details and exits are in `evidence/f02-b3-2-s3-r10/final-*.txt`; `regression-summary.txt` indexes results.

| Selection | Actual result | Wall seconds | Exit |
|---|---|---:|---:|
| Full backend `tests tests_disease -ra --tb=short` | 6031 passed, 1 skipped, 1 warning, pytest 159.74 s | 164.677 | 0 |
| Generator check | pass; existing invalid-escape SyntaxWarnings | 0.181 | 0 |
| Strict audit | 2143 passed, 1 warning; pinned collection and two individual consumer groups pass, two global obligations unestablished | 31.785 | **1** |
| R10 / R9 / R8 / R7 / R6 | 393 / 63 / 146 / 144 / 958 passed, one warning each | 7.489 / 5.174 / 4.992 / 4.115 / 15.943 | 0 each |
| R5 / R4 / R3 / R2 | 67 / 30 / 145 / 370 passed, one warning each | 6.360 / 6.573 / 5.752 / 9.041 | 0 each |
| R1 independent / prior S3 | 91 / 129 passed, one warning each | 5.121 / 4.914 | 0 each |
| Irrigation/vent / boundary/journey | 297 / 239 passed, one warning each | 15.575 / 15.682 | 0 each |
| B3.1 / S1 / S2 | 497 / 563 / 299 passed; S1/S2 one warning each | 27.647 / 14.411 / 37.664 | 0 each |
| Historical nine / trusted dose | 9 / 12 passed, one warning each | 12.637 / 4.094 | 0 each |

The single skip is `tests_disease/test_integration_contracts.py:181` (Ultralytics installed; full cucumber model tested separately); the warning is the existing Starlette/httpx deprecation. An earlier full run at `6488979` was superseded after correcting a test fixture to use actual managed two-float reference; its full/audit logs and the reason for rerunning are preserved. Full regression is not a substitute for the missing independent proofs.

## Integrity, scope and next action

Runtime preflight/pip check passed before and after, freeze SHA `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`; clean-host reproduction remains separate. All 26 scientific hashes, six registered component digests, active/rollback selections, registry, downstream Rule2, owner inventory V2 and V3/V4 match baseline before/after. The R5 audit remains unchanged. Original dirty workspace HEAD, status/diff/untracked-content hashes match baseline and it was not modified. Logs: `baseline.txt`, `integrity-after.txt`, `original-after.txt`, `preflight-after.txt`. The only generated-matrix update reflects the two changed direct-water reference-time/freshness validations, preserving all 528 rows.

Continue from the simulation consumer's exact open work above, then the remaining six individually; prove all shared/consumer-specific carriers and all supported intersections, extend fail-closed audit only with established proof nodes, rerun the committed-state selections and full regression at the eventual final executable, and stop for independent review before S4. No PR, merge, new branch, physical actuation, migration, hardware, new controller/registry or later-slice work was performed.
