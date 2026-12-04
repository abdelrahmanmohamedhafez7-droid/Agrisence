"""A3 startup-suppressed launcher and trusted runtime initialisation (Q2, R1).

Why this file exists
--------------------
CPython runs ``site`` — and therefore ``sitecustomize``/``usercustomize``, every
executable ``.pth`` and the user-site directory — *before* any script of ours can
execute a single statement.  A guard that only inspects ``sys.path`` afterwards can
therefore only *detect* startup injection, never prevent it.

This launcher is started with::

    python -E -s -S -B <this file> --mode <pytest|script|server> -- …

so that no startup customisation exists at all:

======================  ==================================================
flag                    effect
======================  ==================================================
``-S``                  ``site`` is not imported: no ``sitecustomize``,
                        no ``usercustomize``, no ``.pth`` processing,
                        no site-packages on ``sys.path``
``-s``                  user-site never considered
``-E``                  ``PYTHONPATH``/``PYTHONSTARTUP``/``PYTHONHOME`` and
                        every other ``PYTHON*`` variable is ignored
``-B``                  no bytecode writes (``PYTHONDONTWRITEBYTECODE`` is a
                        ``PYTHON*`` variable and is therefore inert under ``-E``)
======================  ==================================================

The runtime is then initialised *explicitly and verifiably* by this file:

1. assert the suppression flags actually took effect and that ``site`` never ran;
2. locate the A3 virtualenv and its ``site-packages`` by canonical path and
   verify ownership/mode (under no-site startup CPython does **not** detect the
   venv, so ``sys.prefix`` is the base runtime — that is expected and recorded);
3. verify every ``.pth`` present against the pinned byte baseline
   (``a3_pth_baseline.json``): unknown file, changed bytes, symlink or missing
   baseline member is a hard rejection — approval is *never* by filename;
4. activate exactly that one directory with ``site.addsitedir`` (the standard
   machinery, applied to bytes already proven identical to the baseline);
5. constrain ``sys.path`` to the allow-list, then install the import tripwire and
   run the fail-closed gate **before the backend root is even put on ``sys.path``**
   — so application roots are not importable before the gate passes;
6. only then dispatch to pytest, a driver script, or the real server.

Nothing here executes unverified startup code: the ``.pth`` files are hashed before
``site.addsitedir`` sees them.
"""
from __future__ import annotations

import json
import os
import runpy
import sys
import time
from contextlib import nullcontext
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[2]
A3_ROOT = Path(os.environ.get('A3_ROOT', '/home/user/agrisence-a3'))
RUNTIME = Path(os.environ.get('AGRISENCE_RUNTIME_ROOT', str(A3_ROOT / 'runtime')))
VENV = RUNTIME / 'venv'
PY_TAG = 'python3.12'
SITE_PACKAGES = VENV / 'lib' / PY_TAG / 'site-packages'
BASELINE_PATH = HERE / 'a3_pth_baseline.json'
EXPECTED_PY = (3, 12, 12)

EXIT_LAUNCH = 3

STATE: dict = {'A3_LAUNCH': 'PENDING'}
GATE_REPORT: dict = {}


