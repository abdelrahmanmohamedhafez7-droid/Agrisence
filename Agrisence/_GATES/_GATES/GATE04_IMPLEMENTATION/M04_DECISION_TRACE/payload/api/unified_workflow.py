"""Unified scenario routing built on the team's V1.2.4 core and the disease V1.5 package.

No device operations. Pre-planting uses the team's Rule 1/2. Existing-crop
monitoring runs the greenhouse Rule 3/4 climate cycle only when opted in and
six valid readings are buffered. Disease inference occurs only with an uploaded
leaf image. This module never interprets weather without configured thresholds.
"""
from __future__ import annotations

import json
from typing import Any, Literal

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field, model_validator

from rules.rule1_soil_analysis import analyze_soil
from services.preplanting_service import evaluate_preplanting
from services.profile_service import ProfileService
from services.workflow_graph import plan_for, WorkflowGraphError
from services.outdoor_weather_screening import screen_outdoor_weather, provisional_combined_ranking
from services.weather_context import weather_service
from services.decision_fusion import with_decision_summary

router = APIRouter(prefix="/api/v1/workflow", tags=["Unified Workflow"])


class WorkflowRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    environment: Literal["open_field", "greenhouse"]
    scenario: Literal["recommend_crop", "plant_selected_crop", "monitor_existing_crop"]
    crop: str | None = None
    soil: dict[str, Any] | None = None
    soil_type: str | None = None
    growing_medium: str | None = None
    measurement_methods: dict[str, str] = Field(default_factory=dict)
    weather: dict[str, Any] | None = None
    latitude: float | None = None
    longitude: float | None = None
    greenhouse_observations: dict[str, Any] | None = None
    stage: str = "vegetative"
    run_climate_cycle: bool = False
    climate_context: dict[str, Any] | None = None
    # Optional registered disease checkpoint for monitoring A/B/preflight tests.
    # Never overrides the active model registry unless explicitly requested.
    disease_model_version: str | None = None

    @model_validator(mode="after")
    def validate_scenario(self):
        # Coordinates are optional for legacy v1 clients, but must be a valid pair
        # when the user requests automatic external weather retrieval.
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be supplied together")
        if self.latitude is not None:
            from math import isfinite
            if (not isfinite(self.latitude) or not isfinite(self.longitude)
                or not -90 <= self.latitude <= 90 or not -180 <= self.longitude <= 180):
                raise ValueError("latitude/longitude outside geographic bounds")
        if self.scenario == "recommend_crop":
            if self.crop is not None:
                raise ValueError("recommend_crop must not supply a selected crop")
        elif not isinstance(self.crop,str) or not self.crop.strip():
            raise ValueError("A crop is required for the selected/monitoring scenarios")
        if self.scenario != "monitor_existing_crop" and self.soil is None:
            raise ValueError("A soil object is required for pre-planting scenarios")
        if self.environment == "open_field" and self.greenhouse_observations is not None:
            raise ValueError("Greenhouse observations cannot be used in open_field")
        if self.environment != "greenhouse" and self.run_climate_cycle:
            raise ValueError("Climate greenhouse cycle cannot run in open_field")
        if self.scenario != "monitor_existing_crop" and self.run_climate_cycle:
            raise ValueError("Climate/irrigation control cannot run during pre-planting")
        if self.disease_model_version is not None:
            if self.scenario != "monitor_existing_crop":
                raise ValueError("Disease model version is available for monitoring only")
            if not self.disease_model_version.strip():
                raise ValueError("disease_model_version cannot be blank")
        return self


def _crop_is_supported(crop: str, environment: str):
    # Profiles are authoritative: a disabled/deleted crop cannot silently use an
    # installed disease checkpoint or an older hard-coded crop dictionary.
    try:
        profile = ProfileService().get_crop(crop)
    except KeyError as exc:
        raise ValueError(f"Unknown crop {crop!r}") from exc
    if profile.get("metadata", {}).get("enabled") is not True:
        raise ValueError(f"Crop {crop!r} is disabled")
    if environment not in profile.get("supported_environments", []):
        raise ValueError(f"Crop {crop!r} is not enabled for {environment}")


