"""P6 CP02 GROUP A + C — real JPEG validation and negative byte controls.

Evidence tier exercised: ACTUAL_ISOLATED_IMPLEMENTATION (real Pillow 13.0.0
decode executed in-process). Fixtures are GENERATED_DETERMINISTIC_TEST_INPUT,
not physical captures.
"""

from __future__ import annotations

import hashlib
import io
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import p6_cp02_support as SUP  # noqa: E402

JPEG = SUP.JPEG
CAP = JPEG.OPERATIONAL_MAX_RAW_BYTES
assert CAP == 15728640


@pytest.fixture(scope="module")
def valid_jpeg() -> bytes:
    return SUP.generate_valid_jpeg()


@pytest.fixture(scope="module")
def exact_cap_jpeg(valid_jpeg) -> bytes:
    return SUP.pad_jpeg_with_com(valid_jpeg, CAP)


# --------------------------------------------------------------------------- #
# GROUP A — valid operational acceptance (real decode path)
# --------------------------------------------------------------------------- #
def test_group_a_valid_jpeg_full_decode_accepted(valid_jpeg):
    digest = hashlib.sha256(valid_jpeg).hexdigest()
    inspection = JPEG.inspect_jpeg_bytes(
        valid_jpeg, expected_length=len(valid_jpeg), expected_sha256=digest
    )
    assert inspection.accepted is True
    assert inspection.reason_code == "OK"
    assert inspection.detected_format == "JPEG"
    assert (inspection.width, inspection.height) == (320, 240)
    assert inspection.byte_length == len(valid_jpeg)
    assert inspection.bytes_sha256 == digest
    assert inspection.decoder["package"] == "Pillow"
    assert inspection.decoder["pinned_version_match"] is True


def test_group_a_decoder_identity_is_repository_pinned():
    identity = JPEG.decoder_identity()
    assert identity["package"] == "Pillow"
    assert identity["version"] == "13.0.0"  # models/cucumber/v1 requirements pin
    assert identity["expected_pinned_version"] == "13.0.0"
    assert identity["pinned_version_match"] is True
    # Real JPEG capability, not a stub/magic check.
    assert identity["jpg"] is True
    assert identity["libjpeg_turbo"] is True


def test_group_a_exact_15mib_boundary_jpeg_validates_and_decodes(exact_cap_jpeg):
    assert len(exact_cap_jpeg) == CAP  # exact boundary feasible: valid JPEG at 15,728,640
    digest = hashlib.sha256(exact_cap_jpeg).hexdigest()
    inspection = JPEG.inspect_jpeg_bytes(
        exact_cap_jpeg, expected_length=CAP, expected_sha256=digest
    )
    assert inspection.accepted is True
    assert inspection.reason_code == "OK"
    assert inspection.byte_length == CAP
    assert (inspection.width, inspection.height) == (320, 240)


def test_group_a_cap_plus_one_rejected_on_actual_raw_bytes(exact_cap_jpeg):
    over = SUP.pad_jpeg_with_com(SUP.generate_valid_jpeg(), CAP + 1)
    assert len(over) == CAP + 1
    inspection = JPEG.inspect_jpeg_bytes(over)
    assert inspection.accepted is False
    assert inspection.reason_code == "RAW_BYTES_OVER_LIMIT"


def test_group_a_oversize_stream_is_not_read_beyond_cap():
    """bounded read stops without buffering an unbounded stream."""
    stream = io.BytesIO(b"\x00" * (CAP + 10))
    with pytest.raises(ValueError, match="exceeds maximum"):
        JPEG.read_bounded(stream)
    ok = JPEG.read_bounded(io.BytesIO(b"\x00" * 100), max_bytes=100)
    assert len(ok) == 100


def test_group_a_valid_96px_min_side_accepted():
    data = SUP.generate_valid_jpeg(96, 96)
    inspection = JPEG.inspect_jpeg_bytes(data)
    assert inspection.accepted is True
    assert (inspection.width, inspection.height) == (96, 96)


# --------------------------------------------------------------------------- #
# GROUP C — actual-image negative controls (real decoder required)
# --------------------------------------------------------------------------- #
def test_group_c_png_relabeled_rejected(valid_jpeg):
    from PIL import Image

    png_buf = io.BytesIO()
    Image.new("RGB", (320, 240), (9, 9, 9)).save(png_buf, format="PNG")
    png = png_buf.getvalue()
    # raw PNG under image/jpeg claim
    out = JPEG.inspect_jpeg_bytes(png)
    assert out.accepted is False
    assert out.reason_code == "NOT_JPEG_SIGNATURE"
    # SOI/EOI wrapper around a PNG: signature passes, Pillow detects PNG
    wrapped = b"\xff\xd8" + png + b"\xff\xd9"
    out2 = JPEG.inspect_jpeg_bytes(wrapped)
    assert out2.accepted is False
    assert out2.reason_code in ("NOT_JPEG_DETECTED", "UNDECODABLE_IMAGE")


def test_group_c_png_with_forged_signature_is_detected_as_png():
    from PIL import Image

    png_buf = io.BytesIO()
    Image.new("RGB", (320, 240), (9, 9, 9)).save(png_buf, format="PNG")
    # Pillow identifies format from header, not extension; confirm it is PNG
    with Image.open(io.BytesIO(png_buf.getvalue())) as img:
        assert img.format == "PNG"


