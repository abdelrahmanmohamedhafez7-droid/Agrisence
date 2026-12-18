"""M3-E CP-03B — Public Vent Simulation HTTP API integration tests.

Exercises the real FastAPI endpoints against fresh temporary SQLite databases
with deterministic server-side clocks (test-boundary time only — no real-time
sleeps, no public client clock overrides). No real physical actuator; no
parallel service logic.
"""
from __future__ import annotations

import json
import sqlite3
import tempfile
from pathlib import Path
from types import SimpleNamespace
from datetime import datetime, timezone, timedelta

import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
import api.app as api_module
from services.persistence import GreenhouseStore
from services.vent_simulation import VentSimulation

FARM = "al_zahra"
PLOT = "A-7"
NOW = datetime(2026, 11, 23, 12, 0, 0, tzinfo=timezone.utc)
AGE_OPEN = 360  # seconds past init before first movement


def _install_clock(monkeypatch):
    """Deterministic test-boundary clock for the HTTP routes.

    Monkeypatches the routes' server-clock source so routes' _now_utc()
    calls return the test-controlled time. No real-time sleeps; no public
    arbitrary-time override.
    """
    state = {"now": NOW}

    def fake_now():
        return state["now"]

    monkeypatch.setattr(api_module, "_now_utc", fake_now)

    def now():
        return state["now"]

    def advance(seconds=360):
        state["now"] = state["now"] + timedelta(seconds=seconds)

    def set_now(dt):
        state["now"] = dt

    return SimpleNamespace(now=now, advance=advance, set=set_now)


@pytest.fixture
def vent_env(monkeypatch, tmp_path):
    clock = _install_clock(monkeypatch)
    store = GreenhouseStore(str(tmp_path / "vent.sqlite3"))
    sim = VentSimulation(store)
    monkeypatch.setattr(api_module, "store", store)
    monkeypatch.setattr(api_module, "vent_sim", sim)
    client = TestClient(api_module.app)
    return SimpleNamespace(client=client, clock=clock, store=store, sim=sim, tmp_path=tmp_path)


def _weather_body(now, **scope):
    return {
        "provenance": "synthetic_fixture",
        "hazard_state": "clear",
        "quality": "ok",
        "timestamp": now.isoformat(),
        "scope": {"farm": scope.get("farm", FARM), "plot": scope.get("plot", PLOT)},
        "wind_speed_m_s": 2.0,
        "rain_mm": 0.0,
    }


def _reading_body(value, unit, now, quality="ok", source="synthetic_fixture"):
    return {
        "value": value, "unit": unit,
        "timestamp": now.isoformat(),
        "quality": quality, "source": source,
    }


def _init_body(event_id="init-1", **overrides):
    body = {
        "event_id": event_id,
        "farm": FARM, "plot": PLOT,
        "state": "closed",
        "quality": "ok",
        "initialization_evidence": {
            "provenance": "synthetic_fixture",
            "synthetic": True,
        },
        "simulation": True,
        "simulation_confirmed": True,
    }
    body.update(overrides)
    return body


def _create_body(now, event_id="create-1", **overrides):
    body = {
        "event_id": event_id,
        "farm": FARM, "plot": PLOT,
        "crop": "tomato", "stage": "vegetative",
        "environment": "greenhouse",
        "air_t": _reading_body(30.5, "°C", now),
        "air_rh": _reading_body(70.0, "%RH", now),
        "outside_t": _reading_body(25.0, "°C", now),
        "outside_rh": _reading_body(55.0, "%RH", now),
        "weather_safety": _weather_body(now),
        "simulation": True, "simulation_confirmed": True,
    }
    body.update(overrides)
    return body


def _init(env):
    res = env.client.post("/api/v1/vent-simulation/initialize", json=_init_body())
    assert res.status_code == 200, res.text
    return res.json()


def _create(env, event_id="create-1", now=None, **overrides):
    now = now or env.clock.now()
    res = env.client.post("/api/v1/vent-simulation/operations",
                          json=_create_body(now, event_id=event_id, **overrides))
    return res


