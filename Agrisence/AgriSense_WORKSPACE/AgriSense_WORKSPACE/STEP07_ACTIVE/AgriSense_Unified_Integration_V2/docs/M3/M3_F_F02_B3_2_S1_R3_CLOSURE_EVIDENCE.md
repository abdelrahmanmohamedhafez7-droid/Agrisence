# F02-B3.2-S1-R3 — partial checkpoint, not closure

Start `25bd1c24b7c214f2b4d4165591f67ce8176a7d38`; retained R2 and earlier evidence. **S1 is NOT READY for independent-review completion**: the checked-in profile coverage is substantially expanded, but validator-supported dynamic contexts and a complete independently audited ledger are not finished. This is not an acceptance candidate. S2–S5 and B4 were not started. See the exact executable gaps below. Prior NOT READY records are retained.

## Contract-driven progress and independently checked scope

The existing generator now uses bounded profile vocabulary plus deterministic enumeration of checked-in crop/environment/stage identities. It covers metadata, supported environments, media, soil methods, units, interpretation, references, review/calibration descriptions, weather requirements, greenhouse daypart bounds and CO2/DLI targets; it also covers explicit weather source/provider/freshness, forecast field/unit families, effective-location provenance, soil result context, observations and selection. Existing configured soil thresholds remain their existing `profile_threshold` contracts; configuration, methods and metadata use explicit `non_measurement` dispositions and never become observations. Unknown Rule 2 physical-quantity semantics are no longer described as unknown *training* semantics. This does not authenticate profiles or grant physical authority. Existing exact aliases remain anchored; unsupported unrelated paths fail closed.

`tests/test_f02_b3_2_s1_r3.py` independently walks the checked-in profile and checks each actual leaf's expected semantic category, validates the profile, checks actual function signatures, tests actual weather wind-key contracts, and performs missing-alias, collision and incorrect-category mutation checks. `s1_contract_coverage` adds 11 semantic probes (consumer, boundary, category, type/unit, validation, missing behavior, disposition and executable test) alongside the existing eight-row historical ledger. These probes are **not** the full independently derived S1 read inventory; function existence and record counts alone are not a completeness proof. The captured `coverage-audit.txt` gives:

* 20 checked-in crop entries; 1,736 concrete profile leaf paths; 0 unmapped and 0 ambiguous **within that checked-in leaf corpus**. Tests separately cover representative weather, observation, reference registry and soil result fields. This is not a global zero-unmapped or zero-ambiguity claim.
* Unsupported unrelated keys and fabricated crop paths without relevant context remain unmapped and fail closed; the mutation test verifies a conflicting mapping raises `ValueError` rather than silently picking one.
* Known unmapped dynamic families: **at least two concrete paths** below, and the total over all validator-permitted profiles is not established. Their diagnostic mapping is incomplete; typed evidence remains unavailable and is not passed through as an executable scalar.

The S1 shared separator and backend integration are retained. New tests exercise raw-only phosphorus, auxiliary TDS with fallback, and simultaneous nested phosphorus/raw fallback, structured nutrient and particle-size evidence over all six workflow journeys. Existing R2 tests exercise the direct greenhouse backend separately; it does not run nutrition or texture. A sequential-helper test verifies direct and nested separation retain the exact objects, no duplicate disposition and no raw fallback. Existing structured/bare/raw precedence tests remain. Monitoring remains direct Rule 1 without Rule 2; preplanting does not execute irrigation or disease. Tests are synthetic, not hardware commissioning or actuation.

Soil moisture typed diagnostics now call the existing Rule 2 `_moisture_method_compatibility` policy using only method and unit metadata, without extracting rejected numeric values: calibrated capacitance is only *reported comparable, unverified*, generic capacitance, gravimetric lacking conversion/density, and tensiometer against VWC are provisional, and unknown methods incompatible. Existing Rule 2 tests demonstrate the documented gravimetric conversion prerequisites; the diagnostic cannot establish missing bulk-density evidence. Existing EC checks and exact conversion diagnostic remain. All B3.1 objects remain unavailable and non-model-eligible. No thresholds or engine scoring were changed.

## Exact unfinished software obligations

