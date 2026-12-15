"""P6 CP02-CORRECTIVE — protected scoped byte storage and durable receipt store.

TRUSTED PRIVATE-DIRECTORY ASSUMPTION (documented, not hidden)
-------------------------------------------------------------
The store root MUST already be a real directory with mode **exactly 0700**
owned by the executing process user; a pre-existing root with looser
permissions, a different owner, or a symlink/non-directory type is **refused**
(P6-R06). The store never silently `chmod`s a caller-supplied directory: when
the root is absent it is created with mode 0700 and then *verified*; if the
result is not exactly 0700 (e.g. hostile umask) initialization fails.

All filesystem access uses directory file descriptors (`dir_fd`) plus
`O_NOFOLLOW`, `O_DIRECTORY`, `O_CLOEXEC` and `os.replace`, so a symlink or a
concurrent path replacement inside the store cannot redirect a read or write
outside the confined tree without the attacker already having write access to a
0700 directory owned by this process. The parent directories of `root` and the
process account itself are trusted. Every descendant directory traversed is
validated (`fstat` after `O_NOFOLLOW` open: real directory, owner == euid, mode
exactly 0700), every stored object is validated (regular file, owner == euid,
mode exactly 0600), and every intermediate directory fd is closed on both
success and failure paths (`_open_dir_chain`, P6-R06 fd-leak correction).

Root identity binding (P6-R06): initialization records `(st_dev, st_ino)` of the
root directory; every later traversal re-opens the root with `O_NOFOLLOW` and
verifies the identity still matches, so swapping the root path after
initialization (`STORE_ROOT_REPLACED`) is refused.

This is a **fixture adapter for the isolated P6 candidate**, not a production
database/storage architecture and not a claim of P5/G01 authoritative storage
ownership.

OBJECT NAMING (server-controlled)
---------------------------------
Object keys are derived from the validated `ResourceScope` and the content
SHA-256 only:
    objects/<tenant>/<farm>/<plot>/<crop>/<sha[:2]>/<sha>.jpg
No caller-supplied path, absolute path or `..` component ever reaches the
filesystem. Scope components are already constrained to canonical lowercase
identifiers by `ResourceScope`; this module additionally rejects any component
that is not a safe identifier as defence in depth.

RECEIPT IDENTITY POLICY (P6-R05 — ONE policy shared by every surface)
---------------------------------------------------------------------
Idempotence is decided by a single comparison policy (`RECEIPT_IDENTITY_FIELDS`
/ `identities_match`) across: the service pre-check, the in-transaction check
(races), the idempotent retry result verification, the authoritative scoped
read, and the CP03 handoff revalidation list. Identity fields:

    scope, capture_id, job_id, node_id, boot_id, binding_revision,
    protocol_version, image_contract_version, media_type, byte_length,
    bytes_sha256, storage_object_key

`lease_id`, `session_id`, `receipt_id` and `receipt_time_utc` are NOT identity
fields (lease renewal + session reconnect stay idempotent; see the PROPOSED
semantics note in `p6_capture_admission.py` and the packet docs).

RECEIPT STORE
-------------
SQLite (stdlib) database `receipts.sqlite3`, mode 0600, `synchronous=FULL`.
The database path, and any SQLite sidecar (`-journal`, `-wal`, `-shm`), is
refused when it is a symlink, a non-regular file, owned by another user, or
has permissions other than 0600 (P6-R06). The DB file is created with
`O_CREAT|O_EXCL|O_NOFOLLOW` at mode 0600 and its `(st_dev, st_ino)` identity is
bound before SQLite opens it and re-verified after.

A receipt row is only committed after the original bytes are durably published
and re-verified. A database row without matching, verified stored bytes is an
error (`CORRUPT_STORED_BYTES` / `MISSING_OBJECT`), never durable success.

COMMIT BOUNDARY (P6-R08)
------------------------
`commit_or_get(..., precommit_check=...)` runs the caller's final admission
revalidation *inside* the `BEGIN IMMEDIATE` transaction immediately before the
receipt row is inserted. A refusal rolls the transaction back (no receipt).
`before_commit` / `after_insert` are documented test-only failpoints used to
reproduce crash consistency (in-process or from separate worker processes,
P6-R09).

QUALIFICATION SCOPE
-------------------
Process-restart and failpoint consistency only. No power-loss qualification is
claimed.
"""

