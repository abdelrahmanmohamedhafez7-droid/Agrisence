"""Orchestrates the pre-planting workflow without ML inference or actuators."""
from __future__ import annotations
from pathlib import Path
from services.core_component_registry import invoke

def analyze_soil(*args, **kwargs):
    return invoke("rule1", *args, **kwargs)

def evaluate_crops(*args, **kwargs):
    return invoke("rule2", *args, **kwargs)
from rules.profile_validator import validate_profile_file
from rules.backend_adapter import _load_profile_data
from rules.greenhouse_observations import OBSERVATION_BOUNDS, validate_observation_payload


def _validate_greenhouse_selectors(observations: dict, profile_data: dict,
                                   target_crop: str | None) -> None:
    """Validate provided selectors against enabled greenhouse profiles.

    Missing selectors remain allowed for a partial assessment. Do not assume
    every configured crop supports the same stage/period vocabulary.
    """
    profiles = profile_data.get("crops", {})
    if target_crop is not None:
        profiles = {target_crop: profiles[target_crop]} if target_crop in profiles else {}
    stage_options = set()
    period_options = set()
    for crop in profiles.values():
        if crop.get("metadata", {}).get("enabled", True) is not True:
            continue
        if "greenhouse" not in crop.get("supported_environments", []):
            continue
        requirements = crop.get("environments", {}).get("greenhouse", {}).get("environmental_requirements", {})
        stages = requirements.get("air", {})
        if not isinstance(stages, dict):
            continue
        stage_options.update(stages)
        for period_map in stages.values():
            if isinstance(period_map, dict):
                period_options.update(period_map)
    stage, period = observations.get("stage"), observations.get("period")
    if stage is not None and (not isinstance(stage, str) or
                              not stage.strip() or (stage_options and stage not in stage_options)):
        raise ValueError(f"Unknown greenhouse stage {stage!r}; accepted stages: {sorted(stage_options)}")
    if period is not None and (not isinstance(period, str) or
                               not period.strip() or (period_options and period not in period_options)):
        raise ValueError(f"Unknown greenhouse period {period!r}; accepted periods: {sorted(period_options)}")



def evaluate_preplanting(payload: dict, profile_file: str | Path | None = None) -> dict:
    environment = payload.get("environment")
    if environment not in {"open_field", "greenhouse"}:
        raise ValueError("environment must be 'open_field' or 'greenhouse'")
    soil_payload = payload.get("soil")
    if not isinstance(soil_payload, dict):
        raise ValueError("soil object is required")
    soil_payload = {**soil_payload, "environment": environment,
                    "soil_type": payload.get("soil_type", soil_payload.get("soil_type")),
                    "growing_medium": payload.get("growing_medium", soil_payload.get("growing_medium"))}
    medium = soil_payload.get("growing_medium")
    if medium is not None and (not isinstance(medium, str) or not medium.strip()):
        raise ValueError("growing_medium must be a non-empty string when provided")
    soil_type = soil_payload.get("soil_type")
    if soil_type is not None and (not isinstance(soil_type, str) or not soil_type.strip()):
        raise ValueError("soil_type must be a non-empty string when provided")
    soil_result = analyze_soil(soil_payload)
    path = profile_file or Path(__file__).resolve().parents[1] / "config" / "profiles_dynamic_draft.json"
    validation = validate_profile_file(path)
    if not validation.get("valid"):
        raise ValueError(f"Crop profiles failed validation: {validation.get('errors', [])}")
    profile_data = _load_profile_data(path)
    # Validate the medium against declared crop/environment capabilities. Soil
    # texture remains descriptive because this profile schema has no controlled
    # soil-texture vocabulary or calibrated texture-specific thresholds.
    if medium is not None:
        enabled_media = set()
        for crop in profile_data.get("crops", {}).values():
            if crop.get("metadata", {}).get("enabled", True) is not True:
                continue
            env_profile = crop.get("environments", {}).get(environment, {})
            enabled_media.update(env_profile.get("allowed_media", []))
        if medium not in enabled_media:
            raise ValueError(f"Unknown or unsupported growing_medium '{medium}' for {environment}; accepted values: {sorted(enabled_media)}")
    observations = payload.get("greenhouse_observations")
    if environment == "greenhouse" and observations is not None:
        if not isinstance(observations, dict):
            raise ValueError("greenhouse_observations must be an object")
        unknown = set(observations) - set(OBSERVATION_BOUNDS) - {"stage", "period"}
        if unknown:
            raise ValueError(f"Unknown greenhouse observation fields: {sorted(unknown)}")
        validate_observation_payload(observations)
        _validate_greenhouse_selectors(observations, profile_data, payload.get("target_crop"))
    observations = payload.get("greenhouse_observations")
    rule2 = evaluate_crops(profile_data, environment=environment, soil_result=soil_result,
                           target_crop=payload.get("target_crop"),
                           measurement_methods=payload.get("measurement_methods"),
                           environmental_observations=observations if environment == "greenhouse" else None,
                           weather=payload.get("weather") if environment == "open_field" else None,
                           stage=payload.get("stage") or (observations.get("stage") if isinstance(observations, dict) else None),
                           period=payload.get("period") or (observations.get("period") if isinstance(observations, dict) else None))
    actual_crop_recommendations = rule2.get("actual_crop_recommendations", [])
    # Rule 3/4 are intentionally observation-only/not invoked here. This prevents
    # accidental irrigation/actuator decisions in the pre-planting workflow.
    return {
        "api_version": "1.0",
        "workflow": "pre_planting",
        "environment": environment,
        "results": {"rule1": soil_result, "rule2": rule2,
                    "rule3": {"observation_only": True, "evaluated": False,
                              "observations_received": bool(payload.get("greenhouse_observations")) if environment == "greenhouse" else False,
                              "reason": "Rule 3 monitoring/control is not executed during pre-planting; greenhouse observations, when supplied, are evaluated as Rule 2 suitability criteria."},
                    "rule4": {"observation_only": True, "evaluated": False,
                              "moisture_context_received": bool(soil_result.get("readings", {}).get("soil_moisture")) if environment == "greenhouse" else False,
                              "reason": "Rule 4 irrigation decisions and pump control are not executed during pre-planting; root-zone moisture is context only."}},
        "context": {"soil_type": soil_payload.get("soil_type"),
                    "growing_medium": soil_payload.get("growing_medium"),
                    "target_crop": payload.get("target_crop"),
                    "weather": payload.get("weather"),
                    "greenhouse_observations": payload.get("greenhouse_observations") if environment == "greenhouse" else None,
                    "observation_policy": "Only greenhouse observations with explicit crop profile requirements are scored. External weather temperature is scored against crop-specific optimal/stress bands (open field); greenhouse internal readings remain authoritative.",
                    "weather_assessment": {
                        "status": "evaluated_open_field" if environment == "open_field" else "advisory_greenhouse_not_internal",
                        "received": payload.get("weather") is not None,
                        "scored": environment == "open_field" and payload.get("weather") is not None,
                        "reason": "Open-field weather temperature is evaluated against crop-specific optimal/stress bands. Greenhouse internal readings remain authoritative for the internal environment; external weather is advisory."}},
        "actual_crop_recommendations": actual_crop_recommendations,
        "weather_scored": environment == "open_field" and payload.get("weather") is not None,
        "profile_validation": validation,
        "safety": {"ml_inference_performed": False, "pump_command_sent": False,
                   "actuator_execution_performed": False,
                   "note": "Pre-planting is an advisory path; it does not invoke Rule 4 control, model inference, or hardware."},
    }
