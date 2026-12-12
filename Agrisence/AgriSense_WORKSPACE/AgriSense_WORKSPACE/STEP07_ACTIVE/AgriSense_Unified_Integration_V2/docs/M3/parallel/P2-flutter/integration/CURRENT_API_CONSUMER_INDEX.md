# Current API consumer index — 57 mounted routes reconciled (CP02B-R3)

**Status: NOT ACCEPTED.** This is an R3 candidate document, classified `MOCK_ONLY` for every proposed exchange and `CURRENT_OBSERVED`/`CURRENT_SOURCE_DERIVED` for every row that cites a mounted route. No route below is production-eligible (`production_eligible_route_count: 0`). No staging or production host was contacted. Reader: the Flutter integration team, not an approval authority.


Source of truth: `contracts/endpoint-inventory.json` (artifact `P2 CP01-R4 source-grounded backend endpoint inventory`, source commit `ad0ee98dfd76346f7e0e341b0558d8a023cf08d3`, tree `2857740bc8733b6db5336f855138c854a476c451`, OpenAPI `3.1.0`, API `1.2.4`). Nothing in this document was produced by calling the backend in this campaign; it reconciles the pinned inventory and the nine sanitized observations in `fixtures/current/`.

## 1. Reconciliation of 57 routes to 56 operations

| Fact | Count |
|---|---|
| Runtime route registrations | 57 |
| OpenAPI-visible operations | 56 |
| OpenAPI paths | 48 |
| Schema-hidden routes (`include_in_schema=false`) | 1 — `GET /health` (`ep_legacy_health_get`) |
| Production-eligible routes (`ui_exposure_eligible_for_production=true`) | **0** |
| Observed at runtime (8 GET `200` + 1 POST `422`) | 9 |
| Source-derived only | 48 |
| Consumer-eligible by the inventory's own eligibility field | 25 |
| Explicitly excluded from the Flutter consumer surface | 32 |

`production_exposure_policy.all_routes_production_eligible=false`, `production_eligible_route_count=0`. The 57 registrations are a **development** inventory: they are not a public API approval, and no route may be treated as a stable product contract because it exists.

## 2. Consumer-eligible routes (25)

**Reading this section correctly (CP03 correction).** The 25 rows below are the *inventory's* development candidates: `18` reads and `7` mutations. Inventory eligibility is not product authorization. Two of the seven mutations — `ep_v1_readings_post` (`POST /api/v1/readings`) and `ep_v1_readings_batch_post` (`POST /api/v1/readings/batch`) — are telemetry **ingest**: they exist for devices and internal adapters, and a farmer application must never call them, because a client that can write readings can forge the data the product displays. The Flutter product-consumer boundary is therefore **23 routes (18 reads + 5 mutations)**; see §2.1.

“Eligible” means the inventory marks the route as a read-only candidate, or as a candidate after contract review; it still means **not production approved**. `ELIGIBLE_READ_ONLY_CANDIDATE` routes are safe reads with no persistence or hardware side effects. `ELIGIBLE_CANDIDATE_AFTER_CONTRACT_REVIEW` routes are advisory evaluations, telemetry ingest or state reads whose request/response contracts are not frozen (OpenAPI emits generic `{}` schemas, so the field lists are `OBSERVED_RUNTIME_RESPONSE` or `SOURCE_DERIVED_RESPONSE`, never typed DTOs).

