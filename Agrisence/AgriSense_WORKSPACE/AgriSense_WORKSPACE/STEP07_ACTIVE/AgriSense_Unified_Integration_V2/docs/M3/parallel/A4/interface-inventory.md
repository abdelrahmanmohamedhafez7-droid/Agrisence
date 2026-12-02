# A4-01 Authoritative Backend Interface Inventory (R12 static source)

- Lane: A4 | Baseline: `d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d` | Approved source branch: `parallel/integration-preparation` | Execution branch: `arena/ab4efc72-agrisence`
- Generated: 2026-12-02T11:43:13+00:00 by `conformance/tools/build_interface_inventory.py`
- **OPENAPI_STATUS=STATIC_INVENTORY_ONLY** — No isolated supported runtime with FastAPI is available in the A4 sandbox (python3 -c 'import fastapi' fails; system Python 3.11.2, no venv). Per assignment, no heavyweight ML runtime is reconstructed for static contract discovery and no OpenAPI output is fabricated. Actual OpenAPI generation is deferred to the integrated regression on the accepted combined source.
- Status vocabulary: `IMPLEMENTED_AT_R12`, `REFERENCE_OFFLINE_ONLY`, `PLANNED`, `BLOCKED`, `FIXTURE_ONLY`. Implementation status and evidence status are separate dimensions.
- Decorated routes discovered by AST extraction: 61; inventory records: 61 (all reconciled, zero missing overlay entries).

## Applications and mounting
- **canonical_team_backend** — `api/app.py` — FastAPI(title='AgriSense AI API', version='1.2.4')
- **unified_workflow_router** — `api/unified_workflow.py` — APIRouter(prefix='/api/v1/workflow', tags=['Unified Workflow']) — mounted by: api/app.py line 2669 include_router
- **standalone_disease_app** — `agrisense/api.py` — FastAPI(title='AgriSense Integration API', version='1.0.0') — mounted by: NOT mounted; only 4 selected APIRoutes copied into canonical app

Dynamic registration reconciliation: These 4 routes are recorded as canonical_mounted=true with application=canonical_team_backend and dual provenance; standalone variants of other disease routes remain canonical_mounted=false.

## Canonical backend routes (mounted)

| Method | Path | Handler | Line | Status | Mounted | Journeys | Key error codes | Tests(files) |
|---|---|---|---|---|---|---|---|---|
| GET | `/` | `root` | 442 | IMPLEMENTED_AT_R12 | yes | - | - | 0 |
| GET | `/api/v1/health` | `health` | 447 | IMPLEMENTED_AT_R12 | yes | - | - | 5 |
| GET | `/health` | `legacy_disease_health` | 466 | IMPLEMENTED_AT_R12 | yes | - | - | 6 |
| GET | `/api/v1/iot/status` | `iot_status` | 483 | IMPLEMENTED_AT_R12 | yes | - | - | 2 |
| GET | `/api/v1/iot/contracts` | `iot_contracts` | 489 | IMPLEMENTED_AT_R12 | yes | - | - | 1 |
| GET | `/api/v1/config` | `config` | 500 | IMPLEMENTED_AT_R12 | yes | J3,J6 | - | 1 |
| GET | `/api/v1/providers` | `get_api_providers` | 520 | IMPLEMENTED_AT_R12 | yes | - | - | 0 |
| GET | `/api/v1/models/registry` | `get_model_registry` | 525 | IMPLEMENTED_AT_R12 | yes | - | 500 | 1 |
| PUT | `/api/v1/models/crops/{crop_id}` | `upsert_crop_model` | 550 | IMPLEMENTED_AT_R12 | yes | - | 422 | 0 |
| DELETE | `/api/v1/models/crops/{crop_id}` | `delete_crop_model` | 567 | IMPLEMENTED_AT_R12 | yes | - | 404,422 | 0 |
| GET | `/api/v1/models/crops` | `get_crop_model_registry` | 586 | IMPLEMENTED_AT_R12 | yes | J1,J2,J4,J5 | 500 | 3 |
| POST | `/api/v1/models/reload` | `reload_crop_models` | 599 | IMPLEMENTED_AT_R12 | yes | - | 400 | 0 |
| GET | `/api/v1/sensors/registry` | `get_sensor_registry` | 612 | IMPLEMENTED_AT_R12 | yes | - | - | 1 |
| GET | `/api/v1/sensors/mapping` | `get_feature_mapping` | 617 | IMPLEMENTED_AT_R12 | yes | - | - | 1 |
| PUT | `/api/v1/sensors/registry/{sensor_id}` | `upsert_sensor` | 622 | IMPLEMENTED_AT_R12 | yes | - | 422 | 0 |
| DELETE | `/api/v1/sensors/registry/{sensor_id}` | `delete_sensor` | 636 | IMPLEMENTED_AT_R12 | yes | - | 404,422 | 0 |
| POST | `/api/v1/sensors/reload` | `reload_sensor_configuration` | 651 | IMPLEMENTED_AT_R12 | yes | - | 400 | 1 |
| POST | `/api/v1/pre-planting/evaluate` | `evaluate_pre_planting` | 668 | IMPLEMENTED_AT_R12 | yes | J1,J2,J4,J5 | 422,500 | 5 |
| GET | `/api/v1/profiles/crops` | `list_crops` | 680 | IMPLEMENTED_AT_R12 | yes | - | - | 2 |
| GET | `/api/v1/profiles/crops/{crop_id}` | `get_crop` | 685 | IMPLEMENTED_AT_R12 | yes | - | 404 | 0 |
| PUT | `/api/v1/profiles/crops/{crop_id}` | `upsert_crop` | 693 | IMPLEMENTED_AT_R12 | yes | - | 422 | 0 |
| DELETE | `/api/v1/profiles/crops/{crop_id}` | `delete_crop` | 706 | IMPLEMENTED_AT_R12 | yes | - | 404,422 | 0 |
| POST | `/api/v1/profiles/reload` | `reload_profiles` | 720 | IMPLEMENTED_AT_R12 | yes | - | 400 | 0 |
| PUT | `/api/v1/irrigation/state` | `put_irrigation_state` | 749 | IMPLEMENTED_AT_R12 | yes | J3,J6 | 403,422 | 5 |
| POST | `/api/v1/irrigation/confirmed-dose` | `record_confirmed_irrigation` | 776 | IMPLEMENTED_AT_R12 | yes | J3,J6 | 403,422,500,503 | 7 |
| GET | `/api/v1/irrigation/state` | `get_irrigation_state` | 821 | IMPLEMENTED_AT_R12 | yes | J3,J6 | 422,500,503 | 5 |
| POST | `/api/v1/pump-simulation/operations` | `create_pump_simulation_operation` | 873 | IMPLEMENTED_AT_R12 | yes | J3,J6 | 500,503 | 7 |
| POST | `/api/v1/pump-simulation/operations/{operation_id}/transitions` | `record_pump_simulation_transition` | 932 | IMPLEMENTED_AT_R12 | yes | J3,J6 | 500,503 | 0 |
| GET | `/api/v1/pump-simulation/operations/{operation_id}` | `get_pump_simulation_operation` | 977 | IMPLEMENTED_AT_R12 | yes | J3,J6 | 503 | 0 |
| GET | `/api/v1/pump-simulation/operations` | `list_pump_simulation_operations` | 990 | IMPLEMENTED_AT_R12 | yes | J3,J6 | - | 7 |
| GET | `/api/v1/pump-simulation/accounting` | `get_pump_simulation_accounting` | 997 | IMPLEMENTED_AT_R12 | yes | J3,J6 | 422,503 | 3 |
| POST | `/api/v1/vent-simulation/initialize` | `initialize_vent_simulation` | 1904 | IMPLEMENTED_AT_R12 | yes | J6 | - | 6 |
| POST | `/api/v1/vent-simulation/evaluate` | `evaluate_vent_simulation` | 1926 | IMPLEMENTED_AT_R12 | yes | J6 | 422 | 4 |
| POST | `/api/v1/vent-simulation/operations` | `create_vent_simulation_operation` | 1966 | IMPLEMENTED_AT_R12 | yes | J6 | 422 | 6 |
| POST | `/api/v1/vent-simulation/operations/{operation_id}/transitions` | `transition_vent_simulation_operation` | 2001 | IMPLEMENTED_AT_R12 | yes | J6 | 422 | 0 |
| POST | `/api/v1/vent-simulation/operations/{operation_id}/safety` | `observe_vent_operation_safety` | 2071 | IMPLEMENTED_AT_R12 | yes | J6 | 422 | 0 |
| GET | `/api/v1/vent-simulation/operations/{operation_id}` | `get_vent_simulation_operation` | 2092 | IMPLEMENTED_AT_R12 | yes | J6 | 404,422 | 0 |
| GET | `/api/v1/vent-simulation/state` | `get_vent_simulation_state` | 2121 | IMPLEMENTED_AT_R12 | yes | J6 | 422 | 4 |
| POST | `/api/v1/vent-simulation/overrides` | `activate_vent_override` | 2143 | IMPLEMENTED_AT_R12 | yes | J6 | - | 2 |
| POST | `/api/v1/vent-simulation/overrides/{override_id}/release` | `release_vent_override` | 2167 | IMPLEMENTED_AT_R12 | yes | J6 | - | 0 |
| GET | `/api/v1/vent-simulation/overrides/{override_id}` | `get_vent_override` | 2189 | IMPLEMENTED_AT_R12 | yes | J6 | 404,422 | 0 |
| GET | `/api/v1/vent-simulation/overrides` | `list_vent_overrides` | 2216 | IMPLEMENTED_AT_R12 | yes | J6 | 422 | 2 |
| POST | `/api/v1/readings` | `add_reading` | 2279 | IMPLEMENTED_AT_R12 | yes | J3,J6 | 422 | 14 |
| POST | `/api/v1/readings/batch` | `add_readings_batch` | 2290 | IMPLEMENTED_AT_R12 | yes | J3,J6 | 422 | 2 |
| POST | `/api/v1/cycle` | `run_cycle` | 2400 | IMPLEMENTED_AT_R12 | yes | J3,J6 | 409,422,500,503 | 13 |
| DELETE | `/api/v1/readings` | `clear_readings` | 2660 | IMPLEMENTED_AT_R12 | yes | - | - | 14 |
| POST | `/api/v1/rules/5/evaluate` | `evaluate_disease_rule_only` | 2683 | IMPLEMENTED_AT_R12 | yes | J3,J6 | 422 | 2 |
| GET | `/api/v1/integration/status` | `unified_integration_status` | 2691 | IMPLEMENTED_AT_R12 | yes | - | - | 0 |
| GET | `/api/v1/components` | `unified_component_status` | 2705 | IMPLEMENTED_AT_R12 | yes | - | - | 4 |
| GET | `/api/v1/workflow/plan` | `read_workflow_plan` | 2724 | IMPLEMENTED_AT_R12 | yes | J1,J2,J3,J4,J5,J6 | - | 0 |
| GET | `/api/v1/workflow/dependencies` | `workflow_active_dependencies` | 2729 | IMPLEMENTED_AT_R12 | yes | - | - | 1 |
| POST | `/api/v1/workflow/evaluate` | `evaluate_workflow` | 1409 | IMPLEMENTED_AT_R12 | yes | J1,J2,J3,J4,J5,J6 | 422,500 | 33 |
| POST | `/api/v1/workflow/monitor` | `monitor_with_optional_image` | 1422 | IMPLEMENTED_AT_R12 | yes | J3,J6 | 415,422,500 | 12 |
| GET | `/api/v1/models` | `models` | 46 | IMPLEMENTED_AT_R12 | yes | J3,J6 | - | 5 |
| GET | `/api/v1/guidance/coverage` | `coverage` | 54 | IMPLEMENTED_AT_R12 | yes | J3,J6 | - | 1 |
| GET | `/api/v1/image-guidance/{crop_type}` | `get_image_guidance` | 59 | IMPLEMENTED_AT_R12 | yes | J3,J6 | 422 | 0 |
| POST | `/api/v1/disease/predict` | `disease_predict` | 68 | IMPLEMENTED_AT_R12 | yes | J3,J6 | 415,422,503 | 8 |

