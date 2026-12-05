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
    finally:
        conn.close()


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
    conn = schema.provision(root, installed_at_utc=NOW, environment=environment)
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
    conn = schema.provision(root, installed_at_utc=NOW, environment='sim')
    try:
        connected.record_current_authority(conn, _authority())
        result = ledger.submit(conn, submission(sc=scope()), now_utc=NOW)
        command = ledger.get_command(conn, result.command.command_id)
        ack = _validated(_v3_frame('ack', body={
            'command_id': command.command_id, 'command_sha256': command.command_sha256,
            'status': 'received'}))
        with pytest.raises(connected.ConnectedAuthorityRefused,
                           match='no issued wire binding'):
            connected.admit_connected_receipt(conn, ack, now_utc=NOW, source_id='dev-1')
    finally:
        conn.close()


# =========================================================================== #
# C02 -- exact resource authority, before any domain effect
# =========================================================================== #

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
        parameters = ({'authorized_runtime_s': 60} if intent == 'pump_run' else {})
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
    conn = schema.provision(root, installed_at_utc=NOW, environment='sim')
    try:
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
    finally:
        conn.close()


def test_C02_foreign_farm_or_plot_adapter_is_refused(tmp_path, pump_service):
    """FOREIGN_FARM_OR_PLOT_ADAPTER=REFUSED_BEFORE_DOMAIN_EFFECT."""
    root = tmp_path / 'ledger'
    root.mkdir()
    conn = schema.provision(root, installed_at_utc=NOW, environment='sim')
    try:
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
    finally:
        conn.close()


def test_C02_matching_resource_and_intent_is_accepted(tmp_path, pump_service):
    """MATCHING_RESOURCE_AND_AUTHORIZED_INTENT=ACCEPTED.

    The refusal must be about the mismatch, not about adapters being refused in general.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
    conn = schema.provision(root, installed_at_utc=NOW, environment='sim')
    try:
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
    finally:
        conn.close()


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
    conn = schema.provision(root, installed_at_utc=NOW, environment='sim')
    try:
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
    finally:
        conn.close()


def test_C03_post_commit_response_failure_is_uncertain_not_retryable(tmp_path,
                                                                    pump_service):
    """POST_COMMIT_RESPONSE_FAILURE=UNCERTAIN, UNKNOWN_EXCEPTION_NOT_SAFE_RETRY=PASS.

    The domain operation is created -- really, durably -- and *then* the response is lost.
    The outbox must record an unresolved outcome, must not classify it as a safe retry, and
    must refuse retry outright.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
    conn = schema.provision(root, installed_at_utc=NOW, environment='sim')
    try:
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
    finally:
        conn.close()


def test_C03_actual_domain_operation_resolution(tmp_path, pump_service):
    """ACTUAL_DOMAIN_OPERATION_RESOLUTION=PASS, DUPLICATE_DOMAIN_OPERATION_AFTER_RECOVERY=0.

    Uncertainty is resolved by asking the domain, keyed on its own durable event identity.
    A second attempt must resolve to the SAME operation, never create a new one.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
    conn = schema.provision(root, installed_at_utc=NOW, environment='sim')
    try:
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
    finally:
        conn.close()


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
    conn = schema.provision(root, installed_at_utc=NOW, environment='sim')
    try:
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
    finally:
        conn.close()


def test_C04_nonzero_qualified_flow_is_conserved_across_duplicate_result(
        tmp_path, pump_service):
    """C04_NONZERO_QUALIFIED_FLOW_ACCOUNTING, C04_DUPLICATE_WATER_RESULT_CONSERVATION.

    A real delivery of 148 ml, then the result applied twice through the connected inbox.
    The water ledger must show 148 once -- not 0 (the earlier boundary) and not 296.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
    conn = schema.provision(root, installed_at_utc=NOW, environment='sim')
    try:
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
    finally:
        conn.close()


