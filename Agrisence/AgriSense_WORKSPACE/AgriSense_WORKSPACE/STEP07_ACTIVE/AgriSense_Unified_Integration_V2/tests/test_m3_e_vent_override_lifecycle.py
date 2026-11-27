"""CP04A increment 2 — persistent manual override lifecycle.

Durable activation/release/expiry with unique identity, explicit scope
(never a silent windowless default), declared operator context, bounded
duration, double simulation opt-in, idempotent replay, transactional
persistence, restart recovery and preserved history/audit — all with
physical actuation disabled on every path.
"""
from __future__ import annotations

import math
from datetime import timedelta, timezone

import pytest

from services.persistence import GreenhouseStore
from services.vent_contracts import (
    VENT_OVERRIDE_MAX_DURATION_S,
    VENT_OVERRIDE_SCOPES,
)
from services.vent_simulation import VentSimulation, VentSimulationError
from test_m3_e_vent_dual_window import FARM, PLOT, NOW, _setup, _init, _create


def _activate(sim, *, event_id="ovr-1", window="a", plot=PLOT,
              position="open", operator="sim-operator", reason="manual test",
              duration=600.0, now=NOW, simulation=True,
              simulation_confirmed=True, **extra):
    kwargs = dict(
        farm=FARM, plot=plot, window=window, requested_position=position,
        operator=operator, reason=reason, duration_s=duration,
        event_id=event_id, now=now, simulation=simulation,
        simulation_confirmed=simulation_confirmed,
    )
    kwargs.update(extra)
    return sim.activate_override(**kwargs)


def _release(sim, override_id, *, event_id="rel-1", now=NOW, operator=None,
             farm=FARM, plot=PLOT, window="a", expected_version=1,
             simulation=True, simulation_confirmed=True):
    return sim.release_override(
        override_id=override_id, event_id=event_id, now=now, operator=operator,
        farm=farm, plot=plot, window=window,
        expected_version=expected_version,
        simulation=simulation, simulation_confirmed=simulation_confirmed)


def _counts(store, table):
    with store._connect() as conn:
        return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def _events(store, override_id):
    with store._connect() as conn:
        return conn.execute(
            """SELECT event_id, event_type, version FROM vent_override_events
               WHERE override_id=? ORDER BY version""",
            (override_id,)).fetchall()


# ---------------------------------------------------------------------------
# Activation
# ---------------------------------------------------------------------------

def test_activation_persists_full_contract_and_audit():
    """Happy path: unique identity, full field set, durable audit, and NO
    physical actuation on the activation path."""
    store, sim = _setup()
    before_ops = _counts(store, "vent_simulation_operations")
    before_states = _counts(store, "vent_simulation_states")

    out = _activate(sim, duration=900.0)
    assert out["duplicate"] is False
    assert out["override_id"] == "vent-ovr-ovr-1"
    assert out["status"] == "active"
    assert out["version"] == 1
    assert out["scope"] == "a"
    assert out["requested_position"] == "open"
    assert out["operator"] == "sim-operator"
    assert out["reason"] == "manual test"
    assert out["duration_s"] == 900.0
    assert out["activated_at"] == NOW.isoformat()
    assert out["expires_at"] == (NOW + timedelta(seconds=900.0)).isoformat()
    assert out["released_at"] is None
    assert out["control_enabled"] is False
    assert out["hardware_actuated"] is False

    # Durable + audited: activation row and event row both committed.
    assert _counts(store, "vent_overrides") == 1
    events = _events(store, out["override_id"])
    assert [(e["event_type"], e["version"]) for e in events] == [("activate", 1)]

    # Disabled actuation: no operation created, no state row touched.
    assert _counts(store, "vent_simulation_operations") == before_ops
    assert _counts(store, "vent_simulation_states") == before_states

    # Read path returns the same contract (without the write-path marker).
    read = sim.get_override(out["override_id"], now=NOW)
    assert read == {k: v for k, v in out.items() if k != "duplicate"}


