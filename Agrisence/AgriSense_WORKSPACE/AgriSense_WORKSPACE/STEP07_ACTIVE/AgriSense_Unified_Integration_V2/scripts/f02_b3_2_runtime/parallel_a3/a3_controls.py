"""A3 finite safety-control suite for the guarded execution boundary.

Everything here uses *safe synthetic stand-ins*: temporary assignment roots,
temporary backend stand-ins and disposable databases created under the A3 root.
No historical database, no protected destination and — critically — no real
``data/agrisense_state.sqlite3`` is created, opened or modified.

Each control asserts an exact exit status and, where applicable, the exact
rejection reason, so the suite proves causality rather than "something failed".

Coverage: the safety partitions required by the assignment — correct/forbidden
variable states, canonical paths, assignment presence/mismatch/sibling, protected
and default destinations, parent-root ownership/permissions/symlink safety
(Q3), parent/target/dangling symlinks, pre-existing targets and sidecars, pre-import
startup and .pth injection (Q2), application/store/PRAGMA agreement, child exit
propagation and missing/malformed/incomplete/failed post-state (Q1).
"""
from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[2]
A3_ROOT = Path(os.environ.get('A3_ROOT', '/home/user/agrisence-a3')).resolve()
GUARD = HERE / 'a3_db_guard.py'
WRAPPER = HERE / 'a3_run.py'
LAUNCHER = HERE / 'a3_launch.py'
PROBE = HERE / 'a3_probe.py'
F04_PROBE = HERE / 'a3_f04_probe.py'
PTH_BASELINE = HERE / 'a3_pth_baseline.json'
PY = sys.executable
# R1/F03: the trusted wrapper only accepts a startup-suppressed interpreter.
SUPPRESSED = ['-E', '-s', '-S', '-B']
CONTROL_ROOT = A3_ROOT / 'db-assignments' / 'controls'

results: list[dict] = []


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def record(name: str, ok: bool, detail: dict) -> None:
    results.append({'control': name, 'result': 'PASS' if ok else 'FAIL', **detail})
    print(f'[{ "PASS" if ok else "FAIL" }] {name} :: {json.dumps(detail, default=str)[:400]}',
          flush=True)


def fresh_dir(base: Path, name: str, mode: int = 0o700) -> Path:
    path = base / name
    if path.exists() or path.is_symlink():
        _rm(path)
    path.mkdir(parents=True)
    os.chmod(path, mode)
    return path