| Endpoint id | Method | Mounted path | Mutability | Retry safety | Consuming screen(s) |
|---|---|---|---|---|---|
| `ep_root_get` | `GET` | `/` | read-only | READ_ONLY_IDEMPOTENT | — (no screen consumer) |
| `ep_v1_components_get` | `GET` | `/api/v1/components` | read-only | READ_ONLY_IDEMPOTENT | SCR-I05, SCR-I06 |
| `ep_v1_config_get` | `GET` | `/api/v1/config` | read-only | READ_ONLY_IDEMPOTENT | — (no screen consumer) |
| `ep_v1_guidance_coverage_get` | `GET` | `/api/v1/guidance/coverage` | read-only | READ_ONLY_IDEMPOTENT | SCR-G03 |
| `ep_v1_health_get` | `GET` | `/api/v1/health` | read-only | READ_ONLY_IDEMPOTENT | SCR-A01, SCR-I02, SCR-I04 |
| `ep_v1_image_guidance_by_crop_get` | `GET` | `/api/v1/image-guidance/{crop_type}` | read-only | READ_ONLY_IDEMPOTENT | SCR-G01, SCR-G02 |
| `ep_v1_integration_status_get` | `GET` | `/api/v1/integration/status` | read-only | READ_ONLY_IDEMPOTENT | SCR-A01, SCR-B01, SCR-H01, SCR-I04, SCR-I05 |
| `ep_v1_iot_status_get` | `GET` | `/api/v1/iot/status` | read-only | READ_ONLY_IDEMPOTENT | SCR-B03, SCR-D02, SCR-D03, SCR-E02, SCR-E04, SCR-F01, SCR-F02, SCR-F03, SCR-G01, SCR-H01 |
| `ep_v1_irrigation_state_get` | `GET` | `/api/v1/irrigation/state` | read-only | READ_ONLY_IDEMPOTENT | SCR-D01, SCR-D02, SCR-E01, SCR-E03 |
| `ep_v1_models_get` | `GET` | `/api/v1/models` | read-only | READ_ONLY_IDEMPOTENT | SCR-D05 |
| `ep_v1_models_crops_get` | `GET` | `/api/v1/models/crops` | read-only | READ_ONLY_IDEMPOTENT | SCR-B05 |
| `ep_v1_models_registry_get` | `GET` | `/api/v1/models/registry` | read-only | READ_ONLY_IDEMPOTENT | SCR-B05, SCR-D02, SCR-D05, SCR-G03, SCR-I06 |
| `ep_v1_profiles_crops_get` | `GET` | `/api/v1/profiles/crops` | read-only | READ_ONLY_IDEMPOTENT | SCR-B04, SCR-B05, SCR-I01 |
| `ep_v1_profiles_crops_by_id_get` | `GET` | `/api/v1/profiles/crops/{crop_id}` | read-only | READ_ONLY_IDEMPOTENT | SCR-B05, SCR-C03 |
| `ep_v1_providers_get` | `GET` | `/api/v1/providers` | read-only | READ_ONLY_IDEMPOTENT | SCR-B06, SCR-D01 |
| `ep_v1_sensors_mapping_get` | `GET` | `/api/v1/sensors/mapping` | read-only | READ_ONLY_IDEMPOTENT | SCR-B03, SCR-D03, SCR-D04 |
| `ep_v1_sensors_registry_get` | `GET` | `/api/v1/sensors/registry` | read-only | READ_ONLY_IDEMPOTENT | SCR-B03, SCR-D03 |
| `ep_v1_workflow_plan_get` | `GET` | `/api/v1/workflow/plan` | read-only | READ_ONLY_IDEMPOTENT | SCR-B02, SCR-B04 |
| `ep_v1_cycle_post` | `POST` | `/api/v1/cycle` | mutation | NON_TRIVIAL_TIME_AND_BUFFER_DEPENDENT_READS_STATE | SCR-D05 |
| `ep_v1_disease_predict_post` | `POST` | `/api/v1/disease/predict` | mutation | STATELESS_INFERENCE | SCR-G03 |
| `ep_v1_pre_planting_evaluate_post` | `POST` | `/api/v1/pre-planting/evaluate` | mutation | STATELESS_ADVISORY_EVALUATION_READ_ONLY_SIDE_EFFECT_FREE_LOCAL | SCR-B06, SCR-C01, SCR-C02, SCR-C03 |
| `ep_v1_readings_post` | `POST` | `/api/v1/readings` | mutation | NON_IDEMPOTENT_APPEND_OR_RESTART_DO_NOT_AUTO_RETRY | — (no screen consumer) |
| `ep_v1_readings_batch_post` | `POST` | `/api/v1/readings/batch` | mutation | NON_IDEMPOTENT_NON_ATOMIC_BATCH_DO_NOT_AUTO_RETRY | — (no screen consumer) |
| `ep_v1_workflow_evaluate_post` | `POST` | `/api/v1/workflow/evaluate` | mutation | CONDITIONAL_READ_ONLY_LOCAL_OR_BUFFER_DEPENDENT_ON_CYCLE | SCR-B06, SCR-C01, SCR-C02, SCR-D01, SCR-D02, SCR-D05, SCR-E01, SCR-F01 |
| `ep_v1_workflow_monitor_post` | `POST` | `/api/v1/workflow/monitor` | mutation | ADVISORY_EVALUATION_NON_MUTATING_PERSISTENCE | SCR-D01, SCR-D02 |

