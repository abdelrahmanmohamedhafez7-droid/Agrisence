# G01/G02 source-callsite analysis (bounded supplement)

**Disposition: working source analysis only; not a complete independent inventory, independent review, proof of global closure, or S3 acceptance.** This supplement records bounded source observations for the current checkout, and makes source-to-condition gaps explicit. It does not replace or silently complete `g01-g02-independent-source-inventory.json`.

- Checkout: branch `arena/39adb68d-agrisence`, HEAD `a9ffd06c99dd5bdb79cd043aca519c9f525ab239`.
- Method: read-only Python AST inspection of backend Python sources and targeted source/schema reads; no test was run for this supplement.
- The pinned inventory remains `INCOMPLETE`, `independent_derivation_complete=false`, `independent_review_status=PENDING`, `condition_coverage_status=UNESTABLISHED`, and has an empty `condition_coverage` list. All 22 manifest conditions remain `BOUNDED_ONLY`; both global obligations remain `UNESTABLISHED`.
- File and method locations below are source observations at this HEAD. They are not a proof that dynamic imports, runtime dispatch, future code, or all reachable inputs have been exhausted.

## 1. Direct guard-call inventory observed in source

A static AST scan found **33 direct `guard_consumer_evidence(...)` calls** in backend Python source. Nineteen use the nine S3 labels in the condition manifest; fourteen are other Rule/legacy guards outside that nine-consumer scope. The count is a bounded scan, not an independently reviewed closed-world inventory.

### Nine S3 consumer labels — 19 guard sites

| Consumer | Guard source site(s) | Method / function |
|---|---|---|
| `rule4_simulation` | `services/rule4_simulation.py:545` | `simulation_irrigation_decision` |
| `greenhouse_request` | `rules/backend_adapter.py:346` | `evaluate_request` |
| `irrigation` | `api/unified_workflow.py:363` | `_independent_rule4` |
| `water_source` | `services/water_source.py:306` | `resolve_water_source` |
| `pump_create` | `services/pump_simulation.py:1492` | `PumpSimulation.create_operation` |
| `pump_policy` | `services/pump_simulation.py:1882` | `PumpSimulation.set_policy` |
| `pump_transition` | `services/pump_simulation.py:1967` | `PumpSimulation.transition` |
| `ventilation` | `services/vent_controller.py:1124` | `evaluate_vent_decision` |
| `vent_lifecycle` | `services/vent_simulation.py:784, 1814, 2033, 2237, 2627, 2913, 3007, 3190, 3283, 3452, 3559` | `initialize_state`, `activate_override`, `release_override`, `create_operation`, `assess_operation_safety`, `acknowledge_operation`, `start_operation`, `mark_result_pending`, `confirm_result`, `fail_operation`, `cancel_operation` |

### Other direct guard sites found (outside the nine S3 labels)

- `rule1`: `api/unified_workflow.py:1140`; `rules/backend_adapter.py:43`; `services/preplanting_service.py:17,439`.
- `rule2`: `services/preplanting_service.py:21,440`.
- `rule3`: `rules/backend_adapter.py:39`.
- `rule4`: `rules/backend_adapter.py:56`.
- `nutrition`: `api/unified_workflow.py:1174`; `services/preplanting_service.py:560`.
- `texture`: `api/unified_workflow.py:1188`; `services/preplanting_service.py:573`.
- `preplanting`: `services/preplanting_service.py:441`.
- `rule5`: `agrisense/rules_bridge.py:89`.

These other calls do not become S3 consumers merely because they share the guard helper. Conversely, the Rule2 and preplanting sites are relevant source/delegation context for the Rule2 dynamic grammar in G02-06/G02-07.

## 2. Entry signatures and values supplied to the guard

Parameter lists and defaults below are source-derived; type annotations are abbreviated in some rows for compactness, and keyword-only markers/defaults relevant to binding are retained. The source ranges identify the exact declarations; callsite line numbers above identify the guard invocation. Guard argument lists are the values explicitly passed by those entrypoints, not every field that may be read downstream.

