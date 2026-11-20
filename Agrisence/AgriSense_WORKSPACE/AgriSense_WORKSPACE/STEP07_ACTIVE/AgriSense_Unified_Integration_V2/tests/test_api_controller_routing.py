from datetime import datetime, timezone, timedelta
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

    rule3 = {"rule": "3_ventilation", "status": "test_rule3"}
    rule4 = {"rule": "4_irrigation_greenhouse", "status": "test_rule4"}

    monkeypatch.setattr(api_module, "predictor", FakePredictor())
    monkeypatch.setattr(api_module, "models_loaded", False)
    monkeypatch.setattr(
        api_module,
        "evaluate_request",
        lambda request: {
            "results": {"rule3": rule3, "rule4": rule4},
            "safety": {
                "actuator_execution_performed": False,
                "pump_command_sent": False
            }
        }
    )

    irrigation = CaptureController()
    ventilation = CaptureController()

    monkeypatch.setattr(api_module, "irrigation_controller", irrigation)
    monkeypatch.setattr(api_module, "ventilation_controller", ventilation)

    api_module.buffer.clear()
    client = TestClient(api_module.app)

    start = datetime.now(timezone.utc) - timedelta(minutes=25)

    for i in range(6):
        response = client.post("/api/v1/readings", json={
            "Tair": 25,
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
    assert irrigation.received == rule4
    assert ventilation.received == rule3

    body = response.json()
    assert body["controllers"]["irrigation"]["executed"] is False
    assert body["controllers"]["ventilation"]["executed"] is False
    assert body["safety"]["actuator_execution_performed"] is False
    assert body["safety"]["pump_command_sent"] is False

    api_module.buffer.clear()
