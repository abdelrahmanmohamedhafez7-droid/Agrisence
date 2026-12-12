"""F04 CP03 — G7: two independent windows through the real vent simulation.

The packet asks for two windows, A and B, driven through the *real* ``VentSimulation``
-- the accepted services-domain lifecycle, not a test double. The reason is that a
window simulator invented here could agree with itself and prove nothing. These
controls therefore drive ``services.vent_simulation.VentSimulation`` exactly as its
own historical suite does (``initialize_state`` -> ``create_operation`` ->
``assess_operation_safety``), and assert the properties F04 needs:

1. windows A and B are **separate resources**: their state, versions and operations do
   not leak into one another;
2. the **reported position is synthetic**. The owner inventory has SG90 servos only --
   there is no limit switch. So no control here may claim a measured stop; the
   simulation's own position evidence is the only position evidence, and it says so.
3. a **legitimate nighttime cooling demand can exist**. The crop profile's night band is
   genuinely cooler than its day band (tomato vegetative: night 16-22 C, day 24-29 C), so
   a 24 C night is *above* target and demands cooling. A blanket nighttime prohibition
   would be scientifically wrong, and these controls pin the correct behaviour.

No scientific threshold is changed here. The profiles are read, never written.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from rules.common import Reading
from services.vent_simulation import VentSimulation
from services.persistence import GreenhouseStore

FARM = 'farm-1'
PLOT = 'plot-1'
NOW = datetime(2026, 12, 4, 22, 0, tzinfo=timezone.utc)   # 22:00 -- night band


# --------------------------------------------------------------------------- #
# Fixture: the real store and the real simulation
# --------------------------------------------------------------------------- #
@pytest.fixture
def vent(tmp_path):
    db = tmp_path / 'vent.sqlite3'
    store = GreenhouseStore(db)
    return store, VentSimulation(store)


def _mk_read(value, unit, now):
    # The controller is strict: a dict is NOT a Reading, and it refuses rather than
    # coercing one. Use the domain type, exactly as the historical vent suite does.
    return Reading(value=value, unit=unit, timestamp=now, quality='ok',
                   source='synthetic_fixture')


def _weather(now, hazard='clear'):
    return {'hazard_state': hazard, 'quality': 'ok', 'timestamp': now.isoformat(),
            'provenance': 'synthetic_fixture', 'scope': {'farm': FARM, 'plot': PLOT},
            'wind_speed_m_s': 2.0, 'rain_mm': 0.0}


EARLIER = NOW - timedelta(hours=6)


def _init(sim, *, window, event_id, state='closed', now=NOW):
    """Initialize a lane with *history*.

    Dwell and anti-chatter gates are evaluated against the last confirmed transition.
    Initializing at the evaluation instant leaves that history missing, and the
    controller then refuses -- correctly -- rather than silently treating an unknown
    dwell as satisfied. Initializing earlier gives the lane a real age.
    """
    return sim.initialize_state(
        FARM, PLOT, state=state, quality='ok',
        initialization_evidence={'provenance': 'synthetic_fixture', 'synthetic': True},
        event_id=event_id, simulation=True, simulation_confirmed=True,
        window=window, now=now)


# =========================================================================== #
# G7_a — identity: two windows are two resources
# =========================================================================== #
def test_G7_a_windows_a_and_b_are_separate_resources(vent):
    store, sim = vent
    _init(sim, window='a', event_id='init-a')
    _init(sim, window='b', event_id='init-b')

    a = sim.project_state(FARM, PLOT, window='a', now=NOW)
    b = sim.project_state(FARM, PLOT, window='b', now=NOW)
    # Same logical state, but distinct identity: neither projection is the other's.
    assert a['window'] == 'a' and b['window'] == 'b'
    assert a['resource_key'] != b['resource_key'], (
        f'windows A and B resolved to the same resource key {a["resource_key"]!r}; '
        f'they would then move the same actuator')


# =========================================================================== #
# G7_b — independence: a transition in A does not move B
# =========================================================================== #
def test_G7_b_a_transition_in_one_window_does_not_disturb_the_other(vent):
    store, sim = vent
    _init(sim, window='a', event_id='init-a')
    _init(sim, window='b', event_id='init-b')

    before_b = sim.project_state(FARM, PLOT, window='b', now=NOW)
    _init_replay = None                                       # A is already initialized
    with pytest.raises(Exception):
        _init(sim, window='a', event_id='init-a-again', state='open')

    after_b = sim.project_state(FARM, PLOT, window='b', now=NOW)
    assert after_b['state_version'] == before_b['state_version'], (
        'an attempted change to window A advanced window B\'s version')
    assert after_b['reported_state'] == before_b['reported_state']

    # And A itself did not move either: the re-initialization was refused.
    after_a = sim.project_state(FARM, PLOT, window='a', now=NOW)
    assert after_a['reported_state'] == 'closed'


# =========================================================================== #
# G7_c — no limit switch: position evidence is synthetic
# =========================================================================== #
def test_G7_c_there_is_no_limit_switch_and_the_position_evidence_says_synthetic(vent):
    """The owner inventory has SG90 servos only; nothing may claim a measured stop."""
    store, sim = vent
    _init(sim, window='a', event_id='init-a')
    proj = sim.project_state(FARM, PLOT, window='a', now=NOW)
    # The projection carries the evidence; initialize_state's return does not.
    evidence = proj['initialization_evidence']
    assert evidence['synthetic'] is True, (
        f'the position evidence is not marked synthetic: {evidence}')
    # Position is trusted only because the simulation was told the stop position. That
    # is a synthetic assumption, and the projection names it rather than implying a
    # measured stop.
    assert proj['position_trusted'] is True
    assert proj['position_unknown_pending_reconciliation'] is False

    # No limit-switch channel exists anywhere in the emitted frame shape.
    from f04_lifecycle_support import INVENTORY
    names = ' '.join(INVENTORY).lower()
    assert 'limit' not in names, (
        f'a limit-switch channel appeared in the inventory: {sorted(INVENTORY)}')


# =========================================================================== #
# G7_d — the nighttime cooling demand finding
# =========================================================================== #
def test_G7_d_the_night_band_is_cooler_than_the_day_band_so_night_cooling_is_legit():
    """The scientific fact behind 'legitimate nighttime cooling demand can exist'.

    Read from the shipped profile, not asserted from opinion: if the night band were
    warmer than or equal to the day band, a nighttime cooling demand could not exist
    and the finding would be wrong.
    """
    from services.vent_controller import _load_profile_data, _profile_targets_for_daypart

    profiles = _load_profile_data()

    night = _profile_targets_for_daypart(
        profiles['crops']['tomato']['environments']['greenhouse']
        ['environmental_requirements']['air']['vegetative'],
        datetime(2026, 12, 4, 22, 0, tzinfo=timezone.utc))
    day = _profile_targets_for_daypart(
        profiles['crops']['tomato']['environments']['greenhouse']
        ['environmental_requirements']['air']['vegetative'],
        datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc))

    assert night['daypart'] == 'night' and day['daypart'] == 'day'
    assert night['t'][1] < day['t'][0], (
        f'the night ceiling {night["t"][1]} is not below the day floor '
        f'{day["t"][0]}; a nighttime cooling demand would not be defensible')

    # The finding, stated precisely. 24 C at night is ABOVE the night ceiling (22), so
    # a nighttime cooling demand is legitimate. The same 24 C in the day sits exactly
    # on the day floor (24) -- inside the band -- so it demands nothing. The asymmetry
    # is the whole point: the demand is caused by the 16-22 night band, not by the hour.
    assert 24 > night['t'][1], '24 C at night should be above the night ceiling'
    assert day['t'][0] <= 24 <= day['t'][1], (
        f'24 C in the day should be inside the day band {day["t"]}, not outside it')
    assert night['t'] != day['t'], 'the two dayparts must not share one band'


# =========================================================================== #
# G7_e — cooling operations are distinguishable per window
# =========================================================================== #
def test_G7_e_operations_are_scoped_to_their_window(vent):
    store, sim = vent
    _init(sim, window='a', event_id='init-a', now=EARLIER)
    _init(sim, window='b', event_id='init-b', now=EARLIER)

    def _cooling(event_id, window):
        # The same greenhouse demand reaches both lanes; only the target window differs.
        return sim.create_operation(
            event_id=event_id, farm=FARM, plot=PLOT, window=window,
            crop='tomato', stage='vegetative', environment='greenhouse',
            air_t=_mk_read(26.0, '\u00b0C', NOW),
            air_rh=_mk_read(70.0, '%RH', NOW),
            outside_t=_mk_read(18.0, '\u00b0C', NOW),
            outside_rh=_mk_read(55.0, '%RH', NOW),
            weather_safety=_weather(NOW),
            simulation=True, simulation_confirmed=True, now=NOW)

    op_a, op_b = _cooling('op-a', 'a'), _cooling('op-b', 'b')

    assert op_a['operation_id'] != op_b['operation_id'], (
        'two windows produced the same operation identity')

    # Each lane's own operation is readable through that lane.
    proj_a = sim.project_operation(op_a['operation_id'], farm=FARM, plot=PLOT,
                                   window='a', now=NOW)
    proj_b = sim.project_operation(op_b['operation_id'], farm=FARM, plot=PLOT,
                                   window='b', now=NOW)
    assert proj_a is not None and proj_a['window'] == 'a', proj_a
    assert proj_b is not None and proj_b['window'] == 'b', proj_b

    # Reading A's operation through window B discloses nothing. The documented
    # contract is None -- one controlled 404 -- not an exception and not the record:
    # a caller must not learn whether another window's operation exists.
    assert sim.project_operation(op_a['operation_id'], farm=FARM, plot=PLOT,
                                 window='b', now=NOW) is None, (
        "window B's read disclosed window A's operation")
    assert sim.project_operation(op_b['operation_id'], farm=FARM, plot=PLOT,
                                 window='a', now=NOW) is None, (
        "window A's read disclosed window B's operation")
    # And a windowed operation read with no window at all is also not disclosed.
    assert sim.project_operation(op_a['operation_id'], farm=FARM, plot=PLOT,
                                 now=NOW) is None, (
        'a windowed operation was readable without naming its window')


# =========================================================================== #
# G7_g — the accepted controller itself authorizes nighttime cooling
# =========================================================================== #
def test_G7_g_the_accepted_controller_recommends_opening_at_night(vent):
    """The finding is produced by the real controller, not asserted by this test.

    Night, indoor 26 C against a 16-22 C night band, outside 18 C cooler than inside.
    The accepted Rule 3 controller returns ``recommend_open``. A blanket nighttime
    closure would contradict the shipped scientific profile.
    """
    from services.vent_controller import evaluate_vent_decision
    store, sim = vent
    _init(sim, window='a', event_id='init-a', now=EARLIER)
    projection = sim.project_state(FARM, PLOT, window='a', now=NOW)

    decision = evaluate_vent_decision(
        crop='tomato', stage='vegetative', local_dt=NOW,
        air_t=_mk_read(26.0, '\u00b0C', NOW),
        air_rh=_mk_read(70.0, '%RH', NOW),
        outside_t=_mk_read(18.0, '\u00b0C', NOW),
        outside_rh=_mk_read(55.0, '%RH', NOW),
        weather_safety=_weather(NOW),
        reported_state=projection, reference_now=NOW,
        farm=FARM, plot=PLOT, window='a')

    assert decision['status'] == 'recommend_open', (
        f'at night with indoor 26 C above the 22 C night ceiling and cooler outdoor '
        f'air, the accepted controller did not recommend opening: '
        f'{decision["status"]} / {decision.get("reasons")}')
    assert decision['desired_state'] == 'open'
    joined = ' '.join(decision.get('reasons') or [])
    assert 'temperature_high_with_cooler_outdoor' in joined, joined


def test_G7_h_a_lane_with_no_confirmed_history_never_satisfies_dwell(vent):
    """Unknown timing must not silently satisfy dwell -- the opposite of guessing.

    An *initialized* lane already has a confirmed transition, so it is not the case to
    test. The real missing-history state is a lane that was never initialized at all:
    the controller must then refuse, rather than treating a fresh, unknown lane as
    having an infinite dwell.
    """
    from services.vent_controller import evaluate_vent_decision
    store, sim = vent
    # Deliberately NOT initialized: no confirmed transition exists for this lane.
    projection = sim.project_state(FARM, PLOT, window='a', now=NOW)
    assert projection.get('initialization_confirmed') is False, projection.get(
        'initialization_confirmed')

    decision = evaluate_vent_decision(
        crop='tomato', stage='vegetative', local_dt=NOW,
        air_t=_mk_read(26.0, '\u00b0C', NOW),
        air_rh=_mk_read(70.0, '%RH', NOW),
        outside_t=_mk_read(18.0, '\u00b0C', NOW),
        outside_rh=_mk_read(55.0, '%RH', NOW),
        weather_safety=_weather(NOW),
        reported_state=projection, reference_now=NOW,
        farm=FARM, plot=PLOT, window='a')

    # The accepted status is 'hold', which is stronger and more precise than 'blocked':
    # the controller is not saying "never", it is saying "the state is unknown, so do
    # not move". An uninitialized lane is exactly that. It must NOT be a movement
    # recommendation.
    assert decision['status'] == 'hold', (
        f'a lane with no confirmed history returned {decision["status"]!r} '
        f'(reasons {decision.get("reasons")}); it must hold, not move')
    assert decision.get('desired_state') is None, (
        f'a held decision must not carry a desired state: {decision.get("desired_state")}')
    assert decision.get('hold') is True


# =========================================================================== #
# G7_f — window identity is never defaulted
# =========================================================================== #
def test_G7_f_window_identity_is_never_silently_defaulted(vent):
    """A wrong window would move the wrong actuator, so it must never be guessed."""
    from services.vent_simulation import VentSimulationError
    store, sim = vent
    _init(sim, window='a', event_id='init-a')
    _init(sim, window='b', event_id='init-b')

    for bad in ('c', 'both', 'a|b', '0'):
        with pytest.raises(VentSimulationError) as exc:
            sim.project_state(FARM, PLOT, window=bad, now=NOW)
        assert 'window' in str(exc.value).lower(), (
            f'window {bad!r} was refused for the wrong reason: {exc.value}')

    # Normalization is documented and is not guessing: case and padding are canonical.
    assert sim._norm_window('A') == 'a'
    assert sim._norm_window(' B ') == 'b'
    assert sim._norm_window(None) is None
    # But an unknown name is never silently mapped onto a real window.
    with pytest.raises(VentSimulationError):
        sim._norm_window('c')
