# F02-B3.2 S3-R3 — bounded safety corrections, NOT READY

Starting remote/local HEAD `113c180a3e060fad496a27840bb8d00130b5a60e`; prior executable `d5ccedcb3e17cc206f65d7e544feff20890bee8e` is an ancestor. Tested R3 executable `65eb931c6e286f1d726a919e04644923fd678b0d`. Subsequent closure commit changes evidence/progress only. This is NOT independent acceptance, physical authorization, merge permission, or authority to start S4.

## Resume and implementation

The isolated checkout and retained runtime were absent after the pause. A fresh isolated checkout of the same branch was created without changing the original dirty workspace. The existing host-specific `scripts/f02_b3_2_runtime/runtime.sh --build` was used with separate private build tools and unset runtime `PYTHONPATH`; source archive checks completed, the runtime was recovered, and the exact recorded local package inventory and `pip check` passed. The build process output was not retained as a complete log; `preflight-before.txt` and `preflight-after.txt` provide actual runtime/version/freeze checks, not an independently reproducible clean-host build. `M3-B-RUNTIME-EXCEPTION-001` remains open.

1. Cycle final catch classifies explicit caller errors as 422, missing history as existing 409, storage errors 503, and unexpected errors sanitized 500. Snapshot and ventilation-assessment branches distinguish `service_unavailable` and `internal_error`, never issue movement, and retain independent irrigation response. Direct vent HTTP errors now classify expected storage vs unexpected failures without echoing text.
2. Advisory weather keeps its permissive loader, while a shared strict trusted resolver distinguishes absent optional default from explicit missing/unreadable/malformed/ambiguous/invalid config. API, pump and vent lifecycle use it. Confirmed dose/state queries and authority-bearing pump transitions reject corrupt configuration rather than changing calendar authority. Tests cover UTC, New York non-UTC/DST, no-fallback and no mutation. Unexpected timezone defects are sanitized/internal; explicitly invalid input scope remains 422.
3. Persisted pump policy now validates its numerical fields with the existing `PumpSimulation._validated_limits`, resource identity, nonempty configuration identity, aware timestamps, and supported audit list/record shapes before authority. Empty legacy audit and nullable historically defaultable safety fields remain compatible. Corrupt present policy never falls back to first-operation defaults. Missing policy with existing simulation operations/cycles does not qualify as a genuine first operation; an existing operation cannot acknowledge/start/confirm without policy. Policy is validated before deadline reconciliation in transition. Tests cover fake invalid types/nonfinite/overflow and real SQLite negative/boundary cases, no state mutation, active cycle protection and existing valid updates.
4. Production advisory retains the protected Rule4 caller threshold contract; it is not an operation authorization. Simulation lifecycle separately recomputes with server policy and no physical command. Tests exercise low caller threshold against unsafe water, corrupted persisted policy, ignored state and no operation/accounting reset. This is a software simulation proof, not actual device interoperability.
5. Confirmed-dose HTTP reproduction on 24ec40b exposed an unrelated unexpected-store-error leak. This was fixed with narrow typed caller/conflict/storage/corruption boundaries: expected caller and idempotency conflict remain 422, storage/corrupt state 503, unexpected defects 500, sanitized. No change to confirmed event/day accounting or repair of historical records. `confirmed-dose-open-repro.*` retains the pre-fix reproduction; R3 tests validate the fixed HTTP boundary and a real corrupt persisted state.

## Requested dispositions