def _rm(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.exists():
        shutil.rmtree(path)


def guard_env(**overrides) -> dict:
    env = {k: v for k, v in os.environ.items()
           if k not in ('AGRISENSE_DB_PATH', 'AGRISENCE_DB_PATH', 'A3_LANE_PROCESS_DIR',
                        'PYTHONPATH', 'PYTHONNOUSERSITE', 'A3_DB_ASSIGNMENT_ROOT')}
    env['PYTHONPATH'] = str(HERE)
    env.update(overrides)
    return env


def run_guard(*, extra_args: list[str] | None = None, env: dict, backend: Path | None = None) -> tuple[int, dict]:
    args = [PY, str(GUARD)] + ([str(backend)] if backend else []) + (extra_args or [])
    proc = subprocess.run(args, env=env, cwd=str(BACKEND), capture_output=True, text=True, timeout=300)
    payload: dict = {}
    for line in reversed(proc.stdout.strip().splitlines()):
        try:
            payload = json.loads(line)
            break
        except json.JSONDecodeError:
            continue
    return proc.returncode, payload


def expect_reject(name: str, *, expect_reason: str, env: dict, backend: Path | None = None) -> None:
    code, payload = run_guard(env=env, backend=backend)
    reason = str(payload.get('REASON', ''))
    ok = code == 3 and reason.startswith(expect_reason)
    record(name, ok, {'exit': code, 'reason': reason, 'expected_reason': expect_reason,
                      'application_import_reached': payload.get('APPLICATION_IMPORT_REACHED')})


def standin_backend(root: Path, *, default_db: bool = False) -> Path:
    (root / 'agrisense').mkdir(parents=True, exist_ok=True)
    (root / 'agrisense' / 'api.py').write_text('# stand-in\n', encoding='utf-8')
    (root / 'component_registry.json').write_text('{}', encoding='utf-8')
    if default_db:
        (root / 'data').mkdir(parents=True, exist_ok=True)
        (root / 'data' / 'agrisense_state.sqlite3').write_text('stand-in', encoding='utf-8')
    return root


def valid_case(name: str) -> tuple[Path, Path, dict]:
    root = fresh_dir(CONTROL_ROOT, f'root-{name}')
    assigned = Path(tempfile.mkdtemp(prefix='proc-', dir=str(root)))
    db = assigned / 'state.sqlite3'
    env = guard_env(**{'A3_DB_ASSIGNMENT_ROOT': str(root),
                       'A3_LANE_PROCESS_DIR': str(assigned),
                       'AGRISENSE_DB_PATH': str(db)})
    return root, assigned, env


# --------------------------------------------------------------------------- #
# Q3 — assignment parent-root
# --------------------------------------------------------------------------- #
def controls_q3() -> None:
    CONTROL_ROOT.mkdir(parents=True, exist_ok=True)
    os.chmod(CONTROL_ROOT, 0o700)

    root, _assigned, env = valid_case('q3-ok')
    code, payload = run_guard(env=env)
    record('Q3 positive: safe parent-root and assignment accepted',
           code == 0 and payload.get('A3_DB_GUARD') == 'PASS',
           {'exit': code, 'verdict': payload.get('A3_DB_GUARD'),
            'root_check': payload.get('root_check')})

    # unsafe permissions on the parent-root (0777)
    root = fresh_dir(CONTROL_ROOT, 'root-q3-perms', mode=0o777)
    assigned = Path(tempfile.mkdtemp(prefix='proc-', dir=str(root)))
    env = guard_env(**{'A3_DB_ASSIGNMENT_ROOT': str(root),
                       'A3_LANE_PROCESS_DIR': str(assigned),
                       'AGRISENSE_DB_PATH': str(assigned / 'state.sqlite3')})
    expect_reject('Q3 parent-root with group/other permissions rejected',
                  expect_reason='ASSIGNMENT_ROOT_PERMISSIONS_UNSAFE', env=env)

    # symlinked parent-root
    real = fresh_dir(CONTROL_ROOT, 'root-q3-real')
    link = CONTROL_ROOT / 'root-q3-link'
    _rm(link)
    link.symlink_to(real)
    env = guard_env(**{'A3_DB_ASSIGNMENT_ROOT': str(link),
                       'A3_LANE_PROCESS_DIR': str(real),
                       'AGRISENSE_DB_PATH': str(real / 'state.sqlite3')})
    expect_reject('Q3 symlinked parent-root rejected',
                  expect_reason='ASSIGNMENT_ROOT_UNSAFE', env=env)

    # root-owned parent-root (needs privilege; safe isolated stand-in)
    root = fresh_dir(CONTROL_ROOT, 'root-q3-owner')
    can_chown = subprocess.run(['sudo', '-n', 'true'], capture_output=True).returncode == 0
    if can_chown:
        # Create the child assignment while the root is still ours, then hand
        # ownership of the *root only* to root — a safe isolated stand-in for a
        # root-owned assignment root.  The child stays user-owned so the control
        # isolates exactly the parent-root ownership check.
        assigned = Path(tempfile.mkdtemp(prefix='proc-', dir=str(root)))
        subprocess.run(['sudo', '-n', 'chown', 'root:root', str(root)], check=False)
        env = guard_env(**{'A3_DB_ASSIGNMENT_ROOT': str(root),
                           'A3_LANE_PROCESS_DIR': str(assigned),
                           'AGRISENSE_DB_PATH': str(assigned / 'state.sqlite3')})
        expect_reject('Q3 wrong-ownership parent-root rejected',
                      expect_reason='ASSIGNMENT_ROOT_OWNERSHIP_UNSAFE', env=env)
        subprocess.run(['sudo', '-n', 'chown', '-R', f'{os.getuid()}:{os.getgid()}', str(root)],
                       check=False)
    else:
        record('Q3 wrong-ownership parent-root rejected', False,
               {'skipped': 'no passwordless sudo available for a root-owned stand-in'})

    # missing parent-root
    env = guard_env(**{'A3_DB_ASSIGNMENT_ROOT': str(CONTROL_ROOT / 'does-not-exist'),
                       'A3_LANE_PROCESS_DIR': str(CONTROL_ROOT),
                       'AGRISENSE_DB_PATH': str(CONTROL_ROOT / 'state.sqlite3')})
    expect_reject('Q3 missing parent-root rejected',
                  expect_reason='ASSIGNMENT_ROOT_UNSAFE', env=env)


# --------------------------------------------------------------------------- #
# variable, path, assignment and destination partitions
# --------------------------------------------------------------------------- #
def controls_variables_and_paths() -> None:
    # 1. missing required variable
    root = fresh_dir(CONTROL_ROOT, 'root-var')
    assigned = Path(tempfile.mkdtemp(prefix='proc-', dir=str(root)))
    env = guard_env(**{'A3_DB_ASSIGNMENT_ROOT': str(root),
                       'A3_LANE_PROCESS_DIR': str(assigned)})
    expect_reject('missing AGRISENSE_DB_PATH rejected', expect_reason='MISSING_REQUIRED_ENV', env=env)

    # 2. forbidden variable present (correct value)
    env = guard_env(**{'A3_DB_ASSIGNMENT_ROOT': str(root),
                       'A3_LANE_PROCESS_DIR': str(assigned),
                       'AGRISENSE_DB_PATH': str(assigned / 'state.sqlite3'),
                       'AGRISENCE_DB_PATH': str(assigned / 'state.sqlite3')})
    expect_reject('forbidden AGRISENCE_DB_PATH present rejected',
                  expect_reason='FORBIDDEN_ENV_PRESENT', env=env)

    # 3. forbidden variable present but EMPTY (still forbidden)
    env = guard_env(**{'A3_DB_ASSIGNMENT_ROOT': str(root),
                       'A3_LANE_PROCESS_DIR': str(assigned),
                       'AGRISENSE_DB_PATH': str(assigned / 'state.sqlite3'),
                       'AGRISENCE_DB_PATH': ''})
    expect_reject('forbidden AGRISENCE_DB_PATH present-but-empty rejected',
                  expect_reason='FORBIDDEN_ENV_PRESENT', env=env)

    # 4. conflicting variables (both set, different values)
    env = guard_env(**{'A3_DB_ASSIGNMENT_ROOT': str(root),
                       'A3_LANE_PROCESS_DIR': str(assigned),
                       'AGRISENSE_DB_PATH': str(assigned / 'state.sqlite3'),
                       'AGRISENCE_DB_PATH': '/tmp/other.sqlite3'})
    expect_reject('conflicting database variables rejected',
                  expect_reason='FORBIDDEN_ENV_PRESENT', env=env)

    # 5. relative path
    env = guard_env(**{'A3_DB_ASSIGNMENT_ROOT': str(root),
                       'A3_LANE_PROCESS_DIR': str(assigned),
                       'AGRISENSE_DB_PATH': 'relative/state.sqlite3'})
    expect_reject('relative database path rejected', expect_reason='DB_PATH_NOT_CANONICAL', env=env)

    # 6. non-canonical path (/. /)
    env = guard_env(**{'A3_DB_ASSIGNMENT_ROOT': str(root),
                       'A3_LANE_PROCESS_DIR': str(assigned),
                       'AGRISENSE_DB_PATH': f'{assigned}/./state.sqlite3'})
    expect_reject('non-canonical database path rejected',
                  expect_reason='DB_PATH_NOT_CANONICAL', env=env)

    # 7. missing assignment
    env = guard_env(**{'A3_DB_ASSIGNMENT_ROOT': str(root),
                       'AGRISENSE_DB_PATH': str(assigned / 'state.sqlite3')})
    expect_reject('missing process assignment rejected',
                  expect_reason='ASSIGNMENT_UNSET_OR_INVALID', env=env)

    # 8. mismatched assignment (not a direct child of the trusted root)
    other = fresh_dir(CONTROL_ROOT, 'root-other')
    env = guard_env(**{'A3_DB_ASSIGNMENT_ROOT': str(root),
                       'A3_LANE_PROCESS_DIR': str(other),
                       'AGRISENSE_DB_PATH': str(other / 'state.sqlite3')})
    expect_reject('assignment outside the trusted root rejected',
                  expect_reason='ASSIGNMENT_UNSET_OR_INVALID', env=env)

    # 9. sibling assignment: database target inside ANOTHER process directory
    sibling = Path(tempfile.mkdtemp(prefix='proc-', dir=str(root)))
    env = guard_env(**{'A3_DB_ASSIGNMENT_ROOT': str(root),
                       'A3_LANE_PROCESS_DIR': str(assigned),
                       'AGRISENSE_DB_PATH': str(sibling / 'state.sqlite3')})
    expect_reject('sibling process assignment rejected',
                  expect_reason='DB_PATH_OUTSIDE_ASSIGNMENT', env=env)

    # 10. protected destination prefix
    prot_root = Path('/tmp/agrisence-a3-control-protected')
    _rm(prot_root)
    prot_root.mkdir(mode=0o700)
    prot_assigned = Path(tempfile.mkdtemp(prefix='proc-', dir=str(prot_root)))
    env = guard_env(**{'A3_DB_ASSIGNMENT_ROOT': str(prot_root),
                       'A3_LANE_PROCESS_DIR': str(prot_assigned),
                       'AGRISENSE_DB_PATH': str(prot_assigned / 'state.sqlite3')})
    expect_reject('protected destination prefix rejected',
                  expect_reason='DB_PATH_PROTECTED_DESTINATION', env=env)
    _rm(prot_root)

    # 11. repository default destination (stand-in backend, never the real one)
    standin = Path(tempfile.mkdtemp(prefix='backend-', dir=str(A3_ROOT / 'tmp')))
    standin_backend(standin)
    assigned = Path(tempfile.mkdtemp(prefix='proc-', dir=str(root)))
    env = guard_env(**{'A3_DB_ASSIGNMENT_ROOT': str(root),
                       'A3_LANE_PROCESS_DIR': str(assigned),
                       'AGRISENSE_DB_PATH': str(standin / 'data' / 'agrisense_state.sqlite3')})
    expect_reject('repository default database destination rejected',
                  expect_reason='DB_PATH_OUTSIDE_ASSIGNMENT', env=env, backend=standin)
    _rm(standin)

    # 12. application default database already present (stand-in backend)
    standin = Path(tempfile.mkdtemp(prefix='backend-', dir=str(A3_ROOT / 'tmp')))
    standin_backend(standin, default_db=True)
    assigned = Path(tempfile.mkdtemp(prefix='proc-', dir=str(root)))
    env = guard_env(**{'A3_DB_ASSIGNMENT_ROOT': str(root),
                       'A3_LANE_PROCESS_DIR': str(assigned),
                       'AGRISENSE_DB_PATH': str(assigned / 'state.sqlite3')})
    expect_reject('pre-existing application default database rejected',
                  expect_reason='APPLICATION_DEFAULT_DB_PRESENT', env=env, backend=standin)
    _rm(standin)


# --------------------------------------------------------------------------- #
# symlink / pre-existing target partitions
# --------------------------------------------------------------------------- #
def controls_symlinks_and_preexisting() -> None:
    root, assigned, env = valid_case('sym')
    target = assigned / 'state.sqlite3'

    # dangling target symlink (present, not absent)
    target.symlink_to(assigned / 'missing-file')
    expect_reject('dangling target symlink rejected',
                  expect_reason='TARGET_OR_SIDECAR_ALREADY_EXISTS', env=env)
    target.unlink()

    # dangling sidecar symlink
    wal = Path(str(target) + '-wal')
    wal.symlink_to(assigned / 'missing-wal')
    expect_reject('dangling sidecar symlink rejected',
                  expect_reason='TARGET_OR_SIDECAR_ALREADY_EXISTS', env=env)
    wal.unlink()

    # pre-existing target file
    target.write_text('x', encoding='utf-8')
    expect_reject('pre-existing database target rejected',
                  expect_reason='TARGET_OR_SIDECAR_ALREADY_EXISTS', env=env)
    target.unlink()

    # pre-existing sidecar
    Path(str(target) + '-journal').write_text('x', encoding='utf-8')
    expect_reject('pre-existing database sidecar rejected',
                  expect_reason='TARGET_OR_SIDECAR_ALREADY_EXISTS', env=env)
    Path(str(target) + '-journal').unlink()

    # assignment dir is itself a symlink
    root2, _a2, _e2 = valid_case('sym2')
    real = Path(tempfile.mkdtemp(prefix='proc-', dir=str(root2)))
    link = root2 / 'proc-link'
    link.symlink_to(real)
    env = guard_env(**{'A3_DB_ASSIGNMENT_ROOT': str(root2),
                       'A3_LANE_PROCESS_DIR': str(link),
                       'AGRISENSE_DB_PATH': str(link / 'state.sqlite3')})
    expect_reject('symlinked process assignment rejected',
                  expect_reason='ASSIGNMENT_UNSET_OR_INVALID', env=env)

    # parent directory of the assignment is a symlink (alias)
    root3, _a3, _e3 = valid_case('sym3')
    real_parent = Path(tempfile.mkdtemp(prefix='proc-', dir=str(root3)))
    alias = root3 / 'alias'
    alias.symlink_to(real_parent)
    env = guard_env(**{'A3_DB_ASSIGNMENT_ROOT': str(alias),
                       'A3_LANE_PROCESS_DIR': str(real_parent),
                       'AGRISENSE_DB_PATH': str(real_parent / 'state.sqlite3')})
    expect_reject('symlinked assignment parent alias rejected',
                  expect_reason='ASSIGNMENT_ROOT_UNSAFE', env=env)


# --------------------------------------------------------------------------- #
# Q2 — startup / pre-import boundary
# --------------------------------------------------------------------------- #
def controls_q2() -> None:
    root, assigned, env = valid_case('q2')

    # a) sitecustomize injected on PYTHONPATH
    inject = Path(tempfile.mkdtemp(prefix='inject-', dir=str(A3_ROOT / 'tmp')))
    (inject / 'sitecustomize.py').write_text(
        'import os\nos.environ.setdefault("A3_INJECTED", "sitecustomize")\n', encoding='utf-8')
    env2 = dict(env)
    env2['PYTHONPATH'] = f'{inject}:{HERE}'
    expect_reject('Q2 sitecustomize startup injection rejected',
                  expect_reason='STARTUP_BOUNDARY_UNSAFE', env=env2)
    _rm(inject)

    # b) executable .pth on PYTHONPATH
    inject = Path(tempfile.mkdtemp(prefix='inject-pth-', dir=str(A3_ROOT / 'tmp')))
    (inject / 'a3_inject.pth').write_text('import os; os.environ["A3_PTH"]="1"\n', encoding='utf-8')
    env2 = dict(env)
    env2['PYTHONPATH'] = f'{inject}:{HERE}'
    expect_reject('Q2 executable .pth startup behaviour rejected',
                  expect_reason='STARTUP_BOUNDARY_UNSAFE', env=env2)
    _rm(inject)

    # c) user-site: inside the A3 venv user site is inactive *by construction*
    #    (site.ENABLE_USER_SITE is False even without PYTHONNOUSERSITE).  That is
    #    recorded as a positive fact rather than faked as a rejection; the guard
    #    keeps the hard rejection for interpreters where user site could be live.
    env2 = dict(env)
    env2.pop('PYTHONNOUSERSITE', None)
    probe = subprocess.run([PY, '-c', 'import site; print(site.ENABLE_USER_SITE)'],
                           env=env2, capture_output=True, text=True, timeout=120)
    record('Q2 user site is inactive by construction in the A3 venv',
           probe.returncode == 0 and probe.stdout.strip() == 'False',
           {'ENABLE_USER_SITE': probe.stdout.strip() or None,
            'stderr_tail': probe.stderr.strip().splitlines()[-2:]})

    # d) PYTHONSTARTUP set
    env2 = dict(env)
    env2['PYTHONSTARTUP'] = '/dev/null'
    expect_reject('Q2 PYTHONSTARTUP set rejected', expect_reason='STARTUP_BOUNDARY_UNSAFE', env=env2)

    # e) pre-gate application import detected by the tripwire
    code = (
        'import sys; sys.path.insert(0, %r)\n'
        'import a3_bootstrap as b\n'
        'b.install_tripwire()\n'
        'import api\n'                      # application root imported BEFORE the gate
        'b.enter_guarded_context()\n' % str(HERE)
    )
    proc = subprocess.run([PY, '-c', code], cwd=str(BACKEND), env=env,
                          capture_output=True, text=True, timeout=300)
    payload = {}
    for line in reversed(proc.stdout.strip().splitlines()):
        try:
            payload = json.loads(line)
            break
        except json.JSONDecodeError:
            continue
    record('Q2 pre-gate application import rejected by tripwire',
           proc.returncode == 3 and str(payload.get('REASON', '')).startswith('PRE_GATE_IMPORT_DETECTED'),
           {'exit': proc.returncode, 'reason': payload.get('REASON'),
            'hits': payload.get('TRIPWIRE_HITS'),
            'db_created': (assigned / 'state.sqlite3').exists()})

    # the tripwire control must not have created a database
    record('Q2 rejected pre-gate import created no database',
           not (assigned / 'state.sqlite3').exists() and not (assigned / 'state.sqlite3-wal').exists(),
           {'assignment_entries': sorted(os.listdir(assigned))})


# --------------------------------------------------------------------------- #
# Q1 — mandatory post-state enforcement, exercised through the wrapper
# --------------------------------------------------------------------------- #
def wrapper_env() -> dict:
    env = {k: v for k, v in os.environ.items()
           if k not in ('AGRISENSE_DB_PATH', 'AGRISENCE_DB_PATH', 'A3_LANE_PROCESS_DIR',
                        'A3_POST_STATE_PATH', 'A3_RUN_ID', 'PYTHONPATH')}
    env['A3_ROOT'] = str(A3_ROOT)
    env['AGRISENCE_RUNTIME_ROOT'] = str(A3_ROOT / 'runtime')
    return env


def run_wrapper(mode: str, rest: list[str], *, env: dict, label: str,
                suppressed: bool = True) -> tuple[int, dict]:
    flags = list(SUPPRESSED) if suppressed else []
    args = [PY, *flags, str(WRAPPER), '--mode', mode, '--label', label, '--', *rest]
    proc = subprocess.run(args, cwd=str(BACKEND), env=env, capture_output=True, text=True, timeout=900)
    payload: dict = {}
    for line in reversed(proc.stdout.strip().splitlines()):
        try:
            candidate = json.loads(line)
        except json.JSONDecodeError:
            continue
        if 'overall_status' in candidate or 'A3_WRAPPER' in candidate:
            payload = candidate
            break
    return proc.returncode, payload


# Every Q1 fixture runs the real gate first and then writes a *schema-complete*
# post-state that differs from a valid one only in the field under test — so a
# rejection can only be caused by that field.
# R7: a fixture that claims success must perform the workload it claims. An empty
# assigned database is now (correctly) refused, so these fixtures really write.
WORKLOAD_WRITE = (
    'import os as _os, sqlite3\n'
    'def workload_write():\n'
    '    _db = _os.environ["AGRISENSE_DB_PATH"]\n'
    '    _c = sqlite3.connect(_db)\n'
    '    try:\n'
    '        _c.execute("CREATE TABLE IF NOT EXISTS q (x INTEGER)")\n'
    '        _c.execute("INSERT INTO q VALUES (1)")\n'
    '        _c.commit()\n'
    '    finally:\n'
    '        _c.close()\n'
    '    return 0\n'
)


FIXTURE_HEAD = (
    'import json, os, sys\n'
    f'sys.path.insert(0, {str(HERE)!r})\n'
    'import a3_bootstrap\n'
    'report = a3_bootstrap.enter_guarded_context()\n'
    'guard = a3_bootstrap._guard_module()\n'
    'extra = a3_bootstrap.post_state_extras(report, status=0)\n'
)


def fixture(path: Path, body: str) -> Path:
    path.write_text(body, encoding='utf-8')
    os.chmod(path, 0o600)
    return path


def controls_q1() -> None:
    fixtures = A3_ROOT / 'tmp' / 'control-fixtures'
    fixtures.mkdir(parents=True, exist_ok=True)
    env = wrapper_env()

    # 1. child succeeds but writes NO post-state → mandatory post-state failure
    code, payload = run_wrapper('raw', ['-c', 'pass'], env=env, label='q1-missing-post-state')
    record('Q1 child exit 0 with missing post-state yields nonzero overall',
           code == 5 and payload.get('post_state_status') == 'FAIL'
           and payload.get('child_status') == 0,
           {'exit': code, 'child_status': payload.get('child_status'),
            'post_state_status': payload.get('post_state_status'),
            'reason': (payload.get('post_state_detail') or {}).get('reason')})

    # 2. malformed post-state
    script = fixture(fixtures / 'malformed.py', (
        'import os\n'
        'open(os.environ["A3_POST_STATE_PATH"], "w").write("this is not json")\n'))
    code, payload = run_wrapper('script', [str(script)], env=env, label='q1-malformed')
    record('Q1 malformed post-state yields nonzero overall',
           code == 5 and (payload.get('post_state_detail') or {}).get('reason') == 'POST_STATE_MALFORMED',
           {'exit': code, 'detail': payload.get('post_state_detail')})

    # 3. incomplete post-state
    script = fixture(fixtures / 'incomplete.py', (
        'import json, os\n'
        'open(os.environ["A3_POST_STATE_PATH"], "w").write(json.dumps({"run_id": os.environ["A3_RUN_ID"]}))\n'))
    code, payload = run_wrapper('script', [str(script)], env=env, label='q1-incomplete')
    record('Q1 incomplete post-state yields nonzero overall',
           code == 5 and (payload.get('post_state_detail') or {}).get('reason') == 'POST_STATE_INCOMPLETE',
           {'exit': code, 'detail': payload.get('post_state_detail')})

    # 4. well-formed, schema-complete post-state whose attestation fails
    failing = FIXTURE_HEAD + (
        'db = os.environ["AGRISENSE_DB_PATH"]\n'
        'open(db, "w").write("synthetic")\n'
        'att = {"app_module": "api.app", "env_db_path": db, "app_db_path": db,'
        ' "store_db_path": db, "pragma_main": "/wrong/path.sqlite3", "matches": False}\n'
        'guard.write_post_state(run_id=os.environ["A3_RUN_ID"], attestation=att, extra=extra)\n')
    script = fixture(fixtures / 'attest-fail.py', failing)
    code, payload = run_wrapper('script', [str(script)], env=env, label='q1-attest-fail')
    record('Q1 failing app/store/PRAGMA attestation yields nonzero overall',
           code == 5 and (payload.get('post_state_detail') or {}).get('reason') == 'APP_STORE_PRAGMA_MISMATCH',
           {'exit': code, 'detail': payload.get('post_state_detail')})

    # 5. child failure is preserved (never converted to success)
    script = fixture(fixtures / 'child-fail.py', FIXTURE_HEAD + (
        # R7: a valid post-state is only valid over a real workload write.
        '_db = os.environ["AGRISENSE_DB_PATH"]\n'
        'import sqlite3\n'
        '_c = sqlite3.connect(_db)\n'
        '_c.execute("CREATE TABLE IF NOT EXISTS q (x INTEGER)")\n'
        '_c.execute("INSERT INTO q VALUES (1)")\n'
        '_c.commit(); _c.close()\n'
        'guard.write_post_state(run_id=os.environ["A3_RUN_ID"], '
        'attestation=guard.declared_attestation("control-fixture"), extra=extra)\n'
        'sys.exit(7)\n'))
    code, payload = run_wrapper('script', [str(script)], env=env, label='q1-child-fail')
    record('Q1 child exit 7 preserved with a valid post-state (no rescue)',
           code == 7 and payload.get('child_status') == 7 and payload.get('post_state_status') == 'PASS',
           {'exit': code, 'child_status': payload.get('child_status'),
            'post_state_status': payload.get('post_state_status')})

    # 6. positive control: real guarded gate + real attestation + real post-state
    positive = ('import sys\n' + f'sys.path.insert(0, {str(HERE)!r})\n'
                + 'import a3_bootstrap\n' + WORKLOAD_WRITE
                + 'raise SystemExit(a3_bootstrap.guarded_main(lambda report: workload_write()))\n')
    script = fixture(fixtures / 'positive.py', positive)
    code, payload = run_wrapper('script', [str(script)], env=env, label='q1-positive')
    record('Q1 positive: guarded gate + real attestation + valid post-state yields 0',
           code == 0 and payload.get('overall_status') == 0 and payload.get('post_state_status') == 'PASS',
           {'exit': code, 'overall_status': payload.get('overall_status'),
            'post_state_status': payload.get('post_state_status'),
            'db_path': payload.get('db_path'),
            'attestation': (payload.get('post_state_detail') or {}).get('attestation')})

    # 7. wrapper rejects caller-supplied database state
    preset = dict(env)
    preset['AGRISENSE_DB_PATH'] = '/tmp/supplied.sqlite3'
    code, payload = run_wrapper('raw', ['-c', 'pass'], env=preset, label='q1-preset-env')
    record('wrapper rejects caller-supplied AGRISENSE_DB_PATH',
           code == 3 and payload.get('REASON') == 'WRAPPER_PRESET_ENV_UNSAFE',
           {'exit': code, 'reason': payload.get('REASON')})

    # 8. wrapper rejects an unsuppressed invocation of itself (R1/F03)
    code, payload = run_wrapper('raw', ['-c', 'pass'], env=env, label='q1-unsuppressed',
                                suppressed=False)
    record('wrapper rejects an unsuppressed launch of itself',
           code == 3 and payload.get('REASON') == 'LAUNCH_NOT_SUPPRESSED',
           {'exit': code, 'reason': payload.get('REASON'),
            'missing_flags': payload.get('missing')})

    # 9. wrapper rejects a non-A3 interpreter, even when suppression flags are used
    system_python = shutil.which('python3') or '/usr/bin/python3'
    proc = subprocess.run([system_python, *SUPPRESSED, str(WRAPPER),
                           '--mode', 'raw', '--label', 'q1-bad-interpreter', '--', '-c', 'pass'],
                          cwd=str(BACKEND), env=env, capture_output=True, text=True, timeout=120)
    reason = ''
    for line in reversed(proc.stdout.strip().splitlines()):
        try:
            candidate = json.loads(line)
        except json.JSONDecodeError:
            continue
        reason = candidate.get('REASON', '')
        break
    record('wrapper rejects a non-A3 interpreter',
           proc.returncode == 3 and reason == 'INTERPRETER_UNSUPPORTED',
           {'exit': proc.returncode, 'reason': reason, 'interpreter': system_python})


# --------------------------------------------------------------------------- #
# A/B independent process isolation
# --------------------------------------------------------------------------- #
def controls_ab_isolation() -> None:
    fixtures = A3_ROOT / 'tmp' / 'control-fixtures'
    fixtures.mkdir(parents=True, exist_ok=True)
    script = fixture(fixtures / 'ab.py', (
        'import sys\n' + f'sys.path.insert(0, {str(HERE)!r})\n'
        + 'import a3_bootstrap\n' + WORKLOAD_WRITE
        + 'raise SystemExit(a3_bootstrap.guarded_main(lambda report: workload_write()))\n'))
    env = wrapper_env()
    code_a, payload_a = run_wrapper('script', [str(script)], env=env, label='ab-A')
    code_b, payload_b = run_wrapper('script', [str(script)], env=env, label='ab-B')
    a_dir = payload_a.get('assigned_dir')
    b_dir = payload_b.get('assigned_dir')
    ok = (code_a == 0 and code_b == 0 and a_dir and b_dir and a_dir != b_dir
          and payload_a.get('db_path') != payload_b.get('db_path'))
    record('A/B independent process database isolation',
           ok, {'A': {'dir': a_dir, 'db': payload_a.get('db_path'), 'exit': code_a},
                'B': {'dir': b_dir, 'db': payload_b.get('db_path'), 'exit': code_b}})


# --------------------------------------------------------------------------- #
def main() -> int:
    started = time.time()
    print(json.dumps({'A3_CONTROLS': 'START', 'python': PY,
                      'guard': str(GUARD), 'wrapper': str(WRAPPER)}), flush=True)

    # the guard itself must never be bypassed by an unguarded invocation
    default_db = BACKEND / 'data' / 'agrisense_state.sqlite3'
    before = {str(p): os.lstat(p).st_mtime_ns for p in
              [default_db] + [Path(str(default_db) + s) for s in ('-wal', '-shm', '-journal')]
              if os.path.lexists(p)}

    # The R1 extension imports this module's helpers; while running as __main__ that
    # would otherwise create a second module object with its own `results` list and
    # silently drop every R1 control from the summary.  Alias it first.
    sys.modules.setdefault('a3_controls', sys.modules[__name__])
    import a3_controls_r1  # noqa: PLC0415 - R1 extension, same result sink
    import a3_controls_r2  # noqa: PLC0415 - R2 serving-process attestation controls

    for section in (controls_q3, controls_variables_and_paths,
                    controls_symlinks_and_preexisting, controls_q2,
                    controls_q1, controls_ab_isolation,
                    a3_controls_r1.controls_q1_r1,
                    a3_controls_r1.controls_f03_prevention,
                    a3_controls_r1.controls_f04_paths):
        try:
            section()
        except Exception as exc:  # noqa: BLE001 - a crashed section is a failed control
            record(f'section {section.__name__} completed without exception', False,
                   {'error': f'{exc.__class__.__name__}: {exc}'})

    # R2-B: finite causal controls for the serving-process attestation.  These are
    # synthetic stand-ins validated by the parent-side validator; they never start a
    # server and never touch the default or a historical database.
    try:
        r2 = a3_controls_r2.run_all()
        for item in r2['results']:
            record(item['control'], item['passed'], {'detail': item['detail'], 'suite': 'R2'})
        r2_summary = {k: r2[k] for k in ('controls', 'passed', 'failed')}
        record('R2 server attestation control partition complete',
               r2['failed'] == 0, r2_summary)
    except Exception as exc:  # noqa: BLE001 - a crashed section is a failed control
        record('R2 server attestation control partition complete', False,
               {'error': f'{exc.__class__.__name__}: {exc}'})

    after = {str(p): os.lstat(p).st_mtime_ns for p in
             [default_db] + [Path(str(default_db) + s) for s in ('-wal', '-shm', '-journal')]
             if os.path.lexists(p)}
    record('repository default database untouched by the control suite',
           before == after == {}, {'before': before, 'after': after})

    failed = [r for r in results if r['result'] == 'FAIL']
    summary = {'A3_CONTROLS': 'PASS' if not failed else 'FAIL',
               'controls': len(results), 'passed': len(results) - len(failed),
               'failed': len(failed), 'duration_seconds': round(time.time() - started, 3),
               'failures': [f['control'] for f in failed],
               'results': results}
    out = A3_ROOT / 'evidence' / 'control-suite.json'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=2, default=str), encoding='utf-8')
    print(json.dumps({k: v for k, v in summary.items() if k != 'results'}, sort_keys=True), flush=True)
    return 0 if not failed else 1


if __name__ == '__main__':
    raise SystemExit(main())
