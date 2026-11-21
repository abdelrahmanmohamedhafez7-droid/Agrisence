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

from datetime import datetime, timezone
from typing import Any as AnyT
from services.weather_provider import resolve_weather
from rules.common import Reading
from services.core_component_registry import invoke
from rules.rule1_soil_analysis import analyze_soil
from services.preplanting_service import evaluate_preplanting
from services.profile_service import ProfileService
from services.workflow_graph import plan_for, WorkflowGraphError
from services.outdoor_weather_screening import screen_outdoor_weather, provisional_combined_ranking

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
    greenhouse_observations: dict[str, Any] | None = None
    stage: str = "vegetative"
    run_climate_cycle: bool = False
    climate_context: dict[str, Any] | None = None
    # Optional registered disease checkpoint for monitoring A/B/preflight tests.
    # Never overrides the active model registry unless explicitly requested.
    disease_model_version: str | None = None
    # Optional explicit external weather source selection. When absent, the
    # fixture provider (deterministic, offline) is used. The `weather` object is
    # injected explicitly and wins over the provider; its provenance is reported.
    weather_source: str | None = None
    weather_region: str | None = None
    # Optional independent Rule 4 (irrigation) block for greenhouse monitoring.
    # Rule 4 does NOT require the climate model or Rule 3; it runs independently
    # when its own inputs are supplied. Never actuates.
    irrigation: dict[str, AnyT] | None = None

    @model_validator(mode="after")
    def validate_scenario(self):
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
        if self.weather_source is not None and self.weather_source not in ("fixture", "http"):
            raise ValueError("weather_source must be 'fixture' or 'http'")
        if self.irrigation is not None:
            if self.scenario != "monitor_existing_crop":
                raise ValueError("Independent irrigation evaluation is available during greenhouse monitoring only")
            if self.environment != "greenhouse":
                raise ValueError("Independent irrigation evaluation is available for greenhouse monitoring only")
            if not isinstance(self.irrigation, dict):
                raise ValueError("irrigation must be an object")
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




def _recommendation_contract(*, environment: str,
                             weather_scored: bool) -> dict[str, AnyT]:
    """One explicit, honest recommendation contract for the pre-planting response.

    Everything is advisory. Nothing here authorizes planting, irrigation or any
    physical actuation. Legacy fields remain present for compatibility but this
    block is the authoritative statement of what the response means.
    """
    return {
        "schema_version": "1.0",
        "authority": "advisory_not_planting_permit",
        "advisory_only": True,
        "final_crop_recommendation": None,
        "no_final_crop_recommendation": True,
        "recommendation_basis": "Rule 2 advisory ranking (soil + weather where a fresh reading was evaluated) plus qualitative outdoor heat/cold stress screen; not a certified crop suitability score",
        "field_semantics": {
            "actual_crop_recommendations": "Rule 2 advisory top-5 crop ranking for this environment (advisory context; never a permit)",
            "ranked_crops": "Rule 2 advisory ranking with per-criterion evidence (advisory; never a permit)",
            "combined_advisory_ranking": "qualitative combined soil+heat/cold view; not a certified score",
            "weather_scored": "true only when a fresh weather reading was evaluated by Rule 2; never implies planting clearance",
            "weather_suitability_scored": "always false: a single qualitative stress screen is never a numerical weather score",
            "no_final_crop_recommendation": "always true: the API never returns a final crop selection",
        },
        "weather_scored": weather_scored,
        "weather_suitability_scored": False,
        "no_final_crop_recommendation": True,
        "note": "Full multi-day weather suitability is NOT evaluated; any weather score is a single-reading advisory screen only",
    }


