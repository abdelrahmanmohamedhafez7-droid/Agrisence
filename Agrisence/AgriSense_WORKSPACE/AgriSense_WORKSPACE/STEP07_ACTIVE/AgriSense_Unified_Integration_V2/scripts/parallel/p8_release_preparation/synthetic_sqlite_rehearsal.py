#!/usr/bin/env python3
"""Private, campaign-owned synthetic SQLite WAL backup/restore rehearsal.

This is a fixture harness, not an application database tool. Public operations require
an Allocation yielded by campaign_allocation(); arbitrary existing roots are rejected.
No caller path discovery, package install, network, owner data, migration, or deployment.
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
import secrets
import sqlite3
import stat
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any, Iterator, Mapping
from urllib.parse import quote


class RehearsalError(ValueError):
    """A fixture identity, path-safety, or SQLite validation failed."""


BACKUP_FORMAT = "p8-synthetic-sqlite-online-backup-v1"
FIXTURE_SCHEMA_VERSION = 1
FIXTURE_APPLICATION_ID = 0x50384331
FIXTURE_TABLES = (
    "synthetic_audit_history",
    "synthetic_child",
    "synthetic_parent",
    "synthetic_session_history",
)
_HEX = set("0123456789abcdef")
_EXPECTED_FIXTURE_KEYS = {
    "fixture_schema_version", "application_id", "user_version", "schema_sha256",
    "logical_sha256", "logical_inventory",
}
_BACKUP_METADATA_KEYS = {
    "metadata_schema_version", "backup_format", "artifact_bytes", "artifact_sha256",
    *_EXPECTED_FIXTURE_KEYS,
}

# These SQL definitions are the sole supported fixture schema. They are not an
# application schema and must never be installed in an owner database.
_FIXTURE_DDL = (
    "CREATE TABLE synthetic_parent (parent_id INTEGER PRIMARY KEY, parent_key TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL)",
    "CREATE TABLE synthetic_child (child_id INTEGER PRIMARY KEY, parent_id INTEGER NOT NULL REFERENCES synthetic_parent(parent_id) ON DELETE RESTRICT, child_key TEXT NOT NULL UNIQUE, value TEXT NOT NULL, UNIQUE(parent_id, child_key))",
    "CREATE TABLE synthetic_session_history (session_id TEXT PRIMARY KEY, principal_key TEXT NOT NULL UNIQUE, state TEXT NOT NULL CHECK(state IN ('active','revoked')), started_at TEXT NOT NULL, revoked_at TEXT, CHECK((state='active' AND revoked_at IS NULL) OR (state='revoked' AND revoked_at IS NOT NULL)))",
    "CREATE TABLE synthetic_audit_history (audit_id INTEGER PRIMARY KEY, child_id INTEGER NOT NULL REFERENCES synthetic_child(child_id) ON DELETE RESTRICT, event_key TEXT NOT NULL UNIQUE, event_type TEXT NOT NULL CHECK(event_type IN ('created','updated','revoked')), occurred_at TEXT NOT NULL)",
)


def _canonical_json(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and len(value) == 64 and set(value) <= _HEX


def _normalized_relative(value: str | Path) -> PurePosixPath:
    raw = str(value)
    path = PurePosixPath(raw)
    if (not raw or path.is_absolute() or path.as_posix() != raw or "\\" in raw
            or "\x00" in raw or any(part in {"", ".", ".."} for part in path.parts)):
        raise RehearsalError("path must be a canonical relative path within the private campaign allocation")
    return path


class CampaignAllocation:
    """Marker-checked handle for one private TemporaryDirectory campaign."""
    __slots__ = ("root", "_token", "_owner")

    def __init__(self, root: Path, token: str):
        self.root = root
        self._token = token
        self._owner = os.getuid() if hasattr(os, "getuid") else None

    def verify(self) -> Path:
        root = self.root
        try:
            st = root.lstat()
            marker = root / ".p8-cp03-campaign-owner"
            mst = marker.lstat()
            token = marker.read_text(encoding="ascii")
        except OSError as exc:
            raise RehearsalError("campaign allocation marker is missing or unreadable") from exc
        if (not stat.S_ISDIR(st.st_mode) or stat.S_ISLNK(st.st_mode)
                or stat.S_IMODE(st.st_mode) != 0o700 or not stat.S_ISREG(mst.st_mode)
                or stat.S_ISLNK(mst.st_mode) or stat.S_IMODE(mst.st_mode) != 0o600
                or token != self._token):
            raise RehearsalError("campaign allocation is not the private campaign-owned directory")
        if self._owner is not None and (st.st_uid != self._owner or mst.st_uid != self._owner):
            raise RehearsalError("campaign allocation ownership does not match the current user")
        return root

    def mkdir(self, relative: str | Path) -> Path:
        root = self.verify()
        path = _normalized_relative(relative)
        cursor = root
        for part in path.parts:
            cursor = cursor / part
            try:
                cursor.mkdir(mode=0o700)
            except FileExistsError:
                st = cursor.lstat()
                if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode) or stat.S_IMODE(st.st_mode) & 0o077:
                    raise RehearsalError("campaign subdirectories must be private real directories")
        return cursor

    def resolve(self, relative: str | Path, *, exists: bool) -> Path:
        root = self.verify()
        rel = _normalized_relative(relative)
        target = root.joinpath(*rel.parts)
        cursor = root
        for part in rel.parts[:-1]:
            cursor = cursor / part
            try:
                st = cursor.lstat()
            except FileNotFoundError:
                raise RehearsalError("all parent directories must already exist") from None
            if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode) or stat.S_IMODE(st.st_mode) & 0o077:
                raise RehearsalError("path components must be private real directories")
        try:
            st = target.lstat()
        except FileNotFoundError:
            if exists:
                raise RehearsalError("required fixture file is absent") from None
            return target
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode) or stat.S_IMODE(st.st_mode) & 0o077:
            raise RehearsalError("fixture files must be private regular non-symlink files")
        if not exists:
            raise RehearsalError("destination exists; no-overwrite policy refused it")
        return target


def _require_allocation(allocation: Any) -> CampaignAllocation:
    if not isinstance(allocation, CampaignAllocation):
        raise RehearsalError("an explicit campaign_allocation() handle is required; arbitrary roots are refused")
    allocation.verify()
    return allocation


@contextmanager
def campaign_allocation() -> Iterator[CampaignAllocation]:
    """Create a private temporary campaign fixture root; clean it on context exit."""
    with tempfile.TemporaryDirectory(prefix="p8-cp03-r1-") as name:
        root = Path(name)
        os.chmod(root, 0o700)
        token = secrets.token_hex(32)
        marker = root / ".p8-cp03-campaign-owner"
        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(marker, flags, 0o600)
        try:
            os.write(fd, token.encode("ascii"))
        finally:
            os.close(fd)
        allocation = CampaignAllocation(root, token)
        allocation.verify()
        yield allocation


def _sidecar_paths(path: Path) -> dict[str, Path]:
    return {suffix: Path(str(path) + suffix) for suffix in ("-wal", "-shm", "-journal")}


def _check_private_db_file(path: Path, *, allow_wal: bool) -> None:
    try:
        st = path.lstat()
    except OSError as exc:
        raise RehearsalError("database file is absent or inaccessible") from exc
    if not stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode) or stat.S_IMODE(st.st_mode) & 0o077:
        raise RehearsalError("database must be a private regular non-symlink fixture file")
    if hasattr(os, "getuid") and st.st_uid != os.getuid():
        raise RehearsalError("database fixture ownership mismatch")
    for suffix, sidecar in _sidecar_paths(path).items():
        try:
            sst = sidecar.lstat()
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise RehearsalError("SQLite sidecar could not be inspected") from exc
        if stat.S_ISLNK(sst.st_mode) or not stat.S_ISREG(sst.st_mode) or stat.S_IMODE(sst.st_mode) & 0o077:
            raise RehearsalError("SQLite sidecars must be private regular non-symlink files")
        if hasattr(os, "getuid") and sst.st_uid != os.getuid():
            raise RehearsalError("SQLite sidecar ownership mismatch")
        if suffix == "-journal":
            raise RehearsalError("hot rollback-journal source is not an authorized WAL fixture")
        if suffix in {"-wal", "-shm"} and not allow_wal:
            raise RehearsalError("restore/backup artifact has unexpected SQLite sidecars")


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
    """Hash supported user schema and canonicalized rows across every table."""
    objects = connection.execute(
        "SELECT type, name, tbl_name, sql FROM sqlite_master "
        "WHERE name NOT LIKE 'sqlite_%' ORDER BY type, name, tbl_name"
    ).fetchall()
    canonical: list[Any] = [[_logical_value(x) for x in row] for row in objects]
    tables = [row[1] for row in objects if row[0] == "table"]
    for table in tables:
        quoted = '"' + table.replace('"', '""') + '"'
        rows = connection.execute(f"SELECT * FROM {quoted}").fetchall()
        encoded = [_canonical_json([_logical_value(v) for v in row]).decode("utf-8") for row in rows]
        canonical.append(["rows", table, sorted(encoded)])
    return hashlib.sha256(_canonical_json(canonical)).hexdigest()


def _schema_sha256(connection: sqlite3.Connection) -> str:
    rows = connection.execute(
        "SELECT type, name, tbl_name, sql FROM sqlite_master "
        "WHERE name NOT LIKE 'sqlite_%' ORDER BY type, name, tbl_name"
    ).fetchall()
    return hashlib.sha256(_canonical_json([[str(v) if v is not None else None for v in row] for row in rows])).hexdigest()


def _logical_inventory(connection: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    inventory: dict[str, dict[str, Any]] = {}
    tables = [row[0] for row in connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    )]
    for table in tables:
        quoted = '"' + table.replace('"', '""') + '"'
        rows = connection.execute(f"SELECT * FROM {quoted}").fetchall()
        encoded = sorted(_canonical_json([_logical_value(v) for v in row]).decode("utf-8") for row in rows)
        inventory[table] = {"row_count": len(rows), "rows_sha256": hashlib.sha256(_canonical_json(encoded)).hexdigest()}
    return inventory


def _fk_violations(connection: sqlite3.Connection) -> list[list[Any]]:
    return [[str(v) if v is not None else None for v in row]
            for row in connection.execute("PRAGMA foreign_key_check").fetchall()]


def _inspect_database(path: Path, *, allow_wal: bool) -> dict[str, Any]:
    _check_private_db_file(path, allow_wal=allow_wal)
    connection = _connect_readonly(path)
    try:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()
        if integrity != ("ok",):
            raise RehearsalError("SQLite integrity_check failed")
        fk = _fk_violations(connection)
        if fk:
            raise RehearsalError("SQLite foreign_key_check found relational violations")
        user_version = connection.execute("PRAGMA user_version").fetchone()[0]
        app_id = connection.execute("PRAGMA application_id").fetchone()[0]
        schema = _schema_sha256(connection)
        table_names = [r[0] for r in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        if (type(user_version) is not int or user_version != FIXTURE_SCHEMA_VERSION
                or type(app_id) is not int or app_id != FIXTURE_APPLICATION_ID
                or tuple(table_names) != FIXTURE_TABLES or not SUPPORTED_SCHEMA_SHA256
                or schema != SUPPORTED_SCHEMA_SHA256):
            raise RehearsalError("unsupported synthetic fixture schema/application identity")
        return {"fixture_schema_version": FIXTURE_SCHEMA_VERSION,
                "application_id": FIXTURE_APPLICATION_ID,
                "user_version": user_version,
                "schema_sha256": schema,
                "logical_sha256": logical_digest(connection),
                "logical_inventory": _logical_inventory(connection),
                "integrity_check": integrity[0],
                "foreign_key_check": fk,
                "journal_mode": connection.execute("PRAGMA journal_mode").fetchone()[0].lower()}
    except sqlite3.Error as exc:
        raise RehearsalError("SQLite database validation failed") from exc
    finally:
        connection.close()


# Fixed after constructing the supported fixture schema; computed from exact sqlite_master
# output, not accepted from a database or caller. Replaced with its observed digest below.
SUPPORTED_SCHEMA_SHA256 = "c8dfde7ff76b9e786fec8c43723e42489297c28344a07ac1744297a3c5690bb4"


def _validate_fixture_expectation(value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping) or set(value) != _EXPECTED_FIXTURE_KEYS:
        raise RehearsalError("trusted fixture expectation is missing or malformed")
    for key in ("fixture_schema_version", "application_id", "user_version"):
        if type(value[key]) is not int:
            raise RehearsalError("fixture identity integer fields require strict integer types")
    if value["fixture_schema_version"] != FIXTURE_SCHEMA_VERSION or value["user_version"] != FIXTURE_SCHEMA_VERSION or value["application_id"] != FIXTURE_APPLICATION_ID:
        raise RehearsalError("unsupported trusted fixture schema/application version")
    if value["schema_sha256"] != SUPPORTED_SCHEMA_SHA256 or not _is_sha256(value["logical_sha256"]):
        raise RehearsalError("trusted fixture schema or logical digest is malformed")
    inventory = value["logical_inventory"]
    if not isinstance(inventory, dict) or set(inventory) != set(FIXTURE_TABLES):
        raise RehearsalError("trusted logical inventory has missing or unexpected tables")
    normalized = {}
    for table in FIXTURE_TABLES:
        row = inventory[table]
        if not isinstance(row, dict) or set(row) != {"row_count", "rows_sha256"} or type(row["row_count"]) is not int or row["row_count"] < 0 or not _is_sha256(row["rows_sha256"]):
            raise RehearsalError("trusted logical inventory record is malformed")
        normalized[table] = {"row_count": row["row_count"], "rows_sha256": row["rows_sha256"]}
    return {"fixture_schema_version": value["fixture_schema_version"], "application_id": value["application_id"],
            "user_version": value["user_version"], "schema_sha256": value["schema_sha256"],
            "logical_sha256": value["logical_sha256"], "logical_inventory": normalized}


def capture_fixture_expectation(allocation: CampaignAllocation, source_relative: str | Path) -> dict[str, Any]:
    """Capture source fixture identity before backup; caller retains this trusted record."""
    allocation = _require_allocation(allocation)
    source = allocation.resolve(source_relative, exists=True)
    inspected = _inspect_database(source, allow_wal=True)
    return {key: inspected[key] for key in _EXPECTED_FIXTURE_KEYS}


def _compare_inspection(inspected: Mapping[str, Any], expected: Mapping[str, Any]) -> None:
    for key in _EXPECTED_FIXTURE_KEYS:
        if inspected.get(key) != expected.get(key):
            raise RehearsalError(f"trusted fixture verification mismatch: {key}")
    if inspected.get("integrity_check") != "ok" or inspected.get("foreign_key_check") != []:
        raise RehearsalError("fixture integrity or relational validation failed")


def _strict_backup_metadata(value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping) or set(value) != _BACKUP_METADATA_KEYS:
        raise RehearsalError("trusted backup metadata is mandatory and must be complete")
    if type(value["metadata_schema_version"]) is not int or value["metadata_schema_version"] != 1:
        raise RehearsalError("unsupported backup metadata schema version")
    if value["backup_format"] != BACKUP_FORMAT:
        raise RehearsalError("unsupported backup format")
    if type(value["artifact_bytes"]) is not int or value["artifact_bytes"] <= 0:
        raise RehearsalError("trusted backup byte length must be a positive strict integer")
    if not _is_sha256(value["artifact_sha256"]):
        raise RehearsalError("trusted backup artifact SHA256 is malformed")
    fixture = {key: value[key] for key in _EXPECTED_FIXTURE_KEYS}
    return {"metadata_schema_version": 1, "backup_format": BACKUP_FORMAT,
            "artifact_bytes": value["artifact_bytes"], "artifact_sha256": value["artifact_sha256"],
            **_validate_fixture_expectation(fixture)}


def _file_sha256(path: Path) -> tuple[int, str]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        while True:
            chunk = stream.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            digest.update(chunk)
    return size, digest.hexdigest()


def _reserve_private_file(path: Path) -> tuple[int, int]:
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags, 0o600)
    except FileExistsError:
        raise RehearsalError("destination exists; no-overwrite policy refused it") from None
    st = os.fstat(fd)
    os.close(fd)
    return st.st_dev, st.st_ino


def _owned_regular(path: Path, identity: tuple[int, int]) -> bool:
    try:
        st = path.lstat()
    except FileNotFoundError:
        return False
    return (stat.S_ISREG(st.st_mode) and not stat.S_ISLNK(st.st_mode)
            and (st.st_dev, st.st_ino) == identity
            and (not hasattr(os, "getuid") or st.st_uid == os.getuid()))


def _capture_created_sidecars(path: Path, sidecars_absent_before: set[str]) -> dict[str, tuple[int, int]]:
    """Snapshot private sidecar inode identities created after this operation's absent check."""
    created: dict[str, tuple[int, int]] = {}
    for suffix, sidecar in _sidecar_paths(path).items():
        if suffix not in sidecars_absent_before:
            continue
        try:
            st = sidecar.lstat()
        except FileNotFoundError:
            continue
        if (stat.S_ISREG(st.st_mode) and not stat.S_ISLNK(st.st_mode)
                and stat.S_IMODE(st.st_mode) & 0o077 == 0
                and (not hasattr(os, "getuid") or st.st_uid == os.getuid())):
            created[suffix] = (st.st_dev, st.st_ino)
        else:
            raise RehearsalError("unexpected SQLite sidecar cannot be claimed by this operation")
    return created


