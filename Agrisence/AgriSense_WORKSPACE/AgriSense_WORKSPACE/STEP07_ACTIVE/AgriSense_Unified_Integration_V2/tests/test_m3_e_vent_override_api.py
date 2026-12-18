"""CP04A increment 4 — documented override HTTP API + verification.

Activate / release / read-only status endpoints under the existing
vent-simulation API conventions (strict input models, world envelope with
physical_vent_command=False, controlled 404/409/422 mapping), verified
end-to-end: replay + changed intent, malformed input, scope isolation,
overlaps, races, interlocks, expiry between create and start, fresh
evaluation after termination, read-only projections + rollback,
migration/history preservation, and disabled actuation on every path.
"""
from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace

import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
import api.app as api_module
from services.persistence import GreenhouseStore
from services.vent_simulation import VentSimulation
from test_m3_e_vent_dual_window import FARM, PLOT, NOW, AGE_OPEN
from test_m3_e_vent_api_integration import (
    _install_clock, _init_body, _create_body, _reading_body, _weather_body,
    _create,
)

OVR = "/api/v1/vent-simulation/overrides"
OPS = "/api/v1/vent-simulation/operations"
T = NOW + timedelta(seconds=AGE_OPEN)


@pytest.fixture
def env(monkeypatch, tmp_path):
    clock = _install_clock(monkeypatch)
    store = GreenhouseStore(str(tmp_path / "ovr_api.sqlite3"))
    sim = VentSimulation(store)
    monkeypatch.setattr(api_module, "store", store)
    monkeypatch.setattr(api_module, "vent_sim", sim)
    client = TestClient(api_module.app)
    return SimpleNamespace(client=client, clock=clock, store=store, sim=sim)


def _activate_body(event_id="ov-1", **overrides):
    body = {
        "event_id": event_id, "farm": FARM, "plot": PLOT, "window": "a",
        "requested_position": "open", "operator": "sim-operator",
        "reason": "api override test", "duration_s": 600.0,
        "simulation": True, "simulation_confirmed": True,
    }
    body.update(overrides)
    return body


def _release_body(event_id="rel-1", **overrides):
    body = {"event_id": event_id, "farm": FARM, "plot": PLOT,
            "window": "a", "expected_version": 1, "simulation": True,
            "simulation_confirmed": True}
    body.update(overrides)
    return body


def _activate(env, event_id="ov-1", **overrides):
    return env.client.post(OVR, json=_activate_body(event_id, **overrides))


def _release(env, override_id, event_id="rel-1", **overrides):
    return env.client.post(f"{OVR}/{override_id}/release",
                           json=_release_body(event_id, **overrides))


def _get_override(env, override_id, *, farm=FARM, plot=PLOT):
    return env.client.get(f"{OVR}/{override_id}",
                          params={"farm": farm, "plot": plot})


def _init_window(env, window="a", event_id="init-a"):
    res = env.client.post("/api/v1/vent-simulation/initialize",
                          json=_init_body(event_id=event_id, window=window))
    assert res.status_code == 200, res.text
    return res


def _settle(env):
    """Advance past the initialization dwell/anti-chatter windows."""
    env.clock.set(NOW + timedelta(seconds=AGE_OPEN))


# ---------------------------------------------------------------------------
# Activation / release / read-only status
# ---------------------------------------------------------------------------