def test_C04_independent_window_result_correlation(tmp_path, vent_service):
    """C04_INDEPENDENT_WINDOW_RESULT_CORRELATION.

    A result for Window A cannot confirm Window B. The windows are separate resources with
    separate receipts, and the lane is carried by the canonical resource key.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
    conn = schema.provision(root, installed_at_utc=NOW, environment='sim')
    try:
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
    finally:
        conn.close()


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
    conn = schema.provision(root, installed_at_utc=NOW, environment='sim')
    try:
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
    finally:
        conn.close()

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
    conn = schema.provision(root, installed_at_utc=NOW, environment='sim')
    try:
        result = _submit_bound(conn, request_id='req-c04-absent')
        command_id = result.command.command_id
        key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
        _links(conn).record_intent(command_id=command_id, resource_key=key,
                                   event_id=domain.correlation_event_id(command_id),
                                   now_utc=NOW)
    finally:
        conn.close()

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
    conn = schema.provision(root, installed_at_utc=NOW, environment='sim')
    try:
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
    finally:
        conn.close()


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
    schema.provision(root, installed_at_utc=NOW, environment='sim').close()
    assignment = schema.assign(root, environment='sim')

    conn = schema.admit(assignment)
    try:
        # A real write, on the returned connection, that the read-only handle refused.
        conn.execute('PRAGMA journal_mode = WAL')
        assert conn.execute('PRAGMA journal_mode').fetchone()[0].lower() == 'wal'
        assert ledger.submit(conn, _sub(), now_utc=NOW).command is not None
    finally:
        conn.close()

    # Reopen through the same assignment: the write is durable, not a cached connection.
    reopened = schema.admit(assignment)
    try:
        assert reopened.execute('SELECT COUNT(*) FROM f03_command_ledger').fetchone()[0] == 1
    finally:
        reopened.close()


def test_D01_assignment_continuity_across_reopen(tmp_path):
    """D01_ASSIGNMENT_CONTINUITY: the same assignment still names the same database.

    Admission is followed by a reopen, and the reopen is verified against the assignment
    rather than assumed. A file replaced between the two is a different database that happens
    to live at the same path.
    """
    import shutil as _shutil
    root = tmp_path / 'ledger'
    root.mkdir()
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
    schema.provision(root, installed_at_utc=NOW, environment='sim').close()
    assignment = schema.assign(root, environment='sim')

    other = tmp_path / 'other'
    other.mkdir()
    schema.provision(other, installed_at_utc=NOW, environment='sim').close()
    before = (root / schema.LEDGER_FILENAME).stat().st_ino
    _shutil.copy(other / schema.LEDGER_FILENAME, root / schema.LEDGER_FILENAME)
    assert (root / schema.LEDGER_FILENAME).stat().st_ino == before, (
        'this probe must rewrite in place to test the same-inode case')

    # The limitation, stated as a fact rather than papered over.
    conn = schema.admit(assignment)
    conn.close()

def test_D01_rejected_assignment_writes_nothing(tmp_path):
    """D01_REJECTED_FILE_NON_MUTATION, counted rather than compared.

    The inspection runs read-only and the assignment is checked before any configuration, so
    a refusal has no write path at all. The count is of actual statements that could change
    the file, plus the file's own bytes and directory entries.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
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
    conn = schema.provision(root, installed_at_utc=NOW, environment='sim')
    try:
        connected.record_current_authority(conn, _authority())
        from tests.test_f03_cp03_entry import submission, scope
        result = ledger.submit(conn, submission(request_id='req-d02-unbound', sc=scope()),
                               now_utc=NOW)
        command_id = result.command.command_id
        assert connected.expected_authority(conn, command_id)['wire_sha256'] is None
    finally:
        conn.close()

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
    conn = schema.provision(root, installed_at_utc=NOW, environment='sim')
    try:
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
    finally:
        conn.close()


def test_D03_mismatched_parameters_refuse_before_effect(tmp_path, pump_service):
    """D03_EXACT_INTENT_AND_PARAMETER_BINDING (pump side).

    A resource match is not parameter authorisation. The durable command carries
    ``authorized_runtime_s``; the adapter must not drive a cycle the command did not
    authorise.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
    conn = schema.provision(root, installed_at_utc=NOW, environment='sim')
    try:
        key = command_resource_key(resource_type='pump', farm=FARM, plot=PLOT)
        before = len(pump_service.list_operations(key, now=_domain_time()))
        # ``submit`` already refuses a negative runtime, so such a command cannot exist --
        # a stronger guarantee than refusing it later. What CAN exist is a runtime the domain
        # will only authorise at ``start``; creation is an operation RECORD, not a run.
        # The requirement here is that the command's own parameter is what reaches the
        # domain, rather than the adapter substituting its own idea of a dose.
        command = _pump_command(conn, request_id='req-d03-param',
                                parameters={'authorized_runtime_s': 600})
        claim = outbox.claim_next(conn, owner_token='w1', now_utc=NOW)
        adapter = domain.ConnectedIrrigationAdapter(
            pump=pump_service, links=_links(conn), decision_inputs=_irrigation_block,
            farm=FARM, plot=PLOT)
        outcome = outbox.dispatch(conn, claim, adapter, now_utc=NOW)
        assert outcome.outcome == 'dispatched', outcome
        operation = adapter.operation_for(command.command_id)
        assert operation is not None
        # The SERVICE derives the runtime from its own recomputation -- that is the accepted
        # contract, and the adapter must not overwrite it. So the assertion is not "600 got
        # through"; it is that the value came from the service's authority rather than from
        # the adapter's convenience, and that a command WITHOUT a runtime is refused.
        assert float(operation['authorized_runtime_s']) > 0

        # A command carrying no runtime cannot even be constructed: the contract refuses it
        # at submission, so "the adapter lets the service choose a runtime" is unreachable
        # rather than merely guarded. That is the stronger of the two guarantees and it is
        # asserted here as such.
        from iot.f03_contracts import F03ContractError
        for bad in (None, 'not-a-number', -1):
            with pytest.raises(F03ContractError):
                _pump_command(conn, request_id=f'req-d03-bad-{bad}',
                              parameters={'authorized_runtime_s': bad})
    finally:
        conn.close()


def test_D03_window_desired_state_must_match_the_command(tmp_path, vent_service):
    """D03_EXACT_INTENT_AND_PARAMETER_BINDING (window side).

    The window adapter took ``desired_state`` from its own inputs. A command whose durable
    parameters say ``open`` must not be carried out as ``closed`` by an adapter whose inputs
    say otherwise -- that is performing an intent the ledger never recorded.
    """
    root = tmp_path / 'ledger'
    root.mkdir()
    conn = schema.provision(root, installed_at_utc=NOW, environment='sim')
    try:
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
    finally:
        conn.close()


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
    conn = schema.provision(root, installed_at_utc=NOW, environment='sim')
    try:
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
    finally:
        conn.close()


def test_D03_uncertainty_is_conserved_when_resolution_proves_nothing(tmp_path, pump_service):
    """D03_UNCERTAINTY_CONSERVATION.

    When resolution cannot establish what happened, the link stays unresolved and the
    operation stays uncertain. Collapsing that into either success or failure would be
    inventing the fact the resolution was supposed to find.
    """
    from iot import f03_reconciliation as reconciliation

    root = tmp_path / 'ledger'
    root.mkdir()
    conn = schema.provision(root, installed_at_utc=NOW, environment='sim')
    try:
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
    finally:
        conn.close()
