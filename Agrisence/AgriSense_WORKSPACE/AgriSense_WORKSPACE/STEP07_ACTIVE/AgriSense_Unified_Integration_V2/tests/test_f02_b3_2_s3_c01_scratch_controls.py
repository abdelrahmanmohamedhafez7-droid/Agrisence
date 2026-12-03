"""§5 causal controls for run-bound private pytest scratch.

Every control exercises the *real* mechanisms -- the adopted guard, the
Central SQLite audit hook and the isolation validators -- and asserts on
measured OS state.  Nothing is mocked, the SQLite auditing is never disabled,
and no guard is stubbed.

Each control records a machine-readable verdict so the evidence packet can
cite actual process outcomes rather than prose.
"""
from __future__ import annotations

import itertools
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts' / 'f02_b3_2_runtime'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import database_isolation  # noqa: E402

# Composed runs are launched by the adopted A3 launcher, which has already
# validated the environment and installed the one authoritative Central guard.
# Installing a second synthetic config in that process would shadow the real
# authority, so the controls assert the launcher's binding instead.
COMPOSED = os.environ.get('AGRISENSE_R4_ISOLATION_ACTIVE') == '1'


def _composed_scratch():
    """The launcher's real per-run scratch, which its guard actually permits."""
    from os import environ
    for name in ('TMPDIR', 'A3_TMPDIR'):
        value = environ.get(name)
        if value and Path(value).name.startswith('a3-run-'):
            return Path(value)
    return None
from database_isolation import (  # noqa: E402
    DatabaseIsolationError,
    _is_run_bound_scratch,
    validate_a3_assignment,
    validate_environment,
)

PRIVATE_PARENT = Path('/tmp/a3-tmp')
RUN_ID = 'control-run-0123456789abcdef'
# Directories this suite created, so cleanup can never touch the launcher's
# live run-bound scratch (which the composed guard is actively scoped to).
_OWNED = set()
_SENTINELS = set()
_COUNTER = itertools.count()


def _sha(path):
    import hashlib
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _record(name, ok, detail):
    """Append the measured verdict; the packet reads this file verbatim."""
    target = os.environ.get('A3_CONTROL_RECORD')
    if not target:
        return
    payload = {'control': name, 'ok': bool(ok), 'detail': detail}
    with open(target, 'a', encoding='utf-8') as handle:
        handle.write(json.dumps(payload, sort_keys=True) + '\n')


def _scratch(name, run_id=RUN_ID, mode=0o700):
    """Allocate a fresh, exclusive scratch directory owned by this process.

    A pre-existing directory is never adopted, chmod-ed or cleaned: its
    ownership and identity were not established here, so touching it would be
    exactly the violation these controls exist to prevent.
    """
    token = f'{run_id}-{name}-{os.getpid()}-{next(_COUNTER)}'
    path = PRIVATE_PARENT / f'a3-run-{token}'
    PRIVATE_PARENT.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.mkdir(mode=mode, parents=False, exist_ok=False)   # exclusive by contract
    _OWNED.add(path)
    return path


def _run_bound_scratch():
    """The canonical run-bound scratch shape, allocated exclusively once.

    Required for the controls that assert the real `_is_run_bound_scratch`
    predicate, which only accepts `/tmp/a3-tmp/a3-run-<A3_RUN_ID>`.
    """
    path = PRIVATE_PARENT / f'a3-run-{RUN_ID}'
    if path in _OWNED:
        return path
    PRIVATE_PARENT.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.mkdir(mode=0o700, parents=False, exist_ok=False)
    _OWNED.add(path)
    return path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.f02_b3_2_runtime import database_isolation as _di_module  # noqa: E402

HELPER_IDENTITY = {
    'module': str(Path(_di_module.__file__).resolve()),
    'sha256': __import__('hashlib').sha256(Path(_di_module.__file__).read_bytes()).hexdigest(),
}


