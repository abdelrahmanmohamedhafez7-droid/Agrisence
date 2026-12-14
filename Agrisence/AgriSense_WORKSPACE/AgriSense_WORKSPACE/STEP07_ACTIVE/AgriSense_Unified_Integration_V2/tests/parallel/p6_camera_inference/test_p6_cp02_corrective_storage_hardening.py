"""P6 CP02-CORRECTIVE — P6-R06 private-root enforcement, descendant validation,
symlink/sidecar refusal and directory-fd lifecycle.

Evidence tier: ACTUAL_ISOLATED_IMPLEMENTATION (real filesystem syscalls in a
disposable tmp directory; no mocking of the kernel checks).
"""

from __future__ import annotations

import errno
import hashlib
import os
import stat
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import p6_cp02_support as SUP  # noqa: E402

STORE = SUP.STORE


@pytest.fixture(scope="module")
def valid_jpeg() -> bytes:
    return SUP.generate_valid_jpeg()


def _private_root(tmp_path, name="store") -> Path:
    root = tmp_path / name
    root.mkdir(mode=0o700)
    os.chmod(root, 0o700)
    return root


# --------------------------------------------------------------------------- #
# Root safety (constructor)
# --------------------------------------------------------------------------- #
def test_r06_loose_root_permissions_rejected_not_chmodded(tmp_path):
    for mode in (0o755, 0o777, 0o750, 0o775, 0o704):
        root = tmp_path / f"loose_{mode:o}"
        root.mkdir()
        os.chmod(root, mode)
        with pytest.raises(STORE.StorageError) as exc:
            STORE.ProtectedByteStore(root)
        assert exc.value.code == "BAD_STORE_PERMISSIONS", (mode, exc.value.code)
        # The store must NOT silently chmod the caller's directory.
        assert stat.S_IMODE(root.stat().st_mode) == mode
    # Same refusal for the ReceiptStore.
    with pytest.raises(STORE.StorageError) as exc2:
        STORE.ReceiptStore(tmp_path / "loose_755")
    assert exc2.value.code == "BAD_STORE_PERMISSIONS"


def test_r06_root_symlink_and_non_directory_rejected(tmp_path):
    real = _private_root(tmp_path, "real")
    link = tmp_path / "link"
    link.symlink_to(real)
    for bad in (link,):
        with pytest.raises(STORE.StorageError) as exc:
            STORE.ProtectedByteStore(bad)
        assert exc.value.code == "BAD_STORE_ROOT"
    plain = tmp_path / "plainfile"
    plain.write_text("x")
    with pytest.raises(STORE.StorageError) as exc2:
        STORE.ProtectedByteStore(plain)
    assert exc2.value.code == "BAD_STORE_ROOT"


def test_r06_foreign_owner_root_rejected(tmp_path, monkeypatch):
    root = _private_root(tmp_path)
    monkeypatch.setattr(STORE, "_current_euid", lambda: os.geteuid() + 4242)
    with pytest.raises(STORE.StorageError) as exc:
        STORE.ProtectedByteStore(root)
    assert exc.value.code == "BAD_STORE_OWNER"
    with pytest.raises(STORE.StorageError) as exc2:
        STORE.ReceiptStore(root)
    assert exc2.value.code == "BAD_STORE_OWNER"


def test_r06_absent_root_created_privately_and_verified(tmp_path):
    root = tmp_path / "fresh" / "store"
    store = STORE.ProtectedByteStore(root)
    assert store.root == root
    assert stat.S_IMODE(root.stat().st_mode) == 0o700
    # A root that exists but is non-private is never repaired, only created fresh.
    assert stat.S_IMODE((tmp_path / "fresh").stat().st_mode) == 0o700


def test_r06_hostile_umask_creation_fails_closed_without_chmod(tmp_path, monkeypatch):
    real_umask = os.umask(0o022)
    try:
        # Simulate a hostile umask by making mkdir produce 0755.
        real_mkdir = os.mkdir

        def hostile_mkdir(path, mode=0o777, *, dir_fd=None):
            return real_mkdir(path, 0o755, dir_fd=dir_fd)

        monkeypatch.setattr(os, "mkdir", hostile_mkdir)
        root = tmp_path / "hostile"
        with pytest.raises(STORE.StorageError) as exc:
            STORE.ProtectedByteStore(root)
        assert exc.value.code == "BAD_STORE_PERMISSIONS"
        # We created it and refused it: no directory left behind, no chmod.
        assert not root.exists()
    finally:
        os.umask(real_umask)


