"""A2 CP02 — C2 image partitions + S4-F01 reproduction (new lane-local test).

Contract source: agrisense/images.py (decoder contract) + agrisense/api.py
(declared-MIME gate). All fixtures are synthetic (bounded, no real plant
images retained in the repository). Model execution is replaced only where the
test documents a transport-partition seam; decoder/validation logic under test
is the real consumer code.
"""
from __future__ import annotations

import io
import json
import math

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import agrisense.images as images
import agrisense.api as disease_api
from agrisense.api import app as disease_app
from agrisense.images import (
    ALLOWED_FORMATS,
    MAX_FILE_BYTES,
    MAX_IMAGE_PIXELS,
    MIN_SIDE_PIXELS,
    InvalidImage,
    image_guidance,
    read_upload,
)

from tests_disease.parallel_s4.helpers import (
    canned_raw,
    image_bytes,
    patch_adapters_predict,
    synthetic_leaf_jpeg,
)

client = TestClient(disease_app)
lenient_client = TestClient(disease_app, raise_server_exceptions=False)

ROUTE_SOURCE = (disease_api.__file__)
with open(ROUTE_SOURCE, encoding="utf-8") as _fh:
    ROUTE_TEXT = _fh.read()


# --------------------------------------------------------------------------
# Anchors: source-level contract facts (read-only source fingerprint)
# --------------------------------------------------------------------------

def test_source_anchored_envelope_constants():
    """The numeric envelope is verified against source, not assumed."""
    assert MAX_FILE_BYTES == 15 * 1024 * 1024          # 15 MiB
    assert MAX_IMAGE_PIXELS == 20_000_000              # 20 MP
    assert MIN_SIDE_PIXELS == 96                       # 96 px minimum side
    assert ALLOWED_FORMATS == {"JPEG", "PNG"}          # decoded formats
    # Declared-MIME allowlist and the MAX_FILE_BYTES+1 read limit live in the
    # route (agrisense/api.py), which is read-only for A2.
    assert "not in ('image/jpeg','image/png','application/octet-stream')" in ROUTE_TEXT
    assert "file.read(MAX_FILE_BYTES+1)" in ROUTE_TEXT
    # Route exception taxonomy (read-only source fingerprint).
    raise_from = [
        "raise DiseaseComponentUnavailable(503, str(exc))",
        "raise HTTPException(503, str(exc))",
        "raise HTTPException(503,'Model inference failed; check server logs and checkpoint compatibility')",
    ]
    for needle in raise_from:
        assert needle in ROUTE_TEXT, needle


def test_image_guidance_contract_documented():
    for crop in ("tomato", "cucumber"):
        doc = image_guidance(crop)
        assert doc["camera"]["formats"] == ["jpg", "jpeg", "png"]
        assert doc["camera"]["file_limit_mib"] == 15
        assert doc["camera"]["recommendation_only"] is True
        assert doc["validated_photo_quality_thresholds"] is False
        assert doc["model_preprocessing"]["classifier_tensor_px"] == [224, 224]
    with pytest.raises(ValueError, match="crop_type must be cucumber or tomato"):
        image_guidance("potato")


# --------------------------------------------------------------------------
# C2 partitions at the decoder seam (real read_upload)
# --------------------------------------------------------------------------

def test_valid_jpeg_decodes_to_rgb():
    image, info = read_upload(synthetic_leaf_jpeg())
    assert image.mode == "RGB"
    assert info["format"] == "JPEG"
    assert info["original_width"] == 1400 and info["original_height"] == 900
    assert info["valid"] is True


def test_valid_png_and_rgb_png_accepted():
    png = image_bytes(size=(400, 300), fmt="PNG")
    image, info = read_upload(png)
    assert info["format"] == "PNG" and image.mode == "RGB"


def test_empty_file_rejected():
    with pytest.raises(InvalidImage, match="Empty image file"):
        read_upload(b"")


def test_corrupt_bytes_rejected():
    with pytest.raises(InvalidImage, match="cannot be decoded safely"):
        read_upload(b"this is not a valid image payload at all")


