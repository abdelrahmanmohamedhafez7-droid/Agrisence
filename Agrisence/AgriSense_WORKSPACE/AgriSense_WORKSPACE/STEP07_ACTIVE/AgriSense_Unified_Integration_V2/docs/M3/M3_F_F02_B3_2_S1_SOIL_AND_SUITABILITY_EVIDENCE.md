# F02-B3.2-S1 soil and suitability — PARTIAL / NOT READY

Starting branch `arena/39adb68d-agrisence`, local and remote HEAD `c7ec733d6fcb8dbdab7057824f0c68476c79555a`, clean isolated checkout; `4d7d5c9dac8763d3fefc293c66b0040f2cd7a582` and `eb349ccd5772ff2aa230907c596ee5a3ba8b008e` are ancestors. S1 is **not complete**, not ready for independent acceptance, and no final B3.2 acceptance candidate exists. This document records a partial S1 increment and concrete remaining implementation work, not an external hardware or runtime blocker. Other slices' earlier work is retained; no S2–S5 implementation was undertaken.

## Consumer investigation and matrix increment

The pinned Rule 1 `rules/rule1_soil_analysis.py` is `team_v1_2_4`. Preplanting uses its verified registry wrapper; unified monitoring deliberately calls the fixed `analyze_soil` directly, without changing selection semantics. The greenhouse backend calls its registry wrapper after its request guard. Active Rule 2 is the pinned `components/team_rule2/rule2_comprehensive_v3/rule2_comprehensive_v3.py`, which forwards to unchanged `rules/rule2_comprehensive.py`. `rule2_comprehensive_v2` is rollback-only and the legacy `rule2_crop_suitability.py` is a historical registered builtin, not the active v3 contract. Nutrition and texture are independent `rules/nutrition_assessment.py` and `rules/soil_texture.py` consumers, not Rule 2 scores. Preplanting supplies methods, greenhouse observations, weather, selectors and season/region context to Rule 2; monitoring does not run Rule 2.

The existing generator and matrix now include an explicit **partial** S1 family disposition; overall B3.2 remains partial. All nine Rule 1 numeric field records have actual code ranges, named measurement and legacy raw paths, code divisors and output unit. Their generator is checked against the pinned `RANGES` and actual registered execution by `tests/test_f02_b3_2_s1.py`. Legacy register decoding is software behavior, **not physical ZTS mapping evidence**. Salinity/TDS output `sensor_unit` has no established engineering unit. Rule 1 defaults timezone-aware timestamp to now, max age 1800 seconds, source/sensor model to ZTS-3002, and Modbus metadata to legacy constants; these are not verified device documentation or authentication. Rule 1 reports missing/invalid fields and marks stale readings. Its caller-supplied NPK mode does not establish a laboratory assay. Preplanting labels pH/EC/moisture/temperature required for completeness; NPK/salinity/TDS are optional there, while Rule 1 itself reports all nine missing individually.

The S1 section also records active/rollback/historical selections, Rule 2's four soil scoring criteria and contextual auxiliary nutrient fields, method and context summaries, and source paths. Some field-specific contracts replace previous generic placeholders. **This is not the requested exhaustive Rule 2 v3 field matrix**: greenhouse/weather nested entries, all profile and method subfields, structural/season/region and lifecycle, nutrition and texture records, applicability and failure paths still need full per-field contracts with executable coverage. The per-family and overall JSON disposition intentionally remain `PARTIAL`.

## Compatibility and independent continuation

* Rule 1 measurement/raw-register and selected Rule 2 reading paths are anchored to known roots instead of matching an arbitrary suffix; Rule 2 greenhouse observation and current-weather examples have consumer-specific mappings. Multiple S1 matches are rejected as ambiguous. Unknown paths fail closed. There are still known unmapped paths (below), so complete S1 path coverage is **not** claimed.
* EC `soil_ec` in dS/m is dimensionally convertible to Rule 1/2 µS/cm. The decision says `dimensionally_compatible_exact_conversion_required`, retaining the evidence without extracting its value; unsupported units and wrong quantities remain incompatible. `convert_measurement` (B3.1) verifies 1000 µS/cm = 1 dS/m; existing Rule 2 `_normalize_ec` verifies 1000 µS/cm = 1 mS/cm. Rule 2's legacy scalar normalizer does not directly accept dS/m, so no unverified adapter conversion was added. Matching dimensions do not imply method compatibility or authority. Rule 2 EC method diagnostic reuses the existing method table and marks even a claimed comparable method unverified.
* Optional direct typed N/P/K readings without corresponding raw fallback are separated in preplanting **and monitoring**, preserving the original in-process decision and object, reporting safe summaries, and allowing independent pH and other scalar assessments. All three matching raw fallback cases fail closed instead of substituting raw values. Nested typed forms remain unavailable. Preplanting and monitoring now pass available farm/plot and a service reference time into assessment; these are comparison context, never authentication. Required typed soil evidence is not dropped; monitoring reports unavailable without suppressing unrelated components. The pre-existing monitoring test now injects required typed pH rather than optional N, retaining its rejection and independent-continuation assertions; separate new tests assert the new optional behavior.
* Six S1 journeys were exercised for scalar fixtures, absent core/optional fields, typed correct/wrong kind/wrong unit and optional potassium continuation. The three NPK raw-fallback pairs were tested through actual open-field preplanting/monitoring; the other requested per-journey method, timing, scope, source, nesting and failure combinations remain unproven. These are not final six-journey B3.2 acceptance tests.

