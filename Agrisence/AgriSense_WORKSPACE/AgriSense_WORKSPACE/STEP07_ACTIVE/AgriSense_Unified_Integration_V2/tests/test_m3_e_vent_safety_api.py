"""CP04B-3C: HTTP safety integration and authoritative snapshots."""
from datetime import timedelta

import pytest
import api.app as api_module
from test_m3_e_vent_api_integration import (
    vent_env, FARM, PLOT, _init_body, _create_body, _reading_body,
    _weather_body, _evaluate, _transition,
)

BASE = "/api/v1/vent-simulation"


def _init_lane(env, window):
    response = env.client.post(BASE + "/initialize", json=_init_body(event_id="init-" + window, window=window))
    assert response.status_code == 200, response.text


def _moving(env, window="a"):
    _init_lane(env, window)
    env.clock.advance()
    now = env.clock.now()
    created = env.client.post(BASE + "/operations", json=_create_body(now, window=window))
    assert created.status_code == 200, created.text
    oid = created.json()["operation"]["operation_id"]
    ack = _transition(env, oid, "ack", "acknowledge", 1, window=window)
    assert ack.status_code == 200, ack.text
    evidence = _observation_body(now, window=window)
    start = _transition(env, oid, "start", "movement_start", 2, **evidence)
    assert start.status_code == 200, start.text
    return oid


def _observation_body(now, **overrides):
    body = {"farm": FARM, "plot": PLOT, "window": "a",
            "air_t": _reading_body(30.5, "°C", now),
            "air_rh": _reading_body(70.0, "%RH", now),
            "outside_t": _reading_body(25.0, "°C", now),
            "outside_rh": _reading_body(55.0, "%RH", now),
            "weather_safety": _weather_body(now)}
    body.update(overrides)
    return body


def test_evaluate_and_state_expose_matching_faults(vent_env):
    env = vent_env
    _init_lane(env, "a")
    env.clock.advance()
    state = env.client.get(BASE + "/state", params={"farm": FARM, "plot": PLOT, "window": "a"}).json()
    evaluation = _evaluate(env, window="a").json()
    assert state["fault_assessment"]["confirmed_simulated_position"] == "closed"
    assert evaluation["fault_assessment"]["confirmed_simulated_position"] == evaluation["decision"]["confirmed_reported_position"] == "closed"
    assert evaluation["decision"]["hazard_assessment"]
    assert state["assessed_at"] == evaluation["assessed_at"] == env.clock.now().isoformat()


def test_group_faults_show_independent_partial_failure(vent_env):
    env = vent_env
    _init_lane(env, "b")
    oid = _moving(env)
    failed = _transition(env, oid, "fail", "fail", 3, window="a", reason="unknown result")
    assert failed.status_code == 200, failed.text
    result = env.client.get(BASE + "/state", params={"farm": FARM, "plot": PLOT}).json()
    fault = result["fault_assessment"]
    assert fault["partial_failure"] is True
    assert fault["windows"]["a"]["confirmed_simulated_position"] is None
    assert fault["windows"]["b"]["confirmed_simulated_position"] == "closed"
    assert result["state"]["position_trusted"] is False


def test_observation_read_only_scoped_and_honest(vent_env):
    env = vent_env
    oid = _moving(env)
    body = _observation_body(env.clock.now())
    body["weather_safety"]["hazard_state"] = "adverse"
    before = env.sim.project_operation(oid, farm=FARM, plot=PLOT, window="a", now=env.clock.now())
    from test_m3_e_vent_fault_assessment import _snapshot
    db_before = _snapshot(env.store)
    response = env.client.post(f"{BASE}/operations/{oid}/safety", json=body)
    assert response.status_code == 200, response.text
    data = response.json()
    obs = data["observation"]
    assert obs["persisted_status"] == "moving"
    assert obs["hazard_assessment"]["weather_state"] == "adverse"
    assert obs["confirmed_reported_position"] is None
    assert obs["fault_assessment"]["confirmed_simulated_position"] is None
    assert obs["authorized_movement"] is None
    assert obs["physical_stop_confirmed"] is None
    assert obs["movement_may_still_be_in_progress"] is True
    assert data["physical_vent_command"] is False and data["actuation_enabled"] is False
    assert before == env.sim.project_operation(oid, farm=FARM, plot=PLOT, window="a", now=env.clock.now())
    assert _snapshot(env.store) == db_before
    foreign = env.client.post(f"{BASE}/operations/{oid}/safety", json={**body, "window": "b"})
    missing = env.client.post(f"{BASE}/operations/not-found/safety", json=body)
    assert foreign.status_code == missing.status_code == 404
    # Only the caller-supplied operation id can differ in the error detail.
    missing_same_id = env.client.post(f"{BASE}/operations/{oid}/safety", json={**body, "farm": "other", "weather_safety": _weather_body(env.clock.now(), farm="other")})
    assert foreign.content == missing_same_id.content


