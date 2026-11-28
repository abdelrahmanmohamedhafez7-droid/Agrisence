# F02-B3.2-S1-R2 checkpoint — partial, not S1 closure

Starting HEAD `7392fcb196f3d6d47993402ab3f05165f20b0f88`. B3.1 `4d7d5c9dac8763d3fefc293c66b0040f2cd7a582` is an ancestor. This checkpoint retains R1 and **does not** assert S1 completion, independent-review readiness, an acceptance candidate, or B3.2 completion. S2–S5 and B4 were not started. Earlier NOT READY evidence remains intact. The following is a finite reviewed-so-far ledger, not a complete read inventory: `config/f02_b3_2_feature_contracts.json` → `s1_coverage_ledger` is generated deterministically and each row states its remaining gap. Eight rows identify real consuming functions, families, representations, applicability, existing contracts, decisions, boundaries and executable tests; the ledger test checks that functions and test files exist. It does not prove all their reads are inventoried.

## Changes and bounded verification

* `evaluate_request` now makes a non-mutating assessed soil copy before the global `greenhouse_request` guard, using the existing separators and decision summaries. It passes caller farm/plot and parsed comparison time to the diagnostic, not as authentication. Remaining request data and required soil fields remain guarded. Nutrition and texture are **not** executed by this backend; their data are not passed into Rule 1. The existing Rule 3/4 paths and registry selections are not changed.
* The existing shared S1 separator also isolates typed raw-only optional N/P/K, salinity and TDS, and typed direct/nested salinity/TDS; a matching raw fallback is suppressed when the corresponding typed measurement is rejected. Original objects remain available by identity through internal decisions. Legacy scalar precedence, unrelated scalars and default NPK mode are preserved; optional auxiliary engineering units remain unknown.
* A valid tomato greenhouse/vegetative/default-profile fixture with readings and an explicitly requested irrigation configuration was run before injection: Rule 1 `partial_assessment`, Rule 3 `insufficient_data`, Rule 4 `insufficient_data`; these are actual executions, **not** successful physical control or asserted complete scientific assessment. The parameterized tests inject three N/P/K values as structured, direct, nested, raw-only and coexisting scalar/structured inputs; they verify independent pH, Rule 3/4 status, serializable explicit exclusion, no typed value in the Rule 1 payload, original input, no pump command, actuation or irrigation persistence. Simultaneous N/P/K, texture and optional auxiliary cases also have tests. Required pH and unrelated greenhouse typed fields still fail closed. This is not exhaustive backend scope, provenance or method coverage.
* The three previously cited unmapped Rule 2 paths now map: `soil_result.soil_context.growing_medium`, `weather.current.temperature_2m`, and the actual configured `args[0].crops.tomato.environments.open_field.measurements.ph.min`. Exact nested weather extractor paths and soil context fields are covered. Crop/environment/soil min/max aliases are enumerated from the checked-in profile; they have category `profile_threshold`, no sensor quantity/unit and do not change or authenticate thresholds. Tests enumerate configured bounds and assert unrelated/made-up paths stay unmapped. Existing ambiguity detection is retained. This is **not** complete profile/schema/read coverage.

## Exact remaining blockers

The following executable reproduction uses the actual configured profile, whose pH methods and media are read by `rules.rule2_comprehensive._criterion_soil` and `assess_crop`. Run from the backend root:

```sh
/home/user/.cache/agrisence-b32/venv/bin/python - <<'PY'
import json
from preprocessing.feature_compatibility import _consumer_feature
p = json.load(open('config/profiles_dynamic_draft.json'))
e = p['crops']['tomato']['environments']['open_field']
assert e['measurements']['ph']['methods'] and e['allowed_media']
for path in ('args[0].crops.tomato.environments.open_field.measurements.ph.methods[0]',
             'args[0].crops.tomato.environments.open_field.allowed_media[0]',
             'weather.provenance.source'):
    print(path, _consumer_feature('rule2', path))
PY
```

All three return `rule2.unmapped_input`. The guard remains fail-closed for typed objects, but cannot report these actual contextual fields specifically. Complete the profile method/media and weather provenance/forecast families and audit all actual nested reads and signatures, exact contextual aliases, ambiguity and schema/profile coverage. The representative ledger does not meet the requested complete finite coverage ledger. Finish applicable field-level tests for greenhouse observations, structural/season/stage/lifecycle/method/nutrient/texture and provenance/history, and the requested method/unit/scope/freshness/quality and independent outcome axes across all applicable journeys. In particular, raw-only and optional auxiliary behavior has direct greenhouse tests but has not been shown across every applicable workflow; no Cartesian-product claim is made. No missing hardware, invented calibration, threshold change or authority escalation is a remedy.

## Status by requirement