def _independent_rule4(item: "WorkflowRequest") -> dict[str, AnyT]:
    """Independent Rule 4 evaluation for greenhouse monitoring.

    Runs when the caller supplies an `irrigation` block with its own inputs.
    It does NOT depend on the climate model, climate cycle or Rule 3.
    """
    block = item.irrigation or {}
    now = datetime.now(timezone.utc)
    missing = []
    medium = block.get("medium")
    moisture_method = block.get("moisture_method")
    moisture_in = block.get("moisture")
    water_level_in = block.get("water_level")
    dose = block.get("dose")
    state = block.get("state")
    tank_unit = block.get("tank_unit", "%")
    low_tank_pct = block.get("low_tank_pct", 5.0)
    actual_flow_ml = block.get("actual_flow_ml")
    require_flow_feedback = block.get("require_flow_feedback", False)

    if not isinstance(medium, str) or not medium.strip():
        missing.append("medium")
    if not isinstance(moisture_method, str) or not moisture_method.strip():
        missing.append("moisture_method")
    if not isinstance(dose, dict) or not dose:
        missing.append("dose")
    if not isinstance(state, dict):
        missing.append("state")
    if not isinstance(moisture_in, dict) or not isinstance(moisture_in.get("value"), (int, float)):
        missing.append("moisture")
    if not isinstance(water_level_in, dict) or not isinstance(water_level_in.get("value"), (int, float)):
        missing.append("water_level")
    if missing:
        return {
            "evaluated": False,
            "status": "insufficient_data",
            "missing": missing,
            "reason": "Independent irrigation decision requires its own inputs; none fabricated here",
            "pump_command_sent": False,
        }

    def _reading(raw, name):
        if isinstance(raw, Reading):
            return raw
        ts = raw.get("timestamp")
        try:
            from datetime import datetime as _dt
            ts_parsed = _dt.fromisoformat(ts.replace("Z", "+00:00")) if isinstance(ts, str) else ts
        except ValueError:
            raise ValueError(f"{name}.timestamp must be ISO-8601")
        return Reading(
            value=raw.get("value"), unit=raw.get("unit") or "",
            method=raw.get("method"), timestamp=ts_parsed,
            quality=raw.get("quality", "ok"), source=raw.get("source", "sensor"),
        )

    moisture_reading = _reading(moisture_in, "moisture")
    water_level_reading = _reading(water_level_in, "water_level")
    # Decoding the supplied state: last_dose_time must be timezone-aware.
    decoded_state = dict(state)
    if decoded_state.get("last_dose_time") is not None:
        raw_last = decoded_state["last_dose_time"]
        if isinstance(raw_last, str):
            try:
                decoded_state["last_dose_time"] = datetime.fromisoformat(raw_last.replace("Z", "+00:00"))
            except ValueError as exc:
                raise ValueError("state.last_dose_time must be ISO-8601") from exc
    result = invoke(
        "rule4", item.crop, item.stage, medium, moisture_reading, water_level_reading,
        dose, decoded_state,
        method=moisture_method, now=now, tank_unit=tank_unit,
        low_tank_pct=low_tank_pct, actual_flow_ml=actual_flow_ml,
        require_flow_feedback=bool(require_flow_feedback),
    )
    output = result.to_dict() if hasattr(result, "to_dict") else result
    output["evaluated"] = True
    output["pump_command_sent"] = False
    output["independent_of_climate_model"] = True
    return output


