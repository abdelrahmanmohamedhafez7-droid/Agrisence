# F02-B3.2-S1-R1 — PARTIAL, NOT READY

Starting branch `arena/39adb68d-agrisence`: isolated local and remote SHA `689e3a3bcdc27773dc75858707afe9aac96eb2aa`, clean isolated checkout; accepted B3.1 `4d7d5c9dac8763d3fefc293c66b0040f2cd7a582` is an ancestor. This is executable S1-only progress, **not S1 closure**, not a final B3.2 acceptance candidate, and not a request for more hardware. Previous NOT READY evidence remains unchanged.

## Findings and implementation

### S1-R01 — structured nutrient isolation: PARTIAL

The exact prior `soil.nutrients.phosphorus.value` reproducer now continues through real preplanting Rule 1, active Rule 2 v3, nutrition and texture. `separate_optional_s1_evidence` uses the existing assessment objects to retain each typed source by identity in the in-process decision; summaries contain paths and reasons, not arbitrary objects or rejected numbers. A rejected structured entry is replaced only in a consumer-specific copy by `{'value': None}`. That sentinel deliberately keeps the existing nutrition engine's **structured entry precedence**: bare and raw values may be transparently reported separately as legacy unverified, but cannot replace the structured entry or become eligible from it. The engine's resulting ineligible record is annotated `input_evidence_unavailable`, with conflict comparison `not_assessable_rejected_evidence`; no conflict is fabricated from a rejected value. Existing valid scalar nutrient and conflict code remains unchanged.

Direct and nested typed optional N/P/K plus a matching raw register are now isolated without losing unrelated soil fields: the matching fallback is suppressed in a copy, not read or silently substituted; a reason records this. If that raw register is also typed, its identity is separately captured. Unrelated registers and the original Rule 1 default NPK mode are preserved. Original payloads remain untouched. Tests cover each N/P/K, all three together, nested and direct forms, raw/bare coexistence, caller-declared lab and device modes, and all six workflow journeys for the structured and direct-raw cases. Existing nutrition lab/conflict tests run unchanged. The two earlier test expectations that all such requests must fail closed were changed to assert the required partial continuation **and** explicitly retain no-fallback, original-object and no-actuation safety assertions. Full source/method/laboratory conflict and all alternate consumer paths are not yet exhaustively complete.

### S1-R02 — original-payload re-entry: PARTIAL

Preplanting and unified monitoring construct separately assessed Rule 1, structured nutrition and texture inputs. Rule 1 no longer receives unrelated nutrient/particle-size records; nutrition and texture use the assessed copy, not `item.soil`. Optional typed particle-size data produces texture `input_evidence_unavailable`, without reading its number or suppressing independent soil/nutrition work. Tests spy on the actual Rule 1, active Rule 2 wrapper, nutrition and texture calls while delegating to real components, and verify assessed copies and unchanged originals. This closes the identified `item.soil.get('nutrients')`/`particle_size` re-entry in those two paths, but does **not** establish complete S1 boundary coverage: the direct greenhouse backend still rejects optional typed structured soil before isolation (reproduction below), and all arbitrary nested carriers and metadata paths have not been proven.

### S1-R03 — path coverage: PARTIAL

The two cited paths now resolve: `soil_result.readings.salinity.value` to `rule2.salinity` (engineering unit remains unknown), and `args[0].context.soil_analysis.measurements.ph` to `rule1.ph`. Added corresponding TDS, N/P/K, raw-register, structured nutrient, Rule 1 context/Modbus metadata, Rule 2 reading metadata, documented moisture/bulk-density prerequisites, forecast sample fields, season/region and method declaration aliases. Greenhouse soil paths are explicitly separated from Rule 3/4 readings; ambiguity is rejected for S1 consumers. Early preplanting Rule 2 guard now uses named `environmental_observations` and `weather`, rather than misleading generic positional `args[0]`/`args[1]`; existing assertions were changed to require those misleading positional paths to remain unmapped. This is not full field-level coverage of profile structures, weather/current variants, structural context and other nested paths.

### S1-R04 — consumer independence: PARTIAL

Real six-journey tests cover optional structured N/P/K with both bare and raw values; direct rejected N/P/K with raw fallback; legacy and missing core/optional fixtures; scope/time/quality mismatch for a structured source; supported unaffected pH and no actuation. Tests also cover unrelated caller-declared scalar laboratory nutrient eligibility while the typed phosphorus entry is unavailable. These do **not** establish all combinations requested for every journey, and direct greenhouse-backend independence remains open. Monitoring does not invoke Rule 2; preplanting does not execute control or disease. Compatibility diagnostics and matching units/methods do not grant model or physical authority.

