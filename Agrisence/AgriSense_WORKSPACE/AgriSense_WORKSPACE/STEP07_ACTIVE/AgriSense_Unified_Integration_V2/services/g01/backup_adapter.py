"""G01-managed backup adapter (GC_G01_STORAGE_ADAPTER_APPROVAL_01).

The imported P5 backup primitive admits only a source that lives directly under the
OS temp root with an approved prefix, and identifies a small set of source families.
The G01 authority is neither, and neither the P5 guard nor the P5 schema labelling
may be relaxed for it. This adapter therefore implements **only** the G01 side of
the same invariants, using SQLite Online Backup:

* a consistent snapshot that includes committed WAL content;
* a manifest carrying byte counts and SHA-256 of the artifact and of the logical
  state it came from;
* verified isolated restore into a fresh private allocation;
* refusal of wrong identity, corrupt artifacts and incompatible schema versions;
* restored authority is never activated.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import time
from pathlib import Path


class BackupRefused(RuntimeError):
    """A backup or restore subject was refused."""


class RestoredAuthorityActivationRefused(BackupRefused):
    """A restore never activates authority."""


def _sha256_file(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _logical_digest(path: Path) -> str:
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as connection:
        connection.row_factory = sqlite3.Row
        names = [r[0] for r in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        payload = {name: [dict(row) for row in
                          connection.execute(f'SELECT * FROM "{name}"')]
                   for name in names}
        version = connection.execute("PRAGMA user_version").fetchone()[0]
    return hashlib.sha256(json.dumps({"version": version, "tables": payload},
                                     sort_keys=True, default=str).encode()).hexdigest()


def _private_dir(prefix: str) -> Path:
    root = Path(tempfile.mkdtemp(prefix=prefix))
    os.chmod(root, 0o700)
    return root


def _assert_owned_source(path: Path) -> Path:
    path = Path(path)
    if path.is_symlink():
        raise BackupRefused("a symlinked backup source is refused")
    if not path.is_file():
        raise BackupRefused(f"backup source is not a file: {path}")
    if path.resolve() != path:
        raise BackupRefused("backup source path is not canonical")
    return path


def backup_authority(source: str | Path, *, root: str | Path | None = None) -> dict:
    """WAL-consistent snapshot of the G01 authority with a verified manifest."""
    source = _assert_owned_source(Path(source))
    backup_root = Path(root) if root is not None else _private_dir("g01-authority-backup-")
    backup_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    artifact = backup_root / "authority.sqlite3"
    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    try:
        out = sqlite3.connect(artifact)
        try:
            src.backup(out)
        finally:
            out.close()
    finally:
        src.close()
    with sqlite3.connect(artifact) as connection:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        foreign_keys = connection.execute("PRAGMA foreign_key_check").fetchall()
        version = connection.execute("PRAGMA user_version").fetchone()[0]
    if integrity != "ok":
        raise BackupRefused(f"snapshot failed integrity: {integrity}")
    manifest = {
        "schema": "g01-authority-backup-manifest-v1",
        "family": "g01-authority",
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source": {"path": str(source), "sha256": _sha256_file(source),
                   "logical_digest": _logical_digest(source)},
        "artifact": {"name": artifact.name, "bytes": artifact.stat().st_size,
                     "sha256": _sha256_file(artifact),
                     "logical_digest": _logical_digest(artifact),
                     "user_version": version,
                     "integrity": integrity,
                     "foreign_keys_clean": not foreign_keys},
    }
    if manifest["source"]["logical_digest"] != manifest["artifact"]["logical_digest"]:
        raise BackupRefused("snapshot logical state differs from its source")
    manifest_path = backup_root / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=1, sort_keys=True))
    return {"backup_root": str(backup_root), "artifact": str(artifact),
            "manifest": manifest,
            "manifest_sha256": _sha256_file(manifest_path),
            "artifact_sha256": manifest["artifact"]["sha256"],
            "artifact_bytes": manifest["artifact"]["bytes"],
            "integrity": integrity, "foreign_keys_clean": not foreign_keys,
            "status": "HOST_TESTED"}


def restore_authority_isolated(backup_root: str | Path, *,
                               expected_manifest_sha256: str | None = None,
                               max_schema_version: int | None = None) -> dict:
    """Verify and restore a snapshot into a fresh private allocation."""
    from services.g01.identity import SCHEMA_VERSION
    backup_root = Path(backup_root)
    if backup_root.is_symlink():
        raise BackupRefused("a symlinked backup root is refused")
    manifest_path = backup_root / "manifest.json"
    if not manifest_path.is_file():
        raise BackupRefused("no manifest in the backup root")
    manifest_sha = _sha256_file(manifest_path)
    if expected_manifest_sha256 is not None and manifest_sha != expected_manifest_sha256:
        raise BackupRefused("backup identity does not match the expected manifest")
    manifest = json.loads(manifest_path.read_text())
    if manifest.get("schema") != "g01-authority-backup-manifest-v1":
        raise BackupRefused("unsupported backup manifest schema")
    artifact = backup_root / manifest["artifact"]["name"]
    if not artifact.is_file():
        raise BackupRefused("the declared artifact is absent")
    if _sha256_file(artifact) != manifest["artifact"]["sha256"]:
        raise BackupRefused("artifact bytes do not match the manifest")
    limit = SCHEMA_VERSION if max_schema_version is None else max_schema_version
    target_root = _private_dir("g01-authority-restore-")
    restored = target_root / "authority.sqlite3"
    shutil.copyfile(artifact, restored)
    os.chmod(restored, 0o600)
    try:
        with sqlite3.connect(restored) as connection:
            integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
            foreign_keys = connection.execute("PRAGMA foreign_key_check").fetchall()
            version = connection.execute("PRAGMA user_version").fetchone()[0]
        if integrity != "ok":
            raise BackupRefused(f"restored artifact failed integrity: {integrity}")
        if version > limit:
            raise BackupRefused(
                f"restored schema version {version} is newer than supported {limit}")
        digest = _logical_digest(restored)
        if digest != manifest["artifact"]["logical_digest"]:
            raise BackupRefused("restored logical state does not match the manifest")
    except Exception:
        shutil.rmtree(target_root, ignore_errors=True)
        raise
    return {"restored_db_path": str(restored), "restored_root": str(target_root),
            "manifest_sha256": manifest_sha,
            "artifact_sha256": manifest["artifact"]["sha256"],
            "integrity_ok": True, "foreign_keys_clean": not foreign_keys,
            "schema_version": version, "logical_digest": digest,
            "authority_activated": False,
            "activation_state": "NOT_ACTIVATED",
            "status": "HOST_TESTED"}


def activate_restored_authority(*_args, **_kwargs):
    """Always refuse. A restore is evidence, never an authority promotion."""
    raise RestoredAuthorityActivationRefused(
        "G01_AUTHORITY_ACTIVATION_NOT_AUTHORIZED: a restored authority is never "
        "activated by the restore path")
