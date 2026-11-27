"""CP05-2 unified workflow ventilation boundary and cycle reuse."""
import json
from datetime import timedelta

import pytest

import api.app as api_module
from test_m3_e_climate_cycle_vent import (cycle_env, FARM, PLOT, _buffer, _initialize,
                                         _evidence)
from test_m3_e_vent_fault_assessment import _snapshot


def _payload(**extra):
    return {"environment": "greenhouse", "scenario": "monitor_existing_crop",
            "crop": "tomato", "stage": "vegetative", "farm": FARM, "plot": PLOT,
            "run_climate_cycle": True, **extra}


def _post(env, endpoint, payload, files=None):
    if endpoint == "evaluate":
        return env.client.post("/api/v1/workflow/evaluate", json=payload)
    return env.client.post("/api/v1/workflow/monitor", data={"request_json": json.dumps(payload)}, files=files)


@pytest.mark.parametrize("endpoint", ["evaluate", "monitor"])
def test_workflow_exposes_same_cycle_group_advisory(endpoint, cycle_env):
    env = cycle_env
    _buffer(env)
    _initialize(env, "a")
    _initialize(env, "b")
    env.sim.activate_override(farm=FARM, plot=PLOT, window="a", requested_position="closed",
        operator="operator", reason="test", duration_s=600, event_id="workflow-override",
        simulation=True, simulation_confirmed=True, now=env.now)
    evidence = _evidence(env)
    evidence.pop("window")
    before = _snapshot(env.store)
    r = _post(env, endpoint, _payload(climate_context={"ventilation_safety": evidence}))
    assert r.status_code == 200, r.text
    body = r.json()
    vent = body["ventilation"]
    assert vent == body["environment_monitoring"]["controllers"]["ventilation"]
    assert set(vent["windows"]) == {"a", "b"}
    assert vent["windows"]["a"]["state"]["manual_override"] is not None
    assert vent["windows"]["b"]["state"]["manual_override"] is None
    assert vent["windows"]["a"]["fault_assessment"]["confirmed_simulated_position"] == "closed"
    assert env.predictor.calls == 1
    assert vent["command"] is None and not vent["executed"]
    assert _snapshot(env.store) == before


@pytest.mark.parametrize("endpoint", ["evaluate", "monitor"])
@pytest.mark.parametrize("ready", [False, True])
def test_workflow_climate_context_cannot_override_selected_stage(endpoint, ready, cycle_env):
    env = cycle_env
    if ready:
        _buffer(env)
    r = _post(env, endpoint, _payload(climate_context={"stage": "fruiting"}))
    assert r.status_code == 422, r.text
    assert env.predictor.calls == 0


@pytest.mark.parametrize("scenario,environment", [("recommend_crop", "greenhouse"),
    ("plant_selected_crop", "greenhouse"), ("recommend_crop", "open_field"),
    ("plant_selected_crop", "open_field"), ("monitor_existing_crop", "open_field")])
def test_non_applicable_ventilation_is_reported(cycle_env, scenario, environment):
    env = cycle_env
    req = {"scenario": scenario, "environment": environment}
    if scenario != "recommend_crop":
        req["crop"] = "tomato"
    if scenario != "monitor_existing_crop":
        req["soil"] = {"timestamp": env.now.isoformat(), "measurements": {
            "ph": 6.2, "ec": 1200, "soil_moisture": 40, "soil_temperature": 23}}
    before = _snapshot(env.store)
    r = _post(env, "evaluate", req)
    assert r.status_code == 200, r.text
    assert r.json()["ventilation"]["status"] == "not_applicable"
    assert _snapshot(env.store) == before


@pytest.mark.parametrize("endpoint", ["evaluate", "monitor"])
@pytest.mark.parametrize("field,value", [("crop", "cucumber"), ("stage", "fruiting"),
                                         ("environment", "open_field"), ("farm", "other"),
                                         ("plot", "other")])
def test_context_identity_conflicts_are_rejected_before_inference(endpoint, field, value, cycle_env):
    env = cycle_env
    _buffer(env)
    r = _post(env, endpoint, _payload(climate_context={field: value}))
    assert r.status_code == 422, r.text
    assert env.predictor.calls == 0


