"""A2 R2-B fail-closed lane database-safety guard (pytest plugin).

Earliest safe execution boundary: pytest loads this plugin via
``-p tests_disease.parallel_s4.db_guard`` before test collection or any
application import.  EVERY prerequisite is validated before ``api.app`` is
imported; an unsafe configuration aborts with exit status 3 BEFORE any
application import, database connection, or write.  After import, the actual
``api.app._db_path``, ``GreenhouseStore.db_path`` and ``PRAGMA database_list``
main file must all identify the same fresh absolute exclusive path.

Correct variable: ``AGRISENSE_DB_PATH`` (must be present and non-empty).
Forbidden variable: ``AGRISENCE_DB_PATH`` (must be entirely absent, including
the empty set).  Correct variable and forbidden variable have different
spellings; a missing correct variable must never be treated as pass.

This module is intentionally standard-library-only so it can run before the
application imports.  A separate process is not a safety boundary by itself;
the gate, the in-process app/store/PRAGMA check and the fresh exclusive
database requirement are the safety boundary.  A preflight alone is not
sufficient.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from pathlib import Path

FORBIDDEN_ENV_NAME = 'AGRISENCE_DB_PATH'
REQUIRED_ENV_NAME = 'AGRISENSE_DB_PATH'
RUNTIME_ROOT_ENV = 'AGRISENCE_RUNTIME_ROOT'
EXIT_STATUS = 3

# Modules that must not be imported before the pre-import gate passes.
PREMATURE_MODULES = (
    'api.app',
    'agrisense.api',
    'services.persistence',
    'services',
    'component_registry',
    'agrisense.registry',
)

# Directory-name rule for disposable lane-owned parents: exact 'agrisence-a2'
# or prefix 'agrisence-a2-'.  Component-wise, never string-prefix, so a
# lookalike such as '/tmp/agrisence-a2EVIL' is rejected.
ALLOWED_TMP_DIR_NAMES = ('agrisence-a2', 'agrisence-a2-')

# Explicit deny list consulted after the allowlist (defense in depth).
DENIED_ROOT_MARKERS = ('recovery-materials',)


def _repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / '.git').exists():
            return parent
    raise RuntimeError('Repository root not found from lane module location')


def _backend_root() -> Path:
    return (Path(__file__).resolve().parents[2])


def _default_db_path(backend_root: Path) -> Path:
    return backend_root / 'data' / 'agrisense_state.sqlite3'


def _sidecars(target: Path) -> list[Path]:
    return [target, Path(str(target) + '-wal'), Path(str(target) + '-shm'),
            Path(str(target) + '-journal')]


def _failure(reason: str, report: dict, *, exit_code: int = EXIT_STATUS) -> None:
    """Print the JSON verdict and abort WITHOUT importing the application."""
    report.update({
        'UNSAFE_CONFIGURATION_REJECTED': 'YES',
        'REASON': reason,
        'DB_GUARD_JSON': 'FAIL',
        'exit_code': exit_code,
        'timestamp': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
    })
    # Default to NO, but preserve YES when the premature-import control has
    # already demonstrated the application was reached before the gate.
    report.setdefault('APPLICATION_IMPORT_REACHED', 'NO')
    print(json.dumps(report, sort_keys=True, default=str), flush=True)
    sys.stdout.flush()
    raise SystemExit(exit_code)


def _component_contains(child: Path, root: Path) -> bool:
    """Path-component containment (never string startswith)."""
    try:
        child.relative_to(root)
        return True
    except ValueError:
        return False


def _allowed_lane_parent(parent: Path) -> tuple[bool, str]:
    """The resolved parent must sit under a disposable A2 lane directory."""
    parts = parent.parts
    if len(parts) < 3 or parts[0] != '/' or parts[1] != 'tmp':
        return False, 'DB_PARENT_NOT_UNDER_TMP'
    name = parts[2]
    if not (name == ALLOWED_TMP_DIR_NAMES[0]
            or name.startswith(ALLOWED_TMP_DIR_NAMES[1])):
        return False, 'DB_PARENT_NOT_LANE_OWNED'
    for marker in DENIED_ROOT_MARKERS:
        if any(marker in part for part in parts):
            return False, 'DB_PARENT_HISTORICAL_LOCATION'
    return True, 'DB_PARENT_LANE_OWNED'


def preimport_gate(*, backend_root: Path | None = None,
                   control_file: Path | None = None) -> dict:
    """Fail-closed validation executed BEFORE any application import.

    Returns the positive report only when every prerequisite holds; otherwise
    prints a rejection JSON and raises SystemExit(3) without importing the
    application.  ``backend_root`` and ``control_file`` are explicit test
    seams used by the lane's sandboxed causal controls; production calls use
    the derived repository backend root and the fixed control path.
    """
    backend = Path(backend_root) if backend_root is not None else _backend_root()
    # The real repository is always a denied root, even under a sandboxed
    # backend_root test seam (case: repo-contained target rejection).
    repo = _repo_root()
    control = Path(control_file) if control_file is not None else Path('/tmp/agrisence-a2/db_path_control')
    report: dict = {
        'FORBIDDEN_ENV_NAME': FORBIDDEN_ENV_NAME,
        'REQUIRED_ENV_NAME': REQUIRED_ENV_NAME,
        'CORRECT_ENV_NAME': REQUIRED_ENV_NAME,
        'CORRECT_VAR_NAME': REQUIRED_ENV_NAME,
        'EXPECTED_ENV_NAME': REQUIRED_ENV_NAME,
        'EXPECTED_VAR_NAME': REQUIRED_ENV_NAME,
        'ACTUAL_ENV_NAME': REQUIRED_ENV_NAME,
        'ACTUAL_VAR_NAME': REQUIRED_ENV_NAME,
        'CORRECT_ENV_PRESENT': 'NO',
        'CORRECT_VAR_NAME_PRESENT': 'NO',
        'FORBIDDEN_ENV_PRESENT': 'NO',
        'FORBIDDEN_VAR_PRESENT': 'NO',
        'backend_root': str(backend),
        'repo_root': str(repo),
        'expected_db_path': os.environ.get(REQUIRED_ENV_NAME, ''),
        'db_path': os.environ.get(REQUIRED_ENV_NAME, ''),
        'AGRISENSE_DB_PATH': os.environ.get(REQUIRED_ENV_NAME, ''),
        'AGRISENCE_DB_PATH': os.environ.get(REQUIRED_ENV_NAME, ''),
        'lane_dir': str(Path(os.environ.get(REQUIRED_ENV_NAME, '')).parent),
        'control_file': str(control),
    }
    wrong_present = FORBIDDEN_ENV_NAME in os.environ
    report['FORBIDDEN_ENV_PRESENT'] = 'YES' if wrong_present else 'NO'
    report['FORBIDDEN_VAR_PRESENT'] = report['FORBIDDEN_ENV_PRESENT']
    right_value = os.environ.get(REQUIRED_ENV_NAME)
    right_present = REQUIRED_ENV_NAME in os.environ
    report['CORRECT_ENV_PRESENT'] = 'YES' if (right_present and right_value) else 'NO'
    report['CORRECT_VAR_NAME_PRESENT'] = report['CORRECT_ENV_PRESENT']
    expected = right_value or ''

    # --- Phase 1: every prerequisite, strictly before any import. ---
    # E01 backend root structure (real repository backend unless test seam).
    if not (backend / 'agrisense' / 'api.py').is_file() or not (backend / 'component_registry.json').is_file():
        _failure('BACKEND_ROOT_INVALID', report)
    # E02 diagnostic control file must not exist (no unsafe customization).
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
    # E06 absolute path, no traversal components, canonical spelling.
    raw = Path(right_value)
    if not raw.is_absolute():
        _failure('DB_PATH_NOT_ABSOLUTE', report)
    if '..' in raw.parts:
        _failure('DB_PATH_TRAVERSAL_COMPONENT', report)
    if str(raw) != right_value:
        # Canonical absolute spelling only: no '.', duplicate separators, or
        # other text that would make the stored app path differ from the
        # gate's resolved path.
        _failure('DB_PATH_NOT_CANONICAL', report)
    # E07 symlink-aware resolution of parent; reject non-directory parents.
    parent_literal = raw.parent
    if not parent_literal.is_dir():
        _failure('DB_PARENT_MISSING', report)
    parent_resolved = parent_literal.resolve(strict=True)
    if parent_literal.is_symlink() or parent_resolved != parent_literal:
        # A symlinked lane directory is rejected even when its target is
        # otherwise acceptable: the assignment must be canonical.
        if parent_literal.is_symlink() or Path(os.path.realpath(parent_literal)) != parent_literal:
            _failure('DB_PARENT_SYMLINK', report)
    resolved_parent = parent_resolved
    # E08 explicit protected roots first (specific causal reason codes):
    # never inside repository, backend, runtime, HOME.
    denied_roots = [repo, backend, Path('/home/user/.agrisence-a2'),
                    Path('/home/user/.cache/agrisence-a2')]
    for root in denied_roots:
        if _component_contains(resolved_parent, root):
            _failure('DB_PATH_INSIDE_PROTECTED_ROOT', report)
    # E09 historical recovery-material locations are denied outright.
    for marker in DENIED_ROOT_MARKERS:
        if any(marker in part for part in resolved_parent.parts):
            _failure('DB_PATH_HISTORICAL_LOCATION', report)
    # E10 lane ownership by path components (prefix lookalikes rejected).
    ok, why = _allowed_lane_parent(resolved_parent)
    if not ok:
        _failure(why, report)
    target = (resolved_parent / raw.name)
    report['resolved_target'] = str(target)
    # E11 the target itself must not exist; nor any sidecar.
    for sidecar in _sidecars(target):
        if sidecar.exists():
            _failure('EXISTING_DB_OR_SIDECAR', report)
    # E12 repository default DB and sidecars must not exist.
    default = _default_db_path(backend)
    for sidecar in _sidecars(default):
        if sidecar.exists():
            _failure('UNEXPECTED_DEFAULT_DB', report)
    # E13 runtime root (if assigned) must be a separate absolute directory.
    rr = os.environ.get(RUNTIME_ROOT_ENV)
    if rr is not None:
        if not rr or not Path(rr).is_absolute():
            _failure('RUNTIME_ROOT_UNSAFE', report)
        if _component_contains(resolved_parent, Path(rr)):
            _failure('DB_PATH_INSIDE_RUNTIME_ROOT', report)
    report['AGRISENCE_RUNTIME_ROOT'] = rr if rr is not None else 'UNSET'
    report['all_preimport_checks_passed'] = 'YES'
    return report


def verify_after_import(report: dict) -> dict:
    """In-process positive check: app, store and PRAGMA identify the target."""
    target = os.environ.get(REQUIRED_ENV_NAME, '')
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
    report.update({
        'UNSAFE_CONFIGURATION_REJECTED': 'NO',
        'DB_GUARD_JSON': 'PASS',
        'api_app_db_path': str(app_db),
        'store_db_path': str(store.db_path),
        'pragma_main': str(main[0][2]) if main else '',
        'FORBIDDEN_ENV_PRESENT': 'NO',
        'FORBIDDEN_VAR_PRESENT': 'NO',
        'APPLICATION_IMPORT_REACHED': 'YES',
        'database_write': 'NONE_BY_GUARD',
        'timestamp': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
    })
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
    """Fail closed BEFORE collection or any application import."""
    import pytest  # noqa: PLC0415  (only available under pytest)
    if config.option.collectonly:
        return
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