def _evaluate(env, now=None, **overrides):
    now = now or env.clock.now()
    body = {
        "farm": FARM, "plot": PLOT,
        "crop": "tomato", "stage": "vegetative",
        "environment": "greenhouse",
        "air_t": _reading_body(30.5, "°C", now),
        "air_rh": _reading_body(70.0, "%RH", now),
        "outside_t": _reading_body(25.0, "°C", now),
        "outside_rh": _reading_body(55.0, "%RH", now),
        "weather_safety": _weather_body(now),
    }
    body.update(overrides)
    return env.client.post("/api/v1/vent-simulation/evaluate", json=body)


def _transition(env, operation_id, event_id, event_type, expected_version, now=None, **extra):
    now = now or env.clock.now()
    body = {
        "event_id": event_id,
        "event_type": event_type,
        "expected_version": expected_version,
        "farm": FARM, "plot": PLOT,
        "simulation": True, "simulation_confirmed": True,
    }
    body.update(extra)
    return env.client.post(f"/api/v1/vent-simulation/operations/{operation_id}/transitions",
                           json=body)


# ---------------------------------------------------------------------------
# Positive trace (full lifecycle over real HTTP)
# ---------------------------------------------------------------------------

def test_full_positive_trace(vent_env):
    env = vent_env

    # 1. Read uninitialized state.
    res = env.client.get("/api/v1/vent-simulation/state",
                         params={"farm": FARM, "plot": PLOT})
    assert res.status_code == 200
    assert res.json()["state"]["state"] == "uninitialized"
    assert res.json()["state"]["position_trusted"] is False
    assert res.json()["actuation_enabled"] is False

    # 2. Initialize simulated closed state.
    init_res = env.client.post("/api/v1/vent-simulation/initialize", json=_init_body())
    assert init_res.status_code == 200, init_res.text
    init_body = init_res.json()
    assert init_body["status"] == "initialized"
    assert init_body["state"]["reported_state"] == "closed"
    assert init_body["state"]["initialization_timestamp"] is not None

    # 3. Advance the clock beyond minimum dwell.
    env.clock.advance(AGE_OPEN)

    # 4. Evaluate valid cooling conditions.
    eval_res = _evaluate(env)
    assert eval_res.status_code == 200, eval_res.text
    eval_body = eval_res.json()
    assert eval_body["status"] == "evaluated"
    assert eval_body["decision"]["status"] == "recommend_open"
    assert eval_body["decision"]["desired_state"] == "open"
    assert eval_body["decision"]["active_ventilation_reasons"] == ["temperature_cooling"]

    # 5. Evaluation creates no operation.
    st = env.client.get("/api/v1/vent-simulation/state",
                        params={"farm": FARM, "plot": PLOT}).json()
    assert st["state"]["active_operations"] == []
    assert st["state"]["position_trusted"] is True

    # 6. Create the authorized opening operation.
    create_res = _create(env, event_id="create-1")
    assert create_res.status_code == 200, create_res.text
    create_body = create_res.json()
    assert create_body["status"] == "created"
    op = create_body["operation"]
    op_id = op["operation_id"]
    assert op["status"] == "awaiting_ack"
    assert op["desired_state"] == "open"
    assert op["previous_reported_state"] == "closed"

    # 7. Acknowledge.
    env.clock.advance(5)
    ack_res = _transition(env, op_id, "ack-1", "acknowledge", 1)
    assert ack_res.status_code == 200, ack_res.text
    ack_body = ack_res.json()
    assert ack_body["status"] == "acknowledged"
    assert ack_body["operation"]["version"] == 2
    assert ack_body["operation"]["events"][-1]["event_type"] == "acknowledge"

    # 8. Start movement with compatible fresh evidence.
    start_res = _transition(env, op_id, "start-1", "movement_start", 2,
                            air_t=_reading_body(30.5, "°C", env.clock.now()),
                            air_rh=_reading_body(70.0, "%RH", env.clock.now()),
                            outside_t=_reading_body(25.0, "°C", env.clock.now()),
                            outside_rh=_reading_body(55.0, "%RH", env.clock.now()),
                            weather_safety=_weather_body(env.clock.now()))
    assert start_res.status_code == 200, start_res.text
    assert start_res.json()["status"] == "moving"
    assert start_res.json()["operation"]["version"] == 3

    # 9. Record result_pending.
    rp_res = _transition(env, op_id, "rp-1", "result_pending", 3)
    assert rp_res.status_code == 200, rp_res.text
    assert rp_res.json()["status"] == "result_pending"
    assert rp_res.json()["operation"]["version"] == 4

    # 10. Confirm the simulated open position.
    confirm_res = _transition(env, op_id, "conf-1", "confirm", 4,
                              reported_state="open", reported_quality="ok",
                              evidence_timestamp=env.clock.now().isoformat(),
                              provenance="synthetic_fixture")
    assert confirm_res.status_code == 200, confirm_res.text
    assert confirm_res.json()["status"] == "confirmed"
    assert confirm_res.json()["operation"]["version"] == 5
    assert confirm_res.json()["operation"]["events"][-1]["event_type"] == "confirm"

    # 11. Read operation and state.
    get_op_res = env.client.get(f"/api/v1/vent-simulation/operations/{op_id}",
                                params={"farm": FARM, "plot": PLOT})
    assert get_op_res.status_code == 200, get_op_res.text
    assert get_op_res.json()["operation"]["status"] == "confirmed"

    state_res = env.client.get("/api/v1/vent-simulation/state",
                               params={"farm": FARM, "plot": PLOT})
    state = state_res.json()["state"]
    assert state["reported_state"] == "open"
    assert state["last_confirmed_reported_state"] == "open"
    assert state["active_ventilation_reasons"] == ["temperature_cooling"]
    assert state["position_trusted"] is True

    # 12. Restart the service (new instance over the same store) and verify persistence.
    env.monkeypatch_restart = None  # placeholder no-op
    fresh_store = env.store
    fresh_sim = VentSimulation(fresh_store)
    import api.app as _app
    _app.vent_sim = fresh_sim  # restart boundary: same store, new service
    state_res2 = env.client.get("/api/v1/vent-simulation/state",
                                params={"farm": FARM, "plot": PLOT})
    state2 = state_res2.json()["state"]
    assert state2["reported_state"] == "open"
    assert state2["last_confirmed_reported_state"] == "open"
    assert state2["active_ventilation_reasons"] == ["temperature_cooling"]

    # 13. Verify minimum open dwell: a closing attempt right now is rejected.
    dwell_res = _create(env, event_id="create-close-dwell",
                        air_t=_reading_body(26.0, "°C", env.clock.now()),
                        outside_t=_reading_body(22.0, "°C", env.clock.now()),
                        outside_rh=_reading_body(55.0, "%RH", env.clock.now()),
                        weather_safety=_weather_body(env.clock.now()))
    assert dwell_res.status_code == 422

    # 14. Advance past dwell, then evaluate the cleared ventilation demand.
    env.clock.advance(600)
    close_eval = env.client.post("/api/v1/vent-simulation/evaluate", json={
        "farm": FARM, "plot": PLOT,
        "crop": "tomato", "stage": "vegetative",
        "environment": "greenhouse",
        "air_t": _reading_body(26.0, "°C", env.clock.now()),
        "air_rh": _reading_body(70.0, "%RH", env.clock.now()),
        "outside_t": _reading_body(22.0, "°C", env.clock.now()),
        "outside_rh": _reading_body(55.0, "%RH", env.clock.now()),
        "weather_safety": _weather_body(env.clock.now()),
    })
    assert close_eval.status_code == 200, close_eval.text
    assert close_eval.json()["decision"]["status"] == "recommend_close"

    # 15. Execute and confirm a closing operation.
    close_create = _create(env, event_id="create-close",
                           air_t=_reading_body(26.0, "°C", env.clock.now()),
                           outside_t=_reading_body(22.0, "°C", env.clock.now()),
                           outside_rh=_reading_body(55.0, "%RH", env.clock.now()),
                           weather_safety=_weather_body(env.clock.now()))
    assert close_create.status_code == 200, close_create.text
    close_op = close_create.json()["operation"]
    close_id = close_op["operation_id"]
    assert close_op["desired_state"] == "closed"

    ack_close = _transition(env, close_id, "ack-close", "acknowledge", 1)
    assert ack_close.status_code == 200, ack_close.text
    start_close = _transition(env, close_id, "start-close", "movement_start", 2,
                              air_t=_reading_body(26.0, "°C", env.clock.now()),
                              air_rh=_reading_body(70.0, "%RH", env.clock.now()),
                              outside_t=_reading_body(22.0, "°C", env.clock.now()),
                              outside_rh=_reading_body(55.0, "%RH", env.clock.now()),
                              weather_safety=_weather_body(env.clock.now()))
    assert start_close.status_code == 200, start_close.text
    rp_close = _transition(env, close_id, "rp-close", "result_pending", 3)
    assert rp_close.status_code == 200, rp_close.text
    confirm_close = _transition(env, close_id, "conf-close", "confirm", 4,
                                reported_state="closed", reported_quality="ok",
                                evidence_timestamp=env.clock.now().isoformat(),
                                provenance="synthetic_fixture")
    assert confirm_close.status_code == 200, confirm_close.text
    assert confirm_close.json()["status"] == "confirmed"
    final_state = env.client.get("/api/v1/vent-simulation/state",
                                 params={"farm": FARM, "plot": PLOT}).json()["state"]
    assert final_state["reported_state"] == "closed"


