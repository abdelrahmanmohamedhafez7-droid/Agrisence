"""Fixtures for the F04 CP02 broker controls.

Fixtures must be defined in a conftest to be visible across test modules; the
harness and helpers stay in ``f04_broker_support`` so they are importable.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from iot.f04_broker_verifier import BrokerVerifier, EnrollmentMapping  # noqa: E402
from tests.f04_broker_support import BrokerClock  # noqa: E402
from scripts.f04_broker.broker_harness import BrokerHarness  # noqa: E402

ENVIRONMENT = 'broker'


@pytest.fixture(scope='function')
def broker_world(tmp_path):
    """A real broker with two device identities, the gateway identity and certs."""
    directory = tmp_path / 'broker'
    directory.mkdir(mode=0o700, exist_ok=True)
    devices = [('d1', 'device-one'), ('d2', 'device-two')]
    harness = BrokerHarness(directory=directory, devices=devices,
                            mosquitto=os.environ.get('F04_MOSQUITTO'),
                            node_for=lambda device_id: 'n' if device_id == 'd1' else 'n2')
    run = harness.start()
    try:
        yield {'run': run, 'harness': harness, 'directory': directory,
               'devices': devices}
    finally:
        harness.stop()


@pytest.fixture
def gateway_verifier():
    """A verifier whose enrollment maps certificate subjects, server-side."""
    clock = BrokerClock()
    enrollments = [
        EnrollmentMapping(tls_subject='device-one', principal_ref='principal',
                          credential_version=1, environment=ENVIRONMENT,
                          node_id='n', device_id='d1'),
        EnrollmentMapping(tls_subject='device-two', principal_ref='impostor',
                          credential_version=1, environment=ENVIRONMENT,
                          node_id='n2', device_id='d2'),
    ]
    verifier = BrokerVerifier(enrollments=enrollments, clock=clock)
    return {'verifier': verifier, 'clock': clock, 'enrollments': enrollments}


