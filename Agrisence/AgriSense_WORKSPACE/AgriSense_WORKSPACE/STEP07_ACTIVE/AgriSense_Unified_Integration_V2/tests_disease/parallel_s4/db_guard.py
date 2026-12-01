"""A2 R3 fail-closed lane database-safety guard (pytest plugin).

Earliest safe execution boundary: the trusted lane wrapper
(``tests_disease.parallel_s4.run_lane``) runs this gate before any
application-capable startup, and pytest re-runs it via
``-p tests_disease.parallel_s4.db_guard`` before collection.  EVERY
prerequisite is validated before ``api.app`` is imported; an unsafe
configuration aborts with exit status 3 BEFORE any application import,
database connection, or write.

Correct variable: ``AGRISENSE_DB_PATH`` (present and non-empty).
Forbidden variable: ``AGRISENCE_DB_PATH`` (entirely absent, including the
empty set).  Runtime variable ``AGRISENCE_RUNTIME_ROOT`` is legitimate when
set and is recorded as such.

Independent assignment (R3): the process directory is bound through the
lane-local variable ``AGRISENCE_LANE_PROCESS_DIR`` allocated by the trusted
wrapper — never inferred from the database path.  The database target's
parent must equal that assignment exactly; the broad A2 temporary naming
rule alone is never sufficient.

Symlink-aware absence (R3, A2-R2-DB-02): target and sidecar absence is
established with ``os.lstat`` (dangling links are present, not absent);
unexpected inspection failures are unsafe.  The repository default database
and sidecars are observed the same way.

Attestation (R3): report fields record actual membership/values only — an
absent forbidden variable is recorded as null, never as the correct
variable's value.  An internal consistency assertion rejects contradictory
reports.
"""
from __future__ import annotations

import json
import os
import stat
import sys
import time
from pathlib import Path

FORBIDDEN_ENV_NAME = 'AGRISENCE_DB_PATH'
REQUIRED_ENV_NAME = 'AGRISENSE_DB_PATH'
RUNTIME_ROOT_ENV = 'AGRISENCE_RUNTIME_ROOT'
ASSIGNMENT_ENV_NAME = 'AGRISENCE_LANE_PROCESS_DIR'
EXIT_STATUS = 3

# The single trusted lane assignment root.  Direct children created by the
# wrapper's mkdtemp are the only acceptable process directories.
ASSIGNMENT_ROOT = '/tmp/agrisence-a2-cp02'

# Modules that must not be imported before the pre-import gate passes.
PREMATURE_MODULES = (
    'api.app',
    'agrisense.api',
    'services.persistence',
    'services',
    'component_registry',
    'agrisense.registry',
)


def _repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / '.git').exists():
            return parent
    raise RuntimeError('Repository root not found from lane module location')


def _backend_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _default_db_path(backend_root: Path) -> Path:
    return backend_root / 'data' / 'agrisense_state.sqlite3'


def _sidecars(target: Path) -> list[Path]:
    return [target, Path(str(target) + '-wal'), Path(str(target) + '-shm'),
            Path(str(target) + '-journal')]


def _lstat_present(path: Path) -> bool:
    """Symlink-aware presence: True for files, dirs AND dangling symlinks.

    Raises OSError on inspection failure — callers must treat that as unsafe.
    """
    try:
        os.lstat(path)
        return True
    except FileNotFoundError:
        return False
    # Other OSError (EACCES, ELOOP, ...) propagates: unexpected inspection
    # failure is unsafe and must not be treated as absence.


def _failure(reason: str, report: dict, *, exit_code: int = EXIT_STATUS) -> None:
    """Print the JSON verdict and abort WITHOUT importing the application."""
    report.update({
        'UNSAFE_CONFIGURATION_REJECTED': 'YES',
        'REASON': reason,
        'DB_GUARD_JSON': 'FAIL',
        'exit_code': exit_code,
        'timestamp': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
    })
    report.setdefault('APPLICATION_IMPORT_REACHED', 'NO')
    _assert_attestation_consistent(report)
    print(json.dumps(report, sort_keys=True, default=str), flush=True)
    sys.stdout.flush()
    raise SystemExit(exit_code)


