#!/usr/bin/env python3
"""A4-01 interface inventory builder (lane-local, stdlib only).

Merges:
  1. mechanical AST extraction (evidence/a4-01/route-extraction-raw.json),
  2. a hand-written semantic overlay reconciled by reading the actual R12
     source (api/app.py, api/unified_workflow.py, agrisense/api.py),
  3. git blob identities at the immutable baseline,
  4. per-route test/evidence reference counts.

Emits interface-inventory.json, interface-inventory.md and
interface-status-matrix.json under the A4 lane directory.

Every extracted decorated route MUST have an overlay entry or this tool
hard-fails (completeness control; route-decorator counts alone are
insufficient per the A4 assignment).

Usage: python3 build_interface_inventory.py <backend_root> <a4_dir>
Exit: 0 ok, 2 error.
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

BASELINE = "d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d"
LANE = "A4"
EXEC_BRANCH = "arena/ab4efc72-agrisence"
APPROVED_SOURCE_BRANCH = "parallel/integration-preparation"

STATUS_VOCAB = ["IMPLEMENTED_AT_R12", "REFERENCE_OFFLINE_ONLY", "PLANNED", "BLOCKED", "FIXTURE_ONLY"]

# ---------------------------------------------------------------------------
# Semantic overlay — reconciled manually against actual R12 source.
# Key: (file_basename, METHOD, path_literal). Values use short keys expanded
# by the generator; defaults are applied for missing optional keys.
# ---------------------------------------------------------------------------
OVERLAY = {
    # ---------------- canonical team backend: api/app.py ----------------
    ("app.py", "GET", "/"): dict(
        summary="Service pointer (docs/health links).",
        journeys=[], authority="none"),
    ("app.py", "GET", "/api/v1/health"): dict(
        summary="Process health: status ok, app version, models_loaded, loaded_crop_models, buffered_readings, readings_required, actuation_enabled=false, esp32_connected=false.",
        journeys=[], authority="read_only; actuation_enabled=false; esp32_connected=false",
        notes="Liveness does not certify model inference or agronomic guidance."),
    ("app.py", "GET", "/health"): dict(
        summary="Legacy disease-client liveness URL preserved on the unified app (include_in_schema=False). Proxies health() liveness fields.",
        journeys=[], authority="read_only liveness only",
        notes="Never a scientific-accuracy or model-readiness claim."),
    ("app.py", "GET", "/api/v1/iot/status"): dict(
        summary="Read-only commissioned-hardware status from DisabledESP32Adapter.status(); no connection attempts.",
        journeys=[], authority="read_only; no hardware transport exists at R12",
        notes="DisabledESP32Adapter never connects to physical ESP32 in this release."),
    ("app.py", "GET", "/api/v1/iot/contracts"): dict(
        summary="Legacy versioned ESP32 telemetry envelope (TELEMETRY_SCHEMA_VERSION='1.0', iot/contracts.py) + illustrative example; example_only=true.",
        journeys=[], authority="illustrative only; not real data; not F01 v3",
        notes="Distinct from the accepted F01 v1/v2/v3 message contracts under contracts/f01/. Mapping to model features requires calibrated units + SensorsManager registry."),
    ("app.py", "GET", "/api/v1/config"): dict(
        summary="Model input contract constants: features (SELECTED_FEATURES), required_readings, sampling_interval_minutes, forecast_horizon_minutes, registry pointers, and explicit unknown-semantics notes (Iglobe, Rule3 light, Rain, VentLee, Ventwind, Windsp).",
        journeys=["J3", "J6"], authority="read_only",
        notes="Documents that unknown wind/vent/rain semantics stay unknown; no fabricated inputs."),
    ("app.py", "GET", "/api/v1/providers"): dict(
        summary="Registered external weather API providers (APIManager.get_registered_providers).",
        journeys=[], authority="read_only"),
    ("app.py", "GET", "/api/v1/models/registry"): dict(
        summary="Configured model roles and installed adapter families from config/model_config.json; 500 on config read/parse failure.",
        journeys=[], authority="read_only"),
    ("app.py", "PUT", "/api/v1/models/crops/{crop_id}"): dict(
        summary="Upsert a crop climate-model registration (lifecycle-managed); 422 validation.",
        journeys=[], authority="registry mutation via existing lifecycle; digest-verified protected artifacts unchanged",
        notes="No A4 test execution; lifecycle semantics per services/core_component_registry and models.crop_model_router."),
    ("app.py", "DELETE", "/api/v1/models/crops/{crop_id}"): dict(
        summary="Delete crop model registration; 404 unknown, 422 validation/protected-guard; protected-model deletion gated by services.integration_dependency_gate.check_model_change.",
        journeys=[], authority="protected artifacts cannot be silently deleted",
        notes="MOD-07 style refusal is enforced through the dependency gate."),
    ("app.py", "GET", "/api/v1/models/crops"): dict(
        summary="List crop climate-model registry entries (enabled flags, ids); 500 on internal failure.",
        journeys=["J1", "J2", "J4", "J5"], authority="read_only"),
    ("app.py", "POST", "/api/v1/models/reload"): dict(
        summary="Reload crop model registry; 400 on invalid reload request.",
        journeys=[], authority="reload only; no scientific selection change without reviewed version"),
    ("app.py", "GET", "/api/v1/sensors/registry"): dict(
        summary="Sensor registry listing (SensorsManager).",
        journeys=[], authority="read_only"),
    ("app.py", "GET", "/api/v1/sensors/mapping"): dict(
        summary="Sensor-to-model-feature mapping (feature compatibility view).",
        journeys=[], authority="read_only"),
    ("app.py", "PUT", "/api/v1/sensors/registry/{sensor_id}"): dict(
        summary="Upsert sensor registry entry; 422 validation.",
        journeys=[], authority="registry mutation; calibration/profile replacement requires reviewed profile (B3.1 policy)"),
    ("app.py", "DELETE", "/api/v1/sensors/registry/{sensor_id}"): dict(
        summary="Delete sensor registry entry; 404/422.",
        journeys=[], authority="registry mutation; required-sensor removal must not silently enable dependent branches"),
    ("app.py", "POST", "/api/v1/sensors/reload"): dict(
        summary="Reload sensor configuration; 400 invalid.",
        journeys=[], authority="reload only"),
    ("app.py", "POST", "/api/v1/pre-planting/evaluate"): dict(
        summary="Pre-planting Rule1/Rule2 assessment. PrePlantingRequest (extra=forbid): environment pattern ^(open_field|greenhouse)$, soil (required object), optional soil_type/growing_medium/target_crop/measurement_methods/weather/greenhouse_observations/farm/plot/weather_source(fixture|http)/weather_region/weather_latitude/weather_longitude (bools rejected). 422 validation incl. greenhouse observation bounds; 500 internal.",
        request_model="PrePlantingRequest",
        journeys=["J1", "J2", "J4", "J5"],
        authority="advisory pre-planting assessment only; no planting clearance, no actuation",
        error_notes="422 = validation (incl. unknown observation fields, bad coords, bad weather_source); 500 = internal failure, not disguised as unavailability."),
    ("app.py", "GET", "/api/v1/profiles/crops"): dict(
        summary="List crop profiles (ProfileService).", journeys=[], authority="read_only"),
    ("app.py", "GET", "/api/v1/profiles/crops/{crop_id}"): dict(
        summary="Get one crop profile; 404 unknown.", journeys=[], authority="read_only"),
    ("app.py", "PUT", "/api/v1/profiles/crops/{crop_id}"): dict(
        summary="Upsert crop profile; 422 validation.", journeys=[],
        authority="profile mutation; disabled/deleted crop cannot silently be used (workflow gate)"),
    ("app.py", "DELETE", "/api/v1/profiles/crops/{crop_id}"): dict(
        summary="Delete crop profile; 404/422.", journeys=[],
        authority="profile mutation; dependent model deletion still gated"),
    ("app.py", "POST", "/api/v1/profiles/reload"): dict(
        summary="Reload crop profiles; 400 invalid.", journeys=[], authority="reload only"),
    ("app.py", "PUT", "/api/v1/irrigation/state"): dict(
        summary="Persist a validated irrigation state snapshot supplied by the TRUSTED internal adapter. IrrigationStateIn: crop, medium?, moisture_method?, farm?, plot?, state (object). Requires header x-agrisence-trusted-adapter-token equal to env AGRISENCE_TRUSTED_ADAPTER_TOKEN (hmac compare); fail closed 403 when unconfigured/missing/invalid.",
        request_model="IrrigationStateIn",
        journeys=["J3", "J6"],
        auth="trusted_adapter_token (403 fail-closed); farm/plot is a persistence partition, NOT authentication",
        authority="genuinely-trusted path: only this endpoint may lower daily/cycle counters or set last-dose history; actuation_enabled=false in response",
        error_notes="403 untrusted/unconfigured; 422 validation/store error; response includes scope and actuation_enabled=false."),
    ("app.py", "POST", "/api/v1/irrigation/confirmed-dose"): dict(
        summary="Record measured delivered water (never a recommendation). ConfirmedIrrigationIn: crop, medium?, moisture_method?, farm?, plot?, event_id, timestamp, delivered_ml>0, moisture_vwc_pct in [0,100]?. Trusted adapter token required (403 fail-closed). Trusted farm timezone resolution (AGRISENCE_IRRIGATION_TZ / store.trusted_tz).",
        request_model="ConfirmedIrrigationIn",
        journeys=["J3", "J6"],
        auth="trusted_adapter_token (403 fail-closed)",
        authority="confirmed-dose accounting is an authoritative delivery record; a pump command is NOT delivered water; actuation_enabled=false",
        error_notes="503 TrustedTimezoneUnavailable or persistence/sqlite unavailable; 422 ConfirmedDeliveryInputError/ConfirmedDeliveryConflict; 500 internal; distinct from generic failure."),
    ("app.py", "GET", "/api/v1/irrigation/state"): dict(
        summary="Read authoritative irrigation state for crop/medium/moisture_method scope; optional tz-aware local_datetime read-only hint (future-dated rejected); rollover derived from trusted clock only.",
        journeys=["J3", "J6"],
        auth="none (read)",
        authority="read-only by contract: a read or future-dated query can never rewrite authoritative history",
        error_notes="422 validation (blank/non-string farm/plot, naive or future local_datetime); 503 trusted timezone unavailable; 500 internal timezone failure."),
    ("app.py", "POST", "/api/v1/pump-simulation/operations"): dict(
        summary="Create software-only simulated pump operation. CreatePumpOperationIn (extra=forbid, strict): event_id, farm?, plot?, crop, stage, environment(open_field|greenhouse), medium, moisture_method, simulation AND simulation_confirmed both literal true (double opt-in), moisture{}, dose{}, exactly one of water_source|water_level (non-empty objects), low_tank_pct in [0,100) (bool rejected), actual_flow_ml?, require_flow_feedback?, payload{}. Server re-evaluates Rule4 decision atomically and derives dose/limits/runtime/flow/tolerance; caller-supplied authority values are not accepted.",
        request_model="CreatePumpOperationIn",
        journeys=["J3", "J6"],
        authority="simulation_only; never a physical pump command; actuator execution disabled at R12",
        error_notes="503 service unavailable (PumpSimulationError/persistence); 500 internal; 422 via FastAPI validation (strict types, literal booleans)."),
    ("app.py", "POST", "/api/v1/pump-simulation/operations/{operation_id}/transitions"): dict(
        summary="Record simulated pump lifecycle transition. TransitionPumpOperationIn (extra=forbid, strict): event_id, event_type in acknowledge|start|stop|confirm|fail|cancel, expected_version>=1 int (bool rejected), simulation+simulation_confirmed literal true, evidence?, farm?, plot?. Re-verifies persisted authorized simulation context (double opt-in + resource match).",
        request_model="TransitionPumpOperationIn",
        journeys=["J3", "J6"],
        authority="simulation_only state machine; stop-unknown is never converted to safe completion; no physical authority",
        error_notes="503 unavailable; 500 internal; 422 validation/conflict."),
    ("app.py", "GET", "/api/v1/pump-simulation/operations/{operation_id}"): dict(
        summary="Read one simulated pump operation; 503 on service unavailability.",
        journeys=["J3", "J6"], authority="read_only simulation state"),
    ("app.py", "GET", "/api/v1/pump-simulation/operations"): dict(
        summary="List simulated pump operations (scoped by farm/plot query params).",
        journeys=["J3", "J6"], authority="read_only simulation state"),
    ("app.py", "GET", "/api/v1/pump-simulation/accounting"): dict(
        summary="Confirmed-dose water accounting for scope; 422 validation, 503 unavailable.",
        journeys=["J3", "J6"],
        authority="read_only accounting over trusted confirmed deliveries; simulation volume never presented as delivered water"),
    ("app.py", "POST", "/api/v1/vent-simulation/initialize"): dict(
        summary="Initialize vent simulation for farm/plot (InitializeVentIn); independent windows A/B identity.",
        request_model="InitializeVentIn",
        journeys=["J6"], authority="simulation_only; no window movement"),
    ("app.py", "POST", "/api/v1/vent-simulation/evaluate"): dict(
        summary="Evaluate vent decision from explicit measurements/weather (EvaluateVentIn; VentMeasurementIn value must be raw JSON number — bools/numeric strings/non-finite rejected before coercion; unit in °C|%RH; tz-aware timestamp; quality/source required). 422 fail-fast at HTTP boundary.",
        request_model="EvaluateVentIn",
        journeys=["J6"], authority="advisory recommendation_only; evaluated, not actuated"),
    ("app.py", "POST", "/api/v1/vent-simulation/operations"): dict(
        summary="Create simulated vent operation (CreateVentOperationIn, strict, double opt-in); 422 validation.",
        request_model="CreateVentOperationIn",
        journeys=["J6"], authority="simulation_only; servo command is not confirmed window position"),
    ("app.py", "POST", "/api/v1/vent-simulation/operations/{operation_id}/transitions"): dict(
        summary="Transition simulated vent operation (TransitionVentIn); 422 validation.",
        request_model="TransitionVentIn",
        journeys=["J6"], authority="simulation_only; unknown position/stop never treated as safe"),
    ("app.py", "POST", "/api/v1/vent-simulation/operations/{operation_id}/safety"): dict(
        summary="Observe safety evidence for a simulated vent operation (ObserveVentSafetyIn); 422 validation.",
        request_model="ObserveVentSafetyIn",
        journeys=["J6"], authority="safety observation is simulation evidence; missing commissioned feedback cannot enable motion"),
    ("app.py", "GET", "/api/v1/vent-simulation/operations/{operation_id}"): dict(
        summary="Read one simulated vent operation; 404 unknown, 422 validation.",
        journeys=["J6"], authority="read_only simulation state"),
    ("app.py", "GET", "/api/v1/vent-simulation/state"): dict(
        summary="Read vent simulation state (historical vs current trusted simulated position reconciliation); 422 validation.",
        journeys=["J6"], authority="read_only; servo demand does not establish measured position"),
    ("app.py", "POST", "/api/v1/vent-simulation/overrides"): dict(
        summary="Activate a vent override (ActivateOverrideIn) with explicit authorization semantics.",
        request_model="ActivateOverrideIn", journeys=["J6"], authority="simulation-only override; never physical"),
    ("app.py", "POST", "/api/v1/vent-simulation/overrides/{override_id}/release"): dict(
        summary="Release a vent override (ReleaseOverrideIn).", request_model="ReleaseOverrideIn",
        journeys=["J6"], authority="simulation-only"),
    ("app.py", "GET", "/api/v1/vent-simulation/overrides/{override_id}"): dict(
        summary="Read one override; 404/422.", journeys=["J6"], authority="read_only"),
    ("app.py", "GET", "/api/v1/vent-simulation/overrides"): dict(
        summary="List overrides; 422 validation.", journeys=["J6"], authority="read_only"),
    ("app.py", "POST", "/api/v1/readings"): dict(
        summary="Ingest one climate reading (ReadingIn: extra=allow; timestamp?, features{}, sensors{}, external{}, farm?, plot? with non-empty-string-when-provided scope validation). 202 on cadence-interval restart acknowledgment; 422 on rejection.",
        request_model="ReadingIn",
        journeys=["J3", "J6"],
        authority="in-memory six-sample climate buffer per scope; not a durable ingress (B4 future)",
        error_notes="202 = ReadingIntervalRestarted acknowledgment (buffer restart); 422 = invalid reading; scope omission selects legacy default buffer; scoped callers never share climate history."),
    ("app.py", "POST", "/api/v1/readings/batch"): dict(
        summary="Ingest 1..100 chronological readings (Body min_length=1 max_length=100). Cadence restart returns 202 and stops the batch (reports index, accepted_before_restart, remaining_items_not_processed); invalid item returns 422 with index/accepted_before_error/current_reading_stored/readings_collected.",
        request_model="list[ReadingIn]",
        journeys=["J3", "J6"], authority="in-memory buffer; not durable ingress"),
    ("app.py", "POST", "/api/v1/cycle"): dict(
        summary="Legacy team monitoring cycle (greenhouse only). CycleContext: crop, stage, environment(default greenhouse), local_datetime?, medium?, moisture_method?, farm?, plot?, irrigation?, soil_moisture?, soil_analysis?, water_level?, ppfd_series?, lux_series?, devices?, ventilation_safety?. 409 when scope buffer lacks REQUIRED_READINGS(6) or latest reading outside freshness window (MAX_INPUT_AGE_SECONDS=600, clock lead -30s); 422 open-field ('This API version supports greenhouse only') or unregistered crop; 503 persistence; 500 internal. Response: status, input_compatibility, prediction, decisions(rule1-4), scope, controllers.irrigation (recommendation), controllers.ventilation (recommendation_only, executed=false, simulation_only=true, physical_vent_command=false, actuation_enabled=false, failure_kind service_unavailable|internal_error on degradation), safety block.",
        request_model="CycleContext",
        journeys=["J3", "J6"],
        authority="recommendation-only; actuator execution intentionally disabled; ventilation failure never disguised as success and never authorizes movement",
        error_notes="409 not-ready/stale (distinct from 422 invalid); ventilation degradation distinguishes known-unavailable vs internal_error; R12 corrected nested-null scope policy selection."),
    ("app.py", "DELETE", "/api/v1/readings"): dict(
        summary="Clear climate buffer(s); optional farm/plot query scope; returns status cleared + scope.",
        journeys=[], authority="in-memory buffer clear only; no durable data touched"),
    ("app.py", "POST", "/api/v1/rules/5/evaluate"): dict(
        summary="Dedicated canonical Rule5 disease-guidance endpoint (payload: dict Body). Delegates to agrisense.rules_bridge.evaluate_rule(5, payload). 422 on ValueError.",
        journeys=["J3", "J6"],
        authority="advisory guidance only; no treatment/actuation output",
        notes="Canonical Rule5 authority. Standalone legacy /api/v1/rules/{rule_number}/evaluate (1-4) is NOT mounted here."),
    ("app.py", "GET", "/api/v1/integration/status"): dict(
        summary="Unified integration status: workflow_version unified_v1, canonical_core team_v1.2.4, disease_source v1.5, rules_1_to_4_authority team_core, component registry, disease model manifest, climate_models_loaded, hardware_actuation_enabled=false, scientific_diagnosis_certified=false.",
        journeys=[], authority="read_only status; explicitly non-certifying"),
    ("app.py", "GET", "/api/v1/components"): dict(
        summary="Unified component lifecycle status: authoritative_core_rules (services.core_component_registry.status), disease rule5/rule5_guidance active+versions, disease_models active, pointer to /api/v1/models/crops, legacy_rules_1_4='archived_compatibility_only_not_used_by_unified_workflow', specialist_approved=false, live_hardware_actuation_enabled=false.",
        journeys=[], authority="read_only lifecycle inspection"),
    ("app.py", "GET", "/api/v1/workflow/plan"): dict(
        summary="Workflow graph plans from services.workflow_graph.load_graph() (config/workflow_graph.json schema_version 1.0): six plans keyed '<environment>:<scenario>' (open_field|greenhouse × recommend_crop|plant_selected_crop|monitor_existing_crop), each with execution_policy/note/sequence.",
        journeys=["J1", "J2", "J3", "J4", "J5", "J6"], authority="read_only graph inspection"),
    ("app.py", "GET", "/api/v1/workflow/dependencies"): dict(
        summary="Read-only dependency preview: crop profiles, climate models, protected_model_deletions via check_model_change(id,'delete'); note that rule/model changes still require approved staging/preflight.",
        journeys=[], authority="read_only; no mutation"),
    # ---------------- unified workflow router ----------------
    ("unified_workflow.py", "POST", "/evaluate"): dict(
        summary="Unified six-journey workflow evaluation. WorkflowRequest (extra=forbid): environment Literal[open_field|greenhouse], scenario Literal[recommend_crop|plant_selected_crop|monitor_existing_crop], crop?, soil?, soil_type?, growing_medium?, measurement_methods{}, weather?, greenhouse_observations?, stage(default vegetative), run_climate_cycle(bool default false), climate_context?, disease_model_version?, weather_source?/weather_region?/weather_latitude?/weather_longitude?, farm?/plot? (canonical request-level scope; NOT authentication), month? (int 1..12, bool rejected), farm_region?, planting_date? (ISO YYYY-MM-DD), planting_intent?, greenhouse_capability?, irrigation? (independent Rule4 block; server-persisted state authoritative; client state never trusted to lower usage). Scope resolution: ONE canonical (farm,plot) per request; component scopes must agree or explicit 422 conflict. Response includes executed/skipped components, per-block status, advisory authority blocks; irrigation internal failure 500; validation/graph errors 422.",
        request_model="WorkflowRequest",
        journeys=["J1", "J2", "J3", "J4", "J5", "J6"],
        authority="advisory_not_planting_permit; never actuates; independent branches degrade explicitly (missing one optional branch does not erase another valid branch)",
        error_notes="422 = validation/scope conflict/graph error (incl. R11/R12 malformed-scope rejections); 500 = IrrigationInternalError (not disguised as unavailability).",
        notes="J-mapping: open_field:recommend_crop=J2, open_field:plant_selected_crop=J1, open_field:monitor_existing_crop=J3, greenhouse:recommend_crop=J5, greenhouse:plant_selected_crop=J4, greenhouse:monitor_existing_crop=J6."),
    ("unified_workflow.py", "POST", "/monitor"): dict(
        summary="Multipart monitoring with optional real disease inference: Form request_json (WorkflowRequest JSON, must be scenario=monitor_existing_crop) + optional UploadFile. Without image: status monitoring_partial_without_image. Unsupported crop: no fallback model — invalid MIME still 415, requested unregistered model version 422, else disease_inference_unavailable degradation. With image: delegates to agrisense.api.disease_predict (no re-implementation); DiseaseComponentUnavailable(503) becomes monitoring_partial_disease_unavailable (receipt alone is not validity or prediction). Rule5 environmental advisory handoff is one-way, non-actuating (single RH reading is not diagnostic).",
        request_model="Form(request_json) + optional file",
        journeys=["J3", "J6"],
        authority="advisory; image receipt is not successful inference; disease_environment_advisory never injects device commands",
        error_notes="415 invalid MIME (not hidden behind degradation); 422 invalid payload/scenario/model-version; 500 irrigation internal.",
        notes="Calls the existing V1.5 disease endpoint function directly."),
    # ---------------- standalone disease app (agrisense/api.py) ----------------
    ("api.py", "GET", "/health"): dict(
        standalone=True,
        summary="Standalone disease-app liveness: service agrisense-integration, status api_running, climate_models deferred, real_device_commands_enabled=false; api_running does not guarantee YOLO/model loading.",
        journeys=[], authority="liveness only"),
    ("api.py", "GET", "/api/v1/models"): dict(
        copied_to_canonical=True,
        summary="Disease model manifest (agrisense.registry.manifest). Copied into canonical app via dynamic APIRoute append.",
        journeys=["J3", "J6"], authority="read_only manifest"),
    ("api.py", "GET", "/api/v1/components"): dict(
        standalone=True,
        summary="Standalone component status (agrisense.component_lifecycle.status). NOT copied to canonical; canonical /api/v1/components is the unified handler.",
        journeys=[], authority="read_only"),
    ("api.py", "GET", "/api/v1/guidance/coverage"): dict(
        copied_to_canonical=True,
        summary="Guidance coverage (agrisense.rules_bridge.guidance_coverage). Note in response: absent guidance or reviewed=false MUST NOT be represented as approved. Copied into canonical.",
        journeys=["J3", "J6"], authority="read_only coverage"),
    ("api.py", "GET", "/api/v1/image-guidance/{crop_type}"): dict(
        copied_to_canonical=True,
        summary="Static image guidance for a crop (agrisense.images.image_guidance); 422 unknown crop. Copied into canonical.",
        journeys=["J3", "J6"], authority="static guidance; reviewed=false is not specialist-approved"),
    ("api.py", "POST", "/api/v1/disease/predict"): dict(
        copied_to_canonical=True,
        summary="Disease image inference: multipart file + crop_type + stage? + setting(open_field|greenhouse) + model_version?. Content type must be image/jpeg|image/png|application/octet-stream (415). MAX_FILE_BYTES bound; read_upload validation (InvalidImage 422); select_model registry gate (422 unknown crop/version); predict (ModelUnavailable -> 503 DiseaseComponentUnavailable; RegistryError/PredictionContractError/ComponentError -> 503; unexpected -> sanitized 503). Response: prediction, image_validation, rule_5 guidance, limitations (experimental, no treatment/actuation, release status). Copied into canonical.",
        request_model="multipart file+form",
        journeys=["J3", "J6"],
        authority="experimental classification, not a confirmed diagnosis; no pesticide/fertilizer dose or device actuation generated",
        error_notes="415 MIME; 422 invalid image/crop/version/setting; 503 known-unavailable model or contract error; sanitized 500-class internal sanitized to 503 message — invalid requests never hidden as normal model absence."),
    ("api.py", "POST", "/api/v1/rules/{rule_number}/evaluate"): dict(
        standalone=True,
        summary="Standalone legacy Rule1-Rule5 evaluation route (RulePayload: crop_type, setting, stage?, now?, readings{}, context{}, prediction?). Legacy 1-4 numbering belongs to the archived compatibility implementation and is NOT mounted on the canonical backend; canonical team rule authority is /api/v1/workflow/evaluate and /api/v1/cycle.",
        request_model="RulePayload",
        journeys=[], authority="standalone only; archived compatibility for rules 1-4; must not be confused with canonical team rule authority"),
    ("api.py", "POST", "/api/v1/simulation/evaluate"): dict(
        standalone=True,
        summary="Stateless advisory batch evaluation (list of <=100 {rule_number:int, payload}); per-item 422/503 classification; response flags device_actions_executed=false, state_management=caller_owned, climate_models=deferred_not_connected. Standalone-only; not copied to canonical.",
        journeys=[], authority="advisory batch; caller owns simulation state; no device actions"),
}

# Reference (non-route) assets and planned/blocked capabilities.
REFERENCE_ASSETS = [
    dict(asset="contracts/f01/v1/message.schema.json", kind="f01_message_schema", version="v1",
         status="REFERENCE_OFFLINE_ONLY",
         note="Legacy v1 default offline structural schema (accepted F01 Gate A baseline)."),
    dict(asset="contracts/f01/v2/message.schema.json", kind="f01_message_schema", version="v2",
         status="REFERENCE_OFFLINE_ONLY", note="Explicit v2 selection schema."),
    dict(asset="contracts/f01/v3/message.schema.json", kind="f01_message_schema", version="v3",
         status="REFERENCE_OFFLINE_ONLY",
         note="Explicit isolated reference v3: envelope {session_id, content, sha256}, additionalProperties=false; $defs kinds incl. telemetry/heartbeat/command/ack/result/capture_request/capture_status/image_receipt/image_upload/operation_evidence/digest/timestamp/uint/quality/identifier/content. Structural projection only; no proof of delivery, authority or verified actuator state. No wire-selected downgrade."),
    dict(asset="contracts/f01/vectors/v1/vectors.json + verify-node.cjs", kind="jcs_sha256_vectors", version="v1",
         status="REFERENCE_OFFLINE_ONLY", note="RFC8785 JCS/SHA-256 reference vectors with Node verifier."),
    dict(asset="contracts/f01/vectors/v2/vectors.json + verify-node.cjs", kind="jcs_sha256_vectors", version="v2",
         status="REFERENCE_OFFLINE_ONLY", note="RFC8785 JCS/SHA-256 reference vectors with Node verifier (shared blob 7f67dc6b9eb085fc3a39e4c5881e2bf39f80858b with v1 verifier)."),
    dict(asset="contracts/f01/rest/v1/openapi.json + fixtures.json", kind="rest_projection_mock", version="1.0.0-draft",
         status="REFERENCE_OFFLINE_ONLY",
         note="'F01 proposed user-facing projection mock' — proposed projection reference, NOT evidence of live endpoint availability. Paths: POST /devices/enrollment-requests; GET /devices/{device_id}, /assignments/{assignment_id}, /devices/{device_id}/telemetry, /devices/{device_id}/heartbeat, /pump-operations/{operation_id}, /windows/{window_id}, /commands/{command_id}, /captures/{capture_id}."),
    dict(asset="contracts/f01/rest/v2/openapi.json + fixtures.json", kind="rest_projection_mock", version="2.0.0-draft",
         status="REFERENCE_OFFLINE_ONLY", note="v2 draft projection mock; same proposed path set; fixtures keyed enrollment_request/enrollment_accepted/offline_device/assignment/stale_telemetry/unknown_pump/window_a/window_b."),
    dict(asset="iot/contracts.py (TELEMETRY_SCHEMA_VERSION='1.0')", kind="legacy_device_telemetry_envelope", version="1.0",
         status="IMPLEMENTED_AT_R12",
         note="In-process legacy telemetry validation (freshness window MAX_TELEMETRY_AGE_S=600, clock lead 30s, <=64 sensors, finite non-bool values). Served illustratively via GET /api/v1/iot/contracts. Distinct from F01 v1/v2/v3 message contracts; NOT a network ingress."),
    dict(asset="config/workflow_graph.json", kind="workflow_graph", version="schema_version 1.0",
         status="IMPLEMENTED_AT_R12",
         note="Six plans '<environment>:<scenario>' with execution_policy/note/sequence; loaded by services/workflow_graph.load_graph and exposed via GET /api/v1/workflow/plan."),
    dict(asset="config/core_component_registry.json + services/core_component_registry.py", kind="component_registry", version="n/a",
         status="IMPLEMENTED_AT_R12", note="Authoritative core component registry (team rules/climate), inspected via GET /api/v1/components."),
    dict(asset="component_registry.json + agrisense/component_registry.py + agrisense/component_lifecycle.py", kind="disease_component_registry", version="v1.5",
         status="IMPLEMENTED_AT_R12", note="Disease-side component registry/lifecycle (rule5, rule5_guidance), digest-verified loading."),
]

PLANNED_INTERFACES = [
    dict(name="B4 trusted in-process f01-msg/3.0 telemetry/heartbeat ingestion SERVICE (isolated simulation; NOT an HTTP/network ingress surface)",
         status="PLANNED", source="V4 §6.2; M3_F_F02_A_DURABLE_IOT_PERSISTENCE_DESIGN.md",
         note=("Proposed trusted in-process isolated-simulation v3 ingestion service/interface: exact raw bytes; "
               "trusted server-owned simulation context; explicit f01-msg/3.0 selection; accepted registry/session/grant "
               "primitives; authorization before replay and deduplication; durable atomic telemetry/heartbeat persistence; "
               "immutable evidence; correct gap/cursor/receipt behavior. B4 does NOT authorize a production HTTP ingestion "
               "endpoint, a live network gateway, MQTT deployment, HTTPS deployment, real hardware control, or production "
               "credentials. F04 owns later continuous transport and gateway integration, subject to its dependency and "
               "security review. Depends on S5 acceptance + owner authorization. Reuses B1/B2 persistence/authorization "
               "primitives. No R12 HTTP surface exists or is claimed; no B4 endpoint name or path is invented here.")),
    dict(name="F02-C durable freshness/recovery status endpoints", status="PLANNED",
         source="V4 §6.3", note="Trusted receipt time vs source timestamps; no R12 surface."),
    dict(name="F03 command ledger / transactional outbox / ACK-result-expiry endpoints", status="PLANNED",
         source="V4 §6.4", note="No R12 surface; pump/vent simulation services are the reuse base, not command authority."),
    dict(name="F04 secure continuous transport (MQTT candidate) integration", status="PLANNED",
         source="V4 §6.5", note="No broker, topics, TLS/ACL or principal propagation exists at R12; DisabledESP32Adapter only."),
    dict(name="F05 IoT integration acceptance gate", status="PLANNED", source="V4 §6.6"),
    dict(name="M3-G01 users/roles/membership/tenant authentication & authorization", status="PLANNED",
         source="V4 §6.7 G01", note="R12 has NO user/tenant auth: farm/plot are scope partition keys, not authentication; only the trusted-adapter token guards two irrigation write endpoints."),
    dict(name="M3-G02 autonomous scheduler/workers", status="PLANNED", source="V4 §6.7 G02",
         note="Backend currently cannot run autonomous workflows without request triggers; G02 future."),
    dict(name="M3-G03 camera capture scheduling/durable storage/inference jobs", status="PLANNED",
         source="V4 §6.7 G03", note="R12 image path is synchronous multipart POST /api/v1/disease/predict (+ workflow /monitor); no durable capture/receipt storage."),
    dict(name="M3-G04 faults/alerts/notification delivery", status="PLANNED", source="V4 §6.7 G04"),
    dict(name="M3-G05 component lifecycle hardening MOD-01..12", status="PLANNED", source="V4 §4.2/§6.7 G05",
         note="Lifecycle inspection endpoints exist; full replacement/rollback executable acceptance pending G05."),
    dict(name="M3-G06 six-journey integrated acceptance", status="PLANNED", source="V4 §6.7 G06"),
    dict(name="M5 release/deployment readiness", status="PLANNED", source="V4 §8.2"),
]

BLOCKED_CAPABILITIES = [
    dict(name="Physical actuation (pump/vent/window/servo commands to hardware)", status="BLOCKED",
         reason="Actuator execution intentionally disabled at R12 (app description; DisabledESP32Adapter; actuation_enabled=false everywhere); hardware uncommissioned; physical authorization requires M4-C and separate owner approval."),
    dict(name="Production MQTT broker / trusted publisher principal propagation", status="BLOCKED",
         reason="No broker, TLS, ACL or credential provisioning exists; F04 gate open (V4 D3)."),
    dict(name="Durable IoT ingestion / replay / grants at runtime", status="BLOCKED",
         reason=("B1/B2/B3.1 primitives exist as bounded accepted offline components; the B4 in-process ingestion "
                 "SERVICE is not implemented and A4 authorizes no HTTP/network ingress surface for it (F04 owns "
                 "later transport, subject to dependency and security review).")),
    dict(name="Production user/tenant authentication", status="BLOCKED",
         reason="M3-G01 pending; R12 unauthenticated except optional trusted-adapter token; deployment authentication must not be inferred from local request schemas."),
    dict(name="Image capture storage + asynchronous inference pipeline", status="BLOCKED",
         reason="M3-G03 pending; JPEG receipt vs inference distinction must be preserved in any future contract."),
]

UNRESOLVED_INTERFACE_DECISIONS = [
    dict(id="A4-ID-01", topic="REST mock v2 projection vs canonical routes",
         detail="contracts/f01/rest/v2 (2.0.0-draft) proposes device projection paths (/devices/..., /pump-operations/..., /windows/..., /commands/..., /captures/...) that do NOT exist on the canonical backend. Central integration must decide whether the projection mock is ever reconciled into live endpoints, and under which version, before external clients target it."),
    dict(id="A4-ID-02", topic="Standalone /api/v1/components vs canonical unified handler",
         detail="Both apps define GET /api/v1/components. Canonical copies only 4 disease routes; the standalone variant is not mounted. Future contract freeze should state explicitly which handler is authoritative for clients (canonical unified handler is, per source comments)."),
    dict(id="A4-ID-03", topic="Legacy telemetry v1.0 envelope vs F01 v1/v2/v3 message contracts",
         detail="iot/contracts.py TELEMETRY_SCHEMA_VERSION='1.0' (in-process, illustrative endpoint) coexists with accepted F01 v1/v2/v3 offline schemas. B4 must select f01-msg/3.0 explicitly; the legacy envelope must not be wire-downgradeable. Version-negotiation semantics remain a shared decision."),
    dict(id="A4-ID-04", topic="R13 boolean coercion corrections are NOT part of the R12 contract",
         detail="Owner-approved R13 (pending on A1) corrects upstream bool(require_flow_feedback) coercion at api/unified_workflow.py lines ~745/763, services/pump_simulation.py line ~1148, api/app.py line ~889 (review schema before changing). A4 fixtures describe R12 behavior only; central-reviewed revisions enter the accepted package later."),
    dict(id="A4-ID-05", topic="Idempotency/retry semantics for POST endpoints",
         detail="R12 POSTs generally lack documented idempotency keys (event_id exists on pump/vent/confirmed-dose payloads and provides dedup there). Client retry guidance must be endpoint-specific; no blanket retry assumption."),
    dict(id="A4-ID-06", topic="OpenAPI generation",
         detail="No isolated supported runtime with FastAPI is available in the A4 sandbox (import fastapi fails). Inventory is STATIC_INVENTORY_ONLY. Final integrated regression must regenerate actual OpenAPI from accepted source and re-run conformance."),
]

R11_R12_CORRECTIONS = [
    "R11: 48 actual malformed scope rejections reproduced then fixed (policy/create/transition); projection validation; falsey clock and None freshness bypass corrected.",
    "R12: workflow nested-null scope selected wrong policy corrected; accounting blank scope 500->422; controlled valid network freshness proof; numeric overflow and strict flag candidate.",
    "Source-verified scope contract: farm/plot omission or None permitted only where documented; malformed blank/non-string values rejected (422); values trimmed; scopes are partition keys, never authentication.",
    "Documented-null vs invalid-internal-null: cycle ventilation degradation distinguishes failure_kind service_unavailable vs internal_error; confirmed-dose distinguishes 422 input/conflict vs 503 unavailable vs 500 internal.",
    "Boolean coercion boundaries: CreatePumpOperationIn/TransitionPumpOperationIn require literal true double opt-in (strict mode, no truthy coercion); low_tank_pct/month/expected_version reject bools; vent measurement values reject bools/numeric strings/non-finite before coercion.",
    "Freshness: MAX_INPUT_AGE_SECONDS=600 with -30s clock lead on cycle; legacy telemetry envelope 600s/30s; GET irrigation state rejects future-dated local_datetime and naive timestamps.",
]


def git_blob_ids(backend_root: Path, rel_paths: list[str]) -> dict:
    out = {}
    prefix = backend_root.name  # not used; run inside repo
    repo = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=backend_root,
                          capture_output=True, text=True, check=True).stdout.strip()
    rel_from_repo = []
    for p in rel_paths:
        full = backend_root / p
        rel = str(full.relative_to(repo))
        rel_from_repo.append(rel)
    proc = subprocess.run(["git", "ls-tree", BASELINE] + ["--"] + rel_from_repo,
                          cwd=repo, capture_output=True, text=True, check=True)
    for line in proc.stdout.splitlines():
        meta, path = line.split("\t", 1)
        _, _, sha = meta.split(" ", 2)
        out[path] = sha
    return out


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    backend_root = Path(argv[1]).resolve()
    a4_dir = Path(argv[2]).resolve()
    extraction = json.loads((a4_dir / "evidence/a4-01/route-extraction-raw.json").read_text())
    test_refs = json.loads((a4_dir / "evidence/a4-01/test-reference-counts.json").read_text())

    missing = []
    covered_keys = set()
    routes_out = []
    file_meta = {Path(f["file"]).name: f for f in extraction["files"]}
    for f in extraction["files"]:
        fname = Path(f["file"]).name
        for r in f["routes"]:
            key = (fname, r["method"], r["path_literal"])
            if key not in OVERLAY:
                missing.append(key)
                continue
            covered_keys.add(key)
            ov = OVERLAY[key]
            standalone = ov.get("standalone", False)
            copied = ov.get("copied_to_canonical", False)
            if fname == "api.py" and not (standalone or copied):
                raise SystemExit(f"overlay error: agrisense/api.py route must declare standalone or copied_to_canonical: {key}")
            app_name = "standalone_disease_app" if standalone and not copied else (
                "canonical_team_backend" if (fname in ("app.py", "unified_workflow.py") or copied) else "standalone_disease_app")
            if fname == "unified_workflow.py":
                app_name = "canonical_team_backend"
            if fname == "app.py":
                app_name = "canonical_team_backend"
            # test reference lookup (literal path, ignoring template vars for counts)
            lookup = r["full_path_static"] or r["path_literal"] or ""
            ref = test_refs.get(lookup, {"count": 0, "files": []})
            route_rec = {
                "route_id": f"{'STD' if app_name.startswith('standalone') else 'CAN'}-{r['method']}-{lookup}",
                "application": app_name,
                "entrypoint_file": {"app.py": "api/app.py", "unified_workflow.py": "api/unified_workflow.py", "api.py": "agrisense/api.py"}[fname],
                "method": r["method"],
                "path": lookup,
                "path_literal_in_source": r["path_literal"],
                "api_version": ("canonical FastAPI app version 1.2.4, prefix /api/v1" if app_name == "canonical_team_backend"
                                 else "standalone disease FastAPI app version 1.0.0 (title 'AgriSense Integration API')"),
                "registration": {
                    "mechanism": ("include_router(api/unified_workflow.py router, prefix=/api/v1/workflow) at api/app.py line 2669"
                                   if fname == "unified_workflow.py" else
                                   ("dynamic copy: app.router.routes.append for APIRoute paths in _DISEASE_ROUTES at api/app.py lines 2672-2678"
                                     if copied else "FastAPI app/router decorator")),
                    "decorator_line": r["line"],
                    "handler_symbol": r["handler"],
                    "router_prefix": r.get("router_prefix"),
                    "decorator_kwargs": r.get("decorator_kwargs"),
                    "include_in_schema": (r.get("decorator_kwargs") or {}).get("include_in_schema", "default(true)"),
                },
                "canonical_mounted": bool(copied or fname in ("app.py", "unified_workflow.py")),
                "status": "IMPLEMENTED_AT_R12",
                "evidence_status": "STATIC_SOURCE_IDENTIFIED_AT_R12; NOT runtime-tested by A4 (no isolated supported runtime available)",
                "summary": ov.get("summary", ""),
                "request": {
                    "model": ov.get("request_model"),
                    "params": r.get("params"),
                    "body_param_kinds": r.get("body_param_kinds"),
                    "payload_constraints": "see summary; strict/extra policies recorded in source models (CreatePumpOperationIn/TransitionPumpOperationIn extra=forbid strict=True; WorkflowRequest/PrePlantingRequest extra=forbid; ReadingIn extra=allow)",
                },
                "response": {"structure": "handler-constructed dict (no response_model declared in R12 source for these routes); see summary and handler source lines"},
                "error_semantics": {
                    "http_status_codes_in_handler": r.get("raises_http_status_codes"),
                    "validation_handler": "app-wide RequestValidationError handler (api/app.py line 1124): stock FastAPI 422 {detail:[...]} except non-finite floats sanitized to controlled 422",
                    "notes": ov.get("error_notes"),
                },
                "authentication": {
                    "implementation": (ov.get("auth") or "none at R12 (no user/tenant auth; see A4-ID-06/M3-G01 planned)"),
                },
                "scope_tenant": {
                    "note": ("farm/plot scope partition keys (trim; non-empty strings when provided; omission=legacy default scope); NOT an authentication boundary; no tenant system at R12"
                              if "scope" not in ov or True else ""),
                },
                "authority": ov.get("authority", "advisory/read-only; no physical authority"),
                "simulation_limits": {
                    "simulation_only": bool(app_name == "canonical_team_backend") and ("simulation" in (ov.get("authority", "") + ov.get("summary", "")).lower() or "simulation" in lookup),
                    "physical_actuation": "DISABLED at R12 (actuation_enabled=false; DisabledESP32Adapter; hardware uncommissioned)",
                },
                "journeys": ov.get("journeys", []),
                "source_commit": BASELINE,
                "test_references": ref,
                "verification_limitations": "Static source discovery + manual reconciliation only. Runtime behavior, deployment auth, and external-client interoperability NOT verified by A4. R13 pending changes not reflected.",
                "a4_notes": ov.get("notes"),
            }
            routes_out.append(route_rec)

    unused_overlay = [k for k in OVERLAY if k not in covered_keys]
    if missing or unused_overlay:
        print("MISSING_OVERLAY_FOR_EXTRACTED_ROUTES:", missing, file=sys.stderr)
        print("UNUSED_OVERLAY_ENTRIES:", unused_overlay, file=sys.stderr)
        return 2

    blob_paths = [
        "api/app.py", "api/unified_workflow.py", "agrisense/api.py",
        "iot/contracts.py", "config/workflow_graph.json", "config/core_component_registry.json",
        "component_registry.json", "services/workflow_graph.py", "services/pump_simulation.py",
        "services/vent_simulation.py", "services/persistence.py", "rules/backend_adapter.py",
        "agrisense/registry.py", "agrisense/rules_bridge.py", "agrisense/images.py", "agrisense/adapters.py",
        "config/f02_b3_2_feature_contracts.json", "preprocessing/feature_compatibility.py",
        "contracts/f01/v1/message.schema.json", "contracts/f01/v2/message.schema.json",
        "contracts/f01/v3/message.schema.json", "contracts/f01/rest/v1/openapi.json",
        "contracts/f01/rest/v2/openapi.json", "contracts/f01/vectors/v1/vectors.json",
        "contracts/f01/vectors/v2/vectors.json",
    ]
    fingerprints = {}
    try:
        fingerprints = git_blob_ids(backend_root, blob_paths)
    except Exception as exc:  # record, do not fabricate
        fingerprints = {"error": str(exc)}

    inventory = {
        "manifest": {
            "artifact": "interface-inventory.json",
            "lane": LANE,
            "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "generated_by": "docs/M3/parallel/A4/conformance/tools/build_interface_inventory.py",
            "immutable_baseline_commit": BASELINE,
            "approved_source_branch": APPROVED_SOURCE_BRANCH,
            "execution_branch": EXEC_BRANCH,
            "openapi_status": "STATIC_INVENTORY_ONLY",
            "openapi_rationale": ("No isolated supported runtime with FastAPI is available in the A4 sandbox "
                                   "(python3 -c 'import fastapi' fails; system Python 3.11.2, no venv). "
                                   "Per assignment, no heavyweight ML runtime is reconstructed for static contract discovery and "
                                   "no OpenAPI output is fabricated. Actual OpenAPI generation is deferred to the integrated "
                                   "regression on the accepted combined source."),
            "status_vocabulary": STATUS_VOCAB,
            "evidence_status_vocabulary_note": ("Implementation status and evidence status are separate dimensions: every "
                                                 "IMPLEMENTED_AT_R12 route here carries evidence_status STATIC_SOURCE_IDENTIFIED "
                                                 "(not runtime-tested by A4)."),
            "route_count_decorated": sum(len(f["routes"]) for f in extraction["files"]),
            "route_count_inventory": len(routes_out),
            "dynamic_registration_reconciled": [
                {"finding": "app.py lines 2672-2678 copy APIRoute objects whose path is in _DISEASE_ROUTES "
                            "('/api/v1/models', '/api/v1/guidance/coverage', '/api/v1/image-guidance/{crop_type}', "
                            "'/api/v1/disease/predict') from agrisense.api app into the canonical app; the standalone "
                            "app itself is NOT mounted and its middleware/CORS is NOT transferred.",
                 "reconciliation": "These 4 routes are recorded as canonical_mounted=true with application=canonical_team_backend "
                                    "and dual provenance; standalone variants of other disease routes remain canonical_mounted=false."}
            ],
        },
        "applications": [
            {"name": "canonical_team_backend", "entrypoint": "api/app.py", "factory": "FastAPI(title='AgriSense AI API', version='1.2.4')",
             "run_command_in_source": "python -m uvicorn api.app:app --host 127.0.0.1 --port 8000 (module docstring; NOT executed by A4)"},
            {"name": "unified_workflow_router", "entrypoint": "api/unified_workflow.py", "factory": "APIRouter(prefix='/api/v1/workflow', tags=['Unified Workflow'])",
             "mounted_by": "api/app.py line 2669 include_router"},
            {"name": "standalone_disease_app", "entrypoint": "agrisense/api.py", "factory": "FastAPI(title='AgriSense Integration API', version='1.0.0')",
             "mounted_by": "NOT mounted; only 4 selected APIRoutes copied into canonical app"},
        ],
        "routes": routes_out,
        "reference_assets": REFERENCE_ASSETS,
        "planned_interfaces_no_r12_endpoint": PLANNED_INTERFACES,
        "blocked_capabilities": BLOCKED_CAPABILITIES,
        "shared_dependency_fingerprints_git_blob_at_baseline": fingerprints,
        "unresolved_interface_decisions": UNRESOLVED_INTERFACE_DECISIONS,
        "r11_r12_contract_corrections_reflected": R11_R12_CORRECTIONS,
    }

    (a4_dir / "interface-inventory.json").write_text(json.dumps(inventory, indent=2) + "\n")

    # ---- status matrix (compact) ----
    matrix = {"manifest": inventory["manifest"] | {"artifact": "interface-status-matrix.json"},
              "matrix": []}
    for r in routes_out:
        matrix["matrix"].append({
            "route_id": r["route_id"], "application": r["application"], "method": r["method"], "path": r["path"],
            "status": r["status"], "canonical_mounted": r["canonical_mounted"],
            "evidence_status": r["evidence_status"],
            "auth": r["authentication"]["implementation"],
            "journeys": r["journeys"],
            "test_reference_files": r["test_references"]["count"],
            "source_commit": BASELINE,
        })
    for a in REFERENCE_ASSETS:
        matrix["matrix"].append({
            "route_id": f"REF-{a['kind']}-{a['version']}", "application": "reference_asset", "method": None, "path": a["asset"],
            "status": a["status"], "canonical_mounted": None, "evidence_status": "ACCEPTED_OFFLINE_REFERENCE_ASSET",
            "auth": None, "journeys": [], "test_reference_files": None, "source_commit": BASELINE,
        })
    for p in PLANNED_INTERFACES:
        matrix["matrix"].append({
            "route_id": f"PLANNED-{p['name'][:48]}", "application": "future_milestone", "method": None, "path": None,
            "status": "PLANNED", "canonical_mounted": None, "evidence_status": "NOT_IMPLEMENTED_AT_R12",
            "auth": None, "journeys": [], "test_reference_files": None, "source_commit": BASELINE,
        })
    for b in BLOCKED_CAPABILITIES:
        matrix["matrix"].append({
            "route_id": f"BLOCKED-{b['name'][:48]}", "application": "capability", "method": None, "path": None,
            "status": "BLOCKED", "canonical_mounted": None, "evidence_status": b["reason"],
            "auth": None, "journeys": [], "test_reference_files": None, "source_commit": BASELINE,
        })
    (a4_dir / "interface-status-matrix.json").write_text(json.dumps(matrix, indent=2) + "\n")

    # ---- markdown ----
    md = []
    md.append("# A4-01 Authoritative Backend Interface Inventory (R12 static source)")
    md.append("")
    md.append(f"- Lane: A4 | Baseline: `{BASELINE}` | Approved source branch: `{APPROVED_SOURCE_BRANCH}` | Execution branch: `{EXEC_BRANCH}`")
    md.append(f"- Generated: {inventory['manifest']['generated_at_utc']} by `conformance/tools/build_interface_inventory.py`")
    md.append(f"- **OPENAPI_STATUS=STATIC_INVENTORY_ONLY** — {inventory['manifest']['openapi_rationale']}")
    md.append("- Status vocabulary: " + ", ".join(f"`{s}`" for s in STATUS_VOCAB) + ". Implementation status and evidence status are separate dimensions.")
    md.append(f"- Decorated routes discovered by AST extraction: {inventory['manifest']['route_count_decorated']}; inventory records: {len(routes_out)} (all reconciled, zero missing overlay entries).")
    md.append("")
    md.append("## Applications and mounting")
    for a in inventory["applications"]:
        md.append(f"- **{a['name']}** — `{a['entrypoint']}` — {a['factory']}" + (f" — mounted by: {a['mounted_by']}" if "mounted_by" in a else ""))
    md.append("")
    md.append("Dynamic registration reconciliation: " + inventory["manifest"]["dynamic_registration_reconciled"][0]["reconciliation"])
    md.append("")
    md.append("## Canonical backend routes (mounted)")
    md.append("")
    md.append("| Method | Path | Handler | Line | Status | Mounted | Journeys | Key error codes | Tests(files) |")
    md.append("|---|---|---|---|---|---|---|---|---|")
    for r in routes_out:
        if r["canonical_mounted"]:
            codes = ",".join(str(c) for c in (r["error_semantics"]["http_status_codes_in_handler"] or [])) or "-"
            md.append(f"| {r['method']} | `{r['path']}` | `{r['registration']['handler_symbol']}` | {r['registration']['decorator_line']} | {r['status']} | {'yes' if r['canonical_mounted'] else 'no'} | {','.join(r['journeys']) or '-'} | {codes} | {r['test_references']['count']} |")
    md.append("")
    md.append("## Standalone-only routes (NOT mounted on canonical backend)")
    md.append("")
    md.append("| Method | Path | Handler | Status | Authority note |")
    md.append("|---|---|---|---|---|")
    for r in routes_out:
        if not r["canonical_mounted"]:
            md.append(f"| {r['method']} | `{r['path']}` | `{r['registration']['handler_symbol']}` | {r['status']} | {r['authority']} |")
    md.append("")
    md.append("## Per-route detail (canonical, grouped)")
    for r in routes_out:
        if not r["canonical_mounted"]:
            continue
        md.append("")
        md.append(f"### {r['method']} {r['path']}")
        md.append(f"- Handler: `{r['registration']['handler_symbol']}` @ `{r['entrypoint_file']}:{r['registration']['decorator_line']}` (blob at baseline: `{fingerprints.get(str(Path(r['entrypoint_file']).relative_to(backend_root)) if False else r['entrypoint_file'], 'see fingerprints')}`)")
        md.append(f"- Status: {r['status']} | Evidence: {r['evidence_status']}")
        md.append(f"- Summary: {r['summary']}")
        if r["request"].get("model"):
            md.append(f"- Request model: `{r['request']['model']}`; params: {json.dumps(r['request']['params'])}")
        md.append(f"- Error codes in handler: {r['error_semantics']['http_status_codes_in_handler']}; validation: 422 stock FastAPI (non-finite sanitized)")
        if r["error_semantics"].get("notes"):
            md.append(f"- Error notes: {r['error_semantics']['notes']}")
        md.append(f"- Auth: {r['authentication']['implementation']}")
        md.append(f"- Authority: {r['authority']}")
        md.append(f"- Journeys: {', '.join(r['journeys']) or 'n/a'} | Test files referencing path: {r['test_references']['count']}")
        if r.get("a4_notes"):
            md.append(f"- A4 notes: {r['a4_notes']}")
    md.append("")
    md.append("## Standalone-only route detail")
    for r in routes_out:
        if r["canonical_mounted"]:
            continue
        md.append("")
        md.append(f"### {r['method']} {r['path']} (standalone disease app)")
        md.append(f"- Handler: `{r['registration']['handler_symbol']}` @ `{r['entrypoint_file']}:{r['registration']['decorator_line']}`")
        md.append(f"- Status: {r['status']} | canonical_mounted: false")
        md.append(f"- Summary: {r['summary']}")
        md.append(f"- Authority: {r['authority']}")
    md.append("")
    md.append("## Reference assets (offline, accepted or draft)")
    md.append("")
    for a in REFERENCE_ASSETS:
        md.append(f"- `{a['asset']}` — {a['kind']} {a['version']} — **{a['status']}** — {a['note']}")
    md.append("")
    md.append("## Planned interfaces (no R12 endpoint)")
    md.append("")
    for p in PLANNED_INTERFACES:
        md.append(f"- **{p['name']}** — {p['status']} — source: {p['source']}" + (f" — {p['note']}" if p.get("note") else ""))
    md.append("")
    md.append("## Blocked capabilities")
    md.append("")
    for b in BLOCKED_CAPABILITIES:
        md.append(f"- **{b['name']}** — {b['status']} — {b['reason']}")
    md.append("")
    md.append("## R11/R12 corrections reflected in this inventory")
    for c in R11_R12_CORRECTIONS:
        md.append(f"- {c}")
    md.append("")
    md.append("## Unresolved interface decisions")
    for u in UNRESOLVED_INTERFACE_DECISIONS:
        md.append(f"- **{u['id']}** ({u['topic']}): {u['detail']}")
    md.append("")
    md.append("## Shared dependency fingerprints (git blob at baseline)")
    md.append("")
    md.append("```json")
    md.append(json.dumps(fingerprints, indent=2))
    md.append("```")
    md.append("")
    md.append("## Verification limitations")
    md.append("")
    md.append("- Static AST/source discovery plus explicit manual reconciliation of the dynamic `_DISEASE_ROUTES` copy; route-decorator counts alone were not treated as sufficient.")
    md.append("- No backend was started, no HTTP request was made, no test suite was run by A4 for this inventory.")
    md.append("- Authentication, tenancy and deployment behavior were NOT inferred from proposed documents; R12 source shows no user/tenant auth (only the optional trusted-adapter token on two irrigation write endpoints).")
    md.append("- R13 and later A1 behavior is not part of the R12 source contract.")
    (a4_dir / "interface-inventory.md").write_text("\n".join(md) + "\n")

    print(f"OK routes={len(routes_out)} refs={len(REFERENCE_ASSETS)} planned={len(PLANNED_INTERFACES)} blocked={len(BLOCKED_CAPABILITIES)}")
    print(f"fingerprints_ok={'error' not in fingerprints}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