@pytest.mark.parametrize("change", [
    {"air_t": {"value": "30.5", "unit": "°C", "timestamp": "2026-11-23T12:06:00Z", "quality": "ok", "source": "synthetic_fixture"}},
    {"now": "2026-11-23T12:06:00Z"},
    {"window": "group"},
    {"air_t": {"value": 30.5, "unit": "°C", "timestamp": 1795435560, "quality": "ok", "source": "synthetic_fixture"}},
])
def test_observation_rejects_malformed_or_caller_clock(vent_env, change):
    oid = _moving(vent_env)
    body = _observation_body(vent_env.clock.now())
    body.update(change)
    assert vent_env.client.post(f"{BASE}/operations/{oid}/safety", json=body).status_code == 422


def test_future_attempt_evidence_cannot_split_trusted_positions(vent_env, monkeypatch):
    env = vent_env
    _init_lane(env, "a")
    env.clock.advance()
    original = env.sim._project_state_conn

    def future_attempt(*args, **kwargs):
        report = original(*args, **kwargs)
        report["last_command_attempt_at"] = (env.clock.now() + timedelta(seconds=1)).isoformat()
        return report

    monkeypatch.setattr(env.sim, "_project_state_conn", future_attempt)
    state = env.client.get(BASE + "/state", params={"farm": FARM, "plot": PLOT, "window": "a"}).json()
    evaluation = _evaluate(env, window="a").json()
    assert state["state"]["position_trusted"] is False
    assert state["fault_assessment"]["confirmed_simulated_position"] is None
    assert evaluation["decision"]["confirmed_reported_position"] is None
    assert evaluation["fault_assessment"]["confirmed_simulated_position"] is None
    assert evaluation["decision"]["authorized_movement"] is None


def test_future_group_lane_is_not_trusted_in_any_view(vent_env):
    env = vent_env
    _init_lane(env, "a")
    env.clock.advance(10)
    _init_lane(env, "b")
    env.clock.advance(-5)
    state = env.client.get(BASE + "/state", params={"farm": FARM, "plot": PLOT}).json()
    evaluated = _evaluate(env).json()
    assert state["state"]["windows"]["a"]["position_trusted"] is True
    assert state["state"]["windows"]["b"]["position_trusted"] is False
    assert state["state"]["group_status"] == "partial"
    assert state["state"]["position_trusted"] is False
    assert state["fault_assessment"]["windows"]["b"]["confirmed_simulated_position"] is None
    assert evaluated["fault_assessment"]["confirmed_simulated_position"] is None
    assert evaluated["decision"]["confirmed_reported_position"] is None
    assert evaluated["decision"]["authorized_movement"] is None


def test_http_snapshot_survives_concurrent_transition(vent_env, monkeypatch):
    from services.persistence import GreenhouseStore
    from services.vent_simulation import VentSimulation
    env = vent_env
    _init_lane(env, "a")
    env.clock.advance()
    created = env.client.post(BASE + "/operations", json=_create_body(env.clock.now(), window="a"))
    assert created.status_code == 200
    oid = created.json()["operation"]["operation_id"]
    other = VentSimulation(GreenhouseStore(str(env.tmp_path / "vent.sqlite3")))
    original = env.sim._row
    triggered = []

    def transition_then_read(conn, operation_id):
        if not triggered:
            triggered.append(True)
            other.acknowledge_operation(event_id="concurrent-ack", operation_id=oid,
                farm=FARM, plot=PLOT, window="a", expected_version=1,
                simulation=True, simulation_confirmed=True, now=env.clock.now())
        return original(conn, operation_id)

    monkeypatch.setattr(env.sim, "_row", transition_then_read)
    result = _evaluate(env, window="a").json()
    assert triggered
    assert result["decision"]["active_command"]["status"] == "awaiting_ack"
    assert result["fault_assessment"]["active_operations"][0]["persisted_status"] == "awaiting_ack"
    assert other.project_operation(oid, farm=FARM, plot=PLOT, window="a", now=env.clock.now())["status"] == "acknowledged"


