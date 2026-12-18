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
import threading
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
import api.app as api_module
from api.app import CreatePumpOperationIn, TransitionPumpOperationIn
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
    """Logical + physical signature of the database for read-only proofs.

    The store uses WAL mode: a pure WAL checkpoint (flush of already-
    committed data, no logical change) rewrites the main file bytes and
    would otherwise make the physical hash flaky depending on when the
    last connection closed. Checkpoint-normalize first so the physical
    hash only moves when logical content actually changed; the dump
    comparison remains the authoritative mutation proof.
    """
    norm = sqlite3.connect(str(db_path))
    try:
        norm.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        norm.close()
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


# ---------------------------------------------------------------------------
# Review round 1 — finding 1: project_operation single read-only snapshot
# ---------------------------------------------------------------------------

def test_project_operation_single_connection_and_lock(env):
    """Structural: the operation row and the state projection come from ONE
    connection with the store lock held across both reads — never two
    snapshots that a concurrent transition could slip between."""
    _init_scope(env)
    env.clock.advance(AGE_OPEN)
    op_id = _create(env, event_id="snap-create").json()["operation"]["operation_id"]

    sim, store = env.sim, env.store
    orig_row, orig_state_row = sim._row, sim._state_row
    seen = {}

    def row_hook(conn, operation_id):
        if "op_conn" not in seen:
            seen["op_conn"] = id(conn)
            seen["lock_during_op"] = store._lock._is_owned()
        return orig_row(conn, operation_id)

    def state_hook(conn, resource_key):
        if "state_conn" not in seen:
            seen["state_conn"] = id(conn)
            seen["lock_during_state"] = store._lock._is_owned()
        return orig_state_row(conn, resource_key)

    sim._row = row_hook
    sim._state_row = state_hook
    try:
        view = sim.project_operation(op_id, farm=FARM, plot=PLOT,
                                     now=env.clock.now())
    finally:
        sim._row = orig_row
        sim._state_row = orig_state_row

    assert view is not None
    assert seen["op_conn"] == seen["state_conn"], \
        "operation and state reads must share ONE connection/snapshot"
    assert seen["lock_during_op"] is True, \
        "store lock must be held for the operation read"
    assert seen["lock_during_state"] is True, \
        "store lock must still be held for the state read"


def test_project_operation_snapshot_blocks_interleaved_transition(env):
    """Deterministic concurrency: a transition started AFTER the operation
    read cannot commit before the state read — the reader's lock+BEGIN
    snapshot spans both, so the view can never show a half-applied
    concurrent transition. No sleeps: event ordering only."""
    _init_scope(env)
    env.clock.advance(AGE_OPEN)
    op_id = _create(env, event_id="interleave-create").json()["operation"]["operation_id"]

    sim, store = env.sim, env.store
    orig_row, orig_state_row = sim._row, sim._state_row

    op_read_done = threading.Event()      # reader finished the op read (snapshot open)
    writer_attempting = threading.Event() # writer is about to call acknowledge
    writer_finished = threading.Event()   # writer's acknowledge fully committed
    writer_errors = []
    coordinated = {"done": False, "op_conn": None, "state_conn": None}

    def row_hook(conn, operation_id):
        if not op_read_done.is_set():
            coordinated["op_conn"] = id(conn)
            op_read_done.set()
        return orig_row(conn, operation_id)

    def state_hook(conn, resource_key):
        # Fires INSIDE the reader's snapshot, after the op read, with the
        # lock still held — the deterministic interleave point.
        if not coordinated["done"]:
            coordinated["done"] = True
            coordinated["state_conn"] = id(conn)
            assert op_read_done.is_set()
            assert writer_attempting.wait(timeout=10), "writer never started"
            # The writer is at/before acknowledge: it must NOT be able to
            # commit while our snapshot is open.
            assert not writer_finished.is_set(), \
                "concurrent transition committed between the op and state reads"
        return orig_state_row(conn, resource_key)

    def writer():
        try:
            assert op_read_done.wait(timeout=10), "reader never started"
            writer_attempting.set()
            sim.acknowledge_operation(
                event_id="interleave-ack",
                operation_id=op_id,
                farm=FARM,
                plot=PLOT,
                expected_version=1,
                simulation=True,
                simulation_confirmed=True,
                now=env.clock.now(),
            )
        except BaseException as exc:  # noqa: BLE001 - surfaced below
            writer_errors.append(exc)
        finally:
            writer_finished.set()

    sim._row = row_hook
    sim._state_row = state_hook
    thread = threading.Thread(target=writer, name="cp03c-writer")
    thread.start()
    try:
        view = sim.project_operation(op_id, farm=FARM, plot=PLOT,
                                     now=env.clock.now())
    finally:
        thread.join(timeout=15)
        sim._row = orig_row
        sim._state_row = orig_state_row

    assert not thread.is_alive(), "writer thread did not finish"
    assert writer_errors == [], f"writer failed: {writer_errors!r}"
    assert writer_finished.is_set()
    assert coordinated["op_conn"] == coordinated["state_conn"]
    # The view reflects the PRE-transition snapshot even though the writer's
    # acknowledge committed by the time we inspect it.
    assert view is not None
    assert view["persisted_status"] == "awaiting_ack"
    assert view["status"] == "awaiting_ack"
    assert view["due_timeout"] is False
    assert view["position_trusted"] is True
    # And the writer really did land afterwards (single snapshot proven).
    assert _op_row_status(env.tmp_path / "vent.sqlite3", op_id) == "acknowledged"


