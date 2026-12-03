"""Bounded selected-lifecycle worker for the G01 control; synthetic only."""
from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys

from a7h import harness_support as hs
from a7h.f01reuse import F01Authorities
from a7h.infra import Broker, RunRoot, Toolchain
from a7h.supported_profile import UnsupportedProfile
from a7h.supported_receiver import start_supported_receiver, verify_supported_receiver
from a7h.synthetic import FIXTURE_PATH, load_registry
from conftest import BoundaryManager, BrokerManager, DeviceManager
from helpers import connect_device, node_message


def identity(proc):
    path = Path('/proc') / str(proc.pid)
    return {'pid': proc.pid, 'alive': proc.poll() is None,
            'exe': os.readlink(path / 'exe'),
            'argv': [os.fsdecode(x) for x in (path / 'cmdline').read_bytes().split(b'\0') if x],
            'netns': os.readlink(path / 'ns/net')}


def main(mode):
    assert mode in ('positive', 'negative')
    assignment = json.load(sys.stdin)  # synthetic passwords never appear in argv or observations
    root = RunRoot.from_env()
    tc = Toolchain.from_env()
    f01 = F01Authorities()
    registry = load_registry(f01.directions)
    pki = {k: Path(v) for k, v in assignment['pki'].items()}
    passwords = assignment['passwords']
    ports = hs.PortAllocator(assignment['port'])
    brokers = BrokerManager(root, tc, registry, Path(assignment['password_file']), ports, pki)
    boundaries = BoundaryManager(root, Path(os.environ['A7_PYLIB']), f01.backend_root,
                                 FIXTURE_PATH, registry.trusted_prefix)
    devices = DeviceManager()
    broker = Broker(tc, root, brokers._spec('envelope_supported_tls'), supported_registry=registry)
    boundary = None
    original = replacement = None
    record = {'mode': mode, 'validator': 'a7h.supported_receiver.verify_supported_receiver'}
    try:
        broker.start()
        boundary = start_supported_receiver(boundaries, broker, passwords, name='r1-g01-' + mode)
        original = boundary.proc
        initial = verify_supported_receiver(broker, boundary)
        record.update(initial_validation=initial, initial_broker=identity(broker.proc),
                      initial_receiver=identity(original), listeners=broker.listener_snapshot)
        assert original.poll() is None
        port = broker.spec.listeners[0].port
        device, connection = connect_device(devices, client_id='a7-g01-' + mode, port=port,
                                             principal=hs.DEV_A, passwords=passwords,
                                             tls={'cafile': str(pki['ca_crt'])})
        assert connection.connected and connection.tls['verify_mode'] == 'CERT_REQUIRED'
        assert connection.tls['check_hostname'] is True
        raw = node_message(f01, registry.node(hs.NODE_A), stream='telemetry', sequence=611)
        topic = registry.topic_for(registry.node(hs.NODE_A), 'telemetry')
        sent = device.publish(topic, raw, qos=1)
        assert sent.published and sent.reason_code == 0
        messages = boundary.wait_messages(1, timeout=5)
        assert len(messages) == 1 and base64.b64decode(messages[0]['raw_b64'], validate=True) == raw
        assert messages[0]['decision']['admitted']
        assert messages[0]['decision']['trusted']['trusted_principal'] == hs.DEV_A
        record.update(delivery_raw_sha256=hashlib.sha256(raw).hexdigest(),
                      delivery_exact=True, publisher_tls=connection.tls,
                      delivery_principal=messages[0]['decision']['trusted']['trusted_principal'])
        devices.close_all()
        if mode == 'positive':
            record['final_validation'] = verify_supported_receiver(broker, boundary)
            return
        assert boundary.stop() == 0
        assert original.poll() == 0
        record['original_receiver_exit'] = original.returncode
        replacement = subprocess.Popen(['/usr/bin/sleep', '60'], stdin=subprocess.DEVNULL,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        observed = identity(replacement)
        assert observed['alive'] and replacement.poll() is None
        assert observed['netns'] == broker.netns
        assert not os.path.samefile('/proc/%d/exe' % replacement.pid, sys.executable)
        record.update(replacement=observed, replacement_same_namespace=True,
                      replacement_executable_differs=True, original_reaped=True)
        boundary.proc = replacement  # actual owned process, not mocked /proc observations
        assert replacement.poll() is None
        record['replacement_alive_at_validator_call'] = True
        try:
            verify_supported_receiver(broker, boundary)
        except UnsupportedProfile as exc:
            record['rejection_type'] = type(exc).__name__
            record['rejection_message'] = str(exc)
            if str(exc) != 'receiver process identity or namespace mismatch':
                raise AssertionError('unexpected selected validator rejection') from exc
            raise  # real identity refusal makes the bounded child unsuccessful
        raise AssertionError('selected validator unexpectedly accepted replacement')
    finally:
        devices.close_all()
        if boundary is not None:
            boundary.stop()
        if original is not None and original.poll() is None:
            original.terminate()
            original.wait(timeout=5)
        if replacement is not None and replacement.poll() is None:
            replacement.terminate()
            replacement.wait(timeout=5)
        broker.stop()
        record.update(original_exit=original.poll() if original else None,
                      replacement_exit=replacement.poll() if replacement else None,
                      broker_exit=broker.proc.poll() if broker.proc else None)
        sock = socket.socket()
        try:
            sock.settimeout(1)
            record['listener_connect_ex_after'] = sock.connect_ex(('127.0.0.1', assignment['port']))
        finally:
            sock.close()
        root.path('g01-' + mode + '.json').write_text(json.dumps(record, indent=2) + '\n')


if __name__ == '__main__':
    main(sys.argv[1])
