#!/usr/bin/env python3
"""Bounded content inspection and separately expected-identity release-candidate verification.

The content-only operation never qualifies a release. The release verifier requires a
separate trusted expected-identity object; a self-declared manifest cannot establish it.
No mode of this utility grants owner release, deployment, merge, or production authority.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from pathlib import Path, PurePosixPath
from typing import Any, Mapping


class ArtifactVerificationError(ValueError):
    """Manifest, trusted identity, namespace, resource bound, or file validation failed."""

_CONTENT_SCHEMA_KEYS = {"schema_version", "files"}
_CONTENT_ROW_KEYS = {"path", "bytes", "sha256"}
_EXPECTED_KEYS = {"schema_version", "release_id", "release_version", "repository", "executable",
                  "contract_sha256", "registry_sha256", "required_artifacts", "required_qualification_evidence"}
_RELEASE_MANIFEST_KEYS = {"schema_version", "release_id", "release_version", "repository", "executable",
                          "contract_sha256", "registry_sha256", "artifacts", "qualification_evidence"}
_ARTIFACT_ROW_KEYS = {"path", "bytes", "sha256", "mode", "type"}
_EVIDENCE_ROW_KEYS = {"evidence_id", "path", "bytes", "sha256", "mode", "type", "classification"}
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_HEX40 = re.compile(r"^[0-9a-f]{40}$")
_RELEASE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
_VERSION = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-[A-Za-z0-9.-]+)?$")
_MAX_MANIFEST_BYTES = 4 * 1024 * 1024


def _pairs_no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ArtifactVerificationError("duplicate JSON object key")
        result[key] = value
    return result


def _load_json(path: Path) -> Any:
    if path.stat().st_size > _MAX_MANIFEST_BYTES:
        raise ArtifactVerificationError("manifest exceeds the 4 MiB parser bound")
    try:
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_pairs_no_duplicates,
                          parse_constant=lambda value: (_ for _ in ()).throw(ArtifactVerificationError("non-finite JSON number")))
    except ArtifactVerificationError:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ArtifactVerificationError("manifest is not readable strict JSON") from exc


def _safe_relative(value: Any) -> str:
    if not isinstance(value, str) or not value or "\\" in value or "\x00" in value:
        raise ArtifactVerificationError("manifest paths must be non-empty POSIX relative paths")
    path = PurePosixPath(value)
    if path.is_absolute() or path.as_posix() != value or any(part in {"", ".", ".."} for part in path.parts):
        raise ArtifactVerificationError("absolute, noncanonical, and traversal paths are not permitted")
    return value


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


def _root_and_manifest(root: str | Path, manifest_relative: str, max_files: int) -> tuple[Path, str, Path]:
    root_path = Path(root)
    if root_path.is_symlink() or not root_path.is_dir():
        raise ArtifactVerificationError("artifact root must be an existing non-symlink directory")
    root_path = root_path.resolve(strict=True)
    manifest_name = _safe_relative(manifest_relative)
    manifest_path = root_path.joinpath(*PurePosixPath(manifest_name).parts)
    cursor = root_path
    for part in PurePosixPath(manifest_name).parts[:-1]:
        cursor = cursor / part
        if cursor.is_symlink() or not cursor.is_dir():
            raise ArtifactVerificationError("manifest parent directories must be real directories")
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise ArtifactVerificationError("manifest must be a regular non-symlink file")
    if type(max_files) is not int or max_files < 1:
        raise ArtifactVerificationError("file-count bound must be a positive strict integer")
    return root_path, manifest_name, manifest_path


def _hash_and_validate_record(root: Path, record: Mapping[str, Any], *, strict_mode: bool,
                              max_total_bytes: int, tally: list[int]) -> None:
    name = _safe_relative(record["path"])
    target = root.joinpath(*PurePosixPath(name).parts)
    cursor = root
    for part in PurePosixPath(name).parts:
        cursor = cursor / part
        try:
            st = cursor.lstat()
        except OSError as exc:
            raise ArtifactVerificationError("required artifact path is absent or inaccessible") from exc
        if stat.S_ISLNK(st.st_mode):
            raise ArtifactVerificationError("symlinks are not permitted in the artifact tree")
    st = target.lstat()
    if not stat.S_ISREG(st.st_mode):
        raise ArtifactVerificationError("artifact members must be regular files")
    if strict_mode:
        if record["type"] != "regular-file" or record["mode"] not in {"0644", "0755"}:
            raise ArtifactVerificationError("unsupported artifact type or mode")
        if f"{stat.S_IMODE(st.st_mode):04o}" != record["mode"]:
            raise ArtifactVerificationError("artifact mode differs from trusted expected identity")
    if type(record["bytes"]) is not int or record["bytes"] < 0:
        raise ArtifactVerificationError("file byte length requires a non-negative strict integer")
    if not isinstance(record["sha256"], str) or not _HEX64.fullmatch(record["sha256"]):
        raise ArtifactVerificationError("file sha256 must be lowercase hexadecimal")
    digest = hashlib.sha256()
    size = 0
    try:
        with target.open("rb") as stream:
            while True:
                block = stream.read(1024 * 1024)
                if not block:
                    break
                size += len(block)
                tally[0] += len(block)
                if tally[0] > max_total_bytes:
                    raise ArtifactVerificationError("actual artifact byte bound exceeded")
                digest.update(block)
    except OSError as exc:
        raise ArtifactVerificationError("artifact file could not be read") from exc
    if size != record["bytes"] or digest.hexdigest() != record["sha256"]:
        raise ArtifactVerificationError("artifact file size or digest mismatch")


def inspect_release_content(root: str | Path, manifest_relative: str = "release-manifest.json", *,
                            max_files: int = 10_000, max_total_bytes: int = 512 * 1024 * 1024) -> dict[str, Any]:
    """Inspect only internally declared bounded content; explicitly not a release verifier."""
    if type(max_total_bytes) is not int or max_total_bytes < 0:
        raise ArtifactVerificationError("byte bound must be a non-negative strict integer")
    root_path, manifest_name, manifest_path = _root_and_manifest(root, manifest_relative, max_files)
    manifest = _load_json(manifest_path)
    if (not isinstance(manifest, dict) or set(manifest) != _CONTENT_SCHEMA_KEYS
            or type(manifest.get("schema_version")) is not int or manifest["schema_version"] != 1):
        raise ArtifactVerificationError("unsupported or malformed content-only manifest schema")
    rows = manifest["files"]
    if not isinstance(rows, list) or len(rows) > max_files:
        raise ArtifactVerificationError("manifest file list is malformed or exceeds the file-count bound")
    declared: dict[str, dict[str, Any]] = {}
    declared_total = 0
    for row in rows:
        if not isinstance(row, dict) or set(row) != _CONTENT_ROW_KEYS:
            raise ArtifactVerificationError("content rows must contain only path, bytes, and sha256")
        name = _safe_relative(row["path"])
        if name == manifest_name or name in declared:
            raise ArtifactVerificationError("duplicate or self-referential content path")
        if type(row["bytes"]) is not int or row["bytes"] < 0:
            raise ArtifactVerificationError("file byte length requires a non-negative strict integer")
        if not isinstance(row["sha256"], str) or not _HEX64.fullmatch(row["sha256"]):
            raise ArtifactVerificationError("file sha256 must be lowercase hexadecimal")
        declared_total += row["bytes"]
        if declared_total > max_total_bytes:
            raise ArtifactVerificationError("declared artifact byte bound exceeded")
        declared[name] = row
    actual = _walk_regular_files(root_path, max_files=max_files + 1) - {manifest_name}
    if set(declared) != actual:
        raise ArtifactVerificationError("manifest membership does not exactly match content files")
    tally = [0]
    for row in declared.values():
        _hash_and_validate_record(root_path, row, strict_mode=False, max_total_bytes=max_total_bytes, tally=tally)
    return {"state": "PASS", "classification": "CONTENT_ONLY_NOT_RELEASE_QUALIFICATION",
            "verified_files": len(declared), "verified_bytes": tally[0], "manifest": manifest_name,
            "read_only": True, "network_access": False, "release_qualified": False,
            "release_authorized": False}


def verify_release_artifact(root: str | Path, manifest_relative: str = "release-manifest.json", *,
                            max_files: int = 10_000, max_total_bytes: int = 512 * 1024 * 1024) -> dict[str, Any]:
    """Backward-compatible alias for content-only inspection; never release qualification."""
    return inspect_release_content(root, manifest_relative, max_files=max_files, max_total_bytes=max_total_bytes)


def _validate_expected_identity(value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping) or set(value) != _EXPECTED_KEYS:
        raise ArtifactVerificationError("separate trusted expected release identity is mandatory and complete")
    if type(value["schema_version"]) is not int or value["schema_version"] != 2:
        raise ArtifactVerificationError("unsupported expected release identity schema")
    if not isinstance(value["release_id"], str) or not _RELEASE_ID.fullmatch(value["release_id"]):
        raise ArtifactVerificationError("trusted release identifier is malformed")
    if not isinstance(value["release_version"], str) or not _VERSION.fullmatch(value["release_version"]):
        raise ArtifactVerificationError("trusted release version is malformed")
    repo = value["repository"]
    if (not isinstance(repo, Mapping) or set(repo) != {"name", "id"}
            or not isinstance(repo["name"], str) or not repo["name"].strip()
            or type(repo["id"]) is not int or repo["id"] <= 0):
        raise ArtifactVerificationError("trusted repository identity is incomplete")
    executable = value["executable"]
    if (not isinstance(executable, Mapping) or set(executable) != {"commit", "tree"}
            or not isinstance(executable["commit"], str) or not _HEX40.fullmatch(executable["commit"])
            or not isinstance(executable["tree"], str) or not _HEX40.fullmatch(executable["tree"])):
        raise ArtifactVerificationError("trusted executable commit/tree identity is malformed")
    for key in ("contract_sha256", "registry_sha256"):
        if not isinstance(value[key], str) or not _HEX64.fullmatch(value[key]):
            raise ArtifactVerificationError(f"trusted {key} must be lowercase SHA256")
    artifacts = _validate_artifact_rows(value["required_artifacts"], evidence=False)
    evidence = _validate_artifact_rows(value["required_qualification_evidence"], evidence=True)
    artifact_digests = {row["sha256"] for row in artifacts}
    if value["contract_sha256"] not in artifact_digests or value["registry_sha256"] not in artifact_digests:
        raise ArtifactVerificationError("trusted contract/registry digests must bind listed required artifacts")
    if not artifacts:
        raise ArtifactVerificationError("trusted expected release identity requires artifacts")
    if not evidence:
        raise ArtifactVerificationError("trusted expected release identity requires qualification evidence")
    if set(r["path"] for r in artifacts) & set(r["path"] for r in evidence):
        raise ArtifactVerificationError("artifact and qualification-evidence paths must be disjoint")
    if len({r["path"] for r in artifacts}) != len(artifacts) or len({r["path"] for r in evidence}) != len(evidence):
        raise ArtifactVerificationError("duplicate expected artifact or qualification-evidence record")
    if len({r["evidence_id"] for r in evidence}) != len(evidence):
        raise ArtifactVerificationError("duplicate trusted qualification evidence id")
    return {"schema_version": 2, "release_id": value["release_id"],
            "release_version": value["release_version"], "repository": dict(repo),
            "executable": dict(executable), "contract_sha256": value["contract_sha256"],
            "registry_sha256": value["registry_sha256"], "required_artifacts": artifacts,
            "required_qualification_evidence": evidence}


def _validate_artifact_rows(value: Any, *, evidence: bool) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise ArtifactVerificationError("expected artifact/evidence set must be a list")
    rows: list[dict[str, Any]] = []
    required = _EVIDENCE_ROW_KEYS if evidence else _ARTIFACT_ROW_KEYS
    for row in value:
        if not isinstance(row, Mapping) or set(row) != required:
            raise ArtifactVerificationError("artifact/evidence record has missing or unexpected fields")
        name = _safe_relative(row["path"])
        if type(row["bytes"]) is not int or row["bytes"] < 0:
            raise ArtifactVerificationError("expected byte length requires a non-negative strict integer")
        if not isinstance(row["sha256"], str) or not _HEX64.fullmatch(row["sha256"]):
            raise ArtifactVerificationError("expected SHA256 is malformed")
        if (not isinstance(row["mode"], str) or row["mode"] not in {"0644", "0755"}
                or not isinstance(row["type"], str) or row["type"] != "regular-file"):
            raise ArtifactVerificationError("expected artifact mode/type is unsupported")
        normalized = {"path": name, "bytes": row["bytes"], "sha256": row["sha256"],
                      "mode": row["mode"], "type": row["type"]}
        if evidence:
            if not isinstance(row["evidence_id"], str) or not _RELEASE_ID.fullmatch(row["evidence_id"]):
                raise ArtifactVerificationError("qualification evidence id is malformed")
            if not isinstance(row["classification"], str) or not row["classification"].strip():
                raise ArtifactVerificationError("qualification evidence classification is required")
            normalized.update({"evidence_id": row["evidence_id"], "classification": row["classification"]})
        rows.append(normalized)
    return rows


def verify_release_candidate(root: str | Path, *, trusted_expected_identity: Mapping[str, Any],
                             manifest_relative: str = "release-manifest.json", max_files: int = 10_000,
                             max_total_bytes: int = 512 * 1024 * 1024) -> dict[str, Any]:
    """Verify manifest against separate trusted expected identity plus bounded file content.

    The caller must obtain `trusted_expected_identity` through a control channel independent
    of the untrusted package and manifest. This function verifies identity; it never authorizes
    owner release, production deployment, a release tag, or integration.
    """
    expected = _validate_expected_identity(trusted_expected_identity)
    if type(max_total_bytes) is not int or max_total_bytes < 0:
        raise ArtifactVerificationError("byte bound must be a non-negative strict integer")
    root_path, manifest_name, manifest_path = _root_and_manifest(root, manifest_relative, max_files)
    manifest = _load_json(manifest_path)
    if not isinstance(manifest, dict) or set(manifest) != _RELEASE_MANIFEST_KEYS:
        raise ArtifactVerificationError("release manifest schema has missing or unexpected fields")
    if type(manifest["schema_version"]) is not int or manifest["schema_version"] != 2:
        raise ArtifactVerificationError("release manifest schema_version must be strict integer 2")
    for key in ("release_id", "release_version"):
        if manifest[key] != expected[key]:
            raise ArtifactVerificationError(f"manifest {key} differs from trusted expected identity")
    repo = manifest["repository"]
    if (not isinstance(repo, dict) or set(repo) != {"name", "id"}
            or not isinstance(repo["name"], str) or type(repo["id"]) is not int
            or repo != expected["repository"]):
        raise ArtifactVerificationError("manifest repository identity differs from trusted expectation")
    executable = manifest["executable"]
    if (not isinstance(executable, dict) or set(executable) != {"commit", "tree"}
            or not isinstance(executable["commit"], str) or not _HEX40.fullmatch(executable["commit"])
            or not isinstance(executable["tree"], str) or not _HEX40.fullmatch(executable["tree"])
            or executable != expected["executable"]):
        raise ArtifactVerificationError("manifest executable commit/tree differs from trusted expectation")
    for key in ("contract_sha256", "registry_sha256"):
        if manifest[key] != expected[key]:
            raise ArtifactVerificationError(f"manifest {key} differs from trusted expected identity")
    artifacts = _validate_artifact_rows(manifest["artifacts"], evidence=False)
    evidence = _validate_artifact_rows(manifest["qualification_evidence"], evidence=True)
    if artifacts != expected["required_artifacts"]:
        raise ArtifactVerificationError("manifest artifact set is missing, reduced, expanded, or differs from trusted identities")
    if evidence != expected["required_qualification_evidence"]:
        raise ArtifactVerificationError("manifest qualification evidence differs from trusted expected identities")
    all_rows = artifacts + evidence
    if not all_rows or len(all_rows) > max_files:
        raise ArtifactVerificationError("trusted required file set is empty or exceeds file-count bound")
    if len({r["path"] for r in all_rows}) != len(all_rows) or manifest_name in {r["path"] for r in all_rows}:
        raise ArtifactVerificationError("duplicate/self-referential release file record")
    declared_size = sum(row["bytes"] for row in all_rows)
    if declared_size > max_total_bytes:
        raise ArtifactVerificationError("declared release file set exceeds byte bound")
    actual = _walk_regular_files(root_path, max_files=max_files + 1) - {manifest_name}
    if actual != {r["path"] for r in all_rows}:
        raise ArtifactVerificationError("actual release files do not exactly match trusted required artifact and evidence sets")
    tally = [0]
    for row in all_rows:
        _hash_and_validate_record(root_path, row, strict_mode=True, max_total_bytes=max_total_bytes, tally=tally)
    evidence_classes = {row["classification"] for row in evidence}
    qualifying_evidence_present = bool(evidence) and all(
        classification in {"INDEPENDENT_ACCEPTANCE", "OWNER_RELEASE_ACCEPTANCE", "APPROVED_RUNTIME_QUALIFICATION"}
        for classification in evidence_classes
    )
    # Evidence file integrity alone is never sufficient to issue authority. The verifier
    # reports whether recognized evidence identities are present, but release authority
    # remains outside this utility and this CP03 candidate never emits authorization=true.
    return {"state": "PASS", "classification": "TRUSTED_EXPECTED_IDENTITY_AND_CONTENT_VERIFIED",
            "release_id": expected["release_id"], "release_version": expected["release_version"],
            "verified_artifacts": len(artifacts), "verified_qualification_evidence": len(evidence),
            "verified_bytes": tally[0], "qualification_evidence_classified_as_acceptance": qualifying_evidence_present,
            "release_qualified": False, "release_authorized": False, "deployment_authorized": False,
            "merge_authorized": False, "read_only": True, "network_access": False,
            "note": "identity and bytes verified against separate expected input; no owner/release/deployment decision is made"}