def _cleanup_owned_stage(path: Path, identity: tuple[int, int],
                         created_sidecars: Mapping[str, tuple[int, int]]) -> bool:
    """Remove only the reserved stage inode and sidecar inodes captured from this operation."""
    safe = True
    for suffix, identity_pair in created_sidecars.items():
        sidecar = _sidecar_paths(path)[suffix]
        try:
            st = sidecar.lstat()
        except FileNotFoundError:
            continue
        if (stat.S_ISREG(st.st_mode) and not stat.S_ISLNK(st.st_mode)
                and (st.st_dev, st.st_ino) == identity_pair
                and stat.S_IMODE(st.st_mode) & 0o077 == 0
                and (not hasattr(os, "getuid") or st.st_uid == os.getuid())):
            sidecar.unlink()
        else:
            safe = False
    if _owned_regular(path, identity):
        path.unlink()
    elif path.exists() or path.is_symlink():
        safe = False
    return safe


def _stage_path(allocation: CampaignAllocation, final_relative: str | Path) -> tuple[Path, Path, str]:
    final = allocation.resolve(final_relative, exists=False)
    if any(p.exists() or p.is_symlink() for p in _sidecar_paths(final).values()):
        raise RehearsalError("destination SQLite sidecar already exists")
    stage_name = f".p8cp03-stage-{secrets.token_hex(12)}-{final.name}"
    stage = final.with_name(stage_name)
    if stage.exists() or stage.is_symlink() or any(p.exists() or p.is_symlink() for p in _sidecar_paths(stage).values()):
        raise RehearsalError("private staging name collision")
    return final, stage, stage_name


