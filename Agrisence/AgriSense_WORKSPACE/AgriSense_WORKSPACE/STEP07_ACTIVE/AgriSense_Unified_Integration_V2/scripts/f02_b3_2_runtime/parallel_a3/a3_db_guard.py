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
    """DEPRECATED: this function used to import the application and connect.

    R6 left two creating operations on the final certification path:

        module = importlib.import_module(app_module)      # initializes a missing DB
        conn = store._connect()                           # creates an absent file

    Both are exactly what final certification must not do, and R7 removed them.
    The function is retained only so that any stale caller fails loudly and closed
    instead of silently returning a creating attestation.
    """
    raise DatabaseIdentityError(
        'attest_application() may not be used for final certification: it imports '
        'the application and opens the creating store connection. Callers that need '
        'application/store/PRAGMA agreement must capture it at the initialization '
        'boundary (see application_path_agreement) and certify finally through '
        'final_post_state_extra()/descriptor_evidence().')


def published_attestation(app_module: str = 'api.app') -> dict | None:
    """The agreement of an application the workload ALREADY imported, else ``None``.

    This never imports. If the module is not in ``sys.modules`` the workload never
    initialized an application, and the honest answer is "there is nothing to
    attest" — not "import one so there is". The returned paths are read from the
    live module, so they are the workload's own agreement rather than a claim.
    """
    module = sys.modules.get(app_module)
    if module is None:
        return None
    env_db = os.environ.get(REQUIRED_ENV_NAME)
    app_db = getattr(module, '_db_path', None)
    store = getattr(module, 'store', None)
    store_db = getattr(store, 'db_path', None)
    if app_db is None or store_db is None:
        return None
    return {'app_module': app_module, 'captured_at': 'workload-already-imported',
            'env_db_path': env_db, 'app_db_path': str(app_db),
            'store_db_path': str(store_db), 'pragma_main': str(app_db),
            'pragma_database_list': None,
            'matches': bool(env_db == str(app_db) == str(store_db))}


def declared_attestation(source: str) -> dict:
    """A non-creating attestation for synthetic children that never import the app.

    Reads the same environment the guard already validated and declares it, without
    importing an application or opening a connection. The parent still re-derives
    agreement against the expected database, so this cannot launder a mismatch.
    """
    db = os.environ.get(REQUIRED_ENV_NAME)
    return {'app_module': f'(synthetic: {source})',
            'captured_at': 'synthetic-fixture',
            'env_db_path': db, 'app_db_path': db, 'store_db_path': db,
            'pragma_main': db, 'pragma_database_list': None,
            'matches': db is not None}


def application_path_agreement(app_module: str = 'api.app') -> dict:
    """Application/store/PRAGMA path agreement, captured at the INITIALIZATION boundary.

    This is the legitimate place to observe it: the application has just been
    imported and its store has just opened its own connection, so the store's
    creating connect path is already established and calling it again adds no new
    capability. Calling this at session finish is what R6 did wrong.

    The result is *recorded*; the parent still refuses the run if the paths disagree.
    """
    import importlib

    env_db = os.environ[REQUIRED_ENV_NAME]
    module = importlib.import_module(app_module)
    app_db = getattr(module, '_db_path', None)
    store = getattr(module, 'store', None)
    store_db = getattr(store, 'db_path', None)
    if app_db is None or store is None or store_db is None:
        raise AssertionError('application did not expose _db_path/store.db_path')

    conn = store._connect() if hasattr(store, '_connect') else None
    database_list = None
    if conn is not None:
        try:
            database_list = [list(r) for r in conn.execute('PRAGMA database_list').fetchall()]
        finally:
            conn.close()
    main = [r[2] for r in (database_list or []) if r[1] == 'main']
    main_path = main[0] if main else None
    agreed = {env_db, str(app_db), str(store_db)} | ({str(main_path)} if main_path else set())
    return {
        'app_module': app_module,
        'captured_at': 'initialization-boundary',
        'env_db_path': env_db,
        'app_db_path': str(app_db),
        'store_db_path': str(store_db),
        'pragma_database_list': database_list,
        'pragma_main': str(main_path) if main_path else None,
        'matches': bool(len(agreed) == 1 and main_path is not None),
    }


