from datetime import datetime, timezone, timedelta

import os as _os
from tests.g01_test_support import authenticated_client
_os.environ.setdefault("AGRISENCE_TRUSTED_ADAPTER_TOKEN", "sensor-suite-adapter-secret-01")
TRUSTED_HEADERS = {
    "X-Agrisence-Trusted-Adapter-Token":
        _os.environ["AGRISENCE_TRUSTED_ADAPTER_TOKEN"]}
from fastapi.testclient import TestClient


def test_irrigation_state_api_persists_confirmed_dose_and_rejects_duplicate(tmp_path, monkeypatch):
    import api.app as api_module
    from services.persistence import GreenhouseStore

    # Confirmed delivery is a trusted-adapter path: configure + present the token.
    monkeypatch.setenv("AGRISENCE_TRUSTED_ADAPTER_TOKEN", "test-trust-token")
    adapter = {"x-agrisence-trusted-adapter-token": "test-trust-token"}
    monkeypatch.setattr(api_module, "store", GreenhouseStore(tmp_path / "api.sqlite3"))
    client = authenticated_client(api_module.app, headers=TRUSTED_HEADERS)
    ts = datetime(2026, 11, 15, 7, tzinfo=timezone.utc)
    payload = {
        "crop": "tomato", "medium": "peat_perlite", "moisture_method": "capacitive_calibrated",
        "event_id": "confirmed-dose-001", "timestamp": ts.isoformat(),
        "delivered_ml": 150, "moisture_vwc_pct": 28,
    }
    first = client.post("/api/v1/irrigation/confirmed-dose", json=payload, headers=adapter)
    assert first.status_code == 200, first.text
    second = client.post("/api/v1/irrigation/confirmed-dose", json=payload, headers=adapter)
    assert second.status_code == 200, second.text
    state = client.get("/api/v1/irrigation/state", params={
        "crop": "tomato", "medium": "peat_perlite", "moisture_method": "capacitive_calibrated",
        "local_datetime": ts.isoformat(),
    })
    assert state.status_code == 200
    saved = state.json()["state"]
    assert saved["daily_used_ml"] == 150
    assert saved["cycle_used_ml"] == 150
    assert saved["last_dose_ml"] == 150
    assert saved["prev_moisture_vwc_pct"] == 28


def test_irrigation_state_snapshot_endpoint_validates_and_persists(tmp_path, monkeypatch):
    import api.app as api_module
    from services.persistence import GreenhouseStore

    # The write path is trusted-adapter only; configure the trusted boundary.
    monkeypatch.setenv("AGRISENCE_TRUSTED_ADAPTER_TOKEN", "test-trust-token")
    adapter = {"x-agrisence-trusted-adapter-token": "test-trust-token"}

    monkeypatch.setattr(api_module, "store", GreenhouseStore(tmp_path / "api.sqlite3"))
    client = authenticated_client(api_module.app, headers=TRUSTED_HEADERS)
    payload = {
        "crop": "cucumber", "medium": "coco", "moisture_method": "vwc",
        "state": {"daily_used_ml": 75, "cycle_used_ml": 200, "irrigating": False},
    }
    response = client.put("/api/v1/irrigation/state", json=payload, headers=adapter)
    assert response.status_code == 200, response.text
    assert response.json()["state"]["daily_used_ml"] == 75
    bad = dict(payload)
    bad["state"] = {"daily_used_ml": -5}
    assert client.put("/api/v1/irrigation/state", json=bad, headers=adapter).status_code == 422


def test_cycle_reuses_persisted_light_history_without_resending_samples(tmp_path, monkeypatch):
    import api.app as api_module
    from services.persistence import GreenhouseStore

    class FakePredictor:
        def load_components(self):
            pass
        def predict(self, history):
            return {"Predicted_Tair": 27.0, "Predicted_Rhair": 65.0}

    monkeypatch.setattr(api_module, "store", GreenhouseStore(tmp_path / "light.sqlite3"))
    monkeypatch.setattr(api_module, "predictor", FakePredictor())
    monkeypatch.setattr(api_module, "models_loaded", True)
    api_module.buffer.clear()
    client = authenticated_client(api_module.app, headers=TRUSTED_HEADERS)
    now = datetime.now(timezone.utc)
    start = now - timedelta(hours=24)
    # 15-minute samples spanning a rolling 24-hour window.
    lux = [
        {"timestamp": (start + timedelta(minutes=15 * i)).isoformat(), "value": 10000, "unit": "lux", "source": "BH1750"}
        for i in range(97)
    ]
    readings_start = now - timedelta(minutes=25)
    for i in range(6):
        ts = readings_start + timedelta(minutes=5 * i)
        body = {
            "Tair": 27, "Rhair": 65, "CO2air": 500, "VentLee": 0, "Ventwind": 0,
            "timestamp": ts.isoformat(),
            "external": {"Tout": 24, "Rhout": 60, "Windsp": 2, "Rain": 0, "Iglob": 250},
        }
        assert client.post("/api/v1/readings", json=body).status_code == 200

    first = client.post("/api/v1/cycle", json={
        "crop": "tomato", "stage": "vegetative", "local_datetime": now.isoformat(), "lux_series": lux,
    })
    assert first.status_code == 200, first.text
    first_dli = first.json()["decisions"]["results"]["rule3"]["details"]["dli"]
    assert first_dli["complete"] is True

    second = client.post("/api/v1/cycle", json={
        "crop": "tomato", "stage": "vegetative", "local_datetime": now.isoformat(),
    })
    assert second.status_code == 200, second.text
    second_dli = second.json()["decisions"]["results"]["rule3"]["details"]["dli"]
    assert second_dli["complete"] is True
    assert second_dli["dli_mol"] == first_dli["dli_mol"]
    api_module.buffer.clear()
    monkeypatch.setattr(api_module, "predictor", None)
    monkeypatch.setattr(api_module, "models_loaded", False)
