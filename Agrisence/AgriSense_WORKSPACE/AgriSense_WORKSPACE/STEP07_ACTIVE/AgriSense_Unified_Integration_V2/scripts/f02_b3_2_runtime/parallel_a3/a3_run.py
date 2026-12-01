"""A3 trusted execution wrapper (lane-local; the only approved launch path).

What it guarantees, in this order:

1. **Identity** — the interpreter is the A3 source-built CPython 3.12.12 inside
   ``AGRISENCE_RUNTIME_ROOT``; the backend root is the real one.
2. **No caller-supplied database state** — ``AGRISENSE_DB_PATH``,
   ``AGRISENCE_DB_PATH``, ``A3_LANE_PROCESS_DIR`` and ``A3_POST_STATE_PATH`` must
   be absent in the invoking environment.  They are allocated here, not accepted.
3. **Q3 before Q3-children** — the trusted assignment parent-root is validated
   (real directory, owner, private mode, canonical identity) before any process
   directory is created under it.
4. **Independent assignment** — a fresh ``mkdtemp`` child of that root is bound to
   the process; the database target is always ``<assignment>/state.sqlite3`` and
   is never derived from anything the caller passed.
5. **Sanitised environment** — dedicated HOME/XDG/caches/TMPDIR, controlled
   ``PYTHONPATH``, ``PYTHONNOUSERSITE=1``, no ``PYTHONSTARTUP``/``PYTHONHOME``,
   no inherited ``PYTEST_ADDOPTS``, CPU-only and ``YOLO_AUTOINSTALL=False``.
6. **Mandatory post-state (Q1)** — after the child exits, the child's post-state
   record is re-read and re-validated by the *parent*, and the parent performs its
   own symlink-aware checks of the repository default database and of the
   assigned directory contents.  A missing, malformed, incomplete or failing
   record yields a nonzero overall status **even if the child exited 0**, and a
   failing child is never converted into success.

Exit statuses: ``0`` success · child status propagated when nonzero ·
``3`` wrapper/guard rejection · ``5`` mandatory post-state failure.

Usage (from the backend root)::

    <A3_PY> scripts/f02_b3_2_runtime/parallel_a3/a3_run.py \
        --mode pytest --label full-regression -- -q tests tests_disease -ra --tb=short
    <A3_PY> scripts/f02_b3_2_runtime/parallel_a3/a3_run.py \
        --mode script --label real-inference -- a3_infer.py --crop tomato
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
import uuid
from pathlib import Path

EXIT_OK = 0
EXIT_WRAPPER = 3
EXIT_POST_STATE = 5

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[2]
A3_ROOT = Path(os.environ.get('A3_ROOT', '/home/user/agrisence-a3')).resolve()
ASSIGNMENT_ROOT = Path(os.environ.get('A3_DB_ASSIGNMENT_ROOT', str(A3_ROOT / 'db-assignments'))).resolve()
TMPDIR = Path('/tmp/a3-tmp')

REQUIRED_ENV_NAME = 'AGRISENSE_DB_PATH'
FORBIDDEN_ENV_NAME = 'AGRISENCE_DB_PATH'
ASSIGNMENT_ENV_NAME = 'A3_LANE_PROCESS_DIR'
POST_STATE_ENV_NAME = 'A3_POST_STATE_PATH'
TRIPWIRE_ENV_NAME = 'A3_TRIPWIRE_PATH'

RESERVED_CALLER_VARS = (REQUIRED_ENV_NAME, FORBIDDEN_ENV_NAME, ASSIGNMENT_ENV_NAME,
                        POST_STATE_ENV_NAME, TRIPWIRE_ENV_NAME, 'A3_RUN_ID',
                        'A3_REQUIRE_APP_ATTEST', 'A3_DB_ASSIGNMENT_ROOT',
                        'A3_CONTROLLED_RESTART')

SIDECAR_SUFFIXES = ('-wal', '-shm', '-journal')
EXPECTED_ASSIGNMENT_CONTENT = {'state.sqlite3'} | {f'state.sqlite3{s}' for s in SIDECAR_SUFFIXES}


def _die(reason: str, **extra) -> None:
    payload = {'A3_WRAPPER': 'REJECTED', 'REASON': reason,
               'timestamp': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
    payload.update(extra)
    print(json.dumps(payload, sort_keys=True, default=str), flush=True)
    raise SystemExit(EXIT_WRAPPER)


def _lstat_present(path: Path) -> bool:
    try:
        os.lstat(path)
        return True
    except FileNotFoundError:
        return False


# --------------------------------------------------------------------------- #
# 1. identity
# --------------------------------------------------------------------------- #
def verify_interpreter() -> dict:
    runtime = Path(os.environ.get('AGRISENCE_RUNTIME_ROOT', str(A3_ROOT / 'runtime'))).resolve()
    exe = Path(sys.executable)
    resolved = Path(os.path.realpath(exe))
    if sys.version_info[:3] != (3, 12, 12):
        _die('INTERPRETER_UNSUPPORTED', detail='.'.join(map(str, sys.version_info[:3])))
    inside = any(str(p).startswith(str(runtime)) for p in (exe, resolved))
    if not inside:
        _die('INTERPRETER_UNSUPPORTED', detail=str(resolved), runtime=str(runtime))
    return {'interpreter': str(exe), 'resolved': str(resolved),
            'version': '.'.join(map(str, sys.version_info[:3])),
            'runtime_root': str(runtime)}


def verify_backend() -> dict:
    if not (BACKEND / 'agrisense' / 'api.py').is_file() or not (BACKEND / 'component_registry.json').is_file():
        _die('BACKEND_ROOT_INVALID', detail=str(BACKEND))
    return {'backend_root': str(BACKEND)}


# --------------------------------------------------------------------------- #
# 2. caller-environment hygiene
# --------------------------------------------------------------------------- #
def reject_caller_state() -> None:
    preset = {k: os.environ[k] for k in RESERVED_CALLER_VARS if k in os.environ}
    if preset:
        _die('WRAPPER_PRESET_ENV_UNSAFE', preset=sorted(preset),
             detail='the wrapper is the only allocator of database/assignment state')


# --------------------------------------------------------------------------- #
# 3. Q3 — assignment parent-root
# --------------------------------------------------------------------------- #
def prepare_assignment_root() -> dict:
    raw = str(ASSIGNMENT_ROOT)
    if _lstat_present(ASSIGNMENT_ROOT):
        st = os.lstat(ASSIGNMENT_ROOT)
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
            _die('ASSIGNMENT_ROOT_UNSAFE', detail='not a real directory')
        if os.path.realpath(raw) != raw:
            _die('ASSIGNMENT_ROOT_UNSAFE', detail='non-canonical real path')
        if st.st_uid != os.getuid():
            _die('ASSIGNMENT_ROOT_OWNERSHIP_UNSAFE', detail=f'uid={st.st_uid}')
        if st.st_mode & 0o077:
            _die('ASSIGNMENT_ROOT_PERMISSIONS_UNSAFE', detail=oct(st.st_mode & 0o777))
    else:
        ASSIGNMENT_ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(ASSIGNMENT_ROOT, 0o700)
    st = os.lstat(ASSIGNMENT_ROOT)
    return {'assignment_root': raw, 'mode': oct(st.st_mode & 0o777), 'uid': st.st_uid}


def allocate_assignment(run_id: str) -> tuple[Path, Path]:
    assigned = Path(tempfile.mkdtemp(prefix=f'a3-{run_id[:8]}-', dir=str(ASSIGNMENT_ROOT)))
    st = os.lstat(assigned)
    if stat.S_ISLNK(st.st_mode) or st.st_uid != os.getuid() or (st.st_mode & 0o077):
        _die('ASSIGNMENT_CREATION_UNSAFE', detail=oct(st.st_mode & 0o777))
    return assigned, assigned / 'state.sqlite3'


# --------------------------------------------------------------------------- #
# 5. environment
# --------------------------------------------------------------------------- #
def build_environment(run_id: str, assigned: Path, db_path: Path,
                      post_state: Path, tripwire: Path, require_attest: bool) -> dict:
    runtime = Path(os.environ.get('AGRISENCE_RUNTIME_ROOT', str(A3_ROOT / 'runtime'))).resolve()
    env = {k: v for k, v in os.environ.items()
           if k not in ('PYTHONSTARTUP', 'PYTHONHOME', 'PYTEST_ADDOPTS', 'PYTEST_PLUGINS',
                        'PYTEST_DEBUG', 'PYTEST_CURRENT_TEST', 'A3_ROOT',
                        'A3_CONTROLLED_RESTART')}
    env.update({
        'A3_ROOT': str(A3_ROOT),
        'AGRISENCE_RUNTIME_ROOT': str(runtime),
        'AGRISENCE_BUILD_TOOLS': str(A3_ROOT / 'build-tools' / 'bin'),
        'HOME': str(A3_ROOT / 'home'),
        'XDG_CACHE_HOME': str(A3_ROOT / 'cache'),
        'XDG_CONFIG_HOME': str(A3_ROOT / 'home' / '.config'),
        'XDG_DATA_HOME': str(A3_ROOT / 'home' / '.local' / 'share'),
        'PIP_CACHE_DIR': str(A3_ROOT / 'cache' / 'pip'),
        'TORCH_HOME': str(A3_ROOT / 'cache' / 'torch'),
        'KERAS_HOME': str(A3_ROOT / 'cache' / 'keras'),
        'MPLCONFIGDIR': str(A3_ROOT / 'cache' / 'matplotlib'),
        'ULTRALYTICS_CONFIG_DIR': str(A3_ROOT / 'home' / '.config' / 'Ultralytics'),
        # The baseline's own F02 preflight (iot/f02_b1_preflight.py) requires its
        # private database sandboxes to live below /tmp, so TMPDIR must be a real
        # /tmp child.  It is still A3-exclusive: created 0700, owned by this uid,
        # and disjoint from every historical /tmp/agrisence-* destination.
        'TMPDIR': TMPDIR,
        'PYTHONNOUSERSITE': '1',
        'PYTHONDONTWRITEBYTECODE': '1',
        'PYTHONPATH': f'{HERE}:{BACKEND}',
        'PYTHONHASHSEED': '0',
        'LD_LIBRARY_PATH': f'{runtime}/deps/lib:{runtime}/deps/lib64',
        'YOLO_AUTOINSTALL': 'False',
        'CUDA_VISIBLE_DEVICES': '-1',
        'OMP_NUM_THREADS': '1',
        'OPENBLAS_NUM_THREADS': '1',
        'TF_NUM_INTRAOP_THREADS': '1',
        'TF_NUM_INTEROP_THREADS': '1',
        'TF_CPP_MIN_LOG_LEVEL': '2',
        'MPLBACKEND': 'Agg',
        'A3_RUN_ID': run_id,
        'A3_DB_ASSIGNMENT_ROOT': str(ASSIGNMENT_ROOT),
        ASSIGNMENT_ENV_NAME: str(assigned),
        REQUIRED_ENV_NAME: str(db_path),
        POST_STATE_ENV_NAME: str(post_state),
        TRIPWIRE_ENV_NAME: str(tripwire),
        'A3_REQUIRE_APP_ATTEST': '1' if require_attest else '0',
    })
    for directory in ('home', 'cache/pip', 'cache/torch', 'cache/keras',
                      'cache/matplotlib', 'tmp', 'home/.config/Ultralytics',
                      'home/.local/share'):
        Path(env['A3_ROOT'], directory).mkdir(parents=True, exist_ok=True)
    TMPDIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(TMPDIR, 0o700)
    return env


# --------------------------------------------------------------------------- #
# 6. mandatory post-state (Q1)
# --------------------------------------------------------------------------- #
def _requirement_failure(field: str, **extra) -> dict:
    out = {'post_state': 'FAIL', 'reason': field}
    out.update(extra)
    return out


def validate_post_state(*, post_state: Path, db_path: Path, assigned: Path,
                        run_id: str, interpreter: str) -> dict:
    if not _lstat_present(post_state):
        return _requirement_failure('POST_STATE_MISSING', path=str(post_state))
    st = os.lstat(post_state)
    if stat.S_ISLNK(st.st_mode):
        return _requirement_failure('POST_STATE_SYMLINK', path=str(post_state))
    try:
        text = post_state.read_text(encoding='utf-8')
    except OSError as exc:
        return _requirement_failure('POST_STATE_UNREADABLE', error=exc.__class__.__name__)
    try:
        payload = json.loads(text)
    except (json.JSONDecodeError, ValueError):
        return _requirement_failure('POST_STATE_MALFORMED')
    if not isinstance(payload, dict):
        return _requirement_failure('POST_STATE_MALFORMED', detail='not an object')

    required = ('run_id', 'attestation', 'assigned_dir', 'db_path', 'interpreter', 'version')
    missing = [k for k in required if k not in payload]
    if missing:
        return _requirement_failure('POST_STATE_INCOMPLETE', missing=missing)

    expected_db = str(db_path)
    if payload['run_id'] != run_id:
        return _requirement_failure('POST_STATE_RUN_ID_MISMATCH',
                                    expected=run_id, actual=payload['run_id'])
    if payload['db_path'] != expected_db:
        return _requirement_failure('POST_STATE_DB_PATH_MISMATCH',
                                    expected=expected_db, actual=payload['db_path'])
    if payload['assigned_dir'] != str(assigned):
        return _requirement_failure('POST_STATE_ASSIGNMENT_MISMATCH',
                                    expected=str(assigned), actual=payload['assigned_dir'])
    if payload['interpreter'] != interpreter:
        return _requirement_failure('POST_STATE_INTERPRETER_MISMATCH',
                                    expected=interpreter, actual=payload['interpreter'])
    if payload['version'] != '3.12.12':
        return _requirement_failure('POST_STATE_VERSION_MISMATCH', actual=payload['version'])

    att = payload['attestation']
    if not isinstance(att, dict):
        return _requirement_failure('POST_STATE_INCOMPLETE', detail='attestation not an object')
    att_required = ('app_module', 'env_db_path', 'app_db_path', 'store_db_path', 'pragma_main', 'matches')
    att_missing = [k for k in att_required if k not in att]
    if att_missing:
        return _requirement_failure('POST_STATE_ATTESTATION_INCOMPLETE', missing=att_missing)
    if att['matches'] is not True:
        return _requirement_failure('APP_STORE_PRAGMA_MISMATCH',
                                    attestation=att)
    agreed = {att['env_db_path'], att['app_db_path'], att['store_db_path'], att['pragma_main']}
    if agreed != {expected_db}:
        return _requirement_failure('APP_STORE_PRAGMA_DISAGREEMENT', values=sorted(agreed))

    # parent-side, independent checks
    default_db = BACKEND / 'data' / 'agrisense_state.sqlite3'
    for candidate in [default_db] + [Path(str(default_db) + s) for s in SIDECAR_SUFFIXES]:
        try:
            if _lstat_present(candidate):
                return _requirement_failure('APPLICATION_DEFAULT_DB_PRESENT', path=str(candidate))
        except OSError as exc:
            return _requirement_failure('DEFAULT_INSPECTION_FAILED',
                                        path=str(candidate), error=exc.__class__.__name__)
    try:
        entries = sorted(os.listdir(assigned))
    except OSError as exc:
        return _requirement_failure('ASSIGNMENT_UNREADABLE', error=exc.__class__.__name__)
    unexpected = [e for e in entries if e not in EXPECTED_ASSIGNMENT_CONTENT]
    if unexpected:
        return _requirement_failure('ASSIGNMENT_CONTENT_UNEXPECTED', entries=unexpected)
    if 'state.sqlite3' not in entries:
        return _requirement_failure('ASSIGNED_DB_NOT_CREATED', entries=entries)
    for entry in entries:
        full = assigned / entry
        st_entry = os.lstat(full)
        if stat.S_ISLNK(st_entry.st_mode):
            return _requirement_failure('ASSIGNMENT_CONTENT_SYMLINK', path=str(full))
        if full.resolve().parent != assigned:
            return _requirement_failure('ASSIGNMENT_CONTENT_ESCAPES_ROOT', path=str(full))

    return {'post_state': 'PASS', 'db_path': expected_db,
            'assignment_entries': entries,
            'attestation': att,
            'tripwire_hits': payload.get('tripwire_hits', []),
            'gate_pass': payload.get('gate_pass'),
            'startup': payload.get('startup', {}),
            'pytest_exitstatus': payload.get('pytest_exitstatus')}


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def parse_args(argv: list[str]) -> tuple[str, str, bool, list[str]]:
    mode = None
    label = 'run'
    require_attest = True
    rest: list[str] = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == '--mode':
            i += 1
            mode = argv[i]
        elif a == '--label':
            i += 1
            label = argv[i]
        elif a == '--require-app-attest':
            i += 1
            require_attest = argv[i] not in ('0', 'false', 'False', 'no')
        elif a == '--':
            rest = argv[i + 1:]
            break
        else:
            rest = argv[i:]
            break
        i += 1
    if mode not in ('pytest', 'script', 'raw'):
        _die('MODE_INVALID', detail=mode)
    return mode, label, require_attest, rest


def main(argv: list[str]) -> int:
    mode, label, require_attest, rest = parse_args(argv)
    started = time.time()
    identity = verify_interpreter()
    backend_info = verify_backend()
    reject_caller_state()
    root_info = prepare_assignment_root()

    run_id = uuid.uuid4().hex
    assigned, db_path = allocate_assignment(run_id)
    post_state_dir = A3_ROOT / 'evidence' / 'poststate'
    post_state_dir.mkdir(parents=True, exist_ok=True)
    post_state = post_state_dir / f'{run_id}.json'
    tripwire = A3_ROOT / 'tmp' / f'tripwire-{run_id}.log'
    env = build_environment(run_id, assigned, db_path, post_state, tripwire, require_attest)

    if mode == 'pytest':
        cmd = [sys.executable, '-m', 'pytest', '-p', 'a3_pytest_plugin', *rest]
    elif mode == 'script':
        if not rest:
            _die('MODE_SCRIPT_REQUIRES_PATH')
        target = Path(rest[0])
        if not target.is_absolute():
            target = HERE / target
        if not target.is_file():
            _die('SCRIPT_NOT_FOUND', detail=str(target))
        cmd = [sys.executable, str(target), *rest[1:]]
    else:
        cmd = [sys.executable, *rest]

    print(json.dumps({'A3_WRAPPER': 'START', 'mode': mode, 'label': label,
                      'run_id': run_id, 'child_cmd': cmd,
                      'assigned_dir': str(assigned), 'db_path': str(db_path),
                      'post_state': str(post_state), **identity, **backend_info,
                      **root_info}, sort_keys=True), flush=True)

    child_status = subprocess.call(cmd, cwd=str(BACKEND), env=env)

    post = validate_post_state(post_state=post_state, db_path=db_path, assigned=assigned,
                               run_id=run_id, interpreter=identity['interpreter'])

    # Q1: neither a successful child nor a failing child may change the meaning of
    # a missing/failed mandatory post-state, and post-processing never rescues a
    # failing child.
    if child_status != 0:
        overall = child_status
    elif post['post_state'] != 'PASS':
        overall = EXIT_POST_STATE
    else:
        overall = EXIT_OK

    summary = {'A3_WRAPPER_FINAL': 'PASS' if overall == 0 else 'FAIL',
               'label': label, 'mode': mode, 'run_id': run_id,
               'child_status': child_status,
               'post_state_status': post['post_state'],
               'overall_status': overall,
               'duration_seconds': round(time.time() - started, 3),
               'db_path': str(db_path), 'assigned_dir': str(assigned),
               'post_state_path': str(post_state),
               'post_state_detail': post}
    print(json.dumps(summary, sort_keys=True, default=str), flush=True)
    (A3_ROOT / 'evidence' / 'poststate' / f'{run_id}.summary.json').write_text(
        json.dumps(summary, sort_keys=True, default=str, indent=2), encoding='utf-8')
    return overall


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
