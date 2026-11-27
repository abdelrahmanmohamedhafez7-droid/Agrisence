"""CP03C-B: dual-window service tests (owner decision D1).

Independent Window A/B identities, states, operations and history over the
REUSED ventilation service/controller; shared greenhouse demand; explicit
group projection exposing partial success/failure and uncertainty; legacy
migration blocking; cross-window/farm rejection; concurrency with
consistent aggregate snapshots. Deterministic injected clocks; test-local
DB copies of the frozen fixtures; synthetic fixtures only; no physical
actuation anywhere.
"""
from __future__ import annotations

import os
import shutil
import tempfile
import threading
from datetime import datetime, timezone, timedelta
from pathlib import Path

import pytest

from rules.common import Reading
from services.persistence import GreenhouseStore
from services.vent_simulation import VentSimulation, VentSimulationError

NOW = datetime(2026, 11, 23, 12, 0, 0, tzinfo=timezone.utc)
FARM = "al_zahra"
PLOT = "A-7"
AGE_OPEN = 360
AGE_SETTLED = 600

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _tmp_db(name="dw.db"):
    return os.path.join(tempfile.mkdtemp(), name)


def _mk_read(v, u, ts):
    return Reading(value=v, unit=u, timestamp=ts, quality="ok",
                   source="synthetic_fixture")


def _weather(ts):
    return {
        "hazard_state": "clear", "quality": "ok",
        "timestamp": ts.isoformat(), "provenance": "synthetic_fixture",
        "scope": {"farm": FARM, "plot": PLOT},
        "wind_speed_m_s": 2.0, "rain_mm": 0.0,
    }


def _setup():
    store = GreenhouseStore(_tmp_db())
    return store, VentSimulation(store)


def _fixture(name, tmp_path):
    dst = Path(tmp_path) / name
    shutil.copy(FIXTURES / name, dst)
    store = GreenhouseStore(dst)
    return store, VentSimulation(store)


def _init(sim, *, window=None, event_id="init-1", state="closed", now=NOW):
    return sim.initialize_state(
        FARM, PLOT, window=window, state=state, quality="ok",
        initialization_evidence={"provenance": "synthetic_fixture",
                                 "synthetic": True},
        event_id=event_id, simulation=True, simulation_confirmed=True, now=now)


def _create(sim, now, *, window=None, event_id="create-1", hot=True, **overrides):
    if hot:
        air_t, air_rh = 30.5, 70.0
        out_t, out_rh = 25.0, 55.0
    else:
        air_t, air_rh = 20.0, 70.0
        out_t, out_rh = 15.0, 50.0
    kwargs = dict(
        event_id=event_id, farm=FARM, plot=PLOT, window=window,
        crop="tomato", stage="vegetative", environment="greenhouse",
        air_t=_mk_read(air_t, "°C", now), air_rh=_mk_read(air_rh, "%RH", now),
        outside_t=_mk_read(out_t, "°C", now),
        outside_rh=_mk_read(out_rh, "%RH", now),
        weather_safety=_weather(now),
        simulation=True, simulation_confirmed=True, now=now,
    )
    kwargs.update(overrides)
    return sim.create_operation(**kwargs)


def _tr(sim, op_id, event_id, event_type, version, *, window=None, now=NOW, **extra):
    kwargs = dict(
        event_id=event_id, operation_id=op_id, farm=FARM, plot=PLOT,
        window=window, expected_version=version,
        simulation=True, simulation_confirmed=True, now=now,
    )
    kwargs.update(extra)
    fn = {
        "acknowledge": sim.acknowledge_operation,
        "movement_start": sim.start_operation,
        "result_pending": sim.mark_result_pending,
        "confirm": sim.confirm_result,
        "fail": sim.fail_operation,
        "cancel": sim.cancel_operation,
    }[event_type]
    return fn(**kwargs)


def _start_evidence(now):
    return dict(air_t=_mk_read(30.5, "°C", now), air_rh=_mk_read(70.0, "%RH", now),
                outside_t=_mk_read(25.0, "°C", now),
                outside_rh=_mk_read(55.0, "%RH", now),
                weather_safety=_weather(now))


