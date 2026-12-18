from datetime import datetime, timezone, timedelta
import os as _os
from tests.g01_test_support import authenticated_client
_os.environ.setdefault("AGRISENCE_TRUSTED_ADAPTER_TOKEN", "sensor-suite-adapter-secret-01")
TRUSTED_HEADERS = {
    "X-Agrisence-Trusted-Adapter-Token":
        _os.environ["AGRISENCE_TRUSTED_ADAPTER_TOKEN"]}
from fastapi.testclient import TestClient
import api.app as api_module


def test_rule_results_reach_correct_controllers(monkeypatch):
    class FakePredictor:
        def load_components(self):
            pass

        def predict(self, history):
            return {
                "Predicted_Tair": 26.0,
                "Predicted_Rhair": 70.0
            }

    class CaptureController:
        def __init__(self):
            self.received = None

        def evaluate(self, decision):
            self.received = decision
            return {
                "mode": "recommendation_only",
                "command": None,
                "executed": False,
                "source_decision": decision
            }

    rule4 = {"rule": "4_irrigation_greenhouse", "status": "test_rule4"}

    monkeypatch.setattr(api_module, "predictor", FakePredictor())
    monkeypatch.setattr(api_module, "models_loaded", False)
    # Keep Rule 3 real and valid for the authoritative controller; replace
    # only Rule 4 with the routing sentinel used by the historical test.
    real_evaluate_request = api_module.evaluate_request
    rule3_results = []

    def evaluate_request_spy(request):
        result = real_evaluate_request(request)
        rule3_results.append(result["results"]["rule3"])
        result["results"]["rule4"] = rule4
        return result

    monkeypatch.setattr(api_module, "evaluate_request", evaluate_request_spy)

    irrigation = CaptureController()
    monkeypatch.setattr(api_module, "irrigation_controller", irrigation)

    # Observe the exact Rule 3 object and the real controller result; do not
    # substitute a controller or silently fall through to the API fallback.
    real_ventilation = api_module.evaluate_vent_decision
    ventilation_calls = []

    def ventilation_spy(**kwargs):
        result = real_ventilation(**kwargs)
        ventilation_calls.append((kwargs, result))
        return result

    monkeypatch.setattr(api_module, "evaluate_vent_decision", ventilation_spy)
    now = datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(api_module, "_now_utc", lambda: now)

    api_module.buffer.clear()
    client = authenticated_client(api_module.app, headers=TRUSTED_HEADERS)

    start = now - timedelta(minutes=25)

    for i in range(6):
        response = client.post("/api/v1/readings", json={
            "Tair": 31,
            "Rhair": 65,
            "CO2air": 500,
            "VentLee": 0,
            "Ventwind": 0,
            "timestamp": (start + timedelta(minutes=5 * i)).isoformat(),
            "external": {
                "Tout": 20, "Rhout": 60,
                "Windsp": 2, "Rain": 0, "Iglob": 100
            }
        })
        assert response.status_code == 200, response.text

    response = client.post("/api/v1/cycle", json={
        "crop": "tomato",
        "stage": "vegetative"
    })

    assert response.status_code == 200, response.text
    assert len(rule3_results) == 1
    rule3 = rule3_results[0]
    assert rule3["rule"] == "3_greenhouse"
    assert rule3["details"]["factors"]["temp"] == "high"
    assert irrigation.received == rule4
    assert len(ventilation_calls) == 1
    assert ventilation_calls[0][0]["rule3_result"] == rule3

    body = response.json()
    ventilation = body["controllers"]["ventilation"]
    assert body["decisions"]["results"]["rule3"] == rule3
    assert ventilation["source_decision"] == rule3
    assert ventilation["decision"] == ventilation_calls[0][1]
    assert ventilation["decision"]["rule3_assessment"] == "internal_service_rule3_payload"
    assert ventilation["decision"]["rule3_targets"] == rule3["details"]["targets"]
    assert ventilation["decision"]["rule3_factors"] == rule3["details"]["factors"]
    # Even with a genuine high-temperature Rule 3 result, missing explicit
    # safety evidence and trustworthy position cannot authorize movement.
    decision = ventilation["decision"]
    assert decision["status"] == "blocked"
    assert decision["safe_to_move"] is False
    assert decision["safety_blocked"] is True
    assert decision["authorized_movement"] is None
    assert decision["proposed_movement"] is None
    assert decision["measurement_safety"]["weather_safety"]["provided"] is False
    assert decision["measurement_safety"]["weather_safety"]["eligible_for_movement"] is False
    assert ventilation["command"] is None
    assert body["controllers"]["irrigation"]["source_decision"] == rule4
    assert body["controllers"]["irrigation"]["executed"] is False
    assert body["controllers"]["ventilation"]["executed"] is False
    assert body["safety"]["actuator_execution_performed"] is False
    assert body["safety"]["pump_command_sent"] is False

    api_module.buffer.clear()
