# Field resolution report — 36 UNRESOLVED_FAIL_CLOSED bindings (CP02B-R1B)

Checkpoint `P2_CP02B_R1B_PROPOSED_SCHEMA_PACKAGE`. Entry `82ea7df529cdcadc9f05894243866b8c24ead3f9`. Base `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`.

Every one of the 36 fail-closed bindings was reviewed against the pinned backend source at the entry commit. The review is read-only: no backend file was modified and no runtime probe was executed. **All 36 bindings remain `UNRESOLVED_FAIL_CLOSED` in the matrix.** This report records what the source does and does not contain, so that General Central can decide what may be bound later; it does not bind anything.

## Outcome taxonomy

The A-F labels are defined by this package; no external definition was found in the repository or in the R1A evidence. Each assignment below can be checked against these definitions.

| Outcome | Label | Fields | Definition |
|---|---|---|---|
| A | `OBSERVED_IN_PINNED_FIXTURE` | 4 | The value is present in a pinned observed fixture of an endpoint the screen already lists, at a provable JSON pointer. Candidate for CURRENT_OBSERVED (single fixture, not exhaustive) after General Central approval. |
| B | `SOURCE_DERIVED_ON_LISTED_READ` | 9 | The pinned source produces the value on a read-only (GET) endpoint the screen already lists, but no pinned fixture contains it and the wire name or shape differs from the screen-local key. Candidate for CURRENT_SOURCE_DERIVED (pointer plus source provenance) or PRESENTATION_DERIVED after General Central approval and runtime verification. |
| C | `SOURCE_BACKED_OTHER_OPERATION` | 1 | The pinned source produces the value only outside the response object the mapping key names (another operation, such as a by-id read instead of the list item). Remains fail-closed for this screen. |
| D | `SOURCE_BACKED_EVALUATION_OR_MUTATION_ONLY` | 11 | The pinned source produces the value only in a request or response of an evaluating or mutating operation (POST/PUT), never in a read projection. Remains fail-closed; no mutation or evaluation may be triggered to display it. |
| E | `CLIENT_LOCAL_NO_WIRE_FIELD` | 4 | No backend field exists; the value is produced by the client (build info, environment profile, cache, redacted log buffer). Candidate for LOCAL_UI_STATE_PROPOSED. |
| F | `NO_SOURCE_LITERAL_NEEDS_CONTRACT` | 7 | No backend literal exists and the value is a server-side concept. Only an approved proposed contract can define it. Remains fail-closed. |

Source references verified: 92 of 92 across 17 files. Each reference was checked against the entry commit: the git blob sha1 of the file equals the sha1 recorded in `evidence/cp02b-r1b/entry-integrity-record.json`, and the named symbol occurs inside the recorded line range.

## What an outcome does and does not mean

- A and B mean that a provable pointer exists on a read-only endpoint the screen already lists. They are **candidates**: a reclassification needs General Central approval, and for B a runtime verification that no fixture provides today.
- C and D mean that the value exists in the source but not where the screen would read it. The binding stays fail-closed; a screen must not call a mutating or evaluating operation to display a value.
- E means the value is client-local. It is never sent to or read from the backend.
- F means nothing in the pinned backend defines the value. Only an approved contract can.

## Outcome A — `OBSERVED_IN_PINNED_FIXTURE` (4)

| Screen | Field | Source operation | Pointer |
|---|---|---|---|
| SCR-B05 | `models_registry` | GET `/api/v1/models/registry` | / |
| SCR-B06 | `422 detail[]` | POST `/api/v1/workflow/evaluate` | /detail |
| SCR-D05 | `climate.temperature_policy` | GET `/api/v1/models/registry` | /configured_roles/temperature/deployment_policy |
| SCR-I05 | `components` | GET `/api/v1/integration/status` | /component_registry |

### SCR-B05 `models_registry`

UI purpose: Separate Climate/Disease ML badge (tomato/cucumber only)

GET /api/v1/models/registry returns the registry document itself. The pinned fixture shows model_version, input_contract, configured_roles, crop_models (tomato and cucumber with enabled), default_crop and registered_adapter_types. The screen-local key is an alias for the whole response; the "tomato/cucumber only" badge is derived from /crop_models/*/enabled.

Source:
- `api/app.py` `get_model_registry` lines 524-546 (blob `3f06c080619ecc19c8b9220e908daebf52ed6cb3`)
- `config/model_config.json` `deployment_policy` lines 24-34 (blob `9818ec3049375970a3a593aa3b58fc827fa61f50`)
- `config/crop_models.json` `crops` lines 4-17 (blob `c833c5e5ee55de09a30f282265344fb6b8f79b90`)

Observed fixture: `fixtures/current/get_api_v1_models_registry.200.json` pointer `/` → object with keys ['configured_roles', 'crop_models', 'default_crop', 'input_contract', 'model_version', 'note', 'outputs', 'registered_adapter_types']

Recommended disposition: Candidate for CURRENT_OBSERVED with the root pointer (single fixture, not exhaustive) or for PRESENTATION_DERIVED with input /crop_models. Requires approval of the alias and of the badge derivation.

To unblock:
- Approval of the root alias models_registry -> /
- Approval of the badge derivation from /crop_models/*/enabled

Hazards:
- The registry is global and is not farm, unit or crop-session scoped; the badge must not imply that a model is loaded for the user crop

### SCR-B06 `422 detail[]`

UI purpose: Inline field validation errors

The pinned negative fixture for POST /api/v1/workflow/evaluate shows the framework request-validation shape {"detail": [{"type", "loc", "msg", "input"}]} at /detail. The screen-local key is an alias for /detail with list shape. The list is produced by the framework validation handler, not by pinned application code.

Source:
- `api/unified_workflow.py` `WorkflowRequest` lines 69-81 (blob `448f4a6886b82eeddbf38cc2b6f895c36f25c849`)
- `api/unified_workflow.py` `evaluate_workflow` lines 1407-1416 (blob `448f4a6886b82eeddbf38cc2b6f895c36f25c849`)

