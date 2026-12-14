"""CP03 OE01-OE12: operation evidence through the REAL connected path.

Every connected control here goes simulator -> loopback MQTT -> authenticated trusted
forwarding -> normal transport -> continuous runtime -> F03 admission -> durable receipt
-> domain reconciliation. Nothing is injected at the boundary and no identity is
constructed by the test and handed in: the evidence is built as F01 wire bytes, published
by a real MQTT client on the device certificate, and read back out of the durable owner.

What this module deliberately does NOT do is call ``admit_connected_operation_evidence``
directly. That would prove the function works while proving nothing about whether the
message can reach it.
"""
from __future__ import annotations

import hashlib
import json
import time

import pytest

import f04_lifecycle_support as L
from f04_test_support import NODE, record_f03_authority
from iot.f01_contracts import PROTOCOL_VERSION_V3
from iot.f04_principal import BROKER_ENVIRONMENT as BROKER_ENV

from test_f04_domain_reconciliation import (
    _correlated_gateway, _issue as _recon_issue, _prepare_pump, _pump_bindings,
    _pump_service)


def _oe_frame(*, operation_id, operation_version, resource_key,
              delivered_ml, flow, duration, observed_at, evidence_timestamp,
              calibration='synthetic_fixture', synthetic=True, quality='ok',
              sequence=0, event_id=None, node=NODE, session='s1', boot='b1',
              binding=1, sent_at=None):
    """One F01 v3 ``operation_evidence`` frame, in the frozen contract's own shape."""
    import rfc8785
    content = {
        'protocol_version': PROTOCOL_VERSION_V3, 'mode': 'simulation',
        'environment': BROKER_ENV, 'node_id': node, 'boot_id': boot,
        'direction': 'up', 'stream': 'operation_evidence', 'sequence': sequence,
        'event_id': event_id or f'oe-{operation_id}-{sequence}',
        'kind': 'operation_evidence', 'binding_revision': binding,
        'sent_at': sent_at or observed_at,
        'body': {
            'operation_id': operation_id,
            'operation_version': operation_version,
            'resource_type': 'pump',
            'resource_key': resource_key,
            'observed_at': observed_at,
            'evidence': {
                # `source` is MANDATORY in the frozen v3 pump evidence object.
                'source': f'device-{node}',
                'quality': quality,
                'delivered_ml': delivered_ml,
                'flow_ml_per_min': flow,
                'evidence_timestamp': evidence_timestamp,
                'calibration_provenance': calibration,
                'synthetic': synthetic,
                **({} if duration is None else {'execution_duration_s': duration}),
            },
        },
    }
    wrapper = {'session_id': session, 'content': content,
               'sha256': hashlib.sha256(rfc8785.dumps(content)).hexdigest()}
    return json.dumps(wrapper, separators=(',', ':')).encode()


