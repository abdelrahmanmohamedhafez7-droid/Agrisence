"""Empirical proof that the scratch controls leave no hook in the interpreter.

Runs LAST in the same pytest process: if a synthetic audit hook had survived,
this arbitrary disposable SQLite connection would be refused. Its resources are
freshly and exclusively allocated and only ever removed by this test.

This probe also refuses to disturb the application's default database: the
default identity is recorded before and after and must be unchanged.
"""
from __future__ import annotations

import hashlib
import itertools
import os
import sqlite3
import uuid
from pathlib import Path

_COUNTER = itertools.count()
BACKEND_ROOT = Path(__file__).resolve().parents[1]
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


def test_no_synthetic_hook_survives_the_scratch_controls():
    before = _identity(DEFAULT_DB)

    # Fresh unique identifier per run, and exclusive creation of the private
    # parent so nothing pre-existing of unknown ownership is adopted.
    token = f'{os.getpid()}-{next(_COUNTER)}-{uuid.uuid4().hex[:12]}'
    parent = Path('/tmp') / f'a3-aftermath-{token}'
    parent.mkdir(mode=0o700, parents=False, exist_ok=False)
    probe = parent / 'aftermath.sqlite3'
    try:
        try:
            sqlite3.connect(str(probe)).close()
            opened = True
            error = None
        except Exception as exc:  # noqa: BLE001 - refusal is what we detect
            opened = False
            error = type(exc).__name__
        assert opened, (
            f'an arbitrary /tmp SQLite was refused ({error}): a synthetic hook '
            'leaked out of a scratch control')
    finally:
        # Remove only resources this test created, and only if still ours.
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
