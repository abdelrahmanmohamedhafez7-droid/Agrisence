# F02-B3.2-S1-R5 — bounded software review candidate

Start `fe8b79a44ff893a9b4d9525e1dc891e9969dd3fb`; branch `arena/39adb68d-agrisence`. R4's reviewed actual-profile resolver and earlier NOT READY evidence are retained. The executable state tested below is commit `3f8b8bca701dc8350365e9d3b9b028e6fb112fc4`; the following evidence-only commit does not alter executable files. **S1 is READY FOR INDEPENDENT REVIEW**, not owner acceptance or a physical/scientific authorization. B3.2 remains NOT READY pending its other slices; B4 is NOT STARTED. Clean-host runtime reproduction and `M3-B-RUNTIME-EXCEPTION-001` remain separately open.

## Independent finite contract coverage

The generated `config/f02_b3_2_feature_contracts.json` extends the existing `s1_contract_coverage` from 11 representative rows to **44 finite family rows**, plus `s1_journey_applicability` (six journeys) and `s1_boundary_non_applicability` (three cases). Each current row includes consumer function, entry point, representative actual path, semantic category, type/unit, conditionality, existing validation, missing/incompatible behavior, compatibility decision, actual test node and final disposition. The original eight `s1_coverage_ledger` rows are explicitly historical R2 probes, not the current completeness claim. The overall matrix remains partial for other B3.2 slices and grants no authority.

The independent oracle in `tests/test_f02_b3_2_s1_r5.py` explicitly declares expected families/categories from Rule1's actual `RANGES`, Rule2 invocation and reads, weather/observation validators, nutrition and texture consumers, capability schema, and actual integration boundaries. It does not construct its expected vocabulary from the generated alias list. It checks exact family set, duplicate rows, categories, nonempty attributes, callable consumer and entry point, real test function nodes, and each representative mapping. Independent path enumeration checks **413 concrete probes**: 209 Rule1/Rule2, 158 nutrient/texture/capability, and 46 observation/weather/preplanting paths. It finds **0 unmapped and 0 ambiguous** within that enumerated scope, with no incorrect expected feature/category. Mutation tests show that deleting a family or required alias, miscategorizing a mapping, or adding a colliding supported mapping fails. `evidence/f02-b3-2-s1-r5/independent-coverage.txt` contains the counts. These are finite authorized families and tested paths, not a claim over arbitrary future fields or malicious Python objects.

R4's independent profile grammar test compares the complete finite grammar vocabulary to an independently declared expected schema; the checked-in corpus comparison covers **1,736 leaves**, with no mismatched static/dynamic mapping in that corpus. It also tests dynamic crop/stage/period identities, invalid and fabricated contexts, delimiters, unknown criteria, optional absence, collisions, and real registered Rule2 v3 positional/keyword execution. Profile structure is not scientific approval. Together these tests cover the following current ledger families:

* Rule1: direct/nested values, nine raw registers, source/timestamp/mode/context and Modbus metadata.
* Active Rule2: soil values and auxiliary unknown-unit values, reading metadata, soil context, method declarations and gravimetric conversion prerequisites; result metadata, selectors, season/region and planting context.
* Profile: crop metadata, supported media, criterion methods/media/bounds/anchors/descriptors/references, weather, stage/period air and environmental bounds, and reference registry metadata.
* Weather and greenhouse observation: current/forecast values, provenance, quality/unit and applicability context, including advisory humidity/wind/precipitation.
* Nutrition: structured N/P/K values, units, basis, method, verification, source, sample/time/medium metadata and precedence. Texture: particle fractions, provenance, declared soil type and medium. The ledger records existing validation and missing behavior, rather than creating new scientific rules.
* Entry points: preplanting service, unified monitoring, and direct greenhouse backend use the existing shared separator and guards. See individual rows for accepted paths and actual executable nodes.

## Concrete R5 corrections

