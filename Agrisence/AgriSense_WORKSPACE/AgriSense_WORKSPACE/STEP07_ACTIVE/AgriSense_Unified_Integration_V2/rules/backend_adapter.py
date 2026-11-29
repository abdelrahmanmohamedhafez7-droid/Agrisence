"""AgriSense AI V1 backend adapter.

JSON request -> greenhouse Rule 3 and optional Rule 4 -> JSON response.

Decision-layer only: this module never sends hardware commands and does not
persist irrigation state. Future Rule 1/Rule 2 handlers can be added without
changing the V1 greenhouse contract.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .common import (
    Reading,
    Result,
    check_reading,
    validate_result,
    RESULT_SCHEMA_VERSION,
)
from services.core_component_registry import invoke
from preprocessing.feature_compatibility import (guard_consumer_evidence, legacy_consumer_disposition,
    separate_optional_rule1_nutrients, separate_optional_s1_evidence, s1_unavailable_summary)

def assess_greenhouse(*args, **kwargs):
    # Resolve only the active, digest-verified trusted component. Inspecting
    # its real signature does not invoke it; the same verified callable is
    # called only after binding and compatibility checks have succeeded.
    from inspect import signature, Parameter
    from services.core_component_registry import selected, _load_callable, _validate_result, CoreComponentError
    key, entry = selected("rule3")
    fn = _load_callable("rule3", key, entry)
    sig = signature(fn)
    if any(p.kind in (Parameter.VAR_POSITIONAL, Parameter.VAR_KEYWORD) for p in sig.parameters.values()):
        raise CoreComponentError("Rule3 compatibility requires an explicit registered signature")
    sig.bind_partial(*args, **kwargs)  # duplicate and unsupported arguments fail before invocation
    guard_consumer_evidence("rule3", *args, _rule3_signature=sig, **kwargs)
    return _validate_result("rule3", fn(*args, **kwargs))

def analyze_soil(*args, **kwargs):
    guard_consumer_evidence("rule1", *args, **kwargs)
    return invoke("rule1", *args, **kwargs)
from .light_conversion import convert_lux_series_to_ppfd

def greenhouse_irrigation_decision(*args, **kwargs):
    from inspect import signature, Parameter
    from services.core_component_registry import selected, _load_callable, _validate_result, CoreComponentError
    key, entry = selected("rule4")
    fn = _load_callable("rule4", key, entry)
    sig = signature(fn)
    if any(p.kind in (Parameter.VAR_POSITIONAL, Parameter.VAR_KEYWORD) for p in sig.parameters.values()):
        raise CoreComponentError("Rule4 compatibility requires an explicit registered signature")
    sig.bind_partial(*args, **kwargs)
    guard_consumer_evidence("rule4", *args, _rule4_signature=sig, **kwargs)
    return _validate_result("rule4", fn(*args, **kwargs))
from .profile_validator import validate_profile_file

API_VERSION = "1.0"
DEFAULT_PROFILE = "profiles_dynamic_draft.json"


def _dt(value: Any, field: str) -> datetime:
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str):
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(
                f"{field} must be an ISO-8601 datetime"
            ) from exc
    else:
        raise ValueError(f"{field} must be an ISO-8601 datetime")

    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError(f"{field} must include a timezone offset")

    return dt


def _require_object(value: Any, field: str) -> dict:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError(f"{field} must be a JSON object")
    return value


def _resolve_profile_path(path: str | Path) -> Path:
    candidate = Path(path).expanduser()

    if candidate.is_absolute():
        return candidate

    rules_dir = Path(__file__).resolve().parent
    project_root = rules_dir.parent

    candidates = (
        Path.cwd() / candidate,
        project_root / candidate,
        project_root / "config" / candidate,
        rules_dir / candidate,
    )

    for item in candidates:
        if item.is_file():
            return item

    return project_root / "config" / candidate


def _load_profile_data(path: str | Path) -> dict:
    resolved = _resolve_profile_path(path)

    try:
        with resolved.open("r", encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(
            f"Unable to load profiles file '{resolved}': {exc}"
        ) from exc

    if not isinstance(data, dict):
        raise ValueError("Profiles root must be a JSON object")

    return data


def _validate_greenhouse_context(
    profile_data: dict,
    crop_name: str,
    environment: str,
    stage: str,
) -> None:
    """Reject unknown/disabled crops and unsupported environment/stage."""

    crops = profile_data.get("crops", {})
    crop = crops.get(crop_name) if isinstance(crops, dict) else None

    if not isinstance(crop, dict):
        raise ValueError(f"Unknown crop '{crop_name}' in profiles")

    metadata = crop.get("metadata")

    if not isinstance(metadata, dict):
        raise ValueError(
            f"Crop '{crop_name}' has an invalid metadata profile"
        )

    if metadata.get("enabled", True) is not True:
        raise ValueError(f"Crop '{crop_name}' is disabled in profiles")

    supported = crop.get("supported_environments")

    if not isinstance(supported, list) or environment not in supported:
        raise ValueError(
            f"Crop '{crop_name}' does not support environment '{environment}'"
        )

    environments = crop.get("environments")

    env_profile = (
        environments.get(environment)
        if isinstance(environments, dict)
        else None
    )

    if not isinstance(env_profile, dict):
        raise ValueError(
            f"Crop '{crop_name}' has no profile for environment '{environment}'"
        )

    requirements = env_profile.get("environmental_requirements", {})
    air = (
        requirements.get("air", {})
        if isinstance(requirements, dict)
        else {}
    )

    if not isinstance(air, dict) or stage not in air:
        raise ValueError(
            f"Unknown growth stage '{stage}' for crop '{crop_name}' "
            f"in environment '{environment}'"
        )


def _validate_sensor_reading(
    reading: Reading,
    field: str,
    now: datetime | None = None,
) -> Reading:
    """Validate basic reading data and reject future timestamps."""

    valid, reason = check_reading(reading)

    if not valid:
        raise ValueError(f"{field}: {reason}")

    if reading.timestamp is not None:
        reading_time = _dt(
            reading.timestamp,
            f"{field}.timestamp",
        )

        reference_time = now or datetime.now(timezone.utc)

        age_seconds = (
            reference_time.astimezone(timezone.utc)
            - reading_time.astimezone(timezone.utc)
        ).total_seconds()

        if age_seconds < -5:
            raise ValueError(
                f"{field}: reading timestamp is in the future"
            )

    return reading


def _reading(
    payload: dict,
    name: str,
    now: datetime | None = None,
) -> Reading | None:
    raw = payload.get(name)

    if raw is None:
        return None

    if isinstance(raw, Reading):
        return _validate_sensor_reading(
            raw, f"readings.{name}", now
        )

    if not isinstance(raw, dict):
        raise ValueError(f"readings.{name} must be an object")

    timestamp = raw.get("timestamp")

    reading = Reading(
        value=raw.get("value"),
        unit=raw.get("unit", ""),
        method=raw.get("method"),
        timestamp=(
            _dt(timestamp, f"readings.{name}.timestamp")
            if timestamp is not None
            else None
        ),
        quality=raw.get("quality", "ok"),
        source=raw.get("source", "sensor"),
    )

    return _validate_sensor_reading(
        reading, f"readings.{name}", now
    )


def _ppfd_series(
    items: Any,
    now: datetime | None = None,
) -> list[tuple[datetime, Reading]]:
    if items is None:
        return []

    if not isinstance(items, list):
        raise ValueError("readings.ppfd_series must be a list")

    parsed = []

    for index, item in enumerate(items):
        field = f"readings.ppfd_series[{index}]"

        if not isinstance(item, dict):
            raise ValueError(f"{field} must be an object")

        if "timestamp" not in item:
            raise ValueError(f"{field}.timestamp is required")

        timestamp = _dt(item["timestamp"], f"{field}.timestamp")

        reading = Reading(
            value=item.get("value"),
            unit=item.get("unit", ""),
            method=item.get("method"),
            timestamp=timestamp,
            quality=item.get("quality", "ok"),
            source=item.get("source", "sensor"),
        )

        _validate_sensor_reading(reading, field, now)
        parsed.append((timestamp, reading))

    return parsed


def _result_dict(result: Result) -> dict:
    valid = validate_result(result)

    if valid is False:
        raise RuntimeError("Rule returned an invalid result contract")

    output = result.to_dict()
    output["schema_version"] = RESULT_SCHEMA_VERSION

    return output


def _decode_irrigation_state(state: Any) -> dict:
    decoded = dict(
        _require_object(state, "config.irrigation.state")
    )

    if decoded.get("last_dose_time") is not None:
        decoded["last_dose_time"] = _dt(
            decoded["last_dose_time"],
            "config.irrigation.state.last_dose_time",
        )

    return decoded



def evaluate_request(request: dict[str, Any]) -> dict:
    """Evaluate one V1 greenhouse-monitoring request."""

    if not isinstance(request, dict):
        raise ValueError("request must be a JSON object")
    # Assess only the optional soil block before the existing whole-request
    # guard; every other request field retains its original validation path.
    excluded_direct, excluded_s1, excluded_texture = (), (), ()
    assessment_context = {}
    original_context = request.get("context")
    if isinstance(original_context, dict) and isinstance(original_context.get("soil_analysis"), dict):
        try:
            comparison_time = _dt(request.get("now", datetime.now(timezone.utc)), "now")
        except ValueError:
            comparison_time = None  # normal request validation below still rejects it
        assessment_context = {"farm": original_context.get("farm"), "plot": original_context.get("plot"),
                              "now": comparison_time}
        soil, excluded_direct = separate_optional_rule1_nutrients(original_context["soil_analysis"], **assessment_context)
        soil, excluded_s1, excluded_texture = separate_optional_s1_evidence(soil, **assessment_context)
        if excluded_direct or excluded_s1 or excluded_texture:
            request = {**request, "context": {**original_context, "soil_analysis": soil}}
    guard_consumer_evidence("greenhouse_request", request, _assessment_context=assessment_context)

    # API version is mandatory.
    if "api_version" not in request:
        raise ValueError("api_version is required")

    if request["api_version"] != API_VERSION:
        raise ValueError(
            f"unsupported api_version; expected {API_VERSION}"
        )

    # Mode is mandatory.
    if "mode" not in request:
        raise ValueError("mode is required")

    if request["mode"] != "greenhouse_monitoring":
        raise ValueError(
            "V1 backend adapter supports only "
            "mode='greenhouse_monitoring'; "
            "Rule 1, Rule 2 and open-field modes "
            "are reserved for future versions"
        )

    context = _require_object(request.get("context"), "context")
    readings = _require_object(request.get("readings"), "readings")
    config = _require_object(request.get("config"), "config")

    crop = context.get("crop")
    environment = context.get("environment")
    stage = context.get("stage")
    medium = context.get("medium")
    moisture_method = context.get("moisture_method")

    if not isinstance(crop, str) or not crop.strip():
        raise ValueError(
            "context.crop is required and must be a non-empty string"
        )

    if environment != "greenhouse":
        raise ValueError(
            "greenhouse_monitoring requires "
            "context.environment='greenhouse'"
        )

    if not isinstance(stage, str) or not stage.strip():
        raise ValueError(
            "context.stage is required and must be a non-empty string"
        )

    now = _dt(
        request.get("now", datetime.now(timezone.utc).isoformat()),
        "now",
    )

    local_dt = _dt(
        context.get("local_datetime", now.isoformat()),
        "context.local_datetime",
    )

    profile_file = request.get("profile_file", DEFAULT_PROFILE)

    if not isinstance(profile_file, (str, Path)) or not str(profile_file).strip():
        raise ValueError("profile_file must be a non-empty path string")

    profile_validation = validate_profile_file(profile_file)

    if not profile_validation.get("valid", False):
        raise ValueError(
            "Profiles file failed structural validation: "
            + str(profile_validation.get("errors", []))
        )

    profile_data = _load_profile_data(profile_file)

    _validate_greenhouse_context(
        profile_data,
        crop,
        environment,
        stage,
    )

    output = {
        "api_version": API_VERSION,
        "request_id": request.get("request_id"),
        "mode": "greenhouse_monitoring",
        "input_compatibility": legacy_consumer_disposition(),
        "generated_at": now.isoformat(),
        "profile_validation": profile_validation,
        "results": {},
        "safety": {
            "actuator_execution_performed": False,
            "irrigation_state_persisted": False,
            "note": (
                "Decision layer only. No hardware command is sent "
                "and no irrigation state is persisted by this adapter."
            ),
        },
    }

    if excluded_direct or excluded_s1 or excluded_texture:
        output["input_compatibility"]["excluded_optional_evidence"] = s1_unavailable_summary(
            tuple(('soil.measurements.' + name, decision) for name, decision in excluded_direct) + excluded_s1)
        output["input_compatibility"]["excluded_texture_evidence"] = s1_unavailable_summary(excluded_texture)

    # Parse and validate all supplied sensor readings before either rule runs.
    air_temperature = _reading(readings, "air_temperature", now)
    air_humidity = _reading(readings, "air_humidity", now)
    co2 = _reading(readings, "co2", now)
    outside_temperature = _reading(readings, "outside_temperature", now)
    outside_humidity = _reading(readings, "outside_humidity", now)
    soil_moisture = _reading(readings, "soil_moisture", now)
    water_level = _reading(readings, "water_level", now)

    ppfd_series = _ppfd_series(readings.get("ppfd_series", []), now)
    lux_series = readings.get("lux_series", [])
    light_conversion_info = None
    if lux_series:
        if ppfd_series:
            raise ValueError("Supply either ppfd_series or lux_series, not both; mixed light sources must be normalized upstream.")
        light_profile = profile_data.get("settings", {}).get("rule3", {}).get("light_conversion", {})
        ppfd_series, light_conversion_info = convert_lux_series_to_ppfd(lux_series, light_profile)
        for index, (timestamp, reading) in enumerate(ppfd_series):
            _validate_sensor_reading(reading, f"readings.lux_series[{index}]", now)

    # Optional Rule 1 soil context is shared with Rule 3 when supplied.
    soil_result = None
    soil_payload = context.get("soil_analysis")
    if soil_payload is not None:
        # This endpoint does not run nutrition or texture assessment.
        rule1_payload = ({key: value for key, value in soil_payload.items()
                          if key not in ("nutrients", "particle_size")}
                         if isinstance(soil_payload, dict) else soil_payload)
        soil_dict = analyze_soil(rule1_payload, now=now)
        soil_result = Result(
            rule="rule1_soil_analysis", status=soil_dict["status"],
            reasons=[soil_dict["invalid"][k] for k in soil_dict.get("invalid", {})],
            missing=soil_dict.get("missing", []), details=soil_dict,
            data_sources=[soil_dict.get("metadata", {}).get("sensor_model", "soil_sensor")],
        )

    # Rule 3: greenhouse environment evaluation.
    rule3 = assess_greenhouse(
        crop,
        stage,
        local_dt,
        air_temperature,
        air_humidity,
        ppfd_series=ppfd_series,
        co2=co2,
        soil_result=soil_result,
        outside_t=outside_temperature,
        outside_rh=outside_humidity,
        forecast=config.get("forecast"),
        devices=config.get("devices"),
        now=now,
        ppfd_log=config.get("ppfd_log", profile_data.get("settings", {}).get("rule3", {}).get("ppfd_log", "24h")),
        profile_file=str(profile_file),
        light_conversion_info=light_conversion_info,
    )

    output["results"]["rule3"] = _result_dict(rule3)
    if soil_result is not None:
        output["results"]["rule1"] = soil_result.details

    # Rule 4: optional irrigation recommendation.
    irrigation_config = config.get("irrigation")

    if irrigation_config is None:
        output["results"]["rule4"] = {
            "skipped": True,
            "reason": "config.irrigation was not supplied",
        }

    else:
        irrigation_config = _require_object(
            irrigation_config,
            "config.irrigation",
        )

        dose_config = _require_object(
            irrigation_config.get("dose"),
            "config.irrigation.dose",
        )

        state = _decode_irrigation_state(
            irrigation_config.get("state")
        )

        rule4 = greenhouse_irrigation_decision(
            crop,
            stage,
            medium,
            soil_moisture,
            water_level,
            dose_config,
            state,
            method=moisture_method,
            now=now,
            profile_file=str(profile_file),
            tank_unit=irrigation_config.get("tank_unit"),
            low_tank_pct=irrigation_config.get(
                "low_tank_pct",
                5.0,
            ),
            actual_flow_ml=irrigation_config.get("actual_flow_ml"),
            flow_tolerance_pct=irrigation_config.get(
                "flow_tolerance_pct",
                15.0,
            ),
            require_flow_feedback=irrigation_config.get(
                "require_flow_feedback",
                False,
            ),
        )

        output["results"]["rule4"] = _result_dict(rule4)
        output["safety"]["pump_command_sent"] = False

    return output

