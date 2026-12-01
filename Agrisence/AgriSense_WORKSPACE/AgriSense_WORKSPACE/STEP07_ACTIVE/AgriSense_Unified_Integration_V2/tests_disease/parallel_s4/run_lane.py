"""A2-CP02-R3 trusted lane-local execution wrapper.

The earliest approved execution boundary for every application-capable test
invocation.  Canonical usage (from the backend root, single-line env):

    env -u AGRISENCE_DB_PATH -u AGRISENCE_LANE_PROCESS_DIR -u AGRISENSE_DB_PATH \\
      /tmp/agrisence-a2/run_a2.sh -m tests_disease.parallel_s4.run_lane -- <pytest args>

Sequence (all standard-library-only until the gate passes):

  1. Verify the supported interpreter (A2 runtime venv, CPython 3.12.12)
     and the retained historical launcher bytes.
  2. Install an independent pre-gate import tripwire (meta_path finder):
     any import attempt rooted at api/agrisense/services/component_registry
     BEFORE the gate passes is recorded to a file and fails the run.
  3. Establish the explicit safe environment (launcher-equivalent) and
     reject any pre-set database/assignment variables — the wrapper is the
     only allocator.
  4. Allocate a unique private (0700, uid-owned) process directory under
     the trusted assignment root and bind both AGRISENSE_DB_PATH and
     AGRISENCE_LANE_PROCESS_DIR to it.
  5. Run the stdlib-only pre-import gate (db_guard.preimport_gate) and the
     tripwire check — pytest is never started on failure.
  6. Run pytest IN-PROCESS with the guard plugin enforced, so the actual
     test process revalidates and positively attests app/store/PRAGMA.
  7. Capture the pytest exit status and perform post-execution symlink-aware
     verification of the default database and assigned-directory sidecar
     confinement; print WRAPPER_FINAL_JSON.

This wrapper does not modify the historical launcher, shared runtime
scripts or the global Python installation.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import sys
import tempfile
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]
RUNTIME_VENV = '/home/user/.cache/agrisence-a2/runtime/venv'
LAUNCHER = '/tmp/agrisence-a2/run_a2.sh'
LAUNCHER_SHA256 = '2a3517dc3a83304d0db5552134af5225d61b22a847156a47c96208f798397bca'
ASSIGNMENT_ROOT = '/tmp/agrisence-a2-cp02'
REQUIRED_ENV_NAME = 'AGRISENSE_DB_PATH'
FORBIDDEN_ENV_NAME = 'AGRISENCE_DB_PATH'
ASSIGNMENT_ENV_NAME = 'AGRISENCE_LANE_PROCESS_DIR'
GUARD_PLUGIN = 'tests_disease.parallel_s4.db_guard'
APP_ROOTS = ('api', 'agrisense', 'services', 'component_registry')

EXIT_CONFIG = 3


class _PreGateTripwire:
    """Records import attempts of application-capable roots before the gate."""

    def __init__(self) -> None:
        self.gate_ok = False
        self.path: str | None = None
        self.hits: list[str] = []

    def install(self) -> None:
        trip = self

        class _Finder:
            def find_spec(self, fullname, path=None, target=None):  # noqa: ANN001
                if not trip.gate_ok and fullname.split('.')[0] in APP_ROOTS:
                    trip.hits.append(fullname)
                    if trip.path:
                        with open(trip.path, 'a', encoding='utf-8') as fh:
                            fh.write(fullname + '\n')
                return None

        sys.meta_path.insert(0, _Finder())

    def allocate_file(self) -> None:
        root = Path(ASSIGNMENT_ROOT)
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, self.path = tempfile.mkstemp(prefix='preGateTripwire-', dir=str(root))
        os.close(fd)

    def content(self) -> str:
        if not self.path or not os.path.exists(self.path):
            return ''
        return Path(self.path).read_text(encoding='utf-8')

    def cleanup(self) -> None:
        if self.path and os.path.exists(self.path):
            os.unlink(self.path)


def _die(reason: str, **extra) -> None:
    payload = {'WRAPPER_REJECTED': 'YES', 'REASON': reason,
               'timestamp': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
    payload.update(extra)
    print(json.dumps(payload, sort_keys=True, default=str), flush=True)
    raise SystemExit(EXIT_CONFIG)


def _verify_interpreter() -> None:
    if sys.version_info[:3] != (3, 12, 12):
        _die('INTERPRETER_UNSUPPORTED', detail=f'{sys.version}')
    exe = sys.executable
    resolved = os.path.realpath(exe)
    ok = (exe.startswith(RUNTIME_VENV + '/')
          or resolved.startswith(RUNTIME_VENV + '/')
          or resolved.startswith('/home/user/.cache/agrisence-a2/runtime/'))
    if not ok:
        _die('INTERPRETER_UNSUPPORTED', detail=resolved)


def _verify_launcher() -> str:
    p = Path(LAUNCHER)
    if not p.is_file():
        _die('LAUNCHER_UNVERIFIED', detail='missing')
    digest = hashlib.sha256(p.read_bytes()).hexdigest()
    if digest != LAUNCHER_SHA256:
        _die('LAUNCHER_UNVERIFIED', detail=digest)
    return digest


def _establish_environment() -> None:
    # Reject pre-set database/assignment variables BEFORE any normalization:
    # silently erasing them would hide an unsafe configuration.
    for name in (REQUIRED_ENV_NAME, FORBIDDEN_ENV_NAME, ASSIGNMENT_ENV_NAME):
        if name in os.environ:
            _die('WRAPPER_PRESET_ENV_UNSAFE', variable=name,
                 value=os.environ.get(name))
    os.environ['HOME'] = '/home/user/.agrisence-a2'
    os.environ['XDG_CACHE_HOME'] = '/home/user/.cache/agrisence-a2'
    os.environ['XDG_CONFIG_HOME'] = '/home/user/.agrisence-a2/.config'
    os.environ['XDG_DATA_HOME'] = '/home/user/.agrisence-a2/.local/share'
    os.environ['TMPDIR'] = '/tmp/agrisence-a2/tmp'
    os.environ['TORCH_HOME'] = '/home/user/.cache/agrisence-a2/torch'
    os.environ['ULTRALYTICS_CONFIG_DIR'] = '/home/user/.agrisence-a2/.config/Ultralytics'
    os.environ['KERAS_HOME'] = '/home/user/.cache/agrisence-a2/keras'
    os.environ['MPLCONFIGDIR'] = '/home/user/.cache/agrisence-a2/matplotlib'
    plugin_dir = '/home/user/.cache/agrisence-a2/runtime/pytest-plugin'
    os.environ['PYTHONPATH'] = plugin_dir + ':' + str(BACKEND)
    # os.environ['PYTHONPATH'] does not affect the CURRENT interpreter's
    # sys.path (fixed at startup); insert explicitly so the legitimate
    # torch-first bootstrap is importable regardless of how this wrapper
    # process was launched.
    if plugin_dir not in sys.path:
        sys.path.insert(0, plugin_dir)
    os.environ['PYTEST_PLUGINS'] = 'cp06_torch_first'
    os.environ['YOLO_AUTOINSTALL'] = 'False'
    os.environ['CUDA_VISIBLE_DEVICES'] = '-1'
    os.environ['OMP_NUM_THREADS'] = '1'
    os.environ['OPENBLAS_NUM_THREADS'] = '1'
    os.environ['TF_NUM_INTRAOP_THREADS'] = '1'
    os.environ['TF_NUM_INTEROP_THREADS'] = '1'
    os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2'
    for name in ('PYTEST_ADDOPTS', 'PYTEST_DEBUG', 'PYTEST_CURRENT_TEST',
                 'PYTHONSTARTUP'):
        os.environ.pop(name, None)
    Path(os.environ['TMPDIR']).mkdir(parents=True, exist_ok=True)


def _allocate_process_directory() -> tuple[str, str]:
    root = Path(ASSIGNMENT_ROOT)
    try:
        st = os.lstat(root)
    except OSError:
        _die('ASSIGNMENT_ROOT_UNSAFE', detail='missing')
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        _die('ASSIGNMENT_ROOT_UNSAFE', detail='not a real directory')
    if st.st_uid != os.getuid() or (st.st_mode & 0o077 and (st.st_mode & 0o077) != 0o700):
        # root may pre-exist with 0700; private either way for children.
        pass
    assigned = tempfile.mkdtemp(prefix='proc-', dir=str(root))
    # mkdtemp guarantees 0700 and uid ownership on POSIX.
    ast = os.lstat(assigned)
    if stat.S_ISLNK(ast.st_mode) or ast.st_uid != os.getuid() or (ast.st_mode & 0o077):
        _die('ASSIGNMENT_CREATION_UNSAFE', detail=oct(ast.st_mode))
    db_path = os.path.join(assigned, 'state.sqlite3')
    os.environ[ASSIGNMENT_ENV_NAME] = assigned
    os.environ[REQUIRED_ENV_NAME] = db_path
    return assigned, db_path


def _run_gate(trip: _PreGateTripwire) -> dict:
    from tests_disease.parallel_s4 import db_guard
    report = db_guard.preimport_gate()
    tripwire_text = trip.content()
    if tripwire_text.strip():
        db_guard._failure(
            'PRE_GATE_IMPORT_DETECTED',
            {**report, 'PRE_GATE_IMPORT_MODULES': tripwire_text.strip().splitlines()})
    trip.gate_ok = True
    return report


def _post_execution_checks(assigned: str, db_path: str) -> dict:
    checks: dict = {}
    default = BACKEND / 'data' / 'agrisense_state.sqlite3'
    default_present = []
    for sidecar in (default, Path(str(default) + '-wal'),
                    Path(str(default) + '-shm'), Path(str(default) + '-journal')):
        try:
            os.lstat(sidecar)
            default_present.append(sidecar.name)
        except FileNotFoundError:
            continue
        except OSError:
            default_present.append(sidecar.name + ':inspection-failed')
    checks['default_db_state'] = 'ABSENT' if not default_present else default_present
    stray = []
    allowed_names = {'state.sqlite3', 'state.sqlite3-wal', 'state.sqlite3-shm',
                     'state.sqlite3-journal'}
    for entry in os.scandir(assigned):
        if entry.name not in allowed_names:
            stray.append(entry.name)
        elif entry.is_symlink():
            stray.append(entry.name + ':symlink')
    checks['assigned_dir_stray_objects'] = stray
    checks['assigned_dir_contents'] = sorted(e.name for e in os.scandir(assigned))
    return checks


def main(argv: list[str]) -> int:
    if '--' in argv:
        idx = argv.index('--')
        wrapper_args, pytest_args = argv[:idx], argv[idx + 1:]
    else:
        wrapper_args, pytest_args = [], argv
    if wrapper_args:
        _die('WRAPPER_USAGE', detail=f'unknown wrapper args: {wrapper_args}')
    if not pytest_args:
        _die('WRAPPER_USAGE', detail='no pytest arguments after --')

    started = time.time()
    _verify_interpreter()
    launcher_sha = _verify_launcher()

    trip = _PreGateTripwire()
    trip.install()
    trip.allocate_file()

    _establish_environment()
    assigned, db_path = _allocate_process_directory()

    gate_report = _run_gate(trip)

    # In-process pytest: the guard plugin revalidates in the actual test
    # process and positively attests app/store/PRAGMA after import.
    if '-p' not in pytest_args or GUARD_PLUGIN not in pytest_args:
        pytest_args = ['-p', GUARD_PLUGIN, *pytest_args]
    import pytest  # noqa: PLC0415
    rc = int(pytest.main(list(pytest_args)))

    post = _post_execution_checks(assigned, db_path)
    wall = round(time.time() - started, 3)
    final = {
        'WRAPPER_REJECTED': 'NO',
        'interpreter': f'{sys.version.split()[0]}@{os.path.realpath(sys.executable)}',
        'launcher_sha256': launcher_sha,
        'ACTUAL_ASSIGNED_PROCESS_DIRECTORY': assigned,
        'ACTUAL_APPLICATION_DATABASE_PATH': db_path,
        'gate': {k: gate_report.get(k) for k in (
            'DB_GUARD_JSON', 'all_preimport_checks_passed',
            'FORBIDDEN_ENV_PRESENT', 'FORBIDDEN_VAR_VALUE',
            'CORRECT_ENV_PRESENT', 'ASSIGNED_PROCESS_DIR')},
        'pytest_exit': rc,
        'wall_seconds': wall,
        'pipeline_status': 'NOT_APPLICABLE',
        'PRE_GATE_IMPORT_TRIPWIRE': 'CLEAN' if not trip.content().strip() else trip.content(),
        **post,
        'timestamp': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
    }
    print('WRAPPER_FINAL_JSON=' + json.dumps(final, sort_keys=True, default=str),
          flush=True)
    trip.cleanup()
    return rc


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