## Reproducible S1 blockers and specific remaining work

These are incomplete software coverage/implementation, **not** a request for new hardware and not a claim that unknown physical specifications prevent bounded fail-closed handling.

1. **Structured optional nutrient isolation:** `soil.nutrients.phosphorus.value` reaches `evaluate_preplanting`'s Rule 1 guard as `args[0].nutrients.phosphorus.value`; a B3.1 object raises `EvidenceNotEligible` with `rule1.unmapped_input` before independent pH/Rule 2/texture can continue. Reproduction (backend root, retained runtime and tests on `PYTHONPATH`):
   ```python
   from iot.sensor_math_reference import source_result
   from test_f02_b3_2_feature_compatibility import sample
   from services.preplanting_service import evaluate_preplanting
   n = source_result(sample(kind='device_phosphorus', unit='mg/kg', value=100, sensor='ZTS-3002', method='unverified'))
   evaluate_preplanting({'environment':'open_field', 'soil':{'measurements':{'ph':6.2}, 'nutrients':{'phosphorus':{'value':n}}}})
   ```
   The exception retains `n` by identity. Complete the structured nutrient contract and safe per-criterion unavailability reporting without substituting a bare/raw reading or treating a caller's lab claim as proof; test independent Rule 1/Rule 2/nutrition/texture behavior for all relevant modes.
2. **Known field mapping:** `_consumer_feature('rule2','soil_result.readings.salinity.value')` returns `rule2.unmapped_input`; likewise `_consumer_feature('greenhouse_request','args[0].context.soil_analysis.measurements.ph')` returns `greenhouse_request.unmapped_input`. Typed inputs are rejected, but the diagnostics are not correct field-level coverage. Add explicit contextual mappings, collision/ambiguity checks and execution tests through actual backend and active registry paths; account for every metadata/configuration field and reject genuinely unknown paths.
3. **Rule 2 field and decision coverage:** weather `current`/forecast subfields, greenhouse structural and season/region context, profile criteria and nutrition/texture fields still lack complete per-path executable contracts. B3.1 quantity/method/profile-history classifications and source/time/scope behavior are not fully demonstrated for each consumer and journey. Implement against the actual consumers, test missing, stale, wrong scope/method/source and exact units in all applicable S1 journeys, and distinguish scientifically supported crop suitability from partial soil analysis. Physical method and commissioning status must remain unavailable, not fabricated.
4. **Optional nested and lab semantics:** direct typed N/P/K can be excluded safely only without raw fallback; nested typed values remain fail-closed and direct lab-mode interpretation is not fully consumer-specific. Complete conservative lab/device distinctions and structured summaries without serializing arbitrary evidence or promoting laboratory claims to physical authority.

## Verification

Retained runtime preflight `bash scripts/f02_b3_2_runtime/runtime.sh --preflight` passed before and after. Local Python 3.12.12; pip check clean and freeze unchanged SHA-256 `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`. Runtime remains local-only; clean-host replay was not tested and `M3-B-RUNTIME-EXCEPTION-001` remains open. Before/after scientific manifest check 26/26 and registered active/rollback component checks 6/6 matched. Registry, downstream Rule 2 and owner V2 hashes respectively: `f3e2ebe7ea5e1e6d58ebfa6b4df7a07373480fc124594815f32f9635026c891b`, `594dbeba6ebc4591616bb15a271072e49c38e413b2cf907fbfba7219f78c565b`, `8c6f3c2cca60fcd2dd66f3256aa98483d47b589431913b806a5c55bcc997adbf`. Captures: `evidence/f02-b3-2-s1/`. Baseline snapshots are the verified prior checkpoint's final captures; the new start preflight, 26 hashes, protected hashes, expected registry selections and clean branch were independently verified before editing. Original dirty workspace HEAD, NUL status, binary diff and untracked-content manifest remain `fb77eb64c9ed0a7b7c25fb7b9a27614098ae57bd`, `4c16af753b11c316510bbcf387737aa260eabb4b7aed36ab3bb4a51bdfdfdff2`, `773cd58332c01f0d1955c5c90375eda24dd2f0f9714cb1c2ef85962e6b7472fd`, `13b4cfccaf32f98be15f5accc9ab655737b0bb69a2fa411778de9d80494a6c71`.