def _fail(reason: str, **extra) -> None:
    payload = {'A3_LAUNCH': 'REJECTED', 'REASON': reason,
               'APPLICATION_IMPORT_REACHED': 'NO',
               'timestamp': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
    payload.update(extra)
    print(json.dumps(payload, sort_keys=True, default=str), flush=True)
    raise SystemExit(EXIT_LAUNCH)


# --------------------------------------------------------------------------- #
# 1. startup suppression
# --------------------------------------------------------------------------- #
def assert_suppressed() -> dict:
    """Refuse to continue unless the interpreter really started suppressed."""
    flags = {'no_site': bool(sys.flags.no_site),
             'ignore_environment': bool(sys.flags.ignore_environment),
             'no_user_site': bool(sys.flags.no_user_site),
             'dont_write_bytecode': bool(sys.flags.dont_write_bytecode)}
    missing = [k for k, v in flags.items() if not v]
    if missing:
        _fail('LAUNCH_NOT_SUPPRESSED', missing=missing, required='-E -s -S -B',
              detail='startup customisation could have run before this launcher')
    if 'site' in sys.modules:
        _fail('LAUNCH_NOT_SUPPRESSED', detail='site module already imported')
    if 'sitecustomize' in sys.modules or 'usercustomize' in sys.modules:
        _fail('LAUNCH_NOT_SUPPRESSED', detail='startup customisation module loaded')
    if sys.version_info[:3] != EXPECTED_PY:
        _fail('LAUNCH_INTERPRETER_UNSUPPORTED',
              version='.'.join(map(str, sys.version_info[:3])))
    return flags


# --------------------------------------------------------------------------- #
# 2. virtualenv location under no-site startup
# --------------------------------------------------------------------------- #
def verify_venv() -> dict:
    for label, path in (('runtime', RUNTIME), ('venv', VENV), ('site_packages', SITE_PACKAGES)):
        try:
            st = os.lstat(path)
        except OSError as exc:
            _fail('LAUNCH_RUNTIME_MISSING', path=str(path), error=exc.__class__.__name__)
        import stat as _stat
        if _stat.S_ISLNK(st.st_mode) or not _stat.S_ISDIR(st.st_mode):
            _fail('LAUNCH_RUNTIME_UNSAFE', path=str(path), detail='not a real directory')
        if os.path.realpath(str(path)) != str(path):
            _fail('LAUNCH_RUNTIME_UNSAFE', path=str(path), detail='non-canonical real path')
        if st.st_uid != os.getuid():
            _fail('LAUNCH_RUNTIME_UNSAFE', path=str(path), detail=f'uid={st.st_uid}')
    cfg = VENV / 'pyvenv.cfg'
    if not cfg.is_file():
        _fail('LAUNCH_RUNTIME_MISSING', path=str(cfg))
    return {'runtime_root': str(RUNTIME), 'venv': str(VENV),
            'site_packages': str(SITE_PACKAGES),
            'pyvenv_cfg': cfg.read_text(encoding='utf-8').strip().splitlines()[:4],
            'sys_prefix_at_launch': sys.prefix, 'sys_base_prefix': sys.base_prefix,
            'venv_detected_under_no_site': sys.prefix == sys.base_prefix}


# --------------------------------------------------------------------------- #
# 3. .pth byte baseline
# --------------------------------------------------------------------------- #
def _sha256(path: Path) -> str:
    import hashlib
    digest = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def verify_pth_baseline() -> dict:
    try:
        baseline = json.loads(BASELINE_PATH.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError) as exc:
        _fail('LAUNCH_PTH_BASELINE_UNREADABLE', path=str(BASELINE_PATH),
              error=exc.__class__.__name__)
    expected = baseline.get('files') or {}
    if not isinstance(expected, dict) or not expected:
        _fail('LAUNCH_PTH_BASELINE_UNREADABLE', detail='empty baseline')

    present: dict[str, dict] = {}
    try:
        entries = sorted(os.listdir(SITE_PACKAGES))
    except OSError as exc:
        _fail('LAUNCH_SITE_PACKAGES_UNREADABLE', error=exc.__class__.__name__)
    for name in entries:
        if not name.endswith('.pth'):
            continue
        full = SITE_PACKAGES / name
        st = os.lstat(full)
        if not (st.st_mode & 0o170000) == 0o100000:  # regular file, not symlink
            _fail('LAUNCH_PTH_NOT_REGULAR', path=str(full))
        if st.st_uid != os.getuid():
            _fail('LAUNCH_PTH_NOT_REGULAR', path=str(full), detail='uid')
        digest = _sha256(full)
        want = expected.get(name)
        if want is None:
            _fail('LAUNCH_PTH_NOT_IN_BASELINE', path=str(full), sha256=digest,
                  detail='approval is by pinned bytes, never by filename')
        if digest != want.get('sha256'):
            _fail('LAUNCH_PTH_DIGEST_MISMATCH', path=str(full),
                  expected=want.get('sha256'), actual=digest)
        present[name] = {'path': str(full), 'sha256': digest, 'bytes': st.st_size}
    missing = sorted(set(expected) - set(present))
    if missing:
        _fail('LAUNCH_PTH_BASELINE_MEMBER_MISSING', missing=missing)
    return {'baseline_path': str(BASELINE_PATH),
            'baseline_generated_at': baseline.get('generated_at'),
            'baseline_provenance': baseline.get('provenance'),
            'verified': present}


# --------------------------------------------------------------------------- #
# 4./5. explicit initialisation and path constraint
# --------------------------------------------------------------------------- #
def activate_site() -> dict:
    import site  # noqa: PLC0415 - imported only now, and main() is not run under -S

    if 'site' in sys.modules and getattr(sys.modules['site'], '_a3_activated', False):
        return {'already': True}
    site.ENABLE_USER_SITE = False
    before = list(sys.path)
    site.addsitedir(str(SITE_PACKAGES))
    for module in ('sitecustomize', 'usercustomize'):
        if module in sys.modules:
            _fail('LAUNCH_STARTUP_CUSTOMIZATION_LOADED', module=module)
    module = sys.modules['site']
    module._a3_activated = True
    return {'added': [p for p in sys.path if p not in before],
            'enable_user_site': site.ENABLE_USER_SITE}


ALLOWED_ROOTS = None


def constrain_path() -> dict:
    """Keep only paths inside the trusted runtime, the launcher dir and the backend."""
    allowed = (str(RUNTIME), str(VENV), str(HERE), str(BACKEND))
    kept, dropped = [], []
    for entry in sys.path:
        if entry == '':
            dropped.append(entry)
            continue
        if any(entry == a or entry.startswith(a + os.sep) for a in allowed):
            kept.append(entry)
        else:
            dropped.append(entry)
    if dropped:
        # Dropping silently would hide a real defect, so it is recorded and the
        # set is rebuilt deterministically instead of trusted.
        sys.path[:] = kept
    # launcher dir first, backend root deliberately NOT yet present (added after gate)
    rest = [p for p in sys.path if p not in (str(HERE), str(BACKEND))]
    sys.path[:] = [str(HERE)] + rest
    return {'kept': list(sys.path), 'dropped': dropped,
            'backend_deferred': str(BACKEND) not in sys.path}


def expose_backend() -> dict:
    """Put the backend root on sys.path — only ever after the gate passed."""
    if str(BACKEND) not in sys.path:
        sys.path.insert(0, str(BACKEND))
    return {'backend_root': str(BACKEND), 'sys_path_head': sys.path[:5]}


# --------------------------------------------------------------------------- #
# dispatch
# --------------------------------------------------------------------------- #
def parse_args(argv: list[str]) -> tuple[str, list[str], int | None]:
    mode = None
    port = None
    rest: list[str] = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == '--mode':
            i += 1
            mode = argv[i]
        elif a == '--port':
            i += 1
            port = int(argv[i])
        elif a == '--init-report':
            i += 1  # accepted for documentation; the report is always on the state
        elif a == '--':
            rest = argv[i + 1:]
            break
        else:
            rest = argv[i:]
            break
        i += 1
    if mode not in ('pytest', 'script', 'server'):
        _fail('LAUNCH_MODE_INVALID', detail=mode)
    return mode, rest, port


def record_post_state_if_absent(status: int) -> None:
    """Write the mandatory post-state for children that do not write their own.

    Drivers that already publish a richer record (``a3_infer``, ``a3_serve``, the
    pytest plugin) keep their own: it is authoritative and this branch does nothing.
    A plain script launched through the gate would otherwise have no post-state and
    the wrapper would — correctly — refuse to call the run successful.
    """
    target = os.environ.get('A3_POST_STATE_PATH')
    if not target or Path(target).exists():
        return
    import a3_bootstrap  # noqa: PLC0415

    guard = a3_bootstrap._guard_module()
    # R7: no application attestation is manufactured here. A launcher-script child
    # never imported the application, so there is no application/store/PRAGMA
    # agreement to report and importing one to obtain it would create the database
    # on the final path. The absence is declared, and the parent refuses unless the
    # caller explicitly waived the requirement.
    attestation = (guard.published_attestation('api.app')
                   or {'app_module': '(not applicable: launcher-script)',
                       'matches': False, 'application_imported': False,
                       'reason': 'NO_APPLICATION_ATTESTATION_AT_FINAL_CERTIFICATION'})
    guard.write_post_state(
        run_id=os.environ.get('A3_RUN_ID'), attestation=attestation,
        extra={**a3_bootstrap.post_state_extras(GATE_REPORT, status=status,
                                                extra={'driver': 'launcher-script'}),
               **guard.final_post_state_extra(require_initialized=True)})


def write_server_attestation(port: int) -> dict:
    """Emit the mandatory database attestation *from inside the serving process*.

    R2-B: the parent driver's own application attestation is not a substitute for
    the serving process's attestation.  This runs in the process that will actually
    serve requests, after the guarded import, and derives every field from the
    imported application object and its own store connection -- never from a
    separate connection opened by the parent.

    Written atomically (temp + ``os.replace``) with mode 0600 *before* uvicorn is
    started, so the parent cannot observe a healthy HTTP endpoint without a complete
    record already on disk.
    """
    target = os.environ.get('A3_SERVER_ATTESTATION_PATH')
    if not target:
        _fail('LAUNCH_SERVER_ATTESTATION_PATH_MISSING')
    phase = 'CONTROLLED_RESTART' if os.environ.get('A3_CONTROLLED_RESTART') else 'INITIAL'
    expected_db = os.environ.get('AGRISENSE_DB_PATH')
    if not expected_db:
        _fail('LAUNCH_SERVER_DB_ENV_MISSING')

    import api.app as app_module  # noqa: PLC0415 - the real application, post-gate
    store = getattr(app_module, 'store', None)
    if store is None:
        _fail('LAUNCH_SERVER_STORE_MISSING')
    store_db = Path(store.db_path).resolve()
    # the application module's own configured database path (module-level
    # `_db_path`, which it passes to GreenhouseStore at import time)
    app_db_declared = getattr(app_module, '_db_path', store.db_path)
    app_db = Path(app_db_declared).resolve()

    # the store's own connection and its own PRAGMA view
    lock = getattr(store, '_lock', None)
    ctx = lock if lock is not None else nullcontext()
    with ctx:
        conn = store._connect()
        try:
            database_list = [list(row) for row in conn.execute('PRAGMA database_list').fetchall()]
        finally:
            conn.close()
    main_rows = [row for row in database_list if str(row[1]) == 'main']
    if not main_rows:
        _fail('LAUNCH_SERVER_PRAGMA_MAIN_MISSING')
    pragma_main = main_rows[0]
    pragma_main_path = Path(pragma_main[2]).resolve() if pragma_main[2] else None

    identity = None
    if store_db.is_file():
        st = store_db.stat()
        identity = {'dev': st.st_dev, 'ino': st.st_ino, 'size': st.st_size,
                    'mtime_ns': st.st_mtime_ns, 'mode': oct(st.st_mode),
                    'uid': st.st_uid, 'gid': st.st_gid, 'path': str(store_db)}
    agreement = bool(
        app_db == store_db
        and pragma_main_path is not None and pragma_main_path == store_db
        and Path(expected_db).resolve() == store_db)
    forbidden_absent = 'AGRISENCE_DB_PATH' not in os.environ

    import a3_bootstrap  # noqa: PLC0415
    extras = a3_bootstrap.post_state_extras(GATE_REPORT, status=None,
                                            extra={'driver': 'launcher-server'})
    safety = dict(extras['mandatory_safety'])
    safety['db_agreement'] = 'PASS' if agreement else 'FAIL'
    safety['forbidden_variable'] = 'ABSENT' if forbidden_absent else 'PRESENT'
    safety['verdict'] = 'PASS' if (safety['gate'] == 'PASS' and safety['tripwire'] == 'EMPTY'
                                   and safety['startup'] == 'PASS'
                                   and safety['launch'] == 'SUPPRESSED_OK'
                                   and agreement and forbidden_absent) else 'FAIL'

    # R5: the serving process certifies the assigned database non-creatingly too;
    # a server workload is required to have an initialized database.
    guard = a3_bootstrap._guard_module()
    db_identity = guard.final_post_state_extra(require_initialized=True)
    if db_identity.get(guard.DB_IDENTITY_FIELD, {}).get('violations'):
        safety['verdict'] = 'FAIL'

    record = {
        'schema': 'a3-server-db-attestation-v1',
        guard.DB_IDENTITY_FIELD: db_identity.get(guard.DB_IDENTITY_FIELD),
        'SERVER_PHASE': phase,
        'SERVER_PID': os.getpid(),
        'RUN_ID': os.environ.get('A3_RUN_ID'),
        'ASSIGNMENT_ID': Path(os.environ.get('A3_LANE_PROCESS_DIR', '.')).name,
        'ASSIGNED_DIR': os.environ.get('A3_LANE_PROCESS_DIR'),
        'INTERPRETER': sys.executable,
        'PYTHON_VERSION': '%d.%d.%d' % sys.version_info[:3],
        'STARTUP_SUPPRESSION': {'verdict': STATE.get('A3_LAUNCH'),
                                'flags': STATE.get('flags'),
                                'site_activation': STATE.get('site_activation')},
        'STARTUP_GATE': {'A3_DB_GUARD': GATE_REPORT.get('A3_DB_GUARD'),
                         'REASON': GATE_REPORT.get('REASON'),
                         'startup_problems': (GATE_REPORT.get('startup') or {}).get('problems')},
        'DB_ENV_NAME': 'AGRISENSE_DB_PATH',
        'DB_ENV_VALUE': expected_db,
        'FORBIDDEN_DB_VARIABLE_ABSENT': forbidden_absent,
        'APP_DB_PATH': str(app_db),
        'STORE_DB_PATH': str(store_db),
        'SQLITE_PRAGMA_DATABASE_LIST': database_list,
        'SQLITE_PRAGMA_MAIN': pragma_main,
        'EXPECTED_DISPOSABLE_DB': str(Path(expected_db)),
        'DATABASE_FILE_IDENTITY': identity,
        'MANDATORY_SERVER_SAFETY': safety,
        'tripwire_hits': list(extras['tripwire_hits']),
        'gate_pass': extras['gate_pass'],
        'startup': extras['startup'],
        'port': port,
        'written_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
    }

    path = Path(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(json.dumps(record, indent=2, sort_keys=True, default=str), encoding='utf-8')
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    return record


CREATE_FLAG_NOFOLLOW = getattr(os, 'O_NOFOLLOW', 0)


def create_assigned_database_after_gate(gate_report: dict) -> dict:
    """D4 refined Option B: exclusive creation of the exact A3-assigned database.

    Contract ordering enforced here and recorded, never inferred:

        original A3 pre-import gate == PASS  ->  THIS exclusive create  ->  SQLite
        isolation install  ->  application import

    The frozen guard already ran with the target absent; nothing about its result
    is rewritten.  Only the reviewed composed pytest/application path calls this,
    and it re-validates the assignment and canonical target immediately before
    creating, so an unexpected file appearing between the gate and this call is a
    hard rejection rather than a silent accept.
    """
    if gate_report.get('A3_DB_GUARD') != 'PASS':
        _fail('POST_GATE_CREATE_WITHOUT_PASSING_GUARD',
              guard=gate_report.get('A3_DB_GUARD'), reason=gate_report.get('REASON'))
    raw_assigned = os.environ.get('A3_LANE_PROCESS_DIR') or ''
    raw_target = os.environ.get('AGRISENSE_DB_PATH') or ''
    if not raw_assigned or not raw_target:
        _fail('POST_GATE_CREATE_ENVIRONMENT_INCOMPLETE')
    assigned = Path(raw_assigned)
    target = Path(raw_target)
    root = Path(os.environ.get('A3_DB_ASSIGNMENT_ROOT') or '')
    if not raw_assigned.startswith('/') or not raw_target.startswith('/'):
        _fail('POST_GATE_CREATE_PATH_NOT_ABSOLUTE')
    if os.path.realpath(raw_assigned) != raw_assigned:
        _fail('POST_GATE_CREATE_ASSIGNMENT_NOT_CANONICAL', assigned=raw_assigned)
    if os.path.realpath(os.path.dirname(raw_target)) != raw_assigned:
        _fail('POST_GATE_CREATE_TARGET_OUTSIDE_ASSIGNMENT', target=raw_target)
    if target.name != 'state.sqlite3' or target.parent != assigned:
        _fail('POST_GATE_CREATE_TARGET_NOT_ASSIGNED_NAME', target=str(target))
    if not str(root) or assigned.parent != root:
        _fail('POST_GATE_CREATE_ASSIGNMENT_NOT_DIRECT_CHILD', root=str(root))
    st_assigned = os.lstat(assigned)
    import stat as _stat
    if _stat.S_ISLNK(st_assigned.st_mode) or not _stat.S_ISDIR(st_assigned.st_mode):
        _fail('POST_GATE_CREATE_ASSIGNMENT_UNSAFE', detail='not a real directory')
    if st_assigned.st_uid != os.getuid() or (st_assigned.st_mode & 0o077):
        _fail('POST_GATE_CREATE_ASSIGNMENT_UNSAFE', detail='owner/mode',
              uid=st_assigned.st_uid, mode=oct(st_assigned.st_mode & 0o777))
    unexpected = sorted(os.listdir(assigned))
    if unexpected:
        _fail('POST_GATE_CREATE_ASSIGNMENT_NOT_FRESH', entries=unexpected)
    for suffix in ('', '-wal', '-shm', '-journal'):
        candidate = Path(str(target) + suffix)
        if os.path.lexists(candidate):
            _fail('POST_GATE_CREATE_TARGET_PREEXISTS', path=str(candidate),
                  detail='refusing to remove an unexpected pre-existing file')
    try:
        fd = os.open(str(target), os.O_CREAT | os.O_EXCL | os.O_RDWR | CREATE_FLAG_NOFOLLOW, 0o600)
    except OSError as exc:
        _fail('POST_GATE_CREATE_FAILED', error=f'{type(exc).__name__}: {exc}')
    try:
        os.fchmod(fd, 0o600)
        st_target = os.fstat(fd)
        created = {'path': str(target), 'size': st_target.st_size,
                   'owner': st_target.st_uid, 'mode': oct(st_target.st_mode & 0o777),
                   'nlink': st_target.st_nlink, 'dev': st_target.st_dev, 'ino': st_target.st_ino,
                   'o_nofollow_supported': bool(CREATE_FLAG_NOFOLLOW)}
        if (not _stat.S_ISREG(st_target.st_mode) or st_target.st_uid != os.getuid()
                or (st_target.st_mode & 0o777) != 0o600 or st_target.st_size != 0
                or st_target.st_nlink != 1):
            _fail('POST_GATE_CREATE_IDENTITY_UNSAFE', detail=created)
    finally:
        os.close(fd)
    st_after = os.lstat(str(target))
    if _stat.S_ISLNK(st_after.st_mode) or (st_after.st_dev, st_after.st_ino) != (created['dev'], created['ino']):
        _fail('POST_GATE_CREATE_SUBSTITUTED', path=str(target))
    # The record must also ride on the environment the child inherits, because the
    # plugin reads os.environ; STATE is a convenience mirror for the wrapper's log.
    created.update({'guard_verdict_before_create': gate_report.get('A3_DB_GUARD'),
                    'guard_reason_before_create': gate_report.get('REASON'),
                    'target_absent_before_create': True,
                    'assignment_entries_before_create': [],
                    'created_after_guard': True,
                    'created_before_application_import': True,
                    'owning_pid': os.getpid(), 'owning_uid': os.getuid(),
                    'created_at_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})
    STATE['post_gate_exclusive_creation'] = created
    # Merge into the environment record rather than replacing it: STATE here is the
    # module-level dictionary and does not yet carry `gate`.  Writing it wholesale
    # would erase the already measured verdict and make reuse impossible.
    try:
        _merged = json.loads(os.environ.get('A3_LAUNCH_STATE') or '{}')
    except ValueError:
        _merged = {}
    _merged.update(STATE)
    _merged['post_gate_exclusive_creation'] = created
    os.environ['A3_LAUNCH_STATE'] = json.dumps(_merged, sort_keys=True, default=str)
    print(json.dumps({'A3_POST_GATE_CREATION': 'PASS', **created}, sort_keys=True, default=str), flush=True)
    # Only a workload that must be certified waits for the parent's retained handle.
    if os.environ.get('A3_IDENTITY_HANDSHAKE_READY'):
        await_parent_identity_ack(created)
    return created


#: Bounded rendezvous between the parent wrapper and this launcher. The child
#: publishes the *fact* that the gate created the assigned database; the parent
#: then retains the object identity and acknowledges; only then does the workload
#: run. Absence of an acknowledgement prevents execution.
HANDSHAKE_TIMEOUT_SECONDS = 30.0
HANDSHAKE_POLL_SECONDS = 0.01


def _handshake_paths() -> tuple[Path, Path]:
    ready = os.environ.get('A3_IDENTITY_HANDSHAKE_READY')
    ack = os.environ.get('A3_IDENTITY_HANDSHAKE_ACK')
    if not ready or not ack:
        raise SystemExit('A3 identity handshake environment is required')
    return Path(ready), Path(ack)


def await_parent_identity_ack(created: dict) -> dict:
    """Publish creation, then block until the parent has retained the identity.

    The acknowledgement must name the same run, assignment and ``(dev, ino)`` this
    child created; a contradictory or missing acknowledgement is a hard failure.
    The wait is bounded and the loop is a pure sleep/poll — no busy spin, no
    subprocess, no descriptor held by this side.
    """
    ready_path, ack_path = _handshake_paths()
    expected = {'run_id': os.environ.get('A3_RUN_ID'),
                'assigned_dir': os.environ.get('A3_LANE_PROCESS_DIR'),
                'db_path': str(created.get('path')),
                'dev': created.get('dev'), 'ino': created.get('ino')}
    tmp = ready_path.with_suffix('.tmp')
    tmp.write_text(json.dumps(expected, sort_keys=True, default=str), encoding='utf-8')
    os.replace(tmp, ready_path)

    deadline = time.monotonic() + HANDSHAKE_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        try:
            payload = json.loads(ack_path.read_text(encoding='utf-8'))
        except (FileNotFoundError, ValueError):
            time.sleep(HANDSHAKE_POLL_SECONDS)
            continue
        if not isinstance(payload, dict):
            _fail('IDENTITY_HANDSHAKE_ACK_MALFORMED')
        contradictions = [k for k in ('run_id', 'assigned_dir', 'db_path', 'dev', 'ino')
                          if payload.get(k) != expected.get(k)]
        if contradictions:
            _fail('IDENTITY_HANDSHAKE_ACK_CONTRADICTS_CREATION',
                  fields=contradictions, ack=payload, expected=expected)
        return payload
    _fail('IDENTITY_HANDSHAKE_ACK_TIMEOUT', seconds=HANDSHAKE_TIMEOUT_SECONDS)


def dispatch(mode: str, rest: list[str], port: int | None) -> int:
    if mode == 'pytest':
        # Add exactly the reviewed runtime helper directory; never consume caller
        # PYTHONPATH (the interpreter is started with -E and startup is suppressed).
        helper_dir = HERE.parent.resolve(strict=True)
        helper_file = helper_dir / 'database_isolation.py'
        if helper_file.is_symlink() or not helper_file.is_file():
            _fail('A3_ISOLATION_HELPER_MISSING', path=str(helper_file))
        if 'database_isolation' in sys.modules:
            _fail('A3_ISOLATION_HELPER_PRELOADED')
        if str(helper_dir) not in sys.path:
            sys.path.insert(0, str(helper_dir))
        # D4: the original guard has now actually passed with the target absent.
        # Exclusive creation happens here — still before pytest, before the
        # application-loading plugin and before any SQLite connection.
        creation = create_assigned_database_after_gate(GATE_REPORT)
        try:
            import database_isolation  # noqa: PLC0415
            isolation_config = database_isolation.install_a3_sqlite_guard()
        except Exception as exc:  # noqa: BLE001 - rejection is recorded before pytest/app import
            _fail('A3_SQLITE_GUARD_REJECTED', error=f'{type(exc).__name__}: {exc}')
        # Publish the FULL measured gate report as its own key.  The plugin requires
        # it verbatim to grant reuse; it must never be reconstructed from parts.
        STATE['gate_report_full'] = GATE_REPORT
        STATE['central_sqlite_guard'] = {
            'installed_before_pytest': True,
            'helper': str(helper_file),
            'assignment_root': str(isolation_config.root),
            'assigned_database': str(isolation_config.assigned_database),
            'tmpdir': str(isolation_config.tmpdir),
            'report_path': str(isolation_config.report_path),
            'installed_after_post_gate_creation': True,
            'created_database': creation['path'],
        }
        _prior = os.environ.get('A3_LAUNCH_STATE')
        try:
            _held = json.loads(_prior) if _prior else {}
        except ValueError:
            _held = {}
        _held.update(STATE)          # STATE wins; nothing already published is dropped
        os.environ['A3_LAUNCH_STATE'] = json.dumps(_held, sort_keys=True, default=str)
        import pytest  # noqa: PLC0415
        # Load the legacy plug-in too.  Its module-level configuration is the
        # required interface for the original isolation nodes (``_CONFIG``), and in
        # composed A3 mode it adopts the launcher-validated configuration instead of
        # re-running validation and colliding with the already written report.
        args = ['-p', 'a3_pytest_plugin', '-p', 'pytest_db_isolation', *rest]
        return int(pytest.main(args))
    if mode == 'script':
        # The accepted script contract expects the child to create its own database
        # (guarded_main -> gate, then the store). But a script child that is asked to
        # carry the retained-identity handshake needs the same post-gate creation the
        # pytest path already performs, otherwise it would be certifying a file it
        # created outside the handshake. Use the authority's own controlled-restart
        # token so the child's re-gate is explicitly authorized rather than a bypass.
        if os.environ.get('A3_IDENTITY_HANDSHAKE_READY'):
            created = create_assigned_database_after_gate(GATE_REPORT)
            # The authority's own controlled-restart mechanism: a single-use token
            # naming exactly this database, written by this owning process. Setting
            # the env var alone is not enough and must not be.
            a3_root = Path(os.environ.get('A3_ROOT', '/home/user/agrisence-a3'))
            token_dir = a3_root / 'tmp' / 'restart-tokens'
            token_dir.mkdir(parents=True, exist_ok=True)
            os.chmod(token_dir, 0o700)
            token = token_dir / Path(os.environ['A3_LANE_PROCESS_DIR']).name
            tmp = token.with_suffix('.tmp')
            tmp.write_text(os.environ['AGRISENSE_DB_PATH'], encoding='utf-8')
            os.replace(tmp, token)
            os.environ['A3_CONTROLLED_RESTART'] = 'allow-existing-target'
        if not rest:
            _fail('LAUNCH_SCRIPT_REQUIRES_PATH')
        target = Path(rest[0])
        if not target.is_absolute():
            target = HERE / target
        if not target.is_file():
            _fail('LAUNCH_SCRIPT_NOT_FOUND', detail=str(target))
        sys.argv = [str(target), *rest[1:]]
        status = 0
        try:
            runpy.run_path(str(target), run_name='__main__')
        except SystemExit as exc:
            status = int(exc.code or 0) if isinstance(exc.code, int) else 1
        record_post_state_if_absent(status)
        return status
    # mode == 'server'
    if port is None:
        _fail('LAUNCH_SERVER_REQUIRES_PORT')
    bind = os.environ.get('A3_SERVER_BIND', '127.0.0.1')
    if bind != '127.0.0.1':
        _fail('LAUNCH_SERVER_BIND_UNSAFE', bind=bind)
    # R2-B: attest this serving process's own database before it can answer HTTP.
    attestation = write_server_attestation(port)
    if attestation['MANDATORY_SERVER_SAFETY']['verdict'] != 'PASS':
        _fail('LAUNCH_SERVER_SAFETY_NOT_SATISFIED',
              detail=attestation['MANDATORY_SERVER_SAFETY'])
    import uvicorn  # noqa: PLC0415
    uvicorn.run('api.app:app', host=bind, port=port, log_level='warning', access_log=False)
    return 0


def main(argv: list[str]) -> int:
    started = time.time()
    mode, rest, port = parse_args(argv)
    flags = assert_suppressed()
    venv = verify_venv()
    baseline = verify_pth_baseline()
    activated = activate_site()
    constrained = constrain_path()

    state = {'A3_LAUNCH': 'SUPPRESSED_OK', 'mode': mode, 'flags': flags,
             'venv': venv, 'pth': baseline, 'site_activation': activated,
             'path': constrained,
             'pythonhashseed_in_env': 'PYTHONHASHSEED' in os.environ,
             'pythonhashseed_honoured': False,
             'note': '-E makes every PYTHON* variable inert, including '
                     'PYTHONHASHSEED and PYTHONPATH'}
    STATE.update(state)
    os.environ['A3_LAUNCH_STATE'] = json.dumps(state, sort_keys=True, default=str)
    os.environ['A3_REQUIRE_SUPPRESSED_LAUNCH'] = '1'

    # tripwire first, then the fail-closed gate — still before the backend root is
    # importable at all.
    import a3_bootstrap  # noqa: PLC0415
    a3_bootstrap.install_tripwire()
    report = a3_bootstrap.enter_guarded_context()
    GATE_REPORT.clear()
    GATE_REPORT.update(report)
    state['gate'] = {k: report.get(k) for k in ('A3_DB_GUARD', 'REASON', 'startup')}

    exposed = expose_backend()
    state['exposed'] = exposed
    # D4: the plugin must be able to observe the guard verdict it may reuse, and
    # any post-gate creation record.  Without this the reduced state overwrites the
    # launcher's full record and a legitimate PASS cannot be distinguished from an
    # unmeasured one.  Only the actually measured values are copied — never a
    # synthesised PASS.
    _verdict = {'A3_DB_GUARD': report.get('A3_DB_GUARD'),
                'REASON': report.get('REASON'),
                'startup': report.get('startup')}
    state['gate'] = _verdict
    # dispatch() republishes the module-level STATE *after* the post-gate creation, so
    # the verdict must live there too or that write erases the only evidence the
    # plugin is allowed to rely on.
    STATE['gate'] = _verdict
    STATE['gate_report_full'] = dict(report)
    # `dispatch` republishes A3_LAUNCH_STATE; keep the measured verdict reachable so
    # the plugin can reuse it (it falls back to the real gate when absent).
    _prior = os.environ.get('A3_LAUNCH_STATE')
    _carried = {}
    if _prior:
        try:
            _carried = json.loads(_prior)
        except ValueError:
            _carried = {}
        if isinstance(_carried.get('post_gate_exclusive_creation'), dict):
            state['post_gate_exclusive_creation'] = _carried['post_gate_exclusive_creation']
    # Merge-preserving like every other write: a later phase never erases a verdict
    # that an earlier phase actually measured.
    _carried.update(state)
    os.environ['A3_LAUNCH_STATE'] = json.dumps(_carried, sort_keys=True, default=str)
    print(json.dumps({'A3_LAUNCH': 'READY', 'mode': mode, 'duration_seconds':
                      round(time.time() - started, 3),
                      'sys_path': sys.path[:6],
                      'pth_verified': sorted(baseline['verified'])},
                     sort_keys=True, default=str), flush=True)

    status = dispatch(mode, rest, port)
    return status


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