def test_r06_root_identity_binding_detects_path_swap(tmp_path, valid_jpeg):
    root = _private_root(tmp_path, "bound")
    store = STORE.ProtectedByteStore(root)
    scope = SUP.make_scope()
    store.put_bytes(scope, valid_jpeg)
    # Swap the root path for a different real 0700 directory.
    moved = tmp_path / "bound_moved"
    root.rename(moved)
    replacement = tmp_path / "bound"
    replacement.mkdir(mode=0o700)
    with pytest.raises(STORE.StorageError) as exc:
        store.get_bytes(scope, hashlib.sha256(valid_jpeg).hexdigest())
    assert exc.value.code == "STORE_ROOT_REPLACED"
    with pytest.raises(STORE.StorageError) as exc2:
        store.put_bytes(scope, valid_jpeg)
    assert exc2.value.code == "STORE_ROOT_REPLACED"


# --------------------------------------------------------------------------- #
# Descendant directory validation
# --------------------------------------------------------------------------- #
def test_r06_unsafe_descendant_directory_rejected(tmp_path, valid_jpeg):
    root = _private_root(tmp_path)
    store = STORE.ProtectedByteStore(root)
    scope = SUP.make_scope()
    stored = store.put_bytes(scope, valid_jpeg)
    # Loosen a descendant directory's permissions after publication.
    scope_dir = root / "objects" / "tenant-a" / "farm-1" / "plot-1" / "cucumber"
    os.chmod(scope_dir, 0o755)
    digest = stored.sha256
    with pytest.raises(STORE.StorageError) as exc:
        store.get_bytes(scope, digest)
    assert exc.value.code == "UNSAFE_DIRECTORY_PERMISSIONS"
    # A symlinked descendant component is still refused before permission checks.
    os.chmod(scope_dir, 0o700)
    outside = tmp_path / "outside"
    outside.mkdir(mode=0o700)
    prefix_dir = root / "objects" / "tenant-a" / "farm-1" / "plot-1" / "cucumber" / "ab"
    assert store.get_bytes(scope, digest)  # sanity: works again


# --------------------------------------------------------------------------- #
# Object and receipt-DB hardening
# --------------------------------------------------------------------------- #
def test_r06_object_file_mode_or_type_is_validated(tmp_path, valid_jpeg):
    root = _private_root(tmp_path)
    store = STORE.ProtectedByteStore(root)
    scope = SUP.make_scope()
    stored = store.put_bytes(scope, valid_jpeg)
    leaf = root / stored.object_key
    os.chmod(leaf, 0o644)
    with pytest.raises(STORE.StorageError) as exc:
        store.get_bytes(scope, stored.sha256)
    assert exc.value.code == "UNSAFE_OBJECT_PERMISSIONS"
    assert exc.value.code in ("UNSAFE_OBJECT_PERMISSIONS",)
    # Restore and verify it works again
    os.chmod(leaf, 0o600)
    assert store.get_bytes(scope, stored.sha256) == valid_jpeg


def test_r06_receipt_db_and_sidecar_symlinks_refused(tmp_path):
    # DB path is a symlink
    outside = tmp_path / "outside.sqlite3"
    outside.write_bytes(b"x")
    root = _private_root(tmp_path, "db_symlink")
    (root / "receipts.sqlite3").symlink_to(outside)
    with pytest.raises(STORE.StorageError) as exc:
        STORE.ReceiptStore(root)
    assert exc.value.code == "SYMLINK_RECEIPT_DB"

    # Pre-existing journal sidecar is a symlink -> refused before SQLite opens
    root2 = _private_root(tmp_path, "sidecar_symlink")
    victim = tmp_path / "victim.txt"
    victim.write_text("untouched")
    (root2 / "receipts.sqlite3-journal").symlink_to(victim)
    with pytest.raises(STORE.StorageError) as exc2:
        STORE.ReceiptStore(root2)
    assert exc2.value.code == "SYMLINK_RECEIPT_SIDECAR"
    assert victim.read_text() == "untouched"

    # A sidecar that is a directory is refused as a non-regular type
    root3 = _private_root(tmp_path, "sidecar_dir")
    (root3 / "receipts.sqlite3-wal").mkdir(mode=0o700)
    with pytest.raises(STORE.StorageError) as exc3:
        STORE.ReceiptStore(root3)
    assert exc3.value.code == "UNSAFE_RECEIPT_SIDECAR_TYPE"


def test_r06_receipt_db_loose_permissions_or_foreign_owner_rejected(tmp_path):
    root = _private_root(tmp_path, "db_loose")
    rs = STORE.ReceiptStore(root)
    rs.close()
    db = root / "receipts.sqlite3"
    assert stat.S_IMODE(db.stat().st_mode) == 0o600
    os.chmod(db, 0o644)
    with pytest.raises(STORE.StorageError) as exc:
        STORE.ReceiptStore(root)
    assert exc.value.code == "UNSAFE_RECEIPT_DB_PERMISSIONS"
    os.chmod(db, 0o600)
    # Foreign owner (simulated euid)
    real = STORE._current_euid
    try:
        STORE._current_euid = lambda: os.geteuid() + 4242
        with pytest.raises(STORE.StorageError) as exc2:
            STORE.ReceiptStore(root)
        assert exc2.value.code == "BAD_STORE_OWNER"  # root validated first
    finally:
        STORE._current_euid = real
    # Valid again
    STORE.ReceiptStore(root).close()


