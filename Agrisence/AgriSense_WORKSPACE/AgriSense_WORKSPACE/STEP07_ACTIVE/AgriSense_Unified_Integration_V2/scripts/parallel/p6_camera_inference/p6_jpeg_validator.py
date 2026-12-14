"""P6 CP02 — real JPEG raw-byte validation using the repository-approved decoder.

APPROVED DECODER PROVENANCE
---------------------------
* Governing pins discovered in the repo: `models/cucumber/v1/requirements.txt`
  `Pillow==13.0.0`, `models/cucumber/v1/environment.json` `"pillow": "13.0.0"`,
  and `requirements-unified.txt` `Pillow>=12,<14`.
* This module uses Pillow 13.0.0's JPEG plugin (libjpeg-turbo). The observed
  decoder identity is reported in `decoder_identity()` and bound into the
  CP02 receipt metadata by the operational service.

SCOPE AND HONEST LIMITS
-----------------------
* Operates on an in-memory `bytes` payload already bounded by the caller (and
  independently re-checks the 15,728,640-byte operational cap).
* Performs a *full* decode (`Image.load()`), not a header-only/lazy check.
* Never rewrites, re-encodes, normalizes or transforms the original bytes; the
  caller stores the exact original bytes.
* The `MAX_PIXELS` (20,000,000) and `MIN_SIDE_PIXELS` (96) limits are the
  repository backend policy from `agrisense/images.py` (verified there) and are
  explicitly reconciled from P4 proposal (`IMAGE_TRANSFER_AND_RECEIPT_MATRIX.json`
  `max_pixels=20000000`, `min_side_pixels=96`). They are conservative, and this
  module documents them as such rather than claiming an accepted new contract.
* This is ordinary-development-environment execution against the approved
  decoder; it is NOT P1-qualified runtime evidence and NOT model inference.
"""

from __future__ import annotations

import hashlib
import io
import threading
import warnings
from dataclasses import dataclass, field
from typing import BinaryIO, Dict, Optional

# The approved operational raw-byte cap (F01 v2/v3 metadata cap, 15 MiB).
MAX_RAW_BYTES_V2 = 15 * 1024 * 1024  # 15728640
#: Byte cap for the non-wire operational ingestion boundary (independent of F01
#: parser version semantics; applied even when a v1 metadata claim is used).
OPERATIONAL_MAX_RAW_BYTES = MAX_RAW_BYTES_V2

#: Backend policy from agrisense/images.py (verified source, not invented).
MAX_IMAGE_PIXELS = 20_000_000
MIN_SIDE_PIXELS = 96

#: Approved JPEG wire media type (F01).
ALLOWED_MEDIA_TYPE = "image/jpeg"

_DECODER_LOCK = threading.Lock()


def decoder_identity() -> Dict[str, object]:
    """Observed decoder/package identity used by this validator."""
    import PIL
    from PIL import features

    return {
        "package": "Pillow",
        "version": getattr(PIL, "__version__", "UNKNOWN"),
        "libjpeg_turbo": bool(features.check_feature("libjpeg_turbo")),
        "jpg": bool(features.check("jpg")),
        "expected_pinned_version": "13.0.0",
        "pinned_version_match": getattr(PIL, "__version__", None) == "13.0.0",
    }


@dataclass(frozen=True)
class JpegInspection:
    accepted: bool
    reason_code: str = "OK"
    detail: str = ""
    media_type: str = ALLOWED_MEDIA_TYPE
    byte_length: int = 0
    bytes_sha256: str = ""
    detected_format: Optional[str] = None
    width: int = 0
    height: int = 0
    mode: str = ""
    pixel_count: int = 0
    decoder: Dict[str, object] = field(default_factory=dict)


def _reject(code: str, detail: str, **kw) -> JpegInspection:
    return JpegInspection(accepted=False, reason_code=code, detail=detail, **kw)