# ---------------------------------------------------------------------------
# Negative coverage
# ---------------------------------------------------------------------------

def test_initialize_rejects_opt_in_string_and_missing(vent_env):
    env = vent_env
    res = env.client.post("/api/v1/vent-simulation/initialize",
                          json=_init_body(event_id="init-str", simulation="true"))
    assert res.status_code == 422
    res = env.client.post("/api/v1/vent-simulation/initialize",
                          json={**_init_body(event_id="init-missing"), "simulation_confirmed": None})
    assert res.status_code == 422
    res = env.client.post("/api/v1/vent-simulation/initialize",
                          json={**_init_body(event_id="init-false"), "simulation": False})
    assert res.status_code == 422


def test_initialize_rejects_malformed_scope(vent_env):
    env = vent_env
    res = env.client.post("/api/v1/vent-simulation/initialize",
                          json=_init_body(event_id="init-scope", farm="   "))
    assert res.status_code == 422
    res = env.client.post("/api/v1/vent-simulation/initialize",
                          json=_init_body(event_id="init-scope2", plot="  "))
    assert res.status_code == 422


def test_initialize_is_idempotent_but_not_resettable(vent_env):
    env = vent_env
    first = env.client.post("/api/v1/vent-simulation/initialize", json=_init_body(event_id="init-1"))
    assert first.status_code == 200
    replay = env.client.post("/api/v1/vent-simulation/initialize", json=_init_body(event_id="init-1"))
    assert replay.status_code == 200
    assert replay.json()["status"] == "already_exists"
    re_init = env.client.post("/api/v1/vent-simulation/initialize", json=_init_body(event_id="init-2"))
    assert re_init.status_code in (409, 422)