## Remaining executable blockers

These are software gaps, not missing sensor purchases or scientific threshold changes. Explicit unavailability is acceptable, but paths must be accurately mapped and independent consumers must be handled according to their contracts.

1. **Direct greenhouse backend optional isolation.** In `rules/backend_adapter.evaluate_request`, the initial `greenhouse_request` guard runs over `context.soil_analysis.nutrients.phosphorus.value` before Rule 1 and all other downstream work. The following actual invocation raises `EvidenceNotEligible` at that path (the original `n` is retained; the current feature is correctly `nutrition.structured_phosphorus`), preventing otherwise independent greenhouse work:
   ```python
   from iot.sensor_math_reference import source_result
   from test_f02_b3_2_feature_compatibility import sample
   from rules.backend_adapter import evaluate_request
   n = source_result(sample(kind='device_phosphorus', unit='mg/kg', value=100,
                            sensor='ZTS-3002', method='unverified'))
   evaluate_request({'api_version':'1.0', 'mode':'greenhouse_monitoring',
      'context':{'soil_analysis':{'measurements':{'ph':6.2},
                  'nutrients':{'phosphorus':{'value':n}}}}, 'readings':{}, 'config':{}})
   ```
   Integrate the assessed, consumer-specific optional input at that existing backend boundary without changing control policy, component selection, or required input safety; add real backend independence and fallback tests.
2. **Known active Rule 2 paths still unmapped.** `_consumer_feature('rule2', 'soil_result.soil_context.growing_medium')`, `_consumer_feature('rule2', 'weather.current.temperature_2m')`, and `_consumer_feature('rule2', 'args[0].crops.tomato.environments.open_field.measurements.ph.min')` each return `rule2.unmapped_input`. These correspond respectively to `assess_crop` medium eligibility, `_extract_weather_temperature` nested current and active v3's profile criteria. Typed evidence remains fail-closed, but the diagnostics and exact matrix are incomplete. Add consumer-specific mappings for every actual profile, weather, context, metadata, nutrition and texture read, with executable schema/read coverage and collision tests; avoid suffix aliases or fabricated units.
3. **Scientific and journey coverage remains incomplete.** The generated S1 matrix still declares `PARTIAL`; not all per-field required/optional/applicability, moisture and EC methods, lab/device source conflicts, provenance/profile history, quality, scope and time axes and individual consumer dispositions are executable across all six journeys. Complete those against existing method tables and actual consumers, including real registry/tamper and independent continuation cases. Preserve unknown physical provenance, salinity/TDS engineering units and no actuation. Do not turn caller declarations into authority.

## Original S1 requirements — individual dispositions

| Original requirement | Actual disposition |
|---|---|
| 1–3: reviewer retention, runtime, protected baseline | Retained and verified locally; clean-host obligation open. |
| 4: actual S1 consumer surface | Main Rule 1/active v3/preplanting/monitoring/nutrition/texture paths inspected; complete nested consumer-read coverage remains open. |
| 5: complete Rule 1 matrix | Nine numeric ranges/registers and additional context mappings exist; complete nested and non-measurement contracts remain partial. |
| 6: complete active Rule 2 v3 contracts | Partial; specific missing paths above. Legacy builtin remains inactive. |
| 7: dimensional compatibility | EC exact conversion diagnostic retained and tested; dimensional agreement does not confer method/physical authority. Other consumer-specific unit axes incomplete. |
| 8: S1 mappings | Partial; cited two paths fixed, other actual paths above unmapped. |
| 9: compatibility decisions | Partial; original evidence, unverified source, scope/time/quality and EC method diagnostics retained; full source/method/profile-history coverage missing. |
| 10: required/optional handling | Partial; structured/direct/nested NPK and raw fallback isolation improved in unified paths; direct backend and all other cases incomplete. |
| 11: registry architecture | Preserved; direct monitoring Rule 1 semantics unchanged, registered active v3 retained. |
| 12–13: six S1 journeys and mandatory executable coverage | Partial; new real journey and spy tests cover the cases listed above, not all requested combinations or all consumer field reads. |
| 14: local verification | Final requested focused selection plus R1 and full supported-runtime suite passed; S5 consolidated acceptance still pending. |
| 15–17: deliverables, restrictions, reporting | This evidence and progress appended; no acceptance candidate, B4, PR, merge or physical authorization. Remaining gaps explicitly listed. |

## Regression and preservation