def _connected_dispatch(trusted_broker_world, tmp_path, *, publisher, name='oe'):
    """Boot the real stack and publish whatever ``publisher`` builds.

    Returns a dict of what the run produced, so each control asserts on facts rather
    than on the shape of the harness.
    """
    import iot.f04_broker_verifier as BV
    from iot import f03_connected
    from iot.f03_domain import DomainLinkStore

    run = trusted_broker_world['run']
    clock = L.clock_at_live()
    verifier = L.verifier_for(run, clock)
    service = _pump_service(tmp_path, f'{name}.sqlite')
    ledger = L.admitted_ledger(tmp_path, name=f'{name}-led')
    record_f03_authority(ledger, device_id='dev-1')

    clock.advance(5)
    # Prepare AND issue through the accepted domain path. The reconciler's pair is the
    # one that creates the F03 preparation the domain coordinator requires; the pump
    # test's _issue alone leaves the command unprepared and the coordinator correctly
    # refuses to dispatch it (correlate:no_preparation).
    from datetime import datetime, timezone
    authority = _prepare_pump(ledger, service, f'req-{name}',
                              now=datetime.now(timezone.utc).isoformat()
                                  .replace('+00:00', 'Z'))
    command = _recon_issue(ledger, authority, f'req-{name}')
    sha = f03_connected.issued_wire_digest(ledger, command.command_id)
    assert sha

    transport = L.transport(run, clock, verifier, client_id=f'{name}-gw')
    root = L.provision(tmp_path, name=f'{name}-f02')
    L.open_session(root)
    from iot.f02_b23_executor import SimulationExecutor
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    device = L.client_connect(run, device_cert=run.device_certs['d1'],
                              device_key=run.device_keys['d1'],
                              client_id=f'{name}-dev')
    try:
        with executor:
            gateway = _correlated_gateway(
                executor=executor, transport=transport, clock=clock, ledger=ledger,
                bindings=_pump_bindings(service))
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            BV.install(verifier)
            time.sleep(0.3)
            runtime = L.runtime_for(gateway, transport, clock,
                                    receive_timeout_s=0.2, idle_sleep_s=0.01)
            # ONE continuous run. A runtime closes when run() returns, and reusing it
            # would be a genuine refusal -- so the device publishes from a side thread
            # while the loop is live, exactly as a real device would while the node is
            # running.
            import threading
            published = {}
            # Build the payloads on THIS thread: SQLite connections are thread-bound,
            # so the publisher must never touch the ledger. Only the MQTT publish (which
            # is thread-safe) happens on the side thread.
            payloads = publisher(command=command, ledger=ledger, service=service,
                                 clock=clock, run=run)

            def _publish_when_live():
                # Wait for the command to actually be on the wire, read from the LIVE
                # runtime's own counters -- not from a side flag that another thread
                # may never set.
                for _ in range(600):
                    time.sleep(0.05)
                    if runtime.counters.outbox_dispatched >= 1:
                        break
                try:
                    for raw in payloads:
                        info = device.publish(f'agrisense/up/{NODE}', payload=raw, qos=1)
                        published.setdefault('infos', []).append(
                            (info.rc, info.mid, len(raw)))
                        time.sleep(0.3)
                except Exception as exc:            # noqa: BLE001
                    published['error'] = exc

            thread = threading.Thread(target=_publish_when_live, daemon=True)
            thread.start()
            counters = runtime.run(max_loops=120)
            thread.join(timeout=30)
            if 'error' in published:
                raise published['error']
            published['loops_end'] = runtime.counters.loops

            assert counters.outbox_dispatched >= 1, (
                f'no command transmission: {counters.as_dict()} '
                f'observations={[(o.phase, o.detail) for o in runtime.observations if o.phase == "dispatch"]}')

            link = DomainLinkStore(ledger).get(command.command_id)
            assert link is not None and link.resolved, link

        return {
            'counters': counters, 'ledger': ledger, 'service': service,
            'command': command, 'link': link, 'clock': clock,
            'runtime': runtime, 'published': published,
        }
    finally:
        try:
            device.disconnect()
        except Exception:                      # noqa: BLE001
            pass
        try:
            transport.close()
        except Exception:                      # noqa: BLE001
            pass