def test_activation_requires_explicit_double_opt_in():
    store, sim = _setup()
    with pytest.raises(VentSimulationError) as exc:
        _activate(sim, simulation=False)
    assert "double opt-in" in str(exc.value)
    with pytest.raises(VentSimulationError) as exc:
        _activate(sim, simulation_confirmed=False, event_id="ovr-2")
    assert "double opt-in" in str(exc.value)
    assert _counts(store, "vent_overrides") == 0


def test_scope_is_explicit_and_never_defaulted():
    """Windowless/legacy/unknown scopes are rejected outright — never
    silently expanded to both windows; a/b/group are the only scopes."""
    store, sim = _setup()
    for bad in (None, "legacy", "", "windows", "ab", 1, ["a"]):
        with pytest.raises(VentSimulationError) as exc:
            _activate(sim, window=bad, event_id=f"bad-{bad!r}")
        assert "explicitly one of" in str(exc.value)
    assert _counts(store, "vent_overrides") == 0

    # Explicit scopes (case/space normalized) all activate.
    for i, scope in enumerate(VENT_OVERRIDE_SCOPES):
        out = _activate(sim, window=f"  {scope.upper()}  ",
                        event_id=f"ok-{i}", plot=f"plot-{i}")
        assert out["scope"] == scope
    assert _counts(store, "vent_overrides") == 3


def test_strict_request_validation():
    store, sim = _setup()
    bad_calls = [
        dict(position="half-open"),
        dict(position=None),
        dict(operator=""),
        dict(operator="   "),
        dict(operator="x" * 200),
        dict(reason=""),
        dict(reason="x" * 1000),
        dict(duration=0),
        dict(duration=-5),
        dict(duration=math.nan),
        dict(duration=math.inf),
        dict(duration=VENT_OVERRIDE_MAX_DURATION_S + 1),
        dict(duration=True),
        dict(duration="600"),
        dict(event_id=""),
        dict(event_id=None),
    ]
    for i, bad in enumerate(bad_calls):
        call = {"event_id": f"bad-v-{i}"}
        call.update(bad)          # bad may carry its own event_id
        with pytest.raises(VentSimulationError):
            _activate(sim, **call)
    assert _counts(store, "vent_overrides") == 0
    assert _counts(store, "vent_override_events") == 0


# ---------------------------------------------------------------------------
# Replay, conflicts, release, expiry, restart
# ---------------------------------------------------------------------------

def test_idempotent_replay_and_changed_intent_conflicts():
    store, sim = _setup()
    first = _activate(sim, event_id="rep-1", duration=600.0)
    # Exact replay: same event_id + same payload → duplicate, no new rows.
    replay = _activate(sim, event_id="rep-1", duration=600.0)
    assert replay["duplicate"] is True
    assert replay["override_id"] == first["override_id"]
    assert replay["status"] == "active"
    assert _counts(store, "vent_overrides") == 1
    assert _counts(store, "vent_override_events") == 1

    # Changed intent under the same event_id → refused.
    with pytest.raises(VentSimulationError) as exc:
        _activate(sim, event_id="rep-1", duration=300.0)
    assert "different override activation payload" in str(exc.value)
    # Changed position under the same event_id → refused too.
    with pytest.raises(VentSimulationError):
        _activate(sim, event_id="rep-1", position="closed")

    # A second ACTIVE override in the same scope → conflict (and the
    # failed attempt leaves no partial rows behind).
    with pytest.raises(VentSimulationError) as exc:
        _activate(sim, event_id="conflict-1", window="a")
    assert "overlapping manual override" in str(exc.value)
    assert _counts(store, "vent_overrides") == 1
    assert _counts(store, "vent_override_events") == 1

    # A different explicit scope activates independently.
    other = _activate(sim, event_id="other-scope", window="b")
    assert other["scope"] == "b"
    assert _counts(store, "vent_overrides") == 2


