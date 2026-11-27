"""CP03C-B independent review corrections — B-R1, B-R2, B-R3.

Every test in this module reproduces a confirmed review finding against the
CP03C-B completion checkpoint (`f785ec5`) first: the assertions describe the
CORRECTED behaviour, so they fail on the unfixed code and pin the fix after.

  B-R1  Operation projection and API consistency
        - windowless reads of windowed (A/B) operations must be rejected
          with the SAME controlled 404 as unknown operations (the documented
          explicit-window requirement), never projected through the legacy
          resource key;
        - legacy operation reads and single-snapshot reads stay unchanged.

  B-R2  Group state and safety
        - no eligible group movement while either window is untrusted or
          any group operation is unresolved (simultaneous active operations
          must not lose the active-operation interlock);
        - untrusted is not failed: normal in-flight movement is uncertainty,
          only an actual failure (unknown position after failure) is
          partial_failure; uninitialized, divergent and uncertain stay
          distinguishable via group_status;
        - contradictory internal position-trust projections are rejected;
        - blocked legacy reconciliation is visible on every projection and
          never mistaken for resolved dual-window state.

  B-R3  Migration concurrency
        - schema-version verification happens inside the migration
          transaction, rechecked after the database write lock is held;
        - concurrent store initialization never reseeds already-migrated
          or newly created operations;
        - unsupported future schema versions are rejected safely before
          any DDL runs.
"""

from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

import api.app as api_module
from fastapi.testclient import TestClient

