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
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
from services.persistence import GreenhouseStore, PersistenceError
from services.vent_simulation import VentSimulationError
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


AUTHORIZED_F04_ADDITIVE_PUMP_TABLES = frozenset({
    "pump_measurement_provenance",
    "pump_stop_admissions",
    "pump_stop_authorizations",
    "pump_stop_command_bindings",
    "pump_stop_publication_admissions",
    "pump_stop_publication_consumptions",
    "pump_stop_publication_intents",
    "pump_stop_receipt_provenance",
})


def _snapshot_pump_tables_and_rows(conn):
    tables = sorted(
        r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'pump%'"))
    rows = {
        tbl: conn.execute(f'SELECT * FROM "{tbl}"').fetchall()
        for tbl in tables
    }
    return tables, rows


def _assert_pump_tables_and_history_conserved(
    conn, pristine_pump_tables, pristine_pump_rows
):
    """Exact D55 M3-E additive-schema & history conservation predicate
    (``F04_D55_M3E_ADDITIVE_SCHEMA_AMENDMENT_01``)."""
    actual_tables = sorted(
        r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'pump%'"))
    pristine_set = set(pristine_pump_tables)
    actual_set = set(actual_tables)
    expected_set = pristine_set | AUTHORIZED_F04_ADDITIVE_PUMP_TABLES

    missing_original = pristine_set - actual_set
    assert not missing_original, (
        f"original fixture pump tables missing: {sorted(missing_original)}")
    unknown_tables = actual_set - expected_set
    assert not unknown_tables, (
        f"unexpected pump tables present: {sorted(unknown_tables)}")
    assert actual_set == expected_set, (
        f"pump table population {sorted(actual_set)} != expected "
        f"{sorted(expected_set)}")

    for tbl in sorted(AUTHORIZED_F04_ADDITIVE_PUMP_TABLES - pristine_set):
        cnt = conn.execute(f'SELECT COUNT(*) FROM "{tbl}"').fetchone()[0]
        assert cnt == 0, (
            f"newly initialized additive table {tbl!r} has {cnt} rows; expected 0")

    for tbl in pristine_pump_tables:
        actual_rows = conn.execute(f'SELECT * FROM "{tbl}"').fetchall()
        assert actual_rows == pristine_pump_rows[tbl], (
            f"original pump table {tbl!r} contents changed: "
            f"{len(actual_rows)} vs {len(pristine_pump_rows[tbl])} rows")


def test_b_r3_concurrent_store_initialization_is_safe_and_preserves_history(tmp_path):
    """Real thread race: several stores open the same legacy database at
    once; history, fingerprints and pump/irrigation records survive, the
    ledger holds exactly the pre-migration blocked set, and later opens
    never reseed newly created operations."""
    db = tmp_path / "concurrent.sqlite3"
    _copy_fixture("vent_legacy_v1_moving.sqlite3", db)

    pristine_copy = tmp_path / "pristine-vent_legacy_v1_moving.sqlite3"
    _copy_fixture("vent_legacy_v1_moving.sqlite3", pristine_copy)
    pristine = sqlite3.connect(str(pristine_copy))
    pristine_op = pristine.execute(
        "SELECT payload FROM vent_simulation_operations WHERE operation_id='vent-op-fx-c1'"
    ).fetchone()[0]
    pristine_pump_tables, pristine_pump_rows = _snapshot_pump_tables_and_rows(pristine)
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
        assert not th.is_alive(), "store initialization thread failed to terminate"
    assert errors == []

    with sqlite3.connect(str(db)) as conn:
        assert int(conn.execute("PRAGMA user_version").fetchone()[0]) == 2
        ledger = {r[0] for r in conn.execute(
            "SELECT operation_id FROM vent_legacy_reconciliation")}
        payload = conn.execute(
            "SELECT payload FROM vent_simulation_operations WHERE operation_id='vent-op-fx-c1'"
        ).fetchone()[0]
        _assert_pump_tables_and_history_conserved(
            conn, pristine_pump_tables, pristine_pump_rows)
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
    # Historical payload byte-identical.
    assert payload == pristine_op

    # A further store open (restart) must not reseed the late operation
    # and must preserve the exact pump-table population and history.
    GreenhouseStore(str(db))
    with sqlite3.connect(str(db)) as conn:
        assert int(conn.execute("PRAGMA user_version").fetchone()[0]) == 2
        ledger2 = {r[0] for r in conn.execute(
            "SELECT operation_id FROM vent_legacy_reconciliation")}
        payload2 = conn.execute(
            "SELECT payload FROM vent_simulation_operations WHERE operation_id='vent-op-fx-c1'"
        ).fetchone()[0]
        _assert_pump_tables_and_history_conserved(
            conn, pristine_pump_tables, pristine_pump_rows)
    assert ledger2 == {"vent-op-fx-c3"}
    assert payload2 == pristine_op


def test_b_r3_d55_negative_discriminator_rejects_unexpected_pump_table_or_lost_history(
    tmp_path,
):
    """Narrow causal controls: unexpected pump tables, lost original pump rows,
    or non-empty newly initialized additive tables must all fail closed."""
    pristine_copy = tmp_path / "pristine.sqlite3"
    _copy_fixture("vent_legacy_v1_moving.sqlite3", pristine_copy)
    with sqlite3.connect(str(pristine_copy)) as pconn:
        pristine_pump_tables, pristine_pump_rows = _snapshot_pump_tables_and_rows(pconn)

    # 1. Unexpected extra pump table is rejected.
    db_extra = tmp_path / "extra.sqlite3"
    _copy_fixture("vent_legacy_v1_moving.sqlite3", db_extra)
    GreenhouseStore(str(db_extra))
    with sqlite3.connect(str(db_extra)) as conn:
        _assert_pump_tables_and_history_conserved(
            conn, pristine_pump_tables, pristine_pump_rows)
        conn.execute("CREATE TABLE pump_unauthorized_extra (id INTEGER PRIMARY KEY)")
        conn.commit()
        with pytest.raises(AssertionError, match="unexpected pump tables"):
            _assert_pump_tables_and_history_conserved(
                conn, pristine_pump_tables, pristine_pump_rows)

    # 2. Lost or altered historical pump row is rejected.
    db_lost = tmp_path / "lost.sqlite3"
    _copy_fixture("vent_legacy_v1_moving.sqlite3", db_lost)
    GreenhouseStore(str(db_lost))
    with sqlite3.connect(str(db_lost)) as conn:
        conn.execute("DELETE FROM pump_simulation_events")
        conn.commit()
        with pytest.raises(AssertionError, match="contents changed"):
            _assert_pump_tables_and_history_conserved(
                conn, pristine_pump_tables, pristine_pump_rows)

    # 3. Non-empty newly initialized additive table is rejected.
    db_nonempty = tmp_path / "nonempty.sqlite3"
    _copy_fixture("vent_legacy_v1_moving.sqlite3", db_nonempty)
    GreenhouseStore(str(db_nonempty))
    with sqlite3.connect(str(db_nonempty)) as conn:
        cols = [r[1] for r in conn.execute(
            "PRAGMA table_info(pump_stop_admissions)").fetchall()]
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute(
            f"INSERT INTO pump_stop_admissions ({','.join(cols)}) VALUES (?,?)",
            ("auth-stray", "digest-stray"),
        )
        conn.commit()
        with pytest.raises(AssertionError, match="expected 0"):
            _assert_pump_tables_and_history_conserved(
                conn, pristine_pump_tables, pristine_pump_rows)


def _copy_fixture(name, dest: Path):
    import shutil
    shutil.copy(FIXTURES / name, dest)


# ---------------------------------------------------------------------------
# Narrow final closure (review round 2): scope isolation, trust-output
# consistency, structural migration identity — reproduced against aed36a1.
# ---------------------------------------------------------------------------

def test_c1_legacy_reconciliation_visibility_is_scope_isolated(tmp_path):
    """Public legacy-reconciliation visibility is restricted to the exact
    normalized farm/plot scope; a foreign scope never receives another
    scope's operation ids, while honest same-scope pending stays visible."""
    store, sim = _fixture("vent_legacy_v1_awaiting.sqlite3", tmp_path)

    # Honest same-scope visibility preserved (both shapes).
    same = sim.project_state(FARM, PLOT, now=NOW)
    assert same["legacy_reconciliation_pending"] is True
    assert same["legacy_blocked_operations"] == ["vent-op-fy-c1"]
    same_group_or_lane = sim.project_state(FARM, PLOT, window="legacy", now=NOW)
    assert same_group_or_lane["legacy_reconciliation_pending"] is True

    # A different FARM never receives this scope's operation ids.
    other_farm = sim.project_state("other_farm", PLOT, now=NOW)
    assert other_farm["legacy_reconciliation_pending"] is False
    assert other_farm["legacy_blocked_operations"] == []
    # A different PLOT never receives them either.
    other_plot = sim.project_state(FARM, "other-plot", now=NOW)
    assert other_plot["legacy_reconciliation_pending"] is False
    assert other_plot["legacy_blocked_operations"] == []

    # Group + windowed reads on the foreign scope stay clean as well.
    evidence = {"provenance": "synthetic_fixture", "synthetic": True}
    for w in ("a", "b"):
        sim.initialize_state("other_farm", "other-plot", window=w,
                             state="closed", quality="ok",
                             initialization_evidence=evidence,
                             event_id=f"o-init-{w}",
                             simulation=True, simulation_confirmed=True,
                             now=NOW)
    group_other = sim.project_state("other_farm", "other-plot", now=NOW)
    assert group_other["group"] is True
    assert group_other["legacy_reconciliation_pending"] is False
    assert group_other["legacy_blocked_operations"] == []
    lane_other = sim.project_state("other_farm", "other-plot",
                                   window="a", now=NOW)
    assert lane_other["legacy_reconciliation_pending"] is False
    assert lane_other["legacy_blocked_operations"] == []

    # The original scope is untouched by the foreign reads above.
    again = sim.project_state(FARM, PLOT, now=NOW)
    assert again["legacy_reconciliation_pending"] is True
    assert again["legacy_blocked_operations"] == ["vent-op-fy-c1"]


def test_c1_unexpected_operational_error_propagates():
    """A real SQLite failure (locked/corrupt) must surface — it can never
    be swallowed and presented as successful reconciliation (no pending)."""
    store, sim = _setup()

    class LockedConn:
        def execute(self, sql, *args):
            raise sqlite3.OperationalError("database is locked")

    with pytest.raises(sqlite3.OperationalError, match="database is locked"):
        sim._legacy_reconciliation_state(LockedConn(), FARM, PLOT)


def test_c2_contradictory_trust_never_emits_trusted_position():
    """Full controller output on a contradictory trust claim: never a
    trusted current position — on the validated path AND on early-return
    paths that run before projection validation. Historical evidence is
    preserved."""
    proj = _history("closed", age_s=1200)
    proj["position_trusted"] = True          # contradictory claim
    proj["active_command"] = {"command_id": "op-x", "event_id": "e",
                              "version": 1, "status": "moving"}
    proj["active_operations"] = [{"operation_id": "op-x", "status": "moving"}]
    proj["awaiting_reconciliation"] = False
    proj["active_command_stale"] = False

    decision = _hot(reported_state=proj)
    assert decision["status"] == "blocked"
    assert decision["safe_to_move"] is False
    assert decision["position_trusted"] is False
    assert decision["trusted_current_position"] is None
    assert decision["position_distinction"] == "historical_only_unresolved_movement"
    assert decision["historical_reported_position"] == "closed"
    assert "contradictory" in " ".join(decision["reasons"])

    # Early-return path (invalid crop → returns before projection
    # validation): the contradictory claim must not survive either.
    early = _hot(reported_state=proj, crop="no-such-crop")
    assert early["status"] == "blocked"
    assert early["position_trusted"] is False
    assert early["trusted_current_position"] is None

    # Trust claimed over an unknown position: never trusted, history kept.
    unknown_proj = dict(proj, reported_state="unknown",
                        position_trusted=True, active_command=None,
                        active_operations=[])
    unknown_proj["last_confirmed_reported_state"] = "closed"
    d3 = _hot(reported_state=unknown_proj)
    assert d3["position_trusted"] is False
    assert d3["trusted_current_position"] is None
    assert d3["historical_reported_position"] == "closed"


def test_c2_valid_pending_acknowledgment_stays_trusted():
    """Pre-movement acknowledgments (awaiting_ack/acknowledged, non-overdue)
    are NOT contradictory: the position stays trusted while the
    active-operation interlock still blocks movement."""
    proj = _history("closed", age_s=1200)
    proj["position_trusted"] = True
    proj["active_command"] = {"command_id": "op-a", "event_id": "e",
                              "version": 1, "status": "awaiting_ack"}
    proj["active_operations"] = [{"operation_id": "op-a",
                                  "status": "awaiting_ack"}]
    proj["awaiting_reconciliation"] = False
    proj["active_command_stale"] = False

    decision = _hot(reported_state=proj)
    assert decision["position_trusted"] is True
    assert decision["trusted_current_position"] == "closed"
    assert decision["position_distinction"] == "trusted_current_position"
    assert decision["status"] == "blocked"          # interlock intact
    assert decision["safe_to_move"] is False
    assert "contradictory" not in " ".join(decision["reasons"])

    # Post-acknowledgment, pre-start is equally pre-movement.
    proj["active_command"]["status"] = "acknowledged"
    proj["active_operations"][0]["status"] = "acknowledged"
    decision2 = _hot(reported_state=proj)
    assert decision2["position_trusted"] is True
    assert decision2["trusted_current_position"] == "closed"
    assert decision2["position_distinction"] == "trusted_current_position"
    assert "contradictory" not in " ".join(decision2["reasons"])


def test_c2_service_projection_carries_active_command_status():
    """The service controller projection carries the ACTUAL active-command
    status so pre-movement acknowledgments are never mistaken for
    unresolved movement downstream."""
    from services.vent_controller import _validate_reported_projection

    store, sim = _setup()
    _init(sim, window="a", event_id="ia")
    t = NOW + timedelta(seconds=AGE_OPEN)
    op = _create(sim, t, window="a", event_id="c-st")
    _tr(sim, op["operation_id"], "ack-st", "acknowledge", 1, window="a", now=t)

    proj = sim.controller_input_projection(FARM, PLOT, window="a", now=t)
    assert proj["active_command"] is not None
    # The operation was acknowledged after creation: the ACTUAL persisted
    # status travels with the projection (pre-movement, not unresolved).
    assert proj["active_command"]["status"] == "acknowledged"
    assert proj["position_trusted"] is True

    validated, block = _validate_reported_projection(proj, t)
    assert validated is not None, block
    assert block["blocked"] is True                 # interlock, not contradiction
    assert "contradictory" not in block["reason"]
    assert validated["active_command"]["status"] == "acknowledged"

    decision = evaluate_vent_decision(
        crop="tomato", stage="vegetative",
        local_dt=t.astimezone(timezone.utc),
        environment="greenhouse",
        air_t=_mk_read(30.5, "°C", now=t),
        air_rh=_mk_read(70.0, "%RH", now=t),
        outside_t=_mk_read(25.0, "°C", now=t),
        outside_rh=_mk_read(55.0, "%RH", now=t),
        reported_state=proj,
        weather_safety={
            "hazard_state": "clear", "quality": "ok",
            "timestamp": t.isoformat(), "provenance": "synthetic_fixture",
            "scope": {"farm": FARM, "plot": PLOT},
            "wind_speed_m_s": 2.0, "rain_mm": 0.0,
        },
        farm=FARM, plot=PLOT, reference_now=t,
    )
    assert "contradictory" not in " ".join(decision["reasons"])
    assert decision["position_trusted"] is True
    assert decision["trusted_current_position"] == "closed"
    assert decision["status"] == "blocked"          # active-op interlock
    assert decision["safe_to_move"] is False


def test_c3_seed_uses_structural_identity_for_legacy_plot_names(tmp_path):
    """Suffix LIKE exclusions wrongly dropped genuine two-element legacy
    keys whose PLOT is named 'a'/'b'. Structural identity validation must
    keep them (blocked as ambiguous legacy) while still excluding genuine
    windowed A/B identities — inside the same transactional migration."""
    import services.persistence as persistence_mod
    from services.vent_contracts import VENT_RESOURCE_KEY_PREFIX
    # Frozen-copy discipline: persistence must mirror the contract prefix.
    assert persistence_mod.VENT_RESOURCE_KEY_PREFIX == VENT_RESOURCE_KEY_PREFIX

    db = tmp_path / "plot_named_a_b.sqlite3"
    GreenhouseStore(str(db))                      # fresh schema (v2, empty ledger)

    legacy_key_plot_a = vent_resource_key("farm-x", "a")     # 2 elements
    legacy_key_plot_b = vent_resource_key("farm-x", "b")     # 2 elements
    windowed_key = vent_resource_key("farm-x", "a", "a")     # plot a + window a
    assert len(legacy_key_plot_a.split(":")[-1].strip("[]").split(",")) == 2

    with sqlite3.connect(str(db)) as conn:
        conn.execute("PRAGMA user_version=0")     # rewind: legacy-era database
        for op_id, key, status in (
            ("op-legacy-plot-a", legacy_key_plot_a, "moving"),
            ("op-legacy-plot-b", legacy_key_plot_b, "result_pending"),
            ("op-windowed-a", windowed_key, "awaiting_ack"),
        ):
            conn.execute(
                """INSERT INTO vent_simulation_operations
                   (operation_id, resource_key, farm, plot, status, version,
                    desired_state, previous_reported_state,
                    created_by_event_id, created_at, payload)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (op_id, key, "farm-x", "a", status, 1, "open", "closed",
                 f"evt-{op_id}", NOW.isoformat(), "{}"),
            )
        conn.commit()

    GreenhouseStore(str(db))                      # concurrent-safe reopen migrates

    with sqlite3.connect(str(db)) as conn:
        assert int(conn.execute("PRAGMA user_version").fetchone()[0]) == 2
        ledger = {r[0] for r in conn.execute(
            "SELECT operation_id FROM vent_legacy_reconciliation")}
        # Genuine legacy identities with plot names a/b are BLOCKED ...
        assert ledger == {"op-legacy-plot-a", "op-legacy-plot-b"}
        # ... while the genuine windowed identity is never legacy-blocked.
        assert "op-windowed-a" not in ledger
        # Historical rows untouched.
        rows = {r[0]: (r[1], r[2]) for r in conn.execute(
            "SELECT operation_id, resource_key, status FROM vent_simulation_operations")}
    assert rows["op-legacy-plot-a"] == (legacy_key_plot_a, "moving")
    assert rows["op-legacy-plot-b"] == (legacy_key_plot_b, "result_pending")
    assert rows["op-windowed-a"] == (windowed_key, "awaiting_ack")


# ---------------------------------------------------------------------------
# CP04A — entry safety checks (trust consolidation + same-scope legacy gate)
# ---------------------------------------------------------------------------

def _e1_raw_trust_gap_report():
    """Raw projection claiming trusted position while BOTH windows move.

    Simultaneous active_operations with NO singular active_command — the
    exact gap that let a trusted current position leak on return paths
    that consulted only the singular command (CP04A entry check 1).
    """
    return {
        "reported_state": "closed",
        "reported_quality": "ok",
        "position_trusted": True,
        "initialization_confirmed": True,
        "last_transition_at": (NOW - timedelta(seconds=AGE_OPEN)).isoformat(),
        "active_command": None,
        "active_operations": [
            {"operation_id": "op-a", "event_id": "ev-a", "version": 3,
             "status": "moving"},
            {"operation_id": "op-b", "event_id": "ev-b", "version": 2,
             "status": "result_pending"},
        ],
        "awaiting_reconciliation": False,
        "active_command_stale": False,
    }


def test_e1_position_trust_gap_simultaneous_ops_without_singular_command():
    """CP04A entry 1: simultaneous active_operations with no singular
    active_command can never emit a trusted current position — on the
    full-output path AND on early returns, with projection validation and
    the trusted-vs-historical distinction consulting the SAME shared
    contradiction helper."""
    raw = _e1_raw_trust_gap_report()

    # Full-output path: validation rejects the projection, yet the
    # distinction (computed from the RAW projection before any early
    # return) must still refuse the trust claim with the unresolved label.
    decision = _hot(reported_state=dict(raw))
    assert decision["position_trusted"] is False
    assert decision["trusted_current_position"] is None
    assert decision["position_distinction"] == "historical_only_unresolved_movement"
    assert decision["historical_reported_position"] == "closed"

    # Early-return path (missing evidence): same guarantee.
    early = evaluate_vent_decision(
        crop="tomato", stage="vegetative",
        local_dt=NOW, environment="greenhouse",
        air_t=None, air_rh=None,
        reported_state=dict(raw), reference_now=NOW,
    )
    assert early["position_trusted"] is False
    assert early["trusted_current_position"] is None
    assert early["position_distinction"] == "historical_only_unresolved_movement"

    # Validator parity: the same projection can never pass validation
    # either — both paths consult _position_trust_contradictions.
    validated, block = _validate_reported_projection(dict(raw), NOW)
    assert validated is None and block["blocked"] is True
    assert "contradictory" in block["reason"]
    assert "unresolved in-flight active_operations" in block["reason"]


def test_e1_legacy_gate_blocks_new_movement_same_scope_only(tmp_path):
    """CP04A entry 2: unresolved same-scope legacy reconciliation is
    explicitly considered before authorizing new movement — every lane's
    advisory blocks, create raises, and unrelated scopes stay free."""
    store, sim = _fixture("vent_legacy_v1_awaiting.sqlite3", tmp_path)
    # Fixture scope al_zahra/A-7 carries pending operation vent-op-fy-c1.
    t = NOW + timedelta(seconds=AGE_OPEN)

    def _weather_for(plot):
        return {
            "hazard_state": "clear", "quality": "ok",
            "timestamp": t.isoformat(), "provenance": "synthetic_fixture",
            "scope": {"farm": FARM, "plot": plot},
            "wind_speed_m_s": 2.0, "rain_mm": 0.0,
        }

    def _decide_on(sim, plot, window):
        proj = sim.controller_input_projection(FARM, plot, window=window, now=t)
        decision = evaluate_vent_decision(
            crop="tomato", stage="vegetative",
            local_dt=t.astimezone(timezone.utc), environment="greenhouse",
            air_t=_mk_read(30.5, "°C", now=t),
            air_rh=_mk_read(70.0, "%RH", now=t),
            outside_t=_mk_read(25.0, "°C", now=t),
            outside_rh=_mk_read(55.0, "%RH", now=t),
            reported_state=proj, weather_safety=_weather_for(plot),
            farm=FARM, plot=plot, window=window, reference_now=t,
        )
        return proj, decision

    # (b1) Legacy lane (no window rows yet): reaches the movement gates and
    # blocks explicitly for the pending same-scope reconciliation.
    proj, decision = _decide_on(sim, PLOT, None)
    assert proj.get("legacy_reconciliation_pending") is True
    assert decision["status"] == "blocked"
    assert decision["safe_to_move"] is False
    # Either gate may surface first on the legacy lane (the pending op is
    # simultaneously the active op on that resource) — both are honest.
    assert any("legacy reconciliation" in r or "active simulated operation" in r
               for r in decision["reasons"])

    # (a) Windowed create on the SAME scope: rejected before evaluation.
    _init(sim, window="a", event_id="e1-init-a")
    with pytest.raises(VentSimulationError) as exc:
        _create(sim, t, window="a", event_id="e1-create-a",
                weather_safety=_weather_for(PLOT))
    assert "pending explicit reconciliation" in str(exc.value)

    # (b2) Windowed advisory on the SAME scope blocks for the same reason.
    proj, decision = _decide_on(sim, PLOT, "a")
    assert proj.get("legacy_reconciliation_pending") is True
    assert decision["status"] == "blocked"
    assert decision["safe_to_move"] is False
    assert any("legacy reconciliation" in r for r in decision["reasons"])

    # (b3) Group projection (window A exists, B missing) surfaces the same
    # scope-exact pending flag; the missing window blocks regardless.
    proj = sim.controller_input_projection(FARM, PLOT, now=t)
    assert proj.get("legacy_reconciliation_pending") is True

    # (c) An unrelated scope is never blocked: hot evaluation still
    # recommends movement and create succeeds there.
    sim.initialize_state(FARM, "B-9", window="a", state="closed", quality="ok",
                         initialization_evidence={"provenance": "synthetic_fixture",
                                                  "synthetic": True},
                         event_id="e1-init-b9", simulation=True,
                         simulation_confirmed=True, now=NOW)
    proj, decision = _decide_on(sim, "B-9", "a")
    assert proj.get("legacy_reconciliation_pending") is False
    assert decision["status"] == "recommend_open"
    assert not any("legacy reconciliation" in r for r in decision["reasons"])
    op = _create(sim, t, window="a", plot="B-9", event_id="e1-create-b9",
                 weather_safety=_weather_for("B-9"))
    assert op["status"] == "awaiting_ack"


def test_e1_legacy_gate_start_defers_until_reconciled():
    """CP04A entry 3: a legacy operation appearing in the scope AFTER the
    operation was created defers the movement start honestly — the started
    operation is untouched (still acknowledged v1), never pretended stopped."""
    store, sim = _setup()
    t = NOW + timedelta(seconds=AGE_OPEN)
    sim.initialize_state(FARM, "B-9", window="a", state="closed", quality="ok",
                         initialization_evidence={"provenance": "synthetic_fixture",
                                                  "synthetic": True},
                         event_id="s1-init", simulation=True,
                         simulation_confirmed=True, now=NOW)
    weather_b9 = {
        "hazard_state": "clear", "quality": "ok",
        "timestamp": t.isoformat(), "provenance": "synthetic_fixture",
        "scope": {"farm": FARM, "plot": "B-9"},
        "wind_speed_m_s": 2.0, "rain_mm": 0.0,
    }
    op = _create(sim, t, window="a", plot="B-9", event_id="s1-create",
                 weather_safety=weather_b9)
    op_id = op["operation_id"]
    _tr(sim, op_id, "s1-ack", "acknowledge", 1, window="a", plot="B-9", now=t)

    # Concurrent-migration shape: a pre-migration legacy operation appears
    # in the SAME scope after creation (seeded ledger + reconciliation row).
    with store._lock, store._connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            """INSERT INTO vent_simulation_operations
               (operation_id, resource_key, farm, plot, status, version,
                desired_state, previous_reported_state,
                created_by_event_id, created_at, payload)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            ("legacy-s1", vent_resource_key(FARM, "B-9"), FARM, "B-9",
             "awaiting_ack", 1, "open", "closed",
             "s1-legacy-evt", t.isoformat(), "{}"),
        )
        conn.execute(
            """INSERT INTO vent_legacy_reconciliation
               (operation_id, blocked_at, reason) VALUES (?,?,?)""",
            ("legacy-s1", t.isoformat(),
             "active operation present at dual-window migration; "
             "advancing it requires explicit legacy reconciliation"),
        )
        conn.commit()

    start_ev = dict(_start_evidence(t), weather_safety=weather_b9)
    with pytest.raises(VentSimulationError) as exc:
        _tr(sim, op_id, "s1-start", "movement_start", 2, window="a",
            plot="B-9", now=t, **start_ev)
    assert "pending explicit reconciliation" in str(exc.value)

    # Deferred honestly: the started operation is untouched — still the
    # acknowledged pre-start record (no movement pretended, no failure).
    with store._connect() as conn:
        row = conn.execute(
            "SELECT status, version FROM vent_simulation_operations "
            "WHERE operation_id=?", (op_id,)).fetchone()
    assert row["status"] == "acknowledged"
    assert row["version"] == 2


def test_e1_legacy_gate_start_exempts_only_the_operation_itself(tmp_path):
    """The start gate exempts only the operation being started (its own
    reconciliation cycle), never other pending operations — and stays
    scope-exact."""
    store, sim = _fixture("vent_legacy_v1_awaiting.sqlite3", tmp_path)
    # Scope arguments are normalized exactly as the service normalizes them.
    with store._lock, store._connect() as conn:
        pending, ids = sim._legacy_reconciliation_state(conn, "al_zahra", "a-7")
        assert pending is True and ids == ["vent-op-fy-c1"]

        pending, ids = sim._legacy_reconciliation_state(
            conn, "al_zahra", "a-7", exclude_operation_id="vent-op-fy-c1")
        assert pending is False and ids == []

        # Another plot in the same farm never sees this scope's pending op.
        pending, ids = sim._legacy_reconciliation_state(conn, "al_zahra", "z-9")
        assert pending is False and ids == []