def test_release_lifecycle_versioning_and_replay():
    store, sim = _setup()
    act = _activate(sim, event_id="rel-act")
    out = _release(sim, act["override_id"], event_id="rel-do",
                   operator="sim-operator")
    assert out["duplicate"] is False
    assert out["status"] == "released"
    assert out["version"] == 2
    assert out["released_at"] == NOW.isoformat()
    assert out["control_enabled"] is False

    events = _events(store, act["override_id"])
    assert [(e["event_type"], e["version"]) for e in events] == [
        ("activate", 1), ("release", 2)]

    # Exact release replay → duplicate result, no new event.
    replay = _release(sim, act["override_id"], event_id="rel-do",
                      operator="sim-operator")
    assert replay["duplicate"] is True
    assert replay["status"] == "released"
    assert _counts(store, "vent_override_events") == 2

    # Changed release intent under the same event_id → refused.
    with pytest.raises(VentSimulationError) as exc:
        _release(sim, act["override_id"], event_id="rel-do", operator="other")
    assert "different override release payload" in str(exc.value)

    # A NEW release event on an already-released override → refused.
    with pytest.raises(VentSimulationError) as exc:
        _release(sim, act["override_id"], event_id="rel-again")
    assert "already released" in str(exc.value)

    # Unknown override → refused.
    with pytest.raises(VentSimulationError):
        _release(sim, "vent-ovr-missing", event_id="rel-missing")


def test_expiry_is_derived_and_blocks_release_but_frees_scope():
    store, sim = _setup()
    act = _activate(sim, event_id="exp-1", duration=60.0)
    t_later = NOW + timedelta(seconds=30)
    t_after = NOW + timedelta(seconds=61)

    assert sim.get_override(act["override_id"], now=t_later)["status"] == "active"
    expired = sim.get_override(act["override_id"], now=t_after)
    assert expired["status"] == "expired"
    # The stored audit row is never rewritten to learn time passed.
    with store._connect() as conn:
        stored = conn.execute(
            "SELECT status FROM vent_overrides WHERE override_id=?",
            (act["override_id"],)).fetchone()
    assert stored["status"] == "active"

    # Expired authority: release is refused honestly (not pretend-done).
    with pytest.raises(VentSimulationError) as exc:
        _release(sim, act["override_id"], event_id="exp-rel", now=t_after)
    assert "expired" in str(exc.value)

    # ...but the scope is free for a fresh activation.
    again = _activate(sim, event_id="exp-2", now=t_after, duration=600.0)
    assert again["status"] == "active"
    assert again["override_id"] != act["override_id"]


def test_restart_recovery_preserves_state_and_history():
    store, sim = _setup()
    act = _activate(sim, event_id="restart-1", duration=600.0)
    _release(sim, act["override_id"], event_id="restart-rel")
    # Restart: reopen the SAME database file with fresh instances.
    with store._connect() as conn:
        path = conn.execute("PRAGMA database_list").fetchone()[2]
    store2 = GreenhouseStore(path)
    sim2 = VentSimulation(store2)
    read = sim2.get_override(act["override_id"], now=NOW)
    assert read["status"] == "released"
    assert read["version"] == 2
    assert read["operator"] == "sim-operator"
    events = _events(store2, act["override_id"])
    assert [(e["event_type"], e["version"]) for e in events] == [
        ("activate", 1), ("release", 2)]
    # Expiry derivation also survives restart.
    act2 = _activate(sim2, event_id="restart-2", duration=60.0)
    assert (sim2.get_override(act2["override_id"],
                              now=NOW + timedelta(seconds=61))["status"]
            == "expired")
    # The released override never blocks the scope after restart.
    fresh = _activate(sim2, event_id="restart-3", now=NOW + timedelta(seconds=61))
    assert fresh["status"] == "active"


