"""Focused SC02 and SC05 boundary controls; connected proofs remain separate."""
from types import SimpleNamespace

import pytest

import f04_lifecycle_support as L
from iot.f03_contracts import OperationIdentity
from iot.f04_gateway import _require_operation_version
from iot import f04_runtime as runtime


def test_sc02_rejects_missing_and_invalid_versions():
    assert _require_operation_version(OperationIdentity('op', 2)) == 2
    for value in (None, 0, -1, True, '2'):
        with pytest.raises(ValueError):
            _require_operation_version(SimpleNamespace(operation_version=value))
    with pytest.raises(ValueError):
        _require_operation_version(None)


def test_sc02_version_two_is_preserved_through_issuance(tmp_path):
    from datetime import datetime, timedelta, timezone
    from test_f04_pump_lifecycle import _submission
    ledger = L.admitted_ledger(tmp_path, name='sc02-ledger')
    L.record_f03_authority(ledger, device_id='dev-1')
    class Transport:
        def receive(self, timeout_s):
            return None
        def close(self):
            pass
        class _config:
            trusted_prefix = L.TRUSTED
            require_trusted_forwarding = True
    now = datetime.now(timezone.utc)
    gateway = L.integrated_gateway(executor=None, environment=L.BROKER_ENV,
        transport=Transport(), clock=lambda: now, ledger_conn=ledger,
        backend_root=None, enforce_preflight=False)
    submission = _submission({'operation_id': 'op-sc02', 'operation_version': 2,
                              'authorized_runtime_s': 30}, request_id='sc02',
                             expires_at=(now + timedelta(hours=1)).isoformat().replace('+00:00', 'Z'))
    issued = gateway.issue_command(submission=submission)
    assert issued.command.operation_version == 2
    import json
    row = ledger.execute('SELECT wire_payload FROM f03_command_ledger WHERE command_id=?',
                         (issued.command.command_id,)).fetchone()
    content = json.loads(bytes(row[0]))
    assert content['body']['operation_version'] == 2


def test_sc05_direction_gate_precedes_even_a_misconfigured_receipt_router(monkeypatch):
    # Simulate a future accidental widening of the router. The independent transport
    # allowlist must still block command before any gateway boundary is called.
    monkeypatch.setattr(runtime, '_RECEIPT_KINDS', runtime._RECEIPT_KINDS | {'command'})
    calls = []
    obj = object.__new__(runtime.ContinuousRuntime)
    obj._counters = runtime.RuntimeCounters()
    obj._gateway = SimpleNamespace(admit_receipt=lambda *a, **kw: calls.append(a))
    records = []
    obj._record = lambda *a, **kw: records.append(kw)
    obj._route_delivery(index=0, delivery=SimpleNamespace(delivery_kind='command'))
    assert not calls
    assert obj._counters.ingress_refused == 1
    assert records[-1]['reason'] == 'unsupported_delivery_kind'


def test_sc02_version_two_command_is_observed_by_device_through_broker(trusted_broker_world, tmp_path):
    """The real device-side F01 validator observes the issued version, not v1."""
    from datetime import timedelta
    import time
    from iot import f01_contracts as F01
    from test_f04_pump_lifecycle import _submission
    from f04_test_support import NODE
    import iot.f04_broker_verifier as BV

    run = trusted_broker_world['run']
    clock = L.clock_at_live()
    verifier = L.verifier_for(run, clock)
    BV.install(verifier)
    ledger = L.admitted_ledger(tmp_path, name='sc02-broker-ledger')
    L.record_f03_authority(ledger, device_id='dev-1')
    transport = L.transport(run, clock, verifier, client_id='sc02-version2-gateway')
    device = L.client_connect(run, device_cert=run.device_certs['d1'],
                              device_key=run.device_keys['d1'], client_id='sc02-version2-device')
    received = []
    device.on_message = lambda _c, _u, msg: received.append(bytes(msg.payload))
    device.subscribe(f'agrisense/down/{NODE}', qos=1)
    try:
        gateway = L.integrated_gateway(executor=None, environment=L.BROKER_ENV,
                    transport=transport, clock=clock, ledger_conn=ledger,
                    backend_root=None, enforce_preflight=False)
        submission = _submission({'operation_id': 'op-sc02-broker', 'operation_version': 2,
                                  'authorized_runtime_s': 30}, request_id='sc02-broker',
                                 expires_at=(clock() + timedelta(hours=1)).isoformat().replace('+00:00', 'Z'))
        issued = gateway.issue_command(submission=submission)
        transport.connect()
        time.sleep(0.4)
        claim = gateway.claim_next(owner_token='sc02-broker-owner')
        assert claim and claim.command.command_id == issued.command.command_id
        assert gateway.dispatch_claimed(claim, owner_token='sc02-broker-owner')['outcome'] == 'dispatched'
        deadline = time.monotonic() + 5
        while not received and time.monotonic() < deadline:
            device.loop(timeout=0.05)
        assert received, 'no command delivered to device'
        message = F01.validate_message(received[0],
            expected_deployment=F01.Deployment('simulation', L.BROKER_ENV),
            expected_protocol_version=F01.PROTOCOL_VERSION_V3)
        assert message.kind == 'command'
        assert message.body.command_id == issued.command.command_id
        assert message.body.operation_id == 'op-sc02-broker'
        assert message.body.operation_version == issued.command.operation_version == 2
    finally:
        device.disconnect()
        transport.close()
