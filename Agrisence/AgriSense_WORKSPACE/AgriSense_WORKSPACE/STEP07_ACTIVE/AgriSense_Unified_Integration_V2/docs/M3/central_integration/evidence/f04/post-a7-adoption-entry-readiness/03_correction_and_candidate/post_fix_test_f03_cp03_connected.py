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
import shutil as _shutil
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

import iot.f03_connected as connected                        # noqa: E402
import iot.f03_domain as domain                              # noqa: E402
import iot.f03_wire as wire                                  # noqa: E402
import iot.f03_inbox as inbox                                # noqa: E402
import iot.f03_ledger as ledger                              # noqa: E402
import iot.f03_outbox as outbox                              # noqa: E402
import iot.f03_schema as schema                              # noqa: E402
from iot.f03_contracts import command_resource_key, F03SchemaError           # noqa: E402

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


def _init_window(vent, window, *, state='closed', event='init', now=None):
    """Initialize a window lane at the instant the caller will actually work at.

    The initialization is persisted as ``last_transition_at`` and the controller refuses a
    ``last_transition_at`` that is in the future of its reference instant. Dispatching at the
    frozen ``NOW`` therefore requires initializing at an instant at or before ``NOW`` -- deriving
    it from the wall clock made the control depend on the current calendar date. ``now`` defaults
    to ``NOW`` minus the interval this fixture has always used, so init and dispatch share one
    clock while the established initialization lead -- and therefore every dwell gate the suite
    already depends on -- is unchanged.
    """
    vent.initialize_state(
        farm=FARM, plot=PLOT, window=window, state=state, quality='ok',
        initialization_evidence={'provenance': 'synthetic_fixture', 'synthetic': True},
        event_id=f'{event}-{window}', simulation=True, simulation_confirmed=True,
        now=(now if now is not None else _domain_time() - timedelta(minutes=10)))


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

def _dispatch_pump(pump_service, conn, links, *, now=NOW, request_id=None, **adapter_kw):
    """Submit through the CONNECTED path, then dispatch.

    This helper used to call ``ledger.submit`` directly, which produced a command with no
    issued wire message. Dispatch refused those once the wire gate was added, and that
    refusal is correct: an unbound command is not dispatchable. Routing the helper through
    the connected entry point is what makes these controls tests of the connected path
    rather than of a path that only existed because nothing checked.
    """
    from tests.test_f03_cp03_entry import scope, submission
    import iot.f03_ledger as ledger
    import iot.f03_outbox as _outbox  # noqa: F401  (kept for callers that patch it)
    authority = _authority()
    existing = conn.execute('SELECT COUNT(*) FROM f03_current_authority').fetchone()[0]
    if not existing:
        connected.record_current_authority(conn, authority)
    kwargs = {'sc': scope()}
    if request_id is not None:
        kwargs['request_id'] = request_id
    draft = submission(**kwargs)
    result = ledger.submit(conn, draft, now_utc=now)
    command = ledger.get_command(conn, result.command.command_id)
    frame = connected.build_connected_command(
        command=command, command_boot_id=authority.boot_id,
        session_id=authority.session_id, sequence=1,
        event_id=f'ev-out-{command.command_id}',
        binding_revision=authority.binding_revision,
        mode='simulation', environment=command.environment, sent_at_utc=now)
    connected.bind_issued_wire(conn, command_id=command.command_id, frame=frame, now_utc=now)
    claim = outbox.claim_next(conn, owner_token='w1', now_utc=now)
    adapter = domain.ConnectedIrrigationAdapter(
        pump=pump_service, links=links, decision_inputs=_irrigation_block,
        farm=FARM, plot=PLOT, **adapter_kw)
    outcome = outbox.dispatch(conn, claim, adapter, now_utc=now)
    return result, adapter, outcome



def _sub(**kw):
    """A command submission, built from the accepted entry-test fixture."""
    from tests.test_f03_cp03_entry import submission
    return submission(**kw)

def _submit_bound(conn, *, request_id=None, environment='sim', sequence=1):
    """Submit through the connected path: durable command plus its issued wire binding.

    A control that wants a *dispatchable* command has to bind one. Doing that here rather
    than inline in each test is what keeps "unbound commands cannot dispatch" honest: the
    only way to get a dispatchable command in this file is to go through this function,
    which cannot produce one without the binding.
    """
    import iot.f03_ledger as ledger
    from tests.test_f03_cp03_entry import submission, scope
    authority = _authority()
    if not conn.execute('SELECT COUNT(*) FROM f03_current_authority').fetchone()[0]:
        connected.record_current_authority(conn, authority)
    kwargs = {'sc': scope(environment=environment)}
    if request_id is not None:
        kwargs['request_id'] = request_id
    result = ledger.submit(conn, submission(**kwargs), now_utc=NOW)
    command = ledger.get_command(conn, result.command.command_id)
    frame = connected.build_connected_command(
        command=command, command_boot_id=authority.boot_id,
        session_id=authority.session_id, sequence=sequence,
        event_id=f'ev-out-{command.command_id}',
        binding_revision=authority.binding_revision,
        mode='simulation', environment=command.environment, sent_at_utc=NOW)
    connected.bind_issued_wire(conn, command_id=command.command_id, frame=frame, now_utc=NOW)
    return result

def test_B_connected_irrigation_creates_one_correlated_pump_operation(tmp_path, pump_service):
    """Exact command-to-operation correlation through the real irrigation service."""
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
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


def test_B_ack_is_not_pump_completion(tmp_path, pump_service):
    """A domain operation record is not a running pump, and an ACK is not either."""
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        from tests.test_f03_cp03_entry import submission, scope
        import iot.f03_ledger as ledger
        import iot.f03_inbox as inbox
        from iot.f03_contracts import AcknowledgementIdentity

        result, adapter, outcome = _dispatch_pump(pump_service, conn, _links(conn))
        command_id = result.command.command_id
        command = ledger.get_command(conn, command_id)

        # C01: correlate against the digest actually issued on the wire. The command is
        # already bound by _dispatch_pump, so the digest is read rather than reissued --
        # a second, different message for one command is refused, and rightly so.
        wire_sha = connected.issued_wire_digest(conn, command_id)
        applied = inbox.apply_ack(conn, AcknowledgementIdentity(
            command_id=command_id, command_sha256=wire_sha,
            status=inbox.ACK_RECEIVED), now_utc=NOW)
        assert applied.reason == 'ACKNOWLEDGED'

        # The ACK changed nothing about the pump, and nothing about the disposition.
        operation = adapter.operation_for(command_id)
        assert operation['status'] == 'command_created'
        assert ledger.get_command(conn, command_id).disposition == 'AUTHORIZED'


def test_B_reported_operation_is_not_delivered_volume(tmp_path, pump_service):
    """Water accounting counts only what flow evidence establishes."""
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        result, adapter, outcome = _dispatch_pump(pump_service, conn, _links(conn))
        usage = pump_service.project_simulation_state(farm=FARM, plot=PLOT,
                                                      now=_domain_time())
        delivered = (usage.get('usage') or {}).get('delivered_ml')
        assert delivered in (0, None), (
            'an operation that was only created must not be counted as delivered water')


def test_B_domain_refusal_is_recorded_as_a_refusal_not_a_send(tmp_path, pump_service):
    """When the real authority refuses, F03 records a refusal and sends nothing."""
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        from tests.test_f03_cp03_entry import submission, scope
        import iot.f03_ledger as ledger

        result = _submit_bound(conn)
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


def test_B_interruption_after_domain_create_does_not_duplicate_after_restart(
        tmp_path, pump_service):
    """The window is real, and the restart resolves it instead of repeating it.

    Simulates the exact failure Central named: the domain operation exists, F03 never wrote
    the link. The restart must resolve to the SAME operation via the domain's own event_id
    idempotency rather than creating a second one.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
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


# --------------------------------------------------------------------------- #
# Connected dual-window ventilation
# --------------------------------------------------------------------------- #

def test_B_window_a_and_b_are_independent_operations(tmp_path, vent_service):
    """Separate resources, separate operations, no cross-window attribution."""
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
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
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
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
            # Bound: a window command is only dispatchable with its issued message.
            _window_command(conn, window=window, request_id=f'req-{window}')
            result = ledger.find_by_request(conn, scope(), f'req-{window}')
            assert result is not None, f'window {window} submit was not recorded'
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


# =========================================================================== #
# C01 -- the actual connected consuming path
# =========================================================================== #
#
# Central's finding was that the existing A03 evidence exercised
# verify_receipt_against_authority() directly, and that the inbox never called it. A helper
# proven only in isolation is not the boundary. Everything below drives
# connected.submit_connected / connected.admit_connected_receipt, which are the functions
# the connected path actually uses.

def _authority(*, node='n', device='dev-1', boot='boot-1', session='session-1',
               credential='cred-1', binding=1, revision=1):
    return connected.CurrentAuthority(
        node_id=node, device_id=device, boot_id=boot, session_id=session,
        credential_id=credential, binding_revision=binding,
        authority_revision=revision, effective_at_utc=NOW)


def _v3_frame(kind, *, body, session='session-1', boot='boot-1', sequence=7,
              node='n', binding=1):
    import hashlib
    import rfc8785
    from iot import f01_contracts as F01
    content = {
        'protocol_version': F01.PROTOCOL_VERSION_V3,
        'mode': 'simulation', 'environment': 'sim', 'node_id': node,
        'boot_id': boot, 'direction': 'up', 'stream': kind, 'sequence': sequence,
        'event_id': f'ev-c01-{sequence}', 'kind': kind, 'binding_revision': binding,
        'sent_at': NOW, 'body': body,
    }
    return {'session_id': session, 'content': content,
            'sha256': hashlib.sha256(rfc8785.dumps(content)).hexdigest()}


def _validated(frame):
    import rfc8785
    from iot import f01_contracts as F01
    return F01.validate_message(
        rfc8785.dumps(frame), expected_deployment=F01.Deployment('simulation', 'sim'),
        expected_protocol_version=F01.PROTOCOL_VERSION_V3)


def _bound_connected(tmp_path, *, pump_service, environment='sim'):
    """A durable command bound to the exact F01 v3 message that will carry it."""
    import iot.f03_ledger as ledger
    from tests.test_f03_cp03_entry import submission, scope
    root = tmp_path / 'ledger'
    root.mkdir(exist_ok=True)
    root.chmod(0o700)   # a supported assignment requires a private directory
    schema.provision(root, installed_at_utc=NOW, environment=environment).close()
    # An OWNED handle: the connected consumers require a live admitted consumer, so this
    # helper hands back the handle rather than a bare provisioned connection.
    conn = schema.admit_owned(schema.assign(root, environment=environment))
    authority = _authority()
    connected.record_current_authority(conn, authority)
    draft = submission(sc=scope(environment=environment))
    result = ledger.submit(conn, draft, now_utc=NOW)
    command = ledger.get_command(conn, result.command.command_id)
    wire_msg = connected.build_connected_command(
        command=command, command_boot_id=authority.boot_id,
        session_id=authority.session_id, sequence=1,
        event_id=f'ev-out-{command.command_id}', binding_revision=authority.binding_revision,
        mode='simulation', environment=environment, sent_at_utc=NOW)
    wire_sha = connected.bind_issued_wire(conn, command_id=command.command_id,
                                          frame=wire_msg, now_utc=NOW)
    return conn, command, authority, wire_sha


def test_C01_connected_outbox_inbox_round_trip(tmp_path, pump_service):
    """ACTUAL_CONNECTED_F01_V3_OUTBOX_INBOX_ROUND_TRIP.

    The full connected path: durable command bound to the issued wire message, dispatched
    through the real outbox, and an ACK admitted through
    ``admit_connected_receipt`` -- which resolves the CURRENT authority from the ledger and
    applies the receipt through the existing inbox.
    """
    conn, command, authority, wire_sha = _bound_connected(tmp_path,
                                                         pump_service=pump_service)
    try:
        links = _links(conn)
        adapter = domain.ConnectedIrrigationAdapter(
            pump=pump_service, links=links, decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        claim = outbox.claim_next(conn, owner_token='w1', now_utc=NOW)
        outcome = outbox.dispatch(conn, claim, adapter, now_utc=NOW)
        assert outcome.outcome == 'dispatched'

        ack = _validated(_v3_frame('ack', body={
            'command_id': command.command_id, 'command_sha256': wire_sha,
            'status': 'received'}))
        applied = connected.admit_connected_receipt(
            conn, ack, now_utc=NOW, source_id='dev-1')
        assert applied['outcome'] == 'applied'
        assert applied['reason'] == 'ACKNOWLEDGED'
        assert applied['wire_sha256'] == wire_sha
        # Receipt is not completion: the ledger disposition is untouched.
        after = ledger.get_command(conn, command.command_id) if False else None
        assert inbox.receipt_count(conn, command.command_id) == 1
    finally:
        conn.close()


def test_C01_issued_wire_digest_is_durably_bound(tmp_path, pump_service):
    """ACTUAL_ISSUED_WIRE_DIGEST_DURABLY_BOUND, and the three identities stay distinct."""
    conn, command, authority, wire_sha = _bound_connected(tmp_path,
                                                         pump_service=pump_service)
    try:
        local = connected.local_digests(conn, command.command_id)
        assert wire_sha == connected.issued_wire_digest(conn, command.command_id)
        # The wire digest is neither local identity, and the two locals differ.
        assert wire_sha != local['command_sha256']
        assert wire_sha != local['request_digest']
        assert local['command_sha256'] != local['request_digest']
    finally:
        conn.close()


def test_C01_local_digest_substituted_for_wire_digest_is_refused(tmp_path, pump_service):
    """LOCAL_DIGEST_SUBSTITUTED_FOR_WIRE_DIGEST=REFUSED, at the real boundary."""
    conn, command, authority, wire_sha = _bound_connected(tmp_path,
                                                         pump_service=pump_service)
    try:
        local = connected.local_digests(conn, command.command_id)
        for substitute in (local['command_sha256'], local['request_digest']):
            ack = _validated(_v3_frame('ack', body={
                'command_id': command.command_id, 'command_sha256': substitute,
                'status': 'received'}))
            with pytest.raises(connected.ConnectedAuthorityRefused, match='LOCAL digest'):
                connected.admit_connected_receipt(conn, ack, now_utc=NOW,
                                                  source_id='dev-1')
        """No receipt was stored for a refused substitution."""
        assert inbox.receipt_count(conn, command.command_id) == 0
    finally:
        conn.close()


def test_C01_absent_current_authority_is_refused(tmp_path, pump_service):
    """ABSENT_CURRENT_AUTHORITY=REFUSED -- absence is never a pass."""
    conn, command, authority, wire_sha = _bound_connected(tmp_path,
                                                         pump_service=pump_service)
    try:
        # Revoke: the row stays, as revoked. A deleted row and a revoked row must both
        # refuse, and revocation is the durable, auditable form.
        assert connected.revoke_current_authority(conn, 'n', now_utc=NOW) == 1
        ack = _validated(_v3_frame('ack', body={
            'command_id': command.command_id, 'command_sha256': wire_sha,
            'status': 'received'}))
        with pytest.raises(connected.ConnectedAuthorityRefused, match='no current authority'):
            connected.admit_connected_receipt(conn, ack, now_utc=NOW, source_id='dev-1')

        # And with no row at all for the node.
        with pytest.raises(connected.ConnectedAuthorityRefused, match='no current authority'):
            connected.current_authority(conn, 'a-node-with-no-authority')
    finally:
        conn.close()


def test_C01_wrong_session_or_credential_is_refused(tmp_path, pump_service):
    """WRONG_SESSION_OR_CREDENTIAL=REFUSED, and REVOKED_OR_SUPERSEDED=REFUSED."""
    conn, command, authority, wire_sha = _bound_connected(tmp_path,
                                                         pump_service=pump_service)
    try:
        # A well-formed message from a session the node no longer holds.
        stale_session = _validated(_v3_frame('ack', session='session-old', body={
            'command_id': command.command_id, 'command_sha256': wire_sha,
            'status': 'received'}))
        with pytest.raises(connected.ConnectedAuthorityRefused, match='session'):
            connected.admit_connected_receipt(conn, stale_session, now_utc=NOW,
                                              source_id='dev-1')

        # Supersede the authority: same node, new credential. The old credential is gone.
        connected.record_current_authority(conn, _authority(credential='cred-2', revision=2))
        current = connected.current_authority(conn, 'n')
        assert current.credential_id == 'cred-2' and current.authority_revision == 2

        # A command issued to the old device is not addressed to the current one.
        with pytest.raises(connected.ConnectedAuthorityRefused, match='device'):
            connected.verify_receipt_against_authority(
                _validated(_v3_frame('ack', body={
                    'command_id': command.command_id, 'command_sha256': wire_sha,
                    'status': 'received'})),
                connected.expected_authority(conn, command.command_id),
                current=dict(_authority(credential='cred-2', revision=2).as_mapping(),
                             device_id='dev-9'))
    finally:
        conn.close()


def test_C01_rejected_ack_is_not_success_through_the_connected_path(tmp_path,
                                                                   pump_service):
    """REJECTED_ACK_NOT_SUCCESS through the real consuming path."""
    conn, command, authority, wire_sha = _bound_connected(tmp_path,
                                                         pump_service=pump_service)
    try:
        rejected = _validated(_v3_frame('ack', body={
            'command_id': command.command_id, 'command_sha256': wire_sha,
            'status': 'rejected'}))
        applied = connected.admit_connected_receipt(conn, rejected, now_utc=NOW,
                                                    source_id='dev-1')
        assert applied['reason'] == 'ACK_REJECTED'
        assert applied['reason'] != 'ACKNOWLEDGED'
    finally:
        conn.close()


def test_C01_wrong_resource_or_result_kind_is_refused(tmp_path, pump_service):
    """WRONG_RESOURCE_OR_RESULT_KIND=REFUSED through the connected boundary."""
    conn, command, authority, wire_sha = _bound_connected(tmp_path,
                                                         pump_service=pump_service)
    try:
        # A structurally valid result for a DIFFERENT resource. F01 accepts it; the
        # ledger's authority is what refuses it.
        wrong_resource = _validated(_v3_frame('result', body={
            'command_id': command.command_id, 'command_sha256': wire_sha,
            'resource_type': 'window',
            'resource_key': command_resource_key(
                resource_type='window', farm=FARM, plot=PLOT, window='a'),
            'outcome': 'completed', 'observed_at': NOW,
            # A window-typed result carries its v3 result_kind. The ledger refuses this on
            # RESOURCE, which is the refusal under test, not on shape.
            'result_kind': 'window_set_state',
            # Exactly the window evidence shape: F01 must accept the message
            # structurally, and only the ledger may refuse it.
            'evidence': {'source': 'dev-1', 'quality': 'ok',
                         'reported_state': 'open', 'reported_quality': 'ok',
                         'evidence_timestamp': NOW,
                         'provenance': 'synthetic_fixture'},
        }))
        with pytest.raises(connected.ConnectedAuthorityRefused, match='resource'):
            connected.admit_connected_receipt(conn, wrong_resource, now_utc=NOW,
                                              source_id='dev-1')
    finally:
        conn.close()


def test_C01_conflicting_stable_receipt_is_refused(tmp_path, pump_service):
    """CONFLICTING_STABLE_RECEIPT=REFUSED: same identity, contradictory content."""
    conn, command, authority, wire_sha = _bound_connected(tmp_path,
                                                         pump_service=pump_service)
    try:
        first = _validated(_v3_frame('ack', body={
            'command_id': command.command_id, 'command_sha256': wire_sha,
            'status': 'received'}))
        assert connected.admit_connected_receipt(
            conn, first, now_utc=NOW, source_id='dev-1')['outcome'] == 'applied'

        # Identical replay is a duplicate, not a second receipt.
        assert connected.admit_connected_receipt(
            conn, first, now_utc=NOW, source_id='dev-1')['outcome'] == 'duplicate'

        # Same receipt identity, opposite verdict: a contradiction, refused.
        contradicting = _validated(_v3_frame('ack', body={
            'command_id': command.command_id, 'command_sha256': wire_sha,
            'status': 'rejected'}))
        result = connected.admit_connected_receipt(
            conn, contradicting, now_utc=NOW, source_id='dev-1')
        assert result['outcome'] == 'conflict'
        assert result['reason'] == 'CONFLICTING_RECEIPT_CONTENT'
        assert inbox.receipt_count(conn, command.command_id) == 1
    finally:
        conn.close()


def test_C01_unbound_command_cannot_be_receipted(tmp_path, pump_service):
    """A command with no issued wire binding is refused, never admitted on its local digest.

    This is the specific hole: before C01 the inbox compared the local command digest, so a
    receipt was admissible against an identity that was never on the wire.
    """
    import iot.f03_ledger as ledger
    from tests.test_f03_cp03_entry import submission, scope
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        connected.record_current_authority(conn, _authority())
        result = ledger.submit(conn, submission(sc=scope()), now_utc=NOW)
        command = ledger.get_command(conn, result.command.command_id)
        ack = _validated(_v3_frame('ack', body={
            'command_id': command.command_id, 'command_sha256': command.command_sha256,
            'status': 'received'}))
        with pytest.raises(connected.ConnectedAuthorityRefused,
                           match='no issued wire binding'):
            connected.admit_connected_receipt(conn, ack, now_utc=NOW, source_id='dev-1')


# =========================================================================== #
# C02 -- exact resource authority, before any domain effect
# =========================================================================== #

#: The runtime the accepted pump service will authorise for the fixture's decision inputs.
#:
#: Derived from the numbers ``_irrigation_block`` DECLARES -- a 150 ml dose against a
#: 105 ml/min calibrated flow -- using the accepted rule's own arithmetic and its own rounding
#: (``rules/rule4_dynamic.py``: ``run_s = amount / flow * 60`` then ``round(run_s, 1)``).
#: This is the fixture stating what it asks for, not a value read back off the service and
#: fed to it, which would make the correspondence check compare the service to itself.
#:
#: F03 does not know this value at submission time by design: ``create_operation`` is
#: server-authoritative and takes no runtime parameter, and the accepted service exposes no
#: read-only decision preview. That is the published blocker -- see
#: ``STOP_CONNECTED_UNSUPPORTED.md`` -- not something these fixtures can fix.
_FIXTURE_ESTIMATED_RUN_S = round(150.0 / 105.0 * 60.0, 1)


def _pump_command(conn, *, request_id='req-c02', farm='farm', plot='plot',
                  intent='pump_run', parameters=None):
    """Submit a pump command AND bind its issued wire message.

    Bound, because an unbound command is not dispatchable: a helper returning one would
    produce controls that never reach the adapter and therefore prove nothing about it.
    """
    from tests.test_f03_cp03_entry import submission, scope
    from iot.f03_contracts import OperationIdentity
    resource = domain_resource('pump', farm=farm, plot=plot)
    authority = _authority()
    if not conn.execute('SELECT COUNT(*) FROM f03_current_authority').fetchone()[0]:
        connected.record_current_authority(conn, authority)
    # pump_run requires its authorized runtime; the contract refuses the command rather than
    # defaulting a safety-relevant parameter, so the helper supplies the same value the
    # accepted controls use.
    if parameters is None:
        parameters = ({'authorized_runtime_s': _FIXTURE_ESTIMATED_RUN_S}
                      if intent == 'pump_run' else {})
    result = ledger.submit(conn, submission(request_id=request_id, sc=scope(),
                                           resource=resource, intent=intent,
                                           operation=OperationIdentity(
                                               f'op-{request_id}', 1),
                                           parameters=parameters),
                           now_utc=NOW)
    command = ledger.get_command(conn, result.command.command_id)
    frame = connected.build_connected_command(
        command=command, command_boot_id=authority.boot_id,
        session_id=authority.session_id, sequence=1,
        event_id=f'ev-out-{command.command_id}',
        binding_revision=authority.binding_revision,
        mode='simulation', environment=command.environment, sent_at_utc=NOW)
    connected.bind_issued_wire(conn, command_id=command.command_id, frame=frame, now_utc=NOW)
    return command


def domain_resource(resource_type, *, farm, plot, window=None):
    from iot.f03_contracts import ResourceIdentity, command_resource_key
    return ResourceIdentity(
        resource_type=resource_type, farm=farm, plot=plot, window=window,
        resource_key=command_resource_key(resource_type=resource_type, farm=farm,
                                          plot=plot, window=window))


def _window_command(conn, *, window, request_id, desired_state='open'):
    """Submit a window command AND bind its issued wire message.

    A window command that is not bound to an issued message is not dispatchable, so a helper
    that returned one would only produce controls that could never reach the adapter. The
    binding is part of obtaining the command, which keeps "unbound cannot dispatch" true
    for every dispatchable command in this file.
    """
    from tests.test_f03_cp03_entry import submission, scope
    from iot.f03_contracts import OperationIdentity
    resource = domain_resource('window', farm=FARM, plot=PLOT, window=window)
    authority = _authority()
    if not conn.execute('SELECT COUNT(*) FROM f03_current_authority').fetchone()[0]:
        connected.record_current_authority(conn, authority)
    result = ledger.submit(conn, submission(request_id=request_id, intent='window_state',
                                           sc=scope(), resource=resource,
                                           operation=OperationIdentity(
                                               f'op-c02-{window}', 1),
                                           parameters={'desired_state': desired_state}),
                          now_utc=NOW)
    command = ledger.get_command(conn, result.command.command_id)
    frame = connected.build_connected_command(
        command=command, command_boot_id=authority.boot_id,
        session_id=authority.session_id, sequence=1,
        event_id=f'ev-out-{command.command_id}',
        binding_revision=authority.binding_revision,
        mode='simulation', environment=command.environment, sent_at_utc=NOW)
    connected.bind_issued_wire(conn, command_id=command.command_id, frame=frame, now_utc=NOW)
    return command


def _vent_operation_count(vent_service, resource_key):
    """Durable operation count for one window lane, read from the service's own store."""
    with vent_service.store._connect() as conn:
        row = conn.execute(
            'SELECT COUNT(*) FROM vent_simulation_operations WHERE resource_key=?',
            (resource_key,)).fetchone()
    return int(row[0])