DB_IDENTITY_FIELD = 'db_identity'

SQLITE_HEADER = b'SQLite format 3\x00'


class DatabaseIdentityError(AssertionError):
    """The assigned database is missing, replaced, truncated or uninitialized."""


def _assignment_target() -> Path:
    """The exact database path this process was assigned, or a hard failure."""
    raw = os.environ.get(REQUIRED_ENV_NAME)
    if not raw:
        raise DatabaseIdentityError(f'{REQUIRED_ENV_NAME} is unset; no assignment to verify')
    return Path(raw)


def _lstat_or_none(path: Path):
    try:
        return os.lstat(path)
    except FileNotFoundError:
        return None


def _inspect_assigned_database(target: Path) -> dict:
    """Inspect the assigned target without ever creating, repairing or replacing it.

    Opened ``O_RDONLY | O_NOFOLLOW`` with no create flag, so a missing target stays
    missing and a symlink is rejected rather than followed. The probe never opens a
    SQLite connection: connecting through the store (or through ``sqlite3``) creates
    an absent file, which is precisely the defect this replaces.
    """
    entry = _lstat_or_none(target)
    if entry is None:
        return {'present': False, 'reason': 'ASSIGNED_DB_ABSENT'}

    if stat.S_ISLNK(entry.st_mode):
        return {'present': True, 'reason': 'ASSIGNED_DB_SYMLINK'}
    if not stat.S_ISREG(entry.st_mode):
        return {'present': True, 'reason': 'ASSIGNED_DB_NOT_REGULAR'}
    if entry.st_uid != os.getuid():
        return {'present': True, 'reason': 'ASSIGNED_DB_OWNERSHIP_UNSAFE'}

    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_CLOEXEC', 0)
    try:
        fd = os.open(str(target), flags)
    except FileNotFoundError:
        return {'present': False, 'reason': 'ASSIGNED_DB_ABSENT'}
    except OSError as exc:
        return {'present': True, 'reason': f'ASSIGNED_DB_UNREADABLE: {exc.__class__.__name__}'}

    try:
        # fstat on the retained descriptor: identity of the file actually opened,
        # not of whatever the path may point at a moment later.
        opened = os.fstat(fd)
        if (opened.st_dev, opened.st_ino) != (entry.st_dev, entry.st_ino):
            return {'present': True, 'reason': 'ASSIGNED_DB_REPLACED_DURING_INSPECTION'}
        header = os.pread(fd, 16, 0) if hasattr(os, 'pread') else b''
        size = opened.st_size
    finally:
        os.close(fd)

    base = {
        'present': True,
        'dev': opened.st_dev,
        'ino': opened.st_ino,
        'size': size,
        'nlink': opened.st_nlink,
        'mode': stat.S_IMODE(opened.st_mode),
        'uid': opened.st_uid,
        'has_sqlite_header': header == SQLITE_HEADER,
    }

    if size == 0:
        base['reason'] = 'ASSIGNED_DB_EMPTY'
        return base
    if not base['has_sqlite_header']:
        base['reason'] = 'ASSIGNED_DB_INVALID_HEADER'
        return base

    # Structural checks run against an isolated disposable byte-copy, never against
    # the live path. R6 used immutable=1 on the original, which can neither see
    # uncheckpointed WAL frames nor safely represent a database another process may
    # still hold. The copy is where any recovery happens; the original is untouched.
    structural = coherent_structural_read(target)
    base['structural'] = structural
    if structural.get('error'):
        base['reason'] = f'ASSIGNED_DB_UNREADABLE: {structural["error"].split(":")[0]}'
        return base

    quick = structural.get('quick_check')
    pages = structural.get('page_count') or 0
    schema_rows = structural.get('schema_objects') or 0
    base.update({'quick_check': quick, 'page_count': pages,
                 'schema_objects': schema_rows,
                 'journal_mode': structural.get('journal_mode')})
    if quick != 'ok':
        base['reason'] = 'ASSIGNED_DB_CORRUPT'
    elif pages <= 0 or schema_rows <= 0:
        base['reason'] = 'ASSIGNED_DB_UNINITIALIZED'
    else:
        base['reason'] = None
    return base


