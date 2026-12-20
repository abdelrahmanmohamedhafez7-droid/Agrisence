"""AgriSense AI REST API.

Run: python -m uvicorn api.app:app --host 127.0.0.1 --port 8000
Model input contract is loaded from config/model_config.json and validated against artifacts.
Actuator execution is intentionally disabled in this release.
"""
from __future__ import annotations

from datetime import datetime, timezone, timedelta
from threading import RLock
import json
import sqlite3
from typing import Any
import os
from pathlib import Path

import hmac as _hmac
from fastapi import Depends, FastAPI, HTTPException, Body, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import (
    request_validation_exception_handler as _fastapi_default_validation_handler,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator, ValidationInfo

from config.settings import (
    SELECTED_FEATURES, REQUIRED_READINGS, BASE_DIR,
    READING_INTERVAL_MINUTES, FORECAST_HORIZON_MINUTES, MAX_INPUT_AGE_SECONDS,
)
from data_collection.sensors_manager import SensorsManager
from data_collection.api_manager import APIManager
from data_collection.data_merger import DataMerger
from data_collection.data_buffer import DataBuffer, ReadingIntervalRestarted
from rules.backend_adapter import evaluate_request
from services.profile_service import ProfileService
from services.g01 import api_scope as g01_scope
from services.g01 import resource_scope as _rs
from services.g01 import route_policy as g01_route_policy
from services.preplanting_service import evaluate_preplanting
from rules.greenhouse_observations import OBSERVATION_BOUNDS, validate_observation_payload
from controllers.base import IrrigationController
from iot.adapters import DisabledESP32Adapter
from iot.contracts import TELEMETRY_SCHEMA_VERSION, TELEMETRY_EXAMPLE
from models.model_adapters import registered_model_types
from services.persistence import (GreenhouseStore, PersistenceError, TrustedTimezoneUnavailable,
                                  ConfirmedDeliveryInputError, ConfirmedDeliveryConflict)
from services.pump_simulation import PumpSimulation, PumpSimulationError, resource_key
from rules.common import Reading
from services.vent_simulation import (
    VentSimulation,
    VentSimulationError,
    _local_daypart_dt,
)
from services.vent_controller import evaluate_vent_decision
from services.persistence import GreenhouseStore as _VentGreenhouseStore
import math

import logging

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("agrisense.api")

app = FastAPI(
    title="AgriSense AI API",
    version="1.2.4",
    description=(
        "Modular agriculture API with pre-planting Rule 1/2 and existing-crop greenhouse "
        "prediction/Rule 3/4 workflows. Model inference is used only by the monitoring cycle. "
        "Hardware actuation is disabled."
    ),
)
# Browser access is opt-in to explicitly trusted Flutter Web origins.
# Route merging from agrisense.api does not transfer that sub-app's middleware.
# Do not enable arbitrary origins or credentialed cross-origin requests.
_trusted_origins = [x.strip() for x in os.getenv('AGRISENSE_CORS_ORIGINS', '').split(',') if x.strip()]
if _trusted_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_trusted_origins,
        allow_methods=['GET', 'POST', 'PUT', 'DELETE'],
        allow_headers=['Content-Type'],
        allow_credentials=False,
    )

# G01 governed identity/authorization routes are mounted on the application
# itself. This is the production surface, not a test-only adapter.
g01_scope.install(app)
# Every registered route is classified and enforced (deny-by-default for any
# route that is not explicitly classified).
g01_route_policy.install(app)

lock = RLock()


class ReadingIn(BaseModel):
    """Flexible input with backward-compatible legacy feature fields.

    `farm` and `plot` optionally pin the climate-buffer scope. They are NOT an
    authentication boundary: they select which in-memory six-sample buffer is
    read/written, keeping unrelated farms/plots from mixing climate history.
    """
    model_config = ConfigDict(extra="allow")
    timestamp: datetime | None = None
    features: dict[str, Any] = Field(default_factory=dict)
    sensors: dict[str, dict[str, Any]] = Field(default_factory=dict)
    external: dict[str, Any] = Field(default_factory=dict)
    farm: str | None = None
    plot: str | None = None
    # UX-CP03-A: what the sender says this sample is. `field_sensor` is a measurement from a
    # device; `synthetic_demo` is a demonstration sample that still goes through this same
    # ingestion path; absent means nobody said, and the ledger records "unspecified" rather
    # than promoting an unlabelled packet to a field measurement.
    origin: str | None = Field(default=None, pattern="^(field_sensor|synthetic_demo)$")

    @field_validator("farm", "plot")
    @classmethod
    def _validate_scope(cls, value):
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip():
            raise ValueError("farm and plot must be non-empty strings when provided")
        return value.strip()


class PrePlantingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    environment: str = Field(pattern="^(open_field|greenhouse)$")
    soil_type: str | None = None
    growing_medium: str | None = None
    target_crop: str | None = None
    soil: dict[str, Any]
    measurement_methods: dict[str, str] = Field(default_factory=dict)
    weather: dict[str, Any] | None = None
    greenhouse_observations: dict[str, Any] | None = None
    farm: str | None = None
    plot: str | None = None
    weather_source: str | None = None
    weather_region: str | None = None
    weather_latitude: float | None = None
    weather_longitude: float | None = None

    @field_validator("farm", "plot")
    @classmethod
    def _validate_scope(cls, value):
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip():
            raise ValueError("farm and plot must be non-empty strings when provided")
        return value.strip()

    @field_validator("weather_latitude", "weather_longitude")
    @classmethod
    def _validate_coord(cls, value):
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("weather coordinates must be finite numbers")
        return float(value)

    @field_validator("weather_source")
    @classmethod
    def _validate_weather_source(cls, value):
        if value is not None and value not in ("fixture", "http"):
            raise ValueError("weather_source must be 'fixture' or 'http'")
        return value

    @field_validator("greenhouse_observations")
    @classmethod
    def validate_greenhouse_observations(cls, observations):
        if observations is not None:
            unknown = set(observations) - set(OBSERVATION_BOUNDS) - {"stage", "period"}
            if unknown:
                raise ValueError(f"Unknown greenhouse observation fields: {sorted(unknown)}")
            validate_observation_payload(observations)
        return observations


class CycleContext(BaseModel):
    crop: str
    stage: str
    environment: str = "greenhouse"
    local_datetime: datetime | None = None
    medium: str | None = None
    moisture_method: str | None = None
    farm: str | None = None
    plot: str | None = None
    irrigation: dict[str, Any] | None = None
    soil_moisture: dict[str, Any] | None = None
    soil_analysis: dict[str, Any] | None = None
    water_level: dict[str, Any] | None = None
    ppfd_series: list[dict[str, Any]] | None = None
    lux_series: list[dict[str, Any]] | None = None
    devices: dict[str, Any] | None = None
    ventilation_safety: CycleVentSafetyIn | None = None

    @field_validator("farm", "plot")
    @classmethod
    def _validate_scope(cls, value):
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip():
            raise ValueError("farm and plot must be non-empty strings when provided")
        return value.strip()


class IrrigationStateIn(BaseModel):
    crop: str
    medium: str | None = None
    moisture_method: str | None = None
    farm: str | None = None
    plot: str | None = None
    state: dict[str, Any]

    @field_validator("farm", "plot")
    @classmethod
    def _validate_scope_field(cls, value):
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip():
            raise ValueError("farm and plot must be non-empty strings when provided")
        return value.strip()


class ConfirmedIrrigationIn(BaseModel):
    crop: str
    medium: str | None = None
    moisture_method: str | None = None
    farm: str | None = None
    plot: str | None = None
    event_id: str
    timestamp: datetime
    delivered_ml: float = Field(gt=0)
    moisture_vwc_pct: float | None = Field(default=None, ge=0, le=100)

    @field_validator("farm", "plot")
    @classmethod
    def _validate_scope_field(cls, value):
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip():
            raise ValueError("farm and plot must be non-empty strings when provided")
        return value.strip()


