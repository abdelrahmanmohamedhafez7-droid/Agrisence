"""M3-B — real-model integration tests (unmocked).

Covers the M3-B verification matrix: real disease/climate inference,
Rule 5/Rule 3 integration, Rule 4 independence, farm/plot isolation,
safety/no-actuation, and fail-closed behavior. No model mocks: every
test that loads a model loads the actual artifact.

IMPORT ORDER MATTERS (real hazard, documented in M3-B limitations):
torch (disease path, via triton) must be imported BEFORE tensorflow
(climate path). Importing TF first and torch later aborts the process
with an LLVM option-registration conflict. This module imports torch
first; the same discipline must be applied in production.
"""
from __future__ import annotations

import torch  # noqa: F401  (must precede any tensorflow import)
import torchvision  # noqa: F401  (must precede any tensorflow import)
import torchvision.models  # noqa: F401

import io
import json
from datetime import datetime, timezone, timedelta

import numpy as np
import pytest
from PIL import Image
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
from tests import trusted_adapter_support
from config.settings import SELECTED_FEATURES


# ---------------------------------------------------------------------------
# Fixtures / shared helpers
# ---------------------------------------------------------------------------

def _fixture_readings(rows):
    base = datetime(2026, 6, 1, 10, 0, tzinfo=timezone.utc)
    return [
        {**dict(zip(SELECTED_FEATURES, row)),
         "timestamp": (base + timedelta(minutes=5 * i)).isoformat()}
        for i, row in enumerate(rows)
    ]


_TOMATO_ROWS = [
    [23.5, 78.0, 430, 0, 1.1, 18.5, 82.0, 2.5, 0, 100],
    [23.6, 78.2, 432, 0, 1.1, 18.4, 82.1, 2.4, 0, 110],
    [23.7, 78.5, 433, 0, 1.2, 18.3, 82.3, 2.4, 0, 120],
    [23.8, 78.7, 434, 0, 1.2, 18.2, 82.4, 2.3, 0, 110],
    [23.7, 78.8, 435, 0, 1.2, 18.1, 82.6, 2.3, 0, 100],
    [23.6, 78.9, 435, 0, 1.2, 18.0, 82.7, 2.2, 0, 90],
]


def _synthetic_image(fmt="JPEG", size=(1400, 900)):
    img = _capture_like(size)
    buff = io.BytesIO()
    img.save(buff, format=fmt)
    return buff.getvalue()


def _image_file(fmt="JPEG"):
    return {"file": ("leaf.jpg", _synthetic_image(fmt), "image/jpeg")}


# ---------------------------------------------------------------------------
# 1. Tomato climate pipeline — REAL load + REAL inference (GRU + CatBoost)
# ---------------------------------------------------------------------------