| Finding | Status | Evidence / limitation |
|---|---|---|
| S3_R3_F01_CYCLE_ERROR_CLASSIFICATION | IMPLEMENTED_AND_VERIFIED | Actual cycle/workflow HTTP RuntimeError/ValueError and PersistenceError/SQLite tests, explicit validation/409 checks and ventilation snapshot/assessment failure-kind checks in `tests/test_f02_b3_2_s3_r3.py`; no leaked synthetic private details or state mutation. |
| S3_R3_F02_TRUSTED_TIMEZONE | IMPLEMENTED_AND_VERIFIED | Shared strict resolver, malformed/unreadable/duplicate/invalid zones, default absent vs explicitly missing, valid UTC/non-UTC/DST, confirmed dose, pump start and vent dependent evaluation tests. Client offset never establishes trusted zone. |
| S3_R3_F03_PERSISTED_POLICY_VALIDATION | IMPLEMENTED_AND_VERIFIED | Shared range validation, SQLite and isolated malformed-value/audit tests, active-cycle and expired transition no-mutation checks; first operation remains available only for genuinely absent history. Existing nullable legacy fields and empty audit retained. |
| S3_R3_F04_LEGACY_THRESHOLD_AUTHORITY | IMPLEMENTED_AND_VERIFIED | R2 low-tank claim test plus R3 invalid-policy/active-cycle cases show representative real advisory/create boundaries do not issue physical command, create on unsafe water, or bypass server policy. Production advisory remains historically caller-influenced and is not authorization; later F03/G05 physical authority remains outside scope. |
| S3_R3_F05_FINITE_LEDGER | INCOMPLETE_WITH_REPRODUCTION | `finite-ledger-audit.txt` counts 528 S3 rows, **398** with generic validation or missing behavior, down from 425. Seven direct simulation dose rows and 20 weather rows are now family-specific, checked against actual validators and selected independent semantic mutations. The 398 others remain explicitly partial; generator and passing text audit cannot establish exact consumer/schema/alias completeness. |
| S3_R3_F06_FLOW_FLOAT_CONSUMER_CHAIN | INCOMPLETE_WITH_REPRODUCTION | Retained actual calculated 98→2, 100 modulus, four pulses, 200 pulses/L → 20 mL and 20 mL/min test at Rule4 and pump transition/create guards and distinct seven two-float states. B3.1 managed flow/quality/scope/profile tests pass. A joined test proving applicable calibration/profile mismatch and scope failure through actual S3 consumers and confirmed-accounting distinction is still absent; do not infer authorization from B3.1 values. |
| S3_R3_F07_SIX_JOURNEYS | INCOMPLETE_WITH_REPRODUCTION | Prior preplant control rejection, open-field ventilation N/A, greenhouse independent irrigation with unsafe position/weather and no mutation, isolation and error-classification suites pass. Complete evidence-aware integration proof of missing climate/disease alongside independently valid irrigation and all applicable six-journey accounting/operation non-effects has not been independently demonstrated. See actual test list in `tests/test_f02_b3_2_s3_r2.py` and `tests/test_f02_b3_2_s3_r3.py`. |

### Original individual S3 requirements

| Requirement | Final disposition | Reason |
|---|---|---|
| R01 field families | INCOMPLETE_WITH_REPRODUCTION | Exact full mapping/category family proof is not complete; 398 generic S3 rows in `finite-ledger-audit.txt`. |
| R02 Rule4 simulation | INCOMPLETE_WITH_REPRODUCTION | Seven direct dose descriptions now independently checked, but 43 direct simulation rows remain generic; inspect audit. |
| R03 water source and workflow | INCOMPLETE_WITH_REPRODUCTION | R2 unit/category and five actual boundary guards, and R3 authority fixes pass; 46 irrigation and 10 water-source generic rows remain. |
| R04 moisture, flow and two switches | INCOMPLETE_WITH_REPRODUCTION | Required real consumer-chain profile/scope and accounting proof remains incomplete as F06. |
| R05 vent controller | INCOMPLETE_WITH_REPRODUCTION | Weather details improved and negative mutations checked; 124 ventilation rows remain generic. |
| R06 weather and vent state | INCOMPLETE_WITH_REPRODUCTION | Shared strict timezone and actual lifecycle guards pass; 51 vent lifecycle rows remain generic and complete fault/history semantics remain unverified. |
| R07 finite ledger/oracle | INCOMPLETE_WITH_REPRODUCTION | 398 generic rows and partial dispositions, `finite-ledger-audit.py`; selected family/category/mapping/validation/missing mutations pass but full independent oracle is unfinished. |
| R08 six journeys | INCOMPLETE_WITH_REPRODUCTION | Required full evidence-aware integration proof remains incomplete as F07. |

Preplant ventilation is NOT_APPLICABLE_WITH_REASON in the four preplant journeys; greenhouse ventilation is NOT_APPLICABLE_WITH_REASON in open-field monitoring. These are function applicability statements, not whole-journey completion. Uncommissioned hardware is not used to manufacture measurements or authorize physical actions.

## Exact open blockers and next work

- The existing finite matrix remains explicitly `PARTIAL_PENDING_INDEPENDENT_REVIEW`: 398 generic rows. Current generator still assigns generic descriptions in `s3alias`; `finite-ledger-audit.py` prints the per-consumer counts. Derive each remaining reusable family from actual consumer validation, independently enumerate actual paths/metadata, add mapping/category/binding/ambiguity/validation mutations, and verify no false scope or authority claims. Do not promote rows based on a text count alone.
- Reuse accepted B3.1 reference/context tests and actual S3 consumers to join the remaining profile/scope/quality/rollover-to-consumer and planned/delivered/confirmed accounting assertions. Do not coerce typed synthetic evidence or fabricate tank percentage.
- Complete the evidence-aware six-journey tests for the applicable missing/unavailable climate/disease and independent irrigation combinations, including no operation or authoritative accounting side effects, then rerun final committed verification. Existing green tests do not replace the missing integration proof.