def _start_evidence_cool(now):
    return dict(air_t=_mk_read(20.0, "°C", now), air_rh=_mk_read(70.0, "%RH", now),
                outside_t=_mk_read(15.0, "°C", now),
                outside_rh=_mk_read(50.0, "%RH", now),
                weather_safety=_weather(now))


def _lifecycle(sim, window, *, prefix, to_state, now):
    """Full movement lifecycle on ONE window: create->ack->start->rp->confirm."""
    hot = to_state == "open"
    op = _create(sim, now, window=window, event_id=f"{prefix}-c", hot=hot)
    op_id = op["operation_id"]
    _tr(sim, op_id, f"{prefix}-a", "acknowledge", 1, window=window, now=now)
    ev = _start_evidence(now) if hot else _start_evidence_cool(now)
    _tr(sim, op_id, f"{prefix}-s", "movement_start", 2, window=window, now=now, **ev)
    _tr(sim, op_id, f"{prefix}-r", "result_pending", 3, window=window, now=now)
    _tr(sim, op_id, f"{prefix}-f", "confirm", 4, window=window, now=now,
        reported_state=to_state, reported_quality="ok",
        evidence_timestamp=now.isoformat(), provenance="synthetic_fixture")
    return op_id


# ---------------------------------------------------------------------------
# Independent window identities + init (no inheritance)
# ---------------------------------------------------------------------------

def test_window_initialization_is_independent_no_inheritance():
    store, sim = _setup()
    _init(sim, window="a", event_id="ia")
    # Window B does not exist yet: nothing was fabricated from A.
    group = sim.project_state(FARM, PLOT, now=NOW)
    assert group["group"] is True
    assert group["windows"]["a"]["state"] == "initialized"
    assert group["windows"]["a"]["reported_state"] == "closed"
    assert group["windows"]["b"]["state"] == "uninitialized"
    assert group["windows"]["b"]["position_trusted"] is False
    assert group["windows"]["b"]["reported_state"] == "unknown"
    assert group["position_trusted"] is False
    assert group["group_status"] == "partial"
    assert group["partial_success"] is True   # exactly one trusted
    assert group["uncertainty"] is True

    _init(sim, window="b", event_id="ib")
    group = sim.project_state(FARM, PLOT, now=NOW)
    assert group["windows"]["b"]["reported_state"] == "closed"
    assert group["windows"]["b"]["position_trusted"] is True
    # A is untouched by B's initialization.
    assert group["windows"]["a"]["state_version"] == 1
    assert group["group_status"] == "consistent"
    assert group["position_trusted"] is True
    assert group["reported_state"] == "closed"
    assert group["partial_success"] is False
    assert group["partial_failure"] is False
    assert group["uncertainty"] is False

    # Physical window rows are distinct identities in storage.
    import json as _json
    with store._lock, store._connect() as conn:
        keys = sorted(r[0] for r in conn.execute(
            "SELECT resource_key FROM vent_simulation_states"))
    assert len(keys) == 2
    payloads = [_json.loads(k.split(":", 1)[1]) for k in keys]
    assert all(len(p) == 3 and p[2] in ("a", "b") for p in payloads)


def test_legacy_lane_stays_windowless_and_untouched_by_windows():
    store, sim = _setup()
    _init(sim, event_id="legacy-init")          # legacy lane
    _init(sim, window="a", event_id="wa")
    legacy = sim.project_state(FARM, PLOT, window="legacy", now=NOW)
    assert legacy["window"] == "legacy"   # explicit lane echo
    assert "group" not in legacy          # single-lane shape, not a group
    assert "windows" not in legacy
    # The default read on a WINDOWED database is the group — legacy state
    # never silently stands in for the physical windows (and vice versa).
    default_read = sim.project_state(FARM, PLOT, now=NOW)
    assert default_read["group"] is True
    assert set(default_read["windows"]) == {"a", "b"}
    # The legacy lane keeps its own distinct identity alongside the windows.
    assert legacy["resource_key"] != default_read["windows"]["a"]["resource_key"]
    assert legacy["reported_state"] == "closed"
    # The no-window READ on a windowed database is the group, not legacy.
    group = sim.project_state(FARM, PLOT, now=NOW)
    assert group["group"] is True
    # Legacy lane explicit read never mixes with window A.
    assert legacy["resource_key"] != group["windows"]["a"]["resource_key"]