Supported local runtime preflight passed at start and after final changes; no rebuild. pip check clean and package freeze unchanged (`75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`). 26 scientific hashes and all six active/rollback artifact hashes match before and after; active registry selections preserved. Registry SHA `f3e2ebe7ea5e1e6d58ebfa6b4df7a07373480fc124594815f32f9635026c891b`, downstream Rule 2 SHA `594dbeba6ebc4591616bb15a271072e49c38e413b2cf907fbfba7219f78c565b`, inventory V2 SHA `8c6f3c2cca60fcd2dd66f3256aa98483d47b589431913b806a5c55bcc997adbf`. Evidence files are in `evidence/f02-b3-2-s1-r1/`; starting snapshots are previous verified checkpoint captures and were independently rechecked before editing. Original dirty checkout fingerprints: HEAD `fb77eb64c9ed0a7b7c25fb7b9a27614098ae57bd`; NUL status `4c16af753b11c316510bbcf387737aa260eabb4b7aed36ab3bb4a51bdfdfdff2`; binary diff `773cd58332c01f0d1955c5c90375eda24dd2f0f9714cb1c2ef85962e6b7472fd`; untracked content manifest `13b4cfccaf32f98be15f5accc9ab655737b0bb69a2fa411778de9d80494a6c71`.

Backend root, separate disposable `d=$(mktemp -d); export AGRISENCE_DB_PATH="$d/app.sqlite"` per invocation:
```sh
R=/home/user/.cache/agrisence-b32
export PYTHONPATH="$R/pytest-plugin:$PWD" PYTEST_PLUGINS=cp06_torch_first LD_LIBRARY_PATH="$R/deps/lib:$R/deps/lib64"
export YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2
P="$R/venv/bin/python"
$P -m pytest -q tests/test_f02_b3_2_s1_r1.py tests/test_f02_b3_2_s1.py tests/test_f02_b3_2_matrix.py tests/test_f02_b3_2_consumer_adapters.py tests/test_f02_b3_2_feature_compatibility.py tests/test_f02_b3_2_continuation.py tests/test_rule1_rule2_preplanting.py tests/test_p1_2_rule2_paths.py tests/test_six_journey_contracts.py tests/test_m3_c_nutrition_texture.py tests/test_m3_c_reference_and_criteria.py tests/test_m2_final_corrections.py tests/test_m1_weather_eligibility.py tests/test_m2_weather_units.py tests/test_outdoor_weather_screening_unified.py tests/test_p0_weather_provider.py tests/test_p1_1_provisional_weather.py tests/test_p1_1_weather.py --tb=short
$P -m pytest -q tests tests_disease --tb=short
```

| Final group | Collected | Passed | Skipped | Warning | pytest / wall seconds | exit |
|---|---:|---:|---:|---:|---:|---:|
| Prior 397 selection plus R1 | 452 | 452 | 0 | 1 | 5.60 / 9.970 | 0 |
| Full backend | 3341 | 3340 | 1 | 1 | 134.05 / 139.851 | 0 |

The warning is the existing Starlette/httpx deprecation. The full skip is the existing installed-Ultralytics conditional `tests_disease/test_integration_contracts.py::test_missing_ultralytics_never_silent_classifier_fallback`. Earlier intermediate full runs (3320, 3322 and 3337 passed, each 1 conditional skip and 1 warning, exit 0) predate later safety refinements and are not attributed to the final code; their logs are retained. An intermediate local editing command had a Python syntax error and made no edits; the corrected command succeeded. No test was skipped to hide a failure. Clean-host replay and `M3-B-RUNTIME-EXCEPTION-001` remain open.

## Status

```text
S1_R01_STRUCTURED_NUTRIENTS=PARTIAL
S1_R02_PAYLOAD_REENTRY=PARTIAL_PREPLANTING_MONITORING_FIXED
S1_R03_PATH_COVERAGE=PARTIAL
S1_R04_CONSUMER_INDEPENDENCE=PARTIAL
S1_RULE1_FIELD_MATRIX=PARTIAL
S1_ACTIVE_RULE2_V3_FIELD_MATRIX=PARTIAL
S1_NUTRITION_TEXTURE_COMPATIBILITY=PARTIAL
S1_COMPATIBILITY_DECISIONS=PARTIAL
S1_REQUIRED_OPTIONAL_HANDLING=PARTIAL
S1_JOURNEY_TESTS=PARTIAL
S1=NOT_READY
F02_B3_2=NOT_READY_PENDING_REMAINING_SLICES
F02_B4=NOT_STARTED
OWNER_HARDWARE_INVENTORY=UNCHANGED
CORE_COMPONENT_INTEGRITY=PRESERVED
FULL_BACKEND_REGRESSION=3340_PASSED_1_CONDITIONAL_SKIP_1_WARNING
PHYSICAL_ACTUATION=NOT_AUTHORIZED
MERGE=NOT_AUTHORIZED
```