def _online_backup_to_reserved_stage(source: Path, stage: Path, stage_identity: tuple[int, int]) -> None:
    source_connection = _connect_readonly(source)
    destination_connection: sqlite3.Connection | None = None
    try:
        destination_connection = sqlite3.connect(stage, timeout=5.0)
        destination_connection.execute("PRAGMA journal_mode=DELETE")
        source_connection.backup(destination_connection, pages=128, sleep=0.01)
        destination_connection.commit()
        destination_connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        destination_connection.execute("PRAGMA journal_mode=DELETE")
        destination_connection.commit()
    except sqlite3.Error as exc:
        raise RehearsalError("SQLite online backup API failed") from exc
    finally:
        source_connection.close()
        if destination_connection is not None:
            destination_connection.close()
    if not _owned_regular(stage, stage_identity):
        raise RehearsalError("SQLite replaced the reserved staging file; refusing publication")
    if any(p.exists() or p.is_symlink() for p in _sidecar_paths(stage).values()):
        raise RehearsalError("SQLite stage retained sidecars; refusing publication")


def _publish_stage_no_replace(stage: Path, final: Path, stage_identity: tuple[int, int]) -> None:
    if not _owned_regular(stage, stage_identity):
        raise RehearsalError("verified stage ownership changed before publication")
    if final.exists() or final.is_symlink() or any(p.exists() or p.is_symlink() for p in _sidecar_paths(final).values()):
        raise RehearsalError("final destination or SQLite sidecar appeared; refusing overwrite")
    try:
        os.link(stage, final, follow_symlinks=False)
    except FileExistsError:
        raise RehearsalError("final destination appeared; no-overwrite publication refused") from None
    except OSError as exc:
        raise RehearsalError("could not publish verified restore without replacement") from exc
    try:
        if not _owned_regular(final, stage_identity):
            raise RehearsalError("published destination identity differs from verified stage")
        if _owned_regular(stage, stage_identity):
            stage.unlink()
    except Exception as exc:
        # If publication began but finalization failed, remove only the link that is
        # provably the same owned inode. Otherwise leave it quarantined and fail closed.
        if _owned_regular(final, stage_identity):
            try:
                final.unlink()
            except OSError:
                pass
        raise RehearsalError("verified destination finalization failed; no successful restore was reported") from exc