# ---------------------------------------------------------------------------
# Independent opening/closing of both windows + aggregate states
# ---------------------------------------------------------------------------

def test_independent_opening_and_closing_of_both_windows():
    store, sim = _setup()
    _init(sim, window="a", event_id="ia")
    _init(sim, window="b", event_id="ib")

    t = NOW + timedelta(seconds=AGE_OPEN)
    _lifecycle(sim, "a", prefix="wa", to_state="open", now=t)
    g = sim.project_state(FARM, PLOT, now=t)
    assert g["windows"]["a"]["reported_state"] == "open"
    assert g["windows"]["a"]["position_trusted"] is True
    assert g["windows"]["b"]["reported_state"] == "closed"   # B did not move
    assert g["group_status"] == "conflict"                   # mixed, never trusted
    assert g["position_trusted"] is False
    assert g["reported_state"] == "unknown"

    t2 = t + timedelta(seconds=AGE_SETTLED)
    _lifecycle(sim, "b", prefix="wb", to_state="open", now=t2)
    g = sim.project_state(FARM, PLOT, now=t2)
    assert g["group_status"] == "consistent"
    assert g["position_trusted"] is True
    assert g["reported_state"] == "open"

    t3 = t2 + timedelta(seconds=AGE_SETTLED)
    _lifecycle(sim, "a", prefix="wa2", to_state="closed", now=t3)
    g = sim.project_state(FARM, PLOT, now=t3)
    assert g["windows"]["a"]["reported_state"] == "closed"
    assert g["windows"]["b"]["reported_state"] == "open"
    assert g["group_status"] == "conflict"
    assert g["position_trusted"] is False


def test_one_successful_and_one_failed_window_group_exposes_partial():
    store, sim = _setup()
    _init(sim, window="a", event_id="ia")
    _init(sim, window="b", event_id="ib")

    t = NOW + timedelta(seconds=AGE_OPEN)
    _lifecycle(sim, "a", prefix="ok", to_state="open", now=t)

    # B: post-movement failure -> unknown/uncertain position.
    op = _create(sim, t, window="b", event_id="bad-c", hot=True)
    op_id = op["operation_id"]
    _tr(sim, op_id, "bad-a", "acknowledge", 1, window="b", now=t)
    _tr(sim, op_id, "bad-s", "movement_start", 2, window="b", now=t,
        **_start_evidence(t))
    _tr(sim, op_id, "bad-r", "result_pending", 3, window="b", now=t)
    _tr(sim, op_id, "bad-x", "fail", 4, window="b", now=t, reason="lost result")

    g = sim.project_state(FARM, PLOT, now=t)
    assert g["windows"]["a"]["position_trusted"] is True
    assert g["windows"]["a"]["reported_state"] == "open"
    assert g["windows"]["b"]["reported_state"] == "unknown"
    assert g["windows"]["b"]["position_trusted"] is False
    # Aggregate never hides the failed window:
    assert g["group_status"] == "partial"
    assert g["partial_success"] is True    # A succeeded, B did not
    assert g["partial_failure"] is True    # B failed/unknown
    assert g["uncertainty"] is True
    assert g["position_trusted"] is False
    assert g["reported_state"] == "unknown"
    assert g["reported_quality"] in ("uncertain", "unknown")


# ---------------------------------------------------------------------------
# Cross-window / cross-farm / duplicate events / stale versions
# ---------------------------------------------------------------------------

