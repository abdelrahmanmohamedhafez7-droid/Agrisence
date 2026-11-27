"""CP04A increment 3 — override authority and interlocks.

Manual authority supersedes automatic recommendations but never hard
safety; covered scopes refuse new automatic movement while the automatic
advisory stays visible; overlapping scopes are rejected deterministically;
pending automatic operations are invalidated atomically at activation
while in-flight movements defer activation honestly; manual operations are
bound to override id/version and revalidated at movement start; expired or
released authority permits no new movement while started operations
complete honestly; window feedback stays independent; nothing here ever
issues a physical command.
"""
from __future__ import annotations

from datetime import timedelta

import pytest

from services.vent_contracts import VentContractError
from services.vent_simulation import VentSimulationError
from services.vent_controller import evaluate_vent_decision
from test_m3_e_vent_dual_window import (
    FARM, PLOT, NOW, AGE_OPEN, _setup, _init, _create, _tr, _start_evidence,
)
from test_m3_e_vent_controller import _mk_read

T = NOW + timedelta(seconds=AGE_OPEN)


def _weather_for(plot=PLOT, ts=T, hazard="clear"):
    return {
        "hazard_state": hazard, "quality": "ok",
        "timestamp": ts.isoformat(), "provenance": "synthetic_fixture",
        "scope": {"farm": FARM, "plot": plot},
        "wind_speed_m_s": 2.0, "rain_mm": 0.0,
    }


def _activate(sim, *, event_id="a1", window="a", plot=PLOT, position="open",
              duration=600.0, now=T, **extra):
    kwargs = dict(
        farm=FARM, plot=plot, window=window, requested_position=position,
        operator="sim-operator", reason="authority test", duration_s=duration,
        event_id=event_id, now=now, simulation=True, simulation_confirmed=True,
    )
    kwargs.update(extra)
    return sim.activate_override(**kwargs)


def _release(sim, override_id, *, event_id="r1", now=T, window="a",
             plot=PLOT, farm=FARM):
    return sim.release_override(
        override_id=override_id, event_id=event_id, now=now,
        farm=farm, plot=plot, window=window, expected_version=1,
        simulation=True, simulation_confirmed=True)


def _auto_create(sim, *, window="a", plot=PLOT, now=T, event_id="auto-1",
                 hot=True, weather=None, **extra):
    kwargs = dict(
        event_id=event_id, farm=FARM, plot=plot, window=window,
        now=now, hot=hot, simulation=True, simulation_confirmed=True,
    )
    if weather is not None:
        kwargs["weather_safety"] = weather
    kwargs.update(extra)
    return _create(sim, **kwargs)


def _manual_create(sim, override_id, *, window="a", plot=PLOT, now=T,
                   event_id="man-1", hot=True, weather=None, **extra):
    kwargs = dict(
        event_id=event_id, farm=FARM, plot=plot, window=window,
        manual_override_id=override_id,
        now=now, hot=hot, simulation=True, simulation_confirmed=True,
    )
    # Neutral climate demonstrates demand supersession without defeating cold protection.
    if not hot:
        kwargs["air_t"] = _mk_read(26.0, "°C", now)
    if weather is not None:
        kwargs["weather_safety"] = weather
    kwargs.update(extra)
    return _create(sim, **kwargs)


def _op_row(store, operation_id):
    with store._connect() as conn:
        row = conn.execute(
            "SELECT status, version, payload FROM vent_simulation_operations "
            "WHERE operation_id=?", (operation_id,)).fetchone()
    return row


# ---------------------------------------------------------------------------
# Automatic vs manual authority
# ---------------------------------------------------------------------------

def test_automatic_create_blocked_under_override_advisory_stays_visible():
    """A covering override refuses new automatic movement in its scope,
    while the automatic advisory evaluation remains fully available."""
    store, sim = _setup()
    _init(sim, window="a", event_id="i-a")
    ovr = _activate(sim, event_id="ov-a", window="a")

    with pytest.raises(VentSimulationError) as exc:
        _auto_create(sim, window="a", event_id="auto-x")
    assert "under manual override" in str(exc.value)
    assert "advisory remains available" in str(exc.value)

    # Advisory visibility: the controller still computes the automatic
    # recommendation for the scope (overrides never poison the advisory).
    proj = sim.controller_input_projection(FARM, PLOT, window="a", now=T)
    decision = evaluate_vent_decision(
        crop="tomato", stage="vegetative",
        local_dt=T, environment="greenhouse",
        air_t=_mk_read(30.5, "°C", now=T), air_rh=_mk_read(70.0, "%RH", now=T),
        outside_t=_mk_read(25.0, "°C", now=T),
        outside_rh=_mk_read(55.0, "%RH", now=T),
        reported_state=proj, weather_safety=_weather_for(),
        farm=FARM, plot=PLOT, window="a", reference_now=T,
    )
    assert decision["status"] == "recommend_open"
    assert decision["safe_to_move"] is True

    # After release the same automatic create succeeds (fresh evaluation).
    _release(sim, ovr["override_id"], event_id="rel-x")
    op = _auto_create(sim, window="a", event_id="auto-y")
    assert op["status"] == "awaiting_ack"
    assert op.get("manual") is not True