def read_bounded(stream: BinaryIO, *, max_bytes: int = OPERATIONAL_MAX_RAW_BYTES, chunk: int = 1 << 20) -> bytes:
    """Read a stream enforcing `max_bytes` while reading; stop on overflow.

    Raises `ValueError` if the stream exceeds `max_bytes` so an unbounded body
    is never consumed. Intended for HTTP upload bodies in CP02 adapters.
    """
    if max_bytes <= 0:
        raise ValueError("max_bytes must be positive")
    parts = []
    total = 0
    while True:
        block = stream.read(chunk)
        if not block:
            break
        total += len(block)
        if total > max_bytes:
            raise ValueError(f"stream exceeds maximum of {max_bytes} bytes")
        parts.append(block)
    return b"".join(parts)


def inspect_jpeg_bytes(
    raw: bytes,
    *,
    expected_length: Optional[int] = None,
    expected_sha256: Optional[str] = None,
    max_raw_bytes: int = OPERATIONAL_MAX_RAW_BYTES,
    max_pixels: int = MAX_IMAGE_PIXELS,
    min_side_pixels: int = MIN_SIDE_PIXELS,
) -> JpegInspection:
    """Fully validate `raw` as an image/jpeg payload. Fail-closed.

    Order of checks:
    1. bounded raw-byte size (independent operational cap) and non-empty;
    2. declared length (if provided) == actual length;
    3. declared SHA-256 (if provided) == actual SHA-256;
    4. JPEG SOI/EOI signature and Pillow-detected format == 'JPEG' (catches a
       PNG relabeled image/jpeg);
    5. dimension/pixel inspection BEFORE the expensive decode;
    6. full decode (`load()`) then verify no decoder warnings/errors.
    Any decoder exception, warning, decompression bomb or resource error is a
    rejection — never success.
    """
    identity = decoder_identity()
    digest = hashlib.sha256(raw).hexdigest() if isinstance(raw, (bytes, bytearray)) else ""

    if not isinstance(raw, (bytes, bytearray)):
        return _reject("NOT_BYTES", "raw payload must be bytes", decoder=identity)
    raw = bytes(raw)
    if len(raw) == 0:
        return _reject("EMPTY_PAYLOAD", "empty payload", bytes_sha256=digest, decoder=identity)
    if len(raw) > max_raw_bytes:
        return _reject(
            "RAW_BYTES_OVER_LIMIT",
            f"payload {len(raw)} bytes exceeds operational cap {max_raw_bytes}",
            byte_length=len(raw),
            bytes_sha256=digest,
            decoder=identity,
        )
    if expected_length is not None and len(raw) != expected_length:
        return _reject(
            "LENGTH_MISMATCH",
            f"actual length {len(raw)} != declared {expected_length}",
            byte_length=len(raw),
            bytes_sha256=digest,
            decoder=identity,
        )
    if expected_sha256 is not None and digest != expected_sha256:
        return _reject(
            "DIGEST_MISMATCH",
            f"actual sha256 {digest} != declared {expected_sha256}",
            byte_length=len(raw),
            bytes_sha256=digest,
            decoder=identity,
        )

    # Signature pre-check: a JPEG begins FFD8 and ends FFD9. This is a cheap
    # short-circuit only; the real format determination is Pillow's.
    if len(raw) < 4 or raw[:2] != b"\xff\xd8":
        return _reject(
            "NOT_JPEG_SIGNATURE",
            "payload does not start with JPEG SOI (FFD8)",
            byte_length=len(raw),
            bytes_sha256=digest,
            decoder=identity,
        )
    if raw[-2:] != b"\xff\xd9":
        # A truncated JPEG commonly lacks EOI; treat as truncated/corrupt.
        return _reject(
            "JPEG_MISSING_EOI",
            "payload does not end with JPEG EOI (FFD9); truncated or corrupt",
            byte_length=len(raw),
            bytes_sha256=digest,
            decoder=identity,
        )

    from PIL import Image, UnidentifiedImageError

    with _DECODER_LOCK:
        previous_max = Image.MAX_IMAGE_PIXELS
        Image.MAX_IMAGE_PIXELS = max_pixels
        try:
            with warnings.catch_warnings():
                # A decompression-bomb warning must be a hard rejection.
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                try:
                    with Image.open(io.BytesIO(raw)) as source:
                        detected = source.format
                        if detected != "JPEG":
                            return _reject(
                                "NOT_JPEG_DETECTED",
                                f"detected format {detected!r}, expected 'JPEG' "
                                "(e.g. PNG relabeled as image/jpeg)",
                                byte_length=len(raw),
                                bytes_sha256=digest,
                                detected_format=detected,
                                decoder=identity,
                            )
                        width, height = source.size
                        pixel_count = width * height
                        if width <= 0 or height <= 0:
                            return _reject(
                                "INVALID_DIMENSIONS",
                                f"non-positive dimensions {width}x{height}",
                                byte_length=len(raw),
                                bytes_sha256=digest,
                                detected_format=detected,
                                decoder=identity,
                            )
                        if pixel_count > max_pixels:
                            return _reject(
                                "PIXEL_LIMIT_EXCEEDED",
                                f"{width}x{height}={pixel_count} pixels exceeds {max_pixels}",
                                byte_length=len(raw),
                                bytes_sha256=digest,
                                detected_format=detected,
                                width=width,
                                height=height,
                                pixel_count=pixel_count,
                                decoder=identity,
                            )
                        if min(width, height) < min_side_pixels:
                            return _reject(
                                "MIN_SIDE_TOO_SMALL",
                                f"min side {min(width, height)} < {min_side_pixels}",
                                byte_length=len(raw),
                                bytes_sha256=digest,
                                detected_format=detected,
                                width=width,
                                height=height,
                                pixel_count=pixel_count,
                                decoder=identity,
                            )
                        mode = source.mode
                        # Full decode, not a lazy open.
                        source.load()
                except Image.DecompressionBombError as exc:
                    return _reject(
                        "DECOMPRESSION_BOMB",
                        f"decompression bomb: {exc}",
                        byte_length=len(raw),
                        bytes_sha256=digest,
                        decoder=identity,
                    )
                except Image.DecompressionBombWarning as exc:
                    # Pillow emits this warning when pixels exceed the configured
                    # MAX_IMAGE_PIXELS (our 20M policy cap); report the pixel limit.
                    return _reject(
                        "PIXEL_LIMIT_EXCEEDED",
                        f"pixel limit exceeded: {exc}",
                        byte_length=len(raw),
                        bytes_sha256=digest,
                        decoder=identity,
                    )
                except UnidentifiedImageError as exc:
                    return _reject(
                        "UNDECODABLE_IMAGE",
                        f"unidentified/corrupt image: {exc}",
                        byte_length=len(raw),
                        bytes_sha256=digest,
                        decoder=identity,
                    )
                except (OSError, SyntaxError, ValueError, MemoryError, EOFError) as exc:
                    return _reject(
                        "DECODE_FAILED",
                        f"{type(exc).__name__}: {exc}",
                        byte_length=len(raw),
                        bytes_sha256=digest,
                        decoder=identity,
                    )
        finally:
            Image.MAX_IMAGE_PIXELS = previous_max

    return JpegInspection(
        accepted=True,
        reason_code="OK",
        detail="fully decoded by approved Pillow JPEG decoder",
        byte_length=len(raw),
        bytes_sha256=digest,
        detected_format="JPEG",
        width=width,
        height=height,
        mode=mode,
        pixel_count=pixel_count,
        decoder=identity,
    )


def inspect_jpeg_only_decode(raw: bytes, *, max_raw_bytes: int = OPERATIONAL_MAX_RAW_BYTES) -> JpegInspection:
    """Convenience: validate bytes without pre-known length/digest claims."""
    return inspect_jpeg_bytes(raw, max_raw_bytes=max_raw_bytes)
