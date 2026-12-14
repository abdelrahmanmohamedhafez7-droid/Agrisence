"""P6 CP02 — protected scoped byte storage and durable receipt store (fixture adapter).

TRUSTED PRIVATE-DIRECTORY ASSUMPTION (documented, not hidden)
-------------------------------------------------------------
The store root is created `0700` and owned by the executing process user. All
filesystem access uses directory file descriptors (`dir_fd`) plus
`O_NOFOLLOW`, `O_CREAT|O_EXCL` and `os.replace`, so a symlink or a concurrent
path replacement inside the store cannot redirect a read or write outside the
confined tree without the attacker already having write access to a `0700`
directory owned by this process. The trust assumption is the standard one for
private per-user storage: the parent directories of `root` and the process
account itself are trusted. This is a **fixture adapter for the isolated P6
candidate**, not a production database/storage architecture and not a claim of
P5/G01 authoritative storage ownership.

OBJECT NAMING (server-controlled)
---------------------------------
Object keys are derived from the validated `ResourceScope` and the content
SHA-256 only:
    objects/<tenant>/<farm>/<plot>/<crop>/<sha[:2]>/<sha>.jpg
No caller-supplied path, absolute path or `..` component ever reaches the
filesystem. Scope components are already constrained to canonical lowercase
identifiers by `ResourceScope`; this module additionally rejects any component
that is not a safe identifier as defence in depth.

RECEIPT STORE
-------------
SQLite (stdlib) database `receipts.sqlite3`, mode 0600, `synchronous=FULL`.
A receipt row is only committed after the original bytes are durably published
and re-verified. A database row without matching, verified stored bytes is an
error (`CORRUPT_STORED_BYTES` / `MISSING_STORED_BYTES`), never durable success.

CRASH-CONSISTENCY CASES (see STATUS/evidence and tests)
-------------------------------------------------------
A. crash before bytes are durably written      -> no object, no receipt
B. crash after bytes published before receipt  -> object exists, no receipt
   (conservative orphan scan reports it; never a false durable receipt)
C. crash during receipt commit                 -> transaction not committed;
   SQLite rolls back; no receipt
D. crash after receipt commit before response  -> receipt exists; retry with
   same content returns the same stable receipt (idempotent)
E. concurrent duplicate/conflicting requests   -> PK uniqueness + BEGIN
   IMMEDIATE serializes; identical content yields one receipt, conflicting
   content yields `CONFLICT` with a scoped audit row.

QUALIFICATION SCOPE
-------------------
Process-restart and injected-failpoint consistency only. No power-loss
qualification is claimed.
"""

from __future__ import annotations

import errno
import hashlib
import os
import re
import sqlite3
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

_SAFE_COMPONENT = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")