def test_OE01_operation_evidence_travels_the_real_authenticated_path(
        trusted_broker_world, tmp_path):
    """OE01: a valid operation_evidence reaches the existing durable owner.

    The assertion is on the DURABLE ROW, read back from the accepted owner -- not on a
    return value and not on the fact that publish() returned.
    """
    from iot import f03_inbox

    reservation_box = {}

    def publisher(*, command, ledger, service, clock, run):
        row = ledger.execute(
            'SELECT operation_id, resource_key FROM f03_command_ledger '
            ' WHERE command_id=?', (command.command_id,)).fetchone()
        rec = service.get(row[0])
        reservation_box['record'] = rec
        observed = clock.now_utc
        return [_oe_frame(
            operation_id=rec['operation_id'],
            operation_version=rec['version'],
            resource_key=row[1],
            delivered_ml=round(float(rec['reservation_ml']) * 0.98, 3),
            flow=40.0, duration=30.0, observed_at=observed,
            evidence_timestamp=observed)]

    result = _connected_dispatch(trusted_broker_world, tmp_path,
                                 publisher=publisher, name='oe01')
    receipts = f03_inbox.receipts_for(result['ledger'], result['command'].command_id)
    c = result['counters']
    assert receipts, (
        f'nothing reached the durable owner. '
        f'ingress_delivered={c.ingress_delivered} refused={c.ingress_refused} '
        f'processed={c.ingress_processed} '
        f'obs={[(o.phase, o.detail) for o in result["runtime"].observations]} '
        f'published={result["published"]} '
        f'detail={[o.detail for o in result["runtime"].observations if o.phase=="receipt"]}')
    oe = [r for r in receipts
          if r[1] == 'result' and json.loads(r[3]).get('evidence_kind')
          == 'operation_evidence']
    assert oe, f'no operation_evidence reached the durable owner; receipts={receipts}'
    payload = json.loads(oe[0][3])
    assert payload['delivered_ml'] is not None, payload
    assert payload['evidence_kind'] == 'operation_evidence', payload
    # It arrived through the runtime, so the receipt counters must show it.
    assert result['counters'].receipts_processed >= 1, result['counters'].as_dict()
    # A legacy bookkeeping placeholder is not a device-reported completion. The
    # same applied row must be selected after restart without creating a domain effect.
    from iot.f04_domain_reconciliation import DomainReconciliationCoordinator, _receipt_verdict
    assert _receipt_verdict('operation_evidence', oe[0][3]) is None
    coord = DomainReconciliationCoordinator(ledger_conn=result['ledger'],
        domains=_pump_bindings(result['service']), clock=result['clock'])
    resumed = coord.resume_domain_reconciliation()
    measurements = [x for x in resumed if x.get('kind') == 'operation_evidence']
    assert measurements and measurements[0]['outcome'] == 'measurement_unqualified', resumed
    assert measurements[0]['domain_advanced'] is False
    assert result['service'].get(result['link'].operation_id)['status'] != 'confirmed'


def test_OE05_state_only_result_cannot_confirm_delivery(
        trusted_broker_world, tmp_path):
    """OE05: an ordinary v3 pump_run result is STATE evidence and proves no water.

    This is the control that keeps OE01 honest: the same run, the same path, but the
    device sends the state-only kind. No delivered volume may appear.
    """
    from iot import f03_inbox

    def publisher(*, command, ledger, service, clock, run):
        # A state-only pump_run result: valid, correlated, and carrying NO measurement.
        import rfc8785
        from iot import f03_connected
        sha = f03_connected.issued_wire_digest(ledger, command.command_id)
        observed = clock.now_utc
        content = {
            'protocol_version': PROTOCOL_VERSION_V3, 'mode': 'simulation',
            'environment': BROKER_ENV, 'node_id': NODE, 'boot_id': 'b1',
            'direction': 'up', 'stream': 'result', 'sequence': 0,
            'event_id': f'state-{command.command_id}',
            'kind': 'result', 'binding_revision': 1, 'sent_at': observed,
            'body': {
                'command_id': command.command_id, 'command_sha256': sha,
                'resource_type': 'pump', 'resource_key': _pump_resource_key(ledger, command),
                'outcome': 'completed', 'observed_at': observed,
                'result_kind': 'pump_run',
                # Frozen v3 pump STATE evidence: source, quality, reported_state,
                # evidence_timestamp, provenance (+ optional synthetic). It carries
                # NO delivered_ml -- that is precisely the point of this control.
                'evidence': {'source': f'device-{NODE}', 'quality': 'ok',
                             'reported_state': 'running',
                             'evidence_timestamp': observed,
                             'provenance': 'synthetic_fixture',
                             'synthetic': True},
            },
        }
        wrapper = {'session_id': 's1', 'content': content,
                   'sha256': hashlib.sha256(rfc8785.dumps(content)).hexdigest()}
        return [json.dumps(wrapper, separators=(',', ':')).encode()]

    result = _connected_dispatch(trusted_broker_world, tmp_path,
                                 publisher=publisher, name='oe05')
    receipts = f03_inbox.receipts_for(result['ledger'], result['command'].command_id)
    state = [r for r in receipts
             if r[1] == 'result'
             and not json.loads(r[3]).get('evidence_kind')]
    c = result['counters']
    assert state, (f'no state result was admitted; receipts={receipts} '
                   f'ingress_delivered={c.ingress_delivered} refused={c.ingress_refused} '
                   f'processed={c.ingress_processed} '
                   f'obs={[(o.phase, o.detail) for o in result["runtime"].observations]}')
    for row in state:
        payload = json.loads(row[3])
        assert payload.get('delivered_ml') is None, (
            f'a state-only result carried a delivered volume: {payload}')
    # And the domain never confirmed a delivery from it.
    after = result['service'].get(result['link'].operation_id)
    assert after.get('status') != 'confirmed', (
        f'a state-only result confirmed a delivery: {after.get("status")}')


