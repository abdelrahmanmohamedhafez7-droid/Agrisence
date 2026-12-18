"""Fixtures for the F04 CP02 broker controls.

SCOPE: this module serves F04 controls only. Its one autouse fixture is explicitly
guarded so it never runs for a frozen F02/F03/F01 historical test -- a repository-wide
reset that changed historical test behaviour would be an unauthorized change to
accepted suites, not test isolation.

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

# GC-S15 §4: publish the test-module import path to CONTAINED CHILDREN.
#
# Several controls configure the supervised gateway with a trusted domain factory that
# lives in a test module (``test_f04_d52_durable_coupled_recovery:stall_on_publish_domains``).
# pytest puts that module on THIS process's ``sys.path``, but a ``sys.path`` entry is not
# inherited by a subprocess: the contained gateway child saw
# ``ModuleNotFoundError: No module named 'test_f04_d52_durable_coupled_recovery'``, died
# before reporting readiness, and the readiness assertion then failed 13 times for one
# cause. The child's environment is the only channel that crosses that boundary, so the
# harness states it explicitly here instead of relying on how it happened to be invoked.
# GC-S17 CP04: importing ``api.app`` constructs the application state store, and that
# store creates its database eagerly. Without an explicit path the test process would
# create the repository's own default database (``data/agrisense_state.sqlite3``), which
# the project treats as a stop-and-report invariant -- and rightly so: a test run must not
# leave application state in the tree it is qualifying. Redirect the whole session to a
# disposable path, once, before any test module imports the app. Production paths are
# untouched: this only applies when the variable is unset, as it is for a test run.
if 'AGRISENSE_DB_PATH' not in os.environ:
    import tempfile

    os.environ['AGRISENSE_DB_PATH'] = str(
        Path(tempfile.mkdtemp(prefix='agrisense-test-state-')) / 'state.sqlite3')

_TESTS_DIR = str(BACKEND / 'tests')
if _TESTS_DIR not in os.environ.get('PYTHONPATH', '').split(os.pathsep):
    os.environ['PYTHONPATH'] = os.pathsep.join(
        part for part in (os.environ.get('PYTHONPATH', ''), _TESTS_DIR) if part)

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


def _is_f04_control(request) -> bool:
    """True only for F04 test modules.

    ``conftest.py`` lives at ``tests/`` root, so an unguarded autouse fixture would
    run for EVERY test in the repository -- including frozen F02/F03 historical
    suites that must not have their behaviour altered by a CP02 addition. The reset
    below is meaningful only to F04 controls, so it is confined to them rather than
    applied repository-wide.
    """
    name = getattr(request.node, 'module', None)
    module = getattr(name, '__name__', '') or ''
    return module.startswith('test_f04_') or module.startswith('tests.test_f04_')


def _build_f04_plugin():
    """Path to the CP02 forwarding plugin, building it once per session if needed.

    Returns None when no mosquitto source tree is available, so the caller can skip
    -- but a skip is recorded as a skip and never counted as a pass.
    """
    import hashlib
    import subprocess

    source = os.environ.get('F04_MOSQUITTO')
    if not source or not os.path.exists(source):
        return None
    mosquitto = os.path.abspath(source)
    # <tree>/src/mosquitto -> <tree>
    tree = os.path.dirname(os.path.dirname(mosquitto))
    if not os.path.exists(os.path.join(tree, 'include', 'mosquitto_plugin.h')):
        return None
    out_dir = os.environ.get('F04_PLUGIN_DIR', '/tmp/f04plugin')
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, 'f04_identity_forward.so')
    script = os.path.join(str(BACKEND), 'scripts', 'f04_broker', 'build_f04_plugin.sh')
    needs_build = not os.path.exists(out)
    if not needs_build:
        # Rebuild when the source changed, so a stale .so can never be tested.
        src = os.path.join(str(BACKEND), 'scripts', 'f04_broker',
                           'f04_identity_forward.c')
        if os.path.getmtime(src) > os.path.getmtime(out):
            needs_build = True
    if needs_build:
        proc = subprocess.run(['bash', script, tree, out],
                              capture_output=True, text=True)
        if proc.returncode != 0:
            return None
    return out


@pytest.fixture(scope='session')
def f04_plugin_path():
    """The built trusted-publisher forwarding plugin, or None."""
    return _build_f04_plugin()


@pytest.fixture(scope='function')
def trusted_broker_world(tmp_path, f04_plugin_path):
    """A real broker LOADING the CP02 trusted-publisher forwarding plugin.

    Publisher identity for these controls comes from the broker's own authenticated
    connection context, not from anything the receiving side can observe.
    """
    if f04_plugin_path is None:
        pytest.skip('no mosquitto source tree to build the forwarding plugin from')
    directory = tmp_path / 'broker-trusted'
    directory.mkdir(mode=0o700, exist_ok=True)
    devices = [('d1', 'device-one'), ('d2', 'device-two')]
    harness = BrokerHarness(
        directory=directory, devices=devices,
        mosquitto=os.environ.get('F04_MOSQUITTO'),
        node_for=lambda device_id: 'n' if device_id == 'd1' else 'n2',
        plugin=f04_plugin_path, trusted_prefix='f04/trusted/',
        source_patterns=('agrisense/up/+',))
    run = harness.start()
    try:
        yield {'run': run, 'harness': harness, 'directory': directory,
               'devices': devices, 'plugin': f04_plugin_path}
    finally:
        harness.stop()


@pytest.fixture(autouse=True)
def _clean_attestation_verifier(request):
    """Start every F04 control with no verifier installed.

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
    if not _is_f04_control(request):
        yield
        return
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