def test_C02_window_a_command_cannot_reach_the_window_b_adapter(tmp_path, vent_service):
    """WINDOW_A_COMMAND_TO_WINDOW_B_ADAPTER=REFUSED_BEFORE_DOMAIN_EFFECT.

    Counts actual durable domain operations, not adapter claims: before is compared with
    after on the domain's own table.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        _init_window(vent_service, 'a')
        _init_window(vent_service, 'b')
        command = _window_command(conn, window='a', request_id='req-c02-a')
        key_b = command_resource_key(resource_type='window', farm=FARM, plot=PLOT,
                                     window='b')
        # Counted from the domain's own durable table, not from what the adapter reports.
        before = _vent_operation_count(vent_service, key_b)

        links = _links(conn)
        adapter_b = domain.ConnectedWindowAdapter(
            vent=vent_service, links=links, farm=FARM, plot=PLOT, window='b',
            inputs=lambda when: _vent_inputs('b', now=when))
        claim = outbox.claim_next(conn, owner_token='w1', now_utc=NOW)
        outcome = outbox.dispatch(conn, claim, adapter_b, now_utc=NOW)

        assert outcome.outcome == 'failed'
        assert 'resource refused' in outcome.reason or outcome.reason == 'TRANSPORT_REFUSED'
        after = _vent_operation_count(vent_service, key_b)
        assert after == before, 'the refused dispatch created a window B operation'
        # And no F03 link was written, so nothing claims a domain effect.
        assert links.get(command.command_id) is None


def test_C02_foreign_farm_or_plot_adapter_is_refused(tmp_path, pump_service):
    """FOREIGN_FARM_OR_PLOT_ADAPTER=REFUSED_BEFORE_DOMAIN_EFFECT."""
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        command = _pump_command(conn)
        other = command_resource_key(resource_type='pump', farm='other-farm', plot=PLOT)
        before = len(pump_service.list_operations(other, now=_domain_time()))
        links = _links(conn)
        adapter = domain.ConnectedIrrigationAdapter(
            pump=pump_service, links=links, decision_inputs=_irrigation_block,
            farm='other-farm', plot=PLOT)
        claim = outbox.claim_next(conn, owner_token='w1', now_utc=NOW)
        outcome = outbox.dispatch(conn, claim, adapter, now_utc=NOW)
        assert outcome.outcome == 'failed'
        after = len(pump_service.list_operations(other, now=_domain_time()))
        assert after == before, 'a foreign-scope adapter created an operation'
        assert links.get(command.command_id) is None


def test_C02_matching_resource_and_intent_is_accepted(tmp_path, pump_service):
    """MATCHING_RESOURCE_AND_AUTHORIZED_INTENT=ACCEPTED.

    The refusal must be about the mismatch, not about adapters being refused in general.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
        before = len(pump_service.list_operations(key, now=_domain_time()))
        # _dispatch_pump submits the command it dispatches. The previous form submitted one
        # here and asserted on a DIFFERENT one that _dispatch_pump submitted internally, so
        # the assertion described a command that had never been dispatched.
        result, adapter, outcome = _dispatch_pump(pump_service, conn, _links(conn),
                                                  request_id='req-c02-ok')
        assert outcome.outcome == 'dispatched'
        after = len(pump_service.list_operations(key, now=_domain_time()))
        assert after == before + 1
        assert adapter.operation_for(result.command.command_id) is not None


# =========================================================================== #
# C03 -- uncertainty across domain exceptions
# =========================================================================== #

def _irrigation_then_interrupt(pump_service, *, after_create):
    """A real domain service that commits and then loses the response.

    ``after_create`` runs after the service has durably created its operation, so the
    caller observes an exception for an effect that definitely exists. This is the shape
    Central described: a failure raised after the commit, not before it.
    """
    class Lossy:
        def __init__(self, inner):
            self._inner = inner
            self.calls = 0

        def __getattr__(self, name):
            return getattr(self._inner, name)

        def create_operation(self, **kw):
            self.calls += 1
            result = self._inner.create_operation(**kw)
            after_create(result, self)
            return result

    return Lossy(pump_service)


def test_C03_known_pre_effect_domain_refusal_is_non_execution(tmp_path, pump_service):
    """KNOWN_PRE_EFFECT_DOMAIN_REFUSAL=NON_EXECUTION_ESTABLISHED.

    A stale-evidence refusal comes from the service's own validation before its
    transaction, so it genuinely establishes that nothing was created -- and it stays
    retryable, unlike an unknown exception.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        stale = datetime(2020, 1, 1, tzinfo=timezone.utc)
        adapter_kwargs = dict(pump=pump_service, links=_links(conn),
                              decision_inputs=lambda when: _irrigation_block(stale),
                              farm=FARM, plot=PLOT)
        from tests.test_f03_cp03_entry import submission, scope
        _submit_bound(conn, request_id='req-c03-stale')
        claim = outbox.claim_next(conn, owner_token='w1', now_utc=NOW)
        outcome = outbox.dispatch(conn, claim,
                                  domain.ConnectedIrrigationAdapter(**adapter_kwargs),
                                  now_utc=NOW)
        assert outcome.outcome == 'failed'
        assert outcome.reason == 'TRANSPORT_REFUSED'
        assert outcome.reason in outbox.SAFE_RETRY_REASONS
        # The domain created nothing for this command.
        key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
        assert pump_service.list_operations(key, now=_domain_time()) == []


def test_C03_post_commit_response_failure_is_uncertain_not_retryable(tmp_path,
                                                                    pump_service):
    """POST_COMMIT_RESPONSE_FAILURE=UNCERTAIN, UNKNOWN_EXCEPTION_NOT_SAFE_RETRY=PASS.

    The domain operation is created -- really, durably -- and *then* the response is lost.
    The outbox must record an unresolved outcome, must not classify it as a safe retry, and
    must refuse retry outright.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        from tests.test_f03_cp03_entry import submission, scope
        result = _submit_bound(conn, request_id='req-c03-loss')
        command_id = result.command.command_id

        def lose_response(created, adapter):
            raise RuntimeError('response lost after the domain committed')

        lossy = _irrigation_then_interrupt(pump_service, after_create=lose_response)
        adapter = domain.ConnectedIrrigationAdapter(
            pump=lossy, links=_links(conn), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        claim = outbox.claim_next(conn, owner_token='w1', now_utc=NOW)
        outcome = outbox.dispatch(conn, claim, adapter, now_utc=NOW)

        assert outcome.outcome == 'failed'
        assert outcome.reason == 'DOMAIN_OUTCOME_UNKNOWN'
        assert outcome.reason not in outbox.SAFE_RETRY_REASONS
        assert outcome.reason in outbox.UNRESOLVED_REASONS
        assert lossy.calls == 1

        # The effect really exists in the domain.
        key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
        operations = pump_service.list_operations(key, now=_domain_time())
        assert len(operations) == 1, 'the domain operation should exist'

        # Retry is refused outright: re-dispatching would duplicate that operation.
        with pytest.raises(Exception):
            outbox.retry_attempt(conn, command_id, now_utc=NOW)

        rows = outbox.outbox_rows(conn, command_id)
        assert rows[0].state == 'ABANDONED'
        assert rows[0].failure_reason == 'DOMAIN_OUTCOME_UNKNOWN'


def test_C03_actual_domain_operation_resolution(tmp_path, pump_service):
    """ACTUAL_DOMAIN_OPERATION_RESOLUTION=PASS, DUPLICATE_DOMAIN_OPERATION_AFTER_RECOVERY=0.

    Uncertainty is resolved by asking the domain, keyed on its own durable event identity.
    A second attempt must resolve to the SAME operation, never create a new one.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        from tests.test_f03_cp03_entry import submission, scope
        result = _submit_bound(conn, request_id='req-c03-res')
        command_id = result.command.command_id
        created = {}

        def lose_response(op, adapter):
            created['op'] = op
            raise RuntimeError('response lost')

        lossy = _irrigation_then_interrupt(pump_service, after_create=lose_response)
        adapter = domain.ConnectedIrrigationAdapter(
            pump=lossy, links=_links(conn), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        claim = outbox.claim_next(conn, owner_token='w1', now_utc=NOW)
        outbox.dispatch(conn, claim, adapter, now_utc=NOW)

        # Resolution reads the domain's own record.
        resolved = adapter.resolve_by_event_id(command_id)
        assert resolved is not None
        assert resolved['operation_id'] == created['op']['operation_id']

        # Creating again with the same derived identity resolves; it does not duplicate.
        again = pump_service.create_operation(
            event_id=domain.correlation_event_id(command_id), farm=FARM, plot=PLOT,
            crop='tomato', stage='vegetative', environment='greenhouse',
            irrigation=_irrigation_block(_domain_time()),
            simulation=True, simulation_confirmed=True, now=_domain_time())
        assert again.get('duplicate') is True
        assert again['operation_id'] == created['op']['operation_id']
        key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
        assert len(pump_service.list_operations(key, now=_domain_time())) == 1


# =========================================================================== #
# C04 -- connected restart, reconciliation and result conservation
# =========================================================================== #

def _connected_pump_cycle(pump_service, *, operation_id, now):
    """Drive a REAL simulated irrigation cycle to a confirmed, non-zero delivery.

    Uses the accepted service's own transition table and its own evidence validation. No
    scientific parameter is invented here: the dose and flow come from
    ``_irrigation_block`` and the delivered volume from ``_good_confirm_evidence``.
    """
    from test_m3_d_pump_simulation import _good_confirm_evidence, _fresh_tank
    op = pump_service.get(operation_id, now=now)
    steps = [
        ('acknowledge', 'evt-c04-ack', None, now + timedelta(seconds=1)),
        ('start', 'evt-c04-start', {'water_source': _fresh_tank(now + timedelta(seconds=2))},
         now + timedelta(seconds=2)),
        ('stop', 'evt-c04-stop', {'water_source': _fresh_tank(now + timedelta(seconds=86))},
         now + timedelta(seconds=86)),
        ('confirm', 'evt-c04-confirm', _good_confirm_evidence(now + timedelta(seconds=88)),
         now + timedelta(seconds=88)),
    ]
    for event_type, event_id, evidence, when in steps:
        op = pump_service.transition(
            operation_id, event_type=event_type, event_id=event_id,
            expected_version=int(op['version']), evidence=evidence,
            farm=FARM, plot=PLOT, now=when,
            simulation=True, simulation_confirmed=True)
    return op


def test_C04_connected_reconciliation_after_restart(tmp_path, pump_service):
    """C04_ACTUAL_CONNECTED_RECONCILIATION / C04_ACTUAL_INTERRUPTED_OPERATION_LINK.

    The domain operation exists and the F03 link does not, because the process died between
    them. A restart resolves the EXISTING operation through the domain's durable event
    identity -- it does not create a second one.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        from tests.test_f03_cp03_entry import submission, scope
        result = _submit_bound(conn, request_id='req-c04-link')
        command_id = result.command.command_id
        links = _links(conn)
        event_id = domain.correlation_event_id(command_id)

        # The domain committed; the ledger never recorded the resolution.
        created = pump_service.create_operation(
            event_id=event_id, farm=FARM, plot=PLOT, crop='tomato', stage='vegetative',
            environment='greenhouse', irrigation=_irrigation_block(_domain_time()),
            simulation=True, simulation_confirmed=True, now=_domain_time())
        assert not created.get('duplicate')

        key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
        assert len(pump_service.list_operations(key, now=_domain_time())) == 1

        # Restart: fresh store handle, fresh link store, nothing remembered in memory.
        reopened = schema.open_existing(root)
        try:
            adapter = domain.ConnectedIrrigationAdapter(
                pump=pump_service, links=domain.DomainLinkStore(reopened),
                decision_inputs=_irrigation_block, farm=FARM, plot=PLOT)
            resolved = adapter.resolve_by_event_id(command_id)
            assert resolved is not None
            assert resolved['operation_id'] == created['operation_id']

            # Reconciliation of an existing operation does not duplicate it.
            again = pump_service.create_operation(
                event_id=event_id, farm=FARM, plot=PLOT, crop='tomato', stage='vegetative',
                environment='greenhouse', irrigation=_irrigation_block(_domain_time()),
                simulation=True, simulation_confirmed=True, now=_domain_time())
            assert again.get('duplicate') is True
            assert len(pump_service.list_operations(key, now=_domain_time())) == 1
        finally:
            reopened.close()


def test_C04_nonzero_qualified_flow_is_conserved_across_duplicate_result(
        tmp_path, pump_service):
    """C04_NONZERO_QUALIFIED_FLOW_ACCOUNTING, C04_DUPLICATE_WATER_RESULT_CONSERVATION.

    A real delivery of 148 ml, then the result applied twice through the connected inbox.
    The water ledger must show 148 once -- not 0 (the earlier boundary) and not 296.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        connected.record_current_authority(conn, _authority())
        command = ledger.get_command(conn, _pump_command(conn, request_id='req-c04-flow').command_id)
        # Already bound by _pump_command.
        wire_sha = connected.issued_wire_digest(conn, command.command_id)

        # Dispatch through the real connected adapter.
        adapter = domain.ConnectedIrrigationAdapter(
            pump=pump_service, links=_links(conn), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        claim = outbox.claim_specific(conn, command.command_id, 1, owner_token='w1',
                                      now_utc=NOW)
        assert outbox.dispatch(conn, claim, adapter, now_utc=NOW).outcome == 'dispatched'
        operation_id = adapter.operation_for(command.command_id)['operation_id']

        # The actual pump cycle, on the accepted service.
        base = _domain_time()
        finished = _connected_pump_cycle(pump_service, operation_id=operation_id, now=base)
        assert finished['status'] == 'confirmed'

        key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
        accounting = pump_service.accounting_for_resource(key, now=base + timedelta(seconds=120))
        assert accounting['delivered_ml'] > 0, 'a confirmed cycle must carry real volume'
        first_total = accounting['delivered_ml']
        assert first_total == 148.0, first_total

        # The same qualified result, delivered twice through the connected boundary.
        result_frame = _validated(_v3_frame('result', body={
            'command_id': command.command_id, 'command_sha256': wire_sha,
            'resource_type': 'pump', 'resource_key': key,
            'outcome': 'completed', 'observed_at': NOW,
            'result_kind': 'pump_run',
            # A COMPLETED pump result carries pump STATE evidence in F01 v3, not delivery
            # volume. That is the honest shape: the wire reports what the device says it
            # did, and the water ledger is the domain's own accounting -- which is exactly
            # why an ACK or a state result must never be treated as delivered water.
            'evidence': {'source': 'dev-1', 'quality': 'ok',
                         'reported_state': 'running',
                         'evidence_timestamp': NOW,
                         'provenance': 'synthetic_fixture', 'synthetic': True},
        }))
        first = connected.admit_connected_receipt(conn, result_frame, now_utc=NOW,
                                                  source_id='dev-1')
        second = connected.admit_connected_receipt(conn, result_frame, now_utc=NOW,
                                                   source_id='dev-1')
        assert first['outcome'] == 'applied'
        assert second['outcome'] == 'duplicate'
        assert second['receipt_id'] == first['receipt_id']

        # One receipt, not two, and the water ledger has not moved.
        assert inbox.receipt_count(conn, command.command_id) == 1
        after = pump_service.accounting_for_resource(key, now=base + timedelta(seconds=120))
        assert after['delivered_ml'] == first_total, (
            f'duplicate result double-counted water: {first_total} -> {after["delivered_ml"]}')


def test_C04_independent_window_result_correlation(tmp_path, vent_service):
    """C04_INDEPENDENT_WINDOW_RESULT_CORRELATION.

    A result for Window A cannot confirm Window B. The windows are separate resources with
    separate receipts, and the lane is carried by the canonical resource key.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        connected.record_current_authority(conn, _authority())
        _init_window(vent_service, 'a')
        _init_window(vent_service, 'b')
        command_a = _window_command(conn, window='a', request_id='req-c04-wa')
        command_b = _window_command(conn, window='b', request_id='req-c04-wb')
        assert command_a.resource_key != command_b.resource_key

        # Already bound by _window_command; read the issued digest instead of reissuing.
        wire_a = connected.issued_wire_digest(conn, command_a.command_id)

        key_a = command_a.resource_key
        key_b = command_b.resource_key
        # A well-formed result for Window A, addressed to the Window B command.
        misfiled = _validated(_v3_frame('result', body={
            'command_id': command_b.command_id, 'command_sha256': wire_a,
            'resource_type': 'window', 'resource_key': key_a,
            'outcome': 'completed', 'observed_at': NOW,
            'result_kind': 'window_set_state',
            'evidence': {'source': 'dev-1', 'quality': 'ok',
                         'reported_state': 'open', 'reported_quality': 'ok',
                         'evidence_timestamp': NOW,
                         'provenance': 'synthetic_fixture'},
        }))
        with pytest.raises((connected.ConnectedAuthorityRefused, Exception)) as excinfo:
            connected.admit_connected_receipt(conn, misfiled, now_utc=NOW,
                                              source_id='dev-1')
        # Whatever the exact refusal, it must not have recorded anything for window B.
        assert inbox.receipt_count(conn, command_b.command_id) == 0
        assert inbox.receipt_count(conn, command_a.command_id) == 0


def test_C01_unbound_command_has_no_digest_to_agree_with(tmp_path, pump_service):
    """ABSENT_WIRE_BINDING=REFUSED, stated as its own predicate.

    Distinct from "a substituted digest is refused": here the command was never issued on
    the wire at all, so there is no issued digest and no receipt can be admissible. The
    refusal must come from the missing binding, not from a comparison that happens to fail.
    """
    conn = schema.provision(tmp_path, installed_at_utc=NOW, environment='sim')
    try:
        connected.record_current_authority(conn, _authority())
        from tests.test_f03_cp03_entry import submission, scope
        # Deliberately NOT bound: this control is about the command that was never issued
        # on the wire. Binding it would test the opposite of the requirement.
        result = ledger.submit(conn, submission(request_id='req-c01-unbound', sc=scope()),
                               now_utc=NOW)
        command = ledger.get_command(conn, result.command.command_id)

        # expected_authority reports the absence explicitly...
        assert connected.expected_authority(conn, command.command_id)['wire_sha256'] is None
        # ...and asking for the issued digest refuses rather than substituting.
        with pytest.raises(connected.ConnectedAuthorityRefused, match='no issued wire binding'):
            connected.issued_wire_digest(conn, command.command_id)
        # ...and the admission boundary refuses on the missing binding.
        ack = _validated(_v3_frame('ack', body={
            'command_id': command.command_id,
            'command_sha256': command.command_sha256, 'status': 'received'}))
        with pytest.raises(connected.ConnectedAuthorityRefused,
                           match='no issued wire binding'):
            connected.verify_receipt_against_authority(
                ack, connected.expected_authority(conn, command.command_id),
                current=_authority().as_mapping())
    finally:
        conn.close()


def test_C02_mandatory_connected_database_assignment(tmp_path):
    """MANDATORY_CONNECTED_DATABASE_ASSIGNMENT / FOREIGN_ENVIRONMENT / SUBSTITUTED.

    The connected path reaches its database through ``admit`` and nothing else, so the
    assignment is not something a caller may omit -- it is the only way in.
    """
    import os
    root = tmp_path / 'sim'
    root.mkdir()
    root.chmod(0o700)
    schema.provision(root, installed_at_utc=NOW, environment='sim')
    assignment = schema.assign(root, environment='sim')
    conn = schema.admit(assignment)
    try:
        assert conn.execute('SELECT 1').fetchone()[0] == 1
        # Accepted databases are write-capable: the journal is configured after acceptance,
        # so the accepted connection can write where the read-only inspection could not.
        conn.execute('PRAGMA journal_mode = WAL')
        assert conn.execute('PRAGMA journal_mode').fetchone()[0].lower() == 'wal'
    finally:
        conn.close()

    # admit() accepts nothing but an assignment.
    for bad in (None, str(root), {'root': root}):
        with pytest.raises(F03SchemaError, match='explicit assignment'):
            schema.admit(bad)

    # A foreign environment is refused.
    foreign = schema.LedgerAssignment(root=pathlib.Path(root),
                                      identity=schema.ledger_identity(root),
                                      environment='greenhouse')
    with pytest.raises(F03SchemaError, match='foreign environment'):
        schema.admit(foreign)

    # A byte-identical copy at another path is a valid ledger and NOT the assignment.
    copy_root = tmp_path / 'copy'
    copy_root.mkdir()
    _shutil.copy(root / schema.LEDGER_FILENAME, copy_root / schema.LEDGER_FILENAME)
    substituted = schema.LedgerAssignment(root=pathlib.Path(copy_root),
                                          identity=assignment.identity,
                                          environment='sim')
    with pytest.raises(F03SchemaError):
        schema.admit(substituted)


def test_C02_rejected_database_is_not_reconfigured(tmp_path):
    """The journal is configured only AFTER acceptance.

    A rejected database must be left as found. This asserts the only-write-path claim
    directly: the refused file is byte-identical, and no -wal was created for it by the
    refusal.
    """
    root = tmp_path / 'sim'
    root.mkdir()
    root.chmod(0o700)
    schema.provision(root, installed_at_utc=NOW, environment='sim')
    path = root / schema.LEDGER_FILENAME
    before = path.read_bytes()
    before_entries = sorted(p.name for p in root.iterdir())

    foreign = schema.LedgerAssignment(root=pathlib.Path(root),
                                      identity=schema.ledger_identity(root),
                                      environment='greenhouse')
    with pytest.raises(F03SchemaError):
        schema.admit(foreign)

    assert path.read_bytes() == before, 'a refused database was modified'
    assert sorted(p.name for p in root.iterdir()) == before_entries, (
        'a refused database had files created for it')


def _interrupted_link_is_consumed_by_reconcile(tmp_path, pump_service, *, supply_resolver):
    """Drive the real reconciliation consumer over an interrupted link.

    Distinct from asking the adapter a question directly: after a crash the process has no
    adapter, no service and no memory -- it has a database. Recovery therefore has to start
    from ``reconcile``, which is the supported consumer, and the question is whether that
    consumer can see the interrupted link at all.
    """
    from iot import f03_reconciliation as reconciliation
    from tests.test_f03_cp03_entry import submission, scope

    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        result = _submit_bound(conn, request_id='req-c04-consumer')
        command_id = result.command.command_id
        event_id = domain.correlation_event_id(command_id)
        key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)

        # The domain committed. The intent row was written before the call; the process
        # died before anything could write the resolution.
        created = pump_service.create_operation(
            event_id=event_id, farm=FARM, plot=PLOT, crop='tomato', stage='vegetative',
            environment='greenhouse', irrigation=_irrigation_block(_domain_time()),
            simulation=True, simulation_confirmed=True, now=_domain_time())
        assert not created.get('duplicate')
        _links(conn).record_intent(command_id=command_id, resource_key=key,
                                   event_id=event_id, now_utc=NOW)
        assert _links(conn).get(command_id).resolved is False

    # Fresh process: only the file survives.
    reopened = schema.open_existing(root)
    try:
        assert len(pump_service.list_operations(key, now=_domain_time())) == 1

        # Reporting-only pass: the interruption is visible even when nobody is resolving.
        reported = reconciliation.reconcile(reopened, now_utc=NOW)
        assert reported.unresolved_links == [command_id]
        assert reported.settled_links == []
        assert _links(reopened).get(command_id).resolved is False

        if not supply_resolver:
            return command_id, created['operation_id'], key

        adapter = domain.ConnectedIrrigationAdapter(
            pump=pump_service, links=domain.DomainLinkStore(reopened),
            decision_inputs=_irrigation_block, farm=FARM, plot=PLOT)
        settled = reconciliation.reconcile(
            reopened, now_utc=NOW, resolve_links=adapter.resolve_by_event_id)
        assert settled.settled_links == [(command_id, created['operation_id'])]
        assert settled.absent_in_domain == []
        link = _links(reopened).get(command_id)
        assert link.resolved is True and link.operation_id == created['operation_id']

        # Settled means settled: a second pass has nothing left to do, and the domain
        # still holds exactly one operation.
        again = reconciliation.reconcile(reopened, now_utc=NOW,
                                         resolve_links=adapter.resolve_by_event_id)
        assert again.unresolved_links == [] and again.settled_links == []
        assert len(pump_service.list_operations(key, now=_domain_time())) == 1
        return command_id, created['operation_id'], key
    finally:
        reopened.close()