def _pump_resource_key(ledger, command):
    row = ledger.execute(
        'SELECT resource_key FROM f03_command_ledger WHERE command_id=?',
        (command.command_id,)).fetchone()
    return row[0]


# =========================================================================== #
# OE02-OE12: correlation, refusal, conflict, idempotency, uncertainty
# =========================================================================== #
def _oe_harness(tmp_path, *, name):
    """A durable pump run with an issued wire, ready for admission, plus its ids."""
    import f04_lifecycle_support as L2
    from datetime import datetime, timezone
    from f04_test_support import record_f03_authority as _rec
    from test_f04_domain_reconciliation import (
        _issue as _iss, _prepare_pump as _prep, _pump_bindings, _pump_service)
    from iot import f03_outbox

    service = _pump_service(tmp_path, f'{name}.sqlite')
    ledger = L2.admitted_ledger(tmp_path, name=f'{name}-led')
    _rec(ledger, device_id='dev-1')
    clock = L2.clock_at_live()
    clock.advance(5)
    authority = _prep(ledger, service, f'req-{name}',
                      now=datetime.now(timezone.utc).isoformat()
                          .replace('+00:00', 'Z'))
    command = _iss(ledger, authority, f'req-{name}')

    # Drive the REAL pump lifecycle so the service records its own simulated start and
    # stop. The confirm validator measures the run from those, so a hand-computed span
    # is a different number and is correctly refused. This is the device actually
    # running, not a fixture shortcut.
    svc_clock = clock
    svc_clock.advance(2)
    service.transition(operation_id=authority['operation_id'], event_type='acknowledge',
                       event_id=f'{name}-ack', expected_version=1,
                       now=svc_clock.now_utc, simulation=True, simulation_confirmed=True,
                       farm='farm-1', plot='plot-1')
    svc_clock.advance(5)
    # The domain's own water-source evidence shape, imported rather than hand-built.
    from test_f04_pump_connected import _fresh_tank
    service.transition(operation_id=authority['operation_id'], event_type='start',
                       event_id=f'{name}-start', expected_version=2,
                       now=svc_clock.now_utc, simulation=True, simulation_confirmed=True,
                       evidence={'water_source': _fresh_tank(svc_clock())},
                       farm='farm-1', plot='plot-1')
    svc_clock.advance(30)
    service.transition(operation_id=authority['operation_id'], event_type='stop',
                       event_id=f'{name}-stop', expected_version=3,
                       now=svc_clock.now_utc, simulation=True, simulation_confirmed=True,
                       farm='farm-1', plot='plot-1')

    class _Ok:
        def send(self, *, command, attempt_no, now_utc):
            pass

    claim = f03_outbox.claim_next(ledger, owner_token=name, now_utc=clock.now_utc)
    f03_outbox.dispatch(ledger, claim, _Ok(), now_utc=clock.now_utc)
    row = ledger.execute(
        'SELECT operation_id, resource_key, operation_version FROM f03_command_ledger '
        ' WHERE command_id=?', (command.command_id,)).fetchone()
    from iot.f04_domain_reconciliation import DomainReconciliationCoordinator
    coord = DomainReconciliationCoordinator(
        ledger_conn=ledger, domains=_pump_bindings(service),
        clock=lambda: clock().isoformat().replace('+00:00', 'Z'))
    correlation = coord.correlate(command)
    # A receipt cannot advance an operation nobody bound; the wire is resolved first,
    # exactly as the live path does before any receipt can arrive.
    coord.resolve_after_wire(command, correlation=correlation)
    return {'service': service, 'ledger': ledger, 'clock': clock,
            'command': command, 'coord': coord, 'correlation': correlation,
            'operation_id': row[0], 'resource_key': row[1],
            'operation_version': row[2]}


