"""Load ML artifacts through a configurable, extensible adapter registry."""
from __future__ import annotations

import json
from pathlib import Path
import numpy as np

from config.settings import (
    MODEL_DIR, METADATA_FILE, BASE_DIR, REQUIRED_READINGS,
    READING_INTERVAL_MINUTES, SELECTED_FEATURES, TARGET_COLUMNS,
)
from models.model_adapters import load_model


class ModelManager:
    def __init__(self, model_config_path: str | Path | None = None):
        self.temperature_model = None
        self.humidity_model = None
        self.loaded_models: dict[str, object] = {}
        self.model_config_path = Path(model_config_path) if model_config_path else BASE_DIR / "config" / "model_config.json"
        self.model_config: dict = {}

    def _read_model_config(self) -> dict:
        try:
            data = json.loads(self.model_config_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Unable to load model configuration {self.model_config_path}: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("model_config.json root must be an object")
        return data

    def _validate_metadata(self):
        path = MODEL_DIR / METADATA_FILE
        if not path.exists():
            raise FileNotFoundError(f"Model metadata not found: {path}")
        metadata = json.loads(path.read_text(encoding="utf-8"))
        if metadata.get("selected_features") != SELECTED_FEATURES:
            raise ValueError("Model metadata feature order does not match the frozen training contract.")
        if metadata.get("target_columns") != TARGET_COLUMNS:
            raise ValueError("Model metadata targets do not match the runtime target contract.")
        if metadata.get("input_shape") != [REQUIRED_READINGS, len(SELECTED_FEATURES)]:
            raise ValueError("Model metadata input_shape does not match the configured sequence contract.")
        if metadata.get("input_interval_minutes") != READING_INTERVAL_MINUTES:
            raise ValueError("Model metadata reading interval does not match runtime settings.")
        if metadata.get("prediction_horizon_minutes") != 10:
            raise ValueError("Model metadata prediction horizon must remain 10 minutes for these artifacts.")
        expected_engineered = len(SELECTED_FEATURES) * 6
        if not isinstance(metadata.get("engineered_features"), list) or len(metadata["engineered_features"]) != expected_engineered:
            raise ValueError(f"Metadata must describe {expected_engineered} engineered features for the configured feature contract.")

        config = self._read_model_config()
        input_config = config.get("input", {})
        if input_config.get("features") != SELECTED_FEATURES:
            raise ValueError("model_config.json feature order does not match the frozen trained model contract.")
        if input_config.get("number_of_readings") != REQUIRED_READINGS:
            raise ValueError("model_config.json reading count does not match runtime settings.")
        if input_config.get("reading_interval_minutes") != READING_INTERVAL_MINUTES:
            raise ValueError("model_config.json reading interval does not match runtime settings.")
        if input_config.get("forecast_horizon_minutes") != 10:
            raise ValueError("model_config.json forecast horizon must remain 10 minutes for the current API v1 target contract.")
        models = config.get("models")
        if not isinstance(models, dict) or not {"temperature", "humidity"}.issubset(models):
            raise ValueError("model_config.json must define temperature and humidity model roles.")
        expected_catboost_inputs = REQUIRED_READINGS * len(SELECTED_FEATURES) + expected_engineered
        temperature_spec = models["temperature"]
        humidity_spec = models["humidity"]
        if not isinstance(temperature_spec, dict) or not isinstance(humidity_spec, dict):
            raise ValueError("temperature and humidity model roles must be objects")
        if temperature_spec.get("input_features") != expected_catboost_inputs:
            raise ValueError(f"Temperature model input_features must equal the configured engineered contract ({expected_catboost_inputs}).")
        if humidity_spec.get("input_shape") != [REQUIRED_READINGS, len(SELECTED_FEATURES)]:
            raise ValueError("Humidity model input_shape must match configured [readings, features].")
        if humidity_spec.get("output_shape") != len(TARGET_COLUMNS):
            raise ValueError("Humidity model output_shape must match the configured target scaler columns.")
        for role, spec in models.items():
            if not isinstance(spec, dict) or not isinstance(spec.get("type"), str) or not isinstance(spec.get("file"), str):
                raise ValueError(f"Model role {role!r} must define string type and file fields.")
            if not (MODEL_DIR / spec["file"]).is_file():
                raise FileNotFoundError(f"Model artifact for role {role!r} not found: {MODEL_DIR / spec['file']}")
        self.model_config = config
        return metadata

    def load_models(self):
        self._validate_metadata()
        loaded: dict[str, object] = {}
        for role, spec in self.model_config["models"].items():
            model = load_model(spec["type"], str(MODEL_DIR / spec["file"]))
            self._validate_model_shape(role, spec, model)
            loaded[role] = model
        self.temperature_model = loaded["temperature"]
        self.humidity_model = loaded["humidity"]
        self.loaded_models = loaded

    def _validate_model_shape(self, role: str, spec: dict, model: object) -> None:
        model_type = spec["type"].lower()
        if model_type == "catboost":
            expected = spec.get("input_features")
            names = getattr(model, "feature_names_", None) or []
            actual = len(names) if names else int(np.asarray(model.get_feature_importance()).size)
            if not isinstance(expected, int) or actual != expected:
                raise ValueError(f"Model role {role!r} expects {expected} input features; artifact has {actual}.")
        elif model_type in {"keras", "gru"}:
            expected_input = spec.get("input_shape")
            expected_output = spec.get("output_shape")
            actual_input = tuple(model.input_shape)
            actual_output = tuple(model.output_shape)
            if not isinstance(expected_input, list) or list(actual_input[1:]) != expected_input:
                raise ValueError(f"Model role {role!r} input shape mismatch: expected {expected_input}, got {actual_input}.")
            if expected_output is not None and actual_output[-1] != expected_output:
                raise ValueError(f"Model role {role!r} output shape mismatch: expected {expected_output}, got {actual_output}.")
        else:
            # Custom registered adapters can expose sklearn-style or Keras-style
            # shape metadata; config declares the contract for that plugin.
            if "input_features" in spec and hasattr(model, "n_features_in_"):
                if int(model.n_features_in_) != int(spec["input_features"]):
                    raise ValueError(f"Model role {role!r} custom adapter input feature count mismatch.")
            if hasattr(model, "input_shape") and "input_shape" in spec:
                actual = list(tuple(model.input_shape)[1:])
                if actual != spec["input_shape"]:
                    raise ValueError(f"Model role {role!r} custom adapter input shape mismatch.")
            if hasattr(model, "output_shape") and "output_shape" in spec:
                output_shape = tuple(model.output_shape)
                if output_shape[-1] != spec["output_shape"]:
                    raise ValueError(f"Model role {role!r} custom adapter output shape mismatch.")

    def _check_loaded(self):
        if self.temperature_model is None or self.humidity_model is None:
            raise RuntimeError("Models have not been loaded.")

    def predict_temperature(self, combined_features):
        self._check_loaded()
        features = np.asarray(combined_features, dtype=np.float64)
        spec = self.model_config["models"]["temperature"]
        expected = int(spec.get("input_features", features.shape[-1] if features.ndim else 0))
        if features.ndim == 1:
            features = features.reshape(1, -1)
        if features.shape != (1, expected) or not np.isfinite(features).all():
            raise ValueError(f"Expected finite temperature model input shape (1, {expected}), got {features.shape}.")
        prediction = np.asarray(self.temperature_model.predict(features), dtype=np.float64).reshape(-1)
        if prediction.size != 1 or not np.isfinite(prediction).all():
            raise ValueError("Invalid temperature prediction.")
        return prediction

    def predict_humidity(self, scaled_readings):
        self._check_loaded()
        readings = np.asarray(scaled_readings, dtype=np.float32)
        spec = self.model_config["models"]["humidity"]
        expected_shape = tuple(spec.get("input_shape", [REQUIRED_READINGS, len(SELECTED_FEATURES)]))
        if readings.shape == expected_shape:
            readings = readings.reshape((1,) + expected_shape)
        expected = (1,) + expected_shape
        if readings.shape != expected or not np.isfinite(readings).all():
            raise ValueError(f"Expected finite humidity model input shape {expected}, got {readings.shape}.")
        try:
            raw_prediction = self.humidity_model.predict(readings, verbose=0)
        except TypeError:
            raw_prediction = self.humidity_model.predict(readings)
        prediction = np.asarray(raw_prediction, dtype=np.float64)
        output_count = int(spec.get("output_shape", len(TARGET_COLUMNS)))
        if prediction.shape != (1, output_count) or not np.isfinite(prediction).all():
            raise ValueError(f"Expected humidity model output shape (1, {output_count}), got {prediction.shape}.")
        return prediction
