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
                'execution_duration_s': duration,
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