def _metadata_from_fixture(fixture: Mapping[str, Any], artifact: Path) -> dict[str, Any]:
    size, digest = _file_sha256(artifact)
    return {"metadata_schema_version": 1, "backup_format": BACKUP_FORMAT,
            "artifact_bytes": size, "artifact_sha256": digest, **dict(fixture)}


def backup_database(source_relative: str | Path, backup_relative: str | Path,
                    allocation: CampaignAllocation, *, expected_fixture: Mapping[str, Any]) -> dict[str, Any]:
    """Create verified online backup, requiring an independently captured source expectation."""
    allocation = _require_allocation(allocation)
    root = allocation.verify()
    source = allocation.resolve(source_relative, exists=True)
    expected = _validate_fixture_expectation(expected_fixture)
    before = _inspect_database(source, allow_wal=True)
    _compare_inspection(before, expected)
    final, stage, _ = _stage_path(allocation, backup_relative)
    sidecars_absent = {suffix for suffix, path in _sidecar_paths(stage).items() if not path.exists() and not path.is_symlink()}
    identity = _reserve_private_file(stage)
    try:
        _online_backup_to_reserved_stage(source, stage, identity)
        copied = _inspect_database(stage, allow_wal=False)
        _compare_inspection(copied, expected)
        after = _inspect_database(source, allow_wal=True)
        _compare_inspection(after, expected)
        metadata = _metadata_from_fixture(expected, stage)
        _publish_stage_no_replace(stage, final, identity)
    except Exception as exc:
        try:
            created_sidecars = _capture_created_sidecars(stage, sidecars_absent)
            sidecars_trusted = True
        except RehearsalError:
            created_sidecars = {}
            sidecars_trusted = False
        clean = _cleanup_owned_stage(stage, identity, created_sidecars) and sidecars_trusted
        if isinstance(exc, RehearsalError):
            message = str(exc)
        else:
            message = "synthetic backup operation failed"
        if not clean:
            raise RehearsalError(message + "; cleanup could not prove ownership of all residual operation artifacts, which remain quarantined without a success state") from exc
        raise RehearsalError(message + "; no backup destination was published") from exc
    return {"operation": "backup", "method": "sqlite3.Connection.backup", "source_open_mode": "read-only",
            "integrity_check": copied["integrity_check"], "foreign_key_check": copied["foreign_key_check"],
            "logical_sha256": copied["logical_sha256"], "artifact_bytes": metadata["artifact_bytes"],
            "artifact_sha256": metadata["artifact_sha256"], "backup_metadata": metadata,
            "source_preserved": after["logical_sha256"] == before["logical_sha256"],
            "source_relative": str(source.relative_to(root)), "destination_relative": str(final.relative_to(root))}