| Consumer / source line | Current callable signature | Guard input roots |
|---|---|---|
| `rule4_simulation` (`rule4_simulation.py:513-584`, guard 545) | `simulation_irrigation_decision(crop, stage, medium, moisture, water_level, dose, state, *, method, now=None, profile_file=DEFAULT_PROFILE_FILE, max_age_s=DEFAULT_MOISTURE_MAX_AGE_S, tank_max_age_s=DEFAULT_TANK_MAX_AGE_S, tank_unit=None, low_tank_pct=5.0, actual_flow_ml=None, flow_tolerance_pct=15.0, require_flow_feedback=False, simulation_profiles=None, environment='greenhouse', water_source=None)` | All listed parameters, including `simulation_profiles` and `water_source`. |
| `greenhouse_request` (`backend_adapter.py:325-564`, guard 346) | `evaluate_request(request: dict[str, Any])` | Whole `request` plus internal `_assessment_context`. |
| `irrigation` (`unified_workflow.py:343-882`, guard 363) | `_independent_rule4(item: WorkflowRequest)` | `item.irrigation` only; effective scope and persisted state are resolved afterwards. |
| `water_source` (`water_source.py:295-355`, guard 306) | `resolve_water_source(spec: Any, *, now=None, tank_max_age_s=600, low_tank_pct=5.0)` | `water_source=spec`, `now`, `tank_max_age_s`, `low_tank_pct`. |
| `pump_create` (`pump_simulation.py:1468-1857`, guard 1492) | `create_operation(self, *, event_id, farm: Optional[str], plot: Optional[str], crop, stage, environment, irrigation, simulation=None, simulation_confirmed=None, now=None, payload=None)`; `farm` and `plot` are required keyword-only parameters whose values may be `None` | All non-`self` parameters. |
| `pump_policy` (`pump_simulation.py:1867-1960`, guard 1882) | `set_policy(self, *, event_id, farm=None, plot=None, max_daily_ml, max_cycle_ml, max_run_s, nominal_flow_ml_per_min, tolerance_pct=None, reason=None, now=None)` | All non-`self` parameters. |
| `pump_transition` (`pump_simulation.py:1963-2283`, guard 1967) | `transition(self, operation_id, *, event_type, event_id, expected_version, now=None, evidence=None, farm=None, plot=None, simulation=None, simulation_confirmed=None)` | All non-`self` parameters. |
| `ventilation` (`vent_controller.py:1072-1800`, guard 1124) | `evaluate_vent_decision(*, crop, stage, local_dt, air_t, air_rh, environment='greenhouse', outside_t=None, outside_rh=None, forecast=None, weather_safety=None, reported_state=None, policy=None, farm=None, plot=None, window=None, reference_now=None, rule3_result=None, co2=None, ppfd_series=None, soil_result=None, light_conversion_info=None, ppfd_log='24h', profile_data=None, profile_file=None)` | All listed parameters, including the internal profile and Rule3 inputs. |

The eleven lifecycle signatures and their guard lines are:

| Guard site | Callable signature (excluding `self`) |
|---|---|
| `vent_simulation.py:784` | `initialize_state(farm=None, plot=None, *, state, quality='ok', initialization_evidence, event_id, simulation=None, simulation_confirmed=None, window=None, now=None)` |
| `vent_simulation.py:1814` | `activate_override(*, farm, plot, window, requested_position, operator, reason, duration_s, event_id, now=None, simulation=False, simulation_confirmed=False)` |
| `vent_simulation.py:2033` | `release_override(*, override_id, event_id, farm, plot, window, expected_version, now=None, operator=None, simulation=False, simulation_confirmed=False)` |
| `vent_simulation.py:2237` | `create_operation(*, event_id, farm, plot, crop, stage, environment, air_t, air_rh, outside_t=None, outside_rh=None, weather_safety, desired_state=None, window=None, manual_override_id=None, now=None, simulation=None, simulation_confirmed=None)` |
| `vent_simulation.py:2627` | `assess_operation_safety(*, operation_id, farm, plot, window, air_t, air_rh, outside_t=None, outside_rh=None, weather_safety, now=None)` |
| `vent_simulation.py:2913` | `acknowledge_operation(*, event_id, operation_id, farm=None, plot=None, expected_version, simulation=None, simulation_confirmed=None, window=None, now=None)` |
| `vent_simulation.py:3007` | `start_operation(*, event_id, operation_id, farm=None, plot=None, expected_version, air_t, air_rh, outside_t=None, outside_rh=None, weather_safety, simulation=None, simulation_confirmed=None, window=None, now=None)` |
| `vent_simulation.py:3190` | `mark_result_pending(*, event_id, operation_id, farm=None, plot=None, expected_version, simulation=None, simulation_confirmed=None, window=None, now=None)` |
| `vent_simulation.py:3283` | `confirm_result(*, event_id, operation_id, farm=None, plot=None, expected_version, reported_state, reported_quality, evidence_timestamp, provenance, simulation=None, simulation_confirmed=None, window=None, now=None)` |
| `vent_simulation.py:3452` | `fail_operation(*, event_id, operation_id, farm=None, plot=None, expected_version, reason, evidence=None, simulation=None, simulation_confirmed=None, window=None, now=None)` |
| `vent_simulation.py:3559` | `cancel_operation(*, event_id, operation_id, farm=None, plot=None, expected_version, reason=None, simulation=None, simulation_confirmed=None, window=None, now=None)` |

