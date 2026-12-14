"""CP03 SC01 - the outbound wire is the complete F01 v3 wrapper.

The defect this file closes: ``bind_issued_wire`` persists the RFC 8785
canonicalisation of the F01 **content** envelope, and ``_OutboxTransportAdapter.send``
handed exactly those bytes to ``OutboundFrame.for_command``. What went on the wire was
therefore the content alone, which no conforming F01 peer accepts -- ``validate_message``
requires the complete wrapper ``{session_id, content, sha256}``.

The published G7p_1 control tolerated either shape, so a bare-content wire passed. That
tolerance is what these controls remove: a device receives the bytes over a REAL broker
and parses them through the NORMAL F01 validator, exactly as firmware would.

Two digests are deliberately never conflated:

* ``TRANSMITTED_CONTENT_SHA256``       - F01's digest over the content envelope; the
  ledger's ``wire_sha256`` and what receipts correlate to.
* ``TRANSMITTED_WRAPPER_BYTES_SHA256`` - digest over the bytes that actually left.

They cover different preimages. Equality between them is the signature of the defect,
not a coincidence to be smoothed over.
"""
from __future__ import annotations

import hashlib
import json
import time

import pytest

import f04_lifecycle_support as L
from f04_test_support import NODE, record_f03_authority
from iot import f01_contracts as F01
from iot import f03_connected
from iot.f02_b23_executor import SimulationExecutor
from iot.f04_principal import BROKER_ENVIRONMENT as BROKER_ENV

WRAPPER_KEYS = frozenset({'session_id', 'content', 'sha256'})
CONTENT_KEYS = frozenset({
    'protocol_version', 'mode', 'environment', 'node_id', 'boot_id', 'direction',
    'stream', 'sequence', 'event_id', 'kind', 'binding_revision', 'sent_at', 'body',
})


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture()
def sc01_world(trusted_broker_world, tmp_path):
    """One issued command, dispatched over the real broker, delivered to a device."""
    from test_f04_pump_connected import _issue, _live_iso, _pump_service

    run = trusted_broker_world['run']
    clock = L.clock_at_live()
    verifier = L.verifier_for(run, clock)
    service = _pump_service(tmp_path, 'sc01.sqlite')
    ledger = L.admitted_ledger(tmp_path, name='sc01-led')
    record_f03_authority(ledger, device_id='dev-1')

    received = []
    transport = L.transport(run, clock, verifier, client_id='sc01-gw')
    root = L.provision(tmp_path, name='sc01-f02')
    L.open_session(root)
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    device = L.client_connect(run, device_cert=run.device_certs['d1'],
                              device_key=run.device_keys['d1'],
                              client_id='sc01-dev-' + NODE)
    device.on_message = lambda _c, _u, msg: received.append(bytes(msg.payload))
    device.subscribe('agrisense/down/' + NODE, qos=1)
    try:
        with executor:
            gateway = L.integrated_gateway(
                executor=executor, environment=BROKER_ENV, transport=transport,
                clock=clock, ledger_conn=ledger, backend_root=None,
                enforce_preflight=False)
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            from iot.f04_broker_verifier import install
            install(verifier)

            clock.advance(5)
            _authority, issued = _issue(ledger, service, 'req-sc01',
                                        gateway=gateway, now=_live_iso())
            command = issued.command
            runtime = L.runtime_for(gateway, transport, clock,
                                    receive_timeout_s=0.2, idle_sleep_s=0.01)
            time.sleep(0.3)
            counters = runtime.run(max_loops=30)
            deadline = time.time() + 8.0
            while not received and time.time() < deadline:
                time.sleep(0.05)
            yield {'ledger': ledger, 'command': command, 'received': received,
                   'transport': transport, 'counters': counters}
    finally:
        try:
            device.disconnect()
        except Exception:
            pass
        try:
            transport.close()
        except Exception:
            pass