def test_override_scope_coverage_matrix():
    """'group' covers both windows (legacy lane untouched); a window
    override covers exactly its window."""
    store, sim = _setup()
    _init(sim, window="a", event_id="m-ia")
    _init(sim, window="b", event_id="m-ib")
    _init(sim, window=None, event_id="m-il")   # legacy lane

    _activate(sim, event_id="m-group", window="group", plot=PLOT)
    for window in ("a", "b"):
        with pytest.raises(VentSimulationError) as exc:
            _auto_create(sim, window=window, event_id=f"m-auto-{window}")
        assert "under manual override" in str(exc.value)
    # Legacy lane is outside override coverage.
    legacy_op = _auto_create(sim, window=None, event_id="m-auto-legacy")
    assert legacy_op["status"] == "awaiting_ack"

    # Window override: only its own window is blocked.
    _release(sim, "vent-ovr-m-group", event_id="m-rel-group", window="group")
    _activate(sim, event_id="m-wa", window="a", plot=PLOT)
    with pytest.raises(VentSimulationError):
        _auto_create(sim, window="a", event_id="m-auto-a2")
    b_op = _auto_create(sim, window="b", event_id="m-auto-b2")
    assert b_op["status"] == "awaiting_ack"


def test_manual_supersedes_recommendation_but_never_hard_safety():
    """Neutral climate does not recommend opening, but a safe override can.
    Hard safety (dwell, trust, weather) still refuses manual movement."""
    store, sim = _setup()
    _init(sim, window="a", event_id="s-ia")
    _init(sim, window="b", event_id="s-ib")

    # Automatic create under the SAME neutral evidence is refused for the
    # overridden scope (authorization, not advisory).
    _activate(sim, event_id="s-ov", window="a", position="open")
    with pytest.raises(VentSimulationError) as exc:
        _auto_create(sim, window="a", event_id="s-auto", hot=False,
                     air_t=_mk_read(26.0, "°C", T))
    assert "under manual override" in str(exc.value)

    # Manual supersedes the recommendation on window b: neutral climate would
    # never recommend opening, yet the override-author manual op succeeds.
    _activate(sim, event_id="s-ovb", window="b", position="open")
    # automatic on b refused by its override:
    with pytest.raises(VentSimulationError) as exc:
        _auto_create(sim, window="b", event_id="s-autob", hot=False,
                     air_t=_mk_read(26.0, "°C", T))
    assert "under manual override" in str(exc.value)
    # manual on b succeeds with neutral evidence (recommendation superseded):
    man = _manual_create(sim, "vent-ovr-s-ovb", window="b", event_id="s-manb",
                         hot=False)
    assert man["status"] == "awaiting_ack"
    assert man["manual"] is True
    assert man["override_id"] == "vent-ovr-s-ovb"
    assert man["desired_state"] == "open"

    # Hard safety 1: fresh initialization → dwell/anti-chatter blocks the
    # manual movement (no settled history yet).
    store2, sim2 = _setup()
    sim2.initialize_state(FARM, "P-9", window="a", state="closed",
                          quality="ok",
                          initialization_evidence={
                              "provenance": "synthetic_fixture",
                              "synthetic": True},
                          event_id="s-p9-init", simulation=True,
                          simulation_confirmed=True, now=T)
    t_fresh = T + timedelta(seconds=1)
    ovr2 = _activate(sim2, event_id="s-p9-ov", window="a", plot="P-9",
                     duration=600.0, now=t_fresh)
    with pytest.raises(VentSimulationError) as exc:
        _manual_create(sim2, ovr2["override_id"], window="a", plot="P-9",
                       now=t_fresh, event_id="s-p9-man", hot=False,
                       weather=_weather_for(plot="P-9", ts=t_fresh))
    assert "hard safety not satisfied" in str(exc.value)
    assert "dwell" in str(exc.value) or "anti-chatter" in str(exc.value)

    # Hard safety 2: adverse weather refuses manual movement.
    store3, sim3 = _setup()
    _init(sim3, window="a", event_id="s-w-init")
    ovr3 = _activate(sim3, event_id="s-w-ov", window="a")
    with pytest.raises(VentSimulationError) as exc:
        _manual_create(sim3, ovr3["override_id"], window="a",
                       event_id="s-w-man", hot=False,
                       weather=_weather_for(hazard="adverse"))
    assert "hard safety not satisfied" in str(exc.value)
    assert "weather" in str(exc.value)

    # Hard safety 3: untrusted position refuses manual movement.
    store4, sim4 = _setup()
    sim4.initialize_state(FARM, "P-8", window="a", state="closed",
                          quality="uncertain",
                          initialization_evidence={
                              "provenance": "synthetic_fixture",
                              "synthetic": True},
                          event_id="s-p8-init", simulation=True,
                          simulation_confirmed=True, now=NOW)
    ovr4 = _activate(sim4, event_id="s-p8-ov", window="a", plot="P-8",
                     now=T)
    with pytest.raises(VentSimulationError) as exc:
        _manual_create(sim4, ovr4["override_id"], window="a", plot="P-8",
                       now=T, event_id="s-p8-man", hot=False,
                       weather=_weather_for(plot="P-8", ts=T))
    assert "hard safety not satisfied" in str(exc.value)
    assert "trusted" in str(exc.value)