def _assert_attestation_consistent(report: dict) -> None:
    """R3-D: membership flags and value fields must agree exactly."""
    forb = report.get('FORBIDDEN_ENV_PRESENT')
    val = report.get('FORBIDDEN_VAR_VALUE')
    if forb == 'NO' and val is not None:
        raise AssertionError('attestation inconsistency: absent forbidden var has a value')
    if forb == 'YES' and not isinstance(val, str):
        raise AssertionError('attestation inconsistency: present forbidden var lacks a value')
    req = report.get('CORRECT_ENV_PRESENT')
    req_val = report.get('CORRECT_VAR_VALUE')
    if req == 'NO' and req_val is not None:
        raise AssertionError('attestation inconsistency: absent correct var has a value')
    if req == 'YES' and not isinstance(req_val, str):
        raise AssertionError('attestation inconsistency: present correct var lacks a value')


def _component_contains(child: Path, root: Path) -> bool:
    try:
        child.relative_to(root)
        return True
    except ValueError:
        return False


def _validate_assignment(report: dict) -> Path:
    """Independent process-directory assignment validation (R3 §5.2)."""
    raw = os.environ.get(ASSIGNMENT_ENV_NAME)
    if raw is None or raw == '':
        _failure('ASSIGNMENT_UNSET_OR_INVALID', report)
    report['ASSIGNED_PROCESS_DIR'] = raw
    assigned = Path(raw)
    if not assigned.is_absolute() or str(assigned) != raw:
        _failure('ASSIGNMENT_UNSET_OR_INVALID', report)
    if '..' in assigned.parts or '.' in assigned.parts:
        _failure('ASSIGNMENT_UNSET_OR_INVALID', report)
    root = Path(ASSIGNMENT_ROOT)
    try:
        root_stat = os.lstat(root)
    except OSError:
        _failure('ASSIGNMENT_UNSET_OR_INVALID', report)
    if stat.S_ISLNK(root_stat.st_mode) or not stat.S_ISDIR(root_stat.st_mode):
        _failure('ASSIGNMENT_ROOT_UNSAFE', report)
    if assigned.parent != root:
        # Not a direct child of the trusted assignment root: reject even if
        # the name looks lane-owned (broad naming rule is never sufficient).
        _failure('ASSIGNMENT_UNSET_OR_INVALID', report)
    try:
        st = os.lstat(assigned)
    except OSError:
        _failure('ASSIGNMENT_UNSET_OR_INVALID', report)
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        _failure('ASSIGNMENT_UNSET_OR_INVALID', report)
    if st.st_uid != os.getuid():
        _failure('ASSIGNMENT_OWNERSHIP_UNSAFE', report)
    if st.st_mode & 0o077:
        # Private permissions required: no group/other bits at all.
        _failure('ASSIGNMENT_PERMISSIONS_UNSAFE', report)
    if _component_contains(assigned, Path('/home/user/.agrisence-a2')) or \
            _component_contains(assigned, Path('/home/user/.cache/agrisence-a2')):
        _failure('ASSIGNMENT_UNSET_OR_INVALID', report)
    return assigned


