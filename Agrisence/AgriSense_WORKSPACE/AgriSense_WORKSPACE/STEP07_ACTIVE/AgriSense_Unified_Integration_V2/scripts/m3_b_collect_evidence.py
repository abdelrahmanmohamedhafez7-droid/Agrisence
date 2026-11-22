#!/usr/bin/env python3
"""M3-B evidence collector — REAL model inference evidence.

Every result in this file is REAL inference on the committed scientific
artifacts. Synthetic image inputs are LABELLED as synthetic (the repository
ships no real leaf photographs; no real-image evidence is fabricated).

Outputs a JSON manifest. Never claims field-validation or external accuracy.

Usage: <python> scripts/m3_b_collect_evidence.py [out.json]
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import platform
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import torch  # noqa: F401  (must precede any tensorflow import)
import torchvision  # noqa: F401
import torchvision.models  # noqa: F401

import numpy as np
from PIL import Image

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else BASE / "docs" / "M3" / "M3_B_EVIDENCE_MANIFEST.json"
OUT.parent.mkdir(parents=True, exist_ok=True)

EVIDENCE: dict = {"timestamp_utc": datetime.now(timezone.utc).isoformat(), "sections": {}}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def synthetic_image(size=(1400, 900), fmt="JPEG"):
    img = Image.new("RGB", size, (70, 135, 70))
    out = io.BytesIO()
    img.save(out, format=fmt)
    return out.getvalue()


def fixture_readings(rows):
    from config.settings import SELECTED_FEATURES
    base = datetime(2026, 6, 1, 10, 0, tzinfo=timezone.utc)
    return [
        {**dict(zip(SELECTED_FEATURES, row)),
         "timestamp": (base + timedelta(minutes=5 * i)).isoformat()}
        for i, row in enumerate(rows)
    ]


def collect_environment():
    import platform
    import numpy
    import pandas
    import catboost
    import lightgbm
    import xgboost
    import torch
    import importlib.metadata as md
    section = {
        "python_version": sys.version.replace("\n", " "),
        "system": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "versions": {
            "numpy": numpy.__version__,
            "pandas": pandas.__version__,
            "catboost": catboost.__version__,
            "lightgbm": lightgbm.__version__,
            "xgboost": xgboost.__version__,
            "torch": torch.__version__,
            "keras": md.version("keras") if _pkg("keras") else None,
            "tensorflow": _tf_version(),
            "ultralytics": md.version("ultralytics") if _pkg("ultralytics") else None,
            "opencv-python-headless": _pkg_version("opencv-python-headless"),
            "fastapi": _pkg_version("fastapi"),
            "pytest": _pkg_version("pytest"),
        },
        "backend_selection": {
            "catboost_backend": "default (CPU)",
            "lightgbm_backend": "default (CPU)",
            "xgboost_backend": "default (CPU)",
            "keras_backend": "tensorflow" if _tf_version() else None,
            "torch_device": "cpu",
        },
    }
    return section


def _tf_version():
    try:
        import tensorflow as tf
        return tf.__version__
    except Exception:
        return None


def _pkg(name):
    import importlib.util
    return importlib.util.find_spec(name) is not None


def _pkg_version(name):
    import importlib.metadata as md
    try:
        return md.version(name)
    except Exception:
        return None


def collect_artifacts():
    artifacts = {}
    for rel in ["artifacts/catboost_tair.cbm", "artifacts/gru_model.keras",
                "artifacts/feature_scaler.json", "artifacts/target_scaler.json",
                "artifacts/metadata.json", "artifacts/cucumber_ensemble_manifest.json"]:
        p = BASE / rel
        artifacts[rel] = {"exists": p.is_file(), **({"sha256": sha256_file(p)} if p.is_file() else {})}
    weights = ["models/tomato/v1/best_finetuned_model.pth",
               "models/cucumber/v1/bestmodel.pt",
               "models/cucumber/v1/lesion_detector_yolo11n.pt"]
    for path in weights:
        p = BASE / path
        artifacts[path] = {"exists": p.is_file(), **({"sha256": sha256_file(p)} if p.is_file() else {})}
    return artifacts


def collect_tomato_climate():
    from config.settings import SELECTED_FEATURES
    from models.prediction_pipeline import PredictionPipeline
    pipeline = PredictionPipeline()
    pipeline.load_components()
    rows = [
        [23.5, 78.0, 430, 0, 1.1, 18.5, 82.0, 2.5, 0, 100],
        [23.6, 78.2, 432, 0, 1.1, 18.4, 82.1, 2.4, 0, 110],
        [23.7, 78.5, 433, 0, 1.2, 18.3, 82.3, 2.4, 0, 120],
        [23.8, 78.7, 434, 0, 1.2, 18.2, 82.4, 2.3, 0, 110],
        [23.7, 78.8, 435, 0, 1.2, 18.1, 82.6, 2.3, 0, 100],
        [23.6, 78.9, 435, 0, 1.2, 18.0, 82.7, 2.2, 0, 90],
    ]
    result = pipeline.predict(fixture_readings(rows))
    return {
        "gru_loaded": bool(pipeline.model_manager.humidity_model is not None),
        "catboost_loaded": bool(pipeline.model_manager.temperature_model is not None),
        "predicted_tair": result["Predicted_Tair"],
        "predicted_rhair": result["Predicted_Rhair"],
        "predicted_tair_catboost": result["Predicted_Tair_CatBoost"],
        "temperature_forecast_method": result["temperature_forecast_method"],
        "current_tair": result["Current_Tair"],
        "current_rhair": result["Current_Rhair"],
        "input_diagnostics": result["input_diagnostics"],
        "note": "persistence_fallback: CatBoost temperature is diagnostics-only, NOT a validated future forecast",
    }


def collect_cucumber_climate():
    from models.cucumber_prediction_pipeline import CucumberPredictionPipeline
    pipeline = CucumberPredictionPipeline()
    pipeline.load_components()
    rows = [
        [20.1, 82.4, 438, 0, 1.2, 17.7, 87.8, 3.2, 0, 0],
        [20.1, 82.6, 440, 0, 1.2, 17.6, 88.0, 3.0, 0, 0],
        [20.0, 83.0, 441, 0, 1.2, 17.5, 88.1, 3.1, 0, 0],
        [20.0, 83.3, 441, 0, 1.2, 17.4, 88.3, 2.9, 0, 0],
        [19.9, 83.5, 442, 0, 1.2, 17.4, 88.5, 2.8, 0, 0],
        [19.9, 83.8, 443, 0, 1.2, 17.3, 88.6, 2.8, 0, 0],
    ]
    result = pipeline.predict(fixture_readings(rows))
    return {
        "loaded": pipeline.models is not None,
        "predicted_tair": result["Predicted_Tair"],
        "predicted_rhair": result["Predicted_Rhair"],
        "current_tair": result["Current_Tair"],
        "current_rhair": result["Current_Rhair"],
        "feature_count": pipeline.EXPECTED_FEATURE_COUNT,
        "note": "delta-style semantics: predicted_* = current_* + ensemble_mean_prediction",
    }


def collect_disease_real():
    from agrisense.adapters import predict as disease_predict
    from PIL import Image as PILImage
    img = PILImage.new("RGB", (1400, 900), (70, 135, 70))
    tomato = disease_predict("tomato", img)
    cucumber = disease_predict("cucumber", img)
    return {
        "tomato": {"status": tomato.get("status"), "predicted_class": tomato.get("predicted_class"),
                   "confidence": tomato.get("confidence"), "model_version": tomato.get("model_version"),
                   "release_note": "validation_blocked_development_only"},
        "cucumber": {"status": cucumber.get("status"), "predicted_class": cucumber.get("predicted_class"),
                     "confidence": cucumber.get("confidence"), "model_version": cucumber.get("model_version"),
                     "release_note": "development_only_external_validation_pending"},
        "note": "Synthetic test images - repository ships no real leaf photographs. Real inference on repo weights.",
    }


def main():
    EVIDENCE["environment"] = collect_environment()
    EVIDENCE["artifacts"] = collect_artifacts()
    EVIDENCE["sections"]["tomato_climate"] = collect_tomato_climate()
    EVIDENCE["sections"]["cucumber_climate"] = collect_cucumber_climate()
    EVIDENCE["sections"]["disease"] = collect_disease_real()

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(EVIDENCE, indent=2))
    print(f"wrote {OUT}")
    print(json.dumps(EVIDENCE, indent=2)[:4000])


if __name__ == "__main__":
    main()
