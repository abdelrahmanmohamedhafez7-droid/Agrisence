"""Crop-specific inference adapter for the native cucumber ensemble artifacts."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import numpy as np

from config.settings import BASE_DIR, REQUIRED_READINGS, SELECTED_FEATURES
from preprocessing.data_validator import DataValidator
from models.portable_estimators import PortableExtraTreesRegressor
from models.xgboost_lifecycle import track_booster


class CucumberPredictionPipeline:
    MANIFEST_FILE = "cucumber_ensemble_manifest.json"
    EXPECTED_MODEL_KEYS = {"Tair", "RHair"}
    EXPECTED_ENSEMBLE_KEYS = {"lightgbm", "xgboost", "extratrees"}
    EXPECTED_FEATURE_COUNT = 122

    def __init__(self, model_path: str | Path | None = None):
        self.model_path = Path(model_path) if model_path else BASE_DIR / "artifacts" / self.MANIFEST_FILE
        self.models = None
        self.manifest = None
        self.is_loaded = False

    def load_components(self):
        if self.is_loaded:
            return
        if not self.model_path.is_file():
            raise FileNotFoundError(f"Cucumber model manifest not found: {self.model_path}")
        try:
            manifest = json.loads(self.model_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid cucumber model manifest: {exc}") from exc
        if manifest.get("format") != "native_portable_ensemble" or manifest.get("feature_count") != self.EXPECTED_FEATURE_COUNT:
            raise ValueError("Cucumber manifest does not match the native 122-feature model contract.")
        if set(manifest.get("targets", {})) != self.EXPECTED_MODEL_KEYS:
            raise ValueError("Cucumber manifest must define exactly Tair and RHair target groups.")

        import lightgbm as lgb
        import xgboost as xgb

        model_root = self.model_path.parent / "cucumber_models"
        loaded = {}
        for target in sorted(self.EXPECTED_MODEL_KEYS):
            spec = manifest["targets"][target]
            if int(spec.get("feature_count", 0)) != self.EXPECTED_FEATURE_COUNT:
                raise ValueError(f"Cucumber {target} feature count must be 122.")
            feature_names = spec.get("lightgbm_feature_names")
            if not isinstance(feature_names, list) or len(feature_names) != self.EXPECTED_FEATURE_COUNT:
                raise ValueError(f"Cucumber {target} manifest must declare all 122 LightGBM feature names.")
            lightgbm_model = lgb.Booster(model_file=str(model_root / spec["lightgbm"]))
            if lightgbm_model.feature_name() != feature_names:
                raise ValueError(f"Cucumber {target} LightGBM feature-name contract mismatch.")
            xgboost_model = xgb.Booster()
            xgboost_model.load_model(str(model_root / spec["xgboost"]))
            track_booster(xgboost_model)
            extratrees_model = PortableExtraTreesRegressor(model_root / spec["extratrees"])
            loaded[target] = {
                "lightgbm": lightgbm_model,
                "xgboost": xgboost_model,
                "extratrees": extratrees_model,
            }
        self.models = loaded
        self.manifest = manifest
        self._validate_artifact()
        self.is_loaded = True

    def _validate_artifact(self):
        if not isinstance(self.models, dict) or set(self.models) != self.EXPECTED_MODEL_KEYS:
            raise ValueError("Cucumber artifact must contain exactly Tair and RHair model groups.")
        for target in self.EXPECTED_MODEL_KEYS:
            group = self.models[target]
            if not isinstance(group, dict) or set(group) != self.EXPECTED_ENSEMBLE_KEYS:
                raise ValueError(f"Cucumber {target} ensemble must contain LightGBM, XGBoost and ExtraTrees.")
            for name, model in group.items():
                if name == "lightgbm":
                    count = model.num_feature()
                elif name == "xgboost":
                    count = model.num_features()
                else:
                    count = model.n_features_in_
                if int(count) != self.EXPECTED_FEATURE_COUNT:
                    raise ValueError(
                        f"Cucumber {target}/{name} expects {count} features; "
                        f"the documented contract requires {self.EXPECTED_FEATURE_COUNT}."
                    )

    @staticmethod
    def _feature_vector(window: np.ndarray, timestamp: datetime) -> np.ndarray:
        hour = timestamp.hour + timestamp.minute / 60.0
        raw = np.concatenate([
            window.ravel(),
            [np.sin(2 * np.pi * hour / 24), np.cos(2 * np.pi * hour / 24)],
        ])[None, :]
        sequence = raw[:, :60].reshape(-1, 6, 10)
        d1 = sequence[:, -1] - sequence[:, -2]
        d3 = sequence[:, -1] - sequence[:, -4]
        d5 = sequence[:, -1] - sequence[:, 0]
        mean = sequence.mean(axis=1)
        std = sequence.std(axis=1)
        t = np.arange(6, dtype=np.float64) - 2.5
        slope = ((sequence - mean[:, None, :]) * t[None, :, None]).sum(axis=1) / (t ** 2).sum()
        features = np.hstack([raw, d1, d3, d5, mean, std, slope])
        if features.shape != (1, CucumberPredictionPipeline.EXPECTED_FEATURE_COUNT):
            raise ValueError(f"Cucumber feature engineering produced unexpected shape {features.shape}.")
        return features

    def predict(self, readings: list[dict]) -> dict:
        if not self.is_loaded:
            raise RuntimeError("Cucumber pipeline is not loaded. Call load_components() first.")
        if not isinstance(readings, list) or len(readings) != REQUIRED_READINGS:
            raise ValueError(f"Cucumber model requires exactly {REQUIRED_READINGS} readings.")

        window = np.asarray(DataValidator().validate(readings), dtype=np.float64)
        timestamp = readings[-1]["timestamp"]
        if isinstance(timestamp, str):
            timestamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        if not isinstance(timestamp, datetime):
            raise ValueError("Last reading must contain a valid timestamp.")

        features = self._feature_vector(window, timestamp)
        import xgboost as xgb
        dmatrix = xgb.DMatrix(features)
        output = {}
        for target in ("Tair", "RHair"):
            group = self.models[target]
            predictions = (
                float(group["lightgbm"].predict(features)[0]),
                float(group["xgboost"].predict(dmatrix)[0]),
                float(group["extratrees"].predict(features)[0]),
            )
            current_value = float(window[-1, 0 if target == "Tair" else 1])
            output[target] = current_value + float(np.mean(predictions))

        predicted_tair = output["Tair"]
        predicted_rhair = output["RHair"]
        if not np.isfinite([predicted_tair, predicted_rhair]).all():
            raise ValueError("Cucumber model returned a non-finite prediction.")
        if not -50.0 <= predicted_tair <= 60.0:
            raise ValueError(f"Cucumber temperature prediction {predicted_tair:g}°C is outside the accepted output envelope.")
        if not 0.0 <= predicted_rhair <= 100.0:
            raise ValueError(f"Cucumber humidity prediction {predicted_rhair:g}% is outside 0..100%.")

        return {
            "Current_Tair": float(window[-1, 0]),
            "Current_Rhair": float(window[-1, 1]),
            "Predicted_Tair": predicted_tair,
            "Predicted_Rhair": predicted_rhair,
            "input_diagnostics": {
                "crop_model": "cucumber_ensemble_v1_native",
                "feature_count": self.EXPECTED_FEATURE_COUNT,
                "rain_binary_encoded": True,
                "model_artifacts": "native_json_text_npz",
            },
        }
