"""A3 local fail-closed database-safety guard for application-capable execution.

Scope (deliberately finite): the A3 lane needs *one* trustworthy pre-import
boundary and *one* trustworthy post-execution boundary around the real backend,
its generators, its inference paths and its test suites.  This module is that
boundary.  It is stdlib-only, lane-local, and is never imported by application
code or by the shared runtime scripts.

Contract
--------
* Correct variable:   ``AGRISENSE_DB_PATH``   — required, non-empty.
* Forbidden variable: ``AGRISENCE_DB_PATH``   — must be entirely absent, including
  when set to the empty string.
* Process assignment: ``A3_LANE_PROCESS_DIR`` — allocated by the trusted wrapper
  (``a3_run.py``), never inferred from the database path, never caller-supplied.

Ordering matters and is causal: every prerequisite below is evaluated *before*
``api.app`` / ``agrisense`` / ``services`` / ``component_registry`` are imported,
and before any database connection is opened.  A rejection prints a JSON verdict
and exits without importing the application, so no store is constructed and the
default database is never touched.

Qualifications covered here
---------------------------
Q2  Startup / pre-import boundary: ``startup_boundary()`` records the actual
    interpreter startup state (user-site disabled, no ``sitecustomize`` /
    ``usercustomize``, enumerated ``.pth`` files, controlled ``sys.path`` and a
    clean ``sys.modules`` for application roots) and combines it with an import
    tripwire installed by the caller *before* the gate runs.
Q3  Assignment-root safety: ``validate_assignment_root()`` checks the trusted
    parent-root itself (lstat, real directory, ownership, private mode, canonical
    identity) before any child assignment is used.
"""
from __future__ import annotations

import json
import os
import stat
import sys
import time
from pathlib import Path

REQUIRED_ENV_NAME = 'AGRISENSE_DB_PATH'
FORBIDDEN_ENV_NAME = 'AGRISENCE_DB_PATH'
ASSIGNMENT_ENV_NAME = 'A3_LANE_PROCESS_DIR'
ASSIGNMENT_ROOT_ENV = 'A3_DB_ASSIGNMENT_ROOT'
POST_STATE_ENV_NAME = 'A3_POST_STATE_PATH'
CONTROLLED_RESTART_ENV = 'A3_CONTROLLED_RESTART'
CONTROLLED_RESTART_VALUE = 'allow-existing-target'
DEFAULT_ASSIGNMENT_ROOT = '/home/user/agrisence-a3/db-assignments'

EXIT_GUARD = 3        # guard rejection from a plain interpreter / script
EXIT_PYTEST_GUARD = 4  # guard rejection surfaced through pytest.UsageError
EXIT_POST_STATE = 5    # mandatory post-state missing, malformed or failed

# Roots that must never be imported before the gate passes.
APP_ROOTS = ('api', 'agrisense', 'services', 'component_registry',
             'controllers', 'rules', 'models', 'config', 'data_collection')

# Destinations that are always refused as a database target.
PROTECTED_PREFIXES = (
    '/home/user/.cache/agrisence-',
    '/home/user/.agrisence-',
    '/tmp/agrisence-',
)

SIDECAR_SUFFIXES = ('-wal', '-shm', '-journal')

# ``.pth`` approval is by pinned bytes, never by filename (R1/F03).  The baseline
# is a freeze of the bytes actually installed in the A3 virtualenv and is verified
# here for every ``.pth`` visible on ``sys.path``: an unknown file, a digest
# mismatch, a symlink or a missing baseline member is a hard rejection.
PTH_BASELINE_PATH = Path(__file__).resolve().parent / 'a3_pth_baseline.json'
PTH_BASELINE_ENV = 'A3_PTH_BASELINE'
SUPPRESSED_LAUNCH_ENV = 'A3_REQUIRE_SUPPRESSED_LAUNCH'
LAUNCH_STATE_ENV = 'A3_LAUNCH_STATE'


