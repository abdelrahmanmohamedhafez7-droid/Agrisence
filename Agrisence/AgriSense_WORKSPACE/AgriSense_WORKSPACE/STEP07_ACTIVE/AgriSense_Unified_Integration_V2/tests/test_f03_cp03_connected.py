"""Package B — connected domain simulation through the actual accepted services.

Every authorization decision in these controls is made by the accepted irrigation and
ventilation services against their own durable state. The adapter is a boundary, not a
substitute: nothing here reimplements a dose, a threshold, a window rule or a safety
verdict, and nothing here can authorize an operation the domain would refuse.

Two things these controls are careful about
-------------------------------------------
**ACK is not completion, and a reported operation is not delivered water.** The pump
service will happily tell you an operation was *created*. That is a statement about a
record, not about a pump. The delivery evidence is a separate, freshness-checked claim, and
the water accounting here only counts what that evidence actually establishes.

**Interruption is not atomicity.** F03 and the domain keep separate databases. A process can
die after the domain wrote its operation and before F03 wrote the link. These controls
demonstrate that the restart *resolves* that window rather than pretending it does not
exist -- the domain's own ``event_id`` idempotency returns the same operation, so the
retry does not create a second one. That is create-or-resolve, not a transaction.
"""

from __future__ import annotations

import os
import pathlib
import sqlite3
import sys
from datetime import datetime, timedelta, timezone

import pytest

BACKEND = pathlib.Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))
if str(BACKEND / 'tests') not in sys.path:
    sys.path.insert(0, str(BACKEND / 'tests'))

from services.persistence import GreenhouseStore              # noqa: E402
from services.pump_simulation import PumpSimulation, PumpSimulationError   # noqa: E402
from services.vent_simulation import VentSimulation, VentSimulationError   # noqa: E402
from test_m3_d_pump_simulation import _irrigation_block      # noqa: E402
from rules.common import Reading                            # noqa: E402

import iot.f03_domain as domain                              # noqa: E402
import iot.f03_outbox as outbox                              # noqa: E402
import iot.f03_schema as schema                              # noqa: E402

NOW = '2026-12-06T00:00:00Z'
EXPIRES = '2026-12-06T02:00:00Z'
FARM, PLOT = 'farm', 'plot'


def _domain_time(iso: str = NOW) -> datetime:
    return datetime.fromisoformat(iso.replace('Z', '+00:00'))


# --------------------------------------------------------------------------- #
# Fixtures: real persisted domain state, not stubs
# --------------------------------------------------------------------------- #

@pytest.fixture
def pump_service(tmp_path):
    return PumpSimulation(GreenhouseStore(tmp_path / 'pump.sqlite'))


@pytest.fixture
def vent_service(tmp_path):
    return VentSimulation(GreenhouseStore(tmp_path / 'vent.sqlite'))


def _init_window(vent, window, *, state='closed', event='init'):
    vent.initialize_state(
        farm=FARM, plot=PLOT, window=window, state=state, quality='ok',
        initialization_evidence={'provenance': 'synthetic_fixture', 'synthetic': True},
        event_id=f'{event}-{window}', simulation=True, simulation_confirmed=True,
        now=_vent_clock() - timedelta(minutes=10))


def _vent_clock() -> datetime:
    """A daytime instant in the trusted zone.

    The Rule 3 controller is a *daytime* cooling rule: at night the profile expects no
    movement and the honest status is ``hold`` or ``blocked``, so a control that wants a
    real ``recommend_open`` has to ask for one at a time the rule actually applies. This is
    not a way around the gate -- the gate still decides, and a night-time instant still
    produces a refusal (see ``test_B_nighttime_ventilation_is_not_forced_open``).
    """
    now = datetime.now(timezone.utc)
    return now.replace(hour=12, minute=0, second=0, microsecond=0)


def _reading(value, unit, when):
    from rules.common import Reading
    return Reading(value, unit, timestamp=when - timedelta(seconds=5),
                   quality='ok', source='synthetic_fixture')


def _vent_inputs(window, *, air_t=31.0, air_rh=70.0, now=None):
    when = now or _vent_clock()
    stamp = (when - timedelta(seconds=5)).isoformat()
    return {
        'air_t': _reading(air_t, '°C', when), 'air_rh': _reading(air_rh, '%RH', when),
        'outside_t': _reading(26.5, '°C', when), 'outside_rh': _reading(55.0, '%RH', when),
        'weather_safety': {'provenance': 'synthetic_fixture', 'hazard_state': 'clear',
                           'quality': 'ok', 'timestamp': stamp,
                           'scope': {'farm': FARM, 'plot': PLOT},
                           'wind_speed_m_s': 2.0, 'rain_mm': 0.0},
        'desired_state': None,
    }