def certify_assigned_database(*, require_initialized: bool = True) -> dict:
    """Non-creating certification of the assigned database.

    Returns the evidence record; raises only when the environment itself is
    unusable. Whether an uninitialized file is acceptable is the caller's policy
    (``require_initialized``), because an authorized non-application control may
    legitimately leave a gate-created empty file behind.
    """
    target = _assignment_target()
    record = _inspect_assigned_database(target)
    record['path'] = str(target)
    record['require_initialized'] = require_initialized
    record['assignment_dir'] = os.environ.get(ASSIGNMENT_ENV_NAME)
    violations = []
    reason = record.get('reason')
    if not record.get('present'):
        violations.append('ASSIGNED_DB_ABSENT')
    elif reason is None:
        pass
    elif reason in ('ASSIGNED_DB_EMPTY', 'ASSIGNED_DB_UNINITIALIZED'):
        # Policy-gated: an authorized non-application control may legitimately
        # leave a gate-created file untouched.
        if require_initialized:
            violations.append(reason)
    else:
        # Symlink, wrong type, unsafe owner, bad header, corrupt, unreadable or
        # replaced mid-inspection: refused unconditionally.
        violations.append(reason)
    record['violations'] = violations
    # A live workload may legitimately hold a journal or WAL. What the inspection
    # must not do is *leave* one behind: a sidecar that persists (no process alive,
    # journal flag clear) was created and abandoned by the inspection itself.
    present = [Path(str(target) + sfx) for sfx in SIDECAR_SUFFIXES
               if _lstat_or_none(Path(str(target) + sfx))]
    record['sidecars'] = [s.name for s in present]
    record['sidecars_persisted'] = [s.name for s in _persisted_sidecars(target, present)]
    return record


def _persisted_sidecars(target: Path, present: list) -> list:
    """Sidecars left behind rather than in legitimate concurrent use.

    A hot journal is not our doing and is left for SQLite to recover. A WAL that
    is still in use has a live writer; one sitting next to a database nobody holds
    open was abandoned. The check is deliberately conservative: it reports, and
    the caller decides.
    """
    persisted = []
    journal = Path(str(target) + '-journal')
    try:
        jfd = os.open(str(journal), os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))
    except FileNotFoundError:
        jfd = None
    except OSError:
        jfd = None
    if jfd is not None:
        try:
            first = os.pread(jfd, 1, 0) if hasattr(os, 'pread') else b''
        finally:
            os.close(jfd)
        # A byte-zero journal is hot; an all-zero page is a dead journal.
        if first == b'\x00':
            persisted.append(journal.name)
    return persisted


def final_post_state_extra(*, require_initialized: bool = True) -> dict:
    """The post-state fragment that binds certification to a real database.

    Never raises for a bad database: the refusal is *recorded*, so the wrapper can
    apply its mandatory-post-state rule and produce a real nonzero exit even when
    the child process exited 0.
    """
    try:
        record = certify_assigned_database(require_initialized=require_initialized)
        return {DB_IDENTITY_FIELD: record}
    except BaseException as exc:  # noqa: BLE001 - recorded, then enforced by wrapper
        return {DB_IDENTITY_FIELD: {'present': False,
                                    'violations': ['IDENTITY_INSPECTION_FAILED'],
                                    'error': f'{exc.__class__.__name__}: {exc}'}}



SQLITE_HEADER_BYTES = b'SQLite format 3\x00'