def _result(item: WorkflowRequest) -> dict[str, Any]:
    if item.crop is not None:
        _crop_is_supported(item.crop, item.environment)
    scenario = item.scenario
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
            "weather": "request_payload" if item.weather is not None else "provider",
        },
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
                   "weather":item.weather,
                   "greenhouse_observations": item.greenhouse_observations,
                   "weather_source":item.weather_source,
                   "weather_region":item.weather_region}
        observations_stage = item.greenhouse_observations.get("stage") if isinstance(item.greenhouse_observations, dict) else None
        observations_period = item.greenhouse_observations.get("period") if isinstance(item.greenhouse_observations, dict) else None
        payload["stage"] = observations_stage
        payload["period"] = observations_period
        output = evaluate_preplanting(payload)
        result["pre_planting"] = output
        result["executed_components"] = ["rule1_team_soil_analysis", "rule2_team_crop_suitability"]
        result["skipped_components"] = ["rule3_control", "rule4_irrigation", "disease_model", "rule5_disease"]
        result["weather_assessment"] = output["context"]["weather_assessment"]
        if item.environment == "open_field":
            candidate_crops = [item.crop] if item.crop else [r['crop_id'] for r in output['results']['rule2']['ranked_crops']]
            weather_reading = output.get("context", {}).get("weather_assessment", {})
            screen_payload = item.weather
            if weather_reading.get("read") is not None:
                screen_payload = {"air_temperature_c": weather_reading.get("read")}
            weather_screen_output = screen_outdoor_weather(screen_payload, candidate_crops)
            # Carry the weather provenance honestly into the advisory screen.
            weather_screen_output["weather_provenance"] = weather_reading.get("provenance")
            weather_screen_output["weather_provider_status"] = weather_reading.get("status")
            result["outdoor_weather_risk_screen"] = weather_screen_output
            result["combined_advisory_ranking"] = provisional_combined_ranking(
                output["results"]["rule2"]["ranked_crops"], result["outdoor_weather_risk_screen"])
            # Qualitative stress-screening remains separate and unscientifically
            # uncalibrated; it is NOT a certified soil+weather suitability score.
            result["recommendation_limit"] = "Weather screening is qualitative and not a certified suitability score; Rule2's advisory score does not authorize planting"
        # There are no verified crop-specific outdoor weather criteria in the
        # supplied profiles. Do not treat a partial score as planting clearance.
        result["planting_clearance"] = {
            "authorized": False,
            "status": "pending_full_environment_and_agronomic_validation",
            "reason": "Crop-specific weather/production thresholds are unverified or absent; ranking is advisory only.",
        }
        result["status"] = output["results"]["rule2"]["status"]
        result["weather_scored"] = bool(output.get("weather_scored"))
        result["actual_crop_recommendations"] = output.get("actual_crop_recommendations", [])
        result["recommendation_policy"] = "Advisory ranked selection, not a planting permit; profiles are provisional and unverified."
        # --- weather provenance + sourcing (honest) ---
        weather_assessment = output.get("context", {}).get("weather_assessment", {})
        result["weather_provenance"] = weather_assessment.get("provenance")
        result["weather_provider_status"] = weather_assessment.get("provider")
        result["weather_provider_state"] = weather_assessment.get("status")
        result["weather_provider_reason"] = weather_assessment.get("reason")
        result["data_sources"]["weather"] = (
            "request_payload" if item.weather is not None
            else f"provider:{weather_assessment.get('provider', 'unknown')}"
        )
        # --- recommendation contract: one explicit interpretation of the fields ---
        result["recommendation_contract"] = _recommendation_contract(
            environment=item.environment,
            weather_scored=result["weather_scored"],
        )
        result["weather_suitability_scored"] = False
        result["no_final_crop_recommendation"] = True
        return result

    # == Existing crop. In both environments, soil may be supplied from the
    # 7-in-1 adapter; no reading is fabricated if absent. ==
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

    # External weather: advisory-only provenance for both environments. It is
    # NEVER treated as indoor/greenhouse observation or as planting clearance.
    weather_resolved = resolve_weather(
        item.weather if isinstance(item.weather, dict) else None,
        source=item.weather_source,
        region=item.weather_region,
    )
    result["weather_advisory"] = {
        "status": weather_resolved.get("status"),
        "read": weather_resolved.get("air_temperature_c"),
        "unit": weather_resolved.get("unit"),
        "source": weather_resolved.get("source"),
        "provider": weather_resolved.get("provider"),
        "fetched_at": weather_resolved.get("fetched_at"),
        "freshness_seconds": weather_resolved.get("freshness_s"),
        "provenance": weather_resolved.get("provenance"),
        "role": "advisory_external_not_planting_clearance",
        "reason": weather_resolved.get("reason"),
    }
    result["data_sources"]["weather"] = (
        "request_payload" if item.weather is not None
        else f"provider:{weather_resolved.get('provider', 'unknown')}"
    )

    if item.environment == "open_field":
        result["environment_monitoring"] = {
            "status": "weather_context_only_not_scored",
            "weather_received": item.weather is not None,
            "reason": "Monitoring does not re-score crop suitability; the weather advisory is informational only. Use the pre-planting workflow for suitability advisory.",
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
            result["skipped_components"].extend(["climate_model_missing_history", "rule3"])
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
        result["environment_monitoring"] = {
            "status":"climate_cycle_not_requested",
            "instructions":"Submit 6 valid five-minute readings using /api/v1/readings before requesting run_climate_cycle",
        }
        result["skipped_components"].extend(["climate_model", "rule3"])

    # --- independent Rule 4 evaluation (when its own inputs are supplied) ---
    if item.environment == "greenhouse":
        if item.irrigation is None:
            # Independent Rule 4 was not requested. This is NOT a climate-model gate.
            if "rule4_irrigation_not_requested" not in result.get("skipped_components", []):
                result["skipped_components"].append("rule4_irrigation_not_requested")
            result["rule4_independent"] = {"evaluated": False, "status": "not_requested",
                                           "reason": "No independent irrigation block was supplied; Rule 4 is independent of the climate model and Rule 3",
                                           "independent_of_climate_model": True,
                                           "pump_command_sent": False}
        else:
            try:
                rule4_out = _independent_rule4(item)
            except ValueError as exc:
                rule4_out = {"evaluated": False, "status": "insufficient_data",
                             "reason": str(exc), "pump_command_sent": False,
                             "independent_of_climate_model": True}
            result["rule4_independent"] = rule4_out
            if rule4_out.get("evaluated"):
                if "rule4_team_irrigation" not in result["executed_components"]:
                    result["executed_components"].append("rule4_team_irrigation")
            else:
                result["skipped_components"].append("rule4_irrigation_insufficient_inputs")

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
    if "disease_model_no_image" not in result["skipped_components"]:
        result["skipped_components"].extend(["disease_model_no_image", "rule5_no_prediction"])
    result["status"] = "monitoring_partial_without_image"
    return result


@router.post("/evaluate")
def evaluate_workflow(payload: WorkflowRequest):
    """Six scenario groups; 10 concrete crop/environment acceptance cases."""
    try:
        return _result(payload)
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
        return response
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
    return response
