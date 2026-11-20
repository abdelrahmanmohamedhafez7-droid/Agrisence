"""Modular application orchestrator for AgriSense AI V1.

Coordinates collection -> merge -> buffer -> prediction -> rules.
It deliberately does not execute actuators or persist irrigation state.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable
from uuid import uuid4

from config.settings import REQUIRED_READINGS
from data_collection.sensors_manager import SensorsManager
from data_collection.api_manager import APIManager
from data_collection.data_merger import DataMerger
from data_collection.data_buffer import DataBuffer
from rules.backend_adapter import evaluate_request


class SystemOrchestrator:
    """Connect existing modules through replaceable dependencies."""

    def __init__(
        self,
        *,
        sensors_manager=None,
        api_manager=None,
        data_merger=None,
        data_buffer=None,
        prediction_pipeline=None,
        rules_evaluator: Callable[[dict], dict] | None = None,
        auto_load_models: bool = True,
    ):
        self.sensors = sensors_manager or SensorsManager()
        self.apis = api_manager or APIManager()
        self.merger = data_merger or DataMerger()
        self.buffer = data_buffer or DataBuffer()
        if prediction_pipeline is None:
            # Lazy import keeps orchestration tests/tools independent of ML runtimes.
            from models.prediction_pipeline import PredictionPipeline
            prediction_pipeline = PredictionPipeline()
        self.predictor = prediction_pipeline
        self.rules_evaluator = rules_evaluator or evaluate_request
        self._models_loaded = False
        if auto_load_models:
            self.load_models()

    def load_models(self) -> None:
        """Load model/scaler artifacts once; safe to call repeatedly."""
        if not self._models_loaded:
            self.predictor.load_components()
            self._models_loaded = True

    @staticmethod
    def _aware_timestamp(value: Any) -> datetime:
        if isinstance(value, str):
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if not isinstance(value, datetime):
            raise TypeError("Reading timestamp must be a datetime or ISO string")
        # Existing SensorsManager defaults to a naive local datetime.
        # Interpret naive values as the machine's local timezone, explicitly.
        if value.tzinfo is None or value.utcoffset() is None:
            value = value.astimezone()
        return value

    @staticmethod
    def _reading(value, unit, timestamp, source):
        if value is None:
            return None
        return {
            "value": float(value), "unit": unit,
            "timestamp": timestamp.isoformat(),
            "quality": "ok", "source": source,
        }

    def _build_rule_request(
        self, latest: dict, prediction: dict, context: dict,
        irrigation: dict | None, now: datetime,
    ) -> dict:
        ts = self._aware_timestamp(latest["timestamp"])
        readings = {
            "air_temperature": self._reading(latest["Tair"], "°C", ts, "indoor_sensor"),
            "air_humidity": self._reading(latest["Rhair"], "%RH", ts, "indoor_sensor"),
            "co2": self._reading(latest["CO2air"], "ppm", ts, "indoor_sensor"),
            "outside_temperature": self._reading(latest["Tout"], "°C", ts, "weather_api"),
            "outside_humidity": self._reading(latest["Rhout"], "%RH", ts, "weather_api"),
        }
        forecast = {
            "temp_10m": prediction["Predicted_Tair"],
            "rh_10m": prediction["Predicted_Rhair"],
        }
        config = {"forecast": forecast}
        if context.get("devices") is not None:
            config["devices"] = context["devices"]
        if irrigation is not None:
            config["irrigation"] = irrigation
            soil = context.get("soil_moisture")
            tank = context.get("water_level")
            readings["soil_moisture"] = soil
            readings["water_level"] = tank
        if context.get("ppfd_series") is not None:
            readings["ppfd_series"] = context["ppfd_series"]

        rule_context = {
            "crop": context["crop"],
            "environment": "greenhouse",
            "stage": context["stage"],
            "local_datetime": context.get("local_datetime", now.isoformat()),
        }
        for optional in ("medium", "moisture_method"):
            if context.get(optional) is not None:
                rule_context[optional] = context[optional]

        return {
            "api_version": "1.0", "request_id": str(uuid4()),
            "mode": "greenhouse_monitoring", "now": now.isoformat(),
            "context": rule_context, "readings": readings, "config": config,
        }

    def add_reading(self, sensor_data: dict) -> dict:
        """Collect and buffer one timestamped observation.

        Returns status=collecting until six valid readings are available.
        API providers must return the remaining model features using the
        exact names in config.settings.SELECTED_FEATURES.
        """
        processed_sensor = self.sensors.process_reading(sensor_data)
        api_data = self.apis.fetch_all()
        merged = self.merger.merge(processed_sensor, api_data)
        self.buffer.add_reading(merged)
        if not self.buffer.is_ready():
            return {"status": "collecting", "readings_collected": len(self.buffer),
                    "readings_required": REQUIRED_READINGS}
        return {"status": "ready", "readings_collected": len(self.buffer),
                "readings_required": REQUIRED_READINGS}

    def run_cycle(
        self, *, context: dict, irrigation: dict | None = None,
        clear_buffer: bool = False,
    ) -> dict:
        """Predict and evaluate rules from the latest six buffered readings."""
        if not self.buffer.is_ready():
            raise RuntimeError(
                f"Need {REQUIRED_READINGS} readings; currently have {len(self.buffer)}"
            )
        if not isinstance(context, dict):
            raise TypeError("context must be a dictionary")
        for field in ("crop", "stage"):
            if not isinstance(context.get(field), str) or not context[field].strip():
                raise ValueError(f"context.{field} is required")

        history = self.buffer.get_readings()
        prediction = self.predictor.predict(history)
        now = datetime.now(timezone.utc)
        rule_request = self._build_rule_request(
            history[-1], prediction, context, irrigation, now
        )
        decisions = self.rules_evaluator(rule_request)
        result = {
            "status": "completed", "prediction": prediction,
            "decisions": decisions,
            "safety": {
                "actuator_execution_performed": False,
                "pump_command_sent": False,
                "note": "V1 orchestration is decision-only; no actuator is operated.",
            },
        }
        if clear_buffer:
            self.buffer.clear()
        return result
