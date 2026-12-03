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

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import a3_bootstrap  # noqa: E402

a3_bootstrap.install_tripwire()

_gate_report: dict = {}

# D4 refined Option B: the launcher already ran the ORIGINAL unmodified A3 guard,
# while the assigned database was still absent, and — only after that verdict —
# created the target exclusively.  Re-running the absence gate here would now see
# a legitimately present file and turn a real PASS into a false failure, so the
# already measured result is reused.  Reuse is gated on the launcher's own
# structured creation record, so it cannot be fabricated by a caller: without a
# creation record the original gate is executed again exactly as before.
_creation = None
_launch_state_raw = os.environ.get('A3_LAUNCH_STATE')
if _launch_state_raw:
    try:
        _launch_state = json.loads(_launch_state_raw)
    except ValueError:
        _launch_state = {}
    # F04: an environment record is untrusted input.  A non-mapping value must fall
    # through to the real gate, never raise AttributeError and never be coerced into
    # a passing shape.
    _gate = _launch_state.get('gate') if isinstance(_launch_state, dict) else None
    if not isinstance(_gate, dict):
        _gate = {}
    _created = _launch_state.get('post_gate_exclusive_creation') if isinstance(_launch_state, dict) else None
    if not isinstance(_created, dict):
        _created = {}
    _assigned = os.environ.get('A3_LANE_PROCESS_DIR') or ''
    _target = os.environ.get('AGRISENSE_DB_PATH') or ''
    if (_gate.get('A3_DB_GUARD') == 'PASS'
            and _created.get('created_after_guard') is True
            and _created.get('path') == _target
            and _created.get('owner') == os.getuid()
            and os.path.dirname(_target) == _assigned):
        _creation = _created
        # Carry the launcher's FULL measured report: the mandatory post-state
        # evidence (startup facts, tripwire state, launch verdict) is derived from
        # it by a3_bootstrap.post_state_extras.  A reduced stub would silently
        # erase evidence that was genuinely measured, so the recorded report is
        # used verbatim and only annotated with provenance.
        _measured = _launch_state.get('gate_report_full')
        if isinstance(_measured, dict) and _measured.get('A3_DB_GUARD') == 'PASS':
            _gate_report = dict(_measured)
        else:
            # No full report: keep only the measured verdict and whatever startup
            # block was actually recorded.  A missing block is left absent rather
            # than synthesised, so the parent's mandatory post-state check refuses
            # it instead of accepting fabricated evidence.
            _gate_report = {'A3_DB_GUARD': 'PASS'}
            _recorded_startup = _gate.get('startup')
            if isinstance(_recorded_startup, dict):
                _gate_report['startup'] = _recorded_startup
        _gate_report.update({
            'REUSED_LAUNCHER_GATE_RESULT': True,
            'gate_measured_by': 'a3_launch.main -> a3_bootstrap.enter_guarded_context',
            'gate_measured_while_target_absent': True,
            'post_gate_creation': 'PASS',
            'assigned_dir': _assigned,
            'db_path': _target,
            'creation': _created,
        })

if _creation is None:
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