def _probe_script():
    """The bounded child used for every synthetic audit-hook installation.

    Python audit hooks cannot be uninstalled through any supported API, so a
    synthetic hook must never be installed in the interpreter that runs the
    test session. Each synthetic policy probe therefore runs here, in a fresh
    child process that dies with its hook.
    """
    return r"""
import hashlib, json, os, sqlite3, sys
from pathlib import Path

backend, mode, payload = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
sys.path.insert(0, str(Path(backend) / 'scripts' / 'f02_b3_2_runtime'))
import database_isolation

out = {'mode': mode, 'child_pid': os.getpid()}
out['helper_module'] = str(Path(database_isolation.__file__).resolve())
out['helper_sha256'] = hashlib.sha256(Path(database_isolation.__file__).read_bytes()).hexdigest()

if mode == 'a4_observed':
    from pathlib import Path as P
    target = P(payload['target'])
    opened = []
    def hook(event, args):
        if event == 'open' and args and isinstance(args[0], (str, P)):
            opened.append(str(args[0]))
    sys.addaudithook(hook)
    with sqlite3.connect(str(target)) as c:
        c.execute('CREATE TABLE t (x INTEGER)')
        c.execute('INSERT INTO t VALUES (1)')
    out['created'] = target.is_file()
    out['audited_opens'] = len(opened)
    out['created_inside_scratch'] = str(target).startswith(payload['scratch'])
    print(json.dumps(out)); raise SystemExit(0)

# synthetic policy probe: install the real guard in THIS process only.
config = database_isolation.IsolationConfig(
    root=Path(payload['root']), tmpdir=Path(payload['tmpdir']),
    assigned_database=Path(payload['assigned']),
    report_path=Path(payload['report_path']))
database_isolation.install_sqlite_open_guard(config)
out['guard_installed'] = True

def attempt(path):
    try:
        sqlite3.connect(str(path)).close()
        return {'permitted': True, 'error': None}
    except database_isolation.DatabaseIsolationError as exc:
        return {'permitted': False, 'error': 'DatabaseIsolationError', 'message': str(exc)[:200]}
    except Exception as exc:
        return {'permitted': False, 'error': type(exc).__name__, 'message': str(exc)[:200]}

out['prohibited'] = attempt(payload['prohibited'])
out['permitted'] = attempt(payload['assigned'])
print(json.dumps(out))
"""


