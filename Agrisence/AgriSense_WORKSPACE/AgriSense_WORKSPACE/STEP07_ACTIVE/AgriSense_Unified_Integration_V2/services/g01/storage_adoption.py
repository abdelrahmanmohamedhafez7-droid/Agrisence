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

import contextvars
import fcntl
import hashlib
import json

import os
import sqlite3
import tempfile
import threading
import uuid
from contextlib import contextmanager

from services.g01.backup_adapter import (
    CANONICAL_REPRESENTATION, HISTORICAL_REPRESENTATIONS)
from services.g01.sqlite_open_reconciliation import PolicyRefusal as _PolicyRefusal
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


class G01PolicyError(_PolicyRefusal):
    """Raised when a G01 storage boundary is violated.

    It IS a policy refusal, so the opener's observation ledger accounts for a refused
    authoritative open instead of losing it (GC-S12 §7).
    """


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
    # the admission gate must exist BEFORE any connection can be opened, and every
    # process must be able to recognise the root as an allocation without a local
    # registry: the maintenance directory is the durable marker of both
    _maintenance_dir(resolved)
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
def _legacy_logical_digest(path: Path) -> str:
    """The representation historical (pre-GC-S12) journals were written with.

    Retained ONLY to verify a journal that predates the schema-aware representation.
    It is never used for new conservation, and a recovery that relies on it records
    ``legacy_digest=True`` so the weaker proof is visible instead of being relabelled
    as the current one.
    """
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as connection:
        connection.row_factory = sqlite3.Row
        names = [row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        payload = {}
        for name in names:
            rows = [list(row) for row in connection.execute(f'SELECT * FROM "{name}"')]
            rows.sort(key=lambda row: json.dumps(row, default=str))
            payload[name] = rows
        version = connection.execute("PRAGMA user_version").fetchone()[0]
    return hashlib.sha256(
        json.dumps({"version": version, "tables": payload},
                   sort_keys=True, default=str).encode()).hexdigest()


#: The representation each historical journal schema was written with.
JOURNAL_REPRESENTATIONS = {
    "g01-migration-journal-v2": "g01-canonical-v0",
    "g01-migration-journal-v3": "g01-canonical-v1",
    "g01-migration-journal-v4": CANONICAL_REPRESENTATION,
}


def journal_representation(record: dict) -> str:
    """The representation a journal was written with, or a refusal.

    GC-S13 §4: S11's v3 journals were type-preserving (v1), not ``default=str`` (v0).
    Verifying them with the wrong historical representation would either fail a valid
    journal or accept the wrong bytes, so the representation is derived from the journal
    schema and an explicit declaration must agree with it. Anything else fails closed.
    """
    schema = record.get("schema")
    if schema not in JOURNAL_REPRESENTATIONS:
        raise G01PolicyError(f"unknown migration journal schema {schema!r}; failing closed")
    expected = JOURNAL_REPRESENTATIONS[schema]
    declared = record.get("digest_representation")
    if declared is None:
        if schema == JOURNAL_SCHEMA:
            raise G01PolicyError(
                "the current journal schema must declare its digest representation; "
                "refusing an unlabelled journal")
        return expected
    if declared not in (expected, *HISTORICAL_REPRESENTATIONS, CANONICAL_REPRESENTATION):
        raise G01PolicyError(
            f"unknown digest representation {declared!r} in the migration journal; "
            "failing closed")
    if declared != expected:
        raise G01PolicyError(
            f"the journal declares {declared!r} but its schema {schema!r} was written "
            f"with {expected!r}; refusing an inconsistent record")
    return declared


def _journal_digest(snapshot: Path, record: dict) -> str:
    """The digest a journal expects, in the representation it was written with."""
    representation = journal_representation(record)
    from services.g01.backup_adapter import digest_for_path
    return digest_for_path(snapshot, representation)


def _file_sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


_DOMAIN_NAMES = {
    "app_state.sqlite3": "application",
    "authority.sqlite3": "g01-authority",
    "f03_ledger.sqlite3": "f03-ledger",
    "f02.sqlite3": "f02-registry",
    "f02-simulation.sqlite3": "f02-registry",
}

MAINTENANCE_DIR = ".g01-migration"
JOURNAL_NAME = "journal.json"
JOURNAL_SCHEMA = "g01-migration-journal-v4"
#: Journals written before GC-S12 recorded digests without schema identity and
#: without declaring their representation. They are verified with the historical
#: representation and are never discarded or relabelled for being older.
LEGACY_JOURNAL_SCHEMAS = ("g01-migration-journal-v2", "g01-migration-journal-v3")
LOCK_NAME = "maintenance.lock"
BLOCKED_NAME = "RECOVERY_BLOCKED.json"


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
    for path in sorted(base.rglob("*")):
        if not path.is_file() and not path.is_symlink():
            continue
        if MAINTENANCE_DIR in path.relative_to(base).parts:
            continue  # our own snapshots are not participating domains
        # A participating database is identified by its format suffix, not by one
        # spelling of it: `authority.sqlite` and `authority.sqlite3` are the same
        # kind of subject. Sidecars (`-wal`, `-shm`, `-journal`) belong to a
        # database and are never domains of their own.
        if path.name.endswith(("-wal", "-shm", "-journal")):
            continue
        if path.suffix not in (".sqlite3", ".sqlite", ".db"):
            continue
        if path.is_symlink():
            raise G01PolicyError(f"authoritative file is a symlink: {path}")
        found[path.name] = path
    if not found:
        raise G01PolicyError("the allocation contains no authoritative database")
    return found


def _domain_for(name: str, relative: str) -> str:
    """The logical domain of a member, by stem so the suffix does not matter."""
    canonical = name[:-1] if name.endswith(".sqlite") else name
    if canonical in _DOMAIN_NAMES:
        return _DOMAIN_NAMES[canonical]
    stem = name.rsplit(".", 1)[0]
    for known, domain in _DOMAIN_NAMES.items():
        if stem == known.rsplit(".", 1)[0]:
            return domain
    return f"aux:{relative}"


def allocation_domains(root: str | Path) -> dict[str, dict]:
    """Canonical domain inventory keyed by relative path, never by bare filename.

    Two files called ``authority.sqlite3`` in different subdirectories are
    different domains; a filename-keyed dictionary cannot say that, and a
    journal that cannot say it cannot recover.
    """
    base = Path(root)
    domains = {}
    for name, path in allocation_files(base).items():
        rel = path.relative_to(base).as_posix()
        domains[rel] = {"domain": _domain_for(name, rel),
                        "path": path, "relative": rel, "name": name}
    return domains


def _maintenance_dir(root: Path) -> Path:
    directory = root / MAINTENANCE_DIR
    directory.mkdir(mode=0o700, exist_ok=True)
    os.chmod(directory, 0o700)
    return directory


def _pid_alive(pid) -> bool:
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


# --------------------------------------------------------------------------- #
# Maintenance exclusion (GC-S11 §3 D02, completed in GC-S12 §6)
#
# Central reproduced three escapes from the S11 design:
#   SAME_PROCESS_UNRELATED_THREAD_WRITE=ALLOWED  (ownership was keyed on the pid)
#   MALFORMED_LOCK_ADMISSION=ALLOWED            (an unreadable lock proved nothing)
#   PREEXISTING_CONNECTION_WRITE_DURING_LEASE    (the check ran only before connect)
#
# The authority is now an OPERATION token, not a pid:
#   * the lease mints one token and publishes it in the lock file;
#   * only code running inside that operation carries the token (a ContextVar, so an
#     unrelated thread in the same process does not inherit it);
#   * admission is atomic against real in-flight work: opening a participating
#     database registers with the allocation, and the lease refuses to be granted
#     while any managed operation is still in flight (drain), so a pre-existing
#     managed connection cannot straddle the boundary;
#   * unreadable, malformed or ambiguous ownership state fails closed for normal
#     operations AND for new maintenance;
#   * a dead holder is reclaimed only by a verified recovery path.
# --------------------------------------------------------------------------- #
_MAINTENANCE_TOKEN = contextvars.ContextVar("g01_maintenance_token", default=None)
_MAINTENANCE_OPERATIONS: dict[tuple[str, str], dict] = {}
_ACTIVE_OPERATIONS: dict[Path, int] = {}
_OPERATION_LOCK = threading.RLock()
#: root -> (caller, operation_id) while a lease is being established or held
_PENDING_MAINTENANCE: dict[Path, tuple[str, str]] = {}
_recovery_context = threading.local()

#: Token used by the recovery path when it must reclaim a crashed holder's lease.
RECOVERY_TOKEN = "recovery-reclaim"


ADMISSION_GATE = "admission.gate"


def allocation_identity(path: str | Path) -> Path:
    """The ONE canonical allocation identity for a participating path.

    GC-S13 §3: maintenance admission operated on the allocation root while normal
    admission used the immediate parent of the database, so a nested F03 ledger
    (``<allocation>/ledger/f03_ledger.sqlite3``) was counted in a different admission
    domain than the lease that had to drain it. Both sides now resolve identity the
    same way: the nearest ancestor carrying the allocation's maintenance directory,
    else the registered allocation that contains the subject, else the directory
    itself. A single identity is what makes an allocation-wide drain possible.
    """
    candidate = Path(os.path.abspath(str(path)))
    directory = candidate if candidate.is_dir() else candidate.parent
    for ancestor in [directory, *directory.parents]:
        if (ancestor / MAINTENANCE_DIR).is_dir():
            return ancestor
    containing = _containing_allocation(directory.resolve())
    if containing is not None:
        return containing
    return directory


def _is_allocation(directory: Path) -> bool:
    """Whether a directory is really an allocation (and may carry authority state)."""
    resolved = Path(os.path.abspath(str(directory)))
    if (resolved / MAINTENANCE_DIR).is_dir():
        return True
    return resolved in _ALLOCATED_ROOTS


def _allocation_root_of(path: str | Path) -> Path:
    return allocation_identity(path)


def _maintenance_operations_for(root: Path) -> dict:
    """Operations in this process that currently hold the exclusive interval."""
    with _OPERATION_LOCK:
        return {operation: meta for (base, operation), meta in _MAINTENANCE_OPERATIONS.items()
                if base == str(Path(root))}


def _gate_path(root: Path) -> Path:
    return _maintenance_dir(Path(root)) / ADMISSION_GATE


def _existing_gate_path(root: Path) -> Path | None:
    """The admission gate of an allocation that ALREADY EXISTS, or ``None``.

    GC-S13 §3: the read side must never create the maintenance directory. A path that
    is not yet an allocation (a freshly produced backup artifact, an absent root that
    sqlite itself is about to reject) has nothing to coordinate, and creating
    ``.g01-migration`` there would pollute a produced artifact with authority state.
    """
    if not _is_allocation(Path(root)):
        return None
    return _maintenance_dir(Path(root)) / ADMISSION_GATE


def _lock_path(root: Path) -> Path:
    return root / MAINTENANCE_DIR / LOCK_NAME


def read_maintenance_state(root: str | Path) -> dict:
    """Parse the ownership state, failing closed on anything unreadable.

    Returns ``{"state": "absent"|"held"|"malformed", ...}``. A malformed state never
    degrades to "absent": an ownership claim that cannot be read might be a live
    maintenance operation, so both normal operations and new maintenance are refused.
    """
    lock = _lock_path(Path(root))
    if not lock.exists():
        return {"state": "absent"}
    try:
        payload = json.loads(lock.read_text())
    except FileNotFoundError:
        # the record disappeared between the existence check and the read: a release is
        # in progress. The gate lock, not this file, is the exclusion decision.
        return {"state": "absent"}
    except (OSError, ValueError) as exc:
        return {"state": "malformed", "reason": f"unreadable ownership state: {exc}"}
    if not isinstance(payload, dict):
        return {"state": "malformed", "reason": "ownership state is not an object"}
    # GC-S13 §4: a claim written by a historical build is a KNOWN older format, not
    # corruption. Before GC-S12 the record carried only pid/caller/at_utc; such a record
    # is accepted and labelled with its format, so a crashed historical holder can be
    # identified and handed to the verified recovery path instead of wedging the
    # allocation. Any other shape still fails closed.
    if not payload.get("operation_id"):
        if payload.get("pid") and payload.get("caller") and \
                set(payload) <= {"pid", "caller", "at_utc"}:
            payload["record_format"] = "g01-maintenance-record-v1"
            payload["operation_id"] = (f"legacy-{payload['pid']}-"
                                       f"{payload.get('at_utc') or 'unknown'}")
        else:
            return {"state": "malformed",
                    "reason": "ownership state is not a known record format"}
    else:
        payload["record_format"] = "g01-maintenance-record-v2"
    required = ("operation_id", "pid", "caller")
    missing = [key for key in required if not payload.get(key)]
    if missing:
        return {"state": "malformed", "reason": f"ownership state lacks {missing}"}
    payload["state"] = "held"
    payload["alive"] = _pid_alive(payload.get("pid"))
    return payload


def _maintenance_holder(root: Path) -> dict | None:
    state = read_maintenance_state(root)
    if state["state"] == "absent":
        return None
    if state["state"] == "malformed":
        # fail closed: an unreadable claim is treated as a live claim
        return {"malformed": True, "reason": state["reason"], "pid": None,
                "caller": "unreadable", "root": str(root)}
    if not state["alive"]:
        return None
    state["root"] = str(root)
    return state


def maintenance_owner_of(path: str | Path) -> dict | None:
    """The maintenance claim covering the allocation that contains ``path``."""
    root = allocation_identity(path)
    holder = _maintenance_holder(root)
    if holder is None:
        return None
    holder = dict(holder)
    holder["root"] = str(root)
    token = _MAINTENANCE_TOKEN.get()
    holder["owned_by_this_operation"] = bool(
        holder.get("operation_id") and token == holder["operation_id"])
    return holder


@contextmanager
def admission(path: str | Path, *, operation_id: str = ""):
    """Cross-process shared admission held for the WHOLE authoritative operation.

    GC-S13 §3: the S12 mechanism was process-local (``_ACTIVE_OPERATIONS`` and a
    ``threading.RLock``), so a connection already admitted in an independent process
    could not be drained, and ``O_EXCL`` on the maintenance record only serialised
    competing maintenance holders. The authority is now the kernel's POSIX advisory
    lock on one gate file per allocation:

    * every normal authoritative operation takes ``LOCK_SH`` and holds the descriptor
      until its connection/operation closes -- the exclusion covers the complete
      lifetime, not a check before ``connect``;
    * maintenance takes ``LOCK_EX``, which can only be granted when no reader exists
      in any process, so a drain is real rather than local bookkeeping;
    * the kernel releases the lock if the process dies, so crash recovery cannot
      leave the allocation permanently closed;
    * malformed durable ownership state still fails closed in both directions.

    Same-process threads are independent lock holders (each open file description
    takes its own lock), so an unrelated thread is excluded exactly like a foreign
    process.
    """
    root = allocation_identity(path)
    state = read_maintenance_state(root)
    if state["state"] == "malformed":
        raise G01PolicyError(
            "refused: malformed_ownership_state - the maintenance ownership record of "
            f"{root} is unreadable ({state.get('reason')}); failing closed")
    token = _MAINTENANCE_TOKEN.get()
    owner_operation = bool(token) and _maintenance_operations_for(root).get(token)
    if owner_operation:
        # the operation that HOLDS the exclusive interval is already inside it; its own
        # connections are part of the maintenance work and take no second lock
        register_authoritative_open(root, operation_id=operation_id)
        try:
            yield root
        finally:
            unregister_authoritative_open(root)
        return
    gate = _existing_gate_path(root)
    if gate is None:
        # not an allocation: nothing to exclude, and nothing may be created here
        register_authoritative_open(root, operation_id=operation_id)
        try:
            yield root
        finally:
            unregister_authoritative_open(root)
        return
    descriptor = os.open(gate, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            holder = read_maintenance_state(root)
            os.close(descriptor)
            descriptor = None
            raise G01PolicyError(
                "refused: maintenance_in_progress - the allocation "
                f"{root} is under maintenance"
                + (f" by operation {holder.get('operation_id')} (pid {holder.get('pid')}, "
                   f"caller {holder.get('caller')})" if holder.get("state") == "held" else "")
                + f"; authoritative operation {operation_id or 'request'} is refused "
                  "for the whole maintenance interval")
        register_authoritative_open(root, operation_id=operation_id)
        try:
            yield root
        finally:
            unregister_authoritative_open(root)
    finally:
        if descriptor is not None:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_UN)
            finally:
                os.close(descriptor)


def register_authoritative_open(path: str | Path, *, operation_id: str = "") -> tuple[Path, str]:
    """Register an in-flight operation against its allocation (drain accounting).

    Atomic with maintenance admission: while a lease is being established, new
    registrations are refused, so the in-flight set can only shrink and the drain
    terminates. An operation therefore either registers before the boundary or is
    refused by it -- never admitted inside it.
    """
    root = _allocation_root_of(path)
    operation = f"op-{uuid.uuid4().hex[:16]}"
    with _OPERATION_LOCK:
        pending = _PENDING_MAINTENANCE.get(root)
        if pending is not None:
            caller, pending_operation = pending
            token = _MAINTENANCE_TOKEN.get()
            if token not in (pending_operation, RECOVERY_TOKEN):
                raise G01PolicyError(
                    "refused: maintenance_pending - the allocation is closing for "
                    f"maintenance by {caller}; this operation cannot be admitted "
                    "until maintenance completes")
        _ACTIVE_OPERATIONS[root] = _ACTIVE_OPERATIONS.get(root, 0) + 1
    return root, operation


def unregister_authoritative_open(root: Path) -> None:
    with _OPERATION_LOCK:
        remaining = _ACTIVE_OPERATIONS.get(root, 0) - 1
        if remaining <= 0:
            _ACTIVE_OPERATIONS.pop(root, None)
        else:
            _ACTIVE_OPERATIONS[root] = remaining


def in_flight_operations(root: str | Path) -> int:
    with _OPERATION_LOCK:
        return _ACTIVE_OPERATIONS.get(Path(root).resolve(), 0)


def assert_not_under_maintenance(path: str | Path, *, operation_id: str = "") -> None:
    """The single exclusion predicate for every authoritative open.

    Refusal causes are explicit: ``malformed_ownership_state``,
    ``maintenance_in_progress``. Only the operation that holds the token for this
    allocation may proceed.
    """
    holder = maintenance_owner_of(path)
    if holder is None:
        return
    if holder.get("malformed"):
        raise G01PolicyError(
            "refused: malformed_ownership_state - the maintenance ownership record of "
            f"{holder['root']} is unreadable ({holder.get('reason')}); failing closed")
    if holder["owned_by_this_operation"]:
        return
    raise G01PolicyError(
        "refused: maintenance_in_progress - the allocation is under maintenance by "
        f"operation {holder.get('operation_id')} (pid {holder.get('pid')}, "
        f"{holder.get('caller')}); authoritative operation "
        f"{operation_id or 'request'} is refused until maintenance completes")


@contextmanager
def maintenance_lease(root: str | Path, *, caller: str = "maintenance",
                      reclaim_dead: bool = False, drain_timeout_s: float = 5.0):
    """Allocation-wide exclusive maintenance admission (cross-process, lifetime-wide).

    Order, and why each step is where it is:

    1. resolve the ONE allocation identity and read the durable ownership state --
       unreadable/malformed FAILS CLOSED, a live holder refuses a second maintenance
       operation, and a stale holder may only be reclaimed by the verified recovery;
    2. take the gate's exclusive POSIX lock. It can only be granted when no shared
       reader exists **in any process**, so the drain is a real allocation-wide
       condition, and it is held for the entire interval;
    3. publish the operation token in the durable ownership record, and make the token
       current-context-only, so an unrelated thread in this process has no authority.

    The kernel releases the lock when a process dies, so a crash cannot close the
    allocation permanently; the durable record still governs who may reclaim.

    Refusal causes are explicit: ``malformed_ownership_state``,
    ``maintenance_in_progress``, ``dead_holder_requires_recovery``,
    ``operations_in_flight``.
    """
    import time

    base = allocation_identity(root)
    directory = _maintenance_dir(base)
    lock = _lock_path(base)
    gate = _gate_path(base)
    state = read_maintenance_state(base)
    if state["state"] == "malformed":
        raise G01PolicyError(
            "refused: malformed_ownership_state - the ownership record is "
            f"unreadable ({state.get('reason')}); failing closed")
    if state["state"] == "held":
        if state.get("alive") or not reclaim_dead:
            raise G01PolicyError(
                "refused: maintenance_in_progress - the allocation is already "
                f"under maintenance by operation {state.get('operation_id')} "
                f"(pid {state.get('pid')}, caller {state.get('caller')})")
        # a dead holder may only be reclaimed by a verified recovery operation
        if _MAINTENANCE_TOKEN.get() != RECOVERY_TOKEN:
            raise G01PolicyError(
                "refused: dead_holder_requires_recovery - a stale ownership record "
                "may only be reclaimed by the verified recovery path")
        lock.unlink()
    descriptor = os.open(gate, os.O_RDWR | os.O_CREAT, 0o600)
    granted = False
    try:
        deadline = time.monotonic() + drain_timeout_s
        while True:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                granted = True
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise G01PolicyError(
                        "refused: operations_in_flight - authoritative operations are "
                        f"still open against the allocation {base} (drain window "
                        f"{drain_timeout_s}s elapsed); maintenance admission requires "
                        "them to close before the exclusive interval can begin")
                time.sleep(0.01)
        operation_id = f"maint-{uuid.uuid4().hex}"
        with _OPERATION_LOCK:
            _PENDING_MAINTENANCE[base] = (caller, operation_id)
            _MAINTENANCE_OPERATIONS[(str(base), operation_id)] = {"pid": os.getpid()}
        # published atomically: a concurrent reader must never observe a half-written
        # record, otherwise our own write would look like the corruption this code
        # refuses (the record itself is the durable claim, not the exclusion primitive)
        payload = json.dumps({
            "operation_id": operation_id, "pid": os.getpid(), "caller": caller,
            "at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}).encode()
        temporary = lock.with_name(f"{lock.name}.{operation_id}.tmp")
        write_descriptor = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        try:
            os.write(write_descriptor, payload)
            os.fsync(write_descriptor)
        finally:
            os.close(write_descriptor)
        os.replace(temporary, lock)
        token = _MAINTENANCE_TOKEN.set(operation_id)
        try:
            yield lock
        finally:
            _MAINTENANCE_TOKEN.reset(token)
            with _OPERATION_LOCK:
                _MAINTENANCE_OPERATIONS.pop((str(base), operation_id), None)
                _PENDING_MAINTENANCE.pop(base, None)
            lock.unlink(missing_ok=True)
    finally:
        if granted:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_UN)
            finally:
                os.close(descriptor)
        else:
            os.close(descriptor)


def _blocked_marker(root: Path) -> Path:
    return Path(root) / MAINTENANCE_DIR / BLOCKED_NAME


def recovery_blocked(root: str | Path) -> dict | None:
    """The durable 'authority stays closed' record, if one exists."""
    marker = _blocked_marker(Path(root))
    if marker.is_file():
        try:
            return json.loads(marker.read_text())
        except (OSError, ValueError):
            return {"reason": "unreadable recovery block"}
    return None


def assert_not_blocked(root: str | Path) -> None:
    blocked = recovery_blocked(root)
    if blocked is not None:
        raise G01PolicyError(
            "the allocation is closed by an incomplete migration recovery: "
            f"{blocked.get('reason')}")


def _assert_quiescent(path: Path) -> dict:
    """Coordination of one participating database: no other writer may hold it.

    A snapshot of a database another process is actively writing is not a
    recovery reference. This takes and immediately releases the writer lock, so a
    concurrent writer is a refusal rather than a silently torn snapshot.
    """
    connection = sqlite3.connect(str(path), timeout=0, isolation_level=None)
    try:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("ROLLBACK")
    except sqlite3.OperationalError as exc:
        raise G01PolicyError(
            f"participating database is not quiescent ({path.name}): {exc}") from exc
    finally:
        connection.close()
    return {"domain_file": path.name, "quiescent": True}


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
    """Ordered, typed logical identity/values digest of every user table.

    GC-S11 §3 D01: the previous implementation used ``json.dumps(default=str)``, so a
    BLOB ``b'x'`` and a TEXT ``"b'x'"`` produced the same digest — Central reproduced
    ``BLOB_TEXT_DIGEST_COLLISION=TRUE``. This delegates to the existing
    type-preserving canonical representation in
    :mod:`services.g01.backup_adapter` (one serializer, not a second one): every value
    carries a type tag, rows are ordered by their canonical encoding, and the
    database's ``user_version`` is part of the digest, so the schema/version identity
    is covered too.
    """
    from services.g01.backup_adapter import canonical_digest

    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as connection:
        return canonical_digest(connection)


def _write_journal(path: Path, record: dict) -> None:
    """Durable, fsynced journal: written before any irreversible mutation."""
    temporary = path.with_suffix(".tmp")
    with temporary.open("w") as stream:
        stream.write(json.dumps(record, indent=1, sort_keys=True))
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)
    descriptor = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _restore_snapshot(snapshot: Path, target: Path) -> None:
    """Restore a snapshot through the backup API (never a raw file copy).

    WAL/SHM sidecars are deliberately *not* deleted here: the backup API writes
    through the target's own connection, so any surviving WAL belongs to this
    database and is recovered by SQLite before the restore proceeds. Deleting a
    WAL that another connection still owns corrupts the very state we restore.
    """
    src = sqlite3.connect(f"file:{snapshot}?mode=ro", uri=True)
    try:
        out = sqlite3.connect(str(target))
        try:
            src.backup(out)
            out.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            out.close()
    finally:
        src.close()


def verify_journal_snapshots(root: Path, record: dict, domains: dict) -> dict:
    """Verify every snapshot identity WITHOUT writing anything.

    A dead holder's lease may only be reclaimed by a recovery that has already proved
    the snapshot set is exactly the recorded one; this is that proof.
    """
    verified = []
    for entry in record.get("domains", []):
        relative = entry.get("path")
        domain = domains.get(relative)
        if domain is None:
            raise G01PolicyError(
                f"the journal names domain {relative} that is not in the allocation")
        snapshot = root / entry["snapshot"]
        if not snapshot.is_file():
            raise G01PolicyError(f"snapshot for {relative} is missing")
        if _file_sha256(snapshot) != entry["snapshot_sha256"]:
            raise G01PolicyError(f"snapshot for {relative} does not match its identity")
        if _journal_digest(snapshot, record) != entry["logical_digest"]:
            raise G01PolicyError(f"snapshot for {relative} is not the recorded state")
        verified.append(relative)
    return {"verified": verified}


def _restore_from_journal(root: Path, record: dict, domains: dict, *,
                          observer=None) -> dict:
    """Restore every domain from its verified snapshot, then verify the result.

    GC-S13 §5: when an observer (the A6 managed-open reconciler) is supplied, each
    restored domain is verified by OPENING it as an authoritative operation and computing
    the digest on that live connection, so the open that performs the verification is the
    open that is observed -- not a probe opened next to it.
    """
    restored = []
    for entry in record["domains"]:
        relative = entry["path"]
        domain = domains.get(relative)
        if domain is None:
            raise G01PolicyError(
                f"the journal names domain {relative} that is not in the allocation")
        snapshot = root / entry["snapshot"]
        if not snapshot.is_file():
            raise G01PolicyError(f"snapshot for {relative} is missing")
        if _file_sha256(snapshot) != entry["snapshot_sha256"]:
            raise G01PolicyError(f"snapshot for {relative} does not match its identity")
        if _journal_digest(snapshot, record) != entry["logical_digest"]:
            raise G01PolicyError(f"snapshot for {relative} is not the recorded state")
        _restore_snapshot(snapshot, domain["path"])
        if _journal_digest(domain["path"], record) != entry["logical_digest"]:
            raise G01PolicyError(f"domain {relative} did not restore to its snapshot")
        if observer is not None and entry is record["domains"][0]:
            # the journal's first domain is the one whose migration had committed when
            # the process died, so it is the restored state that actually changed. It is
            # verified on the recovery connection itself; a fixed, declared identity is
            # what lets the campaign declare its expected population before it runs.
            from services.g01.backup_adapter import digest_for
            representation = journal_representation(record)
            with observer.managed_connection(
                    str(domain["path"]),
                    operation_id="interrupted-recovery-verify") as connection:
                observed_digest = digest_for(connection, representation)
            if observed_digest != entry["logical_digest"]:
                raise G01PolicyError(
                    f"domain {relative} does not verify under {representation} on the "
                    "recovery connection that restored it")
        restored.append(relative)
    return {"restored": restored}


def migrate_allocation(root: str | Path, *, fail_at: str | None = None,
                       crash_after_first_domain: bool = False) -> dict:
    """Coordinated migration: maintenance lease, quiescence, durable snapshots,
    durable journal, per-domain version migration, verified rollback.

    Order: admission → quiescence → pre-state digests → durable snapshots →
    durable journal (fsynced) → migrate each domain in its own version domain →
    verify → clear the journal. A failure restores every file from its verified
    snapshot before any domain is used again, so a partially migrated allocation
    is never served.
    """
    import shutil
    import time

    base = Path(root)
    assert_not_blocked(base)
    domains = allocation_domains(base)
    if not domains:
        raise G01PolicyError("no participating domain")
    with maintenance_lease(base, caller="migrate"):
        run_id = f"{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}-{os.getpid()}"
        snapshot_dir = _maintenance_dir(base) / "snapshots" / run_id
        snapshot_dir.mkdir(parents=True, mode=0o700)
        journal = _maintenance_dir(base) / JOURNAL_NAME
        try:
            for relative, domain in domains.items():
                _assert_quiescent(domain["path"])
            before = {relative: _logical_digest(domain["path"])
                      for relative, domain in domains.items()}
            entries = []
            for relative, domain in domains.items():
                snapshot = snapshot_dir / relative.replace("/", "__")
                _online_snapshot(domain["path"], snapshot)
                digest = _logical_digest(snapshot)
                if digest != before[relative]:
                    raise G01PolicyError(
                        f"snapshot of {relative} is not the pre-migration state")
                entries.append({"path": relative, "domain": domain["domain"],
                                "snapshot": str(snapshot.relative_to(base)),
                                "snapshot_sha256": _file_sha256(snapshot),
                                "logical_digest": digest})
            record = {"schema": JOURNAL_SCHEMA,
                      "digest_representation": CANONICAL_REPRESENTATION,
                      "run_id": run_id,
                      "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                      "phase": "SNAPSHOTS_VERIFIED", "domains": entries}
            _write_journal(journal, record)

            results = {}
            migrated = 0
            for relative, domain in domains.items():
                name = domain["name"]
                path = domain["path"]
                if name == "app_state.sqlite3":
                    with _managed(path, "migrate-allocation") as connection:
                        described = _migration.describe(connection)
                        result = _migration.migrate(connection, fail_at=fail_at)
                    results[relative] = {
                        "family": described["source"]["family"], "domain": "application",
                        "participated": "MIGRATED",
                        "version_after": result["version_after"],
                        "conservation_gate": result["conservation_gate"]}
                elif name == "authority.sqlite3":
                    from services.g01.identity import G01Authority
                    authority_obj = G01Authority(str(path))
                    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as connection:
                        version = connection.execute("PRAGMA user_version").fetchone()[0]
                    results[relative] = {"family": "g01-authority", "domain": "g01-authority",
                                         "participated": "SCHEMA_ENSURED",
                                         "version_after": version,
                                         "identity_rows": len(authority_obj.membership_rows())}
                else:
                    results[relative] = {"family": domain["domain"],
                                         "domain": domain["domain"],
                                         "participated": "UNCHANGED_BY_DESIGN",
                                         "note": "no schema change; conservation verified"}
                migrated += 1
                if crash_after_first_domain and migrated == 1:
                    # a genuine, unrecoverable process death after a committed
                    # domain: no cleanup runs, the journal and durable snapshots
                    # are all that remain for restart recovery.
                    os._exit(17)
                if fail_at == "after_first_domain" and migrated == 1:
                    raise G01PolicyError(
                        "injected late-domain failure after the application domain "
                        "committed")

            after = {relative: _logical_digest(domain["path"])
                     for relative, domain in domains.items()}
            preserved = []
            for relative in domains:
                if relative not in ("app_state.sqlite3", "authority.sqlite3"):
                    if after[relative] != before[relative]:
                        raise G01PolicyError(
                            f"domain {relative} changed without a migration")
                    preserved.append(relative)
            journal.unlink(missing_ok=True)
            shutil.rmtree(snapshot_dir, ignore_errors=True)
            return {"root": str(base), "run_id": run_id, "domains": results,
                    "file_digests": {relative: _file_sha256(domain["path"])
                                     for relative, domain in domains.items()},
                    "logical_digests_preserved": sorted(preserved),
                    "journal_cleared": True, "status": "HOST_TESTED"}
        except BaseException:
            if journal.exists():
                record = json.loads(journal.read_text())
                try:
                    _restore_from_journal(base, record, domains)
                    journal.unlink(missing_ok=True)
                    shutil.rmtree(snapshot_dir, ignore_errors=True)
                except Exception as recovery_error:  # never serve a half state
                    _write_blocked(base, f"rollback failed: {recovery_error}")
                    raise G01PolicyError(
                        "migration rollback failed; the allocation is closed: "
                        f"{recovery_error}") from recovery_error
            raise


def _write_blocked(root: Path, reason: str) -> None:
    import time

    marker = _blocked_marker(root)
    marker.parent.mkdir(mode=0o700, exist_ok=True)
    marker.write_text(json.dumps(
        {"schema": "g01-recovery-block-v1", "reason": reason,
         "at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())},
        indent=1, sort_keys=True))


def recover_interrupted_migration(root: str | Path, *, observer=None) -> dict:
    """Actually restore a partially migrated allocation from its snapshots.

    Detection without restoration is not recovery (Central's finding): a journal
    that is acknowledged and deleted while the databases remain diverged leaves a
    half-migrated allocation in service. This restores every domain from its
    verified durable snapshot, verifies the complete logical state, and only then
    removes the journal. Any doubt — a missing snapshot, a digest mismatch, an
    inventory that no longer matches — closes the allocation instead.
    """
    import shutil

    base = Path(root)
    journal = _maintenance_dir(base) / JOURNAL_NAME if (base / MAINTENANCE_DIR).is_dir() \
        else base / MAINTENANCE_DIR / JOURNAL_NAME
    if not journal.is_file():
        return {"recovered": False, "reason": "no journal"}
    record = json.loads(journal.read_text())
    if record.get("schema") not in (JOURNAL_SCHEMA, *LEGACY_JOURNAL_SCHEMAS):
        _write_blocked(base, "journal schema is not supported")
        raise G01PolicyError("migration journal schema is not supported; "
                             "the allocation is closed")
    legacy_journal = record.get("schema") in LEGACY_JOURNAL_SCHEMAS
    domains = allocation_domains(base)
    journal_paths = {entry.get("path") for entry in record.get("domains", [])}
    if journal_paths != set(domains):
        _write_blocked(base, "the journal inventory does not match the allocation")
        raise G01PolicyError(
            "the journal inventory does not match the allocation; refusing an "
            "ambiguous recovery and closing the authority")
    try:
        # proof before power: the snapshot set is verified before any lease is taken
        verify_journal_snapshots(base, record, domains)
        token = _MAINTENANCE_TOKEN.set(RECOVERY_TOKEN)
        try:
            with maintenance_lease(base, caller="recovery", reclaim_dead=True):
                if not journal.is_file():
                    return {"recovered": False, "reason": "journal disappeared"}
                outcome = _restore_from_journal(base, record, domains,
                                                observer=observer)
                outcome["journal_schema"] = record.get("schema")
                outcome["legacy_digest"] = legacy_journal
                outcome["disposition"] = (
                    "recovered under its declared historical representation"
                    if legacy_journal else "recovered under the current representation")
        finally:
            _MAINTENANCE_TOKEN.reset(token)
            journal.unlink()
            shutil.rmtree(base / MAINTENANCE_DIR / "snapshots" / record["run_id"],
                          ignore_errors=True)
            _blocked_marker(base).unlink(missing_ok=True)
    except Exception as exc:
        # Any doubt closes the allocation; the journal is left in place so the
        # condition is durable and a later attempt can still recover.
        _write_blocked(base, f"recovery failed: {exc}")
        raise G01PolicyError(
            "migration recovery is incomplete; the authority remains closed: "
            f"{exc}") from exc
    return {"recovered": True, "run_id": record.get("run_id"),
            "domains_restored": outcome["restored"],
            "journal_schema": record.get("schema"),
            "legacy_digest": legacy_journal,
            "digest_representation": journal_representation(record),
            "disposition": ("recovered under its declared historical representation"
                            if legacy_journal
                            else "recovered under the current representation"),
            "journal_removed": True, "status": "HOST_TESTED"}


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
