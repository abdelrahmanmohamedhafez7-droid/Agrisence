"""Real JPEG inspection. The decoder runs; nothing is inferred from metadata.

G03 stores bytes only after an actual decode of *those exact bytes*. The checks are the ones
P4 recorded as backend bounds and F01 froze on the wire: JPEG only, 15 MiB, 20 Mpx, 96 px
minimum side. A refusal names the failing property, and no refusal stores anything.
"""
from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass

from services.g03.constants import (
    ACCEPTED_MEDIA_TYPES,
    JPEG_DECODE_FAILED,
    JPEG_MIN_SIDE_TOO_SMALL,
    JPEG_MISSING_EOI,
    JPEG_PIXEL_LIMIT_EXCEEDED,
    JPEG_SIGNATURE_INVALID,
    MAX_IMAGE_BYTES,
    MAX_PIXELS,
    MEDIA_TYPE_NOT_ACCEPTED,
    MIN_SIDE_PIXELS,
    RAW_BYTES_EMPTY,
    RAW_BYTES_OVER_LIMIT,
)
from services.g03.errors import G03Refused, G03Unavailable

DECODER_NAME = "Pillow"


@dataclass(frozen=True)
class JpegEvidence:
    """What the decoder actually established about the stored bytes."""

    byte_length: int
    bytes_sha256: str
    width: int
    height: int
    mode: str
    decoder: str
    full_decode: bool = True

    def describe(self) -> dict:
        return {"byte_length": self.byte_length, "bytes_sha256": self.bytes_sha256,
                "width": self.width, "height": self.height, "mode": self.mode,
                "decoder": self.decoder, "full_decode": self.full_decode}


def _pillow():
    try:
        from PIL import Image
    except Exception as exc:                                    # noqa: BLE001 - availability
        raise G03Unavailable("DECODER_UNAVAILABLE",
                             f"the approved JPEG decoder is not installed: {exc}") from exc
    return Image


def inspect_jpeg(raw_bytes, *, media_type: str = "image/jpeg",
                 max_bytes: int = MAX_IMAGE_BYTES,
                 max_pixels: int = MAX_PIXELS,
                 min_side: int = MIN_SIDE_PIXELS) -> JpegEvidence:
    """Fully decode ``raw_bytes`` as a JPEG, or refuse with the exact reason."""
    if media_type not in ACCEPTED_MEDIA_TYPES:
        raise G03Refused(MEDIA_TYPE_NOT_ACCEPTED,
                         f"{media_type!r} is not an accepted wire media type "
                         f"({list(ACCEPTED_MEDIA_TYPES)})")
    if raw_bytes is None or not isinstance(raw_bytes, (bytes, bytearray)):
        raise G03Refused(RAW_BYTES_EMPTY, "the upload carried no bytes object")
    data = bytes(raw_bytes)
    if not data:
        raise G03Refused(RAW_BYTES_EMPTY, "the upload carried zero bytes")
    if len(data) > max_bytes:
        raise G03Refused(RAW_BYTES_OVER_LIMIT,
                         f"{len(data)} bytes exceeds the {max_bytes}-byte wire cap")
    if not data.startswith(b"\xff\xd8\xff"):
        raise G03Refused(JPEG_SIGNATURE_INVALID, "the bytes do not begin with a JPEG SOI marker")
    if not data.rstrip(b"\x00").endswith(b"\xff\xd9"):
        raise G03Refused(JPEG_MISSING_EOI, "the bytes do not end with a JPEG EOI marker")

    Image = _pillow()
    try:
        with Image.open(io.BytesIO(data)) as probe:
            width, height = probe.size
            mode = probe.mode
            if width * height > max_pixels:
                raise G03Refused(JPEG_PIXEL_LIMIT_EXCEEDED,
                                 f"{width}x{height} exceeds the {max_pixels} pixel bound")
            if min(width, height) < min_side:
                raise G03Refused(JPEG_MIN_SIDE_TOO_SMALL,
                                 f"{width}x{height} is below the {min_side}px minimum side")
            probe.verify()
        # verify() only reads headers; a second open is the full decode of the same bytes
        with Image.open(io.BytesIO(data)) as decoded:
            decoded.load()
            decoded = decoded.convert("RGB")
            decoded.load()
    except G03Refused:
        raise
    except Exception as exc:                                    # noqa: BLE001 - decoder verdict
        raise G03Refused(JPEG_DECODE_FAILED, f"the decoder refused the bytes: {exc}") from exc

    return JpegEvidence(byte_length=len(data),
                        bytes_sha256=hashlib.sha256(data).hexdigest(),
                        width=width, height=height, mode=mode,
                        decoder=f"{DECODER_NAME} {_version()}")


def _version() -> str:
    from PIL import __version__ as version

    return version


def verify_digest(raw_bytes, expected_sha256: str) -> str:
    """Recompute the digest of the exact bytes; a claim is never taken as the value."""
    digest = hashlib.sha256(bytes(raw_bytes)).hexdigest()
    if expected_sha256 is not None and digest != str(expected_sha256).lower():
        raise G03Refused("DIGEST_MISMATCH",
                         "the supplied bytes do not hash to the claimed digest")
    return digest


__all__ = ["DECODER_NAME", "JpegEvidence", "inspect_jpeg", "verify_digest"]