def test_activate_read_release_roundtrip_with_disabled_actuation(env):
    _init_window(env)
    _settle(env)

    res = _activate(env)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "activated"
    assert body["simulated"] is True
    assert body["physical_vent_command"] is False
    assert body["actuation_enabled"] is False
    ovr = body["override"]
    assert ovr["override_id"] == "vent-ovr-ov-1"
    assert ovr["scope"] == "a"
    assert ovr["status"] == "active"
    assert ovr["version"] == 1
    assert ovr["control_enabled"] is False
    assert ovr["hardware_actuated"] is False

    # Read-only status.
    res = _get_override(env, ovr["override_id"])
    assert res.status_code == 200, res.text
    read = res.json()
    assert read["status"] == "active"
    assert read["override"] == {k: v for k, v in ovr.items()
                                if k != "duplicate"}
    assert read["physical_vent_command"] is False

    # Listing is read-only too.
    res = env.client.get(OVR, params={"farm": FARM, "plot": PLOT,
                                      "scope": "a"})
    assert res.status_code == 200
    assert [o["override_id"] for o in res.json()["overrides"]] == \
        [ovr["override_id"]]

    # Release + version bump + actuation still disabled.
    res = _release(env, ovr["override_id"], expected_version=1)
    assert res.status_code == 200, res.text
    rel = res.json()
    assert rel["status"] == "released"
    assert rel["override"]["version"] == 2
    assert rel["override"]["control_enabled"] is False
    assert rel["physical_vent_command"] is False


def test_duplicate_replay_and_changed_intent_conflicts(env):
    _init_window(env)
    _settle(env)
    res = _activate(env, event_id="rep-1")
    assert res.status_code == 200
    replay = _activate(env, event_id="rep-1")
    assert replay.status_code == 200
    assert replay.json()["status"] == "duplicate"
    assert replay.json()["override"]["version"] == 1

    changed = _activate(env, event_id="rep-1", requested_position="closed")
    assert changed.status_code == 409
    assert "different override activation payload" in changed.json()["detail"]

    # Rows: exactly one override, one event (rollback of the failed replay).
    with env.store._connect() as conn:
        n_ovr = conn.execute("SELECT COUNT(*) FROM vent_overrides").fetchone()[0]
        n_ev = conn.execute(
            "SELECT COUNT(*) FROM vent_override_events").fetchone()[0]
    assert (n_ovr, n_ev) == (1, 1)


def test_malformed_and_strict_input_rejected(env):
    _init_window(env)
    _settle(env)
    cases = [
        {k: v for k, v in _activate_body().items() if k != "window"},   # missing scope
        dict(_activate_body(), extra_key="x"),                          # extra field
        _activate_body(window="c"),                                     # bad scope
        _activate_body(window=None),                                    # windowless
        _activate_body(duration_s=0),
        _activate_body(duration_s=-5),
        _activate_body(duration_s=1e9),
        _activate_body(requested_position="half"),
        _activate_body(operator=""),
        _activate_body(reason=""),
        _activate_body(simulation=False),
        _activate_body(simulation_confirmed=False),
        _activate_body(event_id=""),
    ]
    for i, body in enumerate(cases):
        res = env.client.post(OVR, json=body)
        assert res.status_code == 422, (i, res.status_code, res.text)
    with env.store._connect() as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM vent_overrides").fetchone()[0] == 0


def test_release_version_check_unknown_and_foreign_scope_404(env):
    _init_window(env)
    _settle(env)
    ovr = _activate(env).json()["override"]

    # Strict expected_version on release.
    res = _release(env, ovr["override_id"], expected_version=99)
    assert res.status_code == 409
    assert "does not match expected_version" in res.json()["detail"]

    # Unknown override → 404 with the controlled detail.
    res = env.client.post(f"{OVR}/vent-ovr-nope/release",
                          json=_release_body(event_id="rel-nope"))
    assert res.status_code == 404
    assert res.json()["detail"] == "unknown override 'vent-ovr-nope'"

    # Foreign-scope read → the SAME controlled detail an unknown id gets
    # for that exact string (no existence leak).
    res = _get_override(env, ovr["override_id"], plot="OTHER-PLOT")
    assert res.status_code == 404
    assert res.json()["detail"] == f"unknown override {ovr['override_id']!r}"
    # ...and an unknown id in the CORRECT scope produces the same template.
    res = _get_override(env, "vent-ovr-nope")
    assert res.status_code == 404
    assert res.json()["detail"] == "unknown override 'vent-ovr-nope'"

    # First successful release, then a fresh release event → 409.
    res = _release(env, ovr["override_id"], event_id="rel-1")
    assert res.status_code == 200 and res.json()["status"] == "released"
    res = _release(env, ovr["override_id"], event_id="rel-2")
    assert res.status_code == 409
    assert "already released" in res.json()["detail"]
    # Exact replay of the FIRST release event stays idempotent.
    res = _release(env, ovr["override_id"], event_id="rel-1")
    assert res.status_code == 200 and res.json()["status"] == "duplicate"


