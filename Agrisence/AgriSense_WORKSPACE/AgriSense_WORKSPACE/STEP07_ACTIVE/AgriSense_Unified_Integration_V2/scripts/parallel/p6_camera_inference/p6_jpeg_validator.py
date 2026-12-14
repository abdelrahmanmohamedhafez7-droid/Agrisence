"""P6 CP02-CORRECTIVE — real JPEG raw-byte validation using the approved decoder.

APPROVED DECODER PROVENANCE
---------------------------
* Governing pins discovered in the repo: `models/cucumber/v1/requirements.txt`
  `Pillow==13.0.0`, `models/cucumber/v1/environment.json` `"pillow": "13.0.0"`,
  and `requirements-unified.txt` `Pillow>=12,<14`.
* This module uses Pillow 13.0.0's JPEG plugin (libjpeg-turbo). The observed
  decoder identity is reported in `decoder_identity()` and bound into the
  inspection result.

P6-R07 CORRECTIONS (fail-closed decoder qualification)
------------------------------------------------------
* The pinned decoder version is now ENFORCED, not just recorded: the validator
  refuses (`DECODER_NOT_APPROVED`) when Pillow is missing, is not exactly
  13.0.0, or lacks the real JPEG/libjpeg-turbo capability. No durable receipt
  can be produced under an unapproved decoder.
* Truncated-image recovery is FORCED OFF for the guarded decode and the global
  Pillow state (`ImageFile.LOAD_TRUNCATED_IMAGES`, `Image.MAX_IMAGE_PIXELS`,
  warning filters) is inspected and restored after every call.
* Any decoder warning emitted during the guarded decode is a rejection.
* Strict native warning probe: Pillow 13.0.0 discards libjpeg's warning count
  (`JpegDecode.c` has `/* if (jerr.pub.num_warnings) return BROKEN; */`
  commented out), so a scan truncated mid-stream with a re-appended valid EOI
  decoded silently. The validator runs `p6_jpeg_strict_probe.py` in an isolated
  child process against the approved wheel's OWN bundled libjpeg-turbo and
  reads `num_warnings` directly; any warning is a rejection
  (`JPEG_DECODER_WARNINGS`). If the strict probe cannot run, validation fails
  closed (`STRICT_NATIVE_PROBE_UNAVAILABLE` / `DECODER_STRICT_PROBE_FAILED`).
  The shared library is part of the already-approved Pillow wheel; NO new
  dependency is added and NO re-encoding is performed.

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
import json
import os
import subprocess
import sys
import threading
import warnings
from dataclasses import dataclass, field
from pathlib import Path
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

#: The only approved decoder package pin discovered in the repository.
APPROVED_DECODER_PACKAGE = "Pillow"
APPROVED_DECODER_VERSION = "13.0.0"

#: Strict native probe child (sibling module, executed under `python -I`).
_STRICT_PROBE_SCRIPT_NAME = "p6_jpeg_strict_probe.py"
_STRICT_PROBE_TIMEOUT_SECONDS = 120

_DECODER_LOCK = threading.Lock()


def _decode_guarded_boundary():
    """Import the approved decoder package; failure is reported, never raised."""
    try:
        import PIL
        from PIL import Image, ImageFile, UnidentifiedImageError
        from PIL import features
    except Exception as exc:  # pragma: no cover - environment-level failure
        return None, None, None, None, f"{type(exc).__name__}: {exc}"
    return (
        (PIL, Image, ImageFile, UnidentifiedImageError, features),
        None,
        None,
        None,
        None,
    )


def decoder_identity() -> Dict[str, object]:
    """Observed decoder/package identity used by this validator.

    `approved` is True only when the installed decoder matches the repository
    pin exactly AND exposes the real JPEG/libjpeg-turbo capability. R07: this
    flag is ENFORCED by `inspect_jpeg_bytes` (fail-closed), not just recorded.
    """
    identity: Dict[str, object] = {
        "package": APPROVED_DECODER_PACKAGE,
        "version": "UNAVAILABLE",
        "libjpeg_turbo": False,
        "jpg": False,
        "expected_pinned_version": APPROVED_DECODER_VERSION,
        "pinned_version_match": False,
        "jpg_api_version": None,
        "libjpeg_turbo_version": None,
        "approved": False,
        "approval_error": "",
    }
    try:
        import PIL
        from PIL import features
    except Exception as exc:
        identity["approval_error"] = f"DECODER_PACKAGE_UNAVAILABLE: {exc}"
        return identity
    version = getattr(PIL, "__version__", "UNKNOWN")
    identity["version"] = version
    identity["pinned_version_match"] = version == APPROVED_DECODER_VERSION
    identity["jpg"] = bool(features.check("jpg"))
    identity["libjpeg_turbo"] = bool(features.check_feature("libjpeg_turbo"))
    if identity["jpg"]:
        identity["jpg_api_version"] = features.version("jpg")
    if identity["libjpeg_turbo"]:
        identity["libjpeg_turbo_version"] = features.version("libjpeg_turbo")
    if not identity["pinned_version_match"]:
        identity["approval_error"] = (
            f"DECODER_VERSION_MISMATCH: installed {version!r} != pinned "
            f"{APPROVED_DECODER_VERSION!r}"
        )
    elif not (identity["jpg"] and identity["libjpeg_turbo"]):
        identity["approval_error"] = "DECODER_CAPABILITY_MISSING: JPEG/libjpeg-turbo required"
    else:
        identity["approved"] = True
    return identity


def _bundled_libjpeg_path() -> Dict[str, object]:
    """Locate the libjpeg shared object used by the approved Pillow wheel.

    Preference order:
    1. the libjpeg object actually mapped in this process after Pillow's JPEG
       capability was probed (`/proc/self/maps`, Linux only) — this is the exact
       code Pillow decodes with;
    2. the wheel's own bundled `pillow.libs/libjpeg-*.so*` next to Pillow.
    Returns {"path": str|None, "source": str, "detail": str}.
    """
    detail = ""
    try:
        from PIL import features

        features.check("jpg")
    except Exception as exc:
        return {"path": None, "source": "unavailable", "detail": f"{type(exc).__name__}: {exc}"}
    try:
        with open("/proc/self/maps", "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                parts = line.rstrip("\n").split(None, 5)
                if len(parts) < 6:
                    continue
                path = parts[5]
                base = os.path.basename(path)
                if "libjpeg" in base and os.path.isfile(path):
                    return {"path": path, "source": "proc_self_maps", "detail": ""}
    except OSError as exc:
        detail = f"proc maps unreadable: {exc}"
    try:
        import PIL

        libs_dir = Path(PIL.__file__).resolve().parent.parent / "pillow.libs"
        candidates = sorted(libs_dir.glob("libjpeg-*.so*"))
        if candidates:
            return {
                "path": str(candidates[0]),
                "source": "pillow_libs_bundled",
                "detail": detail,
            }
    except Exception as exc:  # pragma: no cover - environment-level failure
        detail = f"{detail}; {type(exc).__name__}: {exc}"
    return {"path": None, "source": "unavailable", "detail": detail}


def _strict_probe_script_path() -> Optional[Path]:
    """Resolve the sibling strict-probe child script.

    Falls back to locating the genuine module on `sys.path` so disposable
    mutants loaded from a temporary directory can still exercise the strict
    probe without copying the child script.
    """
    sibling = Path(__file__).resolve().with_name(_STRICT_PROBE_SCRIPT_NAME)
    if sibling.is_file():
        return sibling
    for entry in sys.path:
        if not entry:
            continue
        candidate = (
            Path(entry) / "scripts" / "parallel" / "p6_camera_inference" / _STRICT_PROBE_SCRIPT_NAME
        )
        if candidate.is_file():
            return candidate.resolve()
    return None


@dataclass(frozen=True)
class StrictProbeResult:
    available: bool
    status: str  # "OK" | "WARNING" | "FAILED" | "UNAVAILABLE"
    warnings: int = 0
    detail: str = ""
    library: str = ""
    library_source: str = ""


def strict_native_warning_probe(raw: bytes) -> StrictProbeResult:
    """Run the isolated strict native warning probe (P6-R07).

    Fail-closed: if the probe cannot run (no bundled libjpeg, no child script,
    timeout, crash, malformed child output, non-zero exit) the result is
    `available=False` and the validator rejects the payload.
    """
    lib = _bundled_libjpeg_path()
    lib_path = lib.get("path")
    if not lib_path:
        return StrictProbeResult(
            available=False, status="UNAVAILABLE",
            detail=f"bundled libjpeg not found ({lib.get('detail', '')})",
        )
    script = _strict_probe_script_path()
    if script is None:
        return StrictProbeResult(
            available=False, status="UNAVAILABLE",
            detail="strict probe child script not found",
            library=str(lib_path), library_source=str(lib.get("source", "")),
        )
    try:
        proc = subprocess.run(
            [sys.executable, "-I", str(script), str(lib_path)],
            input=bytes(raw),
            capture_output=True,
            timeout=_STRICT_PROBE_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as exc:
        return StrictProbeResult(
            available=False, status="FAILED", detail=f"probe timeout: {exc}",
            library=str(lib_path), library_source=str(lib.get("source", "")),
        )
    except OSError as exc:
        return StrictProbeResult(
            available=False, status="FAILED", detail=f"probe spawn failed: {exc}",
            library=str(lib_path), library_source=str(lib.get("source", "")),
        )
    stderr_tail = (proc.stderr or b"").decode("utf-8", errors="replace").strip()[-300:]
    if proc.returncode != 0:
        return StrictProbeResult(
            available=True, status="FAILED",
            detail=f"libjpeg fatal error in probe (exit {proc.returncode}): {stderr_tail}",
            library=str(lib_path), library_source=str(lib.get("source", "")),
        )
    try:
        line = (proc.stdout or b"").decode("utf-8", errors="replace").strip().splitlines()[-1]
        doc = json.loads(line)
    except (ValueError, IndexError) as exc:
        return StrictProbeResult(
            available=True, status="FAILED",
            detail=f"malformed probe output: {exc}",
            library=str(lib_path), library_source=str(lib.get("source", "")),
        )
    status = str(doc.get("status", "FAILED"))
    if status == "FAILED":
        return StrictProbeResult(
            available=True, status="FAILED",
            detail=str(doc.get("detail", "probe reported failure")),
            library=str(lib_path), library_source=str(lib.get("source", "")),
        )
    warnings_count = doc.get("warnings", 0)
    if not isinstance(warnings_count, int) or warnings_count < 0:
        return StrictProbeResult(
            available=True, status="FAILED", detail="probe warnings count malformed",
            library=str(lib_path), library_source=str(lib.get("source", "")),
        )
    detail = stderr_tail if warnings_count > 0 else ""
    return StrictProbeResult(
        available=True, status=str(status), warnings=int(warnings_count), detail=detail,
        library=str(lib_path), library_source=str(lib.get("source", "")),
    )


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
    strict_probe: Dict[str, object] = field(default_factory=dict)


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
    0. approved decoder qualification (P6-R07): pinned Pillow version + real
       JPEG/libjpeg-turbo capability; unapproved decoder -> rejection;
    1. bounded raw-byte size (independent operational cap) and non-empty;
    2. declared length (if provided) == actual length;
    3. declared SHA-256 (if provided) == actual SHA-256;
    4. JPEG SOI/EOI signature and Pillow-detected format == 'JPEG' (catches a
       PNG relabeled image/jpeg);
    5. dimension/pixel inspection BEFORE the expensive decode;
    6. full decode (`load()`) with truncated-image recovery forced OFF and all
       warnings captured; any warning is a rejection;
    7. strict native warning probe against the approved wheel's bundled
       libjpeg-turbo; any native warning is a rejection (`JPEG_DECODER_WARNINGS`)
       and an unavailable probe fails closed (`STRICT_NATIVE_PROBE_UNAVAILABLE`).
    Any decoder exception, warning, decompression bomb or resource error is a
    rejection — never success.
    """
    identity = decoder_identity()
    digest = hashlib.sha256(raw).hexdigest() if isinstance(raw, (bytes, bytearray)) else ""

    # 0. Approved decoder gate (P6-R07: fail closed, never merely record).
    if not identity.get("approved"):
        return _reject(
            "DECODER_NOT_APPROVED",
            str(identity.get("approval_error") or "installed decoder is not the approved pin"),
            decoder=identity,
        )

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

    from PIL import Image, ImageFile, UnidentifiedImageError

    with _DECODER_LOCK:
        previous_max = Image.MAX_IMAGE_PIXELS
        previous_truncated = ImageFile.LOAD_TRUNCATED_IMAGES
        Image.MAX_IMAGE_PIXELS = max_pixels
        # Truncated-image recovery is forced OFF for the guarded decode; the
        # previous global value is restored in `finally` (never left changed).
        ImageFile.LOAD_TRUNCATED_IMAGES = False
        caught_warnings: list = []
        try:
            with warnings.catch_warnings(record=True) as caught:
                caught_warnings = caught
                # Capture every warning; a decompression-bomb warning is still
                # a hard rejection raised as an exception.
                warnings.simplefilter("always")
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
            ImageFile.LOAD_TRUNCATED_IMAGES = previous_truncated

    # Any decoder-level warning captured during the guarded decode is a
    # rejection (strict settings: no warning-only acceptance).
    non_bomb_warnings = [
        str(w.message) for w in caught_warnings
        if not issubclass(w.category, Image.DecompressionBombWarning)
    ]
    if non_bomb_warnings:
        return _reject(
            "DECODER_WARNING",
            f"decoder emitted warnings: {non_bomb_warnings[:3]}",
            byte_length=len(raw),
            bytes_sha256=digest,
            detected_format="JPEG",
            width=width,
            height=height,
            pixel_count=pixel_count,
            decoder=identity,
        )

    # 7. Strict native warning probe (`num_warnings` that Pillow discards).
    probe = strict_native_warning_probe(raw)
    probe_record = {
        "available": probe.available,
        "status": probe.status,
        "warnings": probe.warnings,
        "detail": probe.detail,
        "library": probe.library,
        "library_source": probe.library_source,
    }
    if not probe.available:
        return _reject(
            "STRICT_NATIVE_PROBE_UNAVAILABLE",
            f"strict native warning probe unavailable: {probe.detail}",
            byte_length=len(raw),
            bytes_sha256=digest,
            detected_format="JPEG",
            width=width,
            height=height,
            pixel_count=pixel_count,
            decoder=identity,
            strict_probe=probe_record,
        )
    if probe.status == "FAILED":
        return _reject(
            "DECODER_STRICT_PROBE_FAILED",
            f"strict native decode failed: {probe.detail}",
            byte_length=len(raw),
            bytes_sha256=digest,
            detected_format="JPEG",
            width=width,
            height=height,
            pixel_count=pixel_count,
            decoder=identity,
            strict_probe=probe_record,
        )
    if probe.warnings > 0:
        return _reject(
            "JPEG_DECODER_WARNINGS",
            f"libjpeg reported {probe.warnings} warning(s) during strict decode "
            f"(corrupt/truncated stream): {probe.detail}",
            byte_length=len(raw),
            bytes_sha256=digest,
            detected_format="JPEG",
            width=width,
            height=height,
            pixel_count=pixel_count,
            decoder=identity,
            strict_probe=probe_record,
        )

    return JpegInspection(
        accepted=True,
        reason_code="OK",
        detail="fully decoded by approved Pillow JPEG decoder with zero native warnings",
        byte_length=len(raw),
        bytes_sha256=digest,
        detected_format="JPEG",
        width=width,
        height=height,
        mode=mode,
        pixel_count=pixel_count,
        decoder=identity,
        strict_probe=probe_record,
    )


def inspect_jpeg_only_decode(raw: bytes, *, max_raw_bytes: int = OPERATIONAL_MAX_RAW_BYTES) -> JpegInspection:
    """Convenience: validate bytes without pre-known length/digest claims."""
    return inspect_jpeg_bytes(raw, max_raw_bytes=max_raw_bytes)