def test_scope_isolation_across_farms_plots_and_windows():
    store, sim = _setup()
    a = _activate(sim, event_id="iso-a", window="a")
    b = _activate(sim, event_id="iso-b", window="b")
    other_plot = _activate(sim, event_id="iso-p", window="a", plot="P-2")

    # Listing by scope/plot returns exactly the matching rows.
    only_a = sim.list_overrides(farm=FARM, plot=PLOT, scope="a", now=NOW)
    assert [o["override_id"] for o in only_a] == [a["override_id"]]
    only_p2 = sim.list_overrides(farm=FARM, plot="P-2", now=NOW)
    assert [o["override_id"] for o in only_p2] == [other_plot["override_id"]]
    assert len(sim.list_overrides(now=NOW)) == 3

    # Releasing one scope leaves every other row untouched.
    _release(sim, a["override_id"], event_id="iso-rel")
    assert sim.get_override(b["override_id"], now=NOW)["status"] == "active"
    assert (sim.get_override(other_plot["override_id"], now=NOW)["status"]
            == "active")
    # ...and the released scope can activate again while others stay put.
    a2 = _activate(sim, event_id="iso-a2", window="a")
    assert a2["override_id"] != a["override_id"]
    assert sim.get_override(b["override_id"], now=NOW)["status"] == "active"


# ---------------------------------------------------------------------------
# CP04A-R2 — idempotency & expiry corrections
# ---------------------------------------------------------------------------

def test_delayed_identical_replays_stay_idempotent_across_time_release_expiry_and_restart():
    """Identical requests retried LATER — after time passes, release,
    expiry or restart — stay idempotent against the ORIGINAL record:
    original activation/expiry/release timestamps are preserved, no new
    rows appear, and changed-intent replays are refused."""
    store, sim = _setup()
    t0 = NOW + timedelta(seconds=600)
    first = _activate(sim, event_id="dly-1", now=t0, duration=600.0)
    assert first["duplicate"] is False
    orig_activated, orig_expires = first["activated_at"], first["expires_at"]

    # Delayed identical activation retry (later wall clock).
    replay = _activate(sim, event_id="dly-1",
                       now=t0 + timedelta(seconds=180), duration=600.0)
    assert replay["duplicate"] is True
    assert replay["override_id"] == first["override_id"]
    assert replay["activated_at"] == orig_activated
    assert replay["expires_at"] == orig_expires
    assert _counts(store, "vent_override_events") == 1

    # Release, then a DELAYED release retry: original released_at kept.
    released = _release(sim, first["override_id"], event_id="dly-rel",
                        now=t0 + timedelta(seconds=240))
    assert released["duplicate"] is False
    orig_released = released["released_at"]
    rel_replay = _release(sim, first["override_id"], event_id="dly-rel",
                          now=t0 + timedelta(seconds=300))
    assert rel_replay["duplicate"] is True
    assert rel_replay["released_at"] == orig_released
    assert _counts(store, "vent_override_events") == 2

    # Delayed activation replay AFTER release: still the original record.
    after_rel = _activate(sim, event_id="dly-1",
                          now=t0 + timedelta(seconds=360))
    assert after_rel["duplicate"] is True
    assert after_rel["status"] == "released"
    assert after_rel["activated_at"] == orig_activated
    assert after_rel["expires_at"] == orig_expires
    assert after_rel["released_at"] == orig_released
    assert _counts(store, "vent_override_events") == 2

    # Changed-intent replays under the same event_id stay refused.
    with pytest.raises(VentSimulationError) as exc_a:
        _activate(sim, event_id="dly-1", now=t0 + timedelta(seconds=400),
                  duration=300.0)
    assert "different override activation payload" in str(exc_a.value)
    with pytest.raises(VentSimulationError) as exc_r:
        _release(sim, first["override_id"], event_id="dly-rel",
                 now=t0 + timedelta(seconds=400), operator="other")
    assert "different override release payload" in str(exc_r.value)

    # Restart: a fresh service instance over the same durable store.
    with store._connect() as conn:
        path = conn.execute("PRAGMA database_list").fetchone()[2]
    sim2 = VentSimulation(GreenhouseStore(path))
    replay2 = _activate(sim2, event_id="dly-1",
                        now=t0 + timedelta(seconds=420))
    assert replay2["duplicate"] is True
    assert replay2["status"] == "released"
    rel2 = _release(sim2, first["override_id"], event_id="dly-rel",
                    now=t0 + timedelta(seconds=420))
    assert rel2["duplicate"] is True
    assert rel2["released_at"] == orig_released

    # Expiry: a fresh activation retried after expiry → duplicate with the
    # derived 'expired' status; the stored audit row is never rewritten.
    act2 = _activate(sim2, event_id="dly-2",
                     now=t0 + timedelta(seconds=500), duration=60.0)
    assert act2["duplicate"] is False
    after_exp = _activate(sim2, event_id="dly-2",
                          now=t0 + timedelta(seconds=600), duration=60.0)
    assert after_exp["duplicate"] is True
    assert after_exp["status"] == "expired"
    with store._connect() as conn:
        stored = conn.execute(
            "SELECT status FROM vent_overrides WHERE override_id=?",
            (act2["override_id"],)).fetchone()
    assert stored["status"] == "active"
    assert _counts(store, "vent_override_events") == 3