def test_expiry_via_clock_blocks_release_and_status_is_derived(env):
    _init_window(env)
    _settle(env)
    ovr = _activate(env, event_id="exp-1", duration_s=60.0).json()["override"]

    env.clock.advance(30)
    assert _get_override(env, ovr["override_id"]).json()["status"] == "active"

    env.clock.advance(31)   # past expiry (and still within the API clock)
    res = _get_override(env, ovr["override_id"])
    assert res.json()["status"] == "expired"

    res = _release(env, ovr["override_id"], event_id="exp-rel")
    assert res.status_code == 409
    assert "expired" in res.json()["detail"]


# ---------------------------------------------------------------------------
# Authority interlocks over HTTP
# ---------------------------------------------------------------------------

def test_auto_vs_manual_race_and_fresh_evaluation_after_release(env):
    _init_window(env)
    _settle(env)
    ovr = _activate(env).json()["override"]

    # Automatic create refused while overridden; advisory evaluate intact.
    res = _create(env, event_id="auto-1", window="a")
    assert res.status_code == 409
    assert "under manual override" in res.json()["detail"]

    eval_body = {k: v for k, v in
                 _create_body(env.clock.now(), event_id="adv-1").items()
                 if k not in ("event_id", "simulation", "simulation_confirmed")}
    eval_body["window"] = "a"
    res = env.client.post("/api/v1/vent-simulation/evaluate",
                          json=eval_body)
    assert res.status_code == 200, res.text
    assert res.json()["decision"]["status"] == "recommend_open"

    # Release → fresh automatic evaluation authorizes with CURRENT evidence.
    assert _release(env, ovr["override_id"]).status_code == 200
    res = _create(env, event_id="auto-2", window="a")
    assert res.status_code == 200, res.text
    op = res.json()["operation"]
    assert op["status"] == "awaiting_ack"
    assert op.get("manual") is not True
    assert op["desired_state"] == "open"


def test_pending_auto_op_invalidated_and_in_flight_defers(env):
    _init_window(env)
    _settle(env)
    res = _create(env, event_id="pend-1", window="a")
    assert res.status_code == 200
    op_id = res.json()["operation"]["operation_id"]

    res = _activate(env, event_id="ov-pend")
    assert res.status_code == 200

    res = env.client.get(f"{OPS}/{op_id}",
                         params={"farm": FARM, "plot": PLOT, "window": "a"})
    assert res.status_code == 200
    assert res.json()["operation"]["status"] == "cancelled"

    # Free the scope again, then stage an in-flight movement.
    res = env.client.post(f"{OVR}/vent-ovr-ov-pend/release",
                          json=_release_body(event_id="rel-pend"))
    assert res.status_code == 200, res.text
    # The cancelled create still counts as an attempt for anti-chatter —
    # advance past it so the in-flight staging create is eligible.
    env.clock.advance(300)

    res = _create(env, event_id="fly-1", window="a")
    assert res.status_code == 200, res.text
    fly = res.json()["operation"]
    fly_id = fly["operation_id"]
    res = env.client.post(f"{OPS}/{fly_id}/transitions", json={
        "event_id": "fly-ack", "farm": FARM,
        "plot": PLOT, "window": "a", "event_type": "acknowledge",
        "expected_version": 1, "simulation": True,
        "simulation_confirmed": True,
    })
    assert res.status_code == 200, res.text
    now = env.clock.now()
    res = env.client.post(f"{OPS}/{fly_id}/transitions", json={
        "event_id": "fly-start", "farm": FARM,
        "plot": PLOT, "window": "a", "event_type": "movement_start",
        "expected_version": 2,
        "air_t": _reading_body(30.5, "°C", now),
        "air_rh": _reading_body(70.0, "%RH", now),
        "outside_t": _reading_body(25.0, "°C", now),
        "outside_rh": _reading_body(55.0, "%RH", now),
        "weather_safety": _weather_body(now),
        "simulation": True, "simulation_confirmed": True,
    })
    assert res.status_code == 200, res.text

    res = _activate(env, event_id="ov-fly")
    assert res.status_code == 409
    assert "deferred" in res.json()["detail"]
    assert "in-flight" in res.json()["detail"]
    # The moving operation is untouched and NO active override exists.
    res = env.client.get(f"{OPS}/{fly_id}",
                         params={"farm": FARM, "plot": PLOT, "window": "a"})
    assert res.json()["operation"]["status"] == "moving"
    res = env.client.get(OVR, params={"farm": FARM, "plot": PLOT})
    views = res.json()["overrides"]
    assert views and all(v["status"] != "active" for v in views)