Observed fixture: `fixtures/current/post_api_v1_workflow_evaluate.extra_forbidden.422.json` pointer `/detail` → array[1]

Recommended disposition: Candidate for CURRENT_OBSERVED with pointer /detail on ep_v1_workflow_evaluate_post (single negative fixture). The client must branch on the JSON type of detail.

To unblock:
- Approval of the type branch (list versus string) as a client contract
- A decision on which of the two listed POST endpoints the binding names

Hazards:
- The list shape is not uniform across 422 responses: application-raised 422s use HTTPException(detail=str) and return {"detail": "<string>"} (for example evaluate_pre_planting on ValueError, get_irrigation_state, pump and vent handlers)
- A client must never assume a list or index into it blindly

### SCR-D05 `climate.temperature_policy`

UI purpose: persistence_fallback vs GRU

GET /api/v1/models/registry carries configured_roles.temperature.deployment_policy (persistence_fallback in the pinned fixture) and status (experimental_test_underperformance). The source selector accepts only persistence_fallback and catboost.

Source:
- `api/app.py` `get_model_registry` lines 524-546 (blob `3f06c080619ecc19c8b9220e908daebf52ed6cb3`)
- `models/prediction_pipeline.py` `select_temperature_forecast` lines 54-60 (blob `aee394ad5cc95e7a482c101bd4adc5e458747b5d`)

Observed fixture: `fixtures/current/get_api_v1_models_registry.200.json` pointer `/configured_roles/temperature/deployment_policy` → "persistence_fallback"

Recommended disposition: Candidate for CURRENT_OBSERVED on ep_v1_models_registry_get (single fixture; global, not scoped).

To unblock:
- Approval of the binding
- A decision on whether the configured role is sufficient for the card

Hazards:
- The registry describes the configured role, not the policy used in a given cycle response
- The humidity role has no deployment_policy key at all

### SCR-I05 `components`

UI purpose: Backend component status

GET /api/v1/integration/status carries component_registry; the pinned fixture shows authoritative_core_rules (active, previous_active, components with version and type), disease_rule5_and_guidance, disease_models, team_climate_models_registry, legacy_rules_1_4, specialist_approved:false and live_hardware_actuation_enabled:false. The screen-local key is an alias for /component_registry; SCR-A01 already binds integration.component_registry to the same pointer.

Source:
- `api/app.py` `unified_integration_status` lines 2690-2701 (blob `3f06c080619ecc19c8b9220e908daebf52ed6cb3`)
- `api/app.py` `unified_component_status` lines 2704-2720 (blob `3f06c080619ecc19c8b9220e908daebf52ed6cb3`)

Observed fixture: `fixtures/current/get_api_v1_integration_status.200.json` pointer `/component_registry` → object with keys ['authoritative_core_rules', 'disease_models', 'disease_rule5_and_guidance', 'legacy_rules_1_4', 'live_hardware_actuation_enabled', 'specialist_approved', 'team_climate_models_registry']

Recommended disposition: Candidate for CURRENT_OBSERVED on ep_v1_integration_status_get (same wire object as SCR-A01).

To unblock:
- Approval of the alias on SCR-I05

Hazards:
- Component status is diagnostics only and never authorizes a feature; specialist_approved is false

## Outcome B — `SOURCE_DERIVED_ON_LISTED_READ` (9)

| Screen | Field | Source operation | Pointer |
|---|---|---|---|
| SCR-D03 | `sensor.unit` | GET `/api/v1/sensors/mapping` | /features/*/sources/*/unit |
| SCR-E01 | `irrigation_state.daily_used_litres` | GET `/api/v1/irrigation/state` | /state/daily_used_ml |
| SCR-E02 | `operation.state` | GET `/api/v1/pump-simulation/operations/{operation_id}` | /operation/status |
| SCR-E03 | `accounting.delivered_litres` | GET `/api/v1/pump-simulation/accounting` | /accounting/delivered_today_ml |
| SCR-E03 | `accounting.reserved_litres` | GET `/api/v1/pump-simulation/accounting` | /accounting/reserved_today_ml |
| SCR-E03 | `accounting.uncertain_litres` | GET `/api/v1/pump-simulation/accounting` | /accounting/uncertain_today_ml |
| SCR-F01 | `window_a` | GET `/api/v1/vent-simulation/state` | /state/windows/a |
| SCR-F01 | `window_b` | GET `/api/v1/vent-simulation/state` | /state/windows/b |
| SCR-F04 | `overrides[]` | GET `/api/v1/vent-simulation/overrides` | /overrides |

### SCR-D03 `sensor.unit`

UI purpose: Native unit