def test_truncated_jpeg_rejected():
    raw = synthetic_leaf_jpeg()
    with pytest.raises(InvalidImage, match="cannot be decoded safely"):
        read_upload(raw[: len(raw) // 2])


def test_unsupported_decoded_format_rejected():
    buf = io.BytesIO()
    Image.new("RGB", (120, 80), (10, 200, 10)).save(buf, format="GIF")
    with pytest.raises(InvalidImage, match="Only JPEG and PNG are supported"):
        read_upload(buf.getvalue())


def test_minimum_side_boundary_inclusive():
    ok = image_bytes(size=(96, 96), fmt="PNG")
    image, info = read_upload(ok)
    assert (info["oriented_width"], info["oriented_height"]) == (96, 96)
    too_small = image_bytes(size=(95, 96), fmt="PNG")
    with pytest.raises(InvalidImage, match="minimum 96 pixels on each side"):
        read_upload(too_small)
    with pytest.raises(InvalidImage, match="minimum 96 pixels on each side"):
        read_upload(image_bytes(size=(96, 95), fmt="PNG"))


def test_pixel_cap_boundary_with_narrow_constant_seam(monkeypatch):
    """Prove the >20MP comparison at the actual boundary with a small constant.

    Seam replaces only images.MAX_IMAGE_PIXELS; the comparison, error text and
    consumer path are the real code. The real constant is anchored in
    test_source_anchored_envelope_constants.
    """
    monkeypatch.setattr(images, "MAX_IMAGE_PIXELS", 10_000)
    exactly_at_cap = image_bytes(size=(100, 100), fmt="PNG")   # 10_000 px
    image, info = read_upload(exactly_at_cap)
    assert info["original_width"] * info["original_height"] == 10_000
    over_cap = image_bytes(size=(101, 100), fmt="PNG")         # 10_100 px
    with pytest.raises(InvalidImage, match="20 megapixel safety cap"):
        read_upload(over_cap)


def test_byte_cap_boundary_with_narrow_constant_seam(monkeypatch):
    """Exact 15MiB-envelope boundary semantics without allocating 15 MiB.

    Seam replaces only images.MAX_FILE_BYTES. len == cap is NOT rejected by the
    size check (it proceeds to decode); len == cap + 1 IS the size rejection.
    """
    monkeypatch.setattr(images, "MAX_FILE_BYTES", 2000)
    with pytest.raises(InvalidImage, match="cannot be decoded safely"):
        read_upload(b"x" * 2000)          # at cap -> passes size gate
    with pytest.raises(InvalidImage, match="15 MiB upload cap"):
        read_upload(b"x" * 2001)          # over cap -> size rejection


def test_exif_orientation_is_applied_and_recorded():
    img = Image.new("RGB", (200, 100), (70, 135, 70))
    exif = img.getexif()
    exif[0x0112] = 6                       # Orientation: rotate 90 CW
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif)
    image, info = read_upload(buf.getvalue())
    assert (info["original_width"], info["original_height"]) == (200, 100)
    assert (info["oriented_width"], info["oriented_height"]) == (100, 200)
    assert info["format"] == "JPEG"
    assert info["valid"] is True
    assert isinstance(info["warnings"], list)
    # The response note never claims disease validity.
    assert "not disease validity" in info["note"]


def test_grayscale_jpeg_converted_to_rgb():
    buf = io.BytesIO()
    Image.new("L", (300, 200), 90).save(buf, format="JPEG", quality=90)
    image, info = read_upload(buf.getvalue())
    assert info["format"] == "JPEG" and image.mode == "RGB"


def test_rgba_png_alpha_dropped_to_rgb():
    img = Image.new("RGBA", (240, 180), (30, 160, 40, 128))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    image, info = read_upload(buf.getvalue())
    assert info["format"] == "PNG" and image.mode == "RGB"


def test_palette_png_converted_to_rgb():
    img = Image.new("P", (240, 180), 3)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    image, info = read_upload(buf.getvalue())
    assert info["format"] == "PNG" and image.mode == "RGB"


# --------------------------------------------------------------------------
# S4-F01: declared MIME vs decoded format — reproduce both gates
# --------------------------------------------------------------------------

def _post(img: bytes, ctype: str, crop: str = "tomato", filename: str = "leaf.bin"):
    return client.post(
        "/api/v1/disease/predict",
        data={"crop_type": crop},
        files={"file": (filename, img, ctype)},
    )


@pytest.mark.parametrize(
    "ctype,img_kind,expected",
    [
        # Declared x decoded matrix. Both gates are independent and enforced.
        ("image/jpeg", "jpeg", 200),
        ("image/png", "png", 200),
        ("application/octet-stream", "jpeg", 200),
        # Mismatch WITHIN the two accepted sets: accepted by contract; the
        # decoded format is reported honestly in image_validation.format.
        ("image/jpeg", "png", 200),
        ("image/png", "jpeg", 200),
        # Unsupported decoded format behind an accepted declared MIME -> 422.
        ("image/jpeg", "gif", 422),
        ("application/octet-stream", "gif", 422),
        # Unsupported declared MIME with a perfectly decodable body -> 415.
        ("image/gif", "jpeg", 415),
        ("text/plain", "jpeg", 415),
    ],
)
def test_f01_declared_vs_decoded_partitions(ctype, img_kind, expected, monkeypatch):
    """S4-F01 reproduction: the contract accepts the INTERSECTION of
    declared MIME in {jpeg,png,octet-stream} and decoded format in {JPEG,PNG};
    each dimension is rejected on its own when outside its set. Model
    execution is replaced with a deterministic canned result (documented
    transport seam) so this test measures transport validation only."""
    patch_adapters_predict(monkeypatch, canned_raw("tomato"))
    if img_kind == "jpeg":
        img = synthetic_leaf_jpeg()
    elif img_kind == "png":
        img = image_bytes(size=(400, 300), fmt="PNG")
    else:
        buf = io.BytesIO()
        Image.new("RGB", (120, 80), (10, 200, 10)).save(buf, format="GIF")
        img = buf.getvalue()
    r = _post(img, ctype, filename="x." + ("jpg" if img_kind == "jpeg" else img_kind))
    assert r.status_code == expected, r.text
    if expected == 200:
        body = r.json()
        # Decoded truth is recorded regardless of what was declared.
        assert body["image_validation"]["format"] == (
            "JPEG" if img_kind == "jpeg" else "PNG"
        )


def test_f01_route_read_limit_matches_decoder_cap(monkeypatch):
    """Prove the route enforces the same 15MiB envelope as read_upload by
    scaling BOTH references (route read window + decoder cap) together.

    Seam replaces only the two MAX_FILE_BYTES constants; read limit logic
    (read cap+1 then size check) is the real consumer path."""
    patch_adapters_predict(monkeypatch, canned_raw("tomato"))
    img = synthetic_leaf_jpeg()
    # cap = len-1: route reads the whole file (cap+1 window), decoder rejects
    # it by size -> the size message proves the decoder cap is active.
    monkeypatch.setattr(disease_api, "MAX_FILE_BYTES", len(img) - 1)
    monkeypatch.setattr(images, "MAX_FILE_BYTES", len(img) - 1)
    r = _post(img, "image/jpeg")
    assert r.status_code == 422
    assert "15 MiB upload cap" in r.json()["detail"]
    # cap = len+100: whole file fits the read window and the size gate.
    monkeypatch.setattr(disease_api, "MAX_FILE_BYTES", len(img) + 100)
    monkeypatch.setattr(images, "MAX_FILE_BYTES", len(img) + 100)
    r = _post(img, "image/jpeg")
    assert r.status_code == 200, r.text


def test_f01_validation_failure_vs_internal_failure():
    """Controlled validation failures are 415/422; an unexpected internal
    error inside the decode step is NOT reported as a validation failure."""
    # Validation: corrupt bytes -> 422 by real read_upload.
    r = _post(b"not an image", "image/jpeg")
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert "cannot be decoded safely" in detail or "15 MiB" in detail
    # Internal defect inside read_upload (seam: raise at the exact call site):
    # must surface as a server error (500), not as 415/422 validation.
    original = disease_api.read_upload

    def _boom(data):
        raise RuntimeError("simulated decoder internal defect")

    disease_api.read_upload = _boom
    try:
        r = lenient_client.post(
            "/api/v1/disease/predict",
            data={"crop_type": "tomato"},
            files={"file": ("leaf.jpg", synthetic_leaf_jpeg(), "image/jpeg")},
        )
    finally:
        disease_api.read_upload = original
    assert r.status_code == 500
    assert "cannot be decoded safely" not in r.text