No claim of a physical bypass or physical operation is made. Reported gaps above are specific required verification work, not hypothetical arbitrary future inputs. Historical R2 reproduction scripts/outputs are preserved; confirmed-dose repro documents a pre-fix case, not the final behavior.

## Committed executable verification

All final selections ran sequentially at `65eb931c6e286f1d726a919e04644923fd678b0d` with a fresh disposable `mktemp -d` SQLite database per invocation. Exact commands, summaries, per-process DBs, wall time and exit codes are in `evidence/f02-b3-2-s3-r3/*.txt`. Runtime settings: `LD_LIBRARY_PATH=/home/user/.cache/agrisence-b32/deps/lib:/home/user/.cache/agrisence-b32/deps/lib64`, `PYTHONPATH=/home/user/.cache/agrisence-b32/pytest-plugin:$PWD`, `PYTEST_PLUGINS=cp06_torch_first`, `YOLO_AUTOINSTALL=False`, `CUDA_VISIBLE_DEVICES=-1`, `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `TF_NUM_INTRAOP_THREADS=1`, `TF_NUM_INTEROP_THREADS=1`, `TF_CPP_MIN_LOG_LEVEL=2`. Generator emits existing regex SyntaxWarnings. Pytest's one warning is the existing Starlette/httpx deprecation.

| Selection | Result | Wall seconds | Exit |
|---|---|---:|---:|
| Generator --check | passed; existing SyntaxWarnings | 0.142 | 0 |
| Historical independent ledger audit | passed; 398 generic rows remain | 0.536 | 0 |
| S3-R3 new tests, including selected independent mutations | 145 passed, 1 warning | 5.260 | 0 |
| S3-R2 | 370 passed, 1 warning | 8.462 | 0 |
| Prior independent selection | 91 passed, 1 warning | 4.934 | 0 |
| Prior S3 | 129 passed, 1 warning | 4.876 | 0 |
| Irrigation/ventilation | 297 passed, 1 warning | 14.905 | 0 |
| Actual boundaries/journeys | 239 passed, 1 warning | 15.864 | 0 |
| B3.1 | 497 passed | 27.704 | 0 |
| S1 | 563 passed, 1 warning | 14.387 | 0 |
| S2 | 299 passed, 1 warning | 35.246 | 0 |
| Historical nine | 9 passed, 1 warning | 12.430 | 0 |
| Trusted dose | 12 passed, 1 warning | 4.129 | 0 |
| Full `tests tests_disease -ra --tb=short` | 4230 passed, 1 skipped, 1 warning; pytest 128.02 s | 132.330 | 0 |

The conditional full-suite skip is `tests_disease/test_integration_contracts.py:181` (Ultralytics installed; full cucumber model tested separately). A prior full run at `681fae0` failed 1 test (4224 passed, 1 skipped, 1 warning): GET irrigation-state blank farm was incorrectly 503 after strict timezone lookup. Raw results remain in `failed-681fae0/`; the existing input validator was moved ahead of the lookup, and the unchanged regression was rerun. Earlier exploratory/interruptions, including a `pytest` collection error due to oversized parameter ID and a nonexistent test filename, remain in `exploratory.txt` and `interrupted-*`; they are not final results. Where interrupted folders contain old stale files, the explicit executable SHA and exit/absence in each file are authoritative; do not treat missing or interrupted outcomes as a pass.

## Integrity and scope

Before/after preflight: Python 3.12.12, pip check clean, exact freeze SHA `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`. Before/after `integrity-*.txt`: 26 scientific artifact hashes and six registered artifact digests match; active and rollback selections unchanged. Registry SHA `f3e2ebe7ea5e1e6d58ebfa6b4df7a07373480fc124594815f32f9635026c891b`; Rule2 `594dbeba6ebc4591616bb15a271072e49c38e413b2cf907fbfba7219f78c565b`; inventory V2 `8c6f3c2cca60cfd2dd66f3256aa98483d47b589431913b806a5c55bcc997adbf`; V3 `46d4a1d43b287cdccc4666c593e61b896f5786874a1e6f1297a25e4a8cec3cdc`; V4 `61d2ec028e679c510829ae94fa23d1e3908950b1aa62ece0f74900b754b1309d`. Original dirty checkout HEAD, status, binary-diff and untracked-content hashes match before/after. S1/S2 ledger sections, existing alias set and selections unchanged; no scientific artifacts re-pinned. V4 MOD-01–12 and roadmap preserved, not claimed completed. Flutter and Embedded remain external; no duplicate clients/firmware or physical actuator implemented. S2 remains owner-accepted bounded software compatibility; F02 B3.2 pending S4/S5, B4 not started. No PR or merge.