def preimport_gate(*, backend_root: Path | None = None,
                   control_file: Path | None = None) -> dict:
    """Fail-closed validation executed BEFORE any application import.

    Returns the positive report only when every prerequisite holds; otherwise
    prints a rejection JSON and raises SystemExit(3) without importing the
    application.  ``backend_root`` and ``control_file`` remain explicit test
    seams; the process-directory assignment always comes from
    ``AGRISENCE_LANE_PROCESS_DIR``.
    """
    backend = Path(backend_root) if backend_root is not None else _backend_root()
    repo = _repo_root()
    control = Path(control_file) if control_file is not None else Path('/tmp/agrisence-a2/db_path_control')
    right_value = os.environ.get(REQUIRED_ENV_NAME)
    right_present = REQUIRED_ENV_NAME in os.environ
    wrong_present = FORBIDDEN_ENV_NAME in os.environ
    wrong_value = os.environ.get(FORBIDDEN_ENV_NAME) if wrong_present else None
    report: dict = {
        'FORBIDDEN_ENV_NAME': FORBIDDEN_ENV_NAME,
        'REQUIRED_ENV_NAME': REQUIRED_ENV_NAME,
        'ASSIGNMENT_ENV_NAME': ASSIGNMENT_ENV_NAME,
        'CORRECT_ENV_NAME': REQUIRED_ENV_NAME,
        'CORRECT_VAR_NAME': REQUIRED_ENV_NAME,
        'CORRECT_ENV_PRESENT': 'YES' if (right_present and right_value) else 'NO',
        'CORRECT_VAR_NAME_PRESENT': 'YES' if (right_present and right_value) else 'NO',
        'CORRECT_VAR_VALUE': right_value if (right_present and right_value) else None,
        'FORBIDDEN_ENV_PRESENT': 'YES' if wrong_present else 'NO',
        'FORBIDDEN_VAR_PRESENT': 'YES' if wrong_present else 'NO',
        # R3-D: actual value of the FORBIDDEN variable only (null when
        # absent) — never the correct variable's value.
        'FORBIDDEN_VAR_VALUE': wrong_value,
        'backend_root': str(backend),
        'repo_root': str(repo),
        'control_file': str(control),
        'AGRISENCE_RUNTIME_ROOT': os.environ.get(RUNTIME_ROOT_ENV),
        'database_write': 'NONE_BY_GUARD',
        'APPLICATION_IMPORT_REACHED': 'NO',
    }
    _assert_attestation_consistent(report)

    # --- Phase 1: every prerequisite, strictly before any import. ---
    # E01 backend root structure (real repository backend unless test seam).
    if not (backend / 'agrisense' / 'api.py').is_file() or not (backend / 'component_registry.json').is_file():
        _failure('BACKEND_ROOT_INVALID', report)
    # E02 diagnostic control file must not exist.
    if control.exists():
        _failure('DIAGNOSTIC_CONTROL_PRESENT', report)
    # E03 startup-hook / premature-import boundary.
    for name in ('sitecustomize', 'usercustomize'):
        if name in sys.modules:
            _failure(f'STARTUP_HOOK_LOADED:{name}', report)
    for name in PREMATURE_MODULES:
        if name in sys.modules:
            report['APPLICATION_IMPORT_REACHED'] = 'YES'
            _failure(f'PREMATURE_IMPORT:{name}', report)
    # E04 forbidden variable must be entirely absent (including empty-set).
    if wrong_present:
        _failure('FORBIDDEN_VAR_PRESENT', report)
    # E05 correct variable present and non-empty.
    if not right_present or not right_value:
        _failure('CORRECT_VAR_MISSING_OR_EMPTY', report)
    report['expected_db_path'] = right_value

    # E06 independent assignment validation (never inferred from the path).
    assigned = _validate_assignment(report)

    # E07 absolute, no traversal, canonical spelling.
    raw = Path(right_value)
    if not raw.is_absolute():
        _failure('DB_PATH_NOT_ABSOLUTE', report)
    if '..' in raw.parts or '.' in raw.parts:
        _failure('DB_PATH_TRAVERSAL_COMPONENT', report)
    if str(raw) != right_value:
        _failure('DB_PATH_NOT_CANONICAL', report)

    # E08 parent inspection: lstat first (symlink-aware), then the most
    # specific causal reason: protected roots > historical locations >
    # assignment binding (lane-named parents) > lane-name rejection.
    parent_literal = raw.parent
    try:
        pst = os.lstat(parent_literal)
    except OSError:
        _failure('DB_PARENT_MISSING', report)
    if stat.S_ISLNK(pst.st_mode) or not stat.S_ISDIR(pst.st_mode):
        _failure('DB_PARENT_SYMLINK', report)
    for root in (repo, backend, Path('/home/user/.agrisence-a2'),
                 Path('/home/user/.cache/agrisence-a2')):
        if _component_contains(parent_literal, root):
            _failure('DB_PATH_INSIDE_PROTECTED_ROOT', report)
    for marker in ('recovery-materials',):
        if any(marker in part for part in parent_literal.parts):
            _failure('DB_PATH_HISTORICAL_LOCATION', report)
    if parent_literal != assigned:
        # Not the independently assigned directory: reject even when the
        # parent is an otherwise-valid A2 temporary directory.  The broad
        # lane naming rule alone is never sufficient proof of assignment.
        name = parent_literal.parts[2] if len(parent_literal.parts) > 2 else ''
        lane_named = (name == 'agrisence-a2' or name.startswith('agrisence-a2-'))
        if not lane_named:
            _failure('DB_PARENT_NOT_LANE_OWNED', report)
        _failure('TARGET_PARENT_NOT_ASSIGNED', report)
    resolved_parent = assigned
    if raw.name in ('', '.', '..'):
        _failure('DB_PATH_NOT_CANONICAL', report)

    target = resolved_parent / raw.name
    report['resolved_target'] = str(target)

    # E10 symlink-aware absence of the target itself (dangling link counts
    # as present).  Inspection failures propagate as unsafe.
    try:
        if _lstat_present(target):
            if target.is_symlink():
                _failure('TARGET_SYMLINK', report)
            _failure('EXISTING_DB_OR_SIDECAR', report)
    except OSError:
        _failure('TARGET_INSPECTION_FAILED', report)

    # E11 symlink-aware absence of every applicable sidecar.
    for sidecar in _sidecars(target)[1:]:
        try:
            if _lstat_present(sidecar):
                if sidecar.is_symlink():
                    _failure('SIDECAR_SYMLINK', report)
                _failure('EXISTING_DB_OR_SIDECAR', report)
        except OSError:
            _failure('TARGET_INSPECTION_FAILED', report)

    # E12 repository default DB + sidecars: symlink-aware observation
    # (a dangling default symlink is still an unexpected default object).
    default = _default_db_path(backend)
    for sidecar in _sidecars(default):
        try:
            if _lstat_present(sidecar):
                _failure('UNEXPECTED_DEFAULT_DB', report)
        except OSError:
            _failure('UNEXPECTED_DEFAULT_DB', report)

    # E13 runtime root (if assigned) must be a separate absolute directory.
    rr = os.environ.get(RUNTIME_ROOT_ENV)
    if rr is not None:
        if not rr or not Path(rr).is_absolute():
            _failure('RUNTIME_ROOT_UNSAFE', report)
        if _component_contains(resolved_parent, Path(rr)):
            _failure('DB_PATH_INSIDE_RUNTIME_ROOT', report)

    report['all_preimport_checks_passed'] = 'YES'
    _assert_attestation_consistent(report)
    return report