# ---------------------------------------------------------------------------
# Activation interlocks: invalidation, deferral, overlaps
# ---------------------------------------------------------------------------

def test_activation_atomically_invalidates_pending_automatic_ops():
    store, sim = _setup()
    _init(sim, window="a", event_id="v-ia")
    op = _auto_create(sim, window="a", event_id="v-auto")
    op_id = op["operation_id"]
    assert _op_row(store, op_id)["status"] == "awaiting_ack"

    ovr = _activate(sim, event_id="v-ov", window="a")
    assert ovr["status"] == "active"

    row = _op_row(store, op_id)
    assert row["status"] == "cancelled"
    assert row["version"] == 2
    import json
    payload = json.loads(row["payload"])
    assert payload.get("cancellation_reason") == \
        "superseded by manual override activation"
    # The supersede event is recorded against the operation.
    with store._connect() as conn:
        ev = conn.execute(
            "SELECT event_type FROM vent_simulation_events "
            "WHERE event_id=?", (f"{op['created_by_event_id'] and 'v-ov'}"
                                 f":supersede:{op_id}",)).fetchone()
        if ev is None:
            ev = conn.execute(
                "SELECT event_type FROM vent_simulation_events "
                "WHERE operation_id=? AND event_type='cancel'",
                (op_id,)).fetchone()
    assert ev is not None and ev["event_type"] == "cancel"


def test_activation_defers_in_flight_movement_honestly():
    store, sim = _setup()
    _init(sim, window="a", event_id="f-ia")
    op = _auto_create(sim, window="a", event_id="f-auto")
    op_id = op["operation_id"]
    _tr(sim, op_id, "f-ack", "acknowledge", 1, window="a", now=T)
    _tr(sim, op_id, "f-start", "movement_start", 2, window="a", now=T,
        **_start_evidence(T))
    assert _op_row(store, op_id)["status"] == "moving"

    with pytest.raises(VentSimulationError) as exc:
        _activate(sim, event_id="f-ov", window="a")
    assert "deferred" in str(exc.value)
    assert "in-flight" in str(exc.value)
    assert "pretended stopped" in str(exc.value)

    # The moving operation is untouched and NO override row exists.
    row = _op_row(store, op_id)
    assert row["status"] == "moving"
    assert row["version"] == 3
    with store._connect() as conn:
        n = conn.execute("SELECT COUNT(*) FROM vent_overrides").fetchone()[0]
    assert n == 0


def test_overlapping_scopes_rejected_windows_disjoint():
    store, sim = _setup()
    _init(sim, window="a", event_id="o-ia")
    _init(sim, window="b", event_id="o-ib")

    _activate(sim, event_id="o-a", window="a")
    # group overlaps the active window override — rejected both ways.
    with pytest.raises(VentSimulationError) as exc:
        _activate(sim, event_id="o-group", window="group")
    assert "overlapping manual override" in str(exc.value)
    assert "group overlaps every window" in str(exc.value)

    # Window b is disjoint from window a — allowed.
    ovr_b = _activate(sim, event_id="o-b", window="b")
    assert ovr_b["scope"] == "b"
    # group now overlaps BOTH — still rejected.
    with pytest.raises(VentSimulationError) as exc:
        _activate(sim, event_id="o-group2", window="group")
    assert "overlapping manual override" in str(exc.value)

    # Same-scope duplicate still rejected.
    with pytest.raises(VentSimulationError):
        _activate(sim, event_id="o-a2", window="a")


