# F02-B3.2 S3-R2 — partial implementation, NOT READY

Executable tested: `d5ccedcb3e17cc206f65d7e544feff20890bee8e`, based on S3-R1 evidence `9018e368f679f62f0f5e75658d671d79fb834b67`. This is a partial outcome, **not** independent acceptance, physical authorization, merge authorization, or permission to start S4. Evidence and historical reproduction remain intact. The evidence commit after the executable changes only documentation/evidence.

## Requested finding dispositions

| Finding | Disposition | Evidence and remaining limitation |
|---|---|---|
| S3_R2_F01 — vent initialization / lifecycle | IMPLEMENTED_AND_VERIFIED (bounded reproduced defect) | Typed initialization fields retain their compatibility decision, before state mutation; A/B and reconciliation tests and all transcribed lifecycle method arguments are probed. `test_initialization_typed_evidence_rejected_before_mutation_and_reconciliation`, `test_each_lifecycle_parameter_rejects_typed_without_db_access`. This is not independent proof of every nested semantic field. |
| S3_R2_F02 — water source / unit and semantics | IMPLEMENTED_AND_VERIFIED (bounded reproduced unit defect) | Tank reading unit now classified as reading metadata, plus distinct quality/source and float/network/alternative semantics; 19 source fields × five actual boundaries reject typed evidence preserving identity/category and database state. The exact per-path ledger is still incomplete. |
| S3_R2_F03 — projection internal error | IMPLEMENTED_AND_VERIFIED (bounded reproduced defect) | Expected service/storage errors yield sanitized explicit unavailable; injected RuntimeError and ValueError in timezone/projection/policy/production and route return sanitized internal 500; original projection reproduction fixed. Corrupt production state is unavailable rather than empty. **Whole API classification is not closed**, see cycle reproduction below. |
| S3_R2_F04 — caller low-tank authority | INCOMPLETE_WITH_REPRODUCTION | Production advisory deliberately still passes caller `low_tank_pct` to pinned Rule4 (`prod_low_tank_pct`); it can affect that recommendation. Simulation resolves persisted/default policy and reports conflicting claims ignored; lifecycle recomputes and does not accept advisory as authority. `test_low_tank_claim_never_bypasses_lifecycle_policy_or_creates_operation` verifies a low water case and no mutation/command, but invalid persisted policy reproduction below prevents a full fail-closed authority claim. No physical command path is authorized. |
| S3_FLOW_FLOAT_CONSUMER_CHAIN | INCOMPLETE_WITH_REPRODUCTION | `test_real_calibrated_counter_to_s3_consumers_never_becomes_delivery` uses 98→2, modulus 100, confirmed wrap and 200 pulses/L: 4 pulses, 20 mL and 20 mL/min; typed results are rejected, identity preserved, by actual Rule4 flow, pump configuration and delivery transition consumers without mutation. Reset, boot change, bad interval/calibration/quality are exercised. `test_actual_two_float_result_is_never_continuous_tank_or_authority` covers distinct discrete states, contradiction, missing/fault/uncommissioned; no conversion to percentage. Missing: an independently complete end-to-end proof of every supported rollover/reset/quality case at every actual S3 consumer and of measurement vs planned, delivered and confirmed accounting. |
| S3_FINITE_LEDGER | INCOMPLETE_WITH_REPRODUCTION | Existing ledger extended, not replaced: 528 S3 rows; `ledger-audit.py` reports 425 with generic validation or missing behavior, including `dose.wait_s` and `weather_safety.hazard_state`. All remain `PARTIAL_PENDING_INDEPENDENT_REVIEW`. Tests independently transcribe lifecycle signatures and mutate selected real consumer mappings, but cannot establish all rows' exact validation, missing behavior, authority, alias and semantic coverage. No unrestricted wildcard aliases added; 0 aliases removed. |
| S3_SIX_JOURNEYS | INCOMPLETE_WITH_REPRODUCTION | Four preplant paths have control-request rejection and independent irrigation/no-control tests; open-field monitoring irrigation and unsafe water and greenhouse monitoring unsafe weather/position + independent irrigation tests preserve read-only state. Existing journey and isolation suites pass, but full independently asserted combinations for all journeys including unavailable climate/disease and no accounting/operations side effects are not proven. `open-supported-boundary.txt` shows a greenhouse-cycle internal-error failure. |