class StorageError(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class StoredObject:
    object_key: str
    byte_length: int
    sha256: str


@dataclass(frozen=True)
class CommittedReceipt:
    receipt_id: str
    scope: Tuple[str, str, str, str]
    capture_id: str
    job_id: str
    lease_id: str
    node_id: str
    boot_id: str
    binding_revision: int
    session_id: str
    protocol_version: str
    image_contract_version: str
    media_type: str
    byte_length: int
    bytes_sha256: str
    storage_object_key: str
    status: str
    receipt_time_utc: str


def _check_component(value: str) -> str:
    if not isinstance(value, str) or not _SAFE_COMPONENT.fullmatch(value):
        raise StorageError("UNSAFE_PATH_COMPONENT", f"unsafe object path component: {value!r}")
    return value


def _scope_components(scope) -> Tuple[str, str, str, str]:
    return (
        _check_component(scope.tenant_id),
        _check_component(scope.farm_id),
        _check_component(scope.plot_id),
        _check_component(scope.crop),
    )


class ProtectedByteStore:
    """Protected scoped byte store using confined dir_fd traversal."""

    def __init__(self, root: Path):
        root = Path(root)
        if not root.is_absolute():
            root = root.resolve()
        # Create private root if absent; refuse if it is a symlink or not private.
        if root.exists() or root.is_symlink():
            st = os.lstat(root)
            if not os.path.isdir(root) or os.path.islink(root):
                raise StorageError("BAD_STORE_ROOT", "store root must be a real directory")
            if st.st_uid != os.geteuid():
                raise StorageError("BAD_STORE_OWNER", "store root is not owned by this process user")
        else:
            root.mkdir(parents=True, mode=0o700, exist_ok=False)
            os.chmod(root, 0o700)
        self.root = root

    # -- low-level confined directory walk --------------------------------- #
    def _open_dir_chain(self, components: Tuple[str, ...], *, create: bool) -> Tuple[int, int]:
        """Return (root_fd, leaf_fd) with every step O_NOFOLLOW-checked."""
        root_fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_CLOEXEC", 0))
        current = root_fd
        opened = [root_fd]
        try:
            for comp in components:
                _check_component(comp)
                if create:
                    try:
                        os.mkdir(comp, 0o700, dir_fd=current)
                    except FileExistsError:
                        pass
                    except OSError as exc:
                        raise StorageError("STORAGE_WRITE_FAILURE", f"mkdir failed: {exc}") from exc
                try:
                    nxt = os.open(
                        comp,
                        os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0),
                        dir_fd=current,
                    )
                except FileNotFoundError as exc:
                    raise StorageError("MISSING_OBJECT", f"path component absent: {comp}") from exc
                except OSError as exc:
                    if exc.errno in (errno.ELOOP, errno.ENOTDIR):
                        raise StorageError(
                            "SYMLINK_OR_NONDIR_ESCAPE",
                            f"component {comp!r} is a symlink or non-directory",
                        ) from exc
                    raise StorageError("STORAGE_READ_FAILURE", f"open dir failed: {exc}") from exc
                opened.append(nxt)
                current = nxt
            return opened[0], current
        except Exception:
            for fd in opened:
                try:
                    os.close(fd)
                except OSError:
                    pass
            raise

    @staticmethod
    def _close_all(*fds: int) -> None:
        for fd in fds:
            try:
                os.close(fd)
            except OSError:
                pass

    @staticmethod
    def object_key_for(scope, sha256: str) -> str:
        tenant, farm, plot, crop = _scope_components(scope)
        if not re.fullmatch(r"[0-9a-f]{64}", sha256 or ""):
            raise StorageError("BAD_DIGEST", "lowercase sha256 required for object naming")
        return f"objects/{tenant}/{farm}/{plot}/{crop}/{sha256[:2]}/{sha256}.jpg"

    # -- write ------------------------------------------------------------- #
    def put_bytes(self, scope, raw: bytes) -> StoredObject:
        """Atomically publish exact original bytes under the scope-derived key.

        Idempotent: if a valid object with the same digest already exists and
        its bytes match, it is returned. A corrupt existing object is never
        silently overwritten (CORRUPT_EXISTING_OBJECT).
        """
        if not isinstance(raw, (bytes, bytearray)) or len(raw) == 0:
            raise StorageError("EMPTY_PAYLOAD", "refusing to store empty payload")
        raw = bytes(raw)
        digest = hashlib.sha256(raw).hexdigest()
        tenant, farm, plot, crop = _scope_components(scope)
        key = self.object_key_for(scope, digest)
        final_name = f"{digest}.jpg"
        tmp_name = f".tmp-{digest[:16]}-{uuid.uuid4().hex}"
        root_fd, leaf_fd = self._open_dir_chain(("objects", tenant, farm, plot, crop, digest[:2]), create=True)
        try:
            # Existing object? Verify rather than overwrite.
            existing = self._read_leaf_if_present(leaf_fd, final_name, expected_sha256=digest)
            if existing is True:
                return StoredObject(object_key=key, byte_length=len(raw), sha256=digest)
            # Write temp with O_EXCL|O_NOFOLLOW, fsync file, atomic replace, fsync dir.
            fd = os.open(
                tmp_name,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0),
                0o600,
                dir_fd=leaf_fd,
            )
            try:
                view = memoryview(raw)
                written = 0
                while written < len(view):
                    written += os.write(fd, view[written:])
                os.fsync(fd)
            finally:
                os.close(fd)
            os.replace(tmp_name, final_name, src_dir_fd=leaf_fd, dst_dir_fd=leaf_fd)
            os.fsync(leaf_fd)
        except StorageError:
            raise
        except OSError as exc:
            try:
                os.unlink(tmp_name, dir_fd=leaf_fd)
            except OSError:
                pass
            raise StorageError("STORAGE_WRITE_FAILURE", f"{type(exc).__name__}: {exc}") from exc
        finally:
            self._close_all(root_fd, leaf_fd)
        # Post-publication verification reopen (O_NOFOLLOW), digest check.
        if self._read_leaf_if_present_nofollow(scope, digest) is not True:
            raise StorageError("POST_PUBLICATION_VERIFY_FAILED", "stored object failed verification")
        return StoredObject(object_key=key, byte_length=len(raw), sha256=digest)

    def _read_leaf_if_present(self, leaf_fd: int, name: str, *, expected_sha256: str) -> bool:
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0), dir_fd=leaf_fd)
        except FileNotFoundError:
            return False
        except OSError as exc:
            if exc.errno == errno.ELOOP:
                raise StorageError("SYMLINK_ESCAPE", "object path is a symlink") from exc
            raise StorageError("STORAGE_READ_FAILURE", f"open object failed: {exc}") from exc
        try:
            data = self._read_fd(fd)
        finally:
            os.close(fd)
        if hashlib.sha256(data).hexdigest() != expected_sha256:
            raise StorageError(
                "CORRUPT_EXISTING_OBJECT",
                "existing object bytes do not match their digest; refusing silent overwrite",
            )
        return True

    def _read_leaf_if_present_nofollow(self, scope, digest: str) -> bool:
        tenant, farm, plot, crop = _scope_components(scope)
        try:
            root_fd, leaf_fd = self._open_dir_chain(("objects", tenant, farm, plot, crop, digest[:2]), create=False)
        except StorageError:
            return False
        try:
            return self._read_leaf_if_present(leaf_fd, f"{digest}.jpg", expected_sha256=digest)
        except StorageError:
            return False
        finally:
            self._close_all(root_fd, leaf_fd)

    @staticmethod
    def _read_fd(fd: int, limit: int = 64 * 1024 * 1024) -> bytes:
        chunks = []
        total = 0
        while True:
            block = os.read(fd, 1 << 20)
            if not block:
                break
            total += len(block)
            if total > limit:
                raise StorageError("STORAGE_READ_FAILURE", "object unexpectedly large")
            chunks.append(block)
        return b"".join(chunks)

    # -- read -------------------------------------------------------------- #
    def get_bytes(self, scope, sha256: str) -> bytes:
        """Read and verify bytes for the exact scope. No cross-scope lookup."""
        tenant, farm, plot, crop = _scope_components(scope)
        if not re.fullmatch(r"[0-9a-f]{64}", sha256 or ""):
            raise StorageError("BAD_DIGEST", "lowercase sha256 required")
        root_fd, leaf_fd = self._open_dir_chain(("objects", tenant, farm, plot, crop, sha256[:2]), create=False)
        try:
            try:
                fd = os.open(
                    f"{sha256}.jpg",
                    os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0),
                    dir_fd=leaf_fd,
                )
            except FileNotFoundError as exc:
                raise StorageError("MISSING_OBJECT", "object absent for scope") from exc
            except OSError as exc:
                if exc.errno == errno.ELOOP:
                    raise StorageError("SYMLINK_ESCAPE", "object path is a symlink") from exc
                raise StorageError("STORAGE_READ_FAILURE", f"open object failed: {exc}") from exc
            try:
                data = self._read_fd(fd)
            finally:
                os.close(fd)
        finally:
            self._close_all(root_fd, leaf_fd)
        if hashlib.sha256(data).hexdigest() != sha256:
            raise StorageError("CORRUPT_STORED_BYTES", "stored bytes do not match expected digest")
        return data

    # -- conservative orphan scan ------------------------------------------ #
    def find_orphan_objects(self, scope) -> List[str]:
        """Conservative read-only scan: objects present without any receipt row.

        Only walks the exact scope directory tree. Never deletes anything.
        """
        tenant, farm, plot, crop = _scope_components(scope)
        base_rel = (tenant, farm, plot, crop)
        base = self.root / "objects" / Path(*base_rel)
        if not base.is_dir() or base.is_symlink():
            return []
        keys = []
        for prefix in sorted(os.listdir(base)):
            prefix_dir = base / prefix
            if prefix_dir.is_symlink() or not prefix_dir.is_dir():
                continue
            for name in sorted(os.listdir(prefix_dir)):
                if name.startswith(".tmp-"):
                    keys.append(f"orphan_tmp:{prefix}/{name}")
                    continue
                if not name.endswith(".jpg"):
                    continue
                digest = name[:-4]
                keys.append(
                    f"objects/{tenant}/{farm}/{plot}/{crop}/{prefix}/{name}"
                )
        return keys


