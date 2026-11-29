# F02-B3.2 S3-R1 — bounded partial completion and remaining blockers

**Disposition: S3 NOT READY.** This document does not supersede or erase historical S3 NOT READY evidence. Starting authorization baseline `753951b3e0e8a37f218df8eed572a4a9a12426a0`. Tested executable `b050c952dda0494306aa88779827f179a632675b`; its parent executable checkpoint is `a015d66a0c51a9b63dd8077ce012fb9d51da5d5a`. Evidence-only commit follows these executables. S2 is owner-accepted bounded software compatibility, not physical approval. S4 is pending independent review/authorization, not started; S5 and B4 are not started. This is not authorization to merge or actuate.

## Partial work

The earlier six reproduced missing mappings now resolve to semantic features. S3 expanded the existing diagnostic matrix and guards for Rule4 simulation signature, structured water sources, independent workflow irrigation, greenhouse backend request, pump create/transition, vent controller and selected vent create/start/confirm calls. The generator retains its partial/non-authority declaration. Actual signature parameters, nested families, metadata, ambiguity and mutations are independently probed by `tests/test_f02_b3_2_s3_r1.py`; the matrix is not used as the sole expected oracle. It checks both directions for the ledger rows it knows, but this does **not** prove it includes all actual families and entry points. Rule4's existing digest-verified active callable and positional binding remain intact. Scalar behavior is not evidence of eligibility or authorization; typed B3.1 objects are not converted into eligible scalars.

`%VWC` versus fraction equivalence is exercised in simulation, and separately two-switch reference outcomes do not imply percentage or authority. Tests distinguish typed pulses, rate and volume at the simulation consumer, plus separate B3.1 math/counter reference suites. This is **not yet** a complete actual-consumer integration proof for calibrated pulses, counter resets, rollover, delivery accounting and all metadata. Single-float water-source availability is not two-float level or continuous percentage. The greenhouse pinned Rule4 comparison and scientific rules/artifacts are unchanged. Vent weather, forecast, reported state, projection, policy, time and scope mappings were expanded; commands remain distinct from confirmed feedback. No physical movement or pump command was enabled.

A narrowly typed workflow input error was introduced so an unexpected `ValueError` thrown directly by `_independent_rule4` is not mislabelled as a missing irrigation block at `_result`; a test exercises this. This does not address broad exception handlers deeper in that function (see blocker 3), and the HTTP endpoint still has its existing `ValueError` to 422 mapping. Existing production accounting and policy logic were not redesigned. Source inspection found the existing production `prod_low_tank_pct` path uses a caller claim despite a nearby server-governed comment; this work does not claim that discrepancy was corrected or that caller claims confer authority.

## Requirement dispositions

The following apply to the **whole** obligation, not to every useful partial test. `INCOMPLETE_WITH_REPRODUCTION` is intentional and prevents READY.

