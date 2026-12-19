"""GC-G03-S01 / CP01 — the images and receipts: real decode, real bytes, real durability.

A receipt is only durable when the exact stored bytes re-read and match. The controls here
break that chain at each link — corrupt magic, a missing EOI, an oversized stream, a lost
object, a symlink planted in the tree, a second upload with different bytes — and require G03
to refuse with the specific reason rather than degrade into a successful-looking row.
"""
from __future__ import annotations

import hashlib
import os
import stat

import pytest

from services.g03 import jpeg as jpeg_module
from services.g03.constants import (
    CAPTURE_CONFLICT,
    DIGEST_MISMATCH,
    JPEG_MISSING_EOI,
    JPEG_SIGNATURE_INVALID,
    MEDIA_TYPE_NOT_ACCEPTED,
    OBJECT_NOT_REGULAR,
    RAW_BYTES_OVER_LIMIT,
    STORED_BYTES_MISSING,
    SYMLINK_OR_NONDIR_ESCAPE,
)
from services.g03.errors import G03Refused
from services.g03.store import verify_stored
from tests.g03 import _support as S


@pytest.fixture()
def world(tmp_path):
    return S.provision(tmp_path)


def test_real_jpeg_bytes_are_decoded_stored_and_receipted(world, tmp_path):
    lifecycle = S.lifecycle(world, tmp_path)
    raw = S.jpeg_bytes(width=320, height=240, quality=85)
    result = lifecycle.ingest(binding=world["binding"], raw_bytes=raw)

    assert result["evidence_tier"] == "DURABLE_UPLOAD_RECEIPT"
    assert result["image"]["bytes_sha256"] == hashlib.sha256(raw).hexdigest()
    assert result["image"]["byte_length"] == len(raw)
    assert (result["image"]["width"], result["image"]["height"]) == (320, 240)
    assert result["image"]["stored_readback_bytes"] == len(raw)
    assert result["physical_capture_claimed"] is False

    stored = lifecycle.bytes.read(result["image"]["object_key"])
    assert stored == raw
    object_path = os.path.join(lifecycle.bytes.root, result["image"]["object_key"])
    info = os.stat(object_path)
    assert stat.S_IMODE(info.st_mode) == 0o600
    assert stat.S_IMODE(os.stat(lifecycle.bytes.root).st_mode) == 0o700
    assert verify_stored(lifecycle.store.receipt(result["capture_id"]),
                         byte_store=lifecycle.bytes) == raw


def test_the_decoder_actually_ran_on_these_bytes(world):
    evidence = jpeg_module.inspect_jpeg(S.jpeg_bytes())
    assert evidence.full_decode is True
    assert evidence.decoder.startswith("Pillow")
    assert evidence.width == 96 and evidence.height == 96


@pytest.mark.parametrize("case", ["png", "no_eoi", "not_jpeg", "over_cap"])
def test_invalid_or_oversized_bytes_are_refused_and_nothing_is_stored(world, tmp_path, case):
    lifecycle = S.lifecycle(world, tmp_path)
    raw = S.jpeg_bytes()
    if case == "png":
        raw, code = S.png_bytes(), JPEG_SIGNATURE_INVALID
    elif case == "no_eoi":
        raw, code = raw[:-2], JPEG_MISSING_EOI
    elif case == "not_jpeg":
        raw, code = b"\x00\x01\x02" * 100, JPEG_SIGNATURE_INVALID
    else:
        raw = b"\xff\xd8\xff" + b"\x00" * (jpeg_module.MAX_IMAGE_BYTES + 1)
        code = RAW_BYTES_OVER_LIMIT
    with pytest.raises(G03Refused) as refused:
        lifecycle.ingest(binding=world["binding"], raw_bytes=raw)
    assert refused.value.code == code, refused.value.code
    assert lifecycle.store.capture(world["binding"]["capture_id"]) is None
    assert lifecycle.bytes.scan() == []


def test_a_media_type_other_than_jpeg_is_refused(world, tmp_path):
    lifecycle = S.lifecycle(world, tmp_path)
    with pytest.raises(G03Refused) as refused:
        lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes(),
                         media_type="image/png")
    assert refused.value.code == MEDIA_TYPE_NOT_ACCEPTED


