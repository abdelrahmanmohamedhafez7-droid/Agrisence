from fastapi.testclient import TestClient
from api.app import app

import os as _os
from tests.g01_test_support import authenticated_client
_os.environ.setdefault("AGRISENCE_TRUSTED_ADAPTER_TOKEN", "sensor-suite-adapter-secret-01")
TRUSTED_HEADERS = {
    "X-Agrisence-Trusted-Adapter-Token":
        _os.environ["AGRISENCE_TRUSTED_ADAPTER_TOKEN"]}
client = authenticated_client(app, headers=TRUSTED_HEADERS)

def test_health_endpoint_is_safe_and_available():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["actuation_enabled"] is False

def test_config_exposes_model_contract():
    response = client.get("/api/v1/config")
    assert response.status_code == 200
    body = response.json()
    assert body["required_readings"] == 6
    assert body["forecast_horizon_minutes"] == 10
    assert len(body["features"]) == 10

def test_crop_registry_is_dynamic():
    response = client.get("/api/v1/profiles/crops")
    assert response.status_code == 200
    ids = {crop["id"] for crop in response.json()["crops"]}
    assert {"tomato", "cucumber"}.issubset(ids)


def test_cycle_reuses_loaded_prediction_pipeline(monkeypatch):
    import api.app as api_module
    from datetime import datetime, timezone, timedelta

    class FakePredictor:
        def __init__(self):
            self.load_calls = 0
            self.predict_calls = 0

        def load_components(self):
            self.load_calls += 1

        def predict(self, history):
            self.predict_calls += 1
            assert len(history) == 6
            return {"Predicted_Tair": 25.0, "Predicted_Rhair": 65.0}

    fake = FakePredictor()
    monkeypatch.setattr(api_module, "predictor", fake)
    monkeypatch.setattr(api_module, "models_loaded", False)
    api_module.buffer.clear()
    client = authenticated_client(api_module.app, headers=TRUSTED_HEADERS)

    start = datetime.now(timezone.utc) - timedelta(minutes=25)
    for index in range(6):
        payload = {
            "Tair": 25, "Rhair": 65, "CO2air": 500,
            "VentLee": 0, "Ventwind": 0,
            "timestamp": (start + timedelta(minutes=5 * index)).isoformat(),
            "external": {"Tout": 20, "Rhout": 60, "Windsp": 2, "Rain": 0, "Iglob": 100},
        }
        response = client.post("/api/v1/readings", json=payload)
        assert response.status_code == 200

    for _ in range(2):
        response = client.post("/api/v1/cycle", json={"crop": "tomato", "stage": "vegetative"})
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "completed"

    assert fake.load_calls == 1
    assert fake.predict_calls == 2
    api_module.buffer.clear()
    monkeypatch.setattr(api_module, "predictor", None)
    monkeypatch.setattr(api_module, "models_loaded", False)


def test_cycle_accepts_bh1750_lux_series_and_returns_dli_conversion(monkeypatch):
    import api.app as api_module
    from datetime import datetime, timedelta, timezone

    class FakePredictor:
        def load_components(self):
            pass
        def predict(self, history):
            return {"Predicted_Tair": 27.0, "Predicted_Rhair": 65.0}

    monkeypatch.setattr(api_module, "predictor", FakePredictor())
    monkeypatch.setattr(api_module, "models_loaded", False)
    api_module.buffer.clear()
    test_client = authenticated_client(api_module.app, headers=TRUSTED_HEADERS)
    start = datetime.now(timezone.utc) - timedelta(minutes=25)
    for index in range(6):
        payload = {
            "Tair": 27, "Rhair": 65, "CO2air": 500, "VentLee": 0, "Ventwind": 0,
            "timestamp": (start + timedelta(minutes=5 * index)).isoformat(),
            "external": {"Tout": 24, "Rhout": 60, "Windsp": 2, "Rain": 0, "Iglob": 250},
        }
        assert test_client.post("/api/v1/readings", json=payload).status_code == 200

    now = datetime.now(timezone.utc)
    lux_series = [
        {"timestamp": (now - timedelta(hours=24) + timedelta(minutes=15 * i)).isoformat(),
         "value": 10000, "unit": "lux", "source": "BH1750"}
        for i in range(97)
    ]
    response = test_client.post("/api/v1/cycle", json={
        "crop": "tomato", "stage": "vegetative", "local_datetime": now.isoformat(),
        "lux_series": lux_series,
    })
    assert response.status_code == 200, response.text
    rule3 = response.json()["decisions"]["results"]["rule3"]
    assert rule3["details"]["light_conversion"]["spectrum_profile"] == "daylight_sunlight"
    assert rule3["details"]["dli"]["complete"] is True
    api_module.buffer.clear()
    monkeypatch.setattr(api_module, "predictor", None)
    monkeypatch.setattr(api_module, "models_loaded", False)


def test_model_registry_endpoint_exposes_contract_and_adapter_types():
    response = client.get("/api/v1/models/registry")
    assert response.status_code == 200
    body = response.json()
    assert body["configured_roles"]["temperature"]["type"] == "catboost"
    assert body["configured_roles"]["humidity"]["type"] == "gru"
    assert "catboost" in body["registered_adapter_types"]
    assert "keras" in body["registered_adapter_types"]


def test_preplanting_endpoint_handles_open_field_and_greenhouse_without_model_buffer():
    client = authenticated_client(app, headers=TRUSTED_HEADERS)
    for environment in ("open_field", "greenhouse"):
        response = client.post("/api/v1/pre-planting/evaluate", json={
            "environment": environment, "soil_type": "sandy", "growing_medium": "mineral_soil",
            "soil": {"measurements": {"ph": 6.3, "ec": 1200}, "npk_mode": "device_reported_unverified"},
        })
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["workflow"] == "pre_planting"
        assert body["safety"]["ml_inference_performed"] is False
        assert body["safety"]["pump_command_sent"] is False
    assert client.get("/api/v1/health").json()["buffered_readings"] == 0


def test_preplanting_endpoint_rejects_invalid_environment():
    response = authenticated_client(app, headers=TRUSTED_HEADERS).post("/api/v1/pre-planting/evaluate", json={
        "environment": "farm", "soil": {"measurements": {"ph": 6.2}}
    })
    assert response.status_code == 422