def test_cross_window_transition_rejected():
    store, sim = _setup()
    _init(sim, window="a", event_id="ia")
    t = NOW + timedelta(seconds=AGE_OPEN)
    op = _create(sim, t, window="a", event_id="c1")
    with pytest.raises(VentSimulationError, match="does not belong"):
        _tr(sim, op["operation_id"], "xw", "acknowledge", 1, window="b", now=t)
    # Ownership with the correct window still works afterwards.
    out = _tr(sim, op["operation_id"], "xa", "acknowledge", 1, window="a", now=t)
    assert out["status"] == "acknowledged"


def test_cross_farm_window_transition_rejected():
    store, sim = _setup()
    _init(sim, window="a", event_id="ia")
    t = NOW + timedelta(seconds=AGE_OPEN)
    op = _create(sim, t, window="a", event_id="c1")
    with pytest.raises(VentSimulationError, match="does not belong"):
        sim.acknowledge_operation(
            event_id="xf", operation_id=op["operation_id"],
            farm="other-farm", plot=PLOT, window="a", expected_version=1,
            simulation=True, simulation_confirmed=True, now=t)


def test_duplicate_event_id_across_windows_rejected_same_lane_replays():
    store, sim = _setup()
    _init(sim, window="a", event_id="ia")
    _init(sim, window="b", event_id="ib")
    t = NOW + timedelta(seconds=AGE_OPEN)
    op_a = _create(sim, t, window="a", event_id="dup-create")
    with pytest.raises(VentSimulationError, match="different create payload"):
        _create(sim, t, window="b", event_id="dup-create")
    # Exact replay on the SAME lane stays idempotent.
    replay = _create(sim, t, window="a", event_id="dup-create")
    assert replay["duplicate"] is True
    assert replay["operation_id"] == op_a["operation_id"]


def test_stale_version_rejected_per_window():
    store, sim = _setup()
    _init(sim, window="a", event_id="ia")
    t = NOW + timedelta(seconds=AGE_OPEN)
    op = _create(sim, t, window="a", event_id="c1")
    _tr(sim, op["operation_id"], "a1", "acknowledge", 1, window="a", now=t)
    with pytest.raises(VentSimulationError, match="does not match the current operation version"):
        _tr(sim, op["operation_id"], "a2", "acknowledge", 1, window="a", now=t)


# ---------------------------------------------------------------------------
# Shared greenhouse demand, distinct window identity (Rule 3 not duplicated)
# ---------------------------------------------------------------------------

def test_shared_demand_with_distinct_window_authorization():
    store, sim = _setup()
    _init(sim, window="a", event_id="ia")
    _init(sim, window="b", event_id="ib")
    t = NOW + timedelta(seconds=AGE_OPEN)
    op_a = _create(sim, t, window="a", event_id="sc-a")
    op_b = _create(sim, t, window="b", event_id="sc-b")
    # Same climate + same rule => identical shared demand...
    assert op_a["desired_state"] == op_b["desired_state"] == "open"
    snap_a = op_a["authorization_snapshot"]
    snap_b = op_b["authorization_snapshot"]
    assert snap_a["effective_policy"] == snap_b["effective_policy"]
    assert snap_a["relevant_climate_evidence"] == snap_b["relevant_climate_evidence"]
    # ...but authorization identity is per-window (never interchangeable).
    assert snap_a["resource_key"] != snap_b["resource_key"]
    assert snap_a["decision_identity"] != snap_b["decision_identity"]
    assert op_a["operation_id"] != op_b["operation_id"]


# ---------------------------------------------------------------------------
# Concurrency: per-window operations + consistent aggregate snapshots
# ---------------------------------------------------------------------------