## Standalone-only routes (NOT mounted on canonical backend)

| Method | Path | Handler | Status | Authority note |
|---|---|---|---|---|
| GET | `/health` | `health` | IMPLEMENTED_AT_R12 | liveness only |
| GET | `/api/v1/components` | `components` | IMPLEMENTED_AT_R12 | read_only |
| POST | `/api/v1/rules/{rule_number}/evaluate` | `rule_evaluate` | IMPLEMENTED_AT_R12 | standalone only; archived compatibility for rules 1-4; must not be confused with canonical team rule authority |
| POST | `/api/v1/simulation/evaluate` | `simulation_evaluate` | IMPLEMENTED_AT_R12 | advisory batch; caller owns simulation state; no device actions |

## Per-route detail (canonical, grouped)

### GET /
- Handler: `root` @ `api/app.py:442` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Service pointer (docs/health links).
- Error codes in handler: []; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: none
- Journeys: n/a | Test files referencing path: 0

### GET /api/v1/health
- Handler: `health` @ `api/app.py:447` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Process health: status ok, app version, models_loaded, loaded_crop_models, buffered_readings, readings_required, actuation_enabled=false, esp32_connected=false.
- Error codes in handler: []; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: read_only; actuation_enabled=false; esp32_connected=false
- Journeys: n/a | Test files referencing path: 5
- A4 notes: Liveness does not certify model inference or agronomic guidance.

### GET /health
- Handler: `legacy_disease_health` @ `api/app.py:466` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Legacy disease-client liveness URL preserved on the unified app (include_in_schema=False). Proxies health() liveness fields.
- Error codes in handler: []; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: read_only liveness only
- Journeys: n/a | Test files referencing path: 6
- A4 notes: Never a scientific-accuracy or model-readiness claim.

### GET /api/v1/iot/status
- Handler: `iot_status` @ `api/app.py:483` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Read-only commissioned-hardware status from DisabledESP32Adapter.status(); no connection attempts.
- Error codes in handler: []; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: read_only; no hardware transport exists at R12
- Journeys: n/a | Test files referencing path: 2
- A4 notes: DisabledESP32Adapter never connects to physical ESP32 in this release.

### GET /api/v1/iot/contracts
- Handler: `iot_contracts` @ `api/app.py:489` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Legacy versioned ESP32 telemetry envelope (TELEMETRY_SCHEMA_VERSION='1.0', iot/contracts.py) + illustrative example; example_only=true.
- Error codes in handler: []; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: illustrative only; not real data; not F01 v3
- Journeys: n/a | Test files referencing path: 1
- A4 notes: Distinct from the accepted F01 v1/v2/v3 message contracts under contracts/f01/. Mapping to model features requires calibrated units + SensorsManager registry.

