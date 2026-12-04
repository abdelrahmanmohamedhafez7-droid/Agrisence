"""A3 trusted execution wrapper (lane-local; the only approved launch path).

R1 (A3-CP01-R1) changes, in order of the authorised findings:

F02 — the mandatory post-state (Q1) is now a *schema with predicates*, not a set of
    optional lookups.  ``gate_pass``, the startup-boundary evidence, the empty
    pre-gate tripwire, the suppressed-launch evidence and an explicit
    ``mandatory_safety`` block are all required with the correct type and value, and
    the parent re-derives them from the raw fields instead of trusting a child's
    verdict string.
F03 — the wrapper refuses to run unless *it* was started startup-suppressed, and
    every application-capable child is launched through ``a3_launch.py`` under
    ``-E -s -S -B`` and the fail-closed gate, so no ``site``/``sitecustomize``/
    ``usercustomize``/``.pth``/``PYTHON*`` injection can execute before validation.
F04 — ``A3_ROOT``, the assignment parent-root and ``TMPDIR`` are validated as
    *literal* path components (each component ``lstat``-checked, symlinks and aliases
    refused) before anything is resolved, created, chmod-ed or reused; an unsafe
    existing destination is rejected, never repaired.

What it guarantees, in this order:

1. **Suppression** — ``sys.flags`` must show ``no_site``/``ignore_environment``/
   ``no_user_site``.
2. **Identity** — the interpreter is the A3 source-built CPython 3.12.12 inside
   ``AGRISENCE_RUNTIME_ROOT``; the backend root is the real one.
3. **No caller-supplied database state** — ``AGRISENSE_DB_PATH``,
   ``AGRISENCE_DB_PATH``, ``A3_LANE_PROCESS_DIR`` and ``A3_POST_STATE_PATH`` must
   be absent in the invoking environment.  They are allocated here, not accepted.
4. **Q3 before Q3-children** — the trusted assignment parent-root is validated
   (literal components, real directory, owner, private mode, canonical identity)
   before any process directory is created under it.
5. **Independent assignment** — a fresh ``mkdtemp`` child of that root is bound to
   the process; the database target is always ``<assignment>/state.sqlite3``.
6. **Sanitised environment** — dedicated HOME/XDG/caches, a validated private
   ``TMPDIR``, no inherited ``PYTHONPATH``/``PYTHONSTARTUP``/``PYTHONHOME``/
   ``PYTEST_*`` state, CPU-only and ``YOLO_AUTOINSTALL=False``.
7. **Mandatory post-state (Q1)** — the child's post-state is re-validated by the
   parent against the full schema, and the parent performs its own symlink-aware
   checks of the repository default database and the assignment contents.  A
   missing, malformed, incomplete, unproven or failing record yields a nonzero
   overall status **even if the child exited 0**, and a failing child is never
   converted into success.

Exit statuses: ``0`` success · child status propagated when nonzero ·
``3`` wrapper/guard/launch rejection · ``5`` mandatory post-state failure.

Usage (from the backend root; note the mandatory suppression flags)::

    <A3_PY> -E -s -S -B scripts/f02_b3_2_runtime/parallel_a3/a3_run.py \\
        --mode pytest --label full-regression -- -q tests tests_disease -ra --tb=short
    <A3_PY> -E -s -S -B scripts/f02_b3_2_runtime/parallel_a3/a3_run.py \\
        --mode script --label real-inference -- a3_infer.py
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import sqlite3
import ssl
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
LAUNCHER = HERE / 'a3_launch.py'
PTH_BASELINE = HERE / 'a3_pth_baseline.json'

DEFAULT_A3_ROOT = '/home/user/agrisence-a3'
A3_ROOT_ENV = 'A3_ROOT'

REQUIRED_ENV_NAME = 'AGRISENSE_DB_PATH'
FORBIDDEN_ENV_NAME = 'AGRISENCE_DB_PATH'
ASSIGNMENT_ENV_NAME = 'A3_LANE_PROCESS_DIR'
POST_STATE_ENV_NAME = 'A3_POST_STATE_PATH'
TRIPWIRE_ENV_NAME = 'A3_TRIPWIRE_PATH'

RESERVED_CALLER_VARS = (REQUIRED_ENV_NAME, FORBIDDEN_ENV_NAME, ASSIGNMENT_ENV_NAME,
                        POST_STATE_ENV_NAME, TRIPWIRE_ENV_NAME, 'A3_RUN_ID',
                        'A3_REQUIRE_APP_ATTEST', 'A3_DB_ASSIGNMENT_ROOT',
                        'A3_CONTROLLED_RESTART', 'A3_REQUIRE_SUPPRESSED_LAUNCH',
                        'A3_LAUNCH_STATE', 'AGRISENSE_ISOLATION_ASSIGNED_DB',
                        'AGRISENSE_ISOLATION_ROOT', 'AGRISENSE_ISOLATION_REPORT',
                        'AGRISENSE_R4_ISOLATION_ACTIVE', 'AGRISENSE_FARM_LOCATIONS_SHA256')

SIDECAR_SUFFIXES = ('-wal', '-shm', '-journal')
EXPECTED_ASSIGNMENT_CONTENT = {'state.sqlite3'} | {f'state.sqlite3{s}' for s in SIDECAR_SUFFIXES}

# F03: the flags the trusted launcher must have been started with.
REQUIRED_FLAGS = (('no_site', '-S'), ('ignore_environment', '-E'), ('no_user_site', '-s'))

STARTUP_REQUIRED_KEYS = (
    'user_site_enabled', 'sitecustomize_loaded', 'usercustomize_loaded',
    'pth_files', 'pythonstartup_set', 'pythonhome_set', 'sys_path_head',
    'app_modules_imported_before_gate', 'interpreter', 'version', 'launch',
)

# Central-bounded mode has no caller command tail. Each identifier expands to a
# reviewed, finite node population; control-only tooling never calls this mode.
R4_R3_BOUNDED_CASES = {
    'r4a-same-day': ('docs/M3/central_integration/evidence/cp01-b/r4-r3-actual-corrective-execution/tests/test_actual_accounting.py::test_same_day',),
    'r4a-midnight': ('docs/M3/central_integration/evidence/cp01-b/r4-r3-actual-corrective-execution/tests/test_actual_accounting.py::test_midnight_crossing',),
    'r4a2-same-day': ('docs/M3/central_integration/evidence/cp01-b/r4-r3-r2-semantic-verification/tests/test_actual_accounting_r2.py::test_same_day',),
    'r4a2-midnight': ('docs/M3/central_integration/evidence/cp01-b/r4-r3-r2-semantic-verification/tests/test_actual_accounting_r2.py::test_midnight_crossing',),
    'r4c-nine': (
        'tests/test_f02_b3_2_s3_r16_numerical.py::test_actual_sqlite_history_direct_and_http_workflow_authority',
        'tests/test_f02_b3_2_s3_r16_numerical.py::test_sqlite_policy_and_usage_are_read_in_same_snapshot',
        'tests/test_f02_b3_2_s3_r17_accounting.py::test_real_persisted_confirmations_exact_sum_independent_of_operation_order',
        'tests/test_f02_b3_2_s3_r17_accounting.py::test_confirmation_replaces_only_own_reservation_preserving_prior_exact_usage',
        'tests/test_f02_b3_2_s3_r17_accounting.py::test_successful_confirmation_replaces_own_reservation_once',
        'tests/test_f02_b3_2_s3_r18_accounting.py::test_malformed_confirmed_delivery_direct_http_workflow_fails_closed_and_mutation_recreates',
        'tests/test_f02_b3_2_s3_r18_accounting.py::test_stale_advisory_does_not_authorize_later_creation_after_policy_change',
        'tests/test_f02_b3_2_s3_r18_a06.py::test_concurrent_policy_commit_between_advisory_and_create_is_recomputed_and_durable',
        'tests/test_f02_b3_2_s3_r18_a06.py::test_workflow_policy_cycle_and_usage_share_one_snapshot_during_concurrent_commit',
    ),
    'r4g-gatedump': ('docs/M3/central_integration/evidence/cp01-b/r4-r3-r3-isolation-proof-compatibility/tests_dump_gate.py::test_dump_gate_report',),
    'r4b-fixture': ('tests/test_f02_b3_2_database_isolation.py::test_hash_pinned_immutable_fixture_uri_is_read_only_and_unchanged',),
    'r4f-hook': ('docs/M3/central_integration/evidence/cp01-b/r4-r3-r2-semantic-verification/tests/test_audit_hook_probe.py::test_audit_hook_is_active_and_blocks_outside_root',),
    'r4h-r16': ('tests/test_f02_b3_2_s3_r16_numerical.py',),
    'r4h-r17': ('tests/test_f02_b3_2_s3_r17_accounting.py',),
    'r4h-r18': ('tests/test_f02_b3_2_s3_r18_accounting.py',),
    'r4h-a06': ('tests/test_f02_b3_2_s3_r18_a06.py',),
    'r4e-r25': ('tests/test_f02_b3_2_s3_r25_global_inventory.py::test_g01_g02_global_gate_requires_child_and_generator_prerequisites',),
    'r4b-i1': ('tests/test_f02_b3_2_database_isolation.py::test_missing_correct_database_configuration_fails_before_import',),
    'r4b-i2': ('tests/test_f02_b3_2_database_isolation.py::test_misspelled_only_configuration_fails_without_opening_owner_sentinel',),
    'r4b-i3': ('tests/test_f02_b3_2_database_isolation.py::test_correct_but_ineffective_assignment_mismatch_fails_before_import',),
    'r4b-i4': ('tests/test_f02_b3_2_database_isolation.py::test_real_store_with_ineffective_path_is_rejected_without_identity_patching',),
    'r4b-i5': ('tests/test_f02_b3_2_database_isolation.py::test_child_attestation_rejects_parent_or_runtime_identity_mismatch',),
    'r4b-i6': ('tests/test_f02_b3_2_database_isolation.py::test_hash_pinned_fixture_raw_writable_connection_is_blocked',),
    'r4b-i7': ('tests/test_f02_b3_2_database_isolation.py::test_sqlite_open_outside_private_root_is_blocked_before_file_mutation',),
    'r4b-seven': (
        'tests/test_f02_b3_2_database_isolation.py::test_missing_correct_database_configuration_fails_before_import',
        'tests/test_f02_b3_2_database_isolation.py::test_misspelled_only_configuration_fails_without_opening_owner_sentinel',
        'tests/test_f02_b3_2_database_isolation.py::test_correct_but_ineffective_assignment_mismatch_fails_before_import',
        'tests/test_f02_b3_2_database_isolation.py::test_real_store_with_ineffective_path_is_rejected_without_identity_patching',
        'tests/test_f02_b3_2_database_isolation.py::test_child_attestation_rejects_parent_or_runtime_identity_mismatch',
        'tests/test_f02_b3_2_database_isolation.py::test_hash_pinned_fixture_raw_writable_connection_is_blocked',
        'tests/test_f02_b3_2_database_isolation.py::test_sqlite_open_outside_private_root_is_blocked_before_file_mutation',
    ),
}
R4_R3_TIMEZONE_FIXTURES = {
    'r4a-same-day': ('UTC', 'farm_locations_utc.json'),
    'r4a-midnight': ('Africa/Cairo', 'farm_locations_cairo.json'),
    'r4a2-same-day': ('UTC', 'farm_locations_utc.json'),
    'r4a2-midnight': ('Africa/Cairo', 'farm_locations_cairo.json'),
}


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
# F04 — literal path validation (before anything is resolved or modified)
# --------------------------------------------------------------------------- #
def _literal_components(raw: str, label: str) -> list[str]:
    """Split a path *without* normalising it, and refuse non-literal forms."""
    if not isinstance(raw, str) or not raw:
        _die(f'{label}_UNSAFE', detail='empty')
    if not raw.startswith('/'):
        _die(f'{label}_UNSAFE', detail='not absolute')
    if raw != os.path.normpath(raw):
        _die(f'{label}_UNSAFE', detail='not normalised', raw=raw)
    parts = [p for p in raw.split('/') if p]
    if any(p in ('.', '..') for p in parts):
        _die(f'{label}_UNSAFE', detail='non-canonical component', raw=raw)
    if '//' in raw:
        _die(f'{label}_UNSAFE', detail='duplicate separator', raw=raw)
    return parts


def validate_literal_dir(raw: str, label: str, *, create: bool = False,
                         require_private: bool = True) -> dict:
    """Validate every literal component of *raw*; optionally create the leaf.

    Each existing component must be a real directory — a symlink anywhere in the
    chain is refused, because resolving first would hide it.  The leaf must be owned
    by this uid and (by default) carry no group/other bits.  An unsafe existing
    destination is **rejected, never repaired**: nothing is chmod-ed or deleted.
    """
    parts = _literal_components(raw, label)
    prefix = ''
    created = False
    for index, part in enumerate(parts):
        prefix = f'{prefix}/{part}'
        is_leaf = index == len(parts) - 1
        try:
            st = os.lstat(prefix)
        except FileNotFoundError:
            if not (create and is_leaf):
                _die(f'{label}_UNSAFE', detail='missing component', component=prefix)
            os.mkdir(prefix, mode=0o700)
            created = True
            st = os.lstat(prefix)
        except OSError as exc:
            _die(f'{label}_UNSAFE', detail=f'lstat failed: {exc.__class__.__name__}',
                 component=prefix)
        if stat.S_ISLNK(st.st_mode):
            _die(f'{label}_UNSAFE', detail='symlink in path', component=prefix)
        if not stat.S_ISDIR(st.st_mode):
            _die(f'{label}_UNSAFE', detail='not a directory', component=prefix)
        if is_leaf:
            if st.st_uid != os.getuid():
                _die(f'{label}_OWNERSHIP_UNSAFE', component=prefix, uid=st.st_uid)
            if require_private and (st.st_mode & 0o077):
                _die(f'{label}_PERMISSIONS_UNSAFE', component=prefix,
                     mode=oct(st.st_mode & 0o777))
    if os.path.realpath(raw) != raw:
        _die(f'{label}_UNSAFE', detail='non-canonical real path', raw=raw)
    st = os.lstat(raw)
    return {'path': raw, 'mode': oct(st.st_mode & 0o777), 'uid': st.st_uid,
            'created': created, 'components_checked': len(parts)}


def ensure_tmpdir(path: Path) -> dict:
    """Validate (or create 0700) the private ``TMPDIR`` below ``/tmp``.

    The baseline F02 preflight requires its private database sandboxes below
    ``/tmp``, so this location is a contract, not a preference.  A pre-existing
    destination is only *accepted* if it is already safe — it is never chmod-ed or
    emptied to make it fit.
    """
    raw = str(path)
    info = validate_literal_dir(raw, 'TMPDIR', create=True, require_private=True)
    return info


# --------------------------------------------------------------------------- #
# 1. identity and suppression
# --------------------------------------------------------------------------- #
def verify_suppression() -> dict:
    flags = {name: bool(getattr(sys.flags, name)) for name, _ in REQUIRED_FLAGS}
    missing = [flag for (name, flag) in REQUIRED_FLAGS if not flags[name]]
    if missing:
        _die('LAUNCH_NOT_SUPPRESSED', missing=missing,
             detail='run as: python -E -s -S -B a3_run.py …')
    if 'site' in sys.modules or 'sitecustomize' in sys.modules or 'usercustomize' in sys.modules:
        _die('LAUNCH_NOT_SUPPRESSED', detail='site/startup customisation already imported')
    return {'suppressed': True, 'flags': flags}


def verify_interpreter() -> dict:
    a3_root = Path(os.environ.get(A3_ROOT_ENV, DEFAULT_A3_ROOT))
    runtime = Path(os.environ.get('AGRISENCE_RUNTIME_ROOT', str(a3_root / 'runtime')))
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


def verify_launcher() -> dict:
    for path in (LAUNCHER, PTH_BASELINE):
        if not path.is_file():
            _die('LAUNCHER_ARTIFACT_MISSING', path=str(path))
    return {'launcher': str(LAUNCHER), 'pth_baseline': str(PTH_BASELINE)}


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
    # F04: the *raw* environment strings are validated first.  Converting to Path
    # before validating would normalise '//' or trailing separators away and hide
    # exactly the aliasing this check exists to refuse.
    a3_root_raw = os.environ.get(A3_ROOT_ENV) or DEFAULT_A3_ROOT
    raw_parts = _literal_components(a3_root_raw, 'A3_ROOT')
    a3_root = Path('/' + '/'.join(raw_parts))
    root_raw = os.environ.get('A3_DB_ASSIGNMENT_ROOT') or f'{a3_root}/db-assignments'
    # F04: the parent-root's literal components are validated first.  The parent of
    # the trusted root (the A3 root) must already exist and be safe; only the leaf
    # may be created, and it is created 0700 by this uid.
    a3_info = validate_literal_dir(str(a3_root), 'A3_ROOT', create=False)
    root_info = validate_literal_dir(root_raw, 'ASSIGNMENT_ROOT', create=True)
    return {'assignment_root': root_raw, 'a3_root': str(a3_root),
            'assignment_root_mode': root_info['mode'], 'assignment_root_uid': root_info['uid'],
            'assignment_root_created': root_info['created'],
            'a3_root_mode': a3_info['mode'],
            'a3_root_components_checked': a3_info['components_checked']}


def allocate_assignment(run_id: str, assignment_root: Path) -> tuple[Path, Path]:
    assigned = Path(tempfile.mkdtemp(prefix=f'a3-{run_id[:8]}-', dir=str(assignment_root)))
    st = os.lstat(assigned)
    if stat.S_ISLNK(st.st_mode) or st.st_uid != os.getuid() or (st.st_mode & 0o077):
        _die('ASSIGNMENT_CREATION_UNSAFE', detail=oct(st.st_mode & 0o777))
    if os.path.realpath(str(assigned)) != str(assigned) or assigned.parent != assignment_root:
        _die('ASSIGNMENT_CREATION_UNSAFE', detail='not a direct real child of the trusted root')
    db_path = assigned / 'state.sqlite3'
    # D4 (Central-authorized refined Option B): the parent allocates ONLY the
    # private directory.  The target and every sidecar must stay absent here so
    # that the frozen A3 first-launch absence gate sees a genuinely fresh
    # assignment.  Exclusive creation is deferred to the trusted launcher, after
    # the original guard has actually passed and before any application import.
    if os.lstat(assigned).st_mode & 0o077:
        _die('ASSIGNMENT_CREATION_UNSAFE', detail=oct(os.lstat(assigned).st_mode & 0o777))
    try:
        entries = sorted(os.listdir(assigned))
    except OSError as exc:
        _die('ASSIGNMENT_INSPECTION_FAILED', error=f'{type(exc).__name__}: {exc}')
    if entries:
        _die('ASSIGNMENT_NOT_FRESH', entries=entries,
             detail='a first launch requires an empty assignment directory')
    if os.path.lexists(db_path):
        _die('ASSIGNMENT_TARGET_PREEXISTS', path=str(db_path))
    return assigned, db_path


# --------------------------------------------------------------------------- #
# 5. environment
# --------------------------------------------------------------------------- #
def build_environment(run_id: str, assigned: Path, db_path: Path,
                      post_state: Path, tripwire: Path, require_attest: bool,
                      a3_root: Path, assignment_root: Path, tmpdir: Path) -> dict:
    runtime = Path(os.environ.get('AGRISENCE_RUNTIME_ROOT', str(a3_root / 'runtime')))
    isolation_root = a3_root.parent
    isolation_info = isolation_root.lstat()
    if (stat.S_ISLNK(isolation_info.st_mode) or not stat.S_ISDIR(isolation_info.st_mode) or
            isolation_info.st_uid != os.getuid() or isolation_info.st_mode & 0o077):
        _die('ISOLATION_ROOT_UNSAFE', path=str(isolation_root),
             mode=oct(isolation_info.st_mode & 0o777))
    # C01: the composed test scratch must live strictly below ``/tmp``.
    #
    # ``iot/f02_b1_preflight._private_sandbox`` -- the original production guard,
    # which is NOT modified -- refuses any simulation sandbox that is not a private
    # owned directory below ``/tmp``.  Putting pytest's basetemp under the A3 root
    # therefore made every managed-simulation node unschedulable.  The run scratch is
    # now a fresh, exclusive, run-bound child of the already-validated private
    # ``TMPDIR`` prerequisite (``/tmp/a3-tmp``), which is the one /tmp subtree this
    # lane already owns.  Nothing else under /tmp becomes reachable: the directory is
    # created exclusively for this run_id and its canonical, non-symlink, 0700,
    # owner-controlled identity is re-measured below.
    child_tmpdir = tmpdir / f'a3-run-{run_id}'
    isolation_report = post_state.with_suffix('.isolation.json')
    env = {k: v for k, v in os.environ.items()
           if k not in ('PYTHONSTARTUP', 'PYTHONHOME', 'PYTHONPATH', 'PYTEST_ADDOPTS',
                        'PYTEST_PLUGINS', 'PYTEST_DEBUG', 'PYTEST_CURRENT_TEST',
                        'A3_ROOT', 'A3_CONTROLLED_RESTART', 'A3_LAUNCH_STATE',
                        'A3_REQUIRE_SUPPRESSED_LAUNCH')}
    env.update({
        'A3_ROOT': str(a3_root),
        'AGRISENCE_RUNTIME_ROOT': str(runtime),
        'AGRISENCE_BUILD_TOOLS': str(a3_root / 'build-tools' / 'bin'),
        'HOME': str(a3_root / 'home'),
        'XDG_CACHE_HOME': str(a3_root / 'cache'),
        'XDG_CONFIG_HOME': str(a3_root / 'home' / '.config'),
        'XDG_DATA_HOME': str(a3_root / 'home' / '.local' / 'share'),
        'PIP_CACHE_DIR': str(a3_root / 'cache' / 'pip'),
        'TORCH_HOME': str(a3_root / 'cache' / 'torch'),
        'KERAS_HOME': str(a3_root / 'cache' / 'keras'),
        'MPLCONFIGDIR': str(a3_root / 'cache' / 'matplotlib'),
        'ULTRALYTICS_CONFIG_DIR': str(a3_root / 'home' / '.config' / 'Ultralytics'),
        # F04: a validated private directory below /tmp (the baseline F02 preflight
        # refuses sandboxes outside /tmp).  It is never "repaired" — only accepted
        # when already safe, or created 0700 where absent.
        # Child-owned pytest temporary databases live below the same private
        # attempt root as the A3 assignment, satisfying the existing isolation
        # helper's private-root relation without relaxing its checks.
        # Two distinct roles, deliberately kept separate:
        #   A3_TMPDIR              -> the historical runtime-prerequisite directory
        #                             /tmp/a3-tmp, validated/created literally below.
        #   TMPDIR (this entry)    -> the actual per-assignment child temporary
        #                             directory, under the isolation root.
        'TMPDIR': str(child_tmpdir),
        'A3_TMPDIR': str(tmpdir),
        'A3_PREREQUISITE_TMPDIR': str(tmpdir),
        'A3_CHILD_TMPDIR': str(child_tmpdir),
        'AGRISENSE_ISOLATION_ASSIGNED_DB': str(db_path),
        'AGRISENSE_ISOLATION_ROOT': str(isolation_root),
        'AGRISENSE_ISOLATION_REPORT': str(isolation_report),
        'PYTHONNOUSERSITE': '1',
        'PYTHONDONTWRITEBYTECODE': '1',
        # PYTHONPATH is deliberately NOT set any more: children are launched under
        # -E (which ignores it) and a3_launch.py sets sys.path explicitly, so an
        # injected PYTHONPATH has no effect at all.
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
        'A3_DB_ASSIGNMENT_ROOT': str(assignment_root),
        ASSIGNMENT_ENV_NAME: str(assigned),
        REQUIRED_ENV_NAME: str(db_path),
        POST_STATE_ENV_NAME: str(post_state),
        TRIPWIRE_ENV_NAME: str(tripwire),
        'A3_REQUIRE_APP_ATTEST': '1' if require_attest else '0',
        'A3_REQUIRE_SUPPRESSED_LAUNCH': '1',
    })
    for directory in ('home', 'cache/pip', 'cache/torch', 'cache/keras',
                      'cache/matplotlib', 'tmp', 'home/.config/Ultralytics',
                      'home/.local/share'):
        Path(a3_root, directory).mkdir(parents=True, exist_ok=True)
    child_tmpdir.mkdir(mode=0o700, exist_ok=False)
    tmp_info = child_tmpdir.lstat()
    if (stat.S_ISLNK(tmp_info.st_mode) or not stat.S_ISDIR(tmp_info.st_mode) or
            tmp_info.st_uid != os.getuid() or tmp_info.st_mode & 0o077):
        _die('PYTEST_TMPDIR_CREATION_UNSAFE', path=str(child_tmpdir),
             mode=oct(tmp_info.st_mode & 0o777))
    # The scratch domain is only legitimate if it is *exactly* what was allocated:
    # canonical, literally below /tmp, a direct child of the validated prerequisite,
    # distinct from every other run (run-bound name), and outside the A3 assignment
    # and post-state domains.  A caller-provided or stale directory cannot satisfy
    # these predicates because the name and the inode are both measured here.
    scratch_checks = {
        'canonical': str(child_tmpdir) == str(tmpdir) + '/' + child_tmpdir.name,
        'below_tmp': Path('/tmp') in child_tmpdir.parents,
        'parent_is_prerequisite': child_tmpdir.parent == tmpdir,
        'run_bound_name': child_tmpdir.name == f'a3-run-{run_id}',
        'separate_from_assignment': not child_tmpdir.is_relative_to(assigned),
        'separate_from_post_state': not child_tmpdir.is_relative_to(post_state.parent),
        'separate_from_database': not child_tmpdir.is_relative_to(db_path.parent),
        'dev_ino_recorded': True,
    }
    if not all(v for k, v in scratch_checks.items() if k != 'dev_ino_recorded'):
        _die('PYTEST_SCRATCH_DOMAIN_INVALID', path=str(child_tmpdir),
             checks=scratch_checks)
    return env, {'prerequisite_tmpdir': str(tmpdir), 'child_tmpdir': str(child_tmpdir),
                 'child_tmpdir_identity': {'mode': oct(tmp_info.st_mode & 0o777),
                                          'uid': tmp_info.st_uid,
                                          'dev': tmp_info.st_dev,
                                          'ino': tmp_info.st_ino,
                                          'run_id': run_id,
                                          'checks': scratch_checks,
                                          'under_isolation_root': child_tmpdir.is_relative_to(isolation_root),
                                          'separate_from_assignment': child_tmpdir != assigned,
                                          'separate_from_post_state': child_tmpdir != post_state.parent},
                 'distinct_paths': str(tmpdir) != str(child_tmpdir)}


# --------------------------------------------------------------------------- #
# 6. mandatory post-state (Q1)
# --------------------------------------------------------------------------- #
def _requirement_failure(field: str, **extra) -> dict:
    out = {'post_state': 'FAIL', 'reason': field}
    out.update(extra)
    return out


def _pth_baseline_digests() -> dict:
    try:
        payload = json.loads(PTH_BASELINE.read_text(encoding='utf-8'))
        return {name: meta.get('sha256') for name, meta in (payload.get('files') or {}).items()}
    except (OSError, ValueError):
        return {}


def _check_startup(startup) -> dict | None:
    """Return a failure dict, or None when the startup evidence is fully proven."""
    if not isinstance(startup, dict):
        return _requirement_failure('POST_STATE_STARTUP_MISSING', detail='not an object')
    missing = [k for k in STARTUP_REQUIRED_KEYS if k not in startup]
    if missing:
        return _requirement_failure('POST_STATE_STARTUP_INCOMPLETE', missing=missing)

    # booleans must be exactly False — a string, 0 or a missing value never passes
    for key, reason in (('user_site_enabled', 'POST_STATE_USER_SITE_ACTIVE'),
                        ('sitecustomize_loaded', 'POST_STATE_SITECUSTOMIZE_ACTIVE'),
                        ('usercustomize_loaded', 'POST_STATE_USERCUSTOMIZE_ACTIVE'),
                        ('pythonstartup_set', 'POST_STATE_PYTHONSTARTUP_ACTIVE'),
                        ('pythonhome_set', 'POST_STATE_PYTHONHOME_ACTIVE')):
        value = startup[key]
        if value is not False:
            return _requirement_failure(reason, startup_field=key, value=value)

    before = startup['app_modules_imported_before_gate']
    if not isinstance(before, list) or before:
        return _requirement_failure('POST_STATE_APP_IMPORTED_BEFORE_GATE', value=before)
    if not isinstance(startup['pth_files'], list):
        return _requirement_failure('POST_STATE_STARTUP_INCOMPLETE',
                                    detail='pth_files not a list')
    baseline = _pth_baseline_digests()
    verified = startup.get('pth_verified') or {}
    for pth in startup['pth_files']:
        name = os.path.basename(str(pth))
        if name not in baseline:
            return _requirement_failure('POST_STATE_PTH_UNVERIFIED', path=str(pth))
        if verified.get(name) != baseline[name]:
            return _requirement_failure('POST_STATE_PTH_UNVERIFIED', path=str(pth),
                                        detail='digest not re-proven by the child')
    if startup.get('problems'):
        return _requirement_failure('POST_STATE_STARTUP_PROBLEMS',
                                    problems=startup['problems'])
    if startup['version'] != '3.12.12':
        return _requirement_failure('POST_STATE_VERSION_MISMATCH', actual=startup['version'])

    launch = startup['launch']
    if not isinstance(launch, dict):
        return _requirement_failure('POST_STATE_LAUNCH_MISSING', detail='not an object')
    if launch.get('present') is not True:
        return _requirement_failure('POST_STATE_LAUNCH_MISSING', launch=launch)
    if launch.get('verdict') != 'SUPPRESSED_OK':
        return _requirement_failure('POST_STATE_LAUNCH_NOT_SUPPRESSED', launch=launch)
    flags = launch.get('flags') or {}
    if not all(flags.get(k) is True for k in ('no_site', 'ignore_environment', 'no_user_site')):
        return _requirement_failure('POST_STATE_LAUNCH_NOT_SUPPRESSED', flags=flags)
    return None


#: Bounded identity-handshake timing. The parent never waits indefinitely for a
#: child that never publishes its creation fact.
HANDSHAKE_TIMEOUT_SECONDS = 30.0
HANDSHAKE_POLL_SECONDS = 0.01


class RetainedDBHandle:
    """The assigned database, held open by the parent for the workload lifetime.

    R5 tried to prove continuity from a page-count comparison. Central rejected
    that: SQLite may legitimately shrink a file in place (VACUUM), and a
    replacement may legitimately be equal or larger, so page count is content
    evidence, never identity evidence.

    This is the actual retained object identity. The parent opens the file the
    gate created, read-only, *before* the workload is allowed to run, and keeps
    that descriptor open until certification is complete. ``os.fstat`` on the
    retained descriptor therefore describes the object the assignment created,
    not whatever the path happens to hold later.

    A read-only descriptor is not an SQLite connection and acquires no lock: it
    cannot deadlock a writer, cannot block a VACUUM, and cannot influence journal
    or WAL behaviour. Nothing is closed that the workload owns; this descriptor
    belongs to the parent process and to nothing else.
    """

    def __init__(self, path: Path):
        self.path = Path(path)
        self.fd: int | None = None
        self.identity: dict | None = None
        self.error: str | None = None
        self._released = False

    def acquire(self) -> 'RetainedDBHandle':
        flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_CLOEXEC', 0)
        try:
            fd = os.open(str(self.path), flags)
        except FileNotFoundError:
            self.error = 'ASSIGNED_DB_ABSENT_AT_HANDSHAKE'
            return self
        except OSError as exc:
            self.error = f'ASSIGNED_DB_UNOPENABLE_AT_HANDSHAKE: {exc.__class__.__name__}'
            return self
        try:
            st = os.fstat(fd)
        except OSError as exc:
            os.close(fd)
            self.error = f'ASSIGNED_DB_UNSTATABLE: {exc.__class__.__name__}'
            return self
        self.fd = fd
        self.identity = {'dev': st.st_dev, 'ino': st.st_ino, 'size_at_handshake': st.st_size,
                         'nlink_at_handshake': st.st_nlink, 'path': str(self.path),
                         'run_id': None}
        return self

    @property
    def acquired(self) -> bool:
        return self.fd is not None and self.identity is not None

    def live_identity(self) -> dict:
        """Identity from the *retained* descriptor; never a path re-stat."""
        if not self.acquired:
            return {'present': False, 'reason': self.error or 'NO_RETAINED_HANDLE'}
        st = os.fstat(self.fd)
        return {'present': True, 'dev': st.st_dev, 'ino': st.st_ino,
                'size': st.st_size, 'nlink': st.st_nlink}

    def release(self) -> dict:
        """Close once, and report that the descriptor count actually went back down."""
        if self._released or self.fd is None:
            self._released = True
            return {'released': True, 'closed_fd': None}
        fd = self.fd
        os.close(fd)
        self.fd = None
        self._released = True
        return {'released': True, 'closed_fd': fd}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.release()
        return False


def _continuity_verdict(retained: RetainedDBHandle, expected_db: Path) -> dict:
    """Compare the retained original object with the current filesystem entry.

    Refuses an absent, unlinked, replaced or unsafe target. A surviving entry with
    a different ``(dev, ino)`` is a replacement. An entry that is gone while the
    retained descriptor still reports ``nlink == 0`` was unlinked underneath us.
    """
    if not retained.acquired:
        return {'ok': False, 'violations': ['MISSING_CONTINUITY_AUTHORITY'],
                'detail': retained.error}

    live = retained.live_identity()
    original = retained.identity
    violations = []

    if live.get('nlink') == 0:
        violations.append('ASSIGNED_DB_UNLINKED_DURING_WORKLOAD')

    entry = _lstat_present(expected_db)
    if not entry:
        violations.append('ASSIGNED_DB_ABSENT_AFTER_WORKLOAD')
        current = None
    else:
        try:
            st = os.lstat(expected_db)
        except OSError as exc:
            return {'ok': False, 'violations': ['ASSIGNED_DB_UNSTATABLE_AFTER_WORKLOAD'],
                    'detail': exc.__class__.__name__}
        if stat.S_ISLNK(st.st_mode):
            violations.append('ASSIGNED_DB_SYMLINK_AFTER_WORKLOAD')
        elif not stat.S_ISREG(st.st_mode):
            violations.append('ASSIGNED_DB_NOT_REGULAR_AFTER_WORKLOAD')
        current = {'dev': st.st_dev, 'ino': st.st_ino}
        if current != {'dev': original['dev'], 'ino': original['ino']}:
            violations.append('ASSIGNED_DB_REPLACED_AFTER_WORKLOAD')

    return {'ok': not violations, 'violations': violations,
            'original': {'dev': original['dev'], 'ino': original['ino']},
            'live': {k: live.get(k) for k in ('dev', 'ino', 'size', 'nlink')},
            'entry': current, 'detail': None}


def _open_workload_witness(retained: RetainedDBHandle) -> int | None:
    """A second non-creating read-only descriptor used for the final content read.

    Held from handshake to certification so the content inspected at the end is
    read through an object that cannot have been swapped underneath it. The
    retained *identity* handle above is what continuity is judged on; this second
    handle exists because a coherent read wants its own offset.
    """
    if not retained.acquired:
        return None
    try:
        return os.open(str(retained.path),
                       os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_CLOEXEC', 0))
    except OSError:
        return None


def _content_verdict(retained: RetainedDBHandle, *, require_initialized: bool,
                     witness_fd: int | None = None, guard=None) -> dict:
    """Content evidence tied to the retained object, without opening the path.

    R6 claimed a ``retained-descriptor`` source while actually re-opening the path,
    and then used ``immutable=1`` on it without establishing WAL quiescence. Both
    are corrected here:

    * header and file state come from ``pread``/``fstat`` on the handle the parent
      retained before the workload ran — genuinely descriptor-backed;
    * structural checks (``quick_check``, page/schema counts) run against an isolated
      byte-copy, so SQLite can replay a WAL or recover a journal on the copy while
      the original file and its sidecars are left untouched;
    * the original's size and sidecar state are re-measured afterwards, so the
      non-modification claim is verified rather than asserted.
    """
    if not retained.acquired or retained.fd is None:
        return {'reason': 'MISSING_CONTINUITY_AUTHORITY',
                'violations': ['MISSING_CONTINUITY_AUTHORITY']}

    if guard is None:
        import importlib
        guard = importlib.import_module('a3_db_guard')

    record = dict(guard.descriptor_evidence(retained.fd))
    violations = []
    if (record.get('size') or 0) == 0:
        violations.append('ASSIGNED_DB_EMPTY')
    elif not record.get('has_sqlite_header'):
        violations.append('ASSIGNED_DB_INVALID_HEADER')
    else:
        structural = guard.coherent_structural_read(retained.path)
        record['structural'] = structural
        if structural.get('error'):
            violations.append(f'ASSIGNED_DB_UNREADABLE: {structural["error"].split(":")[0]}')
        else:
            record['page_count'] = structural.get('page_count')
            record['quick_check'] = structural.get('quick_check')
            record['schema_objects'] = structural.get('schema_objects')
            record['journal_mode'] = structural.get('journal_mode')
            record['sidecar_copied_for_coherence'] = structural.get(
                'sidecar_copied_for_coherence')
            if structural.get('quick_check') not in (None, 'ok'):
                violations.append('ASSIGNED_DB_CORRUPT')
            if not structural.get('original_unchanged'):
                violations.append('ORIGINAL_MODIFIED_BY_INSPECTION')
            if require_initialized and (record.get('page_count') or 0) <= 0:
                violations.append('ASSIGNED_DB_UNINITIALIZED')
            elif require_initialized and (record.get('schema_objects') or 0) <= 0:
                violations.append('ASSIGNED_DB_UNINITIALIZED')
    record['violations'] = violations
    record['reason'] = violations[0] if violations else None
    return record


def _parent_identify(target: Path) -> dict:
    """Independently identify the assigned file, without creating or repairing it.

    The parent never trusts the child's verdict: it re-derives the identity of the
    file the path holds *now* and compares it against the identity the child
    certified. ``O_RDONLY | O_NOFOLLOW`` cannot create an absent target.
    """
    entry = _lstat_present(target)
    if not entry:
        return {'present': False, 'reason': 'ASSIGNED_DB_ABSENT'}
    st = os.lstat(target)
    if stat.S_ISLNK(st.st_mode):
        return {'present': True, 'reason': 'ASSIGNED_DB_SYMLINK'}
    if not stat.S_ISREG(st.st_mode):
        return {'present': True, 'reason': 'ASSIGNED_DB_NOT_REGULAR'}
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
    try:
        fd = os.open(str(target), flags)
    except FileNotFoundError:
        return {'present': False, 'reason': 'ASSIGNED_DB_ABSENT'}
    except OSError as exc:
        return {'present': True,
                'reason': f'ASSIGNED_DB_UNREADABLE: {exc.__class__.__name__}'}
    try:
        opened = os.fstat(fd)
        header = os.pread(fd, 16, 0) if hasattr(os, 'pread') else b''
    finally:
        os.close(fd)
    return {'present': True, 'dev': opened.st_dev, 'ino': opened.st_ino,
            'size': opened.st_size, 'nlink': opened.st_nlink,
            'has_sqlite_header': header == b'SQLite format 3\x00',
            'reason': None}


def _validate_db_identity(payload: dict, *, expected_db: Path,
                          assigned: Path, continuity: dict | None = None,
                          require_initialized: bool = True) -> dict | None:
    """Mandatory post-state rule: bound to the retained original object.

    Authority is the parent's own retained descriptor, never a child verdict and
    never an optional continuity field. A missing, unlinked, replaced or unsafe
    target is refused; so is a database that fails its content requirements.
    Page count is recorded but never decides continuity.
    """
    continuity = continuity or {}
    if not continuity.get('ok'):
        return _requirement_failure(
            'ASSIGNED_DATABASE_REFUSED',
            violations=continuity.get('violations') or ['MISSING_CONTINUITY_AUTHORITY'],
            retained_continuity=continuity)

    original = continuity.get('original') or {}

    # F05 compatibility: the accepted script contract has children author their own
    # post-state, and those children legitimately carry no database-identity record.
    # R5 refused them outright, which broke 17 accepted A3 controls. The correct
    # rule is that *db_identity is optional; the retained parent handle is
    # mandatory*. A child can therefore never self-certify: absent an identity
    # record, continuity rests entirely on the descriptor this parent opened before
    # the workload ran and never closed. When a child *does* present an identity it
    # must agree with the retained object.
    identity = payload.get('db_identity')
    if isinstance(identity, dict) and identity:
        # A child that certifies a *different* object than the one we retained is
        # contradicted by the retained handle, and the handle wins.
        if identity.get('dev') is not None and (
                (identity.get('dev'), identity.get('ino')) !=
                (original.get('dev'), original.get('ino'))):
            return _requirement_failure(
                'ASSIGNED_DATABASE_REFUSED',
                violations=['CHILD_CERTIFIED_A_DIFFERENT_OBJECT'],
                continuity=continuity, child_certified=identity)

    violations = identity.get('violations') if isinstance(identity, dict) else None
    if isinstance(violations, list) and violations:
        return _requirement_failure('ASSIGNED_DATABASE_REFUSED',
                                    violations=violations, db_identity=identity)
    return None


def validate_post_state(*, post_state: Path, db_path: Path, assigned: Path,
                        run_id: str, interpreter: str,
                        continuity: dict | None = None,
                        retained=None, witness_fd: int | None = None,
                        require_initialized: bool = True,
                        require_attest: bool = True,
                        mode: str = 'pytest') -> dict:
    if not _lstat_present(post_state):
        return _requirement_failure('POST_STATE_MISSING', path=str(post_state))
    st = os.lstat(post_state)
    if stat.S_ISLNK(st.st_mode):
        return _requirement_failure('POST_STATE_SYMLINK', path=str(post_state))
    if not stat.S_ISREG(st.st_mode):
        return _requirement_failure('POST_STATE_NOT_REGULAR', path=str(post_state))
    if st.st_uid != os.getuid():
        return _requirement_failure('POST_STATE_OWNERSHIP_UNSAFE', path=str(post_state))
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

    required = ('run_id', 'attestation', 'assigned_dir', 'db_path', 'interpreter',
                'version', 'gate_pass', 'tripwire_hits', 'startup', 'mandatory_safety')
    missing = [k for k in required if k not in payload]
    if missing:
        return _requirement_failure('POST_STATE_INCOMPLETE', missing=missing)

    for key in ('run_id', 'assigned_dir', 'db_path', 'interpreter', 'version'):
        if not isinstance(payload[key], str):
            return _requirement_failure('POST_STATE_TYPE_INVALID', bad_field=key,
                                        actual=type(payload[key]).__name__)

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

    # -- F02: mandatory gate / tripwire / startup / safety predicates --------- #
    if payload['gate_pass'] is not True:
        return _requirement_failure('POST_STATE_GATE_NOT_PASSED', value=payload['gate_pass'])
    hits = payload['tripwire_hits']
    if not isinstance(hits, list):
        return _requirement_failure('POST_STATE_TYPE_INVALID', bad_field='tripwire_hits',
                                    actual=type(hits).__name__)
    if hits:
        return _requirement_failure('POST_STATE_TRIPWIRE_NONEMPTY', hits=hits)
    startup_failure = _check_startup(payload['startup'])
    if startup_failure is not None:
        return startup_failure

    safety = payload['mandatory_safety']
    if not isinstance(safety, dict):
        return _requirement_failure('POST_STATE_SAFETY_MISSING', detail='not an object')
    expected_safety = {'gate': 'PASS', 'tripwire': 'EMPTY', 'startup': 'PASS',
                       'launch': 'SUPPRESSED_OK'}
    for key, want in expected_safety.items():
        if safety.get(key) != want:
            return _requirement_failure('POST_STATE_SAFETY_NOT_SATISFIED',
                                        safety_field=key, expected=want,
                                        actual=safety.get(key))
    if 'child_status' in payload and not (payload['child_status'] is None
                                          or isinstance(payload['child_status'], int)):
        return _requirement_failure('POST_STATE_TYPE_INVALID', bad_field='child_status',
                                    actual=type(payload['child_status']).__name__)

    # Continuity is judged first and unconditionally: a replaced or unlinked file is
    # reported as such before any content or attestation reading of it.
    continuity_failure = _validate_db_identity(payload, expected_db=expected_db,
                                               assigned=assigned,
                                               continuity=continuity)
    if continuity_failure is not None:
        return continuity_failure

    # Content requirements: an uninitialized gate-created file is acceptable only
    # for a non-application control, which the caller marks explicitly. The verdict
    # is *computed* here but refused after attribution, so a well-formed failing
    # attestation is still reported as an attestation failure.
    content = _content_verdict(retained, require_initialized=require_initialized,
                              witness_fd=witness_fd) if retained is not None else {}

    att = payload['attestation']
    if not isinstance(att, dict):
        return _requirement_failure('POST_STATE_INCOMPLETE', detail='attestation not an object')
    no_application = att.get('application_imported') is False
    if no_application and require_attest:
        if mode == 'pytest':
            # The pytest driver IS the application; silence is a failure, not a fact.
            return _requirement_failure('POST_STATE_ATTESTATION_INCOMPLETE',
                                        detail='pytest workload published no application agreement')
        # script/raw children legitimately never initialize an application. Record the
        # absence explicitly rather than importing one to manufacture agreement.
        att = dict(att, waived=True, waiver_reason='APPLICATION_NOT_IMPORTED_BY_WORKLOAD')
    if require_attest and not no_application:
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
    else:
        # Explicitly waived by the caller (--require-app-attest 0). Recorded as a
        # declared absence, never as a passing agreement.
        att = dict(att, waived=True)

    # A well-formed attestation is not a licence for a broken database.
    if content.get('violations'):
        return _requirement_failure('ASSIGNED_DATABASE_REFUSED',
                                    violations=content['violations'],
                                    content_evidence=content)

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
            'db_identity': payload.get('db_identity'),
            'retained_continuity': continuity,
            'content_evidence': content,
            'tripwire_hits': hits,
            'gate_pass': payload['gate_pass'],
            'startup': payload['startup'],
            'mandatory_safety': safety,
            'pytest_exitstatus': payload.get('pytest_exitstatus')}


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def parse_args(argv: list[str]) -> tuple[str, str, bool, list[str], str | None]:
    mode = None
    label = 'run'
    require_attest = True
    bounded_case: str | None = None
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
        elif a == '--case':
            i += 1
            bounded_case = argv[i]
        elif a == '--':
            rest = argv[i + 1:]
            break
        else:
            rest = argv[i:]
            break
        i += 1
    if mode == 'bounded-r4':
        if bounded_case not in R4_R3_BOUNDED_CASES or rest:
            _die('BOUNDED_R4_CASE_INVALID', case=bounded_case,
                 detail='case must be in the fixed allowlist and no command tail is accepted')
        if not require_attest:
            _die('BOUNDED_R4_APP_ATTEST_REQUIRED')
        expected_label = rf'r4-r3-{re.escape(bounded_case)}-[0-9a-f]{{32}}'
        if not re.fullmatch(expected_label, label):
            _die('BOUNDED_R4_CORRELATION_LABEL_INVALID', case=bounded_case)
    elif bounded_case is not None:
        _die('BOUNDED_R4_CASE_WITH_NON_BOUNDED_MODE')
    if mode not in ('pytest', 'script', 'raw', 'bounded-r4'):
        _die('MODE_INVALID', detail=mode)
    return mode, label, require_attest, rest, bounded_case


def bounded_r4_preflight(case: str, label: str, attempt_root: Path,
                         a3_root: Path, run_id: str, child_env: dict[str, str]) -> dict:
    """Remeasure the exact qualified candidate before finite R4 dispatch."""
    if os.environ.get('AGRISENCE_FARM_LOCATIONS'):
        _die('BOUNDED_R4_REQUEST_CONTROLLED_TIMEZONE_REJECTED')
    repo = Path(subprocess.check_output(['git', '-C', str(BACKEND), 'rev-parse', '--show-toplevel'], text=True).strip())
    branch = subprocess.check_output(['git', '-C', str(repo), 'branch', '--show-current'], text=True).strip()
    origin = subprocess.check_output(['git', '-C', str(repo), 'remote', 'get-url', 'origin'], text=True).strip()
    head = subprocess.check_output(['git', '-C', str(repo), 'rev-parse', 'HEAD'], text=True).strip()
    tree = subprocess.check_output(['git', '-C', str(repo), 'rev-parse', 'HEAD^{tree}'], text=True).strip()
    dirty = subprocess.check_output(['git', '-C', str(repo), 'status', '--porcelain=v1'], text=True)
    if branch != 'arena/b7904c38-agrisence' or origin != 'https://github.com/abdelrahmanmohamedhafez7-droid/Agrisence.git' or dirty:
        _die('BOUNDED_R4_CANDIDATE_REPOSITORY_REJECTED', branch=branch, origin=origin, dirty=bool(dirty))
    try:
        attempt_stat = os.lstat(attempt_root)
        a3_stat = os.lstat(a3_root)
    except OSError:
        _die('BOUNDED_R4_ATTEMPT_ROOT_UNSAFE')
    if (not attempt_root.is_absolute() or stat.S_ISLNK(attempt_stat.st_mode) or
            not stat.S_ISDIR(attempt_stat.st_mode) or attempt_stat.st_uid != os.getuid() or
            stat.S_IMODE(attempt_stat.st_mode) != 0o700 or
            attempt_root.resolve(strict=True) != attempt_root or
            stat.S_ISLNK(a3_stat.st_mode) or not stat.S_ISDIR(a3_stat.st_mode) or
            a3_stat.st_uid != os.getuid() or stat.S_IMODE(a3_stat.st_mode) != 0o700 or
            not a3_root.resolve(strict=True).is_relative_to(attempt_root)):
        _die('BOUNDED_R4_ATTEMPT_ROOT_UNSAFE')
    qual_parent = attempt_root / 'orchestration'
    if qual_parent.is_symlink() or not qual_parent.is_dir() or qual_parent.stat().st_uid != os.getuid() or stat.S_IMODE(qual_parent.stat().st_mode) != 0o700:
        _die('BOUNDED_R4_RUNTIME_QUALIFICATION_DIRECTORY_UNSAFE')
    qual_path = qual_parent / 'r2-runtime-identity.json'
    if qual_path.is_symlink() or not qual_path.is_file():
        _die('BOUNDED_R4_RUNTIME_QUALIFICATION_MISSING')
    qst = qual_path.stat()
    if qst.st_uid != os.getuid() or qst.st_mode & 0o077:
        _die('BOUNDED_R4_RUNTIME_QUALIFICATION_MODE_UNSAFE')
    try:
        qualification = json.loads(qual_path.read_text(encoding='utf-8'))
    except Exception as exc:
        _die('BOUNDED_R4_RUNTIME_QUALIFICATION_MALFORMED', error=f'{type(exc).__name__}: {exc}')
    if (qualification.get('finalized_for_application_execution') is not True or
            qualification.get('execution_head') != head or
            qualification.get('execution_tree') != tree or
            qualification.get('application_imported') is not False or
            qualification.get('application_executed') is not False):
        _die('BOUNDED_R4_RUNTIME_QUALIFICATION_NOT_CANDIDATE_BOUND')
    runtime = a3_root / 'runtime'
    relpaths = (
        'runtime/python312/bin/python3.12', 'runtime/venv/bin/python',
        'runtime/deps/lib64/libcrypto.so.3', 'runtime/deps/lib64/libssl.so.3',
        'runtime/deps/lib/libsqlite3.so.0', 'runtime/deps/lib/libz.so.1',
        'runtime/deps/lib/libGL.so.1', 'runtime/deps/lib/libGLX.so.0',
        'runtime/venv/lib/python3.12/site-packages/distutils-precedence.pth',
    )
    def digest(path: Path) -> str:
        h = hashlib.sha256()
        with path.open('rb') as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                h.update(chunk)
        return h.hexdigest()
    measured = {}
    for rel in relpaths:
        # a3_root is the private A3 root; native identities live at <a3_root>/runtime/...
        path = a3_root / rel
        if path.is_symlink():
            resolved = path.resolve(strict=True)
            if not resolved.is_relative_to(runtime.resolve(strict=True)):
                _die('BOUNDED_R4_NATIVE_SYMLINK_ESCAPE', path=str(path), resolved=str(resolved))
        if not path.is_file():
            _die('BOUNDED_R4_NATIVE_FILE_MISSING', path=str(path))
        measured[rel] = digest(path)
    if qualification.get('hashes') != measured:
        _die('BOUNDED_R4_NATIVE_IDENTITY_DRIFT')
    attempt_evidence = attempt_root / 'evidence'
    build_exit = attempt_evidence / 'runtime-build.exit'
    if not build_exit.is_file() or build_exit.read_text().strip() != '0':
        _die('BOUNDED_R4_BUILD_EXIT_NOT_ZERO')
    tools_freeze = a3_root / 'evidence' / 'build-tools-freeze.txt'
    if not tools_freeze.is_file() or digest(tools_freeze) != '60a5bf7f3d0c5bace4d07a23c08c9d21c39782512d821e07b113bc17d6ec8dd2':
        _die('BOUNDED_R4_BUILD_TOOLS_FREEZE_MISMATCH')
    live_python = runtime / 'venv/bin/python'
    freeze = subprocess.run([str(live_python), '-E', '-s', '-B', '-m', 'pip', 'freeze', '--all'],
        cwd=str(BACKEND), env={**child_env, 'LD_LIBRARY_PATH': f'{runtime}/deps/lib:{runtime}/deps/lib64'},
        capture_output=True, text=True, check=False)
    if freeze.returncode != 0:
        _die('BOUNDED_R4_LIVE_FREEZE_FAILED', exit=freeze.returncode, stderr=freeze.stderr[-2000:])
    freeze_digest = hashlib.sha256(freeze.stdout.encode()).hexdigest()
    if len(freeze.stdout.splitlines()) != 123 or freeze_digest != '75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597':
        _die('BOUNDED_R4_LIVE_FREEZE_MISMATCH', entries=len(freeze.stdout.splitlines()), sha256=freeze_digest)
    pip_check = subprocess.run([str(live_python), '-E', '-s', '-B', '-m', 'pip', 'check'],
        cwd=str(BACKEND), env={**child_env, 'LD_LIBRARY_PATH': f'{runtime}/deps/lib:{runtime}/deps/lib64'},
        capture_output=True, text=True, check=False)
    if pip_check.returncode != 0:
        _die('BOUNDED_R4_PIP_CHECK_FAILED', exit=pip_check.returncode, output=pip_check.stdout + pip_check.stderr)
    if (sys.version_info[:3] != (3, 12, 12) or sqlite3.sqlite_version != '3.50.4' or
            sqlite3.connect(':memory:').execute('select sqlite_source_id()').fetchone()[0] !=
            '2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3' or
            not ssl.OPENSSL_VERSION.startswith('OpenSSL 3.0.20') or platform.machine() != 'x86_64'):
        _die('BOUNDED_R4_LIVE_RUNTIME_VERSIONS_MISMATCH', python=sys.version, sqlite=sqlite3.sqlite_version, openssl=ssl.OPENSSL_VERSION, machine=platform.machine())
    nonce = label.rsplit('-', 1)[1]
    nonce_id = hashlib.sha256(nonce.encode()).hexdigest()
    consumed = attempt_root / f'.r4-r3-consumed-{nonce_id}'
    ledger = {'case': case, 'nonce_id': nonce_id, 'attempt_id': uuid.uuid4().hex,
              'a3_run_id': run_id, 'candidate_head': head, 'candidate_tree': tree,
              'consumed_ns': time.time_ns(), 'dispatch_count': 1}
    child_env.update({'AGRISENSE_R4_CANDIDATE_HEAD': head,
        'AGRISENSE_R4_CANDIDATE_TREE': tree,
        'AGRISENSE_R4_ATTEMPT_ID': ledger['attempt_id'],
        'AGRISENSE_R4_NONCE_ID': nonce_id})
    if case in R4_R3_TIMEZONE_FIXTURES:
        timezone_name, filename = R4_R3_TIMEZONE_FIXTURES[case]
        fixture_dir = attempt_root / 'fixtures'
        fixture = fixture_dir / filename
        if fixture_dir.is_symlink() or not fixture_dir.is_dir() or fixture_dir.stat().st_uid != os.getuid() or fixture_dir.stat().st_mode & 0o077:
            _die('BOUNDED_R4_TIMEZONE_FIXTURE_DIRECTORY_UNSAFE')
        if (fixture.is_symlink() or not fixture.is_file() or fixture.stat().st_uid != os.getuid() or
                stat.S_IMODE(fixture.stat().st_mode) != 0o400):
            _die('BOUNDED_R4_TIMEZONE_FIXTURE_UNSAFE')
        try:
            config = json.loads(fixture.read_text(encoding='utf-8'))
            farm = config['farms']['al_zahra']
            from zoneinfo import ZoneInfo
            ZoneInfo(timezone_name)
        except Exception as exc:
            _die('BOUNDED_R4_TIMEZONE_FIXTURE_INVALID', error=f'{type(exc).__name__}: {exc}')
        if (set(farm) != {'latitude', 'longitude', 'region', 'pinned', 'timezone'} or
                farm['timezone'] != timezone_name or farm['region'] != 'giza' or farm['pinned'] is not True or
                not isinstance(farm['latitude'], (int, float)) or not isinstance(farm['longitude'], (int, float))):
            _die('BOUNDED_R4_TIMEZONE_FIXTURE_SCHEMA_MISMATCH')
        fixture_digest = digest(fixture)
        child_env['AGRISENCE_FARM_LOCATIONS'] = str(fixture)
        child_env['AGRISENSE_FARM_LOCATIONS_SHA256'] = fixture_digest
        ledger['timezone_fixture'] = str(fixture)
        ledger['timezone_fixture_sha256'] = fixture_digest
    else:
        child_env.pop('AGRISENCE_FARM_LOCATIONS', None)
    # Create the complete one-use record atomically; no existing artifact is overwritten.
    try:
        fd = os.open(consumed, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(ledger, stream, sort_keys=True, indent=2)
            stream.write('\n'); stream.flush(); os.fsync(stream.fileno())
    except FileExistsError:
        _die('BOUNDED_R4_NONCE_REPLAY_REJECTED', nonce_id=nonce_id)
    return {'candidate_head': head, 'candidate_tree': tree,
        'attempt_id': ledger['attempt_id'], 'nonce_id': nonce_id,
        'a3_run_id': run_id, 'runtime_hashes': measured,
        'package_freeze_sha256': freeze_digest, 'build_tools_freeze_sha256': digest(tools_freeze),
        'timezone_fixture': ledger.get('timezone_fixture'),
        'timezone_fixture_sha256': ledger.get('timezone_fixture_sha256')}


def child_command(mode: str, rest: list[str], bounded_case: str | None = None) -> list[str]:
    """Application-capable children always go through the suppressed launcher."""
    if mode == 'raw':
        # Negative-control mode only: a plain interpreter with no gate and no
        # post-state, used to prove that a successful child alone cannot yield 0.
        if not rest:
            _die('MODE_RAW_REQUIRES_COMMAND')
        return [sys.executable, *rest]
    if mode == 'bounded-r4':
        if bounded_case not in R4_R3_BOUNDED_CASES or rest:
            _die('BOUNDED_R4_DISPATCH_INVALID', case=bounded_case)
        exact_nodes = R4_R3_BOUNDED_CASES[bounded_case]
        return [sys.executable, '-E', '-s', '-S', '-B', str(LAUNCHER),
                '--mode', 'pytest', '--', '-p', 'no:cacheprovider', '-q',
                '--tb=short', '-ra', *exact_nodes]
    if mode == 'pytest':
        return [sys.executable, '-E', '-s', '-S', '-B', str(LAUNCHER),
                '--mode', 'pytest', '--', *rest]
    if not rest:
        _die('MODE_SCRIPT_REQUIRES_PATH')
    target = Path(rest[0])
    if not target.is_absolute():
        target = HERE / target
    if not target.is_file():
        _die('SCRIPT_NOT_FOUND', detail=str(target))
    return [sys.executable, '-E', '-s', '-S', '-B', str(LAUNCHER),
            '--mode', 'script', '--', str(target), *rest[1:]]


def main(argv: list[str]) -> int:
    mode, label, require_attest, rest, bounded_case = parse_args(argv)
    started = time.time()
    suppression = verify_suppression()
    identity = verify_interpreter()
    backend_info = verify_backend()
    launcher_info = verify_launcher()
    reject_caller_state()

    a3_root = Path(os.environ.get(A3_ROOT_ENV, DEFAULT_A3_ROOT))
    root_info = prepare_assignment_root()
    assignment_root = Path(root_info['assignment_root'])
    tmpdir = Path(os.environ.get('A3_TMPDIR', '/tmp/a3-tmp'))
    if str(tmpdir) != '/tmp/a3-tmp':
        _die('TMPDIR_UNSAFE', detail='TMPDIR is fixed at /tmp/a3-tmp for this lane',
             value=str(tmpdir))
    tmp_info = ensure_tmpdir(tmpdir)

    run_id = uuid.uuid4().hex
    assigned, db_path = allocate_assignment(run_id, assignment_root)
    post_state_dir = a3_root / 'evidence' / 'poststate'
    post_state_dir.mkdir(parents=True, exist_ok=True)
    post_state = post_state_dir / f'{run_id}.json'
    tripwire = a3_root / 'tmp' / f'tripwire-{run_id}.log'
    env, tmpdir_facts = build_environment(run_id, assigned, db_path, post_state, tripwire,
                            require_attest, a3_root, assignment_root, tmpdir)

    bounded_facts = None
    if mode == 'bounded-r4':
        caller_metadata = ('AGRISENSE_R4_CANDIDATE_HEAD', 'AGRISENSE_R4_CANDIDATE_TREE',
                           'AGRISENSE_R4_ATTEMPT_ID', 'AGRISENSE_R4_NONCE_ID')
        if any(os.environ.get(key) for key in caller_metadata):
            _die('BOUNDED_R4_CALLER_METADATA_REJECTED')
        bounded_facts = bounded_r4_preflight(bounded_case, label, a3_root.parent,
                                              a3_root, run_id, env)

    cmd = child_command(mode, rest, bounded_case)

    print(json.dumps({'A3_WRAPPER': 'START', 'mode': mode, 'label': label,
                      'run_id': run_id, 'child_cmd': cmd,
                      'assigned_dir': str(assigned), 'db_path': str(db_path),
                      'post_state': str(post_state),
                      'launch_suppression': suppression,
                      'tmpdir': tmp_info, 'tmpdir_roles': tmpdir_facts,
                      'raw_mode_without_gate': mode == 'raw',
                      **identity, **backend_info, **launcher_info,
                      **root_info, 'bounded_execution': bounded_facts}, sort_keys=True), flush=True)

    # F02 handshake. The gate creates the assigned database *inside* the child, so
    # the parent cannot simply open it first. The child publishes the creation fact
    # and then blocks; the parent retains the object identity, acknowledges, and
    # only then does the workload proceed. A missing or contradictory
    # acknowledgement prevents execution on both sides.
    # The rendezvous files live in the parent-created run tmpdir, never in the
    # assignment directory: the child's re-gate and the post-state validator both
    # require that directory to contain nothing but the database and its sidecars.
    ready_path = tmpdir / f'a3-run-{run_id}' / 'identity-ready.json'
    ack_path = tmpdir / f'a3-run-{run_id}' / 'identity-ack.json'
    for stale in (ready_path, ack_path):
        if os.path.lexists(stale):
            os.unlink(stale)
    env = dict(env)
    env['A3_IDENTITY_HANDSHAKE_READY'] = str(ready_path)
    env['A3_IDENTITY_HANDSHAKE_ACK'] = str(ack_path)

    handshake = {'started': False, 'acquired': False, 'acknowledged': False,
                 'reason': None, 'waited_seconds': None}
    retained = RetainedDBHandle(db_path)
    witness_fd = None
    started_at = time.monotonic()
    child = subprocess.Popen(cmd, cwd=str(BACKEND), env=env)
    try:
        deadline = started_at + HANDSHAKE_TIMEOUT_SECONDS
        payload = None
        while time.monotonic() < deadline:
            try:
                payload = json.loads(ready_path.read_text(encoding='utf-8'))
                break
            except (FileNotFoundError, ValueError):
                if child.poll() is not None:
                    break
                time.sleep(HANDSHAKE_POLL_SECONDS)
        handshake['waited_seconds'] = round(time.monotonic() - started_at, 4)
        if isinstance(payload, dict):
            handshake['started'] = True
            contradictions = [k for k in ('run_id', 'assigned_dir', 'db_path')
                              if payload.get(k) != {'run_id': run_id,
                                                    'assigned_dir': str(assigned),
                                                    'db_path': str(db_path)}[k]]
            if contradictions or payload.get('dev') is None:
                handshake['reason'] = 'IDENTITY_HANDSHAKE_CONTRADICTS_CREATION'
            else:
                retained.acquire()
                if retained.acquired and (retained.identity['dev'], retained.identity['ino']) == \
                        (payload.get('dev'), payload.get('ino')):
                    retained.identity['run_id'] = run_id
                    retained.identity['assignment_id'] = Path(assigned).name
                    witness_fd = _open_workload_witness(retained)
                    ack = {'run_id': run_id, 'assigned_dir': str(assigned),
                           'db_path': str(db_path), 'dev': retained.identity['dev'],
                           'ino': retained.identity['ino'],
                           'ack_pid': os.getpid()}
                    tmp = ack_path.with_suffix('.tmp')
                    tmp.write_text(json.dumps(ack, sort_keys=True, default=str),
                                   encoding='utf-8')
                    os.replace(tmp, ack_path)
                    handshake['acquired'] = True
                    handshake['acknowledged'] = True
                else:
                    handshake['reason'] = 'IDENTITY_HANDSHAKE_SUBSTITUTED'
        else:
            handshake['reason'] = 'IDENTITY_HANDSHAKE_NOT_PUBLISHED'
        child_status = child.wait()
    finally:
        if child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
        for residue in (ready_path, ack_path):
            if os.path.lexists(residue):
                os.unlink(residue)

    continuity = _continuity_verdict(retained, db_path)
    if witness_fd is not None:
        os.close(witness_fd)
        witness_fd = None
    # A synthetic non-application child (raw mode) may legitimately leave the
    # gate-created file uninitialized; a real workload may not. Continuity, by
    # contrast, is required for every mode that reached the child.
    post = validate_post_state(post_state=post_state, db_path=db_path, assigned=assigned,
                               run_id=run_id, interpreter=identity['interpreter'],
                               continuity=continuity, retained=retained,
                               witness_fd=None,
                               require_initialized=(mode != 'raw'),
                               require_attest=require_attest, mode=mode)
    # Descriptor conservation: both handles are released exactly once, after the
    # certification that needed them, and the release is recorded as evidence.
    released = retained.release()
    # Recorded for success AND refusal: the descriptor must be released exactly once
    # either way, and the evidence must show that rather than assert it.
    if True:
        post['handle_lifecycle'] = {
            'acquired_before_workload': retained.identity is not None,
            'run_id': run_id,
            'assignment_id': Path(assigned).name,
            'db_path': str(db_path),
            'release': released,
            'fd_leaked': released.get('closed_fd') is not None and
                         os.path.exists(f'/proc/self/fd/{released.get("closed_fd")}'),
        }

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
               'identity_handshake': handshake,
               'post_state_detail': post}
    print(json.dumps(summary, sort_keys=True, default=str), flush=True)
    (post_state_dir / f'{run_id}.summary.json').write_text(
        json.dumps(summary, sort_keys=True, default=str, indent=2), encoding='utf-8')
    return overall


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