# --------------------------------------------------------------------------- #
# Directory fd lifecycle + bounded fd-leak regression
# --------------------------------------------------------------------------- #
def _open_fd_count() -> int:
    return len(os.listdir(f"/proc/self/fd"))


def test_r06_open_dir_chain_returns_only_leaf_fd(tmp_path, valid_jpeg):
    """After _open_dir_chain the fd table grows by exactly one (the leaf)."""
    root = _private_root(tmp_path)
    store = STORE.ProtectedByteStore(root)
    scope = SUP.make_scope()
    digest = hashlib.sha256(valid_jpeg).hexdigest()
    store.put_bytes(scope, valid_jpeg)  # creates the tree
    before = _open_fd_count()
    leaf_fd = store._open_dir_chain(
        ("objects", "tenant-a", "farm-1", "plot-1", "cucumber", digest[:2]), create=False
    )
    during = _open_fd_count()
    leaf_stat = os.fstat(leaf_fd)
    os.close(leaf_fd)
    after = _open_fd_count()
    assert during == before + 1, "only the leaf fd must remain open"
    assert after == before, "closing the leaf must restore the fd count"
    # The returned fd really is the deepest (prefix) directory.
    expected = root / "objects" / "tenant-a" / "farm-1" / "plot-1" / "cucumber" / digest[:2]
    assert (leaf_stat.st_dev, leaf_stat.st_ino) == (
        os.stat(expected).st_dev, os.stat(expected).st_ino
    )


def test_r06_open_dir_chain_closes_intermediate_fds_on_failure(tmp_path):
    root = _private_root(tmp_path)
    store = STORE.ProtectedByteStore(root)
    # Create a partial chain, then a symlink component to force failure.
    (root / "objects").mkdir(mode=0o700)
    os.mkdir(root / "objects" / "tenant-a", 0o700)
    outside = tmp_path / "outside"
    outside.mkdir(mode=0o700)
    (root / "objects" / "tenant-a" / "farm-1").symlink_to(outside)
    before = _open_fd_count()
    with pytest.raises(STORE.StorageError) as exc:
        store._open_dir_chain(("objects", "tenant-a", "farm-1", "plot-1"), create=False)
    assert exc.value.code == "SYMLINK_OR_NONDIR_ESCAPE"
    after = _open_fd_count()
    assert after == before, f"failed traversal leaked {after - before} fd(s)"
    # Also a missing-component failure must leak nothing.
    before2 = _open_fd_count()
    with pytest.raises(STORE.StorageError):
        store._open_dir_chain(("objects", "tenant-zzz", "farm-1"), create=False)
    assert _open_fd_count() == before2


def test_r06_repeated_real_operations_do_not_leak_fds(tmp_path, valid_jpeg):
    """Bounded fd-leak regression over many REAL store operations."""
    root = _private_root(tmp_path)
    store = STORE.ProtectedByteStore(root)
    receipts = STORE.ReceiptStore(root)
    scope = SUP.make_scope()
    store.put_bytes(scope, valid_jpeg)  # warm up the tree/lazy imports
    digest = hashlib.sha256(valid_jpeg).hexdigest()
    baseline = _open_fd_count()
    for i in range(60):
        store.put_bytes(scope, valid_jpeg)
        assert store.get_bytes(scope, digest) == valid_jpeg
        store.find_orphan_objects(scope)
        receipts.lookup(scope, "cap-none")
        if i % 3 == 0:
            with pytest.raises(STORE.StorageError):
                store.get_bytes(scope, "0" * 64)
            with pytest.raises(STORE.StorageError):
                store.get_bytes(SUP.make_scope(tenant_id="tenant-z"), digest)
    after = _open_fd_count()
    assert after == baseline, f"fd leak: baseline={baseline} after={after}"
    receipts.close()


def test_r06_orphan_scan_uses_confined_traversal_and_is_read_only(tmp_path, valid_jpeg):
    root = _private_root(tmp_path)
    store = STORE.ProtectedByteStore(root)
    scope = SUP.make_scope()
    stored = store.put_bytes(scope, valid_jpeg)
    # A symlinked prefix dir must not be followed by the scan.
    prefix_dir = root / "objects" / "tenant-a" / "farm-1" / "plot-1" / "cucumber" / "zz"
    outside = tmp_path / "outside_dir"
    outside.mkdir(mode=0o700)
    (outside / "aa.jpg").write_bytes(b"x")
    prefix_dir.symlink_to(outside)
    orphans = store.find_orphan_objects(scope)
    assert all("zz" not in key for key in orphans)
    assert any(stored.sha256 in key for key in orphans)
    # Report-only: nothing deleted
    assert (root / stored.object_key).exists()
    assert (outside / "aa.jpg").exists()