def verify_after_import(report: dict) -> dict:
    """In-process positive attestation: app, store and PRAGMA identify the
    target; records the R3 positive-initialization disclosure fields."""
    target = os.environ.get(REQUIRED_ENV_NAME, '')
    assigned = os.environ.get(ASSIGNMENT_ENV_NAME, '')
    report['APPLICATION_IMPORT_REACHED'] = 'YES'
    import api.app  # noqa: PLC0415  (deliberately after the pre-import gate)
    app_db = getattr(api.app, '_db_path', None)
    if str(app_db) != target:
        _failure('API_APP_DB_PATH_MISMATCH', report)
    store = getattr(api.app, 'store', None)
    if store is None or str(getattr(store, 'db_path', None)) != target:
        _failure('GREENHOUSE_STORE_DB_PATH_MISMATCH', report)
    with store._connect() as conn:
        rows = list(conn.execute('PRAGMA database_list').fetchall())
    main = [r for r in rows if r[1] == 'main']
    if not main or str(main[0][2]) != target:
        _failure('PRAGMA_MAIN_MISMATCH', report)

    # Sidecar confinement: every existing sidecar must live in the assigned
    # directory (no stray objects elsewhere).
    confined = True
    for sidecar in _sidecars(Path(target)):
        try:
            if _lstat_present(sidecar) and sidecar.parent != Path(assigned):
                confined = False
        except OSError:
            confined = False
    if not confined:
        _failure('SIDECAR_CONFINEMENT_FAILED', report)

    report.update({
        'UNSAFE_CONFIGURATION_REJECTED': 'NO',
        'DB_GUARD_JSON': 'PASS',
        'ACTUAL_ASSIGNED_PROCESS_DIRECTORY': assigned,
        'ACTUAL_APPLICATION_DATABASE_PATH': str(app_db),
        'ACTUAL_STORE_DATABASE_PATH': str(store.db_path),
        'ACTUAL_PRAGMA_MAIN_PATH': str(main[0][2]),
        'CANONICAL_AGREEMENT': 'YES',
        'SIDECAR_CONFINEMENT': 'YES',
        'PROTECTED_DEFAULT_DATABASE_STATE': 'ABSENT',
        'api_app_db_path': str(app_db),
        'store_db_path': str(store.db_path),
        'pragma_main': str(main[0][2]),
        'FORBIDDEN_ENV_PRESENT': 'NO',
        'FORBIDDEN_VAR_PRESENT': 'NO',
        'FORBIDDEN_VAR_VALUE': None,
        'APPLICATION_IMPORT_REACHED': 'YES',
        # R3-D disclosure: the positive sequence DOES initialize the real
        # application and creates its disposable database.
        'database_write': 'POSITIVE_DISPOSABLE_DB_INITIALIZATION',
        'POSITIVE_INITIALIZATION_DISCLOSURE':
            'positive_sequence_initializes_application_and_disposable_db',
        'timestamp': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
    })
    _assert_attestation_consistent(report)
    return report