@pytest.mark.parametrize("endpoint", ["evaluate", "monitor"])
@pytest.mark.parametrize("requested", [False, True])
def test_missing_history_and_not_requested_do_not_fabricate_ventilation(endpoint, requested, cycle_env):
    env = cycle_env
    _initialize(env)
    before = _snapshot(env.store)
    payload = _payload(run_climate_cycle=requested,
                       climate_context={"ventilation_safety": _evidence(env)})
    response = _post(env, endpoint, payload)
    assert response.status_code == 200, response.text
    body = response.json()
    vent = body["ventilation"]
    assert vent["status"] == ("awaiting_climate_history" if requested else "not_requested")
    assert vent["decision"] is None and vent["state"] is None
    assert vent["fault_assessment"] is None and vent["windows"] == {}
    assert vent["command"] is None and not vent["executed"]
    assert env.predictor.calls == 0 and _snapshot(env.store) == before


@pytest.mark.parametrize("endpoint", ["evaluate", "monitor"])
@pytest.mark.parametrize("kind", ["missing", "stale", "foreign_weather", "contradictory"])
def test_missing_or_untrusted_safety_cannot_be_authorized(endpoint, kind, cycle_env):
    env = cycle_env
    _buffer(env)
    _initialize(env)
    evidence = _evidence(env)
    if kind == "missing":
        context = {}
    else:
        if kind == "stale":
            evidence["weather_safety"]["timestamp"] = (env.now - timedelta(hours=2)).isoformat()
        elif kind == "foreign_weather":
            evidence["weather_safety"]["scope"]["plot"] = "other"
        else:
            evidence["air_t"]["value"] = 15
        context = {"ventilation_safety": evidence}
    before = _snapshot(env.store)
    r = _post(env, endpoint, _payload(climate_context=context))
    assert r.status_code == 200, r.text
    vent = r.json()["ventilation"]
    assert vent == r.json()["environment_monitoring"]["controllers"]["ventilation"]
    assert vent["decision"]["authorized_movement"] is None
    assert vent["command"] is None and not vent["executed"]
    assert _snapshot(env.store) == before


@pytest.mark.parametrize("endpoint", ["evaluate", "monitor"])
@pytest.mark.parametrize("window", ["a", "b"])
def test_explicit_window_is_scoped_without_cross_lane_leak(endpoint, window, cycle_env):
    env = cycle_env
    _buffer(env)
    _initialize(env, window)
    _initialize(env, "b" if window == "a" else "a", plot="other")
    r = _post(env, endpoint, _payload(climate_context={"ventilation_safety": _evidence(env, window=window)}))
    assert r.status_code == 200, r.text
    vent = r.json()["ventilation"]
    assert vent["state"]["window"] == window
    assert vent["decision"]["scope"]["window"] == window
    assert vent["decision"]["confirmed_reported_position"] == "closed"
    assert vent["fault_assessment"]["window"] == window
    assert vent["windows"] == {}


def test_workflow_scope_fallback_and_foreign_state_are_isolated(cycle_env):
    env = cycle_env
    _buffer(env)
    _initialize(env, "a", plot="other")
    payload = _payload(climate_context={"farm": FARM, "plot": PLOT,
                                      "ventilation_safety": _evidence(env)})
    payload.pop("farm")
    payload.pop("plot")
    r = _post(env, "evaluate", payload)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["scope"] == {"farm": FARM, "plot": PLOT}
    assert body["environment_monitoring"]["scope"] == body["scope"]
    assert body["ventilation"]["decision"]["confirmed_reported_position"] is None
    assert body["ventilation"]["decision"]["authorized_movement"] is None


@pytest.mark.parametrize("endpoint", ["evaluate", "monitor"])
def test_missing_history_preserves_independent_rule4(endpoint, cycle_env):
    env = cycle_env
    block = {"medium": "peat_perlite", "moisture_method": "capacitive_calibrated",
             "moisture": {"value": 30.0, "unit": "%VWC", "timestamp": env.now.isoformat(),
                          "method": "capacitive_calibrated"},
             "water_level": {"value": 80.0, "unit": "%", "timestamp": env.now.isoformat()},
             "dose": {"dose_ml": 200.0, "wait_s": 300, "max_cycle_ml": 300,
                      "max_daily_ml": 400, "max_run_s": 120, "flow_ml_per_min": 105},
             "low_tank_pct": 5.0, "simulation": True, "simulation_confirmed": True}
    r = _post(env, endpoint, _payload(irrigation=block))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ventilation"]["status"] == "awaiting_climate_history"
    assert body["rule4_independent"]["evaluated"] is True
    assert body["rule4_independent"]["independent_of_climate_model"] is True
    assert body["rule4_independent"]["pump_command_sent"] is False
    assert env.predictor.calls == 0