def test_observation_unknown_and_foreign_are_identical(vent_env):
    env = vent_env
    body = _observation_body(env.clock.now())
    oid = "vent-op-create-1"
    absent = env.client.post(f"{BASE}/operations/{oid}/safety", json={**body, "window": "b"})
    assert absent.status_code == 404
    assert _moving(env) == oid
    foreign = env.client.post(f"{BASE}/operations/{oid}/safety", json={**body, "window": "b"})
    assert foreign.status_code == 404 and foreign.content == absent.content


def test_each_safety_route_uses_one_server_clock(vent_env, monkeypatch):
    env = vent_env
    oid = _moving(env)
    instant = env.clock.now()
    calls = []
    def clock():
        calls.append(instant)
        return instant + timedelta(seconds=len(calls) - 1)
    monkeypatch.setattr(api_module, "_now_utc", clock)
    for request in (
        lambda: env.client.get(BASE + "/state", params={"farm": FARM, "plot": PLOT, "window": "a"}),
        lambda: _evaluate(env, window="a"),
        lambda: env.client.post(f"{BASE}/operations/{oid}/safety", json=_observation_body(instant)),
    ):
        calls.clear()
        response = request()
        assert response.status_code == 200, response.text
        assert len(calls) == 1
        assert response.json()["assessed_at"] == instant.isoformat()


def test_one_rule3_call_per_evaluation_and_observation(vent_env, monkeypatch):
    import services.vent_controller as controller
    oid = _moving(vent_env)
    calls = []
    original = controller._rule3_result
    def counted(*args, **kwargs):
        calls.append(True)
        return original(*args, **kwargs)
    monkeypatch.setattr(controller, "_rule3_result", counted)
    assert _evaluate(vent_env, window="a").status_code == 200
    assert len(calls) == 1
    calls.clear()
    response = vent_env.client.post(f"{BASE}/operations/{oid}/safety",
                                    json=_observation_body(vent_env.clock.now()))
    assert response.status_code == 200
    assert len(calls) == 1


def test_stale_observation_and_confirmation_remain_honest(vent_env):
    env = vent_env
    oid = _moving(env)
    body = _observation_body(env.clock.now() - timedelta(hours=2))
    observed = env.client.post(f"{BASE}/operations/{oid}/safety", json=body)
    assert observed.status_code == 200, observed.text
    data = observed.json()["observation"]
    assert data["hazard_assessment"]["weather_state"] == "unknown"
    assert data["authorized_movement"] is None
    assert data["physical_stop_confirmed"] is None
    assert data["movement_may_still_be_in_progress"] is True
    pending = _transition(env, oid, "pending", "result_pending", 3, window="a")
    assert pending.status_code == 200
    confirm = _transition(env, oid, "confirm", "confirm", 4, window="a",
                          reported_state="open", reported_quality="ok",
                          evidence_timestamp=env.clock.now().isoformat(), provenance="synthetic_fixture")
    assert confirm.status_code == 200, confirm.text
    result = env.client.get(BASE + "/state", params={"farm": FARM, "plot": PLOT, "window": "a"}).json()
    assert result["fault_assessment"]["confirmed_simulated_position"] == "open"
    env.clock.advance(600)
    cool = _create_body(env.clock.now(), event_id="recovery", window="a")
    cool.update(air_t=_reading_body(20.0, "°C", env.clock.now()),
                outside_t=_reading_body(15.0, "°C", env.clock.now()),
                outside_rh=_reading_body(50.0, "%RH", env.clock.now()))
    recovery = env.client.post(BASE + "/operations", json=cool)
    assert recovery.status_code == 200, recovery.text
    assert recovery.json()["operation"]["desired_state"] == "closed"


def test_observation_rejects_incorrect_units_weather_scope_and_numeric_dates(vent_env):
    env = vent_env
    oid = _moving(env)
    body = _observation_body(env.clock.now())
    variants = []
    variants.append({**body, "air_t": {**body["air_t"], "unit": "%RH"}})
    variants.append({**body, "weather_safety": {**body["weather_safety"], "scope": {"farm": FARM, "plot": PLOT, "extra": "x"}}})
    variants.append({**body, "weather_safety": {**body["weather_safety"], "scope": {"farm": FARM, "plot": "other"}}})
    variants.append({**body, "weather_safety": {**body["weather_safety"], "timestamp": "1795435560"}})
    variants.append({**body, "air_rh": {**body["air_rh"], "timestamp": "2026-11-23T12:06:00"}})
    for invalid in variants:
        result = env.client.post(f"{BASE}/operations/{oid}/safety", json=invalid)
        assert result.status_code == 422, result.text


