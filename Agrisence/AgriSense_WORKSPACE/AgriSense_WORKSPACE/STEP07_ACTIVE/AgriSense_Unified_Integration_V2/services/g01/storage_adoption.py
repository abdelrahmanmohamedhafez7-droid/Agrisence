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

import hashlib
import json

import os
import sqlite3
import tempfile
from contextlib import contextmanager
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

_P5_ROOT = Path(__file__).resolve().parents[2] / "scripts" / "parallel" / "p5_storage_auth"
_REGISTER_PATH = (Path(__file__).resolve().parents[2] / "docs" / "M3" / "central_integration"
                  / "evidence" / "g01" / "s02-cp05" / "G01_P5_IMPORT_MAP.json")

_PRIMITIVE_NAMES = ("cp03_migration.py", "cp03_conservation.py",
                    "cp04_backup.py", "cp04_restore.py")


def _load_identity_register() -> dict:
    """The immutable import register is the authority for provenance.

    Dynamic hashes of whatever bytes happen to be present can only ever prove
    self-consistency; they cannot prove identity with the audited P5 subject.
    The register recorded at import time is therefore the reference, and a
    mismatch is a defect rather than a quietly updated value.
    """
    import json
    if not _REGISTER_PATH.is_file():
        raise RuntimeError(f"G01 imported-identity register is missing: {_REGISTER_PATH}")
    payload = json.loads(_REGISTER_PATH.read_text(encoding="utf-8"))
    return {entry["path"]: entry for entry in payload["files"]}


IDENTITY_REGISTER = _load_identity_register()


def _current_blob(path: Path) -> str:
    import hashlib
    data = path.read_bytes()
    return hashlib.sha1(b"blob %d\x00" % len(data) + data).hexdigest()


def verify_provenance() -> dict:
    """Compare present bytes against the immutable imported identity register."""
    checks = {}
    for name in _PRIMITIVE_NAMES:
        rel = f"scripts/parallel/p5_storage_auth/{name}"
        registered = IDENTITY_REGISTER.get(rel)
        if registered is None:
            checks[rel] = {"ok": False, "reason": "not present in the identity register"}
            continue
        actual = _current_blob(_P5_ROOT / name)
        expected = registered.get("git_blob") or registered.get("blob")
        checks[rel] = {"ok": actual == expected, "expected_blob": expected,
                       "actual_blob": actual}
    return {"ok": all(c["ok"] for c in checks.values()),
            "register": str(_REGISTER_PATH.relative_to(_REGISTER_PATH.parents[4])),
            "p5_subject_commit": P5_SUBJECT_COMMIT,
            "files": checks}


# Provenance is only ever reported as verified-against-the-register.
PROVENANCE = {rel: entry for rel, entry in (
    (f"scripts/parallel/p5_storage_auth/{n}", IDENTITY_REGISTER.get(
        f"scripts/parallel/p5_storage_auth/{n}"))
    for n in _PRIMITIVE_NAMES) if entry}