def test_group_partial_failure_and_override_remain_independent(cycle_env):
    from test_m3_e_vent_dual_window import (FARM as op_farm, PLOT as op_plot, _create, _tr,
                                            _start_evidence)
    env = cycle_env
    _buffer(env, farm=op_farm, plot=op_plot)
    _initialize(env, "a", farm=op_farm, plot=op_plot)
    _initialize(env, "b", farm=op_farm, plot=op_plot)
    env.sim.activate_override(farm=op_farm, plot=op_plot, window="a", requested_position="closed",
        operator="operator", reason="test", duration_s=600, event_id="lane-a",
        simulation=True, simulation_confirmed=True, now=env.now)
    op = _create(env.sim, env.now, window="b", event_id="lane-b")
    oid = op["operation_id"]
    _tr(env.sim, oid, "b-ack-workflow", "acknowledge", 1, window="b", now=env.now)
    _tr(env.sim, oid, "b-start-workflow", "movement_start", 2, window="b", now=env.now,
        **_start_evidence(env.now))
    _tr(env.sim, oid, "b-fail-workflow", "fail", 3, window="b", now=env.now, reason="unknown")
    before = _snapshot(env.store)
    evidence = _evidence(env, farm=op_farm, plot=op_plot)
    evidence.pop("window")
    response = _post(env, "evaluate", _payload(farm=op_farm, plot=op_plot,
                            climate_context={"ventilation_safety": evidence}))
    assert response.status_code == 200, response.text
    vent = response.json()["ventilation"]
    assert vent["fault_assessment"]["partial_failure"] is True
    assert vent["windows"]["a"]["state"]["manual_override"] is not None
    assert vent["windows"]["a"]["fault_assessment"]["confirmed_simulated_position"] == "closed"
    assert vent["windows"]["b"]["state"]["manual_override"] is None
    assert "operation_failed" in vent["windows"]["b"]["fault_assessment"]["issues"]
    assert vent["windows"]["b"]["decision"]["authorized_movement"] is None
    assert _snapshot(env.store) == before


@pytest.mark.parametrize("crop", ["tomato", "cucumber"])
@pytest.mark.parametrize("endpoint", ["evaluate", "monitor"])
def test_real_workflow_infers_once_and_reuses_cycle_rule3(endpoint, crop, cycle_env, monkeypatch):
    import math
    import rules.backend_adapter as backend
    import services.vent_controller as controller
    from models.prediction_pipeline import PredictionPipeline
    from models.cucumber_prediction_pipeline import CucumberPredictionPipeline
    env = cycle_env
    _buffer(env)
    _initialize(env, "a")
    _initialize(env, "b")
    monkeypatch.setattr(api_module, "predictor", None)
    monkeypatch.setattr(api_module, "crop_router", None)
    monkeypatch.setattr(api_module, "models_loaded", False)
    pipeline = PredictionPipeline if crop == "tomato" else CucumberPredictionPipeline
    predict = pipeline.predict
    model_calls = []
    def counted_predict(self, history):
        model_calls.append(len(history))
        return predict(self, history)
    monkeypatch.setattr(pipeline, "predict", counted_predict)
    assess = backend.assess_greenhouse
    rule_calls = []
    def counted_assess(*args, **kwargs):
        rule_calls.append(1)
        return assess(*args, **kwargs)
    monkeypatch.setattr(backend, "assess_greenhouse", counted_assess)
    monkeypatch.setattr(controller, "_rule3_result", lambda *a, **k: pytest.fail("duplicate Rule 3"))
    evidence = _evidence(env)
    evidence.pop("window")
    before = _snapshot(env.store)
    r = _post(env, endpoint, _payload(crop=crop, climate_context={"ventilation_safety": evidence}))
    assert r.status_code == 200, r.text
    body = r.json()
    cycle = body["environment_monitoring"]
    vent = body["ventilation"]
    assert model_calls == [6] and rule_calls == [1]
    assert math.isfinite(cycle["prediction"]["Predicted_Tair"])
    assert math.isfinite(cycle["prediction"]["Predicted_Rhair"])
    assert vent == cycle["controllers"]["ventilation"]
    assert vent["source_decision"] == cycle["decisions"]["results"]["rule3"]
    assert set(vent["windows"]) == {"a", "b"}
    assert all(lane["decision"]["rule3_assessment"] == "internal_service_rule3_payload"
               for lane in vent["windows"].values())
    assert vent["command"] is None and not vent["executed"]
    assert _snapshot(env.store) == before