def _links(conn):
    return domain.DomainLinkStore(conn)


# --------------------------------------------------------------------------- #
# Correlation identity
# --------------------------------------------------------------------------- #

def test_B_domain_event_identity_is_a_function_of_the_command_alone():
    """The correlation key must survive a restart, so it cannot depend on the attempt."""
    a = domain.correlation_event_id('cmd-abc')
    b = domain.correlation_event_id('cmd-abc')
    c = domain.correlation_event_id('cmd-abd')
    assert a == b and a != c
    assert a.startswith('f03-') and len(a) == 4 + 32


def test_B_resource_identities_are_the_accepted_ones(vent_service):
    """Window A and B are distinct accepted resources; there is no windowless default."""
    a = domain.ConnectedWindowAdapter(vent=vent_service, links=None, farm=FARM, plot=PLOT,
                                      window='a', inputs={})
    b = domain.ConnectedWindowAdapter(vent=vent_service, links=None, farm=FARM, plot=PLOT,
                                      window='b', inputs={})
    assert a.resource_key == 'vent_v1:["farm","plot","a"]'
    assert b.resource_key == 'vent_v1:["farm","plot","b"]'
    assert a.resource_key != b.resource_key

    with pytest.raises(domain.ConnectedDomainError, match='would authorize no window'):
        domain.ConnectedWindowAdapter(vent=vent_service, links=None, farm=FARM, plot=PLOT,
                                      window='legacy', inputs={})


# --------------------------------------------------------------------------- #
# Connected irrigation
# --------------------------------------------------------------------------- #

def _dispatch_pump(pump_service, conn, links, *, now=NOW, **adapter_kw):
    from tests.test_f03_cp03_entry import scope, submission
    import iot.f03_ledger as ledger
    result = ledger.submit(conn, submission(sc=scope()), now_utc=now)
    claim = outbox.claim_next(conn, owner_token='w1', now_utc=now)
    adapter = domain.ConnectedIrrigationAdapter(
        pump=pump_service, links=links, decision_inputs=_irrigation_block,
        farm=FARM, plot=PLOT, **adapter_kw)
    outcome = outbox.dispatch(conn, claim, adapter, now_utc=now)
    return result, adapter, outcome


def test_B_connected_irrigation_creates_one_correlated_pump_operation(tmp_path, pump_service):
    """Exact command-to-operation correlation through the real irrigation service."""
    root = tmp_path / 'ledger'
    root.mkdir()
    conn = schema.provision(root, installed_at_utc=NOW, environment='sim')
    try:
        result, adapter, outcome = _dispatch_pump(pump_service, conn, _links(conn))
        assert outcome.outcome == 'dispatched'
        assert len(adapter.calls) == 1, 'the adapter was invoked more than once'

        link = adapter.links.get(result.command.command_id)
        assert link is not None and link.resolved
        assert link.event_id == domain.correlation_event_id(result.command.command_id)
        assert link.resource_key == 'v1:["farm","plot"]'

        operation = adapter.operation_for(result.command.command_id)
        assert operation is not None
        assert operation['status'] == 'command_created', (
            'the domain recorded the operation; nothing has been started or delivered')
    finally:
        conn.close()


def test_B_ack_is_not_pump_completion(tmp_path, pump_service):
    """A domain operation record is not a running pump, and an ACK is not either."""
    root = tmp_path / 'ledger'
    root.mkdir()
    conn = schema.provision(root, installed_at_utc=NOW, environment='sim')
    try:
        from tests.test_f03_cp03_entry import submission, scope
        import iot.f03_ledger as ledger
        import iot.f03_inbox as inbox
        from iot.f03_contracts import AcknowledgementIdentity

        result, adapter, outcome = _dispatch_pump(pump_service, conn, _links(conn))
        command_id = result.command.command_id
        command = ledger.get_command(conn, command_id)

        applied = inbox.apply_ack(conn, AcknowledgementIdentity(
            command_id=command_id, command_sha256=command.command_sha256,
            status=inbox.ACK_RECEIVED), now_utc=NOW)
        assert applied.reason == 'ACKNOWLEDGED'

        # The ACK changed nothing about the pump, and nothing about the disposition.
        operation = adapter.operation_for(command_id)
        assert operation['status'] == 'command_created'
        assert ledger.get_command(conn, command_id).disposition == 'AUTHORIZED'
    finally:
        conn.close()