def test_replay_is_decided_before_reconciliation_side_effects():
    """An identical RETRY of an old activation event must return the
    duplicate from the durable event record WITHOUT running unrelated
    reconciliation side effects on lanes that changed since."""
    store, sim = _setup()
    _init(sim, window="a", event_id="rec-init")
    t0 = NOW + timedelta(seconds=600)
    act = _activate(sim, event_id="rec-1", now=t0, duration=600.0)
    # Free the scope, then create a fresh automatic operation whose
    # acknowledgment deadline (30 s) passes while the OLD activation
    # event is retried.
    _release(sim, act["override_id"], event_id="rec-rel",
             now=t0 + timedelta(seconds=10))
    op = _create(sim, t0 + timedelta(seconds=20), window="a",
                 event_id="rec-op")
    assert op["status"] == "awaiting_ack"

    # Retry of the original activation at t0+60: overdue by now, but the
    # replay is decided BEFORE reconciliation — the operation must stay
    # untouched in awaiting_ack.
    retry = _activate(sim, event_id="rec-1",
                      now=t0 + timedelta(seconds=60), duration=600.0)
    assert retry["duplicate"] is True
    with store._connect() as conn:
        status = conn.execute(
            "SELECT status FROM vent_simulation_operations "
            "WHERE operation_id=?", (op["operation_id"],)).fetchone()["status"]
    assert status == "awaiting_ack"
    # Only the original activate + release events exist (retry adds none).
    assert _counts(store, "vent_override_events") == 2


def test_fractional_expiry_boundary_uses_chronological_selection():
    """Effective override selection compares parsed datetimes
    chronologically: exact fractional-second expiry boundaries are
    expired, one microsecond earlier is active — regardless of the
    stored timestamp format ('Z' vs '+00:00', omitted fractions)."""
    store, sim = _setup()
    # _active_override_conn takes NORMALIZED scope parts (lowercase).
    farm_n, plot_n = FARM, PLOT.lower()

    # Microsecond-precision boundary.
    t0 = NOW + timedelta(seconds=600, microseconds=500000)
    act = _activate(sim, event_id="frac-1", now=t0, duration=600.0)
    expires = t0 + timedelta(seconds=600)  # .500000 boundary
    with store._connect() as conn:
        assert sim._active_override_conn(
            conn, farm_n, plot_n, window_n="a",
            at=expires - timedelta(microseconds=1)) is not None
        assert sim._active_override_conn(
            conn, farm_n, plot_n, window_n="a", at=expires) is None
        assert sim._active_override_conn(
            conn, farm_n, plot_n, window_n="a",
            at=expires + timedelta(microseconds=1)) is None

    # Whole-second boundary (isoformat omits the fraction entirely).
    t1 = NOW + timedelta(seconds=700)
    _activate(sim, event_id="frac-2", window="b", now=t1, duration=600.0)
    exp_b = t1 + timedelta(seconds=600)
    with store._connect() as conn:
        assert sim._active_override_conn(
            conn, farm_n, plot_n, window_n="b",
            at=exp_b - timedelta(microseconds=1)) is not None
        assert sim._active_override_conn(
            conn, farm_n, plot_n, window_n="b", at=exp_b) is None

    # The SAME instant stored with a 'Z' offset (external writer form):
    # a lexicographic compare would mis-order 'Z' against '+00:00' at
    # the boundary; chronological parsing must not.
    z_ts = (expires.astimezone(timezone.utc)
            .strftime("%Y-%m-%dT%H:%M:%S.%f") + "Z")
    with store._connect() as conn:
        conn.execute(
            "UPDATE vent_overrides SET expires_at=? WHERE override_id=?",
            (z_ts, act["override_id"]))
        assert sim._active_override_conn(
            conn, farm_n, plot_n, window_n="a",
            at=expires - timedelta(microseconds=1)) is not None
        assert sim._active_override_conn(
            conn, farm_n, plot_n, window_n="a", at=expires) is None


