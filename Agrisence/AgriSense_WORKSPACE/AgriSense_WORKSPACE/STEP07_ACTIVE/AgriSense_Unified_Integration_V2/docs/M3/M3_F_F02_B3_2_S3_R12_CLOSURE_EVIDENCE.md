# F02-B3.2 S3-R12 — partial review checkpoint; S3 NOT READY

Baseline `2e926bc168eaddb8e5f3c3f50016ae7739d0cd6c`; prior tested executable `69798316159af541e19821d0ca4000629159539f`. R12 candidate executable `6a1e5b3fdb5c0609264a7a93e8b8d7ad6c7d01f9`. No waiver, S3 closure, S4 implementation, physical actuation or production deployment is claimed.

## Owner decision and compatibility

`R11_OWNER_COMPATIBILITY_DECISION=APPROVED_BOUNDED_DEVELOPMENT_CORRECTIONS`: owner explicitly permits absent optional scope as None/omission, requires rejection of malformed supplied scope without identity aliasing, preserves string normalization, allows server-clock default only for absent reference clock, preserves omitted freshness defaults and disallows explicit-invalid freshness bypass. This is not deployment, physical actuation, protected-artifact activation, migration, merge, S4 or waiver of independent verification. Historical R11 report remains unchanged.

`R12_VERSIONED_CONTRACT_HANDLING=PARTIAL_EXTERNAL_VERSION_ADAPTER_GATE_OPEN`. Actual interface inventory, before/after fixtures and migration guidance are in `evidence/f02-b3-2-s3-r12/versioned-compatibility.md`. Existing strict REST request models already reject invalid supplied scope; direct Python validation changes are incompatible for clients that depended on unsafe inputs. The workflow null-scope defect contradicted its existing single-scope contract. Existing F01 REST v1/v2 are offline proposed projections, not live pump/workflow contract negotiation. Existing request models/resolver are reused; no parallel registry or unsafe fallback. Actual negotiated external version/adapter and conformance handoff have not been demonstrated and must be resolved through the existing architecture before external acceptance/deployment. No Flutter/Embedded clients have been tested. A distinct R12 simulation boolean-truthiness correction is **not covered by the owner's R11 decision**; separate approval, review and any required versioned handling remain open.

## Caller verification and policy

`R12_AFFECTED_CALLER_VERIFICATION=BOUNDED_PASS_NOT_GLOBAL`. Inspected actual `WorkflowRequest`, `_canonical_pair`, `_resolve_effective_scope`, `_independent_rule4`, simulation projection, `resolve_effective_policy`, pump create/transition REST request models and accounting endpoint, plus direct policy entry. An actual workflow against two SQLite policies selected the unscoped policy when top-level scope was present and nested scope was explicitly None: reproduction `caller-reproduction-corrected.txt`. The first reproduction had an invalid seed fixture and is retained separately; corrected reproduction establishes the defect. `73e676b` uses the resolved effective scope throughout and sends it directly to `resource_key`; the read-only workflow cannot select another identity through nested None. Also the accounting resource key validation was outside the existing exception handler, producing 500 instead of 422 for a blank field; moved inside it. Actual workflow and REST tests exercise malformed six classes for both fields and original durable-state preservation, valid normalized/None cases and policy isolation. `caller-final-v2.txt` 475 passed; strict audit pins 67 caller instances. This is not proof of all workflow, creation or transition semantics. No exposed policy-update REST route was found. `PUMP_POLICY_SEMANTICS=REVIEW_PENDING_EXTERNAL_VERSION_ADAPTER` despite retained R10 173, R11 54 and bounded new caller proof: final individual compatibility release handling and independent review remain open.

## Rule4 simulation

`R12_STRUCTURED_FRESHNESS_CAUSAL_PROOF=PASS_BOUNDED`. R10 accepted network fixture contains valid availability, timezone-aware timestamp, quality and source. At actual simulation entry it recommends with fresh evidence/600-second valid limit, blocks the identical input with None limit, accepts the 600-second boundary and blocks 601 seconds; no pump authority. R11 historical test remains untouched and is not treated as causal proof.