def test_group_vs_window_overlap_conflicts(env):
    _init_window(env, window="a", event_id="ov-ia")
    _init_window(env, window="b", event_id="ov-ib")
    _settle(env)

    assert _activate(env, event_id="grp-1", window="group").status_code == 200
    res = _activate(env, event_id="win-a", window="a")
    assert res.status_code == 409
    assert "overlapping manual override" in res.json()["detail"]
    res = _activate(env, event_id="win-b", window="b")
    assert res.status_code == 409

    # Disjoint windows on a fresh scope coexist.
    res = _activate(env, event_id="iso-a", window="a", plot="P-ISO")
    assert res.status_code == 200
    res = _activate(env, event_id="iso-b", window="b", plot="P-ISO")
    assert res.status_code == 200


def test_manual_create_hard_safety_interlocks_over_http(env):
    # Settled closed window + override wanting open.
    _init_window(env)
    _settle(env)
    ovr = _activate(env, event_id="hs-ov").json()["override"]

    # Happy manual create (supersedes demand).
    res = _create(env, event_id="hs-man", window="a",
                  manual_override_id=ovr["override_id"])
    assert res.status_code == 200, res.text
    man = res.json()["operation"]
    assert man["manual"] is True
    assert man["override_id"] == ovr["override_id"]
    assert man["authorization_snapshot"]["manual_override"]["override_version"] == 1

    # Weather hard-safety interlock on a second scope.
    _init_window(env, window="b", event_id="hs-ib")
    ovr_b = _activate(env, event_id="hs-ovb", window="b").json()["override"]
    adverse = _weather_body(env.clock.now())
    adverse["hazard_state"] = "adverse"
    res = _create(env, event_id="hs-man-b", window="b",
                  manual_override_id=ovr_b["override_id"],
                  weather_safety=adverse)
    assert res.status_code == 422
    assert "hard safety not satisfied" in res.json()["detail"]
    assert "weather" in res.json()["detail"]

    # Unknown/uncertain position hard-safety interlock.
    res = env.client.post("/api/v1/vent-simulation/initialize",
                          json=_init_body(event_id="hs-iu", window="legacy",
                                          quality="uncertain"))
    assert res.status_code == 200, res.text
    # legacy lane is outside override coverage, so use a windowed scope
    # with a fresh plot instead:
    res = env.client.post("/api/v1/vent-simulation/initialize",
                          json=_init_body(event_id="hs-ip", window="a",
                                          plot="P-UNC", quality="uncertain"))
    assert res.status_code == 200, res.text
    env.clock.set(NOW + timedelta(seconds=AGE_OPEN))
    ovr_u = _activate(env, event_id="hs-ovu", window="a", plot="P-UNC",
                      duration_s=600.0).json()["override"]
    res = _create(env, event_id="hs-man-u", window="a", plot="P-UNC",
                  manual_override_id=ovr_u["override_id"],
                  weather_safety=_weather_body(env.clock.now(), plot="P-UNC"))
    assert res.status_code == 422
    assert "hard safety not satisfied" in res.json()["detail"]
    assert "trusted" in res.json()["detail"]


