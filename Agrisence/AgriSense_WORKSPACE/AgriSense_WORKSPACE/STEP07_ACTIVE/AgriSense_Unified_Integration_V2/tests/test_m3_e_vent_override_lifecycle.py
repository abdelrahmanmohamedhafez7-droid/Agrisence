"""CP04A increment 2 — persistent manual override lifecycle.

Durable activation/release/expiry with unique identity, explicit scope
(never a silent windowless default), declared operator context, bounded
duration, double simulation opt-in, idempotent replay, transactional
persistence, restart recovery and preserved history/audit — all with
physical actuation disabled on every path.
"""
from __future__ import annotations

import math
from datetime import timedelta

import pytest

from services.persistence import GreenhouseStore
from services.vent_contracts import (
    VENT_OVERRIDE_MAX_DURATION_S,
    VENT_OVERRIDE_SCOPES,
)
from services.vent_simulation import VentSimulation, VentSimulationError
from test_m3_e_vent_dual_window import FARM, PLOT, NOW, _setup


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
             simulation=True, simulation_confirmed=True):
    return sim.release_override(
        override_id=override_id, event_id=event_id, now=now, operator=operator,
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