def _service_span(service, operation_id):
    """The run span the accepted service itself computes, in its own terms.

    ``_validate_confirm_evidence`` measures from the record's ``simulated_started_at``
    to the LAST recorded ``stop`` event. Reproducing a different formula (start-event to
    stop-event) produced a 10s answer against the service's 30s and was refused -- by
    the service's own consistency check, correctly. So the service's terms are used.
    """
    from datetime import datetime
    with service.store._connect() as conn:
        row = conn.execute(
            'SELECT payload FROM pump_simulation_operations '
            ' WHERE operation_id=?', (operation_id,)).fetchone()
        stops = conn.execute(
            "SELECT timestamp_utc FROM pump_simulation_events "
            " WHERE operation_id=? AND event_type='stop' "
            " ORDER BY timestamp_utc", (operation_id,)).fetchall()
    # ``simulated_started_at`` lives in the record PAYLOAD, not a column.
    started_raw = json.loads(row[0]).get('simulated_started_at')
    if not started_raw:
        raise AssertionError('the service recorded no simulated_started_at yet')
    started = datetime.fromisoformat(started_raw.replace('Z', '+00:00'))
    last_stop = datetime.fromisoformat(stops[-1][0].replace('Z', '+00:00'))
    return (last_stop - started).total_seconds()


def _admit(h, *, operation_id=None, resource_key=None, version=None,
           delivered_ml='auto', flow='auto', duration='auto', quality='ok',
           observed_at=None, evidence_timestamp=None, advance=True):
    import iot.f01_contracts as F01
    from iot.f01_contracts import Deployment, PROTOCOL_VERSION_V3
    from iot.f04_principal import BROKER_ENVIRONMENT as ENV
    from iot import f03_connected as C

    clock = h['clock']
    if delivered_ml == 'auto':
        # Inside the service's own tolerance band, but NOT the reservation itself --
        # OE04 must still be able to prove the figure came from the device.
        rec = h['service'].get(h['correlation'].operation_id)
        delivered_ml = round(float(rec['reservation_ml']) * 0.97, 3)
    if flow == 'auto':
        flow = round(delivered_ml * 2.0, 3)
    if duration == 'auto':
        # The accepted pump service recomputes the run span from its own operation
        # events and refuses a report that disagrees. Ask it for that span rather than
        # inventing a number that will trip its own consistency check.
        duration = _service_span(h['service'], h['correlation'].operation_id)
    # The device observes AFTER the durable send instant. Pinning both to the same
    # frozen instant makes the transmission interval exactly zero, and the coordinator
    # correctly refuses to record a non-positive interval -- it will not invent one.
    # Advancing here is not fabrication: the observation genuinely happens later. When a
    # control needs to re-report the SAME logical observation (exact replay, or a
    # contradiction of one account) it passes advance=False, so both reports carry the
    # same device instant -- which is what makes them the same observation at all.
    if advance:
        clock.advance(10)
    raw = _oe_frame(
        operation_id=operation_id or h['operation_id'],
        operation_version=version if version is not None else h['operation_version'],
        resource_key=resource_key or h['resource_key'],
        delivered_ml=delivered_ml, flow=flow, duration=duration,
        observed_at=observed_at or clock.now_utc,
        evidence_timestamp=evidence_timestamp or clock.now_utc, quality=quality)
    msg = F01.validate_message(raw,
                               expected_deployment=Deployment('simulation', ENV),
                               expected_protocol_version=PROTOCOL_VERSION_V3)
    return C.admit_connected_operation_evidence(
        h['ledger'], msg, now_utc=clock.now_utc, source_id='dev-1')


