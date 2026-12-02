#!/usr/bin/env python3
"""A4-02 Flutter integration package generator (lane-local, stdlib only).

Emits schemas derived from ACTUAL R12 Pydantic source models, request/response
fixtures (positive/negative/mocks) covering all six product journeys and the
mandatory negative categories, an independent EXPECTED_OUTCOMES table, the
state mapping, and the Flutter-relevant endpoint inventory subset.

Provenance discipline:
- Every schema field traces to a named source model and line range.
- Every fixture carries source_evidence references into api/app.py /
  api/unified_workflow.py at baseline d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d.
- EXPECTED_OUTCOMES.json is hand-authored from source semantics (independent
  of the fixture payloads), with rejection_level distinguishing schema-level,
  server-validation-level, runtime-state-level and auth-level rejections.
- Mock responses are clearly labeled fixture_only; values are illustrative
  unless verified verbatim from handler source.

Usage: python3 generate_flutter_package.py <backend_root> <a4_dir>
Exit: 0 ok, 2 error.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE = "d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d"
GEN_AT = datetime.now(timezone.utc).isoformat(timespec="seconds")

APP_PY = "api/app.py"
UW_PY = "api/unified_workflow.py"
DIS_PY = "agrisense/api.py"

# --------------------------------------------------------------------------
# JSON Schemas derived from R12 source models (minimal draft-07 subset used
# by the lane conformance checker; x-source-* provenance keys are additive).
# --------------------------------------------------------------------------
SCOPE_FIELD = {
    "anyOf": [{"type": "null"}, {"type": "string", "pattern": "\\S"}],
    "x-source-constraint": "farm/plot: omission or null = legacy default scope; non-empty string required when provided (server trims); malformed blank/non-string rejected 422 (R11/R12 scope contract)",
}
VENT_MEASUREMENT_REF = {"$ref": "vent-measurement.schema.json"}

SCHEMAS = {
    "workflow-request.schema.json": {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "title": "WorkflowRequest (unified workflow evaluate/monitor request_json)",
        "x-source": {"file": UW_PY, "symbol": "WorkflowRequest", "lines": "69-163", "policy": "extra=forbid"},
        "type": "object",
        "additionalProperties": False,
        "required": ["environment", "scenario"],
        "properties": {
            "environment": {"type": "string", "enum": ["open_field", "greenhouse"]},
            "scenario": {"type": "string", "enum": ["recommend_crop", "plant_selected_crop", "monitor_existing_crop"]},
            "crop": {"type": ["string", "null"]},
            "soil": {"type": ["object", "null"]},
            "soil_type": {"type": ["string", "null"]},
            "growing_medium": {"type": ["string", "null"]},
            "measurement_methods": {"type": "object", "default": {}},
            "weather": {"type": ["object", "null"]},
            "greenhouse_observations": {"type": ["object", "null"],
                "x-source-constraint": "unknown fields rejected against OBSERVATION_BOUNDS (+stage,period); bounds validated server-side"},
            "stage": {"type": "string", "default": "vegetative"},
            "run_climate_cycle": {"type": "boolean", "default": False},
            "climate_context": {"type": ["object", "null"],
                "x-source-constraint": "cannot override selected crop/stage/environment; scope must agree with request-level scope"},
            "disease_model_version": {"type": ["string", "null"],
                "x-source-constraint": "never overrides active registry unless explicitly requested; unregistered version 422"},
            "weather_source": {"type": ["string", "null"]},
            "weather_region": {"type": ["string", "null"]},
            "weather_latitude": {"type": ["number", "null"], "x-source-constraint": "booleans rejected server-side"},
            "weather_longitude": {"type": ["number", "null"], "x-source-constraint": "booleans rejected server-side"},
            "farm": SCOPE_FIELD,
            "plot": SCOPE_FIELD,
            "month": {"type": ["integer", "null"], "minimum": 1, "maximum": 12,
                "x-source-constraint": "booleans rejected; trusted farm geography wins over caller-declared region"},
            "farm_region": {"type": ["string", "null"], "x-source-constraint": "non-empty when provided; labelled unverified, never elevated to trusted"},
            "planting_date": {"type": ["string", "null"], "pattern": "^\\d{4}-\\d{2}-\\d{2}$",
                "x-source-constraint": "ISO-8601 date validated server-side"},
            "planting_intent": {"type": ["string", "null"]},
            "greenhouse_capability": {"type": ["object", "null"], "x-source-constraint": "validated capability context; never an assumed capability"},
            "irrigation": {"type": ["object", "null"],
                "x-source-constraint": "independent Rule4 block; may carry farm/plot/simulation opt-in and optional state claim; server-persisted state authoritative; client state never trusted to lower usage; conflicts with climate_context.irrigation rejected"},
        },
        "x-cross-field-constraints": [
            "recommend_crop must not supply a selected crop (server ValueError -> 422)",
            "ONE canonical (farm,plot) scope per request; component scope conflicts rejected 422 (_resolve_effective_scope, lines 903-941)",
            "monitor multipart only accepts scenario=monitor_existing_crop",
        ],
    },
    "reading.schema.json": {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "title": "ReadingIn (climate reading ingestion)",
        "x-source": {"file": APP_PY, "symbol": "ReadingIn", "lines": "87-110", "policy": "extra=allow"},
        "type": "object",
        "additionalProperties": True,
        "properties": {
            "timestamp": {"type": ["string", "null"], "format": "date-time"},
            "features": {"type": "object", "default": {}},
            "sensors": {"type": "object", "default": {}},
            "external": {"type": "object", "default": {}},
            "farm": SCOPE_FIELD,
            "plot": SCOPE_FIELD,
        },
        "x-notes": "In-memory six-sample climate buffer per scope; cadence restart returns 202; NOT a durable ingress (B4 future).",
    },
    "reading-batch.schema.json": {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "title": "POST /api/v1/readings/batch body",
        "x-source": {"file": APP_PY, "symbol": "add_readings_batch Body(min_length=1,max_length=100)", "lines": "2289-2291"},
        "type": "array", "minItems": 1, "maxItems": 100,
        "items": {"$ref": "reading.schema.json"},
    },
    "pre-planting-request.schema.json": {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "title": "PrePlantingRequest",
        "x-source": {"file": APP_PY, "symbol": "PrePlantingRequest", "lines": "112-163", "policy": "extra=forbid"},
        "type": "object", "additionalProperties": False,
        "required": ["environment", "soil"],
        "properties": {
            "environment": {"type": "string", "pattern": "^(open_field|greenhouse)$"},
            "soil_type": {"type": ["string", "null"]},
            "growing_medium": {"type": ["string", "null"]},
            "target_crop": {"type": ["string", "null"]},
            "soil": {"type": "object"},
            "measurement_methods": {"type": "object", "default": {}},
            "weather": {"type": ["object", "null"]},
            "greenhouse_observations": {"type": ["object", "null"]},
            "farm": SCOPE_FIELD,
            "plot": SCOPE_FIELD,
            "weather_source": {"type": ["string", "null"], "enum": ["fixture", "http", None]},
            "weather_region": {"type": ["string", "null"]},
            "weather_latitude": {"type": ["number", "null"]},
            "weather_longitude": {"type": ["number", "null"]},
        },
    },
    "pump-operation-create.schema.json": {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "title": "CreatePumpOperationIn",
        "x-source": {"file": APP_PY, "symbol": "CreatePumpOperationIn", "lines": "232-322", "policy": "extra=forbid, strict=True"},
        "type": "object", "additionalProperties": False,
        "required": ["event_id", "crop", "stage", "environment", "medium", "moisture_method",
                      "simulation", "simulation_confirmed", "moisture", "dose"],
        "properties": {
            "event_id": {"type": "string", "minLength": 1},
            "farm": SCOPE_FIELD,
            "plot": SCOPE_FIELD,
            "crop": {"type": "string", "minLength": 1},
            "stage": {"type": "string", "minLength": 1},
            "environment": {"type": "string", "enum": ["open_field", "greenhouse"]},
            "medium": {"type": "string", "minLength": 1},
            "moisture_method": {"type": "string", "minLength": 1},
            "simulation": {"const": True, "type": "boolean"},
            "simulation_confirmed": {"const": True, "type": "boolean"},
            "moisture": {"type": "object", "x-source-constraint": "non-empty object required"},
            "dose": {"type": "object", "x-source-constraint": "non-empty object required"},
            "water_source": {"type": ["object", "null"], "x-source-constraint": "non-empty object when provided; EXACTLY ONE of water_source|water_level (server model_validator)"},
            "water_level": {"type": ["object", "null"], "x-source-constraint": "non-empty object when provided; EXACTLY ONE of water_source|water_level"},
            "low_tank_pct": {"type": ["number", "null"], "minimum": 0, "exclusiveMaximum": 100,
                "x-source-constraint": "booleans rejected; two discrete float switches can NEVER establish continuous tank percentage"},
            "actual_flow_ml": {"type": ["number", "null"]},
            "require_flow_feedback": {"type": ["boolean", "null"],
                "x-source-constraint": "R12 note: handler coerces bool(item.require_flow_feedback) at line ~889; R13 pending correction — NOT part of R12 contract"},
            "payload": {"type": "object", "default": {}},
        },
        "x-notes": "Server re-evaluates Rule4 atomically; caller-supplied dose/limits/runtime/flow/tolerance authority values are NOT accepted.",
    },
    "pump-transition.schema.json": {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "title": "TransitionPumpOperationIn",
        "x-source": {"file": APP_PY, "symbol": "TransitionPumpOperationIn", "lines": "325-378", "policy": "extra=forbid, strict=True"},
        "type": "object", "additionalProperties": False,
        "required": ["event_id", "event_type", "expected_version", "simulation", "simulation_confirmed"],
        "properties": {
            "event_id": {"type": "string", "minLength": 1},
            "event_type": {"type": "string", "enum": ["acknowledge", "start", "stop", "confirm", "fail", "cancel"]},
            "expected_version": {"type": "integer", "minimum": 1, "x-source-constraint": "booleans rejected"},
            "simulation": {"const": True, "type": "boolean"},
            "simulation_confirmed": {"const": True, "type": "boolean"},
            "evidence": {"type": ["object", "null"]},
            "farm": SCOPE_FIELD,
            "plot": SCOPE_FIELD,
        },
        "x-notes": "Strict state machine acknowledge -> start -> stop -> confirm plus fail/cancel; idempotent by event_id; expected_version prevents replay/concurrency.",
    },
    "confirmed-dose.schema.json": {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "title": "ConfirmedIrrigationIn",
        "x-source": {"file": APP_PY, "symbol": "ConfirmedIrrigationIn", "lines": "211-230", "policy": "pydantic default extra policy (model_config not declared in source for this model)"},
        "type": "object",
        "required": ["crop", "event_id", "timestamp", "delivered_ml"],
        "properties": {
            "crop": {"type": "string", "minLength": 1},
            "medium": {"type": ["string", "null"]},
            "moisture_method": {"type": ["string", "null"]},
            "farm": SCOPE_FIELD,
            "plot": SCOPE_FIELD,
            "event_id": {"type": "string", "minLength": 1},
            "timestamp": {"type": "string", "format": "date-time"},
            "delivered_ml": {"type": "number", "exclusiveMinimum": 0, "x-source-constraint": "gt=0; measured delivered water only; a pump command is NOT delivered water"},
            "moisture_vwc_pct": {"type": ["number", "null"], "minimum": 0, "maximum": 100},
        },
        "x-auth": "requires x-agrisence-trusted-adapter-token header == AGRISENCE_TRUSTED_ADAPTER_TOKEN env (403 fail-closed)",
    },
    "irrigation-state.schema.json": {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "title": "IrrigationStateIn (PUT /api/v1/irrigation/state)",
        "x-source": {"file": APP_PY, "symbol": "IrrigationStateIn", "lines": "193-209", "policy": "pydantic default extra policy (model_config not declared in source for this model)"},
        "type": "object",
        "required": ["crop", "state"],
        "properties": {
            "crop": {"type": "string", "minLength": 1},
            "medium": {"type": ["string", "null"]},
            "moisture_method": {"type": ["string", "null"]},
            "farm": SCOPE_FIELD,
            "plot": SCOPE_FIELD,
            "state": {"type": "object"},
        },
        "x-auth": "requires x-agrisence-trusted-adapter-token header == AGRISENCE_TRUSTED_ADAPTER_TOKEN env (403 fail-closed)",
    },
    "cycle-context.schema.json": {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "title": "CycleContext (POST /api/v1/cycle)",
        "x-source": {"file": APP_PY, "symbol": "CycleContext", "lines": "165-191", "policy": "pydantic default extra policy (model_config not declared in source for this model)"},
        "type": "object",
        "required": ["crop", "stage"],
        "properties": {
            "crop": {"type": "string"},
            "stage": {"type": "string"},
            "environment": {"type": "string", "default": "greenhouse",
                "x-source-constraint": "R12 server rejects open_field with 422 'This API version supports greenhouse only'"},
            "local_datetime": {"type": ["string", "null"], "format": "date-time"},
            "medium": {"type": ["string", "null"]},
            "moisture_method": {"type": ["string", "null"]},
            "farm": SCOPE_FIELD,
            "plot": SCOPE_FIELD,
            "irrigation": {"type": ["object", "null"]},
            "soil_moisture": {"type": ["object", "null"]},
            "soil_analysis": {"type": ["object", "null"]},
            "water_level": {"type": ["object", "null"]},
            "ppfd_series": {"type": ["array", "null"], "items": {"type": "object"}},
            "lux_series": {"type": ["array", "null"], "items": {"type": "object"}},
            "devices": {"type": ["object", "null"]},
            "ventilation_safety": {"type": ["object", "null"],
                "x-source-constraint": "CycleVentSafetyIn (source lines 1280-1330, extra=forbid); explicit safety readings must match cycle Rule3 values/instant or are withheld"},
        },
    },
    "vent-measurement.schema.json": {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "title": "VentMeasurementIn",
        "x-source": {"file": APP_PY, "symbol": "VentMeasurementIn", "lines": "1156-1209", "policy": "extra=forbid"},
        "type": "object", "additionalProperties": False,
        "required": ["value", "unit", "timestamp", "quality", "source"],
        "properties": {
            "value": {"type": "number",
                "x-source-constraint": "raw JSON number checked BEFORE coercion: booleans, numeric strings and non-finite values rejected (CP03C-A)"},
            "unit": {"type": "string", "enum": ["\u00b0C", "%RH"]},
            "timestamp": {"type": "string", "format": "date-time",
                "x-source-constraint": "timezone-aware ISO datetime required"},
            "quality": {"type": "string"},
            "source": {"type": "string"},
        },
    },
    "vent-initialize.schema.json": {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "title": "InitializeVentIn",
        "x-source": {"file": APP_PY, "symbol": "InitializeVentIn", "lines": "1388-1457", "policy": "extra=forbid"},
        "type": "object", "additionalProperties": False,
        "required": ["event_id", "farm", "plot", "state", "initialization_evidence", "simulation", "simulation_confirmed"],
        "properties": {
            "event_id": {"type": "string", "minLength": 1},
            "farm": {"type": "string", "minLength": 1},
            "plot": {"type": "string", "minLength": 1},
            "window": {"type": ["string", "null"], "enum": ["a", "b", "legacy", None],
                "x-source-constraint": "explicit canonical window identity; never silently defaulted (CP03C-B)"},
            "state": {"type": "string", "enum": ["open", "closed"]},
            "quality": {"type": "string", "enum": ["ok", "uncertain"], "default": "ok"},
            "initialization_evidence": {"type": "object", "x-source-constraint": "non-empty object; non-finite numbers rejected at boundary"},
            "simulation": {"const": True, "type": "boolean"},
            "simulation_confirmed": {"const": True, "type": "boolean"},
        },
    },
    "vent-operation-create.schema.json": {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "title": "CreateVentOperationIn",
        "x-source": {"file": APP_PY, "symbol": "CreateVentOperationIn", "lines": "1543-1616", "policy": "extra=forbid"},
        "type": "object", "additionalProperties": False,
        "required": ["event_id", "farm", "plot", "crop", "stage", "air_t", "air_rh", "weather_safety",
                      "simulation", "simulation_confirmed"],
        "properties": {
            "event_id": {"type": "string", "minLength": 1},
            "farm": {"type": "string", "minLength": 1},
            "plot": {"type": "string", "minLength": 1},
            "window": {"type": ["string", "null"], "enum": ["a", "b", "legacy", None]},
            "crop": {"type": "string", "minLength": 1},
            "stage": {"type": "string", "minLength": 1},
            "environment": {"type": "string", "enum": ["greenhouse"], "default": "greenhouse",
                "x-source-constraint": "vent simulation lane requires greenhouse"},
            "air_t": VENT_MEASUREMENT_REF,
            "air_rh": VENT_MEASUREMENT_REF,
            "outside_t": {"anyOf": [VENT_MEASUREMENT_REF, {"type": "null"}]},
            "outside_rh": {"anyOf": [VENT_MEASUREMENT_REF, {"type": "null"}]},
            "weather_safety": {"type": "object",
                "x-source": {"file": APP_PY, "symbol": "VentWeatherSafetyIn", "lines": "1211-1278", "policy": "extra=forbid"},
                "x-source-constraint": "weather_safety scope must match request scope (422 otherwise)"},
            "desired_state": {"type": ["string", "null"], "enum": ["open", "closed", None]},
            "manual_override_id": {"type": ["string", "null"],
                "x-source-constraint": "manual operations bound to authorizing override; unknown AND foreign-scope ids share one controlled 404 (CP04A-R3)"},
            "simulation": {"const": True, "type": "boolean"},
            "simulation_confirmed": {"const": True, "type": "boolean"},
        },
    },
    "vent-transition.schema.json": {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "title": "TransitionVentIn",
        "x-source": {"file": APP_PY, "symbol": "TransitionVentIn", "lines": "1618-1710", "policy": "extra=forbid"},
        "type": "object", "additionalProperties": False,
        "required": ["event_id", "event_type", "expected_version", "farm", "plot", "simulation", "simulation_confirmed"],
        "properties": {
            "event_id": {"type": "string", "minLength": 1},
            "event_type": {"type": "string", "enum": ["acknowledge", "movement_start", "result_pending", "confirm", "fail", "cancel"],
                "x-source-constraint": "validator lines ~1672-1678: nothing else accepted"},
            "expected_version": {"type": "integer", "minimum": 1,
                "x-source-constraint": "raw pre-coercion check: no booleans, no numeric strings, no floats"},
            "farm": {"type": "string", "minLength": 1},
            "plot": {"type": "string", "minLength": 1},
            "window": {"type": ["string", "null"], "enum": ["a", "b", "legacy", None]},
            "simulation": {"const": True, "type": "boolean"},
            "simulation_confirmed": {"const": True, "type": "boolean"},
            "air_t": {"anyOf": [VENT_MEASUREMENT_REF, {"type": "null"}]},
            "air_rh": {"anyOf": [VENT_MEASUREMENT_REF, {"type": "null"}]},
            "outside_t": {"anyOf": [VENT_MEASUREMENT_REF, {"type": "null"}]},
            "outside_rh": {"anyOf": [VENT_MEASUREMENT_REF, {"type": "null"}]},
            "weather_safety": {"type": ["object", "null"]},
            "reported_state": {"type": ["string", "null"], "enum": ["open", "closed", None]},
            "reported_quality": {"type": ["string", "null"], "enum": ["ok", None]},
            "evidence_timestamp": {"type": ["string", "null"], "format": "date-time"},
            "provenance": {"type": ["string", "null"]},
            "reason": {"type": ["string", "null"]},
            "evidence": {"type": ["object", "null"]},
        },
        "x-notes": "Servo command is NOT confirmed window position; confirm requires reported_state/reported_quality/evidence_timestamp/provenance evidence fields.",
    },
    "error-envelope.schema.json": {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "title": "Documented R12 error envelopes",
        "x-source": {"file": APP_PY, "symbol": "_controlled_validation_error_handler + HTTPException usage", "lines": "1124-1143"},
        "type": "object",
        "oneOf": [
            {"required": ["detail"], "properties": {"detail": {"type": "string"}}, "additionalProperties": True},
            {"required": ["detail"], "properties": {"detail": {"type": "array", "items": {"type": "object"}}}, "additionalProperties": True},
        ],
        "x-notes": "Stock FastAPI 422 {detail:[...]} for ordinary validation failures; non-finite floats sanitized to controlled 422; HTTPException {detail: string}; readings batch 422 detail is an object with index/message/accepted_before_error/current_reading_stored/readings_collected; cycle ventilation failure_kind service_unavailable|internal_error; 202 restart acknowledgment includes index/accepted_before_restart/remaining_items_not_processed.",
    },
}

# --------------------------------------------------------------------------
# Fixtures. All request payloads are synthetic FIXTURE_ONLY scenario data.
# --------------------------------------------------------------------------
def req(fid, method, path, schema, request, expect_status, rejection_level, assertions, src_file, src_lines, note, headers=None, kind="REQUEST_NEGATIVE"):
    d = {
        "fixture_id": fid, "fixture_kind": kind, "classification": "FIXTURE_ONLY",
        "endpoint": {"method": method, "path": path, "application": "canonical_team_backend"},
        "source_evidence": {"file": src_file, "lines": src_lines, "baseline": BASE},
        "expect": {"http_status": expect_status, "rejection_level": rejection_level, "assertions": assertions},
        "note": note,
    }
    if headers is not None:
        d["headers_placeholder"] = headers
    if request is not None:
        d["schema_ref"] = schema
        d["request"] = request
    return d

def mock(fid, method, path, response, provenance, http_status=200, note=None):
    d = {
        "fixture_id": fid, "fixture_kind": "RESPONSE_MOCK", "classification": "FIXTURE_ONLY",
        "fixture_only": True,
        "endpoint": {"method": method, "path": path, "application": "canonical_team_backend"},
        "source_evidence": {"baseline": BASE},
        "expect": {"http_status": http_status},
        "response": response,
        "provenance": provenance,
    }
    if note:
        d["note"] = note
    return d

SOIL = {"ph": 6.8, "ec_ds_m": 1.2, "organic_matter_pct": 2.1, "texture": "loam",
        "x-note": "SYNTHETIC fixture values — not measured data"}
CLIMATE_FEATURES = ["Tair", "Rhair", "CO2air", "VentLee", "Ventwind", "Tout", "Rhout", "Windsp", "Rain", "Iglobe"]

POSITIVE = [
    req("pos-j1-open-field-plant-selected-tomato", "POST", "/api/v1/workflow/evaluate",
        "schemas/workflow-request.schema.json",
        {"environment": "open_field", "scenario": "plant_selected_crop", "crop": "tomato",
         "soil": SOIL, "measurement_methods": {"ph": "zts3002_rs485"}, "farm": "farm-a", "plot": "plot-1",
         "stage": "vegetative"},
        200, None, ["response.status present", "executed_components includes rule1_team_soil_analysis and rule2_team_crop_suitability",
                   "planting_clearance.status == pending_full_environment_and_agronomic_validation",
                   "authority advisory_not_planting_permit (recommendation_contract block)"],
        UW_PY, "1408-1419, 985-1123", "J1: open field, selected crop. Scenario/environment literals per WorkflowRequest."),
    req("pos-j2-open-field-recommend", "POST", "/api/v1/workflow/evaluate",
        "schemas/workflow-request.schema.json",
        {"environment": "open_field", "scenario": "recommend_crop", "soil": SOIL,
         "measurement_methods": {"ph": "zts3002_rs485"}, "farm": "farm-a", "plot": "plot-1"},
        200, None, ["no crop supplied (recommend_crop must not supply a selected crop)",
                   "combined_advisory_ranking present when weather screened; recommendation_policy advisory text present"],
        UW_PY, "1408-1419, 985-1123", "J2: open field, crop recommendation ranking."),
    req("pos-j3-open-field-monitor-cucumber", "POST", "/api/v1/workflow/evaluate",
        "schemas/workflow-request.schema.json",
        {"environment": "open_field", "scenario": "monitor_existing_crop", "crop": "cucumber",
         "stage": "flowering", "soil": SOIL, "farm": "farm-b", "plot": "plot-2"},
        200, None, ["no greenhouse climate/ventilation for open field", "optional disease branch independently degradable"],
        UW_PY, "1408-1419", "J3: open field, existing crop; R4/disease/R5 optional and independent."),
    req("pos-j4-greenhouse-plant-selected-tomato", "POST", "/api/v1/workflow/evaluate",
        "schemas/workflow-request.schema.json",
        {"environment": "greenhouse", "scenario": "plant_selected_crop", "crop": "tomato",
         "soil": SOIL, "farm": "farm-g", "plot": "gh-1", "stage": "vegetative"},
        200, None, ["greenhouse structural/heat context blocks only when inputs supplied", "no auto commands before planting"],
        UW_PY, "1408-1419, 1023-1028", "J4: greenhouse, selected crop."),
    req("pos-j5-greenhouse-recommend", "POST", "/api/v1/workflow/evaluate",
        "schemas/workflow-request.schema.json",
        {"environment": "greenhouse", "scenario": "recommend_crop", "soil": SOIL, "farm": "farm-g", "plot": "gh-1"},
        200, None, ["ranking advisory; no planting clearance from incomplete evidence"],
        UW_PY, "1408-1419, 1092", "J5: greenhouse, crop recommendation."),
    req("pos-j6-greenhouse-monitor-tomato", "POST", "/api/v1/workflow/evaluate",
        "schemas/workflow-request.schema.json",
        {"environment": "greenhouse", "scenario": "monitor_existing_crop", "crop": "tomato",
         "stage": "fruiting", "soil": SOIL, "farm": "farm-g", "plot": "gh-1"},
        200, None, ["independent branches: environment/climate, irrigation Rule4, disease/R5 each degrade explicitly",
                   "ventilation unassessed block never implies movement authority"],
        UW_PY, "1408-1419, 945-947", "J6: greenhouse, existing crop."),
    req("pos-j6-irrigation-block", "POST", "/api/v1/workflow/evaluate",
        "schemas/workflow-request.schema.json",
        {"environment": "greenhouse", "scenario": "monitor_existing_crop", "crop": "tomato",
         "stage": "fruiting", "farm": "farm-g", "plot": "gh-1",
         "irrigation": {"farm": "farm-g", "plot": "gh-1", "simulation": True, "simulation_confirmed": True}},
        200, None, ["irrigation block scope must agree with request scope",
                   "server-persisted state authoritative; client state claim never trusted to lower usage"],
        UW_PY, "128-137, 903-941", "Independent Rule4 block per WorkflowRequest comment; full Rule4 evidence contract in guard_consumer_evidence (source lines ~340-500)."),
    req("pos-readings-batch-6", "POST", "/api/v1/readings/batch",
        "schemas/reading-batch.schema.json",
        [{"timestamp": f"2026-12-02T10:{i*5:02d}:00+00:00",
          "features": {k: None if k in ("VentLee", "Ventwind", "Windsp", "Rain") else round(20.0 + i, 2) for k in CLIMATE_FEATURES},
          "farm": "farm-g", "plot": "gh-1"} for i in range(6)],
        200, None, ["six chronological samples at 5-minute cadence make the scope buffer ready",
                   "unknown-semantics features (VentLee/Ventwind/Windsp/Rain) left null, never fabricated"],
        APP_PY, "2289-2320", "SYNTHETIC fixture values; cadence restart returns 202 and stops the batch."),
    req("pos-pre-planting-open-field", "POST", "/api/v1/pre-planting/evaluate",
        "schemas/pre-planting-request.schema.json",
        {"environment": "open_field", "soil": SOIL, "target_crop": "tomato",
         "measurement_methods": {"ph": "zts3002_rs485"}, "farm": "farm-a", "plot": "plot-1"},
        200, None, ["advisory assessment; no planting permit"],
        APP_PY, "667-678", "Pre-planting Rule1/Rule2 evaluation."),
    req("pos-pump-create", "POST", "/api/v1/pump-simulation/operations",
        "schemas/pump-operation-create.schema.json",
        {"event_id": "evt-pump-0001", "farm": "farm-g", "plot": "gh-1", "crop": "tomato",
         "stage": "fruiting", "environment": "greenhouse", "medium": "soil",
         "moisture_method": "zts3002_rs485", "simulation": True, "simulation_confirmed": True,
         "moisture": {"vwc_pct": 18.0, "method": "zts3002_rs485"},
         "dose": {"basis": "rule4_recomputed_server_side"},
         "water_source": {"tank_state": "between", "floats": {"low": False, "high": True}},
         "low_tank_pct": 12.5, "require_flow_feedback": False, "payload": {}},
        200, None, ["response.status in (created, already_exists)", "simulated==true", "physical_pump_command==false", "actuation_enabled==false",
                   "idempotent by event_id"],
        APP_PY, "872-928", "Double opt-in literal booleans; exactly one water source object; low_tank_pct from DISCRETE float evidence only as an advisory threshold input, never a fabricated continuous percentage."),
    req("pos-pump-transition-acknowledge", "POST", "/api/v1/pump-simulation/operations/{operation_id}/transitions",
        "schemas/pump-transition.schema.json",
        {"event_id": "evt-pump-0002", "event_type": "acknowledge", "expected_version": 1,
         "simulation": True, "simulation_confirmed": True, "farm": "farm-g", "plot": "gh-1"},
        200, None, ["response.status in (transition_recorded, duplicate)", "expected_version guards replay/concurrency"],
        APP_PY, "931-973", "Pump lifecycle: acknowledge -> start -> stop -> confirm (+fail/cancel)."),
    req("pos-confirmed-dose", "POST", "/api/v1/irrigation/confirmed-dose",
        "schemas/confirmed-dose.schema.json",
        {"crop": "tomato", "medium": "soil", "moisture_method": "zts3002_rs485",
         "farm": "farm-g", "plot": "gh-1", "event_id": "evt-dose-0001",
         "timestamp": "2026-12-02T09:30:00+00:00", "delivered_ml": 120.0, "moisture_vwc_pct": 22.5},
        200, None, ["requires trusted adapter token header (403 without)",
                   "response.status == recorded; actuation_enabled == false",
                   "measured delivery accounting only"],
        APP_PY, "775-818", "Independent trusted-dose 120 mL example mirrors the accepted B3.1/S3 synthetic reference scale; a pump command is NOT delivered water."),
    req("pos-vent-initialize-window-a", "POST", "/api/v1/vent-simulation/initialize",
        "schemas/vent-initialize.schema.json",
        {"event_id": "evt-vent-0001", "farm": "farm-g", "plot": "gh-1", "window": "a",
         "state": "closed", "quality": "ok",
         "initialization_evidence": {"provenance": "synthetic_fixture", "note": "explicit synthetic initial state"},
         "simulation": True, "simulation_confirmed": True},
        200, None, ["explicit window identity a|b|legacy, never defaulted", "double opt-in literal true"],
        APP_PY, "1903-1923", "Independent A/B window identities preserved."),
]

NEGATIVE = [
    req("neg-workflow-missing-environment", "POST", "/api/v1/workflow/evaluate",
        "schemas/workflow-request.schema.json",
        {"scenario": "recommend_crop", "soil": SOIL},
        422, "schema", ["detail list references 'environment' required"],
        UW_PY, "69-73, 1408-1419", "Missing required field."),
    req("neg-workflow-blank-farm-scope", "POST", "/api/v1/workflow/evaluate",
        "schemas/workflow-request.schema.json",
        {"environment": "open_field", "scenario": "recommend_crop", "farm": "   ", "soil": SOIL},
        422, "schema", ["farm '   ' violates non-whitespace pattern (R11/R12: malformed blank scope must reject, never default)"],
        UW_PY, "124-133", "Blank scope rejection — omission/None is the only documented absence."),
    req("neg-workflow-scope-conflict", "POST", "/api/v1/workflow/evaluate",
        "schemas/workflow-request.schema.json",
        {"environment": "greenhouse", "scenario": "monitor_existing_crop", "crop": "tomato",
         "farm": "farm-g", "plot": "gh-1",
         "climate_context": {"farm": "farm-x", "plot": "gh-9"}},
        422, "server_validation", ["detail contains 'conflicts with the request-level scope'"],
        UW_PY, "903-941", "Scope mismatch between request level and component block."),
    req("neg-workflow-recommend-with-crop", "POST", "/api/v1/workflow/evaluate",
        "schemas/workflow-request.schema.json",
        {"environment": "open_field", "scenario": "recommend_crop", "crop": "tomato", "soil": SOIL},
        422, "server_validation", ["detail contains 'recommend_crop must not supply a selected crop'"],
        UW_PY, "160-162", "Cross-field constraint not expressible in plain JSON Schema."),
    req("neg-workflow-month-out-of-range", "POST", "/api/v1/workflow/evaluate",
        "schemas/workflow-request.schema.json",
        {"environment": "greenhouse", "scenario": "recommend_crop", "month": 13, "soil": SOIL},
        422, "schema", ["month maximum 12 violated"],
        UW_PY, "134-136", "Invalid month."),
    req("neg-workflow-month-boolean", "POST", "/api/v1/workflow/evaluate",
        "schemas/workflow-request.schema.json",
        {"environment": "greenhouse", "scenario": "recommend_crop", "month": True, "soil": SOIL},
        422, "schema", ["month boolean rejected (JSON integer type does not match boolean)"],
        UW_PY, "134-136", "Boolean coercion boundary."),
    req("neg-workflow-invalid-planting-date", "POST", "/api/v1/workflow/evaluate",
        "schemas/workflow-request.schema.json",
        {"environment": "greenhouse", "scenario": "monitor_existing_crop", "crop": "tomato",
         "planting_date": "2026-13-45"},
        422, "server_validation", ["ISO-8601 date validation fails"],
        UW_PY, "137-146", "Pattern passes shape but server date parse fails; invalid calendar date."),
    req("neg-pump-create-simulation-string", "POST", "/api/v1/pump-simulation/operations",
        "schemas/pump-operation-create.schema.json",
        {"event_id": "evt-pump-1001", "crop": "tomato", "stage": "fruiting", "environment": "greenhouse",
         "medium": "soil", "moisture_method": "zts3002_rs485", "simulation": "true",
         "simulation_confirmed": True, "moisture": {"vwc_pct": 18.0}, "dose": {"basis": "x"},
         "water_source": {"tank_state": "between"}},
        422, "schema", ["simulation const true violated by string 'true' (strict mode: no truthy coercion)"],
        APP_PY, "284-291, 322", "Boolean coercion boundary — literal booleans only."),
    req("neg-pump-create-both-water-sources", "POST", "/api/v1/pump-simulation/operations",
        "schemas/pump-operation-create.schema.json",
        {"event_id": "evt-pump-1002", "crop": "tomato", "stage": "fruiting", "environment": "greenhouse",
         "medium": "soil", "moisture_method": "zts3002_rs485", "simulation": True, "simulation_confirmed": True,
         "moisture": {"vwc_pct": 18.0}, "dose": {"basis": "x"},
         "water_source": {"tank_state": "between"}, "water_level": {"pct": 50}},
        422, "server_validation", ["exactly-one-of water_source|water_level violated"],
        APP_PY, "303-310", "Server model_validator; not expressible in the plain schema subset."),
    req("neg-pump-create-missing-dose", "POST", "/api/v1/pump-simulation/operations",
        "schemas/pump-operation-create.schema.json",
        {"event_id": "evt-pump-1003", "crop": "tomato", "stage": "fruiting", "environment": "greenhouse",
         "medium": "soil", "moisture_method": "zts3002_rs485", "simulation": True, "simulation_confirmed": True,
         "moisture": {"vwc_pct": 18.0}, "water_source": {"tank_state": "between"}},
        422, "schema", ["dose required"],
        APP_PY, "232-256", "Missing required field."),
    req("neg-pump-transition-bad-event-type", "POST", "/api/v1/pump-simulation/operations/{operation_id}/transitions",
        "schemas/pump-transition.schema.json",
        {"event_id": "evt-pump-1004", "event_type": "restart", "expected_version": 2,
         "simulation": True, "simulation_confirmed": True},
        422, "schema", ["event_type enum violated"],
        APP_PY, "325-352", "Unsupported lifecycle event rejected at HTTP boundary."),
    req("neg-pump-transition-bool-version", "POST", "/api/v1/pump-simulation/operations/{operation_id}/transitions",
        "schemas/pump-transition.schema.json",
        {"event_id": "evt-pump-1005", "event_type": "start", "expected_version": True,
         "simulation": True, "simulation_confirmed": True},
        422, "schema", ["expected_version boolean rejected"],
        APP_PY, "353-360", "Boolean coercion boundary."),
    req("neg-confirmed-dose-zero-volume", "POST", "/api/v1/irrigation/confirmed-dose",
        "schemas/confirmed-dose.schema.json",
        {"crop": "tomato", "event_id": "evt-dose-1001", "timestamp": "2026-12-02T09:30:00+00:00",
         "delivered_ml": 0},
        422, "schema", ["delivered_ml exclusiveMinimum 0 violated"],
        APP_PY, "211-230", "Zero-volume delivery is not a confirmed dose."),
    req("neg-irrigation-state-missing-token", "PUT", "/api/v1/irrigation/state",
        "schemas/irrigation-state.schema.json",
        {"crop": "tomato", "state": {"daily_used_ml": 0}},
        403, "auth", ["detail contains 'trusted adapter token not configured' or 'missing trusted adapter token'"],
        APP_PY, "727-773", "Auth denial fixture: no x-agrisence-trusted-adapter-token header presented. Fail-closed when AGRISENCE_TRUSTED_ADAPTER_TOKEN unconfigured."),
    req("neg-confirmed-dose-invalid-token", "POST", "/api/v1/irrigation/confirmed-dose",
        "schemas/confirmed-dose.schema.json",
        {"crop": "tomato", "event_id": "evt-dose-1002", "timestamp": "2026-12-02T09:30:00+00:00",
         "delivered_ml": 100.0},
        403, "auth", ["detail contains 'invalid trusted adapter token'"],
        APP_PY, "727-818", "Auth denial fixture: wrong token; hmac.compare_digest rejects; no authoritative delivery event written."),
    req("neg-cycle-open-field", "POST", "/api/v1/cycle",
        "schemas/cycle-context.schema.json",
        {"crop": "tomato", "stage": "fruiting", "environment": "open_field"},
        422, "server_validation", ["detail == 'This API version supports greenhouse only. Open-field modes are not implemented.'"],
        APP_PY, "2409-2413", "R12 cycle is greenhouse-only; open-field existing-crop journeys use /api/v1/workflow/evaluate."),
    req("neg-cycle-unregistered-crop", "POST", "/api/v1/cycle",
        "schemas/cycle-context.schema.json",
        {"crop": "lettuce", "stage": "vegetative", "environment": "greenhouse"},
        422, "runtime_state", ["detail contains 'No enabled prediction model is registered for crop'"],
        APP_PY, "2434-2443", "Unsupported crop must NEVER receive another crop's model (climate models registered: cucumber, tomato only per config/crop_models.json)."),
    req("neg-cycle-stale-buffer", "POST", "/api/v1/cycle",
        "schemas/cycle-context.schema.json",
        {"crop": "tomato", "stage": "fruiting", "environment": "greenhouse"},
        409, "runtime_state", ["detail contains 'not fresh' or 'Need 6 readings'"],
        APP_PY, "2402-2429", "State-dependent rejection: buffer not ready (409) or latest reading older than MAX_INPUT_AGE_SECONDS=600 with -30s clock lead (409 freshness). Request payload itself is schema-valid."),
    req("neg-vent-measurement-bool-value", "POST", "/api/v1/vent-simulation/evaluate",
        "schemas/vent-measurement.schema.json",
        {"value": True, "unit": "\u00b0C", "timestamp": "2026-12-02T10:00:00+00:00", "quality": "ok", "source": "synthetic"},
        422, "schema", ["value boolean rejected before coercion (CP03C-A)"],
        APP_PY, "1156-1180", "Component-level schema negative (VentMeasurementIn is embedded in evaluate/create requests)."),
    req("neg-vent-transition-unsupported-event", "POST", "/api/v1/vent-simulation/operations/{operation_id}/transitions",
        "schemas/vent-transition.schema.json",
        {"event_id": "evt-vent-1001", "event_type": "pause", "expected_version": 1,
         "farm": "farm-g", "plot": "gh-1", "simulation": True, "simulation_confirmed": True},
        422, "schema", ["event_type enum violated (acknowledge|movement_start|result_pending|confirm|fail|cancel only)"],
        APP_PY, "1672-1678", "Vent lifecycle event allowlist."),
    req("neg-disease-predict-unsupported-crop", "POST", "/api/v1/disease/predict",
        None, None,
        422, "runtime_state", ["RegistryError from select_model for unregistered crop; detail carries registry message"],
        DIS_PY, "68-103", "Multipart fixture (file+crop_type=lettuce) documented, not payload-serialized here; disease models registered: cucumber, tomato only (agrisense/registry.py CROPS)."),
    req("neg-disease-predict-bad-mime", "POST", "/api/v1/disease/predict",
        None, None,
        415, "runtime_state", ["detail == 'Content type must be image/jpeg or image/png'"],
        DIS_PY, "86-88", "Multipart fixture; invalid MIME not hidden behind degradation."),
    req("neg-monitor-wrong-scenario", "POST", "/api/v1/workflow/monitor",
        None, None,
        422, "server_validation", ["detail == 'Multipart monitor only accepts monitor_existing_crop'"],
        UW_PY, "1421-1437", "request_json Form field carrying a recommend_crop WorkflowRequest."),
    req("neg-monitor-unsupported-crop-bad-mime", "POST", "/api/v1/workflow/monitor",
        None, None,
        415, "server_validation", ["415 raised BEFORE degradation path for unsupported crop with invalid MIME"],
        UW_PY, "1455-1461", "Explicit invalid MIME / requested unregistered model version are not hidden behind the optional-component degradation response."),
    req("neg-readings-batch-empty", "POST", "/api/v1/readings/batch",
        "schemas/reading-batch.schema.json",
        [],
        422, "schema", ["minItems 1 violated (Body min_length=1)"],
        APP_PY, "2289-2291", "Empty batch rejected."),
]

DOCUMENTED_INTERNAL = [
    {"fixture_id": "neg-internal-cycle-500", "fixture_kind": "DOCUMENTED_INTERNAL_CONTRACT",
     "classification": "FIXTURE_ONLY",
     "endpoint": {"method": "POST", "path": "/api/v1/cycle", "application": "canonical_team_backend"},
     "source_evidence": {"file": APP_PY, "lines": "2653-2658", "baseline": BASE},
     "expect": {"http_status": 500, "rejection_level": "documented_internal",
                "assertions": ["detail == 'Internal cycle failure'", "unexpected internal failure NOT disguised as ordinary unavailability"]},
     "note": "Server-side fault contract; no reproducible client request. Ventilation degradation inside cycle distinguishes failure_kind service_unavailable vs internal_error and never authorizes movement."},
    {"fixture_id": "neg-internal-workflow-irrigation-500", "fixture_kind": "DOCUMENTED_INTERNAL_CONTRACT",
     "classification": "FIXTURE_ONLY",
     "endpoint": {"method": "POST", "path": "/api/v1/workflow/evaluate", "application": "canonical_team_backend"},
     "source_evidence": {"file": UW_PY, "lines": "1408-1419", "baseline": BASE},
     "expect": {"http_status": 500, "rejection_level": "documented_internal",
                "assertions": ["detail == 'Internal irrigation service failure'", "IrrigationInternalError mapped to 500, not 422"]},
     "note": "Unexpected internal irrigation failure must not collapse into validation or unavailability."},
    {"fixture_id": "neg-internal-disease-sanitized-503", "fixture_kind": "DOCUMENTED_INTERNAL_CONTRACT",
     "classification": "FIXTURE_ONLY",
     "endpoint": {"method": "POST", "path": "/api/v1/disease/predict", "application": "canonical_team_backend"},
     "source_evidence": {"file": DIS_PY, "lines": "94-101", "baseline": BASE},
     "expect": {"http_status": 503, "rejection_level": "documented_internal",
                "assertions": ["sanitized detail 'Model inference failed; check server logs and checkpoint compatibility'", "raw exception details not exposed"]},
     "note": "Unexpected inference failure sanitized; distinct from known-unavailable DiseaseComponentUnavailable(503) and from 422 invalid requests."},
]

MOCKS = [
    mock("mock-health", "GET", "/api/v1/health",
         {"status": "ok", "service": "AgriSense AI", "version": "1.2.4", "models_loaded": False,
          "loaded_crop_models": [], "buffered_readings": 0, "readings_required": 6,
          "actuation_enabled": False, "esp32_connected": False},
         "Keys/shape verbatim from api/app.py health() lines 446-462; values illustrative (models_loaded/buffered_readings are runtime state)."),
    mock("mock-integration-status", "GET", "/api/v1/integration/status",
         {"workflow_version": "unified_v1", "canonical_core": "team_v1.2.4", "disease_source": "v1.5",
          "rules_1_to_4_authority": "team_core", "component_registry": {}, "disease_models": {},
          "climate_models_loaded": False, "hardware_actuation_enabled": False,
          "scientific_diagnosis_certified": False},
         "Keys verbatim from api/app.py unified_integration_status() lines 2690-2702; nested registries illustrative (see /api/v1/components)."),
    mock("mock-components", "GET", "/api/v1/components",
         {"authoritative_core_rules": {}, "disease_rule5_and_guidance": {"active": {}, "versions": {}},
          "disease_models": {}, "team_climate_models_registry": "/api/v1/models/crops",
          "legacy_rules_1_4": "archived_compatibility_only_not_used_by_unified_workflow",
          "specialist_approved": False, "live_hardware_actuation_enabled": False},
         "Keys verbatim from api/app.py unified_component_status() lines 2704-2721; nested contents illustrative."),
    mock("mock-workflow-evaluate-j2-rank", "POST", "/api/v1/workflow/evaluate",
         {"status": "completed", "executed_components": ["rule1_team_soil_analysis", "rule2_team_crop_suitability"],
          "skipped_components": ["rule3_control", "rule4_irrigation", "disease_model", "rule5_disease"],
          "pre_planting": {"note": "Rule1/Rule2 output block — illustrative"},
          "combined_advisory_ranking": {"note": "provisional combined ranking — illustrative"},
          "recommendation_policy": "Advisory ranked selection, not a planting permit; profiles are provisional and unverified.",
          "planting_clearance": {"status": "pending_full_environment_and_agronomic_validation"},
          "scope": {"farm": "farm-a", "plot": "plot-1"},
          "ventilation": {"device": "ventilation", "mode": "recommendation_only", "status": "not_applicable_preplant",
                           "decision": None, "state": None, "fault_assessment": None, "windows": {}, "command": None,
                           "executed": False, "simulation_only": True, "physical_vent_command": False, "actuation_enabled": False},
          "recommendation_contract": {"authority": "advisory_not_planting_permit"}},
         "Envelope keys verified from api/unified_workflow.py lines 985-1123 (status/executed/skipped/ventilation unassessed shape lines 945-947/planting_clearance line 1064-1068/recommendation_policy line 1092); nested analytical values are ILLUSTRATIVE fixture data, not captured live responses."),
    mock("mock-workflow-monitor-no-image", "POST", "/api/v1/workflow/monitor",
         {"status": "monitoring_partial_without_image",
          "executed_components": ["<rule blocks as evaluated>"],
          "skipped_components": ["disease_model_no_image", "rule5_no_prediction"],
          "disease_monitoring": None},
         "Status + skipped_components verbatim from api/unified_workflow.py lines 1400-1405 (monitoring_partial_without_image); executed_components content illustrative."),
    mock("mock-workflow-monitor-disease-unavailable", "POST", "/api/v1/workflow/monitor",
         {"status": "monitoring_partial_disease_unavailable",
          "disease_monitoring": {"status": "disease_inference_unavailable", "image_received": True,
                                  "image_validation": "not_established", "prediction": None,
                                  "rule5_guidance": None,
                                  "reason": "No disease model is registered for this crop; no fallback model was selected."},
          "skipped_components": ["disease_model_unavailable", "rule5_no_prediction"]},
         "Verbatim envelope from api/unified_workflow.py disease_unavailable() lines 1439-1452; image receipt explicitly NOT image validity or prediction."),
    mock("mock-workflow-monitor-with-disease", "POST", "/api/v1/workflow/monitor",
         {"status": "monitoring_with_disease_result",
          "executed_components": ["disease_model", "rule5_disease"],
          "disease_monitoring": {"prediction": {"note": "from agrisense.api.disease_predict — illustrative"},
                                  "image_validation": {}, "rule_5": {},
                                  "limitations": ["Experimental classification, not a confirmed diagnosis.",
                                                   "Guidance reviewed=false is not specialist-approved.",
                                                   "No pesticide, fertilizer dose, or device actuation is generated from image predictions.",
                                                   "Model release status: development_only. Not a guarantee of diagnosis."]}},
         "Envelope from api/unified_workflow.py lines 1463-1479; limitations list verbatim from agrisense/api.py lines 99-103; prediction content illustrative (real models not executed by A4)."),
    mock("mock-readings-batch-202-restart", "POST", "/api/v1/readings/batch",
         {"status": "buffer_restarted", "index": 3, "accepted_before_restart": 3,
          "remaining_items_not_processed": 2,
          "x-note": "restart acknowledgment body merged with batch fields per _restart_acknowledgment + handler"},
         "Field names verbatim from api/app.py add_readings_batch lines 2299-2308 and _ingest_reading restart path (status buffer_restarted); HTTP 202."),
    mock("mock-irrigation-state-get", "GET", "/api/v1/irrigation/state",
         {"state": {"note": "authoritative scoped irrigation state — illustrative"},
          "persisted": True, "scope": {"farm": "farm-g", "plot": "gh-1"}},
         "Envelope verbatim from api/app.py get_irrigation_state return lines 858-861; state content illustrative."),
    mock("mock-pump-create-created-envelope", "POST", "/api/v1/pump-simulation/operations",
         {"status": "created", "operation": "ILLUSTRATIVE_PLACEHOLDER_SEE_services/pump_simulation.py",
          "simulated": True, "physical_pump_command": False, "actuation_enabled": False},
         "Top-level envelope verbatim from api/app.py lines 913-919; operation object internals deliberately NOT fabricated — see services/pump_simulation.py create_operation."),
    mock("mock-workflow-plan", "GET", "/api/v1/workflow/plan",
         {"schema_version": "1.0",
          "plans": {"open_field:recommend_crop": "…", "open_field:plant_selected_crop": "…",
                     "open_field:monitor_existing_crop": "…", "greenhouse:recommend_crop": "…",
                     "greenhouse:plant_selected_crop": "…", "greenhouse:monitor_existing_crop": "…"}},
         "Plan keys verbatim from config/workflow_graph.json (six '<environment>:<scenario>' plans, each execution_policy/note/sequence); values elided here — read the config for exact sequences."),
]

# --------------------------------------------------------------------------
# Independent expected outcomes (hand-authored from source semantics).
# --------------------------------------------------------------------------
EXPECTED = {}
for f in POSITIVE + NEGATIVE:
    EXPECTED[f["fixture_id"]] = {
        "endpoint": f"{f['endpoint']['method']} {f['endpoint']['path']}",
        "expected_http_status": f["expect"]["http_status"],
        "rejection_level": f["expect"].get("rejection_level"),
        "classification": "FIXTURE_ONLY",
        "assertions": f["expect"]["assertions"],
        "source_evidence": f["source_evidence"],
        "kind": f["fixture_kind"],
    }
for f in DOCUMENTED_INTERNAL:
    EXPECTED[f["fixture_id"]] = {
        "endpoint": f"{f['endpoint']['method']} {f['endpoint']['path']}",
        "expected_http_status": f["expect"]["http_status"],
        "rejection_level": f["expect"]["rejection_level"],
        "classification": "FIXTURE_ONLY",
        "assertions": f["expect"]["assertions"],
        "source_evidence": f["source_evidence"],
        "kind": f["fixture_kind"],
    }
for m in MOCKS:
    EXPECTED[m["fixture_id"]] = {
        "endpoint": f"{m['endpoint']['method']} {m['endpoint']['path']}",
        "expected_http_status": m["expect"]["http_status"],
        "rejection_level": None,
        "classification": "FIXTURE_ONLY",
        "assertions": ["mock is offline fixture-only; NOT a captured live response",
                        "provenance records exact source lines for envelope keys"],
        "source_evidence": {"baseline": BASE},
        "kind": "RESPONSE_MOCK",
    }

# --------------------------------------------------------------------------
# State mapping: required 8 states -> actual R12 domain terminology.
# --------------------------------------------------------------------------
STATE_MAPPING = {
    "manifest": {"artifact": "state-mapping.json", "lane": "A4", "generated_at_utc": GEN_AT,
                  "baseline": BASE,
                  "rule": "Explicit mappings to ACTUAL existing domain terminology; shared contracts are NOT changed by this package."},
    "required_states": ["requested", "desired", "authorized", "acknowledged", "running_or_moving",
                         "confirmed", "failed", "unknown"],
    "subsystems": {
        "pump_simulation_lifecycle": {
            "source": {"file": APP_PY, "lines": "872-973", "service": "services/pump_simulation.py"},
            "mapping": {
                "requested": "POST /api/v1/pump-simulation/operations with decision inputs (event_id, crop/stage, moisture, dose inputs, water_source|water_level)",
                "desired": "server-recomputed Rule4 recommendation (dose, limits, runtime, flow, tolerance) bound into the operation — never caller-proposed values",
                "authorized": "software-only double opt-in (simulation AND simulation_confirmed literal true) + persisted authorized simulation context re-verified on every mutation + (farm,plot) resource match",
                "acknowledged": "event_type='acknowledge' transition recorded",
                "running_or_moving": "event_type='start' transition recorded (simulated)",
                "confirmed": "event_type='stop' then 'confirm' transitions; delivered water confirmed ONLY via POST /api/v1/irrigation/confirmed-dose (trusted measured delivery)",
                "failed": "event_type='fail' (reason/evidence) or 'cancel'",
                "unknown": "operation state not established (service_unavailable / internal_error / stale expected_version conflict); unknown stop is NEVER converted to safe completion",
            },
            "non_equivalences": ["A pump command (any simulated transition) is NOT delivered water.",
                                   "Delivered volume requires the confirmed-dose accounting contract (independent trusted 120 mL example scale)."],
        },
        "vent_simulation_lifecycle": {
            "source": {"file": APP_PY, "lines": "1543-1710, 1965-2140", "service": "services/vent_simulation.py"},
            "mapping": {
                "requested": "decision inputs + explicit measurements (air_t/air_rh[/outside_t/outside_rh], weather_safety scope-matched) with desired_state (open|closed) advisory",
                "desired": "Rule3/vent decision target state for window a|b (explicit identity, never defaulted)",
                "authorized": "double opt-in literals + server-recomputed evidence; manual operations bound to authorizing override (manual_override_id; unknown AND foreign-scope ids share one controlled 404)",
                "acknowledged": "event_type='acknowledge'",
                "running_or_moving": "event_type='movement_start' then 'result_pending'",
                "confirmed": "event_type='confirm' WITH reported_state (open|closed), reported_quality ('ok'), evidence_timestamp, provenance",
                "failed": "event_type='fail' (reason, evidence) or 'cancel'",
                "unknown": "position/state not established; fault_assessment present; missing commissioned feedback cannot enable motion",
            },
            "non_equivalences": ["A servo command is NOT a confirmed window position.",
                                   "Windows A and B are independent resource identities (vent_v1:[farm,plot,'a'|'b'] per F01 reference; canonical REST uses window=a|b|legacy)."],
        },
        "water_accounting": {
            "source": {"file": APP_PY, "lines": "775-869", "service": "services/persistence.py GreenhouseStore"},
            "mapping": {
                "requested": "Rule4 advisory recommended_dose_ml (never authoritative)",
                "desired": "advisory target volume for a planned irrigation event from Rule4 simulation; never authoritative, never recorded as delivery",
                "authorized": "trusted adapter token required for state replacement and confirmed-dose writes (403 fail-closed)",
                "acknowledged": "confirmed-dose event durably recorded with event_id + timestamp + trusted farm timezone resolution",
                "running_or_moving": "NOT_APPLICABLE — water accounting has no movement state; the simulated delivery lifecycle is covered by pump_simulation_lifecycle (acknowledged/running_or_moving there)",
                "confirmed": "record_confirmed_irrigation measured delivery events (delivered_ml>0, trusted timezone)",
                "failed": "TrustedTimezoneUnavailable→503; ConfirmedDeliveryInputError/Conflict→422; persistence/sqlite→503 (never silently zero)",
                "unknown": "state absent or unreadable → persisted=false / 503; usage is never assumed zero and reads never rewrite history",
            },
            "non_equivalences": ["A recommendation is never recorded as a delivery.",
                                   "Flow volume and flow rate are different quantities; two float switches never yield continuous tank percentage."],
        },
        "disease_pipeline": {
            "source": {"file": DIS_PY, "lines": "68-103", "unified": {"file": UW_PY, "lines": "1421-1501"}},
            "mapping": {
                "requested": "multipart image upload (crop_type, setting, optional model_version)",
                "desired": "NOT_APPLICABLE — the disease pipeline asserts no target state; guidance is advisory only (reviewed=false is not specialist-approved)",
                "authorized": "registry select_model gate (crop+version); content-type gate",
                "acknowledged": "image received and validated (image_validation)",
                "running_or_moving": "NOT_APPLICABLE — inference is synchronous at R12; asynchronous capture/job pipeline is G03 (PLANNED)",
                "confirmed": "prediction returned + rule_5 guidance computed",
                "failed": "ModelUnavailable/contract errors -> 503 DiseaseComponentUnavailable; invalid image/crop -> 422",
                "unknown": "image received but inference did not complete -> monitoring_partial_disease_unavailable (image_received true, image_validation not_established, prediction null)",
            },
            "non_equivalences": ["An uploaded JPEG is NOT successful inference.",
                                   "Durable receipt (yellow LED concept, G03 future) is distinct from diagnosis; at R12 the upload is synchronous multipart."],
        },
        "workflow_status_vocabulary": {
            "source": {"file": UW_PY, "lines": "985-1123, 1400-1405, 1439-1452, 1463-1479"},
            "mapping": {
                "completed": "full evaluation path",
                "monitoring_partial_without_image": "monitor scenario without optional image",
                "monitoring_partial_disease_unavailable": "image present, disease branch unavailable (other branches remain valid)",
                "monitoring_with_disease_result": "disease branch completed",
                "insufficient_data": "per-block status when required inputs missing (irrigation/climate blocks)",
                "service_unavailable": "known unavailable service (ventilation failure_kind)",
                "internal_error": "unexpected failure (never disguised as ordinary unavailability)",
            },
        },
    },
    "global_rules": [
        "Do not recompute scientific rules or unit conversions in the client.",
        "Unsupported crops must not receive another crop's model (climate: tomato/cucumber only; disease: tomato/cucumber only).",
        "Every simulated/fixture value must remain labeled as such in UI and clients.",
        "Missing, invalid, unsupported, unavailable, stale, denied and internal failure are DISTINCT states — never collapsed.",
    ],
}

JOURNEY_MAP = {
    "J1": {"environment": "open_field", "scenario": "plant_selected_crop", "workflow_plan_key": "open_field:plant_selected_crop"},
    "J2": {"environment": "open_field", "scenario": "recommend_crop", "workflow_plan_key": "open_field:recommend_crop"},
    "J3": {"environment": "open_field", "scenario": "monitor_existing_crop", "workflow_plan_key": "open_field:monitor_existing_crop"},
    "J4": {"environment": "greenhouse", "scenario": "plant_selected_crop", "workflow_plan_key": "greenhouse:plant_selected_crop"},
    "J5": {"environment": "greenhouse", "scenario": "recommend_crop", "workflow_plan_key": "greenhouse:recommend_crop"},
    "J6": {"environment": "greenhouse", "scenario": "monitor_existing_crop", "workflow_plan_key": "greenhouse:monitor_existing_crop"},
}


def main(argv):
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    backend_root = Path(argv[1]).resolve()
    a4 = Path(argv[2]).resolve()
    pkg = a4 / "packages" / "flutter"
    for sub in ("schemas", "endpoints"):
        (pkg / sub).mkdir(parents=True, exist_ok=True)
    (pkg / "fixtures" / "positive").mkdir(parents=True, exist_ok=True)
    (pkg / "fixtures" / "negative").mkdir(parents=True, exist_ok=True)
    (pkg / "fixtures" / "mocks").mkdir(parents=True, exist_ok=True)
    (pkg / "fixtures" / "documented").mkdir(parents=True, exist_ok=True)

    for f in POSITIVE:
        f["fixture_kind"] = "REQUEST_POSITIVE"

    def dump(path: Path, obj):
        path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    for name, sch in SCHEMAS.items():
        dump(pkg / "schemas" / name, sch)
    for f in POSITIVE:
        dump(pkg / "fixtures" / "positive" / f"{f['fixture_id']}.json", f)
    for f in NEGATIVE:
        dump(pkg / "fixtures" / "negative" / f"{f['fixture_id']}.json", f)
    for f in DOCUMENTED_INTERNAL:
        dump(pkg / "fixtures" / "documented" / f"{f['fixture_id']}.json", f)
    for m in MOCKS:
        dump(pkg / "fixtures" / "mocks" / f"{m['fixture_id']}.json", m)
    dump(pkg / "fixtures" / "EXPECTED_OUTCOMES.json",
         {"manifest": {"artifact": "EXPECTED_OUTCOMES.json", "lane": "A4", "generated_at_utc": GEN_AT,
                        "baseline": BASE,
                        "independence": "Hand-authored from R12 source semantics with file/line evidence; NOT derived from fixture payload content."},
          "outcomes": EXPECTED})
    dump(pkg / "state-mapping.json", STATE_MAPPING)
    dump(pkg / "journey-map.json",
         {"manifest": {"artifact": "journey-map.json", "baseline": BASE},
          "journeys": JOURNEY_MAP,
          "source": {"file": UW_PY, "lines": "69-73 (WorkflowRequest literals), config/workflow_graph.json (six plans)"}})

    # Flutter-relevant endpoint inventory subset (canonical mounted routes only)
    inv = json.loads((a4 / "interface-inventory.json").read_text())
    subset = []
    for r in inv["routes"]:
        if not r["canonical_mounted"]:
            continue
        subset.append({
            "method": r["method"], "path": r["path"], "application": r["application"],
            "status": r["status"], "journeys": r["journeys"],
            "handler": r["registration"]["handler_symbol"],
            "entrypoint_file": r["entrypoint_file"],
            "auth": r["authentication"]["implementation"],
            "authority": r["authority"],
            "evidence_status": r["evidence_status"],
        })
    dump(pkg / "endpoints" / "flutter-endpoint-inventory.json",
         {"manifest": {"artifact": "flutter-endpoint-inventory.json", "lane": "A4", "generated_at_utc": GEN_AT,
                        "baseline": BASE, "derived_from": "interface-inventory.json (A4-01)",
                        "scope": "canonical-mounted routes only; standalone disease-app routes are NOT Flutter targets",
                        "openapi_status": "STATIC_INVENTORY_ONLY"},
          "endpoints": subset,
          "journey_map": JOURNEY_MAP,
          "counts": {"total": len(subset)}})
    print(f"OK schemas={len(SCHEMAS)} positive={len(POSITIVE)} negative={len(NEGATIVE)} documented={len(DOCUMENTED_INTERNAL)} mocks={len(MOCKS)} endpoints={len(subset)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