The callsites pass every non-`self` parameter to the common guard in these methods. Per-signature enumeration is stronger than the retained one-oracle-per-family checks, but it is still not complete parameter-to-supported-path proof: no independent review or exhaustive source-read reconciliation has occurred.

## 3. Caller/delegation observations and ordering

Static production call expressions observed for the scoped paths:

- `api/app.py:2588` calls `rules.backend_adapter.evaluate_request` from `run_cycle`.
- `api/app.py:896,942` call pump `create_operation` and `transition` from the pump simulation endpoints.
- `api/app.py:1907,1973,2010,2017,2029,2036,2045,2053,2080,2147,2170` call the eleven ventilation lifecycle methods from their API handlers. `api/app.py:1943,2365` call the vent controller from the vent endpoint and cycle workflow.
- `api/unified_workflow.py:1365` calls `_independent_rule4`; that helper calls `simulation_irrigation_decision` at line 738 when using the simulation branch. Independently, `PumpSimulation.create_operation` calls `_recompute_decision` at `services/pump_simulation.py:1565`; `_recompute_decision` calls `simulation_irrigation_decision` at line 1392.
- Pump service calls to water-source resolution occur at `services/pump_simulation.py:243,256,2342`; simulation Rule4 calls it at `services/rule4_simulation.py:353`.
- `VentSimulation.create_operation`, `.assess_operation_safety`, and `.start_operation` call the vent controller at `services/vent_simulation.py:2392,2653,3113`.
- A source-wide AST call scan found **no direct production call expression** to `PumpSimulation.set_policy` outside its method definition. This is not proof that reflection or another runtime dispatch cannot call it; the service method is still a direct guarded boundary and is covered by the bounded policy tests. Reachability from a public route remains unestablished.

Rule2 delegation is a material inventory gap that is not visible from the nine S3 labels alone:

1. `api/app.py:671` and `api/unified_workflow.py:1010` call `services.preplanting_service.evaluate_preplanting`. That function calls `evaluate_crops` at `services/preplanting_service.py:534`; the wrapper at line 21 guards consumer `rule2`, then calls `services.core_component_registry.invoke('rule2', ...)`.
2. `config/core_component_registry.json` selects `rule2_comprehensive_v3` as active. It is a `reviewed_rule_plugin_v1` entry for `components/team_rule2/rule2_comprehensive_v3/rule2_comprehensive_v3.py`, with a pinned artifact digest.
3. That active plugin delegates to `rules.rule2_comprehensive.evaluate_crops`; the registry verifies the plugin artifact before loading it.
4. The current ten-file `source_files` list in the pinned independent inventory includes `rules/rule2_comprehensive.py` and `rules/profile_validator.py`, but does **not** include `config/core_component_registry.json`, `config/f02_b3_2_feature_contracts.json`, `services/core_component_registry.py`, `services/preplanting_service.py`, the active plugin wrapper, or `api/app.py`. This source identity scope is not sufficient to establish the complete Rule2 delegation path.

Observed guard ordering is not uniform in the greenhouse adapter:

- `evaluate_request` type-checks that the request is a dict, may call optional Rule1/S1 separation on `context.soil_analysis`, and may replace `request` with a shallow-copied/cleaned version before the `greenhouse_request` guard. The guard then runs **before** API-version and mode checks. Thus those optional pre-guard paths need their separate D/S1/S2 dispositions; they are not evidence that the guard saw the original whole request unchanged.
- `_independent_rule4`, `resolve_water_source`, both pump lifecycle methods, `set_policy`, `simulation_irrigation_decision`, `evaluate_vent_decision`, and the eleven vent lifecycle methods invoke the guard before their ordinary argument checks, lookups, database transactions, or consumer evaluation. In `assess_operation_safety`, the later store access is read-only; it is not an actuator command.
- For the nine scoped labels, the shared guard recognizes the configured evidence classes and traverses dictionaries, lists, tuples, selected `Reading` fields, and consumer-specific `Result` fields. It raises `EvidenceNotEligible` with the original object retained in the compatibility decision; `Result.status` is deliberately not traversed universally. It does not coerce evidence into scalars, authenticate it, approve a profile, or grant model/actuator authority. Ordinary non-evidence input at these nine boundaries continues to the existing consumer validation and error paths. Other guard labels have separate special cases (for example, Rule2 rejects simultaneous positional and keyword profile roots).

## 4. Source-backed applicability, errors, and authority boundaries

These are implementation contracts, not a claim that every branch has independent test coverage:

- **Greenhouse request:** supported mode is V1 `greenhouse_monitoring`. The optional soil evidence split precedes the guard; after it the adapter validates `api_version`, mode, objects, readings and context. Invalid request structure raises `ValueError` through the existing path. The guard itself is not the API schema validator.
- **Workflow irrigation:** `WorkflowRequest` forbids extra fields and validates irrigation input as exactly one of structured `water_source` or legacy `water_level`, with tank sub-branch structure. `_independent_rule4` guards only `item.irrigation`, then resolves effective scope and persisted state. Source docstrings state client `state` is an untrusted claim, server-persisted state/policy is authoritative, and this helper is evaluate-only/read-only. This does not authenticate farm/plot identity.
- **Water source:** `resolve_water_source` guards first, then returns an unknown/fail-closed result for malformed time/specification; supported source branches are tank, network, and alternative. A tank requires exactly one of `level_pct` or `float_switch`; tank age, timestamp, quality, source, and low-threshold logic are validated in branch helpers. The helper returns availability/provenance, not pump authorization.
- **Pump simulation:** `create_operation` and `transition` require literal `simulation is True` and `simulation_confirmed is True` after the guard, validate scope/version/event identity and bind server-recomputed decisions/policies before database writes. `set_policy` is an audited persistent policy change, validates positive operational limits/tolerance/reason and disallows changes during an active operation. It does not expose caller control of the server-governed hard safety parameters listed in its source. The module implements a software simulation ledger, not hardware actuation.
- **Rule4 simulation:** the public simulation entry guards before checking for the explicit `simulation_profiles` map. The selected profile must match medium and method uniquely; the simulation path enforces `%VWC` and bounded thresholds and labels the result provisional/software-only. Public result shaping sets `automatic_actuation=False`; no production or hardware authority is established.
- **Vent controller/lifecycle:** the controller is documented read-only; forecast is diagnostic, `reported_state` is an internal projection, and profile/Rule3 inputs are internal service inputs, not public approval claims. Mutating lifecycle methods apply explicit double opt-in, version/scope/event controls, and persist simulated state/events; `assess_operation_safety` is the separately scoped read-only assessment path. Source docstrings explicitly deny physical command authority. Error behavior is a mixture of `VentContractError` / `VentSimulationError` at lifecycle boundaries and blocked/insufficient-data decisions in the read-only controller; the finite proof nodes cover only their declared branches.

## 5. Dynamic grammar and structured-key observations

### Rule2

