"""P0-C regression: legacy/scoped climate + irrigation state must not mix across
unrelated farms/plots, and a client-supplied state must never lower usage."""
from datetime import datetime, timezone, timedelta

import pytest


def _utc_now():
    return datetime.now(timezone.utc)


def _post_six_readings(client, farm=None, plot=None):
    now = _utc_now()
    start = now - timedelta(minutes=25)
    for i in range(6):
        ts = start + timedelta(minutes=5 * i)
        body = {
            "Tair": 27, "Rhair": 65, "CO2air": 500, "VentLee": 0, "Ventwind": 0,
            "timestamp": ts.isoformat(),
            "external": {"Tout": 24, "Rhout": 60, "Windsp": 2, "Rain": 0, "Iglob": 250},
        }
        if farm:
            body["farm"] = farm
        if plot:
            body["plot"] = plot
        response = client.post("/api/v1/readings", json=body)
        assert response.status_code == 200, response.text


def _fake_predictor(api_module, monkeypatch):
    class FakePredictor:
        def load_components(self):
            pass
        def predict(self, history):
            return {"Predicted_Tair": 27.0, "Predicted_Rhair": 65.0}

    monkeypatch.setattr(api_module, "predictor", FakePredictor())
    monkeypatch.setattr(api_module, "models_loaded", True)


def _scope_buffers(api_module):
    """Return (default buffer, scoped buffer) keys for cleanup in tests."""
    return list(api_module._buffers.keys())


def test_readings_buffer_is_scoped_by_farm_and_plot(tmp_path, monkeypatch):
    import api.app as api_module
    from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
    _fake_predictor(api_module, monkeypatch)
    client = TestClient(api_module.app)
    api_module.buffer.clear()
    for scoped in list(api_module._buffers.values()):
        scoped.clear()

    # Six readings pinned to farm A:
    _post_six_readings(client, farm="farm-a")
    assert len(_scope_buffers(api_module)) >= 1  # farm-a buffer exists
    assert len(api_module._buffers[("farm-a", None)]) == 6
    # The default buffer is untouched.
    assert len(api_module.buffer) == 0

    # Six readings pinned to farm B (fresh sequence):
    _post_six_readings(client, farm="farm-b")
    assert len(api_module._buffers[("farm-b", None)]) == 6
    # Farm-a history never merged into farm-b (and vice versa).
    assert len(api_module._buffers[("farm-a", None)]) == 6

    api_module.buffer.clear()
    for scoped in list(api_module._buffers.values()):
        scoped.clear()
    api_module._buffers.clear()


def test_cycle_rejects_mismatched_scope_buffer(tmp_path, monkeypatch):
    """A cycle run for farm B must not consume farm A's readings."""
    import api.app as api_module
    from fastapi.testclient import TestClient

    _fake_predictor(api_module, monkeypatch)
    client = TestClient(api_module.app)
    api_module.buffer.clear()
    for scoped in list(api_module._buffers.values()):
        scoped.clear()

    _post_six_readings(client, farm="farm-a")
    response = client.post("/api/v1/cycle", json={
        "crop": "tomato", "stage": "vegetative", "environment": "greenhouse",
        "farm": "farm-b",
    })
    assert response.status_code == 409, response.text
    assert "Need" in response.json()["detail"]

    api_module.buffer.clear()
    for scoped in list(api_module._buffers.values()):
        scoped.clear()
    api_module._buffers.clear()