def restore_database(backup_relative: str | Path, restored_relative: str | Path,
                     allocation: CampaignAllocation, *, expected_metadata: Mapping[str, Any]) -> dict[str, Any]:
    """Verify trusted detached metadata first, then restore through a private verified stage.

    `expected_metadata` must be obtained through a caller-trusted channel separate from the
    backup bytes. This helper enforces it; it cannot authenticate the caller's authority.
    """
    allocation = _require_allocation(allocation)
    root = allocation.verify()
    expected = _strict_backup_metadata(expected_metadata)
    source = allocation.resolve(backup_relative, exists=True)
    _check_private_db_file(source, allow_wal=False)
    size, digest = _file_sha256(source)
    if size != expected["artifact_bytes"]:
        raise RehearsalError("backup byte length differs from trusted metadata; restore destination untouched")
    if digest != expected["artifact_sha256"]:
        raise RehearsalError("backup SHA256 differs from trusted metadata; restore destination untouched")
    # Validate actual backup content before creating a restore stage.
    inspected_source = _inspect_database(source, allow_wal=False)
    _compare_inspection(inspected_source, expected)
    final, stage, _ = _stage_path(allocation, restored_relative)
    sidecars_absent = {suffix for suffix, path in _sidecar_paths(stage).items() if not path.exists() and not path.is_symlink()}
    identity = _reserve_private_file(stage)
    try:
        _online_backup_to_reserved_stage(source, stage, identity)
        restored = _inspect_database(stage, allow_wal=False)
        _compare_inspection(restored, expected)
        # Recheck the immutable source artifact before publication.
        size_after, digest_after = _file_sha256(source)
        if size_after != expected["artifact_bytes"] or digest_after != expected["artifact_sha256"]:
            raise RehearsalError("backup source changed during restore; final destination not published")
        _publish_stage_no_replace(stage, final, identity)
    except Exception as exc:
        try:
            created_sidecars = _capture_created_sidecars(stage, sidecars_absent)
            sidecars_trusted = True
        except RehearsalError:
            created_sidecars = {}
            sidecars_trusted = False
        clean = _cleanup_owned_stage(stage, identity, created_sidecars) and sidecars_trusted
        message = str(exc) if isinstance(exc, RehearsalError) else "synthetic restore operation failed"
        if not clean:
            raise RehearsalError(message + "; cleanup could not prove ownership of all residual operation artifacts, which remain quarantined without a success state") from exc
        raise RehearsalError(message + "; no restore destination was published") from exc
    return {"operation": "restore", "method": "sqlite3.Connection.backup", "integrity_check": restored["integrity_check"],
            "foreign_key_check": restored["foreign_key_check"], "logical_sha256": restored["logical_sha256"],
            "logical_inventory": restored["logical_inventory"], "artifact_bytes": final.stat().st_size,
            "artifact_sha256": hashlib.sha256(final.read_bytes()).hexdigest(),
            "destination_relative": str(final.relative_to(root)), "source_preserved": source.exists()}