from services.persistence import GreenhouseStore, PersistenceError
from services.vent_contracts import vent_resource_key
from services.vent_controller import (
    _validate_reported_projection,
    evaluate_vent_decision,
)
from test_m3_e_vent_api_integration import (
    _install_clock, _reading_body, _weather_body,
    _evaluate, _transition,
)
from test_m3_e_vent_controller import _decide, _history, _hot, _mk_read, NOW as C_NOW
from test_m3_e_vent_dual_window import (
    FARM, PLOT, NOW, AGE_OPEN,
    _setup, _fixture, _init, _create, _tr, _start_evidence,
    _http_init, _http_create, _http_get_state,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures"
TERMINAL = ("confirmed", "expired", "failed", "cancelled")


# ---------------------------------------------------------------------------
# B-R1 — operation projection and API consistency
# ---------------------------------------------------------------------------

def test_b_r1_windowless_read_of_windowed_operation_rejected():
    """A/B operation reads require the explicit window (documented 404)."""
    store, sim = _setup()
    _init(sim, window="a", event_id="ia")
    _init(sim, window="b", event_id="ib")
    t = NOW + timedelta(seconds=AGE_OPEN)
    op = _create(sim, t, window="a", event_id="r1-create")
    op_id = op["operation_id"]
    _tr(sim, op_id, "r1-ack", "acknowledge", 1, window="a", now=t)

    # Defect (B-R1): the windowless read used to SUCCEED and project the
    # operation through the LEGACY resource key (an uninitialized lane),
    # silently misreporting the owning window's position trust.
    assert sim.project_operation(op_id, farm=FARM, plot=PLOT, now=t) is None
    # Wrong explicit window: identical controlled rejection.
    assert sim.project_operation(op_id, farm=FARM, plot=PLOT,
                                 window="b", now=t) is None
    assert sim.project_operation(op_id, farm=FARM, plot=PLOT,
                                 window="legacy", now=t) is None
    # Correct explicit window: the operation's OWN lane projects honestly.
    view = sim.project_operation(op_id, farm=FARM, plot=PLOT,
                                 window="a", now=t)
    assert view is not None
    assert view["window"] == "a"
    assert view["persisted_status"] == "acknowledged"
    # Window A is initialized and idle-known: trusted — the legacy key's
    # uninitialized projection could never produce this.
    assert view["position_trusted"] is True


def test_b_r1_legacy_operation_reads_remain_windowless_compatible(tmp_path):
    """Legacy (window-less) operations keep their windowless read path."""
    store, sim = _fixture("vent_legacy_v1_awaiting.sqlite3", tmp_path)
    view = sim.project_operation("vent-op-fy-c1", farm=FARM, plot=PLOT, now=NOW)
    assert view is not None
    assert view["window"] is None
    assert view["persisted_status"] == "awaiting_ack"
    # Explicit legacy targeting is equally valid.
    view2 = sim.project_operation("vent-op-fy-c1", farm=FARM, plot=PLOT,
                                  window="legacy", now=NOW)
    assert view2 is not None and view2["window"] is None
    # But a physical window may never claim the legacy operation.
    assert sim.project_operation("vent-op-fy-c1", farm=FARM, plot=PLOT,
                                 window="a", now=NOW) is None


def test_b_r1_http_unknown_and_window_mismatch_share_one_404(monkeypatch, tmp_path):
    clock = _install_clock(monkeypatch)
    store = GreenhouseStore(str(tmp_path / "r1.sqlite3"))
    from services.vent_simulation import VentSimulation
    sim = VentSimulation(store)
    monkeypatch.setattr(api_module, "store", store)
    monkeypatch.setattr(api_module, "vent_sim", sim)
    client = TestClient(api_module.app)
    env = SimpleNamespace(client=client, clock=clock, store=store, sim=sim)

    _http_init(env, window="a", event_id="ia")
    _http_init(env, window="b", event_id="ib")
    env.clock.advance(AGE_OPEN)
    op = _http_create(env, now=env.clock.now(), window="a", event_id="c1")
    assert op.status_code == 200, op.text
    op_id = op.json()["operation"]["operation_id"]

    # For the SAME requested id, a missing window, a wrong window and a
    # genuinely unknown operation are indistinguishable: one controlled
    # detail that only echoes the requested id (no existence/window leak).
    expected = f"unknown vent simulation operation {op_id!r}"
    no_window = client.get(f"/api/v1/vent-simulation/operations/{op_id}",
                           params={"farm": FARM, "plot": PLOT})
    assert no_window.status_code == 404
    assert no_window.json()["detail"] == expected
    wrong = client.get(f"/api/v1/vent-simulation/operations/{op_id}",
                       params={"farm": FARM, "plot": PLOT, "window": "b"})
    assert wrong.status_code == 404
    assert wrong.json()["detail"] == expected
    unknown = client.get("/api/v1/vent-simulation/operations/does-not-exist",
                         params={"farm": FARM, "plot": PLOT})
    assert unknown.status_code == 404
    assert unknown.json()["detail"] == (
        "unknown vent simulation operation 'does-not-exist'")
    ok = client.get(f"/api/v1/vent-simulation/operations/{op_id}",
                    params={"farm": FARM, "plot": PLOT, "window": "a"})
    assert ok.status_code == 200, ok.text
    assert ok.json()["operation"]["window"] == "a"


# ---------------------------------------------------------------------------
# B-R2 — group state and safety
# ---------------------------------------------------------------------------

def _drive_both_windows_to_result_pending(sim, t):
    """Both windows: create -> acknowledge -> start -> result_pending."""
    ids = {}
    for w in ("a", "b"):
        op = _create(sim, t, window=w, event_id=f"sim-{w}-create")
        op_id = op["operation_id"]
        ids[w] = op_id
        _tr(sim, op_id, f"sim-{w}-ack", "acknowledge", 1, window=w, now=t)
        _tr(sim, op_id, f"sim-{w}-start", "movement_start", 2, window=w, now=t,
            **_start_evidence(t))
        _tr(sim, op_id, f"sim-{w}-rp", "result_pending", 3, window=w, now=t)
    return ids


def test_b_r2_simultaneous_movement_group_evaluation_never_eligible():
    """Simultaneous active operations must not lose the group interlock."""
    store, sim = _setup()
    _init(sim, window="a", event_id="ia")
    _init(sim, window="b", event_id="ib")
    t = NOW + timedelta(seconds=AGE_OPEN)
    _drive_both_windows_to_result_pending(sim, t)

    # Past min-transition/anti-chatter (150s >= 120s) but well inside the
    # 300s result deadline: neither window is overdue, both are unresolved.
    t_eval = t + timedelta(seconds=150)
    report = sim.project_state(FARM, PLOT, now=t_eval)
    assert report["group"] is True
    assert len(report["active_operations"]) == 2  # one per window
    # Normal in-flight movement is UNCERTAINTY, not failure.
    assert report["partial_failure"] is False
    assert report["uncertainty"] is True
    assert report["group_status"] == "uncertain"
    assert report["position_trusted"] is False

    projection = sim.controller_input_projection(FARM, PLOT, now=t_eval)
    decision = evaluate_vent_decision(
        crop="tomato", stage="vegetative",
        local_dt=t_eval.astimezone(timezone.utc),
        environment="greenhouse",
        air_t=_mk_read(30.5, "°C", now=t_eval),
        air_rh=_mk_read(70.0, "%RH", now=t_eval),
        outside_t=_mk_read(25.0, "°C", now=t_eval),
        outside_rh=_mk_read(55.0, "%RH", now=t_eval),
        reported_state=projection,
        weather_safety={
            "hazard_state": "clear", "quality": "ok",
            "timestamp": t_eval.isoformat(), "provenance": "synthetic_fixture",
            "scope": {"farm": FARM, "plot": PLOT},
            "wind_speed_m_s": 2.0, "rain_mm": 0.0,
        },
        farm=FARM, plot=PLOT, reference_now=t_eval,
    )
    # The group must NEVER recommend eligible movement while both windows
    # have unresolved operations (and neither position is trusted).
    assert decision["status"] not in ("recommend_open", "recommend_close")
    assert decision["safe_to_move"] is False


def test_b_r2_untrusted_projection_never_recommends_movement():
    """An explicit position_trusted=False blocks positive movement even when
    state/quality look clean and no active command is present."""
    proj = _history("closed", age_s=1200)
    proj["position_trusted"] = False
    proj["active_command"] = None
    proj["active_operations"] = []
    proj["awaiting_reconciliation"] = False
    proj["active_command_stale"] = False
    decision = _hot(reported_state=proj)
    assert decision["status"] != "recommend_open"
    assert decision["safe_to_move"] is False


def test_b_r2_contradictory_position_trust_projection_rejected():
    """A projection claiming trust while carrying an in-flight command is
    internally contradictory and must be rejected, not merely side-gated."""
    ts = C_NOW.isoformat()
    projection, block = _validate_reported_projection(
        {
            "reported_state": "closed",
            "reported_quality": "ok",
            "last_transition_at": ts,
            "initialization_confirmed": True,
            "position_trusted": True,
            "active_command": {"command_id": "op-x", "event_id": "e",
                               "version": 1},
        },
        C_NOW,
    )
    assert projection is None
    assert block["blocked"] is True
    assert "contradictory" in block["reason"]

    # Trust claimed over an unknown position is contradictory as well.
    projection, block = _validate_reported_projection(
        {
            "reported_state": "unknown",
            "reported_quality": "ok",
            "last_transition_at": ts,
            "initialization_confirmed": True,
            "position_trusted": True,
        },
        C_NOW,
    )
    assert projection is None
    assert block["blocked"] is True
    assert "contradictory" in block["reason"]


def test_b_r2_normal_movement_is_not_failure_but_failure_stays_visible():
    """Untrusted != failed: in-flight windows are uncertainty; an actual
    post-movement failure still flags partial_failure."""
    store, sim = _setup()
    _init(sim, window="a", event_id="ia")
    _init(sim, window="b", event_id="ib")
    t = NOW + timedelta(seconds=AGE_OPEN)
    _drive_both_windows_to_result_pending(sim, t)
    g = sim.project_state(FARM, PLOT, now=t + timedelta(seconds=10))
    assert g["partial_failure"] is False      # normal movement
    assert g["uncertainty"] is True
    assert g["group_status"] == "uncertain"

    # A: honest confirmation; B: post-movement failure -> actual failure.
    op_a, op_b = None, None
    with sim.store._lock, sim.store._connect() as conn:
        rows = conn.execute(
            "SELECT operation_id, resource_key FROM vent_simulation_operations "
            "WHERE status NOT IN (?,?,?,?)", TERMINAL).fetchall()
    by_window = {}
    for r in rows:
        scope = r["resource_key"].split(":")[-1]
        import json as _json
        parts = _json.loads(scope)
        by_window[parts[2]] = r["operation_id"]
    op_a, op_b = by_window["a"], by_window["b"]
    _tr(sim, op_a, "cf-a", "confirm", 4, window="a", now=t,
        reported_state="open", reported_quality="ok",
        evidence_timestamp=t.isoformat(), provenance="synthetic_fixture")
    _tr(sim, op_b, "fl-b", "fail", 4, window="b", now=t, reason="lost result")
    g2 = sim.project_state(FARM, PLOT, now=t)
    assert g2["windows"]["a"]["position_trusted"] is True
    assert g2["windows"]["b"]["reported_state"] == "unknown"
    assert g2["partial_failure"] is True      # actual failure visible
    assert g2["partial_success"] is True
    assert g2["group_status"] == "partial"
    assert g2["position_trusted"] is False


def test_b_r2_legacy_reconciliation_visible_and_never_resolved(tmp_path):
    """Blocked legacy reconciliation is exposed on legacy, windowed and
    group projections and disappears only after honest reconciliation."""
    store, sim = _fixture("vent_legacy_v1_awaiting.sqlite3", tmp_path)

    legacy = sim.project_state(FARM, PLOT, now=NOW)
    assert legacy["legacy_reconciliation_pending"] is True
    assert legacy["legacy_blocked_operations"] == ["vent-op-fy-c1"]
    # Legacy lane is NOT dual-window state: no group/window keys appear.
    assert "group" not in legacy and "windows" not in legacy

    # Dual-window state on the same database: the group must show the
    # blocked legacy operation so a consistent A/B pair is never mistaken
    # for a fully resolved database.
    _init(sim, window="a", event_id="ia")
    _init(sim, window="b", event_id="ib")
    group = sim.project_state(FARM, PLOT, now=NOW)
    assert group["group"] is True
    assert group["legacy_reconciliation_pending"] is True
    assert "vent-op-fy-c1" in group["legacy_blocked_operations"]
    # Windowed lane reads carry the same database-level visibility.
    win_a = sim.project_state(FARM, PLOT, window="a", now=NOW)
    assert win_a["legacy_reconciliation_pending"] is True

    # Honest terminal reconciliation clears PENDING (the ledger row stays
    # as historical record; the operation is no longer awaiting anything).
    _tr(sim, "vent-op-fy-c1", "rec", "fail", 1, window=None, now=NOW,
        reason="explicit legacy reconciliation")
    legacy_after = sim.project_state(FARM, PLOT, now=NOW)
    assert legacy_after["legacy_reconciliation_pending"] is False
    assert legacy_after["legacy_blocked_operations"] == []
    group_after = sim.project_state(FARM, PLOT, now=NOW)
    assert group_after["legacy_reconciliation_pending"] is False


def test_b_r2_simultaneous_window_movement_over_http(monkeypatch, tmp_path):
    """End-to-end: both windows in flight at once — the group read shows
    both operations, no failure conflation, and evaluate stays ineligible."""
    clock = _install_clock(monkeypatch)
    store = GreenhouseStore(str(tmp_path / "sim.sqlite3"))
    from services.vent_simulation import VentSimulation
    sim = VentSimulation(store)
    monkeypatch.setattr(api_module, "store", store)
    monkeypatch.setattr(api_module, "vent_sim", sim)
    client = TestClient(api_module.app)
    env = SimpleNamespace(client=client, clock=clock, store=store, sim=sim)

    _http_init(env, window="a", event_id="ia")
    _http_init(env, window="b", event_id="ib")
    env.clock.advance(AGE_OPEN)
    now = env.clock.now()
    op_ids = {}
    for w in ("a", "b"):
        res = _http_create(env, now=now, window=w, event_id=f"hc-{w}")
        assert res.status_code == 200, res.text
        op_ids[w] = res.json()["operation"]["operation_id"]
        assert _transition(env, op_ids[w], f"ack-{w}", "acknowledge", 1,
                           window=w).status_code == 200
        res = _transition(env, op_ids[w], f"start-{w}", "movement_start", 2,
                          window=w,
                          air_t=_reading_body(30.5, "°C", now),
                          air_rh=_reading_body(70.0, "%RH", now),
                          outside_t=_reading_body(25.0, "°C", now),
                          outside_rh=_reading_body(55.0, "%RH", now),
                          weather_safety=_weather_body(now))
        assert res.status_code == 200, res.text
        assert _transition(env, op_ids[w], f"rp-{w}", "result_pending", 3,
                           window=w).status_code == 200

    env.clock.advance(150)
    group = _http_get_state(env)["state"]
    assert group["group"] is True
    assert len(group["active_operations"]) == 2
    assert group["partial_failure"] is False
    assert group["uncertainty"] is True
    assert group["position_trusted"] is False

    res = _evaluate(env)
    assert res.status_code == 200, res.text
    decision = res.json()["decision"]
    assert decision["status"] not in ("recommend_open", "recommend_close")
    assert decision["safe_to_move"] is False


# ---------------------------------------------------------------------------
# B-R3 — migration concurrency
# ---------------------------------------------------------------------------

def test_b_r3_future_schema_version_rejected_before_any_ddl(tmp_path):
    """A database from a NEWER schema must be refused, not silently
    treated as already migrated, and must not be modified at all."""
    db = tmp_path / "future.sqlite3"
    _copy_fixture("vent_legacy_v1_moving.sqlite3", db)
    with sqlite3.connect(str(db)) as conn:
        conn.execute("PRAGMA user_version=3")
        conn.commit()
        before_tables = {
            r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")
        }
        before_ops = conn.execute(
            "SELECT COUNT(*) FROM vent_simulation_operations").fetchone()[0]

    with pytest.raises(PersistenceError, match="unsupported vent schema version"):
        GreenhouseStore(str(db))

    with sqlite3.connect(str(db)) as conn:
        assert int(conn.execute("PRAGMA user_version").fetchone()[0]) == 3
        after_tables = {
            r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")
        }
        after_ops = conn.execute(
            "SELECT COUNT(*) FROM vent_simulation_operations").fetchone()[0]
        # No migration ledger was created: rejection happened before DDL.
        assert after_tables == before_tables
        assert "vent_legacy_reconciliation" not in after_tables
        assert after_ops == before_ops


def test_b_r3_migration_recheck_inside_txn_no_reseed_of_new_operations(tmp_path):
    """Deterministic loser race: another store migrates (and a new
    operation is created) between this connection's version read and its
    write lock — the migration transaction must recheck and skip."""
    db = tmp_path / "race.sqlite3"
    _copy_fixture("vent_legacy_v1_awaiting.sqlite3", db)

    loser = GreenhouseStore.__new__(GreenhouseStore)  # bypass __init__
    seed_calls = []
    real_seed = GreenhouseStore._seed_legacy_reconciliation

    def spy_seed(conn):
        seed_calls.append(1)
        return real_seed(loser, conn)

    loser._seed_legacy_reconciliation = spy_seed

    winner_state = {"migrated": None}

    def win_race():
        # Winner: full store open (migrates), then a NEW windowed operation
        # is created after the migration — must never be reseeded.
        winner = GreenhouseStore(str(db))
        winner_state["migrated"] = True
        with sqlite3.connect(str(db)) as conn:
            conn.execute(
                """INSERT INTO vent_simulation_operations
                   (operation_id, resource_key, farm, plot, status, version,
                    desired_state, previous_reported_state,
                    created_by_event_id, created_at, payload)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                ("op-created-after-migration",
                 vent_resource_key(FARM, PLOT, "a"), FARM, PLOT,
                 "awaiting_ack", 1, "open", "closed",
                 "evt-after", NOW.isoformat(), "{}"),
            )
            conn.commit()

    class RacingConn:
        """Delegates to a real connection; fires the winner exactly once,
        after the loser's stale outside version read, before its BEGIN."""

        def __init__(self, conn, on_begin):
            self._conn = conn
            self._on_begin = on_begin
            self._fired = False

        def execute(self, sql, *args):
            if (not self._fired
                    and sql.strip().upper().startswith("BEGIN IMMEDIATE")):
                self._fired = True
                self._on_begin()
            return self._conn.execute(sql, *args)

        @property
        def in_transaction(self):
            return self._conn.in_transaction

        def commit(self):
            return self._conn.commit()

    raw = sqlite3.connect(str(db))
    raw.row_factory = sqlite3.Row
    try:
        result = loser._migrate_vent_dual_window(RacingConn(raw, win_race))
    finally:
        raw.close()

    assert winner_state["migrated"] is True
    # The loser must NOT have migrated again nor reseeded anything.
    assert seed_calls == []
    assert result["migrated"] is False
    with sqlite3.connect(str(db)) as conn:
        assert int(conn.execute("PRAGMA user_version").fetchone()[0]) == 2
        ledger = {r[0] for r in conn.execute(
            "SELECT operation_id FROM vent_legacy_reconciliation")}
    # Only the genuine pre-migration blocked operation is in the ledger —
    # neither reseeded duplicates nor the newly created operation.
    assert ledger == {"vent-op-fy-c1"}
    assert "op-created-after-migration" not in ledger


def test_b_r3_concurrent_store_initialization_is_safe_and_preserves_history(tmp_path):
    """Real thread race: several stores open the same legacy database at
    once; history, fingerprints and pump/irrigation records survive, the
    ledger holds exactly the pre-migration blocked set, and later opens
    never reseed newly created operations."""
    db = tmp_path / "concurrent.sqlite3"
    _copy_fixture("vent_legacy_v1_moving.sqlite3", db)

    pristine = sqlite3.connect(str(FIXTURES / "vent_legacy_v1_moving.sqlite3"))
    pristine_op = pristine.execute(
        "SELECT payload FROM vent_simulation_operations WHERE operation_id='vent-op-fx-c1'"
    ).fetchone()[0]
    pristine_pump_tables = sorted(
        r[0] for r in pristine.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'pump%'"))
    pristine.close()

    n = 4
    barrier = threading.Barrier(n)
    errors = []

    def open_store():
        try:
            barrier.wait(timeout=10)
            GreenhouseStore(str(db))
        except Exception as exc:  # pragma: no cover - failure reporting
            errors.append(exc)

    threads = [threading.Thread(target=open_store) for _ in range(n)]
    for th in threads:
        th.start()
    for th in threads:
        th.join(timeout=30)
    assert errors == []

    with sqlite3.connect(str(db)) as conn:
        assert int(conn.execute("PRAGMA user_version").fetchone()[0]) == 2
        ledger = {r[0] for r in conn.execute(
            "SELECT operation_id FROM vent_legacy_reconciliation")}
        payload = conn.execute(
            "SELECT payload FROM vent_simulation_operations WHERE operation_id='vent-op-fx-c1'"
        ).fetchone()[0]
        pump_tables = sorted(
            r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'pump%'"))
        # A NEW operation created after the settled migration...
        conn.execute(
            """INSERT INTO vent_simulation_operations
               (operation_id, resource_key, farm, plot, status, version,
                desired_state, previous_reported_state,
                created_by_event_id, created_at, payload)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            ("op-late", vent_resource_key(FARM, PLOT, "b"), FARM, PLOT,
             "awaiting_ack", 1, "closed", "open",
             "evt-late", NOW.isoformat(), "{}"),
        )
        conn.commit()

    # Exactly the fixture's pre-migration non-terminal operation — nothing
    # reseeded, nothing duplicated, the late operation never added.
    assert ledger == {"vent-op-fx-c3"}
    # Historical payload byte-identical; pump tables untouched.
    assert payload == pristine_op
    assert pump_tables == pristine_pump_tables

    # A further store open (restart) must not reseed the late operation.
    GreenhouseStore(str(db))
    with sqlite3.connect(str(db)) as conn:
        ledger2 = {r[0] for r in conn.execute(
            "SELECT operation_id FROM vent_legacy_reconciliation")}
    assert ledger2 == {"vent-op-fx-c3"}


def _copy_fixture(name, dest: Path):
    import shutil
    shutil.copy(FIXTURES / name, dest)
