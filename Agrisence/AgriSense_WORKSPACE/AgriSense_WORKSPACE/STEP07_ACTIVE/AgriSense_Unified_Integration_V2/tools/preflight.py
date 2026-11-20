"""Offline environment, model-artifact and release-readiness preflight."""
from __future__ import annotations

import hashlib
import importlib.metadata as metadata
import importlib.util
import json
import os
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class Results:
    def __init__(self):
        self.failures = 0
        self.warnings = 0
        self.blocked = 0

    def report(self, label, ok, detail=""):
        print(f"[{'PASS' if ok else 'FAIL'}] {label}" + (f": {detail}" if detail else ""))
        if not ok:
            self.failures += 1
        return bool(ok)

    def warn(self, label, detail=""):
        print(f"[WARN] {label}" + (f": {detail}" if detail else ""))
        self.warnings += 1

    def block(self, label, detail=""):
        print(f"[BLOCKED] {label}" + (f": {detail}" if detail else ""))
        self.blocked += 1


def main():
    result = Results()
    py = sys.version_info[:2]
    if py in {(3, 12), (3, 13)}:
        result.report("Python runtime", True, sys.version.split()[0])
    else:
        result.warn("Python runtime is outside the supported release matrix", sys.version.split()[0])

    required_modules = ["fastapi", "uvicorn", "pydantic", "numpy", "pandas", "catboost", "requests", "httpx", "xgboost", "lightgbm", "keras"]
    for module in required_modules:
        result.report(f"Python package {module}", importlib.util.find_spec(module) is not None)

    expected_versions = {"numpy": "2.1.3", "pandas": "2.2.3", "xgboost": "3.1.3", "lightgbm": "4.6.0", "catboost": "1.2.8", "keras": "3.13.2"}
    for package, expected in expected_versions.items():
        try:
            actual = metadata.version(package)
            if actual == expected:
                result.report(f"{package} version", True, actual)
            else:
                result.warn(f"{package} version differs from the artifact build version", f"expected {expected}, found {actual}")
        except metadata.PackageNotFoundError:
            result.report(f"{package} version", False, "not installed")

    if importlib.util.find_spec("tensorflow") is None:
        result.warn("TensorFlow package is absent", "Keras/Torch fallback is used for this offline validation only; install requirements for the standard TensorFlow runtime.")
    else:
        try:
            result.report("tensorflow version", metadata.version("tensorflow") == "2.20.0", metadata.version("tensorflow"))
        except metadata.PackageNotFoundError:
            result.report("tensorflow version", False, "not installed")

    try:
        from config.settings import (
            SELECTED_FEATURES, REQUIRED_READINGS, TARGET_COLUMNS,
            MODEL_DIR, FEATURE_SCALER, TARGET_SCALER, METADATA_FILE,
        )
        from preprocessing.data_validator import _BOUNDS_CONFIG
        from preprocessing.scaler_manager import ScalerManager
        from catboost import CatBoost

        model_config = json.loads((ROOT / "config" / "model_config.json").read_text(encoding="utf-8"))
        model_metadata = json.loads((MODEL_DIR / METADATA_FILE).read_text(encoding="utf-8"))
        contract_ok = (
            model_config.get("model_version") == "1.2.3"
            and model_metadata.get("selected_features") == SELECTED_FEATURES
            and model_metadata.get("input_shape") == [REQUIRED_READINGS, len(SELECTED_FEATURES)]
            and model_metadata.get("target_columns") == TARGET_COLUMNS
            and model_config["input"]["forecast_horizon_minutes"] == 10
            and model_config["models"]["temperature"].get("deployment_policy") == "persistence_fallback"
        )
        result.report("Frozen model contract", contract_ok)
        bounds_ok = _BOUNDS_CONFIG.get("feature_order") == SELECTED_FEATURES and set(_BOUNDS_CONFIG.get("bounds", {})) == set(SELECTED_FEATURES)
        result.report("Physical feature-bound configuration", bounds_ok)

        scaler_manager = ScalerManager()
        scaler_manager.load_scalers()
        result.report("Portable JSON scaler artifacts", True, f"{FEATURE_SCALER}, {TARGET_SCALER}")

        cat_spec = model_config["models"]["temperature"]
        cat_model = CatBoost()
        cat_model.load_model(str(MODEL_DIR / cat_spec["file"]))
        cat_ok = cat_model.get_feature_importance().size == int(cat_spec["input_features"])
        result.report("CatBoost artifact contract", cat_ok, f"{cat_spec['input_features']} features")
        cat_smoke = cat_model.predict([[0.0] * int(cat_spec["input_features"])])
        result.report("CatBoost inference smoke test", len(cat_smoke) == 1)
    except Exception as exc:
        result.report("Tomato model/scaler contract", False, str(exc))

    try:
        gru_spec = model_config["models"]["humidity"]
        with zipfile.ZipFile(MODEL_DIR / gru_spec["file"]) as archive:
            config = json.loads(archive.read("config.json"))
        layers = config["config"]["layers"]
        input_shape = layers[0]["config"].get("batch_shape")
        dense_units = [layer["config"].get("units") for layer in layers if layer.get("class_name") == "Dense"]
        gru_ok = input_shape == [None, REQUIRED_READINGS, len(SELECTED_FEATURES)] and dense_units[-1] == len(TARGET_COLUMNS)
        result.report("GRU archive structure", gru_ok, f"input={input_shape}, outputs={dense_units[-1] if dense_units else None}")
        if importlib.util.find_spec("tensorflow") is not None:
            import tensorflow as tf
            gru = tf.keras.models.load_model(MODEL_DIR / gru_spec["file"])
            backend_label = "TensorFlow"
        elif importlib.util.find_spec("torch") is not None and importlib.util.find_spec("keras") is not None:
            os.environ.setdefault("KERAS_BACKEND", "torch")
            import keras
            gru = keras.models.load_model(MODEL_DIR / gru_spec["file"], compile=False)
            backend_label = "Keras/Torch fallback (not TensorFlow parity)"
        else:
            result.block("GRU runtime inference", "Install TensorFlow or explicitly configure Keras with a supported backend.")
            gru = None
            backend_label = "unavailable"
        if gru is not None:
            sample = __import__("numpy").zeros((1, REQUIRED_READINGS, len(SELECTED_FEATURES)), dtype="float32")
            output = gru.predict(sample, verbose=0)
            result.report("GRU runtime inference", output.shape == (1, len(TARGET_COLUMNS)), backend_label)
    except Exception as exc:
        result.report("GRU artifact validation", False, str(exc))

    try:
        from datetime import datetime, timedelta, timezone
        from models.crop_model_router import CropModelRouter
        from models.cucumber_prediction_pipeline import CucumberPredictionPipeline
        router = CropModelRouter()
        enabled = {item["id"] for item in router.list_crops() if item["enabled"]}
        result.report("Crop model registry", {"tomato", "cucumber"}.issubset(enabled), str(sorted(enabled)))
        cucumber = CucumberPredictionPipeline()
        cucumber.load_components()
        sample = [
            [20.1, 82.4, 438, 0, 1.2, 17.7, 87.8, 3.2, 0, 0],
            [20.1, 82.6, 440, 0, 1.2, 17.6, 88.0, 3.0, 0, 0],
            [20.0, 83.0, 441, 0, 1.2, 17.5, 88.1, 3.1, 0, 0],
            [20.0, 83.3, 441, 0, 1.2, 17.4, 88.3, 2.9, 0, 0],
            [19.9, 83.5, 442, 0, 1.2, 17.4, 88.5, 2.8, 0, 0],
            [19.9, 83.8, 443, 0, 1.2, 17.3, 88.6, 2.8, 0, 0],
        ]
        start = datetime.now(timezone.utc) - timedelta(minutes=25)
        readings = [
            {**dict(zip(SELECTED_FEATURES, row)), "timestamp": start + timedelta(minutes=5 * i)}
            for i, row in enumerate(sample)
        ]
        prediction = cucumber.predict(readings)
        valid = all(key in prediction and isinstance(prediction[key], (int, float)) for key in ("Current_Tair", "Current_Rhair", "Predicted_Tair", "Predicted_Rhair"))
        valid = valid and 0 <= prediction["Predicted_Rhair"] <= 100 and -50 <= prediction["Predicted_Tair"] <= 60
        result.report("Cucumber native ensemble inference", valid, str({k: prediction[k] for k in ("Predicted_Tair", "Predicted_Rhair")}))
    except Exception as exc:
        result.report("Cucumber native ensemble inference", False, str(exc))

    try:
        from rules.profile_validator import validate_profile_file
        profile_report = validate_profile_file(ROOT / "config" / "profiles_dynamic_draft.json")
        result.report("Crop profile schema", profile_report["valid"], str(profile_report["summary"]))
        if not profile_report["production_ready"]:
            result.warn("Crop profiles are not agronomically production-ready", "Rule 3 remains advisory; Rule 4 blocks unverified irrigation thresholds.")
    except Exception as exc:
        result.report("Crop profile validation", False, str(exc))

    sums_path = ROOT / "SHA256SUMS.txt"
    if sums_path.exists():
        mismatches = []
        for line in sums_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            expected, relative = line.split(None, 1)
            relative = relative.strip().lstrip("*")
            path = ROOT / relative
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                mismatches.append(relative)
        result.report("SHA256 release manifest", not mismatches, ", ".join(mismatches[:8]))

    print(f"\nPreflight summary: failures={result.failures}, warnings={result.warnings}, blocked={result.blocked}")
    if result.failures:
        return 1
    if result.blocked:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