### GET /api/v1/config
- Handler: `config` @ `api/app.py:500` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Model input contract constants: features (SELECTED_FEATURES), required_readings, sampling_interval_minutes, forecast_horizon_minutes, registry pointers, and explicit unknown-semantics notes (Iglobe, Rule3 light, Rain, VentLee, Ventwind, Windsp).
- Error codes in handler: []; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: read_only
- Journeys: J3, J6 | Test files referencing path: 1
- A4 notes: Documents that unknown wind/vent/rain semantics stay unknown; no fabricated inputs.

### GET /api/v1/providers
- Handler: `get_api_providers` @ `api/app.py:520` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Registered external weather API providers (APIManager.get_registered_providers).
- Error codes in handler: []; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: read_only
- Journeys: n/a | Test files referencing path: 0

### GET /api/v1/models/registry
- Handler: `get_model_registry` @ `api/app.py:525` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Configured model roles and installed adapter families from config/model_config.json; 500 on config read/parse failure.
- Error codes in handler: [500]; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: read_only
- Journeys: n/a | Test files referencing path: 1

### PUT /api/v1/models/crops/{crop_id}
- Handler: `upsert_crop_model` @ `api/app.py:550` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Upsert a crop climate-model registration (lifecycle-managed); 422 validation.
- Error codes in handler: [422]; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: registry mutation via existing lifecycle; digest-verified protected artifacts unchanged
- Journeys: n/a | Test files referencing path: 0
- A4 notes: No A4 test execution; lifecycle semantics per services/core_component_registry and models.crop_model_router.

### DELETE /api/v1/models/crops/{crop_id}
- Handler: `delete_crop_model` @ `api/app.py:567` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Delete crop model registration; 404 unknown, 422 validation/protected-guard; protected-model deletion gated by services.integration_dependency_gate.check_model_change.
- Error codes in handler: [404, 422]; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: protected artifacts cannot be silently deleted
- Journeys: n/a | Test files referencing path: 0
- A4 notes: MOD-07 style refusal is enforced through the dependency gate.

### GET /api/v1/models/crops
- Handler: `get_crop_model_registry` @ `api/app.py:586` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: List crop climate-model registry entries (enabled flags, ids); 500 on internal failure.
- Error codes in handler: [500]; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: read_only
- Journeys: J1, J2, J4, J5 | Test files referencing path: 3

### POST /api/v1/models/reload
- Handler: `reload_crop_models` @ `api/app.py:599` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Reload crop model registry; 400 on invalid reload request.
- Error codes in handler: [400]; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: reload only; no scientific selection change without reviewed version
- Journeys: n/a | Test files referencing path: 0

### GET /api/v1/sensors/registry
- Handler: `get_sensor_registry` @ `api/app.py:612` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Sensor registry listing (SensorsManager).
- Error codes in handler: []; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: read_only
- Journeys: n/a | Test files referencing path: 1

### GET /api/v1/sensors/mapping
- Handler: `get_feature_mapping` @ `api/app.py:617` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Sensor-to-model-feature mapping (feature compatibility view).
- Error codes in handler: []; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: read_only
- Journeys: n/a | Test files referencing path: 1

### PUT /api/v1/sensors/registry/{sensor_id}
- Handler: `upsert_sensor` @ `api/app.py:622` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Upsert sensor registry entry; 422 validation.
- Error codes in handler: [422]; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: registry mutation; calibration/profile replacement requires reviewed profile (B3.1 policy)
- Journeys: n/a | Test files referencing path: 0

### DELETE /api/v1/sensors/registry/{sensor_id}
- Handler: `delete_sensor` @ `api/app.py:636` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Delete sensor registry entry; 404/422.
- Error codes in handler: [404, 422]; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: registry mutation; required-sensor removal must not silently enable dependent branches
- Journeys: n/a | Test files referencing path: 0

### POST /api/v1/sensors/reload
- Handler: `reload_sensor_configuration` @ `api/app.py:651` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Reload sensor configuration; 400 invalid.
- Error codes in handler: [400]; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: reload only
- Journeys: n/a | Test files referencing path: 1

### POST /api/v1/pre-planting/evaluate
- Handler: `evaluate_pre_planting` @ `api/app.py:668` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Pre-planting Rule1/Rule2 assessment. PrePlantingRequest (extra=forbid): environment pattern ^(open_field|greenhouse)$, soil (required object), optional soil_type/growing_medium/target_crop/measurement_methods/weather/greenhouse_observations/farm/plot/weather_source(fixture|http)/weather_region/weather_latitude/weather_longitude (bools rejected). 422 validation incl. greenhouse observation bounds; 500 internal.
- Request model: `PrePlantingRequest`; params: [{"name": "item", "annotation": "PrePlantingRequest"}]
- Error codes in handler: [422, 500]; validation: 422 stock FastAPI (non-finite sanitized)
- Error notes: 422 = validation (incl. unknown observation fields, bad coords, bad weather_source); 500 = internal failure, not disguised as unavailability.
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: advisory pre-planting assessment only; no planting clearance, no actuation
- Journeys: J1, J2, J4, J5 | Test files referencing path: 5

### GET /api/v1/profiles/crops
- Handler: `list_crops` @ `api/app.py:680` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: List crop profiles (ProfileService).
- Error codes in handler: []; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: read_only
- Journeys: n/a | Test files referencing path: 2

### GET /api/v1/profiles/crops/{crop_id}
- Handler: `get_crop` @ `api/app.py:685` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Get one crop profile; 404 unknown.
- Error codes in handler: [404]; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: read_only
- Journeys: n/a | Test files referencing path: 0

### PUT /api/v1/profiles/crops/{crop_id}
- Handler: `upsert_crop` @ `api/app.py:693` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Upsert crop profile; 422 validation.
- Error codes in handler: [422]; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: profile mutation; disabled/deleted crop cannot silently be used (workflow gate)
- Journeys: n/a | Test files referencing path: 0

### DELETE /api/v1/profiles/crops/{crop_id}
- Handler: `delete_crop` @ `api/app.py:706` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Delete crop profile; 404/422.
- Error codes in handler: [404, 422]; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: profile mutation; dependent model deletion still gated
- Journeys: n/a | Test files referencing path: 0

### POST /api/v1/profiles/reload
- Handler: `reload_profiles` @ `api/app.py:720` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Reload crop profiles; 400 invalid.
- Error codes in handler: [400]; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: reload only
- Journeys: n/a | Test files referencing path: 0

### PUT /api/v1/irrigation/state
- Handler: `put_irrigation_state` @ `api/app.py:749` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Persist a validated irrigation state snapshot supplied by the TRUSTED internal adapter. IrrigationStateIn: crop, medium?, moisture_method?, farm?, plot?, state (object). Requires header x-agrisence-trusted-adapter-token equal to env AGRISENCE_TRUSTED_ADAPTER_TOKEN (hmac compare); fail closed 403 when unconfigured/missing/invalid.
- Request model: `IrrigationStateIn`; params: [{"name": "item", "annotation": "IrrigationStateIn"}, {"name": "request", "annotation": "Request"}]
- Error codes in handler: [403, 422]; validation: 422 stock FastAPI (non-finite sanitized)
- Error notes: 403 untrusted/unconfigured; 422 validation/store error; response includes scope and actuation_enabled=false.
- Auth: trusted_adapter_token (403 fail-closed); farm/plot is a persistence partition, NOT authentication
- Authority: genuinely-trusted path: only this endpoint may lower daily/cycle counters or set last-dose history; actuation_enabled=false in response
- Journeys: J3, J6 | Test files referencing path: 5