def test_release_between_create_and_start_refuses_start(env):
    _init_window(env)
    _settle(env)
    ovr = _activate(env, event_id="rc-ov").json()["override"]
    res = _create(env, event_id="rc-man", window="a",
                  manual_override_id=ovr["override_id"])
    assert res.status_code == 200, res.text
    op = res.json()["operation"]
    op_id = op["operation_id"]

    res = env.client.post(f"{OPS}/{op_id}/transitions", json={
        "event_id": "rc-ack", "farm": FARM,
        "plot": PLOT, "window": "a", "event_type": "acknowledge",
        "expected_version": 1, "simulation": True,
        "simulation_confirmed": True,
    })
    assert res.status_code == 200, res.text

    assert _release(env, ovr["override_id"]).status_code == 200

    now = env.clock.now()
    res = env.client.post(f"{OPS}/{op_id}/transitions", json={
        "event_id": "rc-start", "farm": FARM,
        "plot": PLOT, "window": "a", "event_type": "movement_start",
        "expected_version": 2,
        "air_t": _reading_body(30.5, "°C", now),
        "air_rh": _reading_body(70.0, "%RH", now),
        "outside_t": _reading_body(25.0, "°C", now),
        "outside_rh": _reading_body(55.0, "%RH", now),
        "weather_safety": _weather_body(now),
        "simulation": True, "simulation_confirmed": True,
    })
    assert res.status_code == 409, res.text
    assert "no new movement" in res.json()["detail"] or \
        "released" in res.json()["detail"]


# ---------------------------------------------------------------------------
# Isolation, read-only/rollback, restart + history, migration safety
# ---------------------------------------------------------------------------

def test_cross_scope_isolation_and_read_only_projections(env):
    _init_window(env)
    _settle(env)
    ovr = _activate(env, event_id="iso1").json()["override"]

    # Other plot never sees this override.
    res = env.client.get(OVR, params={"farm": FARM, "plot": "P-OTHER"})
    assert res.status_code == 200
    assert res.json()["overrides"] == []
    res = _get_override(env, ovr["override_id"], plot="P-OTHER")
    assert res.status_code == 404

    # Reads never mutate: version, status and event count stay identical
    # across repeated projections (no lazy rewrite on GET).
    with env.store._connect() as conn:
        before = conn.execute(
            "SELECT status, version FROM vent_overrides").fetchone()
        n_before = conn.execute(
            "SELECT COUNT(*) FROM vent_override_events").fetchone()[0]
    for _ in range(3):
        assert _get_override(env, ovr["override_id"]).status_code == 200
        assert env.client.get(OVR, params={"farm": FARM, "plot": PLOT}
                              ).status_code == 200
    with env.store._connect() as conn:
        after = conn.execute(
            "SELECT status, version FROM vent_overrides").fetchone()
        n_after = conn.execute(
            "SELECT COUNT(*) FROM vent_override_events").fetchone()[0]
    assert tuple(before) == tuple(after)
    assert n_before == n_after

    # Failed overlapping activation rolls back completely (no partial row).
    res = _activate(env, event_id="iso-fail", window="group")
    assert res.status_code == 409
    with env.store._connect() as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM vent_overrides").fetchone()[0] == 1
        assert conn.execute(
            "SELECT COUNT(*) FROM vent_override_events").fetchone()[0] == 1


def test_restart_recovery_and_history_preserved(env):
    _init_window(env)
    _settle(env)
    ovr = _activate(env, event_id="rs-1").json()["override"]
    assert _release(env, ovr["override_id"], event_id="rs-rel").status_code == 200

    # History: activation + release events preserved, version chain intact.
    with env.store._connect() as conn:
        events = conn.execute(
            """SELECT event_type, version FROM vent_override_events
               WHERE override_id=? ORDER BY version""",
            (ovr["override_id"],)).fetchall()
    assert [(e["event_type"], e["version"]) for e in events] == [
        ("activate", 1), ("release", 2)]

    # Restart: fresh store + service on the SAME database file.
    with env.store._connect() as conn:
        path = conn.execute("PRAGMA database_list").fetchone()[2]
    store2 = GreenhouseStore(path)
    sim2 = VentSimulation(store2)
    original = api_module.vent_sim
    api_module.vent_sim = sim2
    try:
        res = _get_override(env, ovr["override_id"])
        assert res.status_code == 200
        assert res.json()["status"] == "released"
        assert res.json()["override"]["version"] == 2
        # Events still present after restart.
        with store2._connect() as conn:
            n = conn.execute(
                "SELECT COUNT(*) FROM vent_override_events").fetchone()[0]
        assert n == 2
    finally:
        api_module.vent_sim = original