The registry response has no unit. The mapping response carries units per feature-source: /features/*/sources/*/unit with sensor_id and unit_status, plus /optional_rule_features/*/unit. The unit is per feature-source, not per sensor, and is null for VentLee, Ventwind, Windsp and Rain with unit_status training_unit_not_documented or training_encoding_not_documented.

Source:
- `api/app.py` `get_feature_mapping` lines 616-618 (blob `3f06c080619ecc19c8b9220e908daebf52ed6cb3`)
- `config/feature_mapping.json` `unit_status` lines 1-190 (blob `72f16262b6ef7e33b5284d3f700044acf17e16af`)

Recommended disposition: Candidate for CURRENT_SOURCE_DERIVED with a documented join on sensor_id (or PRESENTATION_DERIVED if the join is done client-side). The unit must always be shown with its unit_status.

To unblock:
- Approval of the sensor_id join
- Approval of the unit_status rendering rule

Hazards:
- One sensor has several features with different units (legacy_indoor_payload: degC, %RH, ppm, null, null); a single per-sensor unit is a false simplification
- Iglob is W/m2 with unit_status not_interchangeable_with_lux_or_ppfd
- All optional rule features are disabled

### SCR-E01 `irrigation_state.daily_used_litres`

UI purpose: Used today (if calibrated)

GET /api/v1/irrigation/state returns {state, persisted, scope}; the state carries daily_used_ml (millilitres). The screen-local key is litres.

Source:
- `api/app.py` `get_irrigation_state` lines 820-867 (blob `3f06c080619ecc19c8b9220e908daebf52ed6cb3`)
- `services/persistence.py` `validate_irrigation_state` lines 743-763 (blob `6a9f28a4e0e271f7b23f8604fba401d20a4b490b`)
- `services/persistence.py` `get_irrigation_state` lines 765-834 (blob `6a9f28a4e0e271f7b23f8604fba401d20a4b490b`)

Recommended disposition: Candidate for CURRENT_SOURCE_DERIVED with a documented millilitre-to-litre conversion. The "if calibrated" condition in the UI purpose has no wire source.

To unblock:
- Approval of the unit conversion and of the null-state rendering
- A source for the "calibrated" condition or removal of the condition

Hazards:
- state is null when nothing is persisted (persisted=false); null is not zero
- The derived rollover view sets daily_used_ml=0.0 with rollover_pending=true and state_basis=read_only_derived
- An older requested day is flagged requested_date_before_authoritative
- A future local_datetime is rejected with 422 and a missing trusted timezone returns 503

### SCR-E02 `operation.state`

UI purpose: Timeline step

GET /api/v1/pump-simulation/operations/{operation_id} returns {operation, simulated:true, physical_pump_command:false, actuation_enabled:false}; the state is the wire property status with values command_created, command_acknowledged, simulated_running, awaiting_confirmation, confirmed, failed and cancelled, plus the derived boolean simulated_pump_running. The list endpoint returns operations[] with count.

Source:
- `api/app.py` `get_pump_simulation_operation` lines 976-986 (blob `3f06c080619ecc19c8b9220e908daebf52ed6cb3`)
- `api/app.py` `list_pump_simulation_operations` lines 989-993 (blob `3f06c080619ecc19c8b9220e908daebf52ed6cb3`)
- `services/pump_simulation.py` `TERMINAL_STATES` lines 67-68 (blob `472fe274546ce59d8daf355bf49be549cfb3d078`)
- `services/pump_simulation.py` `_dict` lines 625-633 (blob `472fe274546ce59d8daf355bf49be549cfb3d078`)
- `services/pump_simulation.py` `command_created` lines 1781-1811 (blob `472fe274546ce59d8daf355bf49be549cfb3d078`)

Recommended disposition: Candidate for CURRENT_SOURCE_DERIVED with the rename state -> status. Every response is a simulation-only wrapper.

To unblock:
- Approval of the rename and of the simulation-only rendering

Hazards:
- simulated_running means a simulated pump, never a physical pump
- An unknown id returns 404 and a missing trusted timezone returns 503

### SCR-E03 `accounting.delivered_litres`

UI purpose: Confirmed delivered bucket

The delivered bucket is delivered_today_ml, with lifetime (delivered_lifetime_ml, and the alias delivered_ml which equals lifetime), current-cycle (current_cycle_delivered_ml) and daily_used_ml.

Source:
- `api/app.py` `get_pump_simulation_accounting` lines 996-1022 (blob `3f06c080619ecc19c8b9220e908daebf52ed6cb3`)
- `services/pump_simulation.py` `accounting_for_resource` lines 2694-2755 (blob `472fe274546ce59d8daf355bf49be549cfb3d078`)

Recommended disposition: Candidate for CURRENT_SOURCE_DERIVED with a millilitre-to-litre conversion and an explicit choice of scope.

To unblock:
- Approval of the scope and of the unit conversion

Hazards:
- delivered_ml is the lifetime value while intended_reserved_ml is the today value; the two must not be mixed in one bucket row

### SCR-E03 `accounting.reserved_litres`

UI purpose: Reserved bucket

GET /api/v1/pump-simulation/accounting returns {accounting, simulated:true, physical_pump_command:false, actuation_enabled:false}; the reserved bucket is reserved_today_ml, with lifetime (reserved_lifetime_ml), current-cycle (current_cycle_reserved_ml) and alias keys (intended_reserved_ml equals today reserved).

Source:
- `api/app.py` `get_pump_simulation_accounting` lines 996-1022 (blob `3f06c080619ecc19c8b9220e908daebf52ed6cb3`)
- `services/pump_simulation.py` `accounting_for_resource` lines 2694-2755 (blob `472fe274546ce59d8daf355bf49be549cfb3d078`)

Recommended disposition: Candidate for CURRENT_SOURCE_DERIVED with a millilitre-to-litre conversion and an explicit choice of scope (today, lifetime or current cycle).

To unblock:
- Approval of the scope and of the unit conversion

Hazards:
- Alias keys with different scopes coexist in one object; state_basis is simulation_ledger; resource identity is the canonical (farm, plot) only; a resource_key_query that disagrees with farm/plot returns 422

### SCR-E03 `accounting.uncertain_litres`

UI purpose: Uncertain/unreconciled bucket

The uncertain bucket is uncertain_today_ml, with lifetime (uncertain_lifetime_ml, and the alias uncertain_ml which equals lifetime) and current-cycle (current_cycle_uncertain_ml); the cycle carries unresolved_uncertainty_ml.

Source:
- `api/app.py` `get_pump_simulation_accounting` lines 996-1022 (blob `3f06c080619ecc19c8b9220e908daebf52ed6cb3`)
- `services/pump_simulation.py` `accounting_for_resource` lines 2694-2755 (blob `472fe274546ce59d8daf355bf49be549cfb3d078`)

Recommended disposition: Candidate for CURRENT_SOURCE_DERIVED with a millilitre-to-litre conversion and an explicit choice of scope.

To unblock:
- Approval of the scope and of the unit conversion

Hazards:
- Uncertain volume is preserved and never silently reconciled; it must not be shown as delivered

### SCR-F01 `window_a`

UI purpose: Independent Window A card

GET /api/v1/vent-simulation/state requires non-empty farm and plot (422 otherwise). When a physical window exists and no window is targeted, the response state is the group projection with windows.a and windows.b, group_status and manual_override.a/b; otherwise it is the single-lane projection. The wrapper adds status, scope, simulated:true, physical_vent_command:false, actuation_enabled:false and fault_assessment.

Source:
- `api/app.py` `get_vent_simulation_state` lines 2120-2139 (blob `3f06c080619ecc19c8b9220e908daebf52ed6cb3`)
- `api/app.py` `_vent_world_out` lines 1811-1828 (blob `3f06c080619ecc19c8b9220e908daebf52ed6cb3`)
- `services/vent_simulation.py` `safety_snapshot` lines 1424-1444 (blob `5ddeb1e8bc542380459e5d7a959944744e7d4402`)
- `services/vent_simulation.py` `_project_group_conn` lines 1053-1242 (blob `5ddeb1e8bc542380459e5d7a959944744e7d4402`)
- `services/vent_simulation.py` `windows_out` lines 1186-1186 (blob `5ddeb1e8bc542380459e5d7a959944744e7d4402`)
- `services/vent_simulation.py` `_project_state_conn` lines 1243-1404 (blob `5ddeb1e8bc542380459e5d7a959944744e7d4402`)

Recommended disposition: Candidate for CURRENT_SOURCE_DERIVED with the rename window_a -> state.windows.a. The response shape depends on the query and on whether physical windows exist.

To unblock:
- Approval of the rename and of the group-shape precondition

Hazards:
- The two windows are independent and must never be coupled in the UI
- position_trusted=false or uncertainty=true means the position is unknown
- legacy_reconciliation_pending is database-level truth

### SCR-F01 `window_b`

UI purpose: Independent Window B card

Same projection as window_a: the independent Window B lane is state.windows.b in the group projection.

Source:
- `api/app.py` `get_vent_simulation_state` lines 2120-2139 (blob `3f06c080619ecc19c8b9220e908daebf52ed6cb3`)
- `services/vent_simulation.py` `_project_group_conn` lines 1053-1242 (blob `5ddeb1e8bc542380459e5d7a959944744e7d4402`)
- `services/vent_simulation.py` `windows_out` lines 1186-1186 (blob `5ddeb1e8bc542380459e5d7a959944744e7d4402`)

Recommended disposition: Candidate for CURRENT_SOURCE_DERIVED with the rename window_b -> state.windows.b.

To unblock:
- Approval of the rename and of the group-shape precondition

Hazards:
- Window B is never derived from Window A; a missing lane is not a closed window

### SCR-F04 `overrides[]`

UI purpose: Active read-only engineering overrides

GET /api/v1/vent-simulation/overrides requires non-empty farm and plot and returns {overrides: [...], status:"read", scope, simulated:true, physical_vent_command:false, actuation_enabled:false}; each view carries override_id, farm, plot, scope, requested_position, operator, reason, status (active, released or expired, with expiry derived from expires_at against the server clock), version, duration_s, activated_at, expires_at, released_at, created_by_event_id, control_enabled:false and hardware_actuated:false. The list includes released and expired rows.

Source:
- `api/app.py` `list_vent_overrides` lines 2215-2231 (blob `3f06c080619ecc19c8b9220e908daebf52ed6cb3`)
- `api/app.py` `get_vent_override` lines 2187-2212 (blob `3f06c080619ecc19c8b9220e908daebf52ed6cb3`)
- `services/vent_simulation.py` `_override_view` lines 1630-1662 (blob `5ddeb1e8bc542380459e5d7a959944744e7d4402`)
- `services/vent_simulation.py` `list_overrides` lines 2172-2195 (blob `5ddeb1e8bc542380459e5d7a959944744e7d4402`)

Recommended disposition: Candidate for CURRENT_SOURCE_DERIVED. "Active" overrides are a filter on status == "active", which is a presentation derivation.

To unblock:
- Approval of the active filter and of the read-only rendering

Hazards:
- An override never enables hardware actuation (control_enabled=false, hardware_actuated=false)
- Unknown and foreign-scope ids share one 404 on the by-id read

## Outcome C — `SOURCE_BACKED_OTHER_OPERATION` (1)

| Screen | Field | Source operation | Pointer |
|---|---|---|---|
| SCR-B05 | `crops[].greenhouse_supported` | GET `/api/v1/profiles/crops/{crop_id}` | /supported_environments |

### SCR-B05 `crops[].greenhouse_supported`

UI purpose: Environment pill

The list response of GET /api/v1/profiles/crops carries only id, display_name and enabled per item; there is no greenhouse flag. The per-crop document returned by GET /api/v1/profiles/crops/{crop_id} carries supported_environments (a list of environment names; "greenhouse" appears for 9 of the 20 pinned crops). The screen-local boolean is not a wire field; it would be a membership test over another operation.

Source:
- `api/app.py` `list_crops` lines 679-681 (blob `3f06c080619ecc19c8b9220e908daebf52ed6cb3`)
- `api/app.py` `get_crop` lines 684-689 (blob `3f06c080619ecc19c8b9220e908daebf52ed6cb3`)
- `services/profile_service.py` `list_crops` lines 59-65 (blob `4caab9802856cdd8407f5c32aa4685374b6920c6`)
- `services/profile_service.py` `get_crop` lines 67-71 (blob `4caab9802856cdd8407f5c32aa4685374b6920c6`)
- `config/profiles_dynamic_draft.json` `supported_environments` lines 1-3794 (blob `784b4dd61dc9f178c0392b257b537f6d152749b8`)

Recommended disposition: Remains UNRESOLVED_FAIL_CLOSED. Either approve a presentation derivation that fans out one by-id read per crop, or carry the flag on the list item in an approved contract.

To unblock:
- General Central decision between an N+1 by-id derivation and a list-item contract field
- Definition of cache invalidation for the flag

Hazards:
- 20 crops mean 20 by-id reads; the profile document is mutable at runtime through PUT and reload, so a cached flag can go stale
- A by-id read of an unknown crop returns 404

## Outcome D — `SOURCE_BACKED_EVALUATION_OR_MUTATION_ONLY` (11)

| Screen | Field | Source operation | Pointer |
|---|---|---|---|
| SCR-C03 | `limitations[]` | POST `/api/v1/pre-planting/evaluate` | /results/rule2/ranked_crops/*/limitations |
| SCR-C03 | `region_trust` | POST `/api/v1/pre-planting/evaluate` | /context/season_region/farm_region_trusted |
| SCR-D05 | `branches.rule3` | POST `/api/v1/workflow/evaluate` | /executed_components |
| SCR-D05 | `branches.rule4` | POST `/api/v1/workflow/evaluate` | /rule4_independent |
| SCR-D05 | `branches.rule5` | POST `/api/v1/workflow/evaluate` | /disease_monitoring |
| SCR-D05 | `climate.buffer_ready` | POST `/api/v1/workflow/evaluate` | /environment_monitoring/received |
| SCR-E01 | `rule4.recommended_dose` | POST `/api/v1/workflow/evaluate` | /rule4_independent/details/dose_ml |
| SCR-F01 | `dwell_constraint` | POST `/api/v1/vent-simulation/evaluate` | /decision/dwell_transition |
| SCR-F01 | `weather_safety` | POST `/api/v1/vent-simulation/evaluate` | /decision/measurement_safety/weather_safety |
| SCR-F04 | `interlocks[]` | POST `/api/v1/vent-simulation/evaluate` | /decision/safety_reasons |
| SCR-F04 | `refusal_reasons[]` | POST `/api/v1/vent-simulation/evaluate` | /decision/reasons |