1. Existing aliases for crop and stage identities are enumerated from the checked-in profile. The validator and active Rule 2 can also consume other structurally valid crop/stage names. The following valid, synthetic profile reproductions are **not** claims of an approved or physically verified new crop. They demonstrate the dynamic contract coverage gap and never authorize typed evidence:

   ```sh
   /home/user/.cache/agrisence-b32/venv/bin/python - <<'PY'
   import copy, json
   from rules.profile_validator import validate_profiles
   from preprocessing.feature_compatibility import _consumer_feature
   p=json.load(open('config/profiles_dynamic_draft.json'))
   p['crops']['custom_review']=copy.deepcopy(p['crops']['tomato'])
   p['crops']['custom_review']['metadata']['id']='custom_review'
   air=p['crops']['tomato']['environments']['greenhouse']['environmental_requirements']['air']
   air['flowering']=copy.deepcopy(air['vegetative'])
   assert validate_profiles(p)['valid']
   for path in (
       'args[0].crops.custom_review.environments.open_field.measurements.ph.min',
       'args[0].crops.tomato.environments.greenhouse.environmental_requirements.air.flowering.day.t[0]'):
       print(path, _consumer_feature('rule2',path))
   PY
   ```

   Both print `rule2.unmapped_input`. Finish schema-aware dynamic identity handling without accepting unrelated dictionary keys, treating structural profile validation as scientific approval, or changing the protected engine. Independently verify known supported dynamic criteria, crop/stage combinations and collisions. The 1,736-leaf audit does not cover them.
2. Complete an independent read inventory and finite applicability ledger for all actual S1 consumers, including dynamically read values, all S1 contract categories/type/unit/validation/missing behavior and actual workflow boundaries. The 11 probes and checked-in profile-leaf oracle are useful but not exhaustive. Confirm the exact applicability and coverage of nutrition/texture conflicts, source/profile history, stale/future/scope/provenance and existing freshness policy across shared implementations and each applicable entry point. Do not require an unrelated Cartesian product or invent physical evidence.
3. Final full regression is intentionally **not run for this R3 checkpoint**: the requested precondition was inspection of the ledger and closure of unfinished software obligations before the final full run. The prior R2 full result is historical, not a test of this checkpoint. Run the full suite only after those obligations are resolved; retain the existing conditional skip and supported runtime.

## Individual S1 obligation dispositions

| Requirement | Disposition |
|---|---|
| 1–3 retention, runtime and baseline | IMPLEMENTED AND VERIFIED locally; portable clean-host obligation and independent owner/reviewer runtime exception remain open. |
| 4 consumer surface | INCOMPLETE: selected actual functions, signatures, profile structures, source checks and runtime journeys audited; complete read inventory remains open. |
| 5 Rule 1 field matrix | INCOMPLETE: numeric ranges/raw and key context covered; exhaustive independent metadata/applicability inventory not demonstrated. |
| 6 active Rule 2 v3 | INCOMPLETE: checked-in profile fields covered; validator-supported dynamic crop/stage examples above remain unmapped. |
| 7 dimensional/method compatibility | PARTIAL: EC exact conversion and existing EC/moisture policy checks verified; typed objects unavailable, physical calibration not established. Additional full source/history axes remain open. |
| 8 path mappings | INCOMPLETE: R2 named method, media, provenance paths fixed; dynamic paths above remain unmapped. No general collision-free completeness claim. |
| 9 decisions | INCOMPLETE: non-measurement categorization and moisture diagnostics improved; complete profile-history/source diagnostics not yet independently verified. |
| 10 required/optional handling | PARTIAL: sequential helper identity, three integration boundaries and six selected journeys tested; complete applicable diagnostic/failure axes remain open. |
| 11 registry architecture | IMPLEMENTED AND VERIFIED: pinned selections and six hashes preserved; no replacement or re-pin; monitoring retains direct Rule 1 semantics. |
| 12–13 six journeys and applicability coverage | INCOMPLETE: applicable shared and integration cases expanded; finite full obligation/axis proof remains open. |
| 14 verification | INCOMPLETE: focused checkpoint passes; final full suite intentionally deferred pending ledger closure. R2 full is historical only. |
| 15–17 evidence, restrictions and reporting | PARTIAL: this evidence and progress appended; no acceptance, B4, physical authorization, PR or merge. Completion statuses below are honest rather than inferred from counts. |

## Test commands and integrity

From backend root, in a fresh disposable private database per process:

```sh
R=/home/user/.cache/agrisence-b32
d=$(mktemp -d); export AGRISENCE_DB_PATH="$d/app.sqlite"
export PYTHONPATH="$R/pytest-plugin:$PWD" PYTEST_PLUGINS=cp06_torch_first LD_LIBRARY_PATH="$R/deps/lib:$R/deps/lib64"
export YOLO_AUTOINSTALL=False CUDA_VISIBLE_DEVICES=-1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TF_NUM_INTRAOP_THREADS=1 TF_NUM_INTEROP_THREADS=1 TF_CPP_MIN_LOG_LEVEL=2
P="$R/venv/bin/python"
$P -m pytest -q tests/test_f02_b3_2_s1_r3.py tests/test_f02_b3_2_s1_r2.py tests/test_f02_b3_2_s1_r1.py tests/test_f02_b3_2_s1.py tests/test_f02_b3_2_matrix.py tests/test_f02_b3_2_consumer_adapters.py tests/test_f02_b3_2_feature_compatibility.py tests/test_f02_b3_2_continuation.py tests/test_rule1_rule2_preplanting.py tests/test_p1_2_rule2_paths.py tests/test_six_journey_contracts.py tests/test_m3_c_nutrition_texture.py tests/test_m3_c_reference_and_criteria.py tests/test_m2_final_corrections.py tests/test_m1_weather_eligibility.py tests/test_m2_weather_units.py tests/test_outdoor_weather_screening_unified.py tests/test_p0_weather_provider.py tests/test_p1_1_provisional_weather.py tests/test_p1_1_weather.py --tb=short
$P -W ignore::SyntaxWarning scripts/generate_f02_b3_2_partial_matrix.py --check
```

Final R3 focused collection **519**, **519 passed**, 0 skipped, 1 existing Starlette/httpx warning, pytest 9.25 s / wall 13.139 s, exit 0. An earlier R3 focused checkpoint 517 passed before later generator/test changes; it is not the final result. Initial development tests had two failures because B3.1 `SourceEvidence` rejects mismatched kind/unit at construction; tests were corrected to use the existing permissive diagnostic `Quantity` and explicitly assert dimensional mismatch. No tests were weakened or skipped. R2 historical full: 3367 passed, 1 existing conditional Ultralytics skip, 1 warning, exit 0, but it predates R3 and is not an R3 full result.

Runtime preflight before/after and `pip check` pass on the retained Python 3.12.12 runtime, no rebuild; `pip freeze --all` SHA-256 before/after `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`. The 26 frozen scientific artifacts, six registered artifact digests, active/rollback selections, registry, downstream Rule 2, and owner inventory V2 match before/after. Original dirty checkout: HEAD `fb77eb64c9ed0a7b7c25fb7b9a27614098ae57bd`, status SHA `4c16af753b11c316510bbcf387737aa260eabb4b7aed36ab3bb4a51bdfdfdff2`, binary diff SHA `773cd58332c01f0d1955c5c90375eda24dd2f0f9714cb1c2ef85962e6b7472fd`, untracked content manifest SHA `13b4cfccaf32f98be15f5accc9ab655737b0bb69a2fa411778de9d80494a6c71`, unchanged. Evidence logs under `docs/M3/evidence/f02-b3-2-s1-r3/`; matrix generator check passed. Clean-host runtime portability and `M3-B-RUNTIME-EXCEPTION-001` remain open.

```text
S1_SHARED_SOIL_HANDLER=PARTIAL
S1_DIRECT_BACKEND_INTEGRATION=PARTIAL
S1_RULE1_FIELD_MATRIX=PARTIAL
S1_ACTIVE_RULE2_V3_FIELD_MATRIX=PARTIAL
S1_DETERMINISTIC_COVERAGE=PARTIAL
S1_UNMAPPED_KNOWN_FIELDS=AT_LEAST_2_DYNAMIC_PROFILE_EXAMPLES_TOTAL_NOT_ESTABLISHED
S1_AMBIGUOUS_MAPPINGS=0_IN_CHECKED_IN_PROFILE_LEAF_CORPUS_GLOBAL_NOT_ESTABLISHED
S1_NUTRITION_TEXTURE_COMPATIBILITY=PARTIAL
S1_COMPATIBILITY_DECISIONS=PARTIAL
S1_REQUIRED_OPTIONAL_HANDLING=PARTIAL
S1_JOURNEY_TESTS=PARTIAL
S1_R01_STRUCTURED_NUTRIENTS=PARTIAL
S1_R02_PAYLOAD_REENTRY=PARTIAL
S1_R03_PATH_COVERAGE=PARTIAL
S1_R04_CONSUMER_INDEPENDENCE=PARTIAL
S1=NOT_READY
FULL_BACKEND_REGRESSION=NOT_RUN_R3_LEDGER_INCOMPLETE
OWNER_HARDWARE_INVENTORY=UNCHANGED
CORE_COMPONENT_INTEGRITY=PRESERVED
F02_B3_2=NOT_READY_PENDING_REMAINING_SLICES
F02_B4=NOT_STARTED
PHYSICAL_ACTUATION=NOT_AUTHORIZED
MERGE=NOT_AUTHORIZED
```