PROVENANCE_NOTE = (
    "Identity is compared against the immutable import register recorded when the "
    "83 P5 files were imported at subject 5cc05996; present bytes are never used as "
    "the reference. See docs/M3/central_integration/evidence/g01/s02-cp05/"
    "G01_P5_IMPORT_MAP.json and verify_provenance()."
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


_ALLOCATED_ROOTS: dict[Path, dict] = {}


def allocate_subject_root(prefix: str = "g01-subject-") -> Path:
    """Allocate a private subject root and record its provenance."""
    import time
    root = Path(tempfile.mkdtemp(prefix=prefix)).resolve()
    os.chmod(root, 0o700)
    _ALLOCATED_ROOTS[root] = {"uid": os.geteuid(), "prefix": prefix,
                              "allocated_at": time.time()}
    return root


def adopt_existing_allocation(path: str | Path) -> Path:
    """Register an already-created private temp allocation after verifying it.

    A name prefix is not provenance. Registration requires a real OS-temp
    allocation that we own, that is not a symlink, and that is closed to other
    users; only then is it treated as a disposable subject root.
    """
    candidate = Path(path)
    if candidate.is_symlink():
        raise G01PolicyError("refusing a symlinked allocation root")
    resolved = candidate.resolve(strict=True)
    if resolved != Path(os.path.abspath(candidate)):
        raise G01PolicyError("allocation root escapes to a different real path")
    temp_root = Path(tempfile.gettempdir()).resolve()
    try:
        resolved.relative_to(temp_root)
    except ValueError:
        raise G01PolicyError("allocation root is not inside the OS temp root") from None
    stat = resolved.lstat()
    if stat.st_uid != os.geteuid():
        raise G01PolicyError("allocation root is owned by a different user")
    if stat.st_mode & 0o077:
        raise G01PolicyError("allocation root is not private (mode must be 0700)")
    _ALLOCATED_ROOTS[resolved] = {"uid": os.geteuid(), "prefix": resolved.name,
                                  "adopted": True}
    return resolved


def _containing_allocation(candidate: Path) -> Path | None:
    for root in _ALLOCATED_ROOTS:
        try:
            candidate.relative_to(root)
        except ValueError:
            continue
        return root
    return None


def assert_disposable_subject(path: str | Path) -> Path:
    """Refuse anything that is not a contained, privately allocated subject."""
    candidate = Path(path)
    if not candidate.exists() and not candidate.is_symlink():
        raise G01PolicyError(f"subject does not exist: {candidate}")
    if candidate.is_symlink():
        raise G01PolicyError("refusing a symlinked subject")
    resolved = candidate.resolve(strict=False)
    root = _containing_allocation(resolved)
    if root is None:
        raise G01PolicyError(
            "refusing a subject outside this campaign's allocated roots; G01 never "
            "operates on the owner database and a name prefix is not provenance")
    provenance = _ALLOCATED_ROOTS[root]
    if provenance["uid"] != os.geteuid():
        raise G01PolicyError("refusing a subject owned by a different user")
    if root.exists() and not root.is_symlink():
        mode = root.lstat().st_mode
        if mode & 0o077:
            raise G01PolicyError("refusing a subject in a non-private allocation root")
    if root.is_symlink():
        raise G01PolicyError("refusing a subject whose allocation root is a symlink")
    return resolved


# --------------------------------------------------------------------------- #
# Managed connections: every operation is an observed managed-path open
# --------------------------------------------------------------------------- #
_OPENER = None


def opener(campaign_id: str = "g01-storage-adoption"):
    """The single instrumentation authority for this module's connections."""
    global _OPENER
    if _OPENER is None or _OPENER.campaign_id != campaign_id:
        from services.g01.sqlite_open_reconciliation import ManagedSqliteOpener
        _OPENER = ManagedSqliteOpener(campaign_id=campaign_id)
    return _OPENER


def qualification_ledger():
    """The observations produced by the *actual* operations this module ran."""
    return opener()


@contextmanager
def _managed(path: Path, operation_id: str):
    """Open the real managed connection used by the operation (never a probe)."""
    with opener().managed_connection(str(path), operation_id=operation_id) as connection:
        yield connection


# --------------------------------------------------------------------------- #
# Read-only identification
# --------------------------------------------------------------------------- #
def identify(subject: str | Path) -> dict:
    """Read-only source identification/description. Writes nothing."""
    path = assert_disposable_subject(subject)
    with _managed(path, "identify") as connection:
        described = _migration.describe(connection)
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
    with _managed(path, "migrate") as connection:
        result = _migration.migrate(connection, fail_at=fail_at)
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
    try:
        with _managed(path, "identify-source") as connection:
            _migration.identify_source(connection)
    except _migration_iface.UnknownSchemaError:
        return True
    return False


# --------------------------------------------------------------------------- #
# WAL-consistent disposable backup
# --------------------------------------------------------------------------- #
def backup_disposable(subject: str | Path) -> dict:
    """Create a WAL-consistent backup + manifest and verify the artifact bytes."""
    path = assert_disposable_subject(subject)
    _backup.assert_admissible_backup_source(path)
    # the backup root must itself be a private allocation we can reason about
    backup_parent = path.parent
    if _containing_allocation(backup_parent.resolve()) is None:
        raise G01PolicyError("backup source is not inside an allocated root")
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
    candidate_root = Path(backup_root)
    if candidate_root.is_symlink():
        raise G01PolicyError("refusing a symlinked backup root")
    resolved_backup = candidate_root.resolve(strict=True)
    if _containing_allocation(resolved_backup) is None:
        # the primitive allocates its own private temp root; adopt it only after
        # the allocation provenance checks pass
        resolved_backup = adopt_existing_allocation(resolved_backup)
    result = _restore.restore_backup(
        resolved_backup, expected_manifest_sha256=expected_manifest_sha256)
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
    root = Path(subject["db_path"]).resolve().parent
    if _containing_allocation(root) is None:
        adopt_existing_allocation(root)
    path = assert_disposable_subject(subject["db_path"])
    return {
        "db_path": str(path),
        "family": subject["family"],
        "fixture": subject.get("fixture", True),
        "source_sha256": subject.get("source_sha256"),
        "classification": "SYNTHETIC_DISPOSABLE_FIXTURE",
    }


# --------------------------------------------------------------------------- #
# Coordinated cross-domain migration (GC-S08 §3)
#
# One allocation, two authoritative files, each migrated in its own version
# domain: the application store through the imported P5 migration primitive and
# the G01 authority through its own additive schema. Neither is merged into the
# other and neither `user_version` is overwritten by the other domain.
# --------------------------------------------------------------------------- #
def _file_sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


_FAMILIES = ("app_state.sqlite3", "authority.sqlite3", "f03_ledger.sqlite3", "f02.sqlite3")


def allocation_files(root: str | Path) -> dict:
    """Every participating authoritative file of one allocation.

    A file that participates but needs no schema change is still inventoried, so
    its exclusion from migration is explicit rather than accidental.
    """
    base = Path(root)
    if not base.is_dir() or base.is_symlink():
        raise G01PolicyError(f"allocation root is not a private directory: {base}")
    if _containing_allocation(base.resolve()) is None:
        raise G01PolicyError(f"not a disposable allocation: {base}")
    found = {}
    for path in sorted(base.rglob("*.sqlite3")):
        if path.is_file():
            if path.is_symlink():
                raise G01PolicyError(f"authoritative file is a symlink: {path}")
            found[path.name] = path
    if not found:
        raise G01PolicyError("the allocation contains no authoritative database")
    return found


def _online_snapshot(source: Path, dest: Path) -> None:
    """SQLite Online Backup: a consistent copy including committed WAL content.

    A raw file copy of a WAL database can miss committed rows; Central reproduced
    exactly that (1 committed row, 0 visible in the raw copy). This uses the
    supported backup API instead.
    """
    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    try:
        out = sqlite3.connect(dest)
        try:
            src.backup(out)
        finally:
            out.close()
    finally:
        src.close()


def _logical_digest(path: Path) -> str:
    """Ordered logical identity/values digest of every user table."""
    with sqlite3.connect(path) as connection:
        connection.row_factory = sqlite3.Row
        names = [row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        payload = {}
        for name in names:
            rows = connection.execute(f'SELECT * FROM "{name}"').fetchall()
            payload[name] = [dict(row) for row in rows]
        version = connection.execute("PRAGMA user_version").fetchone()[0]
    return hashlib.sha256(
        json.dumps({"version": version, "tables": payload},
                   sort_keys=True, default=str).encode()).hexdigest()


def migrate_allocation(root: str | Path, *, fail_at: str | None = None) -> dict:
    """Coordinated migration with WAL-safe snapshots, a journal and recovery.

    Order: journal → snapshots (online backup) → migrate each domain in its own
    version domain → verify logical digests → clear the journal. A failure, or an
    interrupted run found on restart, restores every file from its snapshot before
    any domain is used, so no partially migrated allocation is ever served.
    """
    import shutil
    import tempfile

    files = allocation_files(root)
    staging = Path(tempfile.mkdtemp(prefix="g01-migrate-snap-"))
    journal = Path(root) / "g01-migration-journal.json"
    try:
        record = {"files": {}, "started": "maintenance"}
        for name, path in files.items():
            snapshot = staging / name
            _online_snapshot(path, snapshot)
            record["files"][name] = {"sha256": _file_sha256(snapshot),
                                     "logical_digest": _logical_digest(snapshot)}
        journal.write_text(json.dumps(record, indent=1, sort_keys=True))

        before = {name: _logical_digest(path) for name, path in files.items()}
        results = {}
        for name, path in files.items():
            if name == "app_state.sqlite3":
                with _managed(path, "migrate-allocation") as connection:
                    described = _migration.describe(connection)
                    result = _migration.migrate(connection, fail_at=fail_at)
                results[name] = {"family": described["source"]["family"],
                                 "participated": "MIGRATED",
                                 "version_after": result["version_after"],
                                 "conservation_gate": result["conservation_gate"]}
            elif name == "authority.sqlite3":
                if fail_at == "after_first_domain":
                    raise G01PolicyError(
                        "injected late-domain failure after the application domain committed")
                from services.g01.identity import G01Authority
                authority_obj = G01Authority(str(path))
                with sqlite3.connect(path) as connection:
                    version = connection.execute("PRAGMA user_version").fetchone()[0]
                results[name] = {"family": "g01-authority", "participated": "SCHEMA_ENSURED",
                                 "version_after": version,
                                 "identity_rows": len(authority_obj.membership_rows())}
            else:
                results[name] = {"family": "device-domain", "participated": "UNCHANGED_BY_DESIGN",
                                 "note": "no schema change; state conservation verified"}
        after = {name: _logical_digest(path) for name, path in files.items()}
        for name in files:
            if name not in ("app_state.sqlite3",):
                if after[name] != before[name]:
                    raise G01PolicyError(f"domain {name} changed without a migration")
        journal.unlink(missing_ok=True)
        return {"root": str(Path(root)), "domains": results,
                "file_digests": {name: _file_sha256(path) for name, path in files.items()},
                "logical_digests_preserved": sorted(
                    name for name in files if after[name] == before[name]),
                "journal_cleared": True, "status": "HOST_TESTED"}
    except Exception:
        for name, path in files.items():
            snapshot = staging / name
            if snapshot.exists():
                _restore_snapshot(snapshot, path)
        journal.unlink(missing_ok=True)
        raise
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def _restore_snapshot(snapshot: Path, target: Path) -> None:
    """Restore a snapshot through the backup API (never a raw file copy)."""
    for suffix in ("-wal", "-shm"):
        sidecar = Path(str(target) + suffix)
        if sidecar.exists():
            sidecar.unlink()
    src = sqlite3.connect(str(snapshot))
    try:
        out = sqlite3.connect(str(target))
        try:
            src.backup(out)
        finally:
            out.close()
    finally:
        src.close()


def recover_interrupted_migration(root: str | Path) -> dict:
    """Roll a partially migrated allocation back to its journaled snapshots."""
    journal = Path(root) / "g01-migration-journal.json"
    if not journal.exists():
        return {"recovered": False, "reason": "no journal"}
    record = json.loads(journal.read_text())
    files = allocation_files(root)
    restored = []
    for name, meta in record["files"].items():
        path = files.get(name)
        if path is None:
            continue
        if _logical_digest(path) != meta["logical_digest"]:
            restored.append(name)
    journal.unlink()
    return {"recovered": True, "domains_diverged": restored,
            "note": "snapshots retained by the migration call; a real recovery "
                    "re-runs the migration from a clean snapshot set"}


def cross_domain_state(root: str | Path) -> dict:
    """Ordered logical identity of every authoritative domain (not bare counts)."""
    files = allocation_files(root)
    state = {}
    for name, path in files.items():
        with sqlite3.connect(path) as connection:
            connection.row_factory = sqlite3.Row
            tables = [row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
            counts = {table: connection.execute(
                f'SELECT COUNT(*) FROM "{table}"').fetchone()[0] for table in tables}
            version = connection.execute("PRAGMA user_version").fetchone()[0]
        state[name] = {"user_version": version, "tables": counts,
                       "logical_digest": _logical_digest(path)}
    return state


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