### SCR-C03 `limitations[]`

UI purpose: Scientific limitations

limitations exists per ranked crop in the pre-planting evaluation response (results.rule2.ranked_crops[].limitations), not as a screen-level list and not in any GET.

Source:
- `rules/rule2_comprehensive.py` `assess_crop` lines 896-1316 (blob `1c087b41d81a10a7c07427f031911bbc33ee2fd4`)
- `rules/rule2_comprehensive.py` `evaluate_crops` lines 1317-1437 (blob `1c087b41d81a10a7c07427f031911bbc33ee2fd4`)

Recommended disposition: Remains UNRESOLVED_FAIL_CLOSED. Evaluation-only and per-crop, while the screen maps a top-level list.

To unblock:
- Approved read projection or contract carrying a screen-level limitations list

Hazards:
- Limitation text is crop-specific and must not be flattened across crops

### SCR-C03 `region_trust`

UI purpose: Trusted farm_locations vs caller-declared unverified label

No region_trust literal exists. The pre-planting evaluation response carries context.season_region.farm_region_trusted and, per crop, season_region.region.status (region_supported, region_unsupported, not_declared) with farm_region_source. The value exists only in the POST evaluation response.

Source:
- `services/preplanting_service.py` `evaluate_preplanting` lines 418-690 (blob `b44a43273aa1cd5b1932e573280089c8386fed6d`)
- `services/preplanting_service.py` `season_region_active` lines 590-593 (blob `b44a43273aa1cd5b1932e573280089c8386fed6d`)
- `services/preplanting_service.py` `season_region` lines 638-638 (blob `b44a43273aa1cd5b1932e573280089c8386fed6d`)
- `rules/rule2_comprehensive.py` `_season_region_block` lines 1439-1502 (blob `1c087b41d81a10a7c07427f031911bbc33ee2fd4`)

