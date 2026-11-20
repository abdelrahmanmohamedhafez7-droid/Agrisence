from datetime import datetime, timedelta, timezone

import pytest

from system_orchestrator import SystemOrchestrator
from data_collection.data_buffer import DataBuffer
from config.settings import SELECTED_FEATURES


class FakeSensors:
    def process_reading(self, data):
        return dict(data)


class FakeAPIs:
    def fetch_all(self):
        return {"weather": {"Tout": 20, "Rhout": 55, "Windsp": 2,
                             "Rain": 0, "Iglob": 300}}


class FakePredictor:
    def load_components(self):
        pass

    def predict(self, readings):
        assert len(readings) == 6
        return {"Current_Tair": 25.0, "Current_Rhair": 60.0,
                "Predicted_Tair": 26.0, "Predicted_Rhair": 62.0}


def make_orchestrator(rule_capture):
    return SystemOrchestrator(
        sensors_manager=FakeSensors(), api_manager=FakeAPIs(),
        data_buffer=DataBuffer(), prediction_pipeline=FakePredictor(),
        rules_evaluator=lambda request: rule_capture.append(request) or {"ok": True},
    )


def test_collect_then_predict_and_forward_forecast():
    captured = []
    system = make_orchestrator(captured)
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for i in range(6):
        data = {"Tair": 25+i*.1, "Rhair": 60, "CO2air": 500,
                "VentLee": 20, "Ventwind": 30,
                "timestamp": start + timedelta(minutes=5*i)}
        status = system.add_reading(data)
    assert status["status"] == "ready"
    result = system.run_cycle(context={"crop": "tomato", "stage": "vegetative"})
    assert result["prediction"]["Predicted_Tair"] == 26.0
    assert captured[0]["config"]["forecast"] == {"temp_10m": 26.0, "rh_10m": 62.0}
    assert result["safety"]["pump_command_sent"] is False


def test_run_cycle_requires_six_readings():
    system = make_orchestrator([])
    with pytest.raises(RuntimeError, match="Need 6 readings"):
        system.run_cycle(context={"crop": "tomato", "stage": "vegetative"})


def test_missing_context_rejected_after_collection():
    system = make_orchestrator([])
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for i in range(6):
        data = {f: 1 for f in SELECTED_FEATURES}
        data.update({"timestamp": start + timedelta(minutes=5*i)})
        system.buffer.add_reading(data)
    with pytest.raises(ValueError, match="context.crop"):
        system.run_cycle(context={"stage": "vegetative"})
