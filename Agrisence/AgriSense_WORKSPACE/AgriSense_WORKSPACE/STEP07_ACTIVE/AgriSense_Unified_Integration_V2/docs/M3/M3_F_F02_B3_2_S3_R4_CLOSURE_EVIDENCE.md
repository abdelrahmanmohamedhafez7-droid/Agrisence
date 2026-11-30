# F02-B3.2 S3-R4 — partial, NOT READY

Starting branch HEAD `4dbf5ab86d1b4b9f8c98be8fa28b3b4b7dfb6678`; tested executable `19a745caf143d32902f68ece7720325324782cc9`. Prior tested executable `65eb931c6e286f1d726a919e04644923fd678b0d` remains an ancestor. This report is a bounded progress record, not independent acceptance or authorization for S4 or physical actuation.

## Finite contract inventory and audit

The existing generator and matrix were extended, not replaced. The R4 water-source container family defines seven actual resolver root/branch contracts across the five existing consumer path roots (35 rows). Container/discriminator values are non-measurement context; nested continuous values and discrete switch metadata remain separately classified. Source declarations do not authorize physical action. Resolver-selected branch objects and exact-one tank mode are checked by `services.water_source.resolve_water_source`; caller-specific water-level alternatives and lifecycle server policy remain distinct. The already-audited R3 direct simulation dose family (seven fields) and ventilation weather family (ten fields for each of two consumers) remain unchanged, as do existing water-source nested-field semantics and initialization evidence. Remaining generic rows have **not** been relabeled to make the count look complete.

| Consumer | Total rows | Generic validation or missing behavior |
|---|---:|---:|
| ventilation | 134 | 124 |
| vent_lifecycle | 64 | 51 |
| pump_create | 70 | 44 |
| irrigation | 65 | 39 |
| rule4_simulation | 69 | 36 |
| greenhouse_request | 37 | 37 |
| pump_transition | 50 | 24 |
| water_source | 29 | 3 |
| pump_policy | 10 | 5 |
| **Total** | **528** | **363** |

`finite-ledger-audit.py/.txt` verifies an independently transcribed 5 × 7 water-source container cross-product against the generated rows, semantic category and exact alias; `test_water_container_oracle_detects_mutations` checks removal, family/category/feature errors and missing/duplicate aliases. Real missing/ambiguous water specifications are tested against the actual resolver; the R2 `test_actual_water_source_boundaries_preserve_typed_identity` covers representative nested typed metadata at the actual boundaries. Unknown unrelated container paths remain unmapped. This is a **partial independent oracle**, not proof that every supported family is mapped or ambiguity-free. Counts of supported unmapped or ambiguous families outside the checked set are **not established**. The full family inventory, exact remaining validation/missing behavior, signatures, dynamic grammar and actual-to-expected coverage across all nine consumers remain open. S1/S2 data, aliases and dynamic profile grammar were not intentionally altered.

## Managed flow, switches and accounting

`tests/test_f02_b3_2_s3_r4.py::test_managed_flow_to_actual_s3_boundaries_and_trusted_accounting` uses the accepted managed context and pinned synthetic profile/run fixture: 98→2, modulus 100, one confirmed wrap, four pulses, 200 pulses/L and a 60-second interval yield 20 mL and 20 mL/min. The actual `SimulationEvidence` objects and identity are preserved at registered Rule4 adapter, Rule4 simulation, independent workflow, direct backend, pump create, and pump confirm transition. They are refused by scalar-only boundaries without actuation or database writes; the synthetic calculation is not a physical or confirmed delivery. An independently submitted authenticated trusted-dose event records 120 mL, replay remains one event/120 mL, and conflicting duplicate and unauthenticated request do not mutate the store. This tests the trusted path separately and does not promote the reference value into it.