def test_create_and_evaluate_require_scope(vent_env):
    env = vent_env
    _init(env)
    res = env.client.post("/api/v1/vent-simulation/evaluate",
                          json={"farm": "", "plot": PLOT, "crop": "tomato", "stage": "vegetative",
                                "environment": "greenhouse",
                                "air_t": _reading_body(30.5, "°C", env.clock.now()),
                                "air_rh": _reading_body(70.0, "%RH", env.clock.now()),
                                "weather_safety": _weather_body(env.clock.now())})
    assert res.status_code == 422


def test_create_rejects_unauthorized_desired_state(vent_env):
    env = vent_env
    _init(env)
    env.clock.advance(AGE_OPEN)
    res = _create(env, event_id="create-bad-state", desired_state="closed")
    assert res.status_code in (409, 422)


def test_create_rejects_unknown_initial_position(vent_env):
    env = vent_env
    # No initialization — unknown position.
    res = _create(env, event_id="create-no-init")
    assert res.status_code == 422


def test_create_rejects_bad_environment_and_open_field(vent_env):
    env = vent_env
    _init(env)
    env.clock.advance(AGE_OPEN)
    res = _create(env, event_id="create-open", environment="open_field")
    assert res.status_code == 422


def test_create_rejects_missing_weather(vent_env):
    env = vent_env
    _init(env)
    env.clock.advance(AGE_OPEN)
    res = _create(env, event_id="create-no-weather", weather_safety=None)
    assert res.status_code == 422