# ---------------------------------------------------------------------------
# Review round 1 — finding 2: trusted current vs historical reported position
# ---------------------------------------------------------------------------

def test_evaluate_distinguishes_position_during_unresolved_movement(env):
    op_id = _lifecycle_to_moving(env, event_prefix="pd")
    assert op_id
    res = _evaluate(env)
    assert res.status_code == 200, res.text
    decision = res.json()["decision"]
    # The historical reported position is NEVER presented as trusted truth.
    assert decision["position_trusted"] is False
    assert decision["trusted_current_position"] is None
    assert decision["historical_reported_position"] == "closed"
    assert decision["position_distinction"] == "historical_only_unresolved_movement"
    # Existing fields keep their exact prior meaning.
    assert decision["estimated_position_state"] == "closed"
    assert decision["current_reported_state"]["reported_state"] == "closed"


def test_evaluate_distinguishes_position_during_pending_expiry(env):
    _lifecycle_to_moving(env, event_prefix="pe")
    env.clock.advance(300)  # past the evidenced movement-result deadline
    res = _evaluate(env)
    assert res.status_code == 200, res.text
    decision = res.json()["decision"]
    assert decision["position_trusted"] is False
    assert decision["trusted_current_position"] is None
    assert decision["historical_reported_position"] == "closed"
    assert decision["position_distinction"] == "historical_only_pending_expiry"
    assert decision["current_reported_state"]["awaiting_reconciliation"] is True
    assert decision["current_reported_state"]["reported_state"] == "closed"


def test_evaluate_trusted_position_when_idle(env):
    _init_scope(env, event_id="pi-init")
    env.clock.advance(AGE_OPEN)
    res = _evaluate(env)
    assert res.status_code == 200, res.text
    decision = res.json()["decision"]
    assert decision["position_trusted"] is True
    assert decision["trusted_current_position"] == "closed"
    assert decision["historical_reported_position"] == "closed"
    assert decision["position_distinction"] == "trusted_current_position"


def test_evaluate_distinguishes_position_after_post_movement_failure(env):
    op_id = _lifecycle_to_moving(env, event_prefix="pf")
    # moving -> result_pending -> fail: position becomes unknown while the
    # historical confirmed position ("closed") must survive.
    assert _transition(env, op_id, "pf-rp", "result_pending", 3).status_code == 200
    res = _transition(env, op_id, "pf-fail", "fail", 4, reason="lost result")
    assert res.status_code == 200 and res.json()["status"] == "failed", res.text

    res = _evaluate(env)
    assert res.status_code == 200, res.text
    decision = res.json()["decision"]
    assert decision["position_trusted"] is False
    assert decision["trusted_current_position"] is None
    assert decision["historical_reported_position"] == "closed"
    assert decision["position_distinction"] == "historical_only_position_unconfirmed"
    assert decision["estimated_position_state"] == "unknown"


