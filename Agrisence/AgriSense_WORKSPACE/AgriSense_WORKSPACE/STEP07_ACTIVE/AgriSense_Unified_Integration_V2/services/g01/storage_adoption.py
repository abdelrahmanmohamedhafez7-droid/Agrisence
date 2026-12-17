"""G01 storage adoption adapter over the exact audited P5 primitives.

Status vocabulary (these are NOT interchangeable):

``IMPLEMENTED_CANDIDATE``
    Source exists and is exercised on disposable subjects.
``HOST_TESTED``
    Executed on this allocation's host CPython/SQLite (not the qualified target).
``NATIVE_QUALIFIED``
    **Not claimed.** Requires the qualified C13 runtime.
``AUTHORITATIVE_REUSE_ACCEPTED``
    **Not claimed.** Requires Central acceptance and owner policy decisions.

Provenance
----------
The primitives used here are the exact manifest-audited files imported from the
P5 final execution subject ``5cc059968237dd4ef87b4fdd90746bef876bad7e`` (tested
executable ``35667a14965daa19f6edab97628c30f23ca0929c``). They are imported
byte-identically under ``scripts/parallel/p5_storage_auth/`` and are **not**
modified here. This module adds only G01 policy and provenance; it re-implements
no storage engine and creates no second authoritative store.

Boundaries enforced here
------------------------
* Disposable subjects only — a path that is not a private ``p5-*`` OS-temp
  subject is refused, so the owner's database can never be reached.
* No authority activation. :func:`activate_authority` always refuses: a restore
  cannot make a restored database authoritative through a label, a caller path
  or self-declared evidence.
* Fixture principals are never exposed as authentication.
"""
from __future__ import annotations

import os
import sqlite3
import tempfile
from pathlib import Path

from scripts.parallel.p5_storage_auth import cp03_migration as _migration
from scripts.parallel.p5_storage_auth import cp03_conservation as _conservation
from scripts.parallel.p5_storage_auth import cp03_subjects as _subjects
from scripts.parallel.p5_storage_auth import cp04_backup as _backup
from scripts.parallel.p5_storage_auth import cp04_restore as _restore
from scripts.parallel.p5_storage_auth import cp04_interface as _restore_iface
from scripts.parallel.p5_storage_auth import cp03_interface as _migration_iface

P5_SUBJECT_COMMIT = "5cc059968237dd4ef87b4fdd90746bef876bad7e"
P5_TESTED_EXECUTABLE = "35667a14965daa19f6edab97628c30f23ca0929c"

def _git_blob(path: Path) -> str:
    """Real git blob identity of an imported file (never a declared constant)."""
    import hashlib
    data = path.read_bytes()
    header = b"blob %d\x00" % len(data)
    return hashlib.sha1(header + data).hexdigest()


_P5_ROOT = Path(__file__).resolve().parents[2] / "scripts" / "parallel" / "p5_storage_auth"

PROVENANCE = {
    f"scripts/parallel/p5_storage_auth/{name}": _git_blob(_P5_ROOT / name)
    for name in (
        "cp03_migration.py",
        "cp03_conservation.py",
        "cp04_backup.py",
        "cp04_restore.py",
    )
}
PROVENANCE_NOTE = (
    "Git blob identities are computed from the actual imported bytes at import "
    "time, so they cannot drift from the files on disk. The import mapping and "
    "per-file verification against the P5 subject are recorded in "
    "docs/M3/central_integration/evidence/g01/s02-cp05/G01_P5_IMPORT_MAP.json."
)

STATUS = {
    "IMPLEMENTED_CANDIDATE": True,
    "HOST_TESTED": True,
    "NATIVE_QUALIFIED": False,
    "AUTHORITATIVE_REUSE_ACCEPTED": False,
}


class G01PolicyError(RuntimeError):
    """Raised when a G01 storage boundary is violated."""


class AuthorityActivationRefused(G01PolicyError):
    """A restored database may never become authoritative through this path."""


def _is_disposable(path: str | Path) -> bool:
    candidate = Path(path).resolve()
    temp_root = Path(tempfile.gettempdir()).resolve()
    try:
        candidate.relative_to(temp_root)
    except ValueError:
        return False
    return candidate.name.startswith("p5-") or candidate.parent.name.startswith("p5-")


def assert_disposable_subject(path: str | Path) -> Path:
    """Refuse anything that is not a private disposable OS-temp subject."""
    candidate = Path(path)
    if not candidate.exists():
        raise G01PolicyError(f"subject does not exist: {candidate}")
    if not _is_disposable(candidate):
        raise G01PolicyError(
            "refusing a non-disposable subject; G01 never operates on the owner database")
    return candidate


# --------------------------------------------------------------------------- #
# Read-only identification
# --------------------------------------------------------------------------- #
def identify(subject: str | Path) -> dict:
    """Read-only source identification/description. Writes nothing."""
    path = assert_disposable_subject(subject)
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA foreign_keys=ON")
    try:
        described = _migration.describe(connection)
    finally:
        connection.close()
    return {
        "subject": str(path),
        "family": described["source"]["family"],
        "migration_needed": described["migration_needed"],
        "source_validation": described["source_validation"],
        "status": "IMPLEMENTED_CANDIDATE",
    }