# ---------------------------------------------------------------------------
# Binding at start, honest completion, fresh evaluation, independence
# ---------------------------------------------------------------------------

def test_manual_binding_revalidated_at_movement_start():
    """Release between create and start refuses the start; expiry too."""
    store, sim = _setup()
    _init(sim, window="a", event_id="b-ia")
    ovr = _activate(sim, event_id="b-ov", window="a", duration=600.0)
    man = _manual_create(sim, ovr["override_id"], window="a",
                         event_id="b-man", hot=False)
    op_id = man["operation_id"]
    _tr(sim, op_id, "b-ack", "acknowledge", 1, window="a", now=T)

    # Released between create and start → no new movement.
    _release(sim, ovr["override_id"], event_id="b-rel")
    with pytest.raises(VentSimulationError) as exc:
        _tr(sim, op_id, "b-start", "movement_start", 2, window="a", now=T,
            **_start_evidence(T))
    assert "released" in str(exc.value) or "no new movement" in str(exc.value)
    assert _op_row(store, op_id)["status"] == "acknowledged"

    # Expired between create and start → no new movement.
    store2, sim2 = _setup()
    _init(sim2, window="a", event_id="b2-ia")
    # Override expires at T+10s — BEFORE the 30s acknowledgment deadline
    # of the operation, so the op is still honestly awaiting when the
    # start revalidation refuses the expired authority.
    ovr2 = _activate(sim2, event_id="b2-ov", window="a", duration=10.0)
    man2 = _manual_create(sim2, ovr2["override_id"], window="a",
                          event_id="b2-man", hot=False)
    _tr(sim2, man2["operation_id"], "b2-ack", "acknowledge", 1, window="a",
        now=T)
    t_late = T + timedelta(seconds=11)
    with pytest.raises(VentSimulationError) as exc:
        _tr(sim2, man2["operation_id"], "b2-start", "movement_start", 2,
            window="a", now=t_late, **_start_evidence(t_late))
    assert "expired" in str(exc.value) or "no new movement" in str(exc.value)
    assert _op_row(store2, man2["operation_id"])["status"] == "acknowledged"


def test_started_manual_op_completes_honestly_after_release():
    store, sim = _setup()
    _init(sim, window="a", event_id="h-ia")
    ovr = _activate(sim, event_id="h-ov", window="a")
    man = _manual_create(sim, ovr["override_id"], window="a",
                         event_id="h-man", hot=False)
    op_id = man["operation_id"]
    _tr(sim, op_id, "h-ack", "acknowledge", 1, window="a", now=T)
    _tr(sim, op_id, "h-start", "movement_start", 2, window="a", now=T,
        **_start_evidence(T))
    assert _op_row(store, op_id)["status"] == "moving"

    # Release does NOT kill the started movement: it completes honestly.
    _release(sim, ovr["override_id"], event_id="h-rel")
    _tr(sim, op_id, "h-rp", "result_pending", 3, window="a", now=T)
    _tr(sim, op_id, "h-conf", "confirm", 4, window="a", now=T,
        reported_state="open", reported_quality="ok",
        evidence_timestamp=T.isoformat(), provenance="synthetic_fixture")
    row = _op_row(store, op_id)
    assert row["status"] == "confirmed"
    # ...but no NEW manual movement after release.
    with pytest.raises(VentSimulationError):
        _manual_create(sim, ovr["override_id"], window="a",
                       event_id="h-man2", hot=False)


def test_fresh_automatic_evaluation_after_release_no_stale_replay():
    store, sim = _setup()
    _init(sim, window="a", state="open", event_id="n-ia")
    ovr = _activate(sim, event_id="n-ov", window="a", position="closed")
    with pytest.raises(VentSimulationError):
        _auto_create(sim, window="a", event_id="n-auto-hot", hot=True)
    _release(sim, ovr["override_id"], event_id="n-rel")
    # Fresh evaluation with CURRENT (cool) evidence: closes the open vent.
    op = _auto_create(sim, window="a", event_id="n-auto-cool", hot=False)
    assert op["status"] == "awaiting_ack"
    assert op["desired_state"] == "closed"