Recommended disposition: Remains UNRESOLVED_FAIL_CLOSED. Evaluation-only: a read-only screen would have to re-POST an evaluation to display it.

To unblock:
- Approved read projection or contract carrying the trust flag

Hazards:
- The flag is derived from the request context; the UI must not present the region as verified when it is false or null

### SCR-D05 `branches.rule3`

UI purpose: Ventilation branch card

No branches object exists. In the monitoring response the Rule 3 branch state is expressed by executed_components (rule3_team_greenhouse), skipped_components (rule3, rule3_cycle_not_completed), ventilation (an unassessed reason or the cycle ventilation assessment) and environment_monitoring.status.

Source:
- `api/unified_workflow.py` `ventilation` lines 1278-1350 (blob `448f4a6886b82eeddbf38cc2b6f895c36f25c849`)
- `api/unified_workflow.py` `_unassessed_ventilation` lines 941-949 (blob `448f4a6886b82eeddbf38cc2b6f895c36f25c849`)

Recommended disposition: Remains UNRESOLVED_FAIL_CLOSED. Evaluation-only and spread over several arrays.

To unblock:
- Approved read projection or contract with a single branch-state object

Hazards:
- A branch card built from component-name arrays is a client interpretation of server bookkeeping

### SCR-D05 `branches.rule4`

UI purpose: Irrigation branch card

The rule4_independent block in the POST monitoring response carries evaluated, status, reason, independent_of_climate_model and pump_command_sent=false; when evaluated it also carries details.decision, details.dose_ml, details.estimated_run_s, details.wait_s, details.irrigating_next and details.pump_on=false.

Source:
- `api/unified_workflow.py` `_independent_rule4` lines 343-889 (blob `448f4a6886b82eeddbf38cc2b6f895c36f25c849`)
- `api/unified_workflow.py` `rule4_independent` lines 1352-1384 (blob `448f4a6886b82eeddbf38cc2b6f895c36f25c849`)

Recommended disposition: Remains UNRESOLVED_FAIL_CLOSED. Evaluation-only.

To unblock:
- Approved read projection or contract with a branch-state object

Hazards:
- Rule 4 is independent of the climate model; the card must not imply that a missing climate branch suppresses it

### SCR-D05 `branches.rule5`

UI purpose: Disease advisory branch card

The disease_monitoring block in the POST monitoring response carries status = "awaiting_leaf_image", image_endpoint, combined_monitor_endpoint and an optional requested_model_version; skipped_components carries disease_model_no_image and rule5_no_prediction.

Source:
- `api/unified_workflow.py` `disease_monitoring` lines 1393-1402 (blob `448f4a6886b82eeddbf38cc2b6f895c36f25c849`)

Recommended disposition: Remains UNRESOLVED_FAIL_CLOSED. Evaluation-only.

To unblock:
- Approved read projection or contract with a branch-state object

Hazards:
- No diagnosis exists without an image; the card must never show a label or a treatment

### SCR-D05 `climate.buffer_ready`

UI purpose: x/6 samples badge

