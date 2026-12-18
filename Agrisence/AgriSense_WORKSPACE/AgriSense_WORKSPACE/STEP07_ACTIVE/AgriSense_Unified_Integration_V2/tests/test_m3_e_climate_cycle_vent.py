"""CP05-1: climate cycle ventilation is explicit, scoped and read-only."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
import api.app as api_module
from services.persistence import GreenhouseStore
from services.vent_simulation import VentSimulation
from test_m3_e_vent_fault_assessment import _snapshot

FARM, PLOT = "al_zahra", "cycle-a"


class _Predictor:
    def __init__(self):
        self.calls = 0
    def predict(self, history):
        self.calls += 1
        return {"Current_Tair": history[-1]["Tair"], "Current_Rhair": history[-1]["Rhair"],
                "Predicted_Tair": 10.0, "Predicted_Rhair": 99.0}


class _Router:
    def list_crops(self):
        return [{"id": "tomato", "enabled": True}]


@pytest.fixture
def cycle_env(tmp_path, monkeypatch):
    now = datetime.now(timezone.utc)
    store = GreenhouseStore(str(tmp_path / "cycle.sqlite3"))
    sim = VentSimulation(store)
    monkeypatch.setattr(api_module, "store", store)
    monkeypatch.setattr(api_module, "vent_sim", sim)
    monkeypatch.setattr(api_module, "_now_utc", lambda: now)
    predictor = _Predictor()
    monkeypatch.setattr(api_module, "predictor", predictor)
    monkeypatch.setattr(api_module, "crop_router", _Router())
    monkeypatch.setattr(api_module, "models_loaded", True)
    api_module._clear_all_buffers()
    env = SimpleNamespace(client=TestClient(api_module.app), store=store, sim=sim,
                          now=now, predictor=predictor)
    yield env
    api_module._clear_all_buffers()


def _buffer(env, farm=FARM, plot=PLOT, temp=30.5, rh=70):
    buf = api_module._buffer_for(farm, plot)
    for i in range(6):
        buf.add_reading({"Tair": temp, "Rhair": rh, "CO2air": 500, "VentLee": 0,
                         "Ventwind": 0, "Tout": 25.0, "Rhout": 55.0,
                         "Windsp": 2.0, "Rain": 0.0, "Iglob": 100,
                         "timestamp": env.now - timedelta(minutes=5 * (5-i))})


def _initialize(env, window="a", farm=FARM, plot=PLOT, state="closed"):
    env.sim.initialize_state(farm, plot, window=window, state=state, quality="ok",
        initialization_evidence={"provenance": "synthetic_fixture", "synthetic": True},
        event_id=f"init-{farm}-{plot}-{window}", simulation=True, simulation_confirmed=True,
        now=env.now - timedelta(seconds=600))


def _evidence(env, window="a", farm=FARM, plot=PLOT, temp=30.5, rh=70):
    def reading(value, unit):
        return {"value": value, "unit": unit, "timestamp": env.now.isoformat(),
                "quality": "ok", "source": "synthetic_fixture"}
    return {"window": window, "air_t": reading(temp, "°C"), "air_rh": reading(rh, "%RH"),
            "outside_t": reading(25.0, "°C"), "outside_rh": reading(55.0, "%RH"),
            "weather_safety": {"provenance": "synthetic_fixture", "hazard_state": "clear",
                "quality": "ok", "timestamp": env.now.isoformat(),
                "scope": {"farm": farm, "plot": plot}, "wind_speed_m_s": 2.0, "rain_mm": 0.0}}


def _cycle(env, **extra):
    return env.client.post("/api/v1/cycle", json={"crop": "tomato", "stage": "vegetative",
                                                 "farm": FARM, "plot": PLOT, **extra})


def test_missing_cycle_safety_evidence_does_not_become_trusted(cycle_env):
    env = cycle_env
    _buffer(env)
    _initialize(env)
    before = _snapshot(env.store)
    response = _cycle(env)
    assert response.status_code == 200, response.text
    vent = response.json()["controllers"]["ventilation"]
    assert vent["decision"]["authorized_movement"] is None
    assert vent["decision"]["measurement_safety"]["weather_safety"]["provided"] is False
    assert vent["command"] is None and vent["executed"] is False
    assert _snapshot(env.store) == before
    assert env.predictor.calls == 1


def test_explicit_cycle_safety_uses_snapshot_without_new_operation(cycle_env):
    env = cycle_env
    _buffer(env)
    _initialize(env)
    before = _snapshot(env.store)
    result = _cycle(env, ventilation_safety=_evidence(env))
    assert result.status_code == 200, result.text
    vent = result.json()["controllers"]["ventilation"]
    assert vent["decision"]["confirmed_reported_position"] == "closed"
    assert vent["decision"]["authorized_movement"]["to"] == "open"
    assert vent["fault_assessment"]["confirmed_simulated_position"] == "closed"
    assert vent["command"] is None and vent["executed"] is False
    assert _snapshot(env.store) == before
    assert env.predictor.calls == 1


@pytest.mark.parametrize("change", ["stale_weather", "adverse_weather", "missing_weather",
                                   "mismatched_temp", "mismatched_outdoor", "other_timestamp",
                                   "untrusted_source", "invalid_quality"])
def test_cycle_never_promotes_missing_stale_or_misaligned_evidence(cycle_env, change):
    env = cycle_env
    _buffer(env)
    _initialize(env)
    evidence = _evidence(env)
    if change == "stale_weather":
        evidence["weather_safety"]["timestamp"] = (env.now - timedelta(hours=2)).isoformat()
    elif change == "adverse_weather":
        evidence["weather_safety"]["hazard_state"] = "adverse"
    elif change == "missing_weather":
        evidence.pop("weather_safety")
    elif change == "mismatched_temp":
        evidence["air_t"]["value"] = 15.0
    elif change == "mismatched_outdoor":
        evidence["outside_t"]["value"] = 29.0
    elif change == "other_timestamp":
        evidence["air_t"]["timestamp"] = (env.now - timedelta(seconds=1)).isoformat()
    elif change == "untrusted_source":
        evidence["air_t"]["source"] = "model_feature"
    elif change == "invalid_quality":
        evidence["air_t"].pop("quality")
    before = _snapshot(env.store)
    response = _cycle(env, ventilation_safety=evidence)
    if change == "invalid_quality":
        assert response.status_code == 422
    else:
        assert response.status_code == 200, response.text
        vent = response.json()["controllers"]["ventilation"]
        assert vent["decision"]["authorized_movement"] is None
        if change in ("mismatched_temp", "mismatched_outdoor", "other_timestamp"):
            assert vent["unaligned_safety_readings"]
    assert _snapshot(env.store) == before


def test_cycle_time_override_never_becomes_safety_clock(cycle_env):
    env = cycle_env
    _buffer(env)
    _initialize(env)
    response = _cycle(env, ventilation_safety=_evidence(env),
                      local_datetime=(env.now - timedelta(days=1)).isoformat())
    assert response.status_code == 200, response.text
    vent = response.json()["controllers"]["ventilation"]
    assert vent["trusted_cycle_time"] is False
    assert vent["decision"]["authorized_movement"] is None
    assert vent["assessed_at"] == env.now.isoformat()


def test_group_scope_override_and_shared_rule3_snapshot(cycle_env, monkeypatch):
    import rules.backend_adapter as backend
    import services.vent_controller as controller
    env = cycle_env
    _buffer(env)
    _initialize(env, "a")
    _initialize(env, "b")
    env.sim.activate_override(farm=FARM, plot=PLOT, window="a", requested_position="closed",
        operator="operator", reason="test", duration_s=600, event_id="override",
        simulation=True, simulation_confirmed=True, now=env.now)
    count = []
    actual = backend.assess_greenhouse
    def counted(*args, **kwargs):
        count.append(1)
        return actual(*args, **kwargs)
    monkeypatch.setattr(backend, "assess_greenhouse", counted)
    monkeypatch.setattr(controller, "_rule3_result", lambda *a, **k: pytest.fail("duplicated Rule 3"))
    before = _snapshot(env.store)
    evidence = _evidence(env)
    evidence.pop("window")
    response = _cycle(env, ventilation_safety=evidence)
    assert response.status_code == 200, response.text
    body = response.json()
    vent = body["controllers"]["ventilation"]
    assert count == [1] and env.predictor.calls == 1
    assert vent["source_decision"] == body["decisions"]["results"]["rule3"]
    assert set(vent["windows"]) == {"a", "b"}
    assert vent["windows"]["a"]["state"]["manual_override"] is not None
    assert vent["windows"]["b"]["state"]["manual_override"] is None
    assert vent["windows"]["a"]["fault_assessment"]["confirmed_simulated_position"] == "closed"
    assert vent["windows"]["b"]["decision"]["confirmed_reported_position"] == "closed"
    assert vent["command"] is None and vent["executed"] is False
    assert _snapshot(env.store) == before


def test_scope_and_window_isolation_for_cycle_safety(cycle_env):
    env = cycle_env
    _buffer(env)
    _initialize(env, "b", farm=FARM, plot="different")
    before = _snapshot(env.store)
    result = _cycle(env, ventilation_safety=_evidence(env, window="b"))
    assert result.status_code == 200, result.text
    vent = result.json()["controllers"]["ventilation"]
    assert vent["decision"]["confirmed_reported_position"] is None
    assert vent["decision"]["authorized_movement"] is None
    assert vent["state"]["state"] == "uninitialized"
    assert _snapshot(env.store) == before


def test_snapshot_failure_cannot_break_irrigation_or_grant_movement(cycle_env, monkeypatch):
    env = cycle_env
    _buffer(env)
    _initialize(env)
    baseline = _cycle(env, ventilation_safety=_evidence(env), irrigation={},
                      medium="peat_perlite", moisture_method="capacitive_calibrated")
    assert baseline.status_code == 200, baseline.text
    def fail(*args, **kwargs):
        raise RuntimeError("storage unavailable")
    monkeypatch.setattr(env.sim, "safety_snapshot", fail)
    result = _cycle(env, ventilation_safety=_evidence(env), irrigation={},
                    medium="peat_perlite", moisture_method="capacitive_calibrated")
    assert result.status_code == 200, result.text
    body = result.json()
    vent = body["controllers"]["ventilation"]
    assert "rule4" in body["decisions"]["results"]
    assert vent["safety_snapshot_available"] is False
    assert vent["decision"]["authorized_movement"] is None
    assert body["controllers"]["irrigation"] == baseline.json()["controllers"]["irrigation"]
    assert body["decisions"]["results"]["rule4"] == baseline.json()["decisions"]["results"]["rule4"]


def test_unscoped_cycle_does_not_use_unscoped_vent_position(cycle_env):
    env = cycle_env
    _buffer(env, farm=None, plot=None)
    env.sim.initialize_state(None, None, state="closed", quality="ok",
        initialization_evidence={"provenance": "synthetic_fixture", "synthetic": True},
        event_id="legacy-unscoped", simulation=True, simulation_confirmed=True,
        now=env.now - timedelta(seconds=600))
    result = env.client.post("/api/v1/cycle", json={"crop": "tomato", "stage": "vegetative"})
    assert result.status_code == 200, result.text
    vent = result.json()["controllers"]["ventilation"]
    assert vent["safety_snapshot_available"] is False
    assert vent["decision"]["authorized_movement"] is None
    assert vent["decision"]["confirmed_reported_position"] is None


@pytest.mark.parametrize("crop", ["tomato", "cucumber"])
def test_real_six_sample_cycle_reuses_rule3_and_real_prediction(cycle_env, monkeypatch, crop):
    import math
    import rules.backend_adapter as backend
    import services.vent_controller as controller
    from models.prediction_pipeline import PredictionPipeline
    from models.cucumber_prediction_pipeline import CucumberPredictionPipeline
    env = cycle_env
    _buffer(env)
    _initialize(env)
    monkeypatch.setattr(api_module, "predictor", None)
    monkeypatch.setattr(api_module, "crop_router", None)
    monkeypatch.setattr(api_module, "models_loaded", False)
    pipeline = PredictionPipeline if crop == "tomato" else CucumberPredictionPipeline
    original_predict = pipeline.predict
    model_calls = []
    def real_predict(self, readings):
        model_calls.append(len(readings))
        return original_predict(self, readings)
    monkeypatch.setattr(pipeline, "predict", real_predict)
    calls = []
    original_rule = backend.assess_greenhouse
    def real_rule(*args, **kwargs):
        calls.append(True)
        return original_rule(*args, **kwargs)
    monkeypatch.setattr(backend, "assess_greenhouse", real_rule)
    monkeypatch.setattr(controller, "_rule3_result", lambda *a, **k: pytest.fail("duplicate Rule 3"))
    before = _snapshot(env.store)
    result = env.client.post("/api/v1/cycle", json={"crop": crop, "stage": "vegetative",
        "farm": FARM, "plot": PLOT, "ventilation_safety": _evidence(env)})
    assert result.status_code == 200, result.text
    body = result.json()
    prediction = body["prediction"]
    rule3 = body["decisions"]["results"]["rule3"]
    vent = body["controllers"]["ventilation"]
    assert model_calls == [6] and calls == [True]
    assert math.isfinite(prediction["Predicted_Tair"]) and math.isfinite(prediction["Predicted_Rhair"])
    if crop == "tomato":
        assert prediction["temperature_forecast_method"] == "persistence_fallback"
        assert math.isfinite(prediction["Predicted_Tair_CatBoost"])
        assert prediction["Predicted_Rhair"] != pytest.approx(prediction["Current_Rhair"])
    else:
        assert prediction["input_diagnostics"]["crop_model"] == "cucumber_ensemble_v1_native"
        assert prediction["Predicted_Tair"] != pytest.approx(prediction["Current_Tair"])
    assert rule3["details"]["forecast"]["temp_10m"] == pytest.approx(prediction["Predicted_Tair"])
    assert rule3["details"]["forecast"]["rh_10m"] == pytest.approx(prediction["Predicted_Rhair"])
    assert vent["source_decision"] == rule3
    assert vent["decision"]["rule3_assessment"] == "internal_service_rule3_payload"
    assert vent["decision"]["forecast"]["available"] is True
    assert vent["physical_vent_command"] is False and vent["command"] is None
    assert _snapshot(env.store) == before


def test_stale_aligned_sensor_evidence_is_not_authorized(cycle_env):
    env = cycle_env
    env.now -= timedelta(hours=1)
    _buffer(env)
    evidence = _evidence(env)
    env.now += timedelta(hours=1)
    _initialize(env)
    result = _cycle(env, ventilation_safety=evidence)
    assert result.status_code == 409
    assert "not fresh" in result.json()["detail"]


def test_forecast_cannot_authorize_movement_without_measured_demand(cycle_env):
    env = cycle_env
    _buffer(env, temp=23.0, rh=70)
    _initialize(env)
    env.predictor.predict = lambda history: {"Current_Tair": 23.0, "Current_Rhair": 70,
                                            "Predicted_Tair": 45.0, "Predicted_Rhair": 99.0}
    result = _cycle(env, ventilation_safety=_evidence(env, temp=23.0))
    assert result.status_code == 200, result.text
    decision = result.json()["controllers"]["ventilation"]["decision"]
    assert decision["forecast"]["available"] is True
    assert decision["authorized_movement"] is None


def test_active_simulated_movement_blocks_duplicate_cycle_recommendation(cycle_env):
    from test_m3_e_vent_dual_window import _create
    env = cycle_env
    from test_m3_e_vent_dual_window import FARM as operation_farm, PLOT as operation_plot
    _buffer(env, farm=operation_farm, plot=operation_plot)
    _initialize(env, farm=operation_farm, plot=operation_plot)
    op = _create(env.sim, env.now, window="a", event_id="existing")
    before = _snapshot(env.store)
    evidence = _evidence(env, farm=operation_farm, plot=operation_plot)
    result = env.client.post("/api/v1/cycle", json={"crop": "tomato", "stage": "vegetative",
        "farm": operation_farm, "plot": operation_plot, "ventilation_safety": evidence})
    assert result.status_code == 200, result.text
    vent = result.json()["controllers"]["ventilation"]
    assert vent["decision"]["authorized_movement"] is None
    assert vent["fault_assessment"]["active_operations"][0]["operation_id"] == op["operation_id"]
    assert _snapshot(env.store) == before


def test_foreign_weather_scope_is_not_trusted(cycle_env):
    env = cycle_env
    _buffer(env)
    _initialize(env)
    evidence = _evidence(env)
    evidence["weather_safety"]["scope"]["plot"] = "other-plot"
    result = _cycle(env, ventilation_safety=evidence)
    assert result.status_code == 200, result.text
    assert result.json()["controllers"]["ventilation"]["decision"]["authorized_movement"] is None


def test_cycle_expired_operation_projection_is_read_only(cycle_env):
    from test_m3_e_vent_dual_window import FARM as op_farm, PLOT as op_plot, _create
    from services.vent_simulation import ACK_DEADLINE_S
    env = cycle_env
    env.now -= timedelta(seconds=ACK_DEADLINE_S + 1)
    _initialize(env, farm=op_farm, plot=op_plot)
    _create(env.sim, env.now, window="a", event_id="expired")
    env.now += timedelta(seconds=ACK_DEADLINE_S + 1)
    _buffer(env, farm=op_farm, plot=op_plot)
    before = _snapshot(env.store)
    response = env.client.post("/api/v1/cycle", json={"crop": "tomato", "stage": "vegetative",
        "farm": op_farm, "plot": op_plot,
        "ventilation_safety": _evidence(env, farm=op_farm, plot=op_plot)})
    assert response.status_code == 200, response.text
    vent = response.json()["controllers"]["ventilation"]
    assert vent["decision"]["authorized_movement"] is None
    assert "acknowledgment_timeout" in vent["fault_assessment"]["issues"]
    assert vent["fault_assessment"]["awaiting_reconciliation"] is True
    assert _snapshot(env.store) == before


def test_controller_failure_preserves_independent_irrigation(cycle_env, monkeypatch):
    env = cycle_env
    _buffer(env)
    _initialize(env)
    args = dict(ventilation_safety=_evidence(env), irrigation={}, medium="peat_perlite",
                moisture_method="capacitive_calibrated")
    baseline = _cycle(env, **args)
    assert baseline.status_code == 200, baseline.text
    before = _snapshot(env.store)
    def fail(**kwargs):
        raise RuntimeError("assessment unavailable")
    monkeypatch.setattr(api_module, "evaluate_vent_decision", fail)
    result = _cycle(env, **args)
    assert result.status_code == 200, result.text
    body = result.json()
    vent = body["controllers"]["ventilation"]
    assert vent["decision"] is None and vent["command"] is None and not vent["executed"]
    assert "unavailable" in vent["reason"]
    assert body["controllers"]["irrigation"] == baseline.json()["controllers"]["irrigation"]
    assert body["decisions"]["results"]["rule4"] == baseline.json()["decisions"]["results"]["rule4"]
    assert _snapshot(env.store) == before