### POST /api/v1/irrigation/confirmed-dose
- Handler: `record_confirmed_irrigation` @ `api/app.py:776` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Record measured delivered water (never a recommendation). ConfirmedIrrigationIn: crop, medium?, moisture_method?, farm?, plot?, event_id, timestamp, delivered_ml>0, moisture_vwc_pct in [0,100]?. Trusted adapter token required (403 fail-closed). Trusted farm timezone resolution (AGRISENCE_IRRIGATION_TZ / store.trusted_tz).
- Request model: `ConfirmedIrrigationIn`; params: [{"name": "item", "annotation": "ConfirmedIrrigationIn"}, {"name": "request", "annotation": "Request"}]
- Error codes in handler: [403, 422, 500, 503]; validation: 422 stock FastAPI (non-finite sanitized)
- Error notes: 503 TrustedTimezoneUnavailable or persistence/sqlite unavailable; 422 ConfirmedDeliveryInputError/ConfirmedDeliveryConflict; 500 internal; distinct from generic failure.
- Auth: trusted_adapter_token (403 fail-closed)
- Authority: confirmed-dose accounting is an authoritative delivery record; a pump command is NOT delivered water; actuation_enabled=false
- Journeys: J3, J6 | Test files referencing path: 7

### GET /api/v1/irrigation/state
- Handler: `get_irrigation_state` @ `api/app.py:821` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Read authoritative irrigation state for crop/medium/moisture_method scope; optional tz-aware local_datetime read-only hint (future-dated rejected); rollover derived from trusted clock only.
- Error codes in handler: [422, 500, 503]; validation: 422 stock FastAPI (non-finite sanitized)
- Error notes: 422 validation (blank/non-string farm/plot, naive or future local_datetime); 503 trusted timezone unavailable; 500 internal timezone failure.
- Auth: none (read)
- Authority: read-only by contract: a read or future-dated query can never rewrite authoritative history
- Journeys: J3, J6 | Test files referencing path: 5

### POST /api/v1/pump-simulation/operations
- Handler: `create_pump_simulation_operation` @ `api/app.py:873` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Create software-only simulated pump operation. CreatePumpOperationIn (extra=forbid, strict): event_id, farm?, plot?, crop, stage, environment(open_field|greenhouse), medium, moisture_method, simulation AND simulation_confirmed both literal true (double opt-in), moisture{}, dose{}, exactly one of water_source|water_level (non-empty objects), low_tank_pct in [0,100) (bool rejected), actual_flow_ml?, require_flow_feedback?, payload{}. Server re-evaluates Rule4 decision atomically and derives dose/limits/runtime/flow/tolerance; caller-supplied authority values are not accepted.
- Request model: `CreatePumpOperationIn`; params: [{"name": "item", "annotation": "CreatePumpOperationIn"}, {"name": "request", "annotation": "Request"}]
- Error codes in handler: [500, 503]; validation: 422 stock FastAPI (non-finite sanitized)
- Error notes: 503 service unavailable (PumpSimulationError/persistence); 500 internal; 422 via FastAPI validation (strict types, literal booleans).
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: simulation_only; never a physical pump command; actuator execution disabled at R12
- Journeys: J3, J6 | Test files referencing path: 7

### POST /api/v1/pump-simulation/operations/{operation_id}/transitions
- Handler: `record_pump_simulation_transition` @ `api/app.py:932` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Record simulated pump lifecycle transition. TransitionPumpOperationIn (extra=forbid, strict): event_id, event_type in acknowledge|start|stop|confirm|fail|cancel, expected_version>=1 int (bool rejected), simulation+simulation_confirmed literal true, evidence?, farm?, plot?. Re-verifies persisted authorized simulation context (double opt-in + resource match).
- Request model: `TransitionPumpOperationIn`; params: [{"name": "operation_id", "annotation": "str"}, {"name": "item", "annotation": "TransitionPumpOperationIn"}, {"name": "request", "annotation": "Request"}]
- Error codes in handler: [500, 503]; validation: 422 stock FastAPI (non-finite sanitized)
- Error notes: 503 unavailable; 500 internal; 422 validation/conflict.
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: simulation_only state machine; stop-unknown is never converted to safe completion; no physical authority
- Journeys: J3, J6 | Test files referencing path: 0

### GET /api/v1/pump-simulation/operations/{operation_id}
- Handler: `get_pump_simulation_operation` @ `api/app.py:977` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Read one simulated pump operation; 503 on service unavailability.
- Error codes in handler: [503]; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: read_only simulation state
- Journeys: J3, J6 | Test files referencing path: 0

### GET /api/v1/pump-simulation/operations
- Handler: `list_pump_simulation_operations` @ `api/app.py:990` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: List simulated pump operations (scoped by farm/plot query params).
- Error codes in handler: []; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: read_only simulation state
- Journeys: J3, J6 | Test files referencing path: 7

### GET /api/v1/pump-simulation/accounting
- Handler: `get_pump_simulation_accounting` @ `api/app.py:997` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Confirmed-dose water accounting for scope; 422 validation, 503 unavailable.
- Error codes in handler: [422, 503]; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: read_only accounting over trusted confirmed deliveries; simulation volume never presented as delivered water
- Journeys: J3, J6 | Test files referencing path: 3

### POST /api/v1/vent-simulation/initialize
- Handler: `initialize_vent_simulation` @ `api/app.py:1904` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Initialize vent simulation for farm/plot (InitializeVentIn); independent windows A/B identity.
- Request model: `InitializeVentIn`; params: [{"name": "item", "annotation": "InitializeVentIn"}]
- Error codes in handler: []; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: simulation_only; no window movement
- Journeys: J6 | Test files referencing path: 6

### POST /api/v1/vent-simulation/evaluate
- Handler: `evaluate_vent_simulation` @ `api/app.py:1926` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Evaluate vent decision from explicit measurements/weather (EvaluateVentIn; VentMeasurementIn value must be raw JSON number — bools/numeric strings/non-finite rejected before coercion; unit in °C|%RH; tz-aware timestamp; quality/source required). 422 fail-fast at HTTP boundary.
- Request model: `EvaluateVentIn`; params: [{"name": "item", "annotation": "EvaluateVentIn"}, {"name": "request", "annotation": "Request"}]
- Error codes in handler: [422]; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: advisory recommendation_only; evaluated, not actuated
- Journeys: J6 | Test files referencing path: 4

### POST /api/v1/vent-simulation/operations
- Handler: `create_vent_simulation_operation` @ `api/app.py:1966` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Create simulated vent operation (CreateVentOperationIn, strict, double opt-in); 422 validation.
- Request model: `CreateVentOperationIn`; params: [{"name": "item", "annotation": "CreateVentOperationIn"}]
- Error codes in handler: [422]; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: simulation_only; servo command is not confirmed window position
- Journeys: J6 | Test files referencing path: 6

### POST /api/v1/vent-simulation/operations/{operation_id}/transitions
- Handler: `transition_vent_simulation_operation` @ `api/app.py:2001` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Transition simulated vent operation (TransitionVentIn); 422 validation.
- Request model: `TransitionVentIn`; params: [{"name": "operation_id", "annotation": "str"}, {"name": "item", "annotation": "TransitionVentIn"}]
- Error codes in handler: [422]; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: simulation_only; unknown position/stop never treated as safe
- Journeys: J6 | Test files referencing path: 0

### POST /api/v1/vent-simulation/operations/{operation_id}/safety
- Handler: `observe_vent_operation_safety` @ `api/app.py:2071` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Observe safety evidence for a simulated vent operation (ObserveVentSafetyIn); 422 validation.
- Request model: `ObserveVentSafetyIn`; params: [{"name": "operation_id", "annotation": "str"}, {"name": "item", "annotation": "ObserveVentSafetyIn"}, {"name": "request", "annotation": "Request"}]
- Error codes in handler: [422]; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: safety observation is simulation evidence; missing commissioned feedback cannot enable motion
- Journeys: J6 | Test files referencing path: 0