Scoped buffer readiness is reported only in the POST monitoring response: environment_monitoring.status = "awaiting_six_cadenced_readings" with received, required, scope and prediction_performed=false. The other statuses are weather_context_only_not_scored (open field), climate_cycle_unavailable, climate_cycle_not_requested, or the completed cycle object. POST /api/v1/cycle raises 409 with the counts only inside an error string.

Source:
- `api/unified_workflow.py` `environment_monitoring` lines 1278-1350 (blob `448f4a6886b82eeddbf38cc2b6f895c36f25c849`)
- `api/unified_workflow.py` `run_climate_cycle` lines 1291-1292 (blob `448f4a6886b82eeddbf38cc2b6f895c36f25c849`)
- `api/app.py` `run_cycle` lines 2399-2412 (blob `3f06c080619ecc19c8b9220e908daebf52ed6cb3`)
- `api/app.py` `_buffer_for` lines 388-400 (blob `3f06c080619ecc19c8b9220e908daebf52ed6cb3`)

Recommended disposition: Remains UNRESOLVED_FAIL_CLOSED. Evaluation-only.

To unblock:
- Approved read projection of the scoped buffer count

Hazards:
- /api/v1/health exposes buffered_readings and readings_required (observed), but those are not the scoped buffer used by the workflow and the screen does not list health

### SCR-E01 `rule4.recommended_dose`

UI purpose: Advisory dose

The GET irrigation state carries no recommendation. The dose exists only in evaluation responses: rule4_independent.details.dose_ml (and lifecycle_authorization.recommended_dose_ml when simulation is requested) in the POST workflow response.

Source:
- `api/unified_workflow.py` `_independent_rule4` lines 343-889 (blob `448f4a6886b82eeddbf38cc2b6f895c36f25c849`)
- `rules/rule4_dynamic.py` `greenhouse_irrigation_decision` lines 172-393 (blob `be810d42f173b09e20a33b05f6d6470d971e6404`)
- `rules/rule4_dynamic.py` `open_field_advice` lines 396-448 (blob `be810d42f173b09e20a33b05f6d6470d971e6404`)

Recommended disposition: Remains UNRESOLVED_FAIL_CLOSED. Evaluation-only.

To unblock:
- Approved read projection or contract carrying the advisory dose

Hazards:
- The dose is advisory, in millilitres, with pump_on=false; it is never an actuation authorization

### SCR-F01 `dwell_constraint`

UI purpose: Dwell timer

The dwell block exists only in the controller decision returned by POST /api/v1/vent-simulation/evaluate: decision.dwell_transition with min_open_dwell_s, min_closed_dwell_s, min_transition_interval_s, anti_chatter_interval_s, last_transition_elapsed_s, last_command_attempt_elapsed_s, initialization_confirmed, missing_transition_history and blocked_reason. The GET state projection has no dwell fields.

Source:
- `services/vent_controller.py` `dwell_details` lines 1376-1441 (blob `669ef9dee26f11e69cfa1d8ebf80cf9bb359baae`)
- `services/vent_controller.py` `dwell_transition` lines 1693-1693 (blob `669ef9dee26f11e69cfa1d8ebf80cf9bb359baae`)
- `api/app.py` `evaluate_vent_simulation` lines 1925-1962 (blob `3f06c080619ecc19c8b9220e908daebf52ed6cb3`)

Recommended disposition: Remains UNRESOLVED_FAIL_CLOSED. Evaluation-only and on an endpoint the screen does not list.

To unblock:
- Approved read projection or contract carrying the dwell constraint

Hazards:
- Unknown transition history must not silently satisfy dwell (missing_transition_history)

### SCR-F01 `weather_safety`

UI purpose: Rain/wind interlock status

Weather safety is caller-supplied evidence on the vent evaluation and operation requests and is echoed in the decision (measurement_safety.weather_safety, safety_gating.weather_movement_eligibility, weather_safety_verified=false); operation records store the weather_safety evidence. No weather-safety block exists in the GET state projection.

Source:
- `api/app.py` `evaluate_vent_simulation` lines 1925-1962 (blob `3f06c080619ecc19c8b9220e908daebf52ed6cb3`)
- `services/vent_controller.py` `measurement_safety` lines 1697-1724 (blob `669ef9dee26f11e69cfa1d8ebf80cf9bb359baae`)
- `services/vent_simulation.py` `weather_safety` lines 2286-2286 (blob `5ddeb1e8bc542380459e5d7a959944744e7d4402`)
- `services/vent_simulation.py` `weather_safety` lines 3045-3045 (blob `5ddeb1e8bc542380459e5d7a959944744e7d4402`)

Recommended disposition: Remains UNRESOLVED_FAIL_CLOSED. Evaluation or mutation only.

To unblock:
- Approved read projection or contract carrying weather eligibility

Hazards:
- weather_safety_verified is always false: the evidence is caller-declared and never independently verified; the UI must not show a verified interlock

### SCR-F04 `interlocks[]`

UI purpose: Active interlock badges

No interlocks array exists. The controller decision carries safety_blocked (boolean) and safety_reasons (list of strings) covering the active-operation interlock, untrusted position, invalid measurements, weather ineligibility, dwell and legacy reconciliation; the state projection carries active_operations, position_trusted, awaiting_reconciliation and legacy_reconciliation_pending.

Source:
- `services/vent_controller.py` `safety_reasons` lines 1750-1799 (blob `669ef9dee26f11e69cfa1d8ebf80cf9bb359baae`)
- `services/vent_simulation.py` `interlock` lines 1509-1520 (blob `5ddeb1e8bc542380459e5d7a959944744e7d4402`)
- `services/vent_simulation.py` `interlock` lines 3069-3069 (blob `5ddeb1e8bc542380459e5d7a959944744e7d4402`)

Recommended disposition: Remains UNRESOLVED_FAIL_CLOSED. Evaluation-only; the badge list would be a client rendering of free-text reasons.

To unblock:
- Approved read projection or contract with typed interlock states

Hazards:
- Free-text reasons are not a stable enum and must not be parsed

### SCR-F04 `refusal_reasons[]`

