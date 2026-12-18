"""Coordinated allocation-level backup and isolated restore (GC-S10 §5).

A collection of unrelated per-database backups is not a coordinated backup. The
S09 authority adapter proved the invariants on the authority domain alone; this
module consumes it together with the application and device domains so one
operation covers **every** participating authoritative database of one allocation,
each in its own version domain, behind one maintenance boundary.

Boundaries enforced here
------------------------
* One coordinated boundary: an exclusive maintenance lease plus a quiescence
  check on every participating database. A held write lock is a refusal, because
  a snapshot of a database another process is writing is not a recovery reference.
* One artifact manifest with exact domain membership and identities: relative
  path, logical domain, byte count, SHA-256, ordered logical digest, schema
  version and the exact table set of every member.
* Restore requires the trusted expected manifest identity; self-validation against
  bytes that were just read proves nothing.
* Restore never touches the live allocation, never writes an allocation provenance
  marker, and never activates authority: a restored allocation cannot become live
  by pointing ``AGRISENCE_G01_DB`` at one of its files.
* Failed or partial restores are cleaned up entirely, so a partial allocation can
  never be mistaken for a restored one.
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

from services.g01 import storage_adoption as _storage
from services.g01.backup_adapter import (BackupRefused, _sha256_file, _user_tables,
                                         assert_foreign_keys_clean,
                                         assert_supported_family)

ALLOCATION_MANIFEST_SCHEMA = "g01-allocation-backup-manifest-v1"
MANIFEST_NAME = "allocation-manifest.json"


class AllocationBackupRefused(BackupRefused):
    """A coordinated backup or restore was refused."""


class RestoredAllocationActivationRefused(AllocationBackupRefused):
    """A restored allocation never becomes authoritative."""


def _application_version_limit() -> int | None:
    from scripts.parallel.p5_storage_auth import cp03_migration as migration

    for attribute in ("TARGET_VERSION", "SCHEMA_TARGET_VERSION", "CURRENT_VERSION"):
        value = getattr(migration, attribute, None)
        if isinstance(value, int):
            return value
    return None


def _private_dir(prefix: str) -> Path:
    root = Path(tempfile.mkdtemp(prefix=prefix)).resolve()
    os.chmod(root, 0o700)
    return root


def _domain_artifact_name(relative: str) -> str:
    return relative.replace("/", "__")


def _normalize_artifact(path: Path) -> None:
    """Make a snapshot a single self-contained file.

    ``Connection.backup`` copies the source's journal mode, so a WAL source yields
    a WAL artifact that grows ``-wal``/``-shm`` sidecars as soon as anyone reads it.
    A backup member must be one verifiable file, so the artifact is checkpointed and
    returned to rollback-journal mode before it is hashed into the manifest.
    """
    connection = sqlite3.connect(str(path))
    try:
        connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        connection.execute("PRAGMA journal_mode=DELETE")
    finally:
        connection.close()
    for suffix in ("-wal", "-shm"):
        sidecar = Path(str(path) + suffix)
        if sidecar.exists():
            sidecar.unlink()


def _artifact_digest(path: Path, representation: str) -> str:
    """The logical digest of an artifact in a DECLARED representation."""
    from services.g01.backup_adapter import digest_for_path
    return digest_for_path(path, representation)


def _manifest_representation(manifest: dict, backup_root: Path) -> tuple[str, str]:
    """Resolve which representation a manifest's digests were written with.

    GC-S13 §4(A): the allocation manifest schema stayed ``v1`` while the logical digest
    representation changed underneath it, so the manifest cannot be trusted to mean the
    current algorithm. New manifests DECLARE their representation; a historical manifest
    that declares nothing is resolved by trying the known historical representations
    against the artifacts, and the resolution is reported instead of being assumed.

    Unknown or self-contradictory declarations fail closed.
    """
    from services.g01.backup_adapter import (
        CANONICAL_REPRESENTATION, HISTORICAL_REPRESENTATIONS, UnknownRepresentation)

    declared = manifest.get("digest_representation")
    known = (CANONICAL_REPRESENTATION, *HISTORICAL_REPRESENTATIONS)
    if declared is not None:
        if declared not in known:
            raise AllocationBackupRefused(
                f"the manifest declares an unknown digest representation {declared!r}")
        for relative, meta in (manifest.get("domains") or {}).items():
            try:
                actual = _artifact_digest(backup_root / meta["artifact"], declared)
            except UnknownRepresentation as exc:  # pragma: no cover - guarded above
                raise AllocationBackupRefused(str(exc)) from exc
            if actual != meta["logical_digest"]:
                raise AllocationBackupRefused(
                    f"artifact {relative} does not match its declared representation "
                    f"{declared!r}")
        return declared, "declared"
    # a historical manifest: resolve, never assume
    candidates = []
    for representation in (*HISTORICAL_REPRESENTATIONS, CANONICAL_REPRESENTATION):
        try:
            if all(_artifact_digest(backup_root / meta["artifact"], representation)
                   == meta["logical_digest"]
                   for meta in (manifest.get("domains") or {}).values()):
                candidates.append(representation)
        except UnknownRepresentation:  # pragma: no cover
            continue
    if not candidates:
        raise AllocationBackupRefused(
            "the manifest declares no representation and its digests match none of the "
            "known representations; refusing an unverifiable backup")
    if len(candidates) > 1:
        return candidates[0], f"ambiguous-but-consistent:{','.join(candidates)}"
    return candidates[0], "resolved-from-artifacts"


def _describe_artifact(path: Path, *, domain: str, relative: str,
                       representation: str | None = None) -> dict:
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as connection:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise AllocationBackupRefused(f"artifact failed integrity: {relative}")
        assert_foreign_keys_clean(connection, label=f"artifact {relative}")
        if domain == "g01-authority":
            assert_supported_family(connection, label=f"artifact {relative}")
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        return {"integrity": integrity, "foreign_keys_clean": True,
                "user_version": version, "tables": sorted(_user_tables(connection)),
                "logical_digest": (_artifact_digest(path, representation)
                                   if representation is not None
                                   else _storage._logical_digest(path)),
                "bytes": path.stat().st_size, "sha256": _sha256_file(path)}


def backup_allocation(root: str | Path, *, destination: str | Path | None = None) -> dict:
    """One coordinated, verified backup of every participating domain."""
    base = Path(os.path.abspath(str(root)))
    _storage.assert_not_blocked(base)
    domains = _storage.allocation_domains(base)
    if not domains:
        raise AllocationBackupRefused("the allocation has no participating domain")
    destination_root = Path(destination) if destination is not None else _private_dir(
        "g01-allocation-backup-")
    destination_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(destination_root, 0o700)
    if any(destination_root.iterdir()):
        raise AllocationBackupRefused("the backup destination is not empty")

    with _storage.maintenance_lease(base, caller="allocation-backup"):
        for relative, domain in domains.items():
            _storage._assert_quiescent(domain["path"])
        members = {}
        for relative, domain in domains.items():
            artifact = destination_root / _domain_artifact_name(relative)
            _storage._online_snapshot(domain["path"], artifact)
            _normalize_artifact(artifact)
            members[relative] = _describe_artifact(artifact, domain=domain["domain"],
                                                   relative=relative)
            members[relative]["artifact"] = artifact.name
            members[relative]["domain"] = domain["domain"]
            live_state = _storage._logical_digest(domain["path"])
            if live_state != members[relative]["logical_digest"]:
                raise AllocationBackupRefused(
                    f"the backup of {relative} is not the live logical state")
            members[relative]["time_domain"] = ("g01-authority"
                                                if domain["domain"] == "g01-authority"
                                                else "p5-imported-domain")

    from services.g01.backup_adapter import CANONICAL_REPRESENTATION
    manifest = {
        "schema": ALLOCATION_MANIFEST_SCHEMA,
        "digest_representation": CANONICAL_REPRESENTATION,
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "allocation": base.name,
        "domain_count": len(members),
        "members": sorted([meta["artifact"] for meta in members.values()]
                          + [MANIFEST_NAME]),
        "domains": members,
    }
    manifest_path = destination_root / MANIFEST_NAME
    manifest_path.write_text(json.dumps(manifest, indent=1, sort_keys=True))
    return {"backup_root": str(destination_root),
            "manifest_path": str(manifest_path),
            "manifest_sha256": _sha256_file(manifest_path),
            "domains": sorted(members),
            "domain_count": len(members),
            "manifest": manifest,
            "status": "HOST_TESTED"}


def _assert_membership(backup_root: Path, manifest: dict) -> None:
    domains = manifest.get("domains") or {}
    declared = set(manifest.get("members") or [])
    expected = {meta["artifact"] for meta in domains.values()} | {MANIFEST_NAME}
    if len(expected) != len(domains) + 1:
        raise AllocationBackupRefused("two domains claim the same artifact")
    if declared != expected:
        raise AllocationBackupRefused("the manifest declares an inconsistent member set")
    if manifest.get("domain_count") != len(domains):
        raise AllocationBackupRefused("the manifest domain count is inconsistent")
    for entry in sorted(backup_root.iterdir()):
        if entry.is_symlink():
            raise AllocationBackupRefused(f"a symlinked member is refused: {entry.name}")
        if not entry.is_file():
            raise AllocationBackupRefused(f"a member is not a regular file: {entry.name}")
        if entry.name not in expected:
            raise AllocationBackupRefused(f"unexpected path in the backup: {entry.name}")
    for relative, meta in domains.items():
        artifact = backup_root / meta["artifact"]
        if artifact.name != _domain_artifact_name(relative):
            raise AllocationBackupRefused(
                f"the artifact declared for {relative} is not its own domain artifact")
        if not artifact.is_file():
            raise AllocationBackupRefused(f"the artifact for {relative} is missing")
        if artifact.stat().st_size != meta["bytes"]:
            raise AllocationBackupRefused(f"the artifact for {relative} changed size")
        if _sha256_file(artifact) != meta["sha256"]:
            raise AllocationBackupRefused(f"the artifact for {relative} is not its bytes")


def restore_allocation_isolated(backup_root: str | Path, *,
                                expected_manifest_sha256: str | None = None,
                                fail_at: str | None = None) -> dict:
    """Restore a coordinated backup into a fresh isolated allocation."""
    if not expected_manifest_sha256:
        raise AllocationBackupRefused(
            "a governed restore requires the trusted expected manifest identity; "
            "self-validation against the artifact's own bytes is not identity")
    backup_root = Path(backup_root)
    if backup_root.is_symlink() or not backup_root.is_dir():
        raise AllocationBackupRefused("the backup root is not a private directory")
    manifest_path = backup_root / MANIFEST_NAME
    if not manifest_path.is_file():
        raise AllocationBackupRefused("no allocation manifest in the backup root")
    actual_manifest_sha = _sha256_file(manifest_path)
    if actual_manifest_sha != expected_manifest_sha256:
        raise AllocationBackupRefused(
            "backup identity does not match the expected manifest")
    manifest = json.loads(manifest_path.read_text())
    if manifest.get("schema") != ALLOCATION_MANIFEST_SCHEMA:
        raise AllocationBackupRefused("unsupported allocation manifest schema")
    _assert_membership(backup_root, manifest)
    representation, provenance = _manifest_representation(manifest, backup_root)

    target = _private_dir("g01-allocation-restore-")
    restored = {}
    try:
        for index, (relative, meta) in enumerate(sorted(manifest["domains"].items())):
            artifact = backup_root / meta["artifact"]
            destination = target / relative
            destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            _storage._restore_snapshot(artifact, destination)
            os.chmod(destination, 0o600)
            observed = _describe_artifact(destination, domain=meta["domain"],
                                          relative=relative,
                                          representation=representation)
            if observed["logical_digest"] != meta["logical_digest"]:
                raise AllocationBackupRefused(
                    f"restored logical state of {relative} does not match the manifest")
            if not set(meta["tables"]).issubset(set(observed["tables"])):
                raise AllocationBackupRefused(
                    f"restored {relative} is not the same domain as the manifest declares")
            if meta["domain"] == "g01-authority" and \
                    observed["user_version"] != meta["user_version"]:
                raise AllocationBackupRefused(
                    f"restored authority {relative} changed schema version")
            limit = _application_version_limit()
            if (meta["domain"] != "g01-authority" and limit is not None
                    and observed["user_version"] > limit):
                raise AllocationBackupRefused(
                    f"restored {relative} is newer ({observed['user_version']}) than "
                    f"this build supports ({limit})")
            restored[relative] = observed
            if fail_at == "after_first_domain" and index == 0:
                raise AllocationBackupRefused("injected partial restore failure")
    except Exception:
        # A partial restore is cleaned up entirely: no half-restored allocation is
        # left behind that could be mistaken for a restored one.
        shutil.rmtree(target, ignore_errors=True)
        raise
    return {"restored_root": str(target),
            "manifest_sha256": actual_manifest_sha,
            "domains_restored": sorted(restored),
            "domain_count": len(restored),
            "logical_digests": {relative: meta["logical_digest"]
                                for relative, meta in restored.items()},
            "integrity_ok": all(meta["integrity"] == "ok" for meta in restored.values()),
            "foreign_keys_clean": all(meta["foreign_keys_clean"]
                                      for meta in restored.values()),
            "digest_representation": representation,
            "representation_provenance": provenance,
            "authority_activated": False,
            "activation_state": "NOT_ACTIVATED",
            "allocation_marker_written": False,
            "status": "HOST_TESTED"}


def activate_restored_allocation(*_args, **_kwargs):
    """Always refuse: a restore is evidence, never an authority promotion."""
    raise RestoredAllocationActivationRefused(
        "G01_AUTHORITY_ACTIVATION_NOT_AUTHORIZED: a restored allocation is never "
        "activated by the restore path")