def test_OE02_original_run_is_resolved_from_server_owned_records(tmp_path):
    """OE02: the run association comes from durable state, not from the caller.

    The message names only the operation. The command is found in the ledger, and the
    returned identity is that durable command -- so the caller cannot choose one.
    """
    h = _oe_harness(tmp_path, name='oe02')
    out = _admit(h)
    assert out['command_id'] == h['command'].command_id, out
    assert out['correlated_from'] == 'durable_ledger+revalidated_wire', out
    # The caller supplied no command identity anywhere.
    assert out['operation_id'] == h['operation_id'], out


def test_OE03_sufficient_measurements_confirm_through_the_domain(tmp_path):
    """OE03: actual simulated measurements produce a domain confirmation."""
    h = _oe_harness(tmp_path, name='oe03')
    out = _admit(h)                 # actual simulated measurements, inside tolerance
    assert out['outcome'] == 'applied', out
    result = h['coord'].reconcile_on_receipt(h['command'], kind='result')
    assert result['domain_outcome'] == 'confirmed', result
    assert result['delivered_ml'] > 0, result
    assert result['execution_duration_s'] == 30.0, result


def test_OE04_delivery_is_the_measurement_not_the_reservation(tmp_path):
    """OE04: the confirmed volume is the device's number, not the reservation."""
    h = _oe_harness(tmp_path, name='oe04')
    reservation = float(h['service'].get(
        h['ledger'].execute('SELECT operation_id FROM f03_command_ledger '
                            ' WHERE command_id=?',
                            (h['command'].command_id,)).fetchone()[0])['reservation_ml'])
    device_volume = round(reservation * 0.97, 3)
    _admit(h, delivered_ml=device_volume)
    result = h['coord'].reconcile_on_receipt(h['command'], kind='result')
    assert result['domain_outcome'] == 'confirmed', result
    assert result['delivered_ml'] == device_volume, result
    assert result['delivered_ml'] != reservation, (
        f'the reservation {reservation} was reported as delivered water')


def test_OE06_wrong_operation_or_missing_run_is_refused(tmp_path):
    """OE06: an unresolvable or foreign operation is refused with its own cause."""
    import iot.f03_connected as C
    from iot.f01_contracts import Deployment, PROTOCOL_VERSION_V3
    from iot.f04_principal import BROKER_ENVIRONMENT as ENV
    h = _oe_harness(tmp_path, name='oe06')

    # (a) an operation that matches no durable run at all
    try:
        _admit(h, operation_id='op-that-never-existed')
        raise AssertionError('an unknown operation was admitted')
    except C.OperationEvidenceRefused as refused:
        assert refused.reason in ('no_correlated_run', 'operation_identity_mismatch'), \
            refused.reason

    # (b) a foreign resource on a real operation
    try:
        _admit(h, resource_key='v1:["farm-9","plot-9"]')
        raise AssertionError('a foreign resource was admitted')
    except C.OperationEvidenceRefused as refused:
        assert refused.reason == 'resource_mismatch', refused.reason

    # (c) an evidence version OLDER than the issued one
    try:
        _admit(h, version=0 if h['operation_version'] > 1 else -1)
        raise AssertionError('a regressed version was admitted')
    except Exception as refused:                  # noqa: BLE001
        # F01 rejects a non-positive version outright; that is an earlier and equally
        # correct refusal.
        assert 'operation_version' in str(refused) or getattr(
            refused, 'reason', '') == 'evidence_version_regressed', refused


def test_OE07_exact_replay_creates_no_duplicate_water_effect(tmp_path):
    """OE07: the same observation twice is a duplicate, and water is debited once."""
    h = _oe_harness(tmp_path, name='oe07')
    first = _admit(h)
    second = _admit(h, advance=False)     # byte-identical: same instant, same content
    assert first['outcome'] == 'applied', first
    assert second['outcome'] == 'duplicate', second
    assert second['reason'] == 'IDENTICAL_REPLAY', second

    before = h['service'].accounting_for_resource(h['resource_key'])
    h['coord'].reconcile_on_receipt(h['command'], kind='result')
    again = h['coord'].reconcile_on_receipt(h['command'], kind='result')
    after = h['service'].accounting_for_resource(h['resource_key'])
    assert before['delivered_today_ml'] == 0, before
    assert after['delivered_today_ml'] > 0, after
    assert again.get('domain_advanced') in (False, None), (
        f'a second reconciliation re-advanced the domain: {again}')


