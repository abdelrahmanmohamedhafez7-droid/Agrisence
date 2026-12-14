#!/usr/bin/env python3
"""Isolated synthetic SQLite backup/restore rehearsal using SQLite's online backup API.

This module intentionally accepts only relative paths beneath an existing caller-owned
scratch directory. It never discovers application databases, follows symlinks, replaces
an existing target, installs packages, or accesses a service or network.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import stat
from pathlib import Path, PurePosixPath
from urllib.parse import quote
from typing import Any


class RehearsalError(ValueError):
    """A safety boundary or SQLite validation failed."""


def _root_and_path(root: str | Path, relative: str | Path, *, must_exist: bool) -> tuple[Path, Path]:
    raw = str(relative)
    pure = PurePosixPath(raw)
    if not raw or pure.is_absolute() or pure.as_posix() != raw or "\\" in raw or any(p in {"", ".", ".."} for p in pure.parts):
        raise RehearsalError("path must be a normalized relative path beneath the explicit scratch root")
    root_path = Path(root)
    if root_path.is_symlink() or not root_path.is_dir():
        raise RehearsalError("scratch root must be an existing non-symlink directory")
    root_real = root_path.resolve(strict=True)
    candidate = root_real.joinpath(*pure.parts)
    cursor = root_real
    for component in pure.parts[:-1]:
        cursor = cursor / component
        try:
            mode = cursor.lstat().st_mode
        except FileNotFoundError:
            raise RehearsalError("parent directory does not exist") from None
        if stat.S_ISLNK(mode) or not stat.S_ISDIR(mode):
            raise RehearsalError("path components must be real directories, not symlinks")
    try:
        mode = candidate.lstat().st_mode
    except FileNotFoundError:
        if must_exist:
            raise RehearsalError("source file does not exist") from None
        return root_real, candidate
    if stat.S_ISLNK(mode) or not stat.S_ISREG(mode):
        raise RehearsalError("database path must be a regular non-symlink file")
    if not must_exist:
        raise RehearsalError("destination already exists; refusing to overwrite")
    return root_real, candidate


def _connect_readonly(path: Path) -> sqlite3.Connection:
    uri = "file:" + quote(str(path), safe="/") + "?mode=ro"
    try:
        return sqlite3.connect(uri, uri=True, timeout=5.0)
    except sqlite3.Error as exc:
        raise RehearsalError("could not open the synthetic SQLite source read-only") from exc


def _logical_value(value: Any) -> Any:
    if isinstance(value, bytes):
        return {"blob_hex": value.hex()}
    if isinstance(value, float):
        return {"float_hex": value.hex()}
    return value


def logical_digest(connection: sqlite3.Connection) -> str:
    """Hash schema and canonicalized rows for all user tables in this synthetic fixture."""
    objects = connection.execute(
        "SELECT type, name, tbl_name, sql FROM sqlite_master "
        "WHERE name NOT LIKE 'sqlite_%' ORDER BY type, name, tbl_name"
    ).fetchall()
    canonical: list[Any] = [[_logical_value(x) for x in row] for row in objects]
    tables = [row[1] for row in objects if row[0] == "table"]
    for table in tables:
        # Identifiers are quoted by doubling embedded quotes; table names come from sqlite_master.
        quoted = '"' + table.replace('"', '""') + '"'
        rows = connection.execute(f"SELECT * FROM {quoted}").fetchall()
        encoded = [json.dumps([_logical_value(v) for v in row], sort_keys=True, separators=(",", ":")) for row in rows]
        canonical.append(["rows", table, sorted(encoded)])
    payload = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _integrity_and_digest(path: Path) -> tuple[str, str]:
    connection = _connect_readonly(path)
    try:
        check = connection.execute("PRAGMA integrity_check").fetchone()
        if check != ("ok",):
            raise RehearsalError("SQLite integrity_check did not return ok")
        return str(check[0]), logical_digest(connection)
    except sqlite3.Error as exc:
        raise RehearsalError("SQLite verification failed") from exc
    finally:
        connection.close()


def _exclusive_target(path: Path) -> None:
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        fd = os.open(path, flags, 0o600)
    except FileExistsError:
        raise RehearsalError("destination already exists; refusing to overwrite") from None
    except OSError as exc:
        raise RehearsalError("could not reserve a new destination file safely") from exc
    else:
        os.close(fd)


def _online_backup(source: Path, destination: Path) -> dict[str, Any]:
    _exclusive_target(destination)
    source_connection = _connect_readonly(source)
    destination_connection: sqlite3.Connection | None = None
    try:
        destination_connection = sqlite3.connect(destination, timeout=5.0)
        source_connection.backup(destination_connection, pages=128, sleep=0.01)
        destination_connection.commit()
    except sqlite3.Error as exc:
        raise RehearsalError("SQLite online backup API failed") from exc
    finally:
        source_connection.close()
        if destination_connection is not None:
            destination_connection.close()
    integrity, digest = _integrity_and_digest(destination)
    file_digest = hashlib.sha256(destination.read_bytes()).hexdigest()
    return {"integrity_check": integrity, "logical_sha256": digest,
            "artifact_sha256": file_digest, "artifact_bytes": destination.stat().st_size,
            "method": "sqlite3.Connection.backup", "source_open_mode": "read-only"}


def backup_database(source_relative: str | Path, backup_relative: str | Path,
                    scratch_root: str | Path) -> dict[str, Any]:
    """Create a consistent, non-overwriting logical backup from a synthetic SQLite DB."""
    root, source = _root_and_path(scratch_root, source_relative, must_exist=True)
    _, destination = _root_and_path(root, backup_relative, must_exist=False)
    if source == destination:
        raise RehearsalError("source and backup paths must differ")
    result = _online_backup(source, destination)
    result.update({"operation": "backup", "source_relative": str(source.relative_to(root)),
                   "destination_relative": str(destination.relative_to(root))})
    return result


def restore_database(backup_relative: str | Path, restored_relative: str | Path,
                     scratch_root: str | Path, *, expected_logical_sha256: str | None = None) -> dict[str, Any]:
    """Restore a backup into a new synthetic fixture file; never replaces an existing file."""
    root, source = _root_and_path(scratch_root, backup_relative, must_exist=True)
    _, destination = _root_and_path(root, restored_relative, must_exist=False)
    if source == destination:
        raise RehearsalError("backup and restore paths must differ")
    result = _online_backup(source, destination)
    if expected_logical_sha256 is not None and result["logical_sha256"] != expected_logical_sha256:
        raise RehearsalError("restored logical content does not match the expected digest")
    result.update({"operation": "restore", "source_relative": str(source.relative_to(root)),
                   "destination_relative": str(destination.relative_to(root))})
    return result