UI purpose: Localized refusal explanations

No refusal_reasons literal exists. Refusals are free-text reasons in the evaluation decision (reasons, safety_reasons) and exception messages on create and transition (for example "manual movement refused - hard safety not satisfied"); the override list response carries no refusal data.

Source:
- `services/vent_controller.py` `reasons` lines 1620-1622 (blob `669ef9dee26f11e69cfa1d8ebf80cf9bb359baae`)
- `services/vent_controller.py` `safety_reasons` lines 1786-1799 (blob `669ef9dee26f11e69cfa1d8ebf80cf9bb359baae`)
- `services/vent_simulation.py` `manual movement refused` lines 2432-2433 (blob `5ddeb1e8bc542380459e5d7a959944744e7d4402`)
- `services/vent_simulation.py` `refusing to start movement` lines 2702-2732 (blob `5ddeb1e8bc542380459e5d7a959944744e7d4402`)

Recommended disposition: Remains UNRESOLVED_FAIL_CLOSED. Evaluation or mutation only; free text is not a localizable enum.

To unblock:
- Approved contract with typed refusal codes and localized text

Hazards:
- A localized explanation must not be invented from an English exception string

## Outcome E — `CLIENT_LOCAL_NO_WIRE_FIELD` (4)

| Screen | Field | Source operation | Pointer |
|---|---|---|---|
| SCR-I02 | `app.version` | GET `/api/v1/health` | — |
| SCR-I04 | `cache.entry_count` | — | — |
| SCR-I04 | `env.contractProfile` | — | — |
| SCR-I05 | `diagnostics.logs[]` | — | — |

### SCR-I02 `app.version`

UI purpose: Build info

app.version is the client build version; no wire field carries it. /api/v1/health carries version (the service version, 1.2.4 in the pinned fixture), which is a different thing.

Source:
- `api/app.py` `health` lines 446-462 (blob `3f06c080619ecc19c8b9220e908daebf52ed6cb3`)

Observed fixture: `fixtures/current/get_api_v1_health.200.json` pointer `/version` → None

Recommended disposition: Candidate for LOCAL_UI_STATE_PROPOSED (device-local build information).

To unblock:
- Approval of the local-state binding

Hazards:
- The service version must never be shown as the app build

### SCR-I04 `cache.entry_count`

UI purpose: Cached read-only items

The scoped cache is a client-side concept keyed by (contractProfile, userId, farmId, unitId, endpointId, canonicalQuery); no wire field carries an entry count.

Recommended disposition: Candidate for LOCAL_UI_STATE_PROPOSED.

To unblock:
- Approval of the local-state binding

Hazards:
- The count must be cleared on logout or scope change

### SCR-I04 `env.contractProfile`

UI purpose: Mock vs Candidate Live pill

contractProfile is a client environment setting (profiles mock and approved_staging_candidate); no wire field carries it.

Recommended disposition: Candidate for LOCAL_UI_STATE_PROPOSED.

To unblock:
- Approval of the local-state binding

Hazards:
- No approved staging configuration exists and no silent fallback is permitted; the pill must not imply a live backend

### SCR-I05 `diagnostics.logs[]`

UI purpose: Redacted recent HTTP statuses & requestIds

The redacted log ring buffer is a client-side concept; no wire field carries it. The architecture document places the ring buffer on SCR-I06, while the screen contracts define SCR-I05 as Authorized Diagnostics and SCR-I06 as Component Management.

Recommended disposition: Candidate for LOCAL_UI_STATE_PROPOSED; documentation sync item between the architecture document and the screen contracts.

To unblock:
- Approval of the local-state binding
- Reconciliation of the SCR-I05/SCR-I06 ring-buffer placement

Hazards:
- Logs must stay redacted; no token, credential or personal identifier may be buffered

## Outcome F — `NO_SOURCE_LITERAL_NEEDS_CONTRACT` (7)

| Screen | Field | Source operation | Pointer |
|---|---|---|---|
| SCR-C03 | `factor_checks[]` | POST `/api/v1/pre-planting/evaluate` | (related: `/results/rule2/ranked_crops/*/criteria`) |
| SCR-D03 | `sensor.calibration_status` | GET `/api/v1/sensors/registry` | — |
| SCR-D03 | `sensor.last_reading` | — | — |
| SCR-D03 | `sensor.type` | GET `/api/v1/sensors/registry` | (related: `/sensors/*/source_type`) |
| SCR-E01 | `irrigation_state.tank_switches` | — | — |
| SCR-E02 | `operation.expires_at_utc` | GET `/api/v1/pump-simulation/operations/{operation_id}` | — |
| SCR-I02 | `session.summary` | — | — |

### SCR-C03 `factor_checks[]`

UI purpose: Parameter vs optimal range rows

No factor_checks literal exists. The pre-planting response carries per-crop criteria records, coverage, critical_criteria and field_provenance; these differ in name and shape from "parameter versus optimal range rows".

Source:
- `rules/rule2_comprehensive.py` `assess_crop` lines 896-1316 (blob `1c087b41d81a10a7c07427f031911bbc33ee2fd4`)
- `rules/rule2_comprehensive.py` `evaluate_crops` lines 1317-1437 (blob `1c087b41d81a10a7c07427f031911bbc33ee2fd4`)

Recommended disposition: Remains UNRESOLVED_FAIL_CLOSED. An approved contract must define the row shape (parameter, measured value, optimal range, unit, state).

To unblock:
- Approved contract defining the factor-check row
- Definition of the unit and range source

Hazards:
- The pinned pre-planting response is explicitly advisory (planting_clearance, weather_suitability_scored=false, no_final_crop_recommendation=true); a factor table must not read as a clearance checklist

### SCR-D03 `sensor.calibration_status`

UI purpose: Calibrated vs Uncalibrated badge

No calibration status field exists. Calibration appears only as free text in registry descriptions and in the disabled state of the optional sources.

Source:
- `config/sensors_registry.json` `description` lines 1-74 (blob `a6f6b0967739688fa347caddb807e300f1787d28`)
- `config/feature_mapping.json` `optional_rule_features` lines 1-190 (blob `72f16262b6ef7e33b5284d3f700044acf17e16af`)

