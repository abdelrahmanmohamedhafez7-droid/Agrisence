"""A6-CP01-R1 bounded runtime/database isolation controls.

Standard library only. No production application or storage imports.
Fail-closed semantics: any mandatory control failure raises IsolationError.

The controls are deliberately scoped to the A6 disposable synthetic model.
They do not claim universal filesystem race resistance or production sandbox
security.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import sqlite3
import stat
import tempfile
import time
from pathlib import Path, PurePosixPath

FORBIDDEN_ENV = "AGRISENCE_DB_PATH"
APP_ENV = "AGRISENSE_DB_PATH"
_SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z")
SIDECARS = ("-wal", "-shm", "-journal")
ACCOUNTING_ENV = "A6_CONNECTION_ACCOUNTING_LOG"
ATTESTATION_ENV = "A6_DB_ATTESTATION_LOG"


class IsolationError(RuntimeError):
    """A mandatory isolation/containment control failed."""


def check_environment(private_root: str | None = None) -> dict:
    """Reject forbidden/inherited database assignment before any connection."""
    if FORBIDDEN_ENV in os.environ:
        raise IsolationError("forbidden misspelled AGRISENCE_DB_PATH is present")
    inherited = os.environ.get(APP_ENV)
    if inherited is not None:
        if private_root is None:
            raise IsolationError("AGRISENSE_DB_PATH inherited before private root assignment")
        if not is_contained_path(private_root, inherited):
            raise IsolationError("AGRISENSE_DB_PATH resolves outside the A6 private root")
    return {"forbidden_absent": True, "agrisense_db_path_inherited": inherited is not None}


def _lstat_or_none(path: Path):
    try:
        return path.lstat()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise IsolationError(f"lstat failed for {path}: {exc}") from exc


def _reject_bad_existing(path: Path, *, label: str, expect_dir: bool | None = None) -> None:
    """Reject symlinks (including dangling), non-owned files and bad types."""
    st = _lstat_or_none(path)
    if st is None:
        return
    if stat.S_ISLNK(st.st_mode):
        raise IsolationError(f"{label} is a symlink or dangling symlink: {path}")
    if st.st_uid != os.getuid():
        raise IsolationError(f"{label} not owned by current uid: {path}")
    if expect_dir is True and not stat.S_ISDIR(st.st_mode):
        raise IsolationError(f"{label} is not a directory: {path}")
    if expect_dir is False and not stat.S_ISREG(st.st_mode):
        raise IsolationError(f"{label} is not a regular file: {path}")


def _literal_components_ok(raw: str) -> bool:
    if not raw or "\x00" in raw or "\\" in raw:
        return False
    p = PurePosixPath(raw)
    if not p.is_absolute():
        return False
    return ".." not in p.parts and "." not in p.parts


def validate_protected_state(paths) -> dict:
    """R01-A: lstat-only fail-closed gate for protected DB and sidecars.

    Any existing protected database, sidecar, symlink, dangling alias or
    unexpected file type is rejected before test dispatch or connection.
    """
    observations = {}
    unexpected = []
    for raw in paths:
        p = Path(raw)
        st = _lstat_or_none(p)
        if st is None:
            observations[str(p)] = {"path": str(p), "exists": False}
            continue
        obs = {
            "path": str(p),
            "exists": True,
            "is_symlink": stat.S_ISLNK(st.st_mode),
            "is_regular": stat.S_ISREG(st.st_mode),
            "is_directory": stat.S_ISDIR(st.st_mode),
            "uid": st.st_uid,
            "mode": oct(stat.S_IMODE(st.st_mode)),
            "size": st.st_size,
            "inode": st.st_ino,
            "device": st.st_dev,
        }
        observations[str(p)] = obs
        unexpected.append(obs)
    result = {"protected_paths": [str(p) for p in paths], "observations": observations,
              "unexpected_existing_count": len(unexpected),
              "accepted_absence": not unexpected}
    if unexpected:
        raise IsolationError(
            "unexpected protected database/sidecar material present: "
            + ", ".join(o["path"] for o in unexpected)
        )
    return result


def _canonical_dir(path: str | os.PathLike, *, require_private: bool = True,
                   trusted_parent: bool = False) -> Path:
    raw = os.fspath(path)
    if not _literal_components_ok(raw):
        raise IsolationError(f"unsafe directory literal: {raw!r}")
    p = Path(raw)
    st = _lstat_or_none(p)
    if st is None:
        raise IsolationError(f"directory does not exist: {p}")
    if stat.S_ISLNK(st.st_mode):
        raise IsolationError(f"symlink directory rejected: {p}")
    real = Path(os.path.realpath(p))
    if real != p:
        raise IsolationError(f"non-canonical directory alias rejected: {p} -> {real}")
    if not stat.S_ISDIR(st.st_mode):
        raise IsolationError(f"not a directory: {p}")
    mode = stat.S_IMODE(st.st_mode)
    if trusted_parent:
        # A system-owned sticky temp parent (e.g. /tmp) is acceptable only if
        # owned by root or current uid, sticky when world-writable, and not
        # group-writable. A merely writable parent is insufficient.
        if st.st_uid not in (0, os.getuid()):
            raise IsolationError("trusted parent has unexpected owner")
        sticky = bool(mode & stat.S_ISVTX)
        if mode & 0o020 and not sticky:
            raise IsolationError(f"trusted parent is group-writable without sticky bit: {oct(mode)}")
        if mode & 0o002 and not sticky:
            raise IsolationError(f"trusted parent is world-writable without sticky bit: {oct(mode)}")
        return real
    if st.st_uid != os.getuid():
        raise IsolationError(f"directory not owned by current uid: {p}")
    if require_private and (mode & 0o077):
        raise IsolationError(f"private directory permissions too broad: {oct(mode)}")
    return real


def validate_private_destination(path: str | os.PathLike, *, repo_root: str | os.PathLike,
                                 protected_paths=(), create: bool = False) -> Path:
    """R01-B: validate a private root/evidence destination before creation.

    Checks literal components, canonical identity, ownership, restrictive
    permissions, trusted parent conditions, traversal/symlink/dangling aliases,
    directory/file types, containment outside the repository, and no overlap
    with protected or other-lane locations. Never recursively removes.
    """
    raw = os.fspath(path)
    if not _literal_components_ok(raw):
        raise IsolationError(f"unsafe destination literal: {raw!r}")
    p = Path(raw)
    repo = Path(os.path.realpath(repo_root))
    protected = {Path(os.path.realpath(x)) for x in protected_paths}
    # Existing destination: validate actual state and canonical containment.
    st = _lstat_or_none(p)
    if st is not None:
        if stat.S_ISLNK(st.st_mode):
            raise IsolationError(f"destination is a symlink/dangling alias: {p}")
        if not stat.S_ISDIR(st.st_mode):
            raise IsolationError(f"destination exists and is not a directory: {p}")
        real = _canonical_dir(p, require_private=True)
    else:
        parent = _canonical_dir(p.parent, require_private=False, trusted_parent=True)
        if not os.access(parent, os.W_OK | os.X_OK):
            raise IsolationError(f"destination parent not writable: {parent}")
        real = parent / p.name
        if not _SAFE_NAME.fullmatch(p.name):
            raise IsolationError(f"unsafe destination basename: {p.name!r}")
        if create:
            try:
                os.mkdir(real, 0o700)
            except FileExistsError as exc:
                raise IsolationError("destination appeared during creation") from exc
            real = _canonical_dir(real, require_private=True)
    # Containment outside repository and away from protected/lane material.
    try:
        real.relative_to(repo)
        raise IsolationError("private destination must be outside the repository")
    except ValueError:
        pass
    for forbidden in protected:
        if real == forbidden or forbidden in real.parents or real in forbidden.parents:
            raise IsolationError(f"destination overlaps protected location: {forbidden}")
    return real


def create_private_root(base: str | None = None) -> Path:
    """Create a private 0700 A6-owned disposable root with a canonical path."""
    parent = Path(base) if base else Path(tempfile.gettempdir())
    parent = _canonical_dir(parent, require_private=False, trusted_parent=True)
    if not os.access(parent, os.W_OK | os.X_OK):
        raise IsolationError(f"private-root parent is not writable: {parent}")
    root = Path(tempfile.mkdtemp(prefix="agrisense-a6-", dir=str(parent)))
    os.chmod(root, 0o700)
    return _canonical_dir(root)


def remove_private_root(path: str | os.PathLike) -> bool:
    """Remove only an exact validated disposable root assigned to this run."""
    import shutil
    p = Path(path)
    st = _lstat_or_none(p)
    if st is None:
        return True
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        raise IsolationError("refusing to remove non-directory or symlink root")
    if st.st_uid != os.getuid() or (stat.S_IMODE(st.st_mode) & 0o077):
        raise IsolationError("refusing to remove unsafe root")
    if not p.name.startswith("agrisense-a6-"):
        raise IsolationError("refusing to remove a root not assigned by create_private_root")
    real = _canonical_dir(p, require_private=True)
    shutil.rmtree(real)
    return not real.exists()


def is_contained_path(root: str | os.PathLike, candidate: str | os.PathLike) -> bool:
    """Lexical + resolved containment, rejecting traversal and symlink escape."""
    root_real = Path(os.path.realpath(root))
    raw = os.fspath(candidate)
    if "\x00" in raw:
        return False
    p = Path(raw)
    lexical = p if p.is_absolute() else Path(os.path.abspath(Path.cwd() / p))
    if ".." in Path(raw).parts:
        return False
    try:
        resolved = Path(os.path.realpath(lexical))
        resolved.relative_to(root_real)
    except (OSError, ValueError):
        return False
    if resolved != lexical and lexical.exists():
        return False
    return True


def _validate_db_assignment(private_root: str | os.PathLike, path: str | os.PathLike,
                            *, expect_existing: bool | None = None) -> tuple[Path, Path]:
    """R01-C shared pre-connection validation for every synthetic DB."""
    root = _canonical_dir(private_root)
    db = Path(path)
    if not _literal_components_ok(str(db)):
        raise IsolationError(f"unsafe database path literal: {db}")
    if not is_contained_path(root, db):
        raise IsolationError("database path escapes private root")
    if db.parent != root:
        raise IsolationError("database must be a direct child of the private root")
    st = _lstat_or_none(db)
    if st is not None:
        if stat.S_ISLNK(st.st_mode):
            raise IsolationError("database is a symlink or dangling alias")
        if not stat.S_ISREG(st.st_mode):
            raise IsolationError("database is not a regular file")
        if st.st_uid != os.getuid():
            raise IsolationError("database not owned by current uid")
        if st.st_nlink != 1:
            raise IsolationError(f"database has hardlink aliases (nlink={st.st_nlink})")
        if stat.S_IMODE(st.st_mode) & 0o077:
            raise IsolationError("database permissions too broad")
        if expect_existing is False:
            raise IsolationError("database unexpectedly already exists")
    elif expect_existing is True:
        raise IsolationError("assigned database is missing")
    for suffix in SIDECARS:
        side = Path(str(db) + suffix)
        sst = _lstat_or_none(side)
        if sst is None:
            continue
        if stat.S_ISLNK(sst.st_mode):
            raise IsolationError(f"sidecar is a symlink/dangling alias: {side}")
        if not stat.S_ISREG(sst.st_mode) or sst.st_uid != os.getuid():
            raise IsolationError(f"sidecar is not an owned regular file: {side}")
        if sst.st_nlink != 1:
            raise IsolationError(f"sidecar has hardlink aliases: {side}")
        if not is_contained_path(root, side):
            raise IsolationError(f"sidecar escapes private root: {side}")
    return root, db


def assign_database(private_root: str | os.PathLike, name: str) -> Path:
    """Assign an explicit synthetic database path inside the private root."""
    root = _canonical_dir(private_root)
    if not _SAFE_NAME.fullmatch(name) or name.endswith((".sqlite3-wal", ".sqlite3-shm", ".sqlite3-journal")):
        raise IsolationError(f"unsafe synthetic database name: {name!r}")
    candidate = root / name
    _validate_db_assignment(root, candidate)
    return candidate


def _append_jsonl(path: str | None, record: dict) -> None:
    if not path:
        raise IsolationError("connection audit destination is not configured")
    line = json.dumps(record, sort_keys=True, default=str)
    try:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
            handle.flush()
            os.fsync(handle.fileno())
    except OSError as exc:
        raise IsolationError(f"connection audit persistence failed: {exc}") from exc


def _attest_connection(conn: sqlite3.Connection, expected: Path, private_root: Path) -> dict:
    rows = conn.execute("PRAGMA database_list").fetchall()
    main = [r for r in rows if r[1] == "main"]
    if len(main) != 1:
        raise IsolationError(f"unexpected PRAGMA database_list: {rows!r}")
    actual = Path(main[0][2])
    if actual != expected:
        raise IsolationError(f"actual SQLite main {actual} != assigned {expected}")
    if not is_contained_path(private_root, actual):
        raise IsolationError("actual SQLite main escapes private root")
    st = actual.stat()
    if st.st_uid != os.getuid() or not stat.S_ISREG(st.st_mode):
        raise IsolationError("SQLite main is not an owned regular file")
    fk = conn.execute("PRAGMA foreign_keys").fetchone()[0]
    if fk != 1:
        raise IsolationError("foreign_keys is not enabled on this connection")
    return {
        "database_list": [tuple(r) for r in rows],
        "main_path": str(actual),
        "device": st.st_dev,
        "inode": st.st_ino,
        "uid": st.st_uid,
        "mode": oct(stat.S_IMODE(st.st_mode)),
        "foreign_keys": fk,
        "journal_mode": conn.execute("PRAGMA journal_mode").fetchone()[0],
    }


def _connect_validated(path: str | os.PathLike, private_root: str | os.PathLike, *,
                       journal_mode: str = "DELETE", timeout: float = 5.0,
                       purpose: str = "unspecified", test_identity: str = "unspecified",
                       execution_candidate: str | None = None,
                       expect_existing: bool | None = None) -> tuple[sqlite3.Connection, dict]:
    """R01-C common validated/attested connection for all synthetic opens."""
    root, db = _validate_db_assignment(private_root, path, expect_existing=expect_existing)
    connection_id = f"{os.getpid()}-{time.monotonic_ns()}-{secrets.token_hex(6)}"
    base_record = {
        "execution_candidate": execution_candidate or os.environ.get("A6_EXECUTED_CANDIDATE"),
        "test_identity": test_identity,
        "connection_identity": connection_id,
        "process_identity": {"pid": os.getpid(), "ppid": os.getppid()},
        "connection_purpose": purpose,
        "assigned_private_root": str(root),
        "assigned_database_path": str(db),
        "opened_at_monotonic_ns": time.monotonic_ns(),
    }
    accounting = os.environ.get(ACCOUNTING_ENV)
    attestation_log = os.environ.get(ATTESTATION_ENV)
    # Open-event record is written independently before the connection.
    _append_jsonl(accounting, {**base_record, "event": "open_attempt"})
    # Ensure SQLite-created files and sidecars are owner-only regardless of
    # the caller's ambient umask, then verify actual identity.
    old_umask = os.umask(0o077)
    try:
        conn = sqlite3.connect(str(db), timeout=timeout, isolation_level=None)
    finally:
        os.umask(old_umask)
    try:
        os.chmod(db, 0o600)
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute(f"PRAGMA busy_timeout={int(timeout * 1000)}")
        conn.execute("PRAGMA synchronous=FULL")
        if journal_mode:
            conn.execute(f"PRAGMA journal_mode={journal_mode}")
        att = _attest_connection(conn, db, root)
        if journal_mode and att["journal_mode"].lower() != journal_mode.lower():
            raise IsolationError(f"journal_mode {att['journal_mode']} != {journal_mode}")
        record = {**base_record, "event": "attested_open", **att}
        _append_jsonl(attestation_log, record)
        return conn, record
    except BaseException:
        conn.close()
        raise


def connect_synthetic(path: str | os.PathLike, private_root: str | os.PathLike, *,
                      journal_mode: str = "DELETE", timeout: float = 5.0,
                      purpose: str = "unspecified", test_identity: str = "unspecified",
                      execution_candidate: str | None = None,
                      expect_existing: bool | None = None) -> tuple[sqlite3.Connection, dict]:
    """Backward-compatible name for the common validated connection."""
    return _connect_validated(
        path, private_root, journal_mode=journal_mode, timeout=timeout,
        purpose=purpose, test_identity=test_identity,
        execution_candidate=execution_candidate, expect_existing=expect_existing,
    )


def open_count_from_accounting(path: str | os.PathLike) -> int:
    p = Path(path)
    if not p.exists():
        return 0
    count = 0
    with p.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            if json.loads(line).get("event") == "open_attempt":
                count += 1
    return count


def reconcile_connection_accounting(accounting_path: str | os.PathLike,
                                    attestation_path: str | os.PathLike) -> dict:
    """Reconcile independent open-event records with persisted attestations."""
    def _load(path):
        if path is None:
            return []
        p = Path(path)
        if not p.exists():
            return []
        with p.open(encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]
    opens = [r for r in _load(accounting_path) if r.get("event") == "open_attempt"]
    atts = [r for r in _load(attestation_path) if r.get("event") == "attested_open"]
    open_ids = {r["connection_identity"] for r in opens}
    att_ids = {r["connection_identity"] for r in atts}
    unmatched_connections = sorted(open_ids - att_ids)
    unmatched_attestations = sorted(att_ids - open_ids)
    required = ("execution_candidate", "test_identity", "connection_identity",
                "process_identity", "connection_purpose", "assigned_private_root",
                "assigned_database_path", "main_path", "device", "inode", "uid",
                "mode", "foreign_keys", "journal_mode")
    incomplete = [r["connection_identity"] for r in atts if any(k not in r for k in required)]
    children = [r for r in atts if r.get("process_identity", {}).get("pid") != os.getpid()]
    child_parent_mismatch = [r["connection_identity"] for r in children
                             if r.get("process_identity", {}).get("ppid") != os.getpid()]
    result = {
        "actual_open_attempt_count": len(opens),
        "persisted_attestation_count": len(atts),
        "unmatched_connections": unmatched_connections,
        "unmatched_attestations": unmatched_attestations,
        "incomplete_attestations": incomplete,
        "child_process_attestation_count": len(children),
        "child_process_parent_mismatch": child_parent_mismatch,
        "connection_accounting_result": "PASS" if not unmatched_connections
            and not unmatched_attestations and not incomplete
            and not child_parent_mismatch else "FAIL",
    }
    return result


def metadata_only(path: str | os.PathLike) -> dict:
    """lstat-only observation; never opens or hashes protected content."""
    p = Path(path)
    st = _lstat_or_none(p)
    if st is None:
        return {"path": str(p), "exists": False}
    return {
        "path": str(p), "exists": True, "is_symlink": stat.S_ISLNK(st.st_mode),
        "is_regular": stat.S_ISREG(st.st_mode), "is_directory": stat.S_ISDIR(st.st_mode),
        "mode": oct(stat.S_IMODE(st.st_mode)), "uid": st.st_uid, "size": st.st_size,
        "mtime_ns": st.st_mtime_ns, "inode": st.st_ino, "device": st.st_dev,
    }


def protected_metadata(paths) -> dict:
    return {str(p): metadata_only(p) for p in paths}


def safe_decoy_control(private_root: str | os.PathLike) -> dict:
    """Negative controls using disposable A6-owned decoys (never protected paths)."""
    root = _canonical_dir(private_root)
    outside = root.parent / (root.name + "-outside-decoy")
    if _lstat_or_none(outside) is not None:
        raise IsolationError("decoy collision; refusing to reuse")
    outside.mkdir(mode=0o700)
    try:
        escaped = False
        try:
            assign_database(root, "../" + outside.name + "/escape.sqlite3")
        except IsolationError:
            escaped = True
        traversal_blocked = not is_contained_path(root, outside / "x.sqlite3")
        symlink = root / "decoy-link.sqlite3"
        symlink.symlink_to(outside / "target.sqlite3")
        symlink_blocked = False
        try:
            assign_database(root, "decoy-link.sqlite3")
        except IsolationError:
            symlink_blocked = True
        symlink.unlink()
        return {
            "traversal_rejected": escaped,
            "outside_containment_rejected": traversal_blocked,
            "symlink_rejected": symlink_blocked,
        }
    finally:
        outside.rmdir()


def repository_scope_guard(repo_root: str | os.PathLike, candidate: str | os.PathLike) -> bool:
    """True only for a regular path inside the exact A6 prefix (lexical check)."""
    prefix = PurePosixPath(
        "Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/"
        "AgriSense_Unified_Integration_V2/docs/M3/parallel/A6/"
    )
    rel = PurePosixPath(os.fspath(candidate))
    if rel.is_absolute() or ".." in rel.parts:
        return False
    try:
        rel.relative_to(prefix)
    except ValueError:
        return False
    full = Path(repo_root) / rel
    return not full.is_symlink()