### GET /api/v1/vent-simulation/operations/{operation_id}
- Handler: `get_vent_simulation_operation` @ `api/app.py:2092` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Read one simulated vent operation; 404 unknown, 422 validation.
- Error codes in handler: [404, 422]; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: read_only simulation state
- Journeys: J6 | Test files referencing path: 0

### GET /api/v1/vent-simulation/state
- Handler: `get_vent_simulation_state` @ `api/app.py:2121` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Read vent simulation state (historical vs current trusted simulated position reconciliation); 422 validation.
- Error codes in handler: [422]; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: read_only; servo demand does not establish measured position
- Journeys: J6 | Test files referencing path: 4

### POST /api/v1/vent-simulation/overrides
- Handler: `activate_vent_override` @ `api/app.py:2143` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Activate a vent override (ActivateOverrideIn) with explicit authorization semantics.
- Request model: `ActivateOverrideIn`; params: [{"name": "item", "annotation": "ActivateOverrideIn"}]
- Error codes in handler: []; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: simulation-only override; never physical
- Journeys: J6 | Test files referencing path: 2

### POST /api/v1/vent-simulation/overrides/{override_id}/release
- Handler: `release_vent_override` @ `api/app.py:2167` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Release a vent override (ReleaseOverrideIn).
- Request model: `ReleaseOverrideIn`; params: [{"name": "override_id", "annotation": "str"}, {"name": "item", "annotation": "ReleaseOverrideIn"}]
- Error codes in handler: []; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: simulation-only
- Journeys: J6 | Test files referencing path: 0

### GET /api/v1/vent-simulation/overrides/{override_id}
- Handler: `get_vent_override` @ `api/app.py:2189` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Read one override; 404/422.
- Error codes in handler: [404, 422]; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: read_only
- Journeys: J6 | Test files referencing path: 0

### GET /api/v1/vent-simulation/overrides
- Handler: `list_vent_overrides` @ `api/app.py:2216` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: List overrides; 422 validation.
- Error codes in handler: [422]; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: read_only
- Journeys: J6 | Test files referencing path: 2

### POST /api/v1/readings
- Handler: `add_reading` @ `api/app.py:2279` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Ingest one climate reading (ReadingIn: extra=allow; timestamp?, features{}, sensors{}, external{}, farm?, plot? with non-empty-string-when-provided scope validation). 202 on cadence-interval restart acknowledgment; 422 on rejection.
- Request model: `ReadingIn`; params: [{"name": "item", "annotation": "ReadingIn"}]
- Error codes in handler: [422]; validation: 422 stock FastAPI (non-finite sanitized)
- Error notes: 202 = ReadingIntervalRestarted acknowledgment (buffer restart); 422 = invalid reading; scope omission selects legacy default buffer; scoped callers never share climate history.
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: in-memory six-sample climate buffer per scope; not a durable ingress (B4 future)
- Journeys: J3, J6 | Test files referencing path: 14

### POST /api/v1/readings/batch
- Handler: `add_readings_batch` @ `api/app.py:2290` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Ingest 1..100 chronological readings (Body min_length=1 max_length=100). Cadence restart returns 202 and stops the batch (reports index, accepted_before_restart, remaining_items_not_processed); invalid item returns 422 with index/accepted_before_error/current_reading_stored/readings_collected.
- Request model: `list[ReadingIn]`; params: [{"name": "items", "annotation": "list[ReadingIn]"}]
- Error codes in handler: [422]; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: in-memory buffer; not durable ingress
- Journeys: J3, J6 | Test files referencing path: 2

### POST /api/v1/cycle
- Handler: `run_cycle` @ `api/app.py:2400` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Legacy team monitoring cycle (greenhouse only). CycleContext: crop, stage, environment(default greenhouse), local_datetime?, medium?, moisture_method?, farm?, plot?, irrigation?, soil_moisture?, soil_analysis?, water_level?, ppfd_series?, lux_series?, devices?, ventilation_safety?. 409 when scope buffer lacks REQUIRED_READINGS(6) or latest reading outside freshness window (MAX_INPUT_AGE_SECONDS=600, clock lead -30s); 422 open-field ('This API version supports greenhouse only') or unregistered crop; 503 persistence; 500 internal. Response: status, input_compatibility, prediction, decisions(rule1-4), scope, controllers.irrigation (recommendation), controllers.ventilation (recommendation_only, executed=false, simulation_only=true, physical_vent_command=false, actuation_enabled=false, failure_kind service_unavailable|internal_error on degradation), safety block.
- Request model: `CycleContext`; params: [{"name": "context", "annotation": "CycleContext"}]
- Error codes in handler: [409, 422, 500, 503]; validation: 422 stock FastAPI (non-finite sanitized)
- Error notes: 409 not-ready/stale (distinct from 422 invalid); ventilation degradation distinguishes known-unavailable vs internal_error; R12 corrected nested-null scope policy selection.
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: recommendation-only; actuator execution intentionally disabled; ventilation failure never disguised as success and never authorizes movement
- Journeys: J3, J6 | Test files referencing path: 13

### DELETE /api/v1/readings
- Handler: `clear_readings` @ `api/app.py:2660` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Clear climate buffer(s); optional farm/plot query scope; returns status cleared + scope.
- Error codes in handler: []; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: in-memory buffer clear only; no durable data touched
- Journeys: n/a | Test files referencing path: 14

### POST /api/v1/rules/5/evaluate
- Handler: `evaluate_disease_rule_only` @ `api/app.py:2683` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Dedicated canonical Rule5 disease-guidance endpoint (payload: dict Body). Delegates to agrisense.rules_bridge.evaluate_rule(5, payload). 422 on ValueError.
- Error codes in handler: [422]; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: advisory guidance only; no treatment/actuation output
- Journeys: J3, J6 | Test files referencing path: 2
- A4 notes: Canonical Rule5 authority. Standalone legacy /api/v1/rules/{rule_number}/evaluate (1-4) is NOT mounted here.

### GET /api/v1/integration/status
- Handler: `unified_integration_status` @ `api/app.py:2691` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Unified integration status: workflow_version unified_v1, canonical_core team_v1.2.4, disease_source v1.5, rules_1_to_4_authority team_core, component registry, disease model manifest, climate_models_loaded, hardware_actuation_enabled=false, scientific_diagnosis_certified=false.
- Error codes in handler: []; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: read_only status; explicitly non-certifying
- Journeys: n/a | Test files referencing path: 0

### GET /api/v1/components
- Handler: `unified_component_status` @ `api/app.py:2705` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Unified component lifecycle status: authoritative_core_rules (services.core_component_registry.status), disease rule5/rule5_guidance active+versions, disease_models active, pointer to /api/v1/models/crops, legacy_rules_1_4='archived_compatibility_only_not_used_by_unified_workflow', specialist_approved=false, live_hardware_actuation_enabled=false.
- Error codes in handler: []; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: read_only lifecycle inspection
- Journeys: n/a | Test files referencing path: 4

### GET /api/v1/workflow/plan
- Handler: `read_workflow_plan` @ `api/app.py:2724` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Workflow graph plans from services.workflow_graph.load_graph() (config/workflow_graph.json schema_version 1.0): six plans keyed '<environment>:<scenario>' (open_field|greenhouse × recommend_crop|plant_selected_crop|monitor_existing_crop), each with execution_policy/note/sequence.
- Error codes in handler: []; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: read_only graph inspection
- Journeys: J1, J2, J3, J4, J5, J6 | Test files referencing path: 0