Recommended disposition: Remains UNRESOLVED_FAIL_CLOSED. Needs an approved contract.

To unblock:
- Approved contract with a calibration state, date and provenance

Hazards:
- A "Calibrated" badge must never be derived from description text

### SCR-D03 `sensor.last_reading`

UI purpose: Value + UTC->local time

No per-sensor last reading exists in the registry, mapping or IoT status responses. Readings are accepted by POST /api/v1/readings into an in-memory buffer; the pinned IoT status fixture carries only mode and actuation_enabled and the health fixture carries only a global buffered_readings count.

Source:
- `api/app.py` `add_reading` lines 2278-2286 (blob `3f06c080619ecc19c8b9220e908daebf52ed6cb3`)
- `api/app.py` `iot_status` lines 482-485 (blob `3f06c080619ecc19c8b9220e908daebf52ed6cb3`)
- `api/app.py` `health` lines 446-462 (blob `3f06c080619ecc19c8b9220e908daebf52ed6cb3`)

Recommended disposition: Remains UNRESOLVED_FAIL_CLOSED. Needs an approved telemetry contract.

To unblock:
- Approved contract exposing a per-sensor reading with timestamp, unit and quality

Hazards:
- The global health counter is not a per-sensor reading and is not scope-specific

### SCR-D03 `sensor.type`

UI purpose: Hardware model

No hardware model field exists. The registry carries source_type (legacy_payload, external_payload, optional_sensor, api_provider) and free-text description; neither is a hardware model.

Source:
- `api/app.py` `get_sensor_registry` lines 611-613 (blob `3f06c080619ecc19c8b9220e908daebf52ed6cb3`)
- `config/sensors_registry.json` `source_type` lines 1-74 (blob `a6f6b0967739688fa347caddb807e300f1787d28`)

Recommended disposition: Remains UNRESOLVED_FAIL_CLOSED. Needs an approved device or sensor contract.

To unblock:
- Approved contract with a hardware model field and its provenance

Hazards:
- source_type is a payload classification and must never be rendered as a hardware model

### SCR-E01 `irrigation_state.tank_switches`

UI purpose: Discrete float state

No tank-switch state is returned by the irrigation state read. The water-source contract accepts a float switch only as caller-supplied evidence (tank.float_switch.state closed or open with a required polarity, timestamp, quality and source) and states that a discrete switch does not measure volume; ambiguous evidence (both level_pct and float_switch) is rejected. The policy stores low_tank_pct and tank_max_age_s only.

Source:
- `services/water_source.py` `float_switch` lines 1-27 (blob `290595099f128726568e0670addf91276555dfcd`)
- `services/water_source.py` `_continuous_tank` lines 118-140 (blob `290595099f128726568e0670addf91276555dfcd`)
- `services/water_source.py` `_validate_low_tank_pct` lines 101-115 (blob `290595099f128726568e0670addf91276555dfcd`)
- `services/persistence.py` `low_tank_pct` lines 553-554 (blob `6a9f28a4e0e271f7b23f8604fba401d20a4b490b`)

Recommended disposition: Remains UNRESOLVED_FAIL_CLOSED. Needs an approved contract.

To unblock:
- Approved contract exposing the switch state with polarity, timestamp and quality

Hazards:
- A discrete float state must never be inferred from volume or from a missing switch

### SCR-E02 `operation.expires_at_utc`

UI purpose: Expiry countdown

No absolute expiry timestamp exists on a pump operation. The deadline is expressed as durations (authorized_runtime_s, max_run_s, estimated_run_s) with start timestamps (created_at, simulated_started_at); the source states that the runtime deadline is started_at plus max_run_s and "never a fixed 600s value".

Source:
- `services/pump_simulation.py` `runtime deadline` lines 92-92 (blob `472fe274546ce59d8daf355bf49be549cfb3d078`)
- `services/pump_simulation.py` `_deadline_exceeded` lines 704-736 (blob `472fe274546ce59d8daf355bf49be549cfb3d078`)
- `services/pump_simulation.py` `authorized_runtime_s` lines 1781-1811 (blob `472fe274546ce59d8daf355bf49be549cfb3d078`)

Recommended disposition: Remains UNRESOLVED_FAIL_CLOSED. A client must not compute a safety deadline from durations; an approved contract must expose a server-computed deadline.

To unblock:
- Approved contract with a server-computed deadline timestamp

Hazards:
- A client-computed countdown would be client-side safety logic

### SCR-I02 `session.summary`

UI purpose: Signed-in user or Dev Candidate banner

No session concept exists in the pinned backend; no inventoried route has authentication. session.summary has no literal.

Recommended disposition: Remains UNRESOLVED_FAIL_CLOSED. The proposed owner candidate is G01-AUTH-LOGIN-V1 (/data/session), which is mock-only.

To unblock:
- Approved authentication contract

Hazards:
- A "Signed-in" banner must never be shown on the pinned backend, which has no authentication

## Cross-cutting hazards

- **Wire units are millilitres, not litres.** E01 and E03 screen keys are litres; the wire is `_ml`. A conversion is arithmetic, but it must be approved and shown with its source.
- **Simulation-only wrappers.** Every pump and vent response carries `simulated:true`, `physical_pump_command:false` / `physical_vent_command:false` and `actuation_enabled:false`. No UI may present these values as physical state.
- **Scope is mandatory on vent reads.** Vent state and override reads return 422 unless `farm` and `plot` are non-empty; unknown and foreign-scope override ids share one 404.
- **The 422 `detail` shape is not uniform.** Framework validation errors return a list; application-raised 422s return a string.
- **Global versus scoped.** `/api/v1/health` counters and `/api/v1/models/registry` are global; the workflow buffer and the pump and vent projections are farm/plot scoped.
- **Advisory boundaries.** Pre-planting output is advisory (`planting_clearance`, `weather_suitability_scored=false`, `no_final_crop_recommendation=true`); Rule 4 output is advisory (`pump_on=false`); disease monitoring without an image has no label.