At actual entry 11 unrepresentable integer cases across scalar, age, dose/state, threshold/tank, response/feedback produced OverflowError. Candidate delegates to existing scientific validators and catches conversion overflow locally, without modifying the protected scientific modules or inventing limits. Result/list/dict truthiness previously selected active-cycle and feedback branches; candidate explicitly requires booleans, tests actual true/false, original typed guard and two omission mutations. This new tightening is outside the R11 owner decision; its review gate is documented above. `simulation-focused-v2.txt` reports 560 passed, one warning before the two final mutation tests; final R12 selection includes all 28 simulation tests. `RULE4_SIMULATION_SEMANTICS=INCOMPLETE`: remaining independent work includes all dose/state boundaries and omissions, previous-dose timing and flow/planned versus confirmed accounting, valid/missing/invalid crop/stage/medium/method/environment/scientific file profiles, all applicable Reading/Result/typed carriers and provenance, static and dynamic intersections and meaningful independent mutations. No whole-consumer closure is asserted.

## Individual consumer and requirement status

| Consumer | Status / next exact work |
|---|---|
| Direct water `WATER_SOURCE_SEMANTICS` | **ACCEPTED_BOUNDED_BY_REVIEWER** for direct 29-path resolver; caller applicability and physical commissioning separate. |
| Policy `PUMP_POLICY_SEMANTICS` | **REVIEW_PENDING_EXTERNAL_VERSION_ADAPTER**; actual malformed scope and caller identity tests added, compatibility gate unresolved. |
| Simulation `RULE4_SIMULATION_SEMANTICS` | **INCOMPLETE**, bounded improvements above, remaining families/carriers/intersections above. |
| Irrigation `IRRIGATION_SEMANTICS` | **INCOMPLETE**; start actual `args[0].dose.dose_ml` and `args[0].require_flow_feedback`, server-owned accounting/settings, full water/scope/state/carrier proof. Scope fix does not prove the workflow whole. |
| Greenhouse `GREENHOUSE_REQUEST_SEMANTICS` | **INCOMPLETE**; start `readings.water_level` and `config.irrigation.state.last_dose_time`; preserve 37 S3 rows, 96 S1/S2 roles and 150 independently derived representatives, indexed climate diagnostic-only, then real delegation/carriers/intersections. |
| Pump create `PUMP_CREATE_SEMANTICS` | **INCOMPLETE**; start `irrigation.dose.max_run_s`, effective policy, identity, water, opt-in and reservation, carrier/intersection proof. |
| Pump transition `PUMP_TRANSITION_SEMANTICS` | **INCOMPLETE**; start `evidence.delivered_ml`, event identity/version/replay/scope/flow/accounting and applicable carriers/intersections. |
| Ventilation `VENTILATION_SEMANTICS` | **INCOMPLETE**; start `policy.hysteresis_band_c`, weather/climate/forecast/position/Result and historical/dynamic intersections. |
| Vent lifecycle `VENT_LIFECYCLE_SEMANTICS` | **INCOMPLETE**; start `duration_s`, method-specific action, initialization/override/confirmation/transition, A/B identity, carriers and intersections. |

R01 **INCOMPLETE** (global semantic/path/intersection proof); R02 **INCOMPLETE** (simulation); R03 **INCOMPLETE** (policy compatibility and irrigation/create/transition); R04 **INCOMPLETE** (direct water accepted, caller applicability open); R05 **INCOMPLETE** (vent controller); R06 **INCOMPLETE** (vent lifecycle); R07 **INCOMPLETE** (both global audit obligations); R08 **IMPLEMENTED_AND_VERIFIED_BOUNDED** (retained synthetic managed flow/two-float and trusted-dose journeys; no physical measurement or operation). Carrier equivalence and supported mapping intersections are **UNESTABLISHED**; missing and ambiguous supported-family totals are **UNESTABLISHED**, not zero.