def test_create_rejects_stale_weather(vent_env):
    env = vent_env
    _init(env)
    env.clock.advance(AGE_OPEN)
    body = _create_body(env.clock.now(), event_id="create-stale")
    body["weather_safety"]["timestamp"] = (env.clock.now() - timedelta(seconds=3600)).isoformat()
    res = env.client.post("/api/v1/vent-simulation/operations", json=body)
    assert res.status_code == 422


def test_create_rejects_adverse_weather(vent_env):
    env = vent_env
    _init(env)
    env.clock.advance(AGE_OPEN)
    body = _create_body(env.clock.now(), event_id="create-adverse")
    body["weather_safety"]["hazard_state"] = "adverse"
    res = env.client.post("/api/v1/vent-simulation/operations", json=body)
    assert res.status_code == 422


def test_create_rejects_invalid_measurement_quality(vent_env):
    env = vent_env
    _init(env)
    env.clock.advance(AGE_OPEN)
    body = _create_body(env.clock.now(), event_id="create-bad-quality")
    body["air_t"]["quality"] = "bad"
    res = env.client.post("/api/v1/vent-simulation/operations", json=body)
    assert res.status_code == 422


def test_create_rejects_unexpected_fields_injection(vent_env):
    env = vent_env
    _init(env)
    env.clock.advance(AGE_OPEN)
    for field in ("now", "policy", "reported_state", "desired_state_authority", "simulation_only"):
        body = _create_body(env.clock.now(), event_id=f"create-inject-{field}")
        body[field] = "inject"
        res = env.client.post("/api/v1/vent-simulation/operations", json=body)
        assert res.status_code == 422, f"field {field!r} must be rejected"


def test_transition_requires_scope_and_rejects_unexpected_fields(vent_env):
    env = vent_env
    _init(env)
    env.clock.advance(AGE_OPEN)
    create_res = _create(env, event_id="create-scope")
    op = create_res.json()["operation"]
    # nil scope
    res = _transition(env, op["operation_id"], "ack-noscope", "acknowledge", 1, farm="  ")
    assert res.status_code == 422
    # unexpected field
    res = _transition(env, op["operation_id"], "ack-extra", "acknowledge", 1, extra_field="x")
    assert res.status_code == 422


def test_active_command_conflict(vent_env):
    env = vent_env
    _init(env)
    env.clock.advance(AGE_OPEN)
    first = _create(env, event_id="create-1")
    assert first.status_code == 200
    second = _create(env, event_id="create-2")
    assert second.status_code == 409