Authorization uncertainty applies to all of them: the pinned source declares **no** public authentication, roles or tenant isolation (`G01` is entirely proposed). The inventory records `NONE_IN_SOURCE_PUBLIC_AUTH_UNSPECIFIED` for each, which is a statement about the source, not a permission to expose the route. Every one of these routes requires G01 auth/tenant scope plus a contract DTO freeze before production UI exposure, as recorded per route in `verification.approval_dependency`.

## 2.1 Flutter product-consumer boundary (23 of the 25)

| Route | Endpoint id | Why it is inventory-eligible | Why Flutter must not call it |
|---|---|---|---|
| `POST /api/v1/readings` | `ep_v1_readings_post` | a typed-ingest candidate after contract review | telemetry ingestion is a device/adapter authority, not a farmer action; it would let a client fabricate measurements |
| `POST /api/v1/readings/batch` | `ep_v1_readings_batch_post` | batch-ingest candidate after contract review | same, at a larger scale; no farmer surface needs it |

Everything else in §2 is consumable by the application, subject to the scope, session and safety rules in this document and in the guide. `ep_v1_models_crops_get` is a read (`@app.get("/api/v1/models/crops")` in the pinned source, `READ_ONLY_IDEMPOTENT`); the earlier "mutation" label in this table was a transcription error corrected in CP03, and no route's production eligibility changed (`0/57`).

## 3. Routes excluded from the Flutter consumer surface (32)

These exist in the pinned backend and are deliberately **not** part of the application's surface. Exclusion is a product and safety decision, not a claim that the code is absent.