`test_managed_counter_rejections_leave_accounting_unchanged` proves no output/accounting change for bad quality, wrong observed wrap, wrong interval and boot change. `test_managed_switch_diagnostic_cannot_become_tank_level` passes actual managed uncommissioned two-switch diagnostic to simulation and pump create/start boundaries, preserving identity, with no percentage fabrication and no store mutation. Existing B3.1 tests separately prove policy/profile pin, source/scope, reset and reference-run failures, and S3-R2 covers the float truth table. **Remaining B blocker:** an integrated case joining wrong calibration/profile or source/scope rejection with the S3/accounting store in the same test has not been added; separately passing B3.1 and S3 tests is not that joined proof. Planned/simulation confirmation paths retain their existing separately tested semantics; there is no physical authorization.

## Six-journey crosswalk

| Journey | Actual route and obligation | Executable evidence |
|---|---|---|
| J1 open field selected crop | preplant, requested monitoring control rejected; no vent or durable writes | `test_preplant_journey_control_rejection_and_evaluation_are_durable_read_only`; `test_open_field_plant_selected_crop_contract` |
| J2 open field recommendation | same preplant non-control/no-write obligations | same parameterized R4 test; `test_open_field_recommend_crop_contract` |
| J3 open field monitoring | qualified independent irrigation, no greenhouse vent, disease unavailable or absent, unqualified input unavailable; no commands/writes | R4 `test_disease_component_unavailable_preserves_independent_monitoring`, `test_unqualified_monitoring_irrigation_unavailable_without_mutation`; R2 `test_open_field_monitoring_independent_irrigation_unsafe_water_and_no_mutation` |
| J4 greenhouse selected crop | preplant, requested control rejected; no vent or durable writes | R4 parameterized preplant test; `test_greenhouse_plant_selected_crop_contract` |
| J5 greenhouse recommendation | same preplant non-control/no-write obligations | R4 parameterized preplant test; `test_greenhouse_recommend_crop_contract` |
| J6 greenhouse monitoring | independent irrigation and assessment despite disease unavailable; climate missing independently; unsafe/unknown vent, A/B isolation, no writes | R4 disease and `test_missing_climate_model_preserves_independent_irrigation`; R2 `test_greenhouse_monitoring_unsafe_vent_is_independent_and_read_only`; `test_group_partial_failure_and_override_remain_independent`; R4 unqualified test |

All R4 evaluate-only checks compare full SQLite table snapshots, not just response flags. Disease unavailability is injected at the disease-component seam on actual multipart monitor, with orchestration untouched. Climate model unavailability is injected at the crop router seam; expected status is explicit unavailability and unrelated irrigation remains evaluated. Existing R2 unexpected climate/irrigation error tests verify sanitized internal failures; weather and unknown position cannot authorize movement; A/B behavior is independently tested. Preplant vent and open-field greenhouse vent are NOT_APPLICABLE_WITH_REASON. These tests do not claim successful predictions without inputs.

## Individual R01–R08 dispositions

| Requirement | Supported obligation / behavior and family | Evidence | Disposition and exact remaining defect |
|---|---|---|---|
| R01 | Finite actual field families, semantics and path bindings | Existing guard and R4 water container oracle | INCOMPLETE_WITH_REPRODUCTION: 363 generic rows and incomplete independent whole-consumer family inventory. |
| R02 | Pinned Rule4 and direct simulation signatures, nested contracts | 17/20 parameter inventories, R3 dose contracts, R4 six-boundary flow evidence | INCOMPLETE_WITH_REPRODUCTION: 36 generic direct simulation rows and independent remaining family assignment not complete. |
| R03 | Workflow, direct backend, water and simulation lifecycle compatibility | R2 nested water tests, R4 water containers and actual resolver | INCOMPLETE_WITH_REPRODUCTION: 39 irrigation, 37 backend, 44 pump-create, 24 pump-transition and 3 resolver generic rows. |
| R04 | Accepted B3.1 moisture/flow/switch integration, profile/scope and accounting | R4 managed flow/switch and trusted accounting; B3.1 managed reference tests | INCOMPLETE_WITH_REPRODUCTION: calibration/profile or source/scope rejection has not been joined to the S3/accounting store in one integration test. |
| R05 | Vent controller actual supported contracts | R3 weather family, existing vent tests | INCOMPLETE_WITH_REPRODUCTION: 124 ventilation generic rows remain; no full independent field-family oracle. |
| R06 | Weather and vent lifecycle, safety/evidence handling | R3 weather safety and initialization tests, R4 independent monitoring | INCOMPLETE_WITH_REPRODUCTION: 51 vent lifecycle generic rows remain, 5 pump-policy generic rows also remain. |
| R07 | Exact finite ledger, category/alias/binding and mutation oracle | R4 35-row independent water oracle, existing mutation tests | INCOMPLETE_WITH_REPRODUCTION: independently mapped completeness, non-ambiguity and family assignment are not established for the full finite set. |
| R08 | Six canonical journeys and independence, safe unavailable result, no evaluate-only actuation or persistence | Crosswalk above; actual route tests and full-store snapshots | IMPLEMENTED_AND_VERIFIED for the bounded journey cases in the crosswalk; not physical-device commissioning. |