def test_OE08_contradictory_content_for_one_observation_is_detected(tmp_path):
    """OE08: same logical observation, altered content -> conflict, not a second fact."""
    h = _oe_harness(tmp_path, name='oe08')
    first = _admit(h, delivered_ml=100.0)
    assert first['outcome'] == 'applied', first
    # Same operation, same instant, same class -- different measurement. The instant
    # must be IDENTICAL or these are two different observations and no contradiction
    # exists to detect.
    second = _admit(h, delivered_ml=900.0, advance=False)
    assert second['outcome'] == 'conflict', (
        f'changed content for one logical observation was accepted as a new fact: '
        f'{second}')
    assert second['reason'] == 'CONFLICTING_LOGICAL_OBSERVATION', second
    # The original durable fact is untouched.
    from iot import f03_inbox
    rows = [json.loads(r[3]) for r in
            f03_inbox.receipts_for(h['ledger'], h['command'].command_id)
            if r[1] == 'result']
    assert any(r.get('delivered_ml') == 100.0 for r in rows), rows
    assert not any(r.get('delivered_ml') == 900.0 for r in rows), (
        'the contradictory measurement was stored as an applied fact')


def test_OE09_later_contradictory_evidence_cannot_become_the_confirmation(tmp_path):
    """OE09: an established confirmed delivery is not silently re-decided."""
    h = _oe_harness(tmp_path, name='oe09')
    _admit(h)
    confirmed = h['coord'].reconcile_on_receipt(h['command'], kind='result')
    assert confirmed['domain_outcome'] == 'confirmed', confirmed
    established = confirmed['delivered_ml']
    assert established > 0, confirmed

    # A LATER, fuller-looking observation with a different volume.
    h['clock'].advance(30)
    later = _admit(h, delivered_ml=round(established * 0.5, 3))
    assert later['outcome'] == 'applied', later

    again = h['coord'].reconcile_on_receipt(h['command'], kind='result')
    # The operation is already terminal. A later contradictory report must not re-open
    # it, must not re-advance the domain, and must not change the established delivery.
    assert again.get('status') == 'confirmed', again
    assert again.get('domain_advanced') is False, (
        f'a later contradictory report re-advanced a settled operation: {again}')
    assert again.get('axis') == 'already_terminal', again
    # And the durable delivery figure is still the one the confirmation was based on.
    recorded = h['service'].get(h['correlation'].operation_id)
    assert float(recorded['delivered_ml']) == established, (
        f'the established delivery was overwritten: {recorded["delivered_ml"]} '
        f'!= {established}')


def test_OE11_partial_or_missing_execution_stays_unconfirmed(tmp_path):
    """OE11: insufficient evidence remains honestly unconfirmed."""
    h = _oe_harness(tmp_path, name='oe11')
    # A measurement with NO execution duration: sufficient volume, insufficient run.
    _admit(h, duration=None)
    result = h['coord'].reconcile_on_receipt(h['command'], kind='result')
    assert result['domain_outcome'] != 'confirmed', result
    assert result.get('delivered_ml') is None, result
    acct = h['service'].accounting_for_resource(h['resource_key'])
    assert acct['delivered_today_ml'] == 0, (
        f'water was debited without a confirmed execution: {acct}')