For both final commands, backend root, separate `d=$(mktemp -d); export AGRISENCE_DB_PATH="$d/app.sqlite"`, and:
```sh
R=/home/user/.cache/agrisence-b32
export PYTHONPATH="$R/pytest-plugin:$PWD" PYTEST_PLUGINS=cp06_torch_first LD_LIBRARY_PATH="$R/deps/lib:$R/deps/lib64"
export YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2
P="$R/venv/bin/python"
$P -m pytest -q tests/test_f02_b3_2_s1.py tests/test_f02_b3_2_matrix.py tests/test_f02_b3_2_consumer_adapters.py tests/test_f02_b3_2_feature_compatibility.py tests/test_f02_b3_2_continuation.py tests/test_rule1_rule2_preplanting.py tests/test_p1_2_rule2_paths.py tests/test_six_journey_contracts.py tests/test_m3_c_nutrition_texture.py tests/test_m3_c_reference_and_criteria.py tests/test_m2_final_corrections.py tests/test_m1_weather_eligibility.py tests/test_m2_weather_units.py tests/test_outdoor_weather_screening_unified.py tests/test_p0_weather_provider.py tests/test_p1_1_provisional_weather.py tests/test_p1_1_weather.py --tb=short
$P -m pytest -q tests tests_disease --tb=short
```

| Group | Collected | Passed | Skipped | Warning | pytest / wall seconds | exit |
|---|---:|---:|---:|---:|---:|---:|
| Focused soil, compatibility, workflows, nutrition, texture, context | 397 | 397 | 0 | 1 | 4.83 / 9.198 | 0 |
| Full backend | 3286 | 3285 | 1 | 1 | 131.56 / 137.702 | 0 |

Both warnings are the existing Starlette TestClient/httpx deprecation. The full skip remains the existing missing-Ultralytics conditional test (`tests_disease/test_integration_contracts.py::test_missing_ultralytics_never_silent_classifier_fallback`); no new skips. An earlier intermediate focused run had two failures because previous monitoring tests expected optional typed N to suppress all soil; the tests were adapted to exercise required typed pH and new tests verify optional NPK isolation. The smaller corrected groups subsequently passed 107, 118 and 142 tests respectively. Full and focused results above were run on the final executable code.

## Dispositions

```text
F02_B3_1=OWNER_ACCEPTED_BOUNDED_SIMULATION_REFERENCE
OWNER_HARDWARE_INVENTORY=UNCHANGED
CORE_COMPONENT_INTEGRITY=PRESERVED
S1_RULE1_FIELD_MATRIX=PARTIAL
S1_ACTIVE_RULE2_V3_FIELD_MATRIX=PARTIAL
S1_PATH_COVERAGE=PARTIAL
S1_COMPATIBILITY_DECISIONS=PARTIAL
S1_REQUIRED_OPTIONAL_HANDLING=PARTIAL
S1_ACTUAL_CONSUMER_INTEGRATION=PARTIAL
S1_JOURNEY_TESTS=PARTIAL
S1=NOT_READY
S2=PREVIOUS_PARTIAL_WORK_RETAINED
S3=PREVIOUS_PARTIAL_WORK_RETAINED
S4=PREVIOUS_PARTIAL_WORK_RETAINED
S5=FINAL_CONSOLIDATION_PENDING
SUPPORTED_LOCAL_ML_RUNTIME=VERIFIED_LOCALLY
CLEAN_HOST_RUNTIME_REPRODUCTION=NOT_VERIFIED
M3_B_RUNTIME_EXCEPTION_001=OPEN_PENDING_DISPOSITION
FULL_BACKEND_REGRESSION=3285_PASSED_1_CONDITIONAL_SKIP_1_WARNING
F02_B3_2=NOT_READY_PENDING_ALL_SLICES
F02_B4=NOT_STARTED
PHYSICAL_ACTUATION=NOT_AUTHORIZED
MERGE=NOT_AUTHORIZED
```

No purchase, physical device calibration, verified laboratory provenance, physical model inference, hardware actuation, component repinning or new rule version is implied. Complete the remaining S1 work and request independent review before S2.