class CreatePumpOperationIn(BaseModel):
    """Inbound create payload for a software-only simulated pump operation.

    Carries the decision inputs only: the server re-evaluates the common
    Rule 4 decision (atomic recomputation) and derives every authority
    parameter — dose, limits, runtime, flow, tolerance — from that validated
    decision. Caller-supplied dose, limits, runtime, flow or tolerance are
    not accepted (extra fields are forbidden). Requires the software-only
    simulation double opt-in (both literal booleans must be true).
    """
    event_id: str
    farm: str | None = None
    plot: str | None = None
    crop: str
    stage: str
    environment: str
    medium: str
    moisture_method: str
    simulation: bool
    simulation_confirmed: bool
    moisture: dict[str, Any]
    dose: dict[str, Any]
    water_source: dict[str, Any] | None = None
    water_level: dict[str, Any] | None = None
    low_tank_pct: float | None = None
    actual_flow_ml: float | None = None
    require_flow_feedback: bool | None = None
    payload: dict[str, Any] = Field(default_factory=dict)

    @field_validator("farm", "plot")
    @classmethod
    def _validate_scope_field(cls, value):
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip():
            raise ValueError("farm and plot must be non-empty strings when provided")
        return value.strip()

    @field_validator("environment")
    @classmethod
    def _validate_environment(cls, value):
        if value not in ("open_field", "greenhouse"):
            raise ValueError("environment must be 'open_field' or 'greenhouse'")
        return value

    @field_validator("event_id", "crop", "stage", "medium", "moisture_method")
    @classmethod
    def _validate_required_string(cls, value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("value must be a non-empty string")
        return value.strip()

    @field_validator("simulation", "simulation_confirmed")
    @classmethod
    def _validate_simulation_opt_in(cls, value):
        # Literal booleans only — strict mode already rejects strings/ints;
        # require the explicit opt-in pair (no truthy coercion).
        if value is not True:
            raise ValueError("simulation and simulation_confirmed must both be literal true")
        return value

    @field_validator("moisture", "dose")
    @classmethod
    def _validate_decision_input_object(cls, value):
        if not isinstance(value, dict) or not value:
            raise ValueError("moisture and dose must be non-empty objects")
        return value

    @field_validator("water_source", "water_level")
    @classmethod
    def _validate_source_object(cls, value):
        if value is not None and (not isinstance(value, dict) or not value):
            raise ValueError("water_source and water_level must be objects when provided")
        return value

    @field_validator("low_tank_pct")
    @classmethod
    def _validate_low_tank_pct(cls, value):
        if value is not None and (isinstance(value, bool) or not 0 <= value < 100):
            raise ValueError("low_tank_pct must be between 0 and 100")
        return value

    @model_validator(mode="after")
    def _validate_exactly_one_source(self):
        if self.water_source is not None and self.water_level is not None:
            raise ValueError("supply exactly one of water_source or water_level")
        if self.water_source is None and self.water_level is None:
            raise ValueError("one of water_source or water_level is required")
        return self

    model_config = ConfigDict(extra="forbid", strict=True)


class TransitionPumpOperationIn(BaseModel):
    """Inbound transition payload for a software-only simulated pump operation.

    Every mutation re-verifies the persisted authorized software-only
    simulation context (double opt-in literals + resource match). Strict types:
    no bools as versions, no numeric-string coercion, no silent inf/nan.
    """
    event_id: str
    event_type: str
    expected_version: int
    simulation: bool
    simulation_confirmed: bool
    evidence: dict[str, Any] | None = None
    farm: str | None = None
    plot: str | None = None

    @field_validator("event_type")
    @classmethod
    def _validate_event_type(cls, value):
        if value not in ("acknowledge", "start", "stop", "confirm", "fail", "cancel"):
            raise ValueError("event_type must be one of acknowledge|start|stop|confirm|fail|cancel")
        return value

    @field_validator("simulation", "simulation_confirmed")
    @classmethod
    def _validate_simulation_opt_in(cls, value):
        if value is not True:
            raise ValueError("simulation and simulation_confirmed must both be literal true")
        return value

    @field_validator("event_id")
    @classmethod
    def _validate_event_id(cls, value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("event_id must be a non-empty string")
        return value.strip()

    @field_validator("expected_version")
    @classmethod
    def _validate_expected_version(cls, value):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError("expected_version must be a positive integer")
        return value

    @field_validator("farm", "plot")
    @classmethod
    def _validate_scope_field(cls, value):
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip():
            raise ValueError("farm and plot must be non-empty strings when provided")
        return value.strip()

    model_config = ConfigDict(extra="forbid", strict=True)


sensors = SensorsManager()
apis = APIManager()
merger = DataMerger()
buffer = DataBuffer()  # Default-scope buffer, kept for backward compatibility.
_buffers: dict[tuple[str | None, str | None], DataBuffer] = {}


def _buffer_for(farm: str | None = None, plot: str | None = None) -> DataBuffer:
    """Return the six-sample climate buffer pinned to an optional farm/plot scope.

    Farm/plot is a persistence/routing scope, not an authentication boundary.
    Omitting both selects the legacy default-scope buffer, preserving older
    integrations. A scoped caller never shares climate history with another scope.
    """
    farm_s = (farm or "").strip().lower() or None
    plot_s = (plot or "").strip().lower() or None
    key = (farm_s, plot_s)
    if key == (None, None):
        return buffer
    return _buffers.setdefault(key, DataBuffer())


def _clear_all_buffers() -> None:
    buffer.clear()
    for scoped in list(_buffers.values()):
        scoped.clear()
    _buffers.clear()


predictor = None  # Backward-compatible tomato pipeline handle used by existing tests/integrations.
crop_router = None
models_loaded = False
profiles = ProfileService()
irrigation_controller = IrrigationController()
iot_adapter = DisabledESP32Adapter()  # Never connects to physical ESP32 in this release.
_db_path = Path(os.getenv("AGRISENSE_DB_PATH", str(BASE_DIR / "data" / "agrisense_state.sqlite3")))
# Trusted irrigation calendar-day timezone (P0-1): an IANA name (e.g.
# "Africa/Cairo") from the deployment environment. Absent: UTC, the canonical
# offset-free default. Misconfiguration raises at startup, never silently.
_irrigation_tz = os.getenv("AGRISENSE_IRRIGATION_TZ", "").strip() or None
store = GreenhouseStore(_db_path, timezone=_irrigation_tz)
# UX-CP03-A: the accepted-reading ledger, in the same SQLite allocation as the domain state.
# Its table is created additively on first open; an existing runtime database keeps every row.
from services import observations as _observations_module  # noqa: E402

observations = _observations_module
observation_history = observations.ObservationHistory(_db_path)
pump_sim = PumpSimulation(store)
vent_sim = VentSimulation(store)

def _now_utc():
    """Single server-clock source for the vent-simulation lane.

    Routes read it explicitly so tests can substitute a deterministic clock
    while production always uses the real server clock.
    """
    return datetime.now(timezone.utc)



def _trusted_farm_timezone(farm):
    """Use the shared strict trusted calendar resolver, not advisory fallback."""
    from services.weather_provider import trusted_farm_timezone
    return trusted_farm_timezone(farm)


@app.get("/")
def root():
    return {"message": "AgriSense AI API", "docs": "/docs", "health": "/api/v1/health"}


@app.get("/api/v1/health")
def health():
    return {
        "status": "ok",
        "service": "AgriSense AI",
        "version": app.version,
        "models_loaded": models_loaded,
        "loaded_crop_models": sorted(
            (crop_router.loaded_crops() if crop_router is not None else [])
            + (["tomato"] if predictor is not None
               and getattr(predictor, "is_loaded", models_loaded) else [])
        ),
        "buffered_readings": len(buffer),
        "readings_required": REQUIRED_READINGS,
        "actuation_enabled": False,
        "esp32_connected": False,
    }


@app.get('/health', include_in_schema=False)
def legacy_disease_health():
    """Preserve the previous disease-client liveness URL on the unified app.

    Report process liveness only, never scientific accuracy or model readiness.
    """
    current = health()
    return {
        'service': 'agrisense-integration',
        'status': 'api_running',
        'real_device_commands_enabled': False,
        'unified_api_health': '/api/v1/health',
        'models_loaded': current['models_loaded'],
        'note': 'Liveness does not certify model inference or agronomic guidance',
    }


@app.get("/api/v1/iot/status")
def iot_status():
    """Read-only commissioned-hardware status; no connection attempts."""
    return iot_adapter.status()


@app.get("/api/v1/iot/contracts")
def iot_contracts():
    """Versioned future-device message shape; illustrative, not real data."""
    return {
        "telemetry_schema_version": TELEMETRY_SCHEMA_VERSION,
        "example_only": True,
        "telemetry_example": TELEMETRY_EXAMPLE,
        "note": "Mapping to the model requires calibrated units and the SensorsManager registry; no hardware transport or actuation is enabled.",
    }


@app.get("/api/v1/config")
def config():
    return {
        "features": SELECTED_FEATURES,
        "required_readings": REQUIRED_READINGS,
        "sampling_interval_minutes": READING_INTERVAL_MINUTES,
        "forecast_horizon_minutes": FORECAST_HORIZON_MINUTES,
        "sensor_registry": "/api/v1/sensors/registry",
        "feature_mapping": "/api/v1/sensors/mapping",
        "notes": {
            "Iglob": "Expected model-training unit is W/m²; lux and PPFD are not interchangeable.",
            "Rule 3 light": "Send ppfd_series in µmol/m²/s or lux_series in lux. Lux is converted using the configured spectrum-specific estimate before DLI integration.",
            "Rain": "Exact training encoding is not documented in the supplied model metadata; preserve the training encoding.",
            "VentLee": "Training unit/semantics need confirmation from the original dataset documentation.",
            "Ventwind": "Training unit/semantics need confirmation from the original dataset documentation.",
            "Windsp": "Training unit needs confirmation before physical sensor/API conversion.",
        },
    }


@app.get("/api/v1/providers")
def get_api_providers():
    return {"providers": apis.get_registered_providers()}


@app.get("/api/v1/models/registry")
def get_model_registry():
    """Expose configured model roles and installed adapter families."""
    model_config_path = BASE_DIR / "config" / "model_config.json"
    try:
        model_config = json.loads(model_config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=500, detail=f"Unable to read model registry: {exc}") from exc
    crop_config_path = BASE_DIR / "config" / "crop_models.json"
    try:
        crop_config = json.loads(crop_config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=500, detail=f"Unable to read crop model registry: {exc}") from exc
    return {
        "model_version": model_config.get("model_version"),
        "input_contract": model_config.get("input", {}),
        "outputs": model_config.get("outputs", []),
        "configured_roles": model_config.get("models", {}),
        "crop_models": crop_config.get("crops", {}),
        "default_crop": crop_config.get("default_crop"),
        "registered_adapter_types": registered_model_types(),
        "note": "Crop pipelines are isolated by crop id. New crop models must implement the shared prediction output contract and preserve their own preprocessing/artifact contract.",
    }


@app.put("/api/v1/models/crops/{crop_id}")
def upsert_crop_model(crop_id: str, spec: dict = Body(...)):
    global crop_router
    with lock:
        try:
            if crop_router is None:
                from models.crop_model_router import CropModelRouter
                crop_router = CropModelRouter()
            from services.integration_dependency_gate import check_model_change
            gate = check_model_change(crop_id, 'upsert', spec, router=crop_router)
            if not gate['allowed']:
                raise ValueError(f"Active workflow dependency prevents model update: {gate['dependencies']}")
            return {"status": "saved", "crops": crop_router.upsert_crop_model(crop_id, spec)}
        except Exception as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.delete("/api/v1/models/crops/{crop_id}")
def delete_crop_model(crop_id: str):
    global crop_router
    with lock:
        try:
            if crop_router is None:
                from models.crop_model_router import CropModelRouter
                crop_router = CropModelRouter()
            from services.integration_dependency_gate import check_model_change
            gate = check_model_change(crop_id, 'delete', router=crop_router)
            if not gate['allowed']:
                raise ValueError(f"Active workflow dependency prevents model deletion: {gate['dependencies']}")
            return {"status": "deleted", "crops": crop_router.delete_crop_model(crop_id)}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Unknown crop model") from exc
        except Exception as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/v1/models/crops")
def get_crop_model_registry():
    """List crop-specific prediction pipelines available to the runtime."""
    global crop_router
    try:
        if crop_router is None:
            from models.crop_model_router import CropModelRouter
            crop_router = CropModelRouter()
        return {"crops": crop_router.list_crops(), "loaded_crops": crop_router.loaded_crops()}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Unable to load crop model registry: {exc}") from exc


@app.post("/api/v1/models/reload")
def reload_crop_models(
    _actor=Depends(g01_scope.require("assets:write", farm="*")),
):
    """Reload crop-to-pipeline configuration without restarting the API.

    G01: this mutates the live model routing table, so it requires a verified
    human session with an operational role. It is not reachable anonymously.
    """
    global crop_router
    try:
        if crop_router is None:
            from models.crop_model_router import CropModelRouter
            crop_router = CropModelRouter()
        return {"status": "reloaded", "crops": crop_router.reload()}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/v1/sensors/registry")
def get_sensor_registry():
    return sensors.registry


@app.get("/api/v1/sensors/mapping")
def get_feature_mapping():
    return sensors.mapping


@app.put("/api/v1/sensors/registry/{sensor_id}")
def upsert_sensor(sensor_id: str, spec: dict = Body(...)):
    """Register or update a physical/logical sensor source."""
    with lock:
        try:
            configuration = sensors.upsert_sensor(sensor_id, spec)
            _clear_all_buffers()
            return {"status": "saved", "sensor_id": sensor_id,
                    "registered_sensors": len(configuration["registry"]["sensors"]),
                    "buffer_cleared": True}
        except Exception as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.delete("/api/v1/sensors/registry/{sensor_id}")
def delete_sensor(sensor_id: str):
    with lock:
        try:
            configuration = sensors.delete_sensor(sensor_id)
            _clear_all_buffers()
            return {"status": "deleted", "sensor_id": sensor_id,
                    "registered_sensors": len(configuration["registry"]["sensors"]),
                    "buffer_cleared": True}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Unknown sensor") from exc
        except Exception as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/sensors/reload")
def reload_sensor_configuration():
    """Reload registry/mapping after the JSON files have been edited."""
    with lock:
        try:
            configuration = sensors.reload()
            # A changed feature source should not be mixed with an old sequence.
            _clear_all_buffers()
            return {
                "status": "reloaded",
                "buffer_cleared": True,
                "registered_sensors": len(configuration["registry"]["sensors"]),
            }
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/v1/pre-planting/evaluate")
def evaluate_pre_planting(item: PrePlantingRequest):
    """Rule 1 + Rule 2 crop discovery/assessment; independent from ML cycle."""
    try:
        return evaluate_preplanting(item.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        log.exception("Pre-planting evaluation failed")
        raise HTTPException(status_code=500, detail="Pre-planting evaluation failed") from exc


@app.get("/api/v1/profiles/crops")
def list_crops():
    return {"crops": profiles.list_crops()}


@app.get("/api/v1/profiles/crops/{crop_id}")
def get_crop(crop_id: str):
    try:
        return profiles.get_crop(crop_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown crop") from exc


@app.put("/api/v1/profiles/crops/{crop_id}")
def upsert_crop(crop_id: str, profile: dict = Body(...)):
    """Add or replace a crop profile after full schema validation."""
    try:
        from services.integration_dependency_gate import check_profile_change
        gate = check_profile_change(crop_id, 'upsert', profile, profile_service=profiles)
        if not gate['allowed']:
            raise ValueError(f"Active workflow dependency prevents crop profile update: {gate['dependencies']}")
        return {"status": "saved", "crops": profiles.upsert_crop(crop_id, profile)}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.delete("/api/v1/profiles/crops/{crop_id}")
def delete_crop(crop_id: str):
    try:
        from services.integration_dependency_gate import check_profile_change
        gate = check_profile_change(crop_id, 'delete', profile_service=profiles)
        if not gate['allowed']:
            raise ValueError(f"Active workflow dependency prevents crop profile deletion: {gate['dependencies']}")
        return {"status": "deleted", "crops": profiles.delete_crop(crop_id)}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown crop") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/profiles/reload")
def reload_profiles(
    _actor=Depends(g01_scope.require("assets:write", farm="*")),
):
    """G01: profile reload is an authenticated operational mutation."""
    try:
        return {"crops": profiles.reload()}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _trusted_adapter(request: Request) -> tuple[bool, str | None]:
    """Check the genuinely trusted internal adapter boundary.

    Farm/plot scope is NOT authentication: it is an explicit partition key.
    A genuinely trusted internal adapter is an application-configured shared
    secret — the caller MUST present that exact token in the dedicated header.
    When `AGRISENCE_TRUSTED_ADAPTER_TOKEN` is not configured on this deployment,
    no external caller may use the state-replacement endpoint (fail closed).
    """
    token = os.environ.get("AGRISENCE_TRUSTED_ADAPTER_TOKEN")
    if not token:
        return False, ("trusted adapter token not configured on this deployment; "
                        "PUT /api/v1/irrigation/state is unavailable to external callers")
    supplied = request.headers.get("x-agrisence-trusted-adapter-token")
    if not supplied:
        return False, "missing trusted adapter token"
    if not _hmac.compare_digest(supplied, token):
        return False, "invalid trusted adapter token"
    return True, None


@app.put("/api/v1/irrigation/state")
def put_irrigation_state(item: IrrigationStateIn, request: Request):
    """Persist a validated state snapshot supplied by the TRUSTED internal adapter.

    This is deliberately a genuinely-trusted path: farm/plot scope is an
    explicit persistence partition, NOT an authentication boundary. Normal
    untrusted callers can never reach this endpoint — without the configured
    trusted adapter token they get 403, and without the token they can never
    lower daily/cycle counters, change cooldown history, or forge last-dose
    information. Omitting farm/plot selects the legacy/unscoped key for
    backward compatibility.
    """
    trusted, reason = _trusted_adapter(request)
    if not trusted:
        raise HTTPException(status_code=403, detail=reason)
    try:
        saved = store.save_irrigation_state(
            item.crop, item.medium, item.moisture_method, item.state,
            farm=item.farm, plot=item.plot,
        )
        return {"status": "saved", "state": saved,
                "scope": {"farm": item.farm, "plot": item.plot},
                "actuation_enabled": False}
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/irrigation/confirmed-dose")
def record_confirmed_irrigation(item: ConfirmedIrrigationIn, request: Request):
    """Record measured delivered water; a recommendation alone is never recorded.

    This is deliberately a genuinely-trusted path: farm/plot is an explicit
    persistence partition, NOT an authentication boundary. Normal untrusted
    callers can never reach this endpoint — without the configured trusted
    adapter token they get 403 and no authoritative delivery event is written.
    A simulation recommendation is never recorded here — only measured deliveries.
    """
    trusted, reason = _trusted_adapter(request)
    if not trusted:
        raise HTTPException(status_code=403, detail=reason)
    try:
        try:
            farm_tz = _trusted_farm_timezone(item.farm)
        except TrustedTimezoneUnavailable:
            raise
        except Exception as exc:
            log.exception("Trusted timezone resolution failed")
            raise HTTPException(status_code=500, detail="Internal timezone resolution failure") from exc
        saved = store.record_confirmed_irrigation(
            item.crop, item.medium, item.moisture_method, item.event_id,
            item.timestamp, item.delivered_ml, item.moisture_vwc_pct,
            farm=item.farm, plot=item.plot,
            timezone=farm_tz,
        )
        return {"status": "recorded", "state": saved,
                "scope": {"farm": item.farm, "plot": item.plot},
                "trusted_timezone": str(getattr(farm_tz, "key", farm_tz)) if farm_tz else None,
                "actuation_enabled": False}
    except TrustedTimezoneUnavailable as exc:
        raise HTTPException(status_code=503, detail="Trusted timezone unavailable") from exc
    except HTTPException:
        raise
    except (ConfirmedDeliveryInputError, ConfirmedDeliveryConflict) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (PersistenceError, sqlite3.Error) as exc:
        log.exception("Confirmed delivery storage unavailable")
        raise HTTPException(status_code=503, detail="Confirmed delivery service unavailable") from exc
    except Exception as exc:
        log.exception("Confirmed delivery failed")
        raise HTTPException(status_code=500, detail="Internal confirmed delivery failure") from exc


@app.get("/api/v1/irrigation/state")
def get_irrigation_state(crop: str, medium: str | None = None, moisture_method: str | None = None,
                         local_datetime: datetime | None = None,
                         farm: str | None = None, plot: str | None = None):
    """Read the authoritative state for the requested farm/plot scope.

    Read-only by contract: a read or future-dated query can never rewrite
    authoritative irrigation history or reset usage. Rollover is derived from
    the trusted clock and the event-derived authoritative record only; the
    `local_datetime` query selector is a read-only hint and is never persisted.
    Future-dated selector values are rejected (rollover uses the trusted clock).
    """
    try:
        # GC-S06 §2: an ambiguous (scope-less) read is refused rather than
        # silently served from the legacy default buffer.
        _rs.admit_scope("irrigation:read", farm, plot)
        for label, value in (("farm", farm), ("plot", plot)):
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise ValueError(f"{label} must be a non-empty string when provided")
        try:
            farm_tz = _trusted_farm_timezone(farm)
        except TrustedTimezoneUnavailable:
            raise
        except Exception as exc:
            log.exception("Trusted timezone resolution failed")
            raise HTTPException(status_code=500, detail="Internal timezone resolution failure") from exc
        trusted_tz = farm_tz or store.trusted_tz
        if local_datetime is not None:
            if local_datetime.tzinfo is None or local_datetime.utcoffset() is None:
                raise ValueError("local_datetime must include timezone information")
            local_dt = local_datetime.astimezone(trusted_tz)
        else:
            local_dt = datetime.now(trusted_tz)
        today = datetime.now(trusted_tz).date().isoformat()
        requested_day = local_dt.date().isoformat()
        if requested_day > today:
            raise ValueError(
                "local_datetime cannot be in the future; rollover uses the trusted current day"
            )
        state = store.get_irrigation_state(
            crop, medium, moisture_method, local_dt,
            farm=farm, plot=plot, timezone=farm_tz,
        )
        return {"state": state, "persisted": state is not None,
                "scope": {"farm": farm, "plot": plot}}
    except TrustedTimezoneUnavailable as exc:
        raise HTTPException(status_code=503, detail="Trusted timezone unavailable") from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc




@app.post("/api/v1/pump-simulation/operations", tags=["Pump Simulation"])
def create_pump_simulation_operation(item: CreatePumpOperationIn, request: Request):
    """Create a persistent, software-only simulated pump operation.

    Atomic server-side recomputation of the common Rule 4 decision from the
    supplied decision inputs. The created operation binds the server-derived
    recommendation (dose, limits, runtime, flow, tolerance), never caller-
    proposed values. Transactional, idempotent by event_id, isolated per
    (farm, plot) scope. Requires the software-only simulation double opt-in.
    """
    _rs.admit_scope("pump:simulate", item.farm, item.plot)      # GC-S06 §2
    irrigation = {
        "medium": item.medium,
        "moisture_method": item.moisture_method,
        "moisture": item.moisture,
        "dose": item.dose,
        "low_tank_pct": item.low_tank_pct if item.low_tank_pct is not None else 5.0,
        "actual_flow_ml": item.actual_flow_ml,
        "require_flow_feedback": False if item.require_flow_feedback is None else item.require_flow_feedback,
    }
    if item.water_source is not None:
        irrigation["water_source"] = item.water_source
    if item.water_level is not None:
        irrigation["water_level"] = item.water_level
    try:
        op = pump_sim.create_operation(
            event_id=item.event_id,
            farm=item.farm,
            plot=item.plot,
            crop=item.crop,
            stage=item.stage,
            environment=item.environment,
            irrigation=irrigation,
            simulation=item.simulation,
            simulation_confirmed=item.simulation_confirmed,
            now=datetime.now(timezone.utc),
            payload=item.payload,
        )
        return {
            "status": "already_exists" if op.get("duplicate") else "created",
            "operation": op,
            "simulated": True,
            "physical_pump_command": False,
            "actuation_enabled": False,
        }
    except TrustedTimezoneUnavailable as exc:
        raise HTTPException(status_code=503, detail="Trusted timezone unavailable") from exc
    except PumpSimulationError as exc:
        msg = str(exc)
        status = 409 if ("already recorded" in msg or "active simulated operation" in msg
                         or "already exists" in msg.lower()) else 422
        raise HTTPException(status_code=status, detail=msg) from exc
    except (PersistenceError, sqlite3.Error) as exc:
        raise HTTPException(status_code=503, detail="Pump simulation service unavailable") from exc
    except Exception as exc:
        log.exception("Pump simulation operation failed")
        raise HTTPException(status_code=500, detail="Internal pump simulation failure") from exc



@app.post("/api/v1/pump-simulation/operations/{operation_id}/transitions", tags=["Pump Simulation"])
def record_pump_simulation_transition(operation_id: str, item: TransitionPumpOperationIn, request: Request):
    """Record one lifecycle transition for a simulated pump operation.

    Strict state-machine transitions: acknowledge -> start -> stop -> confirm,
    plus explicit fail/cancel paths. Idempotent by event_id; the caller must
    supply the expected_version to prevent replay/concurrency abuse. Every
    mutation re-verifies the persisted authorized software-only simulation
    context (double opt-in literals + resource/crop/medium/method/environment match).
    """
    try:
        _record = pump_sim.get(operation_id, now=datetime.now(timezone.utc))
    except PumpSimulationError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    _rs.admit_record("pump:simulate", _record,
                     not_found=f"unknown operation {operation_id!r}")
    _rs.require_declared_match(_record, item.farm, item.plot,
                               not_found=f"unknown operation {operation_id!r}")
    try:
        op = pump_sim.transition(
            operation_id,
            event_type=item.event_type,
            event_id=item.event_id,
            expected_version=item.expected_version,
            simulation=item.simulation,
            simulation_confirmed=item.simulation_confirmed,
            now=datetime.now(timezone.utc),
            evidence=item.evidence,
            farm=item.farm,
            plot=item.plot,
        )
        return {
            "status": "duplicate" if op.get("duplicate") else "transition_recorded",
            "operation": op,
            "simulated": True,
            "physical_pump_command": False,
            "actuation_enabled": False,
        }
    except TrustedTimezoneUnavailable as exc:
        raise HTTPException(status_code=503, detail="Trusted timezone unavailable") from exc
    except PumpSimulationError as exc:
        msg = str(exc)
        status = 409 if ("terminal" in msg.lower() or "does not match" in msg.lower()
                          or "already recorded for a different operation" in msg.lower()
                          or "already used" in msg.lower()) else 422
        raise HTTPException(status_code=status, detail=msg) from exc
    except (PersistenceError, sqlite3.Error) as exc:
        raise HTTPException(status_code=503, detail="Pump simulation service unavailable") from exc
    except Exception as exc:
        log.exception("Pump simulation operation failed")
        raise HTTPException(status_code=500, detail="Internal pump simulation failure") from exc


@app.get("/api/v1/pump-simulation/operations/{operation_id}", tags=["Pump Simulation"])
def get_pump_simulation_operation(operation_id: str, farm: str | None = None,
                                  plot: str | None = None):
    try:
        _record = pump_sim.get(operation_id, now=datetime.now(timezone.utc))
        # ownership comes from the stored record; a caller-supplied scope must
        # match it and must itself be covered by membership
        if farm is not None or plot is not None:
            _rs.admit_scope("inventory:read", farm, plot)
            _rs.require_declared_match(_record, farm, plot,
                                       not_found=f"unknown operation {operation_id!r}")
        _rs.admit_record("inventory:read", _record,
                         not_found=f"unknown operation {operation_id!r}")
        return {"operation": pump_sim.get(operation_id, now=datetime.now(timezone.utc)),
                "simulated": True, "physical_pump_command": False, "actuation_enabled": False}
    except TrustedTimezoneUnavailable as exc:
        raise HTTPException(status_code=503, detail="Trusted timezone unavailable") from exc
    except PumpSimulationError as exc:
        msg = str(exc)
        status = 404 if "unknown operation" in msg.lower() else 422
        raise HTTPException(status_code=status, detail=msg) from exc


@app.get("/api/v1/pump-simulation/operations", tags=["Pump Simulation"])
def list_pump_simulation_operations(farm: str | None = None, plot: str | None = None,
                                    resource_key_query: str | None = None, status: str | None = None):
    # UX-CP05-C: a screen that shows one plot's irrigation history must be able to ask
    # for that plot. The declared scope is admitted against membership exactly as the
    # accounting route does it, and the canonical resource key is derived here rather
    # than accepted from the caller; a mismatched explicit key is refused.
    if farm is not None or plot is not None:
        _rs.admit_scope("inventory:read", farm, plot)
        key = resource_key(farm, plot)
        if resource_key_query is not None and resource_key_query != key:
            raise HTTPException(
                status_code=422,
                detail="resource_key does not match the supplied farm/plot scope")
        out = pump_sim.list_operations(resource_key=key, status=status)
        out = _rs.filter_records(out)
        return {"operations": out, "count": len(out),
                "simulated": True, "physical_pump_command": False, "actuation_enabled": False}
    # GC-S07 §4A: the *query* is constrained to the caller's authoritative scope
    # population, so other tenants' rows are never retrieved at all; the record
    # filter below then removes nothing but is kept as a defence in depth.
    if resource_key_query is None:
        _global, constraints = _rs.selection_constraints()
        out = pump_sim.list_operations(
            status=status, scope_constraints=None if _global else constraints)
    else:
        _rs.admit_scope("inventory:read", *_rs.split_resource_key(resource_key_query))
        out = pump_sim.list_operations(resource_key=resource_key_query, status=status)
    out = _rs.filter_records(out)
    return {"operations": out, "count": len(out),
            "simulated": True, "physical_pump_command": False, "actuation_enabled": False}


@app.get("/api/v1/pump-simulation/accounting", tags=["Pump Simulation"])
def get_pump_simulation_accounting(farm: str | None = None, plot: str | None = None,
                                    resource_key_query: str | None = None):
    """Accounting for one canonical (farm, plot) simulation resource.

    Resource identity is the canonical farm/plot scope only (single-resource
    per plot). Crop/medium/method/environment deliberately do NOT participate
    in resource identity — they are descriptive metadata, not a reset boundary.
    """
    if farm is None and plot is None and resource_key_query is not None:
        _rs.admit_scope("inventory:read", None, None)   # global lane: owner only
    try:
        if resource_key_query is not None:
            # Optional explicit key must match any supplied scope.
            if farm is None and plot is None:
                key = resource_key_query
            else:
                key = resource_key(farm, plot)
                if key != resource_key_query:
                    raise HTTPException(status_code=422, detail="resource_key does not match the supplied farm/plot scope")
        else:
            key = resource_key(farm, plot)
        accounting = pump_sim.accounting_for_resource(key, now=datetime.now(timezone.utc))
    except TrustedTimezoneUnavailable as exc:
        raise HTTPException(status_code=503, detail="Trusted timezone unavailable") from exc
    except PumpSimulationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"accounting": accounting,
            "simulated": True, "physical_pump_command": False, "actuation_enabled": False}




@app.get("/api/v1/irrigation/simulation-profiles", tags=["Pump Simulation"])
def list_irrigation_simulation_profiles():
    """The software-only simulation thresholds this deployment documents.

    Rule 4 refuses to decide when no simulation profile exists for the declared
    medium and moisture method. A screen that must not invent a threshold pair has
    to be able to read the pairs that do exist, with the honest label that they are
    provisional research placeholders and that no physical path is enabled.
    """
    from services.rule4_simulation import (APPROVAL_STATUS, ALLOWED_MODE,
                                           load_simulation_thresholds)
    try:
        profiles = load_simulation_thresholds()
    except Exception as exc:
        log.warning("Simulation threshold configuration unavailable: %s", exc)
        raise HTTPException(status_code=503,
                            detail="Simulation threshold configuration is unavailable") from exc
    return {
        "mode": ALLOWED_MODE,
        "approval_status": APPROVAL_STATUS,
        "verified": False,
        "production_actuation_enabled": False,
        "profiles": [
            {"profile_id": item["key"], "media": item["media"], "method": item["method"],
             "unit": item["unit"], "start": item["start"], "target": item["target"],
             "stop": item["stop"], "status": item["status"], "verified": item["verified"],
             "source": item["source"], "note": item.get("_note")}
            for item in profiles.values()
        ],
    }


# ---------------------------------------------------------------------------
# Vent Simulation (M3-E CP-03B) — software-only HTTP contract.
#
# Every mutation requires the strict literal simulation double opt-in
# (simulation=true and simulation_confirmed=true) and the correct farm/plot
# resource scope match. The server recomputes the common Rule 3 decision at
# creation and movement start; no caller-supplied decision, approval, policy,
# profile path, server time, state or hardware knob is accepted. The service
# is the single authority and the service itself enforces every rule.
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# CP03C-A raw HTTP validation helpers (checked BEFORE Pydantic coercion).
#
# Numeric evidence and scalar versions must arrive as actual finite JSON
# numbers / JSON integers. Booleans, numeric strings, NaN and ±Infinity are
# invalid at the boundary and are rejected with a controlled 422 — never
# coerced into plausible-looking values and never allowed to crash response
# serialization.
# ---------------------------------------------------------------------------

def _raw_json_number(value, field):
    """Validate a raw JSON number before Pydantic coercion.

    Rejects booleans (JSON true/false), strings (even numeric ones) and
    non-finite values (NaN/±Infinity, including integers too large to
    represent finitely). Returns the value as a finite float.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(
            f"{field} must be a finite JSON number (not a string or boolean)"
        )
    try:
        finite = math.isfinite(value)
    except OverflowError:
        finite = False
    if not finite:
        raise ValueError(
            f"{field} must be a finite number (NaN and Infinity are not valid evidence)"
        )
    return float(value)


def _reject_nonfinite_numbers(value, field):
    """Recursively reject NaN/±Infinity anywhere inside an evidence object."""
    if isinstance(value, float):
        try:
            finite = math.isfinite(value)
        except OverflowError:
            finite = False
        if not finite:
            raise ValueError(
                f"{field} must not contain non-finite numbers (NaN/Infinity)"
            )
    elif isinstance(value, dict):
        for item in value.values():
            _reject_nonfinite_numbers(item, field)
    elif isinstance(value, list):
        for item in value:
            _reject_nonfinite_numbers(item, field)


def _json_safe(value):
    """Replace non-finite floats so validation-error payloads serialize under
    Starlette's allow_nan=False JSONResponse (a bare NaN in `input` would
    otherwise crash the 422 response into a 500)."""
    if isinstance(value, float):
        try:
            if not math.isfinite(value):
                return repr(value)
        except OverflowError:
            return repr(value)
        return value
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    return value


def _errors_contain_nonfinite(errors):
    """True when any validation error carries a non-finite float input."""
    if isinstance(errors, dict):
        for value in errors.values():
            if _errors_contain_nonfinite(value):
                return True
        return False
    if isinstance(errors, list):
        return any(_errors_contain_nonfinite(item) for item in errors)
    if isinstance(errors, float):
        try:
            return not math.isfinite(errors)
        except OverflowError:
            return True
    return False


@app.exception_handler(RequestValidationError)
async def _controlled_validation_error_handler(request, exc):
    """App-wide RequestValidationError handling (CP03C-A review finding 3).

    - Ordinary validation failures DELEGATE to FastAPI's own default handler,
      so non-vent (and every non-nonfinite) API validation response is
      byte-identical to stock FastAPI 0.165: status 422 with the standard
      ``{"detail": [...]}`` error list.
    - Only when an error carries a non-finite float (NaN/Infinity — which
      stock FastAPI cannot serialize and would turn into a 500) is the
      payload sanitized to a JSON-safe representation, keeping the
      controlled 422 for invalid vent evidence.
    """
    errors = exc.errors()
    if not _errors_contain_nonfinite(errors):
        return await _fastapi_default_validation_handler(request, exc)
    return JSONResponse(
        status_code=422,
        content=jsonable_encoder({"detail": _json_safe(errors)}),
    )


def _vent_iso_timestamp(value):
    if not isinstance(value, str):
        raise ValueError("timestamp must be a timezone-aware ISO datetime string")
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("timestamp must be a timezone-aware ISO datetime string") from exc
    return value


class VentMeasurementIn(BaseModel):
    """One measurement in a vent-simulation request.

    Explicit value/unit/timestamp/quality/source — never inferred; units and
    quality are preserved verbatim into the service. Outside units and bad
    timestamps/qualities fail fast at the HTTP boundary.
    """
    model_config = ConfigDict(extra="forbid")
    value: float
    unit: str
    timestamp: datetime
    quality: str
    source: str

    @field_validator("value", mode="before")
    @classmethod
    def _validate_value(cls, value):
        # Raw check BEFORE coercion: booleans, numeric strings and non-finite
        # values are invalid numeric evidence (CP03C-A).
        return _raw_json_number(value, "value")

    @field_validator("unit")
    @classmethod
    def _validate_unit(cls, value):
        if value not in ("°C", "%RH"):
            raise ValueError("unit must be '°C' or '%RH'")
        return value

    @field_validator("timestamp", mode="before")
    @classmethod
    def _raw_timestamp(cls, value):
        return _vent_iso_timestamp(value)

    @field_validator("timestamp")
    @classmethod
    def _validate_timestamp(cls, value):
        if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timestamp must be a timezone-aware datetime")
        return value

    @field_validator("quality")
    @classmethod
    def _validate_quality(cls, value):
        if value not in ("ok", "good"):
            raise ValueError("quality must be 'ok' or 'good'")
        return value

    @field_validator("source")
    @classmethod
    def _validate_source(cls, value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("source (provenance) is required")
        return value.strip()


class VentWeatherSafetyIn(BaseModel):
    """Explicit weather-safety evidence for one scope.

    Hazard state is an explicit label, never a numeric threshold. Scope and
    evidence are bound to the request's farm/plot scope (never inferred).
    """
    model_config = ConfigDict(extra="forbid")
    provenance: str
    hazard_state: str
    quality: str
    timestamp: datetime
    scope: dict[str, Any]
    wind_speed_m_s: float | None = None
    rain_mm: float | None = None

    @field_validator("provenance")
    @classmethod
    def _validate_provenance(cls, value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("provenance is required")
        return value.strip()

    @field_validator("hazard_state")
    @classmethod
    def _validate_hazard(cls, value):
        if value not in ("clear", "adverse", "unknown"):
            raise ValueError("hazard_state must be 'clear', 'adverse' or 'unknown'")
        return value

    @field_validator("quality")
    @classmethod
    def _validate_quality(cls, value):
        if value not in ("ok", "good"):
            raise ValueError("quality must be 'ok' or 'good'")
        return value

    @field_validator("timestamp", mode="before")
    @classmethod
    def _raw_timestamp(cls, value):
        return _vent_iso_timestamp(value)

    @field_validator("timestamp")
    @classmethod
    def _validate_timestamp(cls, value):
        if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timestamp must be a timezone-aware datetime")
        return value

    @field_validator("scope")
    @classmethod
    def _validate_scope_dict(cls, value):
        if not isinstance(value, dict) or set(value) != {"farm", "plot"}:
            raise ValueError("scope must contain exactly farm and plot")
        for label, part in (("farm", value.get("farm")), ("plot", value.get("plot"))):
            if not isinstance(part, str) or not part.strip():
                raise ValueError(f"scope must carry a non-empty {label}")
        return {"farm": value["farm"].strip(), "plot": value["plot"].strip()}

    @field_validator("wind_speed_m_s", "rain_mm", mode="before")
    @classmethod
    def _validate_weather_numbers(cls, value, info: ValidationInfo):
        # Raw check BEFORE coercion: absent/null stays allowed, but any
        # provided value must be an actual finite JSON number — booleans,
        # numeric strings, NaN and Infinity are rejected (CP03C-A).
        if value is None:
            return None
        return _raw_json_number(value, info.field_name)


class CycleVentSafetyIn(BaseModel):
    """Explicit safety evidence; model features do not supply provenance."""
    model_config = ConfigDict(extra="forbid")
    window: str | None = None
    air_t: VentMeasurementIn | None = None
    air_rh: VentMeasurementIn | None = None
    outside_t: VentMeasurementIn | None = None
    outside_rh: VentMeasurementIn | None = None
    weather_safety: VentWeatherSafetyIn | None = None

    @field_validator("window")
    @classmethod
    def _window(cls, value):
        if value is None:
            return None
        value = value.strip().lower()
        if value not in ("a", "b", "legacy"):
            raise ValueError("window must be one of a|b|legacy")
        return value


CycleContext.model_rebuild()


def _scope_parts(farm, plot):
    if not isinstance(farm, str) or not isinstance(plot, str) or not farm.strip() or not plot.strip():
        raise ValueError("farm and plot are required non-empty strings (scope required)")
    return farm.strip(), plot.strip()


def _strict_raw_bool(value, field):
    """Raw JSON boolean only — never coerced from 1/0/'true'/1.0
    (CP04A-R3: validated BEFORE Pydantic coercion)."""
    if not isinstance(value, bool):
        raise ValueError(f"{field} must be a JSON boolean (true/false)")
    return value


def _strict_raw_duration(value):
    """Raw finite number only — never coerced from strings/booleans;
    nonfinite values (NaN/Infinity) rejected (CP04A-R3)."""
    return _raw_json_number(value, "duration_s")


def _strict_raw_expected_version(value):
    """Raw strict positive integer only — bools, floats (even 2.0) and
    strings rejected (CP04A-R3)."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError("expected_version must be a positive integer")
    return value


class ActivateOverrideIn(BaseModel):
    """CP04A persistent manual override activation (simulation-only).

    ``window`` is REQUIRED and explicit — 'a', 'b' or 'group'; a
    windowless request is rejected by validation and never silently
    expanded to both windows. ``operator`` is DECLARED simulation
    context, never authenticated authorization.
    """
    model_config = ConfigDict(extra="forbid")
    event_id: str
    farm: str
    plot: str
    window: str
    requested_position: str
    operator: str
    reason: str
    duration_s: float
    simulation: bool
    simulation_confirmed: bool

    @field_validator("simulation", "simulation_confirmed", mode="before")
    @classmethod
    def _raw_bool_flags(cls, value):
        return _strict_raw_bool(value, "simulation flags")

    @field_validator("duration_s", mode="before")
    @classmethod
    def _raw_duration(cls, value):
        return _strict_raw_duration(value)


class ReleaseOverrideIn(BaseModel):
    """CP04A override release — idempotent by event_id, version-checked,
    scope-isolated (CP04A-R3): declared farm/plot/window must exactly
    match the stored override."""
    model_config = ConfigDict(extra="forbid")
    event_id: str
    farm: str
    plot: str
    window: str
    operator: str | None = None
    expected_version: int
    simulation: bool
    simulation_confirmed: bool

    @field_validator("simulation", "simulation_confirmed", mode="before")
    @classmethod
    def _raw_bool_flags(cls, value):
        return _strict_raw_bool(value, "simulation flags")

    @field_validator("expected_version", mode="before")
    @classmethod
    def _raw_expected_version(cls, value):
        return _strict_raw_expected_version(value)


class InitializeVentIn(BaseModel):
    """Explicit synthetic-state initialization request."""
    model_config = ConfigDict(extra="forbid")
    event_id: str
    farm: str
    plot: str
    window: str | None = None
    state: str
    quality: str = "ok"
    initialization_evidence: dict[str, Any]
    simulation: bool
    simulation_confirmed: bool

    @field_validator("window")
    @classmethod
    def _validate_window_field(cls, value):
        # CP03C-B: explicit window targeting — strict canonical identity,
        # never silently defaulted (a wrong window would authorize the
        # wrong physical actuator).
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip():
            raise ValueError("window must be a non-empty string when provided")
        canonical = value.strip().lower()
        if canonical not in ("a", "b", "legacy"):
            raise ValueError("window must be one of a|b|legacy when provided")
        return canonical

    @field_validator("event_id")
    @classmethod
    def _validate_event_id(cls, value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("event_id is required")
        return value.strip()

    @field_validator("state")
    @classmethod
    def _validate_state(cls, value):
        if value not in ("open", "closed"):
            raise ValueError("state must be 'open' or 'closed'")
        return value

    @field_validator("quality")
    @classmethod
    def _validate_quality(cls, value):
        if value not in ("ok", "uncertain"):
            raise ValueError("quality must be 'ok' or 'uncertain'")
        return value

    @field_validator("initialization_evidence")
    @classmethod
    def _validate_evidence(cls, value):
        if not isinstance(value, dict) or not value:
            raise ValueError("explicit synthetic initial-state evidence is required (object)")
        # Non-finite numbers inside evidence would later crash persisted
        # reads/fingerprints — reject them at the boundary (CP03C-A).
        _reject_nonfinite_numbers(value, "initialization_evidence")
        if not any(isinstance(v, bool) and v for v in value.values()) and not value.get("provenance"):
            pass
        return value

    @field_validator("simulation", "simulation_confirmed", mode="before")
    @classmethod
    def _validate_opt_in(cls, value):
        # Literal booleans only — before-validators receive the raw JSON value,
        # so strings/ints/truthy values are rejected rather than coerced.
        if value is not True:
            raise ValueError("simulation and simulation_confirmed must both be literal true")
        return value


class EvaluateVentIn(BaseModel):
    """Read-only Rule 3 evaluation request (never a mutation)."""
    model_config = ConfigDict(extra="forbid")
    farm: str
    plot: str
    window: str | None = None
    crop: str
    stage: str
    environment: str = "greenhouse"
    air_t: VentMeasurementIn
    air_rh: VentMeasurementIn
    outside_t: VentMeasurementIn | None = None
    outside_rh: VentMeasurementIn | None = None
    weather_safety: VentWeatherSafetyIn

    @field_validator("window")
    @classmethod
    def _validate_window_field(cls, value):
        # CP03C-B: explicit window targeting — strict canonical identity,
        # never silently defaulted (a wrong window would authorize the
        # wrong physical actuator).
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip():
            raise ValueError("window must be a non-empty string when provided")
        canonical = value.strip().lower()
        if canonical not in ("a", "b", "legacy"):
            raise ValueError("window must be one of a|b|legacy when provided")
        return canonical

    @field_validator("environment")
    @classmethod
    def _validate_environment(cls, value):
        if value != "greenhouse":
            raise ValueError("the vent simulation lane requires 'greenhouse' environment")
        return value

    @field_validator("crop", "stage")
    @classmethod
    def _validate_required_string(cls, value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("crop and stage are required non-empty strings")
        return value.strip()


class ObserveVentSafetyIn(BaseModel):
    """Read-only observation; operation context comes from the server."""
    model_config = ConfigDict(extra="forbid")
    farm: str
    plot: str
    window: str | None = None
    air_t: VentMeasurementIn
    air_rh: VentMeasurementIn
    outside_t: VentMeasurementIn | None = None
    outside_rh: VentMeasurementIn | None = None
    weather_safety: VentWeatherSafetyIn

    @field_validator("farm", "plot")
    @classmethod
    def _scope_required(cls, value):
        if not value.strip():
            raise ValueError("scope requires non-empty farm and plot")
        return value.strip()

    @field_validator("window")
    @classmethod
    def _window(cls, value):
        if value is None:
            return None
        value = value.strip().lower()
        if value not in ("a", "b", "legacy"):
            raise ValueError("window must be one of a|b|legacy")
        return value

    @model_validator(mode="after")
    def _units(self):
        for name, unit in (("air_t", "°C"), ("air_rh", "%RH"),
                           ("outside_t", "°C"), ("outside_rh", "%RH")):
            reading = getattr(self, name)
            if reading is not None and reading.unit != unit:
                raise ValueError(f"{name} unit must be {unit}")
        return self


class CreateVentOperationIn(BaseModel):
    """Create a movement-authority operation from server-recomputed evidence."""
    model_config = ConfigDict(extra="forbid")
    event_id: str
    farm: str
    plot: str
    window: str | None = None
    crop: str
    stage: str
    environment: str = "greenhouse"
    air_t: VentMeasurementIn
    air_rh: VentMeasurementIn
    outside_t: VentMeasurementIn | None = None
    outside_rh: VentMeasurementIn | None = None
    weather_safety: VentWeatherSafetyIn
    desired_state: str | None = None
    # CP04A: manual operations are bound to their authorizing override;
    # omitted/None keeps the automatic authorization path.
    manual_override_id: str | None = None
    simulation: bool
    simulation_confirmed: bool

    @field_validator("window")
    @classmethod
    def _validate_window_field(cls, value):
        # CP03C-B: explicit window targeting — strict canonical identity,
        # never silently defaulted (a wrong window would authorize the
        # wrong physical actuator).
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip():
            raise ValueError("window must be a non-empty string when provided")
        canonical = value.strip().lower()
        if canonical not in ("a", "b", "legacy"):
            raise ValueError("window must be one of a|b|legacy when provided")
        return canonical

    @field_validator("event_id")
    @classmethod
    def _validate_event_id(cls, value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("event_id is required")
        return value.strip()

    @field_validator("environment")
    @classmethod
    def _validate_environment(cls, value):
        if value != "greenhouse":
            raise ValueError("the vent simulation lane requires 'greenhouse' environment")
        return value

    @field_validator("desired_state")
    @classmethod
    def _validate_desired_state(cls, value):
        if value is not None and value not in ("open", "closed"):
            raise ValueError("desired_state must be 'open' or 'closed' when provided")
        return value

    @field_validator("simulation", "simulation_confirmed", mode="before")
    @classmethod
    def _validate_opt_in(cls, value):
        # Literal booleans only — before-validators receive the raw JSON value,
        # so strings/ints/truthy values are rejected rather than coerced.
        if value is not True:
            raise ValueError("simulation and simulation_confirmed must both be literal true")
        return value

    @field_validator("crop", "stage")
    @classmethod
    def _validate_required_string(cls, value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("crop and stage are required non-empty strings")
        return value.strip()


class TransitionVentIn(BaseModel):
    """One lifecycle transition for a simulated vent operation.

    Event-specific allowlist: acknowledge/movement_start/result_pending/
    confirm/fail/cancel — nothing else. Unsupported lifecycle events and
    unexpected fields are rejected at the HTTP boundary.
    """
    model_config = ConfigDict(extra="forbid")
    event_id: str
    event_type: str
    expected_version: int
    farm: str
    plot: str
    window: str | None = None
    simulation: bool
    simulation_confirmed: bool
    # movement_start evidence
    air_t: VentMeasurementIn | None = None
    air_rh: VentMeasurementIn | None = None
    outside_t: VentMeasurementIn | None = None
    outside_rh: VentMeasurementIn | None = None
    weather_safety: VentWeatherSafetyIn | None = None
    # confirm evidence
    reported_state: str | None = None
    reported_quality: str | None = None
    evidence_timestamp: datetime | None = None
    provenance: str | None = None
    # fail
    reason: str | None = None
    evidence: dict[str, Any] | None = None

    @field_validator("window")
    @classmethod
    def _validate_window_field(cls, value):
        # CP03C-B: explicit window targeting — strict canonical identity,
        # never silently defaulted (a wrong window would authorize the
        # wrong physical actuator).
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip():
            raise ValueError("window must be a non-empty string when provided")
        canonical = value.strip().lower()
        if canonical not in ("a", "b", "legacy"):
            raise ValueError("window must be one of a|b|legacy when provided")
        return canonical

    @field_validator("event_id")
    @classmethod
    def _validate_event_id(cls, value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("event_id is required")
        return value.strip()

    @field_validator("event_type")
    @classmethod
    def _validate_event_type(cls, value):
        if value not in ("acknowledge", "movement_start", "result_pending", "confirm", "fail", "cancel"):
            raise ValueError("event_type must be one of acknowledge|movement_start|result_pending|confirm|fail|cancel")
        return value

    @field_validator("expected_version", mode="before")
    @classmethod
    def _validate_expected_version(cls, value):
        # Raw check BEFORE coercion: the documented contract is a positive
        # JSON integer — no booleans, no numeric strings, no floats
        # (M3_E_VENT_SIMULATION_API.md §2.4; CP03C-A).
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(
                "expected_version must be a positive JSON integer "
                "(not a string, boolean or float)"
            )
        if value < 1:
            raise ValueError("expected_version must be a positive integer")
        return value

    @field_validator("reported_state")
    @classmethod
    def _validate_reported_state(cls, value):
        if value is not None and value not in ("open", "closed"):
            raise ValueError("reported_state must be 'open' or 'closed' when provided")
        return value

    @field_validator("reported_quality")
    @classmethod
    def _validate_reported_quality(cls, value):
        if value is not None and value != "ok":
            raise ValueError("reported_quality must be 'ok' when provided")
        return value

    @field_validator("evidence_timestamp")
    @classmethod
    def _validate_evidence_timestamp(cls, value):
        if value is not None and (not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("evidence_timestamp must be a timezone-aware datetime when provided")
        return value

    @field_validator("provenance")
    @classmethod
    def _validate_provenance(cls, value):
        if value is not None and (not isinstance(value, str) or not value.strip()):
            raise ValueError("provenance must be a non-empty string when provided")
        return value.strip() if isinstance(value, str) else value

    @field_validator("reason")
    @classmethod
    def _validate_reason(cls, value):
        if value is not None and (not isinstance(value, str) or not value.strip()):
            raise ValueError("reason must be a non-empty string when provided")
        return value.strip() if isinstance(value, str) else value

    @field_validator("evidence", mode="before")
    @classmethod
    def _validate_evidence(cls, value):
        # Free-form evidence object: non-dict values are rejected by the field
        # type; non-finite numbers inside would crash intent fingerprinting —
        # reject them at the boundary (CP03C-A).
        if value is None or not isinstance(value, dict):
            return value
        _reject_nonfinite_numbers(value, "evidence")
        return value

    @field_validator("simulation", "simulation_confirmed", mode="before")
    @classmethod
    def _validate_opt_in(cls, value):
        # Literal booleans only — before-validators receive the raw JSON value,
        # so strings/ints/truthy values are rejected rather than coerced.
        if value is not True:
            raise ValueError("simulation and simulation_confirmed must both be literal true")
        return value

    @model_validator(mode="after")
    def _validate_event_fields(self):
        ev = self.event_type
        if ev in ("acknowledge", "result_pending"):
            for field in ("air_t", "air_rh", "outside_t", "outside_rh", "weather_safety",
                          "reported_state", "reported_quality", "evidence_timestamp",
                          "provenance", "reason", "evidence"):
                if getattr(self, field) is not None:
                    raise ValueError(f"{field} is not allowed for event_type={ev!r}")
        elif ev == "movement_start":
            for field in ("air_t", "air_rh", "weather_safety"):
                if getattr(self, field) is None:
                    raise ValueError(f"{field} is required for event_type='movement_start'")
            for field in ("reported_state", "reported_quality", "evidence_timestamp",
                          "provenance", "reason", "evidence"):
                if getattr(self, field) is not None:
                    raise ValueError(f"{field} is not allowed for event_type='movement_start'")
        elif ev == "confirm":
            for field in ("reported_state", "reported_quality", "evidence_timestamp", "provenance"):
                if getattr(self, field) is None:
                    raise ValueError(f"{field} is required for event_type='confirm'")
            for field in ("air_t", "air_rh", "outside_t", "outside_rh", "weather_safety",
                          "reason", "evidence"):
                if getattr(self, field) is not None:
                    raise ValueError(f"{field} is not allowed for event_type='confirm'")
        elif ev == "fail":
            if not self.reason:
                raise ValueError("reason is required for event_type='fail'")
            for field in ("air_t", "air_rh", "outside_t", "outside_rh", "weather_safety",
                          "reported_state", "reported_quality", "evidence_timestamp",
                          "provenance"):
                if getattr(self, field) is not None:
                    raise ValueError(f"{field} is not allowed for event_type='fail'")
        elif ev == "cancel":
            for field in ("air_t", "air_rh", "outside_t", "outside_rh", "weather_safety",
                          "reported_state", "reported_quality", "evidence_timestamp",
                          "provenance", "evidence"):
                if getattr(self, field) is not None:
                    raise ValueError(f"{field} is not allowed for event_type='cancel'")
        return self


def _vent_readings(item):
    """Convert the HTTP measurement models into Reading objects, preserving
    value, unit, timestamp, quality and provenance verbatim."""
    if item is None:
        return None
    return Reading(value=item.value, unit=item.unit, timestamp=item.timestamp,
                   quality=item.quality, source=item.source)


def _vent_weather_dict(item):
    return {
        "provenance": item.provenance,
        "hazard_state": item.hazard_state,
        "quality": item.quality,
        "timestamp": item.timestamp.isoformat(),
        "scope": {"farm": item.scope["farm"], "plot": item.scope["plot"]},
        "wind_speed_m_s": item.wind_speed_m_s,
        "rain_mm": item.rain_mm,
    }


def _vent_world_out(payload, *, status, scope, window=None):
    scope_out = {"farm": scope[0], "plot": scope[1]}
    if window is not None:
        # CP03C-B: the targeted window is echoed only when explicitly
        # requested — legacy response shapes stay byte-identical.
        scope_out["window"] = window
    out = {
        "status": status,
        "scope": scope_out,
        **payload,
        "simulated": True,
        "physical_vent_command": False,
        "actuation_enabled": False,
    }
    return out


def _window_query(window):
    """Validate an optional window query parameter (CP03C-B)."""
    if window is None:
        return None
    if not isinstance(window, str) or not window.strip():
        raise HTTPException(status_code=422, detail="window must be a non-empty string when provided")
    canonical = window.strip().lower()
    if canonical not in ("a", "b", "legacy"):
        raise HTTPException(status_code=422, detail="window must be one of a|b|legacy when provided")
    return canonical


def _strict_safety_query(request, allowed):
    keys = list(request.query_params.keys())
    if any(key not in allowed or len(request.query_params.getlist(key)) != 1 for key in keys):
        raise HTTPException(status_code=422, detail="unexpected or duplicate query parameter")


def _scope_for(item, where):
    farm, plot = item.farm, item.plot
    if not isinstance(farm, str) or not isinstance(plot, str) or not farm.strip() or not plot.strip():
        raise HTTPException(status_code=422, detail="farm and plot are required non-empty strings (scope required)")
    return farm.strip(), plot.strip()


def _vent_service_error(exc, *, operation_id=None, override_id=None):
    """Controlled client-error mapping; unexpected errors fail closed."""
    if not isinstance(exc, VentSimulationError):
        log.exception("Vent simulation service failed", exc_info=exc)
        if isinstance(exc, (PersistenceError, sqlite3.Error)):
            raise HTTPException(status_code=503, detail="Vent simulation service unavailable") from exc
        raise HTTPException(status_code=500, detail="Internal vent simulation failure") from exc
    msg = str(exc)
    low = msg.lower()
    if override_id is not None and (
        "unknown override" in low
        or "belongs to a different scope" in low
    ):
        # Unknown AND foreign-scope override ids share ONE controlled 404
        # detail (same no-existence-leak rule as operations).
        detail = (
            msg if "unknown override" in low
            else f"unknown override {override_id!r}"
        )
        raise HTTPException(status_code=404, detail=detail) from exc
    if operation_id is not None and (
        "unknown vent simulation operation" in low
        or "does not belong to this resource scope" in low
        or "operation not found for this resource" in low
    ):
        # Unknown AND foreign-scope operation ids share ONE controlled 404
        # detail (CP03C-A): the response is byte-identical for both, so a
        # caller can never learn whether another resource's operation exists.
        detail = (
            msg if "unknown vent simulation operation" in low
            else f"unknown vent simulation operation {operation_id!r}"
        )
        raise HTTPException(status_code=404, detail=detail) from exc
    if "already recorded" in low or "active simulated operation" in low or "already exists" in low \
       or "already used" in low or "terminal" in low or "other resource" in low \
       or "does not match the current operation version" in low \
       or "pending explicit reconciliation" in low \
       or "overlapping manual override" in low or "under manual override" in low \
       or "already released" in low or "activation deferred" in low \
       or "permits no new movement" in low or "version changed" in low \
       or "binding no longer" in low or "no longer authorizes" in low \
       or "expired authority" in low or "does not cover target window" in low \
       or "does not match expected_version" in low:
        raise HTTPException(status_code=409, detail=msg) from exc
    if isinstance(exc, VentSimulationError):
        raise HTTPException(status_code=422, detail=msg) from exc
    # Genuine storage/read failure — fail CLOSED with a controlled outcome.
    raise HTTPException(status_code=500, detail=f"Simulation lifecycle operation unavailable: {msg}") from exc


@app.post("/api/v1/vent-simulation/initialize", tags=["Vent Simulation"])
def initialize_vent_simulation(item: InitializeVentIn):
    farm, plot = _scope_for(item, "initialize")
    _rs.admit_scope("vent:simulate", farm, plot)          # GC-S06 §2
    try:
        out = vent_sim.initialize_state(
            farm=farm, plot=plot, window=item.window,
            state=item.state, quality=item.quality,
            initialization_evidence=item.initialization_evidence,
            event_id=item.event_id,
            simulation=item.simulation,
            simulation_confirmed=item.simulation_confirmed,
            now=_now_utc(),
        )
        return _vent_world_out(
            {"state": out},
            status="already_exists" if out.get("duplicate") else "initialized",
            scope=(farm, plot), window=item.window,
        )
    except Exception as exc:
        _vent_service_error(exc)


@app.post("/api/v1/vent-simulation/evaluate", tags=["Vent Simulation"])
def evaluate_vent_simulation(item: EvaluateVentIn, request: Request):
    _strict_safety_query(request, set())
    farm, plot = _scope_for(item, "evaluate")
    _rs.admit_scope("vent:simulate", farm, plot)          # GC-S06 §2
    weather = _vent_weather_dict(item.weather_safety)
    wscope = weather["scope"]
    if (wscope["farm"] or "").lower() != farm.lower() or (wscope["plot"] or "").lower() != plot.lower():
        raise HTTPException(status_code=422, detail="weather_safety scope does not match the request scope")
    try:
        # One authoritative server timestamp per evaluation (CP03C-A): the
        # same instant drives the state projection, the trusted-timezone
        # local daypart and the controller reference clock, so a tick of the
        # server clock can never be observed inconsistently within one
        # evaluation.
        now = _now_utc()
        report, fault = vent_sim.safety_snapshot(farm, plot, window=item.window, now=now)
        projection = vent_sim._controller_projection_from_report(report)
        local_dt = _local_daypart_dt(now, farm)
        decision = evaluate_vent_decision(
            crop=item.crop, stage=item.stage,
            local_dt=local_dt,
            environment=item.environment,
            air_t=_vent_readings(item.air_t),
            air_rh=_vent_readings(item.air_rh),
            outside_t=_vent_readings(item.outside_t) if item.outside_t is not None else None,
            outside_rh=_vent_readings(item.outside_rh) if item.outside_rh is not None else None,
            reported_state=projection,
            weather_safety=weather,
            farm=farm, plot=plot, window=item.window,
            reference_now=now,
        )
        return _vent_world_out(
            {"decision": decision, "fault_assessment": fault, "assessed_at": now.isoformat()},
            status="evaluated",
            scope=(farm, plot), window=item.window,
        )
    except Exception as exc:
        _vent_service_error(exc)


@app.post("/api/v1/vent-simulation/operations", tags=["Vent Simulation"])
def create_vent_simulation_operation(item: CreateVentOperationIn):
    farm, plot = _scope_for(item, "operations")
    _rs.admit_scope("vent:simulate", farm, plot)          # GC-S06 §2
    weather = _vent_weather_dict(item.weather_safety)
    wscope = weather["scope"]
    if (wscope["farm"] or "").lower() != farm.lower() or (wscope["plot"] or "").lower() != plot.lower():
        raise HTTPException(status_code=422, detail="weather_safety scope does not match the request scope")
    try:
        op = vent_sim.create_operation(
            event_id=item.event_id,
            farm=farm, plot=plot, window=item.window,
            crop=item.crop, stage=item.stage, environment=item.environment,
            air_t=_vent_readings(item.air_t),
            air_rh=_vent_readings(item.air_rh),
            outside_t=_vent_readings(item.outside_t) if item.outside_t is not None else None,
            outside_rh=_vent_readings(item.outside_rh) if item.outside_rh is not None else None,
            weather_safety=weather,
            desired_state=item.desired_state,
            manual_override_id=item.manual_override_id,
            simulation=item.simulation,
            simulation_confirmed=item.simulation_confirmed,
            now=_now_utc(),
        )
        return _vent_world_out(
            {"operation": op},
            status="already_exists" if op.get("duplicate") else "created",
            scope=(farm, plot), window=item.window,
        )
    except Exception as exc:
        # Unknown AND foreign-scope override ids share ONE controlled
        # 404 detail on manual creation too (CP04A-R3) — no foreign
        # farm/plot data is ever exposed.
        _vent_service_error(exc, override_id=item.manual_override_id)


@app.post("/api/v1/vent-simulation/operations/{operation_id}/transitions", tags=["Vent Simulation"])
def transition_vent_simulation_operation(operation_id: str, item: TransitionVentIn):
    farm, plot = _scope_for(item, "transitions")
    _rs.admit_scope("vent:simulate", farm, plot)          # GC-S06 §2
    weather = _vent_weather_dict(item.weather_safety) if item.weather_safety is not None else None
    if weather is not None:
        wscope = weather["scope"]
        if (wscope["farm"] or "").lower() != farm.lower() or (wscope["plot"] or "").lower() != plot.lower():
            raise HTTPException(status_code=422, detail="weather_safety scope does not match the request scope")
    try:
        if item.event_type == "acknowledge":
            out = vent_sim.acknowledge_operation(
                event_id=item.event_id, operation_id=operation_id,
                farm=farm, plot=plot, window=item.window,
                expected_version=item.expected_version,
                simulation=item.simulation, simulation_confirmed=item.simulation_confirmed,
                now=_now_utc())
        elif item.event_type == "movement_start":
            out = vent_sim.start_operation(
                event_id=item.event_id, operation_id=operation_id,
                farm=farm, plot=plot, window=item.window,
                expected_version=item.expected_version,
                air_t=_vent_readings(item.air_t),
                air_rh=_vent_readings(item.air_rh),
                outside_t=_vent_readings(item.outside_t) if item.outside_t is not None else None,
                outside_rh=_vent_readings(item.outside_rh) if item.outside_rh is not None else None,
                weather_safety=weather,
                simulation=item.simulation, simulation_confirmed=item.simulation_confirmed,
                now=_now_utc())
        elif item.event_type == "result_pending":
            out = vent_sim.mark_result_pending(
                event_id=item.event_id, operation_id=operation_id,
                farm=farm, plot=plot, window=item.window,
                expected_version=item.expected_version,
                simulation=item.simulation, simulation_confirmed=item.simulation_confirmed,
                now=_now_utc())
        elif item.event_type == "confirm":
            out = vent_sim.confirm_result(
                event_id=item.event_id, operation_id=operation_id,
                farm=farm, plot=plot, window=item.window,
                expected_version=item.expected_version,
                reported_state=item.reported_state, reported_quality=item.reported_quality,
                evidence_timestamp=item.evidence_timestamp, provenance=item.provenance,
                simulation=item.simulation, simulation_confirmed=item.simulation_confirmed,
                now=_now_utc())
        elif item.event_type == "fail":
            out = vent_sim.fail_operation(
                event_id=item.event_id, operation_id=operation_id,
                farm=farm, plot=plot, window=item.window,
                expected_version=item.expected_version,
                reason=item.reason, evidence=item.evidence,
                simulation=item.simulation, simulation_confirmed=item.simulation_confirmed,
                now=_now_utc())
        else:  # cancel
            out = vent_sim.cancel_operation(
                event_id=item.event_id, operation_id=operation_id,
                farm=farm, plot=plot, window=item.window,
                expected_version=item.expected_version,
                reason=item.reason,
                simulation=item.simulation, simulation_confirmed=item.simulation_confirmed,
                now=_now_utc())
        status = "duplicate" if out.get("duplicate") else (out.get("status") or "transition_recorded")
        return _vent_world_out(
            {"operation": out},
            status=status,
            scope=(farm, plot), window=item.window,
        )
    except Exception as exc:
        _vent_service_error(exc, operation_id=operation_id)


@app.post("/api/v1/vent-simulation/operations/{operation_id}/safety", tags=["Vent Simulation"])
def observe_vent_operation_safety(operation_id: str, item: ObserveVentSafetyIn, request: Request):
    _strict_safety_query(request, set())
    farm, plot = _scope_for(item, "safety")
    _rs.admit_scope("vent:simulate", farm, plot)          # GC-S06 §2
    weather = _vent_weather_dict(item.weather_safety)
    wscope = weather["scope"]
    if wscope["farm"].lower() != farm.lower() or wscope["plot"].lower() != plot.lower():
        raise HTTPException(status_code=422, detail="weather_safety scope does not match the request scope")
    try:
        now = _now_utc()
        observation = vent_sim.assess_operation_safety(
            operation_id=operation_id, farm=farm, plot=plot, window=item.window,
            air_t=_vent_readings(item.air_t), air_rh=_vent_readings(item.air_rh),
            outside_t=_vent_readings(item.outside_t), outside_rh=_vent_readings(item.outside_rh),
            weather_safety=weather, now=now)
        return _vent_world_out({"observation": observation, "assessed_at": now.isoformat()},
                               status="observed", scope=(farm, plot), window=item.window)
    except Exception as exc:
        _vent_service_error(exc, operation_id=operation_id)


@app.get("/api/v1/vent-simulation/operations/{operation_id}", tags=["Vent Simulation"])
def get_vent_simulation_operation(operation_id: str, farm: str | None = None, plot: str | None = None,
                                  window: str | None = None):
    if not isinstance(farm, str) or not isinstance(plot, str) or not farm.strip() or not plot.strip():
        raise HTTPException(status_code=422, detail="farm and plot are required non-empty strings (scope required)")
    farm, plot = farm.strip(), plot.strip()
    window = _window_query(window)
    try:
        # Read-only projection through the same service that owns the state
        # (CP03C-A): unknown and foreign-scope ids share one controlled 404
        # detail (no existence leak); a due deadline is presented side by side
        # with the persisted status (never silently rewritten); the read never
        # mutates storage and never authorizes movement. An explicitly
        # targeted window must match the operation (CP03C-B).
        op = vent_sim.project_operation(operation_id, farm=farm, plot=plot,
                                        window=window, now=_now_utc())
        if op is None:
            raise HTTPException(status_code=404, detail=f"unknown vent simulation operation {operation_id!r}")
        return _vent_world_out(
            {"operation": op},
            status="read",
            scope=(farm, plot), window=window,
        )
    except HTTPException:
        raise
    except Exception as exc:
        _vent_service_error(exc, operation_id=operation_id)


@app.get("/api/v1/vent-simulation/state", tags=["Vent Simulation"])
def get_vent_simulation_state(request: Request, farm: str | None = None, plot: str | None = None,
                              window: str | None = None):
    _strict_safety_query(request, {"farm", "plot", "window"})
    if not isinstance(farm, str) or not isinstance(plot, str) or not farm.strip() or not plot.strip():
        raise HTTPException(status_code=422, detail="farm and plot are required non-empty strings (scope required)")
    farm, plot = farm.strip(), plot.strip()
    window = _window_query(window)
    try:
        # window absent => GROUP when any physical window exists, otherwise
        # the legacy lane (CP03C-B read semantics).
        now = _now_utc()
        out, fault = vent_sim.safety_snapshot(farm, plot, window=window, now=now)
        return _vent_world_out(
            {"state": out, "fault_assessment": fault, "assessed_at": now.isoformat()},
            status="read",
            scope=(farm, plot), window=window,
        )
    except Exception as exc:
        _vent_service_error(exc)


@app.post("/api/v1/vent-simulation/overrides", tags=["Vent Simulation"])
def activate_vent_override(item: ActivateOverrideIn):
    """Activate a persistent manual override (CP04A, simulation-only)."""
    farm, plot = _scope_for(item, "overrides")
    _rs.admit_scope("vent:simulate", farm, plot)          # GC-S06 §2
    try:
        out = vent_sim.activate_override(
            farm=farm, plot=plot, window=item.window,
            requested_position=item.requested_position,
            operator=item.operator, reason=item.reason,
            duration_s=item.duration_s, event_id=item.event_id,
            simulation=item.simulation,
            simulation_confirmed=item.simulation_confirmed,
            now=_now_utc(),
        )
        return _vent_world_out(
            {"override": out},
            status="duplicate" if out.get("duplicate") else "activated",
            scope=(farm, plot), window=item.window,
        )
    except Exception as exc:
        _vent_service_error(exc)


@app.post("/api/v1/vent-simulation/overrides/{override_id}/release",
          tags=["Vent Simulation"])
def release_vent_override(override_id: str, item: ReleaseOverrideIn):
    """Release an active override — idempotent, version-checked (CP04A)."""
    _rs.admit_scope("vent:simulate", item.farm, item.plot)     # GC-S06 §2
    try:
        out = vent_sim.release_override(
            override_id=override_id, event_id=item.event_id,
            farm=item.farm, plot=item.plot, window=item.window,
            operator=item.operator, expected_version=item.expected_version,
            simulation=item.simulation,
            simulation_confirmed=item.simulation_confirmed,
            now=_now_utc(),
        )
        return _vent_world_out(
            {"override": out},
            status="duplicate" if out.get("duplicate") else "released",
            scope=(out["farm"], out["plot"]), window=out["scope"],
        )
    except Exception as exc:
        _vent_service_error(exc, override_id=override_id)


@app.get("/api/v1/vent-simulation/overrides/{override_id}",
         tags=["Vent Simulation"])
def get_vent_override(override_id: str, farm: str | None = None,
                      plot: str | None = None):
    """Read-only override status — never mutates storage (CP04A)."""
    if not isinstance(farm, str) or not isinstance(plot, str) or not farm.strip() or not plot.strip():
        raise HTTPException(status_code=422, detail="farm and plot are required non-empty strings (scope required)")
    farm, plot = farm.strip(), plot.strip()
    try:
        view = vent_sim.get_override(override_id, now=_now_utc())
        # Compare against the NORMALIZED stored scope (same normalization
        # the service applies on writes).
        if (view["farm"] != farm.strip().lower()
                or view["plot"] != plot.strip().lower()):
            # Unknown AND foreign-scope ids share ONE controlled 404.
            raise HTTPException(status_code=404,
                                detail=f"unknown override {override_id!r}")
        return _vent_world_out(
            {"override": view},
            status=view["status"],
            scope=(farm, plot), window=view["scope"],
        )
    except HTTPException:
        raise
    except Exception as exc:
        _vent_service_error(exc, override_id=override_id)


@app.get("/api/v1/vent-simulation/overrides", tags=["Vent Simulation"])
def list_vent_overrides(farm: str | None = None, plot: str | None = None,
                        scope: str | None = None):
    """Read-only override listing filtered by normalized scope (CP04A)."""
    if not isinstance(farm, str) or not isinstance(plot, str) or not farm.strip() or not plot.strip():
        raise HTTPException(status_code=422, detail="farm and plot are required non-empty strings (scope required)")
    farm, plot = farm.strip(), plot.strip()
    try:
        views = vent_sim.list_overrides(farm=farm, plot=plot, scope=scope,
                                        now=_now_utc())
        return _vent_world_out(
            {"overrides": views},
            status="read",
            scope=(farm, plot), window=scope,
        )
    except Exception as exc:
        _vent_service_error(exc)




def _record_accepted_reading(*, farm, plot, merged, sensor_data, external, origin,
                             sequence) -> dict | None:
    """Write one **accepted** reading to the durable ledger (UX-CP03-A).

    Called only after the six-sample buffer admitted the sample, so a rejected reading can
    never reach the ledger. Provenance is decided per feature from what actually arrived: the
    keys the sensor manager produced came from the field packet, and everything else the
    merger filled in came from an external provider. Nothing is guessed and nothing is
    back-filled — a reading without a farm and plot scope has no address and is not stored
    (the legacy default buffer stays exactly as it was).
    """
    if not (farm and plot):
        return None
    try:
        from data_collection.data_merger import expected_units

        values = {key: value for key, value in merged.items() if key != "timestamp"}
        # The sensor manager folds the caller's `external` block into its own output, so the
        # merged dict cannot answer "where did this number come from". The request can: a
        # feature the caller put in `external` came from an external provider, and a feature
        # the packet carried in its own fields came from the field.
        external_features = {key for key in (external or {})
                             if key in values}
        packet_features = {key for key in sensor_data if key != "timestamp"} - external_features
        provenance = {feature: (observations.SOURCE_SENSOR
                                if feature in packet_features
                                else observations.SOURCE_EXTERNAL)
                      for feature in values}
        row = observation_history.record(
            farm=farm, plot=plot, observed_at=merged["timestamp"],
            values=values, units=expected_units(), provenance=provenance,
            origin=origin or observations.ORIGIN_UNSPECIFIED, sequence=sequence)
        # `stored` is False when this exact instant was already in the ledger: re-delivery is
        # idempotent, and the caller is told which of the two happened rather than being left
        # to count rows.
        return {"observationId": row["observationId"], "sequence": row["sequence"],
                "origin": row["origin"], "observedAtUtc": row["observedAtUtc"],
                "stored": row.get("stored", True)}
    except Exception as exc:  # the model path must not fail because the ledger did
        log.warning("Observation history write refused: %s", exc)
        return None


def _ingest_reading(item: ReadingIn) -> dict:
    payload = item.model_dump()
    external = payload.pop("external", {})
    farm = payload.pop("farm", None)
    plot = payload.pop("plot", None)
    origin = payload.pop("origin", None)
    timestamp = payload.get("timestamp") or datetime.now(timezone.utc)
    payload["timestamp"] = timestamp
    scope_buffer = _buffer_for(farm, plot)
    with lock:
        sensor_data = sensors.process_reading(payload, external_data=external)
        provider_data = apis.fetch_all()
        merged = merger.merge(sensor_data, provider_data)
        try:
            scope_buffer.add_reading(merged)
        except ReadingIntervalRestarted as exc:
            # The buffer restarted *with* this reading, so the sample was accepted: it is
            # recorded, and the restart is reported to the caller afterwards. The discarded
            # buffer is a model-input event; it never rewrites history.
            recorded = _record_accepted_reading(farm=farm, plot=plot, merged=merged,
                                                sensor_data=sensor_data, external=external,
                                                origin=origin, sequence=len(scope_buffer))
            # The 202 says this reading was accepted. It therefore travels with the receipt:
            # a caller that reads "stored" and no observation id cannot tell a history write
            # from a buffer-only event.
            exc.observation = recorded
            raise
        recorded = _record_accepted_reading(farm=farm, plot=plot, merged=merged,
                                            sensor_data=sensor_data, external=external,
                                            origin=origin, sequence=len(scope_buffer))
        body = {
            "status": "ready" if scope_buffer.is_ready() else "collecting",
            "readings_collected": len(scope_buffer),
            "readings_required": REQUIRED_READINGS,
            "timestamp": timestamp.isoformat(),
            "scope": {"farm": farm, "plot": plot},
        }
        if recorded is not None:
            body["observation"] = recorded
        return body


def _restart_acknowledgment(exc: ReadingIntervalRestarted, farm: str | None = None,
                             plot: str | None = None) -> dict:
    """Explicitly acknowledge the new buffer state after a cadence break."""
    with lock:
        count = len(_buffer_for(farm, plot))
    scope_note = {"farm": farm, "plot": plot} if (farm or plot) else None
    body = {
        "status": "buffer_restarted",
        "reason": "irregular_reading_interval",
        "message": str(exc),
        "current_reading_stored": True,
        "observation": getattr(exc, "observation", None),
        "previous_buffer_discarded": True,
        "readings_collected": count,
        "readings_required": REQUIRED_READINGS,
    }
    if scope_note is not None:
        body["scope"] = scope_note
    return body


@app.post("/api/v1/readings")
def add_reading(item: ReadingIn, request: Request):
    # GC-S09 §2: the identifier-only device path was removed. Device authority is
    # established only from a network-authenticated transport principal at the
    # connected ingress boundary, never from a header on this route.
    try:
        return _ingest_reading(item)
    except ReadingIntervalRestarted as exc:
        return JSONResponse(status_code=202, content=_restart_acknowledgment(exc, item.farm, item.plot))
    except Exception as exc:
        log.warning("Reading rejected: %s", exc)
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/readings/batch")
def add_readings_batch(items: list[ReadingIn] = Body(..., min_length=1, max_length=100)):
    """Upload chronological samples. A cadence restart returns HTTP 202 and
    stops processing the rest of the batch; earlier samples may be discarded.
    """
    results = []
    for index, item in enumerate(items):
        try:
            results.append(_ingest_reading(item))
        except ReadingIntervalRestarted as exc:
            response = _restart_acknowledgment(exc, item.farm, item.plot)
            response.update({
                "index": index,
                "accepted_before_restart": len(results),
                "remaining_items_not_processed": len(items) - index - 1,
            })
            return JSONResponse(status_code=202, content=response)
        except Exception as exc:
            with lock:
                count = len(_buffer_for(item.farm, item.plot))
            raise HTTPException(
                status_code=422,
                detail={
                    "index": index,
                    "message": str(exc),
                    "accepted_before_error": len(results),
                    "current_reading_stored": False,
                    "readings_collected": count,
                },
            ) from exc
    return {"status": results[-1]["status"], "accepted": len(results), "results": results}


def _cycle_ventilation(context, *, now, trusted_local_dt, cycle_local_dt,
                       latest, rule3_result, forecast):
    """Read-only cycle advisory using one safety snapshot and existing Rule 3.

    Buffered scalar features have lost source quality and timestamps. They
    never become safety evidence: explicit safety readings must match the
    values and instant used by the existing cycle Rule 3. Unaligned readings
    are withheld from the controller rather than reusing unrelated factors.
    """
    evidence = context.ventilation_safety
    window = evidence.window if evidence else None
    alignment = []
    usable = {}
    latest_time = latest["timestamp"].astimezone(timezone.utc)
    same_time_context = (cycle_local_dt.astimezone(timezone.utc) == now.astimezone(timezone.utc))
    for field, feature in (("air_t", "Tair"), ("air_rh", "Rhair"),
                           ("outside_t", "Tout"), ("outside_rh", "Rhout")):
        item = getattr(evidence, field, None) if evidence else None
        if item is not None and (not same_time_context
                or item.value != latest[feature]
                or item.timestamp.astimezone(timezone.utc) != latest_time):
            alignment.append(field)
            item = None
        usable[field] = _vent_readings(item)
    weather = _vent_weather_dict(evidence.weather_safety) if evidence and evidence.weather_safety else None
    report = fault = None
    snapshot_available = False
    snapshot_failure_kind = None
    if context.farm and context.plot:
        try:
            report, fault = vent_sim.safety_snapshot(context.farm, context.plot,
                                                     window=window, now=now)
            snapshot_available = True
        except Exception as exc:
            # A missing authoritative snapshot cannot authorize movement. Keep
            # the established diagnostic decision while distinguishing defects.
            snapshot_failure_kind = ("service_unavailable" if isinstance(
                exc, (VentSimulationError, PersistenceError, sqlite3.Error)) else "internal_error")
            log.exception("Cycle ventilation safety snapshot failed")

    def evaluate(report_view, target_window):
        projection = (vent_sim._controller_projection_from_report(report_view)
                      if report_view is not None else None)
        return evaluate_vent_decision(
            crop=context.crop, stage=context.stage, environment=context.environment,
            local_dt=trusted_local_dt, reference_now=now,
            farm=context.farm, plot=context.plot, window=target_window,
            reported_state=projection, weather_safety=weather, forecast=forecast,
            rule3_result=rule3_result, **usable)

    decision = evaluate(report, window)
    windows = {}
    if report and report.get("group"):
        windows = {name: {"state": lane, "fault_assessment": fault["windows"][name],
                          "decision": evaluate(lane, name)}
                   for name, lane in report["windows"].items()}
    return {
        # Preserve the legacy envelope and frozen rule result. This decision
        # is advisory, not operation creation or authority to actuate.
        "device": "ventilation", "mode": "recommendation_only", "command": None,
        "source_decision": rule3_result, "executed": False,
        "reason": "Simulation advisory only; no movement operation or hardware command is issued.",
        "decision": decision, "state": report, "fault_assessment": fault,
        "windows": windows, "assessed_at": now.isoformat(),
        "safety_snapshot_available": snapshot_available,
        "failure_kind": snapshot_failure_kind,
        "unaligned_safety_readings": alignment,
        "trusted_cycle_time": same_time_context,
        "simulation_only": True, "physical_vent_command": False,
        "actuation_enabled": False,
    }


class ClimateComponentUnavailable(HTTPException):
    """Known optional climate component absence; preserves existing HTTP status."""


@app.post("/api/v1/cycle")
def run_cycle(context: CycleContext):
    global predictor, crop_router, models_loaded
    scope_buffer = _buffer_for(context.farm, context.plot)
    with lock:
        if not scope_buffer.is_ready():
            raise HTTPException(
                status_code=409,
                detail=f"Need {REQUIRED_READINGS} readings; currently have {len(scope_buffer)}",
            )
        if context.environment != "greenhouse":
            raise HTTPException(
                status_code=422,
                detail="This API version supports greenhouse only. Open-field modes are not implemented.",
            )
        try:
            history = scope_buffer.get_readings()
            latest = history[-1]
            now = _now_utc()
            latest_time = latest["timestamp"].astimezone(timezone.utc)
            latest_age = (now - latest_time).total_seconds()
            if latest_age < -30 or latest_age > MAX_INPUT_AGE_SECONDS:
                raise ClimateComponentUnavailable(
                    status_code=409,
                    detail=(
                        f"Latest model reading is not fresh ({latest_age:.1f}s old). "
                        f"Maximum allowed age is {MAX_INPUT_AGE_SECONDS}s."
                    ),
                )
            crop_id = str(context.crop).strip().lower()
            if not crop_id:
                raise HTTPException(status_code=422, detail="crop must be a non-empty crop id")
            if crop_router is None:
                from models.crop_model_router import CropModelRouter
                crop_router = CropModelRouter()
            registered_crop_ids = {
                item["id"] for item in crop_router.list_crops() if item["enabled"]
            }
            if crop_id not in registered_crop_ids:
                raise ClimateComponentUnavailable(status_code=422, detail=f"No enabled prediction model is registered for crop {crop_id!r}.")
            if crop_id == "tomato":
                # Preserve the original tomato pipeline and backward compatibility.
                if predictor is None:
                    from models.prediction_pipeline import PredictionPipeline
                    predictor = PredictionPipeline()
                # The global flag means any crop has loaded; it does not
                # establish that the separate tomato predictor is initialized.
                # Real pipelines expose is_loaded; keep compatibility with
                # older injected predictor implementations lacking that flag.
                if not getattr(predictor, "is_loaded", models_loaded):
                    predictor.load_components()
                    models_loaded = True
                try:
                    prediction = predictor.predict(history)
                except HTTPException:
                    raise
                except Exception as exc:
                    log.exception("Climate prediction failed")
                    raise HTTPException(status_code=500, detail="Internal climate prediction failure") from exc
            else:
                if crop_router is None:
                    from models.crop_model_router import CropModelRouter
                    crop_router = CropModelRouter()
                try:
                    prediction = crop_router.predict(crop_id, history)
                except HTTPException:
                    raise
                except Exception as exc:
                    log.exception("Climate prediction failed")
                    raise HTTPException(status_code=500, detail="Internal climate prediction failure") from exc
            models_loaded = True
            latest_ts = latest_time.isoformat()

            def reading(value, unit, source):
                return {
                    "value": value, "unit": unit,
                    "timestamp": latest_ts, "quality": "ok", "source": source,
                }

            readings = {
                "air_temperature": reading(latest["Tair"], "°C", "indoor_sensor"),
                "air_humidity": reading(latest["Rhair"], "%RH", "indoor_sensor"),
                "co2": reading(latest["CO2air"], "ppm", "indoor_sensor"),
                "outside_temperature": reading(latest["Tout"], "°C", "external_source"),
                "outside_humidity": reading(latest["Rhout"], "%RH", "external_source"),
            }
            if context.irrigation is not None:
                readings["soil_moisture"] = context.soil_moisture
                readings["water_level"] = context.water_level
            # P0-1: day/time boundaries derive in the trusted per-farm timezone,
            # never from the host system clock. An explicit context.local_datetime
            # (any zone) is converted to the trusted zone; omitted means "now".
            _trusted_tz_cycle = _trusted_farm_timezone(context.farm) or store.trusted_tz
            _raw_local = context.local_datetime if context.local_datetime is not None else now
            if _raw_local.tzinfo is None or _raw_local.utcoffset() is None:
                raise HTTPException(status_code=422, detail="local_datetime must include timezone information")
            local_dt = _raw_local.astimezone(_trusted_tz_cycle)
            if context.ppfd_series is not None and context.lux_series is not None:
                raise HTTPException(status_code=422, detail="Supply either ppfd_series or lux_series, not both")
            if context.ppfd_series is not None:
                store.add_light_samples("ppfd", context.ppfd_series, farm=context.farm, plot=context.plot)
            if context.lux_series is not None:
                store.add_light_samples("lux", context.lux_series, farm=context.farm, plot=context.plot)
            if context.ppfd_series is not None or context.lux_series is not None:
                light_kind = "ppfd" if context.ppfd_series is not None else "lux"
            else:
                # Prefer the previously established source for this local day.
                light_kind = "ppfd"
                if not store.get_light_samples("ppfd", local_dt.date(), local_dt.tzinfo,
                                               since=now - timedelta(hours=24), until=now,
                                               farm=context.farm, plot=context.plot):
                    light_kind = "lux"
            light_history = store.get_light_samples(
                light_kind, local_dt.date(), local_dt.tzinfo,
                since=now - timedelta(hours=24), until=now,
                farm=context.farm, plot=context.plot,
            )
            if light_history:
                readings["ppfd_series" if light_kind == "ppfd" else "lux_series"] = light_history

            config_obj = {
                "forecast": {
                    "temp_10m": prediction["Predicted_Tair"],
                    "rh_10m": prediction["Predicted_Rhair"],
                }
            }
            client_claim_note: dict | None = None
            if context.irrigation is not None:
                irrigation_config = dict(context.irrigation)
                supplied_claim = irrigation_config.get("state")
                client_claim_ignored = []
                persisted_state = store.get_irrigation_state(
                    crop_id, context.medium, context.moisture_method, local_dt.date(),
                    farm=context.farm, plot=context.plot,
                )
                if persisted_state is None:
                    # Uninitialized scope: honest empty baseline in memory only.
                    # Deliberately NOT persisted — a read can never rewrite
                    # authoritative irrigation history. Confirmation writes go
                    # through the confirmed-dose path, which owns the record.
                    persisted_state = {"daily_used_ml": 0.0, "cycle_used_ml": 0.0, "irrigating": False,
                                        "daily_date": local_dt.date().isoformat(),
                                        "state_basis": "empty_baseline_uninitialized"}
                # A client-supplied state snapshot is never trusted to seed the
                # authoritative store. It is reported as an ignored claim, never
                # loaded into the authoritative path.
                if supplied_claim is not None:
                    try:
                        persisted_daily = float(persisted_state.get("daily_used_ml", 0.0))
                        claimed_daily = float(supplied_claim.get("daily_used_ml", 0.0))
                        persisted_cycle = float(persisted_state.get("cycle_used_ml", 0.0))
                        claimed_cycle = float(supplied_claim.get("cycle_used_ml", 0.0))
                        if claimed_daily != persisted_daily:
                            client_claim_ignored.append(
                                f"client-state daily_used_ml={claimed_daily} differs from authoritative {persisted_daily}; ignored")
                        if claimed_cycle != persisted_cycle:
                            client_claim_ignored.append(
                                f"client-state cycle_used_ml={claimed_cycle} differs from authoritative {persisted_cycle}; ignored")
                    except (TypeError, ValueError):
                        client_claim_ignored.append("client-state values are not numeric; ignored")
                irrigation_config["state"] = persisted_state
                config_obj["irrigation"] = irrigation_config
                if supplied_claim is not None:
                    # Reported honestly after the decision is produced; the client
                    # snapshot is never used as the authoritative state by Rule 4.
                    client_claim_note = {
                        "provided": True, "ignored_conflicts": client_claim_ignored,
                        "authoritative_state_used": "server_persisted" if persisted_state else "empty_baseline",
                    }
            if context.devices is not None:
                config_obj["devices"] = context.devices

            request = {
                "api_version": "1.0",
                "profile_file": str(BASE_DIR / "config" / "profiles_dynamic_draft.json"),
                "mode": "greenhouse_monitoring",
                "now": now.isoformat(),
                "context": {
                    "crop": crop_id,
                    "environment": context.environment,
                    "stage": context.stage,
                    "local_datetime": local_dt.isoformat(),
                    **({"medium": context.medium} if context.medium else {}),
                    **({"moisture_method": context.moisture_method} if context.moisture_method else {}),
                    **({"soil_analysis": context.soil_analysis} if context.soil_analysis else {}),
                },
                "readings": readings,
                "config": config_obj,
            }
            try:
                decisions = evaluate_request(request)
            except ValueError as exc:
                # A caller-supplied declaration the profile engine cannot accept (an unknown
                # growth stage, an unsupported crop/environment pair) is a *refusal of the
                # request*, not an internal failure. Reported as 422 with the engine's own
                # words so a screen can explain it; nothing scientific changes here.
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            if client_claim_note is not None:
                decisions.setdefault("safety", {})["client_state_claim"] = client_claim_note
            if context.irrigation is not None:
                # Only a genuinely-persisted read counts as persisted; the
                # in-memory empty baseline is not persisted state.
                decisions.setdefault("safety", {})["irrigation_state_persisted"] = not (
                    persisted_state.get("state_basis") == "empty_baseline_uninitialized"
                )
                decisions["safety"]["note"] = (
                    "Irrigation decision state is read from the local SQLite record only; "
                    "no state is written by a read. No hardware command is sent and "
                    "actuator execution remains disabled."
                )
            results = decisions.get("results", {})
            irrigation = irrigation_controller.evaluate(results.get("rule4", {}))
            try:
                ventilation = _cycle_ventilation(
                    context, now=now, trusted_local_dt=now.astimezone(_trusted_tz_cycle),
                    cycle_local_dt=local_dt, latest=latest,
                    rule3_result=results.get("rule3", {}), forecast=config_obj["forecast"])
            except Exception as exc:
                # Keep an independent irrigation response, but distinguish a
                # known unavailable service from an unexpected programming
                # failure; neither authorizes movement or exposes details.
                known = isinstance(exc, (VentSimulationError, PersistenceError, sqlite3.Error))
                log.exception("Cycle ventilation assessment failed")
                ventilation = {
                    "device": "ventilation", "mode": "recommendation_only",
                    "command": None, "source_decision": results.get("rule3", {}),
                    "executed": False, "reason": "Ventilation assessment unavailable; no movement authorized.",
                    "decision": None, "state": None, "fault_assessment": None,
                    "windows": {}, "assessed_at": now.isoformat(),
                    "safety_snapshot_available": False,
                    "failure_kind": "service_unavailable" if known else "internal_error",
                    "simulation_only": True, "physical_vent_command": False,
                    "actuation_enabled": False,
                }

            from preprocessing.feature_compatibility import legacy_climate_disposition
            response = {
                "status": "completed",
                "input_compatibility": legacy_climate_disposition(),
                "prediction": prediction,
                "decisions": decisions,
                "scope": {"farm": context.farm, "plot": context.plot},
                "controllers": {
                    "irrigation": irrigation,
                    "ventilation": ventilation,
                },
                "safety": {
                    "actuator_execution_performed": False,
                    "pump_command_sent": False,
                    "esp32_connected": False,
                    "note": (
                        "Recommendation-only. No pump/window command is sent; "
                        "hardware adapters and independent safety interlocks are not commissioned."
                    ),
                },
            }
            return response
        except HTTPException:
            raise
        except (PersistenceError, sqlite3.Error) as exc:
            log.exception("Cycle service unavailable")
            raise HTTPException(status_code=503, detail="Cycle service unavailable") from exc
        except Exception as exc:
            log.exception("Cycle failed")
            raise HTTPException(status_code=500, detail="Internal cycle failure") from exc


@app.delete("/api/v1/readings")
def clear_readings(farm: str | None = None, plot: str | None = None):
    with lock:
        _buffer_for(farm, plot).clear()
    return {"status": "cleared", "scope": {"farm": farm, "plot": plot}}


# Unified Integration: keep the V1.2.4 team API as canonical, add the disease
# V1.5 routes without mounting a second app or changing the team's rules.
from api.unified_workflow import router as unified_workflow_router  # noqa: E402
app.include_router(unified_workflow_router)
from agrisense.api import app as _disease_app  # noqa: E402
from fastapi.routing import APIRoute  # noqa: E402
_DISEASE_ROUTES = {
    "/api/v1/models", "/api/v1/guidance/coverage",
    "/api/v1/image-guidance/{crop_type}", "/api/v1/disease/predict",
}
for _route in _disease_app.routes:
    if isinstance(_route, APIRoute) and _route.path in _DISEASE_ROUTES:
        app.router.routes.append(_route)

# Rule numbering 1-4 was intentionally redesigned in the team release;
# old payload schemas must not silently invoke the obsolete 1-4 implementation.
@app.post("/api/v1/rules/5/evaluate", tags=["Disease Guidance"])
def evaluate_disease_rule_only(payload: dict = Body(...)):
    from agrisense.rules_bridge import evaluate_rule
    try:
        return evaluate_rule(5,payload)
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc

# GC-M4-B05-S01-R1 (R1.3): the capture and alert lifecycles, mounted as the smallest
# authorized adapters over the accepted G03/G04 services. Every route is classified in
# services/g01/route_policy.py; an unclassified one would be refused by the enforcer, not
# exposed. Nothing here re-implements a lifecycle rule or widens a permission.
from api.g0_lifecycle import router as g0_lifecycle_router  # noqa: E402
app.include_router(g0_lifecycle_router)

# UX-CP03-A: the human read surface over accepted sensor history (read-only; the ingestion
# route above stays device authority and is never proxied to a browser).
from api.observations import router as observations_router  # noqa: E402
app.include_router(observations_router)

@app.get("/api/v1/integration/status", tags=["Unified Workflow"])
def unified_integration_status():
    from agrisense.component_lifecycle import status as rule_status
    from agrisense.registry import manifest as disease_status
    return {
        "workflow_version": "unified_v1", "canonical_core":"team_v1.2.4",
        "disease_source":"v1.5", "rules_1_to_4_authority":"team_core",
        "component_registry":unified_component_status(), "disease_models":disease_status(),
        "climate_models_loaded":models_loaded,
        "hardware_actuation_enabled":False,
        "scientific_diagnosis_certified":False,
    }


@app.get("/api/v1/components", tags=["Component Lifecycle"])
def unified_component_status():
    from services.core_component_registry import status as team_status
    from agrisense.component_lifecycle import status as legacy_status
    from agrisense.registry import manifest as disease_models
    return {
        "authoritative_core_rules": team_status(),
        "disease_rule5_and_guidance": {
            "active": {k:v for k,v in legacy_status()["active"].items() if k in ("rule5", "rule5_guidance")},
            "versions": {k:v for k,v in legacy_status()["components"].items() if k in ("rule5", "rule5_guidance")},
        },
        "disease_models": disease_models()["active"],
        "team_climate_models_registry": "/api/v1/models/crops",
        "legacy_rules_1_4": "archived_compatibility_only_not_used_by_unified_workflow",
        "specialist_approved": False,
        "live_hardware_actuation_enabled": False,
    }


@app.get("/api/v1/workflow/plan", tags=["Unified Workflow"])
def read_workflow_plan():
    from services.workflow_graph import load_graph
    return load_graph()

@app.get("/api/v1/workflow/dependencies", tags=["Unified Workflow"])
def workflow_active_dependencies():
    from services.integration_dependency_gate import check_model_change
    from services.profile_service import ProfileService
    from models.crop_model_router import CropModelRouter
    crop_profiles = ProfileService().list_crops()
    climate_models = CropModelRouter().list_crops()
    return {
        "crop_profiles": crop_profiles,
        "climate_models": climate_models,
        "protected_model_deletions": {
            item["id"]: check_model_change(item["id"], "delete")
            for item in crop_profiles
        },
        "note": "Read-only dependency preview. Rule and model changes still require approved staging/preflight."
    }


# --------------------------------------------------------------------------- #
# GC-G02 S02 / CP06: the scoped scheduler interface (status + permitted schedule ops)
# --------------------------------------------------------------------------- #
# Deny-by-default: the route policy classifies every route below, the actor is a real
# verified G01 session, the scope is admitted by the accepted resource-scope reader, and
# the durable grant recorded on a schedule is the *authenticated actor's* identity — never
# a value from the request body.
#
# The interface is an operator surface, not a prerequisite: the worker runs from the
# durable store whether or not FastAPI is ever started, and nothing here is on a worker's
# execution path.
G02_API_VERSION = "g02-scheduler-http/1"


class G02ScheduleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    farm: str
    plot: str | None = None
    schedule_id: str
    job_family: str
    interval_s: float
    mode: str = "advisory"
    due_in_s: float = 0.0
    resource: str | None = None
    payload: dict = Field(default_factory=dict)


class G02ScheduleEnabledIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool


#: Family x mode -> the *accepted* G01 permission the caller must hold on the scope.
#: No new permission is invented here: an activity without a permission in the accepted
#: matrix is refused, and a family that does not support a mode says so with ``None``.
G02_FAMILY_MODES: dict[str, dict[str, str | None]] = {
    "monitoring.projection": {"monitor": "inventory:read", "advisory": None,
                              "automate": None},
    "soil.irrigation.advisory": {"monitor": "irrigation:read", "advisory": "irrigation:read",
                                 "automate": "irrigation:write"},
    "climate.ventilation.advisory": {"monitor": "vent:simulate",
                                     "advisory": "vent:simulate", "automate": None},
    "camera.capture.request": {"monitor": None, "advisory": None,
                               "automate": "assets:write"},
    "soil.nutrition.assessment": {"monitor": "crops:read", "advisory": "crops:read",
                                  "automate": "crops:write"},
}


def _g02_permission(job_family: str, mode: str) -> str:
    """The permission an operation on this family in this mode requires, or refuse."""
    modes = G02_FAMILY_MODES.get(job_family)
    if modes is None:
        raise HTTPException(status_code=422,
                            detail={"code": "G02_UNKNOWN_FAMILY", "family": job_family})
    permission = modes.get(mode)
    if permission is None:
        raise HTTPException(status_code=422,
                            detail={"code": "G02_MODE_NOT_PERMITTED_FOR_FAMILY",
                                    "family": job_family, "mode": mode})
    return permission


def _g02_root() -> str:
    """The one admitted allocation, canonicalized.

    Explicit configuration only: the API never invents a store, and a caller can never
    select one. The path is canonicalized and must be a private directory, because a
    symlink or an alias would let one deployment read another allocation's store while
    claiming to be bound to its own.
    """
    root = (os.environ.get("AGRISENSE_G02_ROOT") or "").strip()
    if not root:
        raise HTTPException(status_code=503,
                            detail={"code": "G02_NOT_CONFIGURED",
                                    "detail": "AGRISENSE_G02_ROOT is not configured"})
    if os.path.islink(root):
        raise HTTPException(status_code=503,
                            detail={"code": "G02_ALLOCATION_SYMLINK",
                                    "detail": "the scheduler allocation must not be a symlink"})
    canonical = os.path.realpath(root)
    if canonical != os.path.abspath(root):
        raise HTTPException(status_code=503,
                            detail={"code": "G02_ALLOCATION_NOT_CANONICAL", "detail": canonical})
    if not os.path.isdir(canonical):
        raise HTTPException(status_code=503,
                            detail={"code": "G02_ALLOCATION_MISSING", "detail": canonical})
    try:
        mode = os.stat(canonical).st_mode
    except OSError as exc:
        raise HTTPException(status_code=503,
                            detail={"code": "G02_ALLOCATION_UNREADABLE",
                                    "detail": str(exc)}) from exc
    if mode & 0o077:
        raise HTTPException(status_code=503,
                            detail={"code": "G02_ALLOCATION_NOT_PRIVATE",
                                    "detail": "the scheduler allocation must be 0700"})
    return canonical


def _g02_environment() -> str:
    environment = (os.environ.get("AGRISENSE_G02_ENV") or "broker").strip()
    if environment != "broker":
        raise HTTPException(status_code=503,
                            detail={"code": "G02_ENVIRONMENT_REFUSED",
                                    "detail": "the API is bound to a 'broker' allocation"})
    return environment


def _g02_binding(root: str) -> dict:
    """One allocation: authority store, domain state and scheduler store together.

    The authority DB and the domain state DB are the deployment's accepted bindings. If
    either resolves outside the scheduler allocation, the API would authorize from one
    store while reading another's rows -- so the request is refused rather than answered
    from a mismatched pair.
    """
    bound = {}
    # The accepted deployment names: the authority store is ``AGRISENCE_G01_DB`` and the
    # domain state is ``AGRISENSE_DB_PATH`` (the application's own name for it). Both are
    # required, so the interface cannot authorize from one allocation while reading rows
    # produced against another.
    for name, env_name in (("authority", "AGRISENCE_G01_DB"),
                           ("domain_state", "AGRISENSE_DB_PATH")):
        value = (os.environ.get(env_name) or "").strip()
        if not value:
            raise HTTPException(status_code=503,
                                detail={"code": "G02_BINDING_MISSING", "binding": name,
                                        "detail": f"{env_name} is not configured"})
        resolved = os.path.realpath(value)
        if os.path.dirname(resolved) != root:
            raise HTTPException(status_code=503,
                                detail={"code": "G02_BINDING_MISMATCH", "binding": name,
                                        "detail": f"{env_name} is not inside the admitted "
                                                  f"allocation"})
        bound[name] = resolved
    return bound


def _g02_store():
    from services.g02.store import SchedulerError, SchedulerStore

    root = _g02_root()
    _g02_binding(root)
    store = SchedulerStore(root, environment=_g02_environment())
    try:
        if not store.installed():
            # A read-only observation, never a provisioning act.
            raise HTTPException(status_code=503,
                                detail={"code": "G02_SCHEMA_NOT_INSTALLED",
                                        "detail": "the scheduler store is not installed"})
    except SchedulerError as exc:
        raise HTTPException(status_code=503,
                            detail={"code": "G02_STORE_UNREADABLE",
                                    "detail": str(exc)}) from exc
    return store


def _g02_constraints(actor) -> tuple[bool, tuple]:
    """Farm-level scope inheritance from the authoritative membership population.

    A farm-wide membership selects every authorized plot of that farm; a plot membership
    selects exactly its plot; a global principal selects everything.
    """
    return _rs.selection_constraints(actor)


def _g02_visible(global_scope, constraints, farm, plot) -> bool:
    """Tenant isolation by the caller's own authoritative scope population."""
    if global_scope:
        return True
    farm_n = (farm or "").strip().lower()
    plot_n = ((plot or "").strip().lower() or None)
    for (c_farm, c_plot) in constraints:
        if c_farm != farm_n:
            continue
        if c_plot is None or c_plot == plot_n:
            return True
    return False


#: The fields each view returns. Everything else stays in the store: an operator surface
#: does not need another tenant's payloads, ids or free-text detail.
G02_SCHEDULE_FIELDS = ("schedule_id", "job_family", "farm", "plot", "resource",
                       "interval_s", "due_at_utc", "mode", "enabled", "revision",
                       "policy_id", "policy_version")
G02_JOB_FIELDS = ("job_id", "job_family", "farm", "plot", "resource", "state", "mode",
                  "attempt_count", "max_attempts", "effect_state", "outcome_code",
                  "schedule_id")
G02_WORKER_FIELDS = ("worker_id", "state", "last_heartbeat_utc", "cycles", "jobs_completed",
                     "jobs_failed", "consecutive_failures", "families", "environment")
G02_CAMERA_FIELDS = ("request_id", "job_id", "farm", "plot", "state", "consumer_state",
                     "capture_identity", "inference_identity", "requested_at_utc")


def _g02_view(row: dict, fields) -> dict:
    return {name: row.get(name) for name in fields}


@app.get("/api/v1/g02/scheduler/status", tags=["G02 Scheduler"],
         dependencies=[Depends(g01_scope.require_any("identity:read"))])
def g02_scheduler_status(farm: str | None = None, plot: str | None = None,
                         actor=Depends(g01_scope.current_actor)):
    """Durable scheduler state, restricted to the caller's authorized scope.

    Tenant isolation is by construction: schedules, jobs, camera requests and workers are
    filtered by the caller's own memberships, and a caller with no membership sees nothing.
    """
    store = _g02_store()
    global_scope, constraints = _g02_constraints(actor)

    def visible(row):
        if not _g02_visible(global_scope, constraints, row.get("farm"), row.get("plot")):
            return False
        if farm is not None and (row.get("farm") or "") != farm:
            return False
        if plot is not None and (row.get("plot") or "") != plot:
            return False
        return True

    schedules = [_g02_view(row, G02_SCHEDULE_FIELDS)
                 for row in store.schedules() if visible(row)]
    jobs = [_g02_view(row, G02_JOB_FIELDS) for row in store.jobs() if visible(row)]
    camera_requests = [_g02_view(row, G02_CAMERA_FIELDS)
                       for row in store.camera_requests() if visible(row)]
    if global_scope:
        workers = [_g02_view(row, G02_WORKER_FIELDS) for row in store.worker_health()]
    else:
        # A worker is a process, not a tenant: it is shown only while the work it holds is
        # work the caller may see. Nothing else about it is disclosed.
        visible_owners = {job.get("lease_owner") for job in store.jobs()
                          if job.get("state") == "leased"
                          and _g02_visible(global_scope, constraints, job.get("farm"),
                                           job.get("plot"))}
        workers = [_g02_view(row, G02_WORKER_FIELDS) for row in store.worker_health()
                   if row.get("worker_id") in visible_owners]
    return {
        "contract": G02_API_VERSION,
        "scope_filter": {"farm": farm, "plot": plot, "global": global_scope},
        "schedules": schedules,
        "jobs": jobs,
        "workers": workers,
        "camera_requests": camera_requests,
    }


@app.post("/api/v1/g02/scheduler/schedules", tags=["G02 Scheduler"])
def g02_upsert_schedule(item: G02ScheduleIn,
                        actor=Depends(g01_scope.current_actor)):
    """Create or revise a schedule definition, bound to the caller's own grant.

    `authz_subject`/`authz_session` are derived from the verified session — a body field
    could not grant them, and a job materialized from this definition is executed under
    exactly this grant (and refused if it is no longer valid).

    A revision is authorized against the **existing** schedule identity, not only against
    the body's declared scope: otherwise a caller with a legitimate scope of its own could
    replace another tenant's definition by naming its id. The read, the decision and the
    write are one guarded store transaction, so the scope cannot change between them.
    """
    from services.g02.store import SchedulerError, utc_now

    permission = _g02_permission(item.job_family, item.mode)
    _rs.admit_scope(permission, item.farm, item.plot, actor=actor)
    store = _g02_store()
    existing = [row for row in store.schedules() if row["schedule_id"] == item.schedule_id]
    if existing:
        # the identity being revised is authorized in its own scope, by the same permission
        _rs.admit_scope(permission, existing[0].get("farm"), existing[0].get("plot"),
                        actor=actor)
    try:
        revision = store.upsert_schedule(
            schedule_id=item.schedule_id, job_family=item.job_family,
            interval_s=item.interval_s, mode=item.mode,
            due_at_utc=utc_now() + __import__("datetime").timedelta(seconds=item.due_in_s),
            farm=item.farm, plot=item.plot, resource=item.resource,
            payload=item.payload, enabled=True,
            authz_subject=actor.user_id, authz_session=actor.session_id,
            expect_scope=(existing[0].get("farm"), existing[0].get("plot")) if existing
            else None,
            expect_revision=existing[0].get("revision") if existing else None)
    except SchedulerError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"contract": G02_API_VERSION, "schedule_id": item.schedule_id,
            "revision": revision, "grant_subject": actor.user_id}


@app.post("/api/v1/g02/scheduler/schedules/{schedule_id}/enabled",
          tags=["G02 Scheduler"])
def g02_set_schedule_enabled(schedule_id: str, item: G02ScheduleEnabledIn,
                             actor=Depends(g01_scope.current_actor)):
    """Enable or disable a definition. Disabling never deletes accepted work."""
    from services.g02.store import SchedulerError

    store = _g02_store()
    rows = [row for row in store.schedules() if row["schedule_id"] == schedule_id]
    if not rows:
        raise HTTPException(status_code=404, detail={"code": "G02_UNKNOWN_SCHEDULE"})
    # the permission is the identity's own family in its own mode, on its own scope
    permission = _g02_permission(rows[0]["job_family"], rows[0]["mode"])
    try:
        _rs.admit_scope(permission, rows[0].get("farm"), rows[0].get("plot"), actor=actor)
    except HTTPException as refusal:
        # CWE-639 (CP06): an id that exists outside the caller's authority must be
        # indistinguishable from an id that does not exist, or this route becomes an
        # existence oracle over other tenants' schedule ids. The authority refusal still
        # happens -- it is simply not reported in a way that leaks what it refused.
        if refusal.status_code != 403:
            raise
        raise HTTPException(status_code=404,
                            detail={"code": "G02_UNKNOWN_SCHEDULE"}) from refusal
    try:
        store.set_schedule_enabled(schedule_id, enabled=item.enabled)
    except SchedulerError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"contract": G02_API_VERSION, "schedule_id": schedule_id,
            "enabled": item.enabled}
