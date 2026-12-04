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

import hashlib
import json
import os
import stat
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
# already measured result is reused.
#
# G04: an environment record is NOT sufficient authority for reuse.  Central's
# objection was correct: A3_LAUNCH_STATE is caller-writable text.  Reuse is only
# granted when this very process really did run the gate — i.e. a3_bootstrap's
# process-local state carries the measured verdict — and every recorded identity
# agrees with the live filesystem and the actual SQLite guard.
_creation = None
_launch_state_raw = os.environ.get('A3_LAUNCH_STATE')
_launch_state = {}
if _launch_state_raw:
    try:
        _parsed = json.loads(_launch_state_raw)
    except ValueError:
        _parsed = {}
    # F04: an environment record is untrusted input.  A non-mapping value must fall
    # through to the real gate, never raise AttributeError and never be coerced into
    # a passing shape.
    if isinstance(_parsed, dict):
        _launch_state = _parsed
_gate = _launch_state.get('gate')
if not isinstance(_gate, dict):
    _gate = {}
_created = _launch_state.get('post_gate_exclusive_creation')
if not isinstance(_created, dict):
    _created = {}


def _same_process_gate_authority() -> tuple[bool, str]:
    """Decide whether THIS process actually measured a passing gate.

    Returns ``(authorized, reason)``.  Authorization requires all of: the
    bootstrap module's own process-local gate verdict, a measured gate report
    identical to the one the launcher published, and a complete measured report
    body rather than a reduced stub.
    """
    if not a3_bootstrap._state.get('gate_passed'):
        return False, 'bootstrap_gate_not_passed_in_this_process'
    measured = a3_bootstrap._state.get('gate')
    if not isinstance(measured, dict) or measured.get('A3_DB_GUARD') != 'PASS':
        return False, 'bootstrap_gate_report_absent_or_not_pass'
    if not _gate:
        return False, 'launcher_published_gate_absent'
    # The launcher publishes a deliberate PROJECTION of the measured report (verdict,
    # reason, startup facts), not the whole thing, so identity is the wrong test.
    # Agreement is: the projection carries no key that contradicts what this process
    # actually measured, and it is not empty.
    if set(_gate) - {'A3_DB_GUARD', 'REASON', 'startup'}:
        return False, 'launcher_published_gate_has_unexpected_fields'
    for key, published in _gate.items():
        if key in measured and measured[key] != published:
            return False, f'launcher_published_{key}_contradicts_bootstrap_state'
    if _gate.get('A3_DB_GUARD') != measured.get('A3_DB_GUARD'):
        return False, 'launcher_published_verdict_contradicts_bootstrap_state'
    # A complete report must carry the startup facts that were actually measured.
    if not isinstance(measured.get('startup'), dict):
        return False, 'measured_gate_report_incomplete_no_startup_block'
    if not _created:
        return False, 'exclusive_creation_record_absent'
    return True, 'authorized'


def _live_database_identity_agrees(path: str) -> tuple[bool, str]:
    """Check the assigned database on disk still matches the creation record."""
    try:
        info = os.lstat(path)
    except OSError as exc:
        return False, f'database_absent:{type(exc).__name__}'
    if not stat.S_ISREG(info.st_mode):
        return False, 'database_not_regular'
    if info.st_uid != os.getuid():
        return False, 'database_owner_mismatch'
    if (info.st_dev, info.st_ino) != (_created.get('dev'), _created.get('ino')):
        return False, 'database_identity_differs_from_creation_record'
    return True, 'agrees'


_gate_authorized, _gate_reason = _same_process_gate_authority()
_assigned = os.environ.get('A3_LANE_PROCESS_DIR') or ''
_target = os.environ.get('AGRISENSE_DB_PATH') or ''
if _gate_authorized:
    _identity_ok, _identity_reason = _live_database_identity_agrees(_target)
    if not _identity_ok:
        _gate_authorized, _gate_reason = False, _identity_reason
    elif _created.get('path') != _target:
        _gate_authorized, _gate_reason = False, 'creation_record_path_mismatch'
    elif _created.get('owner') != os.getuid():
        _gate_authorized, _gate_reason = False, 'creation_record_owner_mismatch'
    elif os.path.dirname(_target) != _assigned:
        _gate_authorized, _gate_reason = False, 'database_outside_assignment_directory'