def test_B_reported_operation_is_not_delivered_volume(tmp_path, pump_service):
    """Water accounting counts only what flow evidence establishes."""
    root = tmp_path / 'ledger'
    root.mkdir()
    conn = schema.provision(root, installed_at_utc=NOW, environment='sim')
    try:
        result, adapter, outcome = _dispatch_pump(pump_service, conn, _links(conn))
        usage = pump_service.project_simulation_state(farm=FARM, plot=PLOT,
                                                      now=_domain_time())
        delivered = (usage.get('usage') or {}).get('delivered_ml')
        assert delivered in (0, None), (
            'an operation that was only created must not be counted as delivered water')
    finally:
        conn.close()


def test_B_domain_refusal_is_recorded_as_a_refusal_not_a_send(tmp_path, pump_service):
    """When the real authority refuses, F03 records a refusal and sends nothing."""
    root = tmp_path / 'ledger'
    root.mkdir()
    conn = schema.provision(root, installed_at_utc=NOW, environment='sim')
    try:
        from tests.test_f03_cp03_entry import submission, scope
        import iot.f03_ledger as ledger

        result = ledger.submit(conn, submission(sc=scope()), now_utc=NOW)
        claim = outbox.claim_next(conn, owner_token='w1', now_utc=NOW)
        # Stale moisture evidence: the domain refuses on freshness, not the adapter.
        stale = lambda when: _irrigation_block(when - timedelta(days=30))   # noqa: E731
        adapter = domain.ConnectedIrrigationAdapter(
            pump=pump_service, links=_links(conn), decision_inputs=stale,
            farm=FARM, plot=PLOT)
        outcome = outbox.dispatch(conn, claim, adapter, now_utc=NOW)

        assert outcome.outcome == 'failed'
        assert outcome.reason == 'TRANSPORT_REFUSED'
        row = outbox.outbox_rows(conn, result.command.command_id)[0]
        assert row.state == 'ABANDONED'
        # The refusal is the domain's, and it is preserved in dispatch history.
        row = conn.execute(
            'SELECT reason_code, history FROM f03_dispatch_attempt WHERE command_id=? '
            'ORDER BY seq DESC LIMIT 1', (result.command.command_id,)).fetchone()
        assert row is not None and row[0] == 'TRANSPORT_REFUSED'
        # The durable code is the category; the domain's own words are kept beside it.
        assert 'domain refused' in (row[1] or '')
        assert 'blocked_sensor' in (row[1] or '')
        assert adapter.links.get(result.command.command_id).resolved is False
    finally:
        conn.close()


def test_B_interruption_after_domain_create_does_not_duplicate_after_restart(
        tmp_path, pump_service):
    """The window is real, and the restart resolves it instead of repeating it.

    Simulates the exact failure Central named: the domain operation exists, F03 never wrote
    the link. The restart must resolve to the SAME operation via the domain's own event_id
    idempotency rather than creating a second one.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
    conn = schema.provision(root, installed_at_utc=NOW, environment='sim')
    try:
        from tests.test_f03_cp03_entry import submission, scope
        import iot.f03_ledger as ledger

        result = ledger.submit(conn, submission(sc=scope()), now_utc=NOW)
        command_id = result.command.command_id
        event_id = domain.correlation_event_id(command_id)

        # The domain call happened; the ledger link did not.
        first = pump_service.create_operation(
            event_id=event_id, farm=FARM, plot=PLOT, crop='tomato', stage='vegetative',
            environment='greenhouse', irrigation=_irrigation_block(_domain_time()),
            simulation=True, simulation_confirmed=True, now=_domain_time())
        assert not first.get('duplicate')

        # Restart: same command, same derived event_id, nothing else remembered.
        second = pump_service.create_operation(
            event_id=event_id, farm=FARM, plot=PLOT, crop='tomato', stage='vegetative',
            environment='greenhouse', irrigation=_irrigation_block(_domain_time()),
            simulation=True, simulation_confirmed=True, now=_domain_time())

        assert second['operation_id'] == first['operation_id'], (
            'the restart created a SECOND domain operation')
        assert second.get('duplicate') is True

        # And the link can now be completed without touching the domain again.
        links = _links(conn)
        links.record_intent(command_id=command_id, resource_key='v1:["farm","plot"]',
                            event_id=event_id, now_utc=NOW)
        links.record_resolution(command_id=command_id,
                                operation_id=second['operation_id'],
                                duplicate=True, now_utc=NOW)
        assert links.get(command_id).operation_id == first['operation_id']
    finally:
        conn.close()


# --------------------------------------------------------------------------- #
# Connected dual-window ventilation
# --------------------------------------------------------------------------- #

def test_B_window_a_and_b_are_independent_operations(tmp_path, vent_service):
    """Separate resources, separate operations, no cross-window attribution."""
    root = tmp_path / 'ledger'
    root.mkdir()
    conn = schema.provision(root, installed_at_utc=NOW, environment='sim')
    try:
        _init_window(vent_service, 'a')
        _init_window(vent_service, 'b')

        links = _links(conn)
        created = {}
        for window in ('a', 'b'):
            operation = vent_service.create_operation(
                event_id=f'ev-{window}', farm=FARM, plot=PLOT, crop='tomato',
                stage='vegetative', environment='greenhouse',
                window=window, simulation=True, simulation_confirmed=True,
                now=_vent_clock(), **_vent_inputs(window))
            created[window] = operation['operation_id']

        assert created['a'] != created['b']
        # Each operation carries its own window, and it is the requested one.
        for window, operation_id in created.items():
            with vent_service.store._connect() as c:
                row = c.execute(
                    'SELECT resource_key FROM vent_simulation_operations '
                    'WHERE operation_id=?', (operation_id,)).fetchone()
            # The lane is carried by the accepted canonical resource key, which is what
            # the domain scopes on -- there is no separate window column to disagree with.
            assert row[0] == f'vent_v1:["farm","plot","{window}"]', (
                f'window {window} operation is attributed to {row[0]}')
    finally:
        conn.close()


def test_B_unknown_position_refusal_comes_from_the_domain(tmp_path, vent_service):
    """The refusal is the accepted service's, produced from its own persisted state."""
    _init_window(vent_service, 'a')

    with vent_service.store._connect() as c:
        c.execute("UPDATE vent_simulation_states SET reported_state='unknown' "
                  "WHERE resource_key LIKE '%\"a\"]'")
        c.commit()

    with pytest.raises(VentSimulationError, match='not initialized to a known position'):
        vent_service.create_operation(
            event_id='ev-unknown', farm=FARM, plot=PLOT, crop='tomato',
            stage='vegetative', environment='greenhouse', window='a',
            simulation=True, simulation_confirmed=True, now=_vent_clock(),
            **_vent_inputs('a'))