@pytest.mark.parametrize("bad", [1795435560, "1795435560"])
def test_evaluation_rejects_numeric_evidence_timestamps(vent_env, bad):
    body = _observation_body(vent_env.clock.now(), window="a")
    body.update(crop="tomato", stage="vegetative", environment="greenhouse")
    body["air_t"]["timestamp"] = bad
    result = vent_env.client.post(BASE + "/evaluate", json=body)
    assert result.status_code == 422


def test_inflight_snapshot_survives_concurrent_pending_transition(vent_env, monkeypatch):
    from services.persistence import GreenhouseStore
    from services.vent_simulation import VentSimulation
    env = vent_env
    oid = _moving(env)
    other = VentSimulation(GreenhouseStore(str(env.tmp_path / "vent.sqlite3")))
    original = env.sim._project_state_conn
    triggered = []
    def transition_then_project(conn, *args, **kwargs):
        if not triggered:
            triggered.append(True)
            other.mark_result_pending(event_id="concurrent-pending", operation_id=oid,
                farm=FARM, plot=PLOT, window="a", expected_version=3,
                simulation=True, simulation_confirmed=True, now=env.clock.now())
        return original(conn, *args, **kwargs)
    monkeypatch.setattr(env.sim, "_project_state_conn", transition_then_project)
    response = env.client.post(f"{BASE}/operations/{oid}/safety", json=_observation_body(env.clock.now()))
    assert response.status_code == 200, response.text
    obs = response.json()["observation"]
    assert triggered and obs["persisted_status"] == "moving"
    assert obs["fault_assessment"]["active_operations"][0]["persisted_status"] == "moving"
    assert other.project_operation(oid, farm=FARM, plot=PLOT, window="a", now=env.clock.now())["status"] == "result_pending"


def test_due_observation_does_not_reconcile_or_claim_a_stop(vent_env):
    from services.vent_simulation import MOVEMENT_DEADLINE_S
    from test_m3_e_vent_fault_assessment import _snapshot
    env = vent_env
    oid = _moving(env)
    env.clock.advance(MOVEMENT_DEADLINE_S + 1)
    before = _snapshot(env.store)
    response = env.client.post(f"{BASE}/operations/{oid}/safety", json=_observation_body(env.clock.now()))
    assert response.status_code == 200, response.text
    obs = response.json()["observation"]
    assert obs["persisted_status"] == "moving"
    assert obs["fault_assessment"]["awaiting_reconciliation"] is True
    assert "movement_timeout" in obs["fault_assessment"]["issues"]
    assert obs["physical_stop_confirmed"] is None
    assert obs["movement_may_still_be_in_progress"] is True
    assert _snapshot(env.store) == before


def test_safety_routes_reject_unrecognized_or_duplicate_query_parameters(vent_env):
    env = vent_env
    oid = _moving(env)
    now = env.clock.now()
    state = env.client.get(BASE + "/state", params={"farm": FARM, "plot": PLOT, "window": "a", "now": now.isoformat()})
    evaluation = env.client.post(BASE + "/evaluate?now=1", json={**_observation_body(now), "crop": "tomato", "stage": "vegetative"})
    observation = env.client.post(f"{BASE}/operations/{oid}/safety?now=1", json=_observation_body(now))
    duplicate = env.client.get(BASE + "/state", params=[("farm", FARM), ("farm", "other"), ("plot", PLOT)])
    assert [r.status_code for r in (state, evaluation, observation, duplicate)] == [422] * 4


def test_cp04b_closure_operation_position_trust_matches_fault_and_state(vent_env):
    env = vent_env
    _init_lane(env, "a")
    env.clock.advance()
    created = env.client.post(BASE + "/operations", json=_create_body(env.clock.now(), window="a"))
    assert created.status_code == 200, created.text
    oid = created.json()["operation"]["operation_id"]
    env.clock.advance(10)
    ack = _transition(env, oid, "future-ack", "acknowledge", 1, window="a")
    assert ack.status_code == 200, ack.text
    env.clock.advance(-5)
    scope = {"farm": FARM, "plot": PLOT, "window": "a"}
    state = env.client.get(BASE + "/state", params=scope).json()
    operation = env.client.get(f"{BASE}/operations/{oid}", params=scope).json()
    evaluation = _evaluate(env, window="a").json()
    assert state["state"]["position_trusted"] is False
    assert state["fault_assessment"]["confirmed_simulated_position"] is None
    assert evaluation["decision"]["position_trusted"] is False
    assert operation["operation"]["position_trusted"] is False