def test_cycle_client_state_claim_is_never_trusted(tmp_path, monkeypatch):
    """A client-supplied state snapshot must not seed authoritative state."""
    import api.app as api_module
    from services.persistence import GreenhouseStore
    from fastapi.testclient import TestClient

    monkeypatch.setattr(api_module, "store", GreenhouseStore(tmp_path / "cycle.sqlite3"))
    _fake_predictor(api_module, monkeypatch)
    client = TestClient(api_module.app)
    api_module.buffer.clear()

    _post_six_readings(client)

    # Persist an authoritative state for this scope via the trusted-adapter PUT.
    monkeypatch.setenv("AGRISENCE_TRUSTED_ADAPTER_TOKEN", "p0-c-trust-token")
    ts = _utc_now()
    real_state = {"daily_used_ml": 300.0, "cycle_used_ml": 300.0, "irrigating": False}
    put = client.put("/api/v1/irrigation/state", json={
        "crop": "tomato", "medium": "peat_perlite",
        "moisture_method": "capacitive_calibrated", "state": real_state,
    }, headers={"x-agrisence-trusted-adapter-token": "p0-c-trust-token"})
    assert put.status_code == 200, put.text

    # Client claims absurdly low usage to bypass limits:
    response = client.post("/api/v1/cycle", json={
        "crop": "tomato", "stage": "vegetative", "environment": "greenhouse",
        "medium": "peat_perlite", "moisture_method": "capacitive_calibrated",
        "local_datetime": ts.isoformat(),
        "irrigation": {"medium": "peat_perlite", "moisture_method": "capacitive_calibrated",
                        "dose": {"water_level": {"source": "sensor"}, "target_moisture": "unknown"},
                        "state": {"daily_used_ml": 5.0, "cycle_used_ml": 5.0, "irrigating": False}},
    })
    assert response.status_code == 200, response.text
    data = response.json()

    # The authoritative persisted state (300 ml) is used, never the client's claim.
    assert data["decisions"]["safety"]["client_state_claim"]["provided"] is True
    conflicts = data["decisions"]["safety"]["client_state_claim"]["ignored_conflicts"]
    assert any("daily_used_ml=5.0" in conflict for conflict in conflicts)
    persisted = api_module.store.get_irrigation_state(
        "tomato", "peat_perlite", "capacitive_calibrated",
        datetime.now(timezone.utc).date(),
    )
    assert persisted["daily_used_ml"] == 300.0  # server persisted, untouched by client claim

    api_module.buffer.clear()


def test_light_samples_are_scoped_by_farm_and_invisible_to_other_scopes(tmp_path, monkeypatch):
    from services.persistence import GreenhouseStore

    store = GreenhouseStore(tmp_path / "light_scope.sqlite3")
    now = datetime.now(timezone.utc)
    samples = [{"timestamp": now.isoformat(), "value": 1.5, "unit": "lux"}]
    assert store.add_light_samples("lux", samples, farm="farm-a") == 1
    sample_date = now.date()

    assert len(store.get_light_samples("lux", sample_date, timezone.utc, farm="farm-a")) == 1
    assert len(store.get_light_samples("lux", sample_date, timezone.utc, farm="farm-b")) == 0
    # Legacy unscoped reads never see scoped data (no silent mix).
    assert len(store.get_light_samples("lux", sample_date, timezone.utc)) == 0


def test_cycle_reports_scope_and_rejects_invalid_scope(monkeypatch):
    import api.app as api_module
    from fastapi.testclient import TestClient

    _fake_predictor(api_module, monkeypatch)
    client = TestClient(api_module.app)
    api_module.buffer.clear()

    response = client.post("/api/v1/cycle", json={
        "crop": "tomato", "stage": "vegetative", "environment": "greenhouse",
        "farm": "   ",
    })
    assert response.status_code == 422, response.text

    api_module.buffer.clear()


def test_cycle_legibility_of_scoped_response(tmp_path, monkeypatch):
    """The legacy cycle response carries the trusted scope requested, never an auto-scope."""
    import api.app as api_module
    from fastapi.testclient import TestClient

    _fake_predictor(api_module, monkeypatch)
    client = TestClient(api_module.app)
    api_module.buffer.clear()
    for scoped in list(api_module._buffers.values()):
        scoped.clear()
    api_module._buffers.clear()

    _post_six_readings(client, farm="farm-a", plot="plot-1")
    response = client.post("/api/v1/cycle", json={
        "crop": "tomato", "stage": "vegetative", "environment": "greenhouse",
        "farm": "farm-a", "plot": "plot-1",
        "local_datetime": _utc_now().isoformat(),
    })
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["scope"] == {"farm": "farm-a", "plot": "plot-1"}

    api_module.buffer.clear()
    for scoped in list(api_module._buffers.values()):
        scoped.clear()
    api_module._buffers.clear()
