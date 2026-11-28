"""Read-only, offline B1 snapshot inspection and sandbox startup lock.

These primitives do *not* provision, migrate, open an F02 service, authorize a
copy, or establish replay-history provenance.  F02 schemas are rejected until
full schema validation is implemented.  Use only with trusted, quiesced
snapshots and cooperating processes on a supported local POSIX filesystem.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import sqlite3
import stat
from typing import Iterator
from urllib.parse import quote

import fcntl


class SnapshotRejected(ValueError):
    """Unsafe, unsupported or unverified input; no authorization is implied."""


@dataclass(frozen=True)
class SnapshotInspection:
    sha256: str
    vent_user_version: int
    sqlite_integrity: str
    classification: str = "NO_IOT_OBJECTS_HISTORY_UNVERIFIED"


def _without_symlinks(path: Path) -> Path:
    # Do not normalize away '..': it can otherwise cross a symlink before
    # inspection. Checking ancestors also makes accidental aliases explicit.
    if not path.is_absolute() or '..' in path.parts:
        raise SnapshotRejected('an absolute path without parent traversal is required')
    current = Path(path.anchor)
    for part in path.parts[1:]:
        current = current / part
        try:
            s = current.lstat()
        except OSError as exc:
            raise SnapshotRejected('path is missing or inaccessible') from exc
        if stat.S_ISLNK(s.st_mode):
            raise SnapshotRejected('symlink path components are not permitted')
    return current


def _file_identity(path: Path) -> tuple[int, int, int, int, int]:
    try:
        s = path.lstat()
    except OSError as exc:
        raise SnapshotRejected('snapshot is missing or inaccessible') from exc
    if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1:
        raise SnapshotRejected('snapshot must be a regular, singly-linked file')
    return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)


def _reject_sidecars(path: Path) -> None:
    # immutable=1 does not read WAL.  Reject even zero-length sidecars rather
    # than accidentally inspecting an obsolete main file or hot journal.
    for suffix in ('-wal', '-shm', '-journal'):
        candidate = Path(str(path) + suffix)
        try:
            candidate.lstat()
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise SnapshotRejected('cannot inspect SQLite sidecars') from exc
        raise SnapshotRejected('SQLite sidecar exists; obtain a quiescent consistent snapshot')


def _hash(path: Path) -> str:
    digest = hashlib.sha256()
    flags = os.O_RDONLY | getattr(os, 'O_CLOEXEC', 0) | getattr(os, 'O_NOFOLLOW', 0)
    try:
        fd = os.open(path, flags)
        with os.fdopen(fd, 'rb') as file:
            while block := file.read(1024 * 1024):
                digest.update(block)
    except OSError as exc:
        raise SnapshotRejected('cannot read snapshot') from exc
    return digest.hexdigest()


def _private_sandbox(directory: str | Path) -> Path:
    root = _without_symlinks(Path(directory))
    s = root.lstat()
    # Narrow POSIX test-only boundary: not a configurable application path.
    if (Path('/tmp') not in root.parents or not stat.S_ISDIR(s.st_mode) or
        s.st_uid != os.geteuid() or s.st_mode & 0o077):
        raise SnapshotRejected('sandbox must be a private owned directory below /tmp')
    return root


def inspect_quiescent_snapshot(path: str | Path, *, sandbox_root: str | Path) -> SnapshotInspection:
    """Examine an existing no-sidecar snapshot without creating or writing it.

    Caller must independently establish quiescence and provenance; the input
    must be directly inside a private owned sandbox under /tmp. Hashes and
    inode checks detect common races, but cannot prove that uncooperative
    writers were excluded. A clean inspection is NOT permission to initialize:
    all IoT history might have been removed, including the metadata itself.
    """
    root = _private_sandbox(sandbox_root)
    p = _without_symlinks(Path(path))
    if p.parent != root:
        raise SnapshotRejected('snapshot must be directly inside its private sandbox')
    before = _file_identity(p)
    _reject_sidecars(p)
    first_hash = _hash(p)
    conn = None
    try:
        uri = 'file:' + quote(str(p), safe='/') + '?mode=ro&immutable=1'
        conn = sqlite3.connect(uri, uri=True, timeout=10)
        conn.execute('PRAGMA query_only=ON')
        version = conn.execute('PRAGMA user_version').fetchone()[0]
        if not isinstance(version, int) or not 0 <= version <= 2:
            raise SnapshotRejected('unsupported vent schema version')
        objects = conn.execute("SELECT type, name, tbl_name FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'").fetchall()
        iot_objects = [(typ, name, table) for typ, name, table in objects
                       if name.lower().startswith('iot_') or table.lower().startswith('iot_')]
        meta = [o for o in iot_objects if o[1].lower() == 'iot_schema_meta']
        if meta:
            if len(meta) != 1 or meta[0][0] != 'table' or meta[0][1] != 'iot_schema_meta':
                raise SnapshotRejected('malformed IoT schema metadata')
            try:
                rows = conn.execute('SELECT component, version, migrated_at_utc FROM iot_schema_meta').fetchall()
            except sqlite3.DatabaseError as exc:
                raise SnapshotRejected('malformed IoT schema metadata') from exc
            if (len(rows) != 1 or rows[0][0] != 'f02_iot' or
                type(rows[0][1]) is not int or rows[0][1] < 1 or
                not isinstance(rows[0][2], str) or not rows[0][2]):
                raise SnapshotRejected('malformed IoT schema metadata')
            if rows[0][1] > 1:
                raise SnapshotRejected('unsupported future IoT schema version')
            # Never mistake a marker for full schema/replay validation.
            raise SnapshotRejected('IoT schema validation is not implemented; cannot reopen')
        if iot_objects:
            raise SnapshotRejected('partial IoT schema or missing metadata')
        integrity = conn.execute('PRAGMA integrity_check').fetchall()
        if integrity != [('ok',)]:
            raise SnapshotRejected('SQLite integrity check failed')
        if conn.execute('PRAGMA foreign_key_check').fetchone() is not None:
            raise SnapshotRejected('SQLite foreign key check failed')
    except sqlite3.DatabaseError as exc:
        raise SnapshotRejected('unreadable or invalid SQLite snapshot') from exc
    finally:
        if conn is not None:
            conn.close()
    # Do not issue a result if an observed mutation occurred during inspection.
    _reject_sidecars(p)
    if _file_identity(p) != before or _hash(p) != first_hash:
        raise SnapshotRejected('snapshot changed during inspection')
    return SnapshotInspection(first_hash, version, 'ok')


@contextmanager
def sandbox_startup_lock(directory: str | Path, *, blocking: bool = True) -> Iterator[None]:
    """Serialize cooperating processes in one private simulation directory.

    The caller must use exactly the same private directory for every cooperating
    opener and hold this lock over its entire startup. A trusted operator must
    exclusively pre-create the private lock file and never replace or remove it.
    This POSIX flock is not a
    SQLite transaction, a security boundary against same-UID code, or a lock
    for older/uncooperative programs. It does not provision any database.
    """
    root = _private_sandbox(directory)
    dirfd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | getattr(os, 'O_NOFOLLOW', 0))
    fd = None
    try:
        flags = os.O_RDWR | getattr(os, 'O_CLOEXEC', 0) | getattr(os, 'O_NOFOLLOW', 0)
        try:
            fd = os.open('.f02-b1-startup.lock', flags, dir_fd=dirfd)
        except OSError as exc:
            raise SnapshotRejected('cannot open sandbox lock safely') from exc
        lockstat = os.fstat(fd)
        if not stat.S_ISREG(lockstat.st_mode) or lockstat.st_nlink != 1 or lockstat.st_uid != os.geteuid() or lockstat.st_mode & 0o077:
            raise SnapshotRejected('sandbox lock must be private, regular and singly linked')
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        except BlockingIOError as exc:
            raise SnapshotRejected('sandbox ownership already held') from exc
        try:
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        if fd is not None:
            os.close(fd)
        os.close(dirfd)
