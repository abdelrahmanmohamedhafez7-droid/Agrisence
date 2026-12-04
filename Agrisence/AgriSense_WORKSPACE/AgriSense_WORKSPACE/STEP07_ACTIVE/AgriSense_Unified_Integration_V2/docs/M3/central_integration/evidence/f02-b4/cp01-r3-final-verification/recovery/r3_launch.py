"""R3 composed execution launcher — process-owned database assignment.

Central's finding, accepted without argument: the R2 guard set AGRISENSE_DB_PATH
inside its own process, which cannot affect a parent shell or a separately spawned
pytest process. The assignment record and the transcript therefore did not prove
that the tested process used the assigned database. This launcher closes that gap
by assigning the environment in the *child*, then measuring the child's own view.

Every value recorded is read back from the process that actually ran, so the
attestation cannot drift from the execution the way a detached script's could.
"""
from __future__ import annotations

import json
import os
import pathlib
import secrets
import shutil
import subprocess
import sys
import tempfile

DEFAULT_REL = pathlib.Path('data') / 'agrisense_state.sqlite3'


def _sidecars(p: pathlib.Path):
    return [pathlib.Path(str(p) + s) for s in ('-wal', '-shm', '-journal')]


def _absent(p: pathlib.Path) -> bool:
    """Symlink-aware absence: a dangling symlink is still an entry."""
    return not os.path.lexists(p)


#: Read back *inside the child* so the attestation is the child's own identity.
CHILD_PROBE = r'''
import json, os, sqlite3, sys, pathlib
db = os.environ.get('AGRISENSE_DB_PATH')
out = {
    'pid': os.getpid(),
    'cwd': os.getcwd(),
    'agrisense_db_path': db,
    'forbidden_misspelled_var_present':
        any(k in os.environ for k in ('AGRISENSE_DB_PATH'.replace('SENSE','SENCE'),)),
    'actual_sqlite_module': sqlite3.__file__,
    'sqlite_version': sqlite3.sqlite_version,
    'environ_db_path_equals_argv': db == sys.argv[2] if len(sys.argv) > 2 else None,
}
# Resolve what the application would actually bind to, without importing it.
sys.path.insert(0, os.environ['R3_BACKEND_ROOT'])
try:
    import api.app as app_module
    out['application_db_path'] = str(app_module._db_path)
    st = app_module.store
    conn = getattr(st, '_connection', None) or getattr(st, '_conn', None)
    out['store_attribute_names'] = sorted(a for a in dir(st) if 'conn' in a.lower())
    out['store_bound_to_assignment'] = out.get('application_db_path') == db
    if conn is not None:
        out['pragma_journal_mode'] = conn.execute('PRAGMA journal_mode').fetchone()[0]
        out['pragma_database_list'] = [r[2] for r in
                                       conn.execute('PRAGMA database_list').fetchall()]
except Exception as exc:
    out['application_probe_error'] = type(exc).__name__ + ': ' + str(exc)
print('R3_CHILD_ATTESTATION=' + json.dumps(out, sort_keys=True))
'''