def test_dwell_restriction_blocks_second_movement(vent_env):
    env = vent_env
    _init(env)
    env.clock.advance(AGE_OPEN)
    create_res = _create(env, event_id="create-1")
    op = create_res.json()["operation"]
    op_id = op["operation_id"]
    env.clock.advance(5)
    assert _transition(env, op_id, "ack-1", "acknowledge", 1).status_code == 200
    assert _transition(env, op_id, "start-1", "movement_start", 2,
                       air_t=_reading_body(30.5, "°C", env.clock.now()),
                       air_rh=_reading_body(70.0, "%RH", env.clock.now()),
                       outside_t=_reading_body(25.0, "°C", env.clock.now()),
                       outside_rh=_reading_body(55.0, "%RH", env.clock.now()),
                       weather_safety=_weather_body(env.clock.now())).status_code == 200
    assert _transition(env, op_id, "rp-1", "result_pending", 3).status_code == 200
    assert _transition(env, op_id, "conf-1", "confirm", 4,
                       reported_state="open", reported_quality="ok",
                       evidence_timestamp=env.clock.now().isoformat(),
                       provenance="synthetic_fixture").status_code == 200
    # No advance: dwell (300s after open confirm) must block a close attempt.
    res = _create(env, event_id="create-close-dwell",
                  air_t=_reading_body(26.0, "°C", env.clock.now()),
                  outside_t=_reading_body(22.0, "°C", env.clock.now()),
                  outside_rh=_reading_body(55.0, "%RH", env.clock.now()),
                  weather_safety=_weather_body(env.clock.now()))
    assert res.status_code == 422


def test_stale_version_rejected(vent_env):
    env = vent_env
    _init(env)
    env.clock.advance(AGE_OPEN)
    create_res = _create(env, event_id="create-1")
    op = create_res.json()["operation"]
    res = _transition(env, op["operation_id"], "ack-stale", "acknowledge", 99)
    assert res.status_code == 409


def test_exact_and_altered_replay(vent_env):
    env = vent_env
    _init(env)
    env.clock.advance(AGE_OPEN)
    create_res = _create(env, event_id="create-1")
    op = create_res.json()["operation"]
    op_id = op["operation_id"]
    # Exact replay of the ack.
    res1 = _transition(env, op_id, "ack-1", "acknowledge", 1)
    assert res1.status_code == 200
    res1_body = res1.json()
    assert res1_body["status"] == "acknowledged"
    res2 = _transition(env, op_id, "ack-1", "acknowledge", 1)
    assert res2.status_code == 200
    assert res2.json()["status"] == "duplicate"
    # Altered version (same event id): rejected.
    res3 = _transition(env, op_id, "ack-1", "acknowledge", 2)
    assert res3.status_code == 409


def test_expired_command_rejected(vent_env):
    env = vent_env
    _init(env)
    env.clock.advance(AGE_OPEN)
    create_res = _create(env, event_id="create-1")
    op = create_res.json()["operation"]
    # Advance beyond the acknowledgment deadline (30s from creation).
    env.clock.advance(31)
    res = _transition(env, op["operation_id"], "ack-expired", "acknowledge", 1)
    assert res.status_code in (409, 422)


def test_late_result_evidence_fails_confirm(vent_env):
    env = vent_env
    _init(env)
    env.clock.advance(AGE_OPEN)
    create_res = _create(env, event_id="create-1")
    op = create_res.json()["operation"]
    op_id = op["operation_id"]
    env.clock.advance(5)
    _transition(env, op_id, "ack-1", "acknowledge", 1)
    _transition(env, op_id, "start-1", "movement_start", 2,
                air_t=_reading_body(30.5, "°C", env.clock.now()),
                air_rh=_reading_body(70.0, "%RH", env.clock.now()),
                outside_t=_reading_body(25.0, "°C", env.clock.now()),
                outside_rh=_reading_body(55.0, "%RH", env.clock.now()),
                weather_safety=_weather_body(env.clock.now()))
    env.clock.advance(10)
    _transition(env, op_id, "rp-1", "result_pending", 3)
    # Confirm with evidence timestamped before the recorded result-pending event.
    old = env.clock.now() - timedelta(seconds=10)
    res = _transition(env, op_id, "conf-late", "confirm", 4,
                       reported_state="open", reported_quality="ok",
                       evidence_timestamp=old.isoformat(),
                       provenance="synthetic_fixture")
    assert res.status_code == 200
    assert res.json()["status"] == "failed"