### GET /api/v1/workflow/dependencies
- Handler: `workflow_active_dependencies` @ `api/app.py:2729` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Read-only dependency preview: crop profiles, climate models, protected_model_deletions via check_model_change(id,'delete'); note that rule/model changes still require approved staging/preflight.
- Error codes in handler: []; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: read_only; no mutation
- Journeys: n/a | Test files referencing path: 1

### POST /api/v1/workflow/evaluate
- Handler: `evaluate_workflow` @ `api/unified_workflow.py:1409` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Unified six-journey workflow evaluation. WorkflowRequest (extra=forbid): environment Literal[open_field|greenhouse], scenario Literal[recommend_crop|plant_selected_crop|monitor_existing_crop], crop?, soil?, soil_type?, growing_medium?, measurement_methods{}, weather?, greenhouse_observations?, stage(default vegetative), run_climate_cycle(bool default false), climate_context?, disease_model_version?, weather_source?/weather_region?/weather_latitude?/weather_longitude?, farm?/plot? (canonical request-level scope; NOT authentication), month? (int 1..12, bool rejected), farm_region?, planting_date? (ISO YYYY-MM-DD), planting_intent?, greenhouse_capability?, irrigation? (independent Rule4 block; server-persisted state authoritative; client state never trusted to lower usage). Scope resolution: ONE canonical (farm,plot) per request; component scopes must agree or explicit 422 conflict. Response includes executed/skipped components, per-block status, advisory authority blocks; irrigation internal failure 500; validation/graph errors 422.
- Request model: `WorkflowRequest`; params: [{"name": "payload", "annotation": "WorkflowRequest"}]
- Error codes in handler: [422, 500]; validation: 422 stock FastAPI (non-finite sanitized)
- Error notes: 422 = validation/scope conflict/graph error (incl. R11/R12 malformed-scope rejections); 500 = IrrigationInternalError (not disguised as unavailability).
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: advisory_not_planting_permit; never actuates; independent branches degrade explicitly (missing one optional branch does not erase another valid branch)
- Journeys: J1, J2, J3, J4, J5, J6 | Test files referencing path: 33
- A4 notes: J-mapping: open_field:recommend_crop=J2, open_field:plant_selected_crop=J1, open_field:monitor_existing_crop=J3, greenhouse:recommend_crop=J5, greenhouse:plant_selected_crop=J4, greenhouse:monitor_existing_crop=J6.

### POST /api/v1/workflow/monitor
- Handler: `monitor_with_optional_image` @ `api/unified_workflow.py:1422` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Multipart monitoring with optional real disease inference: Form request_json (WorkflowRequest JSON, must be scenario=monitor_existing_crop) + optional UploadFile. Without image: status monitoring_partial_without_image. Unsupported crop: no fallback model — invalid MIME still 415, requested unregistered model version 422, else disease_inference_unavailable degradation. With image: delegates to agrisense.api.disease_predict (no re-implementation); DiseaseComponentUnavailable(503) becomes monitoring_partial_disease_unavailable (receipt alone is not validity or prediction). Rule5 environmental advisory handoff is one-way, non-actuating (single RH reading is not diagnostic).
- Request model: `Form(request_json) + optional file`; params: [{"name": "request_json", "annotation": "str"}, {"name": "file", "annotation": "UploadFile | None"}]
- Error codes in handler: [415, 422, 500]; validation: 422 stock FastAPI (non-finite sanitized)
- Error notes: 415 invalid MIME (not hidden behind degradation); 422 invalid payload/scenario/model-version; 500 irrigation internal.
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: advisory; image receipt is not successful inference; disease_environment_advisory never injects device commands
- Journeys: J3, J6 | Test files referencing path: 12
- A4 notes: Calls the existing V1.5 disease endpoint function directly.

### GET /api/v1/models
- Handler: `models` @ `agrisense/api.py:46` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Disease model manifest (agrisense.registry.manifest). Copied into canonical app via dynamic APIRoute append.
- Error codes in handler: []; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: read_only manifest
- Journeys: J3, J6 | Test files referencing path: 5

### GET /api/v1/guidance/coverage
- Handler: `coverage` @ `agrisense/api.py:54` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Guidance coverage (agrisense.rules_bridge.guidance_coverage). Note in response: absent guidance or reviewed=false MUST NOT be represented as approved. Copied into canonical.
- Error codes in handler: []; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: read_only coverage
- Journeys: J3, J6 | Test files referencing path: 1

### GET /api/v1/image-guidance/{crop_type}
- Handler: `get_image_guidance` @ `agrisense/api.py:59` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Static image guidance for a crop (agrisense.images.image_guidance); 422 unknown crop. Copied into canonical.
- Error codes in handler: [422]; validation: 422 stock FastAPI (non-finite sanitized)
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: static guidance; reviewed=false is not specialist-approved
- Journeys: J3, J6 | Test files referencing path: 0

### POST /api/v1/disease/predict
- Handler: `disease_predict` @ `agrisense/api.py:68` (blob at baseline: `see fingerprints`)
- Status: IMPLEMENTED_AT_R12 | Evidence: STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)
- Summary: Disease image inference: multipart file + crop_type + stage? + setting(open_field|greenhouse) + model_version?. Content type must be image/jpeg|image/png|application/octet-stream (415). MAX_FILE_BYTES bound; read_upload validation (InvalidImage 422); select_model registry gate (422 unknown crop/version); predict (ModelUnavailable -> 503 DiseaseComponentUnavailable; RegistryError/PredictionContractError/ComponentError -> 503; unexpected -> sanitized 503). Response: prediction, image_validation, rule_5 guidance, limitations (experimental, no treatment/actuation, release status). Copied into canonical.
- Request model: `multipart file+form`; params: [{"name": "file", "annotation": "UploadFile"}, {"name": "crop_type", "annotation": "str"}, {"name": "stage", "annotation": "str | None"}, {"name": "setting", "annotation": "str"}, {"name": "model_version", "annotation": "str | None"}]
- Error codes in handler: [415, 422, 503]; validation: 422 stock FastAPI (non-finite sanitized)
- Error notes: 415 MIME; 422 invalid image/crop/version/setting; 503 known-unavailable model or contract error; sanitized 500-class internal sanitized to 503 message — invalid requests never hidden as normal model absence.
- Auth: none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)
- Authority: experimental classification, not a confirmed diagnosis; no pesticide/fertilizer dose or device actuation generated
- Journeys: J3, J6 | Test files referencing path: 8

## Standalone-only route detail

### GET /health (standalone disease app)
- Handler: `health` @ `agrisense/api.py:39`
- Status: IMPLEMENTED_AT_R12 | canonical_mounted: false
- Summary: Standalone disease-app liveness: service agrisense-integration, status api_running, climate_models deferred, real_device_commands_enabled=false; api_running does not guarantee YOLO/model loading.
- Authority: liveness only

### GET /api/v1/components (standalone disease app)
- Handler: `components` @ `agrisense/api.py:50`
- Status: IMPLEMENTED_AT_R12 | canonical_mounted: false
- Summary: Standalone component status (agrisense.component_lifecycle.status). NOT copied to canonical; canonical /api/v1/components is the unified handler.
- Authority: read_only

### POST /api/v1/rules/{rule_number}/evaluate (standalone disease app)
- Handler: `rule_evaluate` @ `agrisense/api.py:105`
- Status: IMPLEMENTED_AT_R12 | canonical_mounted: false
- Summary: Standalone legacy Rule1-Rule5 evaluation route (RulePayload: crop_type, setting, stage?, now?, readings{}, context{}, prediction?). Legacy 1-4 numbering belongs to the archived compatibility implementation and is NOT mounted on the canonical backend; canonical team rule authority is /api/v1/workflow/evaluate and /api/v1/cycle.
- Authority: standalone only; archived compatibility for rules 1-4; must not be confused with canonical team rule authority

