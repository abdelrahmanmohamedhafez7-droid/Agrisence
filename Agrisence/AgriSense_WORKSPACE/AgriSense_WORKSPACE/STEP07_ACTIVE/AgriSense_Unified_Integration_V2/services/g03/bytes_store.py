"""Protected byte storage: a private root, digest-named objects, no caller-chosen paths.

The object key is *derived* from the admitted scope and the bytes' own digest, so an upload
cannot choose where it lands and a second upload of the same bytes lands on the same key. Every
path component is validated and every directory is opened with ``O_NOFOLLOW`` relative to its
parent's descriptor: a symlink planted in the tree is a refusal, not a redirect.
"""
from __future__ import annotations

import errno
import hashlib
import os
import re
import stat

from services.g03.constants import (
    OBJECT_NOT_REGULAR,
    OP_G03_OBJECT_READ,
    OP_G03_OBJECT_SCAN,
    OP_G03_OBJECT_WRITE,
    STORE_ROOT_UNSAFE,
    SYMLINK_OR_NONDIR_ESCAPE,
    UNSAFE_PATH_COMPONENT,
)
from services.g03.errors import G03Refused, G03Unavailable

_COMPONENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


def _component(value, *, what: str) -> str:
    text = str(value)
    if not _COMPONENT.match(text) or text in (".", ".."):
        raise G03Refused(UNSAFE_PATH_COMPONENT,
                         f"{what} is not a safe path component: {text!r}")
    return text