def _result(item: WorkflowRequest) -> dict[str, Any]:
    if item.crop is not None:
        _crop_is_supported(item.crop, item.environment)
    scenario = item.scenario
    weather_context = weather_service.resolve(item.latitude, item.longitude, item.weather)
    effective_weather = weather_context.get("weather")
    declared_plan = plan_for(item.environment, scenario)
    result: dict[str, Any] = {
        "workflow_version": "unified_v1",
        "scenario_id": f"{item.environment}:{scenario}:{item.crop or 'discovery'}",
        "environment": item.environment,
        "scenario": scenario,
        "declared_execution_plan": declared_plan,
        "crop": item.crop,
        "data_sources": {
            "soil": "request_payload_unverified" if item.soil is not None else "missing",
            "weather": weather_context["status"],
        },
        "weather_context": weather_context,
        "safety": {"actuator_execution_performed": False, "pump_command_sent": False,
                   "automatic_treatment": False, "hardware_connected": False},
        "executed_components": [],
        "skipped_components": [],
    }
    if scenario in ("recommend_crop", "plant_selected_crop"):
        payload = {"environment":item.environment, "soil": item.soil,
                   "target_crop":item.crop, "soil_type":item.soil_type,
                   "growing_medium":item.growing_medium,
                   "measurement_methods":item.measurement_methods,
                   "weather":effective_weather,
                   "greenhouse_observations": item.greenhouse_observations}
        output = evaluate_preplanting(payload)
        result["pre_planting"] = output
        result["executed_components"] = ["rule1_team_soil_analysis", "rule2_team_crop_suitability"]
        result["skipped_components"] = ["rule3_control", "rule4_irrigation", "disease_model", "rule5_disease"]
        result["weather_assessment"] = output["context"]["weather_assessment"]
        if item.environment == "open_field":
            candidate_crops = [item.crop] if item.crop else [r['crop_id'] for r in output['results']['rule2']['ranked_crops']]
            result["outdoor_weather_risk_screen"] = screen_outdoor_weather(effective_weather, candidate_crops)
            result["combined_advisory_ranking"] = provisional_combined_ranking(
                output["results"]["rule2"]["ranked_crops"], result["outdoor_weather_risk_screen"])
            # The team's soil-only rank is preserved, not rebranded as an
            # integrated soil+weather score. Adding unverified weather points
            # would create false precision and unsafe planting clearance.
            result["recommendation_limit"] = "Team Rule2 score is not a verified combined soil-and-weather suitability score"
        # There are no verified crop-specific outdoor weather criteria in the
        # supplied profiles. Do not treat a partial score as planting clearance.
        result["planting_clearance"] = {
            "authorized": False,
            "status": "pending_full_environment_and_agronomic_validation",
            "reason": "Crop-specific weather/production thresholds are unverified or absent; ranking is advisory only.",
        }
        result["status"] = output["results"]["rule2"]["status"]
        result["weather_scored"] = False
        return result

    # Existing crop. In both environments, soil may be supplied from the
    # future 7-in-1 adapter; no reading is fabricated if absent.
    result["executed_components"] = []
    if item.soil is not None:
        payload = dict(item.soil)
        payload.update(environment=item.environment,
                       soil_type=item.soil_type or payload.get("soil_type"),
                       growing_medium=item.growing_medium or payload.get("growing_medium"))
        result["soil_monitoring"] = analyze_soil(payload)
        result["executed_components"].append("rule1_team_soil_analysis")
    else:
        result["soil_monitoring"] = {"status":"awaiting_7in1_soil_sensor_data"}
        result["skipped_components"].append("rule1_missing_soil_data")
    if item.environment == "open_field":
        result["environment_monitoring"] = {
            "status": "weather_context_only_not_scored",
            "weather_received": effective_weather is not None,
            "reason": "No verified crop-specific outdoor weather limits were supplied",
        }
        result["skipped_components"].extend(["greenhouse_climate_model", "rule3_greenhouse", "rule4_irrigation"])
    elif item.run_climate_cycle:
        from api import app as api_module
        from api.app import CycleContext
        if not api_module.buffer.is_ready():
            result["environment_monitoring"] = {
                "status":"awaiting_six_cadenced_readings",
                "received":len(api_module.buffer),
                "required":api_module.REQUIRED_READINGS,
                "prediction_performed":False,
            }
            result["skipped_components"].extend(["climate_model_missing_history", "rule3", "rule4"])
        else:
            context = {"crop":item.crop, "stage":item.stage,"environment":"greenhouse"}
            context.update(item.climate_context or {})
            if context.get("crop") != item.crop or context.get("environment") != "greenhouse":
                raise ValueError("climate_context cannot override selected crop/environment")
            cycle = api_module.run_cycle(CycleContext.model_validate(context))
            result["environment_monitoring"] = cycle
            result["executed_components"].extend(["team_climate_model", "rule3_team_greenhouse"])
            if context.get("irrigation") is not None:
                result["executed_components"].append("rule4_team_irrigation")
            else:
                result["skipped_components"].append("rule4_irrigation_not_requested")
    else:
        result["environment_monitoring"] = {
            "status":"climate_cycle_not_requested",
            "instructions":"Submit 6 valid five-minute readings using /api/v1/readings before requesting run_climate_cycle",
        }
        result["skipped_components"].extend(["climate_model", "rule3", "rule4"])
    # Monitoring climate inference consumes the 6-sample validated /readings
    # buffer. Optional one-off pre-planting observations are NOT a substitute;
    # report them explicitly rather than silently ignoring a submitted input.
    if item.environment == "greenhouse" and item.greenhouse_observations is not None:
        result["supplementary_observations"] = {
            "status": "received_not_used_for_monitoring_decisions",
            "fields_received": sorted(item.greenhouse_observations),
            "reason": "Submit six 5-minute readings through /api/v1/readings for the greenhouse climate model. The greenhouse_observations field is for pre-planting Rule 2 suitability, not Rule 3/4 monitoring.",
        }
    result["disease_monitoring"] = {
        "status": "awaiting_leaf_image",
        "image_endpoint": "/api/v1/disease/predict",
        "combined_monitor_endpoint": "/api/v1/workflow/monitor",
    }
    if item.disease_model_version is not None:
        result["disease_monitoring"]["requested_model_version"] = item.disease_model_version
    result["skipped_components"].extend(["disease_model_no_image", "rule5_no_prediction"])
    result["status"] = "monitoring_partial_without_image"
    return result


