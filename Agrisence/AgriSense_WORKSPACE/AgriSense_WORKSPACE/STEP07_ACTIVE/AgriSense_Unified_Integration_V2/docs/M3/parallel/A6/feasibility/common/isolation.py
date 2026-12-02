"""A6-CP01 private runtime/database isolation controls.

Standard library only. No production application or storage imports.
Fail-closed semantics: any mandatory control failure raises IsolationError.
"""
from __future__ import annotations

import os
import re
import sqlite3
import stat
import tempfile
from pathlib import Path, PurePosixPath

FORBIDDEN_ENV = "AGRISENCE_DB_PATH"
APP_ENV = "AGRISENSE_DB_PATH"
_SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z")
SIDECARS = ("-wal", "-shm", "-journal")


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


def _canonical_dir(path: str | os.PathLike, *, require_private: bool = True) -> Path:
    p = Path(path)
    if p.is_symlink():
        raise IsolationError(f"symlink directory rejected: {p}")
    real = Path(os.path.realpath(p))
    if real != p:
        raise IsolationError(f"non-canonical directory alias rejected: {p} -> {real}")
    if not real.is_dir():
        raise IsolationError(f"not a directory: {real}")
    if require_private:
        st = real.stat()
        if st.st_uid != os.getuid():
            raise IsolationError(f"private root not owned by current uid: {real}")
        if stat.S_IMODE(st.st_mode) & 0o077:
            raise IsolationError(f"private root permissions too broad: {oct(stat.S_IMODE(st.st_mode))}")
    return real


def create_private_root(base: str | None = None) -> Path:
    """Create a private 0700 A6-owned disposable root with a canonical path."""
    parent = Path(base) if base else Path(tempfile.gettempdir())
    parent = _canonical_dir(parent, require_private=False)
    if not os.access(parent, os.W_OK | os.X_OK):
        raise IsolationError(f"private-root parent is not writable: {parent}")
    root = Path(tempfile.mkdtemp(prefix="agrisense-a6-", dir=str(parent)))
    os.chmod(root, 0o700)
    return _canonical_dir(root)


def is_contained_path(root: str | os.PathLike, candidate: str | os.PathLike) -> bool:
    """Lexical + resolved containment, rejecting traversal and symlink escape."""
    root_real = Path(os.path.realpath(root))
    raw = os.fspath(candidate)
    if "\x00" in raw:
        return False
    p = Path(raw)
    if p.is_absolute():
        lexical = p
    else:
        lexical = Path(os.path.abspath(Path.cwd() / p))
    if ".." in Path(raw).parts:
        return False
    try:
        resolved = Path(os.path.realpath(lexical))
        resolved.relative_to(root_real)
    except (OSError, ValueError):
        return False
    # Existing symlink components are rejected: resolved must equal lexical
    # for a not-yet-created file whose parent is the canonical private root.
    if resolved != lexical and lexical.exists():
        return False
    return True


def assign_database(private_root: str | os.PathLike, name: str) -> Path:
    """Assign an explicit synthetic database path inside the private root."""
    root = _canonical_dir(private_root)
    if not _SAFE_NAME.fullmatch(name) or name.endswith((".sqlite3-wal", ".sqlite3-shm", ".sqlite3-journal")):
        raise IsolationError(f"unsafe synthetic database name: {name!r}")
    candidate = root / name
    if candidate.is_symlink():
        raise IsolationError("database candidate is a symlink")
    if not is_contained_path(root, candidate):
        raise IsolationError("database candidate escapes private root")
    for suffix in SIDECARS:
        side = Path(str(candidate) + suffix)
        if side.is_symlink() or not is_contained_path(root, side):
            raise IsolationError(f"sidecar containment failure: {side}")
    if candidate.exists() and not candidate.is_file():
        raise IsolationError("database candidate is not a regular file")
    return candidate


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


def connect_synthetic(path: str | os.PathLike, private_root: str | os.PathLike,
                      *, journal_mode: str = "DELETE", timeout: float = 5.0) -> tuple[sqlite3.Connection, dict]:
    """Open an assigned synthetic DB with FK enforcement and durable attestation."""
    root = _canonical_dir(private_root)
    db = Path(path)
    if not is_contained_path(root, db):
        raise IsolationError("connection path not contained in private root")
    if db.is_symlink():
        raise IsolationError("connection path is a symlink")
    conn = sqlite3.connect(str(db), timeout=timeout, isolation_level=None)
    try:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute(f"PRAGMA busy_timeout={int(timeout * 1000)}")
        conn.execute("PRAGMA synchronous=FULL")
        if journal_mode:
            conn.execute(f"PRAGMA journal_mode={journal_mode}")
        att = _attest_connection(conn, db, root)
        return conn, att
    except BaseException:
        conn.close()
        raise


def metadata_only(path: str | os.PathLike) -> dict:
    """lstat-only observation; never opens or hashes protected content."""
    p = Path(path)
    try:
        st = p.lstat()
    except FileNotFoundError:
        return {"path": str(p), "exists": False}
    return {
        "path": str(p),
        "exists": True,
        "is_symlink": p.is_symlink(),
        "mode": oct(stat.S_IMODE(st.st_mode)),
        "uid": st.st_uid,
        "size": st.st_size,
        "mtime_ns": st.st_mtime_ns,
        "inode": st.st_ino,
        "device": st.st_dev,
    }


def protected_metadata(paths) -> dict:
    return {str(p): metadata_only(p) for p in paths}


def safe_decoy_control(private_root: str | os.PathLike) -> dict:
    """Negative controls using disposable A6-owned decoys (never protected paths)."""
    root = _canonical_dir(private_root)
    outside = root.parent / (root.name + "-outside-decoy")
    if outside.exists() or outside.is_symlink():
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