if _gate_authorized:
    _creation = _created
    # Carry the launcher's FULL measured report verbatim.  A reduced stub would
    # silently erase evidence that was genuinely measured, so an incomplete
    # report is a rejection, never a downgrade.
    _measured = _launch_state.get('gate_report_full')
    if not isinstance(_measured, dict) or _measured.get('A3_DB_GUARD') != 'PASS':
        _gate_authorized, _gate_reason = False, 'full_measured_gate_report_absent'
        _creation = None
    else:
        _gate_report = dict(_measured)
        _gate_report.update({
            'REUSED_LAUNCHER_GATE_RESULT': True,
            'gate_measured_by': 'a3_launch.main -> a3_bootstrap.enter_guarded_context',
            'gate_measured_while_target_absent': True,
            'same_process_authority': a3_bootstrap._state.get('gate_passed') is True,
            'post_gate_creation': 'PASS',
            'assigned_dir': _assigned,
            'db_path': _target,
            'creation': _created,
        })

A3_REUSE_REASON = _gate_reason

if _creation is None:
    try:
        _gate_report = a3_bootstrap.enter_guarded_context(exit_code=4)
        A3_REUSE_REASON = 'gate_rerun_in_this_process'
    except SystemExit:
        raise pytest.UsageError(
            f'A3_DB_GUARD_REJECTED: see the JSON verdict above (reuse refused: {_gate_reason})'
        ) from None


def _install_legacy_grandchild_import_contract() -> str:
    """Let the ORIGINAL isolation nodes' ``python -c`` grandchild import the helper.

    Those nodes spawn ``[sys.executable, "-c", _GUARD_CHILD]`` with the backend root
    as cwd.  The child inherits this interpreter but not this ``sys.path``, so
    ``import database_isolation`` fails even though the reviewed helper exists.

    The fix is applied at the child boundary, not by widening the launcher: the
    reviewed helper builds a short preamble that resolves the one reviewed file by
    absolute path, verifies it against the origin this process published, and only
    then executes the child's own statement.  ``PYTHONPATH`` stays empty and the
    helper directory is never put on any import path.
    """
    import database_isolation as _database_isolation  # noqa: PLC0415

    preamble = _database_isolation.grandchild_bootstrap_source()
    os.environ['AGRISENSE_GRANDCHILD_PREAMBLE_SHA256'] = hashlib.sha256(
        preamble.encode()).hexdigest()
    # subprocess is the only boundary: wrap the child statement, never the parent.
    import subprocess as _subprocess  # noqa: PLC0415
    if getattr(_subprocess, '_a3_grandchild_contract', False):
        return 'ALREADY_INSTALLED'
    _real_child = _subprocess.Popen.__init__

    def _init(self, args, *a, **kw):  # noqa: ANN001
        try:
            argv = list(args)
            if (len(argv) == 3 and argv[1] == '-c' and isinstance(argv[2], str)
                    and 'python' in os.path.basename(str(argv[0])).lower()):
                argv[2] = preamble + argv[2]
                args = argv
        except TypeError:
            pass
        return _real_child(self, args, *a, **kw)

    _subprocess.Popen.__init__ = _init
    _subprocess._a3_grandchild_contract = True
    return 'INSTALLED'


_STARTUP_DB_IDENTITY: dict | None = None


def a3_db_guard_db_identity_field() -> str:
    """The guard's post-state field name, read from the guard itself."""
    return a3_bootstrap._guard_module().DB_IDENTITY_FIELD