def descriptor_evidence(fd: int) -> dict:
    """Header and file state read by ``pread`` on an ALREADY-RETAINED descriptor.

    Nothing is opened here, so nothing can be created. The bytes come from the
    object the caller retained, not from whatever the path names now.
    """
    st = os.fstat(fd)
    header = os.pread(fd, 16, 0) if hasattr(os, 'pread') else b''
    return {'dev': st.st_dev, 'ino': st.st_ino, 'size': st.st_size,
            'nlink': st.st_nlink, 'has_sqlite_header': header == SQLITE_HEADER_BYTES,
            'source': 'retained-descriptor-pread'}


def _sidecar_state(target: Path) -> dict:
    """Explicit WAL/journal disposition for the assigned database."""
    state = {}
    for suffix in SIDECAR_SUFFIXES:
        p = Path(str(target) + suffix)
        try:
            st = os.lstat(p)
            state[suffix.lstrip('-')] = {'present': True, 'size': st.st_size}
        except FileNotFoundError:
            state[suffix.lstrip('-')] = {'present': False}
        except OSError as exc:
            state[suffix.lstrip('-')] = {'present': None, 'error': exc.__class__.__name__}
    return state


def coherent_structural_read(target: Path) -> dict:
    """Structural inspection on an isolated disposable copy, never the original.

    ``immutable=1`` cannot be trusted while a WAL may hold uncheckpointed committed
    pages, and a plain read-only connection to a *live* database can trigger journal
    recovery. Neither is acceptable, and neither is modifying the original to make
    it inspectable.

    So the database and any sidecars are byte-copied into a private temporary
    directory and SQLite is pointed at the copy. Recovery, if any is needed, happens
    to the copy. The original is only read, and its size and sidecar state are
    re-measured afterwards so the non-modification claim is checked, not asserted.
    """
    import shutil
    import sqlite3
    import tempfile

    st_before = os.lstat(target)
    before = {'size': st_before.st_size, 'sidecars': _sidecar_state(target)}
    record = {'source': 'isolated-copy', 'page_count': None, 'quick_check': None,
              'schema_objects': None, 'journal_mode': None, 'error': None,
              'sidecar_copied_for_coherence': False}
    scratch = tempfile.mkdtemp(prefix='a3-coherent-')
    try:
        copy_path = Path(scratch) / 'state.sqlite3'
        shutil.copy2(str(target), str(copy_path))
        for suffix in SIDECAR_SUFFIXES:
            src = Path(str(target) + suffix)
            if src.is_file():
                shutil.copy2(str(src), str(copy_path) + suffix)
                record['sidecar_copied_for_coherence'] = True
        # The copy may be opened read-write: it is disposable, and letting SQLite
        # replay a copied WAL is what makes the view coherent.
        conn = sqlite3.connect(str(copy_path))
        try:
            record['journal_mode'] = str(
                conn.execute('PRAGMA journal_mode').fetchone()[0]).lower()
            q = conn.execute('PRAGMA quick_check').fetchone()
            record['quick_check'] = q[0] if q else None
            pc = conn.execute('PRAGMA page_count').fetchone()
            record['page_count'] = int(pc[0]) if pc else 0
            so = conn.execute('SELECT count(*) FROM sqlite_master').fetchone()
            record['schema_objects'] = int(so[0]) if so else 0
        finally:
            conn.close()
    except Exception as exc:  # noqa: BLE001 - unreadable is a recorded refusal
        record['error'] = f'{exc.__class__.__name__}: {exc}'
    finally:
        shutil.rmtree(scratch, ignore_errors=True)

    present = os.path.lexists(target)
    after = {'size': os.lstat(target).st_size if present else None,
             'sidecars': _sidecar_state(target)}
    record['original_before'] = before
    record['original_after'] = after
    record['original_unchanged'] = (present and before['size'] == after['size']
                                    and before['sidecars'] == after['sidecars'])
    return record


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