## Individual S3 obligations

| Requirement | Disposition | Reproducible reason |
|---|---|---|
| R01 field families | INCOMPLETE_WITH_REPRODUCTION | Vent and water defects fixed, numeric weather diagnostics corrected to measurements with m/s and mm; `ledger-audit.txt` still reports 425 generic rows and incomplete full field-family proof. |
| R02 Rule4 simulation | INCOMPLETE_WITH_REPRODUCTION | Signature and selected real typed paths covered; `dose.wait_s` ledger example is still generic and full validation/mutation proof is absent. |
| R03 water source and workflow | INCOMPLETE_WITH_REPRODUCTION | Five actual water-source boundaries exercised; greenhouse cycle unexpected state-read error is exposed as 422 with exception text (`open-supported-boundary.txt`), and authority blockers below remain. |
| R04 moisture, flow, switches | INCOMPLETE_WITH_REPRODUCTION | Actual calculated-flow and two-switch tests above improve coverage, but do not prove every supported consumer/accounting chain. |
| R05 vent controller | INCOMPLETE_WITH_REPRODUCTION | 24 argument roots and selected metadata/mutation tests are covered; `weather_safety.hazard_state` row is still generic, so complete schema/negative semantics not established. |
| R06 weather and vent state | INCOMPLETE_WITH_REPRODUCTION | Lifecycle arguments and both lanes are tested; full fault/history/reconciliation/path-level proof and descriptions remain incomplete. |
| R07 finite ledger | INCOMPLETE_WITH_REPRODUCTION | 425/528 generic descriptions and partial review status, executable `ledger-audit.py`; broad bidirectional completeness has not been independently established. |
| R08 six journeys | INCOMPLETE_WITH_REPRODUCTION | Journey tests are partial as above; supported greenhouse error path reproduces a violation. |

Applicability: four preplant journeys (open-field/greenhouse × recommend crop/plant selected) do not evaluate vent movement; open-field monitoring does not apply greenhouse ventilation. These are NOT_APPLICABLE_WITH_REASON for that vent function, not claims that the entire journey is complete. Greenhouse monitoring ventilation and independent irrigation apply. Simulation-only results and any local eligibility are not physical commands or verified hardware safety.

## Exact remaining blockers

1. `open-supported-boundary.py` injects a `RuntimeError('synthetic-secret /private/database/path')` from `store.get_irrigation_state` into a ready greenhouse cycle. On tested SHA, `/api/v1/cycle` returns HTTP 422 and echoes the synthetic private string. The `run_cycle` final broad `except Exception` is still a client-error classifier; `_cycle_ventilation` and snapshot catches also intentionally maintain branch independence but have not been fully classified for unexpected failures. Predictor exceptions were narrowly fixed and tested at both cycle/workflow boundaries; this separate injection remains open. No actual credentials or production data are in the synthetic repro.
2. `authority-open-blockers.py`: malformed farm-location JSON leads `load_farm_locations` to `{}`, `_trusted_farm_timezone` to `None`, and pump `_timezone` falls back to `store.trusted_tz`. Missing config versus broken trusted config and the correct fail-closed policy need an explicit authority decision; no new timezone policy was invented. Unexpected exceptions thrown outward by the loader are separately sanitized/internal as tested.
3. Same script supplies a synthetic persisted row with negative limits, flow, percentage and wait; `resolve_effective_policy` returns it as `persisted` after `float()` without range validation. This demonstrates invalid persisted numerical values are accepted at resolution, not that a physical pump executed or that every negative value can pass every downstream gate. Authoritative corrupt-state semantics/ranges and migration consequences need a verified correction before claiming policy safety.
4. The finite ledger and six-journey/flow evidence gaps above remain, regardless of green regression. Complete them using the existing matrix and independently derived exact consumer oracles; do not turn generic text into a false completed claim.