### POST /api/v1/simulation/evaluate (standalone disease app)
- Handler: `simulation_evaluate` @ `agrisense/api.py:117`
- Status: IMPLEMENTED_AT_R12 | canonical_mounted: false
- Summary: Stateless advisory batch evaluation (list of <=100 {rule_number:int, payload}); per-item 422/503 classification; response flags device_actions_executed=false, state_management=caller_owned, climate_models=deferred_not_connected. Standalone-only; not copied to canonical.
- Authority: advisory batch; caller owns simulation state; no device actions

## Reference assets (offline, accepted or draft)

- `contracts/f01/v1/message.schema.json` — f01_message_schema v1 — **REFERENCE_OFFLINE_ONLY** — Legacy v1 default offline structural schema (accepted F01 Gate A baseline).
- `contracts/f01/v2/message.schema.json` — f01_message_schema v2 — **REFERENCE_OFFLINE_ONLY** — Explicit v2 selection schema.
- `contracts/f01/v3/message.schema.json` — f01_message_schema v3 — **REFERENCE_OFFLINE_ONLY** — Explicit isolated reference v3: envelope {session_id, content, sha256}, additionalProperties=false; $defs kinds incl. telemetry/heartbeat/command/ack/result/capture_request/capture_status/image_receipt/image_upload/operation_evidence/digest/timestamp/uint/quality/identifier/content. Structural projection only; no proof of delivery, authority or verified actuator state. No wire-selected downgrade.
- `contracts/f01/vectors/v1/vectors.json + verify-node.cjs` — jcs_sha256_vectors v1 — **REFERENCE_OFFLINE_ONLY** — RFC8785 JCS/SHA-256 reference vectors with Node verifier.
- `contracts/f01/vectors/v2/vectors.json + verify-node.cjs` — jcs_sha256_vectors v2 — **REFERENCE_OFFLINE_ONLY** — RFC8785 JCS/SHA-256 reference vectors with Node verifier (shared blob 7f67dc6b9eb085fc3a39e4c5881e2bf39f80858b with v1 verifier).
- `contracts/f01/rest/v1/openapi.json + fixtures.json` — rest_projection_mock 1.0.0-draft — **REFERENCE_OFFLINE_ONLY** — 'F01 proposed user-facing projection mock' — proposed projection reference, NOT evidence of live endpoint availability. Paths: POST /devices/enrollment-requests; GET /devices/{device_id}, /assignments/{assignment_id}, /devices/{device_id}/telemetry, /devices/{device_id}/heartbeat, /pump-operations/{operation_id}, /windows/{window_id}, /commands/{command_id}, /captures/{capture_id}.
- `contracts/f01/rest/v2/openapi.json + fixtures.json` — rest_projection_mock 2.0.0-draft — **REFERENCE_OFFLINE_ONLY** — v2 draft projection mock; same proposed path set; fixtures keyed enrollment_request/enrollment_accepted/offline_device/assignment/stale_telemetry/unknown_pump/window_a/window_b.
- `iot/contracts.py (TELEMETRY_SCHEMA_VERSION='1.0')` — legacy_device_telemetry_envelope 1.0 — **IMPLEMENTED_AT_R12** — In-process legacy telemetry validation (freshness window MAX_TELEMETRY_AGE_S=600, clock lead 30s, <=64 sensors, finite non-bool values). Served illustratively via GET /api/v1/iot/contracts. Distinct from F01 v1/v2/v3 message contracts; NOT a network ingress.
- `config/workflow_graph.json` — workflow_graph schema_version 1.0 — **IMPLEMENTED_AT_R12** — Six plans '<environment>:<scenario>' with execution_policy/note/sequence; loaded by services/workflow_graph.load_graph and exposed via GET /api/v1/workflow/plan.
- `config/core_component_registry.json + services/core_component_registry.py` — component_registry n/a — **IMPLEMENTED_AT_R12** — Authoritative core component registry (team rules/climate), inspected via GET /api/v1/components.
- `component_registry.json + agrisense/component_registry.py + agrisense/component_lifecycle.py` — disease_component_registry v1.5 — **IMPLEMENTED_AT_R12** — Disease-side component registry/lifecycle (rule5, rule5_guidance), digest-verified loading.

## Planned interfaces (no R12 endpoint)

- **B4 trusted in-process f01-msg/3.0 telemetry/heartbeat ingestion SERVICE (isolated simulation; NOT an HTTP/network ingress surface)** — PLANNED — source: V4 §6.2; M3_F_F02_A_DURABLE_IOT_PERSISTENCE_DESIGN.md — Proposed trusted in-process isolated-simulation v3 ingestion service/interface: exact raw bytes; trusted server-owned simulation context; explicit f01-msg/3.0 selection; accepted registry/session/grant primitives; authorization before replay and deduplication; durable atomic telemetry/heartbeat persistence; immutable evidence; correct gap/cursor/receipt behavior. B4 does NOT authorize a production HTTP ingestion endpoint, a live network gateway, MQTT deployment, HTTPS deployment, real hardware control, or production credentials. F04 owns later continuous transport and gateway integration, subject to its dependency and security review. Depends on S5 acceptance + owner authorization. Reuses B1/B2 persistence/authorization primitives. No R12 HTTP surface exists or is claimed; no B4 endpoint name or path is invented here.
- **F02-C durable freshness/recovery status endpoints** — PLANNED — source: V4 §6.3 — Trusted receipt time vs source timestamps; no R12 surface.
- **F03 command ledger / transactional outbox / ACK-result-expiry endpoints** — PLANNED — source: V4 §6.4 — No R12 surface; pump/vent simulation services are the reuse base, not command authority.
- **F04 secure continuous transport (MQTT candidate) integration** — PLANNED — source: V4 §6.5 — No broker, topics, TLS/ACL or principal propagation exists at R12; DisabledESP32Adapter only.
- **F05 IoT integration acceptance gate** — PLANNED — source: V4 §6.6
- **M3-G01 users/roles/membership/tenant authentication & authorization** — PLANNED — source: V4 §6.7 G01 — R12 has NO user/tenant auth: farm/plot are scope partition keys, not authentication; only the trusted-adapter token guards two irrigation write endpoints.
- **M3-G02 autonomous scheduler/workers** — PLANNED — source: V4 §6.7 G02 — Backend currently cannot run autonomous workflows without request triggers; G02 future.
- **M3-G03 camera capture scheduling/durable storage/inference jobs** — PLANNED — source: V4 §6.7 G03 — R12 image path is synchronous multipart POST /api/v1/disease/predict (+ workflow /monitor); no durable capture/receipt storage.
- **M3-G04 faults/alerts/notification delivery** — PLANNED — source: V4 §6.7 G04
- **M3-G05 component lifecycle hardening MOD-01..12** — PLANNED — source: V4 §4.2/§6.7 G05 — Lifecycle inspection endpoints exist; full replacement/rollback executable acceptance pending G05.
- **M3-G06 six-journey integrated acceptance** — PLANNED — source: V4 §6.7 G06
- **M5 release/deployment readiness** — PLANNED — source: V4 §8.2

## Blocked capabilities