1. R4 classified direct texture `args[0].soil_type` and `.growing_medium` as `texture.unmapped_input`, although `analyze_texture` reads these optional caller-declared context strings. The existing generator now emits their exact finite context-family mappings as non-measurement. `test_texture_declared_context_is_not_measurement` verifies typed input is rejected, retained by identity and does not authorize execution.
2. `_optional_weather_fields` accepts raw injected `weather.humidity` and `weather.precipitation_amount`, but R4 left those paths unmapped. The existing generated weather family now classifies both as advisory external observations; `test_injected_weather_alternates_have_existing_consumer_semantics` checks real scalar normalization and rejection/identity of typed input. No unit, threshold or authority was invented. `fixed-paths.txt` records before/after mapping reproductions.
3. A first R5 generator iteration accidentally serialized the Rule1 inventory object instead of three ledger entry-point strings. The error was found before completion, the first full run was deliberately stopped, the entries were corrected, and the independent test now requires callable string entry points. The final regression below was rerun after the correction was committed. `full-interrupted.txt` is incomplete and is **not** a regression result.

No dynamic resolver, protected scientific implementation, component pin, profile, formula, threshold, weight, dataset or hardware inventory was changed.

## Applicable diagnostics and boundary evidence

* EC exact dimensional conversion and rejection of incompatible units/quantities: `test_f02_b3_2_s1.py::test_ec_exact_conversion_diagnostic_does_not_grant_execution`; R5's parameterized `test_ec_method_declarations_are_never_physical_authority` covers saturated paste, 1:1, 1:2, pour-through and unknown methods. Existing `test_regression_v123_fixes.py` exercises scalar EC behavior.
* Moisture method and gravimetric prerequisites: R3 `test_moisture_diagnostics_reuse_existing_comparability_without_value_extraction` and `test_documented_gravimetric_requirements_are_existing_engine_policy`, plus `test_m2_final_corrections.py` scalar engine tests. Calibrated/converted claims are not proof of physical calibration.
* Source identity, profile/history, quality, stale/future and farm/plot: R4 `test_source_identity_and_transformation_history_are_unverified_not_authority`, R5 `test_soil_source_quality_time_scope_and_profile_history_are_claims_only`, R1 `test_structured_source_scope_time_and_quality_remain_unverified`, and `test_rule1_rule2_preplanting.py` timestamp checks. Matching source/profile/scope is caller-reported, not authentication; no new universal freshness policy is asserted.
* Nutrient precedence/conflict and texture provenance: R1 `test_structured_rejection_preserves_precedence_with_bare_and_raw` and `test_actual_consumer_inputs_are_assessed_copies`; R4 `test_nutrient_and_texture_metadata_are_distinct_from_values`; existing `test_m3_c_reference_and_criteria.py` validates structured/bare conflict, incomplete provenance, ppm basis and caller-declared lab provenance. Rejected values are not extracted and structured failure is not replaced by bare/raw input.
* Six actual journey combinations use R3 `test_six_journeys_use_shared_optional_isolation` plus the original `test_six_journey_contracts.py` suite. Preplanting uses assessed Rule1, active v3, nutrition and texture inputs; monitoring uses assessed direct Rule1/nutrition/texture and does not execute Rule2; direct greenhouse backend retains its Rule1/Rule3/Rule4 applicability with optional soil separation. R1's actual-consumer spies and R2's `test_valid_backend_optional_evidence_preserves_other_rule_execution`, `test_backend_no_fallback_for_all_three_and_texture`, and `test_required_core_and_unrelated_fields_remain_fail_closed` verify non-mutation, no re-entry, continued independent components and required safety boundaries.

| Environment | Scenario | Rule1 / Rule2 | Nutrition and texture | Control/disease |
|---|---|---|---|---|
| Open field | recommend crop | registered / active v3 | assessed optional | not invoked in preplanting |
| Open field | plant selected crop | registered / active v3 | assessed optional | not invoked in preplanting |
| Open field | monitor existing crop | direct / **not applicable** | assessed optional | independent monitoring applicability |
| Greenhouse | recommend crop | registered / active v3 | assessed optional | not invoked in preplanting |
| Greenhouse | plant selected crop | registered / active v3 | assessed optional | not invoked in preplanting |
| Greenhouse | monitor existing crop | direct / **not applicable** | assessed optional | independent monitoring applicability |