def gate_or_exit() -> dict:
    """Run the full guard; abort with exit 3 on any failure."""
    report = preimport_gate()
    try:
        report = verify_after_import(report)
    except SystemExit:
        raise
    except BaseException as exc:  # noqa: BLE001 - fail closed on anything
        _failure(f'APP_VERIFICATION_ERROR:{type(exc).__name__}:{exc}', report)
    print(json.dumps(report, sort_keys=True, default=str), flush=True)
    sys.stdout.flush()
    return report


def pytest_configure(config):  # pytest plugin entry
    """Fail closed BEFORE collection or any application import.

    R3: no collectonly bypass — collection imports application modules, so
    the same prerequisites apply to collection-only invocations.
    """
    import pytest  # noqa: PLC0415  (only available under pytest)
    try:
        gate_or_exit()
    except SystemExit as exc:
        pytest.exit(reason=f'Unsafe configuration rejected (exit {exc.code})',
                    returncode=EXIT_STATUS)
    except BaseException as exc:  # noqa: BLE001
        print(json.dumps({'DB_GUARD_JSON': 'FAIL',
                          'UNSAFE_CONFIGURATION_REJECTED': 'YES',
                          'APPLICATION_IMPORT_REACHED': 'NO',
                          'REASON': f'GUARD_ERROR:{type(exc).__name__}:{exc}'},
                         sort_keys=True), flush=True)
        pytest.exit(reason=f'Guard error: {exc}', returncode=EXIT_STATUS)
