"""P6 CP02 GROUP D — protected byte storage and scoped integrity controls.

Evidence tier: ACTUAL_ISOLATED_IMPLEMENTATION (real filesystem syscalls in a
disposable tmp directory, confined with dir_fd + O_NOFOLLOW).
"""

from __future__ import annotations

import hashlib
import os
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


def _byte_store(tmp_path, name="store") -> STORE.ProtectedByteStore:
    root = tmp_path / name
    root.mkdir(mode=0o700)
    return STORE.ProtectedByteStore(root)


def test_group_d_put_get_roundtrip_exact_bytes(tmp_path, valid_jpeg):
    store = _byte_store(tmp_path)
    scope = SUP.make_scope()
    stored = store.put_bytes(scope, valid_jpeg)
    digest = hashlib.sha256(valid_jpeg).hexdigest()
    assert stored.sha256 == digest
    assert stored.byte_length == len(valid_jpeg)
    assert stored.object_key == store.object_key_for(scope, digest)
    assert store.get_bytes(scope, digest) == valid_jpeg


def test_group_d_server_controlled_naming_no_caller_path(tmp_path, valid_jpeg):
    """Object keys are derived from hash+scope; no caller path component is accepted."""
    store = _byte_store(tmp_path)
    scope = SUP.make_scope()
    stored = store.put_bytes(scope, valid_jpeg)
    # key contains only safe canonical components and the digest
    assert stored.object_key == (
        f"objects/tenant-a/farm-1/plot-1/cucumber/{stored.sha256[:2]}/{stored.sha256}.jpg"
    )
    # forged scope components are refused before touching the filesystem
    bad = SUP.ADM.ResourceScope.__new__(SUP.ADM.ResourceScope)
    object.__setattr__(bad, "tenant_id", "../escape")
    object.__setattr__(bad, "farm_id", "farm-1")
    object.__setattr__(bad, "plot_id", "plot-1")
    object.__setattr__(bad, "crop", "cucumber")
    with pytest.raises(STORE.StorageError) as exc:
        store.object_key_for(bad, stored.sha256)
    assert exc.value.code == "UNSAFE_PATH_COMPONENT"
    with pytest.raises(STORE.StorageError) as exc2:
        store.put_bytes(bad, valid_jpeg)
    assert exc2.value.code == "UNSAFE_PATH_COMPONENT"


def test_group_d_no_public_raw_path_object_is_private_and_out_of_web_root(tmp_path, valid_jpeg):
    store = _byte_store(tmp_path)
    scope = SUP.make_scope()
    stored = store.put_bytes(scope, valid_jpeg)
    # No public URL / no symlink escape: object is a real file inside the private root.
    leaf = store.root / stored.object_key
    assert leaf.is_file() and not leaf.is_symlink()
    assert (leaf.stat().st_mode & 0o777) == 0o600
    assert (store.root.stat().st_mode & 0o777) == 0o700


def test_group_d_cross_scope_isolation(tmp_path, valid_jpeg):
    store = _byte_store(tmp_path)
    scope_a = SUP.make_scope(tenant_id="tenant-a")
    scope_b = SUP.make_scope(tenant_id="tenant-b")
    stored = store.put_bytes(scope_a, valid_jpeg)
    with pytest.raises(STORE.StorageError) as exc:
        store.get_bytes(scope_b, stored.sha256)
    assert exc.value.code == "MISSING_OBJECT"
    # put under B is a distinct object; original A untouched
    stored_b = store.put_bytes(scope_b, valid_jpeg)
    assert stored_b.object_key != stored.object_key
    assert store.get_bytes(scope_a, stored.sha256) == valid_jpeg


def test_group_d_symlinked_scope_component_escape_refused(tmp_path, valid_jpeg):
    root = tmp_path / "store"
    root.mkdir(mode=0o700)
    store = STORE.ProtectedByteStore(root)
    scope = SUP.make_scope()
    # Create the objects dir as a symlink to an outside dir -> must be refused.
    outside = tmp_path / "outside"
    outside.mkdir()
    (root / "objects").symlink_to(outside)
    with pytest.raises(STORE.StorageError) as exc:
        store.put_bytes(scope, valid_jpeg)
    assert exc.value.code in ("SYMLINK_OR_NONDIR_ESCAPE", "STORAGE_WRITE_FAILURE")
    assert list(outside.iterdir()) == []