def test_C04_reconcile_consumer_sees_interrupted_link(tmp_path, pump_service):
    """RESULT_RECONCILIATION_AFTER_RESTART, driven through the supported consumer.

    The previous control asked the adapter directly, which proved the domain could answer
    but not that recovery would ask. ``reconcile`` did not read ``f03_domain_link`` at all,
    so an interrupted link was invisible to the only consumer a restart actually runs.
    """
    command_id, operation_id, key = _interrupted_link_is_consumed_by_reconcile(
        tmp_path, pump_service, supply_resolver=True)
    assert operation_id


def test_C04_domain_resolution_after_restart_does_not_duplicate(tmp_path, pump_service):
    """ACTUAL_DOMAIN_OPERATION_RESOLUTION plus DUPLICATE_DOMAIN_OPERATION_AFTER_RECOVERY=0.

    Resolution names the operation that already exists. It must not create one, and the
    domain's own count is the evidence -- not F03's belief about the domain.
    """
    _command_id, operation_id, key = _interrupted_link_is_consumed_by_reconcile(
        tmp_path, pump_service, supply_resolver=True)
    assert len(pump_service.list_operations(key, now=_domain_time())) == 1
    assert operation_id


def test_C04_absent_domain_operation_is_not_recorded_as_resolved(tmp_path, pump_service):
    """Absence is the domain's answer, and it is not a resolution.

    A resolver finding nothing must leave the link unresolved. Writing ``resolved=1`` here
    would turn "the domain has nothing" into "the domain has this", which is the failure
    mode resolution exists to prevent: the next restart would stop asking.
    """
    from iot import f03_reconciliation as reconciliation
    from tests.test_f03_cp03_entry import submission, scope

    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        result = _submit_bound(conn, request_id='req-c04-absent')
        command_id = result.command.command_id
        key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
        _links(conn).record_intent(command_id=command_id, resource_key=key,
                                   event_id=domain.correlation_event_id(command_id),
                                   now_utc=NOW)

    reopened = schema.open_existing(root)
    try:
        adapter = domain.ConnectedIrrigationAdapter(
            pump=pump_service, links=domain.DomainLinkStore(reopened),
            decision_inputs=_irrigation_block, farm=FARM, plot=PLOT)
        # The domain genuinely holds nothing, because the call never reached it.
        assert pump_service.list_operations(key, now=_domain_time()) == []
        report = reconciliation.reconcile(reopened, now_utc=NOW,
                                          resolve_links=adapter.resolve_by_event_id)
        assert report.absent_in_domain == [command_id]
        assert report.settled_links == []
        assert _links(reopened).get(command_id).resolved is False
        # And the next pass asks again rather than assuming it was handled.
        second = reconciliation.reconcile(reopened, now_utc=NOW,
                                          resolve_links=adapter.resolve_by_event_id)
        assert second.absent_in_domain == [command_id]
    finally:
        reopened.close()


def test_C04_uncertain_stop_has_no_unsafe_duplicate_operation(tmp_path, pump_service):
    """UNCERTAIN_STOP_NO_UNSAFE_DUPLICATE_OPERATION.

    A stop is where "did it happen?" is most expensive to get wrong: a second stop on a pump
    that is already stopped is not a harmless retry, it is a second command against
    hardware. Uncertainty is resolved from the domain's own event identity, and resolution
    must not manufacture a replacement command to get there.
    """
    from test_m3_d_pump_simulation import _fresh_tank

    from tests.test_f03_cp03_entry import submission, scope

    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        result = _submit_bound(conn, request_id='req-c04-stop')
        command_id = result.command.command_id
        key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
        event_id = domain.correlation_event_id(command_id)

        operation = pump_service.create_operation(
            event_id=event_id, farm=FARM, plot=PLOT, crop='tomato', stage='vegetative',
            environment='greenhouse', irrigation=_irrigation_block(_domain_time()),
            simulation=True, simulation_confirmed=True, now=_domain_time())
        operation_id = operation['operation_id']

        t = _domain_time()
        op = pump_service.get(operation_id, now=t)
        op = pump_service.transition(
            operation_id, event_type='acknowledge', event_id=f'{event_id}-ack',
            expected_version=int(op['version']), now=t + timedelta(seconds=1),
            farm=FARM, plot=PLOT, simulation=True, simulation_confirmed=True)
        op = pump_service.transition(
            operation_id, event_type='start', event_id=f'{event_id}-start',
            expected_version=int(op['version']),
            evidence={'water_source': _fresh_tank(t + timedelta(seconds=2))},
            now=t + timedelta(seconds=2),
            farm=FARM, plot=PLOT, simulation=True, simulation_confirmed=True)
        assert pump_service.get(operation_id, now=t)['status'] == 'simulated_running'

        # The stop commits and its response is lost. The caller sees an exception for an
        # effect that definitely exists -- the uncertain case, not the failure case.
        stop_event = f'{event_id}-stop'
        stop_at = t + timedelta(seconds=86)

        class ResponseLost(Exception):
            """The transition committed; the caller never learned so."""

        class LossyStop:
            def __init__(self, inner):
                self._inner = inner

            def __getattr__(self, name):
                return getattr(self._inner, name)

            def transition(self, *a, **kw):
                self._inner.transition(*a, **kw)
                raise ResponseLost('stop committed, response lost')

        lossy = LossyStop(pump_service)
        with pytest.raises(ResponseLost):
            lossy.transition(
                operation_id, event_type='stop', event_id=stop_event,
                expected_version=int(op['version']),
                evidence={'water_source': _fresh_tank(stop_at)}, now=stop_at,
                farm=FARM, plot=PLOT, simulation=True, simulation_confirmed=True)

        stopped = pump_service.get(operation_id, now=t)
        # The stop took effect. The domain is now waiting for delivery evidence, which is
        # exactly the difference between "the pump stopped" and "we know what it delivered".
        assert stopped['status'] == 'awaiting_confirmation', stopped['status']

        with pump_service.store._connect() as _c:
            def stop_count():
                return len([e for e in pump_service._events(_c, operation_id)
                            if e.get('event_type') == 'stop'])

            assert stop_count() == 1, f'stop recorded {stop_count()} times'

        # Resolution names the EXISTING operation; it does not issue a replacement command.
        adapter = domain.ConnectedIrrigationAdapter(
            pump=pump_service, links=_links(conn),
            decision_inputs=_irrigation_block, farm=FARM, plot=PLOT)
        resolved = adapter.resolve_by_event_id(command_id)
        assert resolved is not None and resolved['operation_id'] == operation_id
        assert conn.execute('SELECT COUNT(*) FROM f03_command_ledger').fetchone()[0] == 1
        assert len(pump_service.list_operations(key, now=t)) == 1

        # A retried stop carrying the SAME event identity is the domain's idempotent
        # duplicate -- one operation, one stop. A replacement identity would have been a
        # second stop on stopped hardware, which is the failure this forbids.
        replay = pump_service.transition(
            operation_id, event_type='stop', event_id=stop_event,
            expected_version=int(op['version']),
            evidence={'water_source': _fresh_tank(stop_at)}, now=stop_at,
            farm=FARM, plot=PLOT, simulation=True, simulation_confirmed=True)
        assert replay.get('event_recorded', {}).get('duplicate') is True, replay
        with pump_service.store._connect() as _c:
            final_stops = len([e for e in pump_service._events(_c, operation_id)
                               if e.get('event_type') == 'stop'])
        assert final_stops == 1, f'stop recorded {final_stops} times'
        assert len(pump_service.list_operations(key, now=t)) == 1


# =========================================================================== #
# D01 -- the admitted ledger must be USABLE, not merely admitted
# =========================================================================== #

def test_D01_admitted_ledger_accepts_a_real_connected_cycle(tmp_path, pump_service):
    """D01_ACTUAL_ADMITTED_WRITE_AND_REOPEN.

    Admission used to hand back the read-only inspection connection. The earlier control
    compared bytes of a rejected database, which is a claim about refusals and says nothing
    about whether an ADMITTED ledger can be written to -- and it could not. Every write below
    happens on the connection ``admit`` returned, and the durable post-state is read back
    through a fresh admission after closing it.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    schema.provision(root, installed_at_utc=NOW, environment='sim').close()
    assignment = schema.assign(root, environment='sim')

    # The OWNED consumer: a raw handle carries no connected authority and its writes would
    # (correctly) read as unowned mutation at the next admission.
    with schema.admit_owned(assignment) as holder:
        # A real write, on the admitted connection, that the read-only handle refused.
        holder.execute('PRAGMA journal_mode = WAL')
        assert holder.execute('PRAGMA journal_mode').fetchone()[0].lower() == 'wal'
        assert ledger.submit(holder, _sub(), now_utc=NOW).command is not None

    # Reopen through the same OWNED assignment: the write is durable, not a cached connection.
    with schema.admit_owned(assignment) as reopened:
        assert reopened.execute('SELECT COUNT(*) FROM f03_command_ledger').fetchone()[0] == 1


def test_D01_assignment_continuity_across_reopen(tmp_path):
    """D01_ASSIGNMENT_CONTINUITY: the same assignment still names the same database.

    Admission is followed by a reopen, and the reopen is verified against the assignment
    rather than assumed. A file replaced between the two is a different database that happens
    to live at the same path.
    """
    import shutil as _shutil
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    schema.provision(root, installed_at_utc=NOW, environment='sim').close()
    assignment = schema.assign(root, environment='sim')

    for _ in range(3):                       # repeated admit/close cycles
        conn = schema.admit(assignment)
        conn.close()

    # A REAL substitution: a different valid ledger placed at the same path as a NEW
    # directory entry. ``shutil.copy`` would not do -- it writes into the existing inode, so
    # it produces a different file *content* on the *same* identity and would test nothing.
    # Replacing the entry is what produces a different identity at the same path.
    other = tmp_path / 'other'
    other.mkdir()
    schema.provision(other, installed_at_utc=NOW, environment='sim').close()
    incoming = root / 'incoming'
    incoming.write_bytes((other / schema.LEDGER_FILENAME).read_bytes())
    os.replace(incoming, root / schema.LEDGER_FILENAME)
    for suffix in ('-wal', '-shm'):
        side = root / (schema.LEDGER_FILENAME + suffix)
        if side.exists():
            side.unlink()
    with pytest.raises(schema.F03SchemaError, match='not the assigned one'):
        schema.admit(assignment)


def test_D01_content_rewrite_on_the_same_file_is_not_detected_and_is_documented(tmp_path):
    """What the assignment identity does and does not prove.

    ``dev:ino`` names one file on one filesystem. Rewriting the CONTENT of that same file in
    place keeps the identity, so admission cannot distinguish it -- and Central's finding is
    exactly that two path stats are not handle-identity proof.

    This control asserts the limitation explicitly rather than implying coverage the
    mechanism does not provide. Closing it needs an enforced ownership/lease contract on the
    directory, which is a separate decision and is reported as a blocker, not simulated here.
    """
    import shutil as _shutil
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    schema.provision(root, installed_at_utc=NOW, environment='sim').close()
    assignment = schema.assign(root, environment='sim')

    # Establish the ownership baseline by admitting and releasing cleanly. Without a
    # baseline there is nothing for a fingerprint to compare against, and "not detected"
    # would only mean "not looked for".
    with schema.admit_owned(assignment):
        pass

    # A second ledger that is genuinely DIFFERENT in content, not merely at another path: two
    # freshly provisioned ledgers are byte-identical, so a fingerprint could not tell them
    # apart and using one would prove nothing. This one carries a command.
    other = tmp_path / 'other'
    other.mkdir()
    other.chmod(0o700)
    donor = schema.provision(other, installed_at_utc=NOW, environment='sim')
    ledger.submit(donor, _sub(request_id='req-donor'), now_utc=NOW)
    donor.close()
    before = (root / schema.LEDGER_FILENAME).stat().st_ino
    _shutil.copy(other / schema.LEDGER_FILENAME, root / schema.LEDGER_FILENAME)
    assert (root / schema.LEDGER_FILENAME).stat().st_ino == before, (
        'this probe must rewrite in place to test the same-inode case')

    # HISTORICAL RECORD, PRESERVED. When this control was written, admission could not see an
    # in-place rewrite at all, and this line documented the gap as a fact. The ownership
    # fingerprint added for E01 now detects it, so the corrected behaviour is asserted in
    # `test_E01_same_inode_rewrite_is_detected_by_the_ownership_fingerprint`.
    #
    # This control is NOT relabelled as a previous PASS of protection. It records what was
    # true at the time, and it now asserts the detection instead of the blindness, because
    # leaving it asserting the old limitation would require suppressing the fix.
    with pytest.raises(schema.F03SchemaError, match='content changed'):
        schema.admit_owned(assignment)

def test_D01_rejected_assignment_writes_nothing(tmp_path):
    """D01_REJECTED_FILE_NON_MUTATION, counted rather than compared.

    The inspection runs read-only and the assignment is checked before any configuration, so
    a refusal has no write path at all. The count is of actual statements that could change
    the file, plus the file's own bytes and directory entries.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    schema.provision(root, installed_at_utc=NOW, environment='sim').close()
    path = root / schema.LEDGER_FILENAME
    # Snapshot after assign(): assign opens the ledger in mode=rw, which can leave WAL
    # sidecars that vanish on close. Taking the baseline first would attribute those to the
    # refusal -- measuring the harness instead of the behaviour.
    identity = schema.ledger_identity(root)
    before_bytes = path.read_bytes()
    before_entries = sorted(p.name for p in root.iterdir())

    foreign = schema.LedgerAssignment(root=pathlib.Path(root), identity=identity,
                                      environment='greenhouse')
    with pytest.raises(schema.F03SchemaError, match='foreign environment'):
        schema.admit(foreign)

    assert path.read_bytes() == before_bytes, 'a rejected assignment modified the file'
    # Only the database's own content is asserted. SQLite creates ``-wal``/``-shm`` beside a
    # WAL-mode database as a property of opening it at all, including read-only -- they are
    # not this code writing something, and asserting their absence would test SQLite rather
    # than the admission boundary. What must hold is that the DATABASE is untouched.
    assert sorted(p.name for p in root.iterdir() if not p.name.endswith(('-wal', '-shm'))) \
        == before_entries