def test_window_independence_and_group_override_views():
    store, sim = _setup()
    _init(sim, window="a", event_id="w-ia")
    _init(sim, window="b", event_id="w-ib")
    _activate(sim, event_id="w-ov", window="a")

    # Window independence: window b still authorizes automatic movement.
    op_b = _auto_create(sim, window="b", event_id="w-b")
    assert op_b["status"] == "awaiting_ack"

    # Group projection: per-window override truth (partial outcome).
    group = sim.project_state(FARM, PLOT, now=T)
    assert group.get("group") is True or "windows" in group
    views = group["manual_override"]
    assert views["a"] is not None
    assert views["a"]["override_id"] == "vent-ovr-w-ov"
    assert views["b"] is None
    # Window lane reports surface the same per-window override truth.
    lane_a = sim.project_state(FARM, PLOT, window="a", now=T)
    assert lane_a["manual_override"]["override_id"] == "vent-ovr-w-ov"
    lane_b = sim.project_state(FARM, PLOT, window="b", now=T)
    assert lane_b["manual_override"] is None


def test_no_physical_actuation_on_manual_authority_paths():
    """Every manual-authority path keeps control_enabled/hardware_actuated
    false and never leaves the simulation boundary."""
    store, sim = _setup()
    _init(sim, window="a", event_id="x-ia")
    ovr = _activate(sim, event_id="x-ov", window="a")
    assert ovr["control_enabled"] is False
    assert ovr["hardware_actuated"] is False

    man = _manual_create(sim, ovr["override_id"], window="a",
                         event_id="x-man", hot=False)
    snap = man["authorization_snapshot"]
    assert snap["simulation"] is True and snap["simulation_confirmed"] is True
    assert snap["authoring"] == "server_recomputed_vent_decision"
    assert snap["manual_override"]["override_id"] == ovr["override_id"]

    op_id = man["operation_id"]
    _tr(sim, op_id, "x-ack", "acknowledge", 1, window="a", now=T)
    _tr(sim, op_id, "x-start", "movement_start", 2, window="a", now=T,
        **_start_evidence(T))
    _tr(sim, op_id, "x-rp", "result_pending", 3, window="a", now=T)
    _tr(sim, op_id, "x-conf", "confirm", 4, window="a", now=T,
        reported_state="open", reported_quality="ok",
        evidence_timestamp=T.isoformat(), provenance="synthetic_fixture")
    read = sim.get_override(ovr["override_id"], now=T)
    assert read["control_enabled"] is False
    assert read["hardware_actuated"] is False
    released = _release(sim, ovr["override_id"], event_id="x-rel")
    assert released["control_enabled"] is False
    assert released["hardware_actuated"] is False


# --- CP04A-R1 hard-safety correction ---------------------------------------
# Defect reproduced: manual creation previously succeeded while the
# consolidated verdict omitted measurement validity/freshness/quality and
# the active-operation/projection facts, so a manual movement could
# bypass evidence the automatic path refused. These tests pin the
# correction: manual creation AND movement-start must fail the SAME
# hard-safety requirements, while legitimate manual movement with valid
# evidence keeps working.

def test_r1_manual_never_bypasses_measurement_validity_freshness_or_quality():
    store, sim = _setup()
    _init(sim, window="a", event_id="r1-init")
    ovr = _activate(sim, event_id="r1-ov", window="a")
    stale = NOW - timedelta(seconds=7200)  # well beyond INDOOR_MAX_AGE_S

    # Contrast (existing behavior): the automatic lane stays blocked on the
    # identical stale evidence.
    _init(sim, window="b", event_id="r1-ib")
    with pytest.raises(VentSimulationError) as exc_auto:
        _create(sim, now=T, window="b",
                air_t=_mk_read(20.0, "°C", stale),
                air_rh=_mk_read(70.0, "%RH", stale))
    assert "not an eligible movement recommendation" in str(exc_auto.value)

    # Corrected: manual creation is refused by the hard-safety verdict.
    with pytest.raises(VentSimulationError) as exc_stale:
        _create(sim, now=T, manual_override_id=ovr["override_id"],
                window="a", event_id="r1-stale",
                air_t=_mk_read(20.0, "°C", stale),
                air_rh=_mk_read(70.0, "%RH", stale))
    assert "hard safety not satisfied" in str(exc_stale.value)
    assert "indoor temperature evidence invalid" in str(exc_stale.value)

    # Invalid quality (uncertain) indoor evidence is equally hard-blocked.
    with pytest.raises(VentSimulationError) as exc_quality:
        _create(sim, now=T, manual_override_id=ovr["override_id"],
                window="a", event_id="r1-quality",
                air_rh={"unit": "%RH", "value": 70.0,
                        "quality": "uncertain",
                        "timestamp": T.isoformat(),
                        "provenance": "synthetic_fixture"})
    assert "hard safety not satisfied" in str(exc_quality.value)
    assert "indoor humidity evidence invalid" in str(exc_quality.value)

    # Provided-but-stale outdoor evidence is a validity failure too.
    with pytest.raises(VentSimulationError) as exc_outside:
        _create(sim, now=T, manual_override_id=ovr["override_id"],
                window="a", event_id="r1-outside",
                air_t=_mk_read(21.0, "°C", T),
                outside_t=_mk_read(28.0, "°C", stale))
    assert "hard safety not satisfied" in str(exc_outside.value)
    assert "outdoor temperature evidence invalid" in str(exc_outside.value)

    # Stale weather evidence stays ineligible for movement.
    with pytest.raises(VentSimulationError) as exc_weather:
        _create(sim, now=T, manual_override_id=ovr["override_id"],
                window="a", event_id="r1-weather",
                air_t=_mk_read(21.0, "°C", T),
                weather_safety=_weather_for(ts=stale))
    assert "hard safety not satisfied" in str(exc_weather.value)
    assert "weather safety is not eligible" in str(exc_weather.value)

    # Preserve legitimate manual movement: all requirements satisfied.
    ok = _create(sim, now=T, manual_override_id=ovr["override_id"],
                 window="a", event_id="r1-ok",
                 air_t=_mk_read(26.0, "°C", T))
    assert ok["manual"] is True and ok["status"] == "awaiting_ack"