# --------------------------------------------------------------------------- #
# Migration (representative nonempty subject, conservation gated)
# --------------------------------------------------------------------------- #
def migrate_disposable(subject: str | Path, *, fail_at: str | None = None) -> dict:
    """Apply the versioned forward migration inside one transaction.

    Conservation is the primitive's mandatory pre-commit gate; a failure there
    aborts the transaction rather than committing a lossy result.
    """
    path = assert_disposable_subject(subject)
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA foreign_keys=ON")
    try:
        result = _migration.migrate(connection, fail_at=fail_at)
    finally:
        connection.close()
    return {
        "subject": str(path),
        "outcome": result["outcome"],
        "version_after": result["version_after"],
        "wrote": result["wrote"],
        "conservation_gate": result["conservation_gate"],
        "destination_validation": result["destination_validation"],
        "status": "HOST_TESTED",
    }


def migration_refuses_unknown_source(path: str | Path) -> bool:
    """A database that is not a supported source must be refused, not migrated."""
    path = assert_disposable_subject(path)
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA foreign_keys=ON")
    try:
        _migration.identify_source(connection)
    except _migration_iface.UnknownSchemaError:
        return True
    finally:
        connection.close()
    return False


# --------------------------------------------------------------------------- #
# WAL-consistent disposable backup
# --------------------------------------------------------------------------- #
def backup_disposable(subject: str | Path) -> dict:
    """Create a WAL-consistent backup + manifest and verify the artifact bytes."""
    path = assert_disposable_subject(subject)
    _backup.assert_admissible_backup_source(path)
    produced = _backup.backup_snapshot(path)
    artifact = Path(produced["artifact_path"])
    declared_bytes = produced["manifest"]["artifact"]["bytes"]
    declared_sha = produced["manifest"]["artifact"]["sha256"]
    actual_bytes = artifact.stat().st_size
    actual_sha = _backup._sha256_file(artifact)
    if actual_bytes != declared_bytes or actual_sha != declared_sha:
        raise G01PolicyError("backup artifact does not match its own manifest")
    return {
        "subject": str(path),
        "backup_root": str(produced["backup_root"]),
        "manifest_sha256": produced["manifest_sha256"],
        "artifact_bytes": actual_bytes,
        "artifact_sha256": actual_sha,
        "snapshot_at_utc": produced["snapshot_at_utc"],
        "source_unchanged_by_backup": produced["source_unchanged_by_backup"],
        "integrity": produced["artifact_checks"]["integrity"]["ok"],
        "foreign_keys_clean": produced["artifact_checks"]["foreign_keys"]["clean"],
        "status": "HOST_TESTED",
    }


# --------------------------------------------------------------------------- #
# Isolated restore (never authority activation)
# --------------------------------------------------------------------------- #
def restore_isolated(backup_root: str | Path, *,
                     expected_manifest_sha256: str | None = None) -> dict:
    """Restore into a newly allocated private target and verify logical state."""
    result = _restore.restore_backup(
        backup_root, expected_manifest_sha256=expected_manifest_sha256)
    activation = result["activation"]
    if activation.get("authority_activated") is not False:
        raise AuthorityActivationRefused("restore reported authority activation; refusing")
    return {
        "restored_db_path": result["restored_db_path"],
        "restored_root": result["restored_root"],
        "backup_id": result["backup_id"],
        "source_family": result["source_family"],
        "manifest_sha256": result["manifest_sha256"],
        "integrity_ok": result["integrity"]["integrity_ok"],
        "foreign_keys_clean": result["integrity"]["foreign_keys_clean"],
        "schema_validation": result["schema_validation"]["schema_validation"],
        "state_reconciliation": {
            key: result["state_reconciliation"][key]
            for key in ("source_identity_ok", "tables_ok", "logical_digest_ok",
                        "history_digests_ok", "authority_state_ok")
            if key in result["state_reconciliation"]
        },
        "history_protections": result["history_protections"],
        "exposed": result["exposed"],
        "authority_activated": False,
        "activation_state": activation.get("activation_state"),
        "status": "HOST_TESTED",
    }


def activate_authority(*_args, **_kwargs):
    """Always refuse. A G01 restore never activates authority in this checkpoint."""
    raise AuthorityActivationRefused(
        "G01_AUTHORITY_ACTIVATION_NOT_AUTHORIZED: A6_INT_01 is unqualified natively "
        "and the owner policy decisions D01-D10 are pending")


# --------------------------------------------------------------------------- #
# Representative disposable subject (fixture, clearly labelled)
# --------------------------------------------------------------------------- #
def build_representative_subject(which: str = "moving") -> dict:
    """Build a representative NONEMPTY disposable migration subject."""
    subject = _subjects.build_greenhouse_subject(which)
    path = assert_disposable_subject(subject["db_path"])
    return {
        "db_path": str(path),
        "family": subject["family"],
        "fixture": subject.get("fixture", True),
        "source_sha256": subject.get("source_sha256"),
        "classification": "SYNTHETIC_DISPOSABLE_FIXTURE",
    }


def integrated_status() -> dict:
    """Machine-readable status of this adoption increment (never over-claims)."""
    return {
        "module": "services/g01/storage_adoption",
        "p5_subject_commit": P5_SUBJECT_COMMIT,
        "p5_tested_executable": P5_TESTED_EXECUTABLE,
        "primitives": list(PROVENANCE),
        "provenance_note": PROVENANCE_NOTE,
        "status": dict(STATUS),
        "authority_activated": False,
        "owner_decisions_pending": [
            "D01 storage engine", "D02 deployment topology",
            "D03 human authentication/session strategy",
            "D04 human/device credential model", "D05 enrollment and revocation",
            "D06 transport principal propagation",
            "D07 tenant membership and role policy", "D08 retention/deletion",
            "D09 backup and RPO/RTO", "D10 migration maintenance/rollback",
        ],
    }