def test_image_disease_and_climate_vent_coexist_without_cross_control(cycle_env, monkeypatch):
    from test_unified_disease_phase4 import _stub, _image_bytes
    env = cycle_env
    _buffer(env)
    _initialize(env)
    calls = _stub(monkeypatch, crop="tomato", cls="Tomato___Early_blight", conf=.97)
    before = _snapshot(env.store)
    r = _post(env, "monitor", _payload(climate_context={"ventilation_safety": _evidence(env)}),
              files={"file": ("leaf.png", _image_bytes(), "image/png")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(calls) == 1 and env.predictor.calls == 1
    assert body["disease_monitoring"]["prediction"]["rule_label"] == "early_blight"
    assert body["ventilation"] == body["environment_monitoring"]["controllers"]["ventilation"]
    assert body["safety"]["actuator_execution_performed"] is False
    assert body["safety"]["automatic_treatment"] is False
    assert body["ventilation"]["command"] is None
    assert _snapshot(env.store) == before


def test_ventilation_failure_does_not_suppress_independent_irrigation(cycle_env, monkeypatch):
    env = cycle_env
    _buffer(env)
    _initialize(env)
    block = {"medium": "peat_perlite", "moisture_method": "capacitive_calibrated",
             "moisture": {"value": 30.0, "unit": "%VWC", "timestamp": env.now.isoformat(),
                          "method": "capacitive_calibrated"},
             "water_level": {"value": 80.0, "unit": "%", "timestamp": env.now.isoformat()},
             "dose": {"dose_ml": 200.0, "wait_s": 300, "max_cycle_ml": 300,
                      "max_daily_ml": 400, "max_run_s": 120, "flow_ml_per_min": 105},
             "low_tank_pct": 5.0, "simulation": True, "simulation_confirmed": True}
    payload = _payload(irrigation=block, climate_context={"ventilation_safety": _evidence(env)})
    baseline = _post(env, "evaluate", payload)
    assert baseline.status_code == 200, baseline.text
    def fail(**kwargs):
        raise RuntimeError("ventilation unavailable")
    monkeypatch.setattr(api_module, "evaluate_vent_decision", fail)
    before = _snapshot(env.store)
    response = _post(env, "evaluate", payload)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["ventilation"]["decision"] is None
    assert body["ventilation"]["command"] is None
    assert body["rule4_independent"] == baseline.json()["rule4_independent"]
    assert body["rule4_independent"]["evaluated"] is True
    assert _snapshot(env.store) == before


@pytest.mark.parametrize("endpoint", ["evaluate", "monitor"])
def test_invalid_safety_payload_rejected_even_before_history_ready(endpoint, cycle_env):
    env = cycle_env
    evidence = _evidence(env)
    evidence["air_t"].pop("quality")
    r = _post(env, endpoint, _payload(climate_context={"ventilation_safety": evidence}))
    assert r.status_code == 422
    assert env.predictor.calls == 0


def test_identity_conflict_rejected_even_when_cycle_not_requested(cycle_env):
    r = _post(cycle_env, "evaluate", _payload(run_climate_cycle=False,
                              climate_context={"crop": "cucumber"}))
    assert r.status_code == 422
    assert cycle_env.predictor.calls == 0


def test_workflow_advisory_weather_never_supplies_vent_safety(cycle_env):
    env = cycle_env
    _buffer(env)
    _initialize(env)
    r = _post(env, "evaluate", _payload(weather={"air_temperature_c": 25,
                                              "timestamp": env.now.isoformat()}))
    assert r.status_code == 200, r.text
    vent = r.json()["ventilation"]
    assert vent["decision"]["measurement_safety"]["weather_safety"]["provided"] is False
    assert vent["decision"]["authorized_movement"] is None


def test_snapshot_failure_exposed_without_fabricated_state(cycle_env, monkeypatch):
    env = cycle_env
    _buffer(env)
    _initialize(env)
    def fail(*args, **kwargs):
        raise RuntimeError("no snapshot")
    monkeypatch.setattr(env.sim, "safety_snapshot", fail)
    r = _post(env, "evaluate", _payload(climate_context={"ventilation_safety": _evidence(env)}))
    assert r.status_code == 200, r.text
    vent = r.json()["ventilation"]
    assert vent["safety_snapshot_available"] is False
    assert vent["decision"]["authorized_movement"] is None
    assert vent["fault_assessment"] is None and vent["state"] is None