def test_r1_manual_movement_start_revalidates_measurement_safety():
    store, sim = _setup()
    _init(sim, window="a", event_id="r1s-init")
    ovr = _activate(sim, event_id="r1s-ov", window="a")
    op = _create(sim, now=T, manual_override_id=ovr["override_id"],
                 window="a", event_id="r1s-create",
                 air_t=_mk_read(26.0, "°C", T))
    _tr(sim, op["operation_id"], "r1s-ack", "acknowledge", 1, window="a",
        now=T)
    stale = NOW - timedelta(seconds=7200)

    # Start with stale measurements: the same verdict refuses the start
    # and the operation stays acknowledged.
    with pytest.raises(VentSimulationError) as exc:
        sim.start_operation(
            event_id="r1s-start", operation_id=op["operation_id"],
            farm=FARM, plot=PLOT, window="a", expected_version=2,
            air_t=_mk_read(21.0, "°C", stale),
            air_rh=_mk_read(70.0, "%RH", T),
            outside_t=_mk_read(25.0, "°C", T),
            outside_rh=_mk_read(55.0, "%RH", T),
            weather_safety=_weather_for(),
            simulation=True, simulation_confirmed=True,
            now=T + timedelta(seconds=2))
    assert "safety revalidation failed" in str(exc.value)
    assert _op_row(store, op["operation_id"])["status"] == "acknowledged"


def test_r1_verdict_includes_projection_active_operation_and_measurement_facts():
    store, sim = _setup()
    _init(sim, window="a", event_id="r1v-init")
    # An active automatic operation on the resource (hot evidence so the
    # automatic lane actually creates it).
    _auto_create(sim, window="a", event_id="r1v-auto")

    # Direct evaluation: the projection/active-operation fact is part of
    # the consolidated hard-safety verdict.
    proj = sim.controller_input_projection(FARM, PLOT, window="a", now=T)
    decision = evaluate_vent_decision(
        crop="tomato", stage="vegetative", local_dt=T,
        environment="greenhouse",
        air_t=_mk_read(22.0, "°C", now=T), air_rh=_mk_read(60.0, "%RH", now=T),
        outside_t=_mk_read(28.0, "°C", now=T),
        outside_rh=_mk_read(50.0, "%RH", now=T),
        reported_state=proj, weather_safety=_weather_for(),
        farm=FARM, plot=PLOT, window="a", reference_now=T)
    assert decision["safety_blocked"] is True
    assert decision["safety_reasons"], decision["safety_reasons"]

    # And stale measurement facts surface in the same verdict.
    stale = NOW - timedelta(seconds=7200)
    decision_stale = evaluate_vent_decision(
        crop="tomato", stage="vegetative", local_dt=T,
        environment="greenhouse",
        air_t=_mk_read(22.0, "°C", now=stale),
        air_rh=_mk_read(60.0, "%RH", now=stale),
        outside_t=_mk_read(28.0, "°C", now=T),
        outside_rh=_mk_read(50.0, "%RH", now=T),
        reported_state=proj, weather_safety=_weather_for(),
        farm=FARM, plot=PLOT, window="a", reference_now=T)
    assert decision_stale["safety_blocked"] is True
    assert any("indoor temperature evidence invalid" in r
               for r in decision_stale["safety_reasons"])

    # Creation-level enforcement on the same resource: the active
    # operation refuses a new movement before any manual path can run.
    with pytest.raises(VentSimulationError) as exc_conflict:
        _create(sim, now=T, window="a", event_id="r1v-dup")
    assert "already exists" in str(exc_conflict.value)