| Obligation | Disposition | Remaining work / evidence |
|---|---|---|
| S3-R01 field families | INCOMPLETE_WITH_REPRODUCTION | Repro 1 and 2 below: actual lifecycle path absent and a reading-unit category is incorrect. Full consumer-derived family/category/unit/alias proof remains open. |
| S3-R02 Rule4 simulation | INCOMPLETE_WITH_REPRODUCTION | All 20 actual argument roots and representative nested evidence are exercised; complete independent profile/nested field and per-boundary semantic/mutation coverage remains unproven. The finite oracle's limits are reproducible in `tests/test_f02_b3_2_s3_r1.py::expected` and its two-direction check. |
| S3-R03 water source and workflow | INCOMPLETE_WITH_REPRODUCTION | Tank, single float, network/alternative and persisted-state paths have guard/regression coverage; unit categorization repro 2 and unexpected-error repro 3 remain. Full authoritative-accounting/non-mutation and all aliases proof remains open. |
| S3-R04 moisture, flow and two switches | INCOMPLETE_WITH_REPRODUCTION | The named B3.1 and new S3 tests demonstrate individual math and rejection, but do not establish a single end-to-end calibrated-pulse/reset/rollover-to-actual-consumer and configured/rate/delivered/confirmed test chain. Reproduce absence by inspecting `tests/test_f02_b3_2_s3_r1.py` flow tests and `tests/test_f02_b3_1_sensor_math.py`. |
| S3-R05 24-parameter vent controller | INCOMPLETE_WITH_REPRODUCTION | All 24 argument roots and selected Reading, Result, profile, policy, projection and weather nested fields are exercised; exact full schema/metadata/semantic category and negative-case coverage is not independently proven. Repro 1 is also a related lifecycle boundary gap. |
| S3-R06 weather and vent state | INCOMPLETE_WITH_REPRODUCTION | Existing A/B and controller/lifecycle suites pass; initialization evidence is not guarded or semantically mapped as repro 1 shows. Complete fault/history/reconciliation evidence across boundaries remains unproven. |
| S3-R07 independent finite ledger | INCOMPLETE_WITH_REPRODUCTION | Bidirectional expected rows and selected family/alias/category/ambiguity/positional mutations exist, but repros 1–2 demonstrate missing family and incorrect category beyond the oracle. Contract validation/missing descriptions remain generic; metadata mutations and all dynamic grammar families are not independently proven. |
| S3-R08 six journeys | INCOMPLETE_WITH_REPRODUCTION | Four preplant paths test rejection of control requests, no-control normal path and independent-irrigation spy; existing six-journey, workflow vent and isolation suites pass. They are not a complete independent, evidence-aware six-journey proof, and repro 3 demonstrates an unexpected internal error can still be reported as insufficient input. |

Not applicable with reason: vent control is not evaluated during any of the four preplanting journeys, and ventilation is not applicable to open-field monitoring. Absent commissioning does not itself block software compatibility when explicit unavailability is proven; it is not evidence of authorization. Here, supported software-boundary/diagnostic gaps and unproven requirements do block S3. Unknown or unrelated paths must remain unmapped; no exhaustive unmapped count or ambiguity-free global claim is warranted. The tests detect a selected injected ambiguous mapping, not all possible mappings.

## Exact remaining software reproductions

`docs/M3/evidence/f02-b3-2-s3-r1/open-blockers.py` and captured `open-blockers.txt` reproduce these on the tested executable; they use synthetic fixtures and disposable stores:

1. `vent_lifecycle:initialization_evidence.provenance` resolves to `vent_lifecycle.unmapped_input`; actual `VentSimulation.initialize_state` raises its generic `VentSimulationError` on typed provenance rather than `EvidenceNotEligible` retaining the original typed object and its semantic feature. This rejects the input but does not satisfy the S3 typed diagnostic/complete boundary contract. The boundary currently has no S3 initialization guard.
2. The ledger contract `s3.water_tank_level_pct_unit` reports `device_declaration` rather than reading metadata, although it is the unit of a continuous tank-level reading. Other water-source metadata classifications require a separate audit; do not assume a single-row correction establishes full semantic coverage.
3. Patch `PumpSimulation.project_simulation_state` to raise `RuntimeError('reproduced unexpected programming error')`, then call `_independent_rule4` with the fixture in the script. Its broad handler returns `insufficient_data`, reason `Simulation ledger unavailable: reproduced unexpected programming error`, and `pump_command_sent=False`. This is fail-closed for execution but masks a programming failure as input unavailability; the shallow `_result` exception test does not cover it. Similar broad handlers for trusted time, effective policy and production persistence require diagnosis without weakening existing safety/authority/accounting policy.

Reproduction command in backend root, after applying the recorded local runtime environment: `PYTHONPATH=/home/user/.cache/agrisence-b32/pytest-plugin:$PWD:tests /home/user/.cache/agrisence-b32/venv/bin/python docs/M3/evidence/f02-b3-2-s3-r1/open-blockers.py`. The script's monkeypatch is process-local; no protected file, production database or physical system is modified. The reproduction log includes stderr warning and exit status.

## Committed-executable regression