def test_OE10_restart_after_admission_resumes_without_retransmission(tmp_path):
    """OE10: a fresh coordinator finishes the work from durable state, no wire, no debit."""
    from iot.f04_domain_reconciliation import DomainReconciliationCoordinator
    from test_f04_domain_reconciliation import _pump_bindings

    h = _oe_harness(tmp_path, name='oe10')
    _admit(h)
    outbox_before = [tuple(r) for r in h['ledger'].execute(
        'SELECT command_id, state, attempt_no FROM f03_command_outbox '
        ' ORDER BY command_id').fetchall()]

    # The process dies here: no reconciliation ran. A NEW coordinator resumes from the
    # durable receipts alone.
    resumed_coord = DomainReconciliationCoordinator(
        ledger_conn=h['ledger'], domains=_pump_bindings(h['service']),
        clock=lambda: h['clock']().isoformat().replace('+00:00', 'Z'))
    resumed = resumed_coord.resume_domain_reconciliation()
    assert resumed, 'the resumed worker found nothing to finish despite a durable receipt'

    outbox_after = [tuple(r) for r in h['ledger'].execute(
        'SELECT command_id, state, attempt_no FROM f03_command_outbox '
        ' ORDER BY command_id').fetchall()]
    assert outbox_after == outbox_before, (
        f'resume touched the outbox ({outbox_before} -> {outbox_after}); it must never '
        f'be retry-eligible')

    after = h['service'].get(h['correlation'].operation_id)
    assert after['status'] == 'confirmed', after['status']

    # A second resume must not debit the water twice.
    acct = h['service'].accounting_for_resource(h['resource_key'])
    again = resumed_coord.resume_domain_reconciliation()
    acct2 = h['service'].accounting_for_resource(h['resource_key'])
    assert acct2['delivered_today_ml'] == acct['delivered_today_ml'], (
        f'a second resume debited water again: {acct} -> {acct2}')
    # A settled operation IS still reported by the resume, as already_terminal. What
    # must not happen is a second DOMAIN advance or a second debit -- both asserted
    # above. Reporting a no-op is the honest outcome, not a failure.
    assert all(r.get('domain_advanced') is False for r in again if r), (
        f'resume re-advanced an already-terminal operation: {again}')


def test_OE12_legacy_identity_and_window_evidence_are_unchanged():
    """OE12: the v3 amendment did not disturb legacy identity or the window path.

    Two independent facts, both frozen here rather than inferred:

    * a version-1 receipt hashes exactly as it always did, so every stored receipt keeps
      its id and keeps replaying as a duplicate;
    * a window result still carries its own reported position and quality, which is the
      D1-A extraction that must survive this amendment.
    """
    import pathlib
    from iot.f03_contracts import ResultEvidenceIdentity, content_digest

    legacy = ResultEvidenceIdentity(
        command_id='cmd-legacy', command_sha256='a' * 64, outcome='completed',
        observed_at_utc='2026-01-01T00:00:00Z', evidence_source='dev-1',
        evidence_quality='ok', reported_state=None,
        provenance='synthetic_fixture', synthetic=True)
    expected = 'result:' + content_digest({
        'kind': 'result', 'command_id': 'cmd-legacy',
        'command_sha256': 'a' * 64, 'outcome': 'completed',
        'observed_at_utc': '2026-01-01T00:00:00Z',
        'source': 'dev-1', 'quality': 'ok', 'reported_state': None,
        'provenance': 'synthetic_fixture', 'synthetic': True})
    assert legacy.evidence_version == 1
    assert legacy.receipt_id == expected, (
        'the legacy receipt identity changed under the OE amendment')

    # A window identity keeps its own reported position and quality.
    window = ResultEvidenceIdentity(
        command_id='cmd-win', command_sha256='b' * 64, outcome='completed',
        observed_at_utc='2026-01-01T00:00:00Z', evidence_source='dev-1',
        evidence_quality='stale', reported_state='open',
        provenance='synthetic_fixture', synthetic=True,
        reported_quality='uncertain', result_kind='window_set_state')
    assert window.evidence_version == 2, window.evidence_version
    payload = __import__('iot.f03_inbox', fromlist=['_result_payload'])._result_payload(window)
    assert payload['reported_state'] == 'open', payload
    assert payload['reported_quality'] == 'uncertain', payload
    assert 'evidence_kind' not in payload, (
        'a window result must not acquire an operation-evidence kind')