def test_r3_manual_create_foreign_authority_matches_unknown_error():
    store, sim = _setup()
    _init(sim, window="a", event_id="r3-init")
    oid = "vent-ovr-r3-foreign"
    with pytest.raises(VentSimulationError) as unknown:
        _manual_create(sim, oid, event_id="r3-missing")
    _activate(sim, event_id="r3-foreign", plot="foreign-secret")
    with pytest.raises(VentSimulationError) as foreign:
        _manual_create(sim, oid, event_id="r3-foreign-create")
    assert str(foreign.value) == str(unknown.value)
    assert "foreign-secret" not in str(foreign.value)
    oid2 = "vent-ovr-r3-other-window"
    with pytest.raises(VentSimulationError) as unknown_window:
        _manual_create(sim, oid2, event_id="r3-missing-window")
    _activate(sim, event_id="r3-other-window", window="b")
    with pytest.raises(VentSimulationError) as foreign_window:
        _manual_create(sim, oid2, event_id="r3-foreign-window")
    assert str(foreign_window.value) == str(unknown_window.value)


@pytest.mark.parametrize("first", ["activation", "create"])
def test_closure_concurrent_activation_and_auto_create_are_serialized(first, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from services.persistence import GreenhouseStore
    from services.vent_simulation import VentSimulation

    store, activation_sim = _setup()
    _init(activation_sim, window="a", event_id="race-init")
    with store._connect() as conn:
        path = conn.execute("PRAGMA database_list").fetchone()[2]
    create_sim = VentSimulation(GreenhouseStore(path))
    locked, resume, competitor_started = Event(), Event(), Event()

    if first == "activation":
        original = activation_sim._override_replay_or_none

        def hold(conn, **kwargs):
            if conn.in_transaction:
                locked.set()
                assert resume.wait(10), "test timed out holding activation transaction"
            return original(conn, **kwargs)

        monkeypatch.setattr(activation_sim, "_override_replay_or_none", hold)
    else:
        original = create_sim._active_override_conn

        def hold(conn, *args, **kwargs):
            if conn.in_transaction and not locked.is_set():
                locked.set()
                assert resume.wait(10), "test timed out holding create transaction"
            return original(conn, *args, **kwargs)

        monkeypatch.setattr(create_sim, "_active_override_conn", hold)

    def activate():
        return _activate(activation_sim, event_id="race-override")

    def create():
        return _auto_create(create_sim, event_id="race-auto")

    def competing(fn):
        competitor_started.set()
        return fn()

    with ThreadPoolExecutor(max_workers=2) as executor:
        leader = executor.submit(activate if first == "activation" else create)
        try:
            assert locked.wait(10), "leader never acquired its transaction"
            follower = executor.submit(competing, create if first == "activation" else activate)
            assert competitor_started.wait(10)
        finally:
            resume.set()
        if first == "activation":
            assert leader.result(timeout=15)["status"] == "active"
            with pytest.raises(VentSimulationError, match="under manual override"):
                follower.result(timeout=15)
        else:
            op = leader.result(timeout=15)
            assert follower.result(timeout=15)["status"] == "active"
            row = _op_row(store, op["operation_id"])
            assert (row["status"], row["version"]) == ("cancelled", 2)

    with store._connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM vent_overrides").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM vent_simulation_operations WHERE status IN ('awaiting_ack', 'acknowledged', 'moving', 'result_pending')").fetchone()[0] == 0
        cancels = conn.execute("SELECT COUNT(*) FROM vent_simulation_events WHERE event_type='cancel'").fetchone()[0]
        assert cancels == (1 if first == "create" else 0)


def test_closure_activation_failure_rolls_back_operation_and_audit():
    import sqlite3

    store, sim = _setup()
    _init(sim, window="a", event_id="rollback-init")
    op = _auto_create(sim, event_id="rollback-auto")
    tables = ("vent_simulation_states", "vent_simulation_operations",
              "vent_simulation_events", "vent_overrides", "vent_override_events")
    with store._connect() as conn:
        conn.execute("""CREATE TRIGGER fail_override_audit BEFORE INSERT ON vent_override_events
                        BEGIN SELECT RAISE(ABORT, 'injected audit failure'); END""")
        conn.commit()
        before = {table: [tuple(r) for r in conn.execute(f"SELECT * FROM {table} ORDER BY rowid")]
                  for table in tables}
    with pytest.raises(sqlite3.IntegrityError, match="injected audit failure"):
        _activate(sim, event_id="rollback-override")
    with store._connect() as conn:
        after = {table: [tuple(r) for r in conn.execute(f"SELECT * FROM {table} ORDER BY rowid")]
                 for table in tables}
    assert after == before
    row = _op_row(store, op["operation_id"])
    assert (row["status"], row["version"]) == ("awaiting_ack", 1)


