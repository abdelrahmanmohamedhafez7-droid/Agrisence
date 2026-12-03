"""Proof of what survives the scratch controls, in whichever mode is actually live.

The two modes have opposite correct outcomes, and conflating them was a defect:

* **Standalone** — no authoritative guard is installed by the test session, so a
  synthetic hook that leaked out of a scratch control would refuse an arbitrary
  /tmp SQLite. The correct outcome is therefore that it is *openable*.

* **Composed** — the A3 launcher's authoritative Central guard is live in this
  process and *must* refuse an arbitrary /tmp database. The correct outcome is
  therefore that it is *refused*, while the launcher's own run-bound scratch
  remains permitted.

Mode is taken from measured same-process bootstrap state, never from the
environment marker alone.

Resources are freshly and exclusively allocated and only ever removed by this
test. The application's default database identity must be unchanged.
"""
from __future__ import annotations

import hashlib
import itertools
import os
import sqlite3
import sys
import uuid
from pathlib import Path

_COUNTER = itertools.count()
BACKEND_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = BACKEND_ROOT / 'scripts' / 'f02_b3_2_runtime'
DEFAULT_DB = BACKEND_ROOT / 'data' / 'agrisense_state.sqlite3'


def _identity(path: Path) -> dict:
    try:
        if not path.exists():
            return {'state': 'ABSENT'}
        info = path.lstat()
        return {'state': 'PRESENT', 'dev': info.st_dev, 'ino': info.st_ino,
                'size': info.st_size,
                'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
    except OSError as exc:
        return {'state': 'UNREADABLE', 'error': type(exc).__name__}


def _measured_composed() -> dict:
    """Measured bootstrap state, not the marker."""
    module = sys.modules.get('pytest_db_isolation')
    if module is None:
        return {'composed': False, 'why': 'plugin_not_loaded'}
    marker = Path(getattr(module, '__file__', '') or '').resolve()
    if marker != (SCRIPTS / 'pytest_db_isolation.py').resolve():
        return {'composed': False, 'why': 'foreign_plugin'}
    state = getattr(module, '_STARTUP_STATE', None)
    if not isinstance(state, dict):
        return {'composed': False, 'why': 'no_startup_state'}
    composed = (state.get('mode') == 'composed'
                and state.get('bound_at') == 'pytest_configure')
    return {'composed': composed, 'measured_state': state,
            'marker_present': os.environ.get('AGRISENSE_R4_ISOLATION_ACTIVE') == '1'}


def test_no_synthetic_hook_survives_the_scratch_controls():
    from scripts.f02_b3_2_runtime.database_isolation import DatabaseIsolationError

    before = _identity(DEFAULT_DB)
    mode = _measured_composed()

    token = f'{os.getpid()}-{next(_COUNTER)}-{uuid.uuid4().hex[:12]}'
    parent = Path('/tmp') / f'a3-aftermath-{token}'
    parent.mkdir(mode=0o700, parents=False, exist_ok=False)
    probe = parent / 'aftermath.sqlite3'
    try:
        try:
            sqlite3.connect(str(probe)).close()
            opened, error = True, None
        except DatabaseIsolationError as exc:
            opened, error = False, 'DatabaseIsolationError'
        except Exception as exc:  # noqa: BLE001
            opened, error = False, type(exc).__name__

        if mode['composed']:
            # The real guard must be live: arbitrary /tmp refused by its own
            # causal error, not merely refused somehow.
            assert not opened and error == 'DatabaseIsolationError', (
                'composed mode should refuse arbitrary /tmp with '
                f'DatabaseIsolationError; opened={opened} error={error}')
            # ...and its own run-bound scratch must still be permitted.
            run_tmp = os.environ.get('TMPDIR') or os.environ.get('A3_TMPDIR')
            assert run_tmp, 'composed run exposes no TMPDIR'
            permitted_path = Path(run_tmp) / f'aftermath-{token}.sqlite3'
            sqlite3.connect(str(permitted_path)).close()
            permitted_path.unlink(missing_ok=True)
        else:
            assert opened, (
                f'standalone: an arbitrary /tmp SQLite was refused ({error}); '
                'a synthetic hook leaked out of a scratch control')
    finally:
        if probe.exists() and not probe.is_symlink():
            probe.unlink()
        if parent.is_dir() and not parent.is_symlink():
            for entry in sorted(parent.rglob('*'),
                                key=lambda p: len(p.parts), reverse=True):
                if entry.is_dir() and not entry.is_symlink():
                    entry.rmdir()
                else:
                    entry.unlink(missing_ok=True)
            try:
                parent.rmdir()
            except OSError:
                pass

    after = _identity(DEFAULT_DB)
    assert before == after, (
        'the default database identity changed during this probe; reported, '
        f'not modified: before={before} after={after}')