## Committed regression

Raw logs and exact commands/DB paths are in `evidence/f02-b3-2-s3-r2/`. All selections below ran sequentially at the executable SHA above, with fresh per-process `mktemp -d` SQLite paths, Python 3.12.12 and environment: `LD_LIBRARY_PATH=/home/user/.cache/agrisence-b32/deps/lib:/home/user/.cache/agrisence-b32/deps/lib64`, `PYTHONPATH=/home/user/.cache/agrisence-b32/pytest-plugin:$PWD`, `PYTEST_PLUGINS=cp06_torch_first`, `YOLO_AUTOINSTALL=False`, `CUDA_VISIBLE_DEVICES=-1`, `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `TF_NUM_INTRAOP_THREADS=1`, `TF_NUM_INTEROP_THREADS=1`, `TF_CPP_MIN_LOG_LEVEL=2`. No cross-run shared DB. Exact timing and warnings in raw logs.

| Selection | Result | wall seconds | exit |
|---|---|---:|---:|
| Generator --check | pass, existing regex SyntaxWarnings | 0.157 | 0 |
| S3-R2 new tests | 370 passed, 1 warning | 10.033 | 0 |
| independent R1 | 91 passed, 1 warning | 6.403 | 0 |
| prior S3 | 129 passed, 1 warning | 6.120 | 0 |
| irrigation/vent | 297 passed, 1 warning | 17.603 | 0 |
| boundaries/journeys | 239 passed, 1 warning | 17.584 | 0 |
| B3.1 | 497 passed | 31.185 | 0 |
| S1 | 563 passed, 1 warning | 18.303 | 0 |
| S2 | 299 passed, 1 warning | 43.603 | 0 |
| historical nine | 9 passed, 1 warning | 14.915 | 0 |
| trusted dose | 12 passed, 1 warning | 5.064 | 0 |
| full `tests tests_disease -ra --tb=short` | 4085 passed, 1 skipped, 1 warning; pytest 149.97 s | 155.472 | 0 |

The skip is `tests_disease/test_integration_contracts.py:181` (Ultralytics installed; full cucumber model tested separately). The pytest warning is Starlette/httpx deprecation. `exploratory-failure.txt` and `interrupted-*` preserve failed exploratory and interrupted prior checkpoints; they are not final results. `climate-reproduction-before.txt` records four failures on 73974bb before the narrow prediction fix. Regressions do not establish completeness or safety approval.

## Integrity

`preflight-before.txt` and `preflight-after.txt` pass with pip check clean and freeze SHA `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`. The historical clean-host runtime exception remains open; local preflight does not prove portability. `integrity-before.txt`/`integrity-after.txt` record 26 scientific artifact checks and all six registered digests matching, active/previous rule selections preserved. Registry SHA `f3e2ebe7ea5e1e6d58ebfa6b4df7a07373480fc124594815f32f9635026c891b`; downstream Rule2 `594dbeba6ebc4591616bb15a271072e49c38e413b2cf907fbfba7219f78c565b`; inventory `8c6f3c2cca60cfd2dd66f3256aa98483d47b589431913b806a5c55bcc997adbf`; V3 `46d4a1d43b287cdccc4666c593e61b896f5786874a1e6f1297a25e4a8cec3cdc`; V4 `61d2ec028e679c510829ae94fa23d1e3908950b1aa62ece0f74900b754b1309d`. Original dirty checkout HEAD, status, binary diff and untracked fingerprints unchanged (`original-before.txt`, `original-after.txt`). S1/S2 sections and existing aliases checked in `ledger-audit.txt`. V3/V4, MOD-01–12, inventory and scientific artifacts are not modified or re-pinned. No hardware, client replacement, PR, merge or actuation is authorized. F02 B3.2 remains pending S4/S5; B4 not started.
