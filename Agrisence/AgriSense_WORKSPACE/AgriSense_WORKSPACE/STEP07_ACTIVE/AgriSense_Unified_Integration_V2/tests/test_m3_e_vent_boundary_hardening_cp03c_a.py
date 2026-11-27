"""M3-E CP03C-A — ventilation boundary hardening regressions.

Durable positive/negative/boundary coverage for the five CP03C-A corrections
reproduced against the CP03B baseline before fixing:

1. Raw HTTP validation BEFORE Pydantic coercion — boolean/string/float
   versions and invalid numeric evidence (booleans, numeric strings,
   NaN/±Infinity) are rejected at the boundary with a controlled 422
   (never coerced, never a 500 serialization crash).
2. ``position_trusted`` semantics — unknown/uncertain position, invalid
   quality, unresolved (in-flight) movement and post-movement failure are
   never presented as the confirmed current position; historical confirmed
   evidence is preserved.
3. Foreign-scope operation error mapping — ONE controlled 404 detail for
   unknown and foreign operation ids (no existence leak) and rejected
   cross-scope/unknown transitions mutate no storage.
4. One authoritative server timestamp per evaluate — projection, local
   daypart and controller reference share a single instant.
5. Read-only operation/state expiry projections — GET/evaluate never
   mutate storage, never fabricate reconciliation, never authorize
   movement, and present persisted vs computed status side by side.

Deterministic injected clocks; test-local SQLite; synthetic fixtures only;
no real-time sleeps; no physical actuation.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import api.app as api_module
from services.persistence import GreenhouseStore
from services.vent_simulation import VentSimulation

from test_m3_e_vent_api_integration import (
    FARM, PLOT, NOW, AGE_OPEN,
    _install_clock, _init_body, _create_body, _reading_body, _weather_body,
    _init, _create, _evaluate, _transition,
)


@pytest.fixture
def env(monkeypatch, tmp_path):
    clock = _install_clock(monkeypatch)
    store = GreenhouseStore(str(tmp_path / "vent.sqlite3"))
    sim = VentSimulation(store)
    monkeypatch.setattr(api_module, "store", store)
    monkeypatch.setattr(api_module, "vent_sim", sim)
    client = TestClient(api_module.app)
    return SimpleNamespace(client=client, clock=clock, store=store, sim=sim,
                           tmp_path=tmp_path)


def _init_scope(env, event_id="init-1", **overrides):
    """initialize with an explicit event id/scope (the shared CP03B helper
    takes no overrides)."""
    res = env.client.post("/api/v1/vent-simulation/initialize",
                          json=_init_body(event_id=event_id, **overrides))
    assert res.status_code == 200, res.text
    return res.json()


def _post_raw(client, url, payload):
    """POST with allow_nan=True so bare NaN/Infinity literals reach the
    server (Python's json.loads accepts them; httpx's json= refuses to
    emit them)."""
    return client.post(url, content=json.dumps(payload, allow_nan=True),
                       headers={"content-type": "application/json"})


def _db_signature(db_path):
    """Logical + physical signature of the database for read-only proofs."""
    raw = Path(db_path).read_bytes()
    conn = sqlite3.connect(str(db_path))
    dump = "\n".join(conn.iterdump())
    conn.close()
    return hash(raw), dump


def _op_row_status(db_path, operation_id):
    conn = sqlite3.connect(str(db_path))
    row = conn.execute(
        "SELECT payload FROM vent_simulation_operations WHERE operation_id=?",
        (operation_id,),
    ).fetchone()
    conn.close()
    return json.loads(row[0])["status"] if row else None


def _lifecycle_to_moving(env, event_prefix="t"):
    """initialize -> create -> acknowledge -> movement_start (status=moving)."""
    _init_scope(env, event_id=f"{event_prefix}-init")
    env.clock.advance(AGE_OPEN)
    create_res = _create(env, event_id=f"{event_prefix}-create")
    assert create_res.status_code == 200, create_res.text
    op_id = create_res.json()["operation"]["operation_id"]
    assert _transition(env, op_id, f"{event_prefix}-ack", "acknowledge", 1).status_code == 200
    now = env.clock.now()
    res = _transition(
        env, op_id, f"{event_prefix}-start", "movement_start", 2,
        air_t=_reading_body(30.5, "°C", now),
        air_rh=_reading_body(70.0, "%RH", now),
        outside_t=_reading_body(25.0, "°C", now),
        outside_rh=_reading_body(55.0, "%RH", now),
        weather_safety=_weather_body(now),
    )
    assert res.status_code == 200, res.text
    return op_id


def _get_state(env):
    res = env.client.get("/api/v1/vent-simulation/state",
                         params={"farm": FARM, "plot": PLOT})
    assert res.status_code == 200, res.text
    return res.json()["state"]


def _get_op(env, operation_id, **scope):
    params = {"farm": scope.get("farm", FARM), "plot": scope.get("plot", PLOT)}
    return env.client.get(f"/api/v1/vent-simulation/operations/{operation_id}",
                          params=params)


# ---------------------------------------------------------------------------
# 1 — Raw HTTP validation before Pydantic coercion
# ---------------------------------------------------------------------------

def test_string_expected_version_rejected_at_boundary(env):
    _init(env)
    env.clock.advance(AGE_OPEN)
    op = _create(env, event_id="v-str").json()["operation"]
    body = {"event_id": "ack-str", "event_type": "acknowledge",
            "expected_version": "1", "farm": FARM, "plot": PLOT,
            "simulation": True, "simulation_confirmed": True}
    res = env.client.post(
        f"/api/v1/vent-simulation/operations/{op['operation_id']}/transitions",
        json=body)
    assert res.status_code == 422
    detail = res.json()["detail"]
    assert detail[0]["loc"] == ["body", "expected_version"]
    assert "JSON integer" in detail[0]["msg"]


def test_boolean_expected_version_rejected_at_boundary(env):
    _init(env)
    env.clock.advance(AGE_OPEN)
    op = _create(env, event_id="v-bool").json()["operation"]
    body = {"event_id": "ack-bool", "event_type": "acknowledge",
            "expected_version": True, "farm": FARM, "plot": PLOT,
            "simulation": True, "simulation_confirmed": True}
    res = env.client.post(
        f"/api/v1/vent-simulation/operations/{op['operation_id']}/transitions",
        json=body)
    assert res.status_code == 422
    assert res.json()["detail"][0]["loc"] == ["body", "expected_version"]


def test_float_expected_version_rejected_at_boundary(env):
    _init(env)
    env.clock.advance(AGE_OPEN)
    op = _create(env, event_id="v-float").json()["operation"]
    body = {"event_id": "ack-float", "event_type": "acknowledge",
            "expected_version": 1.0, "farm": FARM, "plot": PLOT,
            "simulation": True, "simulation_confirmed": True}
    res = env.client.post(
        f"/api/v1/vent-simulation/operations/{op['operation_id']}/transitions",
        json=body)
    assert res.status_code == 422


def test_integer_expected_version_accepted_positive_control(env):
    _init(env)
    env.clock.advance(AGE_OPEN)
    op = _create(env, event_id="v-int").json()["operation"]
    res = _transition(env, op["operation_id"], "ack-int", "acknowledge", 1)
    assert res.status_code == 200
    assert res.json()["operation"]["version"] == 2


def test_nan_measurement_value_rejected_with_clean_422(env):
    body = {"farm": FARM, "plot": PLOT, "crop": "tomato", "stage": "vegetative",
            "environment": "greenhouse",
            "air_t": _reading_body(float("nan"), "°C", env.clock.now()),
            "air_rh": _reading_body(70.0, "%RH", env.clock.now()),
            "weather_safety": _weather_body(env.clock.now())}
    res = _post_raw(env.client, "/api/v1/vent-simulation/evaluate", body)
    # Controlled 422 — never a 500 serialization crash, never accepted.
    assert res.status_code == 422
    assert res.json()["detail"][0]["loc"] == ["body", "air_t", "value"]


def test_boolean_measurement_value_rejected_at_boundary(env):
    body = {"farm": FARM, "plot": PLOT, "crop": "tomato", "stage": "vegetative",
            "environment": "greenhouse",
            "air_t": _reading_body(True, "°C", env.clock.now()),
            "air_rh": _reading_body(70.0, "%RH", env.clock.now()),
            "weather_safety": _weather_body(env.clock.now())}
    res = env.client.post("/api/v1/vent-simulation/evaluate", json=body)
    assert res.status_code == 422
    assert res.json()["detail"][0]["loc"] == ["body", "air_t", "value"]


def test_numeric_string_measurement_value_rejected_at_boundary(env):
    body = {"farm": FARM, "plot": PLOT, "crop": "tomato", "stage": "vegetative",
            "environment": "greenhouse",
            "air_t": _reading_body("25.5", "°C", env.clock.now()),
            "air_rh": _reading_body(70.0, "%RH", env.clock.now()),
            "weather_safety": _weather_body(env.clock.now())}
    res = env.client.post("/api/v1/vent-simulation/evaluate", json=body)
    assert res.status_code == 422


def test_nonfinite_weather_numbers_rejected_on_evaluate_and_create(env):
    _init(env)
    env.clock.advance(AGE_OPEN)
    eval_body = {"farm": FARM, "plot": PLOT, "crop": "tomato",
                 "stage": "vegetative", "environment": "greenhouse",
                 "air_t": _reading_body(30.5, "°C", env.clock.now()),
                 "air_rh": _reading_body(70.0, "%RH", env.clock.now()),
                 "weather_safety": {**_weather_body(env.clock.now()),
                                    "wind_speed_m_s": float("nan")}}
    res = _post_raw(env.client, "/api/v1/vent-simulation/evaluate", eval_body)
    assert res.status_code == 422
    assert res.json()["detail"][0]["loc"] == ["body", "weather_safety",
                                              "wind_speed_m_s"]

    create_body = _create_body(env.clock.now(), event_id="c-inf-rain")
    create_body["weather_safety"] = {**_weather_body(env.clock.now()),
                                     "rain_mm": float("inf")}
    res = _post_raw(env.client, "/api/v1/vent-simulation/operations",
                    create_body)
    assert res.status_code == 422
    assert res.json()["detail"][0]["loc"] == ["body", "weather_safety",
                                              "rain_mm"]


def test_nonfinite_fail_evidence_rejected_at_boundary(env):
    _init(env)
    env.clock.advance(AGE_OPEN)
    op = _create(env, event_id="ev-nan").json()["operation"]
    body = {"event_id": "fail-nan", "event_type": "fail",
            "expected_version": 1, "farm": FARM, "plot": PLOT,
            "simulation": True, "simulation_confirmed": True,
            "reason": "probe", "evidence": {"note": float("nan")}}
    res = _post_raw(
        env.client,
        f"/api/v1/vent-simulation/operations/{op['operation_id']}/transitions",
        body)
    assert res.status_code == 422
    assert res.json()["detail"][0]["loc"] == ["body", "evidence"]


def test_nonfinite_initialization_evidence_rejected_at_boundary(env):
    body = _init_body(event_id="init-nan-ev")
    body["initialization_evidence"] = {"provenance": "synthetic_fixture",
                                       "bad": float("nan")}
    res = _post_raw(env.client, "/api/v1/vent-simulation/initialize", body)
    assert res.status_code == 422
    assert res.json()["detail"][0]["loc"] == ["body", "initialization_evidence"]


def test_null_optional_weather_numbers_remain_accepted(env):
    # Legitimate contract preserved: absent/null wind and rain stay allowed.
    _init(env)
    env.clock.advance(AGE_OPEN)
    body = {"farm": FARM, "plot": PLOT, "crop": "tomato", "stage": "vegetative",
            "environment": "greenhouse",
            "air_t": _reading_body(30.5, "°C", env.clock.now()),
            "air_rh": _reading_body(70.0, "%RH", env.clock.now()),
            "weather_safety": {**_weather_body(env.clock.now()),
                               "wind_speed_m_s": None, "rain_mm": None}}
    res = env.client.post("/api/v1/vent-simulation/evaluate", json=body)
    assert res.status_code == 200, res.text


def test_finite_numeric_evidence_accepted_positive_control(env):
    _init(env)
    env.clock.advance(AGE_OPEN)
    res = _evaluate(env)
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "evaluated"


# ---------------------------------------------------------------------------
# 2 — position_trusted semantics
# ---------------------------------------------------------------------------

def test_inflight_movement_never_position_trusted(env):
    _lifecycle_to_moving(env)
    state = _get_state(env)
    # Movement is unresolved (within deadline): not overdue, but the current
    # position is not confirmed while the movement is in flight.
    assert state["reported_state"] == "closed"          # historical value kept
    assert state["position_trusted"] is False
    assert state["position_unknown_pending_reconciliation"] is False
    assert state["active_operations"][0]["persisted_status"] == "moving"
    assert state["active_operations"][0]["due_timeout"] is False


def test_uncertain_initialization_never_position_trusted(env):
    res = env.client.post("/api/v1/vent-simulation/initialize",
                          json=_init_body(event_id="init-unc", quality="uncertain"))
    assert res.status_code == 200, res.text
    state = _get_state(env)
    assert state["reported_quality"] == "uncertain"
    assert state["position_trusted"] is False


def test_post_movement_failure_never_position_trusted_history_preserved(env):
    # 1) Complete a confirmed OPEN movement: trusted while confirmed.
    _init_scope(env, event_id="h-init")
    env.clock.advance(AGE_OPEN)
    op1 = _create(env, event_id="h-create-open").json()["operation"]["operation_id"]
    assert _transition(env, op1, "h-ack1", "acknowledge", 1).status_code == 200
    now = env.clock.now()
    assert _transition(
        env, op1, "h-start1", "movement_start", 2,
        air_t=_reading_body(30.5, "°C", now),
        air_rh=_reading_body(70.0, "%RH", now),
        outside_t=_reading_body(25.0, "°C", now),
        outside_rh=_reading_body(55.0, "%RH", now),
        weather_safety=_weather_body(now)).status_code == 200
    assert _transition(env, op1, "h-rp1", "result_pending", 3).status_code == 200
    now = env.clock.now()
    res = _transition(env, op1, "h-conf1", "confirm", 4,
                      reported_state="open", reported_quality="ok",
                      evidence_timestamp=now.isoformat(),
                      provenance="synthetic_fixture")
    assert res.status_code == 200 and res.json()["status"] == "confirmed"
    state = _get_state(env)
    assert state["reported_state"] == "open"
    assert state["position_trusted"] is True
    confirmed_at = state["last_confirmed_transition_at"]
    assert confirmed_at is not None

    # 2) Past dwell, authorize a CLOSE movement, then fail post-movement.
    env.clock.advance(301)
    now = env.clock.now()
    res = _create(env, event_id="h-create-close",
                  air_t=_reading_body(20.0, "°C", now),
                  air_rh=_reading_body(70.0, "%RH", now),
                  outside_t=_reading_body(15.0, "°C", now),
                  outside_rh=_reading_body(50.0, "%RH", now),
                  weather_safety=_weather_body(now))
    assert res.status_code == 200, res.text
    op2 = res.json()["operation"]["operation_id"]
    assert _transition(env, op2, "h-ack2", "acknowledge", 1).status_code == 200
    now = env.clock.now()
    assert _transition(
        env, op2, "h-start2", "movement_start", 2,
        air_t=_reading_body(20.0, "°C", now),
        air_rh=_reading_body(70.0, "%RH", now),
        outside_t=_reading_body(15.0, "°C", now),
        outside_rh=_reading_body(50.0, "%RH", now),
        weather_safety=_weather_body(now)).status_code == 200
    assert _transition(env, op2, "h-rp2", "result_pending", 3).status_code == 200
    res = _transition(env, op2, "h-fail2", "fail", 4, reason="lost result")
    assert res.status_code == 200 and res.json()["status"] == "failed"

    # 3) Unknown position is never trusted; historical confirmed evidence
    #    (last confirmed OPEN) survives verbatim.
    state = _get_state(env)
    assert state["reported_state"] == "unknown"
    assert state["reported_quality"] == "uncertain"
    assert state["position_trusted"] is False
    assert state["last_confirmed_reported_state"] == "open"
    assert state["last_confirmed_transition_at"] == confirmed_at


def test_pre_movement_failure_keeps_confirmed_position_trusted(env):
    _init(env)
    env.clock.advance(AGE_OPEN)
    op = _create(env, event_id="prem-fail").json()["operation"]["operation_id"]
    res = _transition(env, op, "prem-fail-ev", "fail", 1, reason="not moving")
    assert res.status_code == 200 and res.json()["status"] == "failed"
    state = _get_state(env)
    # Position never moved: known position with confirmed quality stays
    # trusted; the pre-movement failure only cleared the command.
    assert state["reported_state"] == "closed"
    assert state["reported_quality"] == "ok"
    assert state["position_trusted"] is True
    assert state["active_operations"] == []


# ---------------------------------------------------------------------------
# 3 — Foreign-scope operation error mapping
# ---------------------------------------------------------------------------

def test_foreign_scope_transition_returns_same_controlled_404_as_unknown(env):
    _init(env)
    env.clock.advance(AGE_OPEN)
    op_id = _create(env, event_id="fs-create").json()["operation"]["operation_id"]
    foreign = {"event_id": "fs-ack", "event_type": "acknowledge",
               "expected_version": 1, "farm": "other_farm", "plot": PLOT,
               "simulation": True, "simulation_confirmed": True}
    res_foreign = env.client.post(
        f"/api/v1/vent-simulation/operations/{op_id}/transitions", json=foreign)
    # Controlled 404 with the exact "unknown operation" detail — identical to
    # what an unknown id yields, so no leak of "belongs to another scope" and
    # no foreign resource names in the response.
    unknown = dict(foreign, event_id="fs-ack-unknown")
    res_unknown = env.client.post(
        "/api/v1/vent-simulation/operations/vent-op-does-not-exist/transitions",
        json=unknown)
    assert res_foreign.status_code == 404
    assert res_unknown.status_code == 404
    assert res_foreign.json()["detail"] == f"unknown vent simulation operation {op_id!r}"
    assert res_unknown.json()["detail"] == (
        "unknown vent simulation operation 'vent-op-does-not-exist'")
    assert "does not belong" not in res_foreign.text
    assert "other_farm" not in res_foreign.text


def test_foreign_scope_read_maps_to_same_controlled_404(env):
    _init(env)
    env.clock.advance(AGE_OPEN)
    op_id = _create(env, event_id="fs-read").json()["operation"]["operation_id"]
    res_foreign = _get_op(env, op_id, farm="other_farm", plot=PLOT)
    res_unknown = _get_op(env, "vent-op-does-not-exist")
    assert res_foreign.status_code == 404
    assert res_unknown.status_code == 404
    assert res_foreign.json()["detail"] == f"unknown vent simulation operation {op_id!r}"
    assert res_unknown.json()["detail"] == (
        "unknown vent simulation operation 'vent-op-does-not-exist'")
    # Read and transition paths agree for the same foreign id.
    res_foreign_transition = env.client.post(
        f"/api/v1/vent-simulation/operations/{op_id}/transitions",
        json={"event_id": "fs-read-ack", "event_type": "acknowledge",
              "expected_version": 1, "farm": "other_farm", "plot": PLOT,
              "simulation": True, "simulation_confirmed": True})
    assert res_foreign_transition.status_code == 404
    assert res_foreign_transition.json()["detail"] == res_foreign.json()["detail"]


def test_rejected_foreign_or_unknown_transition_mutates_no_storage(env):
    # Scope B carries a DUE operation, so a reconcile-before-404 defect would
    # visibly persist an expiry during the rejected request.
    res = env.client.post("/api/v1/vent-simulation/initialize",
                          json=_init_body(event_id="b-init", farm="other_farm",
                                          plot="other_plot"))
    assert res.status_code == 200, res.text
    env.clock.advance(AGE_OPEN)
    res = env.client.post(
        "/api/v1/vent-simulation/operations",
        json=_create_body(env.clock.now(), event_id="b-create",
                          farm="other_farm", plot="other_plot",
                          weather_safety=_weather_body(env.clock.now(),
                                                       farm="other_farm",
                                                       plot="other_plot")))
    assert res.status_code == 200, res.text
    env.clock.advance(120)  # past the 30 s acknowledgment deadline

    db_path = str(env.tmp_path / "vent.sqlite3")
    before = _db_signature(db_path)
    body = {"event_id": "b-foreign-ack", "event_type": "acknowledge",
            "expected_version": 1, "farm": "other_farm", "plot": "other_plot",
            "simulation": True, "simulation_confirmed": True}
    res = env.client.post(
        "/api/v1/vent-simulation/operations/vent-op-nope/transitions", json=body)
    assert res.status_code == 404
    after = _db_signature(db_path)
    assert before == after, "a rejected unknown/foreign transition must not mutate storage"


def test_owned_rejection_still_persists_due_expiry(env):
    # CP-03A §12 stays intact for OWNED operations: a due timeout is
    # persisted even when the subsequent mutation is rejected.
    _init(env)
    env.clock.advance(AGE_OPEN)
    op_id = _create(env, event_id="owned-due").json()["operation"]["operation_id"]
    env.clock.advance(31)  # past the acknowledgment deadline
    db_path = str(env.tmp_path / "vent.sqlite3")
    before = _db_signature(db_path)
    res = _transition(env, op_id, "owned-ack-late", "acknowledge", 1)
    assert res.status_code in (409, 422)
    after = _db_signature(db_path)
    assert before != after, "owned due operation must still reconcile on mutation"
    assert _op_row_status(db_path, op_id) == "expired"


# ---------------------------------------------------------------------------
# 4 — One authoritative server timestamp per evaluation
# ---------------------------------------------------------------------------

def test_evaluate_consumes_exactly_one_server_timestamp(env):
    _init(env)
    env.clock.advance(AGE_OPEN)
    calls = {"n": 0}
    base = env.clock.now()

    def counting_now():
        t = base + timedelta(seconds=calls["n"])
        calls["n"] += 1
        return t

    original = api_module._now_utc
    api_module._now_utc = counting_now
    try:
        res = _evaluate(env)
    finally:
        api_module._now_utc = original
    assert res.status_code == 200, res.text
    assert calls["n"] == 1, (
        f"evaluate must capture ONE authoritative server timestamp, "
        f"observed {calls['n']} calls"
    )


def test_evaluate_single_snapshot_positive_control(env):
    _init(env)
    env.clock.advance(AGE_OPEN)
    res = _evaluate(env)
    assert res.status_code == 200
    assert res.json()["decision"]["status"] in ("recommend_open",
                                                "recommend_close", "hold")


# ---------------------------------------------------------------------------
# 5 — Read-only operation/state expiry projections
# ---------------------------------------------------------------------------

def test_get_operation_projects_computed_expiry_side_by_side(env):
    op_id = _lifecycle_to_moving(env, event_prefix="gx")
    env.clock.advance(300)  # past the 120 s movement deadline

    state = _get_state(env)
    assert any(a["due_timeout"] and a["status"] == "expired"
               for a in state["active_operations"])

    res = _get_op(env, op_id)
    assert res.status_code == 200, res.text
    op = res.json()["operation"]
    # Persisted and computed values are reported side by side — nothing is
    # silently rewritten by the read.
    assert op["persisted_status"] == "moving"
    assert op["status"] == "expired"
    assert op["due_timeout"] is True
    assert op["position_trusted"] is False
    assert op["position_unknown_pending_reconciliation"] is True
    # The state-level view agrees with the operation-level view.
    assert state["active_operations"][0]["persisted_status"] == "moving"
    assert state["active_operations"][0]["status"] == "expired"


def test_get_operation_non_due_view_reports_matching_status(env):
    _init(env)
    env.clock.advance(AGE_OPEN)
    op_id = _create(env, event_id="nd-create").json()["operation"]["operation_id"]
    res = _get_op(env, op_id)
    assert res.status_code == 200
    op = res.json()["operation"]
    assert op["persisted_status"] == "awaiting_ack"
    assert op["status"] == "awaiting_ack"
    assert op["due_timeout"] is False
    assert op["position_trusted"] is True


def test_read_paths_never_mutate_storage_on_due_operation(env):
    op_id = _lifecycle_to_moving(env, event_prefix="ro")
    env.clock.advance(300)  # due
    db_path = str(env.tmp_path / "vent.sqlite3")

    before = _db_signature(db_path)
    assert _get_op(env, op_id).status_code == 200
    assert _get_state(env) is not None
    now = env.clock.now()
    res = env.client.post("/api/v1/vent-simulation/evaluate", json={
        "farm": FARM, "plot": PLOT, "crop": "tomato", "stage": "vegetative",
        "environment": "greenhouse",
        "air_t": _reading_body(30.5, "°C", now),
        "air_rh": _reading_body(70.0, "%RH", now),
        "outside_t": _reading_body(25.0, "°C", now),
        "outside_rh": _reading_body(55.0, "%RH", now),
        "weather_safety": _weather_body(now)})
    assert res.status_code == 200
    after = _db_signature(db_path)
    assert before == after, "GET/evaluate paths must never mutate storage"
    # No fabricated reconciliation: the persisted row is still `moving`.
    assert _op_row_status(db_path, op_id) == "moving"


def test_evaluate_stays_read_only_and_authorizes_nothing(env):
    _init(env)
    env.clock.advance(AGE_OPEN)
    res = _evaluate(env)
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "evaluated"
    assert "operation" not in body
    assert body["physical_vent_command"] is False
    assert body["actuation_enabled"] is False
    state = _get_state(env)
    assert state["active_operations"] == []