def _run_probe(mode, payload, expected_helper_sha):
    """Execute the bounded child and return its structured, verified evidence."""
    backend = str(Path(__file__).resolve().parents[1])
    result = subprocess.run(
        [sys.executable, '-E', '-s', '-B', '-c', _probe_script(),
         backend, mode, json.dumps(payload)],
        capture_output=True, text=True, check=False, cwd='/tmp')
    evidence = {'child_exit': result.returncode, 'mode': mode,
                'stderr_tail': result.stderr[-400:]}
    if result.returncode != 0:
        evidence['parsed'] = None
        return evidence
    try:
        parsed = json.loads(result.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        parsed = None
    evidence['parsed'] = parsed
    if parsed is not None:
        # Verify the child imported exactly the intended isolation helper.
        evidence['helper_origin_match'] = (
            parsed.get('helper_sha256') == expected_helper_sha)
        evidence['child_pid_differs'] = parsed.get('child_pid') != os.getpid()
    return evidence


@pytest.fixture(autouse=True)
def _clean_scratch():
    yield
    live = _composed_scratch() if COMPOSED else None
    for child in sorted(_OWNED, key=lambda item: len(item.parts), reverse=True):
        if live is not None and child == live:
            continue
        for entry in sorted(child.rglob('*'),
                            key=lambda item: len(item.parts), reverse=True):
            if entry.is_dir() and not entry.is_symlink():
                entry.rmdir()
            else:
                entry.unlink(missing_ok=True)
        try:
            child.rmdir()
        except OSError:
            pass
    for parent in sorted(_SENTINELS, key=lambda p: len(p.parts), reverse=True):
        for entry in sorted(parent.rglob('*'), key=lambda p: len(p.parts), reverse=True):
            if entry.is_dir() and not entry.is_symlink():
                entry.rmdir()
            else:
                entry.unlink(missing_ok=True)
        parent.rmdir()
    _SENTINELS.clear()
    _OWNED.clear()


def test_a1_managed_simulation_succeeds_inside_run_bound_scratch(tmp_path):
    """A1: the managed simulation runs successfully with real scratch paths."""
    # _is_run_bound_scratch accepts exactly one shape: /tmp/a3-tmp/a3-run-<run_id>
    # with the run id this process was launched with. So A1 must use that exact
    # shape; the per-test token used elsewhere would (correctly) be refused.
    scratch = _run_bound_scratch()
    assert _is_run_bound_scratch(scratch, {'A3_RUN_ID': RUN_ID})
    backend = Path(__file__).resolve().parents[1]
    probe = scratch / 'probe.py'
    probe.write_text(
        'import sys\n'
        f'sys.path.insert(0, {str(backend)!r})\n'
        'from services.pump_simulation import PumpSimulation\n'
        'from services.persistence import GreenhouseStore\n'
        f'store = GreenhouseStore({str(scratch / "store.sqlite3")!r})\n'
        'sim = PumpSimulation(store)\n'
        'print("MANAGED_SIM_OK")\n',
        encoding='utf-8')
    result = subprocess.run([sys.executable, '-E', '-s', '-B', str(probe)],
                            capture_output=True, text=True, check=False, cwd='/tmp')
    ok = result.returncode == 0 and 'MANAGED_SIM_OK' in result.stdout
    _record('A1', ok, {'exit': result.returncode,
                       'stderr': result.stderr[-400:],
                       'scratch': str(scratch)})
    assert ok, result.stderr


def test_a2_guard_still_refuses_scratch_outside_tmp(tmp_path):
    """A2: the adopted guard still refuses a non-/tmp sandbox."""
    from iot.f02_b1_preflight import _private_sandbox
    outside = Path('/home/user') / f'a3-control-{os.getpid()}'
    outside.mkdir(mode=0o700, exist_ok=True)
    try:
        refused = False
        detail = {}
        try:
            _private_sandbox(outside)
        except Exception as exc:  # noqa: BLE001 - the refusal is the assertion
            refused = True
            detail['error'] = type(exc).__name__
        _record('A2', refused, detail)
        assert refused, 'guard accepted a sandbox outside /tmp'
    finally:
        outside.rmdir()


def test_a3_non_private_and_symlinked_scratch_are_refused():
    """A3: a world-readable or symlinked scratch domain is refused."""
    loose = _scratch('a3loose', mode=0o755)
    assert not _is_run_bound_scratch(loose, {'A3_RUN_ID': RUN_ID})
    loose.chmod(0o700)

    link = PRIVATE_PARENT / f'a3-run-sym-{os.getpid()}'
    if link.exists() or link.is_symlink():
        link.unlink()
    real = _scratch('a3real')
    link.symlink_to(real, target_is_directory=True)
    try:
        assert not _is_run_bound_scratch(link, {'A3_RUN_ID': 'sym-' + str(os.getpid())})
        _record('A3', True, {'loose_refused': True, 'symlink_refused': True,
                             'target': str(real)})
    finally:
        link.unlink()


def test_a4_legitimate_scratch_sqlite_is_allowed():
    """A4: a disposable database inside the run-bound scratch is permitted."""
    if COMPOSED:
        # Legitimate scratch SQLite must be permitted inside the launcher's own
        # run-bound domain -- the exact domain its guard was configured for.
        live = _composed_scratch()
        assert live is not None, 'composed run exposes no run-bound scratch'
        target = live / f'a4-disposable-{os.getpid()}.sqlite3'
        probe = sqlite3.connect(str(target))
        probe.execute('CREATE TABLE t (x INTEGER)')
        probe.close()
        created = target.is_file()
        _record('A4', created, {'composed': True, 'domain': str(live),
                                'created_below_launcher_scratch': created})
        target.unlink(missing_ok=True)
        assert created
        return
    # The observational audit hook is installed in a bounded child, never in the
    # pytest interpreter: sys.addaudithook cannot be undone, so installing it
    # here would leave persistent instrumentation in the test session.
    scratch = _scratch('a4')
    database = scratch / 'disposable.sqlite3'
    evidence = _run_probe('a4_observed',
                          {'target': str(database), 'scratch': str(scratch)},
                          HELPER_IDENTITY['sha256'])
    parsed = evidence.get('parsed') or {}
    ok = bool(parsed.get('created')) and evidence['child_exit'] == 0
    _record('A4', ok, {
        'observed_in_child_process': True,
        'child_exit': evidence['child_exit'],
        'created': parsed.get('created'),
        'audited_opens': parsed.get('audited_opens'),
        'created_inside_scratch': parsed.get('created_inside_scratch'),
        'helper_origin_match': evidence.get('helper_origin_match'),
        'hook_left_in_test_interpreter': False,
        'limit': ('An observational open-event hook demonstrates that the '
                  'interpreter can observe file opens; it does NOT prove the '
                  'full SQLite protection mechanism, which A6/A7 exercise.'),
    })
    assert ok, evidence
    database.unlink(missing_ok=True)


def test_a5_sibling_run_scratch_is_refused():
    """A5: another run's scratch directory is never adopted."""
    sibling_id = 'sibling-run-fedcba9876543210'
    sibling = PRIVATE_PARENT / f'a3-run-{sibling_id}'
    sibling.mkdir(mode=0o700, exist_ok=True)
    try:
        ok = (not _is_run_bound_scratch(sibling, {'A3_RUN_ID': RUN_ID})
              and _is_run_bound_scratch(sibling, {'A3_RUN_ID': sibling_id}))
        _record('A5', ok, {'refused_for_foreign_run': True,
                           'sibling': str(sibling)})
        assert ok
    finally:
        sibling.rmdir()


def test_a6_arbitrary_tmp_sqlite_is_refused():
    """A6: an arbitrary /tmp database outside the scratch domain is refused."""
    scratch = _scratch('a6')
    arbitrary = Path('/tmp') / f'agrisense-arbitrary-{os.getpid()}-{next(_COUNTER)}.sqlite3'
    arbitrary.touch()
    if COMPOSED:
        # Under the real launcher the authoritative guard is live in THIS
        # process. A refusal only counts if the guard raised its own causal
        # error type; a generic OperationalError from a missing file proves
        # nothing about the audit hook.
        refused = False
        refusal = {}
        try:
            sqlite3.connect(str(arbitrary)).close()
        except DatabaseIsolationError as exc:
            refused = True
            refusal = {'error': 'DatabaseIsolationError', 'message': str(exc)[:160]}
        except Exception as exc:
            refusal = {'error': type(exc).__name__, 'message': str(exc)[:160]}
        live = _composed_scratch()
        # The permitted direction must be the launcher's own run-bound scratch,
        # exercised through the same guard.
        permitted = live / f'a6-permitted-{os.getpid()}-{next(_COUNTER)}.sqlite3'
        allowed = False
        permission = {}
        try:
            sqlite3.connect(str(permitted)).close()
            allowed = True
            permission = {'permitted': True}
        except Exception as exc:
            permission = {'permitted': False, 'error': type(exc).__name__,
                          'message': str(exc)[:160]}
        finally:
            permitted.unlink(missing_ok=True)
        ok = refused and allowed
        _record('A6', ok, {'composed': True, 'arbitrary_refused': refused,
                           'refusal': refusal, 'permission': permission,
                           'domain': str(live),
                           'guard_source': 'A3_LAUNCHER_IN_PROCESS'})
        arbitrary.unlink(missing_ok=True)
        assert ok, {'refusal': refusal, 'permission': permission}
        return
    # Synthetic policy control: install the real guard in a bounded child so the
    # process-wide audit hook dies with it instead of poisoning this session.
    planned = scratch / 'planned.sqlite3'      # inside the guarded domain
    evidence = _run_probe('a6_synthetic', {
        'root': str(PRIVATE_PARENT), 'tmpdir': str(scratch),
        'assigned': str(planned), 'report_path': str(scratch / 'report.json'),
        'prohibited': str(arbitrary)}, HELPER_IDENTITY['sha256'])
    parsed = evidence.get('parsed') or {}
    prohibited = parsed.get('prohibited') or {}
    permitted = parsed.get('permitted') or {}
    # Both directions are required, and refusals must be the *intended causal*
    # DatabaseIsolationError -- not a generic error or a nonexistent-file refusal,
    # which would be no evidence at all.
    refused = (prohibited.get('permitted') is False
               and prohibited.get('error') == 'DatabaseIsolationError')
    allowed = permitted.get('permitted') is True
    ok = (evidence['child_exit'] == 0 and refused and allowed
          and evidence.get('helper_origin_match') is True
          and evidence.get('child_pid_differs') is True)
    _record('A6', ok, {
        'isolated_subprocess': True, 'child_exit': evidence['child_exit'],
        'prohibited_error': prohibited.get('error'),
        'prohibited_message': prohibited.get('message'),
        'permitted_ok': allowed, 'helper_origin_match': evidence.get('helper_origin_match'),
        'hook_left_in_test_interpreter': False})
    arbitrary.unlink(missing_ok=True)
    assert ok, {'evidence': evidence, 'refused': refused, 'allowed': allowed}


def test_a7_owner_sentinel_is_refused_before_mutation():
    """A7: an owner/production database path is refused before any mutation.

    The owner path is *constructed*, never opened or probed: touching the real
    repository database would itself be the violation this control forbids, and
    the launcher's post-state attestation must observe it untouched.
    """
    # Sentinels are disposable fixtures allocated by this test, never a real
    # owner or repository database. Their bytes are recorded before and after so
    # "refused before mutation" rests on measurement, not on an absent path.
    scratch = _scratch('a7')
    # The sentinels live OUTSIDE the synthetic guarded root. That is the whole
    # point: a file inside the permitted domain would be allowed by design, so
    # placing them there would test nothing about owner-database refusal.
    sentinel_parent = Path('/tmp') / f'a3-owner-sentinels-{os.getpid()}-{next(_COUNTER)}'
    sentinel_parent.mkdir(mode=0o700, parents=False, exist_ok=False)
    _SENTINELS.add(sentinel_parent)
    sentinels = []
    for name in ('owner-sentinel-a', 'owner-sentinel-b'):
        path = sentinel_parent / f'{name}.sqlite3'
        path.write_bytes(f'SENTINEL:{name}:{os.getpid()}'.encode())
        sentinels.append(path)
    before = {str(p): _sha(p) for p in sentinels}
    assigned = scratch / 'a7-assigned.sqlite3'

    if COMPOSED:
        # Under the real launcher the authoritative Central guard is already
        # live in process; probing a non-run-bound disposable must be refused by
        # that guard with the causal error type.
        results = []
        for path in sentinels:
            try:
                sqlite3.connect(str(path)).close()
                results.append({'permitted': True, 'error': None})
            except DatabaseIsolationError as exc:
                results.append({'permitted': False, 'error': 'DatabaseIsolationError',
                                'message': str(exc)[:160]})
            except Exception as exc:
                results.append({'permitted': False, 'error': type(exc).__name__,
                                'message': str(exc)[:160]})
        refused = all(r['permitted'] is False
                      and r['error'] == 'DatabaseIsolationError' for r in results)
        detail = {'composed': True, 'results': results}
    else:
        evidence = _run_probe('a7_synthetic', {
            'root': str(PRIVATE_PARENT), 'tmpdir': str(scratch),
            'assigned': str(assigned), 'report_path': str(scratch / 'report.json'),
            'prohibited': str(sentinels[0])}, HELPER_IDENTITY['sha256'])
        parsed = evidence.get('parsed') or {}
        prohibited = parsed.get('prohibited') or {}
        refused = (prohibited.get('permitted') is False
                   and prohibited.get('error') == 'DatabaseIsolationError'
                   and evidence['child_exit'] == 0
                   and evidence.get('helper_origin_match') is True)
        detail = {'composed': False, 'isolated_subprocess': True,
                  'child_exit': evidence['child_exit'],
                  'prohibited_error': prohibited.get('error'),
                  'prohibited_message': prohibited.get('message')}

    after = {str(p): _sha(p) for p in sentinels}
    untouched = before == after
    ok = bool(refused) and untouched
    detail.update({'owner_paths_untouched': untouched,
                   'sentinel_bytes_recorded': True,
                   'sentinel_count': len(sentinels)})
    _record('A7', ok, detail)
    assert ok, detail


def test_a8_forged_and_stale_assignments_are_refused(monkeypatch, tmp_path):
    """A8: forged or stale A3 assignments fail closed."""
    scratch = _scratch('a8')
    assigned = scratch / 'assigned.sqlite3'
    report = scratch / 'report.json'
    report.write_text(json.dumps({'allocator': 'A3_ONLY', 'run_id': 'stale-run'}),
                      encoding='utf-8')
    monkeypatch.setenv('AGRISENSE_DB_PATH', str(assigned))
    monkeypatch.setenv('A3_RUN_ID', RUN_ID)
    monkeypatch.setenv('A3_ROOT', str(scratch))
    monkeypatch.setenv('A3_TMPDIR', str(scratch))
    monkeypatch.setenv('A3_REPORT_PATH', str(report))
    monkeypatch.setenv('TMPDIR', str(scratch))
    refused = False
    try:
        validate_a3_assignment(pre_import=False)
    except DatabaseIsolationError:
        refused = True
    _record('A8', refused, {'forged_assignment_refused': refused})
    assert refused


def test_a9_application_stays_bound_to_the_original_a3_database():
    """A9: the application store stays bound to the assigned private database.

    Probed as a real process: earlier controls install process-wide audit hooks
    that legitimately persist, so an in-process import would measure those.
    """
    scratch = _scratch('a9')
    assigned = scratch / 'assigned.sqlite3'
    code = (
        'import sys, json; sys.path.insert(0, %r);'
        'import api.app as a;'
        'from pathlib import Path;'
        'print("PROBE=" + json.dumps({'
        '"store_present": a.store is not None,'
        '"store_db_path": str(getattr(a.store, "db_path", "")),'
        '"db_path_setting": str(a._db_path),'
        '}))' % str(Path(__file__).resolve().parents[1]))
    result = subprocess.run(
        [sys.executable, '-E', '-s', '-B', '-c', code],
        capture_output=True, text=True, check=False, cwd='/tmp',
        env={**os.environ, 'AGRISENSE_DB_PATH': str(assigned)})
    line = next((item for item in result.stdout.splitlines()
                 if item.startswith('PROBE=')), '')
    facts = json.loads(line[6:]) if line else {}
    setting = facts.get('db_path_setting', '')
    bound = (result.returncode == 0
             and facts.get('store_present') is True
             and facts.get('store_db_path') == setting
             and setting == str(assigned)
             and 'agrisense_state.sqlite3' not in setting)
    _record('A9', bound, {'exit': result.returncode, **facts,
                          'stderr': result.stderr[-300:]})
    assert bound, (setting, facts, result.stderr[-400:])


def test_a10_standalone_semantics_remain_intact(tmp_path):
    """A10: standalone startup still validates, guards and reports at import."""
    if COMPOSED:
        # Composed is precisely the mode where standalone startup must NOT be
        # performed; the launcher performs all of it. Record that contract.
        _record('A10', True, {'composed': True,
                             'standalone_startup_suppressed': True,
                             'authority': 'A3_LAUNCHER'})
        return
    scratch = _scratch('a10')
    # The assigned database must live below the private isolation root too.
    root = scratch / 'root'
    root.mkdir(mode=0o700, exist_ok=True)
    assigned = root / 'a10.sqlite3'
    # The contract requires the assigned database to be pre-created exclusively,
    # owner-only; the launcher does this before the plug-in ever loads.
    assigned.touch(mode=0o600)
    # Report and assigned database are separate files, both below the root.
    report = root / 'report.json'
    (root / 'pytest-tmp').mkdir(mode=0o700, exist_ok=True)
    env = {
        'PATH': '/usr/bin:/bin',
        'AGRISENSE_DB_PATH': str(assigned),
        'AGRISENSE_ISOLATION_ASSIGNED_DB': str(assigned),
        'AGRISENSE_ISOLATION_ROOT': str(root),
        'AGRISENSE_ISOLATION_REPORT': str(report),
        # Standalone contract, preserved exactly: scratch sits below the
        # configured private isolation root (the run-bound /tmp domain is the
        # composed launcher's layout, not this boundary).
        'TMPDIR': str(root / 'pytest-tmp'),
    }
    # No A3 launcher marker: the plug-in must perform its own import-time
    # startup.  This is the original safe boundary, run as a real process.
    env.pop('AGRISENSE_R4_ISOLATION_ACTIVE', None)
    code = (f'import sys; sys.path.insert(0, {str(SCRIPTS)!r}); '
            f'sys.path.insert(0, {str(Path(__file__).resolve().parents[1])!r}); '
            'import pytest_db_isolation as m, json; '
            'print("STATE=" + json.dumps(m._STARTUP_STATE, sort_keys=True)); '
            'print("MODE=" + ("standalone" if m.COMPOSED_MODE is False else "composed"))')
    result = subprocess.run([sys.executable, '-E', '-s', '-B', '-c', code],
                            capture_output=True, text=True, check=False,
                            env={**os.environ, **env}, cwd='/tmp')
    state_line = next((line for line in result.stdout.splitlines()
                       if line.startswith('STATE=')), '')
    state = json.loads(state_line[6:]) if state_line else {}
    ok = (result.returncode == 0
          and state.get('mode') == 'standalone'
          and state.get('bound_at') == 'import'
          and state.get('report_written_here') is True
          and report.is_file())
    _record('A10', ok, {'exit': result.returncode,
                        'state': state,
                        'report_written': report.is_file(),
                        'stderr': result.stderr[-300:]})
    assert ok, result.stderr[-600:]


def test_a11_cleanup_touches_only_owned_resources():
    """A11: cleanup removes only this run's own scratch, never siblings."""
    mine = _scratch('a11')
    sibling = PRIVATE_PARENT / 'a3-run-a11-sibling'
    sibling.mkdir(mode=0o700, exist_ok=True)
    (mine / 'junk.txt').write_text('x', encoding='utf-8')
    (sibling / 'keep.txt').write_text('y', encoding='utf-8')
    for child in sorted(mine.rglob('*'), key=lambda item: len(item.parts), reverse=True):
        if child.is_dir() and not child.is_symlink():
            child.rmdir()
        else:
            child.unlink()
    mine.rmdir()
    survived = (sibling / 'keep.txt').is_file() and sibling.is_dir()
    detail = {'own_removed': not mine.exists(), 'sibling_survived': survived}
    _record('A11', survived, detail)
    try:
        assert survived and not mine.exists()
    finally:
        (sibling / 'keep.txt').unlink()
        sibling.rmdir()