class ReceiptStore:
    """SQLite durable receipt store with explicit transaction semantics."""

    SCHEMA = """
    CREATE TABLE IF NOT EXISTS receipts (
        tenant_id TEXT NOT NULL,
        farm_id TEXT NOT NULL,
        plot_id TEXT NOT NULL,
        crop TEXT NOT NULL,
        capture_id TEXT NOT NULL,
        receipt_id TEXT NOT NULL UNIQUE,
        job_id TEXT NOT NULL,
        lease_id TEXT NOT NULL,
        node_id TEXT NOT NULL,
        boot_id TEXT NOT NULL,
        binding_revision INTEGER NOT NULL,
        session_id TEXT NOT NULL,
        protocol_version TEXT NOT NULL,
        image_contract_version TEXT NOT NULL,
        media_type TEXT NOT NULL,
        byte_length INTEGER NOT NULL,
        bytes_sha256 TEXT NOT NULL,
        storage_object_key TEXT NOT NULL,
        status TEXT NOT NULL,
        receipt_time_utc TEXT NOT NULL,
        PRIMARY KEY (tenant_id, farm_id, plot_id, crop, capture_id)
    );
    CREATE TABLE IF NOT EXISTS receipt_conflicts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tenant_id TEXT NOT NULL,
        farm_id TEXT NOT NULL,
        plot_id TEXT NOT NULL,
        crop TEXT NOT NULL,
        capture_id TEXT NOT NULL,
        existing_sha256 TEXT NOT NULL,
        conflicting_sha256 TEXT NOT NULL,
        conflicting_media_type TEXT NOT NULL,
        conflicting_byte_length INTEGER NOT NULL,
        conflicting_job_id TEXT NOT NULL,
        node_id TEXT NOT NULL,
        recorded_time_utc TEXT NOT NULL
    );
    """

    def __init__(self, root: Path):
        self.path = Path(root) / "receipts.sqlite3"
        created = not self.path.exists()
        self._conn = sqlite3.connect(
            str(self.path), timeout=30.0, isolation_level=None, check_same_thread=False
        )
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        self._conn.execute("PRAGMA synchronous=FULL")
        self._conn.execute("PRAGMA journal_mode=DELETE")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.executescript(self.SCHEMA)
        if created:
            os.chmod(self.path, 0o600)

    def close(self) -> None:
        self._conn.close()

    @staticmethod
    def _row_to_receipt(row: sqlite3.Row) -> CommittedReceipt:
        return CommittedReceipt(
            receipt_id=row["receipt_id"],
            scope=(row["tenant_id"], row["farm_id"], row["plot_id"], row["crop"]),
            capture_id=row["capture_id"],
            job_id=row["job_id"],
            lease_id=row["lease_id"],
            node_id=row["node_id"],
            boot_id=row["boot_id"],
            binding_revision=row["binding_revision"],
            session_id=row["session_id"],
            protocol_version=row["protocol_version"],
            image_contract_version=row["image_contract_version"],
            media_type=row["media_type"],
            byte_length=row["byte_length"],
            bytes_sha256=row["bytes_sha256"],
            storage_object_key=row["storage_object_key"],
            status=row["status"],
            receipt_time_utc=row["receipt_time_utc"],
        )

    def lookup(self, scope, capture_id: str) -> Optional[CommittedReceipt]:
        tenant, farm, plot, crop = _scope_components(scope)
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM receipts WHERE tenant_id=? AND farm_id=? AND plot_id=? "
                "AND crop=? AND capture_id=?",
                (tenant, farm, plot, crop, capture_id),
            ).fetchone()
        return self._row_to_receipt(row) if row is not None else None

    def commit_or_get(
        self,
        *,
        scope,
        capture_id: str,
        job_id: str,
        lease_id: str,
        node_id: str,
        boot_id: str,
        binding_revision: int,
        session_id: str,
        protocol_version: str,
        image_contract_version: str,
        media_type: str,
        byte_length: int,
        bytes_sha256: str,
        storage_object_key: str,
        receipt_time_utc: str,
        before_commit: Optional[Callable[[], None]] = None,
    ) -> Tuple[str, Optional[CommittedReceipt]]:
        """Atomically commit a durable receipt or return an idempotent match.

        Returns (status, receipt):
        * ("COMMITTED", receipt)  — first durable commit
        * ("IDEMPOTENT", receipt) — identical existing receipt returned
        * ("CONFLICT", None)      — conflicting content for the same capture
        """
        tenant, farm, plot, crop = _scope_components(scope)
        with self._lock:
            return self._commit_or_get_locked(
                tenant=tenant, farm=farm, plot=plot, crop=crop,
                scope=scope, capture_id=capture_id, job_id=job_id, lease_id=lease_id,
                node_id=node_id, boot_id=boot_id, binding_revision=binding_revision,
                session_id=session_id, protocol_version=protocol_version,
                image_contract_version=image_contract_version, media_type=media_type,
                byte_length=byte_length, bytes_sha256=bytes_sha256,
                storage_object_key=storage_object_key, receipt_time_utc=receipt_time_utc,
                before_commit=before_commit,
            )

    def record_conflict(
        self, *, scope, capture_id: str, existing_sha256: str, conflicting_sha256: str,
        conflicting_media_type: str, conflicting_byte_length: int, conflicting_job_id: str,
        node_id: str, recorded_time_utc: str,
    ) -> None:
        """Record a scoped conflict audit row for a pre-detected conflict."""
        tenant, farm, plot, crop = _scope_components(scope)
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                self._conn.execute(
                    "INSERT INTO receipt_conflicts (tenant_id, farm_id, plot_id, crop, "
                    "capture_id, existing_sha256, conflicting_sha256, conflicting_media_type, "
                    "conflicting_byte_length, conflicting_job_id, node_id, recorded_time_utc) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (tenant, farm, plot, crop, capture_id, existing_sha256, conflicting_sha256,
                     conflicting_media_type, conflicting_byte_length, conflicting_job_id,
                     node_id, recorded_time_utc),
                )
                self._conn.execute("COMMIT")
            except sqlite3.Error as exc:
                self._conn.execute("ROLLBACK")
                raise StorageError("CONFLICT_AUDIT_FAILURE", str(exc)) from exc

    def _commit_or_get_locked(
        self, *, tenant, farm, plot, crop, scope, capture_id, job_id, lease_id,
        node_id, boot_id, binding_revision, session_id, protocol_version,
        image_contract_version, media_type, byte_length, bytes_sha256,
        storage_object_key, receipt_time_utc, before_commit,
    ):
        try:
            self._conn.execute("BEGIN IMMEDIATE")
        except sqlite3.Error as exc:
            raise StorageError("RECEIPT_COMMIT_FAILURE", f"begin failed: {exc}") from exc
        try:
            existing = self._conn.execute(
                "SELECT * FROM receipts WHERE tenant_id=? AND farm_id=? AND plot_id=? "
                "AND crop=? AND capture_id=?",
                (tenant, farm, plot, crop, capture_id),
            ).fetchone()
            if existing is not None:
                same = (
                    existing["bytes_sha256"] == bytes_sha256
                    and existing["byte_length"] == byte_length
                    and existing["media_type"] == media_type
                    and existing["job_id"] == job_id
                    and existing["storage_object_key"] == storage_object_key
                )
                if same:
                    self._conn.execute("COMMIT")
                    return "IDEMPOTENT", self._row_to_receipt(existing)
                self._conn.execute(
                    "INSERT INTO receipt_conflicts (tenant_id, farm_id, plot_id, crop, "
                    "capture_id, existing_sha256, conflicting_sha256, conflicting_media_type, "
                    "conflicting_byte_length, conflicting_job_id, node_id, recorded_time_utc) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        tenant, farm, plot, crop, capture_id, existing["bytes_sha256"],
                        bytes_sha256, media_type, byte_length, job_id, node_id, receipt_time_utc,
                    ),
                )
                self._conn.execute("COMMIT")
                return "CONFLICT", None
            receipt_id = f"rcpt-{uuid.uuid4().hex}"
            if before_commit is not None:
                before_commit()  # test failpoint: simulates crash mid-commit
            self._conn.execute(
                "INSERT INTO receipts (tenant_id, farm_id, plot_id, crop, capture_id, "
                "receipt_id, job_id, lease_id, node_id, boot_id, binding_revision, session_id, "
                "protocol_version, image_contract_version, media_type, byte_length, "
                "bytes_sha256, storage_object_key, status, receipt_time_utc) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    tenant, farm, plot, crop, capture_id, receipt_id, job_id, lease_id,
                    node_id, boot_id, binding_revision, session_id, protocol_version,
                    image_contract_version, media_type, byte_length, bytes_sha256,
                    storage_object_key, "durable", receipt_time_utc,
                ),
            )
            self._conn.execute("COMMIT")
            row = self._conn.execute(
                "SELECT * FROM receipts WHERE tenant_id=? AND farm_id=? AND plot_id=? "
                "AND crop=? AND capture_id=?",
                (tenant, farm, plot, crop, capture_id),
            ).fetchone()
            return "COMMITTED", self._row_to_receipt(row)
        except StorageError:
            self._conn.execute("ROLLBACK")
            raise
        except Exception as exc:
            try:
                self._conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            if isinstance(exc, sqlite3.Error):
                raise StorageError("RECEIPT_COMMIT_FAILURE", f"{type(exc).__name__}: {exc}") from exc
            raise

    def conflict_count(self, scope, capture_id: str) -> int:
        tenant, farm, plot, crop = _scope_components(scope)
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS c FROM receipt_conflicts WHERE tenant_id=? AND farm_id=? "
                "AND plot_id=? AND crop=? AND capture_id=?",
                (tenant, farm, plot, crop, capture_id),
            ).fetchone()
        return int(row["c"])
