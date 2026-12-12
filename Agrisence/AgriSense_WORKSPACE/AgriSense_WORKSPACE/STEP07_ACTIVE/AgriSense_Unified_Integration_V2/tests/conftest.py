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


@pytest.fixture(autouse=True)
def _clean_attestation_verifier():
    """Start every control with no verifier installed.

    ``install_attestation_verifier`` deliberately refuses to REPLACE an installed
    verifier -- two definitions of "authenticated" in one process would mean the
    weaker one is the real boundary. That invariant is correct, but it makes the
    installed verifier process-global state: a test that installs its own verifier
    would then fail because an earlier test's verifier is still installed, for a
    reason that has nothing to do with what it is trying to prove.

    This fixture clears that state around each test using the module's own
    TEST-ONLY hook, so each control starts from the same clean baseline. It does
    not weaken the production guard: the refusal to replace a live verifier is
    untouched, and nothing here is reachable from production code.
    """
    from iot.f04_principal import _reset_attestation_verifier_for_tests
    _reset_attestation_verifier_for_tests()
    yield
    _reset_attestation_verifier_for_tests()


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