def test_cp04b_r1_operation_reads_normal_and_future_confirmation(vent_env):
    from test_m3_e_vent_fault_assessment import _snapshot
    env = vent_env
    _init_lane(env, "a")
    env.clock.advance()
    now = env.clock.now()
    created = env.client.post(BASE + "/operations", json=_create_body(now, window="a"))
    assert created.status_code == 200, created.text
    oid = created.json()["operation"]["operation_id"]
    scope = {"farm": FARM, "plot": PLOT, "window": "a"}

    def assert_positions(trusted, status):
        before = _snapshot(env.store)
        operation = env.client.get(f"{BASE}/operations/{oid}", params=scope).json()["operation"]
        state = env.client.get(BASE + "/state", params=scope).json()
        decision = _evaluate(env, window="a").json()["decision"]
        assert operation["status"] == status
        assert operation["position_trusted"] is trusted
        assert state["state"]["position_trusted"] is trusted
        assert decision["position_trusted"] is trusted
        assert (state["fault_assessment"]["confirmed_simulated_position"] is not None) is trusted
        assert _snapshot(env.store) == before
        return operation

    assert_positions(True, "awaiting_ack")
    assert _transition(env, oid, "ack-r1", "acknowledge", 1, window="a").status_code == 200
    assert_positions(True, "acknowledged")
    assert _transition(env, oid, "start-r1", "movement_start", 2, **_observation_body(now)).status_code == 200
    assert_positions(False, "moving")
    assert _transition(env, oid, "pending-r1", "result_pending", 3, window="a").status_code == 200
    assert_positions(False, "result_pending")
    env.clock.advance(2)
    confirmed_at = env.clock.now()
    confirm = _transition(env, oid, "confirm-r1", "confirm", 4, window="a",
                          reported_state="open", reported_quality="ok",
                          evidence_timestamp=confirmed_at.isoformat(), provenance="synthetic_fixture")
    assert confirm.status_code == 200, confirm.text
    confirmed = assert_positions(True, "confirmed")
    env.clock.advance(-1)
    future = assert_positions(False, "confirmed")
    assert future["events"] == confirmed["events"]
    assert future["confirmed_at"] == confirmed["confirmed_at"]


def test_cp04b_r1_operation_fault_alignment_uses_one_snapshot(vent_env, monkeypatch):
    from services.persistence import GreenhouseStore
    from services.vent_simulation import VentSimulation
    import services.vent_fault_assessment as fault_module
    from test_m3_e_vent_fault_assessment import _snapshot
    env = vent_env
    _init_lane(env, "a")
    env.clock.advance()
    now = env.clock.now()
    created = env.client.post(BASE + "/operations", json=_create_body(now, window="a"))
    assert created.status_code == 200
    oid = created.json()["operation"]["operation_id"]
    other = VentSimulation(GreenhouseStore(str(env.tmp_path / "vent.sqlite3")))
    original = fault_module._assess_lane
    after_write = []
    def concurrent_ack(sim, conn, projection, at, **kwargs):
        if not after_write:
            other.acknowledge_operation(event_id="r1-concurrent-ack", operation_id=oid,
                farm=FARM, plot=PLOT, window="a", expected_version=1,
                simulation=True, simulation_confirmed=True, now=now + timedelta(seconds=10))
            after_write.append(_snapshot(env.store))
        return original(sim, conn, projection, at, **kwargs)
    monkeypatch.setattr(fault_module, "_assess_lane", concurrent_ack)
    scope = {"farm": FARM, "plot": PLOT, "window": "a"}
    response = env.client.get(f"{BASE}/operations/{oid}", params=scope)
    assert response.status_code == 200, response.text
    assert after_write
    assert response.json()["operation"]["status"] == "awaiting_ack"
    assert response.json()["operation"]["position_trusted"] is True
    assert _snapshot(env.store) == after_write[0]
    fresh = env.client.get(f"{BASE}/operations/{oid}", params=scope).json()["operation"]
    assert fresh["status"] == "acknowledged"
    assert fresh["position_trusted"] is False
    assert _snapshot(env.store) == after_write[0]
    foreign = env.client.get(f"{BASE}/operations/{oid}", params={**scope, "window": "b"})
    absent = env.client.get(f"{BASE}/operations/{oid}", params={**scope, "farm": "other"})
    assert foreign.status_code == absent.status_code == 404
    assert foreign.content == absent.content