def test_migration_safety_with_override_tables(env):
    """Override tables are additive and never disturb the dual-window
    migration contract (v0 fixtures still migrate to user_version=2)."""
    import shutil
    from pathlib import Path
    fixtures = Path(__file__).resolve().parent / "fixtures"
    db = env.store.db_path
    # Reopen a COPY of the frozen v0 awaiting fixture alongside the API.
    dst = db.parent / "awaiting_copy.sqlite3"
    shutil.copy(fixtures / "vent_legacy_v1_awaiting.sqlite3", dst)
    store = GreenhouseStore(str(dst))    # migrates v0 → v2 on open
    with store._connect() as conn:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        assert version == 2
        # Override tables exist (additive) and are EMPTY — migration never
        # fabricates override history.
        n = conn.execute("SELECT COUNT(*) FROM vent_overrides").fetchone()[0]
        n_ev = conn.execute(
            "SELECT COUNT(*) FROM vent_override_events").fetchone()[0]
    assert (n, n_ev) == (0, 0)

    # Legacy blocked operations remain intact alongside override tables.
    sim = VentSimulation(store)
    with store._connect() as conn:
        pending, ids = sim._legacy_reconciliation_state(conn, "al_zahra", "a-7")
    assert pending is True and ids == ["vent-op-fy-c1"]


# ---------------------------------------------------------------------------
# CP04A-R2 — delayed HTTP retries (idempotency + expiry)
# ---------------------------------------------------------------------------