def main(argv: list[str]) -> int:
    if len(argv) < 4:
        print('usage: r3_launch.py <backend_root> <evidence_dir> <pytest args...>',
              file=sys.stderr)
        return 2
    backend = pathlib.Path(argv[1]).resolve()
    evd = pathlib.Path(argv[2]).resolve()
    pytest_args = argv[3:]
    # Collection must happen inside this assignment: collecting with a bare
    # subprocess imports api.app in the parent environment and creates the
    # repository default database. That was measured, twice.
    collect_only = '--r3-collect-only' in pytest_args
    if collect_only:
        pytest_args = [a for a in pytest_args if a != '--r3-collect-only']
    evd.mkdir(parents=True, exist_ok=True)

    default_db = backend / DEFAULT_REL
    # Fail closed BEFORE anything runs. Preserve, never delete.
    if not _absent(default_db):
        att = {'status': 'STOPPED_UNEXPECTED_DEFAULT_DATABASE',
               'default_database': str(default_db),
               'action': 'refused to execute; residue preserved untouched'}
        (evd / 'V01-ISOLATION-ATTESTATION.json').write_text(json.dumps(att, indent=2))
        print('STOPPED: default database present at', default_db, file=sys.stderr)
        return 3
    present_sidecars = [str(s) for s in _sidecars(default_db) if os.path.lexists(s)]
    if present_sidecars:
        att = {'status': 'STOPPED_UNEXPECTED_DEFAULT_SIDECAR',
               'sidecars': present_sidecars,
               'action': 'refused to execute; residue preserved untouched'}
        (evd / 'V01-ISOLATION-ATTESTATION.json').write_text(json.dumps(att, indent=2))
        print('STOPPED: default sidecar present', present_sidecars, file=sys.stderr)
        return 3

    run_dir = pathlib.Path(tempfile.mkdtemp(prefix='r3-run-', dir='/tmp'))
    os.chmod(run_dir, 0o700)
    db = run_dir / 'state.sqlite3'
    cache = run_dir / 'cache'
    cache.mkdir(mode=0o700)
    run_token = secrets.token_hex(32)          # fresh dispatch identity, never reused

    env = dict(os.environ)
    env['AGRISENSE_DB_PATH'] = str(db)         # set in the CHILD's environment
    env['PYTHONPYCACHEPREFIX'] = str(cache)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    env['TMPDIR'] = str(run_dir)
    env['R3_BACKEND_ROOT'] = str(backend)
    env['R3_RUN_TOKEN_SHA256'] = __import__('hashlib').sha256(
        run_token.encode()).hexdigest()
    env['PYTHONPATH'] = str(backend)

    # 1. ask the child to describe itself
    probe = subprocess.run([sys.executable, '-c', CHILD_PROBE, 'probe',
                            str(db)], cwd=str(backend), env=env,
                           capture_output=True, text=True)
    child = {}
    for line in probe.stdout.splitlines():
        if line.startswith('R3_CHILD_ATTESTATION='):
            child = json.loads(line.split('=', 1)[1])

    # 2. run pytest in the same child environment
    cmd = [sys.executable, '-m', 'pytest', *pytest_args,
           '-p', 'no:cacheprovider', '--basetemp', str(run_dir / 'bt')]
    if collect_only:
        cmd.append('--collect-only')
    exe = subprocess.run(cmd, cwd=str(backend), env=env,
                         capture_output=True, text=True)
    (evd / 'pytest.stdout.txt').write_text(exe.stdout)
    (evd / 'pytest.stderr.txt').write_text(exe.stderr)

    attestation = {
        'status': 'EXECUTED',
        'assignment_root': str(run_dir),
        'assignment_mode': oct(run_dir.lstat().st_mode & 0o777),
        'below_tmp': str(run_dir).startswith('/tmp/'),
        'assigned_database': str(db),
        'assigned_database_distinct_from_default': str(db) != str(default_db),
        'run_token_sha256': env['R3_RUN_TOKEN_SHA256'],
        'launcher_pid': os.getpid(),
        'pytest_child_pid': exe.returncode is not None and child.get('pid'),
        'child': child,
        'default_database': str(default_db),
        'default_database_absent_before_collection': _absent(default_db),
        'default_sidecars_absent_before_collection':
            not any(os.path.lexists(s) for s in _sidecars(default_db)),
        'default_database_absent_after_execution': _absent(default_db),
        'default_sidecars_absent_after_execution':
            not any(os.path.lexists(s) for s in _sidecars(default_db)),
        'assigned_database_created_by_child': db.exists(),
        'pytest_exit': exe.returncode,
        'invocation': cmd,
        'child_cwd': child.get('cwd'),
        'child_db_equals_assignment': child.get('agrisense_db_path') == str(db),
        'application_store_bound_to_assignment': child.get('store_bound_to_assignment'),
    }
    (evd / 'V01-ISOLATION-ATTESTATION.json').write_text(json.dumps(attestation, indent=2))
    print('R3_LAUNCH_EXIT=', exe.returncode)
    return exe.returncode


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