- The compatibility configuration currently has **172 Rule2 dynamic grammar entries across 20 features**. Dynamic roots include `crops`, `reference_registry`, and `schema_version`.
- `rules/profile_validator.py:33-377` accepts a nonempty crop mapping; crop keys must be nonempty strings. Supported environments are the exact `open_field` and `greenhouse` set and must be declared in each crop's supported list. Environmental stage keys are iterated from profile mappings without an explicit closed stage vocabulary. The validator requires/checks `day` and `night`, but does not reject additional daypart keys; the resolver's `$period` token itself accepts any nonempty string. Measurement dictionaries are iterated generically rather than restricted to a closed set of measurement names. Measurement/applicability lists are checked as lists and accessed by integer indices. The registry must be an object; reference-list values must be strings present in it, but registry key types themselves are not explicitly constrained by the validator. The validator also does not reject every unknown metadata/measurement/reference field, while the compatibility grammar maps only its declared path families.
- The resolver is narrower than some validator domains: `$crop`, `$environment`, `$stage`, `$period`, and `$reference` currently require nonempty strings (with `$environment` additionally restricted to a declared `open_field`/`greenhouse` value); `$index` requires an integer `>= 0` and rejects booleans. Missing dynamic keys are not invented. Non-string stage/registry keys accepted by portions of the validator are therefore unmapped by the dynamic resolver, which is fail-closed for typed evidence but remains a domain to document. For dynamic resolution, `validate_profiles` is considered mapped when `valid is True`; `production_ready` is not required, so structural validity is not agronomic approval.
- The retained R4 test asserts 1,736 concrete crop-profile leaves resolve through the declared grammar. A separate read-only check during this review found 31 current registry entries × 12 fields = **372 current reference leaves**, all resolving to `rule2.reference_metadata`. This is only a corpus fact, not a structural proof.
- Rule2 static aliases contain 3,269 crop-root patterns and 372 reference-root patterns that encode dotted identifiers as nested display-path segments. A bounded pattern-to-template comparison found each of the 3,269 crop aliases' canonical witness maps to the same single feature in the dynamic grammar. The 372 reference aliases describe flattened/nested display paths; the checked-in profile instead stores dotted reference IDs as one dictionary key, rendered by `_path_child` with a quoted bracket segment. In the 372 current registry paths, no static alias regex matched that bracket-quoted form; the structured `$reference` grammar resolved all 372 to `rule2.reference_metadata`. This does not prove all validator-admissible registry-key/path forms or nested-vs-flat intersections.
- The retained R25 Rule2 static/dynamic test walks the crop corpus; it does not itself establish a validator-derived infinite-key proof. The active plugin/registry path noted in §3 also needs to be included in the reviewed source identity set.

### Ventilation

- The config contains **63 ventilation grammar entries across 17 features**. `_validate_crop_stage`, `_profile_targets_for_daypart`, and `_rule3_settings` are the active source validators/selectors.
- The controller requires greenhouse environment, lowercases/strips the requested crop for profile lookup, resolves modern `crops.*.environments.greenhouse` and legacy `crops.*.greenhouse` profile branches, then modern `environmental_requirements.air` and legacy `air`. The requested stage is selected from the stage mapping. Day/night selection is local-time based; target `t` and `rh` are length-two lists, finite numeric, strictly ordered; RH is bounded to 0..100. Rule3 settings are read from a finite key/default table and must be finite nonnegative values.
- The dynamic context helper distinguishes selected from unselected crop/branch/stage/daypart paths. This is a bounded selected-context classifier, not profile approval. Current dynamic tokens permit nonempty crop strings and indices; `$vent_stage` accepts a hashable key present in the selected stage mapping without a closed vocabulary/type check.
- The expanded R6 proof group now binds the matrix oracles to real validators and the public guard: current/legacy crop and air layouts, modern-branch precedence/fallbacks, normalized crop selectors, representative string/integer/bool/`None`/tuple stage keys, day/night selection boundaries, valid and invalid list indices, missing targets, and selected versus unselected typed carriers. Its ventilation target case matrix has 192 executions on the current test set. This is stronger bounded evidence, not a proof for every Python key object or a complete nested dynamic/static intersection; the global condition remains `BOUNDED_ONLY`.

### Simulation profiles