def test_delayed_http_retries_stay_idempotent_with_original_timestamps(env):
    """Identical activation/release HTTP requests retried later — after
    time passes, release, expiry or a service restart — stay
    idempotent: the ORIGINAL activation/expiry/release timestamps are
    preserved, no new records appear, and changed intent is a controlled
    409."""
    _init_window(env)
    _settle(env)  # clock at T = NOW + AGE_OPEN

    body = _activate_body(event_id="dly-1")
    res1 = env.client.post(OVR, json=body)
    assert res1.status_code == 200, res1.text
    b1 = res1.json()
    assert b1["status"] == "activated"
    first = b1["override"]
    assert first["duplicate"] is False
    orig_activated, orig_expires = first["activated_at"], first["expires_at"]

    # Delayed identical retry on a later wall clock.
    env.clock.advance(120)
    res2 = env.client.post(OVR, json=body)
    assert res2.status_code == 200, res2.text
    b2 = res2.json()
    assert b2["status"] == "duplicate"
    assert b2["override"]["duplicate"] is True
    assert b2["override"]["activated_at"] == orig_activated
    assert b2["override"]["expires_at"] == orig_expires
    assert b2["physical_vent_command"] is False
    assert b2["actuation_enabled"] is False

    # Release, then a DELAYED release retry: original released_at kept.
    rel_body = _release_body(event_id="dly-rel")
    r1 = env.client.post(f"{OVR}/{first['override_id']}/release",
                         json=rel_body)
    assert r1.status_code == 200, r1.text
    assert r1.json()["status"] == "released"
    orig_released = r1.json()["override"]["released_at"]
    env.clock.advance(60)
    r2 = env.client.post(f"{OVR}/{first['override_id']}/release",
                         json=rel_body)
    assert r2.status_code == 200, r2.text
    assert r2.json()["status"] == "duplicate"
    assert r2.json()["override"]["released_at"] == orig_released

    # Delayed activation retry AFTER release: the original record again.
    env.clock.advance(60)
    res3 = env.client.post(OVR, json=body)
    assert res3.status_code == 200, res3.text
    b3 = res3.json()
    assert b3["status"] == "duplicate"
    ov3 = b3["override"]
    assert ov3["status"] == "released"
    assert ov3["activated_at"] == orig_activated
    assert ov3["expires_at"] == orig_expires
    assert ov3["released_at"] == orig_released

    # Changed intent under the same event_id → controlled 409 rejection.
    changed = _activate_body(event_id="dly-1", reason="different reason")
    res4 = env.client.post(OVR, json=changed)
    assert res4.status_code == 409, res4.text
    assert "already recorded" in res4.json()["detail"]
    changed_rel = _release_body(event_id="dly-rel", operator="other")
    r4 = env.client.post(f"{OVR}/{first['override_id']}/release",
                         json=changed_rel)
    assert r4.status_code == 409, r4.text
    assert "already recorded" in r4.json()["detail"]

    # Restart: a fresh service instance over the same durable store
    # keeps the delayed retries idempotent.
    original_sim = api_module.vent_sim
    api_module.vent_sim = VentSimulation(env.store)
    try:
        res5 = env.client.post(OVR, json=body)
        assert res5.status_code == 200, res5.text
        assert res5.json()["status"] == "duplicate"
        assert res5.json()["override"]["activated_at"] == orig_activated
        r5 = env.client.post(f"{OVR}/{first['override_id']}/release",
                             json=rel_body)
        assert r5.status_code == 200, r5.text
        assert r5.json()["status"] == "duplicate"
        assert r5.json()["override"]["released_at"] == orig_released
    finally:
        api_module.vent_sim = original_sim

    # Expiry: a fresh activation retried after its expiry window →
    # duplicate with the derived 'expired' status (row never rewritten).
    env.clock.set(NOW + timedelta(seconds=AGE_OPEN + 240))
    act2 = _activate_body(event_id="dly-2", duration_s=60.0)
    res6 = env.client.post(OVR, json=act2)
    assert res6.status_code == 200, res6.text
    assert res6.json()["status"] == "activated"
    env.clock.advance(61)
    res7 = env.client.post(OVR, json=act2)
    assert res7.status_code == 200, res7.text
    b7 = res7.json()
    assert b7["status"] == "duplicate"
    assert b7["override"]["status"] == "expired"
    with env.store._connect() as conn:
        stored = conn.execute(
            "SELECT status FROM vent_overrides WHERE override_id=?",
            (b7["override"]["override_id"],)).fetchone()
    assert stored["status"] == "active"


def test_r3_release_unknown_and_foreign_scope_indistinguishable(env):
    oid = "vent-ovr-r3-http"
    unknown = _release(env, oid, event_id="r3-http-release")
    assert unknown.status_code == 404
    assert _activate(env, event_id="r3-http").status_code == 200
    for changes in ({"farm": "foreign"}, {"plot": "foreign"},
                    {"window": "b"}, {"window": "group"}):
        foreign = _release(env, oid, event_id="r3-http-release", **changes)
        assert foreign.status_code == 404
        assert foreign.json() == unknown.json()
    good = _release(env, oid, event_id="r3-http-release", expected_version=1,
                    farm=f" {FARM.upper()} ", plot=f" {PLOT.upper()} ", window=" A ")
    assert good.status_code == 200, good.text
    retry_foreign = _release(env, oid, event_id="r3-http-release",
                             expected_version=1, window="b")
    assert retry_foreign.status_code == 404
    assert retry_foreign.json() == unknown.json()


def test_r3_manual_create_foreign_matches_unknown_404(env):
    _init_window(env)
    _settle(env)
    oid = "vent-ovr-r3-http-foreign"
    unknown = _create(env, event_id="r3-http-missing", window="a", manual_override_id=oid)
    assert unknown.status_code == 404, unknown.text
    assert _activate(env, event_id="r3-http-foreign", plot="foreign-secret").status_code == 200
    foreign = _create(env, event_id="r3-http-foreign-create", window="a", manual_override_id=oid)
    assert foreign.status_code == 404
    assert foreign.json() == unknown.json()
    assert "foreign-secret" not in foreign.text
    oid2 = "vent-ovr-r3-http-window"
    unknown_window = _create(env, event_id="r3-http-missing-window", window="a", manual_override_id=oid2)
    assert unknown_window.status_code == 404
    assert _activate(env, event_id="r3-http-window", window="b").status_code == 200
    foreign_window = _create(env, event_id="r3-http-foreign-window", window="a", manual_override_id=oid2)
    assert foreign_window.status_code == 404
    assert foreign_window.json() == unknown_window.json()


