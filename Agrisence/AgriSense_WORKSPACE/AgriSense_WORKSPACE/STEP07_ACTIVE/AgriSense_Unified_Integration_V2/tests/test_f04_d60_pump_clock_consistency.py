"""D60-B causal discriminator for pump clock consistency in iot.f04_domain_reconciliation.

Decision F05_D60_PUMP_CLOCK_CONSISTENCY_01:
- Proves premature timeout on old blob 832610c4e2495e368f24e41a3db3bc23129086c9 when
  trusted application scenario clock (2026-12-11T12:00:00Z) diverges from host wall clock.
- Verifies that forwarding authoritative application `now` fixes premature expiry while
  preserving genuine timeout fail-closed behavior, refusing device timestamps as clock
  authority, and conserving accounting and replay idempotency.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
import time

import rfc8785

import f04_lifecycle_support as L
from f04_test_support import NODE, record_f03_authority
from iot import f03_domain
from iot.f01_contracts import PROTOCOL_VERSION_V3
from iot.f04_domain_reconciliation import (
    DomainReconciliationCoordinator,
    domains_for,
    pump_domain,
    reconcile_pump,
)
from iot.f04_principal import BROKER_ENVIRONMENT as BROKER_ENV
from iot.f02_b23_executor import SimulationExecutor
from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation
from test_f04_pump_connected import _fresh_tank, _prepare
from test_f04_pump_lifecycle import _submission

FARM, PLOT = 'farm-1', 'plot-1'


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')


def _pump_result_body(*, command, sha: str, observed_at: str, reported_state: str = 'running'):
    return {
        'command_id': command.command_id,
        'command_sha256': sha,
        'resource_type': 'pump',
        'resource_key': command.resource_key,
        'outcome': 'completed',
        'observed_at': observed_at,
        'result_kind': 'pump_run',
        'evidence': {
            'source': 'dev-1',
            'quality': 'ok',
            'reported_state': reported_state,
            'evidence_timestamp': observed_at,
            'provenance': 'synthetic_fixture',
            'synthetic': True,
        },
    }


def _setup_world(trusted_broker_world, tmp_path, *, t0: datetime, clock_box: list[datetime]):
    import iot.f04_broker_verifier as BV
    run = trusted_broker_world['run']
    clock = lambda: clock_box[0]
    verifier = L.verifier_for(run, clock, device_id='dev-1')
    BV.install(verifier)
    transport = L.transport(run, clock, verifier, client_id='d60-clk-gw')
    transport.connect()
    transport.subscribe(L.TRUSTED + '#', qos=1)
    dev = L.client_connect(
        run,
        device_cert=run.device_certs['d1'],
        device_key=run.device_keys['d1'],
        client_id='d60-clk-dev',
    )
    dev.loop_start()
    root = L.provision(tmp_path, name='d60-f02')
    L.open_session(root)
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=4)
    executor.__enter__()
    ledger = L.admitted_ledger(tmp_path, name='d60-clock')
    record_f03_authority(
        ledger,
        device_id='dev-1',
        effective_at_utc=_iso(t0 - timedelta(minutes=5)),
    )
    service = PumpSimulation(GreenhouseStore(tmp_path / 'pump.sqlite'))
    bindings = domains_for(pump_domain(service=service, farm=FARM, plot=PLOT, water_source=_fresh_tank))
    gateway = L.integrated_gateway(
        executor=executor, environment=BROKER_ENV, transport=transport,
        clock=clock, ledger_conn=ledger, backend_root=None,
        enforce_preflight=False, domain_domains=bindings,
    )
    return transport, dev, executor, ledger, service, bindings, gateway


def _issue_and_send(gateway, ledger, service, *, request_id: str, t0: datetime):
    prep = _prepare(ledger, service, request_id, now=_iso(t0))
    issued = gateway.issue_command(
        submission=_submission(
            prep, request_id=request_id,
            expires_at=_iso(t0 + timedelta(minutes=10)),
        ),
    )
    claim = gateway.claim_next(owner_token='d60-owner')
    assert claim is not None
    outcome = gateway.dispatch_claimed(claim, owner_token='d60-owner')
    assert outcome['outcome'] == 'dispatched', outcome
    sha = ledger.execute(
        'SELECT wire_sha256 FROM f03_command_ledger WHERE command_id=?',
        (issued.command.command_id,),
    ).fetchone()[0]
    return issued.command, sha, prep['operation_id']


def _publish_and_admit(gateway, transport, dev, *, command, sha: str, kind: str,
                       event_id: str, seq: int, body: dict, sent_at: str):
    content = {
        'protocol_version': PROTOCOL_VERSION_V3,
        'mode': 'simulation',
        'environment': BROKER_ENV,
        'node_id': NODE,
        'boot_id': 'b1',
        'direction': 'up',
        'stream': kind,
        'sequence': seq,
        'event_id': event_id,
        'kind': kind,
        'binding_revision': 1,
        'sent_at': sent_at,
        'body': {'command_id': command.command_id, 'command_sha256': sha, **body},
    }
    wrapper = {
        'session_id': 's1',
        'content': content,
        'sha256': hashlib.sha256(rfc8785.dumps(content)).hexdigest(),
    }
    raw = json.dumps(wrapper, separators=(',', ':')).encode('utf-8')
    time.sleep(0.15)
    dev.publish(f'agrisense/up/{NODE}', payload=raw, qos=1)
    delivery = None
    for _ in range(25):
        delivery = transport.receive(timeout_s=0.2)
        if delivery is not None:
            break
    assert delivery is not None, f'broker did not deliver {kind}'
    return gateway.admit_receipt(delivery, source_id=NODE)


def test_D60_clock_divergence_valid_pump_not_prematurely_expired(trusted_broker_world, tmp_path):
    """On a past daytime clock (2026-12-11T12:00:00Z), valid pump ops within 300s must NOT fail."""
    t0 = datetime(2026, 12, 11, 12, 0, 0, tzinfo=timezone.utc)
    clock_box = [t0]
    transport, dev, executor, ledger, service, bindings, gateway = _setup_world(
        trusted_broker_world, tmp_path, t0=t0, clock_box=clock_box)
    try:
        cmd, sha, op_id = _issue_and_send(
            gateway, ledger, service, request_id='req-d60-div-1', t0=t0)

        t_ack = t0 + timedelta(seconds=10)
        clock_box[0] = t_ack
        res_ack = _publish_and_admit(
            gateway, transport, dev, command=cmd, sha=sha, kind='ack',
            event_id='evt-d60-ack-1', seq=1,
            body={'status': 'received'},
            sent_at=_iso(t_ack),
        )
        assert res_ack.get('domain_status') == 'command_created', res_ack

        t_res = t0 + timedelta(seconds=20)
        clock_box[0] = t_res
        res_run = _publish_and_admit(
            gateway, transport, dev, command=cmd, sha=sha, kind='result',
            event_id='evt-d60-res-1', seq=2,
            body=_pump_result_body(command=cmd, sha=sha, observed_at=_iso(t_res)),
            sent_at=_iso(t_res),
        )
        assert res_run.get('domain_status') == 'simulated_running', res_run
        assert service.get(op_id, now=t_res)['status'] == 'simulated_running'
    finally:
        dev.loop_stop()
        dev.disconnect()
        transport.close()
        executor.__exit__(None, None, None)


def test_D60_genuinely_expired_pump_still_fails_closed(trusted_broker_world, tmp_path):
    """Advancing the trusted application clock past 300s MUST still trigger lazy timeout fail-closed."""
    t0 = datetime(2026, 12, 11, 12, 0, 0, tzinfo=timezone.utc)
    clock_box = [t0]
    transport, dev, executor, ledger, service, bindings, gateway = _setup_world(
        trusted_broker_world, tmp_path, t0=t0, clock_box=clock_box)
    try:
        cmd, sha, op_id = _issue_and_send(
            gateway, ledger, service, request_id='req-d60-exp-1', t0=t0)

        t_expired = t0 + timedelta(seconds=305)
        clock_box[0] = t_expired
        res_ack = _publish_and_admit(
            gateway, transport, dev, command=cmd, sha=sha, kind='ack',
            event_id='evt-d60-exp-ack', seq=1,
            body={'status': 'received'},
            sent_at=_iso(t_expired),
        )
        assert res_ack.get('domain_status') == 'failed', res_ack
        op = service.get(op_id, now=t_expired)
        assert op['status'] == 'failed'
        assert any(str(ev.get('event_id', '')).startswith('timeout:') for ev in op['events']), op['events']
    finally:
        dev.loop_stop()
        dev.disconnect()
        transport.close()
        executor.__exit__(None, None, None)


def test_D60_device_timestamp_not_clock_authority(trusted_broker_world, tmp_path):
    """Device-supplied observed_at (+24h) must NOT become authority for application clock selection."""
    t0 = datetime(2026, 12, 11, 12, 0, 0, tzinfo=timezone.utc)
    clock_box = [t0]
    transport, dev, executor, ledger, service, bindings, gateway = _setup_world(
        trusted_broker_world, tmp_path, t0=t0, clock_box=clock_box)
    try:
        cmd, sha, op_id = _issue_and_send(
            gateway, ledger, service, request_id='req-d60-dev-1', t0=t0)

        t_app = t0 + timedelta(seconds=10)
        t_device_future = t0 + timedelta(hours=24)
        clock_box[0] = t_app
        res_ack = _publish_and_admit(
            gateway, transport, dev, command=cmd, sha=sha, kind='ack',
            event_id='evt-d60-dev-ack', seq=1,
            body={'status': 'received'},
            sent_at=_iso(t_device_future),
        )
        # Application clock is t0 + 10s (NOT device sent_at t0 + 24h), so operation must NOT expire.
        assert res_ack.get('domain_status') == 'command_created', res_ack
        assert service.get(op_id, now=t_app)['status'] == 'command_created'
    finally:
        dev.loop_stop()
        dev.disconnect()
        transport.close()
        executor.__exit__(None, None, None)


def test_D60_pump_accounting_and_replay_conservation_under_clock_fix(trusted_broker_world, tmp_path):
    """Confirm exact accounting (140/1) and replay idempotency under divergent past scenario clock."""
    t0 = datetime(2026, 12, 11, 12, 0, 0, tzinfo=timezone.utc)
    clock_box = [t0]
    transport, dev, executor, ledger, service, bindings, gateway = _setup_world(
        trusted_broker_world, tmp_path, t0=t0, clock_box=clock_box)
    try:
        cmd_run, sha_run, op_id = _issue_and_send(
            gateway, ledger, service, request_id='req-d60-acct-run', t0=t0)

        t_run = t0 + timedelta(seconds=15)
        clock_box[0] = t_run
        res_run = _publish_and_admit(
            gateway, transport, dev, command=cmd_run, sha=sha_run, kind='result',
            event_id='evt-d60-acct-run', seq=1,
            body=_pump_result_body(command=cmd_run, sha=sha_run, observed_at=_iso(t_run)),
            sent_at=_iso(t_run),
        )
        assert res_run.get('domain_status') == 'simulated_running', res_run

        reconciler = DomainReconciliationCoordinator(ledger_conn=ledger, domains=bindings, clock=lambda: clock_box[0])
        replay_run = reconciler.reconcile_on_receipt(cmd_run, kind='result', outcome='completed', observed_at=_iso(t_run))
        assert replay_run['domain_advanced'] is False
        assert replay_run['status'] == 'simulated_running'

        t_done = t0 + timedelta(seconds=35)
        clock_box[0] = t_done
        pump_binding = {
            **bindings['pump'],
            'sent_at': _iso(t0),
            'delivered_ml': 140.0,
            'flow_ml_per_min': 420.0,
            'execution_duration_s': 20.0,
            'reported_quality': 'ok',
            'provenance': 'synthetic_fixture',
            'synthetic': True,
        }
        done = reconcile_pump(
            link=f03_domain.DomainLinkStore(ledger).get(cmd_run.command_id),
            kind='result', outcome='completed', event_id='evt-d60-acct-done',
            binding=pump_binding, now_utc=_iso(t_done), observed_at=_iso(t_done), command=cmd_run,
        )
        assert done['status'] == 'confirmed', done
        assert done['delivered_ml'] == 140.0

        done_replay = reconcile_pump(
            link=f03_domain.DomainLinkStore(ledger).get(cmd_run.command_id),
            kind='result', outcome='completed', event_id='evt-d60-acct-done-replay',
            binding=pump_binding, now_utc=_iso(t_done), observed_at=_iso(t_done), command=cmd_run,
        )
        assert done_replay['domain_advanced'] is False
        assert done_replay['status'] == 'confirmed'
        op = service.get(op_id, now=t_done)
        assert op['status'] == 'confirmed'
        assert op['delivered_ml'] == 140.0
        assert len([e for e in op['events'] if e.get('event_type') == 'confirm']) == 1
    finally:
        dev.loop_stop()
        dev.disconnect()
        transport.close()
        executor.__exit__(None, None, None)