Direct greenhouse backend is a separate existing applicability boundary, not a seventh journey. It does not invoke nutrition or texture; those components are **not applicable** there. This does not remove the existing Rule3/Rule4 safety inputs. B3.1 typed evidence remains unavailable to physical/model execution, even when dimensions and caller claims appear to match.

## Original S1 obligation dispositions

The numbered labels follow the retained R3/R4 obligation review. Each row has exactly one bounded disposition; clean-host/owner approval is outside S1 software closure.

| Original obligation | Disposition | Evidence / reason |
|---|---|---|
| 1 Retain prior work | IMPLEMENTED_AND_VERIFIED | R4 implementation and prior evidence retained; executable ancestry verified. |
| 2 Supported local runtime | IMPLEMENTED_AND_VERIFIED | Existing Python 3.12.12 preflight before/after; no rebuild. |
| 3 Protected baseline | IMPLEMENTED_AND_VERIFIED | 26 science hashes, six component digests, registry and inventory verified before/after. |
| 4 Consumer surface | IMPLEMENTED_AND_VERIFIED | 44-family independent expected inventory and actual callable entry points; bounded to authorized consumers. |
| 5 Rule1 matrix | IMPLEMENTED_AND_VERIFIED | Nine values/registers, metadata and protocol families plus shared entry points and existing Rule1 range tests. |
| 6 Active Rule2 v3 and dynamic profile | IMPLEMENTED_AND_VERIFIED | R4 finite grammar, actual profile, 1,736 checked-in leaves and registered v3 tests; R5 consumer families. |
| 7 Dimensional and method compatibility | EXPLICIT_UNAVAILABLE_HANDLING_VERIFIED | EC/moisture/gravimetric diagnostic tests; physical calibration/provenance not established and typed evidence unavailable. |
| 8 Path mappings | IMPLEMENTED_AND_VERIFIED | 413 concrete independent path probes, R4 grammar/corpus, exact categories and removal/collision mutations; no arbitrary-path claim. |
| 9 Compatibility decisions | EXPLICIT_UNAVAILABLE_HANDLING_VERIFIED | Identity/history, scope, quality and time diagnostics; non-measurements and unverified physical prerequisites never become authority. |
| 10 Required/optional handling | IMPLEMENTED_AND_VERIFIED | Shared handler, actual consumer spies, fallback suppression and core safety tests across applicable boundaries. |
| 11 Registry architecture | IMPLEMENTED_AND_VERIFIED | Active/rollback selections and six digests preserved; monitoring direct Rule1 retained. |
| 12 Six journeys | IMPLEMENTED_AND_VERIFIED | Finite machine-readable six-journey applicability table and real R3 journey tests. |
| 13 Applicable executable coverage | IMPLEMENTED_AND_VERIFIED | Shared and boundary tests, independent finite family/node oracle and specific non-applicable cases above. |
| 14 Verification | IMPLEMENTED_AND_VERIFIED | Final committed executable state focused and complete backend regression below. |
| 15 Evidence | IMPLEMENTED_AND_VERIFIED | This report, generated ledger and before/after evidence logs. |
| 16 Restrictions | IMPLEMENTED_AND_VERIFIED | No scientific/hardware/component re-pin change, physical actuation, PR or merge. |
| 17 Reporting and review | IMPLEMENTED_AND_VERIFIED | Statuses below; stop for independent review, not acceptance. |

No known remaining bounded S1 software blockers were found by the stated finite inventory and applicable tests. This conclusion does not assert authenticated devices, calibrated measurements, physical validity, or coverage of arbitrary future schemas. Weather and physical provenance/calibration that cannot be established remain explicitly unavailable or unverified.

## Final committed-state regression

Environment, in backend root (fresh private disposable database **per process**):