def test_cp04b3a_manual_cannot_open_against_cold_protection():
    store, sim = _setup()
    _init(sim, window="a", event_id="cp3-init")
    ovr = _activate(sim, event_id="cp3-override", window="a")
    with pytest.raises(VentSimulationError, match="hard safety"):
        _manual_create(sim, ovr["override_id"], event_id="cp3-create", hot=False,
                       air_t=_mk_read(20.0, "°C", T))


def test_cp04b3a_neutral_manual_override_remains_eligible_without_comms_claim():
    store, sim = _setup()
    _init(sim, window="a", event_id="cp3n-init")
    ovr = _activate(sim, event_id="cp3n-override")
    op = _manual_create(sim, ovr["override_id"], event_id="cp3n-create", hot=False)
    assert op["manual"] is True and op["status"] == "awaiting_ack"
    assert op["desired_state"] == "open"
    assert ovr["control_enabled"] is False
    assert ovr["hardware_actuated"] is False


@pytest.mark.parametrize("state,override_position,temp,rh,out_temp,out_rh", [
    ("open", "closed", 30, 70, 25, 40),  # close against cooling
    ("open", "closed", 21, 85, 23, 40),  # unresolved cold/humidity conflict
    ("closed", "open", 30, 85, 28.5, 100),  # humidity opportunity unsupported
])
def test_cp04b3a_manual_refuses_protective_conflict(state, override_position, temp, rh, out_temp, out_rh):
    store, sim = _setup()
    _init(sim, window="a", state=state, event_id="cp3c-init")
    ovr = _activate(sim, event_id="cp3c-override", position=override_position)
    with pytest.raises(VentSimulationError, match="hard safety"):
        _manual_create(sim, ovr["override_id"], event_id="cp3c-create",
                       air_t=_mk_read(temp, "°C", T), air_rh=_mk_read(rh, "%RH", T),
                       outside_t=_mk_read(out_temp, "°C", T),
                       outside_rh=_mk_read(out_rh, "%RH", T))
    with store._connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM vent_simulation_operations").fetchone()[0] == 0


def test_cp04b3a_manual_start_blocks_new_cold_protection():
    store, sim = _setup()
    _init(sim, window="a", event_id="cp3s-init")
    ovr = _activate(sim, event_id="cp3s-override")
    op = _manual_create(sim, ovr["override_id"], event_id="cp3s-create", hot=False)
    _tr(sim, op["operation_id"], "cp3s-ack", "acknowledge", 1, window="a", now=T)
    with pytest.raises(VentSimulationError, match="safety revalidation failed"):
        sim.start_operation(event_id="cp3s-start", operation_id=op["operation_id"],
            farm=FARM, plot=PLOT, window="a", expected_version=2,
            air_t=_mk_read(20, "°C", T), air_rh=_mk_read(70, "%RH", T),
            outside_t=_mk_read(23, "°C", T), outside_rh=_mk_read(40, "%RH", T),
            weather_safety=_weather_for(), simulation=True, simulation_confirmed=True,
            now=T + timedelta(seconds=1))
    assert _op_row(store, op["operation_id"])["status"] == "acknowledged"


@pytest.mark.parametrize("state,position,temp", [("closed", "open", 30), ("open", "closed", 21)])
def test_cp04b3a_manual_aligned_with_supported_protection(state, position, temp):
    store, sim = _setup()
    _init(sim, window="a", state=state, event_id="cp3a-init")
    ovr = _activate(sim, event_id="cp3a-override", position=position)
    op = _manual_create(sim, ovr["override_id"], event_id="cp3a-create",
                        air_t=_mk_read(temp, "°C", T), air_rh=_mk_read(70, "%RH", T),
                        outside_t=_mk_read(23, "°C", T), outside_rh=_mk_read(40, "%RH", T))
    assert op["status"] == "awaiting_ack"
    assert op["desired_state"] == position
    assert op["manual"] is True


def test_cp04b3a_manual_refuses_missing_outdoor_safety_evidence():
    _, sim = _setup()
    _init(sim, window="a", event_id="cp3m-init")
    ovr = _activate(sim, event_id="cp3m-override")
    with pytest.raises(VentSimulationError, match="hard safety"):
        _manual_create(sim, ovr["override_id"], event_id="cp3m-create", hot=False,
                       outside_rh=None)