| Endpoint id | Method | Mounted path | Mutability | Retry safety | Consuming screen(s) |
|---|---|---|---|---|---|
| `ep_v1_iot_contracts_get` | `GET` | `/api/v1/iot/contracts` | read-only | READ_ONLY_IDEMPOTENT | SCR-I05 |
| `ep_v1_pump_sim_accounting_get` | `GET` | `/api/v1/pump-simulation/accounting` | read-only | READ_ONLY_IDEMPOTENT | SCR-E03 |
| `ep_v1_pump_sim_operations_get` | `GET` | `/api/v1/pump-simulation/operations` | read-only | READ_ONLY_IDEMPOTENT | SCR-E02 |
| `ep_v1_pump_sim_operation_by_id_get` | `GET` | `/api/v1/pump-simulation/operations/{operation_id}` | read-only | READ_ONLY_IDEMPOTENT | SCR-E02 |
| `ep_v1_vent_sim_operation_by_id_get` | `GET` | `/api/v1/vent-simulation/operations/{operation_id}` | read-only | READ_ONLY_IDEMPOTENT | SCR-F02, SCR-F03 |
| `ep_v1_vent_sim_overrides_get` | `GET` | `/api/v1/vent-simulation/overrides` | read-only | READ_ONLY_IDEMPOTENT | SCR-F04 |
| `ep_v1_vent_sim_override_by_id_get` | `GET` | `/api/v1/vent-simulation/overrides/{override_id}` | read-only | READ_ONLY_IDEMPOTENT | SCR-F04 |
| `ep_v1_vent_sim_state_get` | `GET` | `/api/v1/vent-simulation/state` | read-only | READ_ONLY_IDEMPOTENT | SCR-F01, SCR-F02, SCR-F03, SCR-F04 |
| `ep_v1_workflow_dependencies_get` | `GET` | `/api/v1/workflow/dependencies` | read-only | READ_ONLY_IDEMPOTENT | SCR-I05 |
| `ep_v1_irrigation_confirmed_dose_post` | `POST` | `/api/v1/irrigation/confirmed-dose` | mutation | EVENT_ID_DEDUP_IN_STORE_CONFLICT_ON_MISMATCH | — (no screen consumer) |
| `ep_v1_models_reload_post` | `POST` | `/api/v1/models/reload` | mutation | IDEMPOTENT_STATE_RELOAD_ON_UNCHANGED_DISK | — (no screen consumer) |
| `ep_v1_profiles_reload_post` | `POST` | `/api/v1/profiles/reload` | mutation | IDEMPOTENT_STATE_RELOAD_ON_UNCHANGED_DISK | — (no screen consumer) |
| `ep_v1_pump_sim_operations_post` | `POST` | `/api/v1/pump-simulation/operations` | mutation | IDEMPOTENT_BY_EVENT_ID_SAME_PAYLOAD_409_ON_CONFLICT | — (no screen consumer) |
| `ep_v1_pump_sim_operation_transitions_post` | `POST` | `/api/v1/pump-simulation/operations/{operation_id}/transitions` | mutation | IDEMPOTENT_BY_EVENT_ID_AND_EXPECTED_VERSION | — (no screen consumer) |
| `ep_v1_rules_5_evaluate_post` | `POST` | `/api/v1/rules/5/evaluate` | mutation | STATELESS_ADVISORY_EVALUATION | SCR-G03 |
| `ep_v1_sensors_reload_post` | `POST` | `/api/v1/sensors/reload` | mutation | NON_IDEMPOTENT_SIDE_EFFECT_CLEARS_BUFFERS | — (no screen consumer) |
| `ep_v1_vent_sim_evaluate_post` | `POST` | `/api/v1/vent-simulation/evaluate` | read-only | READ_ONLY_IDEMPOTENT | — (no screen consumer) |
| `ep_v1_vent_sim_initialize_post` | `POST` | `/api/v1/vent-simulation/initialize` | mutation | IDEMPOTENT_BY_EVENT_ID | — (no screen consumer) |
| `ep_v1_vent_sim_operations_post` | `POST` | `/api/v1/vent-simulation/operations` | mutation | IDEMPOTENT_BY_EVENT_ID | — (no screen consumer) |
| `ep_v1_vent_sim_operation_safety_post` | `POST` | `/api/v1/vent-simulation/operations/{operation_id}/safety` | mutation | OBSERVATION_EVALUATION_WITH_POTENTIAL_STATE_RECORDING | — (no screen consumer) |
| `ep_v1_vent_sim_operation_transitions_post` | `POST` | `/api/v1/vent-simulation/operations/{operation_id}/transitions` | mutation | IDEMPOTENT_BY_EVENT_ID_AND_EXPECTED_VERSION | — (no screen consumer) |
| `ep_v1_vent_sim_overrides_post` | `POST` | `/api/v1/vent-simulation/overrides` | mutation | IDEMPOTENT_BY_EVENT_ID | — (no screen consumer) |
| `ep_v1_vent_sim_override_release_post` | `POST` | `/api/v1/vent-simulation/overrides/{override_id}/release` | mutation | IDEMPOTENT_BY_EVENT_ID_AND_EXPECTED_VERSION | — (no screen consumer) |
| `ep_v1_irrigation_state_put` | `PUT` | `/api/v1/irrigation/state` | mutation | OVERWRITE_STATE_SNAPSHOT_BY_SCOPE_AND_CROP | — (no screen consumer) |
| `ep_v1_models_crops_put` | `PUT` | `/api/v1/models/crops/{crop_id}` | mutation | OVERWRITE_BY_CROP_ID_REQUIRES_ADMIN_LOCK | — (no screen consumer) |
| `ep_v1_profiles_crops_put` | `PUT` | `/api/v1/profiles/crops/{crop_id}` | mutation | OVERWRITE_BY_CROP_ID | — (no screen consumer) |
| `ep_v1_sensors_registry_put` | `PUT` | `/api/v1/sensors/registry/{sensor_id}` | mutation | OVERWRITE_BY_SENSOR_ID_ALWAYS_CLEARS_BUFFERS | — (no screen consumer) |
| `ep_v1_models_crops_delete` | `DELETE` | `/api/v1/models/crops/{crop_id}` | mutation | NOT_IDEMPOTENT_404_ON_REPEAT | — (no screen consumer) |
| `ep_v1_profiles_crops_delete` | `DELETE` | `/api/v1/profiles/crops/{crop_id}` | mutation | NOT_IDEMPOTENT_404_ON_REPEAT | — (no screen consumer) |
| `ep_v1_readings_delete` | `DELETE` | `/api/v1/readings` | mutation | IDEMPOTENT_CLEAR | — (no screen consumer) |
| `ep_v1_sensors_registry_delete` | `DELETE` | `/api/v1/sensors/registry/{sensor_id}` | mutation | NOT_IDEMPOTENT_404_ON_REPEAT | — (no screen consumer) |
| `ep_legacy_health_get` | `GET` | `/health` | read-only | READ_ONLY_IDEMPOTENT | — (no screen consumer) |

Why each class is excluded:

- `ENGINEERING_ADMIN_CONFIG_MUTATION` (`models/*`, `profiles/*`, `sensors/registry`, `readings` delete, `*/reload`): configuration mutation for engineering operations. A farmer app must never reload models, rewrite crop profiles or delete readings.
- `ENGINEERING_READ_ONLY` / `NOT_ELIGIBLE_ENGINEERING_CONTRACT_ONLY` (`/api/v1/iot/contracts`, `/api/v1/workflow/dependencies`): internal contract and dependency introspection.
- `SIMULATION_*` (`/api/v1/pump-simulation/*`, `/api/v1/vent-simulation/*`): simulation tooling used to model actuation. Exposing it would imply the app can command hardware, which it cannot.
- `TRUSTED_INTERNAL_ADAPTER_ONLY` (`/api/v1/irrigation/confirmed-dose`, `PUT /api/v1/irrigation/state`): only a trusted on-premises adapter may report confirmed delivery or persist irrigation state. A mobile client writing these would be able to fabricate physical facts.
- `NOT_ELIGIBLE_UNTYPED_INTERNAL_RULE_BRIDGE` (`POST /api/v1/rules/5/evaluate`): untyped internal bridge; the product path is the advisory workflow evaluation.
- `LEGACY_COMPATIBILITY_HIDDEN` (`GET /health`): legacy liveness deliberately hidden from OpenAPI; new clients use `/api/v1/health`.

## 4. Current read → proposed successor map

Honest relationships only. “Supersedes” means the proposed contract expresses the same product need with typed scope, lifecycle and errors; “extends” means it adds fields the current route derives; “none” means the current route stays authoritative for now.

| Current route | Relationship | Proposed contract(s) | What stays current |
|---|---|---|---|
| `ep_v1_health_get` | none | — | service status, `actuation_enabled`, `esp32_connected` remain current facts for `SCR-A01` |
| `ep_v1_integration_status_get` | none | — | component registry snapshot; presence never grants authority |
| `ep_v1_irrigation_state_get` | supersedes | `G02-PUMP-INTENT-V1`, `G02-TELEMETRY-HISTORY-V1` | read-only irrigation state until the intent contract is approved |
| `ep_v1_iot_status_get` | supersedes (partly) | `G02-AUTOMATION-STATUS-V1`, `G01-DEVICES-LIST-V1` | device connectivity facts |
| `ep_v1_readings_post` / `ep_v1_readings_batch_post` | extends | `G02-TELEMETRY-HISTORY-V1` | ingest remains current; history reads are proposed |
| `ep_v1_disease_predict_post` | supersedes (partly) | `G03-IMAGE-UPLOAD-V1`, `G03-DISEASE-JOB-V1` | the advisory predictor stays current; asynchronous jobs are proposed |
| `ep_v1_workflow_plan_get`, `ep_v1_workflow_evaluate_post` | complements | `G06-PREPLANT-PERSIST-V1` | evaluation stays current and advisory; persistence is proposed |
| `ep_v1_profiles_crops_get`, `ep_v1_profiles_crops_by_id_get` | none | — | crop catalogue remains current |
| `ep_v1_models_get`, `ep_v1_models_registry_get` | none | — | model availability information, read-only |
| `ep_v1_guidance_coverage_get`, `ep_v1_image_guidance_by_crop_get` | extends | `G03-CAMERA-CAPTURE-V1` (framing guidance) | coverage and image guidance remain current |
| `ep_v1_sensors_registry_get`, `ep_v1_sensors_mapping_get`, `ep_v1_config_get`, `ep_v1_components_get` | none | — | registry and configuration reads for diagnostics |

## 5. Consumer rules

1. A route's existence is not an invitation. Only the 25 rows in §2 may be reached by the application, and only behind the session and scope rules of the proposed contracts.
2. No administrative or engineering operation is exposed to a farmer surface, regardless of role flags the client may observe.
3. `verification.ui_exposure_eligible_for_production=false` on all 57 rows means: the app may use these routes in development builds, never as a production promise.
4. Nine routes have runtime observations; the others are source-derived. A response field that is source-derived must be treated as provisional and validated against a real staging run later, which is out of scope here.
5. Current errors are FastAPI-shaped (`detail[]`), not the proposed envelope. The adapter normalizes them at the transport boundary (see `integration/ERROR_AND_RETRY_POLICY.md` §4) without pretending they are proposed failures.
