from datetime import datetime
import numpy as np
import pytest

from models.cucumber_prediction_pipeline import CucumberPredictionPipeline


def test_cucumber_feature_engineering_matches_122_feature_contract():
    window = np.arange(60, dtype=float).reshape(6, 10)
    features = CucumberPredictionPipeline._feature_vector(window, datetime(2026, 6, 1, 12, 30))
    assert features.shape == (1, 122)
    assert np.isfinite(features).all()


def test_cucumber_pipeline_rejects_wrong_reading_count():
    pipeline = CucumberPredictionPipeline()
    pipeline.is_loaded = True
    pipeline.models = {"Tair": {}, "RHair": {}}
    with pytest.raises(ValueError, match="exactly 6"):
        pipeline.predict([])


def test_cucumber_real_artifact_load_and_prediction():
    from config.settings import SELECTED_FEATURES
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
    from datetime import timedelta
    base = datetime(2026, 6, 1, 10, 0)
    readings = [
        {**dict(zip(SELECTED_FEATURES, row)), "timestamp": (base + timedelta(minutes=5*i)).replace(tzinfo=__import__("datetime").timezone.utc)}
        for i, row in enumerate(rows)
    ]
    result = pipeline.predict(readings)
    assert set(["Current_Tair", "Current_Rhair", "Predicted_Tair", "Predicted_Rhair"]).issubset(result)
    assert np.isfinite([result["Predicted_Tair"], result["Predicted_Rhair"]]).all()
    assert 0 <= result["Predicted_Rhair"] <= 100
    assert result["Predicted_Tair"] == pytest.approx(19.917275375609464, abs=1e-10)
    assert result["Predicted_Rhair"] == pytest.approx(83.91680405100635, abs=1e-10)


def test_cucumber_pipeline_rejects_non_chronological_or_wrong_cadence():
    from datetime import timedelta, timezone
    from config.settings import SELECTED_FEATURES
    pipeline = CucumberPredictionPipeline()
    pipeline.load_components()
    base = datetime(2026, 6, 1, 10, 0, tzinfo=timezone.utc)
    values = [20, 80, 440, 0, 1, 18, 85, 2, 0, 100]
    readings = [
        {**dict(zip(SELECTED_FEATURES, values)), "timestamp": base + timedelta(minutes=5*i)}
        for i in range(6)
    ]
    readings[3]["timestamp"] = readings[2]["timestamp"] + timedelta(minutes=8)
    with pytest.raises(ValueError, match="interval"):
        pipeline.predict(readings)


def test_xgboost_native_handles_are_released_without_shutdown_exceptions():
    import subprocess
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    code = (
        "from models.cucumber_prediction_pipeline import CucumberPredictionPipeline; "
        "p=CucumberPredictionPipeline(); p.load_components(); print('loaded')"
    )
    completed = subprocess.run(
        [sys.executable, "-c", code], cwd=root, capture_output=True, text=True, timeout=60
    )
    assert completed.returncode == 0, completed.stderr
    assert "loaded" in completed.stdout
    assert "Exception ignored in: <function Booster.__del__" not in completed.stderr
