#!/usr/bin/env python3
"""Read-only, bounded verifier for an explicitly supplied release-artifact directory."""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from pathlib import Path, PurePosixPath
from typing import Any


class ArtifactVerificationError(ValueError):
    """Manifest, namespace, resource-bound, or file identity validation failed."""


def _safe_relative(value: Any) -> str:
    if not isinstance(value, str) or not value or "\\" in value or "\x00" in value:
        raise ArtifactVerificationError("manifest paths must be non-empty POSIX relative paths")
    path = PurePosixPath(value)
    if path.is_absolute() or path.as_posix() != value or any(part in {"", ".", ".."} for part in path.parts):
        raise ArtifactVerificationError("absolute and traversal paths are not permitted")
    return path.as_posix()


def _walk_regular_files(root: Path, *, max_files: int) -> set[str]:
    found: set[str] = set()
    stack = [root]
    while stack:
        directory = stack.pop()
        try:
            entries = sorted(os.scandir(directory), key=lambda item: item.name)
        except OSError as exc:
            raise ArtifactVerificationError("artifact directory could not be enumerated") from exc
        for entry in entries:
            try:
                if entry.is_symlink():
                    raise ArtifactVerificationError("symlinks are not permitted in the artifact tree")
                if entry.is_dir(follow_symlinks=False):
                    stack.append(Path(entry.path))
                elif entry.is_file(follow_symlinks=False):
                    relative = Path(entry.path).relative_to(root).as_posix()
                    found.add(relative)
                    if len(found) > max_files:
                        raise ArtifactVerificationError("artifact file-count bound exceeded")
                else:
                    raise ArtifactVerificationError("non-regular artifact entries are not permitted")
            except OSError as exc:
                raise ArtifactVerificationError("artifact entry could not be inspected") from exc
    return found


def verify_release_artifact(root: str | Path, manifest_relative: str = "release-manifest.json", *,
                            max_files: int = 10_000, max_total_bytes: int = 512 * 1024 * 1024) -> dict[str, Any]:
    """Verify exact membership and SHA-256/size for a bounded directory; writes nothing."""
    root_path = Path(root)
    if root_path.is_symlink() or not root_path.is_dir():
        raise ArtifactVerificationError("artifact root must be an existing non-symlink directory")
    root_path = root_path.resolve(strict=True)
    if type(max_files) is not int or max_files < 1 or type(max_total_bytes) is not int or max_total_bytes < 0:
        raise ArtifactVerificationError("verification bounds must be non-negative integers")
    manifest_name = _safe_relative(manifest_relative)
    manifest_path = root_path.joinpath(*PurePosixPath(manifest_name).parts)
    cursor = root_path
    for part in PurePosixPath(manifest_name).parts[:-1]:
        cursor = cursor / part
        if cursor.is_symlink() or not cursor.is_dir():
            raise ArtifactVerificationError("manifest parent directories must be real directories")
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise ArtifactVerificationError("manifest must be a regular non-symlink file")
    if manifest_path.stat().st_size > 4 * 1024 * 1024:
        raise ArtifactVerificationError("manifest exceeds the 4 MiB parser bound")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ArtifactVerificationError("manifest is not readable valid JSON") from exc
    if not isinstance(manifest, dict) or set(manifest) != {"schema_version", "files"} or manifest.get("schema_version") != 1:
        raise ArtifactVerificationError("unsupported or malformed release manifest schema")
    rows = manifest.get("files")
    if not isinstance(rows, list) or len(rows) > max_files:
        raise ArtifactVerificationError("manifest file list is malformed or exceeds the file-count bound")
    declared: dict[str, dict[str, Any]] = {}
    total = 0
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"path", "bytes", "sha256"}:
            raise ArtifactVerificationError("each file record must contain only path, bytes, and sha256")
        name = _safe_relative(row["path"])
        if name == manifest_name or name in declared:
            raise ArtifactVerificationError("manifest path is duplicated or self-referential")
        if type(row["bytes"]) is not int or row["bytes"] < 0:
            raise ArtifactVerificationError("file byte length must be a non-negative integer")
        if not isinstance(row["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", row["sha256"]):
            raise ArtifactVerificationError("file sha256 must be lowercase hexadecimal")
        total += row["bytes"]
        if total > max_total_bytes:
            raise ArtifactVerificationError("declared artifact byte bound exceeded")
        declared[name] = row
    actual = _walk_regular_files(root_path, max_files=max_files + 1) - {manifest_name}
    if set(declared) != actual:
        raise ArtifactVerificationError("manifest membership does not exactly match artifact files")
    verified_bytes = 0
    for name, row in declared.items():
        target = root_path.joinpath(*PurePosixPath(name).parts)
        cursor = root_path
        for part in PurePosixPath(name).parts:
            cursor = cursor / part
            mode = cursor.lstat().st_mode
            if stat.S_ISLNK(mode):
                raise ArtifactVerificationError("symlinks are not permitted in the artifact tree")
        if not stat.S_ISREG(target.lstat().st_mode):
            raise ArtifactVerificationError("artifact members must be regular files")
        digest = hashlib.sha256()
        size = 0
        with target.open("rb") as stream:
            while True:
                block = stream.read(1024 * 1024)
                if not block:
                    break
                size += len(block)
                verified_bytes += len(block)
                if verified_bytes > max_total_bytes:
                    raise ArtifactVerificationError("actual artifact byte bound exceeded")
                digest.update(block)
        if size != row["bytes"] or digest.hexdigest() != row["sha256"]:
            raise ArtifactVerificationError("artifact file size or digest mismatch")
    return {"state": "PASS", "verified_files": len(declared), "verified_bytes": verified_bytes,
            "manifest": manifest_name, "read_only": True, "network_access": False}
