import os
from datetime import datetime, timedelta, timezone

import numpy as np
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation

# GC-S10: ingestion is the trusted internal adapter boundary, so the legacy
# anonymous postings are adapted to present the configured adapter credential
# instead of the boundary being weakened to keep them green. A caller with no
# credential is still refused (tests/g01/test_route_coverage.py proves that).
os.environ.setdefault("AGRISENCE_TRUSTED_ADAPTER_TOKEN", "s10-crop-routing-adapter")
ADAPTER = {"x-agrisence-trusted-adapter-token": "s10-crop-routing-adapter"}
def _six_readings(client):
    start = datetime.now(timezone.utc) - timedelta(minutes=25)
    for index in range(6):
        payload = {
            "Tair": 25.0, "Rhair": 65.0, "CO2air": 500,
            "VentLee": 0, "Ventwind": 0,
            "timestamp": (start + timedelta(minutes=5 * index)).isoformat(),
            "external": {"Tout": 20, "Rhout": 60, "Windsp": 2, "Rain": 0, "Iglob": 100},
        }
        response = client.post("/api/v1/readings", json=payload, headers=ADAPTER)
        assert response.status_code == 200, response.text


def test_cucumber_crop_uses_its_own_real_ensemble_through_api():
    import api.app as api_module
    api_module.buffer.clear()
    client = TestClient(api_module.app)
    _six_readings(client)

    response = client.post("/api/v1/cycle", json={"crop": "cucumber", "stage": "vegetative"})
    assert response.status_code == 200, response.text
    body = response.json()
    prediction = body["prediction"]
    assert prediction["input_diagnostics"]["crop_model"] == "cucumber_ensemble_v1_native"
    assert np.isfinite([prediction["Predicted_Tair"], prediction["Predicted_Rhair"]]).all()
    assert 0 <= prediction["Predicted_Rhair"] <= 100
    assert body["safety"]["actuator_execution_performed"] is False
    assert body["safety"]["pump_command_sent"] is False
    assert "cucumber" in api_module.crop_router.loaded_crops()
    api_module.buffer.clear()


def test_unknown_crop_does_not_fall_back_to_tomato_model():
    import api.app as api_module
    api_module.buffer.clear()
    client = TestClient(api_module.app)
    _six_readings(client)
    response = client.post("/api/v1/cycle", json={"crop": "unknown_crop", "stage": "vegetative"})
    assert response.status_code == 422
    assert "No enabled prediction model" in response.text
    api_module.buffer.clear()


def test_crop_model_registry_endpoint_lists_both_crop_models():
    response = TestClient(__import__("api.app", fromlist=["app"]).app).get("/api/v1/models/crops")
    assert response.status_code == 200
    ids = {item["id"] for item in response.json()["crops"] if item["enabled"]}
    assert {"tomato", "cucumber"}.issubset(ids)