- **Physical actuation (pump/vent/window/servo commands to hardware)** — BLOCKED — Actuator execution intentionally disabled at R12 (app description; DisabledESP32Adapter; actuation_enabled=false everywhere); hardware uncommissioned; physical authorization requires M4-C and separate owner approval.
- **Production MQTT broker / trusted publisher principal propagation** — BLOCKED — No broker, TLS, ACL or credential provisioning exists; F04 gate open (V4 D3).
- **Durable IoT ingestion / replay / grants at runtime** — BLOCKED — B1/B2/B3.1 primitives exist as bounded accepted offline components; the B4 in-process ingestion SERVICE is not implemented and A4 authorizes no HTTP/network ingress surface for it (F04 owns later transport, subject to dependency and security review).
- **Production user/tenant authentication** — BLOCKED — M3-G01 pending; R12 unauthenticated except optional trusted-adapter token; deployment authentication must not be inferred from local request schemas.
- **Image capture storage + asynchronous inference pipeline** — BLOCKED — M3-G03 pending; JPEG receipt vs inference distinction must be preserved in any future contract.

## R11/R12 corrections reflected in this inventory
- R11: 48 actual malformed scope rejections reproduced then fixed (policy/create/transition); projection validation; falsey clock and None freshness bypass corrected.
- R12: workflow nested-null scope selected wrong policy corrected; accounting blank scope 500->422; controlled valid network freshness proof; numeric overflow and strict flag candidate.
- Source-verified scope contract: farm/plot omission or None permitted only where documented; malformed blank/non-string values rejected (422); values trimmed; scopes are partition keys, never authentication.
- Documented-null vs invalid-internal-null: cycle ventilation degradation distinguishes failure_kind service_unavailable vs internal_error; confirmed-dose distinguishes 422 input/conflict vs 503 unavailable vs 500 internal.
- Boolean coercion boundaries: CreatePumpOperationIn/TransitionPumpOperationIn require literal true double opt-in (strict mode, no truthy coercion); low_tank_pct/month/expected_version reject bools; vent measurement values reject bools/numeric strings/non-finite before coercion.
- Freshness: MAX_INPUT_AGE_SECONDS=600 with -30s clock lead on cycle; legacy telemetry envelope 600s/30s; GET irrigation state rejects future-dated local_datetime and naive timestamps.

## Unresolved interface decisions
- **A4-ID-01** (REST mock v2 projection vs canonical routes): contracts/f01/rest/v2 (2.0.0-draft) proposes device projection paths (/devices/..., /pump-operations/..., /windows/..., /commands/..., /captures/...) that do NOT exist on the canonical backend. Central integration must decide whether the projection mock is ever reconciled into live endpoints, and under which version, before external clients target it.
- **A4-ID-02** (Standalone /api/v1/components vs canonical unified handler): Both apps define GET /api/v1/components. Canonical copies only 4 disease routes; the standalone variant is not mounted. Future contract freeze should state explicitly which handler is authoritative for clients (canonical unified handler is, per source comments).
- **A4-ID-03** (Legacy telemetry v1.0 envelope vs F01 v1/v2/v3 message contracts): iot/contracts.py TELEMETRY_SCHEMA_VERSION='1.0' (in-process, illustrative endpoint) coexists with accepted F01 v1/v2/v3 offline schemas. B4 must select f01-msg/3.0 explicitly; the legacy envelope must not be wire-downgradeable. Version-negotiation semantics remain a shared decision.
- **A4-ID-04** (R13 boolean coercion corrections are NOT part of the R12 contract): Owner-approved R13 (pending on A1) corrects upstream bool(require_flow_feedback) coercion at api/unified_workflow.py lines ~745/763, services/pump_simulation.py line ~1148, api/app.py line ~889 (review schema before changing). A4 fixtures describe R12 behavior only; central-reviewed revisions enter the accepted package later.
- **A4-ID-05** (Idempotency/retry semantics for POST endpoints): R12 POSTs generally lack documented idempotency keys (event_id exists on pump/vent/confirmed-dose payloads and provides dedup there). Client retry guidance must be endpoint-specific; no blanket retry assumption.
- **A4-ID-06** (OpenAPI generation): No isolated supported runtime with FastAPI is available in the A4 sandbox (import fastapi fails). Inventory is STATIC_INVENTORY_ONLY. Final integrated regression must regenerate actual OpenAPI from accepted source and re-run conformance.

## Shared dependency fingerprints (git blob at baseline)

```json
{
  "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/agrisense/adapters.py": "66309a0ba1f74cbad55613edbf997a70388f494b",
  "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/agrisense/api.py": "e9c8084498353f2f21e910a047a6fd201c714136",
  "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/agrisense/images.py": "c8f9461a1f1ee5f4217c3cfd761b1f13c8ba80ed",
  "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/agrisense/registry.py": "c0990f68910af5966cb5689d403d1f5eee18327a",
  "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/agrisense/rules_bridge.py": "bfd0701b96a8b975312c24cc9485b98b5c3061c0",
  "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/api/app.py": "8c8a2c9ae5300a16f4d876ce2eca1178aeae3fe7",
  "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/api/unified_workflow.py": "1e46a304077a32d86c80b0bcf64bdcabb05f5538",
  "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/component_registry.json": "3e699c5430c53cf0dc99269db57ad28b7840c4a8",
  "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/config/core_component_registry.json": "b98d2878dbb8a00b727783469f5f47680b8e290f",
  "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/config/f02_b3_2_feature_contracts.json": "838a8775c5e0c48f9e84e8a34651da03892aa3bb",
  "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/config/workflow_graph.json": "78699d1d2da93a4d07b05ec379962a2fb3f84e06",
  "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/contracts/f01/rest/v1/openapi.json": "8ad35f6f0d6b85ae6ecf6b650f20cdac581c41b6",
  "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/contracts/f01/rest/v2/openapi.json": "8f60825523e42ef89c9c9cd728f9d5db0d722c15",
  "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/contracts/f01/v1/message.schema.json": "adc70f2190d9004baa1cab1ea7ca4167abcaa6c8",
  "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/contracts/f01/v2/message.schema.json": "009f6eb949fbb264643949e561eaab9aa5a2f9c7",
  "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/contracts/f01/v3/message.schema.json": "09a0c1ffa40e466f3f9ef117c733260ae7431665",
  "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/contracts/f01/vectors/v1/vectors.json": "1f785a7319c49e8576c54a79f4ef309f80709f77",
  "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/contracts/f01/vectors/v2/vectors.json": "f2e6d0be09161536911d0fa3818f35f4c4213918",
  "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/iot/contracts.py": "3ccec9729424953aef26cfa4aeac9f94e69d6a44",
  "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/preprocessing/feature_compatibility.py": "529cee5a1311ec2a2c8eec90f29fb5b5e71ab4ce",
  "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/rules/backend_adapter.py": "6d3394e04de6b26f070283bc1312782486ab556b",
  "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/services/persistence.py": "6a9f28a4e0e271f7b23f8604fba401d20a4b490b",
  "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/services/pump_simulation.py": "da010af9975a13c529ce3bad1582556b3ba289ab",
  "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/services/vent_simulation.py": "5ddeb1e8bc542380459e5d7a959944744e7d4402",
  "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2/services/workflow_graph.py": "06752ec2a9a58bff44fad4feac47332d6b0bd448"
}
```

## Verification limitations

- Static AST/source discovery plus explicit manual reconciliation of the dynamic `_DISEASE_ROUTES` copy; route-decorator counts alone were not treated as sufficient.
- No backend was started, no HTTP request was made, no test suite was run by A4 for this inventory.
- Authentication, tenancy and deployment behavior were NOT inferred from proposed documents; R12 source shows no user/tenant auth (only the optional trusted-adapter token on two irrigation write endpoints).
- R13 and later A1 behavior is not part of the R12 source contract.