- The config currently has **8 fields**: `media`, `method`, `unit`, `start`, `target`, `stop`, `key`, `source`. `simulation_profile_for` selects only when exactly one entry matches both `media` and `method`; current API inputs are dictionaries and direct Python callers are not constrained to JSON string keys.
- The JSON loader validates `media`, `method`, `%VWC`, `start/target/stop`, and `source`; direct public simulation inputs go through a separate runtime path. The guard maps only a profile entry and these eight fields; unknown deeper children are unmapped and remain fail-closed for typed evidence.
- **Reproduced direct-key applicability:** the direct API accepts tuple keys (R7's `KEY_CASES` sends a tuple-keyed map to `simulation_irrigation_decision`). Distinct keys `(b'x',)` and `("b'x'",)` collided under the old `json.dumps(..., default=repr)` display; the same mechanism also collides for `(1+2j,)` and `("(1+2j)",)`. `_path_child` now type-tags tuples containing non-JSON components, while retaining the prior display for ordinary JSON-safe tuples. R8 checks both colliding pairs at the actual guard entry, preserves each original evidence object, and asserts non-authorization. This is not a canonical serializer for arbitrary custom objects: distinct same-class keys with identical `repr` may still share diagnostic display, although structured `segments` retain the original key. The expanded R8 proof group passed on the temporary Python 3.11.2 development environment; it is not approved-runtime evidence.
- The JSON loader's string-ID key domain remains separate from direct Python callers. The direct mapping selector applies ordinary Python dict semantics (including equality-based key collapse) and only returns a selected profile for exactly one `media`/`method` match.
- The public simulation function's post-decision metadata loop takes the first matching profile, whereas `simulation_profile_for` returns a profile only for exactly one match. Duplicate-match behavior is therefore a distinct source branch that should have an explicit condition if deemed in scope; this observation alone is not a production-defect finding or a reason to widen authority.

## 6. Condition-by-condition source pointer and unresolved gap

For every row below, the **exact mandatory pytest node names** are in `g01-g02-global-condition-manifest.json` at `conditions[<ID>].required_proof_nodes`; the companion crosswalk enumerates them under §2 (G01) and §3 (G02). The G02-08 and G02-09 bindings were expanded alongside the tests. The focused R6/R8 proof groups ran on the temporary Python 3.11.2 development environment; results and the approved-runtime limitation are recorded in §7.

| Condition / proof group | Source boundary observed in this analysis | Remaining gap (condition is still `BOUNDED_ONLY`) |
|---|---|---|
| `G01-01` / `independent_nine_consumer_path_oracle` | 19 scoped guard sites in §1; signatures in §2; `guard_consumer_evidence` and `_consumer_feature`. | Current AST observations are not an independently reviewed closed-world caller/signature/path inventory; source identity and all dynamic/import/delegation paths are incomplete. |
| `G01-02` / `simulation_and_greenhouse_semantics` | `simulation_irrigation_decision:545`; `evaluate_request:346`. | Optional pre-guard soil separation, API validation order, simulation branches, and all supported request intersections are not bound bidirectionally for every source family. |
| `G01-03` / `pump_policy_and_water_source_semantics` | `set_policy:1882`; `resolve_water_source:306`; pump helper calls at 243/256/2342. | Water-source branch/freshness/error intersections remain finite; no direct production `set_policy` call expression was found, so public reachability is unresolved. |
| `G01-04` / `irrigation_and_pump_operation_semantics` | `_independent_rule4:363`; `create_operation:1492`; `transition:1967`. | Persisted state, caller claims, lifecycle event types, scope/version/replay and all fields remain broader than the selected bounded oracles; preserve A/B/C obligations separately. |
| `G01-05` / `ventilation_and_lifecycle_semantics` | Controller guard at 1124 and all eleven lifecycle guards in §1; API/service callers in §3. | The methods are enumerated statically, but selected/unselected context, optional/missing branches and carrier intersections are not exhaustive or independently reviewed. |
| `G01-06` / `all_nine_actual_entry_carriers` | Shared guard at `feature_compatibility.py:660`; 19 boundaries in §1. | Retained R9 cross-product is representative (315 cases / selected sentinel path per consumer), not every applicable path-family × carrier intersection. |
| `G01-07` / `greenhouse_request_actual_intersections` | `evaluate_request:346`; pre-guard separation at 332-345. | D01 proves only declared water-level/prior-dose/state intersections; the full request and separate S1/S2 disposition are not global request closure. |
| `G01-08` / `pump_create_actual_intersections` | `PumpSimulation.create_operation:1492`; API call at `api/app.py:896`. | D02 is only first-operation `max_run_s`/policy precedence and listed intersections; not the complete create schema or all carrier paths. |
| `G01-09` / `pump_transition_actual_intersections` | `PumpSimulation.transition:1967`; API call at `api/app.py:942`. | D03 is confirm-delivery scope only; acknowledge/start/stop/fail/cancel/replay and other transition evidence remain distinct. |
| `G01-10` / `vent_controller_actual_intersections` | `evaluate_vent_decision:1124`; API callers at `api/app.py:1943,2365`. | D04 covers only `policy.hysteresis_band_c` and its declared forecast interaction, not every controller branch/path/carrier. |
| `G01-11` / `vent_lifecycle_actual_intersections` | `activate_override:1814`; API call at `api/app.py:2147`. | D05 covers activation duration and its listed intersections only, not full lifecycle state/evidence/action coverage. |
| `G02-01` / `static_alias_catalog_and_intersections` | `config/f02_b3_2_feature_contracts.json`; `_feature_matrix`, `_consumer_feature`; generator and bounded regex/NFA tests. | No cross-feature static collision in the current catalog does not establish source completeness, semantic correctness, or every supported language. |
| `G02-02` / `independent_s3_expected_paths` | R1 `expected()` and the real callable signatures. | The independent transcription remains finite; the complete production source/path inventory and extra/unlisted routes are not established. |
| `G02-03` / `all_s3_rows_have_independent_expected_paths` | R1 expected paths × current S3 rows/aliases; 540 witnesses against 528 rows, including 12 shared-root double witnesses. | Exact bidirectional coverage of the declared row set is not proof the declared set equals every source-supported path. |
| `G02-04` / `historical_alias_bijections` | R8 historical seven-consumer bindings and ventilation aggregate grammar. | Bounded historical bijections do not establish current source completeness or all profile/context grammars. |
| `G02-05` / `legacy_alias_dispositions` | The `args[3]` / `args[4]` roots are direct-guard compatibility aliases (the production `simulation_irrigation_decision` callsite supplies named values); greenhouse S1/S2 extra aliases are separately accounted in R9. | The finite 2 + 96 dispositions do not represent unrestricted scalar support or every source branch. |
| `G02-06` / `rule2_dynamic_grammar_and_live_corpus` | Profile validator, dynamic resolver, checked-in profile, and active registry/plugin delegation in §3/§5. | Key-domain proof is not structural; registry accepts key types the resolver does not; current profile corpus and static patterns do not prove all validator-admissible forms. Active registry/plugin/config files are absent from pinned source-file identities. |
| `G02-07` / `rule2_structured_static_intersections` | Rule2 structured resolver and the current 1,736 crop / 372 flat-reference leaves; static profile aliases. | Crop corpus and canonical witnesses are bounded; nested reference aliases vs quoted dotted IDs need an independently reviewed complete intersection argument across all admissible keys. |
| `G02-08` / `ventilation_dynamic_grammar` | `_vent_profile_context_status`, `_resolve_dynamic_profile`, all three controller validators/selectors, and 11 R6-bound nodes for settings, layouts, real target paths, precedence/fallback, containers, selection, and carriers. | The 63-entry structural grammar and current/legacy boundary cases are now exercised, including representative non-string stage keys. Arbitrary hashable key behavior and full nested static/dynamic intersections remain only source-bounded; condition stays `BOUNDED_ONLY`. |
| `G02-09` / `simulation_dynamic_grammar` | `simulation_profile_for`, `_consumer_feature`, loader/direct public paths, and 10 R8-bound nodes for schema, threshold validation, duplicate matches, malformed roots, nested carriers, and actual guard key classes. | Direct probes cover representative scalar, `None`, delimiter-bearing string, and tuple keys, not every custom Python key/repr; JSON loader IDs remain a separate contract. The arbitrary-object path display and complete static intersection remain bounded. |
| `G02-10` / `dynamic_static_root_separation` | The current ventilation and simulation static aliases are exactly the root aliases `^profile_data$` and `^simulation_profiles$`; Rule2 structured roots are separately checked. | This proves bounded root separation, not every nested dynamic/static path intersection or all validator-admissible dynamic keys. |
| `G02-11` / `audit_negative_control` | Strict audit conditional gate and R25 negative-control nodes. | Synthetic complete-input acceptance and mutation rejection test gate logic, not real source completeness or independent approval of this inventory. |

## 7. Gate and execution disposition

The current targeted developmental run recorded **229 passed** for the expanded ventilation proof group and **65 passed** for the simulation proof group, with one Starlette/httpx deprecation warning in each group. The R25 condition/source bindings, root-separation oracle, and synthetic gate controls recorded **6 passed** with 33 generator deprecation warnings. These runs used the temporary Python 3.11.2 development environment and are not approved A1-runtime evidence. The retained strict audit records 3,600 passed, one warning, and a **failed-closed** global gate because source/condition completeness and independent review remain unestablished. The approved A1 Python/venv is absent in this checkout, so no approved-runtime or full-backend result is claimed.

This supplement records the expanded tests and proof bindings, the narrow tuple-key display correction, and the inventory/source-digest refresh. G01-01 through G01-11 and G02-01 through G02-11 remain unresolved globally; G02-08/G02-09 are still bounded evidence only. No status was promoted to global completion, and the global gate was not bypassed.