@router.post("/evaluate")
def evaluate_workflow(payload: WorkflowRequest):
    """Six scenario groups; 10 concrete crop/environment acceptance cases."""
    try:
        return with_decision_summary(_result(payload))
    except HTTPException:
        raise
    except (ValueError,WorkflowGraphError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc


@router.post("/monitor")
async def monitor_with_optional_image(
    request_json: str = Form(...),
    file: UploadFile | None = File(None),
):
    """Single monitoring response with optional real disease-model inference.

    request_json must match WorkflowRequest with monitor_existing_crop scenario.
    Calls the existing V1.5 disease endpoint function rather than re-implementing
    preprocessing, confidence gates, guidance mapping or model version selection.
    """
    try:
        data = json.loads(request_json)
        payload = WorkflowRequest.model_validate(data)
        if payload.scenario != "monitor_existing_crop":
            raise ValueError("Multipart monitor only accepts monitor_existing_crop")
        response = _result(payload)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    if file is None:
        return with_decision_summary(response)
    from agrisense.api import disease_predict
    result = await disease_predict(file=file, crop_type=payload.crop,
                                   stage=payload.stage, setting=payload.environment,
                                   model_version=payload.disease_model_version)
    response["disease_monitoring"] = result
    response["executed_components"].extend(["disease_model", "rule5_disease"])
    response["skipped_components"] = [x for x in response["skipped_components"]
                                       if x not in ("disease_model_no_image", "rule5_no_prediction")]
    response["status"] = "monitoring_with_disease_result"
    # Rule 5 may request an environmental review for a humidity-associated
    # disease. This is a one-way, non-actuating advisory handoff: it must never
    # inject a new Rule 3/4 device command or treat one RH reading as proof.
    rule5_details = result.get("rule_5", {}).get("details", {})
    note = rule5_details.get("note")
    if isinstance(note, dict) and note.get("advisory_only") is True and note.get("to_decision_engine"):
        climate = response.get("environment_monitoring", {})
        response["disease_environment_advisory"] = {
            "signal": note["to_decision_engine"],
            "status": "advisory_review_only",
            "environment_status": climate.get("status", "unavailable"),
            "source": "unconfirmed_disease_image_hypothesis",
            "single_rh_reading_is_not_diagnostic": True,
            "actuator_request_generated": False,
            "requires_independent_sensor_and_agronomic_review": True,
        }
    return with_decision_summary(response)