def test_concurrent_window_operations_with_consistent_group_snapshots():
    store, sim = _setup()
    _init(sim, window="a", event_id="ia")
    _init(sim, window="b", event_id="ib")
    t0 = NOW + timedelta(seconds=AGE_OPEN)

    errors = []
    reads = []

    def lifecycle(window, prefix, hot):
        try:
            now = t0
            op = _create(sim, now, window=window, event_id=f"{prefix}-c", hot=hot)
            op_id = op["operation_id"]
            _tr(sim, op_id, f"{prefix}-a", "acknowledge", 1, window=window, now=now)
            ev = _start_evidence(now) if hot else _start_evidence_cool(now)
            _tr(sim, op_id, f"{prefix}-s", "movement_start", 2, window=window,
                now=now, **ev)
            _tr(sim, op_id, f"{prefix}-r", "result_pending", 3, window=window, now=now)
            _tr(sim, op_id, f"{prefix}-f", "confirm", 4, window=window, now=now,
                reported_state="open" if hot else "closed",
                reported_quality="ok", evidence_timestamp=now.isoformat(),
                provenance="synthetic_fixture")
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    readers_done = threading.Event()
    # Both windows start closed and take the (shared-demand) OPEN movement
    # on their own lane; each confirm leaves its own reported position.
    writer_a = threading.Thread(target=lifecycle, args=("a", "ca", True))
    writer_b = threading.Thread(target=lifecycle, args=("b", "cb", True))

    def reader():
        while not readers_done.is_set():
            g = sim.project_state(FARM, PLOT, now=t0)
            reads.append(g)
            # Aggregate invariant: a trusted aggregate REQUIRES both windows
            # initialized, trusted and in the same position.
            if g["position_trusted"]:
                assert g["group_status"] == "consistent"
                wa, wb = g["windows"]["a"], g["windows"]["b"]
                assert wa["position_trusted"] and wb["position_trusted"]
                assert wa["reported_state"] == wb["reported_state"]

    reader_thread = threading.Thread(target=reader)
    reader_thread.start()
    writer_a.start()
    writer_b.start()
    writer_a.join(timeout=30)
    writer_b.join(timeout=30)
    readers_done.set()
    reader_thread.join(timeout=30)

    assert errors == [], f"writer failed: {errors!r}"
    assert reads, "reader sampled no projections"
    g = sim.project_state(FARM, PLOT, now=t0)
    assert g["windows"]["a"]["reported_state"] == "open"
    assert g["windows"]["a"]["position_trusted"] is True
    assert g["windows"]["b"]["reported_state"] == "open"
    assert g["windows"]["b"]["position_trusted"] is True
    assert g["group_status"] == "consistent"
    assert g["position_trusted"] is True
    assert g["reported_state"] == "open"
    # Both windows' active operations were tracked independently (none left).
    assert g["active_operations"] == []
    assert g["windows"]["a"]["active_operations"] == []
    assert g["windows"]["b"]["active_operations"] == []


# ---------------------------------------------------------------------------
# Legacy migration: blocking, freeze, fail/cancel reconciliation, compat
# ---------------------------------------------------------------------------

def test_migrated_active_operations_block_advance_but_allow_fail(tmp_path):
    store, sim = _fixture("vent_legacy_v1_awaiting.sqlite3", tmp_path)
    op_id = "vent-op-fy-c1"
    # Advance attempts are blocked pending explicit reconciliation.
    with pytest.raises(VentSimulationError, match="pending explicit reconciliation"):
        _tr(sim, op_id, "blk-a", "acknowledge", 1, window=None, now=NOW)
    with pytest.raises(VentSimulationError, match="pending explicit reconciliation"):
        _tr(sim, op_id, "blk-s", "movement_start", 1, window=None, now=NOW,
            **_start_evidence(NOW))
    # cancel IS an allowed honest terminal path (no movement, no position
    # assertion, history preserved).
    out = _tr(sim, op_id, "blk-c", "cancel", 1, window=None, now=NOW,
              reason="explicit legacy reconciliation by owner")
    assert out["status"] == "cancelled"


