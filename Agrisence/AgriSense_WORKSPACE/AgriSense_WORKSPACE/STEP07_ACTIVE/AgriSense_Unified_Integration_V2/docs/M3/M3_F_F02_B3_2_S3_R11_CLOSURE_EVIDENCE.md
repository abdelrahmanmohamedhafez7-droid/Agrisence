# F02-B3.2 S3-R11 — partial evidence, NOT READY

**Not a closure or waiver.** R11 baseline `1c44583e82ec4406f3f118cd369ebf84366ed09e`; tested executable `69798316159af541e19821d0ca4000629159539f`. Water-source direct resolver is independently accepted only within its finite R10 software-contract scope; caller applicability, authentication and physical commissioning are not established. Policy acceptance was reopened by the reviewer and is pending independent review of this candidate. S3 is NOT READY; S4 is not authorized. Both global strict completion obligations remain unestablished. Neither a generated inventory nor representative test counts establishes all supported paths/carriers/intersections.

## Reviewer finding and contract compatibility

`b61e05d` contains the R11-F01 correction candidate. Baseline actual disposable SQLite tests for each component and integer, bool, list, dict, ordinary Result, ordinary Reading, empty and whitespace input failed all 48 attempted policy/create/transition rejections: malformed arguments were normalized into absent identity. The existing `resource_key` rejects malformed provided scope, but the callers normalized first. Entry boundaries now validate original scope before opening the database/reconciling; typed evidence guard remains first; None and canonical trimmed/lowercase strings remain supported; resource key encoding, existing records and accounting are not migrated. Tests assert database dump unchanged, early DB sentinel, real audited partially scoped policy update, collision resistance, typed evidence identity/path and an actual validation omission mutation. Focused scope/R10 policy/R5/R6/pump run: 1328 passed, 1 warning; full log and original 48 failures in `evidence/f02-b3-2-s3-r11/`.

**Breaking-behavior qualification:** R5 at `a8baa48` recorded the previous blank/non-string normalization at entry points; R5 direct helper assertions were preserved, generated metadata and its oracle updated as part of the reproduced correction. No explicit owner approval of malformed-as-absent behavior was found; owner-approved optional legacy scope does not identify malformed components as absent. However changing an observable documented input behavior is potentially breaking. V4 requires reviewed versioning/adapter and owner approval for breaking changes. This is a proposed fail-closed candidate, not an approved compatibility change; owner/reviewer must decide versioned handling before acceptance/deployment. No adapter or migration is claimed. See `scope-compatibility.md` for the conflict and R10 mutation adjustment. The R10 mutation still detects loss of original typed-evidence rejection even though an independent new validator may intercept it earlier than its DB sentinel.

## Nine individual consumer dispositions and exact queue

| Consumer / key | Disposition and remaining work |
|---|---|
| Direct water `WATER_SOURCE_SEMANTICS` | **ACCEPTED_BOUNDED_BY_REVIEWER**, only direct `resolve_water_source` 29 literal paths, seven containers, freshness/provenance/polarity/applicable carriers and R10 mutations. Caller use and actual hardware remain separate. |
| Policy `PUMP_POLICY_SEMANTICS` | **REOPENED_CANDIDATE_PENDING_REVIEW**. R10 173 probes retained, R11 real no-write malformed scope coverage added. Confirm compatibility/version/owner decision; independently assess corrected policy and its callers. No policy closure is asserted. |
| Rule4 `RULE4_SIMULATION_SEMANTICS` | **INCOMPLETE_WITH_REPRODUCTIONS**. `6979831` corrects falsey supplied clocks incorrectly defaulting to server time and `None` freshness disabling legacy Reading checks: 7 baseline failures, 16 focused new tests including boundary and three real omission mutations, 534 broader focused passes. Structured None freshness also blocks; omitted limits and `now=None` retain defaults; no scientific values invented. These too are candidate behavior tightenings requiring compatibility review. Still independently prove all dose/state fields and defaults/boundaries, time/legacy/structured freshness, previous-dose/wait/flow and planned versus confirmed delivery, crop/stage/medium/method/scientific-file profile, source/authority, actual Result/Reading and typed carriers, and all static/dynamic grammar intersections. R8/R9 grammar and R10 profile provenance retained. |
| Irrigation `IRRIGATION_SEMANTICS` | **INCOMPLETE**. Start at real `args[0].dose.dose_ml`, `args[0].require_flow_feedback`, then server-owned settings/accounting, remaining water/state/scope/opt-in/error branches, carriers and intersections. |
| Greenhouse `GREENHOUSE_REQUEST_SEMANTICS` | **INCOMPLETE**. Start `readings.water_level` and `config.irrigation.state.last_dose_time`; 37 S3 rows, 96 S1/S2 roles and 150 independently derived representatives retained; scalar indexed climate diagnostic only. Prove applicable delegation, semantics/metadata, carriers and intersections. |
| Pump create `PUMP_CREATE_SEMANTICS` | **INCOMPLETE**. Scope input correction applies but does not prove full entry. Start `irrigation.dose.max_run_s`, policy/scope/reservation/opt-in, malformed/missing semantics, actual carriers and intersections. |
| Pump transition `PUMP_TRANSITION_SEMANTICS` | **INCOMPLETE**. Scope input correction applies but does not prove full entry. Start `evidence.delivered_ml`, event-specific identity/version/replay/accounting, source and authority, carriers and intersections. |
| Ventilation `VENTILATION_SEMANTICS` | **INCOMPLETE**. Start `policy.hysteresis_band_c`, then weather/climate/forecast/position/Result, profiles, metadata and actual supported carriers and intersections. |
| Vent lifecycle `VENT_LIFECYCLE_SEMANTICS` | **INCOMPLETE**. Start `duration_s`, method-specific action/required evidence and A/B identity, replay, accounting/authority, applicable carriers and intersections. |