def test_B_uninitialized_window_refusal_comes_from_the_domain(vent_service):
    """No fabricated error: an uninitialized lane is refused by the real service."""
    with pytest.raises(VentSimulationError, match='is not initialized'):
        vent_service.create_operation(
            event_id='ev-uninit', farm=FARM, plot=PLOT, crop='tomato',
            stage='vegetative', environment='greenhouse', window='b',
            simulation=True, simulation_confirmed=True, now=_vent_clock(),
            **_vent_inputs('b'))


def test_B_partial_window_failure_is_conserved(tmp_path, vent_service):
    """Window A succeeds, Window B is refused, and the ledger keeps both facts separate."""
    root = tmp_path / 'ledger'
    root.mkdir()
    conn = schema.provision(root, installed_at_utc=NOW, environment='sim')
    try:
        _init_window(vent_service, 'a')
        # Window B deliberately left uninitialized.
        links = _links(conn)

        from tests.test_f03_cp03_entry import submission, scope
        from iot.f03_contracts import (ResourceIdentity, OperationIdentity,
                                       command_resource_key)
        import iot.f03_ledger as ledger

        outcomes = {}
        for window in ('a', 'b'):
            resource = ResourceIdentity(
                resource_type='window', farm=FARM, plot=PLOT, window=window,
                resource_key=command_resource_key(resource_type='window', farm=FARM,
                                                  plot=PLOT, window=window))
            result = ledger.submit(conn, submission(request_id=f'req-{window}',
                                                    intent='window_state', sc=scope(),
                                                    resource=resource,
                                                    operation=OperationIdentity(
                                                        f'op-window-{window}', 1),
                                                    parameters={'desired_state': 'open'}),
                                   now_utc=NOW)
            assert result.command is not None, f'window {window} submit was {result.outcome}'
            claim = outbox.claim_next(conn, owner_token=f'w-{window}', now_utc=NOW)
            adapter = domain.ConnectedWindowAdapter(
                vent=vent_service, links=links, farm=FARM, plot=PLOT, window=window,
                inputs=lambda when, w=window: _vent_inputs(w, now=when))
            outcomes[window] = outbox.dispatch(conn, claim, adapter, now_utc=NOW)

        assert outcomes['a'].outcome == 'dispatched'
        assert outcomes['b'].outcome == 'failed'
        assert outcomes['b'].reason == 'TRANSPORT_REFUSED'
        # The failure is scoped to window B; window A's link is unaffected.
        assert links.get(ledger.find_by_request(conn, scope(), 'req-a').command_id) is not None
    finally:
        conn.close()