Raw logs, full exact commands, unique disposable database paths, pytest summaries, warnings, exit codes and shell wall times are in `docs/M3/evidence/f02-b3-2-s3-r1/`. Each tests the executable SHA above, not the subsequent evidence-only commit. Environment: CPython 3.12.12; `LD_LIBRARY_PATH=/home/user/.cache/agrisence-b32/deps/lib:/home/user/.cache/agrisence-b32/deps/lib64`, `PYTHONPATH=/home/user/.cache/agrisence-b32/pytest-plugin:$PWD`, `PYTEST_PLUGINS=cp06_torch_first`, `YOLO_AUTOINSTALL=False`, `CUDA_VISIBLE_DEVICES=-1`, `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `TF_NUM_INTRAOP_THREADS=1`, `TF_NUM_INTEROP_THREADS=1`, `TF_CPP_MIN_LOG_LEVEL=2`; separate `mktemp -d` SQLite per run. Sequential runs avoided DB collisions. Generator emits Python SyntaxWarnings for existing regex literal escapes, but check exits 0.

| Selection | Result | pytest / wall seconds | Exit |
|---|---|---:|---:|
| Generator `--check` | passed, SyntaxWarnings recorded | — / 0.099 | 0 |
| Independent S3-R1 + matrix | 91 passed, 1 warning | 2.49 / 6.390 | 0 |
| Previous S1 | 563 passed, 1 warning | 12.92 / 16.897 | 0 |
| Previous S2 | 299 passed, 1 warning | 40.68 / 45.472 | 0 |
| Previous S3 | 129 passed, 1 warning | 2.26 / 6.011 | 0 |
| Historical nine | 9 passed, 1 warning | 9.46 / 14.297 | 0 |
| Trusted-dose | 12 passed, 1 warning | 0.95 / 4.876 | 0 |
| Previous irrigation/vent | 297 passed, 1 warning | 12.90 / 17.729 | 0 |
| B3.1 math, partial guards, dispatch and integration | 497 passed | 28.89 / 32.801 | 0 |
| Actual water/pump/vent/workflow/six-journey boundaries | 239 passed, 1 warning | 12.85 / 17.700 | 0 |
| Full `tests tests_disease -ra --tb=short` | 3715 passed, 1 skipped, 1 warning | 137.01 / 142.618 | 0 |

The conditional skip is the existing missing-Ultralytics test when Ultralytics is installed; the pytest warning is the existing Starlette/httpx deprecation. See `exploratory-failure.txt` for an honest record of the four exploratory test-assumption failures, corrected before the committed-state runs; full raw output of that exploratory failure was not retained. Earlier focused exploratory passes: 139, 394, 188, 124, 127 and 238; they are not substitutes for committed-state logs. Full regression passing does not prove S3 completion or hardware validity.

## Integrity and runtime

Retained local runtime preflight and pip check passed; freeze SHA `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`. The historical local reconstruction caveat remains: initial build preflight failed from build-tool `PYTHONPATH` contamination, subsequently cleared; clean-host portability and `M3-B-RUNTIME-EXCEPTION-001` remain open. `science.txt` verifies all 26 protected scientific artifact hashes; `core.txt` verifies all six registry artifact digests and active/previous selections. Registry, downstream Rule2, inventory V2, V3 and V4 match their prior hashes in `protected.txt`; V4 `61d2ec028e679c510829ae94fa23d1e3908950b1aa62ece0f74900b754b1309d`. Original workspace HEAD, status, binary diff and untracked-content fingerprints match prior evidence, recorded in `original.txt`. Generator check and `git diff --check` passed. No protected rules, thresholds, models, registry, inventory or V3/V4 edits; no Flutter/firmware source replacement, claims of interoperability, hardware additions, physical command, PR or merge.

## Next bounded action

Resolve and independently test the three concrete defects without changing trusted production safety/accounting/time policy, expand the ledger and independent oracle from actual consumers and schemas, implement the missing typed/math/error and six-journey evidence, and rerun all required committed-executable regressions. If safe error classification requires a policy decision or cannot distinguish expected storage failures from defects without changing safety semantics, explicitly retain it as blocked. Only after all S3-R1 obligations pass may S3 be proposed READY for **independent** review. Later S4/S5/B4 and downstream roadmap work require separate authorization.