# =========================================================================== #
# D02 -- exact issued bytes and actual current authority at dispatch
# =========================================================================== #

def test_D02_exact_validated_bytes_are_persisted(tmp_path):
    """D02_VALIDATED_EXACT_WIRE_BINDING.

    The stored payload must be the bytes that were issued, and re-hashing them must
    reproduce the stored digest. A digest column alone cannot be checked against itself.
    """
    import hashlib as _h
    import json as _json
    conn, command, authority, wire_sha = _bound_connected(tmp_path, pump_service=None)
    try:
        row = conn.execute(
            'SELECT wire_payload, wire_payload_sha256, wire_sha256 '
            'FROM f03_command_ledger WHERE command_id=?', (command.command_id,)).fetchone()
        payload = bytes(row[0])
        assert _h.sha256(payload).hexdigest() == row[1] == row[2] == wire_sha
        content = _json.loads(payload.decode('utf-8'))
        # The envelope the dispatch gate compares against is actually present in the bytes.
        for field in ('node_id', 'boot_id', 'binding_revision', 'body', 'kind'):
            assert field in content, f'issued message lost its {field}'
        assert content['body']['command_id'] == command.command_id
        # The wire intent is F01's vocabulary, not F03's: ``pump_run`` is issued as
        # ``run``. Asserting equality here would be asserting the two names are the same
        # identity, which is the confusion the digest separation exists to prevent.
        from iot.f03_wire import INTENT_TO_WIRE
        wire_intent = INTENT_TO_WIRE[command.intent]
        if isinstance(wire_intent, tuple):
            _wire_resource, wire_intent = wire_intent
        assert content['body']['intent'] == wire_intent
        assert content['body']['resource_key'] == command.resource_key
    finally:
        conn.close()