def test_position_mismatch_and_uncertain_position_not_confirmed(vent_env):
    env = vent_env
    _init(env)
    env.clock.advance(AGE_OPEN)
    create_res = _create(env, event_id="create-1")
    op = create_res.json()["operation"]
    op_id = op["operation_id"]
    env.clock.advance(5)
    _transition(env, op_id, "ack-1", "acknowledge", 1)
    _transition(env, op_id, "start-1", "movement_start", 2,
                air_t=_reading_body(30.5, "°C", env.clock.now()),
                air_rh=_reading_body(70.0, "%RH", env.clock.now()),
                outside_t=_reading_body(25.0, "°C", env.clock.now()),
                outside_rh=_reading_body(55.0, "%RH", env.clock.now()),
                weather_safety=_weather_body(env.clock.now()))
    env.clock.advance(10)
    _transition(env, op_id, "rp-1", "result_pending", 3)
    res = _transition(env, op_id, "conf-mismatch", "confirm", 4,
                       reported_state="closed", reported_quality="ok",
                       evidence_timestamp=env.clock.now().isoformat(),
                       provenance="synthetic_fixture")
    assert res.status_code == 200
    assert res.json()["status"] == "failed"
    # Position must never become falsely open; uncertainty is honestly reported.
    state = env.client.get("/api/v1/vent-simulation/state",
                           params={"farm": FARM, "plot": PLOT}).json()["state"]
    assert state["reported_state"] == "unknown"


def test_persistence_failure_fails_closed(vent_env, monkeypatch):
    env = vent_env
    _init(env)
    env.clock.advance(AGE_OPEN)
    # Inject a write failure after the op INSERT but before persistence commit.
    orig = env.sim._persist_state

    def boom(conn, resource_key, payload):
        raise RuntimeError("injected write failure")

    monkeypatch.setattr(env.sim, "_persist_state", boom)
    res = _create(env, event_id="create-fail")
    assert res.status_code == 500
    # No op persisted; the state row is intact.
    conn = sqlite3.connect(str(env.tmp_path / "vent.sqlite3"))
    n_ops = conn.execute("SELECT count(*) FROM vent_simulation_operations").fetchone()[0]
    n_states = conn.execute("SELECT count(*) FROM vent_simulation_states").fetchone()[0]
    conn.close()
    assert n_ops == 0
    assert n_states == 1


def test_reads_never_leak_other_scopes_and_unknown_ops(vent_env):
    env = vent_env
    _init(env)
    env.clock.advance(AGE_OPEN)
    create_res = _create(env, event_id="create-1")
    op = create_res.json()["operation"]
    # Other scope: operation id must not be readable across scopes.
    res = env.client.get(f"/api/v1/vent-simulation/operations/{op['operation_id']}",
                         params={"farm": "other_farm", "plot": PLOT})
    assert res.status_code == 404
    # Unknown op.
    res = env.client.get("/api/v1/vent-simulation/operations/vent-op-does-not-exist",
                         params={"farm": FARM, "plot": PLOT})
    assert res.status_code == 404
    # Reads are read-only: no lazy reconciliation is persisted.
    st = env.client.get("/api/v1/vent-simulation/state",
                        params={"farm": FARM, "plot": PLOT}).json()["state"]
    assert st["state"] == "initialized"
    assert st["last_confirmed_reported_state"] == "closed"


def test_disabled_paths_do_not_actuate(vent_env):
    env = vent_env
    _init(env)
    env.clock.advance(AGE_OPEN)
    res = _create(env, event_id="create-1")
    assert res.status_code == 200
    assert res.json()["physical_vent_command"] is False
    assert res.json()["actuation_enabled"] is False
    op = res.json()["operation"]
    ack = _transition(env, op["operation_id"], "ack-1", "acknowledge", 1)
    assert ack.json()["actuation_enabled"] is False
    st = env.client.get("/api/v1/vent-simulation/state",
                        params={"farm": FARM, "plot": PLOT})
    assert st.json()["physical_vent_command"] is False