```sh
R=/home/user/.cache/agrisence-b32
D=$(mktemp -d); export AGRISENCE_DB_PATH="$D/app.sqlite"
export PYTHONPATH="$R/pytest-plugin:$PWD" PYTEST_PLUGINS=cp06_torch_first
export LD_LIBRARY_PATH="$R/deps/lib:$R/deps/lib64" YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2
P="$R/venv/bin/python"
$P -W ignore::SyntaxWarning scripts/generate_f02_b3_2_partial_matrix.py --check
# Exact R4 547-test selection plus the R5 test file, see focused-final.txt for full command:
$P -m pytest -q tests/test_f02_b3_2_s1_r5.py tests/test_f02_b3_2_s1_r4.py tests/test_f02_b3_2_s1_r3.py tests/test_f02_b3_2_s1_r2.py tests/test_f02_b3_2_s1_r1.py tests/test_f02_b3_2_s1.py tests/test_f02_b3_2_matrix.py tests/test_f02_b3_2_consumer_adapters.py tests/test_f02_b3_2_feature_compatibility.py tests/test_f02_b3_2_continuation.py tests/test_rule1_rule2_preplanting.py tests/test_p1_2_rule2_paths.py tests/test_six_journey_contracts.py tests/test_m3_c_nutrition_texture.py tests/test_m3_c_reference_and_criteria.py tests/test_m2_final_corrections.py tests/test_m1_weather_eligibility.py tests/test_m2_weather_units.py tests/test_outdoor_weather_screening_unified.py tests/test_p0_weather_provider.py tests/test_p1_1_provisional_weather.py tests/test_p1_1_weather.py --tb=short
# Fresh D and same environment for the full process:
$P -m pytest -q tests tests_disease -ra --tb=short
$P -m pytest --collect-only -q tests tests_disease
```

| Verification | Collected | Passed | Skipped | Warnings | Pytest / wall seconds | Exit |
|---|---:|---:|---:|---:|---:|---:|
| R4 547 selection + R5 dynamic/mutation/ledger tests | 563 | 563 | 0 | 1 | 13.99 / 19.059 | 0 |
| Complete S1 final backend `tests tests_disease` | 3452 | 3451 | 1 | 1 | 145.68 / 151.730 | 0 |
| Full collection only | 3452 | n/a | n/a | 1 | 2.05 / 7.402 | 0 |

The focused collection count is the complete passed count (no skips). The full skip is the existing `tests_disease/test_integration_contracts.py::test_missing_ultralytics_never_silent_classifier_fallback`, conditional because Ultralytics is installed. The warning is the existing Starlette TestClient/httpx deprecation. Logs, exact commands and exit codes are under `evidence/f02-b3-2-s1-r5/`.

## Protected state

Before and after the full run, all 26 entries in `docs/M3/evidence/cp06-1/scientific-artifacts.sha256` and all six registered component artifact digests passed. Active Rule2 remains `rule2_comprehensive_v3`, rollback remains v2; Rule1/3/4 selections are unchanged. Registry SHA-256 `f3e2ebe7ea5e1e6d58ebfa6b4df7a07373480fc124594815f32f9635026c891b`; downstream Rule2 `594dbeba6ebc4591616bb15a271072e49c38e413b2cf907fbfba7219f78c565b`; inventory V2 `8c6f3c2cca60fcd2dd66f3256aa98483d47b589431913b806a5c55bcc997adbf`. `pip check` passed; `pip freeze --all` unchanged SHA-256 `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`. Runtime preflight passed before and after, but portable clean-host replay and exception approval remain open.

Original dirty workspace before/after: HEAD `fb77eb64c9ed0a7b7c25fb7b9a27614098ae57bd`; status SHA `4c16af753b11c316510bbcf387737aa260eabb4b7aed36ab3bb4a51bdfdfdff2`; binary diff SHA `773cd58332c01f0d1955c5c90375eda24dd2f0f9714cb1c2ef85962e6b7472fd`; untracked-content manifest SHA `13b4cfccaf32f98be15f5accc9ab655737b0bb69a2fa411778de9d80494a6c71`. `git diff --check` and generator check passed. No change of active crop/rule, physical actuation, PR or merge is authorized by this evidence.