R01 **INCOMPLETE** (all-nine and supported intersections); R02 **INCOMPLETE** (simulation); R03 **INCOMPLETE** (policy review and actual workflow/create/transition); R04 **INCOMPLETE** (direct water accepted, caller proofs open); R05 **INCOMPLETE** (vent controller); R06 **INCOMPLETE** (vent lifecycle); R07 **INCOMPLETE** (strict global obligations); R08 **IMPLEMENTED_AND_VERIFIED_BOUNDED** (retained managed counter/two-float and trusted-dose journeys are synthetic software evidence, not physical measurement or actuation). See R10 closure evidence and R8 crosswalk for retained individual proof nodes and exact prior disposition.

## Audit and regression

Strict audit retains old pins and both fail-closed global obligations; R11 adds scope and simulation timing/freshness pinned suites and required bounded groups. A passing bounded group is not consumer closure. The original R10 full verification is historical; final exact executable results for this checkpoint follow below. Focused time/freshness run and defect reproduction are in `evidence/f02-b3-2-s3-r11/simulation-*.txt`. Initial scope-focused failures are retained and explained in the compatibility record. A first b61 final full run was intentionally interrupted when the simulation defects were reproduced; its partial output is retained as `interrupted-b61-*` and is not a full test result.

## Next actions

Independent reviewer/owner decide contract compatibility/versioning; preserve failing strict markers. Complete Rule4 simulation one family and actual carrier at a time, then irrigation, greenhouse, create, transition, ventilation and lifecycle independently in that order; reproduce defects before changes, commit each verified consumer, extend audit only with mandatory actual proofs, rerun all regressions at the final executable, and stop for independent review before any S4. Clean-host runtime reproducibility and physical commissioning remain separate. No new branch, PR, merge, later slice, physical actuation, persisted-record migration, scientific-artifact edits, or new controller/registry was performed.

## Exact executable final verification

Executed on `69798316159af541e19821d0ca4000629159539f`, Python 3.12.12 with Torch-first plugin, CPU/thread limits and distinct disposable SQLite DB per process. Commands, DB names, timings, warnings and exits are preserved in `evidence/f02-b3-2-s3-r11/final-*.txt`; the aggregate is `regression-summary.txt`. Evidence-only commit that follows does not change the executable.

| Selection | Result | Wall seconds | Exit |
|---|---:|---:|---:|
| Full `pytest -q tests tests_disease -ra --tb=short` | 6101 passed, 1 skipped, 1 warning (pytest 165.29s) | 170.162 | 0 |
| R11 scope + simulation | 70 passed, 1 warning | 5.668 | 0 |
| R10 policy alone | 173 passed, 1 warning | 7.380 | 0 |
| R10 / R9 / R8 / R7 / R6 | 393 / 63 / 146 / 144 / 958 passed, one warning each | 8.355 / 5.455 / 5.332 / 4.336 / 16.357 | 0 each |
| R5 / R4 / R3 / R2 | 67 / 30 / 145 / 370 passed, one warning each | 6.440 / 5.826 / 5.748 / 9.054 | 0 each |
| R1 independent / prior S3 | 91 / 129 passed, one warning each | 5.312 / 5.140 | 0 each |
| Irrigation/vent / boundaries and journeys | 297 / 239 passed, one warning each | 16.197 / 17.981 | 0 each |
| B3.1 / S1 / S2 | 497 / 563 / 299 passed; S1/S2 one warning each | 30.170 / 14.978 / 36.238 | 0 each |
| Historical nine / trusted-dose | 9 / 12 passed, one warning each | 13.889 / 4.515 | 0 each |
| Matrix generator `--check` | pass; pre-existing invalid-escape SyntaxWarnings | 0.129 | 0 |
| Strict completion audit | 2213 passed, one warning; proof collection pass, both global obligations unestablished | 35.590 | **1** |

The conditional skip is `tests_disease/test_integration_contracts.py:181` (Ultralytics installed; full cucumber model tested separately); warning is the existing Starlette/httpx test-client deprecation. Generator emits existing invalid-escape SyntaxWarnings. The audit sees all 528 historical assignments, zero generic and zero missing explicit-family descriptions; supported-path missing/ambiguous totals remain **UNESTABLISHED**, not zero. The R10 audit's individual policy label is pending review and does not override the reviewer's reopening or V4 compatibility gate.

## Integrity and isolation

Before/after: 26 scientific artifact hashes, six registry artifact digests, active/rollback, registry, Rule2, hardware inventory V2 and frozen V3/V4 checked unchanged (`baseline.txt`, `integrity-after.txt`). Runtime preflight and pip check pass, freeze SHA `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597` (`preflight-after.txt`); no runtime rebuild and no clean-host reproducibility claim. Original dirty checkout HEAD/status/diff/untracked fingerprints match baseline (`original-after.txt`); it was not modified. Each test process used a fresh disposable database. No output represents physical measurements or actuation authority.