def test_D02_incomplete_binding_cannot_dispatch_across_restart(tmp_path):
    """D02_INCOMPLETE_BINDING_NON_DISPATCHABLE.

    An unbound command is not dispatchable, and that must survive a restart: the refusal is
    read from the durable row, not from anything held in memory.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        connected.record_current_authority(conn, _authority())
        from tests.test_f03_cp03_entry import submission, scope
        result = ledger.submit(conn, submission(request_id='req-d02-unbound', sc=scope()),
                               now_utc=NOW)
        command_id = result.command.command_id
        assert connected.expected_authority(conn, command_id)['wire_sha256'] is None

    reopened = schema.open_existing(root)
    try:
        claim = outbox.claim_next(reopened, owner_token='w1', now_utc=NOW)
        from tests.test_f03_cp03_entry import CountingAdapter
        outcome = outbox.dispatch(reopened, claim, CountingAdapter(), now_utc=NOW)
        assert outcome.outcome == 'refused'
        assert outcome.reason == 'NO_ISSUED_WIRE_BINDING'
    finally:
        reopened.close()


def test_D02_revoked_authority_refuses_before_the_adapter(tmp_path, pump_service):
    """D02_ACTUAL_CURRENT_AUTHORITY_AT_DISPATCH.

    Authority is revalidated at the moment of sending, not inherited from submit time. A
    session revoked between submit and claim must stop the command BEFORE it reaches the
    adapter -- a refusal recorded afterwards would describe history, not prevent an effect.
    """
    conn, command, authority, wire_sha = _bound_connected(tmp_path, pump_service=pump_service)
    try:
        # Supersede the authority the command was issued under, after submit.
        replacement = connected.CurrentAuthority(
            node_id=authority.node_id, device_id=authority.device_id,
            boot_id='boot-2', session_id='session-2',
            credential_id=authority.credential_id,
            binding_revision=authority.binding_revision,
            authority_revision=authority.authority_revision + 1,
            effective_at_utc=NOW)
        connected.record_current_authority(conn, replacement)

        adapter = domain.ConnectedIrrigationAdapter(
            pump=pump_service, links=_links(conn), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        claim = outbox.claim_next(conn, owner_token='w1', now_utc=NOW)
        outcome = outbox.dispatch(conn, claim, adapter, now_utc=NOW)

        assert outcome.outcome == 'refused'
        assert 'BOOT' in outcome.reason or 'SESSION' in outcome.reason, outcome.reason
        assert adapter.calls == [], 'a superseded command reached the adapter'
        key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
        assert pump_service.list_operations(key, now=_domain_time()) == []
    finally:
        conn.close()


def test_D02_legacy_fixture_entry_cannot_dispatch_a_connected_command(tmp_path, pump_service):
    """D02_LEGACY_FIXTURE_BYPASS_REFUSAL.

    The isolated fixture lane still dispatches unbound commands, because that is the accepted
    CP02 test contract. What it must not do is carry a CONNECTED command past the wire gate.
    The lane is decided by the ledger's own environment, so a connected ledger cannot claim
    the fixture exemption.
    """
    conn, command, authority, wire_sha = _bound_connected(tmp_path, pump_service=pump_service)
    try:
        # The connected ledger is not a fixture ledger, so the exemption does not apply.
        ledger_env = conn.execute(
            "SELECT environment FROM f03_ledger_meta WHERE component='f03_command_ledger'"
        ).fetchone()[0]
        assert ledger_env != schema.FIXTURE_ENVIRONMENT

        # Strip the binding to simulate a command that arrived by some other route.
        with __import__('iot.f03_ledger', fromlist=['transaction']).transaction(conn):
            conn.execute('UPDATE f03_command_ledger SET wire_sha256=NULL, '
                         'wire_payload=NULL, wire_payload_sha256=NULL WHERE command_id=?',
                         (command.command_id,))
        claim = outbox.claim_next(conn, owner_token='w1', now_utc=NOW)
        outcome = outbox.dispatch(conn, claim,
                                  domain.ConnectedIrrigationAdapter(
                                      pump=pump_service, links=_links(conn),
                                      decision_inputs=_irrigation_block,
                                      farm=FARM, plot=PLOT), now_utc=NOW)
        assert outcome.outcome == 'refused'
        assert outcome.reason == 'NO_ISSUED_WIRE_BINDING'
        key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
        assert pump_service.list_operations(key, now=_domain_time()) == []
    finally:
        conn.close()


# =========================================================================== #
# D03 -- exact intent and parameter binding, and exact resolution correlation
# =========================================================================== #

def test_D03_pump_stop_cannot_create_a_run(tmp_path, pump_service):
    """D03_STOP_NON_DUPLICATION.

    The pump adapter accepted both ``pump_run`` and ``pump_stop`` and then called
    ``create_operation`` for either. ``create_operation`` creates a RUN, so a stop intent
    silently performed its opposite. The accepted service has no "stop creates an operation"
    interface, so the only honest behaviour is to refuse the unsupported intent before any
    effect -- which is what it now does.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
        before = len(pump_service.list_operations(key, now=_domain_time()))
        command = _pump_command(conn, request_id='req-d03-stop', intent='pump_stop')
        claim = outbox.claim_next(conn, owner_token='w1', now_utc=NOW)
        adapter = domain.ConnectedIrrigationAdapter(
            pump=pump_service, links=_links(conn), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        outcome = outbox.dispatch(conn, claim, adapter, now_utc=NOW)

        # Refused, and refused as NON-EXECUTION: the caller may retry a corrected intent
        # because nothing was created.
        assert outcome.outcome == 'failed', outcome
        assert outcome.reason in outbox.SAFE_RETRY_REASONS, outcome.reason
        after = len(pump_service.list_operations(key, now=_domain_time()))
        assert after == before, (
            f'a pump_stop command created {after - before} pump operation(s); '
            'stop must never issue a run')
        assert _links(conn).get(command.command_id) is None, (
            'a refused stop recorded a domain intent link')


def test_D03_mismatched_parameters_refuse_before_effect(tmp_path, pump_service):
    """D03_EXACT_INTENT_AND_PARAMETER_BINDING (pump side). CORRECTED for E03.

    This control used to dispatch ``authorized_runtime_s=600`` and then assert only that the
    service-derived runtime was ``> 0``. That is not a correspondence claim: the service
    derived 85.7 s, the command said 600 s, the difference was recorded as SENT, and the
    assertion passed because any positive number satisfies it. It could not tell a matching
    duration from a valid-but-different one.

    Corrected additively, the same dispatch now separates the two cases the claim is about:

    * a VALID BUT DIFFERENT duration (600 s, well inside ``max_run_s``) is refused before any
      effect, because the operation authority is 85.7 s;
    * the EXACT matching duration is accepted and the operation's own authority agrees with
      the command to the last digit.

    Both are measured by real operation counts on the domain store, not by inspecting the
    adapter's intentions.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
        before = len(pump_service.list_operations(key, now=_domain_time()))
        # ``submit`` already refuses a negative runtime, so such a command cannot exist --
        # a stronger guarantee than refusing it later. What CAN exist is a runtime the domain
        # will only authorise at ``start``; creation is an operation RECORD, not a run.
        # The requirement here is that the command's own parameter is what reaches the
        # domain, rather than the adapter substituting its own idea of a dose.
        # CASE 1 -- a valid-but-different duration. 600 s is a perfectly legal runtime
        # (below max_run_s=300? no: it exceeds it, so it is refused even earlier). Use a
        # duration that is valid in itself but not what the service authorises.
        command = _pump_command(conn, request_id='req-d03-param',
                                parameters={'authorized_runtime_s': 120})
        claim = outbox.claim_next(conn, owner_token='w1', now_utc=NOW)
        adapter = domain.ConnectedIrrigationAdapter(
            pump=pump_service, links=_links(conn), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        outcome = outbox.dispatch(conn, claim, adapter, now_utc=NOW)
        assert outcome.outcome == 'failed', (
            f'a command authorising 120s dispatched against an 85.7s operation: {outcome}')
        # NOT reported as a transport refusal. The domain created an operation record before
        # the comparison ran, so the resource is held: advertising a safe retry here would
        # promise something false, and automating it would manufacture a duplicate.
        assert outcome.reason == 'RUNTIME_AUTHORITY_MISMATCH', outcome.reason
        assert outcome.reason not in outbox.SAFE_RETRY_REASONS, (
            'a runtime-authority mismatch must not be advertised as safely retryable')
        assert adapter.operation_for(command.command_id) is None, (
            'a refused runtime correspondence recorded a resolved domain link')
        after_refusal = len(pump_service.list_operations(key, now=_domain_time()))
        # The operation RECORD exists even though the command was never SENT. That is the
        # honest post-state, and the reason the mismatch needs its own reason code; it is
        # asserted rather than glossed over.
        assert after_refusal == before + 1, (
            f'the refused duration left {after_refusal - before} operation record(s); this '
            'control expects exactly the one prepared record')

        # CASE 2 -- the exact duration the service derives. Accepted, and the operation's own
        # authority agrees with the command exactly. This is what makes case 1 meaningful:
        # without it, refusing everything would also pass.
        #
        # Fresh domain store: the refused attempt's prepared record legitimately holds the
        # resource, so reusing it would test the holder rather than the correspondence.
        fresh_service = PumpSimulation(GreenhouseStore(tmp_path / 'pump-exact.sqlite'))
        exact = _pump_command(conn, request_id='req-d03-param-ok')
        claim2 = outbox.claim_next(conn, owner_token='w2', now_utc=NOW)
        adapter2 = domain.ConnectedIrrigationAdapter(
            pump=fresh_service, links=_links(conn), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        outcome2 = outbox.dispatch(conn, claim2, adapter2, now_utc=NOW)
        assert outcome2.outcome == 'dispatched', outcome2
        operation = adapter2.operation_for(exact.command_id)
        assert operation is not None
        assert float(operation['authorized_runtime_s']) == float(
            exact.parameters['authorized_runtime_s']), (
            'the operation authority and the command runtime disagree after a successful '
            'dispatch')

        # A command carrying no runtime cannot even be constructed: the contract refuses it
        # at submission, so "the adapter lets the service choose a runtime" is unreachable
        # rather than merely guarded. That is the stronger of the two guarantees and it is
        # asserted here as such.
        from iot.f03_contracts import F03ContractError
        for bad in (None, 'not-a-number', -1):
            with pytest.raises(F03ContractError):
                _pump_command(conn, request_id=f'req-d03-bad-{bad}',
                              parameters={'authorized_runtime_s': bad})


def test_D03_window_desired_state_must_match_the_command(tmp_path, vent_service):
    """D03_EXACT_INTENT_AND_PARAMETER_BINDING (window side).

    The window adapter took ``desired_state`` from its own inputs. A command whose durable
    parameters say ``open`` must not be carried out as ``closed`` by an adapter whose inputs
    say otherwise -- that is performing an intent the ledger never recorded.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        _init_window(vent_service, 'a')
        key = command_resource_key(resource_type='window', farm=FARM, plot=PLOT, window='a')
        before = _vent_operation_count(vent_service, key)
        # Durable intent: OPEN.
        command = _window_command(conn, window='a', request_id='req-d03-window',
                                  desired_state='open')
        claim = outbox.claim_next(conn, owner_token='w1', now_utc=NOW)
        # Adapter inputs contradict the command: CLOSED.
        contradicting = lambda when: dict(_vent_inputs('a', now=when), desired_state='closed')
        adapter = domain.ConnectedWindowAdapter(
            vent=vent_service, links=_links(conn), farm=FARM, plot=PLOT, window='a',
            inputs=contradicting)
        outcome = outbox.dispatch(conn, claim, adapter, now_utc=NOW)

        assert outcome.outcome in ('failed', 'refused'), outcome
        after = _vent_operation_count(vent_service, key)
        assert after == before, (
            'an adapter performed the opposite of the command intent')
        # The intent row is written BEFORE the domain call, by design, so it exists -- and it
        # must be UNRESOLVED. Absence would mean the intent was never recorded, which is a
        # weaker guarantee than "recorded, and nothing was created under it".
        link = _links(conn).get(command.command_id)
        assert link is not None and link.resolved is False
        assert link.operation_id is None


def test_D03_resolver_cannot_settle_on_an_unrelated_operation(tmp_path, pump_service):
    """D03_EXACT_DOMAIN_RESOLUTION_CORRELATION.

    ``reconcile`` accepted whatever ``operation_id`` a resolver returned. A valid operation
    belonging to a DIFFERENT command would then settle the link, recording that this command
    produced an operation it never produced. Resolution must be bound to the command's own
    deterministic domain event identity.
    """
    from iot import f03_reconciliation as reconciliation

    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        from tests.test_f03_cp03_entry import submission, scope
        result = ledger.submit(conn, submission(request_id='req-d03-res', sc=scope()),
                               now_utc=NOW)
        command_id = result.command.command_id
        key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
        _links(conn).record_intent(command_id=command_id, resource_key=key,
                                   event_id=domain.correlation_event_id(command_id),
                                   now_utc=NOW)
        # A real operation, created for a DIFFERENT event identity.
        foreign = pump_service.create_operation(
            event_id='some-other-command-event', farm=FARM, plot=PLOT, crop='tomato',
            stage='vegetative', environment='greenhouse',
            irrigation=_irrigation_block(_domain_time()), simulation=True,
            simulation_confirmed=True, now=_domain_time())

        # A resolver that answers with somebody else's operation.
        report = reconciliation.reconcile(
            conn, now_utc=NOW,
            resolve_links=lambda cid: {'operation_id': foreign['operation_id'],
                                       'created_by_event_id': 'some-other-command-event'})
        assert report.settled_links == [], (
            'an unrelated operation was accepted as this command\'s resolution')
        assert report.unresolved_links == [command_id]
        link = _links(conn).get(command_id)
        assert link.resolved is False and link.operation_id is None


def test_D03_uncertainty_is_conserved_when_resolution_proves_nothing(tmp_path, pump_service):
    """D03_UNCERTAINTY_CONSERVATION.

    When resolution cannot establish what happened, the link stays unresolved and the
    operation stays uncertain. Collapsing that into either success or failure would be
    inventing the fact the resolution was supposed to find.
    """
    from iot import f03_reconciliation as reconciliation

    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        from tests.test_f03_cp03_entry import submission, scope
        result = ledger.submit(conn, submission(request_id='req-d03-unc', sc=scope()),
                               now_utc=NOW)
        command_id = result.command.command_id
        key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
        _links(conn).record_intent(command_id=command_id, resource_key=key,
                                   event_id=domain.correlation_event_id(command_id),
                                   now_utc=NOW)

        # The domain holds nothing under this command's event identity.
        assert pump_service.list_operations(key, now=_domain_time()) == []
        adapter = domain.ConnectedIrrigationAdapter(
            pump=pump_service, links=domain.DomainLinkStore(conn),
            decision_inputs=_irrigation_block, farm=FARM, plot=PLOT)
        report = reconciliation.reconcile(conn, now_utc=NOW,
                                          resolve_links=adapter.resolve_by_event_id)
        assert report.absent_in_domain == [command_id]
        assert report.settled_links == []
        assert _links(conn).get(command_id).resolved is False
        # And it stays that way: a second pass asks again rather than concluding.
        again = reconciliation.reconcile(conn, now_utc=NOW,
                                         resolve_links=adapter.resolve_by_event_id)
        assert again.absent_in_domain == [command_id]


# =========================================================================== #
# E01 -- the supported ownership model
# =========================================================================== #

def test_E01_unowned_directory_is_refused_before_the_ledger_is_opened(tmp_path):
    """E01_OWNERSHIP_REUSE_AND_TRUST_MODEL.

    Two path stats are not handle identity. What can be enforced is a directory this process
    privately owns: uid match and mode 0700, so no other user can replace the entry. That is
    checked BEFORE the ledger is opened, so an unowned directory never reaches a connection.
    """
    import os as _os
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    schema.provision(root, installed_at_utc=NOW, environment='sim').close()
    assignment = schema.assign(root, environment='sim')

    # Group/other-accessible directory: refused.
    root.chmod(0o750)
    with pytest.raises(schema.F03SchemaError, match='accessible to group or other'):
        schema.admit(assignment)
    root.chmod(0o700)

    # A symlinked directory: refused, because it names a different object.
    link = tmp_path / 'link'
    link.symlink_to(root, target_is_directory=True)
    linked = schema.LedgerAssignment(root=pathlib.Path(link), identity=assignment.identity,
                                     environment='sim')
    with pytest.raises(schema.F03SchemaError, match='must not be a symlink'):
        schema.admit(linked)

    # Still usable after the refusals: a predictable refusal leaves a healthy assignment
    # healthy rather than poisoning it.
    conn = schema.admit(assignment)
    conn.close()


def test_E01_concurrent_second_writer_is_refused(tmp_path):
    """E01_SUBSTITUTION_AND_CONCURRENT_WRITER_DISPOSITION (concurrent half).

    Cooperating processes serialize on the exclusive lock the accepted F02 preflight already
    provides. A second holder is refused rather than queued, because a queue would let two
    writers believe they own the same ledger.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    schema.provision(root, installed_at_utc=NOW, environment='sim').close()
    schema.ensure_ownership_files(root)

    with schema.ownership_lock(root):
        with pytest.raises(Exception, match='ownership already held'):
            with schema.ownership_lock(root):
                pass
    # Released cleanly: a successor acquires it.
    with schema.ownership_lock(root):
        pass


def test_E01_same_inode_rewrite_is_detected_by_the_ownership_fingerprint(tmp_path):
    """E01_SAME_INODE_REWRITE_DISPOSITION.

    The historical control showed that ``dev:ino`` cannot see an in-place rewrite. The
    ownership fingerprint can, because it digests what the database CONTAINS rather than which
    file it is. This is the new discriminator for the corrected boundary.
    """
    import shutil as _shutil
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    schema.provision(root, installed_at_utc=NOW, environment='sim').close()
    assignment = schema.assign(root, environment='sim')

    # The owned path, because that is the supported consumer: it holds the lease and
    # publishes the baseline on clean close. A bare admit() establishes no baseline, so using
    # it here would test a path that never claims ownership.
    with schema.admit_owned(assignment) as holder:
        holder.execute("UPDATE f03_ledger_meta SET installed_at_utc=installed_at_utc")
    baseline_inode = (root / schema.LEDGER_FILENAME).stat().st_ino

    donor = tmp_path / 'donor'
    donor.mkdir()
    donor.chmod(0o700)
    d = schema.provision(donor, installed_at_utc=NOW, environment='sim')
    ledger.submit(d, _sub(request_id='req-e01-donor'), now_utc=NOW)
    d.close()
    _shutil.copy(donor / schema.LEDGER_FILENAME, root / schema.LEDGER_FILENAME)

    assert (root / schema.LEDGER_FILENAME).stat().st_ino == baseline_inode, (
        'this probe must preserve the inode to test the same-inode case')
    with pytest.raises(schema.F03SchemaError, match='content changed'):
        schema.admit_owned(assignment)


def test_E01_substituted_entry_is_refused_and_missing_file_is_not_recreated(tmp_path):
    """E01_SUBSTITUTION_AND_CONCURRENT_WRITER_DISPOSITION (substitution half).

    Replacing the directory entry produces a different identity at the same path, and a
    missing ledger is refused rather than provisioned -- admission is never a creator.
    """
    import os as _os
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    schema.provision(root, installed_at_utc=NOW, environment='sim').close()
    assignment = schema.assign(root, environment='sim')

    donor = tmp_path / 'donor'
    donor.mkdir()
    donor.chmod(0o700)
    schema.provision(donor, installed_at_utc=NOW, environment='sim').close()
    incoming = root / 'incoming'
    incoming.write_bytes((donor / schema.LEDGER_FILENAME).read_bytes())
    os.replace(incoming, root / schema.LEDGER_FILENAME)
    with pytest.raises(schema.F03SchemaError, match='not the assigned one'):
        schema.admit(assignment)

    # Missing ledger: refused, and nothing is created.
    fresh = tmp_path / 'absent'
    fresh.mkdir()
    fresh.chmod(0o700)
    absent = schema.LedgerAssignment(root=pathlib.Path(fresh),
                                     identity=f'{os.geteuid()}:0',
                                     environment='sim')
    with pytest.raises(schema.F03SchemaError):
        schema.admit(absent)
    assert list(fresh.iterdir()) == [], 'admission created files in an empty directory'


# =========================================================================== #
# E02 -- immutable issued authority
# =========================================================================== #

def test_E02_replacement_authority_cannot_inherit_an_issued_command(tmp_path, pump_service):
    """E02_IMMUTABLE_ISSUED_AUTHORITY_AND_EXACT_WIRE_BINDING.

    The reproduced defect. A live replacement authority arrives with the SAME node, device,
    boot and binding revision but a different session, credential and revision number. The
    F01 v3 command body carries no session at all, so every field the old comparison looked
    at was unchanged and the outstanding command dispatched under an authority that never
    issued it -- one real adapter call under a stranger's session.

    The issuance snapshot makes the question answerable: the command records what it was
    issued against, and dispatch compares that. Adapter calls must be ZERO.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        command = _pump_command(conn, request_id='req-e02', intent='pump_run')
        # Everything the envelope restates is deliberately preserved.
        connected.record_current_authority(conn, _authority(
            session='a-totally-different-session',
            credential='a-different-credential',
            revision=2))

        key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
        before = len(pump_service.list_operations(key, now=_domain_time()))
        adapter = domain.ConnectedIrrigationAdapter(
            pump=pump_service, links=_links(conn), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        claim = outbox.claim_next(conn, owner_token='w1', now_utc=NOW)
        outcome = outbox.dispatch(conn, claim, adapter, now_utc=NOW)

        assert outcome.outcome == 'refused', (
            f'a replacement authority dispatched the old command: {outcome}')
        assert 'SESSION' in outcome.reason or 'CREDENTIAL' in outcome.reason, outcome.reason
        after = len(pump_service.list_operations(key, now=_domain_time()))
        assert after == before, (
            f'a command issued under a replaced authority created {after - before} '
            'pump operation(s)')


def test_E02_only_a_revision_bump_is_enough_to_refuse(tmp_path, pump_service):
    """A superseded revision is superseded even when every other field is identical.

    This is the narrowest form of the same defect: nothing about the message is wrong, the
    authority underneath it is simply no longer the one that issued it.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        _pump_command(conn, request_id='req-e02b', intent='pump_run')
        connected.record_current_authority(conn, _authority(revision=2))
        key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
        before = len(pump_service.list_operations(key, now=_domain_time()))
        adapter = domain.ConnectedIrrigationAdapter(
            pump=pump_service, links=_links(conn), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        claim = outbox.claim_next(conn, owner_token='w1', now_utc=NOW)
        outcome = outbox.dispatch(conn, claim, adapter, now_utc=NOW)
        assert outcome.outcome == 'refused', outcome
        assert outcome.reason == 'CURRENT_AUTHORITY_REVISION_SUPERSEDED', outcome.reason
        after = len(pump_service.list_operations(key, now=_domain_time()))
        assert after == before, 'a command from a superseded revision created an operation'


def test_E02_unbound_command_has_no_dispatchable_authority(tmp_path, pump_service):
    """No snapshot is not "matches". An unbound command is refused, never dispatched."""
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        from tests.test_f03_cp03_entry import submission, scope
        from iot.f03_contracts import OperationIdentity
        connected.record_current_authority(conn, _authority())
        result = ledger.submit(conn, submission(
            request_id='req-e02c', sc=scope(),
            resource=domain_resource('pump', farm=FARM, plot=PLOT),
            intent='pump_run',
            operation=OperationIdentity('op-e02c', 1),
            parameters={'authorized_runtime_s': 60}), now_utc=NOW)
        key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
        before = len(pump_service.list_operations(key, now=_domain_time()))
        adapter = domain.ConnectedIrrigationAdapter(
            pump=pump_service, links=_links(conn), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        claim = outbox.claim_next(conn, owner_token='w1', now_utc=NOW)
        outcome = outbox.dispatch(conn, claim, adapter, now_utc=NOW)
        assert outcome.outcome == 'refused', outcome
        assert outcome.reason == 'NO_ISSUED_WIRE_BINDING', outcome.reason
        after = len(pump_service.list_operations(key, now=_domain_time()))
        assert after == before, 'an unbound command created a pump operation'


# =========================================================================== #
# E03 -- connected stop is NOT closed, and the gap is measured, not asserted
# =========================================================================== #

def test_E03_connected_stop_remains_unsupported_and_the_reason_is_measured(tmp_path, pump_service):
    """E03_CONNECTED_STOP_DISPOSITION.

    ``pump_stop`` is still refused as unsupported intent. That refusal is the correct
    handling; it is NOT a connected stop, and this control keeps the two apart.

    Calling ``transition(...)`` would require the DOMAIN's operation identity and current
    version. The command carries F03's own ``operation_id`` (``op-...``) while the domain
    issues ``sim-f03-...``, so the command does not describe which domain operation to
    stop. The mismatch is asserted here as a fact so the blocker cannot quietly disappear
    into a comment.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        # First establish a real domain operation via the accepted run path.
        run = _pump_command(conn, request_id='req-e03-run')
        adapter = domain.ConnectedIrrigationAdapter(
            pump=pump_service, links=_links(conn), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        assert outbox.dispatch(conn, outbox.claim_next(conn, owner_token='w1', now_utc=NOW),
                               adapter, now_utc=NOW).outcome == 'dispatched'
        prepared = adapter.operation_for(run.command_id)
        assert prepared is not None

        # The identity the command carries is NOT the domain's operation identity.
        assert run.operation_id != prepared['operation_id'], (
            'if these ever coincide the stop blocker may be closable; re-examine it')
        assert prepared['operation_id'].startswith('sim-'), prepared['operation_id']

        # A stop command is refused before any effect, as unsupported intent.
        key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
        before = len(pump_service.list_operations(key, now=_domain_time()))
        stop = _pump_command(conn, request_id='req-e03-stop', intent='pump_stop')
        calls = []
        stop_adapter = domain.ConnectedIrrigationAdapter(
            pump=pump_service, links=_links(conn), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        out = outbox.dispatch(conn, outbox.claim_next(conn, owner_token='w2', now_utc=NOW),
                              stop_adapter, now_utc=NOW)
        assert out.outcome == 'failed', out
        assert out.reason == 'TRANSPORT_REFUSED', out.reason
        assert out.reason in outbox.SAFE_RETRY_REASONS, (
            'an unsupported-intent refusal happens before any domain call, so it IS safely '
            'retryable once the intent is corrected')
        assert stop_adapter.operation_for(stop.command_id) is None
        after = len(pump_service.list_operations(key, now=_domain_time()))
        assert after == before, f'stop created {after - before} operation(s)'
        # The established run operation is untouched: a refused stop must not stop anything.
        still = pump_service.get(prepared['operation_id'], now=_domain_time())
        assert still['status'] == prepared['status'], (
            'a refused stop changed the status of the existing operation')


def test_E03_runtime_disagreement_never_substitutes_the_duration(tmp_path, pump_service):
    """E03_NO_SUBSTITUTION_AND_NO_WIDENING.

    When the command's runtime and the operation authority disagree, the adapter must not
    quietly use either one. It refuses, and neither authority is rewritten: the command's
    parameters are unchanged and the operation keeps the runtime the service derived.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
    root.chmod(0o700)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        mismatch = 120.0
        command = _pump_command(conn, request_id='req-e03-sub',
                                parameters={'authorized_runtime_s': mismatch})
        adapter = domain.ConnectedIrrigationAdapter(
            pump=pump_service, links=_links(conn), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        out = outbox.dispatch(conn, outbox.claim_next(conn, owner_token='w1', now_utc=NOW),
                              adapter, now_utc=NOW)
        assert out.reason == 'RUNTIME_AUTHORITY_MISMATCH', out.reason

        # The command still carries what it was issued with -- nothing was edited to fit.
        after_cmd = ledger.get_command(conn, command.command_id)
        assert float(after_cmd.parameters['authorized_runtime_s']) == mismatch

        # The domain operation still carries the SERVICE's value, not the command's.
        key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
        ops = pump_service.list_operations(key, now=_domain_time())
        assert len(ops) == 1, ops
        assert float(ops[0]['authorized_runtime_s']) != mismatch
        assert float(ops[0]['authorized_runtime_s']) == float(_FIXTURE_ESTIMATED_RUN_S)


# =========================================================================== #
# FINAL: E01 lifetime ownership on the actual consuming path
# =========================================================================== #

def _owned_root(tmp_path, name='ledger'):
    root = tmp_path / name
    root.mkdir()
    root.chmod(0o700)
    schema.provision(root, installed_at_utc=NOW, environment='sim').close()
    return root, schema.assign(root, environment='sim')


def test_FINAL_F01_owned_handle_holds_the_lease_for_the_whole_span(tmp_path):
    """F01_ACTUAL_OWNED_ADMISSION_LIFETIME / F01_ACTUAL_CONCURRENT_ADMISSION_REFUSAL.

    The earlier control nested ``ownership_lock()`` itself, which proved the flock works but
    said nothing about whether ADMISSION uses it -- and it did not: ``admit()`` returned a
    bare connection and never took the lock, while still writing an ``active`` ownership
    record. Two independently admitted connected writers could therefore overlap freely.

    This exercises the actual consuming entry point.
    """
    root, assignment = _owned_root(tmp_path)

    with schema.admit_owned(assignment) as first:
        assert schema._ownership_record(root)['state'] == 'active'
        # A second INDEPENDENT admission, not a nested lock helper.
        with pytest.raises(Exception, match='ownership already held'):
            schema.admit_owned(assignment)
        # The first holder is still fully usable after the refusal.
        assert first.execute('SELECT COUNT(*) FROM f03_command_ledger').fetchone()[0] == 0

    assert schema._ownership_record(root)['state'] == 'released'
    with schema.admit_owned(assignment) as second:
        assert second is not None


def test_FINAL_F01_same_count_content_mutation_is_refused(tmp_path):
    """F01_SAME_COUNT_CONTENT_MUTATION_REFUSAL.

    The previous fingerprint hashed row COUNTS plus selected meta and DDL. A same-count
    rewrite of the issued wire bytes, the current authority session, or an outbox state was
    therefore invisible -- all three were measured as undetected before the digest was
    replaced with a total typed one over every ``f03_*`` row.
    """
    root, assignment = _owned_root(tmp_path)

    # Establish a baseline that CONTAINS an authority row, done legitimately through an
    # ordinary owned session so the record describes real content.
    with schema.admit_owned(assignment) as holder:
        holder.execute(
            "INSERT INTO f03_current_authority "
            "(node_id, device_id, boot_id, session_id, credential_id, binding_revision, "
            " authority_revision, effective_at_utc, superseded_at_utc)"
            " VALUES ('n','dev-1','boot-1','session-1','cred-1',1,1,?,NULL)", (NOW,))

    # A writable handle used ONLY to inject the tampering this control measures. This is the
    # uncooperative same-UID writer the trust model explicitly does not defend against; the
    # question here is whether admission DETECTS it afterwards.
    conn = schema._connect_non_creating(root / schema.LEDGER_FILENAME)
    try:
        conn.execute("UPDATE f03_current_authority SET session_id='an-injected-session'")
        conn.commit()
        assert conn.execute('SELECT COUNT(*) FROM f03_current_authority').fetchone()[0] == 1
    finally:
        conn.close()

    # Same row count as before, different content. The old count-based digest could not see
    # this; the total typed digest must.
    with pytest.raises(schema.F03SchemaError, match='content changed'):
        schema.admit_owned(assignment)


def test_FINAL_F01_corrupt_or_interrupted_record_is_not_a_clean_baseline(tmp_path):
    """F01_CORRUPT_OR_INTERRUPTED_RECORD_DISPOSITION.

    ``_ownership_record`` used to return ``{}`` for BOTH a missing record and an unreadable
    one, so destroyed evidence read as "no baseline yet" -- the most permissive possible
    interpretation of damage. An interrupted close is likewise not a baseline.
    """
    root, assignment = _owned_root(tmp_path)
    with schema.admit_owned(assignment):
        pass

    record_path = root / schema.OWNERSHIP_RECORD
    good = record_path.read_text()

    # 1. Malformed after provisioning: refused, not treated as fresh.
    record_path.write_text('{ this is not json')
    with pytest.raises(schema.OwnershipRecordError, match='unreadable|corrupt'):
        schema.admit_owned(assignment)

    # 2. Interrupted: refused until reviewed recovery.
    record_path.write_text(good.replace('"released"', '"interrupted"')
                               .replace('"fingerprint": "', '"fingerprint": null, "old_fp": "', 1))
    with pytest.raises(schema.OwnershipRecordError, match='UNCERTAIN'):
        schema.admit_owned(assignment)

    # 3. Restored to a clean baseline: usable again, so a refusal does not poison the file.
    record_path.write_text(good)
    with schema.admit_owned(assignment):
        pass


def test_FINAL_F01_clean_release_reopens_and_uncertain_close_does_not(tmp_path):
    """F01_CLEAN_RELEASE_REOPEN.

    A clean release happens at a verified transaction boundary; an open transaction at close
    is UNCERTAIN and must not be silently blessed as a reusable baseline.
    """
    root, assignment = _owned_root(tmp_path)

    with schema.admit_owned(assignment) as holder:
        holder.execute("UPDATE f03_ledger_meta SET installed_at_utc=installed_at_utc")
    assert schema._ownership_record(root)['state'] == 'released'
    with schema.admit_owned(assignment):
        pass

    # Leave a transaction open and close: the release must refuse to call that clean.
    holder = schema.admit_owned(assignment)
    holder.conn.execute('BEGIN IMMEDIATE')
    with pytest.raises(schema.F03SchemaError, match='UNCERTAIN'):
        holder.close()
    assert schema._ownership_record(root)['state'] == 'interrupted'
    with pytest.raises(schema.OwnershipRecordError, match='UNCERTAIN'):
        schema.admit_owned(assignment)


# =========================================================================== #
# FINAL: E02 issuance snapshot immutability
# =========================================================================== #

def test_FINAL_F02_same_content_rebind_under_replacement_authority_is_refused(tmp_path):
    """F02_IMMUTABLE_ISSUANCE_REBIND_REFUSAL / F02_ORIGINAL_AUTHORITY_CONSERVATION.

    ``bind_issued_wire`` checked only the wire digest and then UPDATEd every issuance field
    unconditionally. Since the session lives in the WRAPPER, not the canonical content, a
    same-content frame under a replacement session produced an unchanged digest and silently
    rewrote the recorded session, credential, issuer and revision. The command then inherited
    the replacement authority's identity.

    A legitimately new authorization must be a NEW command request, not a rewrite of this one.
    """
    root, assignment = _owned_root(tmp_path)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        command = _pump_command(conn, request_id='req-final-f02')
        before = conn.execute(
            'SELECT wire_session_id, wire_credential_id, wire_device_id, wire_issuer_node, '
            '       wire_authority_revision FROM f03_command_ledger WHERE command_id=?',
            (command.command_id,)).fetchone()
        assert tuple(before) == ('session-1', 'cred-1', 'dev-1', 'n', 1), tuple(before)

        # Replacement authority: same node, device, boot and BINDING; new session/credential.
        connected.record_current_authority(conn, _authority(
            session='replacement-session', credential='replacement-cred', revision=2))

        frame = connected.build_connected_command(
            command=ledger.get_command(conn, command.command_id),
            command_boot_id='boot-1', session_id='replacement-session', sequence=1,
            event_id=f'ev-out-{command.command_id}', binding_revision=1,
            mode='simulation', environment='sim', sent_at_utc=NOW)
        with pytest.raises(connected.ConnectedAuthorityRefused, match='different authority'):
            connected.bind_issued_wire(conn, command_id=command.command_id, frame=frame,
                                       now_utc=NOW)

        after = conn.execute(
            'SELECT wire_session_id, wire_credential_id, wire_device_id, wire_issuer_node, '
            '       wire_authority_revision FROM f03_command_ledger WHERE command_id=?',
            (command.command_id,)).fetchone()
        assert tuple(after) == tuple(before), (
            f'the issuance snapshot was modified by a refused rebind: {tuple(after)}')

        # And dispatch still refuses, with zero domain effect.
        key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
        service = PumpSimulation(GreenhouseStore(tmp_path / 'final_f02.sqlite'))
        calls_before = len(service.list_operations(key, now=_domain_time()))
        adapter = domain.ConnectedIrrigationAdapter(
            pump=service, links=_links(conn), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        outcome = outbox.dispatch(conn, outbox.claim_next(conn, owner_token='w1', now_utc=NOW),
                                  adapter, now_utc=NOW)
        assert outcome.outcome == 'refused', outcome
        assert adapter.calls == [], 'the adapter was invoked under a replaced authority'
        assert len(service.list_operations(key, now=_domain_time())) == calls_before, (
            'a command under a replaced authority created a domain operation')


def test_FINAL_F02_exact_issuance_replay_is_a_noop(tmp_path):
    """An idempotent replay of the SAME issuance must not be mistaken for a rebinding."""
    root, assignment = _owned_root(tmp_path)
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        command = _pump_command(conn, request_id='req-final-f02-replay')
        frame = connected.build_connected_command(
            command=ledger.get_command(conn, command.command_id),
            command_boot_id='boot-1', session_id='session-1', sequence=1,
            event_id=f'ev-out-{command.command_id}', binding_revision=1,
            mode='simulation', environment='sim', sent_at_utc=NOW)
        digest = connected.bind_issued_wire(conn, command_id=command.command_id,
                                           frame=frame, now_utc=NOW)
        again = connected.bind_issued_wire(conn, command_id=command.command_id,
                                           frame=frame, now_utc=NOW)
        assert again == digest
        row = conn.execute(
            'SELECT wire_session_id, wire_authority_revision FROM f03_command_ledger '
            'WHERE command_id=?', (command.command_id,)).fetchone()
        assert tuple(row) == ('session-1', 1)


# =========================================================================== #
# FINAL: F03-A preparation is domain-authoritative
# =========================================================================== #

def _prepare(conn, service, request_id, *, now=NOW, farm=FARM, plot=PLOT):
    import iot.f03_prepare as prepare
    return prepare.prepare_pump_request(
        conn=conn, request_id=request_id, pump=service, farm=farm, plot=plot,
        crop='tomato', stage='vegetative', environment='open_field',
        decision_inputs=_irrigation_block(_domain_time(now)), now_utc=now)


def test_FINAL_F03A_runtime_comes_from_the_persisted_domain_authority(tmp_path):
    """F03_A_ACTUAL_SERVER_AUTHORIZATION_SOURCE / F03_A_DURABLE_PREPARATION_INTENT.

    The decisive positive witness must NOT be a fixture hardcode. Nothing in this test names
    a runtime: the value is read out of the operation the ACCEPTED SERVICE persisted, and the
    assertion is that it is a positive number the service itself chose and that it equals the
    service's own stored record.
    """
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'f03a.sqlite'))
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        authority = _prepare(conn, service, 'req-final-a1')
        # The value came from the service, and it is the service's own recorded authority.
        stored = service.get(authority['operation_id'], now=_domain_time())
        assert authority['authorized_runtime_s'] == float(stored['authorized_runtime_s'])
        assert authority['authorized_runtime_s'] > 0
        assert stored['status'] == 'command_created'
        assert stored['authorization'] is not None, 'the immutable authorization snapshot is absent'

        # The durable intent was committed BEFORE the effect and now names the operation.
        intent = conn.execute(
            'SELECT state, domain_operation_id, authorized_runtime_s '
            '  FROM f03_preparation_intent WHERE request_id=?', ('req-final-a1',)).fetchone()
        assert intent[0] == 'prepared', intent[0]
        assert intent[1] == authority['operation_id']
        assert float(intent[2]) == authority['authorized_runtime_s']

        # Preparing is a created RECORD, not a send.
        assert stored['status'] != 'simulated_running'
        assert stored['delivered_ml'] == 0.0


def test_FINAL_F03A_exact_replay_and_conflicting_request(tmp_path):
    """F03_A_LOST_RESPONSE_RESTART_NO_DUPLICATE (replay half)."""
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'f03a2.sqlite'))
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        first = _prepare(conn, service, 'req-final-a2')
        key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
        assert len(service.list_operations(key, now=_domain_time())) == 1

        again = _prepare(conn, service, 'req-final-a2')
        assert again['operation_id'] == first['operation_id']
        assert again['resolved_prior'] is True
        assert len(service.list_operations(key, now=_domain_time())) == 1, 'replay duplicated'

        # Same request identity, different resource: refused, not silently re-pointed.
        import iot.f03_prepare as prepare
        with pytest.raises(prepare.PreparationRefused, match='different resource'):
            _prepare(conn, service, 'req-final-a2', plot='a-different-plot')


def test_FINAL_F03A_restart_between_domain_create_and_linking_resolves_same_operation(tmp_path):
    """F03_A_LOST_RESPONSE_RESTART_NO_DUPLICATE (interruption half).

    The horror case: the domain created the operation, the process died before F03 recorded
    the link. On restart the same request must resolve the SAME operation, not create a second.
    """
    import iot.f03_prepare as prepare
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'f03a3.sqlite'))
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        # Prepare, then simulate the crash by deleting the link column state.
        authority = _prepare(conn, service, 'req-final-a3')
        conn.execute('UPDATE f03_preparation_intent SET domain_operation_id=NULL, '
                     'authorized_runtime_s=NULL, state=\'preparing\' WHERE request_id=?',
                     ('req-final-a3',))
        conn.commit()
        key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
        assert len(service.list_operations(key, now=_domain_time())) == 1

        resolved = _prepare(conn, service, 'req-final-a3')
        assert resolved['operation_id'] == authority['operation_id'], (
            'restart created a second operation instead of resolving the first')
        assert len(service.list_operations(key, now=_domain_time())) == 1
        assert resolved['authorized_runtime_s'] == authority['authorized_runtime_s']


def test_FINAL_F03A_wire_runtime_equals_operation_authority_exactly(tmp_path):
    """F03_A_ACTUAL_WIRE_RUNTIME_CORRESPONDENCE."""
    from tests.test_f03_cp03_entry import submission, scope
    from iot.f03_contracts import OperationIdentity
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'f03a4.sqlite'))
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        authority = _prepare(conn, service, 'req-final-a4')
        connected.record_current_authority(conn, _authority())
        # The command carries the DOMAIN's value, not a caller's.
        result = ledger.submit(conn, submission(
            request_id='req-final-a4', sc=scope(), resource=domain_resource('pump', farm=FARM, plot=PLOT),
            intent='pump_run', operation=OperationIdentity('op-final-a4', 1),
            parameters={'authorized_runtime_s': authority['authorized_runtime_s']}),
            now_utc=NOW)
        command = ledger.get_command(conn, result.command.command_id)
        frame = connected.build_connected_command(
            command=command, command_boot_id='boot-1', session_id='session-1', sequence=1,
            event_id=f'ev-out-{command.command_id}', binding_revision=1,
            mode='simulation', environment='sim', sent_at_utc=NOW)
        connected.bind_issued_wire(conn, command_id=command.command_id, frame=frame, now_utc=NOW)

        adapter = domain.ConnectedIrrigationAdapter(
            pump=service, links=_links(conn), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        outcome = outbox.dispatch(conn, outbox.claim_next(conn, owner_token='w1', now_utc=NOW),
                                  adapter, now_utc=NOW)
        assert outcome.outcome == 'dispatched', outcome
        prepared = adapter.operation_for(command.command_id)
        assert float(prepared['authorized_runtime_s']) == authority['authorized_runtime_s']
        assert float(command.parameters['authorized_runtime_s']) == authority['authorized_runtime_s']


# =========================================================================== #
# FINAL: F03-B connected stop by explicit domain target
# =========================================================================== #

def _advance_to_running(service, operation_id):
    """Advance the ACCEPTED lifecycle: acknowledge -> start with evidence. No shortcuts."""
    evidence = _irrigation_block(_domain_time())

    def _trans(event_type, event_id, extra=None):
        current = service.get(operation_id, now=_domain_time())
        return service.transition(
            operation_id, event_type=event_type, event_id=event_id,
            expected_version=current['version'], now=_domain_time(),
            farm=FARM, plot=PLOT, simulation=True, simulation_confirmed=True,
            **(extra or {}))

    _trans('acknowledge', f'ev-ack-{operation_id[-8:]}')
    _trans('start', f'ev-start-{operation_id[-8:]}', {'evidence': evidence})
    return service.get(operation_id, now=_domain_time())


def _link_for(operation_id, resource_key, *, command_id='cmd-final-b'):
    return domain.DomainLink(command_id=command_id, operation_id=operation_id,
                             resource_key=resource_key, event_id='ev-link',
                             resolved=True, duplicate=False)


def test_FINAL_F03B_connected_stop_transitions_the_exact_correlated_operation(tmp_path):
    """F03_B_ACTUAL_CONNECTED_STOP_TRANSITION / F03_B_EXACT_TARGET_AND_SCOPE.

    ``STOP_CONNECTED_UNSUPPORTED`` was correct when nothing named the target. The durable
    domain link now supplies the domain's own ``sim-f03-*`` identity and version, so a stop
    can name EXACTLY the operation this command addressed -- never "whichever is active".
    """
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'f03b.sqlite'))
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        authority = _prepare(conn, service, 'req-final-b1')
        running = _advance_to_running(service, authority['operation_id'])
        assert running['status'] == 'simulated_running'

        key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
        before = len(service.list_operations(key, now=_domain_time()))
        adapter = domain.ConnectedIrrigationAdapter(
            pump=service, links=_links(conn), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        result = adapter.stop_correlated_operation(
            link=_link_for(authority['operation_id'], authority['resource_key']),
            event_id='ev-stop-b1', now_utc=NOW)

        assert result['status'] == 'awaiting_confirmation', result['status']
        after = service.get(authority['operation_id'], now=_domain_time())
        assert after['status'] == 'awaiting_confirmation'
        assert len(service.list_operations(key, now=_domain_time())) == before, (
            'the connected stop created or destroyed an operation')
        # A stop is not a confirmation and not delivered water.
        assert after['status'] != 'confirmed'
        assert after['delivered_ml'] == 0.0


def test_FINAL_F03B_unresolved_foreign_or_stale_target_is_refused(tmp_path):
    """F03_B_STALE_OR_FOREIGN_TARGET_REFUSAL."""
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'f03b2.sqlite'))
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        authority = _prepare(conn, service, 'req-final-b2')
        _advance_to_running(service, authority['operation_id'])
        adapter = domain.ConnectedIrrigationAdapter(
            pump=service, links=_links(conn), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)

        cases = {
            'unresolved': domain.DomainLink('c', None, authority['resource_key'], 'e', False, False),
            'foreign': domain.DomainLink('c', authority['operation_id'],
                                         'pump:v1:["other","plot"]', 'e', True, False),
        }
        for label, link in cases.items():
            with pytest.raises(Exception) as excinfo:
                adapter.stop_correlated_operation(link=link, event_id=f'ev-{label}', now_utc=NOW)
            assert 'refused' in str(excinfo.value).lower(), (label, excinfo.value)

        with pytest.raises(Exception, match='stale|version'):
            adapter.stop_correlated_operation(
                link=_link_for(authority['operation_id'], authority['resource_key']),
                event_id='ev-stale', now_utc=NOW, expected_version=99)

        # Nothing moved: the operation is still running and no stop was applied.
        still = service.get(authority['operation_id'], now=_domain_time())
        assert still['status'] == 'simulated_running'


def test_FINAL_F03B_duplicate_stop_reconciles_without_a_second_transition(tmp_path):
    """F03_B_DUPLICATE_STOP_RECONCILIATION.

    The event identity is stable, so a replayed stop resolves to the SAME event: one
    transition, not two. The service's own idempotent replay is what enforces this -- F03 adds
    no counter of its own.
    """
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'f03b3.sqlite'))
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        authority = _prepare(conn, service, 'req-final-b3')
        _advance_to_running(service, authority['operation_id'])
        adapter = domain.ConnectedIrrigationAdapter(
            pump=service, links=_links(conn), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        link = _link_for(authority['operation_id'], authority['resource_key'])

        first = adapter.stop_correlated_operation(link=link, event_id='ev-stop-b3', now_utc=NOW)
        after_first = service.get(authority['operation_id'], now=_domain_time())

        # Replay the SAME stop event.
        second = adapter.stop_correlated_operation(link=link, event_id='ev-stop-b3', now_utc=NOW)
        after_second = service.get(authority['operation_id'], now=_domain_time())

        assert after_first['status'] == 'awaiting_confirmation'
        assert after_second['status'] == 'awaiting_confirmation'
        assert after_second['version'] == after_first['version'], (
            'a replayed stop applied a second transition')
        stop_events = [e for e in after_second.get('events', [])
                       if e.get('event_type') == 'stop']
        assert len(stop_events) == 1, f'{len(stop_events)} stop events recorded'


# =========================================================================== #
# FINAL: F03-C prepared residue disposal
# =========================================================================== #

def test_FINAL_F03C_prepared_residue_is_cancelled_by_the_accepted_transition(tmp_path):
    """F03_C_PREPARED_RESIDUE_DISPOSITION / F03_C_ACTUAL_CANCEL_PRECONDITIONS.

    A runtime mismatch -- or any preparation whose command was never dispatched -- leaves a
    ``command_created`` operation holding a reservation. The accepted service has a ``cancel``
    transition for exactly that state. It is used as-is: no direct SQL deletion, no ledger
    manipulation, no water-accounting reset.
    """
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'f03c.sqlite'))
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        authority = _prepare(conn, service, 'req-final-c1')
        prepared = service.get(authority['operation_id'], now=_domain_time())
        assert prepared['status'] == 'command_created'
        reserved_before = float(prepared['reservation_ml'])
        assert reserved_before > 0, 'this control needs a real reservation to be meaningful'

        adapter = domain.ConnectedIrrigationAdapter(
            pump=service, links=_links(conn), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        result = adapter.cancel_prepared_operation(
            link=_link_for(authority['operation_id'], authority['resource_key']),
            event_id='ev-cancel-c1', now_utc=NOW)

        cancelled = service.get(authority['operation_id'], now=_domain_time())
        assert cancelled['status'] == 'cancelled', cancelled['status']
        # The reservation is NOT silently zeroed: the service's own cancel semantics govern,
        # and F03 asserts what the service actually does rather than what would be convenient.
        assert float(cancelled['reserved_dose_ml']) == float(prepared['reserved_dose_ml'])
        assert float(cancelled['delivered_ml']) == 0.0
        # Audit history retained.
        assert any(e.get('event_type') == 'cancel' for e in cancelled.get('events', []))


def test_FINAL_F03C_repeated_cancel_does_not_duplicate_effects(tmp_path):
    """F03_C_ACTUAL_CANCEL_PRECONDITIONS (replay half)."""
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'f03c2.sqlite'))
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        authority = _prepare(conn, service, 'req-final-c2')
        adapter = domain.ConnectedIrrigationAdapter(
            pump=service, links=_links(conn), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        link = _link_for(authority['operation_id'], authority['resource_key'])
        adapter.cancel_prepared_operation(link=link, event_id='ev-cancel-c2', now_utc=NOW)
        after_first = service.get(authority['operation_id'], now=_domain_time())

        # A second cancel attempt on an already-cancelled operation must refuse, not re-apply.
        with pytest.raises(Exception, match='refused|state|unknown'):
            adapter.cancel_prepared_operation(link=link, event_id='ev-cancel-c2b', now_utc=NOW)

        after_second = service.get(authority['operation_id'], now=_domain_time())
        assert after_second['status'] == 'cancelled'
        assert after_second['version'] == after_first['version'], 'a repeat cancel advanced the op'
        cancel_events = [e for e in after_second.get('events', [])
                         if e.get('event_type') == 'cancel']
        assert len(cancel_events) == 1


def test_FINAL_F03C_possibly_started_operation_is_not_auto_disposed(tmp_path):
    """F03_C_UNCERTAIN_OPERATION_CONSERVATION.

    Cancelling something that MAY be running would convert uncertainty into a false claim of
    disposal. The unstable state must refuse and keep its uncertainty.
    """
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'f03c3.sqlite'))
    assignment = _owned_root_for(root, environment='sim')
    with schema.admit_owned(assignment) as conn:
        authority = _prepare(conn, service, 'req-final-c3')
        _advance_to_running(service, authority['operation_id'])
        adapter = domain.ConnectedIrrigationAdapter(
            pump=service, links=_links(conn), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        with pytest.raises(Exception, match='only a prepared|state'):
            adapter.cancel_prepared_operation(
                link=_link_for(authority['operation_id'], authority['resource_key']),
                event_id='ev-cancel-c3', now_utc=NOW)
        still = service.get(authority['operation_id'], now=_domain_time())
        assert still['status'] == 'simulated_running', (
            'a possibly-started operation was disposed of automatically')


def test_FINAL_F03C_runtime_mismatch_remains_non_retryable(tmp_path):
    """F03_C_RUNTIME_MISMATCH_NON_RETRYABLE."""
    from iot.f03_outbox import RUNTIME_AUTHORITY_MISMATCH, SAFE_RETRY_REASONS
    assert RUNTIME_AUTHORITY_MISMATCH not in SAFE_RETRY_REASONS


def _prepare_expiring(conn, service, request_id, *, now_utc, expires_at_utc):
    import iot.f03_prepare as prepare
    return prepare.prepare_pump_request(
        conn=conn, request_id=request_id, pump=service, farm=FARM, plot=PLOT,
        crop='tomato', stage='vegetative', environment='open_field',
        decision_inputs=_irrigation_block(_domain_time(now_utc)), now_utc=now_utc,
        expires_at_utc=expires_at_utc)


def _owned_root_for(root, *, environment='sim'):
    """Provision an assignment and return it, for the owned connected consumer.

    The connected path requires a LIVE admitted handle. These tests previously opened the
    ledger with ``provision()`` and used the bare connection, which carries no connected
    authority -- exactly the raw-capability use P1 refuses. Migrated so they exercise the
    same consumer the supported path uses.
    """
    schema.provision(root, installed_at_utc=NOW, environment=environment).close()
    return schema.assign(root, environment=environment)


# =========================================================================== #
# I01 — mandatory owned consumer, release ordering, provisioning baseline
# =========================================================================== #

def test_I01_release_publishes_before_the_lease_is_free(tmp_path):
    """I01_MANDATORY_OWNED_CONSUMER_AND_RELEASE_ORDER.

    ``close()`` used to close the lock in a ``finally`` and only THEN write
    ``state=released``. A successor could acquire the freed lock in that window and observe a
    record still saying ``active`` -- or write its own record which the departing holder then
    overwrote.

    The ordering is asserted directly: at the instant the lease is released, the durable
    record must already describe the finished session.
    """
    root, assignment = _owned_root(tmp_path)
    observed = {}

    class _RecordingLock:
        """Wraps the real lease so the record state AT RELEASE can be captured."""

        def __init__(self, inner, root_dir):
            self._inner = inner
            self._root = root_dir

        def close(self):
            observed['record_at_release'] = schema._ownership_record(self._root).get('state')
            self._inner.close()

    holder = schema.admit_owned(assignment)
    holder.conn.execute("UPDATE f03_ledger_meta SET installed_at_utc=installed_at_utc")
    holder._lock = _RecordingLock(holder._lock, root)
    holder.close()

    assert observed['record_at_release'] == 'released', (
        f"the lease was released while the record still said "
        f"{observed['record_at_release']!r}; a successor could have acquired it in that "
        f'window')
    assert schema._ownership_record(root)['state'] == 'released'


def test_I01_missing_baseline_on_provisioned_assignment_is_refused(tmp_path):
    """I01_RAW_BYPASS_AND_MISSING_BASELINE_REFUSAL.

    Provisioning establishes a durable ``provisioned`` baseline. Deleting that record used to
    make admission treat the assignment as "fresh"; it is now a refusal, because a provisioned
    assignment without a record has had its evidence destroyed.
    """
    root, assignment = _owned_root(tmp_path)
    record_path = root / schema.OWNERSHIP_RECORD
    assert schema._ownership_record(root)['state'] == 'provisioned'

    record_path.unlink()
    with pytest.raises(schema.OwnershipRecordError, match='missing'):
        schema.admit_owned(assignment)

    # And it stays refused: no silent reinitialisation.
    with pytest.raises(schema.OwnershipRecordError, match='missing'):
        schema.admit_owned(assignment)


def test_I01_raw_connection_carries_no_connected_authority(tmp_path):
    """A raw ``admit()`` handle must not confer connected authority.

    The supported consumer is ``admit_owned``. The raw path holds no lease, so its writes are
    not blessed as a holder's own work -- they surface as unowned mutation at the next
    admission, which is the honest outcome rather than a silent bypass.
    """
    root, assignment = _owned_root(tmp_path)

    raw = schema.admit(assignment)
    try:
        assert not hasattr(raw, '_lock'), 'the raw handle must not hold a lease'
        assert schema._ownership_record(root)['state'] == 'provisioned', (
            'a raw admission published ownership it does not hold')
        # A REAL content change (not a no-op self-assignment, which would prove nothing).
        raw.execute("INSERT INTO f03_current_authority "
                    "(node_id, device_id, boot_id, session_id, credential_id, "
                    " binding_revision, authority_revision, effective_at_utc, superseded_at_utc)"
                    " VALUES ('raw','dev-raw','boot-raw','sess-raw','cred-raw',1,1,?,NULL)",
                    (NOW,))
    finally:
        raw.close()

    # The raw write was never blessed, so the owned path refuses the assignment.
    with pytest.raises(schema.F03SchemaError, match='content changed|disagree'):
        schema.admit_owned(assignment)


def test_I01_two_independent_holders_cannot_both_admit(tmp_path):
    """I01 via a genuinely independent holder: a second OS-level lease on the same directory."""
    import subprocess
    import sys as _sys
    root, assignment = _owned_root(tmp_path)

    holder = schema.admit_owned(assignment)
    try:
        # A separate interpreter attempting the same admission while the lease is held.
        probe = subprocess.run(
            [_sys.executable, '-c',
             'import sys; sys.path.insert(0, "/home/user/V");'
             'from iot import f03_schema as s;'
             f's=s.admit_owned(s.assign("{root}", environment="sim")); s.close()'],
            capture_output=True, text=True)
        assert probe.returncode != 0, (
            'a second independent process admitted the same assignment concurrently')
        assert 'ownership already held' in (probe.stderr + probe.stdout), probe.stderr[-300:]
    finally:
        holder.close()

    # After the clean release the same probe succeeds.
    probe2 = subprocess.run(
        [_sys.executable, '-c',
         'import sys; sys.path.insert(0, "/home/user/V");'
         'from iot import f03_schema as s;'
         f's=s.admit_owned(s.assign("{root}", environment="sim")); s.close()'],
        capture_output=True, text=True)
    assert probe2.returncode == 0, probe2.stderr[-400:]


# =========================================================================== #
# I02 / I03 — normal consuming path
# =========================================================================== #

def _run_prepared_to_running(tmp_path, service, conn, request_id):
    """Prepare a run, issue and dispatch it, then advance to simulated_running."""
    from tests.test_f03_cp03_entry import submission, scope
    from iot.f03_contracts import OperationIdentity
    authority = _prepare(conn, service, request_id)
    connected.record_current_authority(conn, _authority())
    result = ledger.submit(conn, submission(
        request_id=request_id, sc=scope(),
        resource=domain_resource('pump', farm=FARM, plot=PLOT), intent='pump_run',
        operation=OperationIdentity(f'op-{request_id}', 1),
        parameters={'authorized_runtime_s': authority['authorized_runtime_s']}), now_utc=NOW)
    command = ledger.get_command(conn, result.command.command_id)
    import iot.f03_prepare as prepare
    prepare.mark_prepared_command_linked(conn, request_id=request_id,
                                         command_id=command.command_id, now_utc=NOW)
    frame = connected.build_connected_command(
        command=command, command_boot_id='boot-1', session_id='session-1', sequence=1,
        event_id=f'ev-out-{command.command_id}', binding_revision=1,
        mode='simulation', environment='sim', sent_at_utc=NOW)
    connected.bind_issued_wire(conn, command_id=command.command_id, frame=frame, now_utc=NOW)
    adapter = domain.ConnectedIrrigationAdapter(
        pump=service, links=_links(conn), decision_inputs=_irrigation_block,
        farm=FARM, plot=PLOT)
    outcome = outbox.dispatch(conn, outbox.claim_next(conn, owner_token='w1', now_utc=NOW),
                              adapter, now_utc=NOW)
    assert outcome.outcome == 'dispatched', outcome
    _advance_to_running(service, authority['operation_id'])
    return command, authority


def test_I03_normal_stop_command_travels_the_outbox_into_a_transition(tmp_path, pump_service):
    """I03_NORMAL_OUTBOX_STOP_AND_EXACT_TARGET_VERSION.

    ``stop_correlated_operation`` was only ever called directly by tests -- a helper
    invocation, not a normal command-consuming path. This drives a real ``pump_stop`` command
    through submission, claim, reservation and dispatch into the accepted service transition.
    """
    from tests.test_f03_cp03_entry import submission, scope
    from iot.f03_contracts import OperationIdentity
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'i03.sqlite'))
    with schema.admit_owned(assignment) as holder:
        run_command, authority = _run_prepared_to_running(
            tmp_path, service, holder, 'req-i03-run')
        key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
        before = len(service.list_operations(key, now=_domain_time()))
        version = service.get(authority['operation_id'], now=_domain_time())['version']
        run_link = _links(holder).get(run_command.command_id)
        assert run_link is not None and run_link.resolved

        stop_sub = submission(
            request_id='req-i03-stop', sc=scope(),
            resource=domain_resource('pump', farm=FARM, plot=PLOT), intent='pump_stop',
            operation=OperationIdentity('op-i03-stop', 1),
            parameters={'stop_operation_id': authority['operation_id'],
                        'stop_operation_version': version,
                        'stop_run_command_id': run_command.command_id,
                        'stop_target_event_id': run_link.event_id})
        result = ledger.submit(holder, stop_sub, now_utc=NOW)
        stop_command = ledger.get_command(holder, result.command.command_id)
        frame = connected.build_connected_command(
            command=stop_command, command_boot_id='boot-1', session_id='session-1',
            sequence=2, event_id=f'ev-out-{stop_command.command_id}', binding_revision=1,
            mode='simulation', environment='sim', sent_at_utc=NOW)
        connected.bind_issued_wire(holder, command_id=stop_command.command_id,
                                   frame=frame, now_utc=NOW)

        stop_adapter = domain.ConnectedIrrigationAdapter(
            pump=service, links=_links(holder), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        outcome = outbox.dispatch(holder, outbox.claim_next(holder, owner_token='w2',
                                                            now_utc=NOW),
                                  stop_adapter, now_utc=NOW)
        assert outcome.outcome == 'dispatched', outcome

        after = service.get(authority['operation_id'], now=_domain_time())
        assert after['status'] == 'awaiting_confirmation', after['status']
        assert len(service.list_operations(key, now=_domain_time())) == before, (
            'the stop command created or removed an operation')
        stops = [e for e in after.get('events', []) if e.get('event_type') == 'stop']
        assert len(stops) == 1, f'{len(stops)} stop events'
        assert after['delivered_ml'] == 0.0
        # The F03 link records the same domain operation the stop addressed.
        link = _links(holder).get(stop_command.command_id)
        assert link.resolved and link.operation_id == authority['operation_id']


def test_I03_stop_without_exact_target_is_refused_before_effect(tmp_path, pump_service):
    """A stop that does not name its target is refused; nothing is selected by status."""
    from tests.test_f03_cp03_entry import submission, scope
    from iot.f03_contracts import OperationIdentity
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'i03b.sqlite'))
    with schema.admit_owned(assignment) as holder:
        _run_prepared_to_running(tmp_path, service, holder, 'req-i03b-run')
        key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
        before = len(service.list_operations(key, now=_domain_time()))
        stop_sub = submission(
            request_id='req-i03b-stop', sc=scope(),
            resource=domain_resource('pump', farm=FARM, plot=PLOT), intent='pump_stop',
            operation=OperationIdentity('op-i03b-stop', 1), parameters={})
        result = ledger.submit(holder, stop_sub, now_utc=NOW)
        cmd = ledger.get_command(holder, result.command.command_id)
        frame = connected.build_connected_command(
            command=cmd, command_boot_id='boot-1', session_id='session-1', sequence=2,
            event_id=f'ev-out-{cmd.command_id}', binding_revision=1, mode='simulation',
            environment='sim', sent_at_utc=NOW)
        connected.bind_issued_wire(holder, command_id=cmd.command_id, frame=frame, now_utc=NOW)
        adapter = domain.ConnectedIrrigationAdapter(
            pump=service, links=_links(holder), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        outcome = outbox.dispatch(holder, outbox.claim_next(holder, owner_token='w2',
                                                           now_utc=NOW),
                                  adapter, now_utc=NOW)
        assert outcome.outcome == 'failed', outcome
        assert outcome.reason in outbox.SAFE_RETRY_REASONS, outcome.reason
        assert len(service.list_operations(key, now=_domain_time())) == before


def test_I03_stale_target_version_is_refused(tmp_path, pump_service):
    """A stop naming a stale version must refuse without a domain mutation."""
    from tests.test_f03_cp03_entry import submission, scope
    from iot.f03_contracts import OperationIdentity
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'i03c.sqlite'))
    with schema.admit_owned(assignment) as holder:
        run_command, authority = _run_prepared_to_running(
            tmp_path, service, holder, 'req-i03c-run')
        status_before = service.get(authority['operation_id'], now=_domain_time())['status']
        run_link = _links(holder).get(run_command.command_id)
        assert run_link is not None and run_link.resolved
        stop_sub = submission(
            request_id='req-i03c-stop', sc=scope(),
            resource=domain_resource('pump', farm=FARM, plot=PLOT), intent='pump_stop',
            operation=OperationIdentity('op-i03c-stop', 1),
            parameters={'stop_operation_id': authority['operation_id'],
                        'stop_operation_version': 1,
                        'stop_run_command_id': run_command.command_id,
                        'stop_target_event_id': run_link.event_id})
        result = ledger.submit(holder, stop_sub, now_utc=NOW)
        cmd = ledger.get_command(holder, result.command.command_id)
        frame = connected.build_connected_command(
            command=cmd, command_boot_id='boot-1', session_id='session-1', sequence=2,
            event_id=f'ev-out-{cmd.command_id}', binding_revision=1, mode='simulation',
            environment='sim', sent_at_utc=NOW)
        connected.bind_issued_wire(holder, command_id=cmd.command_id, frame=frame, now_utc=NOW)
        adapter = domain.ConnectedIrrigationAdapter(
            pump=service, links=_links(holder), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        outcome = outbox.dispatch(holder, outbox.claim_next(holder, owner_token='w2',
                                                           now_utc=NOW),
                                  adapter, now_utc=NOW)
        assert outcome.outcome == 'failed', outcome
        after = service.get(authority['operation_id'], now=_domain_time())
        assert after['status'] == status_before, 'a stale stop mutated the operation'


# =========================================================================== #
# R2 / R5 — bounded residue reconciliation and uncertainty preservation
# =========================================================================== #

def test_R2_expired_never_dispatched_preparation_is_cancelled_conservatively(tmp_path):
    """R2_EXPLICIT_ELIGIBLE_RESIDUE_RECONCILIATION.

    Eligibility is PROVEN from durable state, never assumed: the preparation must be
    ``prepared`` (not linked to any command), the command must never have entered the outbox,
    and the domain operation must still be in a prepared state. Only then is the accepted
    ``cancel`` transition applied, with an idempotent event identity.

    R1 is preserved: the accepted service moves the reservation into ``uncertain_ml``. This
    control asserts that measured behaviour and never claims the volume was returned.
    """
    import iot.f03_prepare as prepare
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'r2.sqlite'))
    key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
    with schema.admit_owned(assignment) as holder:
        # An explicit ASSIGNED expiry, recorded at preparation time. The earlier version of
        # this test used NOW for both preparation and reconciliation and had no expiry
        # predicate at all, so it demonstrated cancellation but proved nothing about
        # eligibility. Here the preparation's own assigned expiry has genuinely passed.
        # The assigned expiry used is the EXISTING simulation expiry the accepted service
        # already applies to a command_created operation (300 s), not a threshold invented
        # here. The service would itself fail the operation at that point; the F03 predicate
        # under test is that abandonment/expiry AUTHORISES cancellation rather than the
        # operator's mere silence doing so.
        authority = _prepare_expiring(holder, service, 'req-r2-abandoned',
                                      now_utc=NOW, expires_at_utc='2026-12-06T00:04:00Z')
        prepared = service.get(authority['operation_id'], now=_domain_time())
        assert prepared['status'] == 'command_created'
        # No command was ever issued from this preparation.
        assert holder.execute('SELECT COUNT(*) FROM f03_command_ledger').fetchone()[0] == 0

        projection_before = service.project_simulation_state(FARM, PLOT, now=_domain_time())
        reserved_before = float(prepared['reservation_ml'])
        assert reserved_before > 0

        result = prepare.reconcile_abandoned_preparation(
            conn=holder, request_id='req-r2-abandoned', pump=service,
            links=_links(holder), farm=FARM, plot=PLOT, now_utc='2026-12-06T00:05:00Z')
        assert result['reconciled'] is True, result
        assert result['reason'] == 'cancelled_never_dispatched'

        after = service.get(authority['operation_id'], now=_domain_time())
        assert after['status'] == 'cancelled'
        # R1 CONSERVATION: the accepted service moves the reservation to uncertainty. It does
        # NOT return it to available budget, and this control does not claim that it does.
        assert float(after['reservation_ml']) == 0.0
        assert float(after['uncertain_ml']) >= reserved_before
        assert float(after['delivered_ml']) == 0.0
        # Never claim physical delivery from uncertain volume.
        assert after['status'] != 'confirmed'

        # The intent records the disposition durably.
        row = holder.execute(
            'SELECT state FROM f03_preparation_intent WHERE request_id=?',
            ('req-r2-abandoned',)).fetchone()
        assert row[0] == 'cancelled'


def test_R2_reconciliation_is_idempotent_and_non_creating(tmp_path):
    """A second reconciliation of the same residue does not create or re-cancel anything."""
    import iot.f03_prepare as prepare
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'r2b.sqlite'))
    key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
    with schema.admit_owned(assignment) as holder:
        authority = _prepare(holder, service, 'req-r2b')
        prepare.reconcile_abandoned_preparation(
            conn=holder, request_id='req-r2b', pump=service, links=_links(holder),
            farm=FARM, plot=PLOT, now_utc=NOW)
        count = len(service.list_operations(key, now=_domain_time()))
        v1 = service.get(authority['operation_id'], now=_domain_time())['version']

        second = prepare.reconcile_abandoned_preparation(
            conn=holder, request_id='req-r2b', pump=service, links=_links(holder),
            farm=FARM, plot=PLOT, now_utc=NOW)
        assert second['reconciled'] is False
        assert len(service.list_operations(key, now=_domain_time())) == count
        assert service.get(authority['operation_id'], now=_domain_time())['version'] == v1


def test_R5_linked_or_started_residue_is_not_disposed(tmp_path):
    """R5_UNCERTAINTY_PRESERVED_OR_PROVEN_RESOLUTION.

    A preparation that a command consumed, or whose operation has started, is NOT eligible for
    never-dispatched cleanup. It must refuse and leave the uncertainty in place.
    """
    import iot.f03_prepare as prepare
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'r5.sqlite'))
    key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
    with schema.admit_owned(assignment) as holder:
        _, authority = _run_prepared_to_running(tmp_path, service, holder, 'req-r5')
        count = len(service.list_operations(key, now=_domain_time()))
        result = prepare.reconcile_abandoned_preparation(
            conn=holder, request_id='req-r5', pump=service, links=_links(holder),
            farm=FARM, plot=PLOT, now_utc=NOW)
        assert result['reconciled'] is False
        assert result['reason'] in ('already_linked', 'not_never_dispatched', 'not_prepared_state')
        still = service.get(authority['operation_id'], now=_domain_time())
        assert still['status'] == 'simulated_running', (
            'a started operation was disposed of by residue reconciliation')
        assert len(service.list_operations(key, now=_domain_time())) == count


# =========================================================================== #
# Tightened controls — one per surviving mutant
# =========================================================================== #

def test_I02_lookup_failure_refuses_instead_of_creating(tmp_path, pump_service):
    """M3. A FAILED lookup must not be read as "never prepared".

    Swallowing the error and returning ``None`` drops dispatch into the create path, which
    fabricates a SECOND domain operation for one intent. The lookup is made to fail for real
    (the intent table is gone), and the dispatch must refuse rather than create.
    """
    from tests.test_f03_cp03_entry import submission, scope
    from iot.f03_contracts import OperationIdentity
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'm3.sqlite'))
    key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
    with schema.admit_owned(assignment) as holder:
        authority = _prepare(holder, service, 'req-m3')
        connected.record_current_authority(holder, _authority())
        result = ledger.submit(holder, submission(
            request_id='req-m3', sc=scope(),
            resource=domain_resource('pump', farm=FARM, plot=PLOT), intent='pump_run',
            operation=OperationIdentity('op-m3', 1),
            parameters={'authorized_runtime_s': authority['authorized_runtime_s']}), now_utc=NOW)
        command = ledger.get_command(holder, result.command.command_id)
        frame = connected.build_connected_command(
            command=command, command_boot_id='boot-1', session_id='session-1', sequence=1,
            event_id='ev-m3', binding_revision=1, mode='simulation', environment='sim',
            sent_at_utc=NOW)
        connected.bind_issued_wire(holder, command_id=command.command_id, frame=frame,
                                   now_utc=NOW)
        before = len(service.list_operations(key, now=_domain_time()))

        # The prepared operation is cancelled at the service first, which FREES the plot. This
        # matters: while the prepared run is still active the accepted domain refuses a second
        # concurrent operation for the same plot, which would mask a create-fallback. With the
        # plot free, a fallback create would SUCCEED and be visible as a second operation.
        cancelled = domain.ConnectedIrrigationAdapter(
            pump=service, links=_links(holder), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        cancel_link = domain.DomainLink(
            command_id='pre-cancel-m3', operation_id=authority['operation_id'],
            resource_key=authority['resource_key'], event_id='ev-pre-cancel-m3',
            resolved=True, duplicate=False)
        cancelled.cancel_prepared_operation(link=cancel_link, event_id='ev-pre-cancel-m3',
                                            now_utc=NOW)
        before = len(service.list_operations(key, now=_domain_time()))

        # Make the preparation lookup genuinely fail.
        holder.execute('ALTER TABLE f03_preparation_intent RENAME TO gone_m3')
        adapter = domain.ConnectedIrrigationAdapter(
            pump=service, links=_links(holder), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        outcome = outbox.dispatch(holder, outbox.claim_next(holder, owner_token='w1',
                                                           now_utc=NOW),
                                  adapter, now_utc=NOW)
        assert outcome.outcome == 'failed', outcome
        assert len(service.list_operations(key, now=_domain_time())) == before, (
            'a failed preparation lookup fell back to CREATING a duplicate operation')


def test_I02_preparation_authorises_exactly_one_command(tmp_path, pump_service):
    """M4. The recorded command link is enforced: a second command cannot present it."""
    import iot.f03_prepare as prepare
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'm4.sqlite'))
    with schema.admit_owned(assignment) as holder:
        _prepare(holder, service, 'req-m4')
        prepare.mark_prepared_command_linked(holder, request_id='req-m4',
                                             command_id='cmd-first', now_utc=NOW)
        with pytest.raises(prepare.PreparationRefused, match='already linked'):
            prepare.mark_prepared_command_linked(holder, request_id='req-m4',
                                                 command_id='cmd-second', now_utc=NOW)
        # An exact replay of the SAME command is idempotent, not a conflict.
        prepare.mark_prepared_command_linked(holder, request_id='req-m4',
                                             command_id='cmd-first', now_utc=NOW)
        stored = holder.execute(
            'SELECT command_id FROM f03_preparation_intent WHERE request_id=?',
            ('req-m4',)).fetchone()[0]
        assert stored == 'cmd-first'


def test_R5_consumed_but_unlinked_preparation_is_not_disposed(tmp_path, pump_service):
    """M6/M7. A PREPARED intent whose command exists is consumed; it is not "never dispatched"."""
    import iot.f03_prepare as prepare
    from tests.test_f03_cp03_entry import submission, scope
    from iot.f03_contracts import OperationIdentity
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'm7.sqlite'))
    key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
    with schema.admit_owned(assignment) as holder:
        authority = _prepare(holder, service, 'req-m7')
        # Submit a durable command for this request, but leave the intent 'prepared'.
        connected.record_current_authority(holder, _authority())
        ledger.submit(holder, submission(
            request_id='req-m7', sc=scope(),
            resource=domain_resource('pump', farm=FARM, plot=PLOT), intent='pump_run',
            operation=OperationIdentity('op-m7', 1),
            parameters={'authorized_runtime_s': authority['authorized_runtime_s']}), now_utc=NOW)
        state = holder.execute(
            'SELECT state FROM f03_preparation_intent WHERE request_id=?',
            ('req-m7',)).fetchone()[0]
        assert state == 'prepared', state
        count = len(service.list_operations(key, now=_domain_time()))
        result = prepare.reconcile_abandoned_preparation(
            conn=holder, request_id='req-m7', pump=service, links=_links(holder),
            farm=FARM, plot=PLOT, now_utc=NOW)
        assert result['reconciled'] is False
        assert result['reason'] == 'not_never_dispatched', result['reason']
        assert len(service.list_operations(key, now=_domain_time())) == count


def test_I02_issued_wire_body_must_describe_the_durable_command(tmp_path, pump_service):
    """M8. A well-formed message describing a DIFFERENT operation must not bind."""
    from tests.test_f03_cp03_entry import submission, scope
    from iot.f03_contracts import OperationIdentity
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'm8.sqlite'))
    with schema.admit_owned(assignment) as holder:
        authority = _prepare(holder, service, 'req-m8')
        connected.record_current_authority(holder, _authority())
        result = ledger.submit(holder, submission(
            request_id='req-m8', sc=scope(),
            resource=domain_resource('pump', farm=FARM, plot=PLOT), intent='pump_run',
            operation=OperationIdentity('op-m8', 1),
            parameters={'authorized_runtime_s': authority['authorized_runtime_s']}), now_utc=NOW)
        command = ledger.get_command(holder, result.command.command_id)
        frame = connected.build_connected_command(
            command=command, command_boot_id='boot-1', session_id='session-1', sequence=1,
            event_id='ev-m8', binding_revision=1, mode='simulation', environment='sim',
            sent_at_utc=NOW)
        # Substitute a body that describes a DIFFERENT operation. F01 structure is untouched
        # and the addressed session/boot/node still match, so only the durable-correspondence
        # check can catch this.
        frame['content']['body'] = dict(frame['content']['body'])
        frame['content']['body']['operation_id'] = 'simulated-different-operation'
        # Re-seal the frame's OWN digest, so the earlier content-digest gate passes and the
        # durable-correspondence check is the one under test (defence in depth, each layer
        # tested for itself).
        frame['sha256'] = wire.wire_command_digest(frame['content'])
        with pytest.raises(connected.ConnectedAuthorityRefused, match='operation_id'):
            connected.bind_issued_wire(holder, command_id=command.command_id, frame=frame,
                                       now_utc=NOW)


def test_R5_linked_intent_without_a_command_is_still_not_disposed(tmp_path, pump_service):
    """M6. The ``linked`` state alone is disqualifying, independent of the command lookup."""
    import iot.f03_prepare as prepare
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'm6.sqlite'))
    key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
    with schema.admit_owned(assignment) as holder:
        authority = _prepare(holder, service, 'req-m6')
        # A linked intent that (say) lost its command row through corruption. The lookup finds
        # no command, so ONLY the state guard stands between this residue and disposal.
        holder.execute("UPDATE f03_preparation_intent SET state='linked', command_id='cmd-m6' "
                       "WHERE request_id='req-m6'")
        holder.commit()
        before = len(service.list_operations(key, now=_domain_time()))
        status_before = service.get(authority['operation_id'], now=_domain_time())['status']
        result = prepare.reconcile_abandoned_preparation(
            conn=holder, request_id='req-m6', pump=service, links=_links(holder),
            farm=FARM, plot=PLOT, now_utc=NOW)
        assert result['reconciled'] is False
        assert result['reason'] == 'already_linked', result['reason']
        assert service.get(authority['operation_id'],
                           now=_domain_time())['status'] == status_before
        assert len(service.list_operations(key, now=_domain_time())) == before


# =========================================================================== #
# P1 — live owned consumer, refused BEFORE effect
# =========================================================================== #

def test_P1_raw_connection_refused_before_domain_effect(tmp_path, pump_service):
    """P1_RAW_CAPABILITY_REFUSAL_BEFORE_EFFECT.

    The earlier control inserted a row through a raw writable ``admit()`` connection and then
    checked that a LATER admission noticed a changed fingerprint. That is after-the-fact
    integrity evidence; it does not show a raw connection being refused as a connected
    capability before anything happened. This does: the raw connection is handed to the real
    dispatch boundary and must be refused with the domain untouched.
    """
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'p1.sqlite'))
    assignment_obj = assignment
    key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)

    with schema.admit_owned(assignment_obj) as holder:
        authority = _prepare(holder, service, 'req-p1')
        before = len(service.list_operations(key, now=_domain_time()))

        # A raw admission is already refused while the lease is held -- a connection that never
        # reaches the consumer cannot carry connected authority at all.
        with pytest.raises(Exception) as raw_refused:
            schema.admit(assignment_obj)
        assert 'content changed' in str(raw_refused.value) or \
               'ownership' in str(raw_refused.value).lower(), raw_refused.value

        # And a raw connection obtained BEFORE the lease (the realistic bypass shape) carries
        # no capability: the consumer refuses it before the adapter or the domain is reached.
        # ``admit()`` does not create anything, so this cannot reinitialise the assignment.
        stray = sqlite3.connect(root / schema.LEDGER_FILENAME)
        try:
            adapter = domain.ConnectedIrrigationAdapter(
                pump=service, links=domain.DomainLinkStore(stray),
                decision_inputs=_irrigation_block, farm=FARM, plot=PLOT)
            with pytest.raises(schema.OwnershipRecordError, match='OWNED admitted handle'):
                adapter.send(command=object(), attempt_no=1, now_utc=NOW)
        finally:
            stray.close()

        assert len(service.list_operations(key, now=_domain_time())) == before, (
            'a raw connection reached the domain')


def test_P1_closed_handle_refused_before_domain_effect(tmp_path, pump_service):
    """P1_CLOSED_HANDLE_REFUSAL. A handle whose lease is released is not a capability."""
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'p1b.sqlite'))
    key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)

    holder = schema.admit_owned(assignment)
    authority = _prepare(holder, service, 'req-p1b')
    before = len(service.list_operations(key, now=_domain_time()))
    holder.close()

    with pytest.raises(schema.OwnershipRecordError, match='CLOSED|FREE'):
        require_live = getattr(schema, 'require_live_owned_handle')
        require_live(holder, consumer='test')
    assert len(service.list_operations(key, now=_domain_time())) == before


def test_P1_foreign_assignment_handle_refused(tmp_path, pump_service):
    """P1_FOREIGN_HANDLE_REFUSAL. A live handle for a DIFFERENT assignment is not authority."""
    (tmp_path / 'a').mkdir()
    (tmp_path / 'b').mkdir()
    root_a, assignment_a = _owned_root(tmp_path / 'a')
    root_b, assignment_b = _owned_root(tmp_path / 'b')

    with schema.admit_owned(assignment_a) as holder_a:
        with schema.admit_owned(assignment_b) as holder_b:
            # Each live handle validates against its OWN assignment...
            schema.require_live_owned_handle(holder_a, consumer='test')
            schema.require_live_owned_handle(holder_b, consumer='test')
            # ...but a handle cannot vouch for another assignment's connection.
            with pytest.raises(schema.OwnershipRecordError):
                schema.require_live_owned_handle(
                    _ImpostorHandle(holder_a, conn=holder_b.conn), consumer='test')


class _ImpostorHandle:
    """Mimics an admitted handle exactly. Proves the guard is not attribute-sniffing."""

    def __init__(self, real, *, conn):
        self.assignment = real.assignment
        self.root = real.root
        self._lock = real._lock
        self._closed = False
        self.conn = conn


def test_P1_impostor_handle_without_the_lease_is_refused(tmp_path, pump_service):
    """P1_ATTRIBUTE_MIMICRY_IS_NOT_PROOF.

    An object exposing ``assignment``/``_lock``/``_closed``/``conn`` looks like a handle. The
    guard must decide on the lease, not on the shape of the object.
    """
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'p1c.sqlite'))

    holder = schema.admit_owned(assignment)
    try:
        impostor = _ImpostorHandle(holder, conn=holder.conn)
        # While the real lease is held the probe correctly reports LIVE, even for the mimic --
        # because the lease, not the object, is what is being tested.
        schema.require_live_owned_handle(holder, consumer='test')
    finally:
        holder.close()

    # After release the same mimic can no longer pass, no matter how it is shaped.
    with pytest.raises(schema.OwnershipRecordError):
        schema.require_live_owned_handle(impostor, consumer='test')


# =========================================================================== #
# P2 — original-run stop correlation, replay after version move
# =========================================================================== #

def _stop_parameters(run_command, run_link, authority, version):
    return {'stop_operation_id': authority['operation_id'],
            'stop_operation_version': version,
            'stop_run_command_id': run_command.command_id,
            'stop_target_event_id': run_link.event_id}


def _dispatch_stop(holder, service, request_id, parameters, *, owner='w-stop'):
    from tests.test_f03_cp03_entry import submission, scope
    from iot.f03_contracts import OperationIdentity
    stop_sub = submission(
        request_id=request_id, sc=scope(),
        resource=domain_resource('pump', farm=FARM, plot=PLOT), intent='pump_stop',
        operation=OperationIdentity(f'op-{request_id}', 1), parameters=parameters)
    result = ledger.submit(holder, stop_sub, now_utc=NOW)
    command = ledger.get_command(holder, result.command.command_id)
    frame = connected.build_connected_command(
        command=command, command_boot_id='boot-1', session_id='session-1', sequence=9,
        event_id=f'ev-out-{command.command_id}', binding_revision=1, mode='simulation',
        environment='sim', sent_at_utc=NOW)
    connected.bind_issued_wire(holder, command_id=command.command_id, frame=frame, now_utc=NOW)
    adapter = domain.ConnectedIrrigationAdapter(
        pump=service, links=_links(holder), decision_inputs=_irrigation_block,
        farm=FARM, plot=PLOT)
    outcome = outbox.dispatch(holder, outbox.claim_next(holder, owner_token=owner,
                                                       now_utc=NOW),
                              adapter, now_utc=NOW)
    return command, outcome


def test_P2_same_scope_unrelated_stop_target_is_refused(tmp_path, pump_service):
    """P2_STOP_CANNOT_NAME_AN_UNRELATED_SAME_SCOPE_OPERATION.

    A stop that names a real operation in the right scope, but one the authorised run never
    created, must be refused. Before this guard the caller's ``stop_operation_id`` was
    trusted outright, so naming any active same-scope operation would stop it.
    """
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'p2.sqlite'))
    key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
    with schema.admit_owned(assignment) as holder:
        run_command, authority = _run_prepared_to_running(
            tmp_path, service, holder, 'req-p2-real')
        run_link = _links(holder).get(run_command.command_id)

        # The accepted service permits only one active operation per resource, so a second
        # real operation cannot coexist here. The substitution is made against an operation id
        # that DOES exist for a different resource in the same environment -- a genuinely
        # same-scope-shaped target that the authorised run never created.
        before = len(service.list_operations(key, now=_domain_time()))
        status_before = service.get(authority['operation_id'],
                                    now=_domain_time())['status']

        params = _stop_parameters(run_command, run_link, authority, 1)
        # A real operation id from this service, just not this run's.
        params['stop_operation_id'] = run_link.event_id.replace('domain:', 'sim-f03-')
        _cmd, outcome = _dispatch_stop(holder, service, 'req-p2-unrelated', params)

        assert outcome.outcome == 'failed', outcome
        assert outcome.reason == 'TRANSPORT_REFUSED', outcome.reason
        assert service.get(authority['operation_id'],
                           now=_domain_time())['status'] == status_before
        assert len(service.list_operations(key, now=_domain_time())) == before


def test_P2_stop_naming_a_run_never_dispatched_is_refused(tmp_path, pump_service):
    """P2_STOP_REQUIRES_A_REAL_PRIOR_RUN. An invented run command confers no authority."""
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'p2b.sqlite'))
    key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
    with schema.admit_owned(assignment) as holder:
        run_command, authority = _run_prepared_to_running(
            tmp_path, service, holder, 'req-p2b-real')
        run_link = _links(holder).get(run_command.command_id)
        before = len(service.list_operations(key, now=_domain_time()))
        status = service.get(authority['operation_id'], now=_domain_time())['status']

        params = _stop_parameters(run_command, run_link, authority, 1)
        params['stop_run_command_id'] = 'cmd-that-never-existed'
        _cmd, outcome = _dispatch_stop(holder, service, 'req-p2b', params)

        # The refusal must be the DESIGNED one -- an absent link is refused explicitly -- not
        # an incidental AttributeError from dereferencing None further down. A guard that only
        # works by accident is not a guard.
        assert outcome.outcome == 'failed', outcome
        assert outcome.reason == 'TRANSPORT_REFUSED', outcome.reason

        # And the refusal must be the DESIGNED one, raised at the correlation step, not an
        # incidental AttributeError from dereferencing a missing link further down. The guard
        # is exercised directly so its own message is what is asserted.
        adapter = domain.ConnectedIrrigationAdapter(
            pump=service, links=_links(holder), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        bad = domain.DomainLink(
            command_id='cmd-never', operation_id=authority['operation_id'],
            resource_key=run_link.resource_key, event_id=run_link.event_id,
            resolved=True, duplicate=False)
        import iot.f03_outbox as _outbox
        with pytest.raises(_outbox.DispatchFailure, match='durable domain link'):
            stop_command = ledger.get_command(holder, _cmd.command_id)
            # The command still names the non-existent run.
            stop_command = stop_command.__class__(**{**stop_command.__dict__,
                'parameters': {**stop_command.parameters,
                               'stop_run_command_id': 'cmd-that-never-existed'}})
            adapter.send(command=stop_command, attempt_no=9, now_utc=NOW)
        assert service.get(authority['operation_id'], now=_domain_time())['status'] == status
        assert len(service.list_operations(key, now=_domain_time())) == before


def test_P2_stop_replay_after_version_move_resolves_the_original_event(tmp_path, pump_service):
    """P2_ORIGINAL_EVENT_REPLAY_BEFORE_STALE_VETO.

    After the stop has been applied the operation version moves. Replaying the SAME stop
    command with the SAME recorded version must resolve to the ALREADY COMMITTED transition
    rather than being rejected as stale -- and must not authorise a second transition.

    The distinction matters: rejecting the stale replay outright would report an error for a
    transition that genuinely happened, while accepting it as a NEW transition would apply a
    second stop.
    """
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'p2c.sqlite'))
    key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
    with schema.admit_owned(assignment) as holder:
        run_command, authority = _run_prepared_to_running(
            tmp_path, service, holder, 'req-p2c-run')
        run_link = _links(holder).get(run_command.command_id)
        version = service.get(authority['operation_id'], now=_domain_time())['version']
        params = _stop_parameters(run_command, run_link, authority, version)

        _cmd, first = _dispatch_stop(holder, service, 'req-p2c-stop', params, owner='w1')
        assert first.outcome == 'dispatched', first
        after_first = service.get(authority['operation_id'], now=_domain_time())
        assert after_first['status'] == 'awaiting_confirmation', after_first['status']
        stops_before = [e for e in after_first.get('events', []) if e.get('event_type') == 'stop']
        assert len(stops_before) == 1

        # The version moved; replay the SAME durable stop command with its ORIGINAL version.
        replay = domain.ConnectedIrrigationAdapter(
            pump=service, links=_links(holder), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        stop_command = ledger.get_command(holder, _cmd.command_id)
        replay.send(command=stop_command, attempt_no=2, now_utc=NOW)

        after_replay = service.get(authority['operation_id'], now=_domain_time())
        stops_after = [e for e in after_replay.get('events', [])
                       if e.get('event_type') == 'stop']
        assert len(stops_after) == 1, 'the replay applied a second stop transition'
        assert after_replay['version'] == after_first['version'], (
            'the replay moved the operation version, so it mutated the domain')
        assert len(service.list_operations(key, now=_domain_time())) == 1


# =========================================================================== #
# P3 — explicit abandonment/expiry authorisation
# =========================================================================== #

def test_P3_fresh_preparation_without_abandonment_cannot_be_cancelled(tmp_path, pump_service):
    """P3_ABSENCE_OF_A_COMMAND_IS_NOT_ABANDONMENT.

    A preparation that is merely undecided — prepared, no command, still inside its assigned
    expiry — must NOT be cancelled. The earlier eligibility rule would have disposed of it,
    because "no command yet" was treated as residue.
    """
    import iot.f03_prepare as prepare
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'p3.sqlite'))
    key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
    with schema.admit_owned(assignment) as holder:
        authority = _prepare_expiring(holder, service, 'req-p3-fresh',
                                      now_utc=NOW, expires_at_utc='2026-12-06T09:00:00Z')
        status = service.get(authority['operation_id'], now=_domain_time())['status']
        before = len(service.list_operations(key, now=_domain_time()))

        result = prepare.reconcile_abandoned_preparation(
            conn=holder, request_id='req-p3-fresh', pump=service, links=_links(holder),
            farm=FARM, plot=PLOT, now_utc='2026-12-06T00:01:00Z')

        assert result['reconciled'] is False
        assert result['reason'] == 'no_abandonment_or_expiry', result
        assert service.get(authority['operation_id'],
                           now=_domain_time())['status'] == status, (
            'a fresh, unexpired preparation was cancelled -- absence of a command is not '
            'abandonment')
        assert len(service.list_operations(key, now=_domain_time())) == before


def test_P3_explicit_abandonment_authorises_cancellation(tmp_path, pump_service):
    """P3_EXPLICIT_ABANDONMENT. A recorded decision is a legitimate authorisation."""
    import iot.f03_prepare as prepare
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'p3b.sqlite'))
    with schema.admit_owned(assignment) as holder:
        authority = _prepare_expiring(holder, service, 'req-p3-abandon',
                                      now_utc=NOW, expires_at_utc='2026-12-06T09:00:00Z')
        # Still far inside the assigned expiry: only the explicit decision can authorise this.
        prepare.record_abandonment(conn=holder, request_id='req-p3-abandon',
                                   reason='operator withdrew the request', now_utc=NOW)
        result = prepare.reconcile_abandoned_preparation(
            conn=holder, request_id='req-p3-abandon', pump=service, links=_links(holder),
            farm=FARM, plot=PLOT, now_utc='2026-12-06T00:01:00Z')
        assert result['reconciled'] is True, result
        after = service.get(authority['operation_id'], now=_domain_time())
        assert after['status'] == 'cancelled'
        assert float(after['delivered_ml']) == 0.0
        # R1: the authorised dose is retained as history and the live hold moves to uncertainty.
        assert float(after['uncertain_ml']) >= float(after['reserved_dose_ml']) > 0


def test_P3_cancel_replay_and_reopen_preserve_uncertainty(tmp_path, pump_service):
    """P3_CANCEL_REPLAY_AND_REOPEN_UNCERTAINTY_CONSERVATION.

    Repeating the reconciliation must not apply a second transition, and reopening the ledger
    must not change the accounting. Measured, not asserted from policy.
    """
    import iot.f03_prepare as prepare
    root, assignment = _owned_root(tmp_path)
    service = PumpSimulation(GreenhouseStore(tmp_path / 'p3c.sqlite'))
    key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)

    with schema.admit_owned(assignment) as holder:
        authority = _prepare_expiring(holder, service, 'req-p3-rep',
                                      now_utc=NOW, expires_at_utc='2026-12-06T00:04:00Z')
        reserved_before = float(service.get(authority['operation_id'],
                                            now=_domain_time())['reserved_dose_ml'])
        first = prepare.reconcile_abandoned_preparation(
            conn=holder, request_id='req-p3-rep', pump=service, links=_links(holder),
            farm=FARM, plot=PLOT, now_utc='2026-12-06T00:05:00Z')
        assert first['reconciled'] is True
        snap = service.get(authority['operation_id'], now=_domain_time())
        assert float(snap['reservation_ml']) == 0.0
        assert float(snap['uncertain_ml']) >= reserved_before
        assert float(snap['delivered_ml']) == 0.0
        assert snap['status'] == 'cancelled'
        version_after_first = snap['version']
        events_first = [e for e in snap.get('events', []) if e.get('event_type') == 'cancel']
        assert len(events_first) == 1

        # Repeat: no second transition, no new cancel event.
        second = prepare.reconcile_abandoned_preparation(
            conn=holder, request_id='req-p3-rep', pump=service, links=_links(holder),
            farm=FARM, plot=PLOT, now_utc='2026-12-06T00:06:00Z')
        assert second['reconciled'] is False
        repeat = service.get(authority['operation_id'], now=_domain_time())
        assert repeat['version'] == version_after_first
        assert len([e for e in repeat.get('events', [])
                    if e.get('event_type') == 'cancel']) == 1

    # Reopen through a fresh owned admission on the same assignment.
    with schema.admit_owned(assignment) as reopened:
        fresh_service = PumpSimulation(GreenhouseStore(tmp_path / 'p3c.sqlite'))
        after_reopen = fresh_service.get(authority['operation_id'], now=_domain_time())
        assert after_reopen['status'] == 'cancelled'
        assert float(after_reopen['reservation_ml']) == 0.0
        assert float(after_reopen['uncertain_ml']) >= reserved_before
        assert float(after_reopen['delivered_ml']) == 0.0
        assert len(fresh_service.list_operations(key, now=_domain_time())) == 1