| Area | Disposition |
|---|---|
| Shared handler | PARTIAL: R1 retained; raw-only N/P/K and optional salinity/TDS separated; full applicable-axis coverage open. |
| Direct greenhouse backend | PARTIAL: valid fixture and independent Rule 1/3/4 execution covered, explicit exclusion; full method/scope/provenance axes open. |
| R01 structured nutrients | PARTIAL: retained precedence and unavailability; full declaration/conflict coverage open. |
| R02 payload re-entry | PARTIAL: assessed copies for preplanting, monitoring and backend covered for selected cases; full applicable pathways open. |
| R03 contextual path coverage | PARTIAL: three named blockers resolved; exact remaining examples above. |
| R04 consumer independence | PARTIAL: selected six-journey and direct-backend paths demonstrated, not every requested axis. |
| Rule 1 / active Rule 2 field matrices and ledger | PARTIAL; ledger representative rather than complete; active v3 unchanged, historical/rollback selections unchanged. |
| Nutrition/texture | PARTIAL: structured precedence and selected typed isolation retained; complete combinations open. |
| Compatibility decisions / required-optional handling | PARTIAL: original identity and non-authority preserved; full method, provenance/history and applicability coverage open. |
| Six journeys | PARTIAL: prior and new focused tests pass, full applicability matrix remains open. |

`S1=NOT_READY`; `F02_B3_2=NOT_READY`; `F02_B4=NOT_STARTED`. No physical actuation or merge authorized. B3.1 evidence is never model-eligible; scope is not authentication. Local digest equality is not signature or physical proof, and eventual B4 must recheck inside its event transaction.

## Verification and preservation

The before/after local preflight passed (Python 3.12.12, Torch-first; no runtime rebuild); `pip check` passed. `pip freeze --all` before/after SHA-256 `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`, identical to R1. The separately captured ordinary `pip freeze` omits pip by default and is not comparable to `--all`. Before snapshots for 26 science and six core artifacts were copied from R1's final recorded checkpoint and independently checked at R2 start; after all 26 SHA-256 checks, all six component digests and protected registry/Rule2/inventory digests passed. Registry selections remain unchanged. Generator `--check` and `git diff --check` passed. Runtime exception `M3-B-RUNTIME-EXCEPTION-001`, clean-host replay and independent owner/reviewer obligations remain open.

Commands below were run from the backend root with separate private temporary SQLite DBs. Focused and full ran concurrently with independent DB paths; only one full R2 run was performed after the partial ledger review.

```sh
R=/home/user/.cache/agrisence-b32
d=$(mktemp -d); export AGRISENCE_DB_PATH="$d/app.sqlite"
export PYTHONPATH="$R/pytest-plugin:$PWD" PYTEST_PLUGINS=cp06_torch_first LD_LIBRARY_PATH="$R/deps/lib:$R/deps/lib64"
export YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2
P="$R/venv/bin/python"
$P -m pytest -q tests/test_f02_b3_2_s1_r2.py tests/test_f02_b3_2_s1_r1.py tests/test_f02_b3_2_s1.py tests/test_f02_b3_2_matrix.py tests/test_f02_b3_2_consumer_adapters.py tests/test_f02_b3_2_feature_compatibility.py tests/test_f02_b3_2_continuation.py tests/test_rule1_rule2_preplanting.py tests/test_p1_2_rule2_paths.py tests/test_six_journey_contracts.py tests/test_m3_c_nutrition_texture.py tests/test_m3_c_reference_and_criteria.py tests/test_m2_final_corrections.py tests/test_m1_weather_eligibility.py tests/test_m2_weather_units.py tests/test_outdoor_weather_screening_unified.py tests/test_p0_weather_provider.py tests/test_p1_1_provisional_weather.py tests/test_p1_1_weather.py --tb=short
$P -m pytest -q tests tests_disease --tb=short
$P -W ignore::SyntaxWarning scripts/generate_f02_b3_2_partial_matrix.py --check
```

| Group | Collected | Passed | Skipped | Warnings | pytest / wall | Exit |
|---|---:|---:|---:|---:|---:|---:|
| Prior 452 plus R2 | 479 | 479 | 0 | 1 | 5.41 / 9.733 s | 0 |
| Full backend | 3368 | 3367 | 1 | 1 | 131.88 / 137.670 s | 0 |

The conditional skip remains `tests_disease/test_integration_contracts.py::test_missing_ultralytics_never_silent_classifier_fallback`; warning is the existing Starlette/httpx deprecation. Logs and snapshots are under `docs/M3/evidence/f02-b3-2-s1-r2/`. No test was weakened or skipped to conceal a failure. Original dirty checkout HEAD, status and binary diff fingerprints rechecked unchanged; no original files intentionally changed.