def load_pth_baseline() -> tuple[dict, str]:
    """Return (baseline files mapping, baseline path) or ({}, reason)."""
    raw = os.environ.get(PTH_BASELINE_ENV) or str(PTH_BASELINE_PATH)
    try:
        payload = json.loads(Path(raw).read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        return {}, f'{exc.__class__.__name__}: {raw}'
    files = payload.get('files')
    if not isinstance(files, dict) or not files:
        return {}, f'empty baseline: {raw}'
    return files, raw


def _sha256(path: str) -> str | None:
    import hashlib
    try:
        with open(path, 'rb') as fh:
            return hashlib.sha256(fh.read()).hexdigest()
    except OSError:
        return None


# --------------------------------------------------------------------------- #
# primitives
# --------------------------------------------------------------------------- #
def sidecars(target: Path) -> list[Path]:
    return [target] + [Path(str(target) + s) for s in SIDECAR_SUFFIXES]


def lstat_present(path: Path) -> bool:
    """Symlink-aware presence: True for files, directories AND dangling links.

    Inspection failure other than FileNotFoundError propagates: an unexpected
    error means *unknown*, which is unsafe and must not be read as absence.
    """
    try:
        os.lstat(path)
        return True
    except FileNotFoundError:
        return False


def canonical_path(raw: str, field: str) -> str:
    """Return the canonical absolute form of *raw*, or raise ValueError.

    Rejects relative paths, empty strings, '.'/'..' components and any string
    that is not already in normalised form — aliases are refused rather than
    silently rewritten.
    """
    if not raw or not isinstance(raw, str):
        raise ValueError(f'{field}: empty')
    if not raw.startswith('/'):
        raise ValueError(f'{field}: not absolute')
    parts = Path(raw).parts
    if any(p in ('.', '..') for p in parts):
        raise ValueError(f'{field}: non-canonical component')
    if str(Path(raw)) != raw:
        raise ValueError(f'{field}: not normalised')
    return raw


def _fail(reason: str, report: dict, *, exit_code: int = EXIT_GUARD,
          extra: dict | None = None) -> None:
    report.update({
        'A3_DB_GUARD': 'FAIL',
        'UNSAFE_CONFIGURATION_REJECTED': 'YES',
        'REASON': reason,
        'APPLICATION_IMPORT_REACHED': 'NO',
        'DATABASE_MUTATION': 'NONE_BY_GUARD',
        'exit_code': exit_code,
        'timestamp': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
    })
    if extra:
        report.update(extra)
    print(json.dumps(report, sort_keys=True, default=str), flush=True)
    raise SystemExit(exit_code)


def _stat_ok_owner(mode_bits: int, uid: int) -> bool:
    return mode_bits & 0o077 == 0 and uid == os.getuid()


# --------------------------------------------------------------------------- #
# Q3 — trusted assignment parent-root
# --------------------------------------------------------------------------- #
def validate_assignment_root(root: Path) -> dict:
    """Validate the trusted assignment parent-root itself (Q3).

    Returns a description dict.  Raises ValueError with a precise reason when
    the root is unsafe; the caller converts that into a rejection.
    """
    raw = str(root)
    try:
        canonical_path(raw, 'assignment_root')
    except ValueError as exc:
        raise ValueError(f'ASSIGNMENT_ROOT_UNSAFE: {exc}') from exc
    try:
        st = os.lstat(root)
    except OSError as exc:
        raise ValueError(f'ASSIGNMENT_ROOT_UNSAFE: missing ({exc.__class__.__name__})') from exc
    if stat.S_ISLNK(st.st_mode):
        raise ValueError('ASSIGNMENT_ROOT_UNSAFE: symlink')
    if not stat.S_ISDIR(st.st_mode):
        raise ValueError('ASSIGNMENT_ROOT_UNSAFE: not a directory')
    if os.path.realpath(raw) != raw:
        raise ValueError('ASSIGNMENT_ROOT_UNSAFE: non-canonical real path')
    if st.st_uid != os.getuid():
        raise ValueError('ASSIGNMENT_ROOT_OWNERSHIP_UNSAFE: uid mismatch')
    if st.st_mode & 0o077:
        raise ValueError('ASSIGNMENT_ROOT_PERMISSIONS_UNSAFE: group/other bits set')
    return {
        'assignment_root': raw,
        'mode': oct(st.st_mode & 0o777),
        'uid': st.st_uid,
        'realpath': os.path.realpath(raw),
    }


def validate_assignment(assigned_raw: str, root: Path) -> dict:
    """Validate the process-specific directory handed to this process."""
    try:
        canonical_path(assigned_raw, 'assignment')
    except ValueError as exc:
        raise ValueError(f'ASSIGNMENT_UNSET_OR_INVALID: {exc}') from exc
    assigned = Path(assigned_raw)
    if assigned.parent != root:
        raise ValueError('ASSIGNMENT_UNSET_OR_INVALID: not a direct child of the trusted root')
    try:
        st = os.lstat(assigned)
    except OSError as exc:
        raise ValueError(f'ASSIGNMENT_UNSET_OR_INVALID: missing ({exc.__class__.__name__})') from exc
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        raise ValueError('ASSIGNMENT_UNSET_OR_INVALID: not a real directory')
    if os.path.realpath(assigned_raw) != assigned_raw:
        raise ValueError('ASSIGNMENT_UNSET_OR_INVALID: non-canonical real path')
    if st.st_uid != os.getuid():
        raise ValueError('ASSIGNMENT_OWNERSHIP_UNSAFE: uid mismatch')
    if st.st_mode & 0o077:
        raise ValueError('ASSIGNMENT_PERMISSIONS_UNSAFE: group/other bits set')
    return {'assigned_dir': assigned_raw, 'mode': oct(st.st_mode & 0o777), 'uid': st.st_uid}


# --------------------------------------------------------------------------- #
# Q2 — actual startup / pre-import boundary
# --------------------------------------------------------------------------- #
def _pth_inventory() -> list[str]:
    """Enumerate executable ``.pth`` files visible on sys.path (Q2 evidence)."""
    found: list[str] = []
    for entry in sys.path:
        if not entry or not os.path.isdir(entry):
            continue
        try:
            names = sorted(os.listdir(entry))
        except OSError:
            continue
        for name in names:
            if name.endswith('.pth'):
                found.append(os.path.join(entry, name))
    return found


def startup_boundary() -> dict:
    """Record and constrain the actual Python startup state (Q2).

    Nothing here is claimed to be earlier than it is: the earliest boundary this
    lane can establish is the first statement of its own bootstrap (the pytest
    plugin import or the wrapper-injected preamble), which is *before* collection
    and *before* any application import.  The tripwire the caller installs at that
    same point records any application-root import attempted earlier in practice.
    """
    import site  # local import: reading site state must not perturb sys.modules earlier

    import_before_gate = sorted(m for m in sys.modules if m.split('.')[0] in APP_ROOTS)
    report = {
        'user_site_enabled': bool(site.ENABLE_USER_SITE),
        'sitecustomize_loaded': 'sitecustomize' in sys.modules,
        'usercustomize_loaded': 'usercustomize' in sys.modules,
        'pth_files': _pth_inventory(),
        'pythonpath': [p for p in os.environ.get('PYTHONPATH', '').split(':') if p],
        'pythonstartup_set': bool(os.environ.get('PYTHONSTARTUP')),
        'pythonhome_set': bool(os.environ.get('PYTHONHOME')),
        'pythonnousersite': os.environ.get('PYTHONNOUSERSITE'),
        'sys_path_head': sys.path[:4],
        'app_modules_imported_before_gate': import_before_gate,
        'interpreter': sys.executable,
        'version': '.'.join(str(v) for v in sys.version_info[:3]),
    }
    problems = []
    if report['sitecustomize_loaded']:
        problems.append('SITECUSTOMIZE_ACTIVE')
    if report['usercustomize_loaded']:
        problems.append('USERCUSTOMIZE_ACTIVE')
    if report['user_site_enabled']:
        problems.append('USER_SITE_ACTIVE')
    if report['pythonstartup_set']:
        problems.append('PYTHONSTARTUP_ACTIVE')
    if report['pythonhome_set']:
        problems.append('PYTHONHOME_ACTIVE')
    if import_before_gate:
        problems.append('APPLICATION_IMPORTED_BEFORE_GATE')
    for p in report['pythonpath']:
        if any(p.startswith(x) for x in PROTECTED_PREFIXES):
            problems.append(f'PROTECTED_PYTHONPATH:{p}')
    baseline_files, baseline_src = load_pth_baseline()
    report['pth_baseline'] = baseline_src
    report['pth_verified'] = {}
    if not baseline_files:
        problems.append(f'PTH_BASELINE_UNREADABLE:{baseline_src}')
    for pth in report['pth_files']:
        name = os.path.basename(pth)
        try:
            st = os.lstat(pth)
        except OSError:
            problems.append(f'PTH_UNREADABLE:{pth}')
            continue
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
            problems.append(f'PTH_NOT_REGULAR:{pth}')
            continue
        digest = _sha256(pth)
        want = (baseline_files or {}).get(name)
        if want is None:
            # Not "allowed because the filename looks standard" — only bytes that
            # match the pinned baseline are ever executed.
            problems.append(f'PTH_NOT_IN_BASELINE:{pth}')
        elif digest != want.get('sha256'):
            problems.append(f'PTH_DIGEST_MISMATCH:{pth}:{digest}')
        else:
            report['pth_verified'][name] = digest
        try:
            text = Path(pth).read_text(encoding='utf-8', errors='replace')
        except OSError:
            problems.append(f'PTH_UNREADABLE:{pth}')
            continue
        for line in text.splitlines():
            line = line.strip()
            if 'api' in line or 'agrisense' in line or 'services' in line:
                problems.append(f'PTH_REFERENCES_APP:{pth}:{line}')
    missing_baseline = sorted(set(baseline_files or {}) - set(report['pth_verified']))
    if missing_baseline:
        problems.append(f'PTH_BASELINE_MEMBER_MISSING:{missing_baseline}')

    # -- suppressed-launch evidence (R1/F03) --------------------------------- #
    launch_raw = os.environ.get(LAUNCH_STATE_ENV)
    launch_state: dict = {}
    if launch_raw:
        try:
            launch_state = json.loads(launch_raw)
        except ValueError:
            problems.append('LAUNCH_STATE_MALFORMED')
    report['launch'] = {
        'present': bool(launch_state),
        'verdict': launch_state.get('A3_LAUNCH'),
        'flags': launch_state.get('flags'),
        'backend_deferred_until_after_gate': (launch_state.get('exposed') or {}).get(
            'backend_root') is not None,
        'pythonhashseed_honoured': launch_state.get('pythonhashseed_honoured'),
    }
    if os.environ.get(SUPPRESSED_LAUNCH_ENV) == '1':
        if not (sys.flags.no_site and sys.flags.ignore_environment and sys.flags.no_user_site):
            problems.append('LAUNCH_NOT_SUPPRESSED')
        if launch_state.get('A3_LAUNCH') != 'SUPPRESSED_OK':
            problems.append('LAUNCH_STATE_ABSENT')

    # -- an application root must not be shadowed by an untrusted path entry -- #
    backend_root = Path(__file__).resolve().parents[3]
    for entry in sys.path:
        if not entry or not os.path.isdir(entry):
            continue
        try:
            same_as_backend = Path(entry).resolve() == backend_root
        except OSError:
            same_as_backend = False
        if same_as_backend:
            break
        for app in APP_ROOTS:
            if os.path.exists(os.path.join(entry, app)):
                problems.append(f'APP_ROOT_SHADOWED:{app}:{entry}')
    if problems:
        report['problems'] = problems
    return report


# --------------------------------------------------------------------------- #
# the gate
# --------------------------------------------------------------------------- #
def _default_db(backend: Path) -> Path:
    return backend / 'data' / 'agrisense_state.sqlite3'


def preimport_gate(*, backend_root: Path | str | None = None,
                   assignment_root: Path | str | None = None,
                   env: dict | None = None,
                   exit_code: int = EXIT_GUARD) -> dict:
    """Fail-closed validation, executed before any application import."""
    environ = os.environ if env is None else env
    backend = Path(backend_root) if backend_root is not None else _backend_root()
    root_raw = str(assignment_root or environ.get(ASSIGNMENT_ROOT_ENV) or DEFAULT_ASSIGNMENT_ROOT)

    req_present = REQUIRED_ENV_NAME in environ
    req_value = environ.get(REQUIRED_ENV_NAME)
    forb_present = FORBIDDEN_ENV_NAME in environ
    forb_value = environ.get(FORBIDDEN_ENV_NAME)
    assign_raw = environ.get(ASSIGNMENT_ENV_NAME)

    report: dict = {
        'A3_DB_GUARD': 'PENDING',
        'backend_root': str(backend),
        'interpreter': sys.executable,
        'run_id': environ.get('A3_RUN_ID'),
        'REQUIRED_ENV_NAME': REQUIRED_ENV_NAME,
        'FORBIDDEN_ENV_NAME': FORBIDDEN_ENV_NAME,
        'ASSIGNMENT_ENV_NAME': ASSIGNMENT_ENV_NAME,
        'CORRECT_ENV_PRESENT': 'YES' if (req_present and req_value) else 'NO',
        'CORRECT_VAR_VALUE': req_value if (req_present and req_value) else None,
        'FORBIDDEN_ENV_PRESENT': 'YES' if forb_present else 'NO',
        'FORBIDDEN_VAR_VALUE': forb_value if forb_present else None,
        'ASSIGNMENT_ROOT': root_raw,
        'APPLICATION_IMPORT_REACHED': 'NO',
        'DATABASE_MUTATION': 'NONE_BY_GUARD',
    }

    # -- A: forbidden variable must be entirely absent (including empty). -- #
    if forb_present:
        _fail('FORBIDDEN_ENV_PRESENT', report, exit_code=exit_code,
              extra={'forbidden_value_repr': repr(forb_value)})

    # -- B: correct variable must be present and non-empty. --------------- #
    if not req_present or not req_value:
        _fail('MISSING_REQUIRED_ENV', report, exit_code=exit_code)

    # -- C: the database target must be canonical. ------------------------ #
    try:
        db_raw = canonical_path(req_value, 'AGRISENSE_DB_PATH')
    except ValueError as exc:
        _fail('DB_PATH_NOT_CANONICAL', report, exit_code=exit_code,
              extra={'detail': str(exc)})
    db_path = Path(db_raw)
    report['DB_PATH'] = db_raw

    # -- D (Q3): the trusted parent-root is validated BEFORE its child. --- #
    root = Path(root_raw)
    try:
        report['root_check'] = validate_assignment_root(root)
    except ValueError as exc:
        _fail(str(exc), report, exit_code=exit_code)

    # -- E: the process assignment must be present and match the root. --- #
    if not assign_raw:
        _fail('ASSIGNMENT_UNSET_OR_INVALID: missing', report, exit_code=exit_code)
    try:
        report['assignment_check'] = validate_assignment(assign_raw, root)
    except ValueError as exc:
        _fail(str(exc), report, exit_code=exit_code)
    assigned = Path(assign_raw)
    report['ASSIGNED_PROCESS_DIR'] = assign_raw

    # -- F: the database must live directly inside this assignment. ------ #
    if db_path.parent != assigned:
        _fail('DB_PATH_OUTSIDE_ASSIGNMENT', report, exit_code=exit_code,
              extra={'db_parent': str(db_path.parent), 'assigned': assign_raw})
    if db_path == assigned:
        _fail('DB_PATH_OUTSIDE_ASSIGNMENT: target is the assignment dir', report,
              exit_code=exit_code)

    # -- G: protected, repository and sibling destinations are refused. --- #
    for prefix in PROTECTED_PREFIXES:
        if db_raw.startswith(prefix):
            _fail('DB_PATH_PROTECTED_DESTINATION', report, exit_code=exit_code,
                  extra={'prefix': prefix})
    for protected in (backend, backend.parent, Path('/home/user/Agrisence')):
        try:
            db_path.relative_to(protected)
        except ValueError:
            continue
        _fail('DB_PATH_INSIDE_REPOSITORY_OR_CHECKOUT', report, exit_code=exit_code,
              extra={'protected': str(protected)})
    default_db = _default_db(backend)
    if db_path == default_db:
        _fail('DB_PATH_IS_APPLICATION_DEFAULT', report, exit_code=exit_code)

    # -- H: symlink-aware absence of the target and its sidecars. --------- #
    # Sole exception: an explicitly authorised controlled restart, bound to a
    # single-use token written by the owning A3 process for THIS assignment.  The
    # token must name this exact database; without it the ordinary rule applies.
    restart_allowed = False
    if environ.get(CONTROLLED_RESTART_ENV) == CONTROLLED_RESTART_VALUE:
        a3_root = Path(environ.get('A3_ROOT', '/home/user/agrisence-a3'))
        token = a3_root / 'tmp' / 'restart-tokens' / assigned.name
        report['controlled_restart_token'] = str(token)
        try:
            token_text = token.read_text(encoding='utf-8').strip() if token.is_file() else None
        except OSError:
            token_text = None
        if token_text != db_raw:
            _fail('CONTROLLED_RESTART_NOT_AUTHORISED', report, exit_code=exit_code,
                  extra={'token_present': token.is_file(), 'token_matches': False})
        for candidate in sidecars(db_path):
            try:
                present = lstat_present(candidate)
            except OSError as exc:
                _fail('TARGET_INSPECTION_FAILED', report, exit_code=exit_code,
                      extra={'path': str(candidate), 'error': exc.__class__.__name__})
            if not present:
                continue
            st = os.lstat(candidate)
            if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
                _fail('CONTROLLED_RESTART_TARGET_UNSAFE', report, exit_code=exit_code,
                      extra={'path': str(candidate)})
            if st.st_uid != os.getuid():
                _fail('CONTROLLED_RESTART_TARGET_UNSAFE', report, exit_code=exit_code,
                      extra={'path': str(candidate), 'detail': 'uid'})
        unexpected = [e for e in os.listdir(assigned) if e not in
                      {'state.sqlite3'} | {f'state.sqlite3{x}' for x in SIDECAR_SUFFIXES}]
        if unexpected:
            _fail('CONTROLLED_RESTART_TARGET_UNSAFE', report, exit_code=exit_code,
                  extra={'entries': unexpected})
        restart_allowed = lstat_present(db_path)
        report['CONTROLLED_RESTART'] = 'AUTHORISED' if restart_allowed else 'TOKEN_ONLY'
    for candidate in ([] if restart_allowed else sidecars(db_path)):
        try:
            present = lstat_present(candidate)
        except OSError as exc:
            _fail('TARGET_INSPECTION_FAILED', report, exit_code=exit_code,
                  extra={'path': str(candidate), 'error': exc.__class__.__name__})
        if present:
            _fail('TARGET_OR_SIDECAR_ALREADY_EXISTS', report, exit_code=exit_code,
                  extra={'path': str(candidate)})

    # -- I: the repository default database must be absent as well. ------ #
    for candidate in sidecars(default_db):
        try:
            present = lstat_present(candidate)
        except OSError as exc:
            _fail('DEFAULT_INSPECTION_FAILED', report, exit_code=exit_code,
                  extra={'path': str(candidate)})
        if present:
            _fail('APPLICATION_DEFAULT_DB_PRESENT', report, exit_code=exit_code,
                  extra={'path': str(candidate)})

    # -- J: the backend we are about to import must be the real one. ----- #
    if not (backend / 'agrisense' / 'api.py').is_file() or not (backend / 'component_registry.json').is_file():
        _fail('BACKEND_ROOT_INVALID', report, exit_code=exit_code)

    # -- K (Q2): startup state must be the constrained one. ------------- #
    startup = startup_boundary()
    report['startup'] = startup
    if startup.get('problems'):
        _fail('STARTUP_BOUNDARY_UNSAFE', report, exit_code=exit_code,
              extra={'problems': startup['problems']})

    report['A3_DB_GUARD'] = 'PASS'
    return report


# --------------------------------------------------------------------------- #
# in-process attestation (child side)
# --------------------------------------------------------------------------- #
def _backend_root() -> Path:
    return Path(__file__).resolve().parents[3]


def attest_application(app_module: str = 'api.app') -> dict:
    """Import the real application and verify app/store/PRAGMA agreement.

    Must only be called *after* ``preimport_gate`` passed.  The store is the one
    the application itself constructed during import, so a mismatch here means
    the application did not honour the guarded environment.
    """
    import importlib
    import sqlite3

    module = importlib.import_module(app_module)
    env_db = os.environ[REQUIRED_ENV_NAME]
    app_db = getattr(module, '_db_path', None)
    store = getattr(module, 'store', None)
    store_db = getattr(store, 'db_path', None)
    if app_db is None or store is None or store_db is None:
        raise AssertionError('application did not expose _db_path/store.db_path')

    # PRAGMA over a connection obtained through the store's own connect path.
    conn = store._connect() if hasattr(store, '_connect') else sqlite3.connect(str(store_db))
    try:
        database_list = conn.execute('PRAGMA database_list').fetchall()
    finally:
        conn.close()
    main = [row[2] for row in database_list if row[1] == 'main']
    main_path = main[0] if main else None

    result = {
        'app_module': app_module,
        'env_db_path': env_db,
        'app_db_path': str(app_db),
        'store_db_path': str(store_db),
        'pragma_database_list': [list(row) for row in database_list],
        'pragma_main': main_path,
        'matches': bool(str(app_db) == str(store_db) == str(main_path) == env_db),
    }
    if not result['matches']:
        raise AssertionError(f'app/store/PRAGMA mismatch: {json.dumps(result, default=str)}')
    return result


def write_post_state(*, run_id: str | None, attestation: dict | None,
                     extra: dict | None = None) -> Path:
    """Write the child-side mandatory post-state record.

    The wrapper treats a missing, malformed or incomplete record as a mandatory
    post-state failure (nonzero overall status) regardless of the child exit code.
    """
    target = os.environ.get(POST_STATE_ENV_NAME)
    if not target:
        raise SystemExit('A3_POST_STATE_PATH is required for post-state attestation')
    payload = {
        'run_id': run_id or os.environ.get('A3_RUN_ID'),
        'attestation': attestation or {},
        'assigned_dir': os.environ.get(ASSIGNMENT_ENV_NAME),
        'db_path': os.environ.get(REQUIRED_ENV_NAME),
        'assignment_root': os.environ.get(ASSIGNMENT_ROOT_ENV),
        'interpreter': sys.executable,
        'version': '.'.join(str(v) for v in sys.version_info[:3]),
        'timestamp': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
    }
    if extra:
        payload.update(extra)
    path = Path(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(payload, sort_keys=True, default=str), encoding='utf-8')
    os.replace(tmp, path)
    return path


def post_state_requirements() -> dict:
    """Field requirements the wrapper enforces on the child post-state."""
    return {
        'required_keys': ('run_id', 'attestation', 'assigned_dir', 'db_path', 'interpreter', 'version'),
        'attestation_keys': ('app_module', 'env_db_path', 'app_db_path', 'store_db_path', 'pragma_main', 'matches'),
    }


def main(argv: list[str] | None = None) -> int:
    """CLI entry point: ``python a3_db_guard.py`` validates the current env."""
    argv = list(sys.argv[1:] if argv is None else argv)
    backend = argv[0] if argv else None
    report = preimport_gate(backend_root=backend)
    print(json.dumps(report, sort_keys=True, default=str), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