def test_r3_release_scope_gate_precedes_replay_and_never_mutates():
    store, sim = _setup()
    oid = "vent-ovr-r3-scope"
    with pytest.raises(VentSimulationError) as unknown:
        _release(sim, oid, event_id="r3-release")
    active = _activate(sim, event_id="r3-scope")
    assert active["override_id"] == oid
    for changes in ({"farm": "foreign"}, {"plot": "foreign"},
                    {"window": "b"}, {"window": "group"}):
        with pytest.raises(VentSimulationError) as foreign:
            _release(sim, oid, event_id="r3-release", **changes)
        assert str(foreign.value) == str(unknown.value)
        assert sim.get_override(oid, now=NOW)["version"] == 1
        assert len(_events(store, oid)) == 1
    released = _release(sim, oid, event_id="r3-release", expected_version=1,
                        farm=f" {FARM.upper()} ", plot=f" {PLOT.upper()} ",
                        window=" A ")
    assert released["version"] == 2
    with pytest.raises(VentSimulationError) as foreign_replay:
        _release(sim, oid, event_id="r3-release", expected_version=1,
                 window="b")
    assert str(foreign_replay.value) == str(unknown.value)
    assert len(_events(store, oid)) == 2


@pytest.mark.parametrize("version", [None, True, False, 1.0, 1.5, "1", 0, -1])
def test_r3_release_service_expected_version_is_strict(version):
    store, sim = _setup()
    oid = _activate(sim)["override_id"]
    with pytest.raises(VentSimulationError, match="expected_version"):
        _release(sim, oid, expected_version=version)
    assert sim.get_override(oid, now=NOW)["version"] == 1
    assert len(_events(store, oid)) == 1


@pytest.mark.parametrize("legacy_fingerprint", [False, True])
@pytest.mark.parametrize("legacy_no_version", [False, True])
def test_r3_historical_release_replays_without_rewriting(legacy_fingerprint, legacy_no_version):
    import json
    from services.vent_simulation import _fingerprint, _override_release_intent

    store, sim = _setup()
    oid = _activate(sim, event_id="r3-historical")["override_id"]
    original = _release(sim, oid, event_id="r3-historical-release", expected_version=1)
    with store._connect() as conn:
        raw = conn.execute("SELECT payload FROM vent_override_events WHERE event_id=?",
                           ("r3-historical-release",)).fetchone()[0]
        payload = json.loads(raw)
        for key in ("farm", "plot", "scope"):
            payload["request"].pop(key)
        if legacy_no_version:
            payload["request"]["expected_version"] = None
        intent = payload["request"] if legacy_fingerprint else _override_release_intent(payload["request"])
        payload["fingerprint"] = _fingerprint(intent)
        raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, allow_nan=False)
        conn.execute("UPDATE vent_override_events SET payload=? WHERE event_id=?",
                     (raw, "r3-historical-release"))
        conn.commit()
    sim2 = VentSimulation(store)
    replay = _release(sim2, oid, event_id="r3-historical-release", expected_version=1,
                      now=NOW + timedelta(seconds=700))
    assert replay["duplicate"] is True
    assert replay["released_at"] == original["released_at"]
    with pytest.raises(VentSimulationError, match="different override release payload"):
        _release(sim2, oid, event_id="r3-historical-release", expected_version=2,
                 now=NOW + timedelta(seconds=700))
    with store._connect() as conn:
        assert conn.execute("SELECT payload FROM vent_override_events WHERE event_id=?",
                            ("r3-historical-release",)).fetchone()[0] == raw
    assert len(_events(store, oid)) == 2