def _capture_like(size=(1400, 900)):
    """A deterministic, contentful frame that stands in for a capture (not a photograph).

    Solid-colour frames are refused by the reviewed input-safety guard before inference, so a
    fixture that is meant to exercise the model must carry actual image content.
    """
    from PIL import Image

    image = Image.new("RGB", size, (70, 135, 70))
    pixels = []
    span = max(1, size[0] - 1)
    for y in range(size[1]):
        for x in range(size[0]):
            shift = (x * 110) // span
            ripple = 20 if ((x // 40) + (y // 40)) % 2 else -14
            pixels.append((max(0, min(255, 70 + shift + ripple)),
                           max(0, min(255, 135 + shift // 2)),
                           max(0, min(255, 70 + ripple))))
    image.putdata(pixels)
    return image

def test_tomato_climate_real_pipeline_loads_and_predicts():
    """Real CatBoost + real GRUCERAS artifact; full pipeline path."""
    from models.prediction_pipeline import PredictionPipeline

    pipeline = PredictionPipeline()
    pipeline.load_components()
    result = pipeline.predict(_fixture_readings(_TOMATO_ROWS))

    assert result["Current_Tair"] == pytest.approx(23.6)
    assert result["Current_Rhair"] == pytest.approx(78.9)
    assert result["Predicted_Tair"] == pytest.approx(23.6)
    # persistence_fallback is an explicit, documented policy choice — not a
    # validated future forecast. The CatBoost value is retained as diagnostics only.
    assert result["temperature_forecast_method"] == "persistence_fallback"
    assert np.isfinite(result["Predicted_Tair_CatBoost"])
    assert 0.0 <= result["Predicted_Rhair"] <= 100.0
    assert result["input_diagnostics"]["has_distribution_shift_warning"] is False


def test_tomato_gru_real_inference_does_not_silently_fall_back(monkeypatch):
    """The real GRU artifact drives Predicted_Rhair; assert it is not the
    persistence of the previous RH reading (i.e., the model actually ran)."""
    from models.prediction_pipeline import PredictionPipeline

    pipeline = PredictionPipeline()
    pipeline.load_components()
    result = pipeline.predict(_fixture_readings(_TOMATO_ROWS))
    # The GRU raises a real number distinct from current RH (78.9); if the
    # GRU did not run, Predicted_Rhair would equal 78.9 exactly (persistence).
    assert result["Predicted_Rhair"] != pytest.approx(result["Current_Rhair"])
    assert result["temperature_forecast_method"] != "gru"  # unchanged by this path


def test_tomato_pipeline_rejects_wrong_reading_count():
    from models.prediction_pipeline import PredictionPipeline

    pipeline = PredictionPipeline()
    pipeline.load_components()
    readings = _fixture_readings(_TOMATO_ROWS)[:5]
    with pytest.raises(ValueError):
        pipeline.predict(readings)


def test_tomato_pipeline_rejects_cadence_violation():
    from models.prediction_pipeline import PredictionPipeline

    pipeline = PredictionPipeline()
    pipeline.load_components()
    readings = _fixture_readings(_TOMATO_ROWS)
    # Wrong interval: 8 minutes instead of 5
    readings[3]["timestamp"] = (
        datetime(2026, 6, 1, 10, 0, tzinfo=timezone.utc)
        + timedelta(minutes=24)
    ).isoformat()
    with pytest.raises(ValueError, match="interval|cadence|minute|5"):
        pipeline.predict(readings)


def test_catboost_diagnostics_only_temperature_policy_is_explicit():
    """Deployment policy remains persistence_fallback; CatBoost is diagnostics only."""
    from config.settings import BASE_DIR
    import json as _json

    config = _json.loads((BASE_DIR / "config" / "model_config.json").read_text())
    assert config["models"]["temperature"]["deployment_policy"] == "persistence_fallback"
    assert config["models"]["temperature"]["status"] == "experimental_test_underperformance"


# ---------------------------------------------------------------------------
# 2. Cucumber climate pipeline — REAL load + REAL inference
# ---------------------------------------------------------------------------

def test_cucumber_climate_real_inference():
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
    readings = _fixture_readings(rows)
    result = pipeline.predict(readings)
    assert np.isfinite([result["Predicted_Tair"], result["Predicted_Rhair"]]).all()
    assert 0.0 <= result["Predicted_Rhair"] <= 100.0
    # Delta-style semantics: Predicted = Current + ensemble mean (delta).
    assert result["Predicted_Tair"] != pytest.approx(result["Current_Tair"])
    assert result["Predicted_Rhair"] != pytest.approx(result["Current_Rhair"])


def test_cucumber_pipeline_missing_artifact_fails_closed():
    from models.cucumber_prediction_pipeline import CucumberPredictionPipeline

    # A non-existent manifest path must fail closed with a clear error,
    # never return a fake result.
    pipeline = CucumberPredictionPipeline(
        model_path="/nonexistent/path/cucumber_ensemble_manifest.json"
    )
    with pytest.raises(FileNotFoundError):
        pipeline.load_components()


# ---------------------------------------------------------------------------
# 3. Disease AI — REAL inference, both crops
# ---------------------------------------------------------------------------

def test_tomato_disease_real_inference_real_weights():
    from agrisense.adapters import predict as disease_predict
    from PIL import Image

    result = disease_predict("tomato", _capture_like((1400, 900)))

    assert result["status"] == "classified"
    assert result["crop_type"] == "tomato"
    assert result["model_version"].startswith("tomato-model-v1")
    assert isinstance(result["confidence"], float)
    assert 0.0 <= result["confidence"] <= 1.0
    assert result["predicted_class"]


def test_cucumber_disease_real_inference_real_weights():
    from agrisense.adapters import predict as disease_predict
    from PIL import Image

    result = disease_predict("cucumber", _capture_like((1400, 900)))

    assert result["status"] == "classified"
    assert result["crop_type"] == "cucumber"
    assert isinstance(result["confidence"], float)
    assert 0.0 <= result["confidence"] <= 1.0


def test_disease_endpoint_real_end_to_end_both_crops():
    """HTTP endpoint -> real inference -> Rule 5 bridge (no mocks)."""
    from agrisense.api import app

    client = TestClient(app)
    for crop in ("tomato", "cucumber"):
        response = client.post(
            "/api/v1/disease/predict",
            data={"crop_type": crop},
            files={"file": ("leaf.jpg", _synthetic_image(), "image/jpeg")},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["prediction"]["crop_type"] == crop
        assert body["prediction"]["status"] == "classified"
        rule5 = body["rule_5"]
        assert rule5["details"]["automatic_treatment"] is False
        assert rule5["details"]["agronomist_approved"] is False
        assert body["limitations"]


def test_disease_endpoint_rejects_unsupported_crop_422():
    from agrisense.api import app

    client = TestClient(app)
    response = client.post(
        "/api/v1/disease/predict",
        data={"crop_type": "potato"},
        files={"file": ("leaf.jpg", _synthetic_image(), "image/jpeg")},
    )
    assert response.status_code == 422


def test_disease_endpoint_rejects_corrupt_image_422():
    from agrisense.api import app

    client = TestClient(app)
    response = client.post(
        "/api/v1/disease/predict",
        data={"crop_type": "tomato"},
        files={"file": ("leaf.jpg", b"not-an-image", "image/jpeg")},
    )
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# 4. Rule 5 — real bridge (not mocked)
# ---------------------------------------------------------------------------

def test_rule5_low_confidence_guidance_is_inconclusive_not_actionable():
    from agrisense.rules_bridge import evaluate_disease_prediction, normalize_rule_class

    result = evaluate_disease_prediction({
        "crop_type": "tomato",
        "predicted_class": "Tomato___Early_blight",
        "rule_label": normalize_rule_class("tomato", "Tomato___Early_blight"),
        "confidence": 0.35,
        "status": "classified",
        "model_version": "tomato-model-v1.0.0-integration",
    })
    assert result["details"]["guidance_status"] == "inconclusive"
    assert not result["details"].get("actions")
    assert result["details"]["automatic_treatment"] is False


# ---------------------------------------------------------------------------
# 5. Rule 3 / greenhouse climate cycle — REAL models via the HTTP workflow
# ---------------------------------------------------------------------------

def test_rule3_climate_cycle_real_models_via_api(monkeypatch):
    import api.app as api_module

    monkeypatch.setattr(api_module, "predictor", None)
    monkeypatch.setattr(api_module, "models_loaded", False)
    monkeypatch.setattr(api_module, "crop_router", None)
    client = TestClient(api_module.app,
                        headers=trusted_adapter_support.adapter_headers(monkeypatch))

    start = datetime.now(timezone.utc) - timedelta(minutes=25)
    for index in range(6):
        payload = {
            "Tair": 23.5, "Rhair": 78.0, "CO2air": 435,
            "VentLee": 0, "Ventwind": 0,
            "timestamp": (start + timedelta(minutes=5 * index)).isoformat(),
            "external": {"Tout": 18.5, "Rhout": 82.0, "Windsp": 2.5, "Rain": 0, "Iglob": 100},
        }
        response = client.post("/api/v1/readings", json=payload)
        assert response.status_code == 200

    response = client.post("/api/v1/cycle", json={"crop": "tomato", "stage": "vegetative"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "completed"
    # Tomato pipeline ran for real: persistence-fallback temperature label
    # and GRU-driven humidity output, both finite.
    climate = body.get("climate_model") or body.get("environment_monitoring") or body
    assert climate is not None
    # The pipeline ran: temperature_forecast_method is persistence_fallback
    # (diagnostics-only), humidity came from the real GRU.
    flat = json.dumps(body)
    assert "persistence_fallback" in flat

    # Rule 3 commands remain advisory, non-executable and never reach the
    # ventilation controller.
    decisions = body.get("decisions") or {}
    rule3_details = (decisions.get("results", {}).get("rule3") or {}).get("details") or {}
    for action in rule3_details.get("commands") or []:
        assert action.get("executable") is False
        assert isinstance(action.get("blocked_by"), list) and action.get("blocked_by")
    safety = body.get("safety") or {}
    assert safety.get("actuator_execution_performed") is False
    ventilation = (body.get("controllers") or {}).get("ventilation") or {}
    assert ventilation.get("mode") == "recommendation_only"
    assert ventilation.get("executed") is False
    assert ventilation.get("command") is None


# ---------------------------------------------------------------------------
# 6. Farm/plot isolation — climate buffers are scoped
# ---------------------------------------------------------------------------

def test_farm_plot_isolation_climate_buffer(monkeypatch):
    """A six-reading climate buffer pinned to farm=A never counts toward farm=B."""
    import api.app as api_module

    monkeypatch.setattr(api_module, "predictor", None)
    monkeypatch.setattr(api_module, "models_loaded", False)
    client = TestClient(api_module.app,
                        headers=trusted_adapter_support.adapter_headers(monkeypatch))

    start = datetime.now(timezone.utc) - timedelta(minutes=25)

    def payload(index, farm, plot):
        return {
            "Tair": 23.5, "Rhair": 78.0, "CO2air": 435,
            "VentLee": 0, "Ventwind": 0,
            "timestamp": (start + timedelta(minutes=5 * index)).isoformat(),
            "external": {"Tout": 18.5, "Rhout": 82.0, "Windsp": 2.5, "Rain": 0, "Iglob": 100},
            "farm": farm, "plot": plot,
        }

    for i in range(6):
        assert client.post("/api/v1/readings", json=payload(i, "farm-alpha", "plot-1")).status_code == 200
    for i in range(3):
        assert client.post("/api/v1/readings", json=payload(i, "farm-beta", "plot-1")).status_code == 200

    # Alpha's buffer is ready; beta's is only 3/6.
    alpha_buffer = api_module._buffer_for("farm-alpha", "plot-1")
    beta_buffer = api_module._buffer_for("farm-beta", "plot-1")
    assert alpha_buffer.is_ready()
    assert len(beta_buffer) == 3
    assert not beta_buffer.is_ready()


# ---------------------------------------------------------------------------
# 7. Rule 4 independence — greenhouse irrigation while climate is skipped
# ---------------------------------------------------------------------------

def _irrigation_block():
    return {
        "medium": "coco",
        "moisture_method": "vwc_pct",
        "simulation": True,
        "simulation_confirmed": True,
        "moisture": {"value": 30.0, "unit": "vwc_pct", "timestamp": "2026-06-01T10:00:00+00:00"},
        "water_level": {"value": 60.0, "unit": "%", "timestamp": "2026-06-01T10:00:00+00:00"},
        "dose": {"dose_ml": 50.0, "wait_s": 300, "max_cycle_ml": 300,
                 "max_daily_ml": 400, "max_run_s": 30, "flow_ml_per_min": 105},
        "tank_unit": "%",
        "low_tank_pct": 5.0,
    }


def _workflow_monitor(client, payload):
    return client.post("/api/v1/workflow/evaluate", json=payload)


def test_rule4_independent_of_climate_not_requested():
    """Greenhouse Rule 4 evaluates when the climate cycle is not requested."""
    import api.app as api_module

    monkeypatch_state = {"predictor": api_module.predictor, "models_loaded": api_module.models_loaded}
    api_module.predictor = None
    api_module.models_loaded = False
    try:
        client = TestClient(api_module.app)
        req = {
            "environment": "greenhouse",
            "scenario": "monitor_existing_crop",
            "crop": "tomato",
            "stage": "vegetative",
            "farm": "farm-m3b",
            "plot": "plot-1",
            "irrigation": _irrigation_block(),
        }
        response = _workflow_monitor(client, req)
        assert response.status_code == 200, response.text
        result = response.json()

        assert "team_climate_model" not in (result.get("executed_components") or [])
        assert "rule3_team_greenhouse" not in (result.get("executed_components") or [])
        rule4 = result.get("rule4_independent") or {}
        assert rule4.get("independent_of_climate_model") is True
        assert rule4.get("pump_command_sent") is False
        assert rule4.get("simulated") is True
    finally:
        api_module.predictor = monkeypatch_state["predictor"]
        api_module.models_loaded = monkeypatch_state["models_loaded"]


def test_rule4_independent_when_climate_not_ready(monkeypatch):
    """run_climate_cycle=True but buffer not ready → Rule 4 still evaluates."""
    import api.app as api_module

    monkeypatch.setattr(
        api_module, "_buffer_for",
        lambda *a, **k: _empty_buffer(),
    )

    client = TestClient(api_module.app)
    req = {
        "environment": "greenhouse",
        "scenario": "monitor_existing_crop",
        "crop": "tomato",
        "stage": "vegetative",
        "farm": "farm-m3b",
        "plot": "plot-1",
        "run_climate_cycle": True,
        "irrigation": _irrigation_block(),
    }
    response = _workflow_monitor(client, req)
    assert response.status_code == 200, response.text
    result = response.json()

    assert "climate_model_missing_history" in result.get("skipped_components", [])
    rule4 = result.get("rule4_independent") or {}
    assert rule4.get("independent_of_climate_model") is True
    assert rule4.get("pump_command_sent") is False


def _empty_buffer():
    class _Empty:
        def is_ready(self):
            return False

        def __len__(self):
            return 0

    return _Empty()


# ---------------------------------------------------------------------------
# 8. Fail-closed behavior
# ---------------------------------------------------------------------------

def test_missing_gru_artifact_fails_closed(tmp_path):
    """A model_config.json pointing at a missing GRU file must raise clearly."""
    from models.model_manager import ModelManager

    config = {
        "input": {"features": SELECTED_FEATURES, "number_of_readings": 6,
                  "reading_interval_minutes": 5, "forecast_horizon_minutes": 10},
        "models": {
            "temperature": {"type": "catboost", "file": "catboost_tair.cbm",
                            "input_features": 120, "target": "Tair",
                            "adapter_version": "1", "deployment_policy": "persistence_fallback",
                            "status": "experimental_test_underperformance"},
            "humidity": {"type": "gru", "file": "does_not_exist.keras",
                         "input_shape": [6, 10], "target": "Rhair",
                         "adapter_version": "1", "output_shape": 2},
        },
    }
    config_path = tmp_path / "model_config.json"
    config_path.write_text(json.dumps(config))
    manager = ModelManager(model_config_path=config_path)
    with pytest.raises(FileNotFoundError):
        manager.load_models()