def test_position_distinction_fallback_for_minimal_projections():
    """Direct controller callers that omit the service's trust/history
    markers get the conservative derivation; no projection keeps defaults."""
    from services.vent_controller import _apply_position_distinction

    idle = {}
    _apply_position_distinction(idle, {
        "reported_state": "closed", "reported_quality": "ok",
        "active_command": None, "awaiting_reconciliation": False,
        "active_command_stale": False,
    })
    assert idle["position_trusted"] is True
    assert idle["trusted_current_position"] == "closed"
    assert idle["historical_reported_position"] == "closed"
    assert idle["position_distinction"] == "trusted_current_position"

    moving = {}
    _apply_position_distinction(moving, {
        "reported_state": "closed", "reported_quality": "ok",
        "active_command": {"command_id": "c1", "status": "moving"},
        "awaiting_reconciliation": False, "active_command_stale": False,
    })
    assert moving["position_trusted"] is False
    assert moving["trusted_current_position"] is None
    assert moving["historical_reported_position"] == "closed"
    assert moving["position_distinction"] == "historical_only_unresolved_movement"

    awaiting = {}
    _apply_position_distinction(awaiting, {
        "reported_state": "closed", "reported_quality": "ok",
        "active_command": {"command_id": "c1", "status": "awaiting_ack"},
        "awaiting_reconciliation": False, "active_command_stale": False,
    })
    # A pending acknowledgment is not an unresolved movement (matches the
    # service's position_trusted semantics for non-overdue awaiting_ack).
    assert awaiting["position_trusted"] is True
    assert awaiting["position_distinction"] == "trusted_current_position"

    no_projection = {"position_trusted": False,
                     "trusted_current_position": None,
                     "historical_reported_position": None,
                     "position_distinction": "position_not_evaluated"}
    _apply_position_distinction(no_projection, None)
    assert no_projection["position_trusted"] is False
    assert no_projection["trusted_current_position"] is None
    assert no_projection["historical_reported_position"] is None
    assert no_projection["position_distinction"] == "position_not_evaluated"


# ---------------------------------------------------------------------------
# Review round 1 — finding 3: ordinary (non-vent) validation compatibility
# ---------------------------------------------------------------------------

def _mini_pump_app():
    """A stock FastAPI app exposing the SAME pump request models, used as the
    byte-compatibility reference for ordinary validation failures.

    The models are imported at MODULE level: this file uses
    ``from __future__ import annotations``, so route annotations are strings
    that FastAPI must resolve from module globals (a function-local import
    would make them unresolvable and FastAPI would treat the parameter as a
    query field instead of the body).
    """
    from fastapi import FastAPI

    mini = FastAPI()

    @mini.post("/create")
    def _create_route(item: CreatePumpOperationIn):
        return {"ok": True}

    @mini.post("/transition")
    def _transition_route(item: TransitionPumpOperationIn):
        return {"ok": True}

    return mini


def test_nonvent_missing_field_response_identical_to_stock_fastapi(env):
    """Ordinary non-vent validation failures are byte-identical to the
    stock FastAPI default handler (delegated, not reimplemented)."""
    mini = _mini_pump_app()
    body = {"event_id": "pump-1"}  # every other required field missing
    expected = TestClient(mini).post("/create", json=body)
    actual = env.client.post("/api/v1/pump-simulation/operations", json=body)
    assert expected.status_code == actual.status_code == 422
    assert actual.content == expected.content
    assert b'"detail"' in actual.content


def test_nonvent_value_error_response_identical_to_stock_fastapi(env):
    """ValueError-producing validators (bad event_type) also stay byte-
    identical to stock FastAPI — ctx payloads included."""
    mini = _mini_pump_app()
    body = {"event_id": "e1", "event_type": "bogus", "expected_version": 1,
            "simulation": True, "simulation_confirmed": True}
    expected = TestClient(mini).post("/transition", json=body)
    actual = env.client.post(
        "/api/v1/pump-simulation/operations/op-x/transitions", json=body)
    assert expected.status_code == actual.status_code == 422
    assert actual.content == expected.content
    assert b"event_type must be one of" in actual.content


def test_nonvent_nonfinite_input_is_controlled_422_not_500(env):
    """A nonfinite float inside a NON-vent schema reaches the sanitizer
    branch (stock FastAPI would crash serializing `nan`): still a controlled
    422, never an uncontrolled 500."""
    body = {"event_id": "e2", "event_type": "acknowledge",
            "expected_version": float("nan"),
            "simulation": True, "simulation_confirmed": True}
    res = _post_raw(env.client,
                    "/api/v1/pump-simulation/operations/op-x/transitions",
                    body)
    assert res.status_code == 422
    assert b'"nan"' in res.content