## Final committed verification

The following selections ran sequentially at the tested executable. Exact commands, exit codes, per-process disposable SQLite paths and wall time are in `evidence/f02-b3-2-s3-r4/*.txt`. Runtime settings: `LD_LIBRARY_PATH=/home/user/.cache/agrisence-b32/deps/lib:/home/user/.cache/agrisence-b32/deps/lib64`, `PYTHONPATH=/home/user/.cache/agrisence-b32/pytest-plugin:$PWD`, `PYTEST_PLUGINS=cp06_torch_first`, `YOLO_AUTOINSTALL=False`, `CUDA_VISIBLE_DEVICES=-1`, `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `TF_NUM_INTRAOP_THREADS=1`, `TF_NUM_INTEROP_THREADS=1`, `TF_CPP_MIN_LOG_LEVEL=2`. The generator's existing invalid-escape SyntaxWarnings and Starlette/httpx deprecation warning are not suppressed. Logs for interrupted runs and failed audit import are preserved in the evidence directory; they are not final results.

| Selection | Result (pytest collection reflected in summary) | Wall seconds | Exit |
|---|---|---:|---:|
| Generator check | passed; existing SyntaxWarnings | 0.136 | 0 |
| Partial independent finite audit | 528 rows; 363 generic; 35 container bindings checked | 0.623 | 0 |
| S3-R4 including oracle mutations | 30 passed, 1 warning | 5.307 | 0 |
| S3-R3 | 145 passed, 1 warning | 5.156 | 0 |
| S3-R2 | 370 passed, 1 warning | 7.471 | 0 |
| Independent S3-R1 | 91 passed, 1 warning | 4.803 | 0 |
| Prior S3 | 129 passed, 1 warning | 4.802 | 0 |
| Irrigation/ventilation | 297 passed, 1 warning | 14.769 | 0 |
| Boundary/journey | 239 passed, 1 warning | 15.279 | 0 |
| B3.1 | 497 passed | 26.662 | 0 |
| S1 | 563 passed, 1 warning | 13.855 | 0 |
| S2 | 299 passed, 1 warning | 35.667 | 0 |
| Historical nine | 9 passed, 1 warning | 12.368 | 0 |
| Trusted-dose | 12 passed, 1 warning | 3.849 | 0 |
| Full `tests tests_disease -ra --tb=short` | 4260 passed, 1 skipped, 1 warning; pytest 128.77 s | 132.591 | 0 |

The existing conditional skip is `tests_disease/test_integration_contracts.py:181` (Ultralytics installed; full cucumber model tested separately).

## Integrity and scope

Original dirty workspace was not reset or edited. Before/after original HEAD, status, binary diff and untracked-content SHA match (see `notes.txt` and `original-after.txt`). Runtime preflight, `pip check`, Python 3.12.12 and freeze SHA `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597` pass; no rebuild. Clean-host reproducibility and `M3-B-RUNTIME-EXCEPTION-001` remain separate release obligations. All 26 scientific hash checks and six registry artifact digests pass; active/rollback selections unchanged. Registry, downstream Rule2, inventory V2, frozen V3 and V4 hashes match R3. No service implementation or scientific artifact changed in R4; MOD-01–12 architecture and V4 delivery remain intact. Flutter and Embedded remain external; no hardware actuation, S4/S5/B4, new registry, migration, PR or merge.