class ProtectedByteStore:
    """``objects/<farm>/<plot>/<sha[:2]>/<sha>.jpg`` under a 0700 root, 0600 objects."""

    def __init__(self, root: str, *, observer=None):
        self.root = os.path.abspath(str(root))
        self._observer = observer

    # -- root -------------------------------------------------------------- #
    def install(self) -> str:
        """Create (or verify) the private root. A loose root is refused, never chmodded."""
        object_root = os.path.join(self.root, "objects")
        os.makedirs(os.path.dirname(self.root), mode=0o700, exist_ok=True)
        for path in (self.root, object_root):
            if os.path.exists(path):
                info = os.lstat(path)
                if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
                    raise G03Refused(STORE_ROOT_UNSAFE, f"{path} is not a real directory")
                if info.st_mode & 0o077:
                    raise G03Refused(STORE_ROOT_UNSAFE,
                                     f"{path} is accessible to group/other "
                                     f"({oct(info.st_mode & 0o777)}); refusing to use it")
            else:
                os.mkdir(path, mode=0o700)
        return object_root

    def object_key(self, scope: dict, sha256: str) -> str:
        farm = _component(scope.get("farm"), what="farm")
        plot = _component(scope.get("plot"), what="plot")
        digest = str(sha256).lower()
        if not _HEX64.match(digest):
            raise G03Refused("DIGEST_MISMATCH", "an object key needs a lowercase sha256 digest")
        return f"objects/{farm}/{plot}/{digest[:2]}/{digest}.jpg"

    # -- write / read ------------------------------------------------------ #
    def put(self, scope: dict, data: bytes, sha256: str) -> str:
        """Store the bytes atomically and return their derived object key."""
        key = self.object_key(scope, sha256)
        if hashlib.sha256(data).hexdigest() != str(sha256).lower():
            raise G03Refused("DIGEST_MISMATCH", "the bytes do not hash to the object key digest")
        if self._observer is not None:
            self._observer(OP_G03_OBJECT_WRITE, key)
        directory, name = os.path.split(key)
        handle = self._open_dir(directory, create=True)
        try:
            existing = self._fstatat(handle, name)
            if existing is not None:
                # verify-existing: rewrite is never allowed, and a corrupt object is a refusal
                current = self._read_at(handle, name)
                if hashlib.sha256(current).hexdigest() != str(sha256).lower():
                    raise G03Refused("STORED_BYTES_CORRUPT",
                                     "an object already exists at this key with other bytes")
                return key
            temp = f".{name}.{os.getpid()}.tmp"
            fd = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW,
                         0o600, dir_fd=handle)
            try:
                view = memoryview(data)
                while view:
                    written = os.write(fd, view)
                    view = view[written:]
                os.fsync(fd)
            finally:
                os.close(fd)
            os.replace(temp, name, src_dir_fd=handle, dst_dir_fd=handle)
            os.fsync(handle)
        finally:
            os.close(handle)
        return key

    def read(self, object_key: str) -> bytes:
        if self._observer is not None:
            self._observer(OP_G03_OBJECT_READ, object_key)
        directory, name = os.path.split(object_key)
        handle = self._open_dir(directory, create=False)
        try:
            if self._fstatat(handle, name) is None:
                raise G03Refused("STORED_BYTES_MISSING", f"no object at {object_key!r}")
            return self._read_at(handle, name)
        finally:
            os.close(handle)

    def exists(self, object_key: str) -> bool:
        directory, name = os.path.split(object_key)
        try:
            handle = self._open_dir(directory, create=False)
        except G03Refused:
            return False
        try:
            return self._fstatat(handle, name) is not None
        finally:
            os.close(handle)

    def scan(self) -> list[str]:
        """Every object key present, read-only, confined to the object root."""
        if self._observer is not None:
            self._observer(OP_G03_OBJECT_SCAN, self.root)
        object_root = os.path.join(self.root, "objects")
        if not os.path.isdir(object_root):
            return []
        found: list[str] = []
        for directory, subdirs, files in os.walk(object_root, followlinks=False):
            subdirs[:] = [name for name in subdirs
                          if not os.path.islink(os.path.join(directory, name))]
            for name in files:
                if name.startswith(".") or not name.endswith(".jpg"):
                    continue
                relative = os.path.relpath(os.path.join(directory, name), self.root)
                found.append(relative.replace(os.sep, "/"))
        return sorted(found)

    # -- traversal --------------------------------------------------------- #
    def _open_dir(self, relative: str, *, create: bool) -> int:
        parts = [part for part in relative.split("/") if part not in ("", ".")]
        if not parts or parts[0] != "objects":
            raise G03Refused(UNSAFE_PATH_COMPONENT, f"{relative!r} is not under objects/")
        handle = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            for index, part in enumerate(parts):
                _component(part, what="path component")
                try:
                    os.mkdir(part, mode=0o700, dir_fd=handle)
                except FileExistsError:
                    pass
                except OSError as exc:
                    if exc.errno != errno.EEXIST:
                        raise
                try:
                    child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                                    dir_fd=handle)
                except OSError as exc:
                    raise G03Refused(SYMLINK_OR_NONDIR_ESCAPE,
                                     f"{part!r} is not a real directory: {exc}") from exc
                os.close(handle)
                handle = child
            return handle
        except BaseException:
            os.close(handle)
            raise

    @staticmethod
    def _fstatat(handle: int, name: str):
        try:
            info = os.stat(name, dir_fd=handle, follow_symlinks=False)
        except FileNotFoundError:
            return None
        if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode):
            raise G03Refused(OBJECT_NOT_REGULAR, f"{name!r} is not a regular file")
        if info.st_mode & 0o077:
            raise G03Refused(OBJECT_NOT_REGULAR,
                             f"{name!r} is accessible to group/other "
                             f"({oct(info.st_mode & 0o777)})")
        return info

    @classmethod
    def _read_at(cls, handle: int, name: str) -> bytes:
        cls._fstatat(handle, name)
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=handle)
        try:
            chunks = []
            while True:
                chunk = os.read(fd, 1 << 20)
                if not chunk:
                    break
                chunks.append(chunk)
            return b"".join(chunks)
        finally:
            os.close(fd)


def store_unavailable(detail: str) -> G03Unavailable:
    return G03Unavailable("STORAGE_UNAVAILABLE", detail)


__all__ = ["ProtectedByteStore", "store_unavailable"]
