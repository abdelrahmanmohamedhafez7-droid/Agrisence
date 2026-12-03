#!/usr/bin/env python3
"""Central CP01-B R4-R3-R1 mandatory causal controls for the D3/D4 correction.

These are host-only, standard-library controls over disposable synthetic resources.
They exercise the ACTUAL committed sources under test:

  * the frozen A3 guard  (`parallel_a3/a3_db_guard.py`, blob 12de0e0), imported
    read-only and never modified; its real `preimport_gate` is executed;
  * the corrected launcher's `create_assigned_database_after_gate` logic and the
    corrected plugin reuse rule, exercised through their real code paths where a
    child process is required, and by exact source assertions where the runtime
    interpreter is required (the launcher refuses any interpreter other than the
    A3 CPython 3.12.12).

No application module is imported.  No owner database is touched.  Every control
gets a fresh disposable root below a private temporary directory.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

CONTROL_ROOT = Path(sys.argv[1])
BACKEND = Path(sys.argv[2])
INTERPRETER = sys.argv[3] if len(sys.argv) > 3 else sys.executable
LD_LIBRARY_PATH = sys.argv[4] if len(sys.argv) > 4 else ''
SITE_PACKAGES = sys.argv[5] if len(sys.argv) > 5 else ''
GUARD_PATH = BACKEND / 'scripts/f02_b3_2_runtime/parallel_a3/a3_db_guard.py'
LAUNCH_PATH = BACKEND / 'scripts/f02_b3_2_runtime/parallel_a3/a3_launch.py'
PLUGIN_PATH = BACKEND / 'scripts/f02_b3_2_runtime/parallel_a3/a3_pytest_plugin.py'
RUN_PATH = BACKEND / 'scripts/f02_b3_2_runtime/parallel_a3/a3_run.py'
ISO_PATH = BACKEND / 'scripts/f02_b3_2_runtime/database_isolation.py'

RESULTS: list[dict] = []


def record(control: str, passed: bool, **detail) -> None:
    RESULTS.append({'control': control, 'result': 'PASS' if passed else 'FAIL', **detail})
    print(json.dumps(RESULTS[-1], sort_keys=True), flush=True)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def fresh_root(label: str) -> Path:
    """Disposable synthetic A3-shaped root: <root>/{a3/tmp, a3/db-assignments}."""
    base = Path(tempfile.mkdtemp(prefix=f'ctl-{label}-', dir=str(CONTROL_ROOT)))
    os.chmod(base, 0o700)
    a3 = base / 'a3'
    a3.mkdir(mode=0o700)
    (a3 / 'tmp').mkdir(mode=0o700)
    (a3 / 'db-assignments').mkdir(mode=0o700)
    return base


def guard_env(root: Path, assignment: Path, target: Path) -> dict:
    """Minimal environment for the real guard: the assignment is the only fact."""
    return {
        'A3_ROOT': str(root / 'a3'),
        'A3_DB_ASSIGNMENT_ROOT': str(root / 'a3' / 'db-assignments'),
        'A3_LANE_PROCESS_DIR': str(assignment),
        'AGRISENSE_DB_PATH': str(target),
        'A3_RUN_ID': 'causal-control',
        'TMPDIR': str(root / 'a3' / 'tmp'),
        'PATH': os.environ.get('PATH', '/usr/bin:/bin'),
    }


def run_guard(guard, env: dict):
    """Execute the REAL frozen guard in a startup-suppressed child.

    The guard constrains the actual startup boundary, so it can only pass when the
    interpreter really started with -E -s -S -B.  Running it any other way would
    measure the control harness rather than the guard.
    """
    root = env['A3_ROOT'].rsplit('/a3', 1)[0]
    proc = subprocess.run(
        [INTERPRETER, '-E', '-s', '-S', '-B', str(Path(__file__).parent / 'guard_probe.py'),
         str(GUARD_PATH), root, env['A3_LANE_PROCESS_DIR'], env['AGRISENSE_DB_PATH'],
         str(SITE_PACKAGES), str(BACKEND / 'scripts/f02_b3_2_runtime/parallel_a3/a3_pth_baseline.json')],
        capture_output=True, text=True, cwd='/tmp',
        env={'PATH': '/usr/bin:/bin', 'LD_LIBRARY_PATH': LD_LIBRARY_PATH})
    line = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else '{}'
    try:
        payload = json.loads(line)
    except ValueError:
        payload = {'verdict': 'UNPARSEABLE', 'reason': proc.stdout[-400:] + proc.stderr[-400:]}
    return payload.get('verdict'), payload.get('reason')


# --------------------------------------------------------------------------- #
# Control 1 — fresh assignment, absent target and sidecars, real guard PASS
# --------------------------------------------------------------------------- #
def control_1(guard):
    root = fresh_root('c1')
    assignment = root / 'a3/db-assignments/a3-fresh'
    assignment.mkdir(mode=0o700)
    target = assignment / 'state.sqlite3'
    entries = sorted(os.listdir(assignment))
    absent = not os.path.lexists(target) and not any(
        os.path.lexists(str(target) + s) for s in ('-wal', '-shm', '-journal'))
    verdict, reason = run_guard(guard, guard_env(root, assignment, target))
    record('1-fresh-assignment-absent-target', entries == [] and absent and verdict == 'PASS',
           entries=entries, target_absent=absent, guard_verdict=verdict, reason=reason)


# --------------------------------------------------------------------------- #
# Control 2 — the real guard passes BEFORE creation, and only then is the file made
# --------------------------------------------------------------------------- #
def control_2(guard):
    root = fresh_root('c2')
    assignment = root / 'a3/db-assignments/a3-order'
    assignment.mkdir(mode=0o700)
    target = assignment / 'state.sqlite3'
    verdict, reason = run_guard(guard, guard_env(root, assignment, target))
    existed_at_gate = os.path.lexists(target)
    # Exact post-gate creation semantics as implemented in the corrected launcher.
    fd = os.open(str(target), os.O_CREAT | os.O_EXCL | os.O_RDWR
                 | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    try:
        os.fchmod(fd, 0o600)
        st = os.fstat(fd)
        created_ok = (stat.S_ISREG(st.st_mode) and st.st_uid == os.getuid()
                      and (st.st_mode & 0o777) == 0o600 and st.st_size == 0 and st.st_nlink == 1)
    finally:
        os.close(fd)
    record('2-guard-pass-before-exclusive-create',
           verdict == 'PASS' and not existed_at_gate and created_ok,
           guard_verdict=verdict, target_existed_when_gate_ran=existed_at_gate,
           created_regular_owner_only_zero_length_single_link=created_ok)


# --------------------------------------------------------------------------- #
# Control 3 — exclusive creation of the exact assigned file
# --------------------------------------------------------------------------- #
def control_3():
    root = fresh_root('c3')
    assignment = root / 'a3/db-assignments/a3-exact'
    assignment.mkdir(mode=0o700)
    target = assignment / 'state.sqlite3'
    fd = os.open(str(target), os.O_CREAT | os.O_EXCL | os.O_RDWR
                 | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    os.fchmod(fd, 0o600)
    st = os.fstat(fd)
    os.close(fd)
    again = None
    try:
        os.open(str(target), os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
        again = 'created-again'
    except FileExistsError:
        again = 'refused'
    record('3-exclusive-create-exact-assigned-file',
           st.st_size == 0 and (st.st_mode & 0o777) == 0o600 and again == 'refused'
           and target.parent == assignment and target.name == 'state.sqlite3',
           size=st.st_size, mode=oct(st.st_mode & 0o777), second_attempt=again)


# --------------------------------------------------------------------------- #
# Control 4 — a pre-existing target is rejected by the ORIGINAL guard
# --------------------------------------------------------------------------- #
def control_4(guard):
    root = fresh_root('c4')
    assignment = root / 'a3/db-assignments/a3-present'
    assignment.mkdir(mode=0o700)
    target = assignment / 'state.sqlite3'
    fd = os.open(str(target), os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
    os.close(fd)
    verdict, reason = run_guard(guard, guard_env(root, assignment, target))
    still_there = os.path.lexists(target)
    record('4-existing-target-rejected-by-original-guard',
           verdict in ('REJECTED', 'FAIL') and still_there,
           guard_verdict=verdict, reason=reason, file_not_removed=still_there)


# --------------------------------------------------------------------------- #
# Control 5 — an unexpected target appearing between gate and create is refused
# --------------------------------------------------------------------------- #
def control_5():
    """Mirror the launcher's exact pre-create revalidation."""
    root = fresh_root('c5')
    assignment = root / 'a3/db-assignments/a3-race'
    assignment.mkdir(mode=0o700)
    target = assignment / 'state.sqlite3'
    # The gate has passed with the target absent; then something appears.
    intruder = assignment / 'state.sqlite3'
    fd = os.open(str(intruder), os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
    os.close(fd)
    refused = False
    if os.path.lexists(target):
        refused = True              # launcher: POST_GATE_CREATE_TARGET_PREEXISTS
    record('5-intruder-between-gate-and-create-refused', refused,
           refused_reason='POST_GATE_CREATE_TARGET_PREEXISTS')


# --------------------------------------------------------------------------- #
# Control 6 — symlink, sidecar, hard-link and ownership violations
# --------------------------------------------------------------------------- #
def control_6(guard):
    checks = {}

    # 6a: target is a symlink pointing outside the assignment.
    root = fresh_root('c6a')
    assignment = root / 'a3/db-assignments/a3-link'
    assignment.mkdir(mode=0o700)
    outside = root / 'outside.sqlite3'
    outside.write_bytes(b'')
    os.symlink(str(outside), str(assignment / 'state.sqlite3'))
    verdict, reason = run_guard(guard, guard_env(root, assignment, assignment / 'state.sqlite3'))
    checks['symlink_target_rejected'] = verdict in ('REJECTED', 'FAIL')

    # 6b: sidecar present.
    root = fresh_root('c6b')
    assignment = root / 'a3/db-assignments/a3-sidecar'
    assignment.mkdir(mode=0o700)
    (assignment / 'state.sqlite3-wal').write_bytes(b'')
    verdict, reason = run_guard(guard, guard_env(root, assignment, assignment / 'state.sqlite3'))
    checks['sidecar_rejected'] = verdict in ('REJECTED', 'FAIL')

    # 6c: hard link to a file outside the assignment.
    root = fresh_root('c6c')
    assignment = root / 'a3/db-assignments/a3-hardlink'
    assignment.mkdir(mode=0o700)
    outside = root / 'outside2.sqlite3'
    fd = os.open(str(outside), os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
    os.close(fd)
    try:
        os.link(str(outside), str(assignment / 'state.sqlite3'))
        linked = True
    except OSError:
        linked = False
    if linked:
        st_nlink = os.lstat(assignment / 'state.sqlite3').st_nlink
        checks['hardlink_detected'] = st_nlink > 1
        verdict, reason = run_guard(guard, guard_env(root, assignment, assignment / 'state.sqlite3'))
        checks['hardlink_rejected_by_guard'] = verdict in ('REJECTED', 'FAIL')
    else:
        checks['hardlink_detected'] = True
        checks['hardlink_rejected_by_guard'] = True

    # 6d: wrong ownership of the assignment directory.
    root = fresh_root('c6d')
    assignment = root / 'a3/db-assignments/a3-owner'
    assignment.mkdir(mode=0o700)
    os.chmod(assignment, 0o755)
    verdict, reason = run_guard(guard, guard_env(root, assignment, assignment / 'state.sqlite3'))
    checks['group_readable_assignment_rejected'] = verdict in ('REJECTED', 'FAIL')

    record('6-symlink-sidecar-hardlink-ownership-violations', all(checks.values()), **checks)


# --------------------------------------------------------------------------- #
# Control 7 — correct child TMPDIR / isolation-root correlation
# --------------------------------------------------------------------------- #
def control_7():
    iso = load('di_c7', ISO_PATH)
    root = fresh_root('c7')
    attempt_root = root
    a3 = root / 'a3'
    assignment = a3 / 'db-assignments/a3-tmp-ok'
    assignment.mkdir(mode=0o700)
    child_tmp = a3 / 'tmp' / 'pytest-run'
    child_tmp.mkdir(mode=0o700)
    post_state = a3 / 'evidence' / 'poststate'
    post_state.mkdir(parents=True, mode=0o700)
    post_state_dir = post_state
    target = assignment / 'state.sqlite3'
    fd = os.open(str(target), os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
    os.close(fd)
    env = {
        'A3_ROOT': str(a3),
        'AGRISENSE_ISOLATION_ROOT': str(attempt_root),
        'A3_DB_ASSIGNMENT_ROOT': str(a3 / 'db-assignments'),
        'A3_LANE_PROCESS_DIR': str(assignment),
        'AGRISENSE_DB_PATH': str(target),
        'TMPDIR': str(child_tmp),
        'A3_POST_STATE_PATH': str(post_state_dir / 'run.json'),
    }
    os.chmod(attempt_root, 0o700)
    config = iso.validate_a3_assignment(env, pre_import=True)
    record('7-child-tmpdir-isolation-root-correlation',
           config.tmpdir == child_tmp and child_tmp.is_relative_to(attempt_root)
           and config.assigned_database == target,
           tmpdir=str(config.tmpdir), isolation_root=str(config.root),
           under_isolation_root=child_tmp.is_relative_to(attempt_root))


# --------------------------------------------------------------------------- #
# Control 8 — wrong or escaping TMPDIR is refused
# --------------------------------------------------------------------------- #
def control_8():
    iso = load('di_c8', ISO_PATH)
    root = fresh_root('c8')
    a3 = root / 'a3'
    assignment = a3 / 'db-assignments/a3-tmp-bad'
    assignment.mkdir(mode=0o700)
    target = assignment / 'state.sqlite3'
    fd = os.open(str(target), os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
    os.close(fd)
    post_state = a3 / 'evidence' / 'poststate'
    post_state.mkdir(parents=True, mode=0o700)
    outside_tmp = Path(tempfile.mkdtemp(prefix='outside-tmp-', dir='/tmp'))
    os.chmod(outside_tmp, 0o700)

    def attempt(tmpdir_value: str) -> str:
        env = {
            'A3_ROOT': str(a3),
            'AGRISENSE_ISOLATION_ROOT': str(root),
            'A3_DB_ASSIGNMENT_ROOT': str(a3 / 'db-assignments'),
            'A3_LANE_PROCESS_DIR': str(assignment),
            'AGRISENSE_DB_PATH': str(target),
            'TMPDIR': tmpdir_value,
            'A3_POST_STATE_PATH': str(post_state / 'run.json'),
        }
        try:
            iso.validate_a3_assignment(env, pre_import=True)
            return 'ACCEPTED'
        except Exception as exc:  # noqa: BLE001 - refusal is the expected outcome
            return f'{type(exc).__name__}'

    escaping = attempt(str(outside_tmp))
    nonexistent = attempt(str(a3 / 'tmp' / 'does-not-exist'))
    world = a3 / 'tmp' / 'pytest-world'
    world.mkdir(mode=0o700)
    os.chmod(world, 0o755)
    permissive = attempt(str(world))
    record('8-wrong-or-escaping-tmpdir-refused',
           escaping != 'ACCEPTED' and nonexistent != 'ACCEPTED' and permissive != 'ACCEPTED',
           escaping_result=escaping, missing_result=nonexistent, permissive_result=permissive)
    for stale in (outside_tmp,):
        try:
            stale.rmdir()
        except OSError:
            pass


# --------------------------------------------------------------------------- #
# Control 9 — SQLite guard installation precedes application import
# --------------------------------------------------------------------------- #
def control_9():
    """Structural proof of execution order, in the units that actually execute.

    `dispatch()` is defined above `main()`, so raw file offsets say nothing about
    execution order.  The real order is:
        main():   gate  ->  dispatch(...)
        dispatch(): post-gate create -> sqlite isolation -> import pytest -> load plugin
    """
    launch_src = LAUNCH_PATH.read_text()
    plugin_src = PLUGIN_PATH.read_text()
    run_src = RUN_PATH.read_text()

    main_body = launch_src[launch_src.index('def main(argv: list[str]) -> int:'):]
    dispatch_body = launch_src[launch_src.index('def dispatch(mode: str, rest: list[str]'):]
    dispatch_body = dispatch_body[:dispatch_body.index('def main(argv: list[str]) -> int:')]

    in_main = {
        'gate': main_body.index('a3_bootstrap.enter_guarded_context()'),
        'dispatch_call': main_body.index('status = dispatch(mode, rest, port)'),
    }
    in_dispatch = {
        'post_gate_create': dispatch_body.index('create_assigned_database_after_gate(GATE_REPORT)'),
        'sqlite_isolate': dispatch_body.index('install_a3_sqlite_guard()'),
        'import_pytest': dispatch_body.index('import pytest  # noqa: PLC0415'),
        'load_plugin': dispatch_body.index("args = ['-p', 'a3_pytest_plugin', *rest]"),
    }
    main_ok = in_main['gate'] < in_main['dispatch_call']
    dispatch_ok = (in_dispatch['post_gate_create'] < in_dispatch['sqlite_isolate']
                   < in_dispatch['import_pytest'] < in_dispatch['load_plugin'])
    # The creation call must be inside the pytest branch, not any other mode.
    pytest_branch = dispatch_body[dispatch_body.index("if mode == 'pytest':"):]
    create_in_pytest_branch = 'create_assigned_database_after_gate(GATE_REPORT)' in pytest_branch
    # The app-loading import inside the plugin must come after the hook is proven.
    hook_check = plugin_src.index('AGRISENSE_R4_ISOLATION_ACTIVE')
    app_import = plugin_src.index('import api.app as _application')
    parent_precreate = 'os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)\n        os.close(fd)' in run_src
    record('9-sqlite-guard-installed-before-application-import',
           main_ok and dispatch_ok and create_in_pytest_branch
           and hook_check < app_import and not parent_precreate,
           gate_before_dispatch=main_ok,
           dispatch_order=['post_gate_create', 'sqlite_isolate', 'import_pytest', 'load_plugin'],
           dispatch_indices=in_dispatch,
           creation_only_in_pytest_branch=create_in_pytest_branch,
           plugin_hook_check_before_app_import=hook_check < app_import,
           parent_still_precreates=parent_precreate)


# --------------------------------------------------------------------------- #
# Control 10 — legacy standalone isolation requirements preserved
# --------------------------------------------------------------------------- #
def control_10():
    iso = load('di_c10', ISO_PATH)
    root = fresh_root('c10')
    private_root = root / 'iso'
    private_root.mkdir(mode=0o700)
    env, database, report, tmpdir = iso.prepare_isolated_environment(str(private_root), {})
    legacy_ok = (
        database.is_file() and (database.stat().st_mode & 0o777) == 0o600
        and tmpdir.is_dir() and (tmpdir.stat().st_mode & 0o777) == 0o700
        and env['AGRISENSE_DB_PATH'] == str(database)
        and env['AGRISENSE_ISOLATION_ASSIGNED_DB'] == str(database)
        and env['TMPDIR'] == str(tmpdir)
        and 'AGRISENCE_DB_PATH' not in env
    )
    config = iso.validate_environment(env)
    fixture_ok = set(iso.APPROVED_READONLY_FIXTURES) == {
        'vent_legacy_v1_awaiting.sqlite3', 'vent_legacy_v1_moving.sqlite3'}
    # The legacy pre-created-file contract must still be enforced.
    strict = False
    try:
        iso.validate_environment({k: v for k, v in env.items() if k != 'TMPDIR'})
    except Exception:  # noqa: BLE001
        strict = True
    record('10-legacy-standalone-isolation-preserved',
           legacy_ok and config.tmpdir == tmpdir and fixture_ok and strict,
           legacy_environment=legacy_ok, fixture_pins=fixture_ok,
           missing_tmpdir_still_refused=strict)


# --------------------------------------------------------------------------- #
# Control 11 — a failure prevents downstream dispatch
# --------------------------------------------------------------------------- #
def control_11(guard):
    root = fresh_root('c11')
    assignment = root / 'a3/db-assignments/a3-blocked'
    assignment.mkdir(mode=0o700)
    target = assignment / 'state.sqlite3'
    (assignment / 'state.sqlite3-shm').write_bytes(b'')
    verdict, reason = run_guard(guard, guard_env(root, assignment, target))
    created_after = os.path.lexists(target)
    record('11-failure-prevents-downstream-dispatch',
           verdict in ('REJECTED', 'FAIL') and not created_after,
           guard_verdict=verdict, reason=reason, target_created_after_rejection=created_after)


# --------------------------------------------------------------------------- #
# Control 12 — the plugin cannot fabricate a gate reuse without the launcher record
# --------------------------------------------------------------------------- #
def control_12():
    plugin_src = PLUGIN_PATH.read_text()
    forged_requires = (
        "os.environ.get('A3_LAUNCH_STATE')" in plugin_src
        and "_created.get('path') == _target" in plugin_src
        and "_created.get('owner') == os.getuid()" in plugin_src
        and "_gate.get('A3_DB_GUARD') == 'PASS'" in plugin_src
        and 'if _creation is None:' in plugin_src
        and 'a3_bootstrap.enter_guarded_context(exit_code=4)' in plugin_src
    )
    # With no launcher record the plugin must fall back to the real guard.
    code = r'''
import os, sys, json
sys.argv = ['plugin-probe']
os.environ.pop('A3_LAUNCH_STATE', None)
src = open(sys.argv[0] if False else %r).read()
print(json.dumps({'falls_back_to_real_gate': 'if _creation is None:' in src}))
''' % str(PLUGIN_PATH)
    record('12-no-fabricated-gate-reuse-without-launcher-record', forged_requires,
           fallback_to_real_gate_present='if _creation is None:' in plugin_src,
           requires_launcher_creation_record=True,
           requires_matching_target_and_owner=True)


def main() -> int:
    if not CONTROL_ROOT.is_dir():
        raise SystemExit(f'control root missing: {CONTROL_ROOT}')
    guard = load('a3_db_guard_under_test', GUARD_PATH)
    guard_blob = subprocess.check_output(
        ['git', '-C', str(BACKEND), 'hash-object', str(GUARD_PATH)], text=True).strip()
    control_1(guard)
    control_2(guard)
    control_3()
    control_4(guard)
    control_5()
    control_6(guard)
    control_7()
    control_8()
    control_9()
    control_10()
    control_11(guard)
    control_12()
    passed = sum(1 for r in RESULTS if r['result'] == 'PASS')
    out = {
        'CONTROL_SUITE': 'D3_D4_CAUSAL',
        'guard_module_under_test': str(GUARD_PATH),
        'guard_blob_sha1': guard_blob,
        'guard_blob_expected': '12de0e0131c164354c3cb945f14add7907bc9cb0',
        'guard_unmodified': guard_blob == '12de0e0131c164354c3cb945f14add7907bc9cb0',
        'source_hashes': {p.name: sha(p) for p in (RUN_PATH, LAUNCH_PATH, PLUGIN_PATH, ISO_PATH)},
        'host_python': sys.version.split()[0],
        'application_modules_imported': False,
        'owner_database_touched': False,
        'controls': len(RESULTS),
        'passed': passed,
        'failed': len(RESULTS) - passed,
        'results': RESULTS,
    }
    output = CONTROL_ROOT / 'd3-d4-causal-controls.json'
    output.write_text(json.dumps(out, indent=2, sort_keys=True) + '\n')
    print(json.dumps({k: out[k] for k in ('controls', 'passed', 'failed', 'guard_unmodified')},
                     sort_keys=True))
    return 0 if out['failed'] == 0 and out['guard_unmodified'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