def test_group_c_garbage_soi_eoi_rejected_undecodable():
    payload = b"\xff\xd8" + b"GARBAGE" * 30 + b"\xff\xd9"
    out = JPEG.inspect_jpeg_bytes(payload)
    assert out.accepted is False
    assert out.reason_code == "UNDECODABLE_IMAGE"


def test_group_c_missing_eoi_truncated_rejected():
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (320, 240), (1, 2, 3)).save(buf, format="JPEG")
    truncated = buf.getvalue()[:-2]
    out = JPEG.inspect_jpeg_bytes(truncated)
    assert out.accepted is False
    assert out.reason_code == "JPEG_MISSING_EOI"


def test_group_c_broken_entropy_stream_rejected_by_real_decode():
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (320, 240), (40, 160, 60)).save(buf, format="JPEG", quality=75)
    b = bytearray(buf.getvalue())
    mid = len(b) // 2
    b[mid:mid + 200] = b"\xff" * 200
    out = JPEG.inspect_jpeg_bytes(bytes(b))
    assert out.accepted is False
    assert out.reason_code == "DECODE_FAILED"


def test_group_c_header_only_no_scan_rejected():
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (320, 240), (40, 160, 60)).save(buf, format="JPEG", quality=75)
    b = buf.getvalue()
    j = b.find(b"\xff\xda")
    assert j > 0
    out = JPEG.inspect_jpeg_bytes(b[:j + 2] + b"\xff\xd9")
    assert out.accepted is False
    assert out.reason_code == "DECODE_FAILED"


def test_group_c_decompression_bomb_sof_dims_rejected():
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (320, 240), (40, 160, 60)).save(buf, format="JPEG", quality=75)
    b = bytearray(buf.getvalue())
    i = b.find(b"\xff\xc0")
    b[i + 5:i + 9] = b"\x7f\xff\x7f\xff"
    out = JPEG.inspect_jpeg_bytes(bytes(b))
    assert out.accepted is False
    assert out.reason_code == "DECOMPRESSION_BOMB"


def test_group_c_pixel_limit_rejected_before_decode(valid_jpeg):
    big = SUP.generate_valid_jpeg(4500, 4500)
    out = JPEG.inspect_jpeg_bytes(big)
    assert out.accepted is False
    assert out.reason_code == "PIXEL_LIMIT_EXCEEDED"


def test_group_c_min_side_rejected():
    out = JPEG.inspect_jpeg_bytes(SUP.generate_valid_jpeg(95, 95))
    assert out.accepted is False
    assert out.reason_code == "MIN_SIDE_TOO_SMALL"


def test_group_c_length_and_digest_claims_must_equal_actual(valid_jpeg):
    digest = hashlib.sha256(valid_jpeg).hexdigest()
    out = JPEG.inspect_jpeg_bytes(valid_jpeg, expected_length=len(valid_jpeg) + 1)
    assert out.accepted is False
    assert out.reason_code == "LENGTH_MISMATCH"
    out2 = JPEG.inspect_jpeg_bytes(valid_jpeg, expected_sha256="0" * 64)
    assert out2.accepted is False
    assert out2.reason_code == "DIGEST_MISMATCH"


def test_group_c_empty_and_non_jpeg_signature_rejected():
    assert JPEG.inspect_jpeg_bytes(b"").reason_code == "EMPTY_PAYLOAD"
    assert JPEG.inspect_jpeg_bytes(b"not an image at all").reason_code == "NOT_JPEG_SIGNATURE"


def test_group_c_trailing_garbage_after_eoi_rejected(valid_jpeg):
    out = JPEG.inspect_jpeg_bytes(valid_jpeg + b"JUNK")
    assert out.accepted is False
    assert out.reason_code == "JPEG_MISSING_EOI"


def test_group_c_default_decoder_does_not_silently_skip_truncated_images():
    """P6-R07: the previously-OPEN decoder boundary is CLOSED.

    Pillow must not be configured to load truncated images; truncation without
    a valid EOI is rejected (`JPEG_MISSING_EOI`). A scan truncated mid-stream
    with a re-appended valid EOI — which Pillow 13.0.0 decodes silently because
    its `JpegDecode.c` discards `num_warnings` — is now rejected by the strict
    native warning probe against the approved wheel's own bundled libjpeg
    (`JPEG_DECODER_WARNINGS`). No re-encoding is performed.
    """
    from PIL import ImageFile

    assert ImageFile.LOAD_TRUNCATED_IMAGES is False
    from PIL import Image as _Image

    buf = io.BytesIO()
    _Image.new("RGB", (320, 240), (40, 160, 60)).save(buf, format="JPEG", quality=75)
    b = buf.getvalue()
    # truncation without EOI -> rejected by the signature gate
    out = JPEG.inspect_jpeg_bytes(b[: len(b) // 2])
    assert out.accepted is False
    assert out.reason_code == "JPEG_MISSING_EOI"
    # truncation with a re-appended valid EOI -> rejected by the strict native probe
    re_eoi = b[: len(b) // 2] + b"\xff\xd9"
    out2 = JPEG.inspect_jpeg_bytes(re_eoi)
    assert out2.accepted is False
    assert out2.reason_code == "JPEG_DECODER_WARNINGS"
    assert out2.strict_probe["warnings"] >= 1