def test_group_d_symlinked_leaf_obj_read_refused(tmp_path, valid_jpeg):
    store = _byte_store(tmp_path)
    scope = SUP.make_scope()
    stored = store.put_bytes(scope, valid_jpeg)
    leaf = store.root / stored.object_key
    outside = tmp_path / "target.jpg"
    outside.write_bytes(valid_jpeg)
    leaf.unlink()
    leaf.symlink_to(outside)
    with pytest.raises(STORE.StorageError) as exc:
        store.get_bytes(scope, stored.sha256)
    assert exc.value.code in ("SYMLINK_ESCAPE", "CORRUPT_STORED_BYTES")


def test_group_d_corrupt_existing_object_never_silently_overwritten(tmp_path, valid_jpeg):
    store = _byte_store(tmp_path)
    scope = SUP.make_scope()
    stored = store.put_bytes(scope, valid_jpeg)
    leaf = store.root / stored.object_key
    leaf.write_bytes(b"TAMPERED-BYTES")
    with pytest.raises(STORE.StorageError) as exc:
        store.put_bytes(scope, valid_jpeg)
    assert exc.value.code == "CORRUPT_EXISTING_OBJECT"
    # corrupt bytes remain (no silent overwrite)
    assert leaf.read_bytes() == b"TAMPERED-BYTES"
    with pytest.raises(STORE.StorageError) as exc2:
        store.get_bytes(scope, stored.sha256)
    assert exc2.value.code == "CORRUPT_STORED_BYTES"


def test_group_d_missing_object_explicit_failure(tmp_path, valid_jpeg):
    store = _byte_store(tmp_path)
    scope = SUP.make_scope()
    digest = hashlib.sha256(valid_jpeg).hexdigest()
    with pytest.raises(STORE.StorageError) as exc:
        store.get_bytes(scope, digest)
    assert exc.value.code == "MISSING_OBJECT"


def test_group_d_receipt_is_separate_from_bytes(tmp_path, valid_jpeg):
    root = tmp_path / "store"
    root.mkdir(mode=0o700)
    bytes_store = STORE.ProtectedByteStore(root)
    receipts = STORE.ReceiptStore(root)
    scope = SUP.make_scope()
    stored = bytes_store.put_bytes(scope, valid_jpeg)
    status, receipt = receipts.commit_or_get(
        scope=scope, capture_id="cap-1", job_id="job-1", lease_id="lease-1",
        node_id="cam-1", boot_id="cb1", binding_revision=1, session_id="cs1",
        protocol_version=SUP.F01.PROTOCOL_VERSION_V2,
        image_contract_version=SUP.F01.PROTOCOL_VERSION_V2,
        media_type="image/jpeg", byte_length=stored.byte_length,
        bytes_sha256=stored.sha256, storage_object_key=stored.object_key,
        receipt_time_utc=SUP.NOW_UTC,
    )
    assert status == "COMMITTED"
    # receipt metadata file and byte object are distinct files
    assert receipts.path.exists()
    assert (root / stored.object_key).exists()
    assert receipts.path.resolve() != (root / stored.object_key).resolve()
    assert receipt.storage_object_key == stored.object_key
    receipts.close()


def test_group_d_concurrent_identical_puts_never_corrupt(tmp_path, valid_jpeg):
    """Race control: two threads publishing same digest both verify; no partial file."""
    import threading

    root = tmp_path / "store"
    root.mkdir(mode=0o700)
    store = STORE.ProtectedByteStore(root)
    scope = SUP.make_scope()
    results = []
    errors = []

    def worker():
        try:
            results.append(store.put_bytes(scope, valid_jpeg))
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    digest = hashlib.sha256(valid_jpeg).hexdigest()
    assert all(r.sha256 == digest for r in results)
    assert store.get_bytes(scope, digest) == valid_jpeg


def test_group_d_bad_store_root_or_owner_rejected(tmp_path):
    target = tmp_path / "real"
    target.mkdir()
    link = tmp_path / "link"
    link.symlink_to(target)
    with pytest.raises(STORE.StorageError) as exc:
        STORE.ProtectedByteStore(link)
    assert exc.value.code == "BAD_STORE_ROOT"


def test_group_d_orphan_scan_is_read_only_and_conservative(tmp_path, valid_jpeg):
    store = _byte_store(tmp_path)
    scope = SUP.make_scope()
    store.put_bytes(scope, valid_jpeg)
    orphans_before = store.find_orphan_objects(scope)
    # The scan reports candidate objects but never deletes them.
    digest = hashlib.sha256(valid_jpeg).hexdigest()
    leaf = store.root / store.object_key_for(scope, digest)
    assert leaf.exists()
    store.find_orphan_objects(scope)
    assert leaf.exists()
    assert digest in " ".join(orphans_before)