def create_supported_fixture(allocation: CampaignAllocation, relative: str = "fixture/source.sqlite3") -> tuple[Path, sqlite3.Connection]:
    """Create related, constrained synthetic records in a private WAL fixture."""
    allocation = _require_allocation(allocation)
    rel = _normalized_relative(relative)
    if len(rel.parts) > 1:
        allocation.mkdir(PurePosixPath(*rel.parts[:-1]))
    path = allocation.resolve(rel, exists=False)
    _reserve_private_file(path)
    connection = sqlite3.connect(path, timeout=5.0)
    try:
        connection.execute("PRAGMA foreign_keys=ON")
        if connection.execute("PRAGMA journal_mode=WAL").fetchone()[0].lower() != "wal":
            raise RehearsalError("synthetic source fixture failed to enter WAL mode")
        for statement in _FIXTURE_DDL:
            connection.execute(statement)
        connection.execute(f"PRAGMA application_id={FIXTURE_APPLICATION_ID}")
        connection.execute(f"PRAGMA user_version={FIXTURE_SCHEMA_VERSION}")
        connection.executemany("INSERT INTO synthetic_parent VALUES (?,?,?)", [
            (1, "fixture-farm-a", "2030-01-01T00:00:00Z"),
            (2, "fixture-farm-b", "2030-01-02T00:00:00Z"),
        ])
        connection.executemany("INSERT INTO synthetic_child VALUES (?,?,?,?)", [
            (101, 1, "fixture-child-a", "sample-alpha"),
            (102, 1, "fixture-child-b", "sample-beta"),
            (201, 2, "fixture-child-c", "sample-gamma"),
        ])
        connection.executemany("INSERT INTO synthetic_session_history VALUES (?,?,?,?,?)", [
            ("sess-fixture-active", "synthetic-principal-a", "active", "2030-01-03T00:00:00Z", None),
            ("sess-fixture-revoked", "synthetic-principal-b", "revoked", "2030-01-03T01:00:00Z", "2030-01-04T00:00:00Z"),
        ])
        connection.executemany("INSERT INTO synthetic_audit_history VALUES (?,?,?,?,?)", [
            (1, 101, "audit-fixture-001", "created", "2030-01-03T00:01:00Z"),
            (2, 102, "audit-fixture-002", "updated", "2030-01-03T00:02:00Z"),
            (3, 201, "audit-fixture-003", "revoked", "2030-01-04T00:01:00Z"),
        ])
        connection.commit()
        return path, connection
    except Exception:
        connection.close()
        raise