@pytest.mark.parametrize("field,value", [
    ("simulation", 1), ("simulation", "true"), ("simulation", 1.0),
    ("simulation_confirmed", 1), ("simulation_confirmed", "true"),
    ("duration_s", True), ("duration_s", "600"), ("duration_s", 10**400),
])
def test_r3_activation_rejects_raw_coercions(env, field, value):
    response = _activate(env, **{field: value})
    assert response.status_code == 422, response.text


@pytest.mark.parametrize("number", ["NaN", "Infinity", "-Infinity", "1e400"])
def test_r3_activation_rejects_raw_nonfinite(env, number):
    import json
    body = _activate_body()
    body.pop("duration_s")
    raw = json.dumps(body)[:-1] + ', "duration_s": ' + number + '}'
    response = env.client.post(OVR, content=raw, headers={"content-type": "application/json"})
    assert response.status_code == 422, response.text


@pytest.mark.parametrize("field,value", [
    ("simulation", 1), ("simulation", "true"), ("simulation", 1.0),
    ("simulation_confirmed", 1), ("simulation_confirmed", "true"),
    ("expected_version", True), ("expected_version", 1.0),
    ("expected_version", 1.5), ("expected_version", "1"),
    ("expected_version", 0), ("expected_version", -1),
])
def test_r3_release_rejects_raw_coercions(env, field, value):
    response = _release(env, "vent-ovr-missing", **{field: value})
    assert response.status_code == 422, response.text


@pytest.mark.parametrize("field", ["farm", "plot", "window", "expected_version"])
def test_r3_release_requires_scope_and_version(env, field):
    body = _release_body()
    del body[field]
    response = env.client.post(f"{OVR}/vent-ovr-missing/release", json=body)
    assert response.status_code == 422


def test_r3_release_rejects_null_version(env):
    assert _release(env, "vent-ovr-missing", expected_version=None).status_code == 422


def test_r3_http_replays_legacy_release_without_version(env):
    import json
    from services.vent_simulation import _fingerprint

    oid = _activate(env, event_id="r3-http-legacy").json()["override"]["override_id"]
    first = _release(env, oid, event_id="r3-http-legacy-release")
    assert first.status_code == 200
    with env.store._connect() as conn:
        payload = json.loads(conn.execute(
            "SELECT payload FROM vent_override_events WHERE event_id=?",
            ("r3-http-legacy-release",)).fetchone()[0])
        for key in ("farm", "plot", "scope"):
            assert key in payload["request"]
            payload["request"].pop(key)
        payload["request"]["expected_version"] = None
        payload["fingerprint"] = _fingerprint(payload["request"])
        legacy = json.dumps(payload, sort_keys=True, ensure_ascii=False, allow_nan=False)
        conn.execute("UPDATE vent_override_events SET payload=? WHERE event_id=?",
                     (legacy, "r3-http-legacy-release"))
        conn.commit()
    env.clock.advance(700)
    retry = _release(env, oid, event_id="r3-http-legacy-release", expected_version=1)
    assert retry.status_code == 200, retry.text
    assert retry.json()["override"]["duplicate"] is True
    assert retry.json()["override"]["released_at"] == first.json()["override"]["released_at"]
    assert _release(env, oid, event_id="r3-http-legacy-release", expected_version=2).status_code == 409
    with env.store._connect() as conn:
        assert conn.execute("SELECT payload FROM vent_override_events WHERE event_id=?",
                            ("r3-http-legacy-release",)).fetchone()[0] == legacy
