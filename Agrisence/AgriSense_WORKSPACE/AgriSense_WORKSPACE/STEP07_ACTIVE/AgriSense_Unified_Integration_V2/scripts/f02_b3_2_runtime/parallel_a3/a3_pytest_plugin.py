"""A3 pytest plugin: pre-import gate, import tripwire and session post-state.

Loaded with ``-p a3_pytest_plugin`` so that it is imported *before* collection.
The gate therefore rejects an unsafe configuration before any test module — and
therefore before any application module — is imported, and before any database is
created.  Rejection is surfaced as ``pytest.UsageError`` (exit status 4) so it is
never confused with a test failure.

At session finish the plugin writes the mandatory post-state record.  A missing or
incomplete record makes the trusted wrapper (``a3_run.py``) return a nonzero
status even when every test passed (qualification Q1).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import a3_bootstrap  # noqa: E402

a3_bootstrap.install_tripwire()

_gate_report: dict = {}

try:
    _gate_report = a3_bootstrap.enter_guarded_context(exit_code=4)
except SystemExit:
    raise pytest.UsageError('A3_DB_GUARD_REJECTED: see the JSON verdict above') from None


def pytest_configure(config):  # noqa: ANN001
    hits = list(a3_bootstrap._state['hits'])
    if hits:
        raise pytest.UsageError(f'A3_PRE_GATE_IMPORT_DETECTED: {hits}')
    config.addinivalue_line('markers', 'a3: A3 lane execution')
    # The A3 pre-import gate and Central SQLite audit hook have both run.  Now
    # resolve the real application/store binding before test collection and write
    # a separate correlated report outside A3's constrained assignment directory.
    try:
        if os.environ.get('AGRISENSE_R4_ISOLATION_ACTIVE') != '1':
            raise RuntimeError('Central SQLite audit hook was not installed by a3_launch')
        import database_isolation as _database_isolation  # noqa: PLC0415
        _expected_helper = Path(__file__).resolve().parents[1] / 'database_isolation.py'
        if Path(_database_isolation.__file__).resolve(strict=True) != _expected_helper.resolve(strict=True):
            raise RuntimeError('database_isolation was not imported from the reviewed A3 runtime helper path')
        import api.app as _application  # noqa: PLC0415
        _config = _database_isolation.validate_a3_assignment(pre_import=False)
        _database_isolation.write_a3_isolation_report(
            _config, _application.store, _application._db_path,
            run_id=os.environ.get('A3_RUN_ID', ''))
    except BaseException as exc:  # noqa: BLE001 - reject before test collection
        raise pytest.UsageError(
            'A3_CENTRAL_ISOLATION_ATTESTATION_REJECTED: '
            f'{type(exc).__name__}: {exc}') from None


def pytest_sessionfinish(session, exitstatus):  # noqa: ANN001
    guard = a3_bootstrap._guard_module()
    require = os.environ.get('A3_REQUIRE_APP_ATTEST', '1') == '1'
    attestation: dict
    if require:
        try:
            attestation = guard.attest_application('api.app')
        except BaseException as exc:  # noqa: BLE001 - recorded, then enforced by the wrapper
            attestation = {'app_module': 'api.app', 'matches': False,
                           'error': f'{exc.__class__.__name__}: {exc}'}
    else:
        attestation = {'app_module': '(not required)', 'matches': True, 'skipped': True}
    try:
        guard.write_post_state(
            run_id=os.environ.get('A3_RUN_ID'),
            attestation=attestation,
            extra=a3_bootstrap.post_state_extras(
                _gate_report, extra={'pytest_exitstatus': int(exitstatus),
                                     'driver': 'pytest'}))
    except BaseException as exc:  # noqa: BLE001
        print(f'A3_POST_STATE_WRITE_FAILED: {exc.__class__.__name__}: {exc}', file=sys.stderr)