def test_migrated_moving_operation_frozen_until_explicit_fail(tmp_path):
    store, sim = _fixture("vent_legacy_v1_moving.sqlite3", tmp_path)
    op_id = "vent-op-fx-c3"
    # Well past the fixture's movement/result deadlines (fixture events run
    # from NOW to NOW+~1100s; 2000s is unambiguously overdue).
    T_LATE = NOW + timedelta(seconds=2000)
    # Read-only view: honestly due, still persisted as moving (frozen).
    view = sim.project_operation(op_id, farm=FARM, plot=PLOT, now=T_LATE)
    assert view["persisted_status"] == "moving"
    assert view["due_timeout"] is True
    assert view["window"] is None

    # Mutation attempts are rejected AND do not silently expire the op.
    with pytest.raises(VentSimulationError, match="pending explicit reconciliation"):
        _tr(sim, op_id, "m-a", "acknowledge", 3, window=None, now=T_LATE)
    with pytest.raises(VentSimulationError, match="pending explicit reconciliation"):
        _tr(sim, op_id, "m-rp", "result_pending", 3, window=None, now=T_LATE)
    view = sim.project_operation(op_id, farm=FARM, plot=PLOT, now=T_LATE)
    assert view["persisted_status"] == "moving"     # no silent auto-expiry
    assert int(view["version"]) == 3

    # New legacy-lane operations stay blocked while the ambiguous op is active.
    with pytest.raises(VentSimulationError, match="already exists for this resource"):
        _create(sim, T_LATE, window=None, event_id="legacy-new")

    # Explicit reconciliation: fail (post-movement -> honest unknown).
    out = _tr(sim, op_id, "m-f", "fail", 3, window=None, now=T_LATE,
              reason="explicit legacy reconciliation: result never arrived")
    assert out["status"] == "failed"
    state = sim.project_state(FARM, PLOT, window="legacy", now=T_LATE)
    assert state["reported_state"] == "unknown"
    assert state["position_trusted"] is False
    # Terminal history is preserved; a retry now hits the canonical rule.
    with pytest.raises(VentSimulationError, match="already terminal"):
        _tr(sim, op_id, "m-a2", "acknowledge", 4, window=None, now=T_LATE)


def test_migrated_legacy_lane_reads_and_lifecycle_remain_compatible(tmp_path):
    store, sim = _fixture("vent_legacy_v1_awaiting.sqlite3", tmp_path)
    # No-window READ on a migrated (window-less) database: the exact legacy
    # projection shape — no group keys, history intact.
    out = sim.project_state(FARM, PLOT, now=NOW)
    assert "group" not in out and "windows" not in out
    assert out["window"] is None
    assert out["reported_state"] == "closed"
    assert out["state"] == "initialized"

    # History preserved: the original operation and its version survive.
    view = sim.project_operation("vent-op-fy-c1", farm=FARM, plot=PLOT, now=NOW)
    assert view["persisted_status"] == "awaiting_ack"
    assert int(view["version"]) == 1

    # Reconcile the blocked op honestly, then the legacy lane takes a NEW
    # full lifecycle (backward-compatible behaviour post-migration).
    _tr(sim, "vent-op-fy-c1", "rec-f", "fail", 1, window=None, now=NOW,
        reason="explicit legacy reconciliation")
    # Past the fixture's own attempt history (create at NOW+360) so the
    # anti-chatter/interval gates are satisfied honestly.
    t = NOW + timedelta(seconds=AGE_SETTLED)
    op = _create(sim, t, window=None, event_id="post-mig-create")
    # Legacy lane keeps the exact historical (window-less) resource key.
    assert op["resource_key"] == 'vent_v1:["al_zahra","a-7"]'
    _tr(sim, op["operation_id"], "post-mig-ack", "acknowledge", 1,
        window=None, now=t)


def test_group_read_never_hides_uninitialized_or_unknown_windows():
    # A initialized only: B must be visible as uninitialized, never defaulted.
    store, sim = _setup()
    _init(sim, window="a", event_id="ia")
    g = sim.project_state(FARM, PLOT, now=NOW)
    assert set(g["windows"]) == {"a", "b"}
    assert g["windows"]["b"]["initialization_confirmed"] is False
    assert g["windows"]["b"]["active_operations"] == []
    assert g["uncertainty"] is True
    # With B absent the aggregate position can never be trusted.
    assert g["position_trusted"] is False
    assert g["reported_state"] == "unknown"