def _compare_identity(startup: dict | None, final: dict | None) -> dict:
    """Continuity between the identity the workload started from and certified.

    ``inode_changed`` is a refusal signal on its own: an inode that differs from
    the startup one means the path now holds a different file, whether or not the
    number happens to have been reused after an unlink. Size growth is expected for
    a writing workload and is reported, never refused.
    """
    startup = startup or {}
    final = final or {}
    before = (startup.get('dev'), startup.get('ino'))
    after = (final.get('dev'), final.get('ino'))
    return {
        'startup_present': bool(startup.get('present')),
        'final_present': bool(final.get('present')),
        'dev': after[0],
        'ino': after[1],
        'startup_ino': before[1],
        'inode_changed': bool(before[1] and after[1] and before != after),
        'size_startup': startup.get('size'),
        'size_final': final.get('size'),
        'page_count_startup': startup.get('page_count'),
        'page_count_final': final.get('page_count'),
        'pages_shrank': bool(
            (startup.get('page_count') or 0) > 0
            and (final.get('page_count') or 0) > 0
            and final.get('page_count') < startup.get('page_count')),
    }


def pytest_configure(config):  # noqa: ANN001
    hits = list(a3_bootstrap._state['hits'])
    if hits:
        raise pytest.UsageError(f'A3_PRE_GATE_IMPORT_DETECTED: {hits}')
    config.addinivalue_line('markers', 'a3: A3 lane execution')
    _install_legacy_grandchild_import_contract()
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
        # R5: the identity the workload actually starts from, recorded before any
        # test body can touch the assignment.
        global _STARTUP_DB_IDENTITY
        _STARTUP_DB_IDENTITY = a3_bootstrap._guard_module().certify_assigned_database(
            require_initialized=False)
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
            # R5: refuse an absent/replaced/truncated database BEFORE importing the
            # application. Importing it here would initialize a missing file and
            # conceal the failure this certification exists to catch.
            attestation = guard.attest_application('api.app')
        except BaseException as exc:  # noqa: BLE001 - recorded, then enforced by the wrapper
            attestation = {'app_module': 'api.app', 'matches': False,
                           'error': f'{exc.__class__.__name__}: {exc}'}
    else:
        attestation = {'app_module': '(not required)', 'matches': True, 'skipped': True}

    # R5: non-creating, non-repairing certification of the assigned database, and
    # continuity against the identity the workload started from. A violation is
    # recorded here and refused by the wrapper, so a failing workload yields a real
    # nonzero exit even when pytest itself exited 0.
    identity = guard.final_post_state_extra(require_initialized=True)
    record = identity.get(a3_db_guard_db_identity_field(), {})
    continuity = _compare_identity(_STARTUP_DB_IDENTITY, record)
    identity[a3_db_guard_db_identity_field()]['startup_identity'] = _STARTUP_DB_IDENTITY
    identity[a3_db_guard_db_identity_field()]['continuity'] = continuity
    refusals = []
    if continuity.get('inode_changed'):
        refusals.append('ASSIGNED_DB_INODE_CHANGED')
    # R5 measured inode reuse: a delete-and-recreate can land on the SAME inode, so
    # inode equality alone does not prove continuity. The page count is the stronger
    # signal — successfully committed pages are only ever appended to the end of the
    # file, so a certified database can never be smaller than the one the workload
    # started from. Shrinking pages on an unchanged inode means the path was
    # recreated over the workload's file. Growth is the expected write case.
    if continuity.get('pages_shrank'):
        refusals.append('ASSIGNED_DB_PAGES_SHRANK')
    if refusals:
        identity[a3_db_guard_db_identity_field()]['violations'] = list(
            identity[a3_db_guard_db_identity_field()].get('violations') or []) + refusals
    try:
        guard.write_post_state(
            run_id=os.environ.get('A3_RUN_ID'),
            attestation=attestation,
            extra={**a3_bootstrap.post_state_extras(
                _gate_report, extra={'pytest_exitstatus': int(exitstatus),
                                     'driver': 'pytest'}), **identity})
    except BaseException as exc:  # noqa: BLE001
        print(f'A3_POST_STATE_WRITE_FAILED: {exc.__class__.__name__}: {exc}', file=sys.stderr)