## Strict audit

Retained exact previous test manifest, mandatory groups, mutation checks and both hard-fail global obligations. R12 adds 67 actual caller and 28 simulation probes and mandatory bounded groups; all bounded evidence is not a substitute for per-consumer closure. No global unresolved marker was removed. See `evidence/f02-b3-2-s3-r12/` and the extended R8 acceptance crosswalk.

## Continuation queue

Independently review the candidate and decide separate R12 flag-change compatibility/owner approval; resolve real external versioned contract and adapter handoff without downgrade; finish policy proof. Continue simulation at exact remaining families above, then irrigation, greenhouse, create, transition, ventilation and lifecycle one at a time with independent domain/carrier/intersection/mutation evidence; commit each verified consumer. Prove global obligations, rerun exact-SHA verification and stop for independent review before S4. Clean-host runtime and physical commissioning remain separate release obligations. No B4, S4, S5, physical actuation, migration, new controller/registry, branch, PR, merge or protected-science changes.

## Final exact-executable regression and integrity

The following ran at committed executable `6a1e5b3fdb5c0609264a7a93e8b8d7ad6c7d01f9`, Python 3.12.12, documented Torch-first plugin and CPU/thread limits, distinct disposable SQLite database for each process. Exact shell-escaped commands, DBs, times, outputs and exits are `evidence/f02-b3-2-s3-r12/final-*.txt`; `regression-summary.txt` indexes all selections. The subsequent evidence-only commit does not alter executable files.

| Selection | Result | Wall seconds | Exit |
|---|---:|---:|---:|
| Full `pytest -q tests tests_disease -ra --tb=short` | 6196 passed, 1 skipped, 1 warning (pytest 188.60s) | 193.467 | 0 |
| R12 / R11 / R10 | 95 / 70 / 393 passed, one warning each | 5.217 / 4.951 / 8.804 | 0 each |
| R9 / R8 / R7 / R6 | 63 / 146 / 144 / 958 passed, one warning each | 5.521 / 5.565 / 4.027 / 16.932 | 0 each |
| R5 / R4 / R3 / R2 | 67 / 30 / 145 / 370 passed, one warning each | 5.880 / 6.321 / 5.688 / 9.677 | 0 each |
| R1 independent / prior S3 | 91 / 129 passed, one warning each | 5.330 / 5.723 | 0 each |
| Irrigation/vent / boundary/journey | 297 / 239 passed, one warning each | 16.031 / 17.190 | 0 each |
| B3.1 / S1 / S2 | 497 / 563 / 299 passed; S1/S2 one warning each | 32.298 / 14.334 / 37.261 | 0 each |
| Historical nine / trusted-dose | 9 / 12 passed, one warning each | 12.442 / 4.368 | 0 each |
| Matrix generator check | pass; existing invalid-escape SyntaxWarnings | 0.181 | 0 |
| Strict audit | 2308 passed, one warning; collection pass, global obligations unestablished | 40.834 | **1** |

Single conditional skip: `tests_disease/test_integration_contracts.py:181` (Ultralytics installed; full cucumber model tested separately). Warning: existing Starlette/httpx deprecation. All 528 historical rows retained; zero generic descriptions and zero missing families are descriptive only. Complete supported missing/ambiguous counts are UNESTABLISHED.

Preflight/pip check passed before/after, Python 3.12.12 freeze SHA `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`; clean-host replay remains separate. All 26 protected scientific hashes, six registered component hashes, active/rollback selections, downstream Rule2, registry, hardware inventory V2 and frozen V3/V4 verified unchanged (`baseline.txt`, `integrity-after.txt`, `preflight-after.txt`). Original dirty checkout HEAD/status/diff/untracked-content fingerprints match baseline (`original-after.txt`). No protected edits or re-pinning, identity migration or physical authority.