def test_SC01_A_the_device_receives_a_complete_f01_v3_wrapper(sc01_world):
    """The device validates what it received through NORMAL F01. No tolerance."""
    world = sc01_world
    received = world['received']
    assert received, (
        'the device received nothing on its own down-topic; transmission is not proven '
        '(counters=%s)' % world['counters'].as_dict())

    wire = received[-1]
    parsed = json.loads(wire.decode('utf-8'))

    assert set(parsed) == WRAPPER_KEYS, (
        'the transmitted message is not an F01 wrapper; its keys were %s. CP03 '
        'transmitted the content envelope alone, which is the defect SC01 closes.'
        % sorted(parsed))
    assert set(parsed['content']) == CONTENT_KEYS, sorted(parsed['content'])

    deployment = F01.Deployment(parsed['content']['mode'],
                                parsed['content']['environment'])
    validated = F01.validate_message(
        wire, expected_deployment=deployment,
        expected_protocol_version=F01.PROTOCOL_VERSION_V3)
    assert validated.kind == 'command', validated.kind
    assert validated.protocol_version == F01.PROTOCOL_VERSION_V3

    command = world['command']
    assert validated.session_id == parsed['session_id']
    assert validated.node_id == NODE
    assert validated.body.command_id == command.command_id
    assert validated.body.operation_id == command.operation_id
    assert validated.body.operation_version == command.operation_version
    assert validated.body.resource.resource_key == command.resource_key


def test_SC01_B_bare_content_is_refused_by_the_device_validator(sc01_world):
    """The negative half: the old wire shape must be rejected, not tolerated."""
    world = sc01_world
    received = world['received']
    assert received, 'nothing was delivered'

    import rfc8785
    wrapper = json.loads(received[-1].decode('utf-8'))
    assert set(wrapper) == WRAPPER_KEYS, sorted(wrapper)
    content_only = wrapper['content']

    deployment = F01.Deployment(content_only['mode'], content_only['environment'])
    bare = rfc8785.dumps(content_only)
    with pytest.raises(F01.ContractRejected):
        F01.validate_message(bare, expected_deployment=deployment,
                             expected_protocol_version=F01.PROTOCOL_VERSION_V3)


def test_SC01_C_content_and_wrapper_digests_are_distinguished(sc01_world):
    """Two digests, two preimages; neither is reported under the other's name."""
    world = sc01_world
    ledger = world['ledger']
    command_id = world['command'].command_id
    received = world['received']
    assert received, 'nothing was delivered'

    import rfc8785
    wire = received[-1]
    wrapper = json.loads(wire.decode('utf-8'))

    issued_content_sha = f03_connected.issued_wire_digest(ledger, command_id)
    assert issued_content_sha, 'the command has no durable issued content digest'
    assert _sha256(rfc8785.dumps(wrapper['content'])) == issued_content_sha, (
        'the delivered content is not the content the ledger issued')
    assert wrapper['sha256'] == issued_content_sha, (
        'the wrapper carries a different content digest than the ledger recorded')

    wrapper_bytes_sha = _sha256(wire)
    assert wrapper_bytes_sha != issued_content_sha, (
        'the transmitted-bytes digest equals the content digest, which is what happens '
        'when the bare content goes on the wire')

    sent = list(world['transport'].sent)
    assert sent, 'the transport recorded no PUBACKed frame'
    assert sent[-1]['wire_sha256'] == wrapper_bytes_sha, (
        'the transport recorded a digest that is not of the bytes it transmitted')


def test_SC01_D_the_wrapper_is_reconstructed_from_the_durable_snapshot(sc01_world):
    """Reconstruction needs the issuance snapshot, not the current session."""
    world = sc01_world
    command_id = world['command'].command_id
    received = world['received']
    assert received, 'nothing was delivered'

    row = world['ledger'].execute(
        'SELECT wire_payload, wire_sha256, wire_session_id '
        '  FROM f03_command_ledger WHERE command_id=?', (command_id,)).fetchone()
    assert row is not None and row[0] is not None
    content_bytes, content_sha, session_id = bytes(row[0]), row[1], row[2]
    assert session_id, 'the durable issuance snapshot names no session'

    import rfc8785
    snapshot_content = json.loads(content_bytes.decode('utf-8'))
    rebuilt = rfc8785.dumps({'session_id': str(session_id),
                             'content': snapshot_content,
                             'sha256': content_sha})
    assert rebuilt == received[-1], (
        'the transmitted bytes are not the wrapper implied by the durable issuance '
        'snapshot; transmission is not reproducible from durable state')

    F01.validate_message(
        rebuilt,
        expected_deployment=F01.Deployment(snapshot_content['mode'],
                                           snapshot_content['environment']),
        expected_protocol_version=F01.PROTOCOL_VERSION_V3)