from __future__ import annotations

import errno
import hashlib
import os
import re
import sqlite3
import stat
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

_SAFE_COMPONENT = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")

STORE_DIR_MODE = 0o700
OBJECT_FILE_MODE = 0o600
RECEIPT_DB_MODE = 0o600

_O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_O_CLOEXEC = getattr(os, "O_CLOEXEC", 0)
_O_NONBLOCK = getattr(os, "O_NONBLOCK", 0)

#: Receipt identity policy version (P6-R05).
RECEIPT_IDENTITY_POLICY_VERSION = "p6-receipt-identity/1.0"
#: Ordered identity fields; the first differing field names the conflict.
RECEIPT_IDENTITY_FIELDS: Tuple[str, ...] = (
    "scope",
    "capture_id",
    "job_id",
    "node_id",
    "boot_id",
    "binding_revision",
    "protocol_version",
    "image_contract_version",
    "media_type",
    "byte_length",
    "bytes_sha256",
    "storage_object_key",
)


def _current_euid() -> int:
    """Indirection so tests can simulate a foreign owner deterministically."""
    return os.geteuid()


class StorageError(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


class ReceiptPrecommitRefused(Exception):
    """Final commit-boundary revalidation refused (transaction rolled back)."""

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


# --------------------------------------------------------------------------- #
# Receipt identity comparison policy (P6-R05 — single policy)
# --------------------------------------------------------------------------- #
def _scope_tuple(scope) -> Tuple[str, str, str, str]:
    if hasattr(scope, "as_tuple"):
        scope = scope.as_tuple()
    return tuple(scope)  # type: ignore[return-value]


def request_identity(
    *,
    scope,
    capture_id: str,
    job_id: str,
    node_id: str,
    boot_id: str,
    binding_revision: int,
    protocol_version: str,
    image_contract_version: str,
    media_type: str,
    byte_length: int,
    bytes_sha256: str,
    storage_object_key: str,
) -> Dict[str, object]:
    """Build the canonical receipt identity from a commit/read request."""
    return {
        "scope": _scope_tuple(scope),
        "capture_id": capture_id,
        "job_id": job_id,
        "node_id": node_id,
        "boot_id": boot_id,
        "binding_revision": binding_revision,
        "protocol_version": protocol_version,
        "image_contract_version": image_contract_version,
        "media_type": media_type,
        "byte_length": byte_length,
        "bytes_sha256": bytes_sha256,
        "storage_object_key": storage_object_key,
    }


def receipt_identity_of(receipt: CommittedReceipt) -> Dict[str, object]:
    """Build the canonical receipt identity from a stored/committed receipt."""
    return request_identity(
        scope=receipt.scope,
        capture_id=receipt.capture_id,
        job_id=receipt.job_id,
        node_id=receipt.node_id,
        boot_id=receipt.boot_id,
        binding_revision=receipt.binding_revision,
        protocol_version=receipt.protocol_version,
        image_contract_version=receipt.image_contract_version,
        media_type=receipt.media_type,
        byte_length=receipt.byte_length,
        bytes_sha256=receipt.bytes_sha256,
        storage_object_key=receipt.storage_object_key,
    )


def identity_mismatch_fields(a: Mapping[str, object], b: Mapping[str, object]) -> Tuple[str, ...]:
    """Return EVERY differing identity field name, in policy order.

    This is THE comparison policy for P6-R05: every surface (service pre-check,
    in-transaction check, retry result, scoped read, CP03 handoff) compares
    identities through these functions, never through ad-hoc field lists.

    P6-R14 (Directive 06): the comparison is derived STRICTLY from
    `RECEIPT_IDENTITY_FIELDS`. Fields outside the policy (lease_id,
    authority_id, receipt status) are NOT receipt identity and never
    participate — in either direction (they can neither authorize nor refuse).
    """
    fields: List[str] = []
    for field in RECEIPT_IDENTITY_FIELDS:
        if field not in a or field not in b:
            fields.append(field)
            continue
        left, right = a[field], b[field]
        if field == "scope":
            try:
                if _scope_tuple(left) != _scope_tuple(right):
                    fields.append(field)
            except TypeError:
                fields.append(field)
            continue
        if left != right:
            fields.append(field)
    return tuple(fields)


def identity_mismatch_field(a: Mapping[str, object], b: Mapping[str, object]) -> str:
    """Return the first differing identity field name, or '' when identical."""
    mismatches = identity_mismatch_fields(a, b)
    return mismatches[0] if mismatches else ""


def identities_match(a: Mapping[str, object], b: Mapping[str, object]) -> Tuple[bool, str]:
    """Return (match, first_mismatch_field)."""
    field = identity_mismatch_field(a, b)
    return (field == "", field)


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


def _validate_private_directory(st: os.stat_result, *, what: str, code_prefix: str) -> None:
    """Validate a directory stat: real dir, owner == euid, mode exactly 0700."""
    if not stat.S_ISDIR(st.st_mode):
        raise StorageError(f"{code_prefix}_TYPE", f"{what} must be a real directory")
    if st.st_uid != _current_euid():
        raise StorageError(f"{code_prefix}_OWNER", f"{what} is not owned by this process user")
    if stat.S_IMODE(st.st_mode) != STORE_DIR_MODE:
        raise StorageError(
            f"{code_prefix}_PERMISSIONS",
            f"{what} mode {oct(stat.S_IMODE(st.st_mode))} != {oct(STORE_DIR_MODE)}",
        )


def _validate_store_root_dir(path: Path) -> os.stat_result:
    """Validate an existing store root (no symlink, private, owned)."""
    try:
        st = os.lstat(path)
    except FileNotFoundError as exc:
        raise StorageError("BAD_STORE_ROOT", "store root does not exist") from exc
    except OSError as exc:
        raise StorageError("BAD_STORE_ROOT", f"cannot stat store root: {exc}") from exc
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        raise StorageError("BAD_STORE_ROOT", "store root must be a real directory")
    if st.st_uid != _current_euid():
        raise StorageError("BAD_STORE_OWNER", "store root is not owned by this process user")
    if stat.S_IMODE(st.st_mode) != STORE_DIR_MODE:
        raise StorageError(
            "BAD_STORE_PERMISSIONS",
            f"store root mode {oct(stat.S_IMODE(st.st_mode))} != {oct(STORE_DIR_MODE)}",
        )
    return st


class ProtectedByteStore:
    """Protected scoped byte store using confined dir_fd traversal."""

    def __init__(self, root: Path):
        root = Path(root)
        if not root.is_absolute():
            root = root.resolve()
        # Never silently chmod: accept only an already-private real directory,
        # or create the root and verify the resulting mode is exactly 0700.
        created = False
        if os.path.lexists(root):
            st = _validate_store_root_dir(root)
        else:
            missing = []
            probe = root
            while not os.path.lexists(probe):
                missing.append(probe)
                parent = probe.parent
                if parent == probe:
                    break
                probe = parent
            created = True
            try:
                for directory in reversed(missing):
                    os.mkdir(directory, STORE_DIR_MODE)
            except FileExistsError as exc:
                raise StorageError("BAD_STORE_ROOT", "store root appeared concurrently") from exc
            except OSError as exc:
                raise StorageError("BAD_STORE_ROOT", f"cannot create store root: {exc}") from exc
            try:
                st = _validate_store_root_dir(root)
            except BaseException:
                # Do not leave behind a root we created but refuse (e.g. a
                # hostile umask produced a non-0700 mode). Never chmod it.
                try:
                    root.rmdir()
                except OSError:
                    pass
                raise
        self.root = root
        self._root_identity = (st.st_dev, st.st_ino)
        self._root_created = created

    # -- confined root + directory walk ------------------------------------ #
    def _open_root(self) -> int:
        """Open the bound root with O_NOFOLLOW and verify its identity."""
        flags = os.O_RDONLY | os.O_DIRECTORY | _O_CLOEXEC | _O_NOFOLLOW
        try:
            fd = os.open(self.root, flags)
        except FileNotFoundError as exc:
            raise StorageError("STORE_ROOT_MISSING", "store root disappeared") from exc
        except OSError as exc:
            if exc.errno in (errno.ELOOP, errno.ENOTDIR):
                raise StorageError(
                    "STORE_ROOT_REPLACED", "store root is no longer a real directory"
                ) from exc
            raise StorageError("STORAGE_READ_FAILURE", f"open store root failed: {exc}") from exc
        try:
            st = os.fstat(fd)
            if (st.st_dev, st.st_ino) != self._root_identity:
                raise StorageError(
                    "STORE_ROOT_REPLACED",
                    "store root identity changed after initialization (path swap)",
                )
            _validate_private_directory(st, what="store root", code_prefix="BAD_STORE")
        except BaseException:
            try:
                os.close(fd)
            except OSError:
                pass
            raise
        return fd

    def _open_dir_chain(self, components: Sequence[str], *, create: bool) -> int:
        """Confined traversal; returns ONLY the leaf directory fd.

        Every intermediate fd is closed on the success path as soon as the next
        component is opened, and on any failure path (P6-R06 fd-leak fix).
        """
        current = self._open_root()
        try:
            for comp in components:
                _check_component(comp)
                if create:
                    try:
                        os.mkdir(comp, STORE_DIR_MODE, dir_fd=current)
                    except FileExistsError:
                        pass
                    except OSError as exc:
                        raise StorageError("STORAGE_WRITE_FAILURE", f"mkdir failed: {exc}") from exc
                try:
                    nxt = os.open(
                        comp,
                        os.O_RDONLY | os.O_DIRECTORY | _O_NOFOLLOW | _O_CLOEXEC,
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
                try:
                    st = os.fstat(nxt)
                    _validate_private_directory(
                        st, what=f"store directory {comp!r}", code_prefix="UNSAFE_DIRECTORY"
                    )
                except BaseException:
                    try:
                        os.close(nxt)
                    except OSError:
                        pass
                    raise
                # Close the parent BEFORE moving on: no intermediate fd is kept.
                os.close(current)
                current = nxt
            return current
        except BaseException:
            try:
                os.close(current)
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
    def _validate_object_fd(fd: int) -> os.stat_result:
        """Validate a stored object fd: regular file, owner, mode 0600."""
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise StorageError("OBJECT_NOT_REGULAR", "stored object is not a regular file")
        if st.st_uid != _current_euid():
            raise StorageError("UNSAFE_OBJECT_OWNER", "stored object is not owned by this process user")
        if stat.S_IMODE(st.st_mode) != OBJECT_FILE_MODE:
            raise StorageError(
                "UNSAFE_OBJECT_PERMISSIONS",
                f"stored object mode {oct(stat.S_IMODE(st.st_mode))} != {oct(OBJECT_FILE_MODE)}",
            )
        return st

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
        leaf_fd = self._open_dir_chain(
            ("objects", tenant, farm, plot, crop, digest[:2]), create=True
        )
        try:
            # Existing object? Verify rather than overwrite.
            existing = self._read_leaf_if_present(leaf_fd, final_name, expected_sha256=digest)
            if existing is True:
                return StoredObject(object_key=key, byte_length=len(raw), sha256=digest)
            # Write temp with O_EXCL|O_NOFOLLOW, fsync file, atomic replace, fsync dir.
            try:
                fd = os.open(
                    tmp_name,
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL | _O_NOFOLLOW | _O_CLOEXEC,
                    OBJECT_FILE_MODE,
                    dir_fd=leaf_fd,
                )
            except OSError as exc:
                if exc.errno == errno.ELOOP:
                    raise StorageError("SYMLINK_ESCAPE", "temporary object path is a symlink") from exc
                raise StorageError("STORAGE_WRITE_FAILURE", f"create temp failed: {exc}") from exc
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
            self._close_all(leaf_fd)
        # Post-publication verification reopen (O_NOFOLLOW), digest/type/mode check.
        if self._read_leaf_if_present_nofollow(scope, digest) is not True:
            raise StorageError("POST_PUBLICATION_VERIFY_FAILED", "stored object failed verification")
        return StoredObject(object_key=key, byte_length=len(raw), sha256=digest)

    def _read_leaf_if_present(self, leaf_fd: int, name: str, *, expected_sha256: str) -> bool:
        try:
            fd = os.open(
                name,
                os.O_RDONLY | _O_NOFOLLOW | _O_CLOEXEC | _O_NONBLOCK,
                dir_fd=leaf_fd,
            )
        except FileNotFoundError:
            return False
        except OSError as exc:
            if exc.errno == errno.ELOOP:
                raise StorageError("SYMLINK_ESCAPE", "object path is a symlink") from exc
            raise StorageError("STORAGE_READ_FAILURE", f"open object failed: {exc}") from exc
        try:
            self._validate_object_fd(fd)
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
            leaf_fd = self._open_dir_chain(
                ("objects", tenant, farm, plot, crop, digest[:2]), create=False
            )
        except StorageError:
            return False
        try:
            return self._read_leaf_if_present(leaf_fd, f"{digest}.jpg", expected_sha256=digest)
        except StorageError:
            return False
        finally:
            self._close_all(leaf_fd)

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
        leaf_fd = self._open_dir_chain(
            ("objects", tenant, farm, plot, crop, sha256[:2]), create=False
        )
        try:
            try:
                fd = os.open(
                    f"{sha256}.jpg",
                    os.O_RDONLY | _O_NOFOLLOW | _O_CLOEXEC | _O_NONBLOCK,
                    dir_fd=leaf_fd,
                )
            except FileNotFoundError as exc:
                raise StorageError("MISSING_OBJECT", "object absent for scope") from exc
            except OSError as exc:
                if exc.errno == errno.ELOOP:
                    raise StorageError("SYMLINK_ESCAPE", "object path is a symlink") from exc
                raise StorageError("STORAGE_READ_FAILURE", f"open object failed: {exc}") from exc
            try:
                self._validate_object_fd(fd)
                data = self._read_fd(fd)
            finally:
                os.close(fd)
        finally:
            self._close_all(leaf_fd)
        if hashlib.sha256(data).hexdigest() != sha256:
            raise StorageError("CORRUPT_STORED_BYTES", "stored bytes do not match expected digest")
        return data

    # -- conservative orphan scan ------------------------------------------ #
    def find_orphan_objects(self, scope) -> List[str]:
        """Conservative read-only scan: objects present without any receipt row.

        Only walks the exact scope directory tree (confined dir_fd traversal).
        Never deletes anything.
        """
        tenant, farm, plot, crop = _scope_components(scope)
        try:
            scope_fd = self._open_dir_chain(("objects", tenant, farm, plot, crop), create=False)
        except StorageError:
            return []
        keys: List[str] = []
        try:
            prefixes = sorted(os.listdir(scope_fd))
            for prefix in prefixes:
                try:
                    prefix_fd = os.open(
                        prefix,
                        os.O_RDONLY | os.O_DIRECTORY | _O_NOFOLLOW | _O_CLOEXEC,
                        dir_fd=scope_fd,
                    )
                except OSError:
                    continue
                try:
                    st = os.fstat(prefix_fd)
                    if not stat.S_ISDIR(st.st_mode):
                        continue
                    for name in sorted(os.listdir(prefix_fd)):
                        if name.startswith(".tmp-"):
                            keys.append(f"orphan_tmp:{prefix}/{name}")
                            continue
                        if not name.endswith(".jpg"):
                            continue
                        keys.append(
                            f"objects/{tenant}/{farm}/{plot}/{crop}/{prefix}/{name}"
                        )
                finally:
                    os.close(prefix_fd)
        finally:
            self._close_all(scope_fd)
        return keys


class ReceiptStore:
    """SQLite durable receipt store with explicit transaction semantics."""

    DB_NAME = "receipts.sqlite3"
    SIDECAR_SUFFIXES = ("-journal", "-wal", "-shm")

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
        recorded_time_utc TEXT NOT NULL,
        mismatch_field TEXT NOT NULL DEFAULT ''
    );
    """

    def __init__(self, root: Path):
        root = Path(root)
        if not root.is_absolute():
            root = root.resolve()
        st = _validate_store_root_dir(root)
        self.root = root
        self._root_identity = (st.st_dev, st.st_ino)
        self.path = root / self.DB_NAME
        self._db_identity = self._validate_db_path(create=True)
        # Sidecars must be validated BEFORE SQLite opens the database: a
        # pre-existing symlink journal must never be followed.
        self._assert_sidecars_safe()
        self._conn = sqlite3.connect(
            str(self.path), timeout=30.0, isolation_level=None, check_same_thread=False
        )
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        self._assert_db_still_bound()
        self._conn.execute("PRAGMA synchronous=FULL")
        self._conn.execute("PRAGMA journal_mode=DELETE")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.executescript(self.SCHEMA)
        self._migrate_schema()
        self._assert_db_still_bound()
        self._assert_sidecars_safe()

    def _validate_existing_db(self) -> os.stat_result:
        """Validate an existing receipt DB file; return its lstat result."""
        st = os.lstat(self.path)
        if stat.S_ISLNK(st.st_mode):
            raise StorageError("SYMLINK_RECEIPT_DB", "receipt database path is a symlink")
        if not stat.S_ISREG(st.st_mode):
            raise StorageError("UNSAFE_RECEIPT_DB_TYPE", "receipt database is not a regular file")
        if st.st_uid != _current_euid():
            raise StorageError("UNSAFE_RECEIPT_DB_OWNER", "receipt database not owned by this user")
        if stat.S_IMODE(st.st_mode) != RECEIPT_DB_MODE:
            raise StorageError(
                "UNSAFE_RECEIPT_DB_PERMISSIONS",
                f"receipt database mode {oct(stat.S_IMODE(st.st_mode))} != {oct(RECEIPT_DB_MODE)}",
            )
        return st

    def _validate_db_path(self, *, create: bool) -> Tuple[int, int]:
        """Validate (or create privately) the receipt DB; return its identity."""
        try:
            st = os.lstat(self.path)
        except FileNotFoundError:
            if not create:
                raise StorageError("BAD_RECEIPT_DB", "receipt database does not exist")
            try:
                fd = os.open(
                    self.path,
                    os.O_RDWR | os.O_CREAT | os.O_EXCL | _O_NOFOLLOW | _O_CLOEXEC,
                    RECEIPT_DB_MODE,
                )
            except FileExistsError:
                # Another process created the database concurrently (multi-
                # process first-open). Validate what is now there and bind its
                # identity; never treat the race as an error.
                return (self._validate_existing_db().st_dev, self._validate_existing_db().st_ino)
            except OSError as exc:
                if exc.errno == errno.ELOOP:
                    raise StorageError("SYMLINK_RECEIPT_DB", "receipt database path is a symlink") from exc
                raise StorageError("BAD_RECEIPT_DB", f"cannot create receipt database: {exc}") from exc
            try:
                fst = os.fstat(fd)
                if not stat.S_ISREG(fst.st_mode):
                    raise StorageError("UNSAFE_RECEIPT_DB_TYPE", "receipt database is not a regular file")
                if fst.st_uid != _current_euid():
                    raise StorageError("UNSAFE_RECEIPT_DB_OWNER", "receipt database not owned by this user")
                if stat.S_IMODE(fst.st_mode) != RECEIPT_DB_MODE:
                    raise StorageError(
                        "UNSAFE_RECEIPT_DB_PERMISSIONS",
                        f"receipt database mode {oct(stat.S_IMODE(fst.st_mode))} != {oct(RECEIPT_DB_MODE)}",
                    )
            finally:
                os.close(fd)
            st = os.lstat(self.path)
        else:
            st = self._validate_existing_db()
        return (st.st_dev, st.st_ino)

    def _assert_db_still_bound(self) -> None:
        try:
            st = os.lstat(self.path)
        except FileNotFoundError as exc:
            raise StorageError("BAD_RECEIPT_DB", "receipt database disappeared") from exc
        if stat.S_ISLNK(st.st_mode):
            raise StorageError("SYMLINK_RECEIPT_DB", "receipt database path is a symlink")
        if (st.st_dev, st.st_ino) != self._db_identity:
            raise StorageError("RECEIPT_DB_REPLACED", "receipt database identity changed")

    def _assert_sidecars_safe(self) -> None:
        """Refuse symlink/unsafe SQLite sidecar files (P6-R06)."""
        for suffix in self.SIDECAR_SUFFIXES:
            sidecar = Path(str(self.path) + suffix)
            try:
                st = os.lstat(sidecar)
            except FileNotFoundError:
                continue
            except OSError as exc:
                raise StorageError("BAD_RECEIPT_SIDECAR", f"cannot stat sidecar: {exc}") from exc
            if stat.S_ISLNK(st.st_mode):
                raise StorageError(
                    "SYMLINK_RECEIPT_SIDECAR", f"receipt sidecar {suffix!r} is a symlink"
                )
            if not stat.S_ISREG(st.st_mode):
                raise StorageError(
                    "UNSAFE_RECEIPT_SIDECAR_TYPE", f"receipt sidecar {suffix!r} is not a regular file"
                )
            if st.st_uid != _current_euid():
                raise StorageError(
                    "UNSAFE_RECEIPT_SIDECAR_OWNER", f"receipt sidecar {suffix!r} not owned by this user"
                )
            if stat.S_IMODE(st.st_mode) != RECEIPT_DB_MODE:
                raise StorageError(
                    "UNSAFE_RECEIPT_SIDECAR_PERMISSIONS",
                    f"receipt sidecar {suffix!r} mode {oct(stat.S_IMODE(st.st_mode))} != {oct(RECEIPT_DB_MODE)}",
                )

    def _migrate_schema(self) -> None:
        columns = {
            row["name"]
            for row in self._conn.execute("PRAGMA table_info(receipt_conflicts)").fetchall()
        }
        if "mismatch_field" not in columns:
            self._conn.execute(
                "ALTER TABLE receipt_conflicts ADD COLUMN mismatch_field TEXT NOT NULL DEFAULT ''"
            )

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

    def lookup_by_receipt_id(self, receipt_id: str) -> Optional[CommittedReceipt]:
        """Lookup a committed receipt by its globally unique receipt id."""
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM receipts WHERE receipt_id=?", (receipt_id,)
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
        after_insert: Optional[Callable[[], None]] = None,
        precommit_check: Optional[Callable[[], Optional[Tuple[str, str]]]] = None,
    ) -> Tuple[str, Optional[CommittedReceipt]]:
        """Atomically commit a durable receipt or return an idempotent match.

        Returns (status, receipt):
        * ("COMMITTED", receipt)  — first durable commit
        * ("IDEMPOTENT", receipt) — identical existing receipt returned
        * ("CONFLICT", None)      — conflicting identity for the same capture

        `precommit_check` (P6-R08) runs inside the transaction at the final
        commit boundary; returning a (code, detail) tuple refuses the commit and
        raises `ReceiptPrecommitRefused` with the transaction rolled back.
        `before_commit` / `after_insert` are test-only crash failpoints.
        """
        tenant, farm, plot, crop = _scope_components(scope)
        request = request_identity(
            scope=(tenant, farm, plot, crop),
            capture_id=capture_id,
            job_id=job_id,
            node_id=node_id,
            boot_id=boot_id,
            binding_revision=binding_revision,
            protocol_version=protocol_version,
            image_contract_version=image_contract_version,
            media_type=media_type,
            byte_length=byte_length,
            bytes_sha256=bytes_sha256,
            storage_object_key=storage_object_key,
        )
        self._assert_db_still_bound()
        self._assert_sidecars_safe()
        with self._lock:
            return self._commit_or_get_locked(
                tenant=tenant, farm=farm, plot=plot, crop=crop,
                scope=scope, capture_id=capture_id, job_id=job_id, lease_id=lease_id,
                node_id=node_id, boot_id=boot_id, binding_revision=binding_revision,
                session_id=session_id, protocol_version=protocol_version,
                image_contract_version=image_contract_version, media_type=media_type,
                byte_length=byte_length, bytes_sha256=bytes_sha256,
                storage_object_key=storage_object_key, receipt_time_utc=receipt_time_utc,
                before_commit=before_commit, after_insert=after_insert,
                precommit_check=precommit_check, request=request,
            )

    def record_conflict(
        self, *, scope, capture_id: str, existing_sha256: str, conflicting_sha256: str,
        conflicting_media_type: str, conflicting_byte_length: int, conflicting_job_id: str,
        node_id: str, recorded_time_utc: str, mismatch_field: str = "",
    ) -> None:
        """Record a scoped conflict audit row for a pre-detected conflict."""
        tenant, farm, plot, crop = _scope_components(scope)
        self._assert_sidecars_safe()
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                self._conn.execute(
                    "INSERT INTO receipt_conflicts (tenant_id, farm_id, plot_id, crop, "
                    "capture_id, existing_sha256, conflicting_sha256, conflicting_media_type, "
                    "conflicting_byte_length, conflicting_job_id, node_id, recorded_time_utc, "
                    "mismatch_field) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (tenant, farm, plot, crop, capture_id, existing_sha256, conflicting_sha256,
                     conflicting_media_type, conflicting_byte_length, conflicting_job_id,
                     node_id, recorded_time_utc, mismatch_field),
                )
                self._conn.execute("COMMIT")
            except sqlite3.Error as exc:
                self._conn.execute("ROLLBACK")
                raise StorageError("CONFLICT_AUDIT_FAILURE", str(exc)) from exc

    def _commit_or_get_locked(
        self, *, tenant, farm, plot, crop, scope, capture_id, job_id, lease_id,
        node_id, boot_id, binding_revision, session_id, protocol_version,
        image_contract_version, media_type, byte_length, bytes_sha256,
        storage_object_key, receipt_time_utc, before_commit, after_insert,
        precommit_check, request,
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
                existing_receipt = self._row_to_receipt(existing)
                match, mismatch_field = identities_match(
                    receipt_identity_of(existing_receipt), request
                )
                if match:
                    self._conn.execute("COMMIT")
                    return "IDEMPOTENT", existing_receipt
                self._conn.execute(
                    "INSERT INTO receipt_conflicts (tenant_id, farm_id, plot_id, crop, "
                    "capture_id, existing_sha256, conflicting_sha256, conflicting_media_type, "
                    "conflicting_byte_length, conflicting_job_id, node_id, recorded_time_utc, "
                    "mismatch_field) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        tenant, farm, plot, crop, capture_id, existing["bytes_sha256"],
                        bytes_sha256, media_type, byte_length, job_id, node_id,
                        receipt_time_utc, mismatch_field,
                    ),
                )
                self._conn.execute("COMMIT")
                return "CONFLICT", None
            receipt_id = f"rcpt-{uuid.uuid4().hex}"
            # Final commit-boundary admission revalidation (P6-R08).
            if precommit_check is not None:
                refusal = precommit_check()
                if refusal is not None:
                    raise ReceiptPrecommitRefused(refusal[0], refusal[1])
            if before_commit is not None:
                before_commit()  # test failpoint: crash inside the open transaction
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
            if after_insert is not None:
                after_insert()  # test failpoint: crash after INSERT before COMMIT
            self._conn.execute("COMMIT")
            row = self._conn.execute(
                "SELECT * FROM receipts WHERE tenant_id=? AND farm_id=? AND plot_id=? "
                "AND crop=? AND capture_id=?",
                (tenant, farm, plot, crop, capture_id),
            ).fetchone()
            return "COMMITTED", self._row_to_receipt(row)
        except ReceiptPrecommitRefused:
            self._rollback_quietly()
            raise
        except StorageError:
            self._rollback_quietly()
            raise
        except Exception as exc:
            self._rollback_quietly()
            if isinstance(exc, sqlite3.Error):
                raise StorageError("RECEIPT_COMMIT_FAILURE", f"{type(exc).__name__}: {exc}") from exc
            raise

    def _rollback_quietly(self) -> None:
        try:
            self._conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    def conflict_count(self, scope, capture_id: str) -> int:
        tenant, farm, plot, crop = _scope_components(scope)
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS c FROM receipt_conflicts WHERE tenant_id=? AND farm_id=? "
                "AND plot_id=? AND crop=? AND capture_id=?",
                (tenant, farm, plot, crop, capture_id),
            ).fetchone()
        return int(row["c"])

    def list_conflicts(self, scope, capture_id: str) -> List[Dict[str, object]]:
        tenant, farm, plot, crop = _scope_components(scope)
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM receipt_conflicts WHERE tenant_id=? AND farm_id=? AND plot_id=? "
                "AND crop=? AND capture_id=? ORDER BY id",
                (tenant, farm, plot, crop, capture_id),
            ).fetchall()
        return [dict(row) for row in rows]