def test_a_digest_claim_is_never_taken_as_the_value(world):
    raw = S.jpeg_bytes()
    with pytest.raises(G03Refused) as refused:
        jpeg_module.verify_digest(raw, "0" * 64)
    assert refused.value.code == DIGEST_MISMATCH
    assert jpeg_module.verify_digest(raw, hashlib.sha256(raw).hexdigest())


def test_a_repeat_of_the_same_identity_returns_the_same_receipt(world, tmp_path):
    lifecycle = S.lifecycle(world, tmp_path)
    raw = S.jpeg_bytes()
    first = lifecycle.ingest(binding=world["binding"], raw_bytes=raw)
    second = lifecycle.ingest(binding=world["binding"], raw_bytes=raw)
    assert first["receipt_id"] == second["receipt_id"]
    assert second["idempotent"] is True
    assert len(lifecycle.store.conflicts()) == 0
    assert lifecycle.reconcile()["objects_present"] == 1


def test_conflicting_bytes_are_refused_and_audited(world, tmp_path):
    lifecycle = S.lifecycle(world, tmp_path)
    first = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes(color=(1, 2, 3)))
    with pytest.raises(G03Refused) as refused:
        lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes(color=(200, 2, 3)))
    assert refused.value.code == CAPTURE_CONFLICT
    conflicts = lifecycle.store.conflicts(world["binding"]["capture_id"])
    assert len(conflicts) == 1
    assert conflicts[0]["mismatch_field"] in ("bytes_sha256", "byte_length",
                                             "storage_object_key")
    # the original receipt and its bytes are untouched
    assert lifecycle.store.receipt(first["capture_id"])["receipt_id"] == first["receipt_id"]
    assert lifecycle.bytes.read(first["image"]["object_key"]) == S.jpeg_bytes(color=(1, 2, 3))


def test_a_receipt_row_alone_is_not_durability(world, tmp_path):
    lifecycle = S.lifecycle(world, tmp_path)
    result = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    receipt = lifecycle.store.receipt(result["capture_id"])
    object_path = os.path.join(lifecycle.bytes.root, receipt["identity"]["storage_object_key"])
    os.unlink(object_path)
    with pytest.raises(G03Refused) as refused:
        verify_stored(receipt, byte_store=lifecycle.bytes)
    assert refused.value.code == STORED_BYTES_MISSING
    summary = lifecycle.reconcile()
    assert summary["missing_objects"] and summary["corrupt_objects"] == []


def test_corrupt_stored_bytes_are_detected(world, tmp_path):
    lifecycle = S.lifecycle(world, tmp_path)
    result = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    object_path = os.path.join(lifecycle.bytes.root, result["image"]["object_key"])
    with open(object_path, "r+b") as handle:                    # same length, other bytes
        handle.write(b"\x00" * 16)
    summary = lifecycle.reconcile()
    assert summary["corrupt_objects"] and summary["missing_objects"] == []


def test_a_symlink_planted_in_the_tree_is_refused(world, tmp_path):
    lifecycle = S.lifecycle(world, tmp_path)
    farm_dir = os.path.join(lifecycle.bytes.root, "objects", "farm-a")
    os.makedirs(farm_dir, mode=0o700, exist_ok=True)
    plot_dir = os.path.join(farm_dir, "plot-1")
    os.makedirs(plot_dir, mode=0o700, exist_ok=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    os.rmdir(plot_dir)
    os.symlink(str(outside), plot_dir)
    with pytest.raises(G03Refused) as refused:
        lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    assert refused.value.code in (SYMLINK_OR_NONDIR_ESCAPE, OBJECT_NOT_REGULAR,
                                  "UNSAFE_PATH_COMPONENT")
    assert not any(outside.iterdir())


def test_a_restart_rediscovers_the_receipt_and_the_bytes(world, tmp_path):
    first = S.lifecycle(world, tmp_path)
    result = first.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    # a completely fresh instance: new connections, same durable state
    second = S.lifecycle(world, tmp_path)
    receipt = second.store.receipt(result["capture_id"])
    assert receipt["receipt_id"] == result["receipt_id"]
    assert verify_stored(receipt, byte_store=second.bytes) == S.jpeg_bytes()
    assert second.status(result["capture_id"])["receipt_id"] == result["receipt_id"]